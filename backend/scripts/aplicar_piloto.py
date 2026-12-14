"""Piloto WhatsApp · Etapa 1.

Cria as tabelas de abastecimento, carrega os dados do mock e mostra as consultas de verificação.
Usa as mesmas variáveis DB_* do backend (arquivo .env).

Uso, na raiz do projeto:
    python -m backend.scripts.aplicar_piloto               # cria tabelas + carga + verificação
    python -m backend.scripts.aplicar_piloto --verificar   # só a verificação
"""
import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import RealDictCursor

SQL_DIR = Path(__file__).resolve().parent.parent / "sql" / "piloto_whatsapp"
SCRIPTS = ["001_tabelas.sql", "002_carga_mock.sql", "003_ajuste_ruptura_mock.sql"]
VERIFICACAO = "004_verificacao.sql"
MARCADOR = "-- @consulta:"


def conectar():
    load_dotenv()
    return psycopg2.connect(
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        database=os.getenv("DB_NAME"),
        sslmode=os.getenv("DB_SSLMODE", "require"),
        cursor_factory=RealDictCursor,
    )


def consultas_de_verificacao():
    """Separa o arquivo de verificação em (título, sql) pelo marcador '-- @consulta:'."""
    blocos = (SQL_DIR / VERIFICACAO).read_text(encoding="utf-8").split(MARCADOR)[1:]
    for bloco in blocos:
        titulo, _, sql = bloco.partition("\n")
        yield titulo.strip(), sql


def imprimir(titulo, linhas):
    print(f"\n=== {titulo} ({len(linhas)}) ===")
    if not linhas:
        print("(nenhum resultado)")
        return
    colunas = list(linhas[0].keys())
    larguras = [max(len(c), *(len(str(l[c])) for l in linhas)) for c in colunas]
    print("  ".join(c.ljust(w) for c, w in zip(colunas, larguras)))
    for linha in linhas:
        print("  ".join(str(linha[c]).ljust(w) for c, w in zip(colunas, larguras)))


def main():
    so_verificar = "--verificar" in sys.argv
    conn = conectar()
    try:
        with conn, conn.cursor() as cur:  # uma transação: se algo falhar, nada é gravado
            if not so_verificar:
                for nome in SCRIPTS:
                    cur.execute((SQL_DIR / nome).read_text(encoding="utf-8"))
                    print(f"OK  {nome}")
            for titulo, sql in consultas_de_verificacao():
                cur.execute(sql)
                imprimir(titulo, cur.fetchall())
    finally:
        conn.close()


if __name__ == "__main__":
    main()
