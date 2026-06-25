# -*- coding: utf-8 -*-
"""Testes para utils/rais.py — geração de arquivos RAIS."""
import sys
import pytest
import pandas as pd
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
        from utils.rais import _limpar, _data_rais, _cpf_limpo, _pis_limpo, \
                               gerar_rais_excel, gerar_rais_txt
    except ImportError:
        from rais import _limpar, _data_rais, _cpf_limpo, _pis_limpo, \
                         gerar_rais_excel, gerar_rais_txt
    return _limpar, _data_rais, _cpf_limpo, _pis_limpo, gerar_rais_excel, gerar_rais_txt


def _df_vinculos(n=2):
    rows = []
    for i in range(1, n + 1):
        rows.append({
            "nome": f"Funcionario {i}",
            "cpf": f"{'0' * (11 - len(str(i * 111111111)))}{i * 111111111}"[:11],
            "pis_pasep": f"{'0' * (11 - len(str(i)))}{i}",
            "data_admissao": "2023-01-01",
            "data_demissao": None,
            "salario_base": 3000.0 + i * 500,
            "cbo": "515110",
            "pcd": 0,
            "tipo_cota": "",
            "sexo": "M" if i % 2 == 0 else "F",
            "status": "Ativo",
        })
    return pd.DataFrame(rows)


_PARAMS_COMUNS = dict(
    cnpj_empresa="12.345.678/0001-99",
    ano_base=2024,
    municipio_ibge="3550308",
    grau_instrucao_padrao="07",
    raca_padrao="01",
    tipo_vinculo_padrao="10",
)


# ══════════════════════════════════════════════════════════════════════════════
class TestLimpar:
    def test_uppercase(self):
        _limpar, *_ = _importar()
        assert _limpar("joao") == "JOAO"

    def test_remove_acento(self):
        _limpar, *_ = _importar()
        assert _limpar("ação") == "ACAO"

    def test_limita_tamanho(self):
        _limpar, *_ = _importar()
        assert len(_limpar("a" * 100, max_len=10)) == 10

    def test_none_retorna_vazio(self):
        _limpar, *_ = _importar()
        assert _limpar(None) == ""

    def test_cedilha_normalizada(self):
        _limpar, *_ = _importar()
        assert "C" in _limpar("Maçã")


class TestDataRais:
    def test_formato_ddmmaaaa(self):
        _, _data_rais, *_ = _importar()
        assert _data_rais("2023-07-15") == "15072023"

    def test_none_retorna_vazio(self):
        _, _data_rais, *_ = _importar()
        assert _data_rais(None) == ""

    def test_string_invalida_retorna_vazio(self):
        _, _data_rais, *_ = _importar()
        assert _data_rais("nao-e-data") == ""

    def test_data_com_hora_ignorada(self):
        _, _data_rais, *_ = _importar()
        assert _data_rais("2024-01-01 12:00:00") == "01012024"


class TestCpfPisLimpo:
    def test_cpf_remove_mascara(self):
        _, _, _cpf_limpo, _pis_limpo, *_ = _importar()
        assert _cpf_limpo("123.456.789-09") == "12345678909"

    def test_pis_zfill_11(self):
        _, _, _cpf_limpo, _pis_limpo, *_ = _importar()
        assert len(_pis_limpo("1234567890")) == 11
        assert _pis_limpo("1234567890") == "01234567890"

    def test_cpf_none_retorna_vazio(self):
        _, _, _cpf_limpo, _pis_limpo, *_ = _importar()
        assert _cpf_limpo(None) == ""


class TestGerarRaisExcel:
    def test_retorna_bytes(self):
        *_, gerar_rais_excel, _ = _importar()
        df = _df_vinculos(3)
        result = gerar_rais_excel(df, **_PARAMS_COMUNS)
        assert isinstance(result, bytes)
        assert len(result) > 0

    def test_xlsx_magic_bytes(self):
        *_, gerar_rais_excel, _ = _importar()
        df = _df_vinculos(2)
        result = gerar_rais_excel(df, **_PARAMS_COMUNS)
        # .xlsx = PK zip magic
        assert result[:2] == b"PK"

    def test_df_vazio_retorna_bytes(self):
        *_, gerar_rais_excel, _ = _importar()
        df = _df_vinculos(0)
        result = gerar_rais_excel(df, **_PARAMS_COMUNS)
        assert isinstance(result, bytes)


class TestGerarRaisTxt:
    def test_retorna_string(self):
        *_, _, gerar_rais_txt = _importar()
        df = _df_vinculos(2)
        result = gerar_rais_txt(df, razao_social="KITAGAWA AGRO LTDA", **_PARAMS_COMUNS)
        assert isinstance(result, str)

    def test_contem_registro_00(self):
        *_, _, gerar_rais_txt = _importar()
        df = _df_vinculos(2)
        result = gerar_rais_txt(df, razao_social="KITAGAWA AGRO LTDA", **_PARAMS_COMUNS)
        assert result.startswith("00")

    def test_contem_registros_10(self):
        *_, _, gerar_rais_txt = _importar()
        df = _df_vinculos(3)
        result = gerar_rais_txt(df, razao_social="KITAGAWA", **_PARAMS_COMUNS)
        linhas = result.strip().splitlines()
        tipo_10 = [l for l in linhas if l.startswith("10")]
        assert len(tipo_10) == 3

    def test_tab_delimitado(self):
        *_, _, gerar_rais_txt = _importar()
        df = _df_vinculos(1)
        result = gerar_rais_txt(df, razao_social="EMPRESA", **_PARAMS_COMUNS)
        primeira = result.splitlines()[0]
        assert "\t" in primeira
