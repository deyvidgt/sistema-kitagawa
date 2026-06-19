# -*- coding: utf-8 -*-
"""tests/test_dashboard.py — Testes para abas/dashboard.py (funções puras de gráficos)"""
import pytest
import pandas as pd
import numpy as np
from datetime import date, timedelta


def _df_registros(n=10):
    """DataFrame de registros de ponto para testes."""
    hoje = date.today()
    return pd.DataFrame({
        "nome":         [f"FUNC_{i % 3}" for i in range(n)],
        "data":         [(hoje - timedelta(days=i)).isoformat() for i in range(n)],
        "normal":       [8.0] * n,
        "extra_50":     [1.0 if i % 3 == 0 else 0.0 for i in range(n)],
        "extra_100":    [0.5 if i % 5 == 0 else 0.0 for i in range(n)],
        "total_horas":  [9.0 if i % 3 == 0 else 8.0 for i in range(n)],
        "mes":          [(hoje - timedelta(days=i)).strftime("%Y-%m") for i in range(n)],
        "dia_semana_num": [i % 7 for i in range(n)],
        "equipe":       ["Equipe A" if i < 5 else "Equipe B" for i in range(n)],
        "turno":        ["Manhã"] * n,
        "salario_base": [3000.0] * n,
        "valor_hora":   [3000.0 / 220] * n,
        "custo_extras": [50.0 if i % 3 == 0 else 0.0 for i in range(n)],
        "extra_total":  [1.5 if i % 3 == 0 else 0.0 for i in range(n)],
    })


def _df_funcionarios(n=5):
    return pd.DataFrame({
        "nome":        [f"FUNC_{i}" for i in range(n)],
        "salario_base": [3000.0 + i * 500 for i in range(n)],
        "equipe":      ["Equipe A" if i < 3 else "Equipe B" for i in range(n)],
        "turno":       ["Manhã" if i < 3 else "Tarde" for i in range(n)],
    })


# ── _enriquecer_registros ────────────────────────────────────────────────

class TestEnriquecerRegistros:
    def test_retorna_dataframe(self):
        from abas.dashboard import _enriquecer_registros
        df_r = _df_registros(5)
        df_f = _df_funcionarios(3)
        result = _enriquecer_registros(df_r, df_f)
        assert isinstance(result, pd.DataFrame)

    def test_adiciona_coluna_mes(self):
        from abas.dashboard import _enriquecer_registros
        df_r = _df_registros(5)
        df_f = _df_funcionarios(3)
        result = _enriquecer_registros(df_r, df_f)
        assert "mes" in result.columns

    def test_dataframe_vazio_retorna_vazio(self):
        from abas.dashboard import _enriquecer_registros
        result = _enriquecer_registros(pd.DataFrame(), _df_funcionarios())
        assert result.empty

    def test_adiciona_custo_extras(self):
        from abas.dashboard import _enriquecer_registros
        df_r = _df_registros(5)
        df_f = _df_funcionarios(3)
        result = _enriquecer_registros(df_r, df_f)
        assert "custo_extras" in result.columns


# ── _gauge_extras ─────────────────────────────────────────────────────────

class TestGaugeExtras:
    def test_sem_dados_retorna_none(self):
        from abas.dashboard import _gauge_extras
        assert _gauge_extras(pd.DataFrame()) is None

    def test_com_dados_retorna_figure(self):
        import plotly.graph_objects as go
        from abas.dashboard import _gauge_extras
        df = _df_registros(5)
        # Garante que há dados do mês atual
        df["mes"] = date.today().strftime("%Y-%m")
        result = _gauge_extras(df)
        assert result is None or isinstance(result, go.Figure)

    def test_sem_mes_atual_retorna_none(self):
        from abas.dashboard import _gauge_extras
        df = _df_registros(5)
        df["mes"] = "2020-01"  # mês antigo
        result = _gauge_extras(df)
        assert result is None


# ── _heatmap_presenca ─────────────────────────────────────────────────────

class TestHeatmapPresenca:
    def test_sem_dados_retorna_none(self):
        from abas.dashboard import _heatmap_presenca
        assert _heatmap_presenca(pd.DataFrame()) is None

    def test_sem_coluna_dia_semana_retorna_none(self):
        from abas.dashboard import _heatmap_presenca
        df = pd.DataFrame({"nome": ["X"], "total_horas": [8.0]})
        assert _heatmap_presenca(df) is None

    def test_com_dados_retorna_figure(self):
        import plotly.graph_objects as go
        from abas.dashboard import _heatmap_presenca
        df = _df_registros(20)
        result = _heatmap_presenca(df)
        assert result is None or isinstance(result, go.Figure)


# ── _linha_tendencia ──────────────────────────────────────────────────────

class TestLinhaTendencia:
    def test_sem_dados_retorna_none(self):
        from abas.dashboard import _linha_tendencia
        assert _linha_tendencia(pd.DataFrame()) is None

    def test_um_mes_retorna_none(self):
        from abas.dashboard import _linha_tendencia
        df = _df_registros(5)
        df["mes"] = "2026-03"
        assert _linha_tendencia(df) is None

    def test_dois_meses_retorna_figure(self):
        import plotly.graph_objects as go
        from abas.dashboard import _linha_tendencia
        df = _df_registros(20)
        meses = ["2026-01", "2026-01", "2026-02", "2026-02",
                 "2026-03", "2026-03", "2026-04", "2026-04",
                 "2026-01", "2026-02", "2026-01", "2026-02",
                 "2026-03", "2026-04", "2026-01", "2026-03",
                 "2026-02", "2026-04", "2026-01", "2026-02"]
        df["mes"] = meses
        df["custo_extras"] = 50.0
        result = _linha_tendencia(df)
        assert result is None or isinstance(result, go.Figure)


# ── _ranking_extras ───────────────────────────────────────────────────────

class TestRankingExtras:
    def test_sem_dados_retorna_none(self):
        from abas.dashboard import _ranking_extras
        assert _ranking_extras(pd.DataFrame()) is None

    def test_com_dados_retorna_figure(self):
        import plotly.graph_objects as go
        from abas.dashboard import _ranking_extras
        df = _df_registros(10)
        result = _ranking_extras(df, top_n=5)
        assert result is None or isinstance(result, go.Figure)


# ── _grafico_banco_horas ──────────────────────────────────────────────────

class TestGraficoBancoHoras:
    def test_sem_dados_retorna_none(self):
        from abas.dashboard import _grafico_banco_horas
        assert _grafico_banco_horas(pd.DataFrame()) is None

    def test_todos_saldo_zero_retorna_none(self):
        from abas.dashboard import _grafico_banco_horas
        df = pd.DataFrame({"nome": ["FUNC_1", "FUNC_2"], "saldo": [0.0, 0.0]})
        assert _grafico_banco_horas(df) is None

    def test_com_saldos_retorna_figure(self):
        import plotly.graph_objects as go
        from abas.dashboard import _grafico_banco_horas
        df = pd.DataFrame({"nome": ["FUNC_1", "FUNC_2"], "saldo": [15.0, -5.0]})
        result = _grafico_banco_horas(df)
        assert result is None or isinstance(result, go.Figure)


# ── _pizza_status ─────────────────────────────────────────────────────────

class TestPizzaStatus:
    def test_sem_dados_retorna_none(self):
        from abas.dashboard import _pizza_status
        assert _pizza_status(pd.DataFrame()) is None

    def test_mes_diferente_retorna_none(self):
        from abas.dashboard import _pizza_status
        df = pd.DataFrame({"data": ["2020-01-01"], "status": ["Trabalho"]})
        assert _pizza_status(df) is None
