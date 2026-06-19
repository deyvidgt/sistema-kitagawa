# -*- coding: utf-8 -*-
"""
test_calculos.py
=================
Testes unitários para utils/calculos.py — core de jornada e escala.

Cobre:
  - verificar_dia_escala()        — tipo de dia por escala e data
  - calcular_horas_trabalhadas()  — horas com/sem intervalo, virada de dia
  - validar_jornada_diaria()      — alertas de jornada excessiva
  - JORNADA_PADRAO / JORNADA_MENSAL — constantes de configuração

Executar:
    pytest test_calculos.py -v
"""
import pytest
from datetime import date, time


# ════════════════════════════════════════════════════════════════════════════════
# Constantes
# ════════════════════════════════════════════════════════════════════════════════

class TestConstantes:

    def test_jornada_padrao_e_8(self):
        from utils.calculos import JORNADA_PADRAO
        assert JORNADA_PADRAO == 8.0

    def test_jornada_mensal_e_220(self):
        from utils.calculos import JORNADA_MENSAL
        assert JORNADA_MENSAL == 220


# ════════════════════════════════════════════════════════════════════════════════
# verificar_dia_escala — escala 5x2
# ════════════════════════════════════════════════════════════════════════════════

class TestVerificarDiaEscala5x2:
    """Segunda a Sexta = H1 | Sábado = H2 | Domingo = H3."""

    # 2026-03-02 = Segunda-feira
    _SEGUNDA = date(2026, 3, 2)
    _SABADO  = date(2026, 3, 7)
    _DOMINGO = date(2026, 3, 8)

    def _tipo(self, data, escala="5X2", inicio=None):
        from utils.calculos import verificar_dia_escala
        return verificar_dia_escala(data, inicio, escala)

    def test_segunda_h1(self):
        assert self._tipo(self._SEGUNDA) == "H1"

    def test_terca_h1(self):
        assert self._tipo(date(2026, 3, 3)) == "H1"

    def test_sabado_h2(self):
        assert self._tipo(self._SABADO) == "H2"

    def test_domingo_h3(self):
        assert self._tipo(self._DOMINGO) == "H3"

    def test_case_insensitive(self):
        from utils.calculos import verificar_dia_escala
        assert verificar_dia_escala(self._SEGUNDA, None, "5x2") == "H1"

    def test_adm_segunda_h1(self):
        assert self._tipo(self._SEGUNDA, escala="ADM") == "H1"

    def test_adm_sabado_h2(self):
        assert self._tipo(self._SABADO, escala="ADM") == "H2"

    def test_adm_domingo_h3(self):
        assert self._tipo(self._DOMINGO, escala="ADM") == "H3"


class TestVerificarDiaEscalaCiclica:
    # Usa 2026-03-02 (segunda-feira, não feriado) como data base para escalas cíclicas.
    # Evita colisão com feriados nacionais (01/01, tiradentes, etc.) que retornariam H3.
    _BASE = date(2026, 3, 2)

    def _tipo(self, delta, escala):
        from utils.calculos import verificar_dia_escala
        from datetime import timedelta
        alvo = self._BASE + timedelta(days=delta)
        return verificar_dia_escala(alvo, self._BASE, escala)

    # ── 6X1 ──────────────────────────────────────────────────────────────────
    def test_6x1_dia_0_a_5_h1(self):
        for d in range(6):
            assert self._tipo(d, "6X1") == "H1", f"Dia {d} deveria ser H1"

    def test_6x1_dia_6_h3(self):
        assert self._tipo(6, "6X1") == "H3"

    def test_6x1_ciclo_reinicia(self):
        assert self._tipo(7, "6X1") == "H1"

    # ── 4X2 ──────────────────────────────────────────────────────────────────
    def test_4x2_dia_0_a_3_h1(self):
        for d in range(4):
            assert self._tipo(d, "4X2") == "H1"

    def test_4x2_dias_4_5_h3(self):
        for d in (4, 5):
            assert self._tipo(d, "4X2") == "H3"

    # ── 12X36 ────────────────────────────────────────────────────────────────
    def test_12x36_alterna_h1_h3(self):
        assert self._tipo(0, "12X36") == "H1"
        assert self._tipo(1, "12X36") == "H3"
        assert self._tipo(2, "12X36") == "H1"

    # ── Sem data início ───────────────────────────────────────────────────────
    def test_sem_inicio_retorna_h1(self):
        from utils.calculos import verificar_dia_escala
        assert verificar_dia_escala(date(2026, 3, 5), None, "6X1") == "H1"

    # ── Escalas adicionais ────────────────────────────────────────────────────
    def test_24x48_ciclo_3(self):
        assert self._tipo(0, "24X48") == "H1"
        assert self._tipo(1, "24X48") == "H3"
        assert self._tipo(2, "24X48") == "H3"
        assert self._tipo(3, "24X48") == "H1"

    def test_2x2_alterna(self):
        assert self._tipo(0, "2X2") == "H1"
        assert self._tipo(1, "2X2") == "H1"
        assert self._tipo(2, "2X2") == "H3"
        assert self._tipo(3, "2X2") == "H3"


# ════════════════════════════════════════════════════════════════════════════════
# calcular_horas_trabalhadas
# ════════════════════════════════════════════════════════════════════════════════

class TestCalcularHorasTrabalhadas:

    _DIA = date(2026, 3, 10)

    def _calc(self, ent, sai, alm_sai=None, alm_ret=None):
        from utils.calculos import calcular_horas_trabalhadas
        return calcular_horas_trabalhadas(
            time(*ent), time(*sai), self._DIA,
            time(*alm_sai) if alm_sai else None,
            time(*alm_ret) if alm_ret else None,
        )

    def test_8h_com_intervalo_explicito(self):
        r = self._calc((8, 0), (17, 0), (12, 0), (13, 0))
        assert r["total_liquido"] == pytest.approx(8.0, abs=0.01)

    def test_8h_sem_intervalo_desconta_1h_automatico(self):
        """≥4h sem batida de almoço → 1h descontada automaticamente."""
        r = self._calc((8, 0), (17, 0))
        assert r["total_liquido"] == pytest.approx(8.0, abs=0.01)
        assert r["intervalo_automatico"] is True

    def test_menos_de_4h_sem_desconto(self):
        r = self._calc((8, 0), (11, 0))
        assert r["total_liquido"] == pytest.approx(3.0, abs=0.01)
        assert r["intervalo_automatico"] is False

    def test_virada_de_dia_turno_noturno(self):
        """Entrada 22h, saída 06h → 8h trabalhadas."""
        r = self._calc((22, 0), (6, 0))
        assert r["total_liquido"] == pytest.approx(7.0, abs=0.01)  # 8h - 1h auto

    def test_entrada_saida_iguais_zero_horas(self):
        r = self._calc((8, 0), (8, 0))
        assert r["total_bruto"] == pytest.approx(0.0, abs=0.01)

    def test_none_retorna_zeros(self):
        from utils.calculos import calcular_horas_trabalhadas
        r = calcular_horas_trabalhadas(None, None, self._DIA)
        assert r["total_liquido"] == 0.0

    def test_retorna_campos_obrigatorios(self):
        r = self._calc((8, 0), (17, 0))
        for campo in ("total_bruto", "intervalo", "total_liquido",
                      "entrada_real", "saida_real"):
            assert campo in r, f"Campo ausente: {campo}"

    def test_extra_registrado(self):
        """Entrada 7h, saída 18h → 10h bruto − 1h almoço = 9h líquido."""
        r = self._calc((7, 0), (18, 0))
        assert r["total_liquido"] == pytest.approx(10.0, abs=0.01)

    def test_total_liquido_nao_negativo(self):
        r = self._calc((8, 0), (8, 30), (8, 0), (8, 45))
        assert r["total_liquido"] >= 0.0

    def test_intervalo_maior_que_jornada_nao_negativo(self):
        """Intervalo maior que a jornada → total_liquido = 0, não negativo."""
        r = self._calc((8, 0), (9, 0), (8, 0), (11, 0))
        assert r["total_liquido"] == 0.0

    def test_valores_arredondados_2_casas(self):
        r = self._calc((8, 0), (17, 15))
        assert r["total_bruto"] == round(r["total_bruto"], 2)


# ════════════════════════════════════════════════════════════════════════════════
# validar_jornada_diaria
# ════════════════════════════════════════════════════════════════════════════════

class TestValidarJornadaDiaria:

    def _val(self, horas, limite=10.0):
        from utils.calculos import validar_jornada_diaria
        return validar_jornada_diaria(horas, limite)

    def test_dentro_do_limite_retorna_none(self):
        assert self._val(8.0) is None

    def test_exatamente_limite_retorna_none(self):
        assert self._val(10.0) is None

    def test_acima_do_limite_retorna_str(self):
        resultado = self._val(11.0)
        assert isinstance(resultado, str) and len(resultado) > 0

    def test_mensagem_contem_horas(self):
        resultado = self._val(12.5)
        assert "12" in resultado

    def test_limite_customizado(self):
        assert self._val(9.0, limite=8.0) is not None
        assert self._val(7.9, limite=8.0) is None
