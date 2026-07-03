# -*- coding: utf-8 -*-
"""
pdf_base.py — Classe base e utilitários comuns para geradores de PDF
=====================================================================
Sistema Kitagawa v2026.5

Todos os geradores de PDF do sistema herdam de KitagawaPDF, que configura:
  • Fonte, margem, orientação e tamanho padrão
  • Logo automático (busca logo.png na raiz do projeto)
  • Cabeçalho padronizado com título configurável
  • Rodapé com numeração de página e data de emissão
  • Helper _safe() para sanitizar strings Latin-1 (sem em-dash, etc.)

Uso:
    from pdf_base import KitagawaPDF, pdf_safe, get_logo_path

    class MeuPDF(KitagawaPDF):
        titulo = "Meu Documento"

        def header(self):
            super().header()          # logo + título padrão
            self.ln(5)                # espaço extra se necessário

    pdf = MeuPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 8, pdf._safe("Conteúdo com acentos e — travessão"), ln=True)
    return bytes(pdf.output())
"""
from __future__ import annotations

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ── Mapeamento Unicode → Latin-1 / ASCII (compartilhado com todos os PDFs) ──
_UNICODE_MAP: dict[str, str] = {
    "\u2014": " - ",   # — em dash
    "\u2013": " - ",   # – en dash
    "\u2212": "-",     # − menos matemático
    "\u2011": "-",     # ‑ hífen não-quebrável
    "\u2010": "-",     # ‐ hífen
    "\u2019": "'",     # ' aspas direita
    "\u2018": "'",     # ' aspas esquerda
    "\u201C": '"',     # " aspas duplas esquerda
    "\u201D": '"',     # " aspas duplas direita
    "\u2026": "...",   # … reticências
    "\u00D7": "x",     # × multiplicação
    "\u2264": "<=",    # ≤
    "\u2265": ">=",    # ≥
    "\u00B0": "o",     # ° grau
    "\u2122": "(TM)",  # ™
    "\u00AE": "(R)",   # ®
    "\u00A9": "(C)",   # ©
    "\u2022": "*",     # • bullet
    "\u25CF": "*",     # ● círculo
    "\u2192": "->",   # →
    "\u2190": "<-",   # ←
    "\u2713": "OK",   # ✓
    "\u2714": "OK",   # ✔
    "\u2717": "X",    # ✗
    "\u2718": "X",    # ✘
    "\u00B4": "'",    # ´ acento agudo isolado
    "\u0300": "",     # grave combining
    "\u0301": "",     # acute combining
}


def pdf_safe(texto: object) -> str:
    """
    Sanitiza qualquer valor para uso em células fpdf2 (Latin-1).
    Substitui caracteres fora do Latin-1 por aproximações ASCII legíveis.
    """
    if texto is None:
        return ""
    s = str(texto)
    for uni, asc in _UNICODE_MAP.items():
        s = s.replace(uni, asc)
    # Remove qualquer caractere restante acima de U+00FF
    return "".join(c if ord(c) < 256 else "?" for c in s)


# Alias para compatibilidade com código legado que usa _pdf_safe
_pdf_safe = pdf_safe


def get_logo_path() -> Optional[str]:
    """
    Localiza logo.png do Sistema Kitagawa.
    Busca em: raiz do projeto → diretório do módulo → CWD.
    Retorna None se não encontrar.
    """
    candidatos = []
    try:
        from config import Config
        candidatos.append(str(Config.paths.LOGO_PATH))
    except Exception:
        pass

    candidatos += [
        str(Path(__file__).parent / "logo.png"),
        str(Path(__file__).parent.parent / "logo.png"),
        "logo.png",
        os.path.join(os.path.dirname(__file__), "logo.png"),
    ]

    for c in candidatos:
        if c and os.path.exists(c):
            return c
    return None


# Alias legado
_get_logo_path = get_logo_path


def inserir_logo(pdf, x: float = 10.0, y: float = 8.0, w: float = 18.0) -> None:
    """Desenha o logo Kitagawa no canto superior de um PDF FPDF.

    Uso: chamar logo após ``pdf.add_page()`` (ou dentro de ``header()``).
    ``image()`` não move o cursor, então o título centralizado desenhado em
    seguida não é deslocado — o logo fica no canto esquerdo, título ao centro.
    Silencioso e seguro: não faz nada se o logo não existir ou o FPDF falhar.
    """
    caminho = get_logo_path()
    if not caminho:
        return
    try:
        pdf.image(caminho, x, y, w)
    except Exception:
        pass


# ── Classe base ───────────────────────────────────────────────────────────────
try:
    from fpdf import FPDF as _FPDF

    class KitagawaPDF(_FPDF):
        """
        Classe base para todos os PDFs do Sistema Kitagawa.

        Atributos de classe configuráveis:
            titulo     — título exibido no cabeçalho (obrigatório)
            subtitulo  — linha extra no cabeçalho (opcional)
            orientacao — "P" (portrait, padrão) ou "L" (landscape)
            tamanho    — "A4" (padrão) ou "Letter"
            margem     — margem lateral em mm (padrão: 10)
            logo_x/y/w — posição e largura do logo em mm
        """

        titulo:     str = "Sistema Kitagawa"
        subtitulo:  str = ""
        orientacao: str = "P"
        tamanho:    str = "A4"
        margem:     float = 10.0
        logo_x:     float = 10.0
        logo_y:     float = 6.0
        logo_w:     float = 22.0

        def __init__(self, titulo: str = "", subtitulo: str = "", **kwargs):
            super().__init__(
                orientation=self.orientacao,
                unit="mm",
                format=self.tamanho,
                **kwargs,
            )
            if titulo:
                self.titulo = titulo
            if subtitulo:
                self.subtitulo = subtitulo
            self.set_margins(self.margem, self.margem + 20, self.margem)
            self.set_auto_page_break(auto=True, margin=15)
            self._emissao = datetime.now().strftime("%d/%m/%Y %H:%M")
            self._logo_path = get_logo_path()

        # ── Cabeçalho ────────────────────────────────────────────────────────
        def header(self) -> None:
            # Logo
            if self._logo_path:
                try:
                    self.image(self._logo_path, self.logo_x, self.logo_y, self.logo_w)
                except Exception:
                    pass

            # Título
            self.set_font("Helvetica", "B", 13)
            self.cell(0, 8, self._safe(self.titulo), ln=True, align="C")

            # Subtítulo opcional
            if self.subtitulo:
                self.set_font("Helvetica", "I", 9)
                self.cell(0, 5, self._safe(self.subtitulo), ln=True, align="C")

            self.ln(2)

        # ── Rodapé ───────────────────────────────────────────────────────────
        def footer(self) -> None:
            self.set_y(-12)
            self.set_font("Helvetica", "I", 7)
            self.set_text_color(130, 130, 130)
            self.cell(
                0, 5,
                f"Sistema Kitagawa | Emitido em {self._emissao} | Pag. {self.page_no()}/{{nb}}",
                align="C",
            )
            self.set_text_color(0, 0, 0)

        # ── Helper seguro ─────────────────────────────────────────────────────
        def _safe(self, texto: object) -> str:
            """Alias de pdf_safe() para uso interno na classe."""
            return pdf_safe(texto)

        # ── Helper de linha divisória ─────────────────────────────────────────
        def linha_divisoria(self, espessura: float = 0.3) -> None:
            self.set_line_width(espessura)
            self.line(self.margem, self.get_y(), self.w - self.margem, self.get_y())
            self.ln(1)

        # ── Helper de seção com fundo colorido ───────────────────────────────
        def cabecalho_secao(
            self, texto: str, r: int = 50, g: int = 80, b: int = 120
        ) -> None:
            """Faixa colorida com título de seção."""
            self.set_fill_color(r, g, b)
            self.set_text_color(255, 255, 255)
            self.set_font("Helvetica", "B", 9)
            self.cell(0, 7, self._safe(texto), ln=True, fill=True)
            self.set_text_color(0, 0, 0)
            self.set_fill_color(255, 255, 255)

        # ── Helper de par label/valor ─────────────────────────────────────────
        def campo(
            self,
            label: str,
            valor: object,
            w_label: float = 50.0,
            h: float = 6.0,
            bold_label: bool = True,
        ) -> None:
            """Imprime 'Label: valor' em uma linha."""
            self.set_font("Helvetica", "B" if bold_label else "", 9)
            self.cell(w_label, h, self._safe(label) + ":", border=0)
            self.set_font("Helvetica", "", 9)
            self.cell(0, h, self._safe(valor), border=0, ln=True)

except ImportError:
    # fpdf2 não instalado — define stub para não quebrar imports
    logger.warning("pdf_base: fpdf2 não encontrado. Geradores de PDF desabilitados.")

    class KitagawaPDF:  # type: ignore[no-redef]
        def __init__(self, *a, **k):
            raise RuntimeError(
                "fpdf2 não instalado. Execute: pip install fpdf2"
            )
