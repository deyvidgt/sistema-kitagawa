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
    try:
        from utils.excel_helpers import inserir_logo
    except ImportError:
        from excel_helpers import inserir_logo
    inserir_logo(ws1, "A1", size=24)   # só na 1ª aba — evita repetir a logo 4x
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
            try:
                from utils.pdf_base import inserir_logo as _inserir_logo
            except ImportError:
                from pdf_base import inserir_logo as _inserir_logo
            _inserir_logo(self, x=6, y=3, w=12)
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
# UI — Fachadas (implementação em relatorio_turnover_ui.py)
# ─────────────────────────────────────────────────────────────────────────────

def _grafico_turnover_mensal(df_hc: pd.DataFrame, ano: int) -> None:
    """Facade → relatorio_turnover_ui._grafico_turnover_mensal."""
    try:
        from utils.relatorio_turnover_ui import _grafico_turnover_mensal as _fn
    except ImportError:
        from relatorio_turnover_ui import _grafico_turnover_mensal as _fn
    _fn(df_hc, ano)


def _grafico_motivos(df_mot: pd.DataFrame) -> None:
    """Facade → relatorio_turnover_ui._grafico_motivos."""
    try:
        from utils.relatorio_turnover_ui import _grafico_motivos as _fn
    except ImportError:
        from relatorio_turnover_ui import _grafico_motivos as _fn
    _fn(df_mot)


def _painel_editar_motivo(df_demitidos: pd.DataFrame) -> None:
    """Facade → relatorio_turnover_ui._painel_editar_motivo."""
    try:
        from utils.relatorio_turnover_ui import _painel_editar_motivo as _fn
    except ImportError:
        from relatorio_turnover_ui import _painel_editar_motivo as _fn
    _fn(df_demitidos)


def aba_turnover() -> None:
    """Facade → relatorio_turnover_ui.aba_turnover."""
    try:
        from utils.relatorio_turnover_ui import aba_turnover as _fn
    except ImportError:
        from relatorio_turnover_ui import aba_turnover as _fn
    _fn()


# Arquivo original de 1097 linhas dividido em:
#   relatorio_turnover.py     — DB queries, cálculos, exportações (~710 linhas)
#   relatorio_turnover_ui.py  — gráficos Plotly + aba Streamlit (~390 linhas)

