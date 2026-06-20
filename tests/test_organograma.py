# -*- coding: utf-8 -*-
"""Testes para utils/organograma.py — funções públicas e constantes."""
import sys
import sqlite3
from contextlib import contextmanager

import pytest
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    st.spinner = MagicMock(return_value=MagicMock(__enter__=MagicMock(return_value=None),
                                                   __exit__=MagicMock(return_value=False)))
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture(autouse=True)
def _mock_plotly(monkeypatch):
    plotly_mock = MagicMock()
    monkeypatch.setitem(sys.modules, "plotly", plotly_mock)
    monkeypatch.setitem(sys.modules, "plotly.express", plotly_mock)
    monkeypatch.setitem(sys.modules, "plotly.graph_objects", plotly_mock)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            nome TEXT, cargo TEXT, funcao TEXT, setor TEXT, status TEXT,
            salario_base REAL, gestor_direto TEXT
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

    import organograma as _m
    monkeypatch.setattr(_m, "get_connection", _fake)


def _inserir_func(conn, nome, setor, cargo, gestor=None):
    conn.execute(
        "INSERT INTO funcionarios (nome, cargo, funcao, setor, status, gestor_direto) VALUES (?,?,?,?,'ativo',?)",
        (nome, cargo, cargo, setor, gestor)
    )
    conn.commit()


# ═══════════════════════════════════════════════════════════════════════════════
# _carregar_funcionarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestCarregarFuncionarios:
    def test_vazio(self, mem_conn, _patch_conn):
        from organograma import _carregar_funcionarios
        df = _carregar_funcionarios()
        assert df.empty

    def test_retorna_ativos(self, mem_conn, _patch_conn):
        from organograma import _carregar_funcionarios
        _inserir_func(mem_conn, "Ana", "TI", "Analista")
        _inserir_func(mem_conn, "Bob", "RH", "Assistente")
        df = _carregar_funcionarios()
        assert len(df) == 2

    def test_demitido_nao_aparece(self, mem_conn, _patch_conn):
        from organograma import _carregar_funcionarios
        _inserir_func(mem_conn, "Ana", "TI", "Analista")
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, cargo, funcao, setor, status) VALUES ('Bob','Op','Op','Prod','demitido')"
        )
        mem_conn.commit()
        df = _carregar_funcionarios()
        assert len(df) == 1
        assert df.iloc[0]["nome"] == "Ana"

    def test_colunas_presentes(self, mem_conn, _patch_conn):
        from organograma import _carregar_funcionarios
        _inserir_func(mem_conn, "Ana", "TI", "Analista")
        df = _carregar_funcionarios()
        for col in ("nome", "setor", "funcao"):
            assert col in df.columns


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke — aba_organograma callable
# ═══════════════════════════════════════════════════════════════════════════════

class TestSmoke:
    def test_aba_callable(self):
        from organograma import aba_organograma
        assert callable(aba_organograma)

    def test_graficos_callables(self):
        from organograma import _grafico_treemap, _grafico_sunburst, _grafico_gestor
        assert callable(_grafico_treemap)
        assert callable(_grafico_sunburst)
        assert callable(_grafico_gestor)
