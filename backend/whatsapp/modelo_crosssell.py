"""Modelo de mensagem (template) do cross-sell das 20h: hoje, últimos 7 dias e mês atual.

Fora da janela de 24h a Meta só entrega mensagem por modelo aprovado. O modelo tem texto fixo e
campos {{n}}; cada par vai num campo. Regras da Meta para os campos: não podem vir vazios nem ter
quebra de linha.
"""
import re

from backend.econnect.crosssell import TOP

NOME = "luminai_crosssell_diario"
IDIOMA = "pt_BR"
SEM_PAR = "—"  # campo de par sem dado (dia com menos de 3 pares)

CABECALHO = "Cross-sell de {{1}}"
CORPO = """Boa noite! Estes são os produtos mais vendidos juntos no mesmo cupom.

*Hoje* ({{1}} cupons)
1. {{2}}
2. {{3}}
3. {{4}}

*Últimos 7 dias* ({{5}} cupons)
1. {{6}}
2. {{7}}
3. {{8}}

*Mês atual* ({{9}} cupons)
1. {{10}}
2. {{11}}
3. {{12}}

O % mostra quantos clientes que levaram o 1º produto também levaram o 2º. Deixe esses produtos próximos na loja e ofereça o 2º no caixa."""


def _par(p):
    return f"{p['produto']} + {p['junto_com']}: {p['cupons']} cupons, {round(p['percentual'] * 100)}%"


def parametros(hoje, semana, mes):
    """Valores dos campos, na ordem do modelo. Cada argumento é o retorno de mais_vendidos_juntos."""
    corpo = []
    for periodo in (hoje, semana, mes):
        pares = [_par(p) for p in periodo["pares"][:TOP]]
        corpo += [str(periodo["total_cupons"]), *pares, *[SEM_PAR] * (TOP - len(pares))]
    return [hoje["fim"].strftime("%d/%m")], corpo


def preencher(cabecalho, corpo):
    """Texto como vai aparecer no celular (para conferir antes de enviar)."""
    def trocar(texto, valores):
        return re.sub(r"\{\{(\d+)\}\}", lambda m: valores[int(m.group(1)) - 1], texto)
    return f"*{trocar(CABECALHO, cabecalho)}*\n\n{trocar(CORPO, corpo)}"
