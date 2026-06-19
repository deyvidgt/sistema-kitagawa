# -*- coding: utf-8 -*-
"""Testes para utils/uniformes.py — catálogo e entregas de uniformes."""
import sys
import sqlite3
import pytest
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock, patch


# ── mock streamlit ─────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ── banco em memória ───────────────────────────────────────────────────────────
@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE catalogo_uniformes (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            nome            TEXT    NOT NULL,
            tipo            TEXT    NOT NULL DEFAULT 'Outros',
            descricao       TEXT    DEFAULT '',
            estoque         INTEGER DEFAULT 0,
            estoque_minimo  INTEGER DEFAULT 2,
            vida_util_meses INTEGER DEFAULT 6,
            ativo           INTEGER DEFAULT 1,
            created_at      TEXT    DEFAULT CURRENT_TIMESTAMP,
            updated_at      TEXT    DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE entrega_uniforme (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario     TEXT    NOT NULL,
            uniforme_id     INTEGER NOT NULL,
            tamanho         TEXT    DEFAULT '',
            quantidade      INTEGER DEFAULT 1,
            data_entrega    TEXT    NOT NULL,
            data_renovacao  TEXT    DEFAULT '',
            responsavel     TEXT    DEFAULT '',
            observacao      TEXT    DEFAULT '',
            devolvido       INTEGER DEFAULT 0,
            data_devolucao  TEXT    DEFAULT '',
            created_at      TEXT    DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def _patch_conn(monkeypatch, mem_conn):
    @contextmanager
    def _fake():
        yield mem_conn
    import uniformes as _m
    monkeypatch.setattr(_m, "get_connection", _fake)


# ═══════════════════════════════════════════════════════════════════════════════
# _fmt
# ═══════════════════════════════════════════════════════════════════════════════

class TestFmt:
    def _fmt(self, d):
        from uniformes import _fmt
        return _fmt(d)

    def test_iso_para_br(self):
        assert self._fmt("2025-06-15") == "15/06/2025"

    def test_vazio_retorna_traco(self):
        assert self._fmt("") == "—"

    def test_none_retorna_traco(self):
        assert self._fmt(None) == "—"

    def test_invalido_retorna_original(self):
        assert self._fmt("nao-e-data") == "nao-e-data"

    def test_com_hora(self):
        assert self._fmt("2025-01-20T10:00:00") == "20/01/2025"


# ═══════════════════════════════════════════════════════════════════════════════
# _renovacao
# ═══════════════════════════════════════════════════════════════════════════════

class TestRenovacao:
    def _renovacao(self, entrega, meses):
        from uniformes import _renovacao
        return _renovacao(entrega, meses)

    def test_soma_meses(self):
        resultado = self._renovacao("2025-01-01", 6)
        assert resultado != ""
        # 6 meses depois de 2025-01-01 = aprox 2025-07
        assert "2025-07" in resultado or "2025-06" in resultado

    def test_zero_meses_retorna_vazio(self):
        assert self._renovacao("2025-01-01", 0) == ""

    def test_vazia_retorna_vazio(self):
        assert self._renovacao("", 6) == ""

    def test_retorna_string(self):
        r = self._renovacao("2025-03-15", 3)
        assert isinstance(r, str)


# ═══════════════════════════════════════════════════════════════════════════════
# _criar_tabelas (idempotente)
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarTabelas:
    def test_idempotente(self, _patch_conn):
        from uniformes import _criar_tabelas
        _criar_tabelas()
        _criar_tabelas()  # não deve lançar

    def test_tabelas_existem(self, mem_conn, _patch_conn):
        from uniformes import _criar_tabelas
        _criar_tabelas()
        tabelas = {r[0] for r in mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        assert "catalogo_uniformes" in tabelas
        assert "entrega_uniforme" in tabelas


# ═══════════════════════════════════════════════════════════════════════════════
# Catálogo — CRUD
# ═══════════════════════════════════════════════════════════════════════════════

class TestCatalogo:
    def test_listar_vazio(self, mem_conn, _patch_conn):
        from uniformes import _listar_uniformes_ativos
        df = _listar_uniformes_ativos()
        assert df.empty

    def test_listar_apos_insert(self, mem_conn, _patch_conn):
        from uniformes import _listar_uniformes_ativos
        mem_conn.execute(
            "INSERT INTO catalogo_uniformes (nome, tipo, estoque) VALUES (?,?,?)",
            ("Camisa Polo", "Camisa / Camiseta", 10)
        )
        mem_conn.commit()
        df = _listar_uniformes_ativos()
        assert len(df) == 1
        assert df.iloc[0]["nome"] == "Camisa Polo"

    def test_inativo_nao_aparece(self, mem_conn, _patch_conn):
        from uniformes import _listar_uniformes_ativos
        mem_conn.execute(
            "INSERT INTO catalogo_uniformes (nome, tipo, ativo) VALUES (?,?,?)",
            ("Bota", "Bota / Sapato", 0)
        )
        mem_conn.commit()
        df = _listar_uniformes_ativos()
        assert df.empty

    def test_colunas_presentes(self, mem_conn, _patch_conn):
        from uniformes import _listar_uniformes_ativos
        mem_conn.execute(
            "INSERT INTO catalogo_uniformes (nome, tipo) VALUES (?,?)",
            ("Calça", "Calça / Bermuda")
        )
        mem_conn.commit()
        df = _listar_uniformes_ativos()
        for col in ("id", "nome", "tipo", "estoque", "estoque_minimo", "vida_util_meses"):
            assert col in df.columns


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes públicas
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_tipos_uniforme_nao_vazio(self):
        from uniformes import TIPOS_UNIFORME
        assert len(TIPOS_UNIFORME) > 0

    def test_tamanhos_nao_vazio(self):
        from uniformes import TAMANHOS
        assert "M" in TAMANHOS
        assert "G" in TAMANHOS

    def test_dias_alerta_positivo(self):
        from uniformes import DIAS_ALERTA_RENOVACAO
        assert DIAS_ALERTA_RENOVACAO > 0

    def test_vida_util_padrao_positivo(self):
        from uniformes import VIDA_UTIL_PADRAO_MESES
        assert VIDA_UTIL_PADRAO_MESES > 0


# ═══════════════════════════════════════════════════════════════════════════════
# aba_uniformes — smoke (importa + callable)
# ═══════════════════════════════════════════════════════════════════════════════

class TestSmokeAba:
    def test_aba_existe(self):
        import uniformes
        assert hasattr(uniformes, "aba_uniformes")

    def test_aba_callable(self):
        from uniformes import aba_uniformes
        assert callable(aba_uniformes)
