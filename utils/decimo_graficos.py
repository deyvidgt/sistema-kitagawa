# -*- coding: utf-8 -*-
"""
utils/decimo_graficos.py
=========================
Gráficos e métricas de provisões trabalhistas — Sistema Kitagawa.

Extraído de decimo_terceiro.py para reduzir tamanho e melhorar responsividade.
Contém:
  • _listar_funcionarios — query de funcionários para o painel de provisões
  • _metricas_topo       — KPIs consolidados da equipe
  • _graficos_provisoes  — gráficos Plotly (barras empilhadas, donut, horizontal)
"""
from __future__ import annotations
import logging

import pandas as pd
import streamlit as st
from utils.download_utils import plotly_chart as _plotly_chart

import plotly.graph_objects as go

from utils.db import get_connection
from utils.formatadores import formatar_moeda

logger = logging.getLogger(__name__)

def _listar_funcionarios() -> pd.DataFrame:
    """Retorna todos os funcionários (ativos + demitidos) com dados essenciais."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """
                SELECT nome, funcao, equipe, turno, matricula,
                       salario_base, data_admissao, status,
                       data_demissao, cpf
                FROM funcionarios
                ORDER BY nome ASC
                """,
                conn,
            )
    except Exception:
        return pd.DataFrame()



def _metricas_topo(resumos: list[dict]) -> None:
    """Exibe métricas consolidadas de provisões de toda a equipe."""
    if not resumos:
        return
    total_13    = sum(r["provisao_13"] + r["provisao_13_terco"] for r in resumos)
    total_fer   = sum(r["provisao_ferias"] + r["provisao_ferias_terco"] for r in resumos)
    total_fgts  = sum(r["provisao_fgts"] for r in resumos)
    total_enc   = sum(r["total_encargos"] for r in resumos)
    total_custo = sum(r["custo_total_mensal"] for r in resumos)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("📅 Provisão 13º/mês",   formatar_moeda(total_13))
    c2.metric("🏖️ Provisão Férias/mês", formatar_moeda(total_fer))
    c3.metric("🏦 FGTS Mensal",         formatar_moeda(total_fgts))
    c4.metric("📊 Total Encargos/mês",  formatar_moeda(total_enc))
    c5.metric("💸 Custo Total Equipe",  formatar_moeda(total_custo))



def _graficos_provisoes(resumos: list[dict]) -> None:
    """Renderiza gráficos visuais do dashboard de provisões trabalhistas."""
    if not resumos:
        return

    df = pd.DataFrame(resumos)

    col_bar, col_donut = st.columns([3, 2])

    # ── Gráfico 1: Barras empilhadas — custo por funcionário ─────────────────
    with col_bar:
        st.markdown("##### Custo real por colaborador")

        VERBAS = [
            ("Salário Base",    "salario_base",           "#378ADD"),
            ("13º + 1/3",       "provisao_13",            "#1D9E75"),
            ("Férias + 1/3",    "provisao_ferias",        "#5DCAA5"),
            ("FGTS + Multa",    "provisao_fgts",          "#EF9F27"),
            ("INSS Patronal",   "provisao_inss_patronal", "#D85A30"),
            ("RAT + Terceiros", "provisao_rat_terceiros", "#F0997B"),
        ]

        fig = go.Figure()
        for label, col, cor in VERBAS:
            valores = df[col].tolist() if col in df.columns else [0] * len(df)
            # agrupa 13_terco e ferias_terco no item anterior
            if col == "provisao_13":
                valores = (df["provisao_13"] + df["provisao_13_terco"]).tolist()
            elif col == "provisao_ferias":
                valores = (df["provisao_ferias"] + df["provisao_ferias_terco"]).tolist()
            elif col == "provisao_fgts":
                valores = (df["provisao_fgts"] + df["provisao_multa_fgts"]).tolist()

            fig.add_trace(go.Bar(
                name=label,
                x=df["nome"].tolist(),
                y=valores,
                marker_color=cor,
                hovertemplate=f"<b>%{{x}}</b><br>{label}: R$ %{{y:,.2f}}<extra></extra>",
            ))

        fig.update_layout(
            barmode="stack",
            height=340,
            margin=dict(t=10, b=60, l=0, r=0),
            legend=dict(
                orientation="h", yanchor="bottom", y=-0.45,
                xanchor="center", x=0.5, font=dict(size=11),
            ),
            xaxis=dict(tickangle=-35, tickfont=dict(size=10)),
            yaxis=dict(tickprefix="R$ ", tickformat=",.0f"),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        _plotly_chart(fig, use_container_width=True)

    # ── Gráfico 2: Donut — distribuição dos encargos ─────────────────────────
    with col_donut:
        st.markdown("##### Composição dos encargos")

        total_13t   = df["provisao_13"].sum() + df["provisao_13_terco"].sum()
        total_fert  = df["provisao_ferias"].sum() + df["provisao_ferias_terco"].sum()
        total_fgts  = df["provisao_fgts"].sum() + df["provisao_multa_fgts"].sum()
        total_inss  = df["provisao_inss_patronal"].sum()
        total_rat   = df["provisao_rat_terceiros"].sum()

        labels = ["13º + 1/3", "Férias + 1/3", "FGTS + Multa", "INSS Patronal", "RAT + Terceiros"]
        values = [total_13t, total_fert, total_fgts, total_inss, total_rat]
        cores  = ["#1D9E75", "#5DCAA5", "#EF9F27", "#D85A30", "#F0997B"]

        fig2 = go.Figure(go.Pie(
            labels=labels,
            values=values,
            hole=0.52,
            marker=dict(colors=cores, line=dict(color="white", width=1.5)),
            textinfo="percent",
            hovertemplate="<b>%{label}</b><br>R$ %{value:,.2f}<br>%{percent}<extra></extra>",
        ))
        total_enc = sum(values)
        fig2.add_annotation(
            text=f"R$ {total_enc:,.0f}",
            x=0.5, y=0.5, showarrow=False,
            font=dict(size=13, color="#444"),
        )
        fig2.update_layout(
            height=340,
            margin=dict(t=10, b=10, l=0, r=0),
            legend=dict(orientation="v", font=dict(size=11)),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            showlegend=True,
        )
        _plotly_chart(fig2, use_container_width=True)

    # ── Gráfico 3: Barras horizontais — custo total por equipe ───────────────
    if "equipe" in df.columns and df["equipe"].nunique() > 1:
        st.markdown("##### Custo total por equipe")
        df_equipe = (
            df.groupby("equipe")[["salario_base", "total_encargos"]]
            .sum()
            .reset_index()
            .sort_values("total_encargos", ascending=True)
        )
        fig3 = go.Figure()
        fig3.add_trace(go.Bar(
            name="Salário Base",
            y=df_equipe["equipe"].tolist(),
            x=df_equipe["salario_base"].tolist(),
            orientation="h",
            marker_color="#378ADD",
            hovertemplate="<b>%{y}</b><br>Salário: R$ %{x:,.2f}<extra></extra>",
        ))
        fig3.add_trace(go.Bar(
            name="Encargos",
            y=df_equipe["equipe"].tolist(),
            x=df_equipe["total_encargos"].tolist(),
            orientation="h",
            marker_color="#D85A30",
            hovertemplate="<b>%{y}</b><br>Encargos: R$ %{x:,.2f}<extra></extra>",
        ))
        fig3.update_layout(
            barmode="stack",
            height=max(200, len(df_equipe) * 44),
            margin=dict(t=10, b=10, l=0, r=0),
            xaxis=dict(tickprefix="R$ ", tickformat=",.0f"),
            legend=dict(orientation="h", yanchor="bottom", y=-0.22,
                        xanchor="center", x=0.5),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        _plotly_chart(fig3, use_container_width=True)

    # ── Alerta: % encargos acima da média ────────────────────────────────────
    media_pct = df["percentual_encargos"].mean() if not df.empty else 0
    acima = df[df["percentual_encargos"] > media_pct + 10]
    if not acima.empty:
        nomes_alerta = ", ".join(acima["nome"].tolist())
        st.warning(
            f"⚠️ {len(acima)} colaborador(es) com encargos acima da média da equipe "
            f"({media_pct:.1f}%): **{nomes_alerta}**. Verifique se o salário base está correto."
        )



