# -*- coding: utf-8 -*-
"""
test_migracao_turso.py — testes dos scripts de migração/backup do Turso.

Os scripts migrar_para_turso.py (sobe local → Turso) e baixar_do_turso.py
(baixa Turso → arquivo local) têm helpers que operam sobre QUALQUER conexão
DB-API. Aqui usamos dois bancos sqlite (origem + destino) para exercitar a
lógica de schema/contagem/cópia sem tocar na rede nem no libsql.
"""
import sqlite3

import pytest

import migrar_para_turso as MIG
import baixar_do_turso as BAI


def _origem() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.executescript(
        """
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, salario REAL);
        CREATE INDEX idx_func_nome ON funcionarios(nome);
        INSERT INTO funcionarios (nome, salario) VALUES ('Ana', 1000.0), ('Bruno', 2000.0);
        CREATE TABLE vazia (id INTEGER PRIMARY KEY, x TEXT);
        """
    )
    c.commit()
    return c


# ── migrar_para_turso.py ──────────────────────────────────────────────────────

class TestMigrarParaTurso:
    def test_objetos_schema_agrupa_por_tipo(self):
        schema = MIG._objetos_schema(_origem())
        tabelas = [n for n, _ in schema["table"]]
        indices = [n for n, _ in schema["index"]]
        assert "funcionarios" in tabelas and "vazia" in tabelas
        assert "idx_func_nome" in indices

    def test_contar_linhas(self):
        src = _origem()
        assert MIG._contar(src, "funcionarios") == 2
        assert MIG._contar(src, "vazia") == 0
        assert MIG._contar(src, "inexistente") == 0

    def test_copiar_tabela_copia_linhas(self):
        src = _origem()
        dst = sqlite3.connect(":memory:")
        dst.execute("CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, salario REAL)")
        origem, copiadas = MIG._copiar_tabela(src, dst, "funcionarios", dry=False)
        assert (origem, copiadas) == (2, 2)
        assert dst.execute("SELECT COUNT(*) FROM funcionarios").fetchone()[0] == 2
        assert {r[0] for r in dst.execute("SELECT nome FROM funcionarios")} == {"Ana", "Bruno"}

    def test_copiar_tabela_dry_run_nao_escreve(self):
        src = _origem()
        dst = sqlite3.connect(":memory:")
        dst.execute("CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, salario REAL)")
        origem, copiadas = MIG._copiar_tabela(src, dst, "funcionarios", dry=True)
        assert origem == 2 and copiadas == 0
        assert dst.execute("SELECT COUNT(*) FROM funcionarios").fetchone()[0] == 0

    def test_executemany_com_fallback(self):
        dst = sqlite3.connect(":memory:")
        dst.execute("CREATE TABLE t (a INTEGER, b TEXT)")
        MIG._executemany(dst, "INSERT INTO t (a, b) VALUES (?, ?)", [(1, "x"), (2, "y")])
        assert dst.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 2


# ── baixar_do_turso.py ────────────────────────────────────────────────────────

class TestBaixarDoTurso:
    def test_objetos_schema(self):
        schema = BAI.objetos_schema(_origem())
        assert "funcionarios" in [n for n, _ in schema["table"]]
        assert "idx_func_nome" in [n for n, _ in schema["index"]]

    def test_contar_turso(self):
        src = _origem()
        assert BAI.contar_turso(src, "funcionarios") == 2
        assert BAI.contar_turso(src, "inexistente") == 0

    def test_ler_tabela_retorna_colunas_e_linhas(self):
        cols, rows = BAI.ler_tabela(_origem(), "funcionarios")
        assert cols == ["id", "nome", "salario"]
        assert len(rows) == 2
        assert {r[1] for r in rows} == {"Ana", "Bruno"}

    def test_ler_tabela_vazia(self):
        cols, rows = BAI.ler_tabela(_origem(), "vazia")
        assert cols == ["id", "x"]
        assert rows == []


# ── integração: migrar → baixar preserva os dados ─────────────────────────────

class TestRoundTrip:
    def test_migrar_depois_baixar_preserva_linhas(self):
        """Simula subir para o 'Turso' (sqlite) e depois baixar de volta."""
        origem = _origem()
        turso = sqlite3.connect(":memory:")  # faz o papel do Turso

        # sobe: recria schema no 'turso' e copia dados (como migrar_para_turso)
        schema = MIG._objetos_schema(origem)
        for _nome, sql in schema["table"]:
            turso.execute(sql)
        for tabela in [n for n, _ in schema["table"]]:
            MIG._copiar_tabela(origem, turso, tabela, dry=False)
        turso.commit()

        # baixa: lê do 'turso' o que subimos
        assert BAI.contar_turso(turso, "funcionarios") == 2
        cols, rows = BAI.ler_tabela(turso, "funcionarios")
        assert {r[1] for r in rows} == {"Ana", "Bruno"}
