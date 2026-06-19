# -*- coding: utf-8 -*-
"""
abas/tab_descontos.py
=====================
Tab "Descontos do Holerite" extraída de decimo_terceiro.py.
"""
from __future__ import annotations
import logging

import io
from datetime import date

import pandas as pd
import streamlit as st
from utils.download_utils import plotly_chart as _plotly_chart, download_button as _dl_button

import plotly.graph_objects as go

from utils.formatadores import formatar_moeda, MESES_PT
logger = logging.getLogger(__name__)

DESCRICOES_PADRAO = [
    "Unimed / Plano de Saúde",
    "Vale-Transporte",
    "Adiantamento de Salário",
    "Pensão Alimentícia",
    "Empréstimo / Desconto Especial",
    "Outro",
]


def render(df_func: pd.DataFrame) -> None:
    """Renderiza a seção de descontos do holerite."""
    st.subheader("💸 Descontos do Holerite — Visão Consolidada")
    st.caption(
        "Gerencie os descontos de todos os colaboradores num único lugar. "
        "Os valores salvos aqui aparecem automaticamente no PDF do holerite."
    )

    try:
        from utils.descontos import (
            criar_tabela_descontos, obter_descontos, salvar_descontos,
            total_descontos, obter_descontos_df,
        )
        criar_tabela_descontos()
    except Exception as e:
        st.error(f"❌ Módulo de descontos indisponível: {e}")
        st.stop()

    col_m, col_a, col_modo = st.columns([2, 1, 3])
    with col_m:
        mes_desc = st.selectbox("Mês de referência", list(range(1, 13)),
                                index=date.today().month - 1,
                                format_func=lambda m: MESES_PT[m - 1], key="tab5_mes")
    with col_a:
        ano_desc = st.number_input("Ano", min_value=2020, max_value=2100,
                                   value=date.today().year, key="tab5_ano")
    with col_modo:
        modo = st.radio("Modo de visualização",
                        ["📊 Resumo da equipe", "✏️ Editar por funcionário"],
                        horizontal=True, key="tab5_modo")

    st.divider()

    if modo == "📊 Resumo da equipe":
        df_desc = obter_descontos_df(mes_desc, ano_desc)
        if df_desc.empty:
            st.info(f"Nenhum desconto lançado para {MESES_PT[mes_desc - 1]}/{ano_desc}. "
                    "Use o modo **Editar por funcionário** para lançar.")
        else:
            total_geral = df_desc["valor"].sum()
            n_funcs = df_desc["nome_funcionario"].nunique()
            n_tipos = df_desc["descricao"].nunique()
            k1, k2, k3 = st.columns(3)
            k1.metric("💸 Total de Descontos", formatar_moeda(total_geral))
            k2.metric("👤 Funcionários com desconto", str(n_funcs))
            k3.metric("🏷️ Tipos diferentes", str(n_tipos))
            st.divider()

            try:
                df_pivot = df_desc.pivot_table(
                    index="nome_funcionario", columns="descricao",
                    values="valor", aggfunc="sum", fill_value=0.0,
                ).reset_index()
                df_pivot["Total"] = df_pivot.iloc[:, 1:].sum(axis=1)
                df_pivot = df_pivot.sort_values("Total", ascending=False)
                df_exib = df_pivot.copy()
                df_exib.columns.name = None
                for col in df_exib.columns[1:]:
                    df_exib[col] = df_exib[col].apply(lambda v: formatar_moeda(v) if v > 0 else "—")
                df_exib = df_exib.rename(columns={"nome_funcionario": "Funcionário"})
                st.markdown("##### Descontos por colaborador")
                st.dataframe(df_exib, use_container_width=True, hide_index=True)
            except Exception:
                st.dataframe(df_desc.rename(columns={
                    "nome_funcionario": "Funcionário", "descricao": "Tipo", "valor": "Valor (R$)",
                }), use_container_width=True, hide_index=True)

            if n_funcs > 0:
                st.markdown("##### Distribuição por tipo de desconto")
                df_tipo = (df_desc.groupby("descricao")["valor"].sum()
                           .reset_index().sort_values("valor", ascending=False))
                fig_d = go.Figure(go.Bar(
                    x=df_tipo["descricao"].tolist(), y=df_tipo["valor"].tolist(),
                    marker_color="#378ADD",
                    hovertemplate="<b>%{x}</b><br>R$ %{y:,.2f}<extra></extra>",
                ))
                fig_d.update_layout(height=280, margin=dict(t=10, b=60, l=0, r=0),
                                    xaxis=dict(tickangle=-30),
                                    yaxis=dict(tickprefix="R$ ", tickformat=",.2f"),
                                    plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
                _plotly_chart(fig_d, use_container_width=True)

            st.divider()
            if st.button("📥 Exportar Excel", key="tab5_export"):
                buf = io.BytesIO()
                with pd.ExcelWriter(buf, engine="openpyxl") as w:
                    df_desc.rename(columns={
                        "nome_funcionario": "Funcionário", "descricao": "Tipo de Desconto", "valor": "Valor (R$)",
                    }).to_excel(w, index=False, sheet_name="Descontos")
                buf.seek(0)
                st.session_state["_tab5_excel_export"] = buf.read()
                st.session_state["_tab5_excel_nome"] = (
                    f"descontos_{MESES_PT[mes_desc - 1].lower()}_{ano_desc}.xlsx"
                )
            if "_tab5_excel_export" in st.session_state:
                _dl_button("⬇️ Baixar Excel",
                           data=st.session_state["_tab5_excel_export"],
                           file_name=st.session_state.get("_tab5_excel_nome", "descontos.xlsx"),
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key="tab5_dl_excel")
    else:
        ativos = (df_func[df_func["status"].str.lower().str.strip() == "ativo"]["nome"].tolist()
                  if not df_func.empty else [])
        if not ativos:
            st.warning("Nenhum funcionário ativo encontrado.")
            return

        nome_ed = st.selectbox("👤 Funcionário", ativos, key="tab5_func_ed")
        chave_ed = f"_tab5_desc_{nome_ed}_{mes_desc}_{ano_desc}"

        if chave_ed not in st.session_state:
            salvos = obter_descontos(nome_ed, mes_desc, ano_desc)
            st.session_state[chave_ed] = salvos if salvos else [{"descricao": "", "valor": 0.0}]

        linhas = st.session_state[chave_ed]
        novas_linhas = []

        for i, linha in enumerate(linhas):
            c1, c2, c3 = st.columns([3, 1.5, 0.5])
            with c1:
                desc_atual = linha.get("descricao", "")
                opcao_idx = next(
                    (j for j, op in enumerate(DESCRICOES_PADRAO) if op == desc_atual),
                    len(DESCRICOES_PADRAO) - 1,
                )
                tipo_desc = st.selectbox("Tipo", DESCRICOES_PADRAO, index=opcao_idx,
                                         key=f"tab5_tipo_{chave_ed}_{i}", label_visibility="collapsed")
                desc_final = (
                    st.text_input("Descrição", value=desc_atual if desc_atual not in DESCRICOES_PADRAO else "",
                                  placeholder="Ex: Uniforme, Ferramentas...",
                                  key=f"tab5_texto_{chave_ed}_{i}", label_visibility="collapsed")
                    if tipo_desc == "Outro" else tipo_desc
                )
            with c2:
                val = st.number_input("Valor R$", min_value=0.0, step=0.01,
                                      value=float(linha.get("valor") or 0.0), format="%.2f",
                                      key=f"tab5_val_{chave_ed}_{i}", label_visibility="collapsed")
            with c3:
                st.write("")
                remover = st.button("✕", key=f"tab5_rm_{chave_ed}_{i}", help="Remover")
            if not remover:
                novas_linhas.append({"descricao": desc_final, "valor": val})

        st.session_state[chave_ed] = novas_linhas if novas_linhas else [{"descricao": "", "valor": 0.0}]

        col_add, col_save, col_tot = st.columns(3)
        with col_add:
            if st.button("➕ Adicionar linha", key=f"tab5_add_{chave_ed}", use_container_width=True):
                st.session_state[chave_ed].append({"descricao": "", "valor": 0.0})
                st.rerun()
        with col_save:
            if st.button("💾 Salvar", key=f"tab5_save_{chave_ed}", use_container_width=True, type="primary"):
                if salvar_descontos(nome_ed, mes_desc, ano_desc, st.session_state[chave_ed]):
                    st.success(f"✅ Descontos de {nome_ed} salvos para {MESES_PT[mes_desc - 1]}/{ano_desc}!")
                else:
                    st.error("❌ Erro ao salvar.")
        with col_tot:
            _tot = sum(float(l.get("valor") or 0) for l in st.session_state[chave_ed])
            if _tot > 0:
                st.metric("Total", formatar_moeda(_tot))
