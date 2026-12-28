"""Produtos mais vendidos juntos no mesmo cupom (cross-sell), a partir dos itens de venda da API do E-Connect."""
from collections import Counter
from datetime import datetime
from itertools import combinations

TOP = 3
MIN_CUPONS_PAR = 3  # par visto em menos cupons que isso é acaso, não padrão


def _campo(linha, chave):
    """Campos confirmados na resposta real de /api/Vendas/ItensVendas."""
    return str(linha[chave] or "").strip()


def _dia(texto):
    for formato in ("%d/%m/%y %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(texto[:19], formato).date()
        except ValueError:
            pass
    raise ValueError(f"data em formato desconhecido: {texto!r}")


def mais_vendidos_juntos(itens, inicio, fim):
    """Top pares do período (inicio e fim inclusos). Pares do mesmo subgrupo ficam de fora: o mesmo produto em duas tabelas
    de preço (ex.: PAO TABELA 1 KG e 2 KG) apareceria como par sem ser cross-sell."""
    cupons, nomes, subgrupos = {}, {}, {}
    for i in itens:
        if not inicio <= _dia(_campo(i, "DataVenda")) <= fim:
            continue
        codigo = _campo(i, "CodigoReferencia")
        cupons.setdefault(_campo(i, "ChaveNFe"), set()).add(codigo)
        nomes[codigo] = _campo(i, "Produto")
        subgrupos[codigo] = _campo(i, "Subgrupo")

    cupons_com, pares = Counter(), Counter()
    for produtos in cupons.values():
        cupons_com.update(produtos)
        pares.update(combinations(sorted(produtos), 2))

    top = []
    for (a, b), n in pares.most_common():
        if n < MIN_CUPONS_PAR or len(top) == TOP:
            break
        if subgrupos[a] == subgrupos[b]:
            continue
        # "x% de quem levou A levou B", partindo do produto menos vendido: é o que dá a sugestão útil
        base, outro = (a, b) if cupons_com[a] <= cupons_com[b] else (b, a)
        top.append({"produto": nomes[base], "junto_com": nomes[outro], "cupons": n, "percentual": n / cupons_com[base]})
    return {"inicio": inicio, "fim": fim, "total_cupons": len(cupons), "pares": top}
