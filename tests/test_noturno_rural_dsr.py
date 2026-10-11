# -*- coding: utf-8 -*-
"""Adicional noturno configurável (rural/urbano) e DSR sobre o valor das extras."""
from datetime import date, time

import pandas as pd
import pytest

import utils.calculos_pagamento as cp


def _usar_regra(monkeypatch, chave):
    import utils.db_config as dbc
    monkeypatch.setattr(dbc, "get_configuracao",
                        lambda k, default=None: chave if k == "regra_noturno" else default)


class TestRegraNoturno:
    def test_padrao_rural_lavoura(self, monkeypatch):
        _usar_regra(monkeypatch, None)
        assert cp.regra_noturno() == (time(21, 0), time(5, 0), 0.25)

    def test_chave_invalida_cai_no_padrao(self, monkeypatch):
        _usar_regra(monkeypatch, "xyz")
        assert cp.regra_noturno() == cp.REGRAS_NOTURNO["rural_lavoura"]

    def test_lavoura_conta_a_partir_das_21h(self, monkeypatch):
        _usar_regra(monkeypatch, "rural_lavoura")
        assert cp.calcular_adicional_noturno(time(14), time(23, 30), date(2026, 10, 7)) == 2.5
        assert cp.calcular_adicional_noturno(time(20), time(22), date(2026, 10, 7)) == 1.0

    def test_pecuaria_20h_as_4h(self, monkeypatch):
        _usar_regra(monkeypatch, "rural_pecuaria")
        assert cp.calcular_adicional_noturno(time(19), time(5), date(2026, 10, 7)) == 8.0

    def test_urbana_22h_as_5h(self, monkeypatch):
        _usar_regra(monkeypatch, "urbana")
        assert cp.calcular_adicional_noturno(time(20), time(6), date(2026, 10, 7)) == 7.0

    def test_valor_usa_percentual_da_regra(self, monkeypatch):
        _usar_regra(monkeypatch, "rural_lavoura")
        r = cp.calcular_pagamento_horas(0, 0, 0, 4, 2200.0)   # hora R$ 10
        assert r["valor_noturno"] == 10.0                      # 4 h × 10 × 25%
        _usar_regra(monkeypatch, "urbana")
        r = cp.calcular_pagamento_horas(0, 0, 0, 4, 2200.0)
        assert r["valor_noturno"] == 8.0                       # 4 h × 10 × 20%


class TestDsrValorExtras:
    def test_formula_mensal(self):
        # Out/2026: 4 domingos + 12/10 (feriado) = 5 descansos; 26 dias úteis.
        df = pd.DataFrame([
            {"data": "2026-10-06", "extra_50": 2.0, "extra_100": 0.0},   # R$ 30
            {"data": "2026-10-13", "extra_50": 0.0, "extra_100": 4.0},   # R$ 80
        ])
        r = cp.calcular_dsr_mensal(df, 2200.0)
        assert r["valor_dsr"] == pytest.approx(110 * 5 / 26, abs=0.01)
        assert r["semanas_com_extra"] == 2
        assert sum(s["valor_extras"] for s in r["detalhe_semanas"]) == pytest.approx(110.0)

    def test_meses_diferentes_somados_cada_um_com_seu_fator(self):
        # Cada mês usa os próprios domingos/feriados (os que obter_feriados() devolver).
        descanso_fev = cp._dias_descanso_mes(2026, 2)
        descanso_out = cp._dias_descanso_mes(2026, 10)
        df = pd.DataFrame([
            {"data": "2026-02-10", "extra_50": 2.0, "extra_100": 0.0},
            {"data": "2026-10-06", "extra_50": 2.0, "extra_100": 0.0},
        ])
        r = cp.calcular_dsr_mensal(df, 2200.0)
        esperado = 30 * descanso_fev / (28 - descanso_fev) + 30 * descanso_out / (31 - descanso_out)
        assert r["valor_dsr"] == pytest.approx(esperado, abs=0.01)

    def test_sem_extras_zero(self):
        df = pd.DataFrame([{"data": "2026-10-06", "extra_50": 0.0, "extra_100": 0.0}])
        assert cp.calcular_dsr_mensal(df, 2200.0)["valor_dsr"] == 0.0
