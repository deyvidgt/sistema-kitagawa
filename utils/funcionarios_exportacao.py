# -*- coding: utf-8 -*-
"""
utils/funcionarios_exportacao.py
=================================
Geração de Excel/PDF/ZIP de funcionários — Sistema Kitagawa.

Extraído de funcionarios.py (fase 2 de refatoração).
Contém: _gerar_excel_ativos, _gerar_excel_demitidos,
        _gerar_pdf_ficha_funcionario, _gerar_zip_fichas_todos,


IMPORTANTE: este arquivo deve ser colocado em utils/
"""
from __future__ import annotations

import io
import logging
import re
import zipfile
from datetime import date, datetime
from typing import Optional

import pandas as pd

from utils.db import get_connection
from utils.cpf_cripto import decifrar_cpf, cpf_para_exibicao
from utils.formatadores import formatar_moeda, formatar_data as _fmt_data_iso
try:
    from utils.formatadores import formatar_telefone as _fmt_tel_base
except ImportError:
    from formatadores import formatar_telefone as _fmt_tel_base

logger = logging.getLogger(__name__)


def _formatar_telefone(tel: str) -> str:
    """Formata telefone; retorna em-dash para vazio (padrão Excel/PDF)."""
    return _fmt_tel_base(tel) or chr(8212)


def _fmt_data(val) -> str:
    """Converte ISO YYYY-MM-DD → DD/MM/YYYY; retorna '—' para vazio."""
    if not val or str(val).strip() in ("", "None", "—", "nan"):
        return "—"
    try:
        return date.fromisoformat(str(val)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(val)

def _gerar_excel_ativos() -> bytes:
    """Gera planilha Excel formatada com todos os funcionários ativos.
    Retorna bytes prontos para st.download_button."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import (
            Font, PatternFill, Alignment, Border, Side
        )
        # 'numbers' não pertence a openpyxl.styles — import removido (não era utilizado)
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise RuntimeError("openpyxl não instalado. Execute: pip install openpyxl") from exc

    with get_connection() as conn:
        cursor = conn.execute(
            """
            SELECT
                nome, matricula, funcao, turno, equipe, tipo_escala,
                cpf, telefone, data_admissao, salario_base,
                contratado_proprietario, tipo_contrato
            FROM funcionarios
            WHERE TRIM(LOWER(COALESCE(status,''))) = 'ativo'
            ORDER BY nome ASC
            """
        )
        rows    = cursor.fetchall()
        col_map = [desc[0] for desc in cursor.description]

    df_raw = pd.DataFrame(rows, columns=col_map)

    # Renomeia colunas para exibição
    df = df_raw.rename(columns={
        "nome":                     "Nome",
        "matricula":                "Matrícula",
        "funcao":                   "Função",
        "turno":                    "Turno",
        "equipe":                   "Equipe",
        "tipo_escala":              "Escala",
        "cpf":                      "CPF",
        "telefone":                 "Telefone",
        "data_admissao":            "Admissão",
        "salario_base":             "Salário Base (R$)",
        "contratado_proprietario":  "Contrat. Proprietário",
        "tipo_contrato":            "Tipo Contrato",
    })

    # ── Formata colunas ────────────────────────────────────────
    df["Telefone"] = df["Telefone"].apply(
        lambda x: _formatar_telefone(str(x)) if pd.notna(x) and str(x).strip() not in ("", "None", "nan") else "—"
    )
    df["CPF"]      = df["CPF"].apply(lambda x: decifrar_cpf(x) or "—")
    df["Matrícula"] = df["Matrícula"].apply(lambda x: str(x).strip() if pd.notna(x) and str(x).strip() not in ("", "None", "nan") else "—")
    df["Equipe"]   = df["Equipe"].apply(lambda x: str(x).strip() if pd.notna(x) and str(x).strip() not in ("", "None", "nan") else "—")
    df["Turno"]    = df["Turno"].apply(lambda x: str(x).strip() if pd.notna(x) and str(x).strip() not in ("", "None", "nan") else "—")
    df["Escala"]   = df["Escala"].apply(lambda x: str(x).strip() if pd.notna(x) and str(x).strip() not in ("", "None", "nan") else "—")
    df["Contrat. Proprietário"] = df["Contrat. Proprietário"].apply(lambda x: str(x).strip() if pd.notna(x) and str(x).strip() not in ("", "None", "nan") else "—")
    df["Tipo Contrato"] = df["Tipo Contrato"].apply(lambda x: str(x).strip() if pd.notna(x) and str(x).strip() not in ("", "None", "nan") else "CLT")

    df["Admissão"] = df["Admissão"].apply(_fmt_data)

    # ✅ FIX: _fmt_sal era reimplementação local do padrão .replace(",","X")...
    # formatar_moeda() em formatadores.py é a fonte canônica.
    from utils.formatadores import formatar_moeda as _fmt_sal_fn
    def _fmt_sal(val):
        try:
            return _fmt_sal_fn(float(val))
        except (TypeError, ValueError):
            return "R$ 0,00"

    df["Salário Base (R$)"] = df["Salário Base (R$)"].apply(_fmt_sal)

    # ── Cria workbook ──────────────────────────────────────────
    wb = Workbook()
    ws = wb.active
    ws.title = "Funcionários Ativos"

    # Paleta de cores
    COR_HEADER_BG  = "1B3A6B"   # azul escuro
    COR_HEADER_FT  = "FFFFFF"   # branco
    COR_ALT_ROW    = "EEF3FB"   # azul muito claro
    COR_BORDER     = "B0BEC5"

    thin = Side(style="thin", color=COR_BORDER)
    borda = Border(left=thin, right=thin, top=thin, bottom=thin)

    # ── Título principal ───────────────────────────────────────
    ws.merge_cells("A1:L1")
    titulo_cell = ws["A1"]
    titulo_cell.value = f"LISTA DE COLABORADORES ATIVOS — KITAGAWA  |  Gerado em {date.today().strftime('%d/%m/%Y')}"
    titulo_cell.font      = Font(name="Arial", bold=True, size=13, color=COR_HEADER_FT)
    titulo_cell.fill      = PatternFill("solid", fgColor=COR_HEADER_BG)
    titulo_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28
    try:
        from utils.excel_helpers import inserir_logo as _ins_logo
    except ImportError:
        from excel_helpers import inserir_logo as _ins_logo
    _ins_logo(ws, "A1", size=26)

    # ── Sub-título com contagem ────────────────────────────────
    ws.merge_cells("A2:L2")
    sub_cell = ws["A2"]
    sub_cell.value = f"Total de colaboradores ativos: {len(df)}"
    sub_cell.font      = Font(name="Arial", italic=True, size=10, color="555555")
    sub_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 18

    # ── Cabeçalho das colunas (linha 3) ───────────────────────
    colunas = list(df.columns)
    for col_idx, col_nome in enumerate(colunas, start=1):
        cell = ws.cell(row=3, column=col_idx, value=col_nome)
        cell.font      = Font(name="Arial", bold=True, size=10, color=COR_HEADER_FT)
        cell.fill      = PatternFill("solid", fgColor="2E5FA3")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border    = borda
    ws.row_dimensions[3].height = 22

    # ── Dados ──────────────────────────────────────────────────
    for row_idx, (_, row_data) in enumerate(df.iterrows(), start=4):
        fill_bg = PatternFill("solid", fgColor=COR_ALT_ROW) if row_idx % 2 == 0 else None
        for col_idx, valor in enumerate(row_data, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=str(valor) if valor else "—")
            cell.font      = Font(name="Arial", size=9)
            cell.alignment = Alignment(horizontal="left", vertical="center")
            cell.border    = borda
            if fill_bg:
                cell.fill = fill_bg
        ws.row_dimensions[row_idx].height = 16

    # ── Larguras das colunas ───────────────────────────────────
    larguras = {
        "Nome": 32, "Matrícula": 14, "Função": 22, "Turno": 8,
        "Equipe": 14, "Escala": 9, "CPF": 16, "Telefone": 18,
        "Admissão": 13, "Salário Base (R$)": 18,
        "Contrat. Proprietário": 22, "Tipo Contrato": 16,
    }
    for col_idx, col_nome in enumerate(colunas, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = larguras.get(col_nome, 14)

    # ── Congela cabeçalho ──────────────────────────────────────
    ws.freeze_panes = "A4"

    # ── Filtro automático ──────────────────────────────────────
    ws.auto_filter.ref = f"A3:{get_column_letter(len(colunas))}3"

    # ── Serializa para bytes ───────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────
# GERAÇÃO DE EXCEL — FUNCIONÁRIOS DEMITIDOS
# ─────────────────────────────────────────────────────────────

def _gerar_excel_demitidos() -> bytes:
    """Gera planilha Excel formatada com todos os funcionários demitidos."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise RuntimeError("openpyxl não instalado. Execute: pip install openpyxl") from exc

    with get_connection() as conn:
        cursor = conn.execute(
            """
            SELECT
                nome, matricula, funcao, turno, equipe, tipo_escala,
                cpf, telefone, data_admissao, data_demissao, salario_base,
                contratado_proprietario
            FROM funcionarios
            WHERE TRIM(LOWER(COALESCE(status,''))) = 'demitido'
            ORDER BY data_demissao DESC, nome ASC
            """
        )
        rows    = cursor.fetchall()
        col_map = [desc[0] for desc in cursor.description]

    df_raw = pd.DataFrame(rows, columns=col_map)

    df = df_raw.rename(columns={
        "nome":                    "Nome",
        "matricula":               "Matrícula",
        "funcao":                  "Função",
        "turno":                   "Turno",
        "equipe":                  "Equipe",
        "tipo_escala":             "Escala",
        "cpf":                     "CPF",
        "telefone":                "Telefone",
        "data_admissao":           "Admissão",
        "data_demissao":           "Data Demissão",
        "salario_base":            "Salário Base (R$)",
        "contratado_proprietario": "Contrat. Proprietário",
    })

    def _clean(x):
        return str(x).strip() if pd.notna(x) and str(x).strip() not in ("", "None", "nan") else "—"

    # ✅ FIX: _fmt_sal → formatar_moeda (fonte canônica de formatação BR)
    from utils.formatadores import formatar_moeda as _fmt_moeda_dem
    def _fmt_sal(val):
        try:
            return _fmt_moeda_dem(float(val))
        except (TypeError, ValueError):
            return "R$ 0,00"

    for col in ("Matrícula", "Equipe", "Turno", "Escala", "Contrat. Proprietário"):
        df[col] = df[col].apply(_clean)
    df["CPF"] = df["CPF"].apply(lambda x: decifrar_cpf(x) or "—")
    df["Telefone"]         = df["Telefone"].apply(
        lambda x: _formatar_telefone(str(x)) if pd.notna(x) and str(x).strip() not in ("", "None", "nan") else "—"
    )
    df["Admissão"]         = df["Admissão"].apply(_fmt_data)
    df["Data Demissão"]    = df["Data Demissão"].apply(_fmt_data)
    df["Salário Base (R$)"] = df["Salário Base (R$)"].apply(_fmt_sal)

    # ── Workbook ───────────────────────────────────────────────
    wb = Workbook()
    ws = wb.active
    ws.title = "Funcionários Demitidos"

    COR_HEADER_BG = "7B1A1A"   # vermelho escuro
    COR_HEADER_FT = "FFFFFF"
    COR_ALT_ROW   = "FDECEA"   # vermelho muito claro
    COR_BORDER    = "D0B0B0"

    thin  = Side(style="thin", color=COR_BORDER)
    borda = Border(left=thin, right=thin, top=thin, bottom=thin)
    colunas = list(df.columns)

    # Título
    ws.merge_cells(f"A1:{get_column_letter(len(colunas))}1")
    t = ws["A1"]
    t.value     = f"LISTA DE COLABORADORES DEMITIDOS — KITAGAWA  |  Gerado em {date.today().strftime('%d/%m/%Y')}"
    t.font      = Font(name="Arial", bold=True, size=13, color=COR_HEADER_FT)
    t.fill      = PatternFill("solid", fgColor=COR_HEADER_BG)
    t.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28
    try:
        from utils.excel_helpers import inserir_logo as _ins_logo
    except ImportError:
        from excel_helpers import inserir_logo as _ins_logo
    _ins_logo(ws, "A1", size=26)

    # Sub-título
    ws.merge_cells(f"A2:{get_column_letter(len(colunas))}2")
    s = ws["A2"]
    s.value     = f"Total de colaboradores demitidos: {len(df)}"
    s.font      = Font(name="Arial", italic=True, size=10, color="555555")
    s.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 18

    # Cabeçalho
    for ci, nome_col in enumerate(colunas, 1):
        cell = ws.cell(row=3, column=ci, value=nome_col)
        cell.font      = Font(name="Arial", bold=True, size=10, color=COR_HEADER_FT)
        cell.fill      = PatternFill("solid", fgColor="A93226")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border    = borda
    ws.row_dimensions[3].height = 22

    # Dados
    for ri, (_, row_data) in enumerate(df.iterrows(), 4):
        fill_bg = PatternFill("solid", fgColor=COR_ALT_ROW) if ri % 2 == 0 else None
        for ci, valor in enumerate(row_data, 1):
            cell = ws.cell(row=ri, column=ci, value=str(valor) if valor else "—")
            cell.font      = Font(name="Arial", size=9)
            cell.alignment = Alignment(horizontal="left", vertical="center")
            cell.border    = borda
            if fill_bg:
                cell.fill = fill_bg
        ws.row_dimensions[ri].height = 16

    # Larguras
    larguras = {
        "Nome": 32, "Matrícula": 14, "Função": 22, "Turno": 8,
        "Equipe": 14, "Escala": 9, "CPF": 16, "Telefone": 18,
        "Admissão": 13, "Data Demissão": 15,
        "Salário Base (R$)": 18, "Contrat. Proprietário": 22,
    }
    for ci, nome_col in enumerate(colunas, 1):
        ws.column_dimensions[get_column_letter(ci)].width = larguras.get(nome_col, 14)

    ws.freeze_panes = "A4"
    ws.auto_filter.ref = f"A3:{get_column_letter(len(colunas))}3"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────
# GERAÇÃO DE PDF — FICHA INDIVIDUAL DO FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────

def _gerar_pdf_ficha_funcionario(dados: dict, cidade: str = "") -> bytes:
    """
    Gera PDF A4 no estilo ROTEIRO PARA ADMISSAO DE EMPREGADOS
    com logo Kitagawa, campos em layout de formulario e assinaturas.
    """
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.units import cm, mm
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
        from reportlab.platypus import (
            SimpleDocTemplate, Table, TableStyle,
            Paragraph as _OrigP, Spacer, HRFlowable, Image as RLImage,
        )
    except ImportError as exc:
        raise RuntimeError("reportlab nao instalado. Execute: pip install reportlab") from exc

    # ── sanitizador latin-1 ───────────────────────────────────────────────────
    _SUBS = str.maketrans({
        "\u2014": "-", "\u2013": "-", "\u201c": '"', "\u201d": '"',
        "\u2018": "'", "\u2019": "'", "\u2026": "...", "\u00a0": " ",
    })
    def _s(text):
        safe = str(text or "").translate(_SUBS).strip()
        safe = safe.encode("latin-1", errors="replace").decode("latin-1")
        return safe if safe and safe not in ("None", "nan") else ""

    def _P(text, style):
        return _OrigP(_s(text) or " ", style)

    # ── cores ─────────────────────────────────────────────────────────────────
    COR_PRIM  = colors.HexColor("#1a3a5c")
    COR_SEC   = colors.HexColor("#2e6da4")
    COR_LINHA = colors.HexColor("#b0c4de")
    COR_DEM   = colors.HexColor("#c0392b")

    # ── estilos ───────────────────────────────────────────────────────────────
    def _st(name, **kw):
        base = dict(fontName="Helvetica", fontSize=9, leading=11,
                    textColor=colors.black)
        base.update(kw)
        return ParagraphStyle(name, **base)

    st_tit    = _st("tit", fontSize=11, fontName="Helvetica-Bold",
                    textColor=COR_PRIM, alignment=TA_CENTER, spaceAfter=1)
    st_sub    = _st("sub", fontSize=8,  textColor=COR_SEC, alignment=TA_CENTER)
    st_label  = _st("lbl", fontSize=7,  fontName="Helvetica-Bold",
                    textColor=COR_PRIM, leading=9)
    st_valor  = _st("val", fontSize=9,  leading=11)
    st_sec    = _st("sec", fontSize=7,  fontName="Helvetica-Bold",
                    textColor=colors.white, leading=9)
    st_footer = _st("ftr", fontSize=7,  textColor=colors.grey, alignment=TA_CENTER)
    st_sign   = _st("sgn", fontSize=8,  alignment=TA_CENTER)
    st_signb  = _st("sgnb",fontSize=8,  fontName="Helvetica-Bold", alignment=TA_CENTER)
    st_obs    = _st("obs", fontSize=7,  leading=9,
                    textColor=colors.HexColor("#333333"))

    # ── helpers ───────────────────────────────────────────────────────────────
    from utils.formatadores import formatar_moeda as _fmt_m
    def _fmt_sal(val):
        try:
            return _fmt_m(float(val))
        except Exception:
            return "R$ 0,00"

    # ── extrai dados ──────────────────────────────────────────────────────────
    status       = _s(dados.get("status","Ativo")) or "Ativo"
    is_demitido  = status.strip().lower() == "demitido"

    proprietario = _s(dados.get("contratado_proprietario","")) or ""
    nome         = _s(dados.get("nome",""))
    funcao       = _s(dados.get("funcao",""))
    salario      = _fmt_sal(dados.get("salario_base",0))
    tipo_sal     = _s(dados.get("tipo_salario","Mensal")) or "Mensal"
    cpf_val      = decifrar_cpf(dados.get("cpf")) or ""
    rg_val       = _s(dados.get("rg",""))
    rg_uf_val    = _s(dados.get("rg_uf",""))
    titulo_val   = _s(dados.get("titulo_eleitor",""))
    zona_val     = _s(dados.get("zona_eleitoral",""))
    secao_val    = _s(dados.get("secao_eleitoral",""))
    grau_val     = _s(dados.get("grau_instrucao",""))
    est_civ_val  = _s(dados.get("estado_civil",""))
    ctps_val     = _s(dados.get("ctps",""))
    ctps_ser_val = _s(dados.get("ctps_serie",""))
    ctps_uf_val  = _s(dados.get("ctps_uf",""))
    pis_val      = _s(dados.get("pis",""))
    endereco_val = _s(dados.get("endereco",""))
    tel_raw      = _s(dados.get("telefone",""))
    tel_val      = _formatar_telefone(tel_raw) if tel_raw else ""
    agente_val   = _s(dados.get("agente_nocivo","Nao")).replace("Nao","Nao")
    agente_qual  = _s(dados.get("agente_nocivo_qual",""))
    exp_tipo     = _s(dados.get("tipo_contrato","CLT"))
    exp_sim      = "Sim" if ("xperi" in exp_tipo.lower() or "emporario" in exp_tipo.lower()) else "Nao"
    exp_dias     = "45" if "45" in exp_tipo else ("90" if "90" in exp_tipo else "")
    reside_val   = _s(dados.get("reside_propriedade","Nao"))
    horario_val  = _s(dados.get("horario_trabalho",""))
    sindicato_val= _s(dados.get("sindicato",""))
    dep_val      = str(dados.get("dependentes_salario_familia","") or "")
    admissao_val = _fmt_data(dados.get("data_admissao",""))
    demissao_val = _fmt_data(dados.get("data_demissao","")) if is_demitido else ""
    matricula    = _s(dados.get("matricula",""))
    turno        = _s(dados.get("turno",""))
    escala       = _s(dados.get("tipo_escala",""))
    equipe       = _s(dados.get("equipe",""))

    # ── localiza logo ─────────────────────────────────────────────────────────
    import os as _os
    _dir = _os.path.dirname(_os.path.abspath(__file__))
    _logo_path = next(
        (p for p in [
            _os.path.join(_dir, "logo.png"),
            _os.path.join(_os.path.dirname(_dir), "logo.png"),
        ] if _os.path.isfile(p)),
        None,
    )

    # ── documento ─────────────────────────────────────────────────────────────
    buf  = io.BytesIO()
    PW, PH = A4
    MARG = 1.6 * cm
    IW   = PW - 2 * MARG   # largura útil ≈ 17.7 cm

    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=MARG, rightMargin=MARG,
        topMargin=1.4 * cm, bottomMargin=1.6 * cm,
    )
    story = []

    # ═════════════════════════════════════════════════════════
    # CABEÇALHO — logo + título
    # ═════════════════════════════════════════════════════════
    LOGO_W, LOGO_H = 2.0 * cm, 2.0 * cm
    if _logo_path:
        logo_cell = RLImage(_logo_path, width=LOGO_W, height=LOGO_H)
    else:
        logo_cell = _P("K", _st("lc", fontSize=18, fontName="Helvetica-Bold",
                                  textColor=COR_PRIM, alignment=TA_CENTER))

    hdr_tbl = Table(
        [[logo_cell, [
            _P("ROTEIRO PARA ADMISSAO DE EMPREGADOS", st_tit),
            _P("Sistema Kitagawa — Gestao de Colaboradores", st_sub),
        ]]],
        colWidths=[LOGO_W + 0.5*cm, IW - LOGO_W - 0.5*cm],
    )
    hdr_tbl.setStyle(TableStyle([
        ("VALIGN",      (0,0),(-1,-1),"MIDDLE"),
        ("LEFTPADDING", (0,0),(-1,-1),0),
        ("RIGHTPADDING",(0,0),(-1,-1),0),
        ("BOTTOMPADDING",(0,0),(-1,-1),4),
    ]))
    story.append(hdr_tbl)
    story.append(HRFlowable(width="100%", thickness=2, color=COR_PRIM, spaceAfter=4))

    # ═════════════════════════════════════════════════════════
    # HELPERS: _linha e _secao
    # ═════════════════════════════════════════════════════════
    W = IW / cm   # largura em cm

    def _linha(campos_pct: list):
        """
        campos_pct: [(label, valor, pct_largura), ...]
        Cada célula tem: label pequeno em cima, valor em baixo.
        Borda fina ao redor de cada célula.
        """
        cells  = []
        widths = []
        for label, valor, pct in campos_pct:
            cell = [_P(label, st_label), _P(valor if valor else " ", st_valor)]
            cells.append(cell)
            widths.append(pct * IW)

        t = Table([cells], colWidths=widths)
        t.setStyle(TableStyle([
            ("VALIGN",        (0,0),(-1,-1),"TOP"),
            ("LEFTPADDING",   (0,0),(-1,-1),4),
            ("RIGHTPADDING",  (0,0),(-1,-1),4),
            ("TOPPADDING",    (0,0),(-1,-1),3),
            ("BOTTOMPADDING", (0,0),(-1,-1),4),
            ("BOX",           (0,0),(-1,-1),0.5,COR_LINHA),
            ("INNERGRID",     (0,0),(-1,-1),0.3,COR_LINHA),
        ]))
        return t

    def _secao(titulo: str):
        t = Table([[_P(titulo, st_sec)]], colWidths=[IW])
        t.setStyle(TableStyle([
            ("BACKGROUND",    (0,0),(-1,-1),COR_PRIM),
            ("LEFTPADDING",   (0,0),(-1,-1),5),
            ("TOPPADDING",    (0,0),(-1,-1),2),
            ("BOTTOMPADDING", (0,0),(-1,-1),2),
        ]))
        return t

    def _sp(h_mm=1):
        return Spacer(1, h_mm * mm)

    # ═════════════════════════════════════════════════════════
    # PROPRIETÁRIO
    # ═════════════════════════════════════════════════════════
    story.append(_linha([("Proprietario:", proprietario, 1.0)]))
    story.append(_sp(1))

    # ═════════════════════════════════════════════════════════
    # IDENTIFICAÇÃO
    # ═════════════════════════════════════════════════════════
    story.append(_secao("IDENTIFICACAO DO EMPREGADO"))
    story.append(_linha([("Nome:", nome, 1.0)]))
    story.append(_linha([
        ("Cargo / Funcao:", funcao, 0.50),
        ("Salario R$:", salario, 0.28),
        ("Tipo Salario:", tipo_sal, 0.22),
    ]))
    story.append(_linha([
        ("CPF:", cpf_val, 0.38),
        ("RG:", rg_val, 0.38),
        ("UF RG:", rg_uf_val, 0.24),
    ]))
    story.append(_linha([
        ("Titulo de Eleitor:", titulo_val, 0.50),
        ("Zona:", zona_val, 0.25),
        ("Secao:", secao_val, 0.25),
    ]))
    story.append(_linha([
        ("Grau de Instrucao:", grau_val, 0.50),
        ("Estado Civil:", est_civ_val, 0.50),
    ]))
    story.append(_sp(1))

    # ═════════════════════════════════════════════════════════
    # CTPS / PIS
    # ═════════════════════════════════════════════════════════
    story.append(_secao("CTPS / PIS / NIT"))
    story.append(_linha([
        ("CTPS No.:", ctps_val, 0.32),
        ("Serie:", ctps_ser_val, 0.24),
        ("UF CTPS:", ctps_uf_val, 0.15),
        ("PIS / NIT:", pis_val, 0.29),
    ]))
    story.append(_sp(1))

    # ═════════════════════════════════════════════════════════
    # CONTATO E ENDEREÇO
    # ═════════════════════════════════════════════════════════
    story.append(_secao("CONTATO E ENDERECO"))
    story.append(_linha([
        ("Data de Admissao:", admissao_val, 0.30),
        ("Telefone p/ Contato:", tel_val, 0.70),
    ]))
    story.append(_linha([
        ("Endereco p/ Correspondencia (Caixa Econ. Federal):",
         endereco_val, 1.0),
    ]))
    story.append(_sp(1))

    # ═════════════════════════════════════════════════════════
    # DADOS OPERACIONAIS
    # ═════════════════════════════════════════════════════════
    story.append(_secao("DADOS OPERACIONAIS"))
    story.append(_linha([
        ("Matricula CBO:", matricula, 0.20),
        ("Turno:", turno, 0.15),
        ("Equipe:", equipe, 0.20),
        ("Escala:", escala, 0.15),
        ("Horario de Trabalho:", horario_val, 0.30),
    ]))
    story.append(_sp(1))

    # ═════════════════════════════════════════════════════════
    # INFORMAÇÕES COMPLEMENTARES
    # ═════════════════════════════════════════════════════════
    story.append(_secao("INFORMACOES COMPLEMENTARES"))

    _ag_sim = "[X] Sim  [ ] Nao" if agente_val == "Sim" else "[ ] Sim  [X] Nao"
    _ag_txt = f"{_ag_sim}   Qual: {agente_qual}" if agente_val == "Sim" else _ag_sim
    story.append(_linha([("Funcionario exposto a Agente Nocivo:", _ag_txt, 1.0)]))

    _exp_txt = ("[X] Sim  [ ] Nao" if exp_sim == "Sim" else "[ ] Sim  [X] Nao")
    _exp_txt += f"   Quantos dias: {exp_dias}" if exp_dias else ""
    story.append(_linha([("Contrato de Experiencia:", _exp_txt, 1.0)]))

    _res_txt = "[X] Sim  [ ] Nao" if reside_val == "Sim" else "[ ] Sim  [X] Nao"
    story.append(_linha([("Reside na Propriedade:", _res_txt, 1.0)]))

    story.append(_linha([
        ("Sindicato da Categoria:", sindicato_val, 0.65),
        ("Dep. Salario Familia:", dep_val if dep_val else "0", 0.35),
    ]))

    if is_demitido and demissao_val and demissao_val != "—":
        story.append(_sp(1))
        story.append(_secao("DESLIGAMENTO"))
        story.append(_linha([("Data de Demissao:", demissao_val, 0.40),
                              ("Status:", "DEMITIDO", 0.60)]))

    story.append(_sp(2))

    # ═════════════════════════════════════════════════════════
    # OBSERVAÇÕES LEGAIS
    # ═════════════════════════════════════════════════════════
    obs_txt = (
        "<b>OBSERVACAO:</b> Sem esta Folha, acompanhada da Carteira Profissional, "
        "1 Foto 3x4 do Funcionario, XEROX RG e CPF, TITULO DE ELEITOR, CARTAO SUS, "
        "COMPROVANTE DE ENDERECO e Atestado de Saude Admissional Ocupacional, "
        "a Admissao nao podera ser feita."
    )
    story.append(_P(obs_txt, st_obs))
    story.append(_sp(4))

    # ═════════════════════════════════════════════════════════
    # ASSINATURAS
    # ═════════════════════════════════════════════════════════
    _local_data = f"{cidade + ',' if cidade else ''} ___/___/______".strip()
    sign_data = [
        [_P("_" * 35, st_sign),
         _P(_local_data, st_sign),
         _P("_" * 35, st_sign)],
        [_P("EMPREGADO", st_signb),
         _P("", st_sign),
         _P("EMPREGADOR", st_signb)],
    ]
    sign_tbl = Table(sign_data, colWidths=[IW*0.35, IW*0.30, IW*0.35])
    sign_tbl.setStyle(TableStyle([
        ("VALIGN",        (0,0),(-1,-1),"BOTTOM"),
        ("TOPPADDING",    (0,0),(-1,-1),2),
        ("BOTTOMPADDING", (0,0),(-1,-1),2),
    ]))
    story.append(sign_tbl)

    # ═════════════════════════════════════════════════════════
    # RODAPÉ
    # ═════════════════════════════════════════════════════════
    story.append(_sp(4))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey))
    story.append(_sp(2))
    story.append(_P(
        f"Gerado em {date.today().strftime('%d/%m/%Y')} | "
        "KITAGAWA — Sistema de Gestao de Colaboradores",
        st_footer,
    ))

    doc.build(story)
    return buf.getvalue()


def _gerar_zip_fichas_todos() -> bytes:
    """Gera ZIP contendo PDF de ficha de TODOS os funcionários ativos.
    Retorna bytes prontos para st.download_button."""
    import zipfile

    # ── Garante que as colunas novas existem antes de tentar lê-las ──────────
    # _migrar_colunas só é chamada pela aba Funcionários; ao gerar o ZIP direto
    # (sem abrir a aba antes), o banco pode ainda não ter as colunas rg, pis etc.
    # Rodamos a migração aqui de forma silenciosa para garantir consistência.
    try:
        from abas.funcionarios import _migrar_colunas as _mc
        _mc()
    except Exception:
        try:
            # Fallback: tenta importar do caminho alternativo (estrutura flat)
            from funcionarios import _migrar_colunas as _mc2
            _mc2()
        except Exception:
            pass  # Se falhar, o SELECT vai capturar o erro abaixo

    # ── SELECT seguro: usa * e mapeia por nome de coluna ─────────────────────
    # Assim, mesmo que alguma coluna não exista (banco antigo sem migração),
    # o dados.get() retornará None em vez de quebrar.
    with get_connection() as conn:
        # Verifica quais colunas existem de fato antes do SELECT
        _cols_existentes = {
            row[1] for row in
            conn.execute("PRAGMA table_info(funcionarios)").fetchall()
        }
        # Monta SELECT apenas com colunas que existem
        _colunas_base = [
            "nome", "matricula", "funcao", "turno", "equipe", "tipo_escala",
            "cpf", "telefone", "data_admissao", "data_demissao",
            "salario_base", "contratado_proprietario",
            "tipo_contrato", "data_fim_experiencia", "status",
        ]
        _colunas_novas = [
            "rg", "rg_uf", "titulo_eleitor", "zona_eleitoral", "secao_eleitoral",
            "grau_instrucao", "estado_civil",
            "ctps", "ctps_serie", "ctps_uf", "pis",
            "endereco", "agente_nocivo", "agente_nocivo_qual",
            "reside_propriedade", "horario_trabalho",
            "sindicato", "dependentes_salario_familia", "tipo_salario",
        ]
        _sel = ", ".join(
            c for c in (_colunas_base + _colunas_novas)
            if c in _cols_existentes
        )
        cursor = conn.execute(
            f"SELECT {_sel} FROM funcionarios "
            "WHERE TRIM(LOWER(COALESCE(status,''))) = 'ativo' "
            "ORDER BY nome ASC"
        )
        col_names = [d[0] for d in cursor.description]
        rows = cursor.fetchall()

    buf_zip = io.BytesIO()
    with zipfile.ZipFile(buf_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for raw_row in rows:
            dados = dict(zip(col_names, raw_row))
            try:
                pdf_bytes = _gerar_pdf_ficha_funcionario(dados)
                nome_safe = re.sub(r"[^\w\s-]", "", dados.get("nome", "funcionario"))
                nome_safe = nome_safe.strip().replace(" ", "_")[:60] or "funcionario"
                zf.writestr(f"Ficha_{nome_safe}.pdf", pdf_bytes)
            except Exception:
                continue

    buf_zip.seek(0)
    return buf_zip.read()


