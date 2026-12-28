"""Envia por WhatsApp os produtos mais vendidos juntos (cross-sell) no dia ou período, com dados do E-Connect.

Uso, na raiz do projeto:
    python -m backend.scripts.enviar_crosssell 5585999999999                  # vendas de hoje até agora
    python -m backend.scripts.enviar_crosssell 5585999999999 --data 2026-12-20
    python -m backend.scripts.enviar_crosssell 5585999999999 --desde 2026-12-01  # de 01/12 até hoje (máx. 1 mês)
    python -m backend.scripts.enviar_crosssell --campos                       # só mostra os campos da API

Sem telefone, só mostra a mensagem no terminal (não envia).
"""
import argparse
from datetime import date, timedelta

from backend.econnect import client
from backend.econnect.crosssell import mais_vendidos_juntos
from backend.whatsapp.client import FORA_DA_JANELA_24H, ErroWhatsApp, enviar_texto
from backend.whatsapp.mensagens import crosssell_diario


def _itens_da_api(inicio, fim):
    # dataFinal no dia seguinte: a documentação não diz se a data final inclui o próprio dia;
    # o filtro do período é refeito em mais_vendidos_juntos.
    return client.itens_venda(*client.login(), inicio, fim + timedelta(days=1))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("telefone", nargs="?", help="só dígitos, com DDI e DDD (ex.: 5585999999999)")
    parser.add_argument("--data", type=date.fromisoformat, help="dia das vendas, ou último dia com --desde (AAAA-MM-DD); padrão: hoje")
    parser.add_argument("--desde", type=date.fromisoformat, help="primeiro dia do período (AAAA-MM-DD); o E-Connect aceita até 1 mês")
    parser.add_argument("--nome", help="nome usado na saudação")
    parser.add_argument("--campos", action="store_true", help="mostra os nomes dos campos que a API devolve e sai")
    args = parser.parse_args()

    fim = args.data or date.today()
    inicio = args.desde or fim
    itens = _itens_da_api(inicio, fim)
    if args.campos:
        print(f"{len(itens)} itens. Campos do primeiro: {sorted(itens[0]) if itens else 'nenhum item no período'}")
        return

    texto = crosssell_diario(mais_vendidos_juntos(itens, inicio, fim), args.nome)
    print(texto)
    if not args.telefone:
        return
    try:
        enviar_texto(args.telefone, texto)
    except ErroWhatsApp as erro:
        print(f"\nFalha no envio - {erro}")
        if erro.codigo == FORA_DA_JANELA_24H:
            print("Mande um 'oi' do seu celular para o número do LuminAI e rode o comando de novo.")
        return
    print("\nOK  mensagem aceita pela Meta; confira se chegou no celular")


if __name__ == "__main__":
    main()
