"""Exporta uma cópia das tabelas do mock (CSV compactado) para testes fora do Render.

O CPF é trocado por um código anônimo: o mesmo cliente mantém o mesmo código dentro do
arquivo, mas não é possível voltar ao CPF (o "sal" é aleatório e não é salvo).

Uso, na raiz do projeto (mesmo .env do backend):
    python -m backend.scripts.exportar_mock
Gera o arquivo exportacao_mock.zip na raiz do projeto.
"""
import io
import secrets
import zipfile
from pathlib import Path

from psycopg2 import sql

from backend.scripts.aplicar_piloto import conectar

TABELAS = ["produto", "compra", "itens_compra", "estoque"]
COLUNAS_ANONIMIZADAS = {"cpf"}
DESTINO = Path("exportacao_mock.zip")

ESQUEMA = """
    SELECT table_name, column_name, data_type, is_nullable, ordinal_position
    FROM information_schema.columns
    WHERE table_schema = 'public'
    ORDER BY table_name, ordinal_position
"""
CHAVES = """
    SELECT tc.table_name, tc.constraint_type, kcu.column_name,
           ccu.table_name AS tabela_referenciada, ccu.column_name AS coluna_referenciada
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu
      ON kcu.constraint_name = tc.constraint_name AND kcu.table_schema = tc.table_schema
    LEFT JOIN information_schema.constraint_column_usage ccu
      ON tc.constraint_type = 'FOREIGN KEY' AND ccu.constraint_name = tc.constraint_name
    WHERE tc.table_schema = 'public' AND tc.constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY')
    ORDER BY tc.table_name, tc.constraint_type
"""


def copiar_csv(cur, consulta):
    buffer = io.StringIO()
    cur.copy_expert(sql.SQL("COPY ({}) TO STDOUT WITH CSV HEADER").format(consulta), buffer)
    return buffer.getvalue()


def consulta_tabela(cur, tabela, sal):
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position",
        (tabela,),
    )
    colunas = [
        sql.SQL("md5({} || {}::text) AS {}").format(sql.Literal(sal), sql.Identifier(c), sql.Identifier(c))
        if c in COLUNAS_ANONIMIZADAS
        else sql.Identifier(c)
        for c in (linha["column_name"] for linha in cur.fetchall())
    ]
    return sql.SQL("SELECT {} FROM {}").format(sql.SQL(", ").join(colunas), sql.Identifier(tabela))


def main():
    sal = secrets.token_hex(16)
    conn = conectar()
    try:
        with conn.cursor() as cur, zipfile.ZipFile(DESTINO, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("_esquema.csv", copiar_csv(cur, sql.SQL(ESQUEMA)))
            zf.writestr("_chaves.csv", copiar_csv(cur, sql.SQL(CHAVES)))
            for tabela in TABELAS:
                conteudo = copiar_csv(cur, consulta_tabela(cur, tabela, sal))
                zf.writestr(f"{tabela}.csv", conteudo)
                print(f"OK  {tabela}: {conteudo.count(chr(10)) - 1} linhas")
    finally:
        conn.close()
    print(f"\nArquivo gerado: {DESTINO.resolve()}")


if __name__ == "__main__":
    main()
