"""Piloto WhatsApp: dá ao mock o volume de vendas de um mercado de bairro.

O mock original vende menos de 1 unidade por dia por produto, o que deixa os alertas
artificiais (ex.: giro de +400% porque a venda passou de 1 para 5 unidades).
Este gerador multiplica o volume mantendo o "jeito" do mock:

- cada cupom novo copia um cupom existente (mesmos produtos juntos, preços e encarte),
  o que preserva o cross-sell. Sai sem CPF: no banco, cada CPF só pode ter uma compra;
- a proporção de vendas entre produtos e entre dias da semana segue o mock;
- o estoque é abastecido por pedidos semanais aos fornecedores (pedido_compra): cada entrega
  vira um lote em estoque, e as vendas consomem os lotes pela validade (o que vence primeiro sai
  primeiro). Sem estoque, a venda é perdida.

Linhas geradas usam ids a partir de ID_BASE e são apagadas e recriadas a cada execução,
sempre com o mesmo resultado (semente fixa). As linhas originais do mock não são alteradas.
"""
import math
import random
from collections import defaultdict
from datetime import datetime, timedelta

from psycopg2.extras import execute_values

ID_BASE = 1_000_000
SEMENTE = 42
VENDA_DIA_PRODUTO_LIDER = 20  # un/dia do produto mais vendido (o vídeo de referência mostra 22)
CICLO_PEDIDO_DIAS = 7
DIAS_ESTOQUE_INICIAL = 21
MULTIPLO_CAIXA = 6
DIAS_FABRICACAO_ATE_ENTRADA = 3

# Cenário da demonstração (ids de produto e de fornecedor do mock)
ACELERACAO_ULTIMA_SEMANA = {20: 1.5}                   # Kit Kat: procura 50% maior nos últimos 7 dias
ENTREGA_PARCIAL_FINAL = {20: 0.6, 8: 0.4, 13: 0.5}     # Kit Kat, Café Pilão, Café em Cápsulas
FORNECEDOR_ATRASA = 2                                   # Atacado Beta: atrasa de 1 a 4 dias em ~4 de cada 7 pedidos
FORNECEDOR_ENTREGA_PARCIAL = 3                          # Indústria Gama: entrega 70-90% em metade dos pedidos
# Dia do pedido semanal: quantos dias antes da data de referência sai o último pedido de cada fornecedor.
# Beta: último pedido 8 dias antes, com chegada prevista 3 dias antes da referência (e que não chega).
DIAS_ULTIMO_PEDIDO = {1: 2, 2: 8, 3: 4}


def _carregar(cur):
    cur.execute("SELECT MAX(data_compra) AS ref FROM compra WHERE id_compra < %s", (ID_BASE,))
    ref = cur.fetchone()["ref"]

    cur.execute("""
        SELECT pp.id_produto, pp.id_fornecedor, pp.estoque_seguranca_dias, f.prazo_entrega_dias,
               AVG(e.valor_unitario) AS custo,
               AVG(e.data_validade - e.data_fabricacao) AS vida
        FROM produto_parametro pp
        JOIN fornecedor f ON f.id_fornecedor = pp.id_fornecedor
        LEFT JOIN estoque e ON e.id_produto = pp.id_produto AND e.id_estoque < %s
        GROUP BY pp.id_produto, pp.id_fornecedor, pp.estoque_seguranca_dias, f.prazo_entrega_dias
        ORDER BY pp.id_produto
    """, (ID_BASE,))
    produtos = {r["id_produto"]: r for r in cur.fetchall()}

    cur.execute("""
        SELECT e.id_produto, e.lote, e.data_movimentacao::date AS entrada, e.data_validade,
               e.quantidade - COALESCE(v.qtd, 0) AS restante
        FROM estoque e
        LEFT JOIN (SELECT lote, COUNT(*) AS qtd FROM itens_compra GROUP BY lote) v ON v.lote = e.lote
        WHERE e.id_estoque < %s AND e.quantidade - COALESCE(v.qtd, 0) > 0
        ORDER BY e.data_movimentacao, e.id_estoque
    """, (ID_BASE,))
    lotes_originais = cur.fetchall()

    cur.execute("""
        SELECT c.id_compra, c.data_compra, i.id_produto, i.valor_unitario, i.encarte
        FROM compra c JOIN itens_compra i ON i.id_compra = c.id_compra
        WHERE c.id_compra < %s
        ORDER BY c.id_compra, i.id
    """, (ID_BASE,))
    cupons, vendas_originais = {}, defaultdict(int)
    for r in cur.fetchall():
        cupom = cupons.setdefault(r["id_compra"], {"data": r["data_compra"], "itens": []})
        cupom["itens"].append((r["id_produto"], r["valor_unitario"], r["encarte"]))
        vendas_originais[(r["id_produto"], r["data_compra"])] += 1
    return ref, produtos, lotes_originais, list(cupons.values()), vendas_originais


def _poisson(rng, media):
    if media > 30:  # aproximação normal, suficiente para o volume diário
        return max(0, round(rng.gauss(media, math.sqrt(media))))
    limite, k, p = math.exp(-media), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limite:
            return k
        k += 1


def _atrasado_na_referencia(prevista, ref):
    """Pedido do fornecedor que atrasa cuja data prevista já passou: segue em aberto na referência."""
    return ref - timedelta(days=CICLO_PEDIDO_DIAS) <= prevista < ref


def _apagar_gerados(cur):
    cur.execute("DELETE FROM itens_compra WHERE id >= %s", (ID_BASE,))
    cur.execute("DELETE FROM compra WHERE id_compra >= %s", (ID_BASE,))
    cur.execute("DELETE FROM estoque WHERE id_estoque >= %s", (ID_BASE,))


def gerar(cur):
    """Recria vendas, lotes e pedidos gerados. Requer fornecedor e produto_parametro preenchidos."""
    rng = random.Random(SEMENTE)
    _apagar_gerados(cur)
    ref, produtos, lotes_originais, cupons, vendas_originais = _carregar(cur)
    inicio = ref - timedelta(days=364)

    # Escala: o produto líder passa a vender VENDA_DIA_PRODUTO_LIDER por dia, no total.
    vendas_ano = defaultdict(int)
    for cupom in cupons:
        for id_produto, _, _ in cupom["itens"]:
            vendas_ano[id_produto] += 1
    fator = VENDA_DIA_PRODUTO_LIDER * 365 / max(vendas_ano.values())
    por_dia_semana = defaultdict(int)
    for cupom in cupons:
        por_dia_semana[cupom["data"].isoweekday()] += 1
    # n cupons em ~52 dias iguais da semana -> média por dia, multiplicada pelo volume que falta
    cupons_novos_dia = {dia: n * 7 / 365 * (fator - 1) for dia, n in por_dia_semana.items()}
    demanda_esperada = {p: vendas_ano[p] / 365 * fator for p in produtos}

    pesos_ultima_semana = [
        max([ACELERACAO_ULTIMA_SEMANA.get(p, 1.0) for p, _, _ in c["itens"]]) for c in cupons
    ]

    # Estado da simulação
    lotes = defaultdict(list)       # produto -> lotes disponíveis
    novos_lotes, pedidos, compras, itens = [], [], [], []
    demanda = defaultdict(int)      # (produto, dia) -> unidades procuradas (vendidas + perdidas)
    originais_por_entrada = sorted(lotes_originais, key=lambda l: l["entrada"])
    seq = {"lote": 0, "pedido": 0, "compra": ID_BASE, "item": ID_BASE}

    def criar_lote(id_produto, qtd, dia):
        seq["lote"] += 1
        vida = produtos[id_produto]["vida"]
        fabricacao = dia - timedelta(days=DIAS_FABRICACAO_ATE_ENTRADA)
        lote = {"codigo": f"PX{seq['lote']:06d}", "restante": qtd,
                "validade": fabricacao + timedelta(days=round(vida)) if vida else None}
        lotes[id_produto].append(lote)
        novos_lotes.append((ID_BASE + seq["lote"], id_produto, dia, qtd,
                            produtos[id_produto]["custo"], lote["codigo"], fabricacao, lote["validade"]))

    def retirar(id_produto, dia):
        validos = [l for l in lotes[id_produto] if l["restante"] > 0 and (l["validade"] is None or l["validade"] >= dia)]
        if not validos:
            return None
        lote = min(validos, key=lambda l: l["validade"] or dia + timedelta(days=99999))
        lote["restante"] -= 1
        return lote["codigo"]

    def em_estoque(id_produto, dia):
        return sum(l["restante"] for l in lotes[id_produto] if l["validade"] is None or l["validade"] >= dia)

    for p in produtos:
        criar_lote(p, math.ceil(demanda_esperada[p] * DIAS_ESTOQUE_INICIAL), inicio - timedelta(days=1))

    for d in range(365):
        dia = inicio + timedelta(days=d)

        # 1. Chegam os lotes originais do mock e as entregas dos pedidos.
        for p in lotes:
            lotes[p] = [l for l in lotes[p] if l["restante"] > 0]
        while originais_por_entrada and originais_por_entrada[0]["entrada"] <= dia:
            l = originais_por_entrada.pop(0)
            lotes[l["id_produto"]].append({"codigo": l["lote"], "restante": l["restante"], "validade": l["data_validade"]})
        for pedido in pedidos:
            if pedido["chegada"] == dia:
                for id_produto, _, recebida in pedido["itens"]:
                    criar_lote(id_produto, recebida, dia)

        # 2. Vendas: cópias de cupons do mock, com a mesma proporção por dia da semana.
        ultima_semana = (ref - dia).days < 7
        qtd_cupons = _poisson(rng, cupons_novos_dia[dia.isoweekday()])
        sorteados = rng.choices(cupons, weights=pesos_ultima_semana if ultima_semana else None, k=qtd_cupons)
        for cupom in sorteados:
            vendidos = []
            for id_produto, valor, encarte in cupom["itens"]:
                demanda[(id_produto, dia)] += 1
                lote = retirar(id_produto, dia)
                if lote:
                    vendidos.append((id_produto, valor, encarte, lote))
            if not vendidos:
                continue
            seq["compra"] += 1
            compras.append((seq["compra"], dia, None))  # cpf é único por compra no banco
            for id_produto, valor, encarte, lote in vendidos:
                seq["item"] += 1
                itens.append((seq["item"], seq["compra"], id_produto, valor, encarte, lote))

        # 3. Pedido semanal de cada fornecedor (dias escalonados).
        for id_fornecedor in sorted({p["id_fornecedor"] for p in produtos.values()}):
            if (364 - d - DIAS_ULTIMO_PEDIDO[id_fornecedor]) % CICLO_PEDIDO_DIAS:
                continue
            prazo = next(p["prazo_entrega_dias"] for p in produtos.values() if p["id_fornecedor"] == id_fornecedor)
            prevista = dia + timedelta(days=prazo)
            chegada = prevista
            if id_fornecedor == FORNECEDOR_ATRASA:
                chegada += timedelta(days=rng.choice([0, 0, 0, 1, 2, 3, 4]))  # atrasa em ~4 de cada 7 pedidos
                if _atrasado_na_referencia(prevista, ref):
                    chegada = ref + timedelta(days=2)
            proxima = prevista + timedelta(days=CICLO_PEDIDO_DIAS)
            ultima_entrega = chegada <= ref and not (
                proxima <= ref and not (id_fornecedor == FORNECEDOR_ATRASA and _atrasado_na_referencia(proxima, ref)))
            itens_pedido = []
            for id_produto, param in produtos.items():
                if param["id_fornecedor"] != id_fornecedor:
                    continue
                janela = [demanda[(id_produto, dia - timedelta(days=k))]
                          + vendas_originais[(id_produto, dia - timedelta(days=k))] for k in range(28)]
                previsao = sum(janela) / 28 if d >= 28 else demanda_esperada[id_produto]
                a_caminho = sum(q for ped in pedidos if ped["chegada"] > dia
                                for pid, q, _ in ped["itens"] if pid == id_produto)
                alvo = previsao * (CICLO_PEDIDO_DIAS + prazo + param["estoque_seguranca_dias"])
                falta = alvo - em_estoque(id_produto, dia) - a_caminho
                if falta <= 0:
                    continue
                qtd = math.ceil(falta / MULTIPLO_CAIXA) * MULTIPLO_CAIXA
                recebida = qtd
                if id_fornecedor == FORNECEDOR_ENTREGA_PARCIAL and rng.random() < 0.5:
                    recebida = round(qtd * rng.uniform(0.7, 0.9))
                if id_produto in ENTREGA_PARCIAL_FINAL and ultima_entrega:
                    recebida = round(qtd * ENTREGA_PARCIAL_FINAL[id_produto])
                itens_pedido.append((id_produto, qtd, recebida))
            if itens_pedido:
                pedidos.append({"fornecedor": id_fornecedor, "data": dia, "prevista": prevista,
                                "chegada": chegada, "itens": itens_pedido})

    _gravar(cur, ref, novos_lotes, compras, itens, pedidos)
    return {"fator": fator, "compras": len(compras), "itens": len(itens),
            "lotes": len(novos_lotes), "pedidos": len(pedidos)}


def _gravar(cur, ref, novos_lotes, compras, itens, pedidos):
    execute_values(cur, """
        INSERT INTO estoque (id_estoque, id_produto, data_movimentacao, tipo_movimentacao, quantidade,
                             valor_unitario, lote, data_fabricacao, data_validade) VALUES %s""",
        [(i, p, datetime.combine(dia, datetime.min.time()), "entrada", q, custo, cod, fab, val)
         for i, p, dia, q, custo, cod, fab, val in novos_lotes], page_size=1000)
    execute_values(cur, "INSERT INTO compra (id_compra, data_compra, cpf) VALUES %s", compras, page_size=1000)
    execute_values(cur, """
        INSERT INTO itens_compra (id, id_compra, id_produto, valor_unitario, encarte, lote) VALUES %s""",
        itens, page_size=1000)

    linhas_pedido, linhas_itens = [], []
    for n, pedido in enumerate(pedidos, start=1):
        recebido = pedido["chegada"] <= ref
        linhas_pedido.append((n, pedido["fornecedor"], pedido["data"], pedido["prevista"],
                              pedido["chegada"] if recebido else None, "recebido" if recebido else "aberto"))
        linhas_itens.extend((n, p, q, r if recebido else None) for p, q, r in pedido["itens"])
    execute_values(cur, """
        INSERT INTO pedido_compra (id_pedido, id_fornecedor, data_pedido, data_prevista, data_recebida, status)
        VALUES %s""", linhas_pedido, page_size=1000)
    execute_values(cur, "INSERT INTO itens_pedido (id_pedido, id_produto, qtd_pedida, qtd_recebida) VALUES %s",
                   linhas_itens, page_size=1000)
    cur.execute("SELECT setval('pedido_compra_id_pedido_seq', GREATEST(%s, 1))", (len(pedidos),))
