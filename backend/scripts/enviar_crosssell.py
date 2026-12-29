"""Envia por WhatsApp o cross-sell de hoje, dos últimos 7 dias e do mês atual (modelo aprovado na Meta).

Uso, na raiz do projeto:
    python -m backend.scripts.enviar_crosssell                       # só mostra a mensagem (não envia)
    python -m backend.scripts.enviar_crosssell 5585999999999         # envia
    python -m backend.scripts.enviar_crosssell --data 2026-12-20     # como se hoje fosse 20/12

Ao enviar, não imprime os dados de venda (os logs do agendamento podem ser vistos por outras pessoas).
"""
import argparse
from datetime import date, datetime, timedelta

from backend.econnect import client
from backend.econnect.crosssell import mais_vendidos_juntos
from backend.whatsapp import modelo_crosssell as modelo
from backend.whatsapp.client import ErroWhatsApp, enviar_modelo

DIAS_SEMANA = 7
HORA_VIRADA = 6  # execução atrasada até 6h da manhã ainda é o relatório do dia anterior


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("telefone", nargs="?", help="só dígitos, com DDI e DDD (ex.: 5585999999999)")
    parser.add_argument("--data", type=date.fromisoformat, help="dia de referência (AAAA-MM-DD); padrão: hoje")
    args = parser.parse_args()

    hoje = args.data or date.today() - timedelta(days=datetime.now().hour < HORA_VIRADA)
    inicio_semana = hoje - timedelta(days=DIAS_SEMANA - 1)
    inicio_mes = hoje.replace(day=1)
    # Uma consulta cobre os três períodos (o E-Connect aceita até 1 mês). dataFinal no dia seguinte porque
    # a documentação não diz se a data final inclui o próprio dia; cada período é filtrado depois.
    itens = client.itens_venda(*client.login(), min(inicio_semana, inicio_mes), hoje + timedelta(days=1))

    corpo = modelo.parametros(
        mais_vendidos_juntos(itens, hoje, hoje),
        mais_vendidos_juntos(itens, inicio_semana, hoje),
        mais_vendidos_juntos(itens, inicio_mes, hoje),
    )
    if not args.telefone:
        print(modelo.preencher(corpo))
        return
    try:
        enviar_modelo(args.telefone, modelo.NOME, modelo.IDIOMA, corpo)
    except ErroWhatsApp as erro:
        raise SystemExit(f"Falha no envio - {erro}")
    print("OK  mensagem aceita pela Meta")


if __name__ == "__main__":
    main()
