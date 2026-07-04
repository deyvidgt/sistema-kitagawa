# -*- coding: utf-8 -*-
"""
utils/ocorrencias_pdf.py
========================
Geração de PDFs do módulo de Ocorrências — Sistema Kitagawa.

Extraído de ocorrencias.py (2026.4):
  • gerar_termo_advertencia() — Termo de Advertência / Ocorrência formal (fpdf2)
  • gerar_boletinho_pdf()     — Boletinho de Acidente fiel ao formulário físico
  • _fmt_data_br()            — Formatação de data ISO → BR
  • _sp_b()                   — Sanitizador de texto para FPDF (latin-1)
"""
from __future__ import annotations

try:
    from utils.pdf_base import KitagawaPDF as _KitagawaPDF
except ImportError:
    _KitagawaPDF = None

import io
import logging
from datetime import date, datetime
from typing import Optional

from fpdf import FPDF
try:
    from utils.pdf_base import KitagawaPDF as _KitagawaPDF
except ImportError:
    try:
        from pdf_base import KitagawaPDF as _KitagawaPDF
    except ImportError:
        _KitagawaPDF = FPDF


class _TermoOcorrenciaPDF(FPDF):
    titulo = "Advertência Disciplinar"
    subtitulo = "Sistema Kitagawa"

    def __init__(self, logo_path=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._logo_path = logo_path

    def header(self):
        self.set_fill_color(31, 78, 121)
        self.rect(0, 0, 210, 18, "F")
        if self._logo_path:
            try:
                self.image(self._logo_path, x=6, y=2, w=14, h=14)
            except Exception:
                pass
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(255, 255, 255)
        self.set_y(5)
        self.cell(0, 8, "SISTEMA KITAGAWA - TERMO DE OCORRENCIA DISCIPLINAR", align="C")
        self.ln(18)
        self.set_text_color(0, 0, 0)

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(150, 150, 150)
        self.cell(
            0, 6,
            f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}  -  "
            "Documento oficial - conservar por no minimo 5 anos.",
            align="C",
        )


class _BoletinhoPDF(FPDF):
    def __init__(self, logo_path, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._logo_path = logo_path

    def header(self):
        self.set_fill_color(26, 58, 92)
        self.rect(0, 0, 210, 18, "F")
        if self._logo_path:
            self.image(self._logo_path, x=6, y=2, w=14, h=14)
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(255, 255, 255)
        self.set_y(5)
        self.cell(0, 8, "SISTEMA KITAGAWA", align="C")
        self.set_text_color(0, 0, 0)
        self.ln(18)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 7)
        self.set_text_color(150, 150, 150)
        self.cell(
            0, 5,
            f"Gerado em {datetime.now().strftime('%d/%m/%Y  %H:%M')}  |  Sistema Kitagawa",
            align="C",
        )
        self.set_text_color(0, 0, 0)

from utils.ocorrencias_db import GRAVIDADES
from utils.decimo_pdf import _get_logo_path, _pdf_safe  # ✅ FIX BUG: _get_logo_path usada em gerar_boletinho_pdf sem import → NameError

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# PDF — TERMO DE ADVERTÊNCIA FORMAL
# ─────────────────────────────────────────────────────────────────────────────

def gerar_termo_advertencia(
    dados_func: dict,
    ocorrencia: dict,
    logo_path: Optional[str] = None,
) -> bytes:
    """
    Gera o Termo de Advertência / Ocorrência em PDF com fpdf2.
    Inclui campos de assinatura do funcionário e do responsável.
    """
    # ✅ FIX BUG 2: variáveis de ocorrência extraídas antes de dados_func
    # para poder reusar o mesmo sanitizador _sp() em todas
    tipo        = ocorrencia.get("tipo", "Ocorrencia")
    data_oc     = ocorrencia.get("data_ocorrencia", str(date.today()))
    descricao   = ocorrencia.get("descricao", "")
    providencia = ocorrencia.get("providencia", "")
    responsavel = ocorrencia.get("responsavel", "")
    testemunhas = ocorrencia.get("testemunhas", "")
    artigo_violado = ocorrencia.get("artigo_violado", "")
    dias_susp   = int(ocorrencia.get("dias_suspensao", 0) or 0)
    ciencia     = bool(ocorrencia.get("ciencia_func", 0))
    observacao  = ocorrencia.get("observacao", "")

    nome_func = dados_func.get("nome", "")
    funcao    = dados_func.get("funcao", "")
    equipe    = dados_func.get("equipe", "")
    # ✅ FIX BUG 2: fallback "-" em vez de "—" (travessão U+2014 → crash no FPDF com Helvetica)
    matricula = dados_func.get("matricula", "-") or "-"

    # ✅ FIX BUG 2: sanitizador de unicode para FPDF (Helvetica = latin-1 apenas)
    _UNICODE_SUB = str.maketrans({
        "\u2014": "-", "\u2013": "-", "\u201c": '"', "\u201d": '"',
        "\u2018": "'", "\u2019": "'", "\u2026": "...", "\u00a0": " ",
    })
    def _sp(text) -> str:
        if not text:
            return "-"
        return str(text).translate(_UNICODE_SUB).encode("latin-1", errors="replace").decode("latin-1")

    nome_func   = _sp(nome_func)
    funcao      = _sp(funcao)
    equipe      = _sp(equipe)
    matricula   = _sp(matricula)
    tipo        = _sp(tipo)
    data_oc     = _sp(data_oc)
    descricao   = _sp(descricao)
    providencia = _sp(providencia)
    responsavel = _sp(responsavel)
    testemunhas = _sp(testemunhas)
    artigo_violado = _sp(artigo_violado)
    observacao  = _sp(observacao)

    _, grav, _ = GRAVIDADES.get(ocorrencia.get("tipo", ""), ("⚪", "Info", "#546E7A"))

    pdf = _TermoOcorrenciaPDF(logo_path=logo_path or _get_logo_path(), unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    # ── Tipo e gravidade ──────────────────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_fill_color(46, 109, 164)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 9, _pdf_safe(f"  {tipo.upper()}"), fill=True, border=0)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(12)

    def _bloco(label: str, valor: str, larg_label: int = 55):
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(larg_label, 6, label, border="B")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(0, 0, 0)
        pdf.cell(0, 6, _pdf_safe(str(valor)), border="B")
        pdf.ln(7)

    # ── Dados do colaborador ──────────────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(220, 235, 248)
    pdf.cell(0, 7, "  DADOS DO COLABORADOR", fill=True)
    pdf.ln(9)

    _bloco("Nome:", nome_func)
    _bloco("Função / Cargo:", funcao)
    _bloco("Equipe / Setor:", equipe)
    _bloco("Matrícula:", matricula)
    _bloco("Data da Ocorrência:", _fmt_data_br(data_oc))
    _bloco("Tipo:", tipo)
    _bloco("Gravidade:", grav)
    if artigo_violado:
        _bloco("Artigo / Dispositivo violado:", artigo_violado)
    if dias_susp > 0:
        _bloco("Dias de Suspensão:", str(dias_susp))
    pdf.ln(3)

    # ── Descrição dos fatos ───────────────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(220, 235, 248)
    pdf.cell(0, 7, "  DESCRIÇÃO DOS FATOS", fill=True)
    pdf.ln(9)
    pdf.set_font("Helvetica", "", 9)
    pdf.multi_cell(0, 5, descricao or "(sem descrição registrada)", border=1)
    pdf.ln(4)

    # ── Providência ───────────────────────────────────────────────────────────
    if providencia:
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_fill_color(220, 235, 248)
        pdf.cell(0, 7, "  PROVIDÊNCIA / ORIENTAÇÃO", fill=True)
        pdf.ln(9)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 5, providencia, border=1)
        pdf.ln(4)

    # ── Advertência legal ─────────────────────────────────────────────────────
    if tipo in ("Advertência Verbal", "Advertência Escrita", "Suspensão"):
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(100, 0, 0)
        aviso = (
            "Nos termos da CLT art. 482, a reincidência em faltas graves poderá ensejar "
            "demissão por justa causa. Este documento deve ser conservado no prontuário "
            "do colaborador por no mínimo 5 (cinco) anos."
        )
        pdf.multi_cell(0, 4, aviso)
        pdf.set_text_color(0, 0, 0)
        pdf.ln(3)

    # ── Observação adicional ──────────────────────────────────────────────────
    if observacao:
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 6, "Observações adicionais:")
        pdf.ln(6)
        pdf.set_font("Helvetica", "", 8)
        pdf.multi_cell(0, 4, observacao)
        pdf.ln(3)

    # ── Assinaturas ───────────────────────────────────────────────────────────
    pdf.ln(8)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(220, 235, 248)
    pdf.cell(0, 7, "  CIÊNCIA E ASSINATURAS", fill=True)
    pdf.ln(12)

    # Testemunhas
    if testemunhas:
        pdf.set_font("Helvetica", "", 8)
        pdf.cell(0, 5, _pdf_safe(f"Testemunhas: {testemunhas}"))
        pdf.ln(8)

    col_w = 85
    # Assinatura funcionário
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(col_w, 5, "", border="T", align="C")
    pdf.cell(10)
    pdf.cell(col_w, 5, "", border="T", align="C")
    pdf.ln(5)
    pdf.cell(col_w, 5, nome_func, align="C")
    pdf.cell(10)
    pdf.cell(col_w, 5, responsavel or "Responsável / Gestor", align="C")
    pdf.ln(5)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(80, 80, 80)
    pdf.cell(col_w, 5,
             "Ciente e de acordo" if ciencia else "Recusou assinar (ciente por testemunhas)",
             align="C")
    pdf.cell(10)
    pdf.cell(col_w, 5, "Assinatura do Responsável", align="C")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(14)

    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5,
             f"Data: ____/____/________   Local: __________________________________",
             align="C")
    pdf.ln(10)

    return bytes(pdf.output())


def _fmt_data_br(d: str) -> str:
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return d


# ─────────────────────────────────────────────────────────────────────────────
# PDF — BOLETINHO DE OCORRÊNCIA (fiel ao formulário físico)
# ─────────────────────────────────────────────────────────────────────────────

def _sp_b(text) -> str:
    """Sanitiza para FPDF (latin-1)."""
    _SUB = str.maketrans({
        "\u2014": "-", "\u2013": "-", "\u201c": '"', "\u201d": '"',
        "\u2018": "'", "\u2019": "'", "\u2026": "...", "\u00a0": " ",
    })
    if not text:
        return ""
    return str(text).translate(_SUB).encode("latin-1", errors="replace").decode("latin-1")


def gerar_boletinho_pdf(dados: dict) -> bytes:
    """
    Gera o Boletinho de Ocorrência em PDF fiel ao formulário físico.

    Campos esperados em ``dados``:
        data, horario, setor, local, equipamento,
        func_responsavel_equip, func_causador, nome_causador,
        matricula, funcao, frota, km, historico,
        testemunha1, testemunha2, chefia, resp_descricao
    """

    _logo_path = _get_logo_path()

    pdf = _BoletinhoPDF(_logo_path, unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    LM = 18   # margem esquerda
    RM = 192  # margem direita (210 - 18)
    W  = RM - LM  # largura útil = 174

    def _linha(y: float):
        """Traça linha horizontal de margem a margem."""
        pdf.set_draw_color(0, 0, 0)
        pdf.line(LM, y, RM, y)

    def _rotulo(x: float, y: float, texto: str, negrito: bool = False):
        pdf.set_xy(x, y)
        pdf.set_font("Helvetica", "B" if negrito else "", 8)
        pdf.cell(0, 5, _sp_b(texto))

    def _valor(x: float, y: float, texto: str, largura: float):
        pdf.set_xy(x, y)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(largura, 5, _sp_b(texto))

    # ── TÍTULO ────────────────────────────────────────────────────────────────
    pdf.set_xy(LM, 22)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(W, 10, "BOLETINHO DE OCORRENCIA", align="C", border=0)
    pdf.ln(10)

    # ── BLOCO 1: DATA / HORÁRIO ───────────────────────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "DATA:")
    _linha(y + 5)
    # linha de preenchimento de horário à direita
    pdf.set_xy(130, y)
    pdf.set_font("Helvetica", "B", 8)
    pdf.cell(20, 5, "HORARIO")
    _linha_h_x = 155
    pdf.line(_linha_h_x, y + 5, RM, y + 5)
    # valores
    _valor(LM + 10, y, _fmt_data_br(dados.get("data", "")) or "_" * 20, 55)
    _valor(_linha_h_x + 2, y, _sp_b(dados.get("horario", "")), 30)
    pdf.ln(10)

    # ── BLOCO 2: SETOR / LOCAL ────────────────────────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "SETOR:")
    _valor(LM + 14, y, _sp_b(dados.get("setor", "")), 60)
    _linha(y + 5)

    pdf.ln(9)
    y = pdf.get_y()
    _rotulo(LM, y, "LOCAL:")
    _valor(LM + 14, y, _sp_b(dados.get("local", "")), 80)
    _linha(y + 5)

    pdf.ln(9)

    # ── BLOCO 3: EQUIPAMENTO ──────────────────────────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "EQUIPAMENTO")
    _valor(LM + 32, y, _sp_b(dados.get("equipamento", "")), W - 32)
    _linha(y + 5)
    pdf.ln(9)

    # ── BLOCO 4: FUNCIONÁRIO RESPONSÁVEL PELO EQUIPAMENTO ─────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "FUNCIONARIO RESPONSAVEL PELO EQUIPAMENTO")
    _valor(LM + 80, y, _sp_b(dados.get("func_responsavel_equip", "")), W - 80)
    _linha(y + 5)
    pdf.ln(9)

    # ── BLOCO 5: FUNCIONÁRIO CAUSADOR DO ACIDENTE ─────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "FUNCIONARIO CAUSADOR DO ACIDENTE :", negrito=True)
    _linha(y + 5)
    pdf.ln(9)

    y = pdf.get_y()
    _rotulo(LM, y, "NOME :")
    _valor(LM + 14, y, _sp_b(dados.get("nome_causador", "")), W - 14)
    _linha(y + 5)
    pdf.ln(9)

    y = pdf.get_y()
    _rotulo(LM, y, "MATRICULA")
    _valor(LM + 22, y, _sp_b(dados.get("matricula", "")), 50)
    _rotulo(LM + 80, y, "FUNCAO")
    _valor(LM + 94, y, _sp_b(dados.get("funcao", "")), W - 94)
    _linha(y + 5)
    pdf.ln(12)

    # ── BLOCO 6: ASSINATURA DO FUNCIONÁRIO ────────────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "ASSINATURA DO FUNCIONARIO:")
    _linha(y + 5)
    # linha de assinatura mais deslocada para dar espaço
    pdf.line(LM + 60, y + 5, RM, y + 5)
    pdf.ln(12)

    # ── BLOCO 7: DADOS DO EQUIPAMENTO ─────────────────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "DADOS DO EQUIPAMENTO :", negrito=True)
    _linha(y + 5)
    pdf.ln(9)

    y = pdf.get_y()
    _rotulo(LM, y, "FROTA")
    _valor(LM + 14, y, _sp_b(dados.get("frota", "")), 80)
    _linha(y + 5)
    pdf.ln(9)

    y = pdf.get_y()
    _rotulo(LM, y, "KM")
    _valor(LM + 8, y, _sp_b(dados.get("km", "")), 80)
    _linha(y + 5)
    pdf.ln(9)

    # ── BLOCO 8: HISTÓRICO DO ACIDENTE ────────────────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "HISTORICO DO ACIDENTE :", negrito=True)
    pdf.ln(7)

    hist = _sp_b(dados.get("historico", ""))
    if hist:
        pdf.set_xy(LM, pdf.get_y())
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(W, 6, hist)
    else:
        # Linhas em branco para preenchimento manual
        for _ in range(5):
            pdf.ln(6)
            _linha(pdf.get_y())
    pdf.ln(4)

    # ── BLOCO 9: TESTEMUNHAS ──────────────────────────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "TESTEMUNHAS", negrito=True)
    _linha(y + 5)
    pdf.ln(9)

    y = pdf.get_y()
    _rotulo(LM, y, "NOME;")   # ; fiel ao formulário físico
    _valor(LM + 14, y, _sp_b(dados.get("testemunha1", "")), W - 14)
    _linha(y + 5)
    pdf.ln(9)

    y = pdf.get_y()
    _rotulo(LM, y, "NOME:")
    _valor(LM + 14, y, _sp_b(dados.get("testemunha2", "")), W - 14)
    _linha(y + 5)
    pdf.ln(9)

    # ── BLOCO 10: CHEFIA IMEDIATA ─────────────────────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "CHEFIA IMEDIATA", negrito=True)
    _linha(y + 5)
    pdf.ln(9)

    y = pdf.get_y()
    _rotulo(LM, y, "NOME :")
    _valor(LM + 14, y, _sp_b(dados.get("chefia", "")), W - 14)
    _linha(y + 5)
    pdf.ln(9)

    # ── BLOCO 11: RESPONSÁVEL PELA DESCRIÇÃO ──────────────────────────────────
    y = pdf.get_y()
    _rotulo(LM, y, "RESPONSAVEL PELA DESCRICAO DO BOLETIM :", negrito=True)
    _linha(y + 5)
    pdf.ln(9)

    y = pdf.get_y()
    _rotulo(LM, y, "NOME :")
    _valor(LM + 14, y, _sp_b(dados.get("resp_descricao", "")), W - 14)
    _linha(y + 5)
    pdf.ln(6)

    return bytes(pdf.output())


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 5 — BOLETINHO DE ACIDENTE
# ─────────────────────────────────────────────────────────────────────────────
