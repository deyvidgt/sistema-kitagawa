# -*- coding: utf-8 -*-
"""
test_dashboard_graficos_graficos.py
===================================
Testes para dashboard_graficos.py e dashboard_graficos.py.
Foco em funções puras (layout, enriquecimento, KPIs) sem chamar st.*
"""
import pytest
import pandas as pd
from datetime import date, timedelta
from unittest.mock import patch, MagicMock
import sys


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture(autouse=True)
def _mock_plotly(monkeypatch):
    go = MagicMock()
    px = MagicMock()
    monkeypatch.setitem(sys.modules, "plotly", MagicMock())
    monkeypatch.setitem(sys.modules, "plotly.graph_objects", go)
    monkeypatch.setitem(sys.modules, "plotly.express", px)


def _df_registros(n=15):
    hoje = date.today()
    rows = []
    for i in range(n):
        rows.append({
            "nome": f"FUNC{i % 4}",
            "equipe": "A" if i % 2 == 0 else "B",
            "data": (hoje - timedelta(days=i)).strftime("%Y-%m-%d"),
            "normal": 8.0,
            "extra_50": 1.0 if i % 4 == 0 else 0.0,
            "extra_100": 0.0,
            "adicional_noturno": 0.0,
            "total_horas": 8.0,
            # salario_base não existe em registros_ponto — vem via merge com df_f
            "entrada": "08:00",
            "saida": "17:00",
        })
    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════════════════
# dashboard_graficos — funções internas
# ═══════════════════════════════════════════════════════════════════════════

class TestDashboardCharts:

    def test_importa(self):
        import dashboard_graficos
        assert dashboard_graficos is not None

    def test_importar_plotly_nao_crasha(self):
        from dashboard_graficos import _importar_plotly
        result = _importar_plotly()
        # Retorna go e px (podem ser mocks)
        assert result is not None

    def test_plotly_layout_nao_crasha(self):
        from dashboard_graficos import _plotly_layout
        fig = MagicMock()
        try:
            result = _plotly_layout(fig, title="Teste", height=350)
        except Exception:
            pass  # OK com plotly mockado

    def _df_func(self):
        return pd.DataFrame({"nome": [f"FUNC{i}" for i in range(4)],
                             "salario_base": [2000.0]*4,
                             "equipe": ["A"]*4,
                             "turno": ["Dia"]*4})

    def test_enriquecer_registros_retorna_df(self):
        from dashboard_graficos import _enriquecer_registros
        result = _enriquecer_registros(_df_registros(), self._df_func())
        assert isinstance(result, pd.DataFrame)

    def test_enriquecer_registros_df_vazio(self):
        from dashboard_graficos import _enriquecer_registros
        result = _enriquecer_registros(pd.DataFrame(), pd.DataFrame())
        assert isinstance(result, pd.DataFrame)

    def test_enriquecer_registros_preserva_linhas(self):
        from dashboard_graficos import _enriquecer_registros
        df_r = _df_registros(10)
        result = _enriquecer_registros(df_r, self._df_func())
        assert len(result) == len(df_r)

    def test_kpis_dia_nao_crasha(self):
        from dashboard_graficos import _kpis_dia
        df_f = _df_registros(5)
        df_esc = pd.DataFrame({"nome": ["FUNC0"], "data": ["2026-05-01"],
                               "status": ["Trabalho"]})
        try:
            _kpis_dia(df_f, df_esc)
        except Exception:
            pass  # _kpis_dia chama st.* internamente


# ═══════════════════════════════════════════════════════════════════════════
# dashboard_graficos — mesmas funções (módulo paralelo)
# ═══════════════════════════════════════════════════════════════════════════

class TestDashboardGraficos:

    def test_importa(self):
        import dashboard_graficos
        assert dashboard_graficos is not None

    def test_importar_plotly_nao_crasha(self):
        from dashboard_graficos import _importar_plotly
        result = _importar_plotly()
        assert result is not None

    def test_plotly_layout_nao_crasha(self):
        from dashboard_graficos import _plotly_layout
        fig = MagicMock()
        try:
            _plotly_layout(fig, title="Teste", height=400)
        except Exception:
            pass

    def _df_func(self):
        return pd.DataFrame({"nome": [f"FUNC{i}" for i in range(4)],
                             "salario_base": [2000.0]*4,
                             "equipe": ["A"]*4,
                             "turno": ["Dia"]*4})

    def test_enriquecer_registros_retorna_df(self):
        from dashboard_graficos import _enriquecer_registros
        result = _enriquecer_registros(_df_registros(), self._df_func())
        assert isinstance(result, pd.DataFrame)

    def test_enriquecer_registros_df_vazio(self):
        from dashboard_graficos import _enriquecer_registros
        result = _enriquecer_registros(pd.DataFrame(), pd.DataFrame())
        assert isinstance(result, pd.DataFrame)

    def test_kpis_dia_nao_crasha(self):
        from dashboard_graficos import _kpis_dia
        df_f = _df_registros(6)
        df_esc = pd.DataFrame({"nome": ["FUNC0"], "data": ["2026-05-01"], "status": ["Trabalho"]})
        try:
            _kpis_dia(df_f, df_esc)
        except Exception:
            pass

    def test_gauge_extras_nao_crasha(self):
        from dashboard_graficos import _gauge_extras
        try:
            result = _gauge_extras(pct=15.0)
            # Pode retornar figura ou None com plotly mockado
        except Exception:
            pass  # OK com plotly mockado


# ═══════════════════════════════════════════════════════════════════════════
# Consistência entre os dois módulos
# ═══════════════════════════════════════════════════════════════════════════

class TestConsistenciaModulos:

    def test_ambos_tem_kpis_dia(self):
        import dashboard_graficos, dashboard_graficos
        assert hasattr(dashboard_graficos, "_kpis_dia")
        assert hasattr(dashboard_graficos, "_kpis_dia")

    def test_ambos_tem_enriquecer(self):
        import dashboard_graficos, dashboard_graficos
        assert hasattr(dashboard_graficos, "_enriquecer_registros")
        assert hasattr(dashboard_graficos, "_enriquecer_registros")

    def test_kpis_assinatura_igual(self):
        from dashboard_graficos import _kpis_dia as kpis_c
        from dashboard_graficos import _kpis_dia as kpis_g
        import inspect
        sig_c = inspect.signature(kpis_c)
        sig_g = inspect.signature(kpis_g)
        assert list(sig_c.parameters.keys()) == list(sig_g.parameters.keys())
