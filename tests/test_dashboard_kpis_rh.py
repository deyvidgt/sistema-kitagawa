# -*- coding: utf-8 -*-
"""
test_dashboard_kpis_rh.py
==========================
Testes unitários para utils/dashboard_kpis_rh.py — Sistema Kitagawa.

Foca em:
  • _plotly_layout()       — aplicação de tema Plotly (pura)
  • _kpi_absenteismo()     — cálculo de KPIs com DataFrames sintéticos
  • _kpi_turnover()        — cálculo de turnover
  • _kpi_custo_extras_pct() — percentual de extras no custo

Executar:
    pytest tests/test_dashboard_kpis_rh.py -v
"""
import pytest
import pandas as pd
from datetime import date, timedelta
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    import sys
    st = MagicMock()
    st.columns.return_value = [MagicMock()] * 4
    st.cache_data = lambda **kw: (lambda f: f)  # desativa cache_data
    st.secrets.get.return_value = None
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)
    # Se outro teste do mesmo processo já importou o módulo, ele guarda o streamlit real: as telas
    # chamariam o st real com sys.modules["streamlit"] mockado (falha conforme a ordem dos testes).
    import utils.dashboard_kpis_rh as _mod
    monkeypatch.setattr(_mod, "st", st)


# ═══════════════════════════════════════════════════════════════════════════════
# _plotly_layout — função pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestPlotlyLayout:

    def test_retorna_figure(self):
        try:
            import plotly.graph_objects as go
        except ImportError:
            pytest.skip("plotly não instalado")
        from utils.dashboard_kpis_rh import _plotly_layout
        fig = go.Figure()
        resultado = _plotly_layout(fig, title="Teste")
        assert resultado is fig  # modifica in-place e retorna

    def test_altura_aplicada(self):
        try:
            import plotly.graph_objects as go
        except ImportError:
            pytest.skip("plotly não instalado")
        from utils.dashboard_kpis_rh import _plotly_layout
        fig = go.Figure()
        _plotly_layout(fig, height=500)
        assert fig.layout.height == 500

    def test_sem_titulo_nao_lanca(self):
        try:
            import plotly.graph_objects as go
        except ImportError:
            pytest.skip("plotly não instalado")
        from utils.dashboard_kpis_rh import _plotly_layout
        fig = go.Figure()
        try:
            _plotly_layout(fig)
        except Exception:
            pytest.fail("_plotly_layout não deve lançar sem título")


# ═══════════════════════════════════════════════════════════════════════════════
# _kpi_absenteismo — chamada com DataFrames sintéticos
# ═══════════════════════════════════════════════════════════════════════════════

class TestKpiAbsenteismo:

    def _df_funcionarios(self, n=5):
        hoje = date.today()
        return pd.DataFrame({
            "nome": [f"Func{i}" for i in range(n)],
            "status": ["ativo"] * n,
            "data_admissao": [(hoje - timedelta(days=365)).isoformat()] * n,
        })

    def _df_registros(self, n=10):
        hoje = date.today()
        return pd.DataFrame({
            "nome": [f"Func{i % 5}" for i in range(n)],
            "data": [(hoje - timedelta(days=i)).isoformat() for i in range(n)],
            "normal": [8.0] * n,
            "extra_50": [0.5] * n,
            "total_horas": [8.5] * n,
        })

    def test_nao_lanca_com_dados_validos(self):
        from utils.dashboard_kpis_rh import _kpi_absenteismo
        try:
            _kpi_absenteismo(self._df_funcionarios(), self._df_registros())
        except Exception:
            pytest.fail("_kpi_absenteismo não deve lançar com dados válidos")

    def test_nao_lanca_com_dfs_vazios(self):
        from utils.dashboard_kpis_rh import _kpi_absenteismo
        try:
            _kpi_absenteismo(pd.DataFrame(), pd.DataFrame())
        except Exception:
            pytest.fail("_kpi_absenteismo não deve lançar com DataFrames vazios")


# ═══════════════════════════════════════════════════════════════════════════════
# _kpi_turnover — com DataFrame sintético
# ═══════════════════════════════════════════════════════════════════════════════

class TestKpiTurnover:

    def _df_todos(self):
        hoje = date.today()
        return pd.DataFrame({
            "nome": ["Ativo1", "Ativo2", "Demitido1"],
            "status": ["ativo", "ativo", "demitido"],
            "data_admissao": [
                (hoje - timedelta(days=400)).isoformat(),
                (hoje - timedelta(days=200)).isoformat(),
                (hoje - timedelta(days=300)).isoformat(),
            ],
            "data_demissao": [None, None, (hoje - timedelta(days=30)).isoformat()],
        })

    def test_nao_lanca_com_dados_validos(self):
        from utils.dashboard_kpis_rh import _kpi_turnover
        try:
            _kpi_turnover(self._df_todos())
        except Exception:
            pytest.fail("_kpi_turnover não deve lançar com dados válidos")

    def test_nao_lanca_com_df_vazio(self):
        from utils.dashboard_kpis_rh import _kpi_turnover
        try:
            _kpi_turnover(pd.DataFrame())
        except Exception:
            pytest.fail("_kpi_turnover não deve lançar com DataFrame vazio")


# ═══════════════════════════════════════════════════════════════════════════════
# _kpi_custo_extras_pct — com DataFrames sintéticos
# ═══════════════════════════════════════════════════════════════════════════════

class TestKpiCustoExtrasPct:

    def _df_f(self):
        return pd.DataFrame({
            "nome": ["Ana", "Bob"],
            "salario_base": [3000.0, 2500.0],
        })

    def _df_r(self):
        return pd.DataFrame({
            "nome": ["Ana", "Bob", "Ana"],
            "extra_50": [1.0, 0.5, 2.0],
            "extra_100": [0.0, 0.0, 0.5],
            "normal": [8.0, 8.0, 8.0],
        })

    def test_nao_lanca_com_dados_validos(self):
        from utils.dashboard_kpis_rh import _kpi_custo_extras_pct
        try:
            _kpi_custo_extras_pct(self._df_f(), self._df_r())
        except Exception:
            pytest.fail("_kpi_custo_extras_pct não deve lançar com dados válidos")

    def test_nao_lanca_com_dfs_vazios(self):
        from utils.dashboard_kpis_rh import _kpi_custo_extras_pct
        try:
            _kpi_custo_extras_pct(pd.DataFrame(), pd.DataFrame())
        except Exception:
            pytest.fail("_kpi_custo_extras_pct não deve lançar com DataFrames vazios")
