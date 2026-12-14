"""Piloto WhatsApp: prepara o banco e mostra o alerta diário que seria enviado.

Cria as tabelas de abastecimento (backend/sql/piloto_whatsapp), gera o volume realista
do mock (backend/scripts/mock_realista.py) e mostra o alerta. Usa as variáveis DB_* do .env.

Uso, na raiz do projeto:
    python -m backend.scripts.aplicar_piloto               # prepara o banco + mostra o alerta
    python -m backend.scripts.aplicar_piloto --verificar   # só mostra o alerta
"""
import sys
from pathlib import Path

from backend.db import conectar
from backend.scripts import mock_realista
from backend.whatsapp.alertas import alertas_do_dia
from backend.whatsapp.mensagens import alerta_diario
from backend.whatsapp.rotas import SEPARADOR_BALOES

SQL_DIR = Path(__file__).resolve().parent.parent / "sql" / "piloto_whatsapp"
SCRIPTS = ["001_tabelas.sql", "002_carga_mock.sql"]


def main():
    so_verificar = "--verificar" in sys.argv
    conn = conectar()
    try:
        with conn, conn.cursor() as cur:  # uma transação: se algo falhar, nada é gravado
            if not so_verificar:
                for nome in SCRIPTS:
                    cur.execute((SQL_DIR / nome).read_text(encoding="utf-8"))
                    print(f"OK  {nome}")
                gerado = mock_realista.gerar(cur)
                print(f"OK  volume realista: {gerado['compras']} cupons, {gerado['itens']} itens, "
                      f"{gerado['pedidos']} pedidos, {gerado['lotes']} lotes (volume x{gerado['fator']:.0f})")
            alertas = alertas_do_dia(cur)
    finally:
        conn.close()
    print(f"\nAlerta diário (referência: {alertas['data_referencia']:%d/%m/%Y})\n")
    print(SEPARADOR_BALOES.join(alerta_diario(alertas)))


if __name__ == "__main__":
    main()
