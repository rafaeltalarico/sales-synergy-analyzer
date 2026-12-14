"""Rotas do piloto WhatsApp."""
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from backend.db import conectar
from backend.whatsapp.alertas import alertas_do_dia
from backend.whatsapp.mensagens import alerta_diario

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])

SEPARADOR_BALOES = "\n\n────────────\n\n"


def gerar_alerta_diario(nome=None):
    conn = conectar()
    try:
        with conn.cursor() as cur:
            return alerta_diario(alertas_do_dia(cur), nome)
    finally:
        conn.close()


@router.get("/preview", response_class=PlainTextResponse)
def preview_alerta_diario(nome: Optional[str] = None):
    """Mostra o alerta diário como texto, um balão por bloco, sem enviar nada."""
    return SEPARADOR_BALOES.join(gerar_alerta_diario(nome))
