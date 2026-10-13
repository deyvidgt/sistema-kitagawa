# -*- coding: utf-8 -*-
"""Testes para utils/aprovacao.py — fluxo de aprovação RH."""
import json
import sqlite3
import sys
from contextlib import contextmanager

import pytest
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE solicitacoes_aprovacao (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo         TEXT    NOT NULL,
            funcionario  TEXT    NOT NULL,
            gestor       TEXT,
            status       TEXT    NOT NULL DEFAULT 'pendente',
            dados_json   TEXT    DEFAULT '{}',
            observacao   TEXT    DEFAULT '',
            criado_em    TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
            resolvido_em TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_aprov_status     ON solicitacoes_aprovacao (status);
        CREATE INDEX IF NOT EXISTS idx_aprov_funcionario ON solicitacoes_aprovacao (funcionario);
        CREATE INDEX IF NOT EXISTS idx_aprov_gestor     ON solicitacoes_aprovacao (gestor);
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def _patch_conn(monkeypatch, mem_conn):
    @contextmanager
    def _fake():
        yield mem_conn

    import aprovacao as _m
    monkeypatch.setattr(_m, "get_connection", _fake)
    monkeypatch.setattr(_m, "_audit", None)
    monkeypatch.setattr("utils.webhooks.disparar", lambda *a, **k: 0)


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_tipos_nao_vazio(self):
        from aprovacao import _TIPOS
        assert len(_TIPOS) >= 4

    def test_status_label_cobre_ciclo(self):
        from aprovacao import _STATUS_LABEL
        assert "pendente" in _STATUS_LABEL
        assert "aprovado"  in _STATUS_LABEL
        assert "rejeitado" in _STATUS_LABEL

    def test_tipos_contem_ferias(self):
        from aprovacao import _TIPOS
        assert "ferias" in _TIPOS

    def test_tipos_contem_hora_extra(self):
        from aprovacao import _TIPOS
        assert "hora_extra" in _TIPOS


# ═══════════════════════════════════════════════════════════════════════════════
# criar_solicitacao
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarSolicitacao:
    def test_retorna_id_positivo(self, mem_conn, _patch_conn):
        from aprovacao import criar_solicitacao
        id_ = criar_solicitacao("ferias", "João Silva", {"inicio": "2026-07-01"})
        assert isinstance(id_, int)
        assert id_ > 0

    def test_registro_no_banco(self, mem_conn, _patch_conn):
        from aprovacao import criar_solicitacao
        criar_solicitacao("hora_extra", "Maria Costa", {"horas": 2})
        row = mem_conn.execute("SELECT * FROM solicitacoes_aprovacao").fetchone()
        assert row is not None

    def test_status_inicial_pendente(self, mem_conn, _patch_conn):
        from aprovacao import criar_solicitacao
        criar_solicitacao("abono_falta", "Pedro", {})
        row = mem_conn.execute(
            "SELECT status FROM solicitacoes_aprovacao WHERE funcionario='Pedro'"
        ).fetchone()
        assert row[0] == "pendente"

    def test_dados_json_persistido(self, mem_conn, _patch_conn):
        from aprovacao import criar_solicitacao
        dados = {"inicio": "2026-08-01", "dias": 15}
        criar_solicitacao("ferias", "Ana", dados)
        row = mem_conn.execute("SELECT dados_json FROM solicitacoes_aprovacao").fetchone()
        assert json.loads(row[0])["dias"] == 15

    def test_gestor_opcional(self, mem_conn, _patch_conn):
        from aprovacao import criar_solicitacao
        id_ = criar_solicitacao("troca_escala", "Carlos", {}, gestor=None)
        assert id_ > 0

    def test_com_gestor_salvo(self, mem_conn, _patch_conn):
        from aprovacao import criar_solicitacao
        criar_solicitacao("ferias", "Lucia", {}, gestor="Gestora Maria")
        row = mem_conn.execute("SELECT gestor FROM solicitacoes_aprovacao").fetchone()
        assert row[0] == "Gestora Maria"


# ═══════════════════════════════════════════════════════════════════════════════
# listar_solicitacoes
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarSolicitacoes:
    def _inserir(self, conn, tipo="ferias", func="Func", status="pendente"):
        conn.execute(
            "INSERT INTO solicitacoes_aprovacao (tipo, funcionario, status) VALUES (?,?,?)",
            (tipo, func, status)
        )
        conn.commit()

    def test_vazio_retorna_df_vazio(self, mem_conn, _patch_conn):
        from aprovacao import listar_solicitacoes
        df = listar_solicitacoes()
        assert df.empty

    def test_retorna_todos_sem_filtro(self, mem_conn, _patch_conn):
        from aprovacao import listar_solicitacoes
        self._inserir(mem_conn, "ferias", "A")
        self._inserir(mem_conn, "hora_extra", "B")
        df = listar_solicitacoes()
        assert len(df) == 2

    def test_filtro_status(self, mem_conn, _patch_conn):
        from aprovacao import listar_solicitacoes
        self._inserir(mem_conn, "ferias", "A", "pendente")
        self._inserir(mem_conn, "ferias", "B", "aprovado")
        df = listar_solicitacoes(status="pendente")
        assert len(df) == 1
        assert df.iloc[0]["funcionario"] == "A"

    def test_filtro_funcionario(self, mem_conn, _patch_conn):
        from aprovacao import listar_solicitacoes
        self._inserir(mem_conn, "ferias", "X")
        self._inserir(mem_conn, "ferias", "Y")
        df = listar_solicitacoes(funcionario="X")
        assert len(df) == 1

    def test_filtro_tipo(self, mem_conn, _patch_conn):
        from aprovacao import listar_solicitacoes
        self._inserir(mem_conn, "ferias", "A")
        self._inserir(mem_conn, "hora_extra", "B")
        df = listar_solicitacoes(tipo="hora_extra")
        assert len(df) == 1
        assert df.iloc[0]["funcionario"] == "B"


# ═══════════════════════════════════════════════════════════════════════════════
# resolver_solicitacao
# ═══════════════════════════════════════════════════════════════════════════════

class TestResolverSolicitacao:
    def _inserir(self, conn):
        cur = conn.execute(
            "INSERT INTO solicitacoes_aprovacao (tipo, funcionario, status) VALUES ('ferias','Func','pendente')"
        )
        conn.commit()
        return cur.lastrowid

    def test_aprovar_retorna_true(self, mem_conn, _patch_conn):
        from aprovacao import resolver_solicitacao
        id_ = self._inserir(mem_conn)
        assert resolver_solicitacao(id_, "aprovado") is True

    def test_rejeitar_retorna_true(self, mem_conn, _patch_conn):
        from aprovacao import resolver_solicitacao
        id_ = self._inserir(mem_conn)
        assert resolver_solicitacao(id_, "rejeitado") is True

    def test_status_invalido_retorna_false(self, _patch_conn):
        from aprovacao import resolver_solicitacao
        assert resolver_solicitacao(1, "invalido") is False

    def test_status_atualizado_no_banco(self, mem_conn, _patch_conn):
        from aprovacao import resolver_solicitacao
        id_ = self._inserir(mem_conn)
        resolver_solicitacao(id_, "aprovado", "OK")
        row = mem_conn.execute(
            "SELECT status, observacao FROM solicitacoes_aprovacao WHERE id=?", (id_,)
        ).fetchone()
        assert row[0] == "aprovado"
        assert row[1] == "OK"

    def test_ja_aprovado_nao_regride(self, mem_conn, _patch_conn):
        from aprovacao import resolver_solicitacao
        id_ = self._inserir(mem_conn)
        resolver_solicitacao(id_, "aprovado")
        # Tenta rejeitar após já aprovado — WHERE status='pendente' não casa
        resolver_solicitacao(id_, "rejeitado")
        row = mem_conn.execute(
            "SELECT status FROM solicitacoes_aprovacao WHERE id=?", (id_,)
        ).fetchone()
        assert row[0] == "aprovado"


# ═══════════════════════════════════════════════════════════════════════════════
# _contar_pendentes
# ═══════════════════════════════════════════════════════════════════════════════

class TestContarPendentes:
    def test_zero_quando_vazio(self, mem_conn, _patch_conn):
        from aprovacao import _contar_pendentes
        assert _contar_pendentes() == 0

    def test_conta_apenas_pendentes(self, mem_conn, _patch_conn):
        from aprovacao import _contar_pendentes
        mem_conn.executemany(
            "INSERT INTO solicitacoes_aprovacao (tipo, funcionario, status) VALUES ('ferias',?,?)",
            [("A", "pendente"), ("B", "aprovado"), ("C", "pendente")]
        )
        mem_conn.commit()
        assert _contar_pendentes() == 2


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════

class TestSmoke:
    def test_aba_existe_e_callable(self):
        from aprovacao import aba_aprovacoes
        assert callable(aba_aprovacoes)
