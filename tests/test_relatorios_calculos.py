# -*- coding: utf-8 -*-
import sys
import pathlib
from datetime import time

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pandas as pd
import pytest

from utils.relatorios_calculos import (
    calcular_metricas_presenca,
    converter_str_para_time,
    aplicar_ferias_no_ponto,
)


class TestCalcularMetricasPresenca:
    def test_vazio(self):
        r = calcular_metricas_presenca(pd.DataFrame(columns=["entrada"]))
        assert r == {"total": 0, "trabalhados": 0, "folgas": 0, "ferias": 0}

    def test_so_trabalho(self):
        df = pd.DataFrame({"entrada": ["08:00", "08:00", "08:00"]})
        r = calcular_metricas_presenca(df)
        assert r["total"] == 3
        assert r["trabalhados"] == 3
        assert r["folgas"] == 0
        assert r["ferias"] == 0

    def test_com_folgas(self):
        df = pd.DataFrame({"entrada": ["08:00", "FOLGA", "08:00", "FOLGA"]})
        r = calcular_metricas_presenca(df)
        assert r["total"] == 4
        assert r["folgas"] == 2
        assert r["trabalhados"] == 2

    def test_com_ferias(self):
        df = pd.DataFrame({"entrada": ["08:00", "FÉRIAS", "FÉRIAS"]})
        r = calcular_metricas_presenca(df)
        assert r["ferias"] == 2
        assert r["trabalhados"] == 1

    def test_misto(self):
        df = pd.DataFrame({"entrada": ["08:00", "FOLGA", "FÉRIAS", "08:00"]})
        r = calcular_metricas_presenca(df)
        assert r["total"] == 4
        assert r["trabalhados"] == 2
        assert r["folgas"] == 1
        assert r["ferias"] == 1

    def test_soma_correta(self):
        df = pd.DataFrame({"entrada": ["08:00"] * 5 + ["FOLGA"] * 2 + ["FÉRIAS"] * 3})
        r = calcular_metricas_presenca(df)
        assert r["trabalhados"] + r["folgas"] + r["ferias"] == r["total"]


class TestConverterStrParaTime:
    def test_hora_valida(self):
        r = converter_str_para_time("08:30")
        assert r == time(8, 30)

    def test_meia_noite(self):
        r = converter_str_para_time("00:00")
        assert r == time(0, 0)

    def test_folga_retorna_none(self):
        assert converter_str_para_time("FOLGA") is None

    def test_ferias_retorna_none(self):
        assert converter_str_para_time("FÉRIAS") is None

    def test_vazio_retorna_none(self):
        assert converter_str_para_time("") is None

    def test_nan_retorna_none(self):
        import numpy as np
        assert converter_str_para_time(float("nan")) is None
        assert converter_str_para_time(None) is None

    def test_formato_invalido_retorna_none(self):
        assert converter_str_para_time("oito horas") is None


class TestAplicarFeriasNoPonto:
    def _ponto(self):
        return pd.DataFrame({
            "data": ["2026-01-05", "2026-01-06", "2026-01-07"],
            "entrada": ["08:00", "08:00", "08:00"],
            "saida":   ["17:00", "17:00", "17:00"],
        })

    def _ferias(self):
        return pd.DataFrame({
            "data_inicio": ["2026-01-06"],
            "data_fim":    ["2026-01-07"],
        })

    def test_ponto_vazio_retorna_ponto(self):
        df_ferias = self._ferias()
        r = aplicar_ferias_no_ponto(pd.DataFrame(columns=["data", "entrada"]), df_ferias)
        assert r.empty

    def test_ferias_vazio_retorna_ponto_intacto(self):
        df_ponto = self._ponto()
        r = aplicar_ferias_no_ponto(df_ponto, pd.DataFrame(columns=["data_inicio", "data_fim"]))
        assert (r["entrada"] == df_ponto["entrada"]).all()

    def test_dias_ferias_marcados(self):
        df_ponto = self._ponto()
        df_ferias = self._ferias()
        r = aplicar_ferias_no_ponto(df_ponto, df_ferias)
        ferias_rows = r[r["entrada"] == "FÉRIAS"]
        # dias 2026-01-06 e 2026-01-07 devem virar FÉRIAS
        assert len(ferias_rows) == 2

    def test_dia_antes_ferias_intacto(self):
        df_ponto = self._ponto()
        df_ferias = self._ferias()
        r = aplicar_ferias_no_ponto(df_ponto, df_ferias)
        row = r[r["data"] == "2026-01-05"].iloc[0]
        assert row["entrada"] == "08:00"
