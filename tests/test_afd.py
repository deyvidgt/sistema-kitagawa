"""Testes do gerador de AFD (Portaria 671/2021, leiaute versão 003)."""

from datetime import datetime

import pytest

from utils import afd


def test_crc16_kermit_exemplo_oficial():
    # O leiaute cita explicitamente: "123456789" → 0x2189.
    assert afd._crc16_kermit(b"123456789") == "2189"


def test_num_zero_preenchido_a_esquerda():
    assert afd._num(1, 9) == "000000001"
    assert afd._num("123.456.789-09", 12) == "012345678909"
    assert afd._num(None, 4) == "0000"


def test_alfa_alinha_esquerda_e_trunca():
    assert afd._alfa("ABC", 5) == "ABC  "
    assert afd._alfa("ABCDEFG", 4) == "ABCD"
    assert afd._alfa(None, 3) == "   "


def test_dh_e_data_tamanhos_fixos():
    dt = datetime(2021, 4, 27, 16, 44)
    assert afd._dh(dt) == "2021-04-27T16:44:00-0300"
    assert len(afd._dh(dt)) == 24
    assert afd._data(dt.date()) == "2021-04-27"


def _empresa():
    return {
        "tipo_id": "1",
        "cnpj_cpf": "12345678000199",
        "cno_caepf": "",
        "razao": "FAZENDA KITAGAWA LTDA",
        "tipo_id_dev": "1",
        "cnpj_dev": "12345678000199",
    }


def test_larguras_dos_registros():
    emp = _empresa()
    g = datetime(2026, 7, 2, 10, 0)
    assert len(afd._registro_1(emp, g.date(), g.date(), g)) == 302
    assert len(afd._registro_2(1, emp, g, "11111111111", "SEDE")) == 331
    assert len(afd._registro_5(2, g, "22233344405", "JOAO", "11111111111")) == 118
    assert len(afd._registro_3(3, g, "22233344405")) == 50
    assert len(afd._registro_9(1, 10, 0, 2, 0, 0)) == 64
    assert len(afd._assinatura()) == 100


def test_montar_afd_estrutura_e_contagens():
    marcs = [
        afd.Marcacao(datetime(2026, 7, 1, 8, 0), "22233344405", "JOAO"),
        afd.Marcacao(datetime(2026, 7, 1, 17, 0), "22233344405", "JOAO"),
        afd.Marcacao(datetime(2026, 7, 1, 8, 5), "55566677788", "MARIA"),
    ]
    texto, meta = afd.montar_afd(marcs, _empresa(), "11111111111", "SEDE",
                                 gerado_em=datetime(2026, 7, 2, 10, 0))

    linhas = texto.split("\r\n")
    assert texto.endswith("\r\n")
    linhas = [l for l in linhas if l]  # remove terminador final vazio

    # cabeçalho(1) + empregador(1) + empregados(2) + marcações(3) + trailer(1) + assinatura(1)
    assert len(linhas) == 9
    assert linhas[0][:10] == "0000000001"        # header: 000000000 + tipo "1"
    assert linhas[1][9] == "2"                    # tipo 2 (empregador)
    assert linhas[2][9] == "5" and linhas[3][9] == "5"
    assert all(l[9] == "3" for l in linhas[4:7])  # três marcações tipo 3
    assert linhas[7].startswith("999999999")      # trailer
    assert linhas[7][9:18] == "000000001"         # 1 registro tipo 2
    assert linhas[7][18:27] == "000000003"        # 3 registros tipo 3
    assert linhas[7][36:45] == "000000002"        # 2 registros tipo 5
    assert linhas[8].startswith("ASSINATURA_DIGITAL_EM_ARQUIVO_P7S")

    assert meta["marcacoes"] == 3
    assert meta["empregados"] == 2


def test_nsr_sequencial_e_ordenado():
    marcs = [afd.Marcacao(datetime(2026, 7, 1, 8, 0), "22233344405", "JOAO")]
    texto, _ = afd.montar_afd(marcs, _empresa(), "11111111111", "SEDE",
                              gerado_em=datetime(2026, 7, 2, 10, 0))
    linhas = [l for l in texto.split("\r\n") if l]
    # NSR nos registros 2/5/3: 000000001, 000000002, 000000003
    assert linhas[1][:9] == "000000001"
    assert linhas[2][:9] == "000000002"
    assert linhas[3][:9] == "000000003"


def test_parse_marca_formatos():
    assert afd._parse_marca("2026-07-01", "08:00") == datetime(2026, 7, 1, 8, 0)
    assert afd._parse_marca("2026-07-01", "0800") == datetime(2026, 7, 1, 8, 0)
    assert afd._parse_marca("2026-07-01", None) is None
    assert afd._parse_marca("2026-07-01", "") is None


def test_nome_arquivo_rep_a():
    assert afd.nome_arquivo_afd(_empresa()) == "AFD12345678000199REP_A.txt"


def test_afd_vazio_nao_quebra():
    texto, meta = afd.montar_afd([], _empresa(), "11111111111", "SEDE",
                                 gerado_em=datetime(2026, 7, 2, 10, 0))
    linhas = [l for l in texto.split("\r\n") if l]
    # header + empregador + trailer + assinatura
    assert len(linhas) == 4
    assert meta["marcacoes"] == 0
    assert meta["empregados"] == 0
