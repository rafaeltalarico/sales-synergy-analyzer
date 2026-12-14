"""Alertas operacionais do piloto WhatsApp.

Cálculos determinísticos (SQL), sem IA: os números das mensagens vêm só daqui.
Todas as funções recebem um cursor (RealDictCursor) e a data de referência.
"""
from datetime import date

JANELA_VENDA_DIAS = 28      # base da venda média diária (dias corridos)
MARGEM_RUPTURA_DIAS = 1     # folga: alerta se o estoque acabar até 1 dia depois da reposição prevista
DIAS_VALIDADE_PROXIMA = 30  # lote "a vencer" se a validade cair dentro deste prazo
GIRO_VARIACAO_MIN = 0.30    # alerta de aceleração a partir de +30% na semana
GIRO_VOLUME_MIN = 20        # unidades mínimas na semana, para não alertar por ruído
JANELA_FORNECEDOR_DIAS = 90

# Estoque atual por produto: entradas do lote menos itens vendidos daquele lote.
_ESTOQUE_ATUAL = """
    estoque_atual AS (
        SELECT e.id_produto,
               SUM(e.quantidade - COALESCE(v.qtd, 0)) AS qtd
        FROM estoque e
        LEFT JOIN (SELECT lote, COUNT(*) AS qtd FROM itens_compra GROUP BY lote) v ON v.lote = e.lote
        WHERE e.quantidade - COALESCE(v.qtd, 0) > 0
        GROUP BY e.id_produto
    )"""

_RUPTURA = f"""
    WITH {_ESTOQUE_ATUAL},
    venda AS (
        SELECT i.id_produto, COUNT(*)::numeric / %(janela)s AS por_dia
        FROM itens_compra i
        JOIN compra c ON c.id_compra = i.id_compra
        WHERE c.data_compra > %(ref)s::date - %(janela)s AND c.data_compra <= %(ref)s
        GROUP BY i.id_produto
    ),
    historico AS (  -- prazo real de entrega e atraso médio de cada fornecedor
        SELECT id_fornecedor,
               AVG(data_recebida - data_pedido)                 AS prazo_real,
               AVG(GREATEST(data_recebida - data_prevista, 0)) AS atraso_medio
        FROM pedido_compra
        WHERE status = 'recebido'
        GROUP BY id_fornecedor
    ),
    reposicao AS (  -- em quantos dias o produto deve ser reposto
        SELECT v.id_produto, f.nome AS fornecedor, aberto.data_prevista,
               CASE WHEN aberto.data_prevista IS NULL
                    THEN COALESCE(h.prazo_real, f.prazo_entrega_dias)          -- sem pedido: pedir hoje
                    ELSE GREATEST(aberto.data_prevista - %(ref)s::date, 0)
                         + COALESCE(h.atraso_medio, 0)                         -- pedido a caminho
               END AS dias
        FROM venda v
        JOIN produto_parametro pp ON pp.id_produto = v.id_produto
        JOIN fornecedor f         ON f.id_fornecedor = pp.id_fornecedor
        LEFT JOIN historico h     ON h.id_fornecedor = f.id_fornecedor
        LEFT JOIN LATERAL (
            SELECT pc.data_prevista
            FROM pedido_compra pc
            JOIN itens_pedido ip ON ip.id_pedido = pc.id_pedido
            WHERE pc.status = 'aberto' AND ip.id_produto = v.id_produto
            ORDER BY pc.data_prevista
            LIMIT 1
        ) aberto ON TRUE
    )
    SELECT p.nome_produto                                        AS produto,
           COALESCE(ea.qtd, 0)                                   AS estoque,
           v.por_dia                                             AS venda_media_dia,
           COALESCE(ea.qtd, 0) / v.por_dia                       AS cobertura_dias,
           r.fornecedor,
           r.data_prevista                                       AS pedido_previsto,
           GREATEST(%(ref)s::date - r.data_prevista, 0)          AS pedido_dias_atraso
    FROM venda v
    JOIN produto p             ON p.id_produto = v.id_produto
    JOIN reposicao r           ON r.id_produto = v.id_produto
    LEFT JOIN estoque_atual ea ON ea.id_produto = v.id_produto
    WHERE COALESCE(ea.qtd, 0) / v.por_dia < r.dias + %(margem)s
    ORDER BY cobertura_dias
"""

_PEDIDOS_ATRASADOS = """
    WITH historico AS (
        SELECT id_fornecedor, AVG((data_recebida > data_prevista)::int) AS taxa_atraso
        FROM pedido_compra
        WHERE status = 'recebido' AND data_pedido > %(ref)s::date - %(janela)s
        GROUP BY id_fornecedor
    )
    SELECT f.nome                          AS fornecedor,
           %(ref)s::date - pc.data_prevista AS dias_atraso,
           COUNT(ip.id_produto)            AS qtd_produtos,
           h.taxa_atraso
    FROM pedido_compra pc
    JOIN fornecedor f    ON f.id_fornecedor = pc.id_fornecedor
    JOIN itens_pedido ip ON ip.id_pedido = pc.id_pedido
    LEFT JOIN historico h ON h.id_fornecedor = pc.id_fornecedor
    WHERE pc.status = 'aberto' AND pc.data_prevista < %(ref)s
    GROUP BY pc.id_pedido, f.nome, pc.data_prevista, h.taxa_atraso
    ORDER BY dias_atraso DESC
"""

_ENTREGAS_PARCIAIS = """
    SELECT f.nome AS fornecedor,
           SUM(ip.qtd_recebida)::numeric / SUM(ip.qtd_pedida) AS taxa_entrega
    FROM pedido_compra pc
    JOIN fornecedor f    ON f.id_fornecedor = pc.id_fornecedor
    JOIN itens_pedido ip ON ip.id_pedido = pc.id_pedido
    WHERE pc.status = 'recebido' AND pc.data_pedido > %(ref)s::date - %(janela)s
    GROUP BY f.nome
    HAVING SUM(ip.qtd_recebida) < SUM(ip.qtd_pedida)
    ORDER BY taxa_entrega
"""

_VALIDADE = """
    WITH lotes AS (
        SELECT e.id_produto, e.data_validade,
               e.quantidade - COALESCE(v.qtd, 0) AS qtd
        FROM estoque e
        LEFT JOIN (SELECT lote, COUNT(*) AS qtd FROM itens_compra GROUP BY lote) v ON v.lote = e.lote
        WHERE e.data_validade IS NOT NULL
          AND e.quantidade - COALESCE(v.qtd, 0) > 0
          AND e.data_validade <= %(ref)s::date + %(dias)s
    )
    SELECT p.nome_produto                                               AS produto,
           SUM(l.qtd) FILTER (WHERE l.data_validade < %(ref)s)          AS vencidas,
           SUM(l.qtd) FILTER (WHERE l.data_validade >= %(ref)s)         AS a_vencer,
           MIN(l.data_validade) FILTER (WHERE l.data_validade >= %(ref)s) AS proxima_validade
    FROM lotes l
    JOIN produto p ON p.id_produto = l.id_produto
    GROUP BY p.nome_produto
    ORDER BY vencidas DESC NULLS LAST, proxima_validade
"""

_GIRO = """
    WITH semanal AS (
        SELECT i.id_produto,
               COUNT(*) FILTER (WHERE c.data_compra > %(ref)s::date - 7)  AS atual,
               COUNT(*) FILTER (WHERE c.data_compra <= %(ref)s::date - 7) AS anterior
        FROM itens_compra i
        JOIN compra c ON c.id_compra = i.id_compra
        WHERE c.data_compra > %(ref)s::date - 14 AND c.data_compra <= %(ref)s
        GROUP BY i.id_produto
    )
    SELECT p.nome_produto AS produto, s.atual, s.anterior,
           (s.atual - s.anterior)::numeric / s.anterior AS variacao
    FROM semanal s
    JOIN produto p ON p.id_produto = s.id_produto
    WHERE s.anterior > 0
      AND s.atual >= %(volume)s
      AND (s.atual - s.anterior)::numeric / s.anterior >= %(variacao)s
    ORDER BY variacao DESC
"""


def data_referencia(cur) -> date:
    """Última venda registrada. No mock as datas não acompanham o calendário,
    então os alertas usam esta data como "hoje" (mesmo critério da página BI)."""
    cur.execute("SELECT MAX(data_compra) AS ref FROM compra")
    return cur.fetchone()["ref"]


def produtos_em_ruptura(cur, ref):
    cur.execute(_RUPTURA, {"ref": ref, "janela": JANELA_VENDA_DIAS, "margem": MARGEM_RUPTURA_DIAS})
    return cur.fetchall()


def pedidos_atrasados(cur, ref):
    cur.execute(_PEDIDOS_ATRASADOS, {"ref": ref, "janela": JANELA_FORNECEDOR_DIAS})
    return cur.fetchall()


def entregas_parciais(cur, ref):
    cur.execute(_ENTREGAS_PARCIAIS, {"ref": ref, "janela": JANELA_FORNECEDOR_DIAS})
    return cur.fetchall()


def validade(cur, ref):
    cur.execute(_VALIDADE, {"ref": ref, "dias": DIAS_VALIDADE_PROXIMA})
    return cur.fetchall()


def giro_acelerado(cur, ref):
    cur.execute(_GIRO, {"ref": ref, "volume": GIRO_VOLUME_MIN, "variacao": GIRO_VARIACAO_MIN})
    return cur.fetchall()


def alertas_do_dia(cur):
    ref = data_referencia(cur)
    return {
        "data_referencia": ref,
        "ruptura": produtos_em_ruptura(cur, ref),
        "pedidos_atrasados": pedidos_atrasados(cur, ref),
        "entregas_parciais": entregas_parciais(cur, ref),
        "validade": validade(cur, ref),
        "giro": giro_acelerado(cur, ref),
    }
