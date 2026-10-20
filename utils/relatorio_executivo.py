# -*- coding: utf-8 -*-
"""
utils/relatorio_executivo.py
============================
Dashboard executivo PDF — relatório mensal gerencial em 1 clique.
Inclui KPIs, headcount, folha, absenteísmo, turnover, compliance e alertas.
"""
from __future__ import annotations

import io
import logging
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    from db import get_connection
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


try:
    from utils.formatadores import formatar_moeda
except ImportError:
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)

_MESES_NOMES = ["", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
                "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]

try:
    from fpdf import FPDF as _FPDF_BASE
except ImportError:
    _FPDF_BASE = object  # type: ignore


class _RelatorioExecutivoPDF(_FPDF_BASE):
    def __init__(self, empresa: str, mes: int, ano: int, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._empresa = empresa
        self._mes = mes
        self._ano = ano

    def header(self):
        self.set_font("Helvetica", "B", 14)
        self.set_fill_color(25, 55, 109)
        self.set_text_color(255, 255, 255)
        self.cell(0, 12, f"  Relatorio Executivo - {self._empresa}", fill=True, ln=True)
        try:
            from utils.pdf_base import inserir_logo as _inserir_logo
        except ImportError:
            from pdf_base import inserir_logo as _inserir_logo
        _inserir_logo(self, x=188, y=6, w=14)
        self.set_text_color(0, 0, 0)
        self.set_font("Helvetica", "", 9)
        self.cell(0, 6,
                  f"  Referência: {_MESES_NOMES[self._mes]} de {self._ano}"
                  f"  |  Gerado em: {date.today().strftime('%d/%m/%Y')}", ln=True)
        self.ln(3)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 8, f"Sistema Kitagawa - Pagina {self.page_no()}", align="C")

    def section_title(self, txt: str):
        self.set_font("Helvetica", "B", 11)
        self.set_fill_color(240, 240, 240)
        self.cell(0, 8, f"  {txt}", fill=True, ln=True)
        self.ln(2)

    def kpi_box(self, label: str, value: str, x: float, y: float, w: float = 44):
        self.set_xy(x, y)
        self.set_fill_color(248, 249, 250)
        self.set_draw_color(200, 200, 200)
        self.rect(x, y, w, 18, style="FD")
        self.set_xy(x + 2, y + 2)
        self.set_font("Helvetica", "", 7)
        self.set_text_color(100, 100, 100)
        self.cell(w - 4, 5, label)
        self.set_xy(x + 2, y + 7)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(25, 55, 109)
        self.cell(w - 4, 8, value)
        self.set_text_color(0, 0, 0)


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _kpis_mes(mes: int, ano: int) -> dict:
    """Coleta KPIs principais do mês."""
    periodo = f"{ano:04d}-{mes:02d}"
    hoje = date.today()
    k: dict = {}
    try:
        with get_connection() as conn:
            # Headcount ativo
            k["headcount"] = conn.execute(
                "SELECT COUNT(*) FROM funcionarios WHERE status='Ativo'"
            ).fetchone()[0]

            # Admissões e demissões no mês
            k["admissoes"] = conn.execute(
                "SELECT COUNT(*) FROM funcionarios WHERE data_admissao LIKE ?",
                (f"{periodo}%",),
            ).fetchone()[0]
            k["demissoes"] = conn.execute(
                "SELECT COUNT(*) FROM funcionarios WHERE data_demissao LIKE ?",
                (f"{periodo}%",),
            ).fetchone()[0]

            # Folha total do mês (folha_mensal se existir)
            try:
                row_f = conn.execute(
                    "SELECT SUM(total_bruto), SUM(total_liquido) FROM folha_mensal WHERE competencia LIKE ?",
                    (f"{periodo}%",),
                ).fetchone()
                k["folha_bruta"]   = round(row_f[0] or 0.0, 2)
                k["folha_liquida"] = round(row_f[1] or 0.0, 2)
            except Exception:
                # Estimativa: soma de salários ativos
                row_sal = conn.execute(
                    "SELECT SUM(COALESCE(salario_base, 0)) FROM funcionarios WHERE status='Ativo'"
                ).fetchone()
                k["folha_bruta"]   = round((row_sal[0] or 0) * 1.30, 2)  # +30% encargos estimado
                k["folha_liquida"] = round(row_sal[0] or 0, 2)

            # Faltas no mês
            dias_no_mes = 22  # dias úteis estimados
            registros = conn.execute(
                """SELECT COUNT(DISTINCT nome) as presentes FROM registros_ponto
                   WHERE data LIKE ? AND entrada IS NOT NULL AND entrada != ''""",
                (f"{periodo}%",),
            ).fetchone()[0]
            esperados = k["headcount"] * dias_no_mes
            k["taxa_absenteismo"] = round(max(0, (1 - registros / max(esperados, 1))) * 100, 1)
            k["dias_registrados"] = registros

            # Horas extras
            try:
                row_he = conn.execute(
                    """SELECT COALESCE(SUM(horas), 0) FROM banco_horas
                       WHERE tipo='CREDITO' AND data LIKE ?""",
                    (f"{periodo}%",),
                ).fetchone()
                k["horas_extras"] = round(row_he[0] or 0, 1)
            except Exception:
                k["horas_extras"] = 0.0

            # Atestados
            try:
                k["atestados"] = conn.execute(
                    "SELECT COUNT(*) FROM atestados WHERE data_inicio LIKE ?",
                    (f"{periodo}%",),
                ).fetchone()[0]
            except Exception:
                k["atestados"] = 0

            # Ocorrências
            try:
                k["ocorrencias"] = conn.execute(
                    "SELECT COUNT(*) FROM ocorrencias WHERE data_ocorrencia LIKE ?",
                    (f"{periodo}%",),
                ).fetchone()[0]
            except Exception:
                k["ocorrencias"] = 0

            # Alertas compliance
            try:
                from utils.dashboard_alertas import gerar_todos_alertas
                todos_al = gerar_todos_alertas()
                k["alertas_criticos"] = len([a for a in todos_al if getattr(a, "nivel", "") == "CRITICA"])
                k["alertas_total"]    = len(todos_al)
            except Exception:
                k["alertas_criticos"] = 0
                k["alertas_total"]    = 0

    except Exception as e:
        logger.error("_kpis_mes: %s", e)
    return k


def _headcount_por_setor() -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT COALESCE(equipe, 'Sem setor') AS setor,
                          COUNT(*) AS funcionarios,
                          ROUND(AVG(COALESCE(salario_base, 0)), 2) AS salario_medio
                   FROM funcionarios WHERE status='Ativo'
                   GROUP BY equipe ORDER BY funcionarios DESC""",
                conn,
            )
    except Exception:
        return pd.DataFrame()


def _alertas_top() -> list[dict]:
    try:
        from utils.dashboard_alertas import gerar_todos_alertas
        alertas = gerar_todos_alertas()
        criticos = [
            {"funcionario": getattr(a, "funcionario", ""), "tipo": getattr(a, "tipo", ""),
             "dias": getattr(a, "dias_restantes", 0)}
            for a in alertas if getattr(a, "nivel", "") == "CRITICA"
        ]
        return sorted(criticos, key=lambda x: x["dias"])[:10]
    except Exception:
        return []


# ─────────────────────────────────────────────────────────────────────────────
# GERAÇÃO DO PDF
# ─────────────────────────────────────────────────────────────────────────────

def gerar_relatorio_executivo_pdf(mes: int, ano: int, empresa: str) -> bytes:
    """Gera PDF executivo mensal. Retorna bytes."""
    try:
        from fpdf import FPDF  # noqa: F401 — verifica disponibilidade
    except ImportError:
        raise ImportError("fpdf2 não instalado. Execute: pip install fpdf2")

    kpis   = _kpis_mes(mes, ano)
    df_set = _headcount_por_setor()
    alertas = _alertas_top()
    periodo = f"{mes:02d}/{ano}"

    pdf = _RelatorioExecutivoPDF(empresa, mes, ano, orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # ── KPIs (2 linhas × 4 caixas) ───────────────────────────────────────────
    pdf.section_title("Indicadores Principais")
    M = 10; W = 46; GAP = 3
    row1 = [
        ("Headcount Ativo",    str(kpis.get("headcount", 0))),
        ("Admissões no mês",   str(kpis.get("admissoes", 0))),
        ("Demissões no mês",   str(kpis.get("demissoes", 0))),
        ("Absenteísmo",        f"{kpis.get('taxa_absenteismo', 0):.1f}%"),
    ]
    row2 = [
        ("Folha Bruta (R$)",   f"{formatar_moeda(kpis.get('folha_bruta', 0))}"),
        ("Folha Líquida (R$)", f"{formatar_moeda(kpis.get('folha_liquida', 0))}"),
        ("Horas Extras",       f"{kpis.get('horas_extras', 0):.1f}h"),
        ("Alertas Críticos",   str(kpis.get("alertas_criticos", 0))),
    ]
    y0 = pdf.get_y()
    for i, (lbl, val) in enumerate(row1):
        pdf.kpi_box(lbl, val, M + i * (W + GAP), y0)
    y1 = y0 + 22
    for i, (lbl, val) in enumerate(row2):
        pdf.kpi_box(lbl, val, M + i * (W + GAP), y1)
    pdf.set_y(y1 + 22)
    pdf.ln(3)

    # ── Headcount por setor ───────────────────────────────────────────────────
    pdf.section_title("Headcount por Setor")
    if not df_set.empty:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(220, 230, 242)
        pdf.cell(80, 7, "Setor",                 fill=True, border=1)
        pdf.cell(40, 7, "Funcionários",           fill=True, border=1)
        pdf.cell(60, 7, "Salário Médio (R$)",    fill=True, border=1, ln=True)
        pdf.set_font("Helvetica", "", 9)
        fill = False
        for _, r in df_set.iterrows():
            pdf.set_fill_color(245, 245, 245) if fill else pdf.set_fill_color(255, 255, 255)
            pdf.cell(80, 6, str(r["setor"])[:35],                    fill=True, border=1)
            pdf.cell(40, 6, str(int(r["funcionarios"])),             fill=True, border=1)
            pdf.cell(60, 6, f"{formatar_moeda(r['salario_medio'])}",        fill=True, border=1, ln=True)
            fill = not fill
    else:
        pdf.set_font("Helvetica", "I", 9)
        pdf.cell(0, 6, "Sem dados de headcount.", ln=True)
    pdf.ln(4)

    # ── Indicadores do mês ────────────────────────────────────────────────────
    pdf.section_title("Ocorrências & Saúde do Trabalho")
    dados_oc = [
        ("Atestados médicos no mês", str(kpis.get("atestados", 0))),
        ("Ocorrências registradas",  str(kpis.get("ocorrencias", 0))),
        ("Total de alertas",         str(kpis.get("alertas_total", 0))),
        ("Dias/presenças registradas", str(kpis.get("dias_registrados", 0))),
    ]
    pdf.set_font("Helvetica", "", 9)
    for lbl, val in dados_oc:
        pdf.cell(120, 6, lbl, border="B")
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 6, val, border="B", ln=True)
        pdf.set_font("Helvetica", "", 9)
    pdf.ln(4)

    # ── Alertas críticos ──────────────────────────────────────────────────────
    if alertas:
        pdf.section_title("Alertas Críticos (Top 10)")
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(255, 230, 230)
        pdf.cell(90, 7, "Funcionário",   fill=True, border=1)
        pdf.cell(80, 7, "Tipo de Alerta",fill=True, border=1)
        pdf.cell(20, 7, "Dias",          fill=True, border=1, ln=True)
        pdf.set_font("Helvetica", "", 9)
        for a in alertas:
            pdf.cell(90, 6, str(a.get("funcionario", ""))[:40], border=1)
            pdf.cell(80, 6, str(a.get("tipo", ""))[:35],         border=1)
            pdf.cell(20, 6, str(a.get("dias", "")),              border=1, ln=True)
        pdf.ln(4)

    # ── Rodapé de observações ─────────────────────────────────────────────────
    pdf.section_title("Observações")
    pdf.set_font("Helvetica", "I", 9)
    pdf.multi_cell(
        0, 5,
        "Este relatório é gerado automaticamente pelo Sistema Kitagawa com base nos dados "
        "registrados no período de referência. Valores de folha marcados com (*) são estimativas "
        "baseadas nos salários cadastrados quando não há lançamento de folha mensal fechada.",
    )

    return bytes(pdf.output())


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_relatorio_executivo() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Relatório Executivo",
        subtitulo="Painel gerencial mensal em PDF — KPIs, headcount, folha, compliance.",
        icone="📊",
    )

    hoje = date.today()
    c1, c2, c3 = st.columns(3)
    with c1:
        mes = st.selectbox("Mês", list(range(1, 13)),
                           index=hoje.month - 1,
                           format_func=lambda m: ["Jan","Fev","Mar","Abr","Mai","Jun",
                                                   "Jul","Ago","Set","Out","Nov","Dez"][m-1],
                           key="re_mes")
    with c2:
        ano = st.number_input("Ano", min_value=2020, max_value=2030,
                              value=hoje.year, step=1, key="re_ano")
    with c3:
        empresa = st.text_input("Nome da empresa", value=_dados_empresa()["nome"] or "Irmãos Kitagawa Ltda.", key="re_empresa")

    # Preview dos KPIs antes de gerar
    if st.button("🔍 Preview dos KPIs", key="re_preview"):
        with st.spinner("Coletando dados..."):
            kpis = _kpis_mes(int(mes), int(ano))
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("👥 Headcount",      kpis.get("headcount", 0))
        k2.metric("➕ Admissões",       kpis.get("admissoes", 0))
        k3.metric("➖ Demissões",       kpis.get("demissoes", 0))
        k4.metric("📉 Absenteísmo",    f"{num_br(kpis.get('taxa_absenteismo', 0), '.1f')}%")
        k5, k6, k7, k8 = st.columns(4)
        k5.metric("💰 Folha Bruta",    f"R$ {num_br(kpis.get('folha_bruta', 0), ',.0f')}")
        k6.metric("💵 Folha Líquida",  f"R$ {num_br(kpis.get('folha_liquida', 0), ',.0f')}")
        k7.metric("⏰ Horas Extras",   f"{num_br(kpis.get('horas_extras', 0), '.0f')}h")
        k8.metric("🚨 Alertas Críticos", kpis.get("alertas_criticos", 0))

        df_set = _headcount_por_setor()
        if not df_set.empty:
            st.markdown("**Headcount por Setor:**")
            st.dataframe(df_set, width="stretch", hide_index=True)

    st.divider()
    if st.button("📄 Gerar Relatório Executivo PDF", type="primary", key="re_gerar"):
        with st.spinner("Gerando PDF..."):
            try:
                pdf_bytes = gerar_relatorio_executivo_pdf(int(mes), int(ano), empresa)
                st.download_button(
                    label="⬇️ Baixar PDF",
                    data=pdf_bytes,
                    file_name=f"relatorio_executivo_{ano:04d}_{mes:02d}.pdf",
                    mime="application/pdf",
                    key="re_dl",
                )
                st.success("✅ Relatório gerado.")
            except Exception as e:
                _exibir_erro(e, ctx="gerar o relatório executivo")
