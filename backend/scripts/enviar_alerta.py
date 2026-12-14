"""Envia o alerta diário de hoje para um número de WhatsApp (teste da etapa 3).

Uso, na raiz do projeto:
    python -m backend.scripts.enviar_alerta 5585999999999
    python -m backend.scripts.enviar_alerta 5585999999999 --nome Antônio

Antes do primeiro envio, mande qualquer mensagem do seu celular para o número de teste:
a Meta só entrega texto livre dentro de 24h da última mensagem do cliente.
"""
import argparse
import time

from backend.whatsapp.client import FORA_DA_JANELA_24H, ErroWhatsApp, enviar_texto
from backend.whatsapp.rotas import gerar_alerta_diario

PAUSA_ENTRE_BALOES = 1.0  # segundos; ajuda a manter a ordem dos balões no celular


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("telefone", help="só dígitos, com DDI e DDD (ex.: 5585999999999)")
    parser.add_argument("--nome", help="nome usado na saudação")
    args = parser.parse_args()

    baloes = gerar_alerta_diario(args.nome)
    for n, texto in enumerate(baloes, start=1):
        try:
            enviar_texto(args.telefone, texto)
        except ErroWhatsApp as erro:
            print(f"Falha no balão {n}/{len(baloes)} - {erro}")
            if erro.codigo == FORA_DA_JANELA_24H:
                print("Mande um 'oi' do seu celular para o número de teste e rode o comando de novo.")
            return
        print(f"OK  balão {n}/{len(baloes)} enviado")
        time.sleep(PAUSA_ENTRE_BALOES)


if __name__ == "__main__":
    main()
