# -*- coding: utf-8 -*-
"""utils/pdf_documentos.py — os documentos impressos novos geram PDF válido."""
import zlib
import re

import pytest

import pdf_documentos as pdoc


@pytest.fixture(autouse=True)
def _empresa(monkeypatch):
    monkeypatch.setattr(pdoc, "_dados_empresa",
                        lambda: {"nome": "Fazenda Teste Ltda", "cnpj": "11.222.333/0001-81", "endereco": "Rod. X"})


def _texto(pdf: bytes) -> str:
    """Texto aproximado das páginas (fluxos zlib) — basta para achar nomes e títulos."""
    partes = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf, re.S):
        try:
            partes.append(zlib.decompress(m.group(1)).decode("latin-1"))
        except Exception:
            pass
    return "".join(partes)


def _ok(pdf: bytes, *trechos: str) -> None:
    assert pdf[:4] == b"%PDF"
    txt = _texto(pdf)
    for t in trechos:
        assert t in txt, f"'{t}' não está no PDF"


def test_dds_lista_participantes_e_condutor():
    pdf = pdoc.gerar_pdf_dds({"data": "2026-10-19", "turno": "Manhã", "frente": "A", "condutor": "JOAO SILVA",
                              "tema": "Uso de perneira"}, ["ANA PAULA", "BRUNO"])
    _ok(pdf, "ANA PAULA", "BRUNO", "JOAO SILVA", "19/10/2026", "Fazenda Teste Ltda")


def test_nr31_muitos_itens_quebra_pagina():
    itens = [{"categoria": f"Cat {i // 10}", "descricao": f"Item {i}", "conforme": "Conforme", "observacao": ""}
             for i in range(60)]
    pdf = pdoc.gerar_pdf_inspecao_nr31({"data": "2026-10-19", "turno": "Tarde", "frente": "B",
                                        "responsavel": "ZE"}, itens)
    _ok(pdf, "Item 0", "Item 59", "ZE")
    assert int(re.search(rb"/Count (\d+)", pdf).group(1)) >= 2  # 60 itens não cabem numa página


def test_termo_ferramenta():
    _ok(pdoc.gerar_pdf_termo_ferramenta({"ferramenta_numero": "FC-001", "tipo": "Facão de Corte", "marca": "X",
                                         "funcionario": "ANA", "data_entrega": "2026-10-19",
                                         "condicao_saida": "Boa"}), "FC-001", "ANA", "462")


def test_encaminhamento_aso():
    _ok(pdoc.gerar_pdf_encaminhamento_aso({"funcionario": "ANA", "tipo": "Periódico", "data_prevista": "2026-11-03",
                                           "medico": "Clínica Y"}, {"cpf": "123.456.789-09", "funcao": "Tratorista"}),
        "ANA", "03/11/2026", "Tratorista")


def test_viagem():
    _ok(pdoc.gerar_pdf_viagem({"data": "2026-10-19", "origem": "Cidade", "destino": "Fazenda", "motorista": "PEDRO"},
                              {"placa": "ABC1D23", "tipo": "Ônibus rural", "capacidade": 40}, ["ANA", "BRUNO"]),
        "ABC1D23", "PEDRO", "BRUNO")


def test_wbgt_paisagem():
    leit = [{"data": "2026-10-19", "hora": "10:00", "local": "Frente A", "wbgt": 29.4, "limite_nr15": 25.0,
             "status": "CRITICO", "regime_recomendado": "Suspender"}] * 50
    _ok(pdoc.gerar_pdf_wbgt(leit, "últimos 30 dias"), "Frente A", "CRITICO")


def test_onboarding_pdi_avaliacao():
    _ok(pdoc.gerar_pdf_onboarding("ANA", [{"categoria": "Docs", "tarefa": "Entregar CTPS", "concluido": 1}]),
        "Entregar CTPS")
    _ok(pdoc.gerar_pdf_pdi({"funcionario": "ANA", "objetivo_geral": "Liderar equipe", "gestor": "JOAO"},
                           [{"descricao": "Curso de liderança", "status": "pendente"}]), "Liderar equipe", "JOAO")
    _ok(pdoc.gerar_pdf_avaliacao({"nome": "Ciclo 2026", "periodo": "2026"},
                                 {"avaliado": "ANA", "avaliador": "JOAO", "nota_geral": 4.5},
                                 [("Pontualidade", 5)]), "Pontualidade", "ANA")


def test_texto_fora_do_latin1_nao_quebra():
    _ok(pdoc.gerar_pdf_dds({"data": "2026-10-19", "turno": "Manhã", "condutor": "Zé 😀",
                            "tema": "Calor → hidratação ✓ “aspas”"}, ["NOME — COM TRAÇO"]), "COM TRA")
