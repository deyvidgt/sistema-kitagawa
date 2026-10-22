# -*- coding: utf-8 -*-
"""Modelo de importação de ponto no formato folha de papel (abas/registro_importacao.py)."""
import io
from datetime import time

import openpyxl
import pandas as pd

from abas.registro_importacao import _gerar_planilha_modelo, _hora_txt, _ler_folhas_ponto


def _folha(nome="CLAUDINEI", mes="ABRIL", ano=26):
    wb = openpyxl.load_workbook(io.BytesIO(_gerar_planilha_modelo()))
    ws = wb["Folha 1"]
    ws["C2"], ws["G2"], ws["G3"] = nome, mes, ano
    return wb, ws


def _ler(wb):
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return _ler_folhas_ponto(buf)


def test_modelo_tem_folha_e_instrucoes():
    wb = openpyxl.load_workbook(io.BytesIO(_gerar_planilha_modelo()))
    assert wb.sheetnames == ["Folha 1", "Como preencher"]
    ws = wb["Folha 1"]
    assert ws["A5"].value == "DIA" and ws["A6"].value == 1 and ws["A36"].value == 31


def test_modelo_vazio_nao_gera_registros():
    df = _ler(_folha()[0])
    assert df is not None and df.empty


def test_le_turno_noturno_folga_e_servico():
    wb, ws = _folha()
    ws["B6"], ws["C6"], ws["D6"], ws["E6"], ws["F6"] = time(18, 0), "20:00", "21.10", time(2, 13), "TRATORISTA"
    for c in "BCDE":
        ws[f"{c}10"] = "FOLGA"  # dia 5
    ws["B7"], ws["E7"] = "7:00", "17h00"  # dia 2, sem intervalo
    df = _ler(wb)
    assert list(df["data"]) == ["01/04/2026", "02/04/2026"]
    d1, d2 = df.iloc[0], df.iloc[1]
    assert (d1["entrada"], d1["almoco_ida"], d1["almoco_retorno"], d1["saida"]) == ("18:00", "20:00", "21:10", "02:13")
    assert d1["observacao"] == "TRATORISTA" and d1["nome"] == "CLAUDINEI"
    assert (d2["entrada"], d2["saida"], d2["almoco_ida"], d2["almoco_retorno"]) == ("07:00", "17:00", "17:00", "17:00")


def test_mes_numerico_e_dia_inexistente():
    wb, ws = _folha(mes=4, ano=2026)
    ws["B36"], ws["E36"] = "07:00", "17:00"  # 31 de abril
    df = _ler(wb)
    assert len(df) == 1 and "dia 31" in df.iloc[0]["data"]  # vira "Data inválida" na validação


def test_varias_abas_um_funcionario_cada():
    wb, ws = _folha(nome="ANA")
    ws["B6"], ws["E6"] = "07:00", "16:00"
    ws2 = wb.copy_worksheet(ws)
    ws2["C2"] = "BETO"
    assert set(_ler(wb)["nome"]) == {"ANA", "BETO"}


def test_planilha_em_tabela_nao_e_folha():
    buf = io.BytesIO()
    pd.DataFrame({"nome": ["X"], "data": ["01/05/2026"], "entrada": ["07:00"], "saida": ["17:00"]}).to_excel(buf, index=False)
    buf.seek(0)
    assert _ler_folhas_ponto(buf) is None
    assert _ler_folhas_ponto(io.BytesIO(b"nao e xlsx")) is None


def test_hora_txt():
    assert _hora_txt(time(7, 5)) == "07:05"
    assert _hora_txt(0.5) == "12:00"
    assert _hora_txt("7.30") == "07:30"
    assert _hora_txt(None) == ""


def test_modelo_pdf_e_a_folha_de_papel_em_uma_pagina():
    import pypdfium2 as pdfium
    from abas.registro_importacao import _gerar_modelo_pdf

    doc = pdfium.PdfDocument(_gerar_modelo_pdf())
    assert len(doc) == 1
    texto = doc[0].get_textpage().get_text_range()
    for rotulo in ("Nome:", "Mês:", "Ano:", "Propriedade:", "ENTRADA", "INTER", "SAIDA",
                   "SERVIÇO REALIZADO", "ASSINATURA", "Total Horas Extras:", "31"):
        assert rotulo in texto, rotulo
