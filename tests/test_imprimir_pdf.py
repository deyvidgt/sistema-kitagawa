# -*- coding: utf-8 -*-
"""Botão 🖨️ Imprimir: abre a impressão do navegador com o PDF, sem baixar e sem rerun."""
import base64
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PDF = b"%PDF-1.4 teste <assinatura>"


def test_html_leva_o_pdf_e_chama_a_impressao():
    from utils.download_utils import _html_imprimir
    html = _html_imprimir(PDF, "🖨️ Imprimir <termo>")
    assert base64.b64encode(PDF).decode() in html
    assert "contentWindow.print()" in html and "application/pdf" in html
    assert "window.parent" in html  # iframe de impressão fica no app, não no iframe do botão
    assert "🖨️ Imprimir &lt;termo&gt;" in html  # rótulo escapado


def test_sem_pdf_nao_desenha_nada(monkeypatch):
    import utils.download_utils as du
    chamadas = []
    monkeypatch.setattr(du.st, "iframe", lambda *a, **k: chamadas.append(k), raising=False)
    du.botao_imprimir_pdf(b"")
    du.botao_imprimir_pdf(None)
    assert chamadas == []
    du.botao_imprimir_pdf(PDF)
    assert chamadas == [{"height": 44}]


def test_tela_mostra_botao_dentro_de_outro_botao(monkeypatch):
    """Dentro de `if st.button(...)` (Reemitir PDF, Gerar PDF da CAT...) o imprimir funciona porque
    é HTML puro: aparece no mesmo run em que o download aparece."""
    from tests.test_modulos_estoque import _streamlit_real
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    import utils.download_utils as du
    monkeypatch.setattr(du, "st", st_real)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(
        "import streamlit as st\nfrom utils.download_utils import botao_imprimir_pdf\n"
        "if st.button('Gerar', key='g'):\n"
        f"    st.download_button('Baixar', data={PDF!r}, file_name='a.pdf')\n"
        f"    botao_imprimir_pdf({PDF!r})\n", default_timeout=30)
    at.run()
    at.button(key="g").click().run()
    assert not at.exception, [e.value for e in at.exception]
    iframes = [e for e in at.get("iframe")]
    assert len(iframes) == 1 and base64.b64encode(PDF).decode() in iframes[0].proto.srcdoc


def test_documentos_de_assinatura_tem_imprimir():
    """Cada tela que baixa um documento para assinar também oferece o imprimir."""
    arquivos = ["utils/advertencia.py", "utils/afastamentos.py", "utils/agenda_exames.py", "utils/cat.py",
                "utils/contrato_pdf.py", "utils/dds.py", "utils/epi.py", "utils/ferramentas.py",
                "utils/avaliacao_desempenho.py", "utils/funcionarios_cadastro.py", "utils/funcionarios_listagem.py",
                "utils/nr31.py", "utils/ocorrencias_ui.py", "utils/onboarding.py", "utils/ordem_servico.py",
                "utils/pdi.py", "utils/ppp.py", "utils/transporte_nr31.py", "utils/vales.py", "utils/wbgt.py",
                "utils/relatorios_espelho.py", "abas/relatorios.py", "abas/tab_decimo_13.py", "abas/tab_holerite.py",
                "abas/ferias.py", "abas/rescisao.py", "abas/tab_rescisao.py"]
    sem = [a for a in arquivos
           if not re.search(r"^\s+botao_imprimir_pdf\(", (RAIZ / a).read_text(encoding="utf-8"), re.M)]
    assert sem == []
