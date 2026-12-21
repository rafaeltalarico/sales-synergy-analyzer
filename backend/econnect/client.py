"""Leitura das vendas no sistema E-Connect do cliente (coleção Postman enviada pela empresa de tecnologia).

Variáveis no .env: ECONNECT_USUARIO, ECONNECT_SENHA e ECONNECT_EMPRESA_ID.
ECONNECT_URL_LOGIN e ECONNECT_URL_VENDAS só se o endereço mudar.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from dotenv import load_dotenv

load_dotenv()

URL_LOGIN = os.getenv("ECONNECT_URL_LOGIN", "https://next.e-connectserver.info:5105")
URL_VENDAS = os.getenv("ECONNECT_URL_VENDAS", "https://next.e-connectserver.info:5110")


class ErroEConnect(Exception):
    pass


def _requisitar(requisicao):
    try:
        with urllib.request.urlopen(requisicao, timeout=60) as resposta:
            return json.load(resposta)
    except urllib.error.HTTPError as erro:
        raise ErroEConnect(f"HTTP {erro.code} em {requisicao.full_url.split('?')[0]}: {erro.read()[:300]!r}") from None


def login():
    corpo = {"username": os.environ["ECONNECT_USUARIO"], "password": os.environ["ECONNECT_SENHA"], "remember": False}
    resposta = _requisitar(urllib.request.Request(
        f"{URL_LOGIN}/api/Login/login",
        data=json.dumps(corpo).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    ))
    token = (resposta.get("Result") or {}).get("Token")
    if resposta.get("Status") != "OK" or not token:
        raise ErroEConnect(f"login recusado: {resposta.get('Status')} - {resposta.get('Message')}")
    return token


def itens_venda(token, data_inicial, data_final):
    """Itens vendidos no período (o E-Connect aceita no máximo 1 mês por consulta)."""
    params = urllib.parse.urlencode({
        "empresaId": os.environ["ECONNECT_EMPRESA_ID"],
        "dataInicial": data_inicial.isoformat(),
        "dataFinal": data_final.isoformat(),
    })
    # Apesar do "Basic", é o token literal do login (não é usuário:senha em base64).
    return _requisitar(urllib.request.Request(
        f"{URL_VENDAS}/api/Vendas/ItensVendas?{params}",
        headers={"Authorization": f"Basic {token}"},
    ))
