# -*- coding: utf-8 -*-
"""OS NR-01 no modelo em papel da fazenda (utils/ordem_servico.gerar_pdf_os)."""
import pytest

from utils.ordem_servico import OS_EPIS_PADRAO, gerar_pdf_os

fitz = pytest.importorskip("fitz")  # pymupdf (requirements-dev)


def _texto(pdf: bytes) -> str:
    return " ".join(p.get_text() for p in fitz.open(stream=pdf, filetype="pdf"))


def test_secoes_do_modelo():
    txt = _texto(gerar_pdf_os("ABELCI VIEIRA", "Motorista", "Plantio de cana", "2026-05-15", "Marcelo"))
    for secao in ("CABE AO EMPREGADO", "PROIBIÇÕES", "RISCOS INERENTES", "MEDIDAS PREVENTIVAS", "EPI's",
                  "PUNIÇÕES", "MEDICINA DO TRABALHO", "TERMO DE RECEBIMENTO", "ASSINATURAS"):
        assert secao in txt, secao
    assert "ABELCI VIEIRA" in txt and "15/05/2026" in txt and OS_EPIS_PADRAO[0] in txt


def test_riscos_e_epis_personalizados():
    txt = _texto(gerar_pdf_os("ANA", riscos=["Biológicos: picada de animais"], epis=["Bota de borracha"]))
    assert "picada de animais" in txt and "Bota de borracha" in txt
    assert OS_EPIS_PADRAO[0] not in txt
