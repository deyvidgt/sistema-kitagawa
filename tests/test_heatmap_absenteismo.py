# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pandas as pd
import pytest

from utils.heatmap_absenteismo import montar_heatmap


def _df_base(faltas: list[tuple[int, int, int]]) -> pd.DataFrame:
    """Cria DataFrame no formato que montar_heatmap espera.
    faltas: lista de (dia_semana, semana_mes, faltou)
    """
    rows = []
    for dia_semana, semana_mes, faltou in faltas:
        rows.append({
            "dia_semana": dia_semana,
            "semana_mes": semana_mes,
            "faltou": faltou,
        })
    return pd.DataFrame(rows)


class TestMontarHeatmap:
    def test_retorna_none_dataframe_vazio(self):
        df = pd.DataFrame()
        result = montar_heatmap(df)
        assert result is None

    def test_retorna_dataframe_com_dados(self):
        df = _df_base([(0, 0, 1), (0, 0, 0), (1, 0, 1)])
        result = montar_heatmap(df)
        assert result is not None
        assert isinstance(result, pd.DataFrame)

    def test_indice_e_dia_semana(self):
        df = _df_base([(0, 0, 1), (1, 1, 0), (2, 0, 1)])
        result = montar_heatmap(df)
        # index deve conter os valores de dia_semana presentes
        assert 0 in result.index
        assert 1 in result.index

    def test_colunas_sao_semanas(self):
        df = _df_base([(0, 0, 1), (0, 1, 0), (0, 2, 1)])
        result = montar_heatmap(df)
        for col in result.columns:
            assert col in {0, 1, 2, 3, 4}

    def test_valores_em_percentual(self):
        # 2 registros dia 0, semana 0: 1 faltou, 1 não → 50%
        df = _df_base([(0, 0, 1), (0, 0, 0)])
        result = montar_heatmap(df)
        assert result.loc[0, 0] == pytest.approx(50.0)

    def test_todos_faltaram_100pct(self):
        df = _df_base([(3, 2, 1), (3, 2, 1), (3, 2, 1)])
        result = montar_heatmap(df)
        assert result.loc[3, 2] == pytest.approx(100.0)

    def test_nenhum_faltou_0pct(self):
        df = _df_base([(4, 1, 0), (4, 1, 0)])
        result = montar_heatmap(df)
        assert result.loc[4, 1] == pytest.approx(0.0)

    def test_multiplos_dias_semana(self):
        rows = []
        for dia in range(5):  # seg-sex
            rows.extend([(dia, 0, 1), (dia, 0, 0)])  # 50% em cada
        df = _df_base(rows)
        result = montar_heatmap(df)
        for dia in range(5):
            assert result.loc[dia, 0] == pytest.approx(50.0)

    def test_nan_para_combinacoes_ausentes(self):
        # Dia 0 semana 0 existe; dia 1 semana 0 não existe
        df = _df_base([(0, 0, 1)])
        result = montar_heatmap(df)
        # dia 1 não deve estar no índice se não há dados
        assert 1 not in result.index or pd.isna(result.loc[1, 0])
