# -*- coding: utf-8 -*-
"""
analytics_modelos_sazonalidade.py
===================================
Análise de sazonalidade safra/entressafra — dados + IA + aba Streamlit.
Extraído de analytics_modelos.py (sessão 10, 2026-06-17).
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import plotly_chart as _plotly_chart
except ImportError:
    from download_utils import plotly_chart as _plotly_chart

try:
    from utils.db import get_connection
    from utils.cache import TTL_LONGO
except Exception:
    try:
        from db import get_connection
        from cache import TTL_LONGO
    except Exception:
        get_connection = None
        TTL_LONGO = 3600

try:
    from formatadores import MESES_PT as _MESES_PT
except Exception:
    try:
        from utils.formatadores import MESES_PT as _MESES_PT
    except Exception:
        _MESES_PT = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho",
                     "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════════════════════
# ANÁLISE DE SAZONALIDADE
# ═════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=TTL_LONGO, show_spinner=False)
def _coletar_dados_sazonalidade(anos: int = 2):
    """Coleta horas trabalhadas e extras por mês/ano dos últimos N anos."""
    corte = (date.today() - timedelta(days=anos * 366)).strftime("%Y-%m-%d")
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT
                    strftime('%Y', data)          AS ano,
                    CAST(strftime('%m', data) AS INTEGER) AS mes,
                    f.equipe,
                    f.turno,
                    COUNT(*)                      AS dias_trabalhados,
                    SUM(COALESCE(r.normal, 0))    AS h_normal,
                    SUM(COALESCE(r.extra_50, 0))  AS h_extra_50,
                    SUM(COALESCE(r.extra_100, 0)) AS h_extra_100,
                    SUM(COALESCE(r.total_horas,0)) AS h_total
                FROM registros r
                LEFT JOIN funcionarios f ON UPPER(TRIM(f.nome)) = UPPER(TRIM(r.nome))
                WHERE r.data >= ? AND r.entrada != ''
                GROUP BY ano, mes, f.equipe, f.turno
                ORDER BY ano, mes
                """,
                conn, params=[corte],
            )

            try:
                df_per = pd.read_sql(
                    "SELECT periodo, data_inicio, data_fim FROM periodos_empresa ORDER BY data_inicio",
                    conn,
                )
            except Exception:
                df_per = pd.DataFrame(columns=["periodo", "data_inicio", "data_fim"])

        return df, df_per
    except Exception as e:
        logger.error("_coletar_dados_sazonalidade: %s", e)
        return pd.DataFrame(), pd.DataFrame()


def _ia_sazonalidade(df_mensal: pd.DataFrame, df_per: pd.DataFrame,
                     proximo_mes: int, proximo_ano: int) -> str:
    """Chama Claude com dados de sazonalidade e solicita projeção."""
    try:
        from utils.analytics_modelos import _chamar_claude
    except ImportError:
        from analytics_modelos import _chamar_claude

    linhas = []
    for _, r in df_mensal.iterrows():
        extras = r["h_extra_50"] + r["h_extra_100"]
        linhas.append(
            f"{_MESES_PT[int(r['mes'])-1]}/{r['ano']} | "
            f"H.Normal: {r['h_normal']:.0f}h | "
            f"H.Extras: {extras:.0f}h ({round(extras/max(r['h_total'],1)*100,1)}%) | "
            f"Dias trabalhados: {int(r['dias_trabalhados'])}"
        )

    periodos_str = "Nenhum período registrado."
    if not df_per.empty:
        periodos_str = "\n".join(
            f"• {r['periodo']}: {r['data_inicio']} → {r.get('data_fim','em aberto')}"
            for _, r in df_per.iterrows()
        )

    prompt = f"""Você é um especialista em planejamento de força de trabalho agroindustrial.

Analise os dados históricos de horas trabalhadas abaixo e:
1. **Identifique os padrões de sazonalidade** — quais meses são de alta/baixa demanda
2. **Correlacione com os períodos operacionais** cadastrados
3. **Projete a demanda para {_MESES_PT[proximo_mes-1]}/{proximo_ano}**
4. **Recomendações práticas** — férias, temporários, manutenção preventiva
5. **Alerta de riscos** — próximo mês de alta demanda

**HISTÓRICO MENSAL DE HORAS:**
{chr(10).join(linhas)}

**PERÍODOS OPERACIONAIS CADASTRADOS:**
{periodos_str}

Seja objetivo e use números concretos nas projeções. Responda em português."""

    return _chamar_claude(prompt, max_tokens=2000)


def aba_sazonalidade_ia() -> None:
    """Aba de análise de sazonalidade com projeção de demanda."""
    import plotly.graph_objects as go
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao

    cabecalho_pagina(
        "Análise de Sazonalidade — Safra & Entressafra",
        subtitulo=(
            "Identifica padrões históricos de demanda de horas, correlaciona com "
            "períodos operacionais e projeta a necessidade de força de trabalho."
        ),
        icone="📊",
    )

    col_c1, col_c2 = st.columns(2)
    with col_c1:
        anos = st.slider("Anos de histórico", 1, 3, 2, key="saz_anos")
    with col_c2:
        hoje = date.today()
        prox_mes = (hoje.month % 12) + 1
        prox_ano = hoje.year + (1 if prox_mes == 1 else 0)
        st.info(f"📅 Projeção para: **{_MESES_PT[prox_mes-1]}/{prox_ano}**")

    with st.spinner("Carregando histórico..."):
        resultado = _coletar_dados_sazonalidade(anos)
        if isinstance(resultado, tuple):
            df_raw, df_per = resultado
        else:
            df_raw, df_per = pd.DataFrame(), pd.DataFrame()

    if df_raw.empty:
        st.warning("⚠️ Dados insuficientes. Registre ponto por pelo menos 3 meses.")
        return

    df_raw["extras_total"] = df_raw["h_extra_50"] + df_raw["h_extra_100"]
    df_raw["pct_extras"]   = (
        df_raw["extras_total"] / df_raw["h_total"].replace(0, 1) * 100
    ).round(1)
    df_raw["periodo_label"] = (
        df_raw["mes"].apply(lambda m: _MESES_PT[int(m)-1]) + "/" + df_raw["ano"].astype(str)
    )

    df_mensal = (
        df_raw.groupby(["ano", "mes", "periodo_label"])
        .agg(
            h_normal=("h_normal", "sum"),
            h_extra_50=("h_extra_50", "sum"),
            h_extra_100=("h_extra_100", "sum"),
            h_total=("h_total", "sum"),
            dias_trabalhados=("dias_trabalhados", "sum"),
        )
        .reset_index()
        .sort_values(["ano", "mes"])
    )
    df_mensal["extras_total"] = df_mensal["h_extra_50"] + df_mensal["h_extra_100"]
    df_mensal["pct_extras"]   = (
        df_mensal["extras_total"] / df_mensal["h_total"].replace(0, 1) * 100
    ).round(1)

    fig = go.Figure()
    fig.add_trace(go.Bar(x=df_mensal["periodo_label"], y=df_mensal["h_normal"],
                         name="Horas Normais", marker_color="#3b82f6"))
    fig.add_trace(go.Bar(x=df_mensal["periodo_label"], y=df_mensal["h_extra_50"],
                         name="Extras 50%", marker_color="#f97316"))
    fig.add_trace(go.Bar(x=df_mensal["periodo_label"], y=df_mensal["h_extra_100"],
                         name="Extras 100%", marker_color="#ef4444"))
    fig.update_layout(
        barmode="stack", title="📈 Distribuição de Horas por Mês",
        height=360, template="plotly_white",
        margin=dict(t=50, b=40, l=10, r=10),
        xaxis_tickangle=-45, yaxis_title="Horas",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    _plotly_chart(fig, width="stretch")

    col_h1, col_h2 = st.columns(2)
    with col_h1:
        top_alta = df_mensal.nlargest(3, "extras_total")
        st.markdown("#### 🔥 Meses de maior demanda")
        for _, r in top_alta.iterrows():
            st.metric(r["periodo_label"], f"{num_br(r['extras_total'], '.0f')}h extras",
                      delta=f"{num_br(r['pct_extras'], '.1f')}% do total")
    with col_h2:
        top_baixa = df_mensal.nsmallest(3, "extras_total")
        st.markdown("#### 🌿 Meses de menor demanda")
        for _, r in top_baixa.iterrows():
            st.metric(r["periodo_label"], f"{num_br(r['extras_total'], '.0f')}h extras",
                      delta=f"{num_br(r['pct_extras'], '.1f')}% do total")

    if not df_per.empty:
        st.divider()
        st.markdown("#### 🗓️ Períodos Operacionais Cadastrados")
        st.dataframe(df_per.rename(columns={
            "periodo": "Período", "data_inicio": "Início", "data_fim": "Fim",
        }), width="stretch", hide_index=True)

    divisor_secao()
    st.markdown("### 🤖 Projeção e Recomendações com IA")

    col_btn, col_info = st.columns([1, 2])
    with col_btn:
        gerar_saz = st.button("🤖 Gerar Análise de Sazonalidade",
                               type="primary", width="stretch", key="btn_saz_ia")
    with col_info:
        st.caption(f"Histórico de **{len(df_mensal)} meses** | Total: **{df_mensal['h_total'].sum():.0f}h**")

    if gerar_saz:
        with st.spinner("Analisando sazonalidade e gerando projeções..."):
            resultado_ia = _ia_sazonalidade(df_mensal, df_per, prox_mes, prox_ano)
        st.session_state["_ia_sazonalidade_result"] = resultado_ia

    if "_ia_sazonalidade_result" in st.session_state:
        st.markdown("---")
        st.markdown(st.session_state["_ia_sazonalidade_result"])
        if st.button("🗑️ Limpar análise", key="btn_saz_limpar"):
            del st.session_state["_ia_sazonalidade_result"]
            st.rerun()
