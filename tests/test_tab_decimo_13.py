# -*- coding: utf-8 -*-
"""
test_tab_decimo_13.py
======================
Testes para tab_decimo_13.py e calcular_decimo_terceiro (calculos_trabalhistas.py).

Cobre:
  — calcular_decimo_terceiro()     todos os cenários de proporcionalidade
  — _meses_trabalhados_no_ano()    contagem com regra ≥15 dias
  — 1ª parcela                     50% do bruto proporcional (não do salário base)
  — INSS sobre 2ª parcela          progressivo
  — IRRF sobre 2ª parcela          isento abaixo do piso
  — Ano completo (12/12)           funcionário desde jan
  — Proporcional meio do ano       admitido em julho (6/12)
  — Admissão no mês de referência  regra dos 15 dias
  — Validações                     salário negativo, admissão futura

Executar:
    pytest test_tab_decimo_13.py -v
"""
import sys
import pytest
from datetime import date
from unittest.mock import MagicMock

# ── mock streamlit ──────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


def _dec(salario=3000.0, admissao=date(2024, 1, 1),
         referencia=date(2025, 12, 1), ano=2025):
    from calculos_trabalhistas import calcular_decimo_terceiro
    return calcular_decimo_terceiro(salario, admissao, referencia=referencia, ano=ano)


# ═══════════════════════════════════════════════════════════════════════════════
# _meses_trabalhados_no_ano — regra dos 15 dias
# ═══════════════════════════════════════════════════════════════════════════════
class TestMesesTrabalhados:

    def _meses(self, admissao, referencia):
        from calculos_trabalhistas import _meses_trabalhados_no_ano
        return _meses_trabalhados_no_ano(admissao, referencia)

    def test_ano_completo_retorna_12(self):
        assert self._meses(date(2024, 1, 1), date(2025, 12, 1)) == 12

    def test_admissao_jan_1_retorna_12(self):
        assert self._meses(date(2025, 1, 1), date(2025, 12, 31)) == 12

    def test_admissao_julho_retorna_6(self):
        # Admitido em 01/07 → meses jul–dez = 6
        assert self._meses(date(2025, 7, 1), date(2025, 12, 31)) == 6

    def test_admissao_no_dia_16_conta_mes(self):
        # Admitido dia 16 → 16 dias no mês ≥ 15 → conta
        assert self._meses(date(2025, 6, 16), date(2025, 12, 31)) >= 6

    def test_admissao_no_dia_17_conta_mes(self):
        assert self._meses(date(2025, 11, 17), date(2025, 12, 31)) >= 1

    def test_admissao_no_dia_16_dezembro_conta(self):
        # 16/12 → 16 dias em dez ≥ 15 → deve contar
        meses = self._meses(date(2025, 12, 16), date(2025, 12, 31))
        assert meses >= 1

    def test_admissao_no_dia_17_nao_conta_mes_parcial(self):
        # Admitido dia 17 de novembro: novembro tem 14 dias (17–30) → não conta
        meses = self._meses(date(2025, 11, 17), date(2025, 12, 1))
        # novembro: 30-17+1 = 14 dias < 15 → não conta; dezembro = 1 mês total
        assert meses <= 1

    def test_admissao_posterior_ao_ano_retorna_0(self):
        # Admitido em 2026, referência em 2025
        assert self._meses(date(2026, 1, 1), date(2025, 12, 31)) == 0

    def test_retorna_int(self):
        assert isinstance(self._meses(date(2025, 1, 1), date(2025, 12, 1)), int)

    def test_nao_ultrapassa_12(self):
        assert self._meses(date(2020, 1, 1), date(2025, 12, 31)) <= 12


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_decimo_terceiro — estrutura do retorno
# ═══════════════════════════════════════════════════════════════════════════════
class TestDecimoCamposRetorno:

    def test_retorna_dict(self):
        assert isinstance(_dec(), dict)

    def test_chaves_obrigatorias(self):
        r = _dec()
        for k in ("meses_computados", "valor_bruto", "primeira_parcela",
                  "segunda_parcela_bruta", "segunda_parcela_liquida",
                  "inss_13", "irrf_13", "liquido_total",
                  "proporcional", "fracao"):
            assert k in r, f"Chave '{k}' ausente"

    def test_fracao_formato(self):
        r = _dec()
        assert "/" in r["fracao"]
        partes = r["fracao"].split("/")
        assert partes[1] == "12"

    def test_proporcional_false_para_12_meses(self):
        r = _dec(admissao=date(2024, 1, 1), referencia=date(2025, 12, 31))
        assert r["proporcional"] is False

    def test_proporcional_true_para_menos_de_12(self):
        r = _dec(admissao=date(2025, 7, 1), referencia=date(2025, 12, 31))
        assert r["proporcional"] is True

    def test_retorna_float_valores(self):
        r = _dec()
        for k in ("valor_bruto", "primeira_parcela", "liquido_total"):
            assert isinstance(r[k], float), f"{k} deve ser float"


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_decimo_terceiro — ano completo (12 avos)
# ═══════════════════════════════════════════════════════════════════════════════
class TestDecimoAnoCompleto:

    def test_bruto_igual_salario_base(self):
        r = _dec(salario=3000.0, admissao=date(2024, 1, 1),
                 referencia=date(2025, 12, 31))
        assert abs(r["valor_bruto"] - 3000.0) < 0.10

    def test_primeira_parcela_50_porcento_do_bruto(self):
        r = _dec(salario=3000.0, admissao=date(2024, 1, 1),
                 referencia=date(2025, 12, 31))
        assert abs(r["primeira_parcela"] - r["valor_bruto"] * 0.5) < 0.05

    def test_segunda_parcela_bruta_50_porcento(self):
        r = _dec(salario=3000.0, admissao=date(2024, 1, 1),
                 referencia=date(2025, 12, 31))
        assert abs(r["segunda_parcela_bruta"] - r["valor_bruto"] * 0.5) < 0.05

    def test_inss_sobre_valor_bruto(self):
        from calculos_trabalhistas import calcular_inss
        r = _dec(salario=3000.0, admissao=date(2024, 1, 1),
                 referencia=date(2025, 12, 31))
        inss_esperado = calcular_inss(r["valor_bruto"])
        assert abs(r["inss_13"] - inss_esperado) < 0.10

    def test_liquido_total_positivo(self):
        r = _dec(salario=3000.0)
        assert r["liquido_total"] > 0.0

    def test_liquido_menor_que_bruto(self):
        r = _dec(salario=3000.0)
        assert r["liquido_total"] < r["valor_bruto"]

    def test_meses_computados_12(self):
        r = _dec(admissao=date(2024, 1, 1), referencia=date(2025, 12, 31))
        assert r["meses_computados"] == 12


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_decimo_terceiro — proporcional (admitido no meio do ano)
# ═══════════════════════════════════════════════════════════════════════════════
class TestDecimoProporcionais:

    def test_6_avos_salario_dividido_por_2(self):
        # Admitido em julho → 6 meses → bruto ≈ salário/2
        r = _dec(salario=3000.0, admissao=date(2025, 7, 1),
                 referencia=date(2025, 12, 31), ano=2025)
        assert abs(r["valor_bruto"] - 1500.0) < 1.0

    def test_meses_computados_6(self):
        r = _dec(salario=3000.0, admissao=date(2025, 7, 1),
                 referencia=date(2025, 12, 31), ano=2025)
        assert r["meses_computados"] == 6

    def test_primeira_parcela_50_porcento_do_bruto_proporcional(self):
        # BUG corrigido: 1ª parcela é 50% do BRUTO PROPORCIONAL, não do salário base
        r = _dec(salario=3000.0, admissao=date(2025, 7, 1),
                 referencia=date(2025, 12, 31), ano=2025)
        assert abs(r["primeira_parcela"] - r["valor_bruto"] * 0.5) < 0.05
        # NÃO deve ser 50% do salário base (R$1.500 ≠ R$3.000/2)
        assert r["primeira_parcela"] < 2000.0  # garantir que não é o salário base inteiro

    def test_segunda_parcela_bruta_nao_negativa(self):
        # BUG corrigido: segunda_parcela_bruta nunca deve ser negativa
        r = _dec(salario=3000.0, admissao=date(2025, 7, 1),
                 referencia=date(2025, 12, 31), ano=2025)
        assert r["segunda_parcela_bruta"] >= 0.0

    def test_liquido_total_nao_maior_que_bruto(self):
        r = _dec(salario=3000.0, admissao=date(2025, 7, 1),
                 referencia=date(2025, 12, 31), ano=2025)
        assert r["liquido_total"] <= r["valor_bruto"]

    def test_1_mes_um_doze_avos(self):
        r = _dec(salario=3000.0, admissao=date(2025, 12, 1),
                 referencia=date(2025, 12, 31), ano=2025)
        assert abs(r["valor_bruto"] - 3000.0 / 12) < 1.0

    def test_fracao_correta_6_avos(self):
        r = _dec(salario=3000.0, admissao=date(2025, 7, 1),
                 referencia=date(2025, 12, 31), ano=2025)
        assert r["fracao"] == "6/12"


# ═══════════════════════════════════════════════════════════════════════════════
# INSS e IRRF sobre 13º
# ═══════════════════════════════════════════════════════════════════════════════
class TestDecimoInssIrrf:

    def test_salario_baixo_sem_irrf(self):
        # Salário mínimo → sem IRRF sobre o 13º
        r = _dec(salario=1518.0, admissao=date(2024, 1, 1),
                 referencia=date(2025, 12, 31))
        assert r["irrf_13"] == 0.0

    def test_salario_alto_com_irrf(self):
        r = _dec(salario=12000.0, admissao=date(2024, 1, 1),
                 referencia=date(2025, 12, 31))
        assert r["irrf_13"] > 0.0

    def test_inss_nunca_negativo(self):
        r = _dec(salario=1518.0)
        assert r["inss_13"] >= 0.0

    def test_segunda_parcela_liquida_nao_negativa(self):
        r = _dec(salario=3000.0)
        assert r["segunda_parcela_liquida"] >= 0.0

    def test_liquido_total_formula(self):
        # liquido = 1ª parcela + 2ª parcela líquida
        r = _dec(salario=3000.0)
        esperado = r["primeira_parcela"] + r["segunda_parcela_liquida"]
        assert abs(r["liquido_total"] - esperado) < 0.05

    def test_irrf_detalhes_tem_aliquota(self):
        r = _dec(salario=12000.0)
        det = r.get("irrf_13_detalhes", {})
        assert "aliquota_efetiva" in det


# ═══════════════════════════════════════════════════════════════════════════════
# Consistência entre valores
# ═══════════════════════════════════════════════════════════════════════════════
class TestDecimoConsistencia:

    def test_mais_meses_mais_bruto(self):
        r6  = _dec(salario=3000.0, admissao=date(2025, 7, 1),
                   referencia=date(2025, 12, 31), ano=2025)
        r12 = _dec(salario=3000.0, admissao=date(2024, 1, 1),
                   referencia=date(2025, 12, 31), ano=2025)
        assert r12["valor_bruto"] > r6["valor_bruto"]

    def test_mais_salario_mais_bruto(self):
        r1 = _dec(salario=2000.0)
        r2 = _dec(salario=5000.0)
        assert r2["valor_bruto"] > r1["valor_bruto"]

    def test_mais_salario_mais_inss(self):
        r1 = _dec(salario=2000.0)
        r2 = _dec(salario=5000.0)
        assert r2["inss_13"] > r1["inss_13"]

    def test_soma_parcelas_igual_bruto(self):
        r = _dec(salario=3000.0, admissao=date(2024, 1, 1),
                 referencia=date(2025, 12, 31))
        soma = r["primeira_parcela"] + r["segunda_parcela_bruta"]
        assert abs(soma - r["valor_bruto"]) < 0.05


# ═══════════════════════════════════════════════════════════════════════════════
# Validações
# ═══════════════════════════════════════════════════════════════════════════════
class TestDecimoValidacoes:

    def test_salario_negativo_lanca_valueerror(self):
        from calculos_trabalhistas import calcular_decimo_terceiro
        with pytest.raises(ValueError, match="negativo"):
            calcular_decimo_terceiro(-500.0, date(2024, 1, 1))

    def test_salario_zero_retorna_zeros(self):
        r = _dec(salario=0.0)
        assert r["valor_bruto"] == 0.0
        assert r["liquido_total"] == 0.0

    def test_admissao_futura_retorna_zero_bruto(self):
        # Admissão posterior ao ano de referência
        r = _dec(salario=3000.0, admissao=date(2026, 1, 1),
                 referencia=date(2025, 12, 31), ano=2025)
        assert r["valor_bruto"] == 0.0

    def test_referencia_none_usa_hoje(self):
        from calculos_trabalhistas import calcular_decimo_terceiro
        # Não deve lançar com referencia=None
        r = calcular_decimo_terceiro(3000.0, date(2024, 1, 1), referencia=None)
        assert isinstance(r, dict)

    def test_meses_nunca_maior_que_12(self):
        r = _dec(admissao=date(2010, 1, 1), referencia=date(2025, 12, 31))
        assert r["meses_computados"] <= 12


# ═══════════════════════════════════════════════════════════════════════════════
# Casos reais da Kitagawa (tratoristas rurais)
# ═══════════════════════════════════════════════════════════════════════════════
class TestCasosReaisKitagawa:
    """Valores derivados manualmente para os casos do PGRTR 2025/2026."""

    def test_vitor_admissao_set2025_referencia_dez2025(self):
        # Admitido 05/09/2025, referência 01/12/2025
        # Meses: set(26 dias ≥15 conta), out, nov, dez = 4 meses
        r = _dec(
            salario=2000.0,
            admissao=date(2025, 9, 5),
            referencia=date(2025, 12, 1),
            ano=2025,
        )
        assert r["meses_computados"] == 4
        assert abs(r["valor_bruto"] - 2000.0 * 4 / 12) < 1.0

    def test_bruto_proporcional_nao_igual_salario(self):
        # BUG histórico: 1ª parcela não deve ser igual ao salário base
        r = _dec(
            salario=2000.0,
            admissao=date(2025, 9, 5),
            referencia=date(2025, 12, 1),
            ano=2025,
        )
        assert r["primeira_parcela"] != 2000.0  # não é o salário cheio
        assert r["primeira_parcela"] == pytest.approx(r["valor_bruto"] * 0.5, abs=0.05)

    def test_funcionario_desde_2022_12_avos(self):
        # Funcionário desde jan/2022, referência dez/2025 → 12 avos
        r = _dec(
            salario=2500.0,
            admissao=date(2022, 1, 5),
            referencia=date(2025, 12, 31),
            ano=2025,
        )
        assert r["meses_computados"] == 12
        assert abs(r["valor_bruto"] - 2500.0) < 0.10


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════
@pytest.mark.smoke
class TestImportacao:

    def test_tab_decimo_13_importa(self):
        import tab_decimo_13
        assert hasattr(tab_decimo_13, "render")

    def test_calcular_decimo_terceiro_importa(self):
        from calculos_trabalhistas import calcular_decimo_terceiro
        assert callable(calcular_decimo_terceiro)

    def test_meses_trabalhados_importa(self):
        from calculos_trabalhistas import _meses_trabalhados_no_ano
        assert callable(_meses_trabalhados_no_ano)

    def test_calcular_inss_importa(self):
        from calculos_trabalhistas import calcular_inss
        assert callable(calcular_inss)
