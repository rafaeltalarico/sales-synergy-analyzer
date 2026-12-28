"""Modelo de mensagem (template) do cross-sell das 20h: hoje, últimos 7 dias e mês atual.

Fora da janela de 24h a Meta só entrega mensagem por modelo aprovado. O modelo tem texto fixo e
campos {{n}}; cada par vai num campo. Regras da Meta para os campos: não podem vir vazios nem ter
quebra de linha.
"""
import re

from backend.econnect.crosssell import TOP

NOME = "luminai_crosssell_tickets"
IDIOMA = "pt_BR"
SEM_PAR = "—"  # campo de par sem dado (dia com menos de 3 pares)

CORPO = """Produtos mais vendidos juntos no mesmo ticket:

*Hoje* ({{1}} tickets)
1. {{2}}
2. {{3}}
3. {{4}}

*Últimos 7 dias* ({{5}} tickets)
1. {{6}}
2. {{7}}
3. {{8}}

*Mês atual* ({{9}} tickets)
1. {{10}}
2. {{11}}
3. {{12}}

O % mostra quantos clientes que levaram o 1º produto também levaram o 2º. Deixe esses produtos próximos na loja e ofereça o 2º no caixa."""


def _par(p):
    return f"{p['produto']} + {p['junto_com']}: {p['cupons']} tickets, {round(p['percentual'] * 100)}%"


def parametros(hoje, semana, mes):
    """Valores dos campos, na ordem do modelo. Cada argumento é o retorno de mais_vendidos_juntos."""
    corpo = []
    for periodo in (hoje, semana, mes):
        pares = [_par(p) for p in periodo["pares"][:TOP]]
        corpo += [str(periodo["total_cupons"]), *pares, *[SEM_PAR] * (TOP - len(pares))]
    return corpo


def preencher(corpo):
    """Texto como vai aparecer no celular (para conferir antes de enviar)."""
    return re.sub(r"\{\{(\d+)\}\}", lambda m: corpo[int(m.group(1)) - 1], CORPO)
