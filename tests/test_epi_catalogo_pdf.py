# -*- coding: utf-8 -*-
"""PDF do Catálogo de EPIs (utils/epi_pdf.gerar_catalogo_epi_pdf)."""
import pytest

from utils.epi_pdf import gerar_catalogo_epi_pdf

fitz = pytest.importorskip("fitz")  # pymupdf (requirements-dev)


def test_catalogo_pdf_situacoes():
    epis = [
        dict(nome="Capacete", tipo="Capacete de Segurança", ca_numero="36099", ca_validade="2099-01-01",
             estoque=10, estoque_minimo=3, ativo=1),
        dict(nome="Botina", tipo="Bota de Segurança", ca_numero="43377", ca_validade="2020-01-01",
             estoque=5, estoque_minimo=3, ativo=1),
        dict(nome="Uniforme", tipo="Uniforme / Macacão", ca_numero="", ca_validade="",
             estoque=1, estoque_minimo=4, ativo=1),
        dict(nome="Luva", tipo="Luva de Proteção", ca_numero="1", ca_validade="", estoque=0, estoque_minimo=0, ativo=0),
    ]
    txt = " ".join(p.get_text() for p in fitz.open(stream=gerar_catalogo_epi_pdf(epis), filetype="pdf"))
    assert "CATÁLOGO DE EPIs" in txt and "CAPACETE" in txt and "36099" in txt
    for situacao in ("OK", "CA vencido", "Estoque baixo", "Inativo"):
        assert situacao in txt
    assert "Total: 4 EPI(s)" in txt


def test_catalogo_vazio_e_muitas_paginas():
    assert gerar_catalogo_epi_pdf([])[:4] == b"%PDF"
    muitos = [dict(nome=f"EPI {i}", tipo="Outros", estoque=1, estoque_minimo=0, ativo=1) for i in range(80)]
    assert fitz.open(stream=gerar_catalogo_epi_pdf(muitos), filetype="pdf").page_count >= 2
