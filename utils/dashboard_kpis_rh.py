# -*- coding: utf-8 -*-
"""
utils/dashboard_kpis_rh.py
===========================
KPIs de RH do Dashboard — Sistema Kitagawa.

Extraído de dashboard.py (fase 2 de refatoração).
Contém: dados de admissões/demissões, absenteísmo, turnover,
        custo de extras (%) e ranking de horas extras.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from utils.download_utils import plotly_chart as _plotly_chart


from utils.db import get_connection
from utils.formatadores import formatar_moeda

# ✅ FIX: px e _plotly_layout estavam ausentes — causavam NameError em runtime
# ao renderizar KPIs de absenteísmo, turnover, custo de extras e ranking.
# _plotly_layout importada de dashboard.py (fonte canônica) via lazy import
# para evitar circular import (dashboard importa dashboard_kpis_rh).
def _plotly_layout(fig: go.Figure, title: str = "", height: int = 380) -> go.Figure:
    """Aplica tema padrão Kitagawa às figuras Plotly."""
    fig.update_layout(
        title=title or None,
        height=height,
        margin=dict(l=8, r=8, t=36 if title else 8, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor="rgba(128,128,128,0.15)", zeroline=False)
    return fig


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)

# Cores compartilhadas (importadas de dashboard ao usar; duplicadas aqui por independência)
_AZUL_MED  = "#2E75B6"
_VERDE     = "#2E7D32"
_LARANJA   = "#E65100"
_VERMELHO  = "#C62828"


# ─────────────────────────────────────────────────────────────────────────────
# BUSCA DE DADOS PARA KPIs DE RH
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def _dados_admissoes_demissoes() -> pd.DataFrame:
    """Funcionários ativos, demitidos e datas — para cálculo de turnover."""
    try:
        # ✅ FIX: variável corte era calculada mas nunca usada na query SQL (dead code).
        # A query retorna todos os funcionários, o que está correto — o filtro de 365 dias
        # é aplicado pelo chamador (_kpi_turnover). corte foi removido para evitar confusão.
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT nome, status, data_admissao, NULL AS data_demissao,
                       COALESCE(salario_base, 0) AS salario_base
                   FROM funcionarios
                   ORDER BY nome""",
                conn,
            )
    except Exception as e:
        logger.warning("_dados_admissoes_demissoes: %s", e)
        return pd.DataFrame()


@st.cache_data(ttl=300, show_spinner=False)
def _dados_atestados_faltas(dias: int = 365) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Atestados e faltas para cálculo de absenteísmo."""
    try:
        corte = (date.today() - timedelta(days=dias)).strftime("%Y-%m-%d")
        with get_connection() as conn:
            # Dias de atestado
            df_at = pd.read_sql(
                """SELECT nome_funcionario AS nome,
                          SUM(dias) AS dias_atestado
                   FROM atestados
                   WHERE data_inicio >= ?
                   GROUP BY nome_funcionario""",
                conn, params=[corte],
            )
            # Dias de falta (na tabela escala)
            df_fa = pd.read_sql(
                """SELECT nome,
                          COUNT(*) AS dias_falta
                   FROM escala
                   WHERE status = 'Falta' AND data >= ?
                   GROUP BY nome""",
                conn, params=[corte],
            )
        return df_at, df_fa
    except Exception as e:
        logger.warning("_dados_atestados_faltas: %s", e)
        return pd.DataFrame(), pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# KPI 1 — TAXA DE ABSENTEÍSMO
# ─────────────────────────────────────────────────────────────────────────────

def _kpi_absenteismo(df_f: pd.DataFrame, df_r: pd.DataFrame) -> None:
    """
    Taxa de absenteísmo = (dias ausentes / dias úteis esperados) × 100
    Referência: ABTD — meta aceitável ≤ 3%

    ✅ FIX: denominador agora usa _contar_dias_uteis() (dias úteis reais do período)
    em vez do valor fixo de 22 dias — alinhando com relatorio_absenteismo.py
    e eliminando divergência de taxa entre Dashboard e Relatório de Absenteísmo.
    """
    st.subheader("📉 Taxa de Absenteísmo")

    try:
        df_at, df_fa = _dados_atestados_faltas(dias=30)
        n_func = max(len(df_f), 1)

        # Dias úteis reais dos últimos 30 dias (alinhado com relatorio_absenteismo.py)
        try:
            from utils.relatorio_absenteismo import _contar_dias_uteis
            _data_ini = date.today() - timedelta(days=30)
            dias_uteis_reais = _contar_dias_uteis(_data_ini, date.today())
        except Exception:
            dias_uteis_reais = 22  # fallback conservador
        dias_esperados = n_func * dias_uteis_reais

        dias_atestado = int(df_at["dias_atestado"].sum()) if not df_at.empty else 0
        dias_falta    = int(df_fa["dias_falta"].sum())    if not df_fa.empty else 0
        dias_ausentes = dias_atestado + dias_falta

        taxa = round((dias_ausentes / dias_esperados) * 100, 2) if dias_esperados > 0 else 0.0

        # Meta e classificação
        meta = 3.0
        if taxa <= 1.0:
            cor, status, icone = "normal", "Excelente", "🟢"
        elif taxa <= meta:
            cor, status, icone = "normal", "Aceitável", "🟡"
        else:
            cor, status, icone = "inverse", "Acima da meta", "🔴"

        c1, c2, c3, c4 = st.columns(4)
        c1.metric(f"{icone} Absenteísmo (30d)", f"{num_br(taxa, '.1f')}%",
                  delta=f"{num_br(taxa - meta, '+.1f')}pp vs meta {num_br(meta, '.1f')}%",
                  delta_color=cor)
        c2.metric("📋 Dias de atestado", dias_atestado)
        c3.metric("⚠️ Dias de falta",    dias_falta)
        c4.metric("📊 Status",           status)

        # ── Links de navegação cruzada ────────────────────────────────────
        col_l1, col_l2, col_l3 = st.columns(3)
        with col_l1:
            if st.button("🔍 Relatório detalhado →", key="kpi_abs_goto_rel",
                         width="stretch", help="Abre 📉 Absenteísmo com filtros completos"):
                st.session_state["_navegar_para_aba"] = "Absenteísmo"
                st.rerun()
        with col_l2:
            if st.button("🩺 Análise por Atestados →", key="kpi_abs_goto_atest",
                         width="stretch", help="Abre Atestados → aba Absenteísmo (por CID/Mês/Tipo)"):
                st.session_state["_navegar_para_aba"] = "Atestados"
                st.rerun()
        with col_l3:
            if st.button("🤖 Diagnóstico com IA →", key="kpi_abs_goto_ia",
                         width="stretch", help="Abre IA Avançada → Absenteísmo por CID"):
                st.session_state["_navegar_para_aba"] = "IA Avançada"
                st.rerun()

        # Breakdown por funcionário se houver dados
        if not df_at.empty or not df_fa.empty:
            df_abs = pd.merge(
                df_at.rename(columns={"dias_atestado": "atestado"}),
                df_fa.rename(columns={"dias_falta": "falta"}),
                on="nome", how="outer"
            ).fillna(0).infer_objects(copy=False)
            df_abs["total"] = df_abs.get("atestado", 0) + df_abs.get("falta", 0)
            df_abs = df_abs[df_abs["total"] > 0].sort_values("total", ascending=False).head(10)

            if not df_abs.empty:
                fig = px.bar(
                    df_abs, x="nome", y=["atestado", "falta"] if "falta" in df_abs.columns else ["atestado"],
                    title="Top ausências — últimos 30 dias",
                    labels={"value": "Dias", "variable": "Tipo", "nome": ""},
                    color_discrete_map={"atestado": _LARANJA, "falta": _VERMELHO},
                    barmode="stack",
                )
                fig = _plotly_layout(fig, height=280)
                _plotly_chart(fig, width="stretch")

    except Exception as e:
        logger.warning("_kpi_absenteismo: %s", e)
        st.info("Dados de absenteísmo indisponíveis.")


# ─────────────────────────────────────────────────────────────────────────────
# KPI 2 — TURNOVER (últimos 12 meses)
# ─────────────────────────────────────────────────────────────────────────────

def _kpi_turnover(df_todos: pd.DataFrame) -> None:
    """
    Turnover = (admissões + demissões) / (2 × quadro médio) × 100
    Fórmula SHRM. Meta saudável: < 15% ao ano.
    """
    st.subheader("🔄 Turnover — últimos 12 meses")

    try:
        corte = (date.today() - timedelta(days=365)).strftime("%Y-%m-%d")
        hoje  = date.today().strftime("%Y-%m-%d")

        if df_todos.empty:
            st.info("Sem dados de funcionários.")
            return

        df = df_todos.copy()
        df["data_admissao"]  = pd.to_datetime(df["data_admissao"],  errors="coerce")
        df["data_demissao"]  = pd.to_datetime(df["data_demissao"],  errors="coerce")

        admissoes = int((df["data_admissao"] >= corte).sum())
        demissoes = int((
            df["data_demissao"].notna() & (df["data_demissao"] >= corte)
        ).sum())

        ativos_inicio = int((
            df["data_admissao"] < corte
        ).sum())
        ativos_fim = int((
            (df["status"].str.upper().isin(["ATIVO",""])) |
            df["status"].isna()
        ).sum())
        quadro_medio = max((ativos_inicio + ativos_fim) / 2, 1)
        turnover = round(((admissoes + demissoes) / (2 * quadro_medio)) * 100, 1)

        meta_turnover = 15.0
        if turnover <= 5:
            cor, status, icone = "normal", "Baixo", "🟢"
        elif turnover <= meta_turnover:
            cor, status, icone = "normal", "Moderado", "🟡"
        else:
            cor, status, icone = "inverse", "Alto", "🔴"

        c1, c2, c3, c4 = st.columns(4)
        c1.metric(f"{icone} Turnover (12m)", f"{num_br(turnover, '.1f')}%",
                  delta=f"{num_br(turnover - meta_turnover, '+.1f')}pp vs meta {num_br(meta_turnover, '.1f')}%",
                  delta_color=cor)
        c2.metric("➕ Admissões (12m)", admissoes)
        c3.metric("➖ Demissões (12m)", demissoes)
        c4.metric("👥 Quadro médio",   int(quadro_medio))

        # ── Links de navegação cruzada ────────────────────────────────────
        col_l1, col_l2 = st.columns(2)
        with col_l1:
            if st.button("📊 Histórico completo de desligamentos →", key="kpi_tv_goto_hist",
                         width="stretch",
                         help="Abre IA Avançada → Turnover → Histórico de Desligamentos"):
                st.session_state["_navegar_para_aba"] = "IA Avançada"
                st.rerun()
        with col_l2:
            if st.button("🔮 Prever quem pode sair →", key="kpi_tv_goto_risk",
                         width="stretch",
                         help="Abre IA Avançada → Risco de Turnover (score preditivo por funcionário)"):
                st.session_state["_navegar_para_aba"] = "IA Avançada"
                st.rerun()

        # Evolução mensal de admissões e demissões
        df_ev = df.copy()
        df_ev = df_ev[df_ev["data_admissao"] >= corte].copy()
        if not df_ev.empty:
            df_ev["mes"] = df_ev["data_admissao"].dt.to_period("M").astype(str)
            adm_mes = df_ev.groupby("mes").size().reset_index(name="admissoes")

            dem_ev = df[df["data_demissao"].notna() & (df["data_demissao"] >= corte)].copy()
            if not dem_ev.empty:
                dem_ev["mes"] = dem_ev["data_demissao"].dt.to_period("M").astype(str)
                dem_mes = dem_ev.groupby("mes").size().reset_index(name="demissoes")
                df_plot = pd.merge(adm_mes, dem_mes, on="mes", how="outer").fillna(0).infer_objects(copy=False).sort_values("mes")
            else:
                df_plot = adm_mes.sort_values("mes")
                df_plot["demissoes"] = 0

            fig = px.line(
                df_plot, x="mes",
                y=["admissoes", "demissoes"] if "demissoes" in df_plot.columns else ["admissoes"],
                markers=True,
                title="Movimentação mensal de pessoal",
                labels={"value": "Funcionários", "variable": "", "mes": "Mês"},
                color_discrete_map={"admissoes": _VERDE, "demissoes": _VERMELHO},
            )
            fig = _plotly_layout(fig, height=260)
            _plotly_chart(fig, width="stretch")

    except Exception as e:
        logger.warning("_kpi_turnover: %s", e)
        st.info("Dados de turnover indisponíveis.")


# ─────────────────────────────────────────────────────────────────────────────
# KPI 3 — CUSTO DE HORA EXTRA COMO % DA FOLHA
# ─────────────────────────────────────────────────────────────────────────────

def _kpi_custo_extras_pct(df_f: pd.DataFrame, df_r: pd.DataFrame) -> None:
    """
    Custo de hora extra como percentual da folha salarial mensal.
    Meta: extras não devem superar 10% da folha.
    """
    st.subheader("💸 Custo de Hora Extra vs. Folha")

    try:
        if df_f.empty:
            st.info("Sem dados de funcionários.")
            return

        folha_base = pd.to_numeric(df_f["salario_base"], errors="coerce").fillna(0).infer_objects(copy=False).sum()

        if df_r.empty or folha_base <= 0:
            st.info("Sem registros suficientes para calcular.")
            return

        # Custo mensal de extras
        mes_atual = date.today().strftime("%Y-%m")
        df_mes = df_r[df_r.get("mes", pd.Series(dtype=str)) == mes_atual] if "mes" in df_r.columns else df_r

        custo_extras_mes = pd.to_numeric(
            df_mes.get("custo_extras", 0), errors="coerce"
        ).fillna(0).infer_objects(copy=False).sum() if not df_mes.empty else 0.0

        pct = round((custo_extras_mes / folha_base) * 100, 1) if folha_base > 0 else 0.0
        meta_pct = 10.0

        if pct <= 5:
            cor, status, icone = "normal", "Controlado", "🟢"
        elif pct <= meta_pct:
            cor, status, icone = "normal", "Atenção", "🟡"
        else:
            cor, status, icone = "inverse", "Crítico", "🔴"

        c1, c2, c3, c4 = st.columns(4)
        c1.metric(f"{icone} Extras / Folha (mês)", f"{num_br(pct, '.1f')}%",
                  delta=f"{num_br(pct - meta_pct, '+.1f')}pp vs meta {num_br(meta_pct, '.1f')}%",
                  delta_color=cor)
        c2.metric("💰 Custo extras (mês)",  formatar_moeda(custo_extras_mes))
        c3.metric("💼 Folha base/mês",      formatar_moeda(folha_base))
        c4.metric("📊 Status",              status)

        # Evolução mensal do percentual
        if "mes" in df_r.columns and "custo_extras" in df_r.columns:
            df_evo = (
                df_r.groupby("mes")["custo_extras"]
                .sum()
                .reset_index()
                .sort_values("mes")
            )
            df_evo["pct_folha"] = (df_evo["custo_extras"] / folha_base * 100).round(1)

            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=df_evo["mes"], y=df_evo["pct_folha"],
                name="Extras % folha",
                marker_color=[_VERMELHO if v > meta_pct else _LARANJA if v > 5 else _VERDE
                              for v in df_evo["pct_folha"]],
            ))
            fig.add_hline(y=meta_pct, line_dash="dash", line_color=_VERMELHO,
                          annotation_text=f"Meta {meta_pct}%")
            fig = _plotly_layout(fig, "Custo de extras como % da folha — por mês", height=280)
            _plotly_chart(fig, width="stretch")

    except Exception as e:
        logger.warning("_kpi_custo_extras_pct: %s", e)
        st.info("Dados de custo de extras indisponíveis.")


# ─────────────────────────────────────────────────────────────────────────────
# KPI 4 — RANKING DE HORAS EXTRAS (top N, período completo)
# ─────────────────────────────────────────────────────────────────────────────

def _kpi_ranking_horas_extras(df_r: pd.DataFrame, df_f: pd.DataFrame, top_n: int = 10) -> None:
    """
    Ranking dos funcionários com mais horas extras no período,
    com destaque para quem ultrapassou o limite legal de 2h/dia.
    """
    st.subheader("🏆 Ranking de Horas Extras")

    try:
        if df_r.empty:
            st.info("Sem registros de ponto no período.")
            return

        # Agrega por funcionário
        df_agg = (
            df_r.groupby("nome")
            .agg(
                extra_50=("extra_50", "sum"),
                extra_100=("extra_100", "sum"),
                dias=("data", "count"),
                custo_extras=("custo_extras", "sum"),
            )
            .reset_index()
        )
        df_agg["extra_total"] = df_agg["extra_50"] + df_agg["extra_100"]
        df_agg["media_diaria"] = (df_agg["extra_total"] / df_agg["dias"]).round(2)
        df_agg = df_agg.sort_values("extra_total", ascending=False).head(top_n)

        if df_agg.empty:
            st.info("Nenhum registro de horas extras no período.")
            return

        # Merge com equipe/turno
        if not df_f.empty and "equipe" in df_f.columns:
            df_agg = df_agg.merge(
                df_f[["nome", "equipe", "turno"]].drop_duplicates("nome"),
                on="nome", how="left"
            )

        # Gráfico horizontal com destaque para quem excede 2h/dia
        limite_diario = 2.0
        df_agg["alerta"] = df_agg["media_diaria"] > limite_diario
        cores = [_VERMELHO if a else _AZUL_MED for a in df_agg["alerta"]]

        fig = go.Figure(go.Bar(
            x=df_agg["extra_total"],
            y=df_agg["nome"],
            orientation="h",
            marker_color=cores,
            text=df_agg["extra_total"].apply(lambda v: f"{v:.1f}h"),
            textposition="outside",
            customdata=df_agg[["extra_50", "extra_100", "media_diaria", "custo_extras"]].values,
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Total extras: %{x:.1f}h<br>"
                "H50%%: %{customdata[0]:.1f}h<br>"
                "H100%%: %{customdata[1]:.1f}h<br>"
                "Média/dia: %{customdata[2]:.2f}h<br>"
                "Custo: R$%{customdata[3]:,.2f}<br>"
                "<extra></extra>"
            ),
        ))
        fig = _plotly_layout(fig, f"Top {top_n} em horas extras — 🔴 acima de {limite_diario}h/dia", height=max(300, top_n * 32))
        fig.update_layout(yaxis={"categoryorder": "total ascending"})
        _plotly_chart(fig, width="stretch")

        # Tabela detalhada
        cols_show = ["nome", "extra_total", "extra_50", "extra_100", "media_diaria", "custo_extras"]
        if "equipe" in df_agg.columns:
            cols_show.insert(1, "equipe")
        df_tab = df_agg[[c for c in cols_show if c in df_agg.columns]].copy()
        df_tab.columns = [
            {"nome": "Funcionário", "equipe": "Equipe", "extra_total": "Total (h)",
             "extra_50": "Extra 50% (h)", "extra_100": "Extra 100% (h)",
             "media_diaria": "Média/dia (h)", "custo_extras": "Custo (R$)"}.get(c, c)
            for c in df_tab.columns
        ]
        if "Custo (R$)" in df_tab.columns:
            df_tab["Custo (R$)"] = df_tab["Custo (R$)"].apply(lambda v: formatar_moeda(v))
        st.dataframe(df_tab, width="stretch", hide_index=True)

        # Alerta se houver funcionários acima do limite legal
        acima = df_agg[df_agg["alerta"]]
        if not acima.empty:
            nomes = ", ".join(acima["nome"].tolist())
            st.warning(
                f"⚠️ **{len(acima)} funcionário(s)** com média acima de {limite_diario}h extras/dia "
                f"(CLT art. 59): {nomes}"
            )

    except Exception as e:
        logger.warning("_kpi_ranking_horas_extras: %s", e)
        st.info("Dados de ranking de extras indisponíveis.")


def aba_dashboard_kpis_rh() -> None:
    """Aba standalone de KPIs estratégicos de RH."""
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina("📊 KPIs de RH", "Indicadores estratégicos de recursos humanos")
    df_at, df_fa = _dados_atestados_faltas()
    df_todos     = _dados_admissoes_demissoes()
    _kpi_absenteismo(df_at, df_fa)
    st.divider()
    _kpi_turnover(df_todos)
    st.divider()
    _kpi_custo_extras_pct(df_at, df_fa)
    st.divider()
    _kpi_ranking_horas_extras(df_fa, df_at)



