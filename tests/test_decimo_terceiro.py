# -*- coding: utf-8 -*-
"""
tests/test_decimo_terceiro.py
Testes unitários para utils/decimo_terceiro.py — cálculos trabalhistas.

Executar:
    pytest tests/test_decimo_terceiro.py -v
"""
import pytest
from datetime import date


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: calcular_inss
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularINSS:
    def test_salario_zero_retorna_zero(self):
        from utils.decimo_terceiro import calcular_inss
        assert calcular_inss(0.0) == 0.0

    def test_salario_negativo_retorna_zero(self):
        from utils.decimo_terceiro import calcular_inss
        assert calcular_inss(-100.0) == 0.0

    def test_salario_minimo_2026_aliquota_75(self):
        """R$1.621 (salário mínimo 2026) → aplica 7,5% sobre toda a faixa."""
        from utils.decimo_terceiro import calcular_inss
        inss = calcular_inss(1621.00)
        assert inss == pytest.approx(round(1621.00 * 0.075, 2), abs=0.01)

    def test_salario_progressivo_duas_faixas(self):
        """R$2.200 cruza as faixas 1 e 2 — cálculo progressivo 2026."""
        from utils.decimo_terceiro import calcular_inss
        inss = calcular_inss(2200.00)
        # Faixa 1 (2026): 1621 × 7,5% = 121.575
        # Faixa 2: (2200 - 1621) × 9% = 52.11
        esperado = round(1621.00 * 0.075 + (2200.00 - 1621.00) * 0.09, 2)
        assert inss == pytest.approx(esperado, abs=0.01)

    def test_inss_nao_excede_teto(self):
        """Salário acima do teto → INSS bate no teto da última faixa (2026: R$8.475,55)."""
        from utils.decimo_terceiro import calcular_inss
        inss_alto = calcular_inss(50_000.00)
        inss_teto = calcular_inss(8_475.55)
        assert inss_alto == inss_teto  # loop encerra no teto da tabela

    def test_resultado_e_float_com_duas_casas(self):
        from utils.decimo_terceiro import calcular_inss
        resultado = calcular_inss(3000.00)
        assert isinstance(resultado, float)
        assert resultado == round(resultado, 2)


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: calcular_decimo_terceiro
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularDecimoTerceiro:
    def test_ano_completo_12_meses(self):
        from utils.decimo_terceiro import calcular_decimo_terceiro
        resultado = calcular_decimo_terceiro(
            salario_base=3000.00,
            admissao=date(2025, 1, 1),
            referencia=date(2025, 12, 31),
        )
        assert resultado["meses_computados"] == 12   # ✅ FIX: era "meses_direito"
        assert resultado["valor_bruto"] == 3000.00

    def test_admissao_meio_do_ano_6_meses(self):
        from utils.decimo_terceiro import calcular_decimo_terceiro
        resultado = calcular_decimo_terceiro(
            salario_base=2400.00,
            admissao=date(2025, 7, 1),
            referencia=date(2025, 12, 31),
        )
        assert resultado["meses_computados"] == 6    # ✅ FIX: era "meses_direito"
        assert resultado["valor_bruto"] == pytest.approx(1200.00, abs=0.02)

    def test_primeira_parcela_metade_do_bruto(self):
        """1ª parcela = 50% do bruto PROPORCIONAL (não do salário base).
        Para 12 meses: bruto == salário_base, então 1ª parcela == salário_base/2.
        Para meses < 12: 1ª parcela < salário_base/2 (correção do bug anterior).
        """
        from utils.decimo_terceiro import calcular_decimo_terceiro
        # 12 meses — bruto = salário_base → parcela = 1500
        r12 = calcular_decimo_terceiro(
            salario_base=3000.00,
            admissao=date(2025, 1, 1),
            referencia=date(2025, 12, 31),
        )
        assert r12["primeira_parcela"] == pytest.approx(1500.00, abs=0.02)
        assert r12["liquido_total"] <= r12["valor_bruto"]  # nunca superestima

        # 4 meses — bruto = 1000 → parcela = 500, não 1500
        r4 = calcular_decimo_terceiro(
            salario_base=3000.00,
            admissao=date(2025, 9, 1),
            referencia=date(2025, 12, 31),
        )
        assert r4["primeira_parcela"] == pytest.approx(r4["valor_bruto"] * 0.5, abs=0.02)
        assert r4["liquido_total"] <= r4["valor_bruto"]    # nunca superestima

    def test_segunda_parcela_desconta_inss_e_irrf(self):
        from utils.decimo_terceiro import calcular_decimo_terceiro
        resultado = calcular_decimo_terceiro(
            salario_base=3000.00,
            admissao=date(2025, 1, 1),
            referencia=date(2025, 12, 31),
        )
        # Segunda parcela = bruto - 1ª parcela - INSS - IRRF
        esperado = (resultado["valor_bruto"]
                    - resultado["primeira_parcela"]
                    - resultado["inss_13"]          # ✅ FIX: era "inss_segunda_parcela"
                    - resultado["irrf_13"])
        # segunda_parcela_liquida pode ser max(0, esperado)
        assert resultado["segunda_parcela_liquida"] == pytest.approx(  # ✅ FIX: era "segunda_parcela"
            max(0, esperado), abs=0.02
        )

    def test_salario_zero_retorna_zeros(self):
        from utils.decimo_terceiro import calcular_decimo_terceiro
        resultado = calcular_decimo_terceiro(
            salario_base=0.0,
            admissao=date(2025, 1, 1),
            referencia=date(2025, 12, 31),
        )
        assert resultado["valor_bruto"] == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: calcular_aviso_previo
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularAvisoPrevio:
    def test_menos_de_1_ano_30_dias(self):
        from utils.decimo_terceiro import calcular_aviso_previo
        resultado = calcular_aviso_previo(
            salario_base=3000.00,
            admissao=date(2025, 6, 1),
            referencia=date(2025, 11, 30),
        )
        assert resultado["dias_total"] == 30     # ✅ FIX: era "dias_aviso"

    def test_5_anos_45_dias(self):
        """5 anos completos: 30 + 5×3 = 45 dias."""
        from utils.decimo_terceiro import calcular_aviso_previo
        resultado = calcular_aviso_previo(
            salario_base=3000.00,
            admissao=date(2020, 1, 1),
            referencia=date(2025, 1, 1),
        )
        assert resultado["dias_total"] == 45     # ✅ FIX: era "dias_aviso"

    def test_maximo_90_dias(self):
        """Mais de 20 anos: aviso não passa de 90 dias (Lei 12.506/2011)."""
        from utils.decimo_terceiro import calcular_aviso_previo
        resultado = calcular_aviso_previo(
            salario_base=3000.00,
            admissao=date(2000, 1, 1),
            referencia=date(2025, 1, 1),
        )
        assert resultado["dias_total"] <= 90     # ✅ FIX: era "dias_aviso"


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: calcular_ferias_proporcionais
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularFeriasProporcionais:
    def test_12_meses_aquisitivos_30_dias(self):
        from utils.decimo_terceiro import calcular_ferias_proporcionais
        resultado = calcular_ferias_proporcionais(
            salario_base=3000.00,
            admissao=date(2024, 1, 1),
            referencia=date(2025, 1, 1),
        )
        assert resultado["dias_proporcional"] == 0   # ✅ FIX: era "dias_ferias" — período completo
        # Após 12 meses exatos o período aquisitivo fechou → dias_proporcional=0,
        # mas dias_vencidas=30 (1 período completo não gozado)
        assert resultado["dias_vencidas"] == 30.0

    def test_6_meses_aquisitivos_15_dias(self):
        from utils.decimo_terceiro import calcular_ferias_proporcionais
        resultado = calcular_ferias_proporcionais(
            salario_base=2000.00,
            admissao=date(2024, 7, 1),
            referencia=date(2025, 1, 1),
        )
        assert resultado["dias_proporcional"] == 15.0  # ✅ FIX: era "dias_ferias"

    def test_valor_com_terco_constitucional(self):
        from utils.decimo_terceiro import calcular_ferias_proporcionais
        resultado = calcular_ferias_proporcionais(
            salario_base=3000.00,
            admissao=date(2024, 7, 1),
            referencia=date(2025, 1, 1),
        )
        # valor_proporcional_total = base + 1/3
        assert resultado["valor_proporcional_total"] > resultado["valor_proporcional_base"]  # ✅ FIX
        assert resultado["valor_proporcional_total"] == pytest.approx(
            resultado["valor_proporcional_base"] * (4 / 3), abs=0.05
        )
