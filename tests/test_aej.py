"""Testes do gerador de AEJ (Portaria 671/2021, leiaute versão 001)."""

from datetime import datetime

from utils import aej


def test_hora_normaliza():
    assert aej._hora("08:00") == "0800"
    assert aej._hora("8:00") == "0800"
    assert aej._hora("") == ""
    assert aej._hora(None) == ""


def test_linha_pipe():
    assert aej._linha("01", "1", "", "x") == "01|1||x"
    assert aej._linha("99", 1, 2, 3) == "99|1|2|3"


def test_dh_formato():
    assert aej._dh(datetime(2021, 4, 27, 16, 44)) == "2021-04-27T16:44:00-0300"


def _empresa():
    return {"tipo_id": "1", "cnpj_cpf": "12.345.678/0001-99", "caepf": "",
            "cno": "", "razao": "FAZENDA KITAGAWA LTDA"}


def _contratual():
    return {"dur_minutos": 480, "entrada1": "08:00", "saida1": "12:00",
            "entrada2": "13:00", "saida2": "17:00"}


def _ptrp():
    return {"nome": "Sistema Kitagawa", "versao": "2026.27", "tipo_id_dev": "1",
            "idt_dev": "12345678000199", "razao_dev": "FAZENDA KITAGAWA LTDA",
            "email": "rh@kitagawa.com"}


def _marcs_um_dia():
    cpf, nome = "22233344405", "JOAO"
    d = "2026-07-01"
    return [
        aej.MarcacaoJornada(cpf, nome, datetime(2026, 7, 1, 8, 0), "E"),
        aej.MarcacaoJornada(cpf, nome, datetime(2026, 7, 1, 12, 0), "S"),
        aej.MarcacaoJornada(cpf, nome, datetime(2026, 7, 1, 13, 0), "E"),
        aej.MarcacaoJornada(cpf, nome, datetime(2026, 7, 1, 17, 0), "S"),
    ]


def test_estrutura_geral():
    texto, meta = aej.montar_aej(_marcs_um_dia(), _empresa(), _contratual(),
                                 _ptrp(), gerado_em=datetime(2026, 7, 2, 10, 0))
    assert texto.endswith("\r\n")
    linhas = [l for l in texto.split("\r\n") if l]

    # 01 + 02 + 03(1) + 04 + 05(4) + 08 + 99 + assinatura = 11
    assert len(linhas) == 11
    assert linhas[0].startswith("01|1|12345678000199|")   # header, CNPJ só dígitos
    assert linhas[0].endswith("|001")                     # versão do leiaute
    assert linhas[1] == "02|1|2|99999999999999999"        # REP-A
    assert linhas[2].startswith("03|1|22233344405|JOAO")  # vínculo
    assert linhas[3].startswith("04|PADRAO|480|0800|1200|1300|1700")
    assert sum(1 for l in linhas if l.startswith("05|")) == 4
    assert linhas[-2].startswith("99|")                   # trailer (penúltima)
    assert linhas[-1].startswith("ASSINATURA_DIGITAL_EM_ARQUIVO_P7S")
    assert len(linhas[-1]) == 100

    assert meta["marcacoes"] == 4
    assert meta["vinculos"] == 1


def test_marcacoes_e_s_com_sequencia():
    texto, _ = aej.montar_aej(_marcs_um_dia(), _empresa(), _contratual(),
                              _ptrp(), gerado_em=datetime(2026, 7, 2, 10, 0))
    linhas = [l for l in texto.split("\r\n") if l]
    m = [l.split("|") for l in linhas if l.startswith("05|")]
    assert len(m) == 4
    # campos: tipoReg|vinculo|dh|idRep|tpMarc|seq|fonte|cod|motivo
    assert [r[4] for r in m] == ["E", "S", "E", "S"]        # tpMarc
    assert [r[5] for r in m] == ["1", "1", "2", "2"]        # seqEntSaida
    assert m[0][7] == "PADRAO"                              # cod na 1ª entrada
    assert m[1][7] == "" and m[2][7] == "" and m[3][7] == ""
    assert all(r[6] == "O" for r in m)                     # fonteMarc original


def test_trailer_contagens():
    marcs = _marcs_um_dia() + [
        aej.MarcacaoJornada("55566677788", "MARIA", datetime(2026, 7, 1, 8, 5), "E"),
        aej.MarcacaoJornada("55566677788", "MARIA", datetime(2026, 7, 1, 17, 5), "S"),
    ]
    marcs.sort(key=lambda x: (x.cpf, x.dt))
    texto, meta = aej.montar_aej(marcs, _empresa(), _contratual(), _ptrp(),
                                 gerado_em=datetime(2026, 7, 2, 10, 0))
    trailer = [l for l in texto.split("\r\n") if l.startswith("99|")][0].split("|")
    # 99|qt01|qt02|qt03|qt04|qt05|qt06|qt07|qt08
    assert trailer[3] == "2"    # 2 vínculos
    assert trailer[5] == "6"    # 6 marcações
    assert meta["vinculos"] == 2 and meta["marcacoes"] == 6


def test_dia_sem_almoco_um_par():
    marcs = [
        aej.MarcacaoJornada("22233344405", "JOAO", datetime(2026, 7, 2, 7, 0), "E"),
        aej.MarcacaoJornada("22233344405", "JOAO", datetime(2026, 7, 2, 15, 0), "S"),
    ]
    texto, _ = aej.montar_aej(marcs, _empresa(), _contratual(), _ptrp(),
                              gerado_em=datetime(2026, 7, 3, 10, 0))
    m = [l.split("|") for l in texto.split("\r\n") if l.startswith("05|")]
    assert [r[4] for r in m] == ["E", "S"]
    assert [r[5] for r in m] == ["1", "1"]


def test_nome_arquivo():
    assert aej.nome_arquivo_aej(_empresa()) == "AEJ12345678000199.txt"


def test_vazio_nao_quebra():
    texto, meta = aej.montar_aej([], _empresa(), _contratual(), _ptrp(),
                                 gerado_em=datetime(2026, 7, 2, 10, 0))
    linhas = [l for l in texto.split("\r\n") if l]
    # 01 + 02 + 04 + 08 + 99 + assinatura (sem vínculos nem marcações) = 6
    assert len(linhas) == 6
    assert meta["marcacoes"] == 0 and meta["vinculos"] == 0
