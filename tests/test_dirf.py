# -*- coding: utf-8 -*-
"""Testes para utils/dirf.py — cálculos de IRRF, INSS e geração de informes."""
import sys
import pytest
from unittest.mock import MagicMock


# ── mock streamlit e formatadores ──────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_deps(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)

    fmt = MagicMock()
    fmt.formatar_moeda = lambda v: f"R$ {v:.2f}"
    monkeypatch.setitem(sys.modules, "formatadores", fmt)
    monkeypatch.setitem(sys.modules, "utils.formatadores", fmt)


# ══════════════════════════════════════════════════════════════════════════════
# calcular_irrf_mensal — Tabela IRPF 2025
# ══════════════════════════════════════════════════════════════════════════════

class TestCalcularIrrfMensal:
    def _fn(self, base):
        from dirf import calcular_irrf_mensal
        return calcular_irrf_mensal(base)

    def test_isento_zero(self):
        # Base zero → isento
        assert self._fn(0.0) == 0.0

    def test_isento_abaixo_limite(self):
        # R$2.259,20 → isento (0%)
        assert self._fn(2259.20) == 0.0

    def test_isento_abaixo_do_minimo_tributavel(self):
        # Qualquer valor ≤ 2259.20 → 0
        assert self._fn(1000.0) == 0.0

    def test_faixa_7_5_pct(self):
        # Entre 2.259,21 e 2.826,65 → 7,5% - 169,44
        base = 2500.0
        esperado = max(0.0, 2500.0 * 0.075 - 169.44)
        resultado = self._fn(base)
        assert abs(resultado - esperado) < 0.01

    def test_faixa_15_pct(self):
        # Entre 2.826,66 e 3.751,05 → 15% - 381,44
        base = 3200.0
        esperado = max(0.0, 3200.0 * 0.15 - 381.44)
        resultado = self._fn(base)
        assert abs(resultado - esperado) < 0.01

    def test_faixa_22_5_pct(self):
        # Entre 3.751,06 e 4.664,68 → 22,5% - 662,77
        base = 4000.0
        esperado = max(0.0, 4000.0 * 0.225 - 662.77)
        resultado = self._fn(base)
        assert abs(resultado - esperado) < 0.01

    def test_faixa_maxima_27_5_pct(self):
        # Acima de 4.664,68 → 27,5% - 896,00
        base = 10000.0
        esperado = max(0.0, 10000.0 * 0.275 - 896.00)
        resultado = self._fn(base)
        assert abs(resultado - esperado) < 0.01

    def test_retorna_float(self):
        assert isinstance(self._fn(5000.0), float)

    def test_nao_negativo(self):
        # IRRF nunca pode ser negativo
        for base in [0, 100, 1000, 2259, 5000, 15000]:
            assert self._fn(float(base)) >= 0.0

    def test_monotonicamente_crescente(self):
        # Quanto maior a base, maior (ou igual) o IRRF
        bases = [0, 500, 1000, 2000, 2500, 3000, 4000, 5000, 10000]
        resultados = [self._fn(float(b)) for b in bases]
        for a, b in zip(resultados, resultados[1:]):
            assert b >= a, f"IRRF não crescente: {a} → {b}"


# ══════════════════════════════════════════════════════════════════════════════
# calcular_inss_mensal — tabela progressiva 2025
# ══════════════════════════════════════════════════════════════════════════════

class TestCalcularInssMensal:
    def _fn(self, salario):
        from dirf import calcular_inss_mensal
        return calcular_inss_mensal(salario)

    def test_zero_retorna_zero(self):
        assert self._fn(0.0) == 0.0

    def test_primeira_faixa_7_5(self):
        # Até R$1.518,00 → 7,5%
        esperado = round(1000.0 * 0.075, 2)
        assert self._fn(1000.0) == esperado

    def test_segunda_faixa_progressiva(self):
        # R$2.000 entra na 2ª faixa (9%)
        # Faixa 1: 1518 * 7.5% = 113.85
        # Faixa 2: (2000 - 1518) * 9% = 43.38
        esperado = round(1518.0 * 0.075 + (2000.0 - 1518.0) * 0.09, 2)
        assert self._fn(2000.0) == esperado

    def test_retorna_float_arredondado(self):
        resultado = self._fn(3000.0)
        assert isinstance(resultado, float)
        # deve ter no máximo 2 casas decimais (arredondado)
        assert resultado == round(resultado, 2)

    def test_nao_negativo(self):
        for s in [0, 500, 1518, 2793, 4190, 8157, 10000]:
            assert self._fn(float(s)) >= 0.0

    def test_progressivo_cresce_com_salario(self):
        bases = [500, 1518, 2000, 2793, 3500, 4190, 6000, 8157]
        resultados = [self._fn(float(b)) for b in bases]
        for a, b in zip(resultados, resultados[1:]):
            assert b >= a

    def test_teto_nao_cresce_alem_max(self):
        # Acima do teto de 8.157,41, a contribuição deve ser igual para qualquer valor
        inss_teto = self._fn(8157.41)
        inss_acima = self._fn(20000.0)
        assert inss_teto == inss_acima

    def test_salario_minimo(self):
        # R$1.518 → só faixa 1 (7,5%)
        esperado = round(1518.0 * 0.075, 2)
        assert self._fn(1518.0) == esperado


# ══════════════════════════════════════════════════════════════════════════════
# Integração IRRF × INSS (base real)
# ══════════════════════════════════════════════════════════════════════════════

class TestIntegracaoIrrfInss:
    def test_base_calculo_correta(self):
        """IRRF é calculado sobre (salário - INSS)."""
        from dirf import calcular_irrf_mensal, calcular_inss_mensal
        salario = 5000.0
        inss = calcular_inss_mensal(salario)
        base_irrf = salario - inss
        irrf = calcular_irrf_mensal(base_irrf)
        assert irrf >= 0.0
        assert irrf < salario  # IRRF < salário bruto

    def test_salario_baixo_isento_de_irrf(self):
        """Salário mínimo gera INSS mas não gera IRRF."""
        from dirf import calcular_irrf_mensal, calcular_inss_mensal
        salario = 1518.0
        inss = calcular_inss_mensal(salario)
        base = salario - inss
        assert calcular_irrf_mensal(base) == 0.0


# ══════════════════════════════════════════════════════════════════════════════
# Constantes / tabela IRPF
# ══════════════════════════════════════════════════════════════════════════════

class TestTabelaIrpf:
    def test_tabela_tem_5_faixas(self):
        from dirf import _IRPF_TABELA_2025
        assert len(_IRPF_TABELA_2025) == 5

    def test_ultima_faixa_inf(self):
        from dirf import _IRPF_TABELA_2025
        import math
        assert math.isinf(_IRPF_TABELA_2025[-1][0])

    def test_aliquotas_em_ordem_crescente(self):
        from dirf import _IRPF_TABELA_2025
        aliquotas = [f[1] for f in _IRPF_TABELA_2025]
        assert aliquotas == sorted(aliquotas)
