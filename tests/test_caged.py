# -*- coding: utf-8 -*-
import sys
import pathlib
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

from utils.caged import (
    _fmt_salario,
    _fmt_cpf,
    _fmt_pis,
    _fmt_nome,
    _fmt_data,
    _cbo,
    _tipo_emprego,
    TIPO_EMPREGO_CLT,
    TIPO_EMPREGO_RURAL,
    MUNICIPIO_IBGE_PADRAO,
)


class TestFmtSalario:
    def test_dois_mil(self):
        assert _fmt_salario(2000.0) == "000000200000"

    def test_zero(self):
        assert _fmt_salario(0.0) == "000000000000"

    def test_comprimento_12(self):
        assert len(_fmt_salario(1234.56)) == 12

    def test_com_centavos(self):
        # 1500.50 → 150050 centavos → "000000150050"
        assert _fmt_salario(1500.50) == "000000150050"

    def test_valor_grande(self):
        result = _fmt_salario(99999.99)
        assert len(result) == 12

    def test_arredondamento(self):
        # 1.999 deve arredondar para 200 centavos
        assert _fmt_salario(1.999) == "000000000200"


class TestFmtCpf:
    def test_cpf_completo(self):
        assert _fmt_cpf("123.456.789-09") == "12345678909"

    def test_cpf_sem_formatacao(self):
        assert _fmt_cpf("12345678909") == "12345678909"

    def test_cpf_curto_padded(self):
        assert _fmt_cpf("1234567") == "00001234567"

    def test_none_retorna_zeros(self):
        assert _fmt_cpf(None) == "00000000000"

    def test_vazio_retorna_zeros(self):
        assert _fmt_cpf("") == "00000000000"

    def test_comprimento_11(self):
        assert len(_fmt_cpf("123.456.789-09")) == 11


class TestFmtPis:
    def test_pis_completo(self):
        assert _fmt_pis("123.45678.90-1") == "12345678901"

    def test_none_retorna_zeros(self):
        assert _fmt_pis(None) == "00000000000"

    def test_comprimento_11(self):
        assert len(_fmt_pis("12345678901")) == 11


class TestFmtNome:
    def test_comprimento_40(self):
        assert len(_fmt_nome("João Silva")) == 40

    def test_maiusculas(self):
        assert _fmt_nome("joão silva") == _fmt_nome("joão silva").upper()

    def test_sem_acento(self):
        result = _fmt_nome("José Araújo")
        assert "Ã" not in result
        assert "É" not in result

    def test_truncado_em_40(self):
        nome_longo = "A" * 50
        assert len(_fmt_nome(nome_longo)) == 40

    def test_espacos_a_direita(self):
        result = _fmt_nome("ANA")
        assert result.endswith(" ")
        assert result.rstrip() == "ANA"


class TestFmtData:
    def test_iso_para_ddmmaaaa(self):
        assert _fmt_data("2026-06-20") == "20062026"

    def test_date_object(self):
        assert _fmt_data(date(2026, 1, 15)) == "15012026"

    def test_none_retorna_espacos(self):
        result = _fmt_data(None)
        assert len(result) == 8
        assert result.strip() == ""

    def test_data_invalida_retorna_espacos(self):
        result = _fmt_data("data-invalida")
        assert len(result) == 8

    def test_primeiro_jan(self):
        assert _fmt_data("2026-01-01") == "01012026"


class TestCbo:
    def test_tratorista_rural(self):
        assert _cbo("Tratorista Rural") == "612305"

    def test_motorista_onibus(self):
        assert _cbo("Motorista de Ônibus") == "782305"

    def test_mecanico(self):
        assert _cbo("Mecânico") == "914105"

    def test_none_retorna_padrao(self):
        assert _cbo(None) == "612305"

    def test_funcao_desconhecida_retorna_padrao(self):
        assert _cbo("Programador Python") == "612305"

    def test_case_insensitive(self):
        assert _cbo("TRATORISTA RURAL") == "612305"

    def test_comprimento_6_digitos(self):
        result = _cbo("Tratorista Rural")
        assert len(result) == 6
        assert result.isdigit()


class TestTipoEmprego:
    def test_clt_padrao(self):
        assert _tipo_emprego("CLT") == TIPO_EMPREGO_CLT

    def test_vazio_clt(self):
        assert _tipo_emprego("") == TIPO_EMPREGO_CLT

    def test_none_clt(self):
        assert _tipo_emprego(None) == TIPO_EMPREGO_CLT

    def test_rural(self):
        assert _tipo_emprego("RURAL") == TIPO_EMPREGO_RURAL

    def test_rural_case_insensitive(self):
        assert _tipo_emprego("rural") == TIPO_EMPREGO_RURAL

    def test_desconhecido_clt(self):
        assert _tipo_emprego("COOPERADO") == TIPO_EMPREGO_CLT


class TestConstantes:
    def test_municipio_ibge_7_digitos(self):
        assert len(MUNICIPIO_IBGE_PADRAO) == 7
        assert MUNICIPIO_IBGE_PADRAO.isdigit()
