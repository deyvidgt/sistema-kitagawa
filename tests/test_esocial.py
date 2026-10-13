# -*- coding: utf-8 -*-
"""Testes para utils/esocial.py — geração de XMLs e-Social."""
import sys
import re
import pytest
from unittest.mock import MagicMock


# ── mock streamlit ─────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ── fixtures de funcionário ────────────────────────────────────────────────────
@pytest.fixture
def func_ativo():
    return {
        "nome": "João Silva",
        "cpf": "123.456.789-00",
        "cargo": "Auxiliar",
        "salario_base": 3000.00,
        "data_admissao": "2023-01-15",
        "cbo": "252515",
        "sexo": "M",
        "estado_civil": "1",
        "grau_instrucao": "07",
        "matricula": "0001",
    }


@pytest.fixture
def func_demitido():
    return {
        "nome": "Maria Costa",
        "cpf": "987.654.321-00",
        "matricula": "0002",
        "data_demissao": "2024-06-30",
    }


# ══════════════════════════════════════════════════════════════════════════════
# _cpf_limpo
# ══════════════════════════════════════════════════════════════════════════════

class TestCpfLimpo:
    def _fn(self, cpf):
        from esocial import _cpf_limpo
        return _cpf_limpo(cpf)

    def test_remove_pontos_e_traco(self):
        assert self._fn("123.456.789-09") == "12345678909"

    def test_apenas_digitos_passa_direto(self):
        assert self._fn("12345678909") == "12345678909"

    def test_none_retorna_vazio(self):
        assert self._fn(None) == ""

    def test_string_vazia(self):
        assert self._fn("") == ""

    def test_cnpj_com_mascara(self):
        resultado = self._fn("12.345.678/0001-99")
        assert resultado == "12345678000199"


# ══════════════════════════════════════════════════════════════════════════════
# _data_iso
# ══════════════════════════════════════════════════════════════════════════════

class TestDataIso:
    def _fn(self, dt):
        from esocial import _data_iso
        return _data_iso(dt)

    def test_string_iso_mantida(self):
        assert self._fn("2024-03-15") == "2024-03-15"

    def test_trunka_em_10_chars(self):
        assert self._fn("2024-03-15T10:30:00") == "2024-03-15"

    def test_none_retorna_string(self):
        # _data_iso(None) → str(None)[:10] = "None" — não lança exceção
        resultado = self._fn(None)
        assert isinstance(resultado, str)
        assert len(resultado) <= 10


# ══════════════════════════════════════════════════════════════════════════════
# gerar_s2200 — S-2200 Admissão
# ══════════════════════════════════════════════════════════════════════════════

class TestGerarS2200:
    def _gerar(self, func, cnpj="12.345.678/0001-99", razao="Empresa Teste"):
        from esocial import gerar_s2200
        return gerar_s2200(func, cnpj, razao)

    def test_retorna_string(self, func_ativo):
        resultado = self._gerar(func_ativo)
        assert isinstance(resultado, str)

    def test_xml_valido(self, func_ativo):
        import xml.etree.ElementTree as ET
        resultado = self._gerar(func_ativo)
        # Remove declaração XML antes de parsear
        xml_body = re.sub(r"<\?xml[^?]*\?>", "", resultado).strip()
        # Não deve lançar exceção
        ET.fromstring(xml_body)

    def test_contem_nome_funcionario(self, func_ativo):
        resultado = self._gerar(func_ativo)
        assert "João Silva" in resultado

    def test_contem_cpf_limpo(self, func_ativo):
        resultado = self._gerar(func_ativo)
        assert "12345678900" in resultado

    def test_contem_data_admissao(self, func_ativo):
        resultado = self._gerar(func_ativo)
        assert "2023-01-15" in resultado

    def test_contem_salario(self, func_ativo):
        resultado = self._gerar(func_ativo)
        assert "3000.00" in resultado

    def test_namespace_esocial(self, func_ativo):
        resultado = self._gerar(func_ativo)
        assert "esocial.gov.br" in resultado

    def test_tag_evt_admissao(self, func_ativo):
        resultado = self._gerar(func_ativo)
        assert "evtAdmissao" in resultado

    def test_cnpj_sem_mascara_no_xml(self, func_ativo):
        resultado = self._gerar(func_ativo)
        # CNPJ limpo (só dígitos) deve estar presente
        assert "12345678000199" in resultado

    def test_salario_zero_valido(self):
        from esocial import gerar_s2200
        func = {"nome": "Teste", "cpf": "00000000000", "salario_base": 0}
        resultado = gerar_s2200(func, "00.000.000/0001-00", "Razao")
        assert "0.00" in resultado


# ══════════════════════════════════════════════════════════════════════════════
# gerar_s2299 — S-2299 Desligamento
# ══════════════════════════════════════════════════════════════════════════════

class TestGerarS2299:
    def _gerar(self, func, cnpj="12.345.678/0001-99", motivo="04"):
        from esocial import gerar_s2299
        return gerar_s2299(func, cnpj, motivo)

    def test_retorna_string(self, func_demitido):
        resultado = self._gerar(func_demitido)
        assert isinstance(resultado, str)

    def test_xml_valido(self, func_demitido):
        import xml.etree.ElementTree as ET
        resultado = self._gerar(func_demitido)
        xml_body = re.sub(r"<\?xml[^?]*\?>", "", resultado).strip()
        ET.fromstring(xml_body)

    def test_contem_tag_desligamento(self, func_demitido):
        resultado = self._gerar(func_demitido)
        assert "evtDesligamento" in resultado

    def test_contem_motivo(self, func_demitido):
        resultado = self._gerar(func_demitido)
        assert "<mtvDeslig>04</mtvDeslig>" in resultado

    def test_contem_data_demissao(self, func_demitido):
        resultado = self._gerar(func_demitido)
        assert "2024-06-30" in resultado

    def test_cpf_limpo_no_xml(self, func_demitido):
        resultado = self._gerar(func_demitido)
        assert "98765432100" in resultado

    def test_motivo_padrao_01(self):
        from esocial import gerar_s2299
        func = {"cpf": "11111111111", "data_demissao": "2024-01-01"}
        resultado = gerar_s2299(func, "00.000.000/0001-00")
        assert "<mtvDeslig>01</mtvDeslig>" in resultado

    def test_namespace_desligamento(self, func_demitido):
        resultado = self._gerar(func_demitido)
        assert "evtDesligamento" in resultado


# ══════════════════════════════════════════════════════════════════════════════
# gerar_s2210 — CAT
# ══════════════════════════════════════════════════════════════════════════════

class TestGerarS2210:
    def test_retorna_string_xml(self):
        from esocial import gerar_s2210
        cat = {
            "cpf": "111.222.333-44",
            "matricula": "001",
            "data_acidente": "2024-05-10",
            "tipo_cod": "1",
            "hora_acidente": "09:30",
            "descricao": "Corte no dedo",
            "cid": "S61",
            "houve_afastamento": False,
            "dias_afastamento": 0,
            "obito": False,
            "diagnostico": "Corte leve",
            "medico_nome": "Dr. Teste",
            "crm_medico": "12345",
        }
        resultado = gerar_s2210(cat, "12.345.678/0001-99")
        assert isinstance(resultado, str)
        assert "evtCAT" in resultado

    def test_contem_data_acidente(self):
        from esocial import gerar_s2210
        cat = {"data_acidente": "2024-03-20", "cpf": "00000000000"}
        resultado = gerar_s2210(cat, "00.000.000/0001-00")
        assert "2024-03-20" in resultado


class TestGerarS2220:
    MED = {"nome": "Dr. Ana", "crm": "CRM 12.345", "uf": "mg"}
    RESP = {"nome": "Dr. Beto", "crm": "54321", "uf": "MG"}

    def _xml(self, **exame):
        from esocial import gerar_s2220
        base = {"cpf": "", "matricula": "7", "tipo_exame": "periodico",
                "data_realizado": "2026-09-01", "resultado": "Apto"}
        return gerar_s2220({**base, **exame}, "12.345.678/0001-99", self.MED, self.RESP)

    def test_estrutura(self):
        x = self._xml()
        assert "evtMonit" in x and "<dtAso>2026-09-01</dtAso>" in x
        assert "<tpExameOcup>1</tpExameOcup>" in x and "<resAso>1</resAso>" in x
        assert "<nrCRM>12345</nrCRM>" in x and "<ufCRM>MG</ufCRM>" in x
        assert "<nmResp>Dr. Beto</nmResp>" in x

    def test_tipos_e_inapto(self):
        assert "<tpExameOcup>9</tpExameOcup>" in self._xml(tipo_exame="demissional")
        assert "<tpExameOcup>0</tpExameOcup>" in self._xml(tipo_exame="admissional")
        assert "<resAso>2</resAso>" in self._xml(resultado="Inapto")
        assert "<resAso>1</resAso>" in self._xml(resultado="Apto c/ restrições")
