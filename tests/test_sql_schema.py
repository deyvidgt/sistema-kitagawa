# -*- coding: utf-8 -*-
"""
test_sql_schema.py
==================
Compila (EXPLAIN) todo SQL literal de utils/ e abas/ contra o schema montado
pelas migrações + os CREATE TABLE / ALTER TABLE dos módulos.

Pega o tipo de bug que os try/except escondem: consulta numa coluna ou tabela
que não existe (ex.: `banco_horas.saldo_horas`, `historico_salarial.funcionario`)
— a tela simplesmente fica vazia, sem erro nenhum.
"""
import ast
import re
import sqlite3
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

_SQL = re.compile(r"(?is)^(SELECT|INSERT|UPDATE|DELETE|CREATE TABLE|ALTER TABLE)\b")
_DDL = re.compile(r"(?i)^(CREATE|ALTER)")

# Consultas que de propósito tentam alternativas (protegidas por checagem de
# tabela/coluna existente) ou que dependem de schema antigo/ausente com fallback.
_PERMITIDOS = {
    ("utils/ppp.py", "no such table"),          # tenta vários nomes de tabela de ASO/EPI/riscos
    ("utils/migrations.py", "no such column"),  # migração 2.6: só roda se a coluna antiga existir
    ("utils/db.py", "no such column: alm_"),    # cópia das colunas legadas alm_ida/alm_ret
    ("utils/previsao_folha.py", "no such column: competencia"),        # fallback: salários × 1.30
    ("utils/relatorio_executivo.py", "no such column: total_bruto"),  # fallback: soma de salários
}


def _literais_sql():
    for pasta in ("utils", "abas"):
        for arq in sorted((RAIZ / pasta).glob("*.py")):
            rel = f"{pasta}/{arq.name}"
            for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
                if isinstance(no, ast.Constant) and isinstance(no.value, str):
                    sql = no.value.strip()
                    if _SQL.match(sql) and "{" not in sql:
                        yield rel, no.lineno, sql


def _montar_banco(caminho, monkeypatch):
    """Schema real: init_db + migrações num arquivo temporário (nunca o Turso)."""
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    import utils.db_core as db_core
    import utils.migrations as migrations
    from config import Config
    monkeypatch.setattr(db_core, "_obter_db_path", lambda: str(caminho))
    monkeypatch.setattr(Config.db, "get_db_path", staticmethod(lambda: caminho))
    monkeypatch.setattr(migrations, "_migracoes_executadas", False)
    from utils.db import init_db, migrar_banco
    init_db()
    migrar_banco()
    migrations.inicializar_banco_otimizado()


def test_todo_sql_compila_contra_o_schema(tmp_path, monkeypatch):
    literais = list(_literais_sql())
    caminho = tmp_path / "schema.db"
    _montar_banco(caminho, monkeypatch)
    conn = sqlite3.connect(str(caminho))
    # Tabelas que os módulos criam ao carregar (ex.: historico_salarial) — e as que
    # dependem de outras (FK/ALTER): repete até estabilizar.
    for _ in range(3):
        for _rel, _ln, sql in literais:
            if _DDL.match(sql):
                try:
                    conn.executescript(sql)
                except sqlite3.Error:
                    pass

    erros = []
    for rel, ln, sql in literais:
        if _DDL.match(sql):
            continue
        try:
            conn.execute("EXPLAIN " + sql)
        except sqlite3.ProgrammingError:
            pass  # número de parâmetros — irrelevante aqui
        except sqlite3.Error as e:
            msg = str(e)
            if "no such" not in msg and "has no column" not in msg:
                continue  # SQL montado em partes (ex.: termina em WHERE) — não dá para compilar sozinho
            if any(rel == r and p in msg for r, p in _PERMITIDOS):
                continue
            erros.append(f"{rel}:{ln} — {msg}")
    assert not erros, "SQL com coluna/tabela inexistente:\n" + "\n".join(erros)
