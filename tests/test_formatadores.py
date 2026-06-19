# -*- coding: utf-8 -*-
"""
tests/test_formatadores.py
===========================
Testes unitários para utils/formatadores.py — Sistema Kitagawa.
Cobre todas as funções públicas de formatação sem dependência de banco.
"""
import pytest
from datetime import time, datetime


# ─────────────────────────────────────────────────────────────────────────────
# FORMATAR_MOEDA
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatarMoeda:

    def setup_method(self):
        from utils.formatadores import formatar_moeda
        self.fmt = formatar_moeda

    def test_valor_inteiro(self):
        assert self.fmt(1000) == "R$ 1.000,00"

    def test_valor_decimal(self):
        assert self.fmt(1234.56) == "R$ 1.234,56"

    def test_valor_zero(self):
        assert self.fmt(0) == "R$ 0,00"

    def test_valor_none_retorna_zero(self):
        assert self.fmt(None) == "R$ 0,00"

    def test_valor_negativo(self):
        result = self.fmt(-500.0)
        assert "500" in result and "R$" in result

    def test_valor_string_numerica(self):
        assert self.fmt("2500.00") == "R$ 2.500,00"

    def test_valor_string_invalida_retorna_zero(self):
        assert self.fmt("abc") == "R$ 0,00"

    def test_separador_milhar_ponto(self):
        result = self.fmt(1000000)
        assert "." in result  # ponto como separador de milhar no BR

    def test_separador_decimal_virgula(self):
        result = self.fmt(1.5)
        assert "," in result  # vírgula como separador decimal no BR


# ─────────────────────────────────────────────────────────────────────────────
# FORMATAR_HORAS (minutos → HH:MM)
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatarHoras:

    def setup_method(self):
        from utils.formatadores import formatar_horas
        self.fmt = formatar_horas

    def test_125_minutos(self):
        assert self.fmt(125) == "02:05"

    def test_zero_minutos(self):
        assert self.fmt(0) == "00:00"

    def test_60_minutos(self):
        assert self.fmt(60) == "01:00"

    def test_negativo(self):
        result = self.fmt(-90)
        assert result == "-01:30"

    def test_none_retorna_zerado(self):
        assert self.fmt(None) == "00:00"

    def test_decimal(self):
        result = self.fmt(90.7)
        assert result == "01:30"

    def test_mais_de_24h(self):
        result = self.fmt(1500)  # 25 horas
        assert "25" in result


# ─────────────────────────────────────────────────────────────────────────────
# FORMATAR_DECIMAL_HORAS
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatarDecimalHoras:

    def setup_method(self):
        from utils.formatadores import formatar_decimal_horas
        self.fmt = formatar_decimal_horas

    def test_8_5_horas(self):
        assert self.fmt(8.5) == "8,50h"

    def test_zero(self):
        assert self.fmt(0) == "0,00h"

    def test_none(self):
        assert self.fmt(None) == "0,00h"

    def test_casas_decimais_customizadas(self):
        result = self.fmt(8.333, casas_decimais=1)
        assert result == "8,3h"

    def test_separador_decimal_virgula(self):
        result = self.fmt(1.5)
        assert "," in result and "." not in result


# ─────────────────────────────────────────────────────────────────────────────
# FORMATAR_DATA
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatarData:

    def setup_method(self):
        from utils.formatadores import formatar_data
        self.fmt = formatar_data

    def test_iso_para_br(self):
        assert self.fmt("2025-02-05") == "05/02/2025"

    def test_none_retorna_vazio(self):
        assert self.fmt(None) == ""

    def test_datetime_object(self):
        dt = datetime(2026, 3, 21, 10, 30)
        assert self.fmt(dt) == "21/03/2026"

    def test_formato_customizado(self):
        result = self.fmt("2026-01-15", formato="%Y/%m/%d")
        assert result == "2026/01/15"

    def test_string_invalida_retorna_string(self):
        result = self.fmt("nao-e-data")
        assert isinstance(result, str)

    def test_data_com_hora(self):
        result = self.fmt("2026-03-21 14:30:00")
        assert "21/03/2026" in result


# ─────────────────────────────────────────────────────────────────────────────
# FORMATAR_HORARIO
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatarHorario:

    def setup_method(self):
        from utils.formatadores import formatar_horario
        self.fmt = formatar_horario

    def test_string_com_segundos(self):
        assert self.fmt("08:30:00") == "08:30"

    def test_string_sem_segundos(self):
        assert self.fmt("14:45") == "14:45"

    def test_time_object(self):
        assert self.fmt(time(8, 30)) == "08:30"

    def test_none_retorna_vazio(self):
        assert self.fmt(None) == ""

    def test_string_vazia(self):
        assert self.fmt("") == ""

    def test_status_especial_folga(self):
        result = self.fmt("folga")
        assert "FOLGA" in result.upper()

    def test_zero_padding(self):
        assert self.fmt("8:5") == "08:05"


# ─────────────────────────────────────────────────────────────────────────────
# FORMATAR_CPF
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatarCpf:

    def setup_method(self):
        from utils.formatadores import formatar_cpf
        self.fmt = formatar_cpf

    def test_11_digitos(self):
        assert self.fmt("12345678900") == "123.456.789-00"

    def test_ja_formatado_retorna_igual(self):
        result = self.fmt("123.456.789-00")
        assert "123" in result and "456" in result

    def test_none_retorna_vazio(self):
        assert self.fmt(None) == ""

    def test_numero_inteiro(self):
        result = self.fmt(12345678900)
        assert isinstance(result, str) and len(result) > 0


# ─────────────────────────────────────────────────────────────────────────────
# FORMATAR_TELEFONE
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatarTelefone:

    def setup_method(self):
        from utils.formatadores import formatar_telefone
        self.fmt = formatar_telefone

    def test_celular_11_digitos(self):
        result = self.fmt("11987654321")
        assert "(11)" in result and "98765" in result

    def test_fixo_10_digitos(self):
        result = self.fmt("1134567890")
        assert "(11)" in result

    def test_none_retorna_vazio(self):
        assert self.fmt(None) == ""

    def test_ja_formatado(self):
        result = self.fmt("(11) 98765-4321")
        assert isinstance(result, str) and len(result) > 0


# ─────────────────────────────────────────────────────────────────────────────
# FORMATAR_PORCENTAGEM
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatarPorcentagem:

    def setup_method(self):
        from utils.formatadores import formatar_porcentagem
        self.fmt = formatar_porcentagem

    def test_valor_basico(self):
        result = self.fmt(15.5)
        assert "15" in result and "%" in result

    def test_zero(self):
        result = self.fmt(0)
        assert "0" in result

    def test_none_retorna_zero(self):
        result = self.fmt(None)
        assert "0" in result


# ─────────────────────────────────────────────────────────────────────────────
# ABREVIAR_NOME
# ─────────────────────────────────────────────────────────────────────────────

class TestAbreviarNome:

    def setup_method(self):
        from utils.formatadores import abreviar_nome
        self.fmt = abreviar_nome

    def test_nome_curto_sem_abreviacao(self):
        result = self.fmt("João Silva", tamanho_max=25)
        assert result == "João Silva"

    def test_nome_longo_abreviado(self):
        result = self.fmt("José Roberto da Silva Santos Oliveira", tamanho_max=20)
        assert len(result) <= 25  # pode ter margem

    def test_string_vazia(self):
        result = self.fmt("")
        assert result == ""

    def test_nome_unico(self):
        result = self.fmt("Carlos")
        assert "Carlos" in result


# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────────────────────────────────────

class TestConstantes:

    def test_meses_pt_tem_12(self):
        from utils.formatadores import MESES_PT
        assert len(MESES_PT) == 12

    def test_meses_pt_janeiro_primeiro(self):
        from utils.formatadores import MESES_PT
        assert MESES_PT[0] == "Janeiro"

    def test_meses_pt_dezembro_ultimo(self):
        from utils.formatadores import MESES_PT
        assert MESES_PT[11] == "Dezembro"

    def test_meses_dict_indexado_por_1(self):
        from utils.formatadores import MESES_DICT
        assert MESES_DICT[1] == "Janeiro"
        assert MESES_DICT[12] == "Dezembro"

    def test_dias_semana_tem_7(self):
        from utils.formatadores import DIAS_SEMANA_PT
        assert len(DIAS_SEMANA_PT) == 7

    def test_dias_semana_abrev_tem_7(self):
        from utils.formatadores import DIAS_SEMANA_ABREV
        assert len(DIAS_SEMANA_ABREV) == 7


# ═══════════════════════════════════════════════════════════════════════════════
# formatar_numero
# ═══════════════════════════════════════════════════════════════════════════════

class TestFormatarNumero:

    def _fn(self, v, casas=0):
        from utils.formatadores import formatar_numero
        return formatar_numero(v, casas_decimais=casas)

    def test_inteiro_sem_decimais(self):
        assert self._fn(1234) == "1.234"

    def test_com_decimais(self):
        assert self._fn(1234.56, 2) == "1.234,56"

    def test_zero_retorna_zero(self):
        assert self._fn(0) == "0"

    def test_none_retorna_zero(self):
        assert self._fn(None) == "0"

    def test_milhao(self):
        assert self._fn(1_000_000) == "1.000.000"

    def test_negativo(self):
        resultado = self._fn(-500, 0)
        assert "500" in resultado

    def test_string_numerica_aceita(self):
        assert self._fn("2500") == "2.500"


# ═══════════════════════════════════════════════════════════════════════════════
# formatar_status
# ═══════════════════════════════════════════════════════════════════════════════

class TestFormatarStatus:

    def _fs(self, status):
        from utils.formatadores import formatar_status
        return formatar_status(status)

    def test_ativo_retorna_verde(self):
        emoji, cor = self._fs("ATIVO")
        assert emoji == "✅"
        assert cor.startswith("#")

    def test_demitido_retorna_vermelho(self):
        emoji, cor = self._fs("DEMITIDO")
        assert emoji == "❌"

    def test_ferias_retorna_emoji(self):
        emoji, _ = self._fs("FÉRIAS")
        assert len(emoji) > 0

    def test_case_insensitive(self):
        assert self._fs("ativo") == self._fs("ATIVO")

    def test_status_desconhecido_retorna_padrao(self):
        emoji, cor = self._fs("STATUS_INVALIDO")
        assert isinstance(emoji, str)
        assert isinstance(cor, str) and cor.startswith("#")

    def test_retorna_tupla_de_dois(self):
        resultado = self._fs("FOLGA")
        assert isinstance(resultado, tuple) and len(resultado) == 2

    def test_todos_status_conhecidos(self):
        from utils.formatadores import formatar_status
        for status in ("ATIVO", "DEMITIDO", "FÉRIAS", "FOLGA", "TRABALHO",
                       "ATESTADO", "FALTA", "DISPENSA", "FERIADO"):
            emoji, cor = formatar_status(status)
            assert emoji and cor


# ═══════════════════════════════════════════════════════════════════════════════
# destacar_valor_positivo_negativo
# ═══════════════════════════════════════════════════════════════════════════════

class TestDestacarValor:

    def _dv(self, v):
        from utils.formatadores import destacar_valor_positivo_negativo
        return destacar_valor_positivo_negativo(v)

    def test_positivo_retorna_classe_positiva(self):
        assert self._dv(100.0) == "valor-positivo"

    def test_negativo_retorna_classe_negativa(self):
        assert self._dv(-50.0) == "valor-negativo"

    def test_zero_retorna_neutro(self):
        assert self._dv(0) == "valor-neutro"

    def test_none_retorna_vazio(self):
        assert self._dv(None) == ""

    def test_string_invalida_retorna_vazio(self):
        assert self._dv("abc") == ""

    def test_string_numerica_funciona(self):
        assert self._dv("250.5") == "valor-positivo"
