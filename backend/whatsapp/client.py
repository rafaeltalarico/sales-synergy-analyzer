"""Envio de mensagens pela WhatsApp Cloud API (Meta).

Variáveis no .env: WHATSAPP_TOKEN e WHATSAPP_PHONE_NUMBER_ID; WHATSAPP_WABA_ID só para criar modelos.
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


def _post(caminho, corpo):
    requisicao = urllib.request.Request(
        f"https://graph.facebook.com/{API_VERSION}/{caminho}",
        data=json.dumps(corpo).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {os.environ['WHATSAPP_TOKEN']}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=15) as resposta:
            return json.load(resposta)
    except urllib.error.HTTPError as erro:
        detalhe = json.loads(erro.read() or b"{}").get("error", {})
        mensagem = detalhe.get("error_user_msg") or detalhe.get("message", erro.reason)
        raise ErroWhatsApp(detalhe.get("code", erro.code), mensagem) from None


def _mensagem(telefone, tipo, conteudo):
    """telefone: só dígitos, com DDI e DDD (ex.: 5585999999999)."""
    corpo = {"messaging_product": "whatsapp", "to": telefone, "type": tipo, tipo: conteudo}
    return _post(f"{os.environ['WHATSAPP_PHONE_NUMBER_ID']}/messages", corpo)


def _campos(valores):
    return [{"type": "text", "text": v} for v in valores]


def enviar_texto(telefone, texto):
    return _mensagem(telefone, "text", {"body": texto})


def enviar_modelo(telefone, nome, idioma, cabecalho, corpo):
    """Modelo aprovado na Meta: entrega mesmo fora da janela de 24h."""
    return _mensagem(telefone, "template", {
        "name": nome,
        "language": {"code": idioma},
        "components": [
            {"type": "header", "parameters": _campos(cabecalho)},
            {"type": "body", "parameters": _campos(corpo)},
        ],
    })


def criar_modelo(nome, idioma, categoria, cabecalho, corpo, exemplo_cabecalho, exemplo_corpo):
    """Envia o modelo para aprovação da Meta (a resposta traz id e status)."""
    return _post(f"{os.environ['WHATSAPP_WABA_ID']}/message_templates", {
        "name": nome,
        "language": idioma,
        "category": categoria,
        "components": [
            {"type": "HEADER", "format": "TEXT", "text": cabecalho, "example": {"header_text": exemplo_cabecalho}},
            {"type": "BODY", "text": corpo, "example": {"body_text": [exemplo_corpo]}},
        ],
    })
