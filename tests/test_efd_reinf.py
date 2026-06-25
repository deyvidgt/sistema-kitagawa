# -*- coding: utf-8 -*-
"""Testes para utils/efd_reinf.py — geração de XMLs EFD-Reinf."""
import sys
import pytest
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    monkeypatch.setitem(sys.modules, "streamlit", st)
    du = MagicMock()
    monkeypatch.setitem(sys.modules, "utils.download_utils", du)
    monkeypatch.setitem(sys.modules, "download_utils", du)


def _importar():
    try:
        from utils.efd_reinf import _cpf_limpo, gerar_r1000, gerar_r2010, gerar_r9001
    except ImportError:
        from efd_reinf import _cpf_limpo, gerar_r1000, gerar_r2010, gerar_r9001
    return _cpf_limpo, gerar_r1000, gerar_r2010, gerar_r9001


# ══════════════════════════════════════════════════════════════════════════════
class TestCpfLimpo:
    def test_remove_pontos_e_hifen(self):
        _cpf_limpo, *_ = _importar()
        assert _cpf_limpo("123.456.789-09") == "12345678909"

    def test_string_vazia(self):
        _cpf_limpo, *_ = _importar()
        assert _cpf_limpo("") == ""

    def test_none_retorna_vazio(self):
        _cpf_limpo, *_ = _importar()
        assert _cpf_limpo(None) == ""

    def test_cnpj_com_mascara(self):
        _cpf_limpo, *_ = _importar()
        assert _cpf_limpo("12.345.678/0001-99") == "12345678000199"


class TestGerarR1000:
    def _xml(self, **kw):
        _, gerar_r1000, *_ = _importar()
        defaults = dict(
            cnpj="12.345.678/0001-99",
            razao_social="EMPRESA TESTE LTDA",
            competencia="2025-01",
        )
        defaults.update(kw)
        return gerar_r1000(**defaults)

    def test_retorna_string(self):
        assert isinstance(self._xml(), str)

    def test_contem_tag_reinf(self):
        assert "<Reinf" in self._xml()

    def test_contem_evt_info_contri(self):
        assert "evtInfoContri" in self._xml()

    def test_razao_social_presente(self):
        xml = self._xml(razao_social="KITAGAWA AGRO")
        assert "KITAGAWA AGRO" in xml

    def test_cnpj_limpo_no_id(self):
        xml = self._xml(cnpj="12.345.678/0001-99")
        assert "12345678000199" in xml or "12345678" in xml

    def test_competencia_presente(self):
        xml = self._xml(competencia="2025-06")
        assert "2025-06" in xml

    def test_xml_valido_parseavel(self):
        from xml.etree.ElementTree import fromstring
        xml = self._xml()
        # Remove declaração XML se presente
        body = xml[xml.index("<Reinf"):] if "<Reinf" in xml else xml
        fromstring(body)  # não deve lançar


class TestGerarR2010:
    def _xml(self, **kw):
        _, _, gerar_r2010, _ = _importar()
        defaults = dict(
            cnpj_contratante="12.345.678/0001-99",
            cnpj_prestador="98.765.432/0001-11",
            razao_prestador="PRESTADORA SERVICOS LTDA",
            competencia="2025-01",
            cnae_servico="7112000",
            valor_bruto=10000.00,
            valor_bc_cp=10000.00,
            valor_contrib=1100.00,
        )
        defaults.update(kw)
        return gerar_r2010(**defaults)

    def test_retorna_string(self):
        assert isinstance(self._xml(), str)

    def test_contem_evt_serv_tom(self):
        assert "evtServTom" in self._xml()

    def test_valor_bruto_presente(self):
        xml = self._xml(valor_bruto=5000.00)
        assert "5000.00" in xml

    def test_cnae_presente(self):
        xml = self._xml(cnae_servico="4120400")
        assert "4120400" in xml

    def test_valor_contrib_presente(self):
        xml = self._xml(valor_contrib=1100.00)
        assert "1100.00" in xml

    def test_xml_valido_parseavel(self):
        from xml.etree.ElementTree import fromstring
        xml = self._xml()
        body = xml[xml.index("<Reinf"):] if "<Reinf" in xml else xml
        fromstring(body)


class TestGerarR9001:
    def _xml(self, **kw):
        *_, gerar_r9001 = _importar()
        defaults = dict(
            cnpj="12.345.678/0001-99",
            competencia="2025-01",
            total_contrib=1100.00,
        )
        defaults.update(kw)
        return gerar_r9001(**defaults)

    def test_retorna_string(self):
        assert isinstance(self._xml(), str)

    def test_contem_evt_fechamento(self):
        assert "evtFechamento" in self._xml()

    def test_competencia_presente(self):
        xml = self._xml(competencia="2025-03")
        assert "2025-03" in xml

    def test_xml_valido_parseavel(self):
        from xml.etree.ElementTree import fromstring
        xml = self._xml()
        body = xml[xml.index("<Reinf"):] if "<Reinf" in xml else xml
        fromstring(body)
