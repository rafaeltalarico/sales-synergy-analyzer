"""Envio de mensagens pela WhatsApp Cloud API (Meta).

Variáveis no .env: WHATSAPP_TOKEN e WHATSAPP_PHONE_NUMBER_ID (tela "Configuração da API" do app na Meta).
"""
import json
import os
import urllib.error
import urllib.request

from dotenv import load_dotenv

load_dotenv()

API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v23.0")


FORA_DA_JANELA_24H = 131047  # código da Meta: cliente não mandou mensagem nas últimas 24h


class ErroWhatsApp(Exception):
    def __init__(self, codigo, mensagem):
        super().__init__(f"erro {codigo}: {mensagem}")
        self.codigo = codigo


def enviar_texto(telefone, texto):
    """telefone: só dígitos, com DDI e DDD (ex.: 5585999999999)."""
    url = f"https://graph.facebook.com/{API_VERSION}/{os.environ['WHATSAPP_PHONE_NUMBER_ID']}/messages"
    corpo = {"messaging_product": "whatsapp", "to": telefone, "type": "text", "text": {"body": texto}}
    requisicao = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {os.environ['WHATSAPP_TOKEN']}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=15) as resposta:
            return json.load(resposta)
    except urllib.error.HTTPError as erro:
        detalhe = json.loads(erro.read() or b"{}").get("error", {})
        raise ErroWhatsApp(detalhe.get("code", erro.code), detalhe.get("message", erro.reason)) from None
