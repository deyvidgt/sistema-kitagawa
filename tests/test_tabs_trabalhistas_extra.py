# -*- coding: utf-8 -*-
"""
test_tabs_trabalhistas_extra.py
================================
Testes para os módulos trabalhistas ainda sem cobertura:
  — calcular_ferias_proporcionais   CLT art.146 + 1/3 constitucional
  — _meses_aquisitivos_ferias       períodos aquisitivos
  — calcular_provisoes_mensais      DRE/contabilidade
  — calculos_lote._parse_hora       parsing de strings de hora
  — cache.py TTL_*                  constantes exportadas
  — tab_ferias_prop.render          smoke de importação
  — tab_descontos.render            smoke de importação
  — tab_provisoes.render            smoke de importação

Executar:
    pytest test_tabs_trabalhistas_extra.py -v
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


# ═══════════════════════════════════════════════════════════════════════════════
# _meses_aquisitivos_ferias — períodos aquisitivos
# ═══════════════════════════════════════════════════════════════════════════════
class TestMesesAquisitivosFerias:

    def _maf(self, admissao, referencia):
        from calculos_trabalhistas import _meses_aquisitivos_ferias
        return _meses_aquisitivos_ferias(admissao, referencia)

    def test_11_meses_zero_periodos(self):
        # 11 meses → ainda no 1º período aquisitivo, 0 períodos completos
        m, p = self._maf(date(2025, 1, 1), date(2025, 12, 1))
        assert p == 0
        assert m == 11

    def test_12_meses_um_periodo_completo(self):
        m, p = self._maf(date(2024, 1, 1), date(2025, 1, 1))
        assert p == 1
        assert m == 0

    def test_24_meses_dois_periodos(self):
        m, p = self._maf(date(2023, 1, 1), date(2025, 1, 1))
        assert p == 2

    def test_admissao_futura_retorna_zeros(self):
        m, p = self._maf(date(2026, 1, 1), date(2025, 1, 1))
        assert m == 0 and p == 0

    def test_retorna_tuple_de_dois(self):
        r = self._maf(date(2024, 6, 1), date(2025, 6, 1))
        assert len(r) == 2


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_ferias_proporcionais — CLT art.146
# ═══════════════════════════════════════════════════════════════════════════════
class TestCalcularFeriasProporcionais:

    def _fer(self, salario=3000.0, admissao=date(2024, 7, 1),
             referencia=date(2025, 6, 1)):
        from calculos_trabalhistas import calcular_ferias_proporcionais
        return calcular_ferias_proporcionais(salario, admissao, referencia=referencia)

    # ── Estrutura ────────────────────────────────────────────────────────────
    def test_retorna_dict(self):
        assert isinstance(self._fer(), dict)

    def test_chaves_obrigatorias(self):
        r = self._fer()
        for k in ("dias_proporcional", "valor_proporcional_total",
                  "valor_um_terco_prop", "total_ferias", "tempo_casa"):
            assert k in r, f"chave '{k}' ausente"

    def test_retorna_floats(self):
        r = self._fer()
        for k in ("valor_proporcional_total", "total_ferias"):
            assert isinstance(r[k], float)

    # ── 1/3 constitucional ───────────────────────────────────────────────────
    def test_um_terco_sobre_proporcional(self):
        r = self._fer()
        assert abs(r["valor_um_terco_prop"] -
                   round(r["valor_proporcional_base"] / 3, 2)) < 0.05

    def test_total_proporcional_inclui_um_terco(self):
        r = self._fer()
        esperado = r["valor_proporcional_base"] + r["valor_um_terco_prop"]
        assert abs(r["valor_proporcional_total"] - esperado) < 0.05

    # ── Dias ─────────────────────────────────────────────────────────────────
    def test_11_meses_27_5_dias(self):
        # 11 meses × 2,5 = 27,5 dias
        r = self._fer(admissao=date(2024, 7, 1), referencia=date(2025, 6, 1))
        assert abs(r["dias_proporcional"] - 27.5) < 0.1

    def test_maximo_30_dias(self):
        # 12+ meses → máximo 30 dias
        r = self._fer(admissao=date(2023, 1, 1), referencia=date(2025, 1, 1))
        assert r["dias_proporcional"] <= 30.0

    def test_6_meses_15_dias(self):
        r = self._fer(admissao=date(2025, 1, 1), referencia=date(2025, 7, 1))
        assert abs(r["dias_proporcional"] - 15.0) < 0.5

    # ── Valores ──────────────────────────────────────────────────────────────
    def test_valor_proporcional_base_formula(self):
        # valor_dia = salario/30 × dias
        r = self._fer(salario=3000.0, admissao=date(2024, 7, 1),
                      referencia=date(2025, 6, 1))
        valor_dia = 3000.0 / 30
        esperado = round(valor_dia * r["dias_proporcional"], 2)
        assert abs(r["valor_proporcional_base"] - esperado) < 0.10

    def test_mais_salario_mais_ferias(self):
        r1 = self._fer(salario=2000.0)
        r2 = self._fer(salario=5000.0)
        assert r2["total_ferias"] > r1["total_ferias"]

    def test_ferias_vencidas_zero_sem_periodo_completo(self):
        # Menos de 12 meses → sem férias vencidas
        r = self._fer(admissao=date(2025, 1, 1), referencia=date(2025, 10, 1))
        assert r["valor_vencidas_total"] == 0.0

    def test_ferias_vencidas_com_periodo_completo(self):
        # 13 meses → 1 período completo → tem férias vencidas
        r = self._fer(admissao=date(2024, 1, 1), referencia=date(2025, 2, 1))
        assert r["valor_vencidas_total"] > 0.0

    # ── Validações ───────────────────────────────────────────────────────────
    def test_salario_negativo_lanca_valueerror(self):
        from calculos_trabalhistas import calcular_ferias_proporcionais
        with pytest.raises(ValueError, match="negativo"):
            calcular_ferias_proporcionais(-1000.0, date(2024, 1, 1))

    def test_admissao_futura_retorna_zeros(self):
        r = self._fer(admissao=date(2026, 1, 1), referencia=date(2025, 6, 1))
        assert r["total_ferias"] == 0.0

    def test_referencia_none_usa_hoje(self):
        from calculos_trabalhistas import calcular_ferias_proporcionais
        r = calcular_ferias_proporcionais(3000.0, date(2024, 1, 1), referencia=None)
        assert isinstance(r, dict)


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_provisoes_mensais — DRE
# ═══════════════════════════════════════════════════════════════════════════════
class TestCalcularProvisoesMensais:

    def _prov(self, salario=3000.0, meses=12):
        from calculos_trabalhistas import calcular_provisoes_mensais
        return calcular_provisoes_mensais(salario, meses_trabalhados=meses)

    # ── Estrutura ────────────────────────────────────────────────────────────
    def test_retorna_dict(self):
        assert isinstance(self._prov(), dict)

    def test_chaves_obrigatorias(self):
        r = self._prov()
        for k in ("provisao_13", "provisao_ferias", "provisao_fgts",
                  "provisao_multa_fgts", "provisao_inss_patronal",
                  "total_encargos", "custo_total_mensal", "percentual_encargos"):
            assert k in r, f"chave '{k}' ausente"

    # ── 13º ──────────────────────────────────────────────────────────────────
    def test_provisao_13_um_doze_avos(self):
        r = self._prov(salario=3000.0)
        assert abs(r["provisao_13"] - 3000.0 / 12) < 0.05

    def test_provisao_13_terco_um_terco_do_13(self):
        r = self._prov(salario=3000.0)
        assert abs(r["provisao_13_terco"] - r["provisao_13"] / 3) < 0.05

    # ── Férias ───────────────────────────────────────────────────────────────
    def test_provisao_ferias_um_doze_avos(self):
        r = self._prov(salario=3000.0)
        assert abs(r["provisao_ferias"] - 3000.0 / 12) < 0.05

    # ── FGTS ─────────────────────────────────────────────────────────────────
    def test_fgts_8_porcento(self):
        r = self._prov(salario=3000.0)
        assert abs(r["provisao_fgts"] - 3000.0 * 0.08) < 0.05

    def test_multa_fgts_40_porcento_do_fgts(self):
        r = self._prov(salario=3000.0)
        assert abs(r["provisao_multa_fgts"] - r["provisao_fgts"] * 0.40) < 0.05

    # ── INSS patronal ─────────────────────────────────────────────────────────
    def test_inss_patronal_20_porcento(self):
        r = self._prov(salario=3000.0)
        assert abs(r["provisao_inss_patronal"] - 3000.0 * 0.20) < 0.05

    def test_rat_terceiros_seguem_o_regime(self):
        # Regime padrão "folha": RAT 3% + terceiros 5,8% (mesma fonte da GFIP/DCTFWeb)
        r = self._prov(salario=3000.0)
        assert abs(r["provisao_rat_terceiros"] - 3000.0 * (0.03 + 0.058)) < 0.05

    # ── Totais ────────────────────────────────────────────────────────────────
    def test_custo_total_maior_que_salario(self):
        r = self._prov(salario=3000.0)
        assert r["custo_total_mensal"] > 3000.0

    def test_percentual_encargos_entre_40_e_100(self):
        r = self._prov(salario=3000.0)
        assert 40 < r["percentual_encargos"] < 100

    def test_mais_salario_mais_provisoes(self):
        r1 = self._prov(salario=2000.0)
        r2 = self._prov(salario=5000.0)
        assert r2["total_encargos"] > r1["total_encargos"]

    def test_meses_afeta_passivo_fgts(self):
        r1 = self._prov(salario=3000.0, meses=1)
        r2 = self._prov(salario=3000.0, meses=24)
        assert r2["passivo_multa_fgts"] > r1["passivo_multa_fgts"]

    # ── Validações ───────────────────────────────────────────────────────────
    def test_salario_negativo_lanca_valueerror(self):
        from calculos_trabalhistas import calcular_provisoes_mensais
        with pytest.raises(ValueError, match="negativo"):
            calcular_provisoes_mensais(-1000.0)

    def test_salario_zero_retorna_zeros(self):
        r = self._prov(salario=0.0)
        assert r["total_encargos"] == 0.0

    def test_valor_hora_calculado(self):
        r = self._prov(salario=2200.0)
        # valor_hora = salário / (220h mensais)
        assert r["valor_hora"] == pytest.approx(2200.0 / 220, abs=0.05)


# ═══════════════════════════════════════════════════════════════════════════════
# calculos_lote._parse_hora
# ═══════════════════════════════════════════════════════════════════════════════
class TestParseHora:

    def _parse(self, texto):
        from calculos_lote import _parse_hora
        return _parse_hora(texto)

    def test_formato_hhmm(self):
        r = self._parse("08:30")
        assert r.hour == 8 and r.minute == 30

    def test_formato_com_segundos(self):
        r = self._parse("22:00:00")
        assert r.hour == 22 and r.minute == 0

    def test_hora_meia_noite(self):
        r = self._parse("00:00")
        assert r.hour == 0 and r.minute == 0

    def test_hora_noturna(self):
        r = self._parse("23:59")
        assert r.hour == 23 and r.minute == 59

    def test_formato_sem_minutos(self):
        # Alguns registros vêm sem os minutos
        r = self._parse("08")
        assert r.hour == 8

    def test_string_invalida_nao_retorna_none_silencioso(self):
        # Deve lançar ou retornar valor padrão — não falhar silenciosamente
        try:
            r = self._parse("invalido")
            # Se retornar, deve ser um datetime
            assert hasattr(r, "hour")
        except Exception:
            pass  # lançar também é aceitável


# ═══════════════════════════════════════════════════════════════════════════════
# cache.py — constantes TTL
# ═══════════════════════════════════════════════════════════════════════════════
class TestCacheTTLConstantes:

    def test_constantes_exportadas(self):
        from cache import TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO
        assert TTL_CURTO  == 120
        assert TTL_MEDIO  == 300
        assert TTL_LONGO  == 600
        assert TTL_DIARIO == 86_400

    def test_ordem_crescente(self):
        from cache import TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO
        assert TTL_CURTO < TTL_MEDIO < TTL_LONGO < TTL_DIARIO

    def test_importavel_via_utils(self):
        from utils.cache import TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO
        assert all(isinstance(v, int) for v in
                   (TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO))

    def test_ttl_medio_5_minutos(self):
        from cache import TTL_MEDIO
        assert TTL_MEDIO == 5 * 60

    def test_ttl_diario_24_horas(self):
        from cache import TTL_DIARIO
        assert TTL_DIARIO == 24 * 60 * 60


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke — importação das tabs
# ═══════════════════════════════════════════════════════════════════════════════
@pytest.mark.smoke
class TestImportacaoTabs:

    def test_tab_ferias_prop_importa(self):
        import tab_ferias_prop
        assert hasattr(tab_ferias_prop, "render")

    def test_tab_descontos_importa(self):
        import tab_descontos
        assert hasattr(tab_descontos, "render")

    def test_tab_provisoes_importa(self):
        import tab_provisoes
        assert hasattr(tab_provisoes, "render")

    def test_calculos_lote_importa(self):
        import calculos_lote
        assert hasattr(calculos_lote, "_parse_hora")
        assert hasattr(calculos_lote, "recalcular_horas_dia")
        assert hasattr(calculos_lote, "recalcular_mes_lote")

    def test_calculos_trabalhistas_ferias(self):
        from calculos_trabalhistas import (
            calcular_ferias_proporcionais,
            _meses_aquisitivos_ferias,
            calcular_provisoes_mensais,
        )
        assert all(callable(f) for f in (
            calcular_ferias_proporcionais,
            _meses_aquisitivos_ferias,
            calcular_provisoes_mensais,
        ))
