"""Envia para aprovação da Meta o modelo de mensagem do cross-sell das 20h (rodar uma vez).

Uso, na raiz do projeto (precisa de WHATSAPP_WABA_ID no .env):
    python -m backend.scripts.criar_modelo_crosssell
"""
from backend.whatsapp import modelo_crosssell as modelo
from backend.whatsapp.client import ErroWhatsApp, criar_modelo

EXEMPLO_PAR = "QUEIJO MANTEIGA KG + PAO TABELA 1 KG: 115 tickets, 76%"


def main():
    exemplo_corpo = []
    for tickets in ("58", "960", "3868"):
        exemplo_corpo += [tickets, EXEMPLO_PAR, "TAPIOCA 230G + PAO TABELA 1 KG: 65 tickets, 47%", modelo.SEM_PAR]
    try:
        resposta = criar_modelo(modelo.NOME, modelo.IDIOMA, "UTILITY", modelo.CORPO, exemplo_corpo)
    except ErroWhatsApp as erro:
        raise SystemExit(f"A Meta recusou o modelo - {erro}")
    print(f"Modelo enviado: id {resposta.get('id')}, status {resposta.get('status')}, categoria {resposta.get('category')}")


if __name__ == "__main__":
    main()
