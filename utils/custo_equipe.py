# -*- coding: utf-8 -*-
"""
utils/custo_equipe.py
======================
Relatório de Custo por Equipe — Sistema Kitagawa v2026.5

Comparativo entre equipes para três eixos:
  💰 Folha       — salário base, custo de extras, custo por colaborador
  ⏱️ Horas       — normais, extras 50%, extras 100%, adicional noturno
  📉 Absenteísmo — faltas injustificadas, dias de atestado, taxa %

Visões:
  1. KPIs de ranking — melhor/pior em cada dimensão
  2. Tabela comparativa completa com delta vs média da empresa
  3. Gráfico de barras agrupadas — folha + extras por equipe
  4. Gráfico de radar          — perfil de cada equipe (normalizado)
  5. Scatter                   — custo/colaborador vs absenteísmo
  6. Evolução mensal           — série temporal por equipe (filtro)
  7. Exportação Excel          — uma aba por visão

Uso:
    from utils.custo_equipe import aba_custo_por_equipe
"""
from __future__ import annotations

import io
import logging
from datetime import date, timedelta

import pandas as pd

from utils.db import get_connection
from utils.formatadores import formatar_moeda

logger = logging.getLogger(__name__)

# ── Paleta de equipes (ciclada quando houver mais de 8) ─────────────────────
_CORES_EQUIPE = [
    "#1565C0", "#2E7D32", "#E65100", "#6A1B9A",
    "#00838F", "#AD1457", "#4E342E", "#1B5E20",
]


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _coletar_dados_equipe(meses: int = 3) -> pd.DataFrame:
    """
    Retorna um DataFrame com uma linha por equipe, agregando:
      - headcount, salario_base_total, salario_medio
      - h_normal, h_extra_50, h_extra_100, h_noturno
      - custo_extras, custo_total, custo_por_colaborador
      - dias_atestado, dias_falta, total_ausencias, taxa_absenteismo
    """
    corte = (date.today() - timedelta(days=meses * 31)).strftime("%Y-%m-%d")
    hoje  = date.today().strftime("%Y-%m-%d")

    try:
        with get_connection() as conn:

            # ── Funcionários ativos com equipe ────────────────────────────
            df_func = pd.read_sql(
                """
                SELECT nome,
                       COALESCE(TRIM(equipe), 'Sem equipe') AS equipe,
                       COALESCE(salario_base, 0)             AS salario_base,
                       COALESCE(funcao, '')                  AS funcao
                FROM funcionarios
                WHERE UPPER(TRIM(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')
                """,
                conn,
            )

            if df_func.empty:
                return pd.DataFrame()

            # ── Horas de ponto no período ─────────────────────────────────
            df_reg = pd.read_sql(
                """
                SELECT r.nome,
                       SUM(COALESCE(r.normal,             0)) AS h_normal,
                       SUM(COALESCE(r.extra_50,           0)) AS h_extra_50,
                       SUM(COALESCE(r.extra_100,          0)) AS h_extra_100,
                       SUM(COALESCE(r.adicional_noturno,  0)) AS h_noturno,
                       COUNT(r.data)                           AS dias_registrados
                FROM registros_ponto r
                WHERE r.data BETWEEN ? AND ?
                  AND r.entrada != ''
                GROUP BY r.nome
                """,
                conn, params=[corte, hoje],
            )

            # ── Atestados no período ──────────────────────────────────────
            try:
                df_at = pd.read_sql(
                    """
                    SELECT nome_funcionario AS nome,
                           SUM(COALESCE(dias, 1)) AS dias_atestado
                    FROM atestados
                    WHERE data_inicio BETWEEN ? AND ?
                    GROUP BY nome_funcionario
                    """,
                    conn, params=[corte, hoje],
                )
            except Exception:
                df_at = pd.DataFrame(columns=["nome", "dias_atestado"])

            # ── Faltas na escala ──────────────────────────────────────────
            try:
                df_falta = pd.read_sql(
                    """
                    SELECT nome,
                           COUNT(*) AS dias_falta
                    FROM escala
                    WHERE status IN ('Falta', 'FALTA', 'falta')
                      AND data BETWEEN ? AND ?
                    GROUP BY nome
                    """,
                    conn, params=[corte, hoje],
                )
            except Exception:
                df_falta = pd.DataFrame(columns=["nome", "dias_falta"])

    except Exception as e:
        logger.error("custo_equipe._coletar_dados_equipe: %s", e)
        return pd.DataFrame()

    # ── Merge funcionários ← horas ← atestados ← faltas ─────────────────
    df = df_func.copy()
    if not df_reg.empty:
        df = df.merge(df_reg, on="nome", how="left")
    else:
        for col in ["h_normal", "h_extra_50", "h_extra_100", "h_noturno", "dias_registrados"]:
            df[col] = 0.0

    if not df_at.empty:
        df = df.merge(df_at, on="nome", how="left")
    else:
        df["dias_atestado"] = 0.0

    if not df_falta.empty:
        df = df.merge(df_falta, on="nome", how="left")
    else:
        df["dias_falta"] = 0.0

    df = df.fillna(0).infer_objects(copy=False)

    # ── Custo de extras (multiplicadores CLT) ────────────────────────────
    try:
        from utils.calculos_pagamento import _Constantes
        m50, m100 = _Constantes.MULTIPLICADOR_50, _Constantes.MULTIPLICADOR_100
    except Exception:
        m50, m100 = 1.5, 2.0

    df["vh"]              = df["salario_base"] / 220.0   # valor hora
    df["custo_extra_50"]  = df["h_extra_50"]  * df["vh"] * m50
    df["custo_extra_100"] = df["h_extra_100"] * df["vh"] * m100
    df["custo_extras"]    = df["custo_extra_50"] + df["custo_extra_100"]
    df["custo_total"]     = df["salario_base"] + df["custo_extras"]

    # Taxa de absenteísmo = total ausências / dias úteis esperados no período
    dias_uteis = max(1, sum(
        1 for i in range(meses * 31)
        if (date.today() - timedelta(days=i)).weekday() < 5
    ))
    df["total_ausencias"]   = df["dias_atestado"] + df["dias_falta"]
    df["taxa_absenteismo"]  = (df["total_ausencias"] / dias_uteis * 100).round(2)

    # ── Agrega por equipe ─────────────────────────────────────────────────
    agg = df.groupby("equipe", as_index=False).agg(
        headcount         =("nome",           "count"),
        salario_base_total=("salario_base",   "sum"),
        salario_medio     =("salario_base",   "mean"),
        h_normal          =("h_normal",       "sum"),
        h_extra_50        =("h_extra_50",     "sum"),
        h_extra_100       =("h_extra_100",    "sum"),
        h_noturno         =("h_noturno",      "sum"),
        custo_extras      =("custo_extras",   "sum"),
        custo_total       =("custo_total",    "sum"),
        dias_atestado     =("dias_atestado",  "sum"),
        dias_falta        =("dias_falta",     "sum"),
        total_ausencias   =("total_ausencias","sum"),
    )

    agg["custo_por_colaborador"] = agg["custo_total"] / agg["headcount"].clip(lower=1)
    agg["pct_extras_folha"]      = (agg["custo_extras"] / agg["custo_total"].clip(lower=0.01) * 100).round(1)
    agg["taxa_absenteismo"]      = (agg["total_ausencias"] / (agg["headcount"] * dias_uteis) * 100).round(2)
    agg["h_extras_total"]        = agg["h_extra_50"] + agg["h_extra_100"]

    return agg.sort_values("custo_total", ascending=False).reset_index(drop=True)


def _coletar_evolucao_equipe(equipes: list[str], meses: int = 6) -> pd.DataFrame:
    """
    Série temporal de custo de extras e absenteísmo por equipe.
    Retorna DataFrame com: ano_mes, equipe, custo_extras, dias_ausencia, headcount
    """
    corte = (date.today() - timedelta(days=meses * 31)).strftime("%Y-%m-%d")
    _MESES_LABEL = ["","Jan","Fev","Mar","Abr","Mai","Jun",
                    "Jul","Ago","Set","Out","Nov","Dez"]

    try:
        with get_connection() as conn:
            df_func = pd.read_sql(
                "SELECT nome, COALESCE(TRIM(equipe),'Sem equipe') AS equipe, "
                "COALESCE(salario_base, 0) AS salario_base FROM funcionarios "
                "WHERE UPPER(TRIM(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')",
                conn,
            )
            df_reg = pd.read_sql(
                """
                SELECT r.nome,
                       SUBSTR(r.data,1,7) AS ano_mes,
                       SUM(COALESCE(r.extra_50,0))  AS h50,
                       SUM(COALESCE(r.extra_100,0)) AS h100
                FROM registros_ponto r
                WHERE r.data >= ? AND r.entrada != ''
                GROUP BY r.nome, ano_mes
                """,
                conn, params=[corte],
            )
            try:
                df_at = pd.read_sql(
                    """
                    SELECT nome_funcionario AS nome,
                           SUBSTR(data_inicio,1,7) AS ano_mes,
                           SUM(COALESCE(dias,1)) AS dias
                    FROM atestados WHERE data_inicio >= ?
                    GROUP BY nome, ano_mes
                    """,
                    conn, params=[corte],
                )
            except Exception:
                df_at = pd.DataFrame(columns=["nome","ano_mes","dias"])
            try:
                df_flt = pd.read_sql(
                    """
                    SELECT nome,
                           SUBSTR(data,1,7) AS ano_mes,
                           COUNT(*) AS dias
                    FROM escala
                    WHERE status IN ('Falta','FALTA','falta') AND data >= ?
                    GROUP BY nome, ano_mes
                    """,
                    conn, params=[corte],
                )
            except Exception:
                df_flt = pd.DataFrame(columns=["nome","ano_mes","dias"])
    except Exception as e:
        logger.error("custo_equipe._coletar_evolucao: %s", e)
        return pd.DataFrame()

    if df_func.empty or df_reg.empty:
        return pd.DataFrame()

    try:
        from utils.calculos_pagamento import _Constantes
        m50, m100 = _Constantes.MULTIPLICADOR_50, _Constantes.MULTIPLICADOR_100
    except Exception:
        m50, m100 = 1.5, 2.0

    # Merge registros com funcionários
    df = df_reg.merge(df_func[["nome","equipe","salario_base"]], on="nome", how="left")
    df["equipe"] = df["equipe"].fillna("Sem equipe")
    df["vh"] = df["salario_base"].fillna(0).infer_objects(copy=False) / 220.0
    df["custo_extras"] = df["h50"] * df["vh"] * m50 + df["h100"] * df["vh"] * m100

    # Ausências por nome/mês
    aus = pd.concat([df_at.rename(columns={"dias":"aus"}),
                     df_flt.rename(columns={"dias":"aus"})], ignore_index=True)
    if not aus.empty:
        aus_agg = aus.groupby(["nome","ano_mes"], as_index=False)["aus"].sum()
        df = df.merge(aus_agg, on=["nome","ano_mes"], how="left")
        df["aus"] = df["aus"].fillna(0).infer_objects(copy=False)
    else:
        df["aus"] = 0.0

    # Filtra equipes selecionadas
    if equipes:
        df = df[df["equipe"].isin(equipes)]

    # Agrega por equipe + mês
    ev = df.groupby(["equipe","ano_mes"], as_index=False).agg(
        custo_extras=("custo_extras","sum"),
        dias_ausencia=("aus","sum"),
        headcount=("nome","nunique"),
    )

    # Label legível
    def _lbl(am: str) -> str:
        try:
            a, m = am.split("-"); return f"{_MESES_LABEL[int(m)]}/{a[2:]}"
        except Exception:
            return am

    ev["mes_label"] = ev["ano_mes"].apply(_lbl)
    return ev.sort_values(["equipe","ano_mes"]).reset_index(drop=True)


# ─────────────────────────────────────────────────────────────────────────────
# EXPORTAÇÃO EXCEL
# ─────────────────────────────────────────────────────────────────────────────

def _exportar_excel(df_resumo: pd.DataFrame, df_evolucao: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        _tit = Font(name="Arial", bold=True, size=11, color="FFFFFF")
        _cab = Font(name="Arial", bold=True, size=9,  color="FFFFFF")
        _cel = Font(name="Arial", size=9)
        _fill_tit = PatternFill("solid", fgColor="1B3A6B")
        _fill_cab = PatternFill("solid", fgColor="2E5FA3")
        _thin = Side(style="thin", color="B0BEC5")
        _brd  = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
        _ctr  = Alignment(horizontal="center", vertical="center")

        def _escrever_aba(ws, df: pd.DataFrame, titulo: str):
            cols = list(df.columns)
            n = max(len(cols), 1)
            ws.merge_cells(f"A1:{get_column_letter(n)}1")
            c = ws["A1"]
            c.value = titulo
            c.font  = _tit; c.fill = _fill_tit; c.alignment = _ctr
            ws.row_dimensions[1].height = 22
            for ci, col in enumerate(cols, 1):
                c = ws.cell(row=2, column=ci, value=col)
                c.font = _cab; c.fill = _fill_cab
                c.alignment = _ctr; c.border = _brd
            ws.row_dimensions[2].height = 18
            for ri, (_, row) in enumerate(df.iterrows(), 3):
                for ci, col in enumerate(cols, 1):
                    val = row[col]
                    if isinstance(val, float):
                        val = round(val, 2)
                    c = ws.cell(row=ri, column=ci, value=val)
                    c.font = _cel; c.border = _brd
                    c.alignment = Alignment(horizontal="right" if ci > 1 else "left")
                ws.row_dimensions[ri].height = 15
            for ci, col in enumerate(cols, 1):
                ws.column_dimensions[get_column_letter(ci)].width = max(14, len(str(col)) + 2)
            if cols:
                ws.auto_filter.ref = f"A2:{get_column_letter(len(cols))}2"
            ws.freeze_panes = "A3"

        # Aba 1: Resumo por equipe
        ws1 = wb.active
        ws1.title = "Resumo por Equipe"
        df_r = df_resumo.rename(columns={
            "equipe":               "Equipe",
            "headcount":            "Headcount",
            "salario_base_total":   "Folha Base (R$)",
            "salario_medio":        "Salário Médio (R$)",
            "h_normal":             "H. Normais",
            "h_extra_50":           "H. Extra 50%",
            "h_extra_100":          "H. Extra 100%",
            "custo_extras":         "Custo Extras (R$)",
            "custo_total":          "Custo Total (R$)",
            "custo_por_colaborador":"Custo/Colaborador (R$)",
            "pct_extras_folha":     "Extras % Folha",
            "dias_atestado":        "Dias Atestado",
            "dias_falta":           "Dias Falta",
            "total_ausencias":      "Total Ausências",
            "taxa_absenteismo":     "Absenteísmo %",
        })
        _escrever_aba(ws1, df_r, f"Custo por Equipe — gerado em {date.today().strftime('%d/%m/%Y')}")
        try:
            from utils.excel_helpers import inserir_logo
        except ImportError:
            from excel_helpers import inserir_logo
        inserir_logo(ws1, "A1", size=20)   # só na 1ª aba

        # Aba 2: Evolução mensal
        if not df_evolucao.empty:
            ws2 = wb.create_sheet("Evolução Mensal")
            df_e = df_evolucao[["equipe","mes_label","custo_extras","dias_ausencia","headcount"]].rename(columns={
                "equipe":       "Equipe",
                "mes_label":    "Mês",
                "custo_extras": "Custo Extras (R$)",
                "dias_ausencia":"Ausências (dias)",
                "headcount":    "Headcount",
            })
            _escrever_aba(ws2, df_e, "Evolução Mensal por Equipe")

        wb.save(buf)
    except Exception as e:
        logger.error("custo_equipe._exportar_excel: %s", e)
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            df_resumo.to_excel(w, index=False, sheet_name="Custo Equipe")

    buf.seek(0)
    return buf.read()


def _exportar_pdf(df_resumo: pd.DataFrame, meses: int = 3) -> bytes:
    """
    Gera um PDF executivo do relatório de custos por equipe usando FPDF.
    Retorna os bytes do PDF ou bytes vazios se FPDF não disponível.
    """
    try:
        from fpdf import FPDF
    except ImportError:
        logger.warning("custo_equipe._exportar_pdf: fpdf2 não instalado")
        return b""

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # ── Cabeçalho ────────────────────────────────────────────
    pdf.set_fill_color(27, 58, 107)   # azul escuro
    pdf.rect(0, 0, 210, 28, "F")
    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf, x=186, y=6, w=16)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(10, 8)
    pdf.cell(0, 8, "Relatório de Custo por Equipe", ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_xy(10, 18)
    pdf.cell(0, 5, f"Periodo: ultimos {meses} meses - gerado em {date.today().strftime('%d/%m/%Y')}", ln=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(8)

    if df_resumo.empty:
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 8, "Sem dados suficientes para o período selecionado.", ln=True)
        return bytes(pdf.output())

    # ── KPIs executivos ──────────────────────────────────────
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_fill_color(240, 240, 240)
    pdf.cell(0, 7, "Resumo Executivo", ln=True, fill=True)
    pdf.ln(3)

    total_folha   = df_resumo["custo_total"].sum() if "custo_total" in df_resumo else 0
    total_extras  = df_resumo["custo_extras"].sum() if "custo_extras" in df_resumo else 0
    total_hc      = int(df_resumo["headcount"].sum()) if "headcount" in df_resumo else 0
    custo_medio   = total_folha / max(total_hc, 1)

    pdf.set_font("Helvetica", "", 10)
    kpis = [
        ("Total de colaboradores",    f"{total_hc}"),
        ("Custo total da folha",      f"R$ {total_folha:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
        ("Custo com horas extras",    f"R$ {total_extras:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
        ("Custo médio por colaborador", f"R$ {custo_medio:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
    ]
    col_w = 95
    for label, valor in kpis:
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(col_w, 6, label + ":", border=0)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(col_w, 6, valor, border=0, ln=True)
    pdf.ln(5)

    # ── Tabela por equipe ────────────────────────────────────
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(46, 95, 163)
    pdf.set_text_color(255, 255, 255)
    colunas = [
        ("Equipe", 45),
        ("Headcount", 22),
        ("Folha Base", 35),
        ("Extras", 30),
        ("Custo Total", 35),
        ("Ausências", 23),
    ]
    for nome_col, larg in colunas:
        pdf.cell(larg, 7, nome_col, border=1, align="C", fill=True)
    pdf.ln()
    pdf.set_text_color(0, 0, 0)

    def _brl(v: float) -> str:
        return f"R${v:,.0f}".replace(",", ".")

    for i, (_, row) in enumerate(df_resumo.iterrows()):
        fill = i % 2 == 0
        pdf.set_fill_color(248, 249, 250) if fill else pdf.set_fill_color(255, 255, 255)
        pdf.set_font("Helvetica", "", 8)
        pdf.cell(45, 6, str(row.get("equipe", ""))[:22], border=1, fill=fill)
        pdf.cell(22, 6, str(int(row.get("headcount", 0))), border=1, align="C", fill=fill)
        pdf.cell(35, 6, _brl(row.get("salario_base_total", 0)), border=1, align="R", fill=fill)
        pdf.cell(30, 6, _brl(row.get("custo_extras", 0)), border=1, align="R", fill=fill)
        pdf.cell(35, 6, _brl(row.get("custo_total", 0)), border=1, align="R", fill=fill)
        pdf.cell(23, 6, str(int(row.get("total_ausencias", 0))), border=1, align="C", fill=fill)
        pdf.ln()

    # ── Rodapé ───────────────────────────────────────────────
    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 7)
    pdf.set_text_color(120, 120, 120)
    pdf.cell(0, 5, "Sistema Kitagawa - relatorio gerado automaticamente. Valores calculados com base nos registros de ponto e salarios cadastrados.", ln=True)

    return bytes(pdf.output())



def aba_custo_por_equipe() -> None:
    """Facade — implementação em utils/custo_equipe_ui.py."""
    try:
        from utils.custo_equipe_ui import aba_custo_por_equipe as _fn
    except ImportError:
        from custo_equipe_ui import aba_custo_por_equipe as _fn
    _fn()
