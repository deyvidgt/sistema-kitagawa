# -*- coding: utf-8 -*-
"""
utils/diagnostico_nuvem.py — ☁️ Testar, de DENTRO do servidor, o que só a nuvem mostra
=====================================================================================
Algumas funções dependem do servidor onde o sistema roda (Streamlit Cloud): o leitor de
folha de ponto (easyocr, pesado), a busca na internet (fotos das peças, bulas), a leitura
de PDF, o backup no Drive e a velocidade do banco. Cada teste roda isolado (um erro não
derruba os outros) e devolve {nome, ok, detalhe, segundos}.
Tela: Saúde do Sistema → ☁️ Testar recursos da nuvem.
"""
from __future__ import annotations

import io
import logging
import os
import time

logger = logging.getLogger(__name__)


def _medir(nome: str, fn) -> dict:
    t0 = time.perf_counter()
    try:
        ok, detalhe = fn()
    except Exception as e:
        ok, detalhe = False, f"{type(e).__name__}: {str(e)[:200]}"
    return {"nome": nome, "ok": bool(ok), "detalhe": detalhe, "segundos": round(time.perf_counter() - t0, 1)}


def _png_com_texto(texto: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (900, 160), "white")
    try:
        fonte = ImageFont.truetype("DejaVuSans.ttf", 64)
    except OSError:
        try:
            fonte = ImageFont.truetype("arial.ttf", 64)
        except OSError:
            fonte = ImageFont.load_default()
    ImageDraw.Draw(img).text((20, 40), texto, fill="black", font=fonte)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def testar_ocr() -> tuple[bool, str]:
    """Lê uma imagem com horários (o 1º uso baixa os modelos do easyocr, ~100 MB)."""
    import tempfile
    try:
        from utils.ocr_ponto_melhorado import OCRProcessor
    except ImportError:
        from ocr_ponto_melhorado import OCRProcessor
    with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
        tmp.write(_png_com_texto("05  07:00  11:00  13:00  17:00"))
        caminho = tmp.name
    try:
        ocr = OCRProcessor()
        with open(caminho, "rb") as f:
            elementos = ocr.extract_text_with_positions(ocr.preprocess_image(f))
    finally:
        os.unlink(caminho)
    lido = " ".join(e["texto"] for e in elementos)
    achou = sum(h in lido.replace(".", ":") for h in ("07:00", "11:00", "13:00", "17:00"))
    return achou >= 2, f"leu: {lido[:80] or '(nada)'} — {achou} de 4 horários"


def testar_busca_web() -> tuple[bool, str]:
    """Uma busca de verdade (DuckDuckGo) — fotos das peças e bulas dos insumos dependem disso."""
    try:
        from ddgs import DDGS
    except ImportError:
        from duckduckgo_search import DDGS
    with DDGS() as d:
        resultados = list(d.text("Roundup Original bula", region="br-pt", max_results=5))
    return bool(resultados), f"{len(resultados)} resultado(s)"


def testar_pdf() -> tuple[bool, str]:
    """PDF → imagem (importação de ponto por PDF e folha de ponto do Portal)."""
    from fpdf import FPDF
    import pypdfium2 as pdfium
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=14)
    pdf.cell(0, 10, "teste")
    doc = pdfium.PdfDocument(bytes(pdf.output()))
    try:
        img = doc[0].render(scale=1).to_pil()
    finally:
        doc.close()
    return img.width > 0, f"página {img.width}×{img.height} px"


def testar_drive() -> tuple[bool, str]:
    """Credencial do Google Drive funcionando e data do backup mais recente lá."""
    try:
        from utils import backup_turso
    except ImportError:
        import backup_turso
    if not backup_turso.drive_disponivel():
        return False, "Drive não configurado ou credencial recusada — o backup diário não sobe"
    backups = backup_turso.listar_backups_drive()
    if not backups:
        return False, "Drive acessível, mas nenhum backup encontrado na pasta"
    return True, f"{len(backups)} backup(s); mais recente: {backups[0]['nome']}"  # já vem do mais novo


def testar_banco() -> tuple[bool, str]:
    """Tempo de 5 consultas simples (cada uma é uma ida pela rede no Turso)."""
    try:
        from utils.db import get_connection
    except ImportError:
        from db import get_connection
    t0 = time.perf_counter()
    for _ in range(5):
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchall()
    media = (time.perf_counter() - t0) / 5 * 1000
    return media < 800, f"{media:.0f} ms por consulta (média de 5)"


def testar_memoria() -> tuple[bool, str]:
    """Memória usada pelo processo (o Streamlit Cloud dá cerca de 1 GB)."""
    try:
        import resource  # Linux (nuvem)
        mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    except ImportError:
        try:
            import psutil
            mb = psutil.Process().memory_info().rss / 1024 / 1024
        except ImportError:
            return True, "não foi possível medir neste sistema"
    return mb < 900, f"{mb:.0f} MB (pico do processo)"


TESTES = [
    ("🗄️ Banco de dados", testar_banco),
    ("🧠 Memória do servidor", testar_memoria),
    ("📄 Leitura de PDF", testar_pdf),
    ("🌐 Busca na internet (fotos e bulas)", testar_busca_web),
    ("☁️ Backup no Google Drive", testar_drive),
    ("🔎 Leitura de folha de ponto (OCR)", testar_ocr),  # por último: é o mais pesado
]


def rodar_todos() -> list[dict]:
    return [_medir(nome, fn) for nome, fn in TESTES]


def secao_recursos_nuvem() -> None:
    """Saúde do Sistema → ☁️ Testar recursos da nuvem."""
    import streamlit as st
    with st.container(border=True):
        st.markdown("**☁️ Testar recursos da nuvem**")
        st.caption("Roda no próprio servidor: banco, memória, PDF, busca na internet, backup no Drive e o "
                   "leitor de folha de ponto. O leitor é pesado — na primeira vez baixa os modelos e pode levar "
                   "alguns minutos.")
        if st.button("▶️ Testar agora", key="diag_nuvem_btn"):
            with st.spinner("Testando… (o leitor de folha de ponto é o mais demorado)"):
                st.session_state["_diag_nuvem"] = rodar_todos()
        res = st.session_state.get("_diag_nuvem")
        if res:
            for r in res:
                st.markdown(f"{'✅' if r['ok'] else '❌'} **{r['nome']}** — {r['detalhe']} · {r['segundos']} s")
