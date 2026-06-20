# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pandas as pd
import pytest

from utils.simulador_reajuste import calcular_impacto


def _df_base():
    return pd.DataFrame({
        "nome": ["Ana", "Bruno", "Carla"],
        "cargo": ["Analista", "Analista", "Supervisor"],
        "setor": ["TI", "TI", "RH"],
        "salario_atual": [3000.0, 3500.0, 5000.0],
        "data_admissao": ["2020-01-01", "2021-06-01", "2019-03-01"],
    })


class TestCalcularImpacto:
    def test_retorna_dataframe(self):
        df = _df_base()
        r = calcular_impacto(df, 10.0)
        assert isinstance(r, pd.DataFrame)

    def test_preserva_linhas(self):
        df = _df_base()
        r = calcular_impacto(df, 5.0)
        assert len(r) == len(df)

    def test_colunas_novas(self):
        df = _df_base()
        r = calcular_impacto(df, 10.0)
        assert "salario_novo" in r.columns
        assert "diferenca" in r.columns

    def test_reajuste_10pct(self):
        df = _df_base()
        r = calcular_impacto(df, 10.0)
        for _, row in r.iterrows():
            assert row["salario_novo"] == pytest.approx(row["salario_atual"] * 1.10)

    def test_diferenca_calculada(self):
        df = _df_base()
        r = calcular_impacto(df, 5.0)
        for _, row in r.iterrows():
            assert row["diferenca"] == pytest.approx(row["salario_novo"] - row["salario_atual"])

    def test_reajuste_zero_sem_mudanca(self):
        df = _df_base()
        r = calcular_impacto(df, 0.0)
        assert (r["diferenca"] == 0.0).all()
        for _, row in r.iterrows():
            assert row["salario_novo"] == pytest.approx(row["salario_atual"])

    def test_nao_modifica_original(self):
        df = _df_base()
        salarios_antes = df["salario_atual"].copy()
        calcular_impacto(df, 15.0)
        assert (df["salario_atual"] == salarios_antes).all()

    def test_reajuste_negativo(self):
        df = _df_base()
        r = calcular_impacto(df, -5.0)
        for _, row in r.iterrows():
            assert row["salario_novo"] < row["salario_atual"]

    def test_diferenca_positiva_reajuste_positivo(self):
        df = _df_base()
        r = calcular_impacto(df, 10.0)
        assert (r["diferenca"] > 0).all()
