# -*- coding: utf-8 -*-
"""
pdf_folha.py — Folha de Pagamento em PDF (ReportLab)
======================================================
Gera dois documentos distintos:

  1. gerar_espelho_ponto()  → Espelho de Ponto do mês (tabela dia a dia)
  2. gerar_folha_pagamento() → Holerite / Recibo de Pagamento formatado

Uso:
    from utils.pdf_folha import gerar_espelho_ponto, gerar_folha_pagamento
    pdf_bytes = gerar_espelho_ponto(df_ponto, dados_func, mes, ano, logo_path)
    pdf_bytes = gerar_folha_pagamento(dados_func, resultado_pag, mes, ano, logo_path)
"""

from __future__ import annotations
import logging

import io
import os
from datetime import date, datetime
from typing import Optional

import pandas as pd

# ── Sanitizador de caracteres unicode (DEVE vir antes do wrapper Paragraph) ──
# Fontes Helvetica built-in do ReportLab suportam apenas latin-1 (ISO 8859-1).
# Caracteres como — (U+2014), " " (U+201C/D), ' ' (U+2018/9), … (U+2026) causam
# "Character outside the range of characters supported by the font" em produção.
_UNICODE_SUBSTITUTOS = str.maketrans({
    "\u2014": "-",   # — em dash
    "\u2013": "-",   # – en dash
    "\u2012": "-",   # ‒ figure dash
    "\u2015": "-",   # ― horizontal bar
    "\u201c": '"',   # " left double quotation
    "\u201d": '"',   # " right double quotation
    "\u2018": "'",   # ' left single quotation
    "\u2019": "'",   # ' right single quotation
    "\u2026": "...", # … ellipsis
    "\u00a0": " ",   # non-breaking space
    "\u2022": "*",   # • bullet
    "\u25cf": "*",   # ● black circle
    "\u2192": "->",  # → right arrow
    "\u2190": "<-",  # ← left arrow
})

def _sanitize_for_pdf(text) -> str:
    """Sanitiza string para latin-1. Usado pelo wrapper Paragraph e pelas funções de formatação."""
    if text is None:
        return "-"
    result = str(text).translate(_UNICODE_SUBSTITUTOS)
    # Segunda passagem: encode/decode para capturar qualquer remanescente
    return result.encode("latin-1", errors="replace").decode("latin-1")

# Alias curto para uso interno
_s = _sanitize_for_pdf

try:
    from utils.cpf_cripto import decifrar_cpf as _decifrar_cpf
except ImportError:
    try:
        from cpf_cripto import decifrar_cpf as _decifrar_cpf
    except ImportError:
        _decifrar_cpf = lambda x: x  # type: ignore
try:
    from utils.formatadores import formatar_cpf as _formatar_cpf
except ImportError:
    try:
        from formatadores import formatar_cpf as _formatar_cpf
    except ImportError:
        _formatar_cpf = lambda x: x  # type: ignore

# ── ReportLab ────────────────────────────────────────────────────────────────
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    Paragraph as _OrigParagraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ✅ FIX DEFINITIVO: wrapper de Paragraph que sanitiza AUTOMATICAMENTE todo texto.
# Fontes Helvetica built-in do ReportLab suportam apenas latin-1 (ISO 8859-1).
# Qualquer caractere fora desse range (—, ", ", …, •, etc.) causa crash.
# Ao interceptar Paragraph aqui, NENHUM dado do banco ou do código pode escapar.
def Paragraph(text, style, *args, **kwargs):
    if isinstance(text, str):
        text = _sanitize_for_pdf(text)
    return _OrigParagraph(text, style, *args, **kwargs)

# ── Paleta Kitagawa ───────────────────────────────────────────────────────────
COR_PRIMARIA   = colors.HexColor("#1a3a5c")   # azul marinho
COR_SECUNDARIA = colors.HexColor("#2e6da4")   # azul médio
COR_ACENTO     = colors.HexColor("#e74c3c")   # vermelho para alertas
COR_ZEBRA      = colors.HexColor("#eaf1fb")   # azul muito claro (zebra)
COR_HEADER_TBL = colors.HexColor("#2e6da4")
COR_FOOTER     = colors.HexColor("#7f8c8d")
COR_TOTAL_BG   = colors.HexColor("#1a3a5c")

# ✅ FIX BUG 25: usar Config.ui.MESES_PT — fonte única de verdade
# Prefixo "" mantém indexação 1-based (MESES_PT[mes] onde mes=1..12)
try:
    from config import Config as _Cfg
    MESES_PT = [""] + list(_Cfg.ui.MESES_PT)
except Exception:
    MESES_PT = [
        "", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
        "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
    ]

# ─────────────────────────────────────────────────────────────────────────────
# ESTILOS
# ─────────────────────────────────────────────────────────────────────────────

def _estilos():
    base = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle(
            "titulo", parent=base["Normal"],
            fontSize=15, fontName="Helvetica-Bold",
            textColor=COR_PRIMARIA, alignment=TA_LEFT, spaceAfter=2,
        ),
        "subtitulo": ParagraphStyle(
            "subtitulo", parent=base["Normal"],
            fontSize=9, fontName="Helvetica",
            textColor=COR_SECUNDARIA, alignment=TA_LEFT, spaceAfter=1,
        ),
        "label": ParagraphStyle(
            "label", parent=base["Normal"],
            fontSize=7, fontName="Helvetica-Bold",
            textColor=COR_PRIMARIA,
        ),
        "valor": ParagraphStyle(
            "valor", parent=base["Normal"],
            fontSize=8, fontName="Helvetica",
            textColor=colors.black,
        ),
        "valor_destaque": ParagraphStyle(
            "valor_destaque", parent=base["Normal"],
            fontSize=9, fontName="Helvetica-Bold",
            textColor=COR_PRIMARIA,
        ),
        "tabela_header": ParagraphStyle(
            "tabela_header", parent=base["Normal"],
            fontSize=7, fontName="Helvetica-Bold",
            textColor=colors.white, alignment=TA_CENTER,
        ),
        "tabela_cell": ParagraphStyle(
            "tabela_cell", parent=base["Normal"],
            fontSize=7, fontName="Helvetica",
            textColor=colors.black, alignment=TA_CENTER,
        ),
        "tabela_cell_left": ParagraphStyle(
            "tabela_cell_left", parent=base["Normal"],
            fontSize=7, fontName="Helvetica",
            textColor=colors.black, alignment=TA_LEFT, leftIndent=2,
        ),
        "footer": ParagraphStyle(
            "footer", parent=base["Normal"],
            fontSize=6.5, fontName="Helvetica",
            textColor=COR_FOOTER, alignment=TA_CENTER,
        ),
        "alerta": ParagraphStyle(
            "alerta", parent=base["Normal"],
            fontSize=7.5, fontName="Helvetica-Bold",
            textColor=COR_ACENTO,
        ),
        "holerite_valor": ParagraphStyle(
            "holerite_valor", parent=base["Normal"],
            fontSize=8, fontName="Helvetica",
            textColor=colors.black, alignment=TA_RIGHT,
        ),
    }


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_brl(v: float) -> str:
    """Formata valor monetário em reais BR. Delega para formatar_moeda (fonte única)."""
    # ✅ FIX: era uma reimplementação local do padrão .replace(",","X")...
    # formatar_moeda em formatadores.py é a fonte canônica — qualquer mudança
    # de formato fica em um lugar só.
    try:
        from utils.formatadores import formatar_moeda as _fm
        return _fm(v)
    except Exception:
        return f"R$ {float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_h(v) -> str:
    try:
        import math as _math
        f = float(v)
        # ✅ FIX BUG 24: 'f is None' é dead code após float() — float() nunca retorna None.
        # 'f != f' detecta NaN mas math.isnan() é mais legível e explícito.
        if _math.isnan(f) or _math.isinf(f):
            return "-"
        h = int(f)
        m = int(round((f - h) * 60))
        if h == 0 and m == 0:
            return "00h00m"   # zero explícito
        return f"{h:02d}h{m:02d}m" if m else f"{h}h"
    except (TypeError, ValueError):
        return "-"


def _resolver_logo(logo_path: Optional[str]) -> Optional[str]:
    """Usa o logo informado ou cai no logo padrão do sistema — garante logo
    em todos os holerites e espelhos mesmo quando o chamador não passa um."""
    if logo_path and os.path.exists(logo_path):
        return logo_path
    try:
        from utils.pdf_base import get_logo_path
    except ImportError:
        from pdf_base import get_logo_path
    try:
        return get_logo_path()
    except Exception:
        return None


def _logo_flowable(logo_path: Optional[str], height: float = 1.2 * cm) -> Optional[Image]:
    if logo_path and os.path.exists(logo_path):
        try:
            img = Image(logo_path)
            img._restrictSize(3 * cm, height)
            return img
        except Exception:
            return None
    return None


def _cabecalho(
    styles: dict,
    nome_func: str,
    dados_func: dict,
    mes: int,
    ano: int,
    logo_path: Optional[str],
    titulo_doc: str,
) -> list:
    """Retorna flowables do cabeçalho com logo + info da empresa + funcionário."""
    logo = _logo_flowable(logo_path)

    # Dados da empresa (lado esquerdo)
    empresa_txt = [
        Paragraph("KITAGAWA", styles["titulo"]),
        Paragraph("Sistema de Gestão de Ponto e Folha", styles["subtitulo"]),
    ]

    # Título do documento (centro)
    doc_txt = [
        Paragraph(titulo_doc, ParagraphStyle(
            "tdoc", fontSize=11, fontName="Helvetica-Bold",
            textColor=COR_PRIMARIA, alignment=TA_CENTER,
        )),
        Paragraph(
            f"{MESES_PT[mes]} / {ano}",
            ParagraphStyle("tmes", fontSize=9, fontName="Helvetica",
                           textColor=COR_SECUNDARIA, alignment=TA_CENTER),
        ),
    ]

    # Bloco empresa / logo
    if logo:
        header_row = [[logo, empresa_txt, doc_txt]]
        col_w = [2.5 * cm, 9 * cm, 7 * cm]
    else:
        header_row = [["", empresa_txt, doc_txt]]
        col_w = [0, 10 * cm, 8.5 * cm]

    tbl_header = Table(header_row, colWidths=col_w)
    tbl_header.setStyle(TableStyle([
        ("VALIGN",  (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN",   (1, 0), (1, 0),   "LEFT"),
        ("ALIGN",   (2, 0), (2, 0),   "CENTER"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))

    # Linha de dados do funcionário
    label_s = styles["label"]
    valor_s = styles["valor"]
    adm = dados_func.get("data_admissao", "-")
    if adm and adm != "-":
        try:
            adm = datetime.strptime(str(adm)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
        except (ValueError, TypeError):  # data mal formatada — usa o valor bruto
            pass

    func_data = [
        [Paragraph("FUNCIONARIO", label_s),    Paragraph(_s(nome_func), styles["valor_destaque"]),
         Paragraph("MATRICULA", label_s),      Paragraph(_s(dados_func.get("matrícula") or dados_func.get("matricula") or "-"), valor_s),
         Paragraph("CPF", label_s),            Paragraph(_s(_formatar_cpf(_decifrar_cpf(dados_func.get("cpf"))) or "-"), valor_s)],
        [Paragraph("FUNCAO", label_s),         Paragraph(_s(dados_func.get("funcao") or "-"), valor_s),
         Paragraph("TURNO", label_s),          Paragraph(_s(dados_func.get("turno") or "-"), valor_s),
         Paragraph("ESCALA", label_s),         Paragraph(_s(dados_func.get("tipo_escala") or "-"), valor_s)],
        [Paragraph("ADMISSAO", label_s),       Paragraph(_s(adm), valor_s),
         Paragraph("EQUIPE", label_s),         Paragraph(_s(dados_func.get("equipe") or "-"), valor_s),
         Paragraph("VALOR/DIA" if str(dados_func.get("tipo_escala") or "").upper() == "DIARISTA" else "SALARIO BASE", label_s),
         Paragraph(_fmt_brl(float(dados_func.get("salario_base") or 0)), valor_s)],
    ]
    cw_func = [2.5 * cm, 5.5 * cm, 2 * cm, 3 * cm, 2 * cm, 3.5 * cm]
    # Sem rowHeights fixo: a linha cresce se o nome (ou outro campo) quebrar em
    # várias linhas, evitando que o texto vaze por cima da linha de baixo.
    tbl_func = Table(func_data, colWidths=cw_func)
    tbl_func.setStyle(TableStyle([
        ("BACKGROUND",   (0, 0), (-1, -1),  COR_ZEBRA),
        ("ROWBACKGROUNDS",(0,0), (-1,-1), [colors.white, COR_ZEBRA, colors.white]),
        ("BOX",          (0, 0), (-1, -1),  0.5, COR_SECUNDARIA),
        ("INNERGRID",    (0, 0), (-1, -1),  0.3, colors.lightgrey),
        ("VALIGN",       (0, 0), (-1, -1),  "MIDDLE"),
        ("LEFTPADDING",  (0, 0), (-1, -1),  4),
        ("RIGHTPADDING", (0, 0), (-1, -1),  4),
        ("TOPPADDING",   (0, 0), (-1, -1),  2),
        ("BOTTOMPADDING",(0, 0), (-1, -1),  2),
    ]))

    gerado_em = datetime.now().strftime("%d/%m/%Y %H:%M")
    return [
        tbl_header,
        Spacer(1, 3 * mm),
        HRFlowable(width="100%", thickness=1.5, color=COR_PRIMARIA),
        Spacer(1, 2 * mm),
        tbl_func,
        Spacer(1, 1 * mm),
        Paragraph(f"Gerado em: {gerado_em}", styles["footer"]),
        Spacer(1, 4 * mm),
    ]


def _rodape_assinatura(styles: dict, nome_func: str, mes: int, ano: int) -> list:
    """Linha de assinaturas no final do documento."""
    data_ref = f"{MESES_PT[mes]} / {ano}"
    linhas = [
        ["______________________________________",  "______________________________________",  "______________________________________"],
        [nome_func,                                 "Gestor / Supervisor",                     "RH / Departamento Pessoal"],
        ["Funcionário",                             "",                                        ""],
    ]
    tbl = Table(linhas, colWidths=[6 * cm, 6 * cm, 6 * cm])
    tbl.setStyle(TableStyle([
        ("ALIGN",        (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME",     (0, 0), (-1, 0),  "Helvetica"),
        ("FONTNAME",     (0, 1), (-1, 1),  "Helvetica-Bold"),
        ("FONTNAME",     (0, 2), (-1, 2),  "Helvetica-Oblique"),
        ("FONTSIZE",     (0, 0), (-1, -1), 7),
        ("TEXTCOLOR",    (0, 0), (-1, -1), COR_PRIMARIA),
        ("TOPPADDING",   (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 1),
    ]))
    return [
        Spacer(1, 8 * mm),
        HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey),
        Spacer(1, 3 * mm),
        Paragraph(_s(f"Referencia: {data_ref} - Declaro que os registros acima sao corretos."), styles["footer"]),
        Spacer(1, 6 * mm),
        tbl,
    ]


# ─────────────────────────────────────────────────────────────────────────────
# DOCUMENTO 1: ESPELHO DE PONTO
# ─────────────────────────────────────────────────────────────────────────────

def gerar_espelho_ponto(
    df_ponto: pd.DataFrame,
    dados_func: dict,
    mes: int,
    ano: int,
    logo_path: Optional[str] = None,
) -> bytes:
    """
    Gera o PDF do Espelho de Ponto mensal.

    Args:
        df_ponto:   DataFrame com colunas data, entrada, almoco_ida,
                    almoco_retorno, saida, normal, extra_50, extra_100,
                    total_horas, adicional_noturno, observacao
        dados_func: dict com keys nome, funcao, turno, salario_base, etc.
        mes, ano:   período de referência
        logo_path:  caminho para logo.png (opcional)

    Returns:
        bytes: conteúdo do arquivo PDF
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=1.5 * cm, rightMargin=1.5 * cm,
        topMargin=1.5 * cm, bottomMargin=2 * cm,
    )
    styles = _estilos()
    logo_path = _resolver_logo(logo_path)
    nome_func = _s(str(dados_func.get("nome", "")).upper().strip() or "-")
    story: list = []

    # ── Cabeçalho ──────────────────────────────────────────────────────────
    story += _cabecalho(styles, nome_func, dados_func, mes, ano, logo_path, "ESPELHO DE PONTO")

    # ── Tabela de ponto ────────────────────────────────────────────────────
    colunas_show = ["data", "entrada", "almoco_ida", "almoco_retorno", "saida",
                    "normal", "extra_50", "extra_100", "adicional_noturno", "total_horas", "observacao"]
    headers_show = ["Data", "Entrada", "Saída\nAlmoço", "Ret.\nAlmoço", "Saída",
                    "H.\nNormal", "H.\n50%", "H.\n100%", "H.\nNot.", "Total\nHoras", "Obs."]
    col_widths   = [2.0, 1.5, 1.5, 1.5, 1.5, 1.4, 1.2, 1.2, 1.0, 1.5, 3.2]
    col_widths   = [w * cm for w in col_widths]

    DIAS_PT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

    def _fmt_cell(val):
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return "-"
        s = str(val).strip()
        return _s(s) if s else "-"

    def _fmt_h_cell(val):
        try:
            f = float(val)
            return _fmt_h(f) if f > 0 else "-"
        except (ValueError, TypeError):
            return _fmt_cell(val)

    # Header row
    header_row = [Paragraph(h, styles["tabela_header"]) for h in headers_show]
    rows = [header_row]

    totais = {"normal": 0.0, "extra_50": 0.0, "extra_100": 0.0,
              "adicional_noturno": 0.0, "total_horas": 0.0}

    dias_trabalhados = 0
    dias_falta = 0
    dias_ferias = 0

    for _, row in df_ponto.iterrows():
        try:
            dt = pd.to_datetime(row.get("data", ""), errors="coerce")
            dia_sem = DIAS_PT[dt.weekday()] if not pd.isna(dt) else ""
            data_fmt = f"{dt.strftime('%d/%m')}\n{dia_sem}" if not pd.isna(dt) else _fmt_cell(row.get("data"))
        except Exception:
            data_fmt = _fmt_cell(row.get("data"))

        ent = _fmt_cell(row.get("entrada"))
        obs = str(row.get("observacao", "") or "").strip()

        # Classifica tipo de dia
        is_ferias = "FÉRIAS" in ent.upper() or "FERIAS" in ent.upper() or "FÉRIAS" in obs.upper()
        is_falta  = "FALTA" in obs.upper() or "FALTA" in ent.upper()
        is_folga  = "FOLGA" in obs.upper() or ent in ["-", "—", ""]

        if is_ferias:
            dias_ferias += 1
        elif not is_folga and ent not in ["-", "—", ""]:
            dias_trabalhados += 1
        if is_falta:
            dias_falta += 1

        # Cor de fundo da linha
        if is_ferias:
            row_bg = colors.HexColor("#fff3cd")   # amarelo
        elif is_falta:
            row_bg = colors.HexColor("#fde8e8")   # rosa
        elif str(dia_sem) in ["Sáb", "Dom"]:
            row_bg = colors.HexColor("#f0f0f0")   # cinza
        else:
            row_bg = None  # zebra automático

        # Acumula totais
        for col in ("normal", "extra_50", "extra_100", "adicional_noturno", "total_horas"):
            try:
                totais[col] += float(row.get(col, 0) or 0)
            except (ValueError, TypeError):
                pass

        cells = [
            Paragraph(data_fmt, styles["tabela_cell"]),
            Paragraph(_fmt_cell(row.get("entrada")),          styles["tabela_cell"]),
            Paragraph(_fmt_cell(row.get("almoco_ida")),        styles["tabela_cell"]),
            Paragraph(_fmt_cell(row.get("almoco_retorno")),    styles["tabela_cell"]),
            Paragraph(_fmt_cell(row.get("saida")),             styles["tabela_cell"]),
            Paragraph(_fmt_h_cell(row.get("normal")),          styles["tabela_cell"]),
            Paragraph(_fmt_h_cell(row.get("extra_50")),        styles["tabela_cell"]),
            Paragraph(_fmt_h_cell(row.get("extra_100")),       styles["tabela_cell"]),
            Paragraph(_fmt_h_cell(row.get("adicional_noturno")), styles["tabela_cell"]),
            Paragraph(_fmt_h_cell(row.get("total_horas")),     styles["tabela_cell"]),
            Paragraph(_s(obs[:25]) if obs else "-",                styles["tabela_cell_left"]),
        ]
        rows.append((cells, row_bg))

    # Linha de totais
    total_row = [
        Paragraph("TOTAIS", ParagraphStyle("tt", fontSize=7, fontName="Helvetica-Bold",
                                           textColor=colors.white, alignment=TA_CENTER)),
        Paragraph("", styles["tabela_cell"]),
        Paragraph("", styles["tabela_cell"]),
        Paragraph("", styles["tabela_cell"]),
        Paragraph("", styles["tabela_cell"]),
        Paragraph(_fmt_h(totais["normal"]),           ParagraphStyle("tt", fontSize=7, fontName="Helvetica-Bold", textColor=colors.white, alignment=TA_CENTER)),
        Paragraph(_fmt_h(totais["extra_50"]),         ParagraphStyle("tt", fontSize=7, fontName="Helvetica-Bold", textColor=colors.white, alignment=TA_CENTER)),
        Paragraph(_fmt_h(totais["extra_100"]),        ParagraphStyle("tt", fontSize=7, fontName="Helvetica-Bold", textColor=colors.white, alignment=TA_CENTER)),
        Paragraph(_fmt_h(totais["adicional_noturno"]),ParagraphStyle("tt", fontSize=7, fontName="Helvetica-Bold", textColor=colors.white, alignment=TA_CENTER)),
        Paragraph(_fmt_h(totais["total_horas"]),      ParagraphStyle("tt", fontSize=7, fontName="Helvetica-Bold", textColor=colors.white, alignment=TA_CENTER)),
        Paragraph(f"{dias_trabalhados}d trab.", ParagraphStyle("tt", fontSize=6.5, fontName="Helvetica-Bold", textColor=colors.white, alignment=TA_CENTER)),
    ]

    # Constrói tabela com styles dinâmicos
    raw_rows = [rows[0]] + [r[0] for r in rows[1:]] + [total_row]
    tbl_style = TableStyle([
        # Header
        ("BACKGROUND",   (0, 0), (-1, 0),   COR_HEADER_TBL),
        ("TEXTCOLOR",    (0, 0), (-1, 0),   colors.white),
        ("ROWBACKGROUNDS",(0, 1), (-1, -2), [colors.white, COR_ZEBRA]),
        # Total row
        ("BACKGROUND",   (0, -1), (-1, -1), COR_TOTAL_BG),
        ("FONTNAME",     (0, -1), (-1, -1), "Helvetica-Bold"),
        # Grid
        ("BOX",          (0, 0), (-1, -1),  0.5, COR_SECUNDARIA),
        ("INNERGRID",    (0, 0), (-1, -1),  0.3, colors.lightgrey),
        ("VALIGN",       (0, 0), (-1, -1),  "MIDDLE"),
        ("ROWHEIGHT",    (0, 0), (0, 0),    0.7 * cm),
        ("TOPPADDING",   (0, 0), (-1, -1),  1.5),
        ("BOTTOMPADDING",(0, 0), (-1, -1),  1.5),
    ])

    # Aplica cores por linha (férias, faltas, fim de semana)
    for i, (_, bg) in enumerate(rows[1:], start=1):
        if bg:
            tbl_style.add("BACKGROUND", (0, i), (-1, i), bg)

    tbl_ponto = Table(raw_rows, colWidths=col_widths, repeatRows=1)
    tbl_ponto.setStyle(tbl_style)

    story.append(Paragraph("📋 Registros de Ponto", ParagraphStyle(
        "sec", fontSize=9, fontName="Helvetica-Bold", textColor=COR_PRIMARIA, spaceAfter=3
    )))
    story.append(tbl_ponto)

    # ── Legenda ────────────────────────────────────────────────────────────
    story.append(Spacer(1, 3 * mm))
    legenda = [
        [Paragraph("Legenda:", styles["label"]),
         Paragraph("🟡 Férias", styles["footer"]),
         Paragraph("🔴 Falta", styles["footer"]),
         Paragraph("⬜ Fim de semana", styles["footer"]),
         Paragraph(f"✅ Dias trabalhados: {dias_trabalhados}  |  🏖️ Férias: {dias_ferias}  |  ❌ Faltas: {dias_falta}", styles["footer"])],
    ]
    tbl_leg = Table(legenda, colWidths=[2 * cm, 2 * cm, 2 * cm, 3 * cm, 9.5 * cm])
    tbl_leg.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(tbl_leg)

    # ── Assinaturas ────────────────────────────────────────────────────────
    story += _rodape_assinatura(styles, nome_func, mes, ano)

    doc.build(story)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# DOCUMENTO 2: HOLERITE / RECIBO DE PAGAMENTO
# ─────────────────────────────────────────────────────────────────────────────

def gerar_folha_pagamento(
    dados_func: dict,
    resultado_pag: dict,
    mes: int,
    ano: int,
    logo_path: Optional[str] = None,
    df_ponto: Optional[pd.DataFrame] = None,
    descontos: Optional[list] = None,
) -> bytes:
    """
    Gera o PDF do Holerite / Recibo de Pagamento.

    Args:
        dados_func:    dict com nome, funcao, turno, salario_base, etc.
        resultado_pag: dict retornado por calcular_pagamento()
        mes, ano:      periodo de referencia
        logo_path:     caminho para logo.png (opcional)
        df_ponto:      DataFrame de ponto para sumario (opcional)
        descontos:     lista de dicts [{'descricao': str, 'valor': float}] (opcional)

    Returns:
        bytes: conteudo do arquivo PDF
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=1.5 * cm, rightMargin=1.5 * cm,
        topMargin=1.5 * cm, bottomMargin=2 * cm,
    )
    styles = _estilos()
    logo_path = _resolver_logo(logo_path)
    nome_func = _s(str(dados_func.get("nome", "")).upper().strip() or "-")
    story: list = []

    # ── Cabeçalho ──────────────────────────────────────────────────────────
    story += _cabecalho(styles, nome_func, dados_func, mes, ano, logo_path, "HOLERITE / RECIBO DE PAGAMENTO")

    # ── Quadro de Proventos e Descontos ───────────────────────────────────
    story.append(Paragraph("💰 Composição do Pagamento", ParagraphStyle(
        "sec2", fontSize=9, fontName="Helvetica-Bold", textColor=COR_PRIMARIA, spaceAfter=3
    )))

    _is_diarista = str(dados_func.get("tipo_escala") or "").upper().strip() == "DIARISTA"
    sal_base    = float(dados_func.get("salario_base") or 0)
    valor_hora  = float(resultado_pag.get("valor_hora") or 0)
    total_50    = float(resultado_pag.get("total_50") or 0)
    total_100   = float(resultado_pag.get("total_100") or 0)
    total_noturno = float(resultado_pag.get("total_adic_noturno") or 0)
    total_extras  = float(resultado_pag.get("total_extras") or 0)
    valor_terco   = float(resultado_pag.get("valor_um_terco") or 0)
    valor_dsr     = float(resultado_pag.get("valor_dsr") or 0)
    salario_bruto = float(resultado_pag.get("salario_bruto") or sal_base)

    h_normal  = float(resultado_pag.get("total_horas_normais") or 0)
    h_50      = float(resultado_pag.get("total_horas_extra_50") or 0)
    h_100     = float(resultado_pag.get("total_horas_extra_100") or 0)
    h_noturno = float(resultado_pag.get("total_horas_noturno") or 0)
    dias_fer  = int(resultado_pag.get("dias_ferias") or 0)

    # ── Calcular INSS, IRRF e FGTS automaticamente ────────────────────────
    try:
        from utils.calculos_trabalhistas import calcular_inss, calcular_irrf
        valor_inss = calcular_inss(salario_bruto)
        irrf_result = calcular_irrf(salario_bruto, deducao_inss=valor_inss)
        valor_irrf = irrf_result.get("irrf", 0.0)
    except Exception:
        valor_inss = 0.0
        valor_irrf = 0.0
    try:
        from utils.constantes_trabalhistas import FGTS_ALIQUOTA as _FGTS_ALIQ
    except ImportError:
        _FGTS_ALIQ = 0.08
    valor_fgts = round(salario_bruto * _FGTS_ALIQ, 2)  # depósito do empregador

    def _par_l(txt): return Paragraph(txt, styles["tabela_cell_left"])
    def _par_r(txt): return Paragraph(txt, styles["holerite_valor"])
    def _par_h(txt): return Paragraph(txt, ParagraphStyle("ph", fontSize=7, fontName="Helvetica", textColor=COR_FOOTER, alignment=TA_RIGHT))

    # Proventos
    linhas_prov: list = [
        [Paragraph("PROVENTOS", styles["tabela_header"]),
         Paragraph("REFERENCIA (horas)", styles["tabela_header"]),
         Paragraph("VALOR", styles["tabela_header"])],
        [_par_l("Valor/dia" if _is_diarista else "Salario Base"),
         _par_h(f"{resultado_pag.get('dias_trabalhados', '')} dias" if _is_diarista else _fmt_h(h_normal)),
         _par_r(_fmt_brl(resultado_pag.get("total_base", sal_base) if _is_diarista else sal_base))],
        [_par_l("H. Extras 50%"),             _par_h(f"{_fmt_h(h_50)}"),     _par_r(_fmt_brl(total_50))],
        [_par_l("H. Extras 100%"),            _par_h(f"{_fmt_h(h_100)}"),    _par_r(_fmt_brl(total_100))],
        [_par_l("Adicional Noturno"),         _par_h(f"{_fmt_h(h_noturno)}"),_par_r(_fmt_brl(total_noturno))],
        [_par_l("DSR s/ Extras (Sum. 172)"),  _par_h(""),                    _par_r(_fmt_brl(valor_dsr))],
    ]
    if dias_fer > 0:
        linhas_prov.append([_par_l(f"1/3 Ferias ({dias_fer} dias)"), _par_h(""), _par_r(_fmt_brl(valor_terco))])

    # Linha de total proventos
    linhas_prov.append([
        Paragraph("TOTAL DE PROVENTOS (BRUTO)", ParagraphStyle(
            "tp", fontSize=8, fontName="Helvetica-Bold", textColor=colors.white
        )),
        Paragraph("", styles["tabela_cell"]),
        Paragraph(_fmt_brl(salario_bruto), ParagraphStyle(
            "tv", fontSize=9, fontName="Helvetica-Bold",
            textColor=colors.white, alignment=TA_RIGHT
        )),
    ])

    tbl_prov = Table(linhas_prov, colWidths=[10 * cm, 4.5 * cm, 4 * cm])
    tbl_prov.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0),  (-1, 0),   COR_HEADER_TBL),
        ("ROWBACKGROUNDS",(0, 1), (-1, -2), [colors.white, COR_ZEBRA]),
        ("BACKGROUND",    (0, -1), (-1, -1),  COR_TOTAL_BG),
        ("BOX",           (0, 0),  (-1, -1),  0.5, COR_SECUNDARIA),
        ("INNERGRID",     (0, 0),  (-1, -1),  0.3, colors.lightgrey),
        ("VALIGN",        (0, 0),  (-1, -1),  "MIDDLE"),
        ("ROWHEIGHT",     (0, 0),  (0, 0),    0.65 * cm),
        ("TOPPADDING",    (0, 0),  (-1, -1),  2),
        ("BOTTOMPADDING", (0, 0),  (-1, -1),  2),
        ("LEFTPADDING",   (0, 0),  (-1, -1),  4),
        ("RIGHTPADDING",  (0, 0),  (-1, -1),  4),
    ]))
    story.append(tbl_prov)

    # ── Quadro de Descontos (INSS + IRRF + manuais — sempre exibido) ──────
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph("📉 Descontos", ParagraphStyle(
        "sec4", fontSize=9, fontName="Helvetica-Bold", textColor=COR_ACENTO, spaceAfter=3
    )))

    descontos = descontos or []
    descontos_manuais = [d for d in descontos if d.get("descricao") and float(d.get("valor") or 0) > 0]

    linhas_desc = [
        [Paragraph("DESCRICAO", styles["tabela_header"]),
         Paragraph("BASE DE CALCULO", styles["tabela_header"]),
         Paragraph("VALOR", styles["tabela_header"])],
        [_par_l("INSS (tabela progressiva 2026)"),
         _par_h(f"Base: {_fmt_brl(salario_bruto)}"),
         _par_r(_fmt_brl(valor_inss))],
        [_par_l("IRRF (tabela progressiva 2026)"),
         _par_h(f"Base: {_fmt_brl(salario_bruto - valor_inss)}"),
         _par_r(_fmt_brl(valor_irrf))],
    ]
    for d in descontos_manuais:
        linhas_desc.append([
            _par_l(str(d["descricao"])[:50]),
            _par_h(""),
            _par_r(_fmt_brl(float(d["valor"]))),
        ])

    total_descontos_val = round(valor_inss + valor_irrf + sum(float(d["valor"]) for d in descontos_manuais), 2)
    linhas_desc.append([
        Paragraph("TOTAL DE DESCONTOS", ParagraphStyle(
            "td", fontSize=8, fontName="Helvetica-Bold", textColor=colors.white
        )),
        Paragraph("", styles["tabela_cell"]),
        Paragraph(_fmt_brl(total_descontos_val), ParagraphStyle(
            "tdv", fontSize=9, fontName="Helvetica-Bold",
            textColor=colors.white, alignment=TA_RIGHT
        )),
    ])

    tbl_desc = Table(linhas_desc, colWidths=[9 * cm, 4.5 * cm, 5 * cm])
    tbl_desc.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0),  (-1, 0),   COR_ACENTO),
        ("ROWBACKGROUNDS",(0, 1), (-1, -2), [colors.white, colors.HexColor("#fdf0f0")]),
        ("BACKGROUND",    (0, -1), (-1, -1),  colors.HexColor("#a32d2d")),
        ("BOX",           (0, 0),  (-1, -1),  0.5, COR_ACENTO),
        ("INNERGRID",     (0, 0),  (-1, -1),  0.3, colors.lightgrey),
        ("VALIGN",        (0, 0),  (-1, -1),  "MIDDLE"),
        ("TOPPADDING",    (0, 0),  (-1, -1),  2),
        ("BOTTOMPADDING", (0, 0),  (-1, -1),  2),
        ("LEFTPADDING",   (0, 0),  (-1, -1),  4),
        ("RIGHTPADDING",  (0, 0),  (-1, -1),  4),
    ]))
    story.append(tbl_desc)

    # ── Líquido a Pagar ────────────────────────────────────────────────────
    liquido = round(salario_bruto - total_descontos_val, 2)
    story.append(Spacer(1, 3 * mm))
    tbl_liq = Table(
        [[Paragraph("LIQUIDO A PAGAR", ParagraphStyle(
              "liq", fontSize=10, fontName="Helvetica-Bold", textColor=colors.white)),
          Paragraph(_fmt_brl(max(liquido, 0.0)), ParagraphStyle(
              "liqv", fontSize=12, fontName="Helvetica-Bold",
              textColor=colors.white, alignment=TA_RIGHT))]],
        colWidths=[13.5 * cm, 5 * cm]
    )
    tbl_liq.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), colors.HexColor("#0f6e56")),
        ("BOX",           (0, 0), (-1, -1), 0.5, colors.HexColor("#085041")),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("ROWHEIGHT",     (0, 0), (0, 0),   0.8 * cm),
        ("TOPPADDING",    (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING",   (0, 0), (-1, -1), 6),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl_liq)

    # ── FGTS — depósito do empregador (informativo) ────────────────────────
    story.append(Spacer(1, 3 * mm))
    tbl_fgts = Table(
        [[Paragraph("FGTS (deposito do empregador — 8%)", ParagraphStyle(
              "fg", fontSize=8, fontName="Helvetica", textColor=COR_FOOTER)),
          Paragraph(_fmt_brl(valor_fgts), ParagraphStyle(
              "fgv", fontSize=8, fontName="Helvetica",
              textColor=COR_FOOTER, alignment=TA_RIGHT))]],
        colWidths=[13.5 * cm, 5 * cm]
    )
    tbl_fgts.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), colors.HexColor("#eaf1fb")),
        ("BOX",           (0, 0), (-1, -1), 0.3, colors.HexColor("#b0c8e8")),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING",    (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING",   (0, 0), (-1, -1), 6),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl_fgts)

    # ── Resumo Financeiro compacto ─────────────────────────────────────────
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph("📊 Resumo Financeiro", ParagraphStyle(
        "sec3", fontSize=9, fontName="Helvetica-Bold", textColor=COR_PRIMARIA, spaceAfter=3
    )))

    resumo_data = [
        [Paragraph("Salario Base Mensal",    styles["label"]),
         Paragraph(_fmt_brl(sal_base),        styles["valor_destaque"]),
         Paragraph("Valor da Hora (220h)",   styles["label"]),
         Paragraph(_fmt_brl(valor_hora),      styles["valor_destaque"])],
        [Paragraph("Total Horas Extras",     styles["label"]),
         Paragraph(f"{_fmt_h(h_50+h_100)} = {_fmt_brl(total_extras)}", styles["valor"]),
         Paragraph("DSR / Adic. Noturno",   styles["label"]),
         Paragraph(f"{_fmt_brl(valor_dsr)} / {_fmt_brl(total_noturno)}", styles["valor"])],
        [Paragraph("INSS Retido",            styles["label"]),
         Paragraph(_fmt_brl(valor_inss),     styles["valor"]),
         Paragraph("IRRF Retido",            styles["label"]),
         Paragraph(_fmt_brl(valor_irrf),     styles["valor"])],
        [Paragraph("SALARIO BRUTO", ParagraphStyle(
             "sb", fontSize=8.5, fontName="Helvetica-Bold", textColor=colors.white)),
         Paragraph(_fmt_brl(salario_bruto), ParagraphStyle(
             "sbv", fontSize=10, fontName="Helvetica-Bold", textColor=colors.white)),
         Paragraph("LIQUIDO A PAGAR", ParagraphStyle(
             "sl", fontSize=8.5, fontName="Helvetica-Bold", textColor=colors.white)),
         Paragraph(_fmt_brl(max(liquido, 0.0)), ParagraphStyle(
             "slv", fontSize=10, fontName="Helvetica-Bold",
             textColor=colors.white, alignment=TA_RIGHT))],
    ]
    tbl_resumo = Table(resumo_data, colWidths=[5.5 * cm, 4 * cm, 4.5 * cm, 4.5 * cm])
    tbl_resumo.setStyle(TableStyle([
        ("ROWBACKGROUNDS", (0, 0), (-1, -2), [colors.white, COR_ZEBRA, colors.white]),
        ("BACKGROUND",     (0, -1), (-1, -1), COR_TOTAL_BG),
        ("BOX",            (0, 0),  (-1, -1), 0.5, COR_SECUNDARIA),
        ("INNERGRID",      (0, 0),  (-1, -1), 0.3, colors.lightgrey),
        ("VALIGN",         (0, 0),  (-1, -1), "MIDDLE"),
        ("TOPPADDING",     (0, 0),  (-1, -1), 3),
        ("BOTTOMPADDING",  (0, 0),  (-1, -1), 3),
        ("LEFTPADDING",    (0, 0),  (-1, -1), 5),
        ("RIGHTPADDING",   (0, 0),  (-1, -1), 5),
    ]))
    story.append(tbl_resumo)

    # ── Informativo legal ─────────────────────────────────────────────────
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(
        "INSS calculado pelo regime progressivo (Portaria MPS/MF n. 13/2026). "
        "IRRF calculado pela tabela vigente (Lei 9.250/95). "
        "FGTS (8%) e o respectivo saldo pertencem ao trabalhador e nao sao descontados do liquido. "
        "Documento gerado automaticamente pelo Sistema Kitagawa.",
        ParagraphStyle("aviso", fontSize=6.5, fontName="Helvetica-Oblique",
                       textColor=COR_FOOTER, spaceAfter=2)
    ))

    # ── Assinaturas ────────────────────────────────────────────────────────
    story += _rodape_assinatura(styles, nome_func, mes, ano)

    doc.build(story)
    return buf.getvalue()
