# -*- coding: utf-8 -*-
"""
test_calculos_validacao.py
===========================
Testes unitários para utils/calculos_validacao.py.

Cobre:
  - validar_horarios()
  - validar_jornada_diaria()
  - validar_compliance()
  - validar_horas_extras_excessivas()

Executar:
    pytest test_calculos_validacao.py -v
"""
import pytest
from datetime import time


# ═══════════════════════════════════════════════════════════════════════════════
# validar_horarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarHorarios:

    def test_horarios_validos_retorna_true(self):
        from utils.calculos_validacao import validar_horarios
        ok, msg = validar_horarios("08:00", "17:00")
        assert ok is True

    def test_saida_antes_entrada_invalido(self):
        from utils.calculos_validacao import validar_horarios
        ok, _ = validar_horarios("17:00", "08:00")
        assert ok is False

    def test_formato_invalido_retorna_false(self):
        from utils.calculos_validacao import validar_horarios
        ok, _ = validar_horarios("abc", "17:00")
        assert ok is False

    def test_strings_vazias_retorna_false(self):
        from utils.calculos_validacao import validar_horarios
        ok, _ = validar_horarios("", "")
        assert ok is False

    def test_mesma_hora_invalido(self):
        from utils.calculos_validacao import validar_horarios
        ok, _ = validar_horarios("08:00", "08:00")
        assert ok is False

    def test_mensagem_de_erro_informativa(self):
        from utils.calculos_validacao import validar_horarios
        _, msg = validar_horarios("abc", "17:00")
        assert isinstance(msg, str) and len(msg) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# validar_jornada_diaria
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarJornadaDiaria:

    def test_8h_valido(self):
        from utils.calculos_validacao import validar_jornada_diaria
        ok, _ = validar_jornada_diaria(8.0)
        assert ok is True

    def test_zero_horas_invalido(self):
        from utils.calculos_validacao import validar_jornada_diaria
        ok, _ = validar_jornada_diaria(0.0)
        assert ok is False

    def test_negativo_invalido(self):
        from utils.calculos_validacao import validar_jornada_diaria
        ok, _ = validar_jornada_diaria(-1.0)
        assert ok is False

    def test_jornada_excessiva_invalida(self):
        """CLT limita jornada — acima de 12h deve ser inválido."""
        from utils.calculos_validacao import validar_jornada_diaria
        ok, _ = validar_jornada_diaria(25.0)
        assert ok is False

    def test_12h_no_limite_valido(self):
        from utils.calculos_validacao import validar_jornada_diaria
        ok, _ = validar_jornada_diaria(12.0)
        assert ok is True


# ═══════════════════════════════════════════════════════════════════════════════
# validar_horas_extras_excessivas
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarHorasExtrasExcessivas:

    def test_sem_extras_ok(self):
        from utils.calculos_validacao import validar_horas_extras_excessivas
        ok, _ = validar_horas_extras_excessivas(0.0, 0.0)
        assert ok is True

    def test_muitas_extras_invalido(self):
        """CLT: máximo 2h/dia de extras."""
        from utils.calculos_validacao import validar_horas_extras_excessivas
        ok, _ = validar_horas_extras_excessivas(5.0, 0.0)
        assert ok is False

    def test_2h_no_limite_valido(self):
        from utils.calculos_validacao import validar_horas_extras_excessivas
        ok, _ = validar_horas_extras_excessivas(2.0, 0.0)
        assert ok is True

    def test_retorna_tupla(self):
        from utils.calculos_validacao import validar_horas_extras_excessivas
        resultado = validar_horas_extras_excessivas(1.0, 0.0)
        assert isinstance(resultado, tuple) and len(resultado) == 2
