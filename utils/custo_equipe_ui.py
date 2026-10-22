# -*- coding: utf-8 -*-
"""
utils/custo_equipe_ui.py
Camada de apresentação Streamlit — Relatório de Custo por Equipe.
"""
from __future__ import annotations

from html import escape as _esc_html
import logging
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from utils.db import get_connection
from utils.formatadores import formatar_moeda
from utils.download_utils import plotly_chart as _plotly_chart, download_button as _dl_button

try:
    from utils.custo_equipe import (
        _coletar_dados_equipe, _coletar_evolucao_equipe,
        _exportar_excel, _exportar_pdf, _CORES_EQUIPE,
    )
except ImportError:
    from custo_equipe import (
        _coletar_dados_equipe, _coletar_evolucao_equipe,
        _exportar_excel, _exportar_pdf, _CORES_EQUIPE,
    )


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)


def aba_custo_por_equipe() -> None:
    """Relatório completo de custo por equipe — chamado pelo app.py ou comparativo_folha."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    import plotly.graph_objects as go
    import plotly.express as px
    import numpy as np

    cabecalho_pagina(
        "Custo por Equipe",
        subtitulo=(
            "Comparativo entre equipes: folha, extras, absenteísmo e custo por colaborador. "
            "Identifica onde a empresa gasta mais, onde falta mais e onde está o melhor custo-benefício."
        ),
        icone="🏭",
    )

    # ── Filtros ────────────────────────────────────────────────────────────────
    with st.container(border=True):
        c1, c2 = st.columns([1, 2])
        with c1:
            meses = st.selectbox(
                "Período de análise",
                [1, 3, 6, 12],
                index=1,
                format_func=lambda m: f"Último mês" if m == 1 else f"Últimos {m} meses",
                key="ce_meses",
            )
        with c2:
            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            st.caption(
                f"Dados de **{date.today() - timedelta(days=meses*31):%d/%m/%Y}** "
                f"até **{date.today():%d/%m/%Y}** · registros de ponto + atestados + escala"
            )

    # ── Coleta ─────────────────────────────────────────────────────────────────
    with st.spinner("Calculando custos por equipe..."):
        df = _coletar_dados_equipe(meses)

    if df.empty:
        st.info(
            "Nenhum dado encontrado para o período selecionado. "
            "Verifique se há registros de ponto e se os funcionários têm equipe cadastrada."
        )
        return

    equipes = df["equipe"].tolist()
    n_eq    = len(equipes)
    cores   = [_CORES_EQUIPE[i % len(_CORES_EQUIPE)] for i in range(n_eq)]

    # ── KPIs de destaque ──────────────────────────────────────────────────────
    st.markdown("#### 🏆 Destaques")

    media_custo  = df["custo_por_colaborador"].mean()
    media_absen  = df["taxa_absenteismo"].mean()
    media_pct_ex = df["pct_extras_folha"].mean()

    melhor_custo = df.loc[df["custo_por_colaborador"].idxmin()]
    pior_custo   = df.loc[df["custo_por_colaborador"].idxmax()]
    melhor_absen = df.loc[df["taxa_absenteismo"].idxmin()]
    pior_absen   = df.loc[df["taxa_absenteismo"].idxmax()]

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("👥 Equipes analisadas", n_eq)
    k2.metric(
        "💰 Menor custo/colab.",
        f"{melhor_custo['equipe']}",
        f"{formatar_moeda(melhor_custo['custo_por_colaborador'])}",
        delta_color="normal",
    )
    k3.metric(
        "💸 Maior custo/colab.",
        f"{pior_custo['equipe']}",
        f"{formatar_moeda(pior_custo['custo_por_colaborador'])}",
        delta_color="inverse",
    )
    k4.metric(
        "✅ Menor absenteísmo",
        f"{melhor_absen['equipe']}",
        f"{num_br(melhor_absen['taxa_absenteismo'], '.1f')}%",
        delta_color="normal",
    )
    k5.metric(
        "⚠️ Maior absenteísmo",
        f"{pior_absen['equipe']}",
        f"{num_br(pior_absen['taxa_absenteismo'], '.1f')}%",
        delta_color="inverse",
    )

    divisor_secao()

    # ── Tabela comparativa ────────────────────────────────────────────────────
    tab_tabela, tab_graficos, tab_radar, tab_scatter, tab_evolucao = st.tabs([
        "📋 Tabela Comparativa",
        "📊 Barras por Equipe",
        "🕸️ Radar de Perfil",
        "🔵 Custo vs Absenteísmo",
        "📈 Evolução Mensal",
    ])

    # ─── TAB 1: TABELA ────────────────────────────────────────────────────────
    with tab_tabela:
        st.markdown("##### Comparativo completo — todas as equipes")

        # Formata para exibição com delta vs média
        rows = []
        for _, r in df.iterrows():
            d_custo = r["custo_por_colaborador"] - media_custo
            d_absen = r["taxa_absenteismo"]      - media_absen
            d_pct   = r["pct_extras_folha"]      - media_pct_ex

            rows.append({
                "Equipe":              r["equipe"],
                "Headcount":           int(r["headcount"]),
                "Folha Base":          formatar_moeda(r["salario_base_total"]),
                "Custo Extras":        formatar_moeda(r["custo_extras"]),
                "Custo Total":         formatar_moeda(r["custo_total"]),
                "Custo/Colab.":        formatar_moeda(r["custo_por_colaborador"]),
                "Δ vs Média":          num_br(d_custo, "+,.0f"),
                "Extras % Folha":      f"{num_br(r['pct_extras_folha'], '.1f')}%",
                "H.Extra Total":       f"{num_br(r['h_extras_total'], '.1f')}h",
                "Dias Atestado":       int(r["dias_atestado"]),
                "Dias Falta":          int(r["dias_falta"]),
                "Absenteísmo %":       f"{num_br(r['taxa_absenteismo'], '.2f')}%",
                "Δ Absen. vs Média":   f"{num_br(d_absen, '+.2f')}%",
            })

        df_tab = pd.DataFrame(rows)

        # Highlight por valor (vermelho = pior, verde = melhor)
        def _color_delta(val: str) -> str:
            try:
                v = float(val.replace(",", "").replace("%", "").replace("+", ""))
                if v > 0:
                    return "color:#C62828"
                elif v < 0:
                    return "color:#2E7D32"
            except Exception:
                pass
            return ""

        st.dataframe(
            df_tab, width="stretch",
            hide_index=True,
            column_config={
                "Δ vs Média":        st.column_config.TextColumn(help="Custo por colaborador vs média da empresa"),
                "Δ Absen. vs Média": st.column_config.TextColumn(help="Absenteísmo % vs média da empresa"),
            },
        )

        # Barra de ranking simplificada
        st.markdown("##### Ranking de custo total por equipe")
        for i, (_, r) in enumerate(df.iterrows()):
            pct_barra = r["custo_total"] / df["custo_total"].max() * 100 if df["custo_total"].max() > 0 else 0
            cor = cores[i % len(cores)]
            delta_s = r["custo_total"] / df["custo_total"].sum() * 100 if df["custo_total"].sum() > 0 else 0
            st.markdown(
                f"<div style='margin-bottom:6px'>"
                f"<div style='display:flex;justify-content:space-between;font-size:13px'>"
                f"<b>{i+1}. {_esc_html(str(r['equipe']))}</b>"
                f"<span>{formatar_moeda(r['custo_total'])} · {num_br(delta_s, '.1f')}% da folha</span></div>"
                f"<div style='background:#e0e0e0;border-radius:4px;height:8px;overflow:hidden'>"
                f"<div style='background:{cor};width:{pct_barra:.0f}%;height:100%;border-radius:4px'></div>"
                f"</div></div>",
                unsafe_allow_html=True,
            )

    # ─── TAB 2: BARRAS AGRUPADAS ──────────────────────────────────────────────
    with tab_graficos:
        col_g1, col_g2 = st.columns(2)

        with col_g1:
            st.markdown("##### 💰 Custo total por equipe")
            fig1 = go.Figure()
            fig1.add_trace(go.Bar(
                x=df["equipe"], y=df["salario_base_total"],
                name="Salário Base", marker_color="#1565C0",
            ))
            fig1.add_trace(go.Bar(
                x=df["equipe"], y=df["custo_extras"],
                name="Custo Extras", marker_color="#E65100",
            ))
            fig1.add_hline(
                y=df["custo_total"].mean(),
                line_dash="dash", line_color="#2E7D32",
                annotation_text=f"Média: {formatar_moeda(df['custo_total'].mean())}",
                annotation_position="top left",
            )
            fig1.update_layout(
                barmode="stack", height=360,
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                legend=dict(orientation="h", y=1.08),
                margin=dict(t=40, b=20, l=8, r=8),
                yaxis=dict(tickformat=",.0f"),
            )
            _plotly_chart(fig1, width="stretch")

        with col_g2:
            st.markdown("##### 💸 Custo por colaborador")
            fig2 = go.Figure(go.Bar(
                x=df["equipe"],
                y=df["custo_por_colaborador"],
                marker_color=cores,
                text=df["custo_por_colaborador"].apply(lambda v: formatar_moeda(v)),
                textposition="outside",
            ))
            fig2.add_hline(
                y=media_custo, line_dash="dash", line_color="#1565C0",
                annotation_text=f"Média: {formatar_moeda(media_custo)}",
                annotation_position="top right",
            )
            fig2.update_layout(
                height=360,
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                showlegend=False,
                margin=dict(t=40, b=20, l=8, r=8),
                yaxis=dict(tickformat=",.0f"),
            )
            _plotly_chart(fig2, width="stretch")

        st.divider()
        col_g3, col_g4 = st.columns(2)

        with col_g3:
            st.markdown("##### ⏱️ Horas por equipe")
            fig3 = go.Figure()
            fig3.add_trace(go.Bar(x=df["equipe"], y=df["h_normal"],    name="Normais",      marker_color="#1565C0"))
            fig3.add_trace(go.Bar(x=df["equipe"], y=df["h_extra_50"],  name="Extra 50%",    marker_color="#E65100"))
            fig3.add_trace(go.Bar(x=df["equipe"], y=df["h_extra_100"], name="Extra 100%",   marker_color="#C62828"))
            fig3.add_trace(go.Bar(x=df["equipe"], y=df["h_noturno"],   name="Ad. Noturno",  marker_color="#6A1B9A"))
            fig3.update_layout(
                barmode="group", height=340,
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                legend=dict(orientation="h", y=1.08),
                margin=dict(t=40, b=20, l=8, r=8),
            )
            _plotly_chart(fig3, width="stretch")

        with col_g4:
            st.markdown("##### 📉 Absenteísmo por equipe")
            fig4 = go.Figure()
            fig4.add_trace(go.Bar(
                x=df["equipe"], y=df["dias_atestado"],
                name="Atestados", marker_color="#E65100",
            ))
            fig4.add_trace(go.Bar(
                x=df["equipe"], y=df["dias_falta"],
                name="Faltas", marker_color="#C62828",
            ))
            fig4.add_trace(go.Scatter(
                x=df["equipe"], y=df["taxa_absenteismo"],
                name="Taxa %", mode="lines+markers",
                line=dict(color="#1565C0", width=2),
                yaxis="y2",
            ))
            fig4.update_layout(
                barmode="stack", height=340,
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                legend=dict(orientation="h", y=1.08),
                margin=dict(t=40, b=20, l=8, r=8),
                yaxis2=dict(
                    overlaying="y", side="right", showgrid=False,
                    title="Taxa (%)", tickformat=".1f",
                ),
            )
            _plotly_chart(fig4, width="stretch")

    # ─── TAB 3: RADAR ────────────────────────────────────────────────────────
    with tab_radar:
        st.markdown(
            "Cada eixo está normalizado (0–100%) em relação ao máximo da empresa. "
            "**Maior área = mais recursos consumidos.** Extras altos + absenteísmo alto = atenção."
        )

        if n_eq < 2:
            st.info("O gráfico de radar precisa de pelo menos 2 equipes com dados.")
        else:
            # Normaliza 0–1 cada dimensão (maior = pior custo/absenteísmo)
            _safe_max = lambda col: df[col].max() or 1

            dims = {
                "Custo total":       df["custo_total"]          / _safe_max("custo_total"),
                "Custo/colab.":      df["custo_por_colaborador"] / _safe_max("custo_por_colaborador"),
                "Extras %":          df["pct_extras_folha"]      / _safe_max("pct_extras_folha"),
                "H.Extras":          df["h_extras_total"]        / _safe_max("h_extras_total"),
                "Absenteísmo %":     df["taxa_absenteismo"]      / _safe_max("taxa_absenteismo"),
            }
            cats = list(dims.keys())

            fig_r = go.Figure()
            for i, (_, row) in enumerate(df.iterrows()):
                vals = [float(dims[c].iloc[i]) for c in cats] + [float(dims[cats[0]].iloc[i])]
                fig_r.add_trace(go.Scatterpolar(
                    r=vals,
                    theta=cats + [cats[0]],
                    fill="toself",
                    name=row["equipe"],
                    line_color=cores[i % len(cores)],
                    opacity=0.6,
                ))
            fig_r.update_layout(
                polar=dict(radialaxis=dict(visible=True, range=[0, 1], tickformat=".0%")),
                height=460,
                paper_bgcolor="rgba(0,0,0,0)",
                legend=dict(orientation="h", y=-0.15),
                margin=dict(t=30, b=80, l=40, r=40),
            )
            _plotly_chart(fig_r, width="stretch")
            st.caption("Dimensões normalizadas pelo máximo da empresa. Valores próximos a 1 = maior uso de recursos.")

    # ─── TAB 4: SCATTER CUSTO vs ABSENTEÍSMO ─────────────────────────────────
    with tab_scatter:
        st.markdown(
            "Quadrante ideal: **canto inferior esquerdo** (baixo custo, baixo absenteísmo). "
            "Equipes no **canto superior direito** precisam de atenção prioritária."
        )

        fig_s = go.Figure()

        # Linhas de média
        fig_s.add_vline(x=media_custo,  line_dash="dot", line_color="#9E9E9E",
                        annotation_text=f"Média custo: {formatar_moeda(media_custo)}",
                        annotation_position="top")
        fig_s.add_hline(y=media_absen,  line_dash="dot", line_color="#9E9E9E",
                        annotation_text=f"Média absen.: {media_absen:.1f}%",
                        annotation_position="right")

        for i, (_, r) in enumerate(df.iterrows()):
            fig_s.add_trace(go.Scatter(
                x=[r["custo_por_colaborador"]],
                y=[r["taxa_absenteismo"]],
                mode="markers+text",
                name=r["equipe"],
                text=[r["equipe"]],
                textposition="top center",
                marker=dict(
                    size=max(20, r["headcount"] * 5),
                    color=cores[i % len(cores)],
                    opacity=0.75,
                    line=dict(width=1.5, color="white"),
                ),
                hovertemplate=(
                    f"<b>{r['equipe']}</b><br>"
                    f"Custo/colab.: {formatar_moeda(r['custo_por_colaborador'])}<br>"
                    f"Absenteísmo: {r['taxa_absenteismo']:.2f}%<br>"
                    f"Headcount: {int(r['headcount'])}<extra></extra>"
                ),
            ))

        # Rótulos dos quadrantes
        x_max = df["custo_por_colaborador"].max() * 1.1
        y_max = max(df["taxa_absenteismo"].max() * 1.15, 1)
        for txt, x, y, cor in [
            ("🟢 Baixo custo\nBaixo absen.", df["custo_por_colaborador"].min() * 0.9, 0.1,         "#2E7D32"),
            ("🔴 Alto custo\nAlto absen.",  x_max * 0.85,                             y_max * 0.9, "#C62828"),
            ("🟡 Alto custo\nBaixo absen.", x_max * 0.85,                             0.1,         "#E65100"),
            ("🟡 Baixo custo\nAlto absen.", df["custo_por_colaborador"].min() * 0.9,  y_max * 0.9, "#E65100"),
        ]:
            fig_s.add_annotation(
                x=x, y=y, text=txt, showarrow=False,
                font=dict(size=10, color=cor), align="center", opacity=0.5,
            )

        fig_s.update_layout(
            xaxis_title="Custo por colaborador (R$)",
            yaxis_title="Taxa de absenteísmo (%)",
            showlegend=False,
            height=480,
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(t=30, b=60, l=60, r=20),
        )
        fig_s.update_xaxes(tickformat=",.0f")
        _plotly_chart(fig_s, width="stretch")
        st.caption("Tamanho do círculo proporcional ao headcount da equipe.")

    # ─── TAB 5: EVOLUÇÃO MENSAL ───────────────────────────────────────────────
    with tab_evolucao:
        equipes_sel = st.multiselect(
            "Selecione as equipes",
            options=equipes,
            default=equipes[:min(4, len(equipes))],
            key="ce_ev_equipes", placeholder="Escolha uma ou mais opções",
        )

        meses_ev = st.slider("Meses de histórico", 2, 12, min(6, meses + 3), key="ce_ev_meses")

        if not equipes_sel:
            st.info("Selecione ao menos uma equipe.")
        else:
            with st.spinner("Carregando evolução..."):
                df_ev = _coletar_evolucao_equipe(equipes_sel, meses_ev)

            if df_ev.empty:
                st.info("Sem dados históricos suficientes para o período selecionado.")
            else:
                col_ev1, col_ev2 = st.columns(2)

                with col_ev1:
                    st.markdown("##### Custo de extras por mês")
                    fig_e1 = go.Figure()
                    for i, eq in enumerate(equipes_sel):
                        sub = df_ev[df_ev["equipe"] == eq]
                        if sub.empty:
                            continue
                        fig_e1.add_trace(go.Scatter(
                            x=sub["mes_label"], y=sub["custo_extras"],
                            name=eq, mode="lines+markers",
                            line=dict(color=cores[equipes.index(eq) % len(cores)], width=2),
                        ))
                    fig_e1.update_layout(
                        height=320,
                        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                        legend=dict(orientation="h", y=1.1),
                        margin=dict(t=30, b=20, l=8, r=8),
                        yaxis=dict(tickformat=",.0f"),
                    )
                    _plotly_chart(fig_e1, width="stretch")

                with col_ev2:
                    st.markdown("##### Ausências por mês")
                    fig_e2 = go.Figure()
                    for i, eq in enumerate(equipes_sel):
                        sub = df_ev[df_ev["equipe"] == eq]
                        if sub.empty:
                            continue
                        fig_e2.add_trace(go.Bar(
                            x=sub["mes_label"], y=sub["dias_ausencia"],
                            name=eq,
                            marker_color=cores[equipes.index(eq) % len(cores)],
                        ))
                    fig_e2.update_layout(
                        barmode="group", height=320,
                        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                        legend=dict(orientation="h", y=1.1),
                        margin=dict(t=30, b=20, l=8, r=8),
                    )
                    _plotly_chart(fig_e2, width="stretch")

    # ── Exportação ────────────────────────────────────────────────────────────
    divisor_secao()
    st.markdown("##### 📥 Exportar Relatório")
    col_xl, col_pdf, _ = st.columns([1, 1, 2])

    with col_xl:
        _chave_xl = "_ce_excel_cache"
        if st.button("📊 Gerar Excel", key="ce_export", width="stretch"):
            with st.spinner("Gerando Excel…"):
                df_ev_all = _coletar_evolucao_equipe(equipes, 6)
                st.session_state[_chave_xl] = _exportar_excel(df, df_ev_all)
        if _chave_xl in st.session_state:
            _dl_button(
                "⬇️ Baixar Excel",
                data=st.session_state[_chave_xl],
                file_name=f"custo_equipe_{date.today().strftime('%m%Y')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="ce_dl",
                width="stretch",
            )

    with col_pdf:
        _chave_pdf = "_ce_pdf_cache"
        if st.button("📄 Gerar PDF executivo", key="ce_pdf_btn", width="stretch"):
            with st.spinner("Gerando PDF…"):
                pdf_bytes = _exportar_pdf(df, meses=meses)
            if pdf_bytes:
                st.session_state[_chave_pdf] = pdf_bytes
            else:
                st.warning("fpdf2 não instalado. Execute: pip install fpdf2")
        if _chave_pdf in st.session_state:
            _dl_button(
                "⬇️ Baixar PDF",
                data=st.session_state[_chave_pdf],
                file_name=f"custo_equipe_{date.today().strftime('%m%Y')}.pdf",
                mime="application/pdf",
                key="ce_pdf_dl",
                width="stretch",
            )
