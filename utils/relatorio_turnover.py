# -*- coding: utf-8 -*-
"""
relatorio_turnover.py
=====================
Relatório de Turnover — Sistema Kitagawa.

Análise histórica de desligamentos com:
  • Taxa de turnover mensal e trimestral
  • Distribuição por motivo de saída, equipe e função
  • Tempo médio de permanência antes do desligamento
  • Custo estimado de reposição
  • Exportação Excel (planilha formatada) e PDF (FPDF2)

Fonte de dados
--------------
Tabela ``funcionarios`` — funcionários com ``status = 'DEMITIDO'`` e
``data_demissao`` preenchida. A coluna ``motivo_saida`` é adicionada
via :func:`garantir_coluna_motivo_saida` (migration idempotente).

Uso mínimo
----------
    from relatorio_turnover import aba_turnover
    aba_turnover()
"""
from __future__ import annotations

import io
import logging
import math
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

# Cálculos extraídos para turnover_calculos.py
try:
    # Estrutura real: utils/turnover_calculos.py (mesmo pacote)
    from utils.turnover_calculos import (
        garantir_coluna_motivo_saida, calcular_headcount_mensal,
        calcular_distribuicao_motivos, calcular_por_equipe,
        calcular_por_funcao, calcular_kpis,
    )
except ImportError:
    # Fallback flat (testes)
    from turnover_calculos import (
        garantir_coluna_motivo_saida, calcular_headcount_mensal,
        calcular_distribuicao_motivos, calcular_por_equipe,
        calcular_por_funcao, calcular_kpis,
    )

from utils.db import get_connection
from utils.download_utils import download_button as _dl_button

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────────────────────────────────────

MOTIVOS_SAIDA = [
    "Sem Justa Causa",
    "Pedido de Demissão",
    "Justa Causa",
    "Acordo Mútuo",
    "Culpa Recíproca",
    "Aposentadoria",
    "Falecimento",
    "Término de Contrato",
    "Outro",
]

_MESES_PT = [
    "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
    "Jul", "Ago", "Set", "Out", "Nov", "Dez",
]

# Custo de reposição estimado como múltiplo do salário mensal (referência SHRM)
_FATOR_CUSTO_REPOSICAO = 1.5

# ─────────────────────────────────────────────────────────────────────────────
# MIGRATION — coluna motivo_saida
# ─────────────────────────────────────────────────────────────────────────────

def garantir_coluna_motivo_saida() -> None:
    """
    Adiciona ``motivo_saida TEXT DEFAULT ''`` à tabela ``funcionarios``
    se ainda não existir. Idempotente — seguro chamar múltiplas vezes.
    """
    try:
        with get_connection() as conn:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
            if "motivo_saida" not in cols:
                conn.execute(
                    "ALTER TABLE funcionarios ADD COLUMN motivo_saida TEXT DEFAULT ''"
                )
                logger.info("✓ Coluna 'motivo_saida' adicionada em funcionarios.")
    except Exception as e:
        logger.warning("garantir_coluna_motivo_saida: %s", e)


# Executa ao importar — garante que a coluna existe sem depender de app.py
try:
    garantir_coluna_motivo_saida()
except Exception:
    pass


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _coletar_todos_funcionarios() -> pd.DataFrame:
    """
    Retorna todos os funcionários (ativos + demitidos) com as colunas
    necessárias para os cálculos de turnover.
    Colunas garantidas: nome, status, equipe, funcao, salario_base,
    data_admissao, data_demissao, motivo_saida.
    """
    try:
        with get_connection() as conn:
            cols_db = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
            motivo_col = "motivo_saida" if "motivo_saida" in cols_db else "'' AS motivo_saida"
            df = pd.read_sql(
                f"""
                SELECT
                    nome,
                    COALESCE(TRIM(status), 'Ativo')           AS status,
                    COALESCE(TRIM(equipe), 'Sem equipe')      AS equipe,
                    COALESCE(TRIM(funcao), 'Não informado')   AS funcao,
                    COALESCE(salario_base, 0.0)               AS salario_base,
                    data_admissao,
                    data_demissao,
                    {motivo_col}
                FROM funcionarios
                ORDER BY nome
                """,
                conn,
            )
        return df
    except Exception as e:
        logger.error("_coletar_todos_funcionarios: %s", e)
        return pd.DataFrame()


def _coletar_demitidos(ano: Optional[int] = None) -> pd.DataFrame:
    """
    Retorna apenas funcionários demitidos com ``data_demissao`` válida.
    Se ``ano`` for fornecido, filtra pelo ano de demissão.
    """
    df = _coletar_todos_funcionarios()
    if df.empty:
        return df

    # Filtra demitidos
    mask_status = df["status"].str.upper().str.strip().isin({"DEMITIDO", "INATIVO"})
    df = df[mask_status].copy()

    # Converte datas
    df["data_demissao"] = pd.to_datetime(df["data_demissao"], errors="coerce")
    df["data_admissao"] = pd.to_datetime(df["data_admissao"], errors="coerce")

    # Descarta sem data_demissao
    df = df[df["data_demissao"].notna()].copy()

    if ano:
        df = df[df["data_demissao"].dt.year == ano].copy()

    # Campos derivados
    df["ano_demissao"] = df["data_demissao"].dt.year
    df["mes_demissao"] = df["data_demissao"].dt.month
    df["ano_mes"]      = df["data_demissao"].dt.to_period("M")

    df["motivo_saida"] = (
        df["motivo_saida"].fillna("").str.strip()
        .replace("", "Não informado")
    )

    # Tempo de permanência em meses
    def _meses_empresa(row) -> float:
        if pd.isna(row["data_admissao"]) or pd.isna(row["data_demissao"]):
            return float("nan")
        delta = row["data_demissao"] - row["data_admissao"]
        return max(0.0, delta.days / 30.44)

    df["meses_empresa"] = df.apply(_meses_empresa, axis=1)

    return df.sort_values("data_demissao", ascending=False).reset_index(drop=True)


# ─────────────────────────────────────────────────────────────────────────────
# CÁLCULOS DE TURNOVER
# ─────────────────────────────────────────────────────────────────────────────

def calcular_headcount_mensal(df_todos: pd.DataFrame, ano: int) -> pd.DataFrame:
    """
    Reconstrói o headcount ativo mês a mês ao longo de ``ano``.

    Para cada mês M:
      • Ativos no início de M = funcionários admitidos antes de M
        e ainda não demitidos (ou demitidos depois de M).
      • Admitidos em M = data_admissao no mês M.
      • Desligados em M = data_demissao no mês M, entre demitidos/inativos.

    Retorna DataFrame com colunas:
        mes, mes_label, ativos_inicio, admitidos, desligados, taxa_turnover
    """
    df = df_todos.copy()
    if df.empty:
        return pd.DataFrame([{
            "mes": m, "mes_label": _MESES_PT[m - 1],
            "ativos_inicio": 0, "admitidos": 0,
            "desligados": 0, "taxa_turnover": 0.0,
        } for m in range(1, 13)])

    df["data_admissao"] = pd.to_datetime(df["data_admissao"], errors="coerce")
    df["data_demissao"] = pd.to_datetime(df["data_demissao"], errors="coerce")
    mask_dem = df["status"].str.upper().str.strip().isin({"DEMITIDO", "INATIVO"})

    rows = []
    for mes in range(1, 13):
        inicio = pd.Timestamp(year=ano, month=mes, day=1)
        if mes == 12:
            fim = pd.Timestamp(year=ano + 1, month=1, day=1)
        else:
            fim = pd.Timestamp(year=ano, month=mes + 1, day=1)

        # Ativos no início do mês
        adm_antes = df["data_admissao"] < inicio
        dem_depois = (
            df["data_demissao"].isna() |
            (df["data_demissao"] >= inicio)
        )
        ativos_inicio = int((adm_antes & dem_depois).sum())

        # Admitidos neste mês
        admitidos = int(
            ((df["data_admissao"] >= inicio) & (df["data_admissao"] < fim)).sum()
        )

        # Desligados neste mês (somente demitidos)
        desligados = int(
            (mask_dem & (df["data_demissao"] >= inicio) & (df["data_demissao"] < fim)).sum()
        )

        # Taxa de turnover: desligados / média do período * 100
        media_headcount = ativos_inicio + admitidos / 2
        taxa = round(desligados / media_headcount * 100, 2) if media_headcount > 0 else 0.0

        rows.append({
            "mes":          mes,
            "mes_label":    _MESES_PT[mes - 1],
            "ativos_inicio": ativos_inicio,
            "admitidos":    admitidos,
            "desligados":   desligados,
            "taxa_turnover": taxa,
        })

    return pd.DataFrame(rows)


def calcular_distribuicao_motivos(df_demitidos: pd.DataFrame) -> pd.DataFrame:
    """
    Agrupa desligamentos por ``motivo_saida`` com contagem e percentual.
    """
    if df_demitidos.empty:
        return pd.DataFrame(columns=["motivo", "total", "percentual"])
    total = len(df_demitidos)
    resumo = (
        df_demitidos.groupby("motivo_saida")
        .size()
        .reset_index(name="total")
        .rename(columns={"motivo_saida": "motivo"})
        .sort_values("total", ascending=False)
    )
    resumo["percentual"] = (resumo["total"] / total * 100).round(1)
    return resumo


def calcular_por_equipe(df_demitidos: pd.DataFrame) -> pd.DataFrame:
    if df_demitidos.empty:
        return pd.DataFrame()
    return (
        df_demitidos.groupby("equipe")
        .agg(
            desligamentos=("nome", "count"),
            tempo_medio_meses=("meses_empresa", "mean"),
            custo_estimado=("salario_base", lambda s: (s * _FATOR_CUSTO_REPOSICAO).sum()),
        )
        .reset_index()
        .sort_values("desligamentos", ascending=False)
    )


def calcular_por_funcao(df_demitidos: pd.DataFrame) -> pd.DataFrame:
    if df_demitidos.empty:
        return pd.DataFrame()
    return (
        df_demitidos.groupby("funcao")
        .agg(desligamentos=("nome", "count"))
        .reset_index()
        .sort_values("desligamentos", ascending=False)
    )


def calcular_kpis(df_demitidos: pd.DataFrame, df_headcount: pd.DataFrame) -> dict:
    """
    Retorna dict com os KPIs principais do período.
    """
    total_desligados = len(df_demitidos)
    taxa_anual = df_headcount["taxa_turnover"].sum()  # somatório mensal ≈ taxa anual

    meses_media = df_demitidos["meses_empresa"].dropna() \
        if not df_demitidos.empty and "meses_empresa" in df_demitidos.columns \
        else pd.Series(dtype=float)
    tempo_medio = round(meses_media.mean(), 1) if not meses_media.empty else 0.0

    custo_total = (
        (df_demitidos["salario_base"] * _FATOR_CUSTO_REPOSICAO).sum()
        if not df_demitidos.empty else 0.0
    )

    # Mês com mais desligamentos
    pico = df_headcount.loc[df_headcount["desligados"].idxmax()] \
        if not df_headcount.empty and df_headcount["desligados"].max() > 0 \
        else None

    # Motivo mais frequente
    motivos = calcular_distribuicao_motivos(df_demitidos)
    motivo_top = motivos.iloc[0]["motivo"] if not motivos.empty else "N/A"

    return {
        "total_desligados":  total_desligados,
        "taxa_anual":        round(taxa_anual, 1),
        "tempo_medio_meses": tempo_medio,
        "custo_estimado":    round(custo_total, 2),
        "pico_mes":          pico["mes_label"] if pico is not None else "N/A",
        "pico_desligados":   int(pico["desligados"]) if pico is not None else 0,
        "motivo_top":        motivo_top,
    }


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS DE FORMATAÇÃO
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_meses(m: float) -> str:
    if math.isnan(m):
        return "N/A"
    anos = int(m // 12)
    meses = int(m % 12)
    partes = []
    if anos:
        partes.append(f"{anos} ano{'s' if anos > 1 else ''}")
    if meses or not anos:
        partes.append(f"{meses} mes" if meses == 1 else f"{meses} meses")
    return " e ".join(partes)


# ─────────────────────────────────────────────────────────────────────────────
# EXPORTAÇÃO EXCEL
# ─────────────────────────────────────────────────────────────────────────────

def exportar_excel(
    df_demitidos: pd.DataFrame,
    df_headcount: pd.DataFrame,
    df_motivos: pd.DataFrame,
    df_equipe: pd.DataFrame,
    kpis: dict,
    ano: int,
) -> bytes:
    """
    Gera workbook Excel com quatro abas:
      • Turnover Mensal  — headcount + taxa mês a mês
      • Motivos de Saída — distribuição por motivo
      • Por Equipe       — desligamentos e custo por equipe
      • Registros        — listagem individual de demissões
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.chart import BarChart, LineChart, Reference

    wb = Workbook()
    AZUL_ESC  = "1B3A6B"
    AZUL_MED  = "2E5FA3"
    CINZA_CLR = "F5F5F5"

    thin  = Side(style="thin", color="B0BEC5")
    borda = Border(left=thin, right=thin, top=thin, bottom=thin)

    def _cab(ws, titulo: str, n_cols: int, cor: str = AZUL_ESC) -> None:
        lc = get_column_letter(max(n_cols, 1))
        ws.merge_cells(f"A1:{lc}1")
        c = ws["A1"]
        c.value     = titulo
        c.font      = Font(name="Arial", bold=True, size=12, color="FFFFFF")
        c.fill      = PatternFill("solid", fgColor=cor)
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 26

    def _hdr(ws, row: int, cols: list) -> None:
        for ci, txt in enumerate(cols, 1):
            c = ws.cell(row=row, column=ci, value=txt)
            c.font      = Font(name="Arial", bold=True, size=9, color="FFFFFF")
            c.fill      = PatternFill("solid", fgColor=AZUL_MED)
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border    = borda
        ws.row_dimensions[row].height = 20

    def _linha(ws, row: int, vals: list, alt: bool = False) -> None:
        for ci, v in enumerate(vals, 1):
            c = ws.cell(row=row, column=ci, value=v)
            c.font      = Font(name="Arial", size=9)
            c.alignment = Alignment(horizontal="center" if ci > 1 else "left",
                                    vertical="center")
            c.border    = borda
            if alt:
                c.fill = PatternFill("solid", fgColor=CINZA_CLR)
        ws.row_dimensions[row].height = 15

    # ── Aba 1: Turnover Mensal ────────────────────────────────────────────────
    ws1 = wb.active
    ws1.title = "Turnover Mensal"
    cols1 = ["Mês", "Ativos (início)", "Admitidos", "Desligados", "Taxa Turnover (%)"]
    _cab(ws1, f"TURNOVER MENSAL — {ano}", len(cols1))
    _hdr(ws1, 2, cols1)

    for ri, (_, row) in enumerate(df_headcount.iterrows(), 3):
        taxa_str = f"{row['taxa_turnover']:.2f}%"
        _linha(ws1, ri, [
            row["mes_label"], row["ativos_inicio"],
            row["admitidos"], row["desligados"], taxa_str,
        ], alt=(ri % 2 == 0))
        ws1.row_dimensions[ri].height = 15

    # Linha de total/média
    ri_tot = 3 + len(df_headcount)
    tot = ws1.cell(row=ri_tot, column=1, value="TOTAL / MÉDIA")
    tot.font = Font(name="Arial", bold=True, size=9)
    tot.fill = PatternFill("solid", fgColor="E3EAF5")
    for ci, val in enumerate([
        df_headcount["ativos_inicio"].mean(),
        df_headcount["admitidos"].sum(),
        df_headcount["desligados"].sum(),
        f"{df_headcount['taxa_turnover'].sum():.2f}%",
    ], 2):
        c = ws1.cell(row=ri_tot, column=ci, value=val)
        c.font   = Font(name="Arial", bold=True, size=9)
        c.fill   = PatternFill("solid", fgColor="E3EAF5")
        c.border = borda
        c.alignment = Alignment(horizontal="center", vertical="center")

    for ci, w in zip(range(1, 6), [14, 16, 13, 13, 18]):
        ws1.column_dimensions[get_column_letter(ci)].width = w

    # Gráfico de linha — taxa mensal
    if df_headcount["desligados"].sum() > 0:
        chart = LineChart()
        chart.title  = f"Taxa de Turnover Mensal — {ano}"
        chart.style  = 10
        chart.width  = 20
        chart.height = 12
        n_data = len(df_headcount) + 1
        taxa_ref = Reference(ws1, min_col=5, min_row=2, max_row=n_data)
        chart.add_data(taxa_ref, titles_from_data=True)
        cats = Reference(ws1, min_col=1, min_row=3, max_row=n_data)
        chart.set_categories(cats)
        chart.series[0].graphicalProperties.line.solidFill = "2E5FA3"
        chart.series[0].graphicalProperties.line.width     = 20000
        ws1.add_chart(chart, "G3")

    # ── Aba 2: Motivos ────────────────────────────────────────────────────────
    ws2 = wb.create_sheet("Motivos de Saída")
    cols2 = ["Motivo", "Desligamentos", "Percentual (%)"]
    _cab(ws2, f"DISTRIBUIÇÃO POR MOTIVO DE SAÍDA — {ano}", len(cols2))
    _hdr(ws2, 2, cols2)

    for ri, (_, row) in enumerate(df_motivos.iterrows(), 3):
        _linha(ws2, ri, [
            row["motivo"], row["total"], f"{row['percentual']:.1f}%",
        ], alt=(ri % 2 == 0))

    for ci, w in zip(range(1, 4), [28, 15, 15]):
        ws2.column_dimensions[get_column_letter(ci)].width = w

    # Gráfico de barras — motivos
    if not df_motivos.empty:
        chart2 = BarChart()
        chart2.type    = "bar"
        chart2.title   = "Desligamentos por Motivo"
        chart2.style   = 10
        chart2.width   = 18
        chart2.height  = max(8.0, min(len(df_motivos) * 1.2, 14.0))
        n2 = len(df_motivos) + 1
        ref2 = Reference(ws2, min_col=2, min_row=2, max_row=n2)
        chart2.add_data(ref2, titles_from_data=True)
        cats2 = Reference(ws2, min_col=1, min_row=3, max_row=n2)
        chart2.set_categories(cats2)
        chart2.series[0].graphicalProperties.solidFill = "2E5FA3"
        ws2.add_chart(chart2, "E3")

    # ── Aba 3: Por Equipe ─────────────────────────────────────────────────────
    ws3 = wb.create_sheet("Por Equipe")
    cols3 = ["Equipe", "Desligamentos", "Tempo Médio (meses)", "Custo Estimado (R$)"]
    _cab(ws3, f"DESLIGAMENTOS POR EQUIPE — {ano}", len(cols3))
    _hdr(ws3, 2, cols3)

    for ri, (_, row) in enumerate(df_equipe.iterrows(), 3):
        tm = round(float(row["tempo_medio_meses"]), 1) if not math.isnan(float(row["tempo_medio_meses"])) else "N/A"
        _linha(ws3, ri, [
            row["equipe"], int(row["desligamentos"]),
            tm, round(float(row["custo_estimado"]), 2),
        ], alt=(ri % 2 == 0))

    for ci, w in zip(range(1, 5), [22, 15, 20, 20]):
        ws3.column_dimensions[get_column_letter(ci)].width = w

    # ── Aba 4: Registros individuais ──────────────────────────────────────────
    ws4 = wb.create_sheet("Registros")
    cols4 = ["Nome", "Equipe", "Função", "Admissão", "Demissão",
             "Meses na Empresa", "Motivo", "Salário Base (R$)"]
    _cab(ws4, f"REGISTROS DE DESLIGAMENTO — {ano}", len(cols4))
    _hdr(ws4, 2, cols4)

    for ri, (_, row) in enumerate(df_demitidos.iterrows(), 3):
        adm = row["data_admissao"].strftime("%d/%m/%Y") if pd.notna(row["data_admissao"]) else "N/A"
        dem = row["data_demissao"].strftime("%d/%m/%Y") if pd.notna(row["data_demissao"]) else "N/A"
        meses = round(float(row["meses_empresa"]), 1) if not math.isnan(float(row.get("meses_empresa", float("nan")))) else "N/A"
        _linha(ws4, ri, [
            row["nome"], row["equipe"], row["funcao"],
            adm, dem, meses, row["motivo_saida"],
            round(float(row["salario_base"]), 2),
        ], alt=(ri % 2 == 0))

    for ci, w in zip(range(1, 9), [28, 16, 18, 12, 12, 16, 22, 18]):
        ws4.column_dimensions[get_column_letter(ci)].width = w

    ws4.freeze_panes = "A3"
    ws4.auto_filter.ref = f"A2:{get_column_letter(len(cols4))}2"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# EXPORTAÇÃO PDF
# ─────────────────────────────────────────────────────────────────────────────

def exportar_pdf(
    df_demitidos: pd.DataFrame,
    df_headcount: pd.DataFrame,
    df_motivos: pd.DataFrame,
    kpis: dict,
    ano: int,
) -> bytes:
    """Gera PDF do relatório de turnover via FPDF2."""
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("fpdf2 não instalado. Execute: pip install fpdf2")

    def _safe(s: str) -> str:
        """Remove chars fora de latin-1 (U+00FF) — limite do Helvetica."""
        return "".join(c if ord(c) <= 255 else "-" for c in str(s))

    class _PDF(FPDF):
        def header(self):
            self.set_fill_color(27, 58, 107)
            self.rect(0, 0, 210, 18, "F")
            self.set_font("Helvetica", "B", 12)
            self.set_text_color(255, 255, 255)
            self.set_y(4)
            self.cell(0, 10, f"RELATORIO DE TURNOVER - {ano} - SISTEMA KITAGAWA",
                      align="C")
            self.set_text_color(0, 0, 0)
            self.ln(14)

        def footer(self):
            self.set_y(-12)
            self.set_font("Helvetica", "", 7)
            self.set_text_color(120, 120, 120)
            self.cell(0, 6,
                f"Gerado em {date.today().strftime('%d/%m/%Y')} - pag. {self.page_no()}",
                align="C")

    pdf = _PDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    def _sec(titulo: str) -> None:
        pdf.set_fill_color(46, 95, 163)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 7, _safe(f"  {titulo}"), ln=True, fill=True)
        pdf.set_text_color(0, 0, 0)
        pdf.ln(1)

    def _kpi_row(label: str, val: str) -> None:
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(70, 6, _safe(label + ":"), border="B")
        pdf.set_font("Helvetica", "", 8)
        pdf.cell(0, 6, _safe(val), border="B", ln=True)

    def _th(txt: str, w: float) -> None:
        pdf.set_fill_color(46, 95, 163)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 7)
        pdf.cell(w, 6, _safe(txt), border=1, align="C", fill=True)

    def _td(txt: str, w: float, bold: bool = False, fill: bool = False) -> None:
        pdf.set_fill_color(245, 245, 245) if fill else pdf.set_fill_color(255, 255, 255)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B" if bold else "", 7)
        pdf.cell(w, 5.5, _safe(str(txt) if txt is not None else "N/A")[:40], border=1, align="C", fill=fill)

    # ── KPIs ─────────────────────────────────────────────────────────────────
    _sec("INDICADORES DO PERÍODO")
    _kpi_row("Total de desligamentos", str(kpis["total_desligados"]))
    _kpi_row("Taxa de turnover (acum.)", f"{kpis['taxa_anual']:.1f}%")
    _kpi_row("Tempo médio de permanência", _fmt_meses(kpis["tempo_medio_meses"]))
    _kpi_row("Custo estimado de reposição", _fmt_brl(kpis["custo_estimado"]))
    _kpi_row("Mês com mais desligamentos", f"{kpis['pico_mes']} ({kpis['pico_desligados']} saídas)")
    _kpi_row("Motivo mais frequente", kpis["motivo_top"])
    pdf.ln(4)

    # ── Turnover mensal ───────────────────────────────────────────────────────
    _sec("TURNOVER MENSAL")
    col_w = [22, 30, 22, 22, 30]
    for txt, w in zip(["Mês", "Ativos (início)", "Admitidos", "Deslig.", "Taxa (%)"], col_w):
        _th(txt, w)
    pdf.ln()

    for i, (_, row) in enumerate(df_headcount.iterrows()):
        alt = i % 2 == 1
        _td(row["mes_label"],       col_w[0], fill=alt)
        _td(str(row["ativos_inicio"]), col_w[1], fill=alt)
        _td(str(row["admitidos"]),  col_w[2], fill=alt)
        _td(str(row["desligados"]), col_w[3], fill=alt)
        _td(f"{row['taxa_turnover']:.2f}%", col_w[4],
            bold=(row["taxa_turnover"] >= 5), fill=alt)
        pdf.ln()

    pdf.ln(4)

    # ── Distribuição por motivo ───────────────────────────────────────────────
    _sec("DISTRIBUIÇÃO POR MOTIVO DE SAÍDA")
    mot_w = [80, 30, 30]
    for txt, w in zip(["Motivo", "Total", "Percentual"], mot_w):
        _th(txt, w)
    pdf.ln()

    for i, (_, row) in enumerate(df_motivos.iterrows()):
        alt = i % 2 == 1
        pdf.set_fill_color(245, 245, 245) if alt else pdf.set_fill_color(255, 255, 255)
        pdf.set_font("Helvetica", "", 7)
        pdf.set_text_color(0, 0, 0)
        pdf.cell(mot_w[0], 5.5, _safe(str(row["motivo"]))[:38], border=1, fill=alt)
        pdf.cell(mot_w[1], 5.5, _safe(str(row["total"])), border=1, align="C", fill=alt)
        pdf.cell(mot_w[2], 5.5, f"{row['percentual']:.1f}%", border=1, align="C", fill=alt)
        pdf.ln()

    pdf.ln(4)

    # ── Registros individuais (primeira página: até 25 linhas) ────────────────
    if not df_demitidos.empty:
        pdf.add_page()
        _sec("REGISTROS DE DESLIGAMENTO (detalhado)")
        reg_w = [50, 22, 22, 20, 20, 22]
        for txt, w in zip(["Nome", "Equipe", "Função", "Admissão", "Demissão", "Motivo"], reg_w):
            _th(txt, w)
        pdf.ln()

        for i, (_, row) in enumerate(df_demitidos.head(50).iterrows()):
            if pdf.get_y() > 270:
                pdf.add_page()
                for txt, w in zip(["Nome", "Equipe", "Função", "Admissão", "Demissão", "Motivo"], reg_w):
                    _th(txt, w)
                pdf.ln()
            alt = i % 2 == 1
            pdf.set_fill_color(245, 245, 245) if alt else pdf.set_fill_color(255, 255, 255)
            pdf.set_font("Helvetica", "", 7)
            pdf.set_text_color(0, 0, 0)
            adm = row["data_admissao"].strftime("%d/%m/%Y") if pd.notna(row["data_admissao"]) else "N/A"
            dem = row["data_demissao"].strftime("%d/%m/%Y") if pd.notna(row["data_demissao"]) else "N/A"
            for val, w in zip([
                _safe(str(row["nome"]))[:24],
                _safe(str(row["equipe"]))[:12],
                _safe(str(row["funcao"]))[:12],
                adm, dem,
                _safe(str(row["motivo_saida"]))[:16],
            ], reg_w):
                pdf.cell(w, 5.5, val, border=1, fill=alt)
            pdf.ln()

    return bytes(pdf.output())


# ─────────────────────────────────────────────────────────────────────────────
# UI — ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def _grafico_turnover_mensal(df_hc: pd.DataFrame, ano: int) -> None:
    """Gráfico de barras + linha de taxa de turnover mensal."""
    try:
        import plotly.graph_objects as go
    except ImportError:
        st.info("Instale plotly para visualizar o gráfico: pip install plotly")
        return

    fig = go.Figure()

    # Barras: desligados e admitidos
    fig.add_trace(go.Bar(
        name="Desligados",
        x=df_hc["mes_label"],
        y=df_hc["desligados"],
        marker_color="#C0392B",
        opacity=0.85,
        yaxis="y",
    ))
    fig.add_trace(go.Bar(
        name="Admitidos",
        x=df_hc["mes_label"],
        y=df_hc["admitidos"],
        marker_color="#27AE60",
        opacity=0.65,
        yaxis="y",
    ))
    # Linha: taxa de turnover (eixo secundário)
    fig.add_trace(go.Scatter(
        name="Taxa (%)",
        x=df_hc["mes_label"],
        y=df_hc["taxa_turnover"],
        mode="lines+markers",
        line=dict(color="#2E5FA3", width=2.5),
        marker=dict(size=7, color="#2E5FA3"),
        yaxis="y2",
    ))

    fig.update_layout(
        title=dict(text=f"Movimentação mensal — {ano}", font_size=13, x=0),
        barmode="group",
        xaxis=dict(title="", showgrid=False),
        yaxis=dict(title="Funcionários", showgrid=True,
                   gridcolor="rgba(0,0,0,0.06)"),
        yaxis2=dict(title="Taxa de turnover (%)", overlaying="y", side="right",
                    showgrid=False, tickformat=".1f",
                    ticksuffix="%"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        plot_bgcolor="white",
        paper_bgcolor="rgba(0,0,0,0)",
        height=340,
        margin=dict(l=8, r=8, t=44, b=8),
    )
    st.plotly_chart(fig, use_container_width=True)


def _grafico_motivos(df_mot: pd.DataFrame) -> None:
    """Gráfico de barras horizontal para distribuição por motivo."""
    try:
        import plotly.graph_objects as go
    except ImportError:
        return

    if df_mot.empty:
        st.info("Nenhum desligamento com motivo registrado.")
        return

    cores = ["#2E5FA3", "#C0392B", "#E67E22", "#27AE60", "#8E44AD",
             "#1ABC9C", "#F39C12", "#E74C3C", "#3498DB"]

    fig = go.Figure(go.Bar(
        x=df_mot["total"],
        y=df_mot["motivo"],
        orientation="h",
        marker_color=cores[:len(df_mot)],
        text=[f"{row['total']} ({row['percentual']:.1f}%)"
              for _, row in df_mot.iterrows()],
        textposition="outside",
    ))
    fig.update_layout(
        title=dict(text="Distribuição por motivo de saída", font_size=13, x=0),
        xaxis=dict(title="Desligamentos", showgrid=True, gridcolor="rgba(0,0,0,0.07)"),
        yaxis=dict(autorange="reversed"),
        plot_bgcolor="white",
        paper_bgcolor="rgba(0,0,0,0)",
        height=max(240, len(df_mot) * 42 + 80),
        margin=dict(l=8, r=60, t=44, b=8),
    )
    st.plotly_chart(fig, use_container_width=True)


def _painel_editar_motivo(df_demitidos: pd.DataFrame) -> None:
    """
    Permite ao usuário registrar ou corrigir o motivo de saída de
    demissões que ainda não possuem esse campo preenchido.
    Só aparece quando há registros sem motivo.
    """
    sem_motivo = df_demitidos[
        df_demitidos["motivo_saida"].isin(["Não informado", "", None])
    ]
    if sem_motivo.empty:
        return

    with st.expander(
        f"✏️ {len(sem_motivo)} desligamento(s) sem motivo registrado — clique para preencher",
        expanded=False,
    ):
        st.caption(
            "Preencher o motivo de saída melhora a análise de turnover "
            "e permite identificar padrões de desligamento."
        )
        nome_sel = st.selectbox(
            "Funcionário", sem_motivo["nome"].tolist(), key="tv_ed_nome"
        )
        motivo_novo = st.selectbox(
            "Motivo de saída", MOTIVOS_SAIDA, key="tv_ed_motivo"
        )
        if st.button("💾 Salvar motivo", key="tv_ed_salvar", type="primary"):
            try:
                with get_connection() as conn:
                    conn.execute(
                        "UPDATE funcionarios SET motivo_saida = ? WHERE nome = ?",
                        (motivo_novo, nome_sel),
                    )
                st.success(f"✅ Motivo registrado para **{nome_sel}**: {motivo_novo}")
                st.rerun()
            except Exception as e:
                st.error(f"Falha ao salvar: {e}")


def aba_turnover() -> None:
    """Aba principal de Relatório de Turnover — ponto de entrada do app."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao

    cabecalho_pagina(
        "Turnover",
        subtitulo=(
            "Análise histórica de desligamentos: taxa mensal, distribuição "
            "por motivo, equipe e tempo de permanência."
        ),
        icone="📉",
    )

    # ── Filtros ───────────────────────────────────────────────────────────────
    hoje = date.today()
    anos_disp = list(range(hoje.year, 2019, -1))
    col_a, col_e, col_q = st.columns([1, 2, 1])

    with col_a:
        ano_sel = st.selectbox("Ano", anos_disp, key="tv_ano")
    with col_e:
        df_todos = _coletar_todos_funcionarios()
        equipes_disp = ["Todas"] + sorted(
            df_todos["equipe"].dropna().unique().tolist()
        ) if not df_todos.empty else ["Todas"]
        equipe_sel = st.selectbox("Equipe", equipes_disp, key="tv_equipe")
    with col_q:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        gerar = st.button("🔍 Gerar", type="primary", use_container_width=True, key="tv_gerar")

    # Cache leve em session_state para evitar recálculo a cada interação
    chave = f"tv_{ano_sel}_{equipe_sel}"
    if gerar or chave not in st.session_state:
        with st.spinner("Calculando turnover..."):
            df_dem = _coletar_demitidos(ano=ano_sel)
            if equipe_sel != "Todas" and not df_dem.empty:
                df_dem = df_dem[df_dem["equipe"] == equipe_sel].copy()

            df_hc  = calcular_headcount_mensal(
                df_todos if equipe_sel == "Todas" else
                df_todos[df_todos["equipe"] == equipe_sel].copy(),
                ano_sel,
            )
            df_mot  = calcular_distribuicao_motivos(df_dem)
            df_eq   = calcular_por_equipe(df_dem)
            df_fnc  = calcular_por_funcao(df_dem)
            kpis    = calcular_kpis(df_dem, df_hc)

            st.session_state[chave] = {
                "df_dem": df_dem, "df_hc": df_hc,
                "df_mot": df_mot, "df_eq": df_eq,
                "df_fnc": df_fnc, "kpis": kpis,
            }

    dados = st.session_state.get(chave)
    if not dados:
        st.info("Defina os filtros e clique em **🔍 Gerar**.")
        return

    df_dem = dados["df_dem"]
    df_hc  = dados["df_hc"]
    df_mot = dados["df_mot"]
    df_eq  = dados["df_eq"]
    df_fnc = dados["df_fnc"]
    kpis   = dados["kpis"]

    if df_dem.empty and df_hc["desligados"].sum() == 0:
        st.info(f"Nenhum desligamento registrado em {ano_sel}" +
                (f" para a equipe {equipe_sel}." if equipe_sel != "Todas" else "."))
        return

    # ── KPIs ──────────────────────────────────────────────────────────────────
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("👥 Desligamentos",        kpis["total_desligados"])
    k2.metric("📊 Turnover acum.",       f"{kpis['taxa_anual']:.1f}%",
              delta="acima do ideal" if kpis["taxa_anual"] > 15 else "dentro do esperado",
              delta_color="inverse" if kpis["taxa_anual"] > 15 else "normal")
    k3.metric("⏱️ Tempo médio",          _fmt_meses(kpis["tempo_medio_meses"]))
    k4.metric("💰 Custo reposição est.", _fmt_brl(kpis["custo_estimado"]),
              help=f"Estimativa: {_FATOR_CUSTO_REPOSICAO}× salário mensal por desligamento (referência SHRM)")
    k5.metric("📅 Pico de saídas",
              f"{kpis['pico_mes']} ({kpis['pico_desligados']})")

    st.divider()

    # ── Tabs ──────────────────────────────────────────────────────────────────
    tab_mensal, tab_distrib, tab_tempo, tab_lista = st.tabs([
        "📈 Evolução mensal",
        "🍕 Distribuição",
        "⏱️ Tempo de casa",
        "📋 Registros",
    ])

    # ── Tab 1: Evolução mensal ────────────────────────────────────────────────
    with tab_mensal:
        _grafico_turnover_mensal(df_hc, ano_sel)

        df_hc_exib = df_hc.copy()
        df_hc_exib["taxa_turnover"] = df_hc_exib["taxa_turnover"].apply(
            lambda v: f"{v:.2f}%"
        )
        df_hc_exib.columns = [
            "Mês", "Rótulo", "Ativos (início)", "Admitidos",
            "Desligados", "Taxa Turnover",
        ]
        st.dataframe(
            df_hc_exib[["Rótulo", "Ativos (início)", "Admitidos",
                         "Desligados", "Taxa Turnover"]].rename(
                columns={"Rótulo": "Mês"}
            ), use_container_width=True,
            hide_index=True,
        )

    # ── Tab 2: Distribuição ───────────────────────────────────────────────────
    with tab_distrib:
        sub1, sub2 = st.columns([1, 1])

        with sub1:
            st.markdown("##### Por motivo de saída")
            _grafico_motivos(df_mot)

        with sub2:
            st.markdown("##### Por equipe")
            if not df_eq.empty:
                df_eq_exib = df_eq.copy()
                df_eq_exib["tempo_medio_meses"] = df_eq_exib["tempo_medio_meses"].apply(
                    lambda m: _fmt_meses(m) if not math.isnan(m) else "N/A"
                )
                df_eq_exib["custo_estimado"] = df_eq_exib["custo_estimado"].apply(_fmt_brl)
                df_eq_exib.columns = [
                    "Equipe", "Desligamentos", "Tempo Médio", "Custo Est."
                ]
                st.dataframe(df_eq_exib, use_container_width=True, hide_index=True)

            st.markdown("##### Por função")
            if not df_fnc.empty:
                st.dataframe(
                    df_fnc.rename(columns={"funcao": "Função", "desligamentos": "Desligamentos"}), use_container_width=True, hide_index=True,
                )

        _painel_editar_motivo(df_dem)

    # ── Tab 3: Tempo de casa ──────────────────────────────────────────────────
    with tab_tempo:
        validos = df_dem["meses_empresa"].dropna()
        if validos.empty:
            st.info("Datas de admissão não disponíveis para calcular tempo de permanência.")
        else:
            try:
                import plotly.graph_objects as go

                fig_hist = go.Figure(go.Histogram(
                    x=validos,
                    nbinsx=12,
                    marker_color="#2E5FA3",
                    opacity=0.8,
                    name="Desligamentos",
                ))
                fig_hist.update_layout(
                    title=dict(text="Distribuição do tempo de permanência (meses)", font_size=13, x=0),
                    xaxis=dict(title="Meses na empresa"),
                    yaxis=dict(title="Quantidade"),
                    plot_bgcolor="white",
                    paper_bgcolor="rgba(0,0,0,0)",
                    height=300,
                    margin=dict(l=8, r=8, t=44, b=8),
                )
                st.plotly_chart(fig_hist, use_container_width=True)
            except ImportError:
                pass

            t1, t2, t3, t4 = st.columns(4)
            t1.metric("Média",   _fmt_meses(validos.mean()))
            t2.metric("Mediana", _fmt_meses(validos.median()))
            t3.metric("Mínimo",  _fmt_meses(validos.min()))
            t4.metric("Máximo",  _fmt_meses(validos.max()))

            # Faixas de tempo
            st.markdown("##### Faixas de permanência")
            faixas = [
                ("Menos de 3 meses",  validos[validos < 3]),
                ("3 a 6 meses",       validos[(validos >= 3)  & (validos < 6)]),
                ("6 a 12 meses",      validos[(validos >= 6)  & (validos < 12)]),
                ("1 a 2 anos",        validos[(validos >= 12) & (validos < 24)]),
                ("Mais de 2 anos",    validos[validos >= 24]),
            ]
            total_v = len(validos)
            rows_fx = []
            for label, grupo in faixas:
                rows_fx.append({
                    "Faixa":       label,
                    "Quantidade":  len(grupo),
                    "Percentual":  f"{len(grupo)/total_v*100:.1f}%" if total_v else "0%",
                })
            st.dataframe(pd.DataFrame(rows_fx), use_container_width=True, hide_index=True)

    # ── Tab 4: Registros individuais ──────────────────────────────────────────
    with tab_lista:
        if df_dem.empty:
            st.info("Nenhum desligamento no período selecionado.")
        else:
            # Filtro rápido por motivo
            motivos_filtro = ["Todos"] + sorted(df_dem["motivo_saida"].unique().tolist())
            motivo_f = st.selectbox("Filtrar por motivo", motivos_filtro, key="tv_lst_mot")
            df_lst = df_dem if motivo_f == "Todos" else df_dem[df_dem["motivo_saida"] == motivo_f]

            df_exib = df_lst[["nome", "equipe", "funcao",
                               "data_admissao", "data_demissao",
                               "meses_empresa", "motivo_saida", "salario_base"]].copy()
            df_exib["data_admissao"] = df_exib["data_admissao"].dt.strftime("%d/%m/%Y")
            df_exib["data_demissao"] = df_exib["data_demissao"].dt.strftime("%d/%m/%Y")
            df_exib["meses_empresa"] = df_exib["meses_empresa"].apply(
                lambda m: _fmt_meses(m) if not math.isnan(float(m)) else "N/A"
            )
            df_exib["salario_base"]  = df_exib["salario_base"].apply(_fmt_brl)
            df_exib.columns = [
                "Nome", "Equipe", "Função", "Admissão", "Demissão",
                "Tempo na empresa", "Motivo", "Salário",
            ]
            st.dataframe(df_exib, use_container_width=True, hide_index=True)
            st.caption(f"{len(df_lst)} registro(s) exibido(s)")

    st.divider()

    # ── Exportações ───────────────────────────────────────────────────────────
    col_xl, col_pdf = st.columns(2)

    with col_xl:
        try:
            xlsx = exportar_excel(df_dem, df_hc, df_mot, df_eq, kpis, ano_sel)
            _dl_button(
                "📥 Exportar Excel",
                data=xlsx,
                file_name=f"turnover_{ano_sel}"
                          + (f"_{equipe_sel}" if equipe_sel != "Todas" else "")
                          + ".xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="tv_dl_xlsx", use_container_width=True,
            )
        except Exception as e:
            st.warning(f"Excel indisponível: {e}")

    with col_pdf:
        try:
            pdf_bytes = exportar_pdf(df_dem, df_hc, df_mot, kpis, ano_sel)
            _dl_button(
                "📄 Exportar PDF",
                data=pdf_bytes,
                file_name=f"turnover_{ano_sel}"
                          + (f"_{equipe_sel}" if equipe_sel != "Todas" else "")
                          + ".pdf",
                mime="application/pdf",
                key="tv_dl_pdf", use_container_width=True,
            )
        except Exception as e:
            st.warning(f"PDF indisponível: {e}")
