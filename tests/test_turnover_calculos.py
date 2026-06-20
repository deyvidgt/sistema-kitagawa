# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pandas as pd
import pytest

from utils.turnover_calculos import (
    calcular_headcount_mensal,
    calcular_distribuicao_motivos,
    calcular_por_equipe,
    calcular_kpis,
    _FATOR_CUSTO_REPOSICAO,
)


def _df_func(**kwargs):
    """DataFrame mínimo de funcionários."""
    base = {
        "nome": ["Ana", "Bruno", "Carla"],
        "status": ["Ativo", "Ativo", "Ativo"],
        "equipe": ["TI", "TI", "RH"],
        "funcao": ["Dev", "Dev", "Analista"],
        "data_admissao": ["2020-01-01", "2021-06-01", "2019-03-01"],
        "data_demissao": [None, None, None],
        "salario_base": [3000.0, 3500.0, 2800.0],
        "motivo_saida": [None, None, None],
        "meses_empresa": [60, 36, 84],
    }
    base.update(kwargs)
    return pd.DataFrame(base)


class TestCalcHeadcountMensal:
    def test_retorna_12_meses(self):
        df = _df_func()
        hc = calcular_headcount_mensal(df, 2025)
        assert len(hc) == 12

    def test_colunas(self):
        df = _df_func()
        hc = calcular_headcount_mensal(df, 2025)
        for col in ("mes", "mes_label", "ativos_inicio", "admitidos", "desligados", "taxa_turnover"):
            assert col in hc.columns

    def test_dataframe_vazio_retorna_zeros(self):
        hc = calcular_headcount_mensal(pd.DataFrame(), 2025)
        assert len(hc) == 12
        assert (hc["ativos_inicio"] == 0).all()
        assert (hc["desligados"] == 0).all()

    def test_admitidos_no_mes_correto(self):
        df = pd.DataFrame({
            "nome": ["X"],
            "status": ["Ativo"],
            "equipe": ["TI"],
            "funcao": ["Dev"],
            "data_admissao": ["2025-03-15"],
            "data_demissao": [None],
            "salario_base": [3000.0],
            "motivo_saida": [None],
            "meses_empresa": [0],
        })
        hc = calcular_headcount_mensal(df, 2025)
        row = hc[hc["mes"] == 3].iloc[0]
        assert row["admitidos"] == 1

    def test_desligado_no_mes(self):
        df = pd.DataFrame({
            "nome": ["Y"],
            "status": ["Demitido"],
            "equipe": ["TI"],
            "funcao": ["Dev"],
            "data_admissao": ["2024-01-01"],
            "data_demissao": ["2025-06-15"],
            "salario_base": [3000.0],
            "motivo_saida": ["pedido_proprio"],
            "meses_empresa": [18],
        })
        hc = calcular_headcount_mensal(df, 2025)
        row = hc[hc["mes"] == 6].iloc[0]
        assert row["desligados"] == 1

    def test_taxa_turnover_zero_sem_desligados(self):
        df = _df_func()
        hc = calcular_headcount_mensal(df, 2025)
        assert (hc["taxa_turnover"] == 0.0).all()


class TestDistribuicaoMotivos:
    def test_vazio(self):
        df = pd.DataFrame(columns=["motivo_saida"])
        r = calcular_distribuicao_motivos(df)
        assert r.empty or "motivo" in r.columns

    def test_percentual_soma_100(self):
        df = pd.DataFrame({"motivo_saida": ["A", "A", "B", "C"]})
        r = calcular_distribuicao_motivos(df)
        assert r["percentual"].sum() == pytest.approx(100.0, abs=0.1)

    def test_motivo_mais_comum_primeiro(self):
        df = pd.DataFrame({"motivo_saida": ["A", "A", "A", "B"]})
        r = calcular_distribuicao_motivos(df)
        assert r.iloc[0]["motivo"] == "A"
        assert r.iloc[0]["total"] == 3

    def test_colunas_retornadas(self):
        df = pd.DataFrame({"motivo_saida": ["A"]})
        r = calcular_distribuicao_motivos(df)
        for col in ("motivo", "total", "percentual"):
            assert col in r.columns


class TestPorEquipe:
    def test_vazio(self):
        df = pd.DataFrame()
        r = calcular_por_equipe(df)
        assert r.empty

    def test_agrupa_por_equipe(self):
        df = pd.DataFrame({
            "nome": ["A", "B", "C"],
            "equipe": ["TI", "TI", "RH"],
            "salario_base": [3000.0, 3500.0, 2500.0],
            "meses_empresa": [12, 24, 6],
        })
        r = calcular_por_equipe(df)
        ti = r[r["equipe"] == "TI"].iloc[0]
        assert ti["desligamentos"] == 2

    def test_custo_estimado_fator(self):
        df = pd.DataFrame({
            "nome": ["A"],
            "equipe": ["TI"],
            "salario_base": [4000.0],
            "meses_empresa": [12],
        })
        r = calcular_por_equipe(df)
        assert r.iloc[0]["custo_estimado"] == pytest.approx(4000.0 * _FATOR_CUSTO_REPOSICAO)


def _hc_df(**kwargs):
    base = {
        "mes": list(range(1, 13)),
        "mes_label": ["Jan"] * 12,
        "ativos_inicio": [10] * 12,
        "admitidos": [0] * 12,
        "desligados": [0] * 12,
        "taxa_turnover": [0.0] * 12,
    }
    base.update(kwargs)
    return pd.DataFrame(base)


class TestKpis:
    def test_sem_demitidos(self):
        df_dem = pd.DataFrame(columns=["meses_empresa", "salario_base"])
        df_hc = _hc_df()
        kpis = calcular_kpis(df_dem, df_hc)
        assert isinstance(kpis, dict)
        assert kpis.get("total_desligados", 0) == 0

    def test_total_desligados(self):
        df_dem = pd.DataFrame({
            "meses_empresa": [12.0, 24.0],
            "salario_base": [3000.0, 3500.0],
            "motivo_saida": ["pedido_proprio", "demissao"],
        })
        deslig = [0] * 12
        deslig[0] = 2
        df_hc = _hc_df(desligados=deslig, taxa_turnover=[2.0] + [0.0] * 11)
        kpis = calcular_kpis(df_dem, df_hc)
        assert kpis["total_desligados"] == 2
