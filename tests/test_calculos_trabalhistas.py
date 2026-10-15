# -*- coding: utf-8 -*-
"""
test_calculos_trabalhistas.py
==============================
Testes unitários para utils/calculos_trabalhistas.py.

Cobre:
  - calcular_inss()               — regime progressivo 2026
  - calcular_irrf()               — regime progressivo com deduções
  - calcular_decimo_terceiro()    — 13º proporcional e integral
  - calcular_ferias_proporcionais() — férias + 1/3 constitucional
  - calcular_aviso_previo()       — aviso proporcional por tempo de casa
  - calcular_provisoes_mensais()  — provisões DRE/contabilidade

Executar:
    pytest test_calculos_trabalhistas.py -v
"""
import pytest
from datetime import date


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_inss — regime progressivo 2026
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularINSS:
    """Tabela 2026: 7,5% | 9% | 12% | 14% (progressivo por faixa)."""

    def _inss(self, salario):
        from utils.calculos_trabalhistas import calcular_inss
        return calcular_inss(salario)

    def test_salario_zero_retorna_zero(self):
        assert self._inss(0.0) == 0.0

    def test_salario_negativo_retorna_zero(self):
        assert self._inss(-500.0) == 0.0

    def test_primeira_faixa_ate_1621(self):
        """Até R$1.621,00 → 7,5% integral."""
        resultado = self._inss(1621.00)
        esperado = round(1621.00 * 0.075, 2)
        assert resultado == pytest.approx(esperado, abs=0.02)

    def test_segunda_faixa_progressiva(self):
        """R$2.000 → 7,5% sobre 1ª faixa + 9% sobre excedente."""
        resultado = self._inss(2000.00)
        esperado = round(1621.00 * 0.075 + (2000.00 - 1621.00) * 0.09, 2)
        assert resultado == pytest.approx(esperado, abs=0.02)

    def test_terceira_faixa(self):
        """R$3.500 → três faixas acumuladas."""
        resultado = self._inss(3500.00)
        esperado = round(
            1621.00 * 0.075
            + (2902.84 - 1621.00) * 0.09
            + (3500.00 - 2902.84) * 0.12,
            2,
        )
        assert resultado == pytest.approx(esperado, abs=0.02)

    def test_acima_teto_nao_aumenta_indefinidamente(self):
        """Acima do teto (R$8.475,55) o INSS não cresce mais."""
        inss_teto = self._inss(8475.55)
        inss_acima = self._inss(15000.00)
        assert inss_teto == pytest.approx(inss_acima, abs=0.02)

    def test_salario_minimo_2026(self):
        """Salário mínimo 2026 é R$1.621,00 (1ª faixa INSS: 7,5%)."""
        resultado = self._inss(1621.00)
        assert resultado == pytest.approx(1621.00 * 0.075, abs=0.02)

    def test_retorna_float(self):
        assert isinstance(self._inss(3000.0), float)

    def test_progressividade_crescente(self):
        """INSS deve crescer com o salário."""
        assert self._inss(1000) < self._inss(2000) < self._inss(5000)


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_irrf
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularIRRF:

    def _irrf(self, base, dependentes=0, deducao_inss=0.0):
        from utils.calculos_trabalhistas import calcular_irrf
        return calcular_irrf(base, dependentes=dependentes, deducao_inss=deducao_inss)

    def test_isento_abaixo_2259(self):
        resultado = self._irrf(2259.20)
        assert resultado["irrf"] == 0.0

    def test_retorna_dict_com_campos_obrigatorios(self):
        r = self._irrf(3000.00)
        for campo in ("base_tributavel", "aliquota", "irrf", "aliquota_efetiva"):
            assert campo in r, f"Campo '{campo}' ausente no retorno"

    def test_deducao_inss_reduz_base(self):
        r_sem = self._irrf(3000.00)
        # INSS acima do desconto simplificado (R$ 607,20), senão o simplificado vale nos dois
        r_com = self._irrf(3000.00, deducao_inss=700.00)
        assert r_com["base_tributavel"] < r_sem["base_tributavel"]

    def test_dependente_reduz_irrf(self):
        r0 = self._irrf(4000.00, dependentes=0)
        r1 = self._irrf(4000.00, dependentes=1)
        assert r1["irrf"] <= r0["irrf"]

    def test_aliquota_efetiva_menor_que_nominal(self):
        """Alíquota efetiva (média) < alíquota marginal no regime progressivo."""
        r = self._irrf(5000.00, deducao_inss=500.00)
        assert r["aliquota_efetiva"] < r["aliquota"] * 100 or r["irrf"] == 0.0

    def test_base_negativa_nao_lanca_excecao(self):
        """Base tributável negativa → IRRF = 0 (não exceção)."""
        r = self._irrf(1000.00, deducao_inss=2000.00)
        assert r["irrf"] == 0.0

    def test_irrf_nao_negativo(self):
        r = self._irrf(500.00)
        assert r["irrf"] >= 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_decimo_terceiro
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularDecimoTerceiro:

    def _d13(self, salario, admissao, referencia=None):
        from utils.calculos_trabalhistas import calcular_decimo_terceiro
        return calcular_decimo_terceiro(salario, admissao, referencia=referencia)

    def test_12_meses_bruto_igual_salario(self):
        """Trabalhador o ano inteiro → bruto = salário base."""
        adm = date(2025, 1, 1)
        ref = date(2025, 12, 31)
        r = self._d13(3000.00, adm, ref)
        assert r["valor_bruto"] == pytest.approx(3000.00, abs=0.10)
        assert r["meses_computados"] == 12

    def test_6_meses_bruto_metade(self):
        """6 meses → bruto ≈ salário / 2."""
        adm = date(2025, 7, 1)
        ref = date(2025, 12, 31)
        r = self._d13(3000.00, adm, ref)
        assert r["valor_bruto"] == pytest.approx(1500.00, abs=5.00)

    def test_primeira_parcela_metade_do_bruto(self):
        """1ª parcela = 50% do bruto proporcional (não do salário integral)."""
        adm = date(2025, 1, 1)
        ref = date(2025, 12, 31)
        r = self._d13(3000.00, adm, ref)
        assert r["primeira_parcela"] == pytest.approx(r["valor_bruto"] * 0.5, abs=0.02)

    def test_liquido_nao_excede_bruto(self):
        """Líquido total não pode exceder o bruto."""
        adm = date(2025, 4, 1)
        ref = date(2025, 12, 31)
        r = self._d13(5000.00, adm, ref)
        assert r["liquido_total"] <= r["valor_bruto"]

    def test_retorna_campos_obrigatorios(self):
        adm = date(2025, 1, 1)
        ref = date(2025, 12, 31)
        r = self._d13(2000.00, adm, ref)
        for campo in ("valor_bruto", "primeira_parcela", "segunda_parcela_liquida",
                      "inss_13", "irrf_13", "liquido_total", "meses_computados"):
            assert campo in r, f"Campo ausente: {campo}"

    def test_proporcional_marcado(self):
        adm = date(2025, 6, 1)
        ref = date(2025, 12, 31)
        r = self._d13(2500.00, adm, ref)
        assert r["proporcional"] is True

    def test_integral_nao_marcado_como_proporcional(self):
        adm = date(2025, 1, 1)
        ref = date(2025, 12, 31)
        r = self._d13(2500.00, adm, ref)
        assert r["proporcional"] is False

    def test_segunda_parcela_nao_negativa(self):
        """Segunda parcela líquida nunca negativa."""
        adm = date(2025, 1, 1)
        ref = date(2025, 12, 31)
        r = self._d13(10000.00, adm, ref)
        assert r["segunda_parcela_liquida"] >= 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_ferias_proporcionais
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularFeriasProporcionais:

    def _ferias(self, salario, admissao, referencia=None):
        from utils.calculos_trabalhistas import calcular_ferias_proporcionais
        return calcular_ferias_proporcionais(salario, admissao, referencia=referencia)

    def test_6_meses_15_dias_proporcional(self):
        """6 meses aquisitivos → 15 dias proporcionais (2,5 × 6)."""
        adm = date(2025, 1, 1)
        ref = date(2025, 7, 1)
        r = self._ferias(3000.00, adm, ref)
        assert r["dias_proporcional"] == pytest.approx(15.0, abs=0.1)

    def test_12_meses_completos_gera_vencidas(self):
        """12 meses completos → período aquisitivo fechado (dias_vencidas = 30)."""
        adm = date(2024, 1, 1)
        ref = date(2025, 1, 1)
        r = self._ferias(3000.00, adm, ref)
        assert r["dias_vencidas"] == pytest.approx(30.0, abs=0.1)
        assert r["periodos_completos"] == 1

    def test_valor_com_terco(self):
        """total_ferias inclui 1/3 constitucional."""
        adm = date(2024, 1, 1)
        ref = date(2025, 1, 1)
        r = self._ferias(3000.00, adm, ref)
        assert r["total_ferias"] == pytest.approx(
            r["valor_proporcional_base"] + r["valor_um_terco_prop"]
            + r["valor_vencidas_base"] + r["valor_um_terco_venc"],
            abs=0.05,
        )

    def test_retorna_campos_obrigatorios(self):
        adm = date(2024, 1, 1)
        ref = date(2025, 1, 1)
        r = self._ferias(2500.00, adm, ref)
        for campo in ("dias_proporcional", "valor_proporcional_base",
                      "valor_um_terco_prop", "valor_proporcional_total", "total_ferias"):
            assert campo in r, f"Campo ausente: {campo}"

    def test_proporcional_menos_de_12_meses(self):
        adm = date(2024, 7, 1)
        ref = date(2025, 1, 1)
        r = self._ferias(3000.00, adm, ref)
        assert r["dias_proporcional"] < 30.0

    def test_total_maior_que_valor_base(self):
        """Com 1/3 constitucional, total_proporcional > base proporcional."""
        adm = date(2025, 1, 1)
        ref = date(2025, 7, 1)  # 6 meses parciais → há dias_proporcional > 0
        r = self._ferias(3000.00, adm, ref)
        assert r["valor_proporcional_total"] > r["valor_proporcional_base"]

    def test_nao_lanca_excecao(self):
        """Não deve lançar exceção para entradas válidas."""
        adm = date(2023, 3, 15)
        ref = date(2025, 3, 15)
        r = self._ferias(1800.00, adm, ref)
        assert isinstance(r, dict)


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_aviso_previo
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularAvisoPrevio:

    def _aviso(self, salario, admissao, referencia=None, tipo="trabalhado"):
        from utils.calculos_trabalhistas import calcular_aviso_previo
        return calcular_aviso_previo(salario, admissao, referencia=referencia, tipo=tipo)

    def test_menos_de_1_ano_30_dias(self):
        """Menos de 1 ano → 30 dias mínimos."""
        adm = date(2025, 1, 1)
        ref = date(2025, 6, 1)
        r = self._aviso(2000.00, adm, ref)
        assert r["dias_total"] == 30

    def test_mais_de_1_ano_incremento(self):
        """3 anos completos → 30 + 9 dias = 39."""
        adm = date(2022, 1, 1)
        ref = date(2025, 1, 1)
        r = self._aviso(2000.00, adm, ref)
        assert r["dias_total"] == 39

    def test_teto_90_dias(self):
        """Limite máximo de 90 dias (Lei 12.506/11, 20 anos = 30+60=90)."""
        adm = date(2005, 1, 1)
        ref = date(2025, 1, 1)
        r = self._aviso(3000.00, adm, ref)
        assert r["dias_total"] <= 90

    def test_retorna_dict(self):
        adm = date(2023, 1, 1)
        r = self._aviso(2000.00, adm)
        assert isinstance(r, dict)
        assert "dias_total" in r
        assert "valor_aviso" in r

    def test_valor_positivo(self):
        """Aviso indenizado → valor financeiro positivo."""
        adm = date(2023, 1, 1)
        r = self._aviso(3000.00, adm, tipo="indenizado")
        assert r["valor_aviso"] > 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_provisoes_mensais
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularProvisoesMensais:

    def _prov(self, salario, meses=12):
        from utils.calculos_trabalhistas import calcular_provisoes_mensais
        return calcular_provisoes_mensais(salario, meses_trabalhados=meses)

    def test_retorna_dict(self):
        r = self._prov(3000.00)
        assert isinstance(r, dict)

    def test_provisao_13_eh_salario_dividido_12(self):
        r = self._prov(3000.00)
        assert r["provisao_13"] == pytest.approx(250.00, abs=0.02)

    def test_fgts_8_porcento_salario(self):
        r = self._prov(3000.00)
        assert r["provisao_fgts"] == pytest.approx(240.00, abs=0.02)

    def test_campos_presentes(self):
        r = self._prov(2500.00)
        for campo in ("provisao_13", "provisao_fgts", "total_encargos", "custo_total_mensal"):
            assert campo in r, f"Campo ausente: {campo}"

    def test_custo_total_maior_que_salario(self):
        """Custo total mensal > salário base (inclui encargos patronais)."""
        r = self._prov(2000.00, meses=12)
        assert r["custo_total_mensal"] > r["salario_base"]

    def test_salario_zero_nao_lanca_excecao(self):
        r = self._prov(0.0)
        assert r["provisao_13"] == 0.0
        assert r["custo_total_mensal"] == 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_rescisao
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularRescisao:

    def _resc(self, salario, admissao, demissao, tipo, fgts=5000.0):
        from utils.calculos_trabalhistas import calcular_rescisao
        return calcular_rescisao(salario, admissao, demissao, tipo, fgts_acumulado=fgts)

    def test_retorna_dict(self):
        r = self._resc(3000.0, date(2022, 1, 1), date(2025, 3, 15), "sem_justa_causa")
        assert isinstance(r, dict)

    def test_campos_obrigatorios(self):
        r = self._resc(3000.0, date(2022, 1, 1), date(2025, 3, 15), "sem_justa_causa")
        for campo in ("total_bruto", "total_liquido", "multa_fgts",
                      "saldo_salario", "decimo_terceiro_prop", "detalhes"):
            assert campo in r, f"Campo ausente: {campo}"

    def test_sem_justa_causa_multa_40_porcento(self):
        """Demissão sem justa causa → multa de 40% sobre FGTS acumulado."""
        r = self._resc(3000.0, date(2022, 1, 1), date(2025, 3, 15),
                       "sem_justa_causa", fgts=10000.0)
        assert r["multa_fgts"] == pytest.approx(4000.0, abs=0.02)

    def test_justa_causa_sem_decimo_prop(self):
        """Justa causa: não há 13º proporcional."""
        r = self._resc(3000.0, date(2022, 1, 1), date(2025, 3, 15), "justa_causa", fgts=0)
        assert r["decimo_terceiro_prop"] == 0.0

    def test_justa_causa_sem_multa_fgts(self):
        """Justa causa: não há multa FGTS."""
        r = self._resc(3000.0, date(2022, 1, 1), date(2025, 3, 15),
                       "justa_causa", fgts=10000.0)
        assert r["multa_fgts"] == 0.0

    def test_acordo_multa_20_porcento(self):
        """Acordo mútuo (Lei 13.467/2017): multa de 20%."""
        r = self._resc(3000.0, date(2022, 1, 1), date(2025, 3, 15),
                       "acordo", fgts=10000.0)
        assert r["multa_fgts"] == pytest.approx(2000.0, abs=0.02)

    def test_acordo_aviso_50_porcento(self):
        """Acordo mútuo: aviso prévio indenizado é 50% do valor total."""
        r_acordo = self._resc(3000.0, date(2022, 1, 1), date(2025, 3, 15), "acordo")
        r_sjc    = self._resc(3000.0, date(2022, 1, 1), date(2025, 3, 15), "sem_justa_causa")
        # Aviso do acordo deve ser metade do aviso sem justa causa
        assert r_acordo["aviso_valor"] == pytest.approx(r_sjc["aviso_valor"] * 0.5, abs=1.0)

    def test_pedido_demissao_sem_multa(self):
        r = self._resc(2500.0, date(2023, 6, 1), date(2025, 12, 31),
                       "pedido_demissao", fgts=8000.0)
        assert r["multa_fgts"] == 0.0

    def test_total_liquido_menor_que_bruto(self):
        """Descontos (INSS, IRRF) → líquido < bruto."""
        r = self._resc(5000.0, date(2020, 1, 1), date(2025, 3, 31), "sem_justa_causa")
        assert r["total_liquido"] <= r["total_bruto"]

    def test_total_liquido_nao_negativo(self):
        """Em nenhum caso o líquido deve ser negativo para salários normais."""
        r = self._resc(1518.0, date(2024, 1, 1), date(2025, 3, 15), "sem_justa_causa")
        assert r["total_liquido"] >= 0.0

    def test_saldo_salario_proporcional_ao_dia(self):
        """Demissão no dia 15 → saldo ≈ 50% do salário."""
        r = self._resc(3000.0, date(2020, 1, 1), date(2025, 3, 15),
                       "sem_justa_causa", fgts=0)
        assert r["saldo_salario"] == pytest.approx(3000.0 / 30 * 15, abs=0.02)

    def test_detalhes_e_lista(self):
        r = self._resc(2500.0, date(2022, 1, 1), date(2025, 3, 10), "sem_justa_causa")
        assert isinstance(r["detalhes"], list)
        assert len(r["detalhes"]) > 0

    def test_detalhes_tem_verba_e_valor(self):
        r = self._resc(2500.0, date(2022, 1, 1), date(2025, 3, 10), "sem_justa_causa")
        for item in r["detalhes"]:
            assert "verba" in item and "valor" in item


class TestAliquotasFGTS:
    """Verificação das alíquotas de multa FGTS por tipo de demissão."""

    def _resc(self, tipo):
        from utils.calculos_trabalhistas import calcular_rescisao
        return calcular_rescisao(3000.0, date(2022, 1, 1), date(2026, 4, 1),
                                  tipo, 0, fgts_acumulado=5000.0)

    def test_sem_justa_causa_40porcento(self):
        r = self._resc("sem_justa_causa")
        assert r["multa_fgts"] == pytest.approx(5000.0 * 0.40)

    def test_acordo_20porcento(self):
        r = self._resc("acordo")
        assert r["multa_fgts"] == pytest.approx(5000.0 * 0.20)

    def test_culpa_reciproca_20porcento(self):
        r = self._resc("culpa_reciproca")
        assert r["multa_fgts"] == pytest.approx(5000.0 * 0.20)

    def test_justa_causa_sem_multa(self):
        r = self._resc("justa_causa")
        assert r["multa_fgts"] == 0.0

    def test_pedido_demissao_sem_multa(self):
        r = self._resc("pedido_demissao")
        assert r["multa_fgts"] == 0.0

    def test_fgts_negativo_nao_gera_multa_negativa(self):
        """Guard: fgts_acumulado negativo resulta em multa 0, não negativa."""
        from utils.calculos_trabalhistas import calcular_rescisao
        r = calcular_rescisao(3000.0, date(2022, 1, 1), date(2026, 4, 1),
                               "sem_justa_causa", 0, fgts_acumulado=-1000.0)
        assert r["multa_fgts"] >= 0.0, "Multa FGTS nunca pode ser negativa"

    def test_fgts_zero_multa_zero(self):
        """Sem FGTS acumulado → sem multa mesmo em demissão sem justa causa."""
        from utils.calculos_trabalhistas import calcular_rescisao
        r = calcular_rescisao(3000.0, date(2022, 1, 1), date(2026, 4, 1),
                               "sem_justa_causa", 0, fgts_acumulado=0.0)
        assert r["multa_fgts"] == 0.0


class TestRescisaoRegrasLegais:
    """Regressão: contagem de avos, projeção do aviso e descontos separados do 13º."""

    def _resc(self, admissao, demissao, tipo, fgts=0.0):
        from utils.calculos_trabalhistas import calcular_rescisao
        return calcular_rescisao(3000.0, admissao, demissao, tipo, fgts_acumulado=fgts)

    def test_13_nao_conta_mes_da_demissao_com_menos_de_15_dias(self):
        # 10/01 a 05/03: jan (22 dias) + fev = 2/12; março (5 dias) não conta
        r = self._resc(date(2026, 1, 10), date(2026, 3, 5), "pedido_demissao")
        assert r["decimo_terceiro_prop"] == pytest.approx(500.0, abs=0.01)

    def test_ferias_fracao_maior_que_14_dias_conta_mes(self):
        # 1 mês e 23 dias → 2/12 de férias = 5 dias × R$100 + 1/3
        r = self._resc(date(2026, 1, 10), date(2026, 3, 5), "pedido_demissao")
        assert r["ferias_prop"] == pytest.approx(666.67, abs=0.01)

    def test_saldo_dia_31_e_salario_integral(self):
        r = self._resc(date(2024, 1, 1), date(2026, 3, 31), "pedido_demissao")
        assert r["saldo_salario"] == pytest.approx(3000.0, abs=0.01)

    def test_aviso_indenizado_projeta_13_e_ferias(self):
        # 2 anos → aviso 36 dias → projeção até 06/05/2026: 4/12 de 13º e de férias
        r = self._resc(date(2024, 1, 1), date(2026, 3, 31), "sem_justa_causa")
        assert r["data_projetada"] == date(2026, 5, 6)
        assert r["decimo_terceiro_prop"] == pytest.approx(1000.0, abs=0.01)
        assert r["ferias_prop"] == pytest.approx(1333.33, abs=0.01)

    def test_projecao_que_cruza_o_ano_soma_avos(self):
        # demissão 20/12/2026 + 33 dias → 22/01/2027: 12/12 + 1/12
        r = self._resc(date(2025, 6, 1), date(2026, 12, 20), "sem_justa_causa")
        assert r["decimo_terceiro_prop"] == pytest.approx(3250.0, abs=0.01)

    def test_pedido_demissao_nao_projeta(self):
        r = self._resc(date(2024, 1, 1), date(2026, 3, 31), "pedido_demissao")
        assert r["data_projetada"] == date(2026, 3, 31)

    def test_inss_do_13_calculado_em_separado(self):
        from utils.calculos_trabalhistas import calcular_inss
        r = self._resc(date(2026, 1, 1), date(2026, 6, 15), "pedido_demissao")
        esperado = calcular_inss(r["saldo_salario"]) + calcular_inss(r["decimo_terceiro_prop"])
        assert r["inss_rescisao"] == pytest.approx(esperado, abs=0.01)

    def test_multa_fgts_fora_do_liquido(self):
        r = self._resc(date(2024, 1, 1), date(2026, 3, 31), "sem_justa_causa", fgts=6000.0)
        esperado = (r["total_bruto"] - r["fgts_mes"] - r["multa_fgts"]
                    - r["inss_rescisao"] - r["irrf_rescisao"])
        assert r["multa_fgts"] == pytest.approx(2400.0)
        assert r["total_liquido"] == pytest.approx(esperado, abs=0.01)


class TestIrrfTabela2026:
    """Tabela da Lei 15.191/2025 (mantida em 2026) + redutor da Lei 15.270/2025."""

    def test_acima_de_7350_usa_deducao_908_73(self):
        from utils.calculos_trabalhistas import calcular_irrf
        r = calcular_irrf(10_000.0, deducao_inss=988.09)  # INSS no teto
        assert r["irrf"] == pytest.approx((10_000 - 988.09) * 0.275 - 908.73, abs=0.01)

    def test_ate_5000_isento(self):
        from utils.calculos_trabalhistas import calcular_irrf
        assert calcular_irrf(5_000.0)["irrf"] == 0.0


class TestIrrfDescontoSimplificado:
    """Desconto simplificado mensal (R$ 607,20) substitui as deduções legais quando é maior."""

    def test_inss_menor_que_simplificado_usa_simplificado(self):
        from utils.calculos_trabalhistas import calcular_irrf
        r = calcular_irrf(5_500.0, deducao_inss=571.51)
        assert r["base_tributavel"] == pytest.approx(5_500.0 - 607.20, abs=0.01)
        assert r["desconto_simplificado"] == pytest.approx(607.20)
        assert r["irrf"] == pytest.approx(190.47, abs=0.02)

    def test_deducoes_legais_maiores_mantem_deducoes(self):
        from utils.calculos_trabalhistas import calcular_irrf
        r = calcular_irrf(8_000.0, deducao_inss=921.51)
        assert r["base_tributavel"] == pytest.approx(8_000.0 - 921.51, abs=0.01)
        assert r["desconto_simplificado"] == 0.0

    def test_dependentes_somam_nas_deducoes_legais(self):
        from utils.calculos_trabalhistas import calcular_irrf
        # 571,51 + 1 × 189,59 = 761,10 > 607,20 → deduções legais
        r = calcular_irrf(5_500.0, dependentes=1, deducao_inss=571.51)
        assert r["base_tributavel"] == pytest.approx(5_500.0 - 761.10, abs=0.01)

    def test_folha_5500(self):
        from utils.folha_mensal import calcular_folha_funcionario
        assert calcular_folha_funcionario(5_500.0)["irrf"] == pytest.approx(190.47, abs=0.02)


class TestFolhaIrrfRedutor:
    """Regressão: folha mensal aplica o redutor da Lei 15.270 sobre o bruto, não sobre bruto − INSS."""

    def test_salario_5400_tem_irrf(self):
        from utils.folha_mensal import calcular_folha_funcionario
        r = calcular_folha_funcionario(5400.0)
        # INSS 557,51 < 607,20 → desconto simplificado (era 163,32 sem ele)
        assert r["irrf"] == pytest.approx(149.65, abs=0.02)

    def test_salario_5000_isento(self):
        from utils.folha_mensal import calcular_folha_funcionario
        assert calcular_folha_funcionario(5000.0)["irrf"] == 0.0
