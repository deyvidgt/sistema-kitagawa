# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest
from datetime import date

from utils.provisoes import calcular_provisoes_funcionario

_SALARIO = 3000.0
_REF = date(2026, 6, 1)
_ADM_12M = "2025-06-01"   # exatamente 12 meses antes
_ADM_6M  = "2025-12-01"   # 6 meses antes
_ADM_0M  = _REF.isoformat()  # mesmo dia


class TestChaves:
    def test_retorna_todas_chaves(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_12M, _REF)
        esperadas = [
            "meses_trabalhados", "decimo_proporcional", "ferias_proporcionais",
            "fgts_acumulado", "multa_fgts_40pct", "aviso_previo", "total_provisao",
        ]
        for k in esperadas:
            assert k in r, f"chave ausente: {k}"


class TestMeses:
    def test_zero_meses_admissao_hoje(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_0M, _REF)
        assert r["meses_trabalhados"] == 0

    def test_doze_meses(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_12M, _REF)
        assert r["meses_trabalhados"] == 12

    def test_seis_meses(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_6M, _REF)
        assert r["meses_trabalhados"] == 6

    def test_data_invalida_zerado(self):
        r = calcular_provisoes_funcionario(_SALARIO, "data-invalida", _REF)
        assert r["meses_trabalhados"] == 0


class TestFGTS:
    def test_fgts_zero_admissao_hoje(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_0M, _REF)
        assert r["fgts_acumulado"] == pytest.approx(0.0)

    def test_fgts_12_meses(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_12M, _REF)
        # 3000 × 0.08 × 12 = 2880
        assert r["fgts_acumulado"] == pytest.approx(2880.0, rel=1e-3)

    def test_fgts_6_meses(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_6M, _REF)
        # 3000 × 0.08 × 6 = 1440
        assert r["fgts_acumulado"] == pytest.approx(1440.0, rel=1e-3)


class TestMulta:
    def test_multa_40pct_do_fgts(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_12M, _REF)
        assert r["multa_fgts_40pct"] == pytest.approx(r["fgts_acumulado"] * 0.40, rel=1e-3)

    def test_multa_zero_sem_fgts(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_0M, _REF)
        assert r["multa_fgts_40pct"] == pytest.approx(0.0)


class TestAvisoPrevio:
    def test_aviso_igual_salario(self):
        r = calcular_provisoes_funcionario(2500.0, _ADM_12M, _REF)
        assert r["aviso_previo"] == pytest.approx(2500.0)


class TestTotal:
    def test_total_igual_soma_componentes(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_12M, _REF)
        soma = (r["decimo_proporcional"] + r["ferias_proporcionais"] +
                r["fgts_acumulado"] + r["multa_fgts_40pct"] + r["aviso_previo"])
        assert r["total_provisao"] == pytest.approx(soma, abs=0.02)

    def test_total_positivo(self):
        r = calcular_provisoes_funcionario(_SALARIO, _ADM_12M, _REF)
        assert r["total_provisao"] > 0

    def test_valores_arredondados_2_casas(self):
        r = calcular_provisoes_funcionario(1234.56, _ADM_12M, _REF)
        for k, v in r.items():
            if isinstance(v, float):
                assert round(v, 2) == v, f"{k} tem mais de 2 casas: {v}"
