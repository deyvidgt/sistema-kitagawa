# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

from utils.folha_mensal import calcular_folha_funcionario, HORAS_MES, FGTS_RATE


class TestChaves:
    def test_retorna_todas_chaves(self):
        r = calcular_folha_funcionario(3000.0)
        for k in (
            "salario_base", "horas_extras_50", "horas_extras_100",
            "adicional_noturno", "adicional_periculosidade", "adicional_insalubridade",
            "outros_proventos", "total_proventos",
            "desconto_falta", "inss", "irrf", "desconto_vt", "total_descontos",
            "fgts", "liquido",
        ):
            assert k in r, f"chave ausente: {k}"


class TestSalarioBase:
    def test_total_proventos_so_salario(self):
        r = calcular_folha_funcionario(2000.0)
        assert r["total_proventos"] == pytest.approx(2000.0)

    def test_salario_no_retorno(self):
        r = calcular_folha_funcionario(2500.0)
        assert r["salario_base"] == 2500.0

    def test_liquido_menor_que_bruto(self):
        r = calcular_folha_funcionario(3000.0)
        assert r["liquido"] < r["total_proventos"]

    def test_liquido_nunca_negativo(self):
        # Salário mínimo com faltas extremas deve resultar em no mínimo 0
        r = calcular_folha_funcionario(1621.0, faltas=30)
        assert r["liquido"] >= 0.0


class TestHorasExtras:
    def test_he50_calculado(self):
        # valor_hora = 2000/220 = 9.09; he50 = 2h × 9.09 × 1.5 = 27.27
        r = calcular_folha_funcionario(2000.0, horas_extras_50=2.0)
        expected = 2000.0 / HORAS_MES * 1.5 * 2.0
        assert r["horas_extras_50"] == pytest.approx(expected, rel=1e-4)

    def test_he100_calculado(self):
        r = calcular_folha_funcionario(2000.0, horas_extras_100=1.0)
        expected = 2000.0 / HORAS_MES * 2.0 * 1.0
        assert r["horas_extras_100"] == pytest.approx(expected, rel=1e-4)

    def test_he_aumenta_total_proventos(self):
        sem = calcular_folha_funcionario(3000.0)
        com = calcular_folha_funcionario(3000.0, horas_extras_50=5.0)
        assert com["total_proventos"] > sem["total_proventos"]


class TestAdicionais:
    def test_periculosidade_30pct(self):
        r = calcular_folha_funcionario(3000.0, adicional_periculosidade=True)
        assert r["adicional_periculosidade"] == pytest.approx(3000.0 * 0.30)

    def test_sem_periculosidade_zero(self):
        r = calcular_folha_funcionario(3000.0, adicional_periculosidade=False)
        assert r["adicional_periculosidade"] == 0.0

    def test_insalubridade_minimo(self):
        from utils.folha_mensal import SALARIO_MINIMO
        r = calcular_folha_funcionario(3000.0, adicional_insalubridade="minimo")
        assert r["adicional_insalubridade"] == pytest.approx(SALARIO_MINIMO * 0.10)

    def test_insalubridade_maximo(self):
        from utils.folha_mensal import SALARIO_MINIMO
        r = calcular_folha_funcionario(3000.0, adicional_insalubridade="maximo")
        assert r["adicional_insalubridade"] == pytest.approx(SALARIO_MINIMO * 0.40)

    def test_insalubridade_vazia_zero(self):
        r = calcular_folha_funcionario(3000.0, adicional_insalubridade="")
        assert r["adicional_insalubridade"] == 0.0


class TestDescontos:
    def test_desconto_falta(self):
        r = calcular_folha_funcionario(3000.0, faltas=3)
        expected = 3000.0 / 30 * 3
        assert r["desconto_falta"] == pytest.approx(expected)

    def test_sem_faltas_zero(self):
        r = calcular_folha_funcionario(3000.0, faltas=0)
        assert r["desconto_falta"] == 0.0

    def test_vt_teto_6pct(self):
        # VT = 500, mas teto = 3000 × 0.06 = 180
        r = calcular_folha_funcionario(3000.0, vt=500.0)
        assert r["desconto_vt"] == pytest.approx(3000.0 * 0.06)

    def test_vt_abaixo_teto(self):
        # VT = 100, teto = 3000 × 0.06 = 180 → desconta 100
        r = calcular_folha_funcionario(3000.0, vt=100.0)
        assert r["desconto_vt"] == pytest.approx(100.0)

    def test_inss_positivo(self):
        r = calcular_folha_funcionario(3000.0)
        assert r["inss"] > 0.0


class TestFGTS:
    def test_fgts_8pct(self):
        r = calcular_folha_funcionario(3000.0)
        assert r["fgts"] == pytest.approx(3000.0 * FGTS_RATE)

    def test_fgts_sobre_bruto_sem_faltas(self):
        # base_inss = total_proventos - desconto_falta = 3000 - 0 = 3000
        r = calcular_folha_funcionario(3000.0)
        assert r["fgts"] == pytest.approx(r["total_proventos"] * FGTS_RATE)


class TestLiquido:
    def test_liquido_formula(self):
        r = calcular_folha_funcionario(3000.0)
        esperado = r["total_proventos"] - r["total_descontos"]
        assert r["liquido"] == pytest.approx(max(0.0, esperado))

    def test_outros_proventos_aumentam_liquido(self):
        sem = calcular_folha_funcionario(3000.0)
        com = calcular_folha_funcionario(3000.0, outros_proventos=200.0)
        assert com["liquido"] > sem["liquido"]
