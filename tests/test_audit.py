# -*- coding: utf-8 -*-
"""tests/test_audit.py — Testes para utils/audit.py"""
import pytest
import sqlite3
import json
from unittest.mock import patch, MagicMock


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE historico_alteracoes (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        tabela          TEXT,
        registro_id     INTEGER,
        acao            TEXT,
        usuario         TEXT,
        dados_antigos   TEXT,
        dados_novos     TEXT,
        timestamp       TEXT,
        maquina         TEXT
    )""")
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def audit_com_conn(mem_conn):
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=mem_conn)
    ctx.__exit__  = MagicMock(return_value=False)
    with patch("utils.audit.get_connection", return_value=ctx), \
         patch("utils.audit.AuditLog._garantir_coluna_maquina", return_value=None):
        from utils.audit import AuditLog
        yield AuditLog(), mem_conn


# ── registrar_alteracao ────────────────────────────────────────────────────

class TestRegistrarAlteracao:

    def test_retorna_true_em_sucesso(self, audit_com_conn):
        audit, _ = audit_com_conn
        ok = audit.registrar_alteracao("funcionarios", 1, "UPDATE", usuario="teste")
        assert ok is True

    def test_grava_no_banco(self, audit_com_conn):
        audit, conn = audit_com_conn
        audit.registrar_alteracao("funcionarios", 42, "INSERT", usuario="admin",
                                  dados_depois={"nome": "João"})
        rows = conn.execute("SELECT * FROM historico_alteracoes").fetchall()
        assert len(rows) == 1
        assert rows[0][1] == "funcionarios"
        assert rows[0][3] == "INSERT"

    def test_operacao_normalizada_para_maiuscula(self, audit_com_conn):
        audit, conn = audit_com_conn
        audit.registrar_alteracao("registros", 1, "update", usuario="op")
        row = conn.execute("SELECT acao FROM historico_alteracoes").fetchone()
        assert row[0] == "UPDATE"

    def test_usuario_incluido_no_registro(self, audit_com_conn):
        audit, conn = audit_com_conn
        audit.registrar_alteracao("escala", 5, "DELETE", usuario="gestor1")
        row = conn.execute("SELECT usuario FROM historico_alteracoes").fetchone()
        assert "gestor1" in row[0]

    def test_falha_no_banco_retorna_false(self):
        ctx = MagicMock()
        ctx.__enter__ = MagicMock(side_effect=Exception("DB offline"))
        ctx.__exit__  = MagicMock(return_value=False)
        with patch("utils.audit.get_connection", return_value=ctx):
            from utils.audit import AuditLog
            ok = AuditLog().registrar_alteracao("t", 1, "INSERT", usuario="u")
        assert ok is False


# ── atalhos semânticos ────────────────────────────────────────────────────

class TestAtalhos:

    def test_registrar_criacao(self, audit_com_conn):
        audit, conn = audit_com_conn
        ok = audit.registrar_criacao("funcionarios", 10,
                                     {"nome": "Maria"}, usuario="op")
        assert ok is True
        row = conn.execute("SELECT acao FROM historico_alteracoes").fetchone()
        assert row[0] == "INSERT"

    def test_registrar_edicao_dados_iguais_nao_salva(self, audit_com_conn):
        audit, conn = audit_com_conn
        dados = {"nome": "João", "salario": 2000}
        ok = audit.registrar_edicao("funcionarios", 1, dados, dados, usuario="op")
        assert ok is True  # retorna True mas não salva
        rows = conn.execute("SELECT COUNT(*) FROM historico_alteracoes").fetchone()
        assert rows[0] == 0  # nada foi gravado

    def test_registrar_edicao_dados_diferentes_salva(self, audit_com_conn):
        audit, conn = audit_com_conn
        audit.registrar_edicao(
            "funcionarios", 1,
            {"salario": 2000}, {"salario": 2500}, usuario="op"
        )
        rows = conn.execute("SELECT COUNT(*) FROM historico_alteracoes").fetchone()
        assert rows[0] == 1

    def test_registrar_exclusao(self, audit_com_conn):
        audit, conn = audit_com_conn
        ok = audit.registrar_exclusao("funcionarios", 99,
                                      {"nome": "Ana"}, usuario="admin")
        assert ok is True
        row = conn.execute("SELECT acao FROM historico_alteracoes").fetchone()
        assert row[0] == "DELETE"

    def test_registrar_evento(self, audit_com_conn):
        audit, conn = audit_com_conn
        ok = audit.registrar_evento("EXPORT", "Exportou relatório mensal", usuario="op")
        assert ok is True
        row = conn.execute("SELECT tabela FROM historico_alteracoes").fetchone()
        assert row[0] == "sistema"


# ── consultar ─────────────────────────────────────────────────────────────

class TestConsultar:

    def test_retorna_dataframe(self, audit_com_conn):
        import pandas as pd
        audit, _ = audit_com_conn
        df = audit.consultar()
        assert isinstance(df, pd.DataFrame)

    def test_filtro_por_tabela(self, audit_com_conn):
        import pandas as pd
        audit, conn = audit_com_conn
        audit.registrar_alteracao("funcionarios", 1, "INSERT", usuario="op")
        audit.registrar_alteracao("escala", 2, "UPDATE", usuario="op")
        df = audit.consultar(tabela="funcionarios")
        assert len(df) == 1
        assert df.iloc[0]["tabela"] == "funcionarios"

    def test_filtro_por_operacao(self, audit_com_conn):
        audit, _ = audit_com_conn
        audit.registrar_alteracao("funcionarios", 1, "INSERT", usuario="op")
        audit.registrar_alteracao("funcionarios", 2, "DELETE", usuario="op")
        df = audit.consultar(operacao="INSERT")
        assert len(df) == 1

    def test_retorna_vazio_sem_registros(self, audit_com_conn):
        audit, _ = audit_com_conn
        df = audit.consultar(tabela="tabela_inexistente")
        assert len(df) == 0

    def test_limite_respeitado(self, audit_com_conn):
        audit, _ = audit_com_conn
        for i in range(10):
            audit.registrar_alteracao("t", i, "INSERT", usuario="op")
        df = audit.consultar(limite=3)
        assert len(df) <= 3
