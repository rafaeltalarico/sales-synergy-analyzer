"""Produtos mais vendidos juntos no mesmo cupom (cross-sell), a partir dos itens de venda do E-Connect.

Funciona com as linhas da API (JSON) e com a planilha exportada (CSV), que trazem os mesmos dados
com nomes de coluna diferentes: CAMPOS lista os nomes aceitos para cada informação.
"""
import csv
from collections import Counter
from datetime import datetime
from itertools import combinations

TOP = 3
MIN_CUPONS_PAR = 3  # par visto em menos cupons que isso no dia é acaso, não padrão

# Nomes da planilha primeiro; os da API ainda precisam ser confirmados com uma resposta real.
CAMPOS = {
    "cupom": ("Chave NFE", "ChaveNfe", "ChaveNFe", "ChaveNFE"),
    "codigo": ("Código Referência", "CodigoReferencia"),
    "produto": ("Produto", "Descricao"),
    "subgrupo": ("Subgrupo",),
    "data": ("Data Venda", "DataVenda"),
}


class CampoAusente(Exception):
    pass


def _campo(linha, nome):
    for chave in CAMPOS[nome]:
        if chave in linha:
            return str(linha[chave] or "").strip().strip("'")
    raise CampoAusente(f"nenhum campo de '{nome}' {CAMPOS[nome]} nos itens; campos recebidos: {sorted(linha)}")


def _dia(texto):
    for formato in ("%d/%m/%y %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(texto[:19], formato).date()
        except ValueError:
            pass
    raise ValueError(f"data em formato desconhecido: {texto!r}")


def ler_csv(caminho):
    """Planilha 'PlanilhaItensVendas' exportada do E-Connect (1ª linha é um aviso, 2ª é o cabeçalho)."""
    with open(caminho, encoding="utf-8-sig", newline="") as arquivo:
        next(arquivo)
        return list(csv.DictReader(arquivo, delimiter=";"))


def ultimo_dia(itens):
    return max(_dia(_campo(i, "data")) for i in itens)


def mais_vendidos_juntos(itens, dia):
    """Top pares do dia. Pares do mesmo subgrupo ficam de fora: o mesmo produto em duas tabelas
    de preço (ex.: PAO TABELA 1 KG e 2 KG) apareceria como par sem ser cross-sell."""
    cupons, nomes, subgrupos = {}, {}, {}
    for i in itens:
        if _dia(_campo(i, "data")) != dia:
            continue
        codigo = _campo(i, "codigo")
        cupons.setdefault(_campo(i, "cupom"), set()).add(codigo)
        nomes[codigo] = _campo(i, "produto")
        subgrupos[codigo] = _campo(i, "subgrupo")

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
    return {"dia": dia, "total_cupons": len(cupons), "pares": top}
