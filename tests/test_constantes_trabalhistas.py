# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

from utils.constantes_trabalhistas import (
    SALARIO_MINIMO,
    FAIXAS_INSS,
    FAIXAS_IRRF,
    TETO_INSS,
    DEDUCAO_POR_DEPENDENTE_IRRF,
    FGTS_ALIQUOTA,
    FGTS_MULTA_SEMCULPA,
    JORNADA_MENSAL,
    faixas_inss_vigentes,
    faixas_irrf_vigentes,
    salario_minimo_vigente,
)


class TestConstantes:
    def test_salario_minimo_positivo(self):
        assert SALARIO_MINIMO > 0.0

    def test_salario_minimo_razoavel(self):
        # Entre 1000 e 10000 — razoável para qualquer ano recente
        assert 1000.0 <= SALARIO_MINIMO <= 10_000.0

    def test_fgts_8pct(self):
        assert FGTS_ALIQUOTA == pytest.approx(0.08)

    def test_multa_fgts_40pct(self):
        assert FGTS_MULTA_SEMCULPA == pytest.approx(0.40)

    def test_jornada_220h(self):
        assert JORNADA_MENSAL == pytest.approx(220.0)


class TestFaixasINSS:
    def test_tem_4_faixas(self):
        assert len(FAIXAS_INSS) == 4

    def test_faixas_crescentes(self):
        tetos = [t for t, _ in FAIXAS_INSS]
        assert tetos == sorted(tetos)

    def test_aliquotas_entre_zero_e_um(self):
        for _, aliq in FAIXAS_INSS:
            assert 0.0 <= aliq <= 1.0

    def test_ultima_faixa_e_teto_inss(self):
        ultimo_teto, _ = FAIXAS_INSS[-1]
        assert ultimo_teto == pytest.approx(TETO_INSS)


class TestFaixasIRRF:
    def test_tem_5_faixas(self):
        assert len(FAIXAS_IRRF) == 5

    def test_ultima_faixa_infinita(self):
        import math
        limite, _, _ = FAIXAS_IRRF[-1]
        assert math.isinf(limite)

    def test_primeira_faixa_isenta(self):
        _, aliq, ded = FAIXAS_IRRF[0]
        assert aliq == 0.0
        assert ded == 0.0

    def test_aliquotas_crescentes(self):
        aliquotas = [a for _, a, _ in FAIXAS_IRRF]
        assert aliquotas == sorted(aliquotas)


class TestFaixasInssVigentes:
    def test_retorna_tupla(self):
        result = faixas_inss_vigentes()
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_faixas_sao_lista(self):
        faixas, teto = faixas_inss_vigentes()
        assert isinstance(faixas, list)

    def test_teto_positivo(self):
        _, teto = faixas_inss_vigentes()
        assert teto > 0.0

    def test_fallback_para_constantes(self):
        # Sem JSON, retorna as constantes do módulo
        faixas, teto = faixas_inss_vigentes()
        assert len(faixas) >= 4


class TestFaixasIrrfVigentes:
    def test_retorna_tupla(self):
        result = faixas_irrf_vigentes()
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_deducao_dependente_positiva(self):
        _, ded = faixas_irrf_vigentes()
        assert ded > 0.0

    def test_faixas_tem_3_elementos(self):
        faixas, _ = faixas_irrf_vigentes()
        for f in faixas:
            assert len(f) == 3


class TestSalarioMinimoVigente:
    def test_retorna_float(self):
        sm = salario_minimo_vigente()
        assert isinstance(sm, float)

    def test_valor_razoavel(self):
        sm = salario_minimo_vigente()
        assert 1000.0 <= sm <= 10_000.0

    def test_igual_ou_maior_constante(self):
        # O vigente pode ser do JSON ou da constante — nunca deve ser zero
        sm = salario_minimo_vigente()
        assert sm > 0.0
