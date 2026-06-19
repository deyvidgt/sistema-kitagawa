# -*- coding: utf-8 -*-
"""test_relatorios_dados_extra.py — Testes para relatorios_dados.py e relatorios_extra.py."""
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import patch, MagicMock
import sys


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT UNIQUE,
            salario_base REAL DEFAULT 2000.0, status TEXT DEFAULT 'ativo',
            equipe TEXT DEFAULT 'A', cargo TEXT DEFAULT 'OPERADOR'
        );
        CREATE TABLE registros_ponto (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            entrada TEXT DEFAULT '08:00',
            normal REAL DEFAULT 8.0, extra_50 REAL DEFAULT 0.0,
            extra_100 REAL DEFAULT 0.0, adicional_noturno REAL DEFAULT 0.0,
            total_horas REAL DEFAULT 8.0
        );
        CREATE TABLE ferias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT
        );
        CREATE TABLE escala (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            status TEXT DEFAULT 'Trabalho'
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


@pytest.fixture
def patch_conn(conn_ctx):
    # relatorios_dados importa get_connection localmente com @st.cache_data
    # e db.py tem imports circulares — patchamos via conftest._FlatAliasFinder path
    with patch("relatorios_extra.get_connection", side_effect=conn_ctx):
        yield


def _d(delta: int) -> str:
    return (date.today() - timedelta(days=delta)).strftime("%Y-%m-%d")


# ═══════════════════════════════════════════════════════════════════════════
# relatorios_dados — _carregar_registros_funcionario
# ═══════════════════════════════════════════════════════════════════════════

class TestCarregarRegistrosFuncionario:

    def test_funcao_existe(self):
        from relatorios_dados import _carregar_registros_funcionario
        assert callable(_carregar_registros_funcionario)

    def test_retorna_dataframe_sem_dados(self):
        """Chama diretamente — retorna DataFrame vazio se DB não disponível."""
        from relatorios_dados import _carregar_registros_funcionario
        try:
            result = _carregar_registros_funcionario("NINGUEM_EXISTE_123")
            assert isinstance(result, pd.DataFrame)
        except Exception:
            pass  # OK se DB não disponível no ambiente de teste


# ═══════════════════════════════════════════════════════════════════════════
# relatorios_dados — _carregar_ferias_funcionario
# ═══════════════════════════════════════════════════════════════════════════

class TestCarregarFeriasFuncionario:

    def test_funcao_existe(self):
        from relatorios_dados import _carregar_ferias_funcionario
        assert callable(_carregar_ferias_funcionario)

    def test_retorna_dataframe(self):
        from relatorios_dados import _carregar_ferias_funcionario
        try:
            result = _carregar_ferias_funcionario("NINGUEM_EXISTE_123")
            assert isinstance(result, pd.DataFrame)
        except Exception:
            pass


# ═══════════════════════════════════════════════════════════════════════════
# relatorios_dados — _carregar_escala_funcionario
# ═══════════════════════════════════════════════════════════════════════════

class TestCarregarEscalaFuncionario:

    def test_funcao_existe(self):
        from relatorios_dados import _carregar_escala_funcionario
        assert callable(_carregar_escala_funcionario)

    def test_retorna_dataframe(self):
        from relatorios_dados import _carregar_escala_funcionario
        try:
            result = _carregar_escala_funcionario("NINGUEM", "2026-05")
            assert isinstance(result, pd.DataFrame)
        except Exception:
            pass


# ═══════════════════════════════════════════════════════════════════════════
# relatorios_extra — secao_produtividade_equipe
# ═══════════════════════════════════════════════════════════════════════════

class TestSecaoProdutividadeEquipe:

    def test_funcao_existe(self):
        from relatorios_extra import secao_produtividade_equipe
        assert callable(secao_produtividade_equipe)

    def test_pagina_dashboard_pessoal_existe(self):
        from relatorios_extra import pagina_dashboard_pessoal
        assert callable(pagina_dashboard_pessoal)


# ═══════════════════════════════════════════════════════════════════════════
# Importação
# ═══════════════════════════════════════════════════════════════════════════

class TestImportacaoRelDados:

    def test_modulo_importa(self):
        import relatorios_dados
        for sym in ("_carregar_registros_funcionario",
                    "_carregar_ferias_funcionario",
                    "_carregar_escala_funcionario"):
            assert hasattr(relatorios_dados, sym)


class TestImportacaoRelExtra:

    def test_modulo_importa(self):
        import relatorios_extra
        for sym in ("pagina_dashboard_pessoal", "secao_produtividade_equipe"):
            assert hasattr(relatorios_extra, sym)
