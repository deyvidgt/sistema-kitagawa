# -*- coding: utf-8 -*-
"""
test_tab_rescisao.py
=====================
Testes para tab_rescisao.py e calcular_rescisao (calculos_trabalhistas.py).

Cobre:
  — calcular_rescisao()       todos os 5 tipos de demissão
  — calcular_aviso_previo()   Lei 12.506/2011
  — calcular_irrf()           progressivo sobre base rescisória
  — Multa FGTS               40% (sem_justa_causa) / 20% (acordo/culpa_recíproca) / 0%
  — Verbas por tipo           flags corretas (_verbas_por_tipo)
  — Validações de entrada     demissão < admissão, salário negativo
  — Justa causa               sem 13º, sem aviso, sem multa FGTS
  — IRRF sobre aviso prévio   base ampliada (Súmula 310 STJ revogada)

Executar:
    pytest test_tab_rescisao.py -v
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


def _rescisao(**kw):
    from calculos_trabalhistas import calcular_rescisao
    defaults = dict(
        salario_base=3000.0,
        admissao=date(2022, 1, 1),
        demissao=date(2025, 6, 15),
        tipo_demissao="sem_justa_causa",
        saldo_banco_horas=0.0,
        fgts_acumulado=10000.0,
    )
    defaults.update(kw)
    return calcular_rescisao(**defaults)


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_inss — progressivo
# ═══════════════════════════════════════════════════════════════════════════════
class TestCalcularInss:

    def _inss(self, sal):
        from calculos_trabalhistas import calcular_inss
        return calcular_inss(sal)

    def test_zero_retorna_zero(self):
        assert self._inss(0.0) == 0.0

    def test_negativo_retorna_zero(self):
        assert self._inss(-100.0) == 0.0

    def test_primeira_faixa_7_5(self):
        # Salário R$1.000 — faixa 7,5% → R$75,00
        r = self._inss(1000.0)
        assert abs(r - 75.0) < 0.10

    def test_segunda_faixa_progressiva(self):
        # R$2.000: faixa1 (até R$1.621 × 7,5%) + resto × 9%
        r = self._inss(2000.0)
        esperado = 1621.0 * 0.075 + (2000.0 - 1621.0) * 0.09
        assert abs(r - round(esperado, 2)) < 0.10

    def test_teto_nao_ultrapassa_teto_real(self):
        # Salário muito alto → INSS ≤ teto de contribuição (~R$908)
        r = self._inss(20000.0)
        assert r < 1000.0

    def test_salario_minimo_2026(self):
        # R$1.518 (salário mínimo 2026) → faixa 7,5%
        r = self._inss(1518.0)
        assert r == pytest.approx(1518.0 * 0.075, abs=0.10)

    def test_retorna_float(self):
        assert isinstance(self._inss(2000.0), float)

    def test_progressividade_crescente(self):
        i1 = self._inss(1500.0)
        i2 = self._inss(3000.0)
        i3 = self._inss(5000.0)
        assert i1 < i2 < i3

    def test_aliquota_efetiva_menor_que_aliquota_maxima(self):
        # Alíquota efetiva sempre < 14% (por causa da progressividade)
        sal = 8000.0
        r = self._inss(sal)
        assert r / sal < 0.14


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_aviso_previo — Lei 12.506/2011
# ═══════════════════════════════════════════════════════════════════════════════
class TestCalcularAvisoPrevio:

    def _aviso(self, admissao, referencia, tipo="trabalhado"):
        from calculos_trabalhistas import calcular_aviso_previo
        return calcular_aviso_previo(
            salario_base=3000.0,
            admissao=admissao,
            referencia=referencia,
            tipo=tipo,
        )

    def test_1_ano_33_dias(self):
        """1 ano completo → 30 + 1×3 = 33 dias (Lei 12.506/2011)."""
        r = self._aviso(date(2024, 1, 1), date(2025, 1, 1))
        assert r["dias_total"] == 33

    def test_2_anos_36_dias(self):
        """2 anos → 30 + 2×3 = 36 dias."""
        r = self._aviso(date(2023, 1, 1), date(2025, 1, 1))
        assert r["dias_total"] == 36

    def test_10_anos_60_dias(self):
        """10 anos → 30 + 10×3 = 60 dias."""
        r = self._aviso(date(2015, 1, 1), date(2025, 1, 1))
        assert r["dias_total"] == 60

    def test_maximo_90_dias(self):
        # 21+ anos → 30 + 21×3 = 93, mas teto = 90
        r = self._aviso(date(2000, 1, 1), date(2025, 1, 1))
        assert r["dias_total"] == 90

    def test_tipo_trabalhado_valor_zero(self):
        r = self._aviso(date(2023, 1, 1), date(2025, 1, 1), tipo="trabalhado")
        assert r["valor_aviso"] == 0.0

    def test_tipo_indenizado_valor_positivo(self):
        r = self._aviso(date(2023, 1, 1), date(2025, 1, 1), tipo="indenizado")
        assert r["valor_aviso"] > 0.0

    def test_retorna_dict_com_chaves(self):
        r = self._aviso(date(2023, 1, 1), date(2025, 1, 1))
        for k in ("dias_total", "dias_acrescimo", "anos_completos", "valor_aviso", "tipo"):
            assert k in r, f"Chave '{k}' ausente"


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_rescisao — sem justa causa (caso mais comum)
# ═══════════════════════════════════════════════════════════════════════════════
class TestRescisaoSemJustaCausa:

    def test_retorna_dict(self):
        assert isinstance(_rescisao(), dict)

    def test_total_bruto_positivo(self):
        assert _rescisao()["total_bruto"] > 0

    def test_total_liquido_positivo(self):
        assert _rescisao()["total_liquido"] > 0

    def test_liquido_menor_que_bruto(self):
        r = _rescisao()
        assert r["total_liquido"] < r["total_bruto"]

    def test_multa_fgts_40_porcento(self):
        r = _rescisao(fgts_acumulado=10000.0)
        assert abs(r["multa_fgts"] - 4000.0) < 1.0

    def test_aviso_previo_indenizado_positivo(self):
        r = _rescisao()
        assert r["aviso_valor"] > 0.0

    def test_decimo_proporcional_incluido(self):
        r = _rescisao()
        assert r["decimo_terceiro_prop"] > 0.0

    def test_ferias_proporcionais_incluidas(self):
        r = _rescisao()
        assert r["ferias_prop"] > 0.0

    def test_verbas_contem_saldo_salario(self):
        r = _rescisao()
        descricoes = [d["verba"].lower() for d in r["detalhes"]]
        assert any("saldo" in d for d in descricoes)

    def test_inss_descontado(self):
        r = _rescisao()
        assert r["inss_rescisao"] > 0.0

    def test_tempo_casa_calculado(self):
        r = _rescisao()
        assert "ano" in r["tempo_casa"].lower() or "mês" in r["tempo_casa"].lower()

    def test_saldo_salario_proporcional_ao_dia(self):
        # Demissão no dia 15 → saldo ≈ 15/30 × salário
        r = _rescisao(salario_base=3000.0, demissao=date(2025, 6, 15))
        esperado = 3000.0 / 30 * 15
        assert abs(r["saldo_salario"] - esperado) < 5.0

    def test_fgts_mes_8_porcento(self):
        """8% do que é salário na rescisão: saldo, 13º e aviso indenizado (Súmula 305 TST)."""
        r = _rescisao(salario_base=3000.0)
        base = r["saldo_salario"] + r["decimo_terceiro_prop"] + r["aviso_valor"]
        assert abs(r["fgts_mes"] - base * 0.08) < 0.05

    def test_irrf_nao_incide_sobre_aviso_previo(self):
        """Aviso prévio indenizado é isento de IRRF (Lei 7.713/88, art. 6º, V): o IRRF da
        rescisão sem justa causa é o mesmo do pedido de demissão (mesmo saldo e mesmo 13º)."""
        demissao = date(2025, 12, 31)  # sem projeção mudando os avos do 13º
        sjc = _rescisao(salario_base=10000.0, demissao=demissao)
        assert sjc["aviso_valor"] > 0
        pd_ = _rescisao(salario_base=10000.0, demissao=demissao, tipo_demissao="pedido_demissao")
        assert sjc["irrf_rescisao_detalhes"]["irrf"] == pd_["irrf_rescisao_detalhes"]["irrf"]
        assert sjc["irrf_rescisao"] > 0.0  # o saldo de salário alto continua tributado

    def test_label_multa_correto_sem_justa_causa(self):
        r = _rescisao()
        descricoes = " ".join(d["verba"] for d in r["detalhes"])
        assert "40%" in descricoes


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_rescisao — justa causa
# ═══════════════════════════════════════════════════════════════════════════════
class TestRescisaoJustaCausa:

    def _r(self, **kw):
        return _rescisao(tipo_demissao="justa_causa", **kw)

    def test_sem_decimo_proporcional(self):
        assert self._r()["decimo_terceiro_prop"] == 0.0

    def test_sem_aviso_previo(self):
        assert self._r()["aviso_valor"] == 0.0

    def test_sem_multa_fgts(self):
        assert self._r(fgts_acumulado=10000.0)["multa_fgts"] == 0.0

    def test_tem_saldo_salario(self):
        # Justa causa ainda paga saldo de salário dos dias trabalhados
        assert self._r()["saldo_salario"] > 0.0

    def test_total_menor_que_sem_justa_causa(self):
        r_jc = self._r(fgts_acumulado=10000.0)
        r_sj = _rescisao(tipo_demissao="sem_justa_causa", fgts_acumulado=10000.0)
        assert r_jc["total_bruto"] < r_sj["total_bruto"]


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_rescisao — pedido de demissão
# ═══════════════════════════════════════════════════════════════════════════════
class TestRescisaoPedidoDemissao:

    def _r(self, **kw):
        return _rescisao(tipo_demissao="pedido_demissao", **kw)

    def test_sem_aviso_indenizado(self):
        assert self._r()["aviso_valor"] == 0.0

    def test_sem_multa_fgts(self):
        assert self._r(fgts_acumulado=10000.0)["multa_fgts"] == 0.0

    def test_tem_ferias_proporcionais(self):
        assert self._r()["ferias_prop"] > 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_rescisao — acordo mútuo (Lei 13.467/2017)
# ═══════════════════════════════════════════════════════════════════════════════
class TestRescisaoAcordo:

    def _r(self, **kw):
        return _rescisao(tipo_demissao="acordo", fgts_acumulado=10000.0, **kw)

    def test_multa_fgts_20_porcento(self):
        r = self._r()
        assert abs(r["multa_fgts"] - 2000.0) < 1.0

    def test_aviso_previo_50_porcento(self):
        # Aviso = 50% do indenizado normal
        r_acordo = self._r()
        r_sem_jc = _rescisao(tipo_demissao="sem_justa_causa", fgts_acumulado=10000.0)
        assert abs(r_acordo["aviso_valor"] - r_sem_jc["aviso_valor"] * 0.5) < 1.0

    def test_label_multa_correto_acordo(self):
        r = self._r()
        descricoes = " ".join(d["verba"] for d in r["detalhes"])
        assert "20%" in descricoes


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_rescisao — culpa recíproca (CLT art. 484)
# ═══════════════════════════════════════════════════════════════════════════════
class TestRescisaoCulpaReciproca:

    def _r(self, **kw):
        return _rescisao(tipo_demissao="culpa_reciproca", fgts_acumulado=10000.0, **kw)

    def test_multa_fgts_20_porcento(self):
        r = self._r()
        assert abs(r["multa_fgts"] - 2000.0) < 1.0

    def test_aviso_previo_50_porcento(self):
        r_cr = self._r()
        r_sj = _rescisao(tipo_demissao="sem_justa_causa", fgts_acumulado=10000.0)
        assert abs(r_cr["aviso_valor"] - r_sj["aviso_valor"] * 0.5) < 1.0

    def test_label_multa_correto_culpa_reciproca(self):
        r = self._r()
        descricoes = " ".join(d["verba"] for d in r["detalhes"])
        assert "20%" in descricoes


# ═══════════════════════════════════════════════════════════════════════════════
# Banco de horas na rescisão
# ═══════════════════════════════════════════════════════════════════════════════
class TestBancoHorasRescisao:

    def test_banco_horas_positivo_adiciona(self):
        r_sem = _rescisao(saldo_banco_horas=0.0)
        r_com = _rescisao(saldo_banco_horas=40.0)
        assert r_com["total_bruto"] > r_sem["total_bruto"]

    def test_banco_horas_negativo_desconta(self):
        r_sem = _rescisao(saldo_banco_horas=0.0)
        r_com = _rescisao(saldo_banco_horas=-40.0)
        assert r_com["total_bruto"] < r_sem["total_bruto"]

    def test_banco_horas_zero_nao_aparece_nas_verbas(self):
        r = _rescisao(saldo_banco_horas=0.0)
        descricoes = [d["verba"].lower() for d in r["detalhes"]]
        assert not any("banco" in d for d in descricoes)


# ═══════════════════════════════════════════════════════════════════════════════
# Validações de entrada
# ═══════════════════════════════════════════════════════════════════════════════
class TestValidacoesRescisao:

    def test_demissao_anterior_admissao_lanca_valueerror(self):
        from calculos_trabalhistas import calcular_rescisao
        with pytest.raises(ValueError, match="anterior"):
            calcular_rescisao(
                salario_base=2000.0,
                admissao=date(2025, 6, 1),
                demissao=date(2024, 1, 1),
                tipo_demissao="sem_justa_causa",
            )

    def test_salario_negativo_lanca_valueerror(self):
        from calculos_trabalhistas import calcular_rescisao
        with pytest.raises(ValueError, match="negativo"):
            calcular_rescisao(
                salario_base=-1000.0,
                admissao=date(2023, 1, 1),
                demissao=date(2025, 1, 1),
                tipo_demissao="sem_justa_causa",
            )

    def test_demissao_no_mesmo_dia_admissao(self):
        # Borda: demissão = admissão (0 dias → saldo = salário/30 × 1)
        r = _rescisao(
            admissao=date(2025, 6, 15),
            demissao=date(2025, 6, 15),
        )
        assert r["total_bruto"] >= 0.0

    def test_fgts_acumulado_negativo_zerado(self):
        # FGTS negativo não deve gerar multa negativa
        r = _rescisao(fgts_acumulado=-5000.0)
        assert r["multa_fgts"] == 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_irrf — progressivo sobre rescisão
# ═══════════════════════════════════════════════════════════════════════════════
class TestCalcularIrrf:

    def _irrf(self, base, deducao_inss=0.0):
        from calculos_trabalhistas import calcular_irrf
        return calcular_irrf(base, deducao_inss=deducao_inss)

    def test_base_baixa_isento(self):
        r = self._irrf(2000.0, deducao_inss=150.0)
        # Base líquida ~R$1.850 < R$2.259,20 (piso 2026)
        assert r["irrf"] == 0.0

    def test_base_alta_cobra_irrf(self):
        r = self._irrf(10000.0, deducao_inss=908.86)
        assert r["irrf"] > 0.0

    def test_retorna_dict_com_chaves(self):
        r = self._irrf(5000.0)
        for k in ("irrf", "aliquota_efetiva", "base_calculo"):
            assert k in r

    def test_aliquota_efetiva_percentual(self):
        r = self._irrf(10000.0, deducao_inss=908.86)
        assert 0.0 < r["aliquota_efetiva"] < 30.0

    def test_deducao_inss_reduz_base(self):
        r_sem = self._irrf(5000.0, deducao_inss=0.0)
        r_com = self._irrf(5000.0, deducao_inss=500.0)
        assert r_com["irrf"] <= r_sem["irrf"]

    def test_progressividade_quanto_maior_mais_irrf(self):
        r1 = self._irrf(3000.0)
        r2 = self._irrf(6000.0)
        r3 = self._irrf(12000.0)
        assert r1["irrf"] <= r2["irrf"] <= r3["irrf"]


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════
@pytest.mark.smoke
class TestImportacao:

    def test_tab_rescisao_importa(self):
        import tab_rescisao
        assert hasattr(tab_rescisao, "render")

    def test_calculos_trabalhistas_importa(self):
        import calculos_trabalhistas as m
        for sym in ("calcular_rescisao", "calcular_aviso_previo",
                    "calcular_irrf", "calcular_inss", "_TIPOS_DEMISSAO"):
            assert hasattr(m, sym)

    def test_tipos_demissao_tem_8(self):
        from calculos_trabalhistas import _TIPOS_DEMISSAO
        assert len(_TIPOS_DEMISSAO) == 8

    def test_tipos_demissao_contem_chaves_corretas(self):
        from calculos_trabalhistas import _TIPOS_DEMISSAO
        for k in ("sem_justa_causa", "justa_causa", "pedido_demissao",
                  "acordo", "culpa_reciproca"):
            assert k in _TIPOS_DEMISSAO
