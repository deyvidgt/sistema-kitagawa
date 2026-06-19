# -*- coding: utf-8 -*-
"""
abas/tab_provisoes.py
=====================
Tab "Provisões da Equipe" extraída de decimo_terceiro.py.
"""
from __future__ import annotations

import io
from datetime import date

import pandas as pd
import streamlit as st
from utils.download_utils import plotly_chart as _plotly_chart

import plotly.graph_objects as go

from utils.calculos_trabalhistas import calcular_provisoes_mensais
from utils.decimo_excel import gerar_excel_dre_provisoes
from utils.formatadores import formatar_moeda, MESES_PT


def _metricas_topo(resumos: list[dict]) -> None:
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
    df = pd.DataFrame(resumos)
    col_bar, col_donut = st.columns([3, 2])

    VERBAS = [
        ("Salário Base",    "salario_base",           "#378ADD"),
        ("13º + 1/3",       "provisao_13",            "#1D9E75"),
        ("Férias + 1/3",    "provisao_ferias",        "#5DCAA5"),
        ("FGTS + Multa",    "provisao_fgts",          "#EF9F27"),
        ("INSS Patronal",   "provisao_inss_patronal", "#D85A30"),
        ("RAT + Terceiros", "provisao_rat_terceiros", "#F0997B"),
    ]
    with col_bar:
        st.markdown("##### Custo real por colaborador")
        fig = go.Figure()
        for label, col, cor in VERBAS:
            valores = df[col].tolist() if col in df.columns else [0] * len(df)
            if col == "provisao_13":
                valores = (df["provisao_13"] + df["provisao_13_terco"]).tolist()
            elif col == "provisao_ferias":
                valores = (df["provisao_ferias"] + df["provisao_ferias_terco"]).tolist()
            elif col == "provisao_fgts":
                valores = (df["provisao_fgts"] + df["provisao_multa_fgts"]).tolist()
            fig.add_trace(go.Bar(
                name=label, x=df["nome"].tolist(), y=valores, marker_color=cor,
                hovertemplate=f"<b>%{{x}}</b><br>{label}: R$ %{{y:,.2f}}<extra></extra>",
            ))
        fig.update_layout(
            barmode="stack", height=340,
            margin=dict(t=10, b=60, l=0, r=0),
            legend=dict(orientation="h", yanchor="bottom", y=-0.45, xanchor="center", x=0.5, font=dict(size=11)),
            xaxis=dict(tickangle=-35, tickfont=dict(size=10)),
            yaxis=dict(tickprefix="R$ ", tickformat=",.0f"),
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        )
        _plotly_chart(fig, use_container_width=True)

    with col_donut:
        st.markdown("##### Composição dos encargos")
        t13   = df["provisao_13"].sum() + df["provisao_13_terco"].sum()
        tfer  = df["provisao_ferias"].sum() + df["provisao_ferias_terco"].sum()
        tfgts = df["provisao_fgts"].sum() + df["provisao_multa_fgts"].sum()
        tinss = df["provisao_inss_patronal"].sum()
        trat  = df["provisao_rat_terceiros"].sum()
        labels = ["13º + 1/3", "Férias + 1/3", "FGTS + Multa", "INSS Patronal", "RAT + Terceiros"]
        values = [t13, tfer, tfgts, tinss, trat]
        cores  = ["#1D9E75", "#5DCAA5", "#EF9F27", "#D85A30", "#F0997B"]
        fig2 = go.Figure(go.Pie(
            labels=labels, values=values, hole=0.52,
            marker=dict(colors=cores, line=dict(color="white", width=1.5)),
            textinfo="percent",
            hovertemplate="<b>%{label}</b><br>R$ %{value:,.2f}<br>%{percent}<extra></extra>",
        ))
        fig2.add_annotation(text=f"R$ {sum(values):,.0f}", x=0.5, y=0.5,
                            showarrow=False, font=dict(size=13, color="#444"))
        fig2.update_layout(height=340, margin=dict(t=10, b=10, l=0, r=0),
                           legend=dict(orientation="v", font=dict(size=11)),
                           plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        _plotly_chart(fig2, use_container_width=True)

    if "equipe" in df.columns and df["equipe"].nunique() > 1:
        st.markdown("##### Custo total por equipe")
        df_eq = (df.groupby("equipe")[["salario_base", "total_encargos"]].sum()
                   .reset_index().sort_values("total_encargos", ascending=True))
        fig3 = go.Figure()
        fig3.add_trace(go.Bar(name="Salário Base", y=df_eq["equipe"].tolist(),
                              x=df_eq["salario_base"].tolist(), orientation="h",
                              marker_color="#378ADD"))
        fig3.add_trace(go.Bar(name="Encargos", y=df_eq["equipe"].tolist(),
                              x=df_eq["total_encargos"].tolist(), orientation="h",
                              marker_color="#D85A30"))
        fig3.update_layout(barmode="stack", height=max(200, len(df_eq) * 44),
                           margin=dict(t=10, b=10, l=0, r=0),
                           xaxis=dict(tickprefix="R$ ", tickformat=",.0f"),
                           legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5),
                           plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        _plotly_chart(fig3, use_container_width=True)

    media_pct = df["percentual_encargos"].mean() if not df.empty else 0
    acima = df[df["percentual_encargos"] > media_pct + 10]
    if not acima.empty:
        st.warning(
            f"⚠️ {len(acima)} colaborador(es) com encargos acima da média "
            f"({media_pct:.1f}%): **{', '.join(acima['nome'].tolist())}**."
        )


def render(df_func: pd.DataFrame) -> None:
    """Renderiza a seção de provisões mensais da equipe."""
    st.subheader("📊 Provisões Mensais — Toda a Equipe")
    st.caption(
        "Quanto a empresa deve reservar todo mês para honrar 13º, férias, "
        "FGTS e encargos patronais. Base para DRE e planejamento financeiro."
    )

    with st.spinner("Calculando provisões..."):
        resumos = []
        hoje = date.today()
        for _, row in df_func.iterrows():
            sal = float(row.get("salario_base") or 0)
            if sal > 0:
                _meses = 0
                try:
                    _adm = pd.to_datetime(row.get("data_admissao")).date()
                    _meses = max(0, (hoje.year - _adm.year) * 12 + (hoje.month - _adm.month))
                except Exception:
                    pass
                prov = calcular_provisoes_mensais(sal, meses_trabalhados=_meses)
                prov["nome"]             = row["nome"]
                prov["funcao"]           = str(row.get("funcao", "") or "")
                prov["equipe"]           = str(row.get("equipe", "") or "")
                prov["meses_trabalhados"] = _meses
                resumos.append(prov)

    if not resumos:
        st.info("Nenhum funcionário com salário cadastrado.")
        return

    _metricas_topo(resumos)
    st.divider()
    _graficos_provisoes(resumos)
    st.divider()

    df_prov = pd.DataFrame([{
        "Nome": r["nome"], "Equipe": r["equipe"], "Meses Casa": r["meses_trabalhados"],
        "Salário Base": formatar_moeda(r["salario_base"]),
        "Prov. 13º": formatar_moeda(r["provisao_13"]),
        "1/3 s/ 13º": formatar_moeda(r["provisao_13_terco"]),
        "Prov. Férias": formatar_moeda(r["provisao_ferias"]),
        "1/3 s/ Férias": formatar_moeda(r["provisao_ferias_terco"]),
        "FGTS (mensal)": formatar_moeda(r["provisao_fgts"]),
        "Saldo FGTS (est.)": formatar_moeda(r.get("fgts_saldo_estimado", 0)),
        "Passivo Multa FGTS": formatar_moeda(r.get("passivo_multa_fgts", 0)),
        "INSS Patronal": formatar_moeda(r["provisao_inss_patronal"]),
        "RAT+3ºs": formatar_moeda(r["provisao_rat_terceiros"]),
        "Total Encargos": formatar_moeda(r["total_encargos"]),
        "Custo Total": formatar_moeda(r["custo_total_mensal"]),
        "% Encargos": f"{r['percentual_encargos']}%",
    } for r in resumos])
    st.dataframe(df_prov, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("#### 📥 Exportação Contábil")
    col_exp1, col_exp2, col_exp3 = st.columns(3)
    with col_exp1:
        mes_exp = st.selectbox("Mês de competência", list(range(1, 13)),
                               index=date.today().month - 1,
                               format_func=lambda m: MESES_PT[m - 1], key="prov_exp_mes")
    with col_exp2:
        ano_exp = st.number_input("Ano", min_value=2020, max_value=2100,
                                  value=date.today().year, key="prov_exp_ano")
    with col_exp3:
        empresa_exp = st.text_input("Nome da empresa", value="KITAGAWA", key="prov_exp_empresa")

    if st.button("📊 Gerar Excel Contábil (DRE)", type="primary",
                 use_container_width=True, key="btn_exp_prov_dre"):
        with st.spinner("Gerando planilha contábil..."):
            try:
                xlsx = gerar_excel_dre_provisoes(
                    resumos, mes=int(mes_exp), ano=int(ano_exp),
                    empresa=empresa_exp.strip() or "KITAGAWA",
                )
                st.session_state["_dre_xlsx"] = xlsx
                st.session_state["_dre_nome"] = (
                    f"Provisoes_DRE_{empresa_exp.strip()}_{mes_exp:02d}_{ano_exp}.xlsx"
                )
                st.success("✅ Planilha gerada com 3 abas contábeis!")
            except Exception as e:
                st.error(f"❌ Erro ao gerar planilha: {e}")

    if "_dre_xlsx" in st.session_state:
        st.download_button(
            "⬇️ Baixar Excel Contábil (DRE)",
            data=st.session_state["_dre_xlsx"],
            file_name=st.session_state.get("_dre_nome", "provisoes_dre.xlsx"),
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="dl_prov_dre", use_container_width=True,
        )

    with st.expander("📋 Exportação simplificada (CSV/Excel básico)"):
        buf = io.BytesIO()
        df_num = pd.DataFrame([{
            "Nome": r["nome"], "Equipe": r.get("equipe", ""),
            "Salario_Base": r["salario_base"], "Provisao_13": r["provisao_13"],
            "Provisao_13_Terco": r["provisao_13_terco"], "Provisao_Ferias": r["provisao_ferias"],
            "Provisao_Ferias_Terco": r["provisao_ferias_terco"], "FGTS": r["provisao_fgts"],
            "Multa_FGTS": r["provisao_multa_fgts"], "INSS_Patronal": r["provisao_inss_patronal"],
            "RAT_Terceiros": r["provisao_rat_terceiros"], "Total_Encargos": r["total_encargos"],
            "Custo_Total": r["custo_total_mensal"],
        } for r in resumos])
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            df_num.to_excel(w, index=False, sheet_name="Provisões")
        buf.seek(0)
        st.download_button("⬇️ Baixar Excel simples", data=buf.read(),
                           file_name=f"provisoes_simples_{date.today()}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key="dl_prov_simples")
