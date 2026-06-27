# -*- coding: utf-8 -*-
"""
utils/analytics_ia_avancado.py
================================
Módulo de IA avançada — Sistema Kitagawa.

Funcionalidades:
  1. aba_previsao_turnover()    — Score de risco de pedido de demissão por funcionário
  2. aba_sazonalidade_ia()      — Análise de sazonalidade safra/entressafra com projeção
  3. aba_cid_ia()               — Análise de absenteísmo por CID com detecção de padrões

Uso em app.py:
    from utils.analytics_ia_avancado import (
        aba_previsao_turnover,
        aba_sazonalidade_ia,
        aba_cid_ia,
    )
    # roteamento:
    #   "Risco de Turnover"   → aba_previsao_turnover()
    #   "Sazonalidade IA"     → aba_sazonalidade_ia()
    #   "Absenteísmo por CID" → aba_cid_ia()
"""
from __future__ import annotations
from utils.cache import TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO

import logging
import os
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st
from utils.download_utils import plotly_chart as _plotly_chart


from utils.db import get_connection

logger = logging.getLogger(__name__)

_MESES_PT = [
    "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
    "Jul", "Ago", "Set", "Out", "Nov", "Dez",
]


# ─────────────────────────────────────────────────────────────────────────────
# HELPER: chamada à API Anthropic
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# Camada de dados e IA extraída para analytics_modelos.py
# ─────────────────────────────────────────────────────────────────────────────
try:
    # Estrutura real: utils/analytics_modelos.py (mesmo pacote)
    from utils.analytics_modelos import (  # noqa: F401
        _chamar_claude, _coletar_dados_turnover, _ia_turnover,
        _coletar_dados_sazonalidade, _ia_sazonalidade,
        _coletar_dados_cid, _ia_cid,
        aba_previsao_turnover, aba_sazonalidade_ia,
    )
except ImportError:
    # Fallback flat (testes com _FlatAliasFinder)
    from analytics_modelos import (  # noqa: F401
        _chamar_claude, _coletar_dados_turnover, _ia_turnover,
        _coletar_dados_sazonalidade, _ia_sazonalidade,
        _coletar_dados_cid, _ia_cid,
        aba_previsao_turnover, aba_sazonalidade_ia,
    )


def aba_cid_ia() -> None:
    """Aba de análise de absenteísmo por CID com IA."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    import plotly.express as px
    import plotly.graph_objects as go

    cabecalho_pagina(
        "Análise de Absenteísmo por CID",
        subtitulo=(
            "Detecta padrões de adoecimento, riscos ocupacionais e comportamentos "
            "suspeitos nos atestados médicos. IA identifica causas e sugere prevenção."
        ),
        icone="🩺",
    )

    # ── Navegação cruzada ────────────────────────────────────────────────────
    _cc1, _cc2, _cc3 = st.columns(3)
    with _cc1:
        if st.button("📉 Relatório de Absenteísmo →", key="cid_goto_abs", use_container_width=True,
                     help="Abre 📉 Absenteísmo com filtros por período e funcionário"):
            st.session_state["_navegar_para_aba"] = "Absenteísmo"
            st.rerun()
    with _cc2:
        if st.button("🩺 Registrar Atestados →", key="cid_goto_atest", use_container_width=True,
                     help="Abre Atestados para registrar novos atestados com CID"):
            st.session_state["_navegar_para_aba"] = "Atestados"
            st.rerun()
    with _cc3:
        if st.button("📊 KPI no Dashboard →", key="cid_goto_dash", use_container_width=True,
                     help="Dashboard → Taxa de Absenteísmo (últimos 30 dias)"):
            st.session_state["_navegar_para_aba"] = "Dashboard"
            st.rerun()
    divisor_secao()

    col_c1, col_c2 = st.columns(2)
    with col_c1:
        meses = st.slider("Período de análise (meses)", 3, 24, 12, key="cid_meses")
    with col_c2:
        st.info("💡 Dica: Picos de atestados na segunda-feira podem indicar absenteísmo oportunístico.")

    with st.spinner("Carregando dados de atestados..."):
        df = _coletar_dados_cid(meses)

    if df.empty:
        st.info("📋 Nenhum atestado cadastrado com CID no período. "
                "Registre atestados em **Atestados Médicos** para usar esta análise.")
        return

    total_at   = len(df)
    total_dias = int(df["dias"].sum())
    n_func     = df["nome"].nunique()
    n_cids     = df["cid_base"].nunique()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("📋 Total atestados",   total_at)
    k2.metric("📅 Dias de afastamento", total_dias)
    k3.metric("👤 Funcionários",       n_func)
    k4.metric("🏥 CIDs distintos",     n_cids)

    divisor_secao()

    # ── Gráficos principais ───────────────────────────────────────────────────
    col_g1, col_g2 = st.columns(2)

    with col_g1:
        por_grupo = (
            df.groupby("grupo_cid")
            .agg(dias=("dias","sum"), atestados=("nome","count"))
            .reset_index()
            .sort_values("dias", ascending=False)
        )
        fig_pie = px.pie(
            por_grupo, values="dias", names="grupo_cid",
            title="🏥 Dias de afastamento por grupo CID",
            color_discrete_sequence=px.colors.qualitative.Set3,
        )
        fig_pie.update_layout(height=320, margin=dict(t=50,b=10,l=10,r=10))
        _plotly_chart(fig_pie, use_container_width=True)

    with col_g2:
        _dias_pt = ["Seg","Ter","Qua","Qui","Sex","Sáb","Dom"]
        por_dia = (
            df.groupby("dia_semana").agg(atestados=("nome","count")).reset_index()
        )
        por_dia["dia_nome"] = por_dia["dia_semana"].map(
            lambda d: _dias_pt[d] if 0 <= d <= 6 else "?"
        )
        # Ordena Seg→Dom
        por_dia = por_dia.sort_values("dia_semana")

        cores_dia = [
            "#ef4444" if r["dia_semana"] == 0  # segunda → suspeita
            else "#f97316" if r["dia_semana"] == 4   # sexta → suspeita
            else "#3b82f6"
            for _, r in por_dia.iterrows()
        ]
        fig_dia = go.Figure(go.Bar(
            x=por_dia["dia_nome"], y=por_dia["atestados"],
            marker_color=cores_dia,
            text=por_dia["atestados"], textposition="outside",
        ))
        fig_dia.add_annotation(
            text="🔴 Pico Segunda/Sexta<br>pode indicar oportunismo",
            xref="paper", yref="paper", x=0.98, y=0.97,
            showarrow=False, font=dict(size=10, color="#ef4444"),
            align="right",
        )
        fig_dia.update_layout(
            title="📅 Atestados por dia da semana",
            height=320, template="plotly_white",
            margin=dict(t=50,b=10,l=10,r=10),
            yaxis_title="Atestados",
        )
        _plotly_chart(fig_dia, use_container_width=True)

    # ── Top CIDs ─────────────────────────────────────────────────────────────
    st.markdown("#### 🔝 Top CIDs por dias de afastamento")
    por_cid = (
        df.groupby(["cid_base","descricao_cid","grupo_cid"])
        .agg(atestados=("nome","count"), dias=("dias","sum"),
             funcionarios=("nome","nunique"))
        .reset_index()
        .sort_values("dias", ascending=False)
        .head(10)
    )
    por_cid.columns = ["CID", "Descrição", "Grupo", "Atestados", "Dias", "Funcionários"]
    st.dataframe(por_cid, use_container_width=True, hide_index=True)

    # ── Funcionários recorrentes ──────────────────────────────────────────────
    recorrentes = (
        df.groupby("nome")
        .agg(n=("nome","count"), dias_total=("dias","sum"),
             cids=("cid_base", lambda x: ", ".join(sorted(x.unique())[:5])),
             equipe=("equipe", "first"))
        .reset_index()
        .query("n >= 2")
        .sort_values("dias_total", ascending=False)
    )
    if not recorrentes.empty:
        st.markdown("#### ⚠️ Funcionários com atestados recorrentes (≥2 no período)")
        recorrentes.columns = ["Nome","Atestados","Dias Totais","CIDs","Equipe"]
        st.dataframe(recorrentes, use_container_width=True, hide_index=True)

    divisor_secao()

    # ── IA ────────────────────────────────────────────────────────────────────
    st.markdown("### 🤖 Análise Médico-Ocupacional com IA")
    st.caption(
        "A IA age como médico do trabalho: identifica riscos ocupacionais "
        "por CID, detecta padrões suspeitos e recomenda ações preventivas com ROI estimado."
    )

    col_btn, col_info = st.columns([1, 2])
    with col_btn:
        gerar_cid = st.button(
            "🤖 Gerar Análise de Saúde Ocupacional",
            type="primary", use_container_width=True,
            key="btn_cid_ia",
        )
    with col_info:
        st.caption(
            f"**{total_at}** atestados | **{total_dias}** dias de afastamento | "
            f"**{n_cids}** CIDs distintos"
        )

    if gerar_cid:
        with st.spinner("Analisando perfil de saúde e gerando recomendações..."):
            resultado_cid = _ia_cid(df, meses)
        st.session_state["_ia_cid_result"] = resultado_cid

    if "_ia_cid_result" in st.session_state:
        st.markdown("---")
        st.markdown(st.session_state["_ia_cid_result"])
        if st.button("🗑️ Limpar análise", key="btn_cid_limpar"):
            del st.session_state["_ia_cid_result"]
            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# ENTRADA UNIFICADA — para uso em app.py como sub-abas
# ─────────────────────────────────────────────────────────────────────────────

def aba_ia_avancada() -> None:
    """
    Aba unificada de Analytics & IA — combina os painéis de faltas/atrasos
    (antes em analytics_ia.py) com as análises preditivas avançadas.

    Sub-abas:
      📊 Faltas & Atrasos  — padrão de atrasos + previsão de faltas com IA
      📉 Risco de Turnover — score por colaborador + plano de ação
      📊 Sazonalidade      — histórico mensal + projeção de demanda
      🩺 Absenteísmo CID   — análise de atestados por código CID
    """
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Analytics & Inteligência Artificial",
        subtitulo=(
            "Análise preditiva e diagnósticos baseados no histórico de ponto, "
            "atestados, ocorrências e banco de horas. "
            "Os painéis de texto analítico usam IA — configure `GROQ_API_KEY` (gratuito) "
            "ou `ANTHROPIC_API_KEY` (Claude) em ⚙️ Configurações → aba 🤖 IA."
        ),
        icone="🤖",
    )

    tab1, tab2, tab3, tab4, tab_ml = st.tabs([
        "📊 Faltas & Atrasos",
        "📉 Risco de Turnover",
        "📅 Sazonalidade",
        "🩺 Absenteísmo por CID",
        "🤖 Previsão ML",
    ])
    with tab1:
        _aba_faltas_atrasos()
    with tab2:
        aba_previsao_turnover()
    with tab3:
        aba_sazonalidade_ia()
    with tab4:
        aba_cid_ia()
    with tab_ml:
        from utils.previsao_ml import aba_previsao_ml
        aba_previsao_ml()


# ─────────────────────────────────────────────────────────────────────────────
# PAINEL DE FALTAS & ATRASOS (incorporado de analytics_ia.py)
# ─────────────────────────────────────────────────────────────────────────────

def _aba_faltas_atrasos() -> None:
    """
    Painel de faltas e atrasos — conteúdo migrado de analytics_ia.py.
    Detecta padrões recorrentes de atraso e gera previsão de faltas via IA.
    """
    try:
        import plotly.graph_objects as go
        import plotly.express as px
    except ImportError:
        st.error("Instale plotly: pip install plotly")
        return

    from utils.analytics_ia import (
        _historico_registros,
        _enriquecer,
        _detectar_padroes_atraso,
        _resumo_historico_por_func,
        _prever_faltas_ia,
    )

    st.subheader("📊 Faltas & Atrasos")
    st.caption(
        "Analisa o histórico de ponto para detectar padrões recorrentes de atraso "
        "e prever colaboradores com maior probabilidade de falta no próximo mês."
    )

    col_cfg1, col_cfg2 = st.columns(2)
    meses = col_cfg1.slider(
        "Meses de histórico", 2, 12, 6, key="fal_meses"
    )
    limiar_atraso = col_cfg2.slider(
        "Limiar de atraso (horas normais <)", 4.0, 7.5, 7.0, step=0.5,
        key="fal_limiar",
        help="Dias com menos que este valor de horas normais são considerados atraso.",
    )

    df_raw = _historico_registros(meses)
    if df_raw.empty:
        st.warning("⚠️ Nenhum registro de ponto encontrado para o período selecionado.")
        return

    df = _enriquecer(df_raw)
    df["e_atraso"] = (df["normal"] > 0) & (df["normal"] < limiar_atraso)

    n_func        = df["nome"].nunique()
    n_dias        = df["data"].nunique()
    total_faltas  = int(df["e_falta"].sum())
    total_atrasos = int(df["e_atraso"].sum())

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("👥 Colaboradores",  n_func)
    k2.metric("📅 Dias analisados", n_dias)
    k3.metric("❌ Total faltas",    total_faltas)
    k4.metric("⏰ Total atrasos",   total_atrasos)

    st.divider()

    # ── Padrão de Atrasos ────────────────────────────────────────────────────
    with st.expander("⏰ Padrão de Atrasos", expanded=True):
        padroes = _detectar_padroes_atraso(df)

        if padroes["por_dia"].empty:
            st.success("✅ Nenhum atraso detectado no período.")
        else:
            col_g1, col_g2 = st.columns(2)
            with col_g1:
                df_dia   = padroes["por_dia"]
                ordem_d  = ["Segunda","Terça","Quarta","Quinta","Sexta","Sábado","Domingo"]
                df_dia["ordem"] = df_dia["dia_semana"].apply(
                    lambda d: ordem_d.index(d) if d in ordem_d else 99
                )
                df_dia = df_dia.sort_values("ordem")
                fig_dia = px.bar(
                    df_dia, x="dia_semana", y="atrasos",
                    title="🗓️ Atrasos por dia da semana",
                    color="atrasos",
                    color_continuous_scale=["#fef9c3","#ef4444"],
                    labels={"dia_semana":"Dia","atrasos":"Ocorrências"},
                )
                fig_dia.update_layout(
                    height=280, showlegend=False,
                    margin=dict(t=40,b=10,l=10,r=10),
                    template="plotly_white", coloraxis_showscale=False,
                )
                _plotly_chart(fig_dia, use_container_width=True)

            with col_g2:
                if not padroes["por_turno"].empty:
                    fig_turno = px.pie(
                        padroes["por_turno"], names="turno", values="atrasos",
                        title="🔄 Atrasos por turno",
                        color_discrete_sequence=px.colors.qualitative.Set2,
                    )
                    fig_turno.update_layout(height=280, margin=dict(t=40,b=10,l=10,r=10))
                    _plotly_chart(fig_turno, use_container_width=True)

            if padroes["criticos"]:
                st.markdown(f"### 🚨 Padrão confirmado — {len(padroes['criticos'])} colaborador(es)")
                st.caption("Atrasa ≥ 3 vezes no mesmo dia da semana:")
                for nome in padroes["criticos"]:
                    det = padroes["detalhe_criticos"][
                        padroes["detalhe_criticos"]["nome"] == nome
                    ][["dia_semana","ocorrencias"]].head(3)
                    dias_str = ", ".join(
                        f"{r['dia_semana']} ({r['ocorrencias']}x)" for _, r in det.iterrows()
                    )
                    st.error(f"🔴 **{nome}** — {dias_str}")
            else:
                st.success("✅ Nenhum colaborador com padrão recorrente confirmado.")

            if not padroes["por_func"].empty:
                st.markdown("**📋 Detalhamento por funcionário**")
                st.dataframe(
                    padroes["por_func"].rename(columns={
                        "nome":"Funcionário","total_atrasos":"Total Atrasos",
                        "dias_afetados":"Dias afetados","pior_dia":"Dia mais frequente",
                    }),
                    hide_index=True, use_container_width=True,
                )

    st.divider()

    # ── Previsão de Faltas com IA ────────────────────────────────────────────
    with st.expander("🔮 Previsão de Faltas com IA", expanded=True):
        st.info(
            "A IA analisa o histórico de cada colaborador e prevê quais têm maior "
            "probabilidade de faltar no próximo mês, com recomendações preventivas.",
            icon="🤖",
        )

        resumos = _resumo_historico_por_func(df)
        if resumos:
            df_res = pd.DataFrame(resumos).sort_values("taxa_falta_pct", ascending=False)
            top10  = df_res.head(10)
            cores  = ["#ef4444" if t >= 20 else "#f97316" if t >= 10 else "#22c55e"
                      for t in top10["taxa_falta_pct"]]
            fig_prev = go.Figure(go.Bar(
                x=top10["taxa_falta_pct"],
                y=top10["nome"].apply(lambda n: n.split()[0]),
                orientation="h", marker_color=cores,
                text=top10["taxa_falta_pct"].apply(lambda v: f"{v:.1f}%"),
                textposition="outside",
            ))
            fig_prev.update_layout(
                title="📊 Taxa de falta histórica — Top 10",
                height=300, template="plotly_white",
                margin=dict(t=45,b=10,l=10,r=60),
                xaxis_title="Taxa de falta (%)",
                yaxis=dict(autorange="reversed"),
            )
            _plotly_chart(fig_prev, use_container_width=True)
            st.caption("🔴 ≥20% alto risco · 🟠 ≥10% médio risco · 🟢 <10% baixo risco")

        col_btn, col_info2 = st.columns([2, 3])
        with col_info2:
            st.caption(f"Análise: **{len(resumos)} colaboradores** · **{meses} meses**.")
        with col_btn:
            if st.button("🤖 Gerar Previsão com IA", type="primary", use_container_width=True, key="btn_prever_faltas_unif"):
                with st.spinner("Analisando padrões e gerando previsão..."):
                    resultado = _prever_faltas_ia(resumos, meses)
                st.session_state["_ia_previsao_faltas_unif"] = resultado

        if "_ia_previsao_faltas_unif" in st.session_state:
            st.markdown("---")
            st.markdown("### 📋 Análise da IA")
            st.markdown(st.session_state["_ia_previsao_faltas_unif"])
            if st.button("🗑️ Limpar análise", key="btn_limpar_ia_faltas_unif"):
                del st.session_state["_ia_previsao_faltas_unif"]
                st.rerun()
