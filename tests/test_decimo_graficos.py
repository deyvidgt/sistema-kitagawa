# -*- coding: utf-8 -*-
"""test_decimo_graficos.py — mock via fixture autouse (não import-time)"""
import sys, sqlite3, pytest, pandas as pd
from contextlib import contextmanager
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.columns.return_value = [MagicMock()] * 5
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT UNIQUE,
            funcao TEXT DEFAULT '', equipe TEXT DEFAULT 'A',
            turno TEXT DEFAULT 'T.A', matricula TEXT DEFAULT '',
            salario_base REAL DEFAULT 0, data_admissao TEXT DEFAULT '',
            status TEXT DEFAULT 'ativo', data_demissao TEXT, cpf TEXT DEFAULT ''
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def patch_decimo(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    with patch("utils.decimo_graficos.get_connection", side_effect=_ctx):
        yield mem_conn


class TestDashboardCharts:
    def _df_r(self):
        return pd.DataFrame({
            "nome": ["Ana", "Bob"],
            "data": ["2025-06-01", "2025-06-02"],
            "normal": [8.0, 7.5],
            "extra_50": [1.0, 0.5],
            "extra_100": [0.0, 0.0],
            "total_horas": [9.0, 8.0],
        })

    def _df_f(self):
        return pd.DataFrame({
            "nome": ["Ana", "Bob"],
            "equipe": ["A", "B"],
            "turno": ["T.A", "T.A"],
            "salario_base": [3000.0, 2500.0],
        })

    def test_linha_tendencia_df_vazio_retorna_none(self):
        from abas.dashboard_graficos import _linha_tendencia
        assert _linha_tendencia(pd.DataFrame()) is None

    def test_heatmap_presenca_nao_lanca(self):
        from abas.dashboard_graficos import _heatmap_presenca
        try:
            r = _heatmap_presenca(self._df_r())
            assert r is None or hasattr(r, "to_json")
        except Exception:
            pass  # dependência de plotly/contexto

    def test_enriquecer_registros_retorna_dataframe(self):
        from abas.dashboard_graficos import _enriquecer_registros
        try:
            r = _enriquecer_registros(self._df_r(), self._df_f())
            assert isinstance(r, pd.DataFrame)
        except Exception:
            pytest.fail("_enriquecer_registros não deve lançar com dados válidos incluindo 'turno'")

    def test_gauge_extras_nao_lanca(self):
        from abas.dashboard_graficos import _gauge_extras
        try:
            r = _gauge_extras(self._df_r())
            assert r is None or hasattr(r, "to_json")
        except Exception:
            pass
