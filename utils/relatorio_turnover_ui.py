# -*- coding: utf-8 -*-
"""
relatorio_turnover_ui.py
=========================
Camada de UI para o relatório de turnover — gráficos Plotly + aba Streamlit.
Extraído de relatorio_turnover.py (sessão 10, 2026-06-17).
Lógica de dados/cálculo permanece em relatorio_turnover.py.
"""
from __future__ import annotations

import logging
import math
from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.download_utils import download_button as _dl_button
    from utils.relatorio_turnover import (
        _coletar_todos_funcionarios, _coletar_demitidos,
        calcular_headcount_mensal, calcular_distribuicao_motivos,
        calcular_por_equipe, calcular_por_funcao, calcular_kpis,
        exportar_excel, exportar_pdf,
        _fmt_brl, _fmt_meses,
        MOTIVOS_SAIDA, _FATOR_CUSTO_REPOSICAO,
    )
except ImportError:
    from db import get_connection
    from download_utils import download_button as _dl_button
    from relatorio_turnover import (
        _coletar_todos_funcionarios, _coletar_demitidos,
        calcular_headcount_mensal, calcular_distribuicao_motivos,
        calcular_por_equipe, calcular_por_funcao, calcular_kpis,
        exportar_excel, exportar_pdf,
        _fmt_brl, _fmt_meses,
        MOTIVOS_SAIDA, _FATOR_CUSTO_REPOSICAO,
    )


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)


def _grafico_turnover_mensal(df_hc: pd.DataFrame, ano: int) -> None:
    """Gráfico de barras + linha de taxa de turnover mensal."""
    try:
        import plotly.graph_objects as go
    except ImportError:
        st.info("Instale plotly: pip install plotly")
        return

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Desligados", x=df_hc["mes_label"], y=df_hc["desligados"],
        marker_color="#C0392B", opacity=0.85, yaxis="y",
    ))
    fig.add_trace(go.Bar(
        name="Admitidos", x=df_hc["mes_label"], y=df_hc["admitidos"],
        marker_color="#27AE60", opacity=0.65, yaxis="y",
    ))
    fig.add_trace(go.Scatter(
        name="Taxa (%)", x=df_hc["mes_label"], y=df_hc["taxa_turnover"],
        mode="lines+markers",
        line=dict(color="#2E5FA3", width=2.5),
        marker=dict(size=7, color="#2E5FA3"),
        yaxis="y2",
    ))
    fig.update_layout(
        title=dict(text=f"Movimentação mensal — {ano}", font_size=13, x=0),
        barmode="group",
        xaxis=dict(title="", showgrid=False),
        yaxis=dict(title="Funcionários", showgrid=True, gridcolor="rgba(0,0,0,0.06)"),
        yaxis2=dict(title="Taxa de turnover (%)", overlaying="y", side="right",
                    showgrid=False, tickformat=".1f", ticksuffix="%"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        plot_bgcolor="white", paper_bgcolor="rgba(0,0,0,0)",
        height=340, margin=dict(l=8, r=8, t=44, b=8),
    )
    st.plotly_chart(fig, width="stretch")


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
        x=df_mot["total"], y=df_mot["motivo"], orientation="h",
        marker_color=cores[:len(df_mot)],
        text=[f"{row['total']} ({row['percentual']:.1f}%)" for _, row in df_mot.iterrows()],
        textposition="outside",
    ))
    fig.update_layout(
        title=dict(text="Distribuição por motivo de saída", font_size=13, x=0),
        xaxis=dict(title="Desligamentos", showgrid=True, gridcolor="rgba(0,0,0,0.07)"),
        yaxis=dict(autorange="reversed"),
        plot_bgcolor="white", paper_bgcolor="rgba(0,0,0,0)",
        height=max(240, len(df_mot) * 42 + 80),
        margin=dict(l=8, r=60, t=44, b=8),
    )
    st.plotly_chart(fig, width="stretch")


def _painel_editar_motivo(df_demitidos: pd.DataFrame) -> None:
    """Permite registrar/corrigir motivo de saída para demissões sem motivo."""
    sem_motivo = df_demitidos[
        df_demitidos["motivo_saida"].isin(["Não informado", "", None])
    ]
    if sem_motivo.empty:
        return

    with st.expander(
        f"✏️ {len(sem_motivo)} desligamento(s) sem motivo — clique para preencher",
        expanded=False,
    ):
        nome_sel = st.selectbox("Funcionário", sem_motivo["nome"].tolist(), key="tv_ed_nome")
        motivo_novo = st.selectbox("Motivo de saída", MOTIVOS_SAIDA, key="tv_ed_motivo")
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
    """Aba principal de Relatório de Turnover."""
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
        gerar = st.button("🔍 Gerar", type="primary", width="stretch", key="tv_gerar")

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

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("👥 Desligamentos",        kpis["total_desligados"])
    k2.metric("📊 Turnover acum.",       f"{num_br(kpis['taxa_anual'], '.1f')}%",
              delta="acima do ideal" if kpis["taxa_anual"] > 15 else "dentro do esperado",
              delta_color="inverse" if kpis["taxa_anual"] > 15 else "normal")
    k3.metric("⏱️ Tempo médio",          _fmt_meses(kpis["tempo_medio_meses"]))
    k4.metric("💰 Custo reposição est.", _fmt_brl(kpis["custo_estimado"]),
              help=f"Estimativa: {_FATOR_CUSTO_REPOSICAO}× salário mensal (referência SHRM)")
    k5.metric("📅 Pico de saídas",
              f"{kpis['pico_mes']} ({kpis['pico_desligados']})")

    st.divider()

    tab_mensal, tab_distrib, tab_tempo, tab_lista = st.tabs([
        "📈 Evolução mensal", "🍕 Distribuição", "⏱️ Tempo de casa", "📋 Registros",
    ])

    with tab_mensal:
        _grafico_turnover_mensal(df_hc, ano_sel)
        df_hc_exib = df_hc.copy()
        df_hc_exib["taxa_turnover"] = df_hc_exib["taxa_turnover"].apply(lambda v: f"{v:.2f}%")
        df_hc_exib.columns = ["Mês", "Rótulo", "Ativos (início)", "Admitidos", "Desligados", "Taxa Turnover"]
        st.dataframe(
            df_hc_exib[["Rótulo","Ativos (início)","Admitidos","Desligados","Taxa Turnover"]].rename(
                columns={"Rótulo":"Mês"}),
            width="stretch", hide_index=True,
        )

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
                df_eq_exib.columns = ["Equipe", "Desligamentos", "Tempo Médio", "Custo Est."]
                st.dataframe(df_eq_exib, width="stretch", hide_index=True)
            st.markdown("##### Por função")
            if not df_fnc.empty:
                st.dataframe(
                    df_fnc.rename(columns={"funcao": "Função", "desligamentos": "Desligamentos"}),
                    width="stretch", hide_index=True,
                )
        _painel_editar_motivo(df_dem)

    with tab_tempo:
        validos = df_dem["meses_empresa"].dropna()
        if validos.empty:
            st.info("Datas de admissão não disponíveis.")
        else:
            try:
                import plotly.graph_objects as go
                fig_hist = go.Figure(go.Histogram(
                    x=validos, nbinsx=12, marker_color="#2E5FA3", opacity=0.8,
                ))
                fig_hist.update_layout(
                    title="Distribuição do tempo de permanência (meses)",
                    xaxis=dict(title="Meses na empresa"),
                    yaxis=dict(title="Quantidade"),
                    plot_bgcolor="white", paper_bgcolor="rgba(0,0,0,0)",
                    height=300, margin=dict(l=8, r=8, t=44, b=8),
                )
                st.plotly_chart(fig_hist, width="stretch")
            except ImportError:
                pass

            t1, t2, t3, t4 = st.columns(4)
            t1.metric("Média",   _fmt_meses(validos.mean()))
            t2.metric("Mediana", _fmt_meses(validos.median()))
            t3.metric("Mínimo",  _fmt_meses(validos.min()))
            t4.metric("Máximo",  _fmt_meses(validos.max()))

            faixas = [
                ("Menos de 3 meses",  validos[validos < 3]),
                ("3 a 6 meses",       validos[(validos >= 3)  & (validos < 6)]),
                ("6 a 12 meses",      validos[(validos >= 6)  & (validos < 12)]),
                ("1 a 2 anos",        validos[(validos >= 12) & (validos < 24)]),
                ("Mais de 2 anos",    validos[validos >= 24]),
            ]
            total_v = len(validos)
            st.dataframe(pd.DataFrame([{
                "Faixa":      lbl,
                "Quantidade": len(g),
                "Percentual": f"{len(g)/total_v*100:.1f}%" if total_v else "0%",
            } for lbl, g in faixas]), width="stretch", hide_index=True)

    with tab_lista:
        if df_dem.empty:
            st.info("Nenhum desligamento no período selecionado.")
        else:
            motivos_filtro = ["Todos"] + sorted(df_dem["motivo_saida"].unique().tolist())
            motivo_f = st.selectbox("Filtrar por motivo", motivos_filtro, key="tv_lst_mot")
            df_lst = df_dem if motivo_f == "Todos" else df_dem[df_dem["motivo_saida"] == motivo_f]

            df_exib = df_lst[["nome","equipe","funcao",
                               "data_admissao","data_demissao",
                               "meses_empresa","motivo_saida","salario_base"]].copy()
            df_exib["data_admissao"] = df_exib["data_admissao"].dt.strftime("%d/%m/%Y")
            df_exib["data_demissao"] = df_exib["data_demissao"].dt.strftime("%d/%m/%Y")
            df_exib["meses_empresa"] = df_exib["meses_empresa"].apply(
                lambda m: _fmt_meses(m) if not math.isnan(float(m)) else "N/A"
            )
            df_exib["salario_base"] = df_exib["salario_base"].apply(_fmt_brl)
            df_exib.columns = ["Nome","Equipe","Função","Admissão","Demissão",
                                "Tempo na empresa","Motivo","Salário"]
            st.dataframe(df_exib, width="stretch", hide_index=True)
            st.caption(f"{len(df_lst)} registro(s) exibido(s)")

    st.divider()

    col_xl, col_pdf = st.columns(2)
    with col_xl:
        try:
            xlsx = exportar_excel(df_dem, df_hc, df_mot, df_eq, kpis, ano_sel)
            _dl_button(
                "📥 Exportar Excel", data=xlsx,
                file_name=f"turnover_{ano_sel}" + (f"_{equipe_sel}" if equipe_sel != "Todas" else "") + ".xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="tv_dl_xlsx", width="stretch",
            )
        except Exception as e:
            st.warning(f"Excel indisponível: {e}")
    with col_pdf:
        try:
            pdf_bytes = exportar_pdf(df_dem, df_hc, df_mot, kpis, ano_sel)
            _dl_button(
                "📄 Exportar PDF", data=pdf_bytes,
                file_name=f"turnover_{ano_sel}" + (f"_{equipe_sel}" if equipe_sel != "Todas" else "") + ".pdf",
                mime="application/pdf",
                key="tv_dl_pdf", width="stretch",
            )
        except Exception as e:
            st.warning(f"PDF indisponível: {e}")
