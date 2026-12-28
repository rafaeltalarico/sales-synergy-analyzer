"""Texto das mensagens do WhatsApp (formatação do WhatsApp: *negrito*, _itálico_).

Cada item da lista devolvida vira um balão separado na conversa, como no vídeo de referência.
"""

MAX_ITENS = 5  # por seção, para a mensagem continuar legível no celular


def _num(valor, casas=1):
    return f"{valor:.{casas}f}".replace(".", ",")


def _data(d):
    return d.strftime("%d/%m")


def _plural(n, singular, plural):
    return singular if n == 1 else plural


def _ruptura(itens):
    linhas = ["⚠️ *Próximos de entrar em ruptura*"]
    for i in itens[:MAX_ITENS]:
        linhas.append(f"• *{i['produto']}*")
        estoque = f"estoque {int(i['estoque'])} un" if i["estoque"] > 0 else "🔴 estoque zerado"
        linhas.append(f"  {estoque} · venda média {_num(i['venda_media_dia'])} un/dia")
        if i["pedido_previsto"] is None:
            continue
        if i["pedido_dias_atraso"] > 0:
            dias = i["pedido_dias_atraso"]
            linhas.append(f"  ⏳ {i['fornecedor']}: entrega atrasada {dias} {_plural(dias, 'dia', 'dias')}")
        else:
            linhas.append(f"  🚚 {i['fornecedor']}: entrega prevista {_data(i['pedido_previsto'])}")
    linhas.append("👉 Inclua no próximo pedido")
    return "\n".join(linhas)


def _abastecimento(atrasados, parciais):
    linhas = ["🚚 *Abastecimento*"]
    for p in atrasados[:MAX_ITENS]:
        dias, n = p["dias_atraso"], p["qtd_produtos"]
        linhas.append(
            f"• *{p['fornecedor']}*: pedido {dias} {_plural(dias, 'dia', 'dias')} atrasado "
            f"({n} {_plural(n, 'produto', 'produtos')})"
        )
        if p["taxa_atraso"]:
            linhas.append(f"  atrasou {_num(p['taxa_atraso'] * 100, 0)}% dos pedidos nos últimos 90 dias")
    for p in parciais[:MAX_ITENS]:
        linhas.append(
            f"• *{p['fornecedor']}*: entregou {_num(p['taxa_entrega'] * 100, 0)}% "
            "do que foi pedido nos últimos 90 dias"
        )
    linhas.append("👉 Cobre o fornecedor e ajuste o próximo pedido")
    return "\n".join(linhas)


def _validade(itens):
    linhas = ["📅 *Validade*"]
    for i in itens[:MAX_ITENS]:
        partes = []
        if i["vencidas"]:
            partes.append(f"{int(i['vencidas'])} un vencidas")
        if i["a_vencer"]:
            partes.append(f"{int(i['a_vencer'])} un vencem até {_data(i['proxima_validade'])}")
        linhas.append(f"• *{i['produto']}*: " + " · ".join(partes))
    linhas.append("👉 Retire os vencidos e faça uma ação com os que estão perto de vencer")
    return "\n".join(linhas)


def _giro(itens):
    linhas = ["📦 *Giro de estoque*"]
    for i in itens[:MAX_ITENS]:
        linhas.append(f"• *{i['produto']}*: giro ▲ {_num(i['variacao'] * 100, 0)}% na semana")
        linhas.append(f"  {i['atual']} un vendidas (semana anterior: {i['anterior']})")
    linhas.append("👉 Reforce a gôndola e o pedido")
    return "\n".join(linhas)


def alerta_diario(alertas, nome=None):
    saudacao = f"Bom dia, {nome}! ☀️" if nome else "Bom dia! ☀️"
    mensagens = []
    if alertas["ruptura"]:
        mensagens.append(_ruptura(alertas["ruptura"]))
    if alertas["pedidos_atrasados"] or alertas["entregas_parciais"]:
        mensagens.append(_abastecimento(alertas["pedidos_atrasados"], alertas["entregas_parciais"]))
    if alertas["validade"]:
        mensagens.append(_validade(alertas["validade"]))
    if alertas["giro"]:
        mensagens.append(_giro(alertas["giro"]))

    if not mensagens:
        return [f"{saudacao} Nenhum alerta hoje: estoque, validade e fornecedores sob controle ✅"]
    return [f"{saudacao} Seus alertas de hoje 👇", *mensagens]


def crosssell_diario(resultado, nome=None):
    saudacao = f"Boa noite, {nome}! 🌙" if nome else "Boa noite! 🌙"
    inicio, fim = resultado["inicio"], resultado["fim"]
    periodo = f"em {_data(fim)}" if inicio == fim else f"de {_data(inicio)} a {_data(fim)}"
    if not resultado["pares"]:
        return f"{saudacao} {periodo.capitalize()} nenhum par de produtos se repetiu o bastante nos cupons para virar sugestão."
    linhas = [f"{saudacao} 🛒 *Mais vendidos juntos {periodo}*",
              f"_{resultado['total_cupons']} cupons {'no dia' if inicio == fim else 'no período'}_", ""]
    for n, p in enumerate(resultado["pares"], start=1):
        linhas.append(f"{n}. *{p['produto']}* + *{p['junto_com']}*")
        linhas.append(f"   {p['cupons']} cupons · {_num(p['percentual'] * 100, 0)}% de quem levou {p['produto']} também levou {p['junto_com']}")
    linhas += ["", "👉 Deixe esses produtos próximos na loja e ofereça o segundo no caixa"]
    return "\n".join(linhas)
