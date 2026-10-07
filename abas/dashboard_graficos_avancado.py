# -*- coding: utf-8 -*-
"""
Análise Avançada do Dashboard (temporal, dia da semana, turnos, tabela analítica).
Extraído de abas/dashboard_graficos.py; os nomes continuam importáveis de lá.
"""
import streamlit as st
import pandas as pd
from datetime import date
from typing import Optional

try:
    from utils.download_utils import plotly_chart as _plotly_chart
except ImportError:
    from download_utils import plotly_chart as _plotly_chart

try:
    from abas.dashboard_dados import (
        _AZUL, _AZUL_MED, _AZUL_CLA, _VERDE, _LARANJA, _VERMELHO, _CINZA,
    )
    from abas.dashboard_graficos import _importar_plotly, _plotly_layout, go
except ImportError:
    from dashboard_dados import (
        _AZUL, _AZUL_MED, _AZUL_CLA, _VERDE, _LARANJA, _VERMELHO, _CINZA,
    )
    from dashboard_graficos import _importar_plotly, _plotly_layout, go


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO ANÁLISE AVANÇADA — integrada de dashboard_avancado.py
# Funcionalidades únicas: análise temporal, por turno, tabela analítica, CSV
# ─────────────────────────────────────────────────────────────────────────────

def _adv_agrupar_temporal(df: pd.DataFrame, agrupamento: str) -> pd.DataFrame:
    """Agrega registros por período para análise de tendência."""
    px, go, make_subplots = _importar_plotly()
    if df.empty or "data" not in df.columns:
        return pd.DataFrame()
    df = df.copy()
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    df = df.dropna(subset=["data"])
    cols = {c: "sum" for c in ["total_horas", "normal", "extra_50", "extra_100", "custo_extras"]
            if c in df.columns}
    if not cols:
        return pd.DataFrame()
    freq = {"Semanal": "W-MON", "Mensal": "ME"}.get(agrupamento, "D")
    return df.set_index("data").resample(freq).agg(cols).reset_index()


def _adv_fig_temporal(df_tempo: pd.DataFrame, agrupamento: str) -> Optional[go.Figure]:
    """Gráfico de área empilhada: normal vs extras ao longo do tempo."""
    px, go, make_subplots = _importar_plotly()
    if df_tempo.empty:
        return None
    fig = go.Figure()
    # Área normal
    fig.add_trace(go.Scatter(
        x=df_tempo["data"], y=df_tempo.get("normal", pd.Series(dtype=float)),
        name="Normal", mode="lines",
        line=dict(color=_VERDE, width=0),
        fill="tozeroy", fillcolor=f"rgba(46,125,50,0.18)",
        hovertemplate="%{x|%d/%m}<br>Normal: %{y:.1f}h<extra></extra>",
    ))
    # Extras 50%
    if "extra_50" in df_tempo.columns:
        fig.add_trace(go.Scatter(
            x=df_tempo["data"], y=df_tempo["extra_50"],
            name="Extra 50%", mode="lines",
            line=dict(color=_LARANJA, width=1.5),
            fill="tozeroy", fillcolor=f"rgba(230,81,0,0.15)",
            hovertemplate="%{x|%d/%m}<br>Extra 50%%: %{y:.1f}h<extra></extra>",
        ))
    # Extras 100%
    if "extra_100" in df_tempo.columns:
        fig.add_trace(go.Scatter(
            x=df_tempo["data"], y=df_tempo["extra_100"],
            name="Extra 100%", mode="lines",
            line=dict(color=_VERMELHO, width=1.5),
            fill="tozeroy", fillcolor=f"rgba(198,40,40,0.12)",
            hovertemplate="%{x|%d/%m}<br>Extra 100%%: %{y:.1f}h<extra></extra>",
        ))
    _plotly_layout(fig, f"Evolução de horas — agrupamento {agrupamento}", height=340)
    fig.update_xaxes(tickformat="%d/%m" if agrupamento == "Diário" else "%b/%Y")
    return fig


def _adv_fig_heatmap_dia_semana(df: pd.DataFrame) -> Optional[go.Figure]:
    """Heatmap: média de horas por dia da semana (visão de padrão de trabalho)."""
    px, go, make_subplots = _importar_plotly()
    if df.empty or "dia_semana_num" not in df.columns:
        return None
    dias_pt = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    media = (
        df.groupby("dia_semana_num")["total_horas"].mean()
        .reindex(range(7)).fillna(0)
    )
    cores = [_VERDE if v <= 8 else _LARANJA if v <= 10 else _VERMELHO
             for v in media.values]
    fig = go.Figure(go.Bar(
        x=dias_pt, y=media.values,
        marker_color=cores,
        text=[f"{v:.1f}h" for v in media.values],
        textposition="outside",
        hovertemplate="%{x}<br>Média: %{y:.2f}h<extra></extra>",
    ))
    _plotly_layout(fig, "Média de horas por dia da semana", height=320)
    fig.update_yaxes(range=[0, max(media.max() * 1.25, 10)])
    fig.add_hline(y=8, line_dash="dash", line_color=_CINZA,
                  annotation_text="Jornada padrão 8h",
                  annotation_position="top right")
    return fig


def _adv_fig_turno_custo(df_f: pd.DataFrame) -> Optional[go.Figure]:
    """Barras horizontais: custo de folha base por turno."""
    px, go, make_subplots = _importar_plotly()
    if df_f.empty or "turno" not in df_f.columns:
        return None
    df_t = (
        df_f.groupby("turno")
        .agg(custo=("salario_base", "sum"), qtd=("nome", "count"))
        .reset_index()
        .sort_values("custo", ascending=True)
    )
    fig = make_subplots(rows=1, cols=2, subplot_titles=("Custo folha base (R$)", "Qtd. funcionários"))
    from utils.formatadores import formatar_moeda as _fmt_custo  # ✅ FIX: usa fonte canônica
    fig.add_trace(go.Bar(
        y=df_t["turno"], x=df_t["custo"], orientation="h",
        marker_color=_AZUL_MED, name="Custo",
        text=[_fmt_custo(v) for v in df_t["custo"]],
        textposition="outside",
        hovertemplate="%{y}<br>R$ %{x:,.2f}<extra></extra>",
    ), row=1, col=1)
    fig.add_trace(go.Bar(
        y=df_t["turno"], x=df_t["qtd"], orientation="h",
        marker_color=_AZUL_CLA, name="Qtd.",
        text=df_t["qtd"], textposition="outside",
        hovertemplate="%{y}<br>%{x} pessoas<extra></extra>",
    ), row=1, col=2)
    _plotly_layout(fig, "Distribuição por turno", height=320)
    fig.update_layout(showlegend=False, bargap=0.3)
    return fig


def _adv_fig_extras_pizza(df: pd.DataFrame) -> Optional[go.Figure]:
    """Donut: proporção normal / extra 50% / extra 100%."""
    px, go, make_subplots = _importar_plotly()
    if df.empty:
        return None
    normal  = pd.to_numeric(df.get("normal", 0),    errors="coerce").fillna(0).sum()
    e50     = pd.to_numeric(df.get("extra_50", 0),  errors="coerce").fillna(0).sum()
    e100    = pd.to_numeric(df.get("extra_100", 0), errors="coerce").fillna(0).sum()
    total   = normal + e50 + e100
    if total <= 0:
        return None
    fig = go.Figure(go.Pie(
        labels=["Normais", "Extras 50%", "Extras 100%"],
        values=[normal, e50, e100],
        hole=0.55,
        marker_colors=[_VERDE, _LARANJA, _VERMELHO],
        textinfo="label+percent",
        hovertemplate="%{label}<br>%{value:.1f}h (%{percent})<extra></extra>",
        textfont_size=12,
    ))
    _plotly_layout(fig, "Composição de horas", height=320)
    fig.add_annotation(
        text=f"<b>{total:.0f}h</b><br>total",
        x=0.5, y=0.5, showarrow=False,
        font=dict(size=14, color=_AZUL),
        xanchor="center", yanchor="middle",
    )
    return fig


def _adv_fig_ranking_enriquecido(df: pd.DataFrame) -> Optional[go.Figure]:
    """Ranking de extras com % sobre total — barras horizontais + linha de %."""
    px, go, make_subplots = _importar_plotly()
    if df.empty or "nome" not in df.columns:
        return None
    df_rank = (
        df.groupby("nome")
        .agg(total_h=("total_horas", "sum"),
             normal=("normal", "sum"),
             e50=("extra_50", "sum"),
             e100=("extra_100", "sum"))
        .reset_index()
    )
    df_rank["extra_total"] = df_rank["e50"] + df_rank["e100"]
    df_rank["pct"] = (df_rank["extra_total"] / df_rank["total_h"].replace(0, 1) * 100).round(1)
    df_rank = df_rank.sort_values("extra_total", ascending=True).tail(10)

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(
        y=df_rank["nome"], x=df_rank["e50"],
        name="Extra 50%", orientation="h",
        marker_color=_LARANJA,
        hovertemplate="%{y}<br>Extra 50%%: %{x:.1f}h<extra></extra>",
    ), secondary_y=False)
    fig.add_trace(go.Bar(
        y=df_rank["nome"], x=df_rank["e100"],
        name="Extra 100%", orientation="h",
        marker_color=_VERMELHO,
        hovertemplate="%{y}<br>Extra 100%%: %{x:.1f}h<extra></extra>",
    ), secondary_y=False)
    fig.add_trace(go.Scatter(
        y=df_rank["nome"], x=df_rank["pct"],
        name="% extras", mode="markers",
        marker=dict(symbol="diamond", size=9, color=_AZUL,
                    line=dict(width=1.5, color="white")),
        hovertemplate="%{y}<br>%{x:.1f}% do total<extra></extra>",
    ), secondary_y=True)
    _plotly_layout(fig, "Top extras — horas e % do total (◆)", height=max(280, len(df_rank)*32))
    fig.update_layout(barmode="stack", bargap=0.25)
    fig.update_yaxes(secondary_y=True, title_text="% extras", showgrid=False)
    return fig


def _adv_tabela_analitica(df: pd.DataFrame) -> None:
    """Tabela detalhada com todas as colunas e download CSV."""
    if df.empty:
        st.info("Sem registros no período selecionado.")
        return
    cols_show = [c for c in
                 ["nome", "data", "turno", "entrada", "saida",
                  "total_horas", "normal", "extra_50", "extra_100",
                  "custo_extras", "observacao"]
                 if c in df.columns]
    df_exib = df[cols_show].copy()
    df_exib = df_exib.sort_values(["nome", "data"] if "nome" in df_exib.columns else ["data"])

    # Adiciona coluna % extra
    if "total_horas" in df_exib.columns:
        e_tot = (df_exib.get("extra_50", 0).fillna(0)
                 + df_exib.get("extra_100", 0).fillna(0))
        df_exib.insert(len(df_exib.columns), "pct_extra",
                       (e_tot / df_exib["total_horas"].replace(0, 1) * 100).round(1))

    col_cfg = {}
    if "data" in cols_show:
        col_cfg["data"] = st.column_config.DateColumn("Data", format="DD/MM/YYYY")
    for c, lbl in [("total_horas","Total (h)"), ("normal","Normal (h)"),
                   ("extra_50","Extra 50%"), ("extra_100","Extra 100%"),
                   ("custo_extras","Custo extras (R$)"), ("pct_extra","% extra")]:
        if c in df_exib.columns:
            fmt = "%.2f" if c != "pct_extra" else "%.1f%%"
            col_cfg[c] = st.column_config.NumberColumn(lbl, format=fmt)

    st.dataframe(df_exib, use_container_width=True, hide_index=True,
                 column_config=col_cfg)

    # Download CSV
    csv = df_exib.to_csv(index=False, encoding="utf-8-sig")
    st.download_button(
        "⬇️ Baixar tabela (CSV)",
        data=csv,
        file_name=f"analise_ponto_{date.today()}.csv",
        mime="text/csv",
        use_container_width=False,
    )


def _secao_analise_avancada(df_r: pd.DataFrame, df_f: pd.DataFrame) -> None:
    """
    Seção de Análise Avançada integrada ao Dashboard principal.
    Funcionalidades únicas: tendência temporal, heatmap dia/semana,
    distribuição por turno, tabela analítica completa com CSV.
    """
    with st.expander("📈 Análise Avançada — Temporal · Turnos · Tabela detalhada",
                     expanded=False):
        if df_r.empty:
            st.info("Sem registros de ponto no período selecionado para análise avançada.")
            return

        # O Streamlit executa o corpo do expander mesmo fechado: sem esta chave,
        # os 5 gráficos + tabela eram montados a cada clique no Dashboard.
        if not st.toggle("Carregar análise avançada", key="adv_carregar",
                         help="Monta os gráficos desta seção (fica ligado até você desligar)."):
            st.caption("Ligue a chave acima para carregar os gráficos e a tabela detalhada.")
            return

        # ── Controles ─────────────────────────────────────────────────────
        ctrl1, ctrl2 = st.columns([1, 3])
        with ctrl1:
            agrupamento = st.radio(
                "Agrupar por",
                ["Diário", "Semanal", "Mensal"],
                index=1,
                key="adv_agrupamento",
                horizontal=False,
            )
        with ctrl2:
            st.caption(
                "Análise detalhada dos padrões de trabalho: tendência temporal, "
                "comportamento por dia da semana, distribuição por turno e tabela "
                "completa para exportação."
            )

        st.divider()

        # ── Linha 1: Evolução temporal (largura total) ─────────────────────
        df_tempo = _adv_agrupar_temporal(df_r, agrupamento)
        fig_temp = _adv_fig_temporal(df_tempo, agrupamento)
        if fig_temp:
            _plotly_chart(fig_temp, use_container_width=True)

        # ── Linha 2: Heatmap dia-semana | Donut composição ─────────────────
        col_heat, col_donut = st.columns(2)
        with col_heat:
            fig_heat = _adv_fig_heatmap_dia_semana(df_r)
            if fig_heat:
                _plotly_chart(fig_heat, use_container_width=True)
            else:
                st.info("Heatmap indisponível.")
        with col_donut:
            fig_donut = _adv_fig_extras_pizza(df_r)
            if fig_donut:
                _plotly_chart(fig_donut, use_container_width=True)
            else:
                st.info("Composição indisponível.")

        # ── Linha 3: Ranking enriquecido | Distribuição por turno ──────────
        col_rank, col_turno = st.columns(2)
        with col_rank:
            fig_rank = _adv_fig_ranking_enriquecido(df_r)
            if fig_rank:
                _plotly_chart(fig_rank, use_container_width=True)
            else:
                st.info("Ranking indisponível.")
        with col_turno:
            fig_turno = _adv_fig_turno_custo(df_f)
            if fig_turno:
                _plotly_chart(fig_turno, use_container_width=True)
            else:
                st.info("Dados de turno indisponíveis.")

        # ── Tabela analítica completa ──────────────────────────────────────
        st.divider()
        st.subheader("📋 Tabela Analítica Completa")
        _adv_tabela_analitica(df_r)
