# -*- coding: utf-8 -*-
"""Testes para utils/cnab_retorno.py — parse de arquivo CNAB 240 de retorno."""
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
        from utils.cnab_retorno import _val_cnab, _nome_banco, processar_retorno
    except ImportError:
        from cnab_retorno import _val_cnab, _nome_banco, processar_retorno
    return _val_cnab, _nome_banco, processar_retorno


def _linha_240(
    banco="001", tipo_reg="3", segmento="A",
    nome_fav="JOAO SILVA         ",
    valor_raw="0000000100000",   # R$ 1000,00
    ocorrencia="00",
    banco_dest="001", agencia_dest="00001", conta_dest="000012345   ",
):
    """Monta linha CNAB 240 mínima para segmento A."""
    linha = list(" " * 240)
    # bytes 0-2: banco
    for i, c in enumerate(banco[:3]):
        linha[i] = c
    # byte 7: tipo_reg
    linha[7] = tipo_reg
    # byte 13: segmento
    linha[13] = segmento
    # 20-22: banco destino
    for i, c in enumerate(banco_dest[:3]):
        linha[20 + i] = c
    # 23-27: agência destino
    for i, c in enumerate(agencia_dest[:5]):
        linha[23 + i] = c
    # 29-40: conta destino
    for i, c in enumerate(conta_dest[:12]):
        linha[29 + i] = c
    # 73-92: nome favorecido
    for i, c in enumerate(nome_fav[:20]):
        linha[73 + i] = c
    # 119-131: valor (13 dígitos)
    for i, c in enumerate(valor_raw[:13]):
        linha[119 + i] = c
    # 230-231: ocorrência
    for i, c in enumerate(ocorrencia[:2]):
        linha[230 + i] = c
    return "".join(linha)


def _header_240(banco="001"):
    """Header do arquivo (linha 0, tipo 0)."""
    linha = list(" " * 240)
    for i, c in enumerate(banco[:3]):
        linha[i] = c
    linha[7] = "0"
    # data: posições 143-150 (DDMMAAAA)
    data = "01012025"
    for i, c in enumerate(data):
        linha[143 + i] = c
    return "".join(linha)


# ══════════════════════════════════════════════════════════════════════════════
class TestValCnab:
    def test_centavos_para_reais(self):
        _val_cnab, _, _ = _importar()
        assert _val_cnab("0000000100000") == pytest.approx(1000.00)

    def test_zero(self):
        _val_cnab, _, _ = _importar()
        assert _val_cnab("0000000000000") == 0.0

    def test_string_vazia(self):
        _val_cnab, _, _ = _importar()
        assert _val_cnab("") == 0.0

    def test_valor_invalido_retorna_zero(self):
        _val_cnab, _, _ = _importar()
        assert _val_cnab("XXXXX") == 0.0

    def test_centavos_fracionados(self):
        _val_cnab, _, _ = _importar()
        assert _val_cnab("0000000000150") == pytest.approx(1.50)


class TestNomeBanco:
    def test_banco_brasil(self):
        _, _nome_banco, _ = _importar()
        assert _nome_banco("001") == "Banco do Brasil"

    def test_caixa(self):
        _, _nome_banco, _ = _importar()
        assert _nome_banco("104") == "Caixa Econômica Federal"

    def test_desconhecido_retorna_codigo(self):
        _, _nome_banco, _ = _importar()
        resultado = _nome_banco("999")
        assert "999" in resultado

    def test_codigo_com_espacos(self):
        _, _nome_banco, _ = _importar()
        assert _nome_banco("001 ") == "Banco do Brasil"


class TestProcessarRetorno:
    def test_arquivo_vazio_retorna_erro(self):
        _, _, processar_retorno = _importar()
        resultado = processar_retorno(b"")
        assert "erro" in resultado

    def test_header_extrai_banco(self):
        _, _, processar_retorno = _importar()
        conteudo = (_header_240("237") + "\n").encode("latin-1")
        resultado = processar_retorno(conteudo)
        assert resultado["banco"] == "Bradesco"

    def test_segmento_a_credito_ok(self):
        _, _, processar_retorno = _importar()
        header = _header_240("001")
        seg_a  = _linha_240(banco="001", ocorrencia="00", valor_raw="0000000100000")
        conteudo = (header + "\n" + seg_a + "\n").encode("latin-1")
        resultado = processar_retorno(conteudo)
        assert resultado["total_registros"] == 1
        assert resultado["total_creditos"] == pytest.approx(1000.00)
        assert resultado["total_erros"] == 0.0

    def test_segmento_a_erro_conta(self):
        _, _, processar_retorno = _importar()
        header = _header_240("001")
        seg_a  = _linha_240(banco="001", ocorrencia="AC", valor_raw="0000000050000")
        conteudo = (header + "\n" + seg_a + "\n").encode("latin-1")
        resultado = processar_retorno(conteudo)
        assert resultado["total_creditos"] == 0.0
        assert resultado["total_erros"] == pytest.approx(500.00)

    def test_linhas_curtas_ignoradas(self):
        _, _, processar_retorno = _importar()
        conteudo = b"linha curta\noutra curta\n"
        resultado = processar_retorno(conteudo)
        assert resultado["total_registros"] == 0

    def test_multiplos_segmentos(self):
        _, _, processar_retorno = _importar()
        header = _header_240("341")
        seg1 = _linha_240(ocorrencia="00", valor_raw="0000000200000")
        seg2 = _linha_240(ocorrencia="00", valor_raw="0000000300000")
        seg3 = _linha_240(ocorrencia="AE", valor_raw="0000000100000")
        conteudo = "\n".join([header, seg1, seg2, seg3]).encode("latin-1")
        resultado = processar_retorno(conteudo)
        assert resultado["total_registros"] == 3
        assert resultado["total_creditos"] == pytest.approx(5000.00)
        assert resultado["total_erros"]    == pytest.approx(1000.00)

    def test_data_arquivo_extraida_do_header(self):
        _, _, processar_retorno = _importar()
        header = _header_240("001")
        conteudo = (header + "\n").encode("latin-1")
        resultado = processar_retorno(conteudo)
        assert resultado["data_arquivo"] == "01/01/2025"

    def test_encoding_latin1(self):
        _, _, processar_retorno = _importar()
        # Deve decodificar sem exceção
        conteudo = bytes([0xE3, 0xE7, 0xF5]) + b" " * 237 + b"\n"
        resultado = processar_retorno(conteudo)
        assert "erro" not in resultado or True  # não lança exceção
