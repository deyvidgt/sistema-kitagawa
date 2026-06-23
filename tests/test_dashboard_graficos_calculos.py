# -*- coding: utf-8 -*-
"""Testes para funções puras de dashboard_graficos.py."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

pytest.importorskip("plotly", reason="plotly não instalado")

try:
    from abas.dashboard_graficos import (
        _enriquecer_registros,
        _adv_agrupar_temporal,
        _adv_fig_heatmap_dia_semana,
        _adv_fig_ranking_enriquecido,
    )
except ImportError:
    from dashboard_graficos import (
        _enriquecer_registros,
        _adv_agrupar_temporal,
        _adv_fig_heatmap_dia_semana,
        _adv_fig_ranking_enriquecido,
    )


def _df_registros(n=5):
    return pd.DataFrame({
        "nome": ["Ana", "Bia", "Ana", "Bia", "Ana"],
        "data": ["2026-06-02", "2026-06-03", "2026-06-04", "2026-06-05", "2026-06-09"],
        "total_horas": [8.0, 9.0, 10.0, 8.5, 11.0],
        "normal": [8.0, 8.0, 8.0, 8.0, 8.0],
        "extra_50": [0.0, 1.0, 1.0, 0.5, 2.0],
        "extra_100": [0.0, 0.0, 1.0, 0.0, 1.0],
    })


def _df_funcs():
    return pd.DataFrame({
        "nome": ["Ana", "Bia"],
        "equipe": ["Campo", "Campo"],
        "turno": ["Diurno", "Noturno"],
        "salario_base": [2000.0, 2500.0],
    })


class TestEnriquecerRegistros:
    def test_df_vazio_retorna_vazio(self):
        result = _enriquecer_registros(pd.DataFrame(), _df_funcs())
        assert result.empty

    def test_funcs_vazio_retorna_registros(self):
        result = _enriquecer_registros(_df_registros(), pd.DataFrame())
        assert not result.empty

    def test_colunas_de_data_adicionadas(self):
        result = _enriquecer_registros(_df_registros(), _df_funcs())
        assert "mes" in result.columns
        assert "semana" in result.columns
        assert "dia_semana_num" in result.columns
        assert "dia_semana" in result.columns

    def test_extra_total_soma_50_e_100(self):
        result = _enriquecer_registros(_df_registros(), _df_funcs())
        assert "extra_total" in result.columns
        esperado = (result["extra_50"].fillna(0) + result["extra_100"].fillna(0))
        import numpy as np
        assert np.allclose(result["extra_total"].values, esperado.values)

    def test_custo_extras_calculado(self):
        result = _enriquecer_registros(_df_registros(), _df_funcs())
        assert "custo_extras" in result.columns
        assert (result["custo_extras"] >= 0).all()

    def test_valor_hora_positivo(self):
        result = _enriquecer_registros(_df_registros(), _df_funcs())
        assert "valor_hora" in result.columns
        assert (result["valor_hora"] > 0).all()

    def test_equipe_mesclada(self):
        result = _enriquecer_registros(_df_registros(), _df_funcs())
        assert "equipe" in result.columns
        assert result[result["nome"] == "Ana"]["equipe"].iloc[0] == "Campo"

    def test_dia_semana_mapeado(self):
        result = _enriquecer_registros(_df_registros(), _df_funcs())
        dias_validos = {"Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"}
        assert set(result["dia_semana"].unique()).issubset(dias_validos | {"?"})


class TestAdvAgruparTemporal:
    def test_df_vazio_retorna_vazio(self):
        result = _adv_agrupar_temporal(pd.DataFrame(), "Mensal")
        assert result.empty

    def test_sem_coluna_data_retorna_vazio(self):
        df = pd.DataFrame({"total_horas": [1, 2]})
        result = _adv_agrupar_temporal(df, "Mensal")
        assert result.empty

    def test_agrupamento_mensal(self):
        df = _enriquecer_registros(_df_registros(), _df_funcs())
        result = _adv_agrupar_temporal(df, "Mensal")
        assert not result.empty
        assert "data" in result.columns

    def test_agrupamento_semanal(self):
        df = _enriquecer_registros(_df_registros(), _df_funcs())
        result = _adv_agrupar_temporal(df, "Semanal")
        assert not result.empty

    def test_agrupamento_diario(self):
        df = _enriquecer_registros(_df_registros(), _df_funcs())
        result = _adv_agrupar_temporal(df, "Diário")
        assert not result.empty

    def test_soma_total_horas_preservada(self):
        df = _enriquecer_registros(_df_registros(), _df_funcs())
        result = _adv_agrupar_temporal(df, "Mensal")
        if "total_horas" in result.columns:
            assert result["total_horas"].sum() == pytest.approx(
                df["total_horas"].sum(), rel=0.01
            )


class TestAdvFigHeatmapDiaSemana:
    def test_df_vazio_retorna_none(self):
        assert _adv_fig_heatmap_dia_semana(pd.DataFrame()) is None

    def test_sem_coluna_retorna_none(self):
        df = pd.DataFrame({"nome": ["Ana"]})
        assert _adv_fig_heatmap_dia_semana(df) is None

    def test_retorna_figura(self):
        import plotly.graph_objects as go
        df = _enriquecer_registros(_df_registros(), _df_funcs())
        fig = _adv_fig_heatmap_dia_semana(df)
        assert fig is not None
        assert isinstance(fig, go.Figure)

    def test_figura_tem_7_dias(self):
        df = _enriquecer_registros(_df_registros(), _df_funcs())
        fig = _adv_fig_heatmap_dia_semana(df)
        if fig is not None:
            # Bar x deve ter os 7 dias da semana
            assert len(fig.data[0].x) == 7


class TestAdvFigRankingEnriquecido:
    def test_df_vazio_retorna_none(self):
        assert _adv_fig_ranking_enriquecido(pd.DataFrame()) is None

    def test_sem_coluna_nome_retorna_none(self):
        df = pd.DataFrame({"total_horas": [8.0]})
        assert _adv_fig_ranking_enriquecido(df) is None

    def test_retorna_figura(self):
        import plotly.graph_objects as go
        df = _enriquecer_registros(_df_registros(), _df_funcs())
        fig = _adv_fig_ranking_enriquecido(df)
        assert fig is not None
        assert isinstance(fig, go.Figure)

    def test_pct_nao_supera_100(self):
        df = _enriquecer_registros(_df_registros(), _df_funcs())
        fig = _adv_fig_ranking_enriquecido(df)
        if fig is not None:
            # Scatter (trace 2) tem pct no eixo x
            scatter_data = [t for t in fig.data if hasattr(t, "mode") and t.mode == "markers"]
            if scatter_data:
                pcts = scatter_data[0].x
                assert all(p <= 100.0 for p in pcts)

    def test_limite_top10(self):
        nomes = [f"Func{i}" for i in range(20)]
        rows = []
        for n in nomes:
            rows.append({"nome": n, "total_horas": 10.0, "normal": 8.0,
                         "extra_50": 1.5, "extra_100": 0.5})
        df = pd.DataFrame(rows)
        fig = _adv_fig_ranking_enriquecido(df)
        if fig is not None:
            # No máximo 10 entradas no ranking
            bar_data = [t for t in fig.data if t.type == "bar"]
            if bar_data:
                assert len(bar_data[0].y) <= 10
