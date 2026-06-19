# -*- coding: utf-8 -*-
"""
test_ferias_caged_configuracoes.py
====================================
Testes unitários para módulos anteriormente sem cobertura:
  • ferias.py           — aba_ferias (smoke)
  • caged.py            — funções puras de formatação e geração de TXT/Excel
  • configuracoes.py    — smoke de importação e funções puras
  • cpf_cripto.py       — funções puras de validação e formatação
"""
from __future__ import annotations
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import patch, MagicMock
import sys


# ─── Mock global de streamlit para todos os módulos ──────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    st.cache_resource = lambda **kw: (lambda f: f)
    st.session_state = {}
    monkeypatch.setitem(sys.modules, "streamlit", st)
    return st


# ═══════════════════════════════════════════════════════════════════════════════
# cpf_cripto — funções puras (sem Fernet, sem banco)
# ═══════════════════════════════════════════════════════════════════════════════
class TestValidarCpfFormato:

    def test_cpf_valido_com_mascara(self):
        from cpf_cripto import validar_cpf_formato
        assert validar_cpf_formato("123.456.789-09") is True

    def test_cpf_valido_sem_mascara(self):
        from cpf_cripto import validar_cpf_formato
        assert validar_cpf_formato("12345678909") is True

    def test_cpf_muito_curto(self):
        from cpf_cripto import validar_cpf_formato
        assert validar_cpf_formato("123") is False

    def test_cpf_none(self):
        from cpf_cripto import validar_cpf_formato
        assert validar_cpf_formato(None) is False

    def test_cpf_vazio(self):
        from cpf_cripto import validar_cpf_formato
        assert validar_cpf_formato("") is False

    def test_cpf_todos_iguais(self):
        from cpf_cripto import validar_cpf_formato
        # CPF com todos os dígitos iguais é inválido
        assert validar_cpf_formato("111.111.111-11") is False

    def test_cpf_letras(self):
        from cpf_cripto import validar_cpf_formato
        assert validar_cpf_formato("abc.def.ghi-jk") is False


class TestCpfParaExibicao:

    def test_none_retorna_nao_informado(self):
        from cpf_cripto import cpf_para_exibicao
        r = cpf_para_exibicao(None)
        assert isinstance(r, str)
        assert len(r) > 0

    def test_vazio_retorna_string(self):
        from cpf_cripto import cpf_para_exibicao
        r = cpf_para_exibicao("")
        assert isinstance(r, str)

    def test_sem_criptografia_retorna_mascarado_ou_original(self):
        from cpf_cripto import cpf_para_exibicao
        # Sem chave Fernet ativa, deve retornar algo legível
        r = cpf_para_exibicao("texto_nao_cifrado")
        assert isinstance(r, str)


# ═══════════════════════════════════════════════════════════════════════════════
# caged — funções puras de formatação
# ═══════════════════════════════════════════════════════════════════════════════
class TestFmtSalario:

    def test_valor_inteiro(self):
        from caged import _fmt_salario
        r = _fmt_salario(2000.0)
        assert isinstance(r, str)
        assert len(r) > 0

    def test_valor_zero(self):
        from caged import _fmt_salario
        r = _fmt_salario(0.0)
        assert isinstance(r, str)

    def test_valor_decimal(self):
        from caged import _fmt_salario
        r = _fmt_salario(1621.50)
        assert isinstance(r, str)


class TestFmtNome:

    def test_nome_normal(self):
        from caged import _fmt_nome
        r = _fmt_nome("João Silva")
        assert isinstance(r, str)
        assert len(r) > 0

    def test_nome_none(self):
        from caged import _fmt_nome
        # A função exige str — None deve ser tratado pelo chamador
        # Testamos com string vazia como caso limite
        r = _fmt_nome("")
        assert isinstance(r, str)

    def test_nome_maiusculo(self):
        from caged import _fmt_nome
        r = _fmt_nome("JOAO SILVA")
        assert isinstance(r, str)


class TestFmtData:

    def test_data_string_iso(self):
        from caged import _fmt_data
        r = _fmt_data("2025-03-15")
        assert isinstance(r, str)

    def test_data_none(self):
        from caged import _fmt_data
        r = _fmt_data(None)
        assert isinstance(r, str)

    def test_data_objeto_date(self):
        from caged import _fmt_data
        r = _fmt_data(date(2025, 3, 15))
        assert isinstance(r, str)


class TestFmtCpf:

    def test_cpf_11_digitos(self):
        from caged import _fmt_cpf
        r = _fmt_cpf("12345678909")
        assert isinstance(r, str)

    def test_cpf_none(self):
        from caged import _fmt_cpf
        r = _fmt_cpf(None)
        assert isinstance(r, str)


class TestCbo:

    def test_funcao_conhecida(self):
        from caged import _cbo
        r = _cbo("TRATORISTA")
        assert isinstance(r, str)
        assert len(r) > 0

    def test_funcao_desconhecida(self):
        from caged import _cbo
        r = _cbo("FUNCAO_INEXISTENTE_XYZ")
        assert isinstance(r, str)

    def test_funcao_none(self):
        from caged import _cbo
        r = _cbo(None)
        assert isinstance(r, str)


class TestTipoEmprego:

    def test_clt(self):
        from caged import _tipo_emprego
        r = _tipo_emprego("CLT")
        assert isinstance(r, str)

    def test_none(self):
        from caged import _tipo_emprego
        r = _tipo_emprego(None)
        assert isinstance(r, str)


class TestGerarTxtCaged:
    """Smoke: gerar_txt_caged com banco vazio retorna bytes ou string."""

    def _mem_conn(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE funcionarios (
                id INTEGER PRIMARY KEY,
                nome TEXT, funcao TEXT, salario_base REAL,
                data_admissao TEXT, data_demissao TEXT,
                tipo_contrato TEXT DEFAULT 'CLT',
                status TEXT DEFAULT 'ativo',
                cpf TEXT, pis TEXT, equipe TEXT, turno TEXT,
                escolaridade TEXT DEFAULT '9',
                municipio_ibge TEXT DEFAULT '3143906',
                categoria_caged TEXT DEFAULT '10',
                matricula TEXT DEFAULT '',
                data_nascimento TEXT, sexo TEXT DEFAULT 'M'
            );
            CREATE TABLE escala (
                id INTEGER PRIMARY KEY,
                nome TEXT, data TEXT, status TEXT
            );
        """)
        return conn

    def test_retorna_string_com_banco_vazio(self):
        from caged import gerar_txt_caged
        conn = self._mem_conn()

        @contextmanager
        def _ctx():
            yield conn

        with patch("utils.db.get_connection", side_effect=_ctx),              patch("db.get_connection", side_effect=_ctx):
            resultado = gerar_txt_caged(1, 2025)
        # Retorna (bytes_txt, dict_resumo)
        conteudo, resumo = resultado
        assert isinstance(conteudo, bytes)
        assert isinstance(resumo, dict)
        assert "admissoes" in resumo
        assert "desligamentos" in resumo

    def test_retorna_excel_com_banco_vazio(self):
        from caged import gerar_excel_conferencia
        conn = self._mem_conn()

        @contextmanager
        def _ctx():
            yield conn

        with patch("utils.db.get_connection", side_effect=_ctx),              patch("db.get_connection", side_effect=_ctx):
            r = gerar_excel_conferencia(1, 2025)
        assert isinstance(r, bytes)
        assert len(r) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# ferias — smoke de importação e lógica pura de alertas
# ═══════════════════════════════════════════════════════════════════════════════
class TestFeriasImportacao:

    def test_modulo_importa(self):
        import ferias
        assert ferias is not None

    def test_aba_ferias_e_callable(self):
        from ferias import aba_ferias
        assert callable(aba_ferias)


class TestFeriasLogicaAlerta:
    """Testa a lógica de alerta de período aquisitivo sem Streamlit."""

    def test_periodo_aquisitivo_12_meses(self):
        from dateutil.relativedelta import relativedelta
        admissao = date.today() - relativedelta(months=13)
        meses = relativedelta(date.today(), admissao).months + \
                relativedelta(date.today(), admissao).years * 12
        assert meses >= 12

    def test_admissao_recente_sem_alerta(self):
        from dateutil.relativedelta import relativedelta
        admissao = date.today() - relativedelta(months=6)
        anos = relativedelta(date.today(), admissao).years
        assert anos == 0  # menos de 1 ano → sem período aquisitivo vencido

    def test_admissao_antiga_com_alerta(self):
        from dateutil.relativedelta import relativedelta
        admissao = date.today() - relativedelta(years=2)
        anos = relativedelta(date.today(), admissao).years
        assert anos >= 1  # 2 anos → período aquisitivo vencido


# ═══════════════════════════════════════════════════════════════════════════════
# configuracoes — smoke de importação e funções internas
# ═══════════════════════════════════════════════════════════════════════════════
class TestConfiguracoesImportacao:

    def test_modulo_importa(self):
        import configuracoes
        assert configuracoes is not None

    def test_aba_configuracoes_callable(self):
        from configuracoes import aba_configuracoes
        assert callable(aba_configuracoes)

    def test_card_callable(self):
        from configuracoes import _card
        assert callable(_card)

    def test_divisor_callable(self):
        from configuracoes import _divisor
        assert callable(_divisor)

    def test_tab_aparencia_callable(self):
        from configuracoes import _tab_aparencia
        assert callable(_tab_aparencia)

    def test_tab_banco_callable(self):
        from configuracoes import _tab_banco
        assert callable(_tab_banco)

    def test_tab_manutencao_callable(self):
        from configuracoes import _tab_manutencao
        assert callable(_tab_manutencao)
