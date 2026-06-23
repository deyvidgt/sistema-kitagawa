# -*- coding: utf-8 -*-
"""
utils/organograma.py — Organograma interativo da empresa
=========================================================
Visualização hierárquica com Plotly treemap/sunburst.

Hierarquias disponíveis:
    Por setor/função — padrão (setor → função → nome)
    Por gestor direto — quando gestor_direto populado em funcionarios
"""
from __future__ import annotations

import logging

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
    try:
        from export_utils import botoes_exportar as _exportar
    except ImportError:
        _exportar = None

try:
    from utils.ui_estilo import cabecalho_pagina, divisor_secao
except ImportError:
    from ui_estilo import cabecalho_pagina, divisor_secao

logger = logging.getLogger(__name__)

_CORES_SETOR = [
    "#2E75B6", "#4CADE4", "#5BA85F", "#F0A500",
    "#E05252", "#9B59B6", "#16A085", "#D35400",
]


def _carregar_funcionarios() -> pd.DataFrame:
    sql = """
        SELECT
            nome,
            COALESCE(setor, 'Sem Setor')  AS setor,
            COALESCE(funcao, 'Sem Função') AS funcao,
            COALESCE(gestor_direto, '')    AS gestor_direto,
            status
        FROM funcionarios
        WHERE status = 'ativo'
        ORDER BY setor, funcao, nome
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn)
    except Exception as e:
        logger.error("_carregar_funcionarios: %s", e)
        return pd.DataFrame()


def _grafico_treemap(df: pd.DataFrame):
    """Treemap: setor → função → nome. Retorna fig ou None."""
    try:
        import plotly.express as px
    except ImportError:
        st.error("Plotly não disponível. Instale: pip install plotly")
        return None

    if df.empty:
        st.info("Nenhum funcionário ativo para exibir.")
        return None

    df = df.copy()
    df["empresa"] = "Kitagawa"
    df["contagem"] = 1

    fig = px.treemap(
        df,
        path=["empresa", "setor", "funcao", "nome"],
        values="contagem",
        color="setor",
        color_discrete_sequence=_CORES_SETOR,
        title="Organograma por Setor / Função",
    )
    fig.update_traces(
        textinfo="label+value",
        hovertemplate="<b>%{label}</b><br>%{parent}<extra></extra>",
        root_color="rgba(0,0,0,0)",
    )
    fig.update_layout(
        margin=dict(l=10, r=10, t=40, b=10),
        height=520,
        font=dict(size=13),
    )
    return fig


def _grafico_sunburst(df: pd.DataFrame):
    """Sunburst: setor → função → nome. Retorna fig ou None."""
    try:
        import plotly.express as px
    except ImportError:
        st.error("Plotly não disponível.")
        return None

    if df.empty:
        st.info("Nenhum funcionário ativo para exibir.")
        return None

    df = df.copy()
    df["empresa"] = "Kitagawa"
    df["contagem"] = 1

    fig = px.sunburst(
        df,
        path=["empresa", "setor", "funcao", "nome"],
        values="contagem",
        color="setor",
        color_discrete_sequence=_CORES_SETOR,
        title="Organograma — Sunburst",
    )
    fig.update_traces(
        hovertemplate="<b>%{label}</b><br>%{parent}<extra></extra>",
        insidetextorientation="radial",
    )
    fig.update_layout(
        margin=dict(l=10, r=10, t=40, b=10),
        height=520,
        font=dict(size=12),
    )
    return fig


def _grafico_gestor(df: pd.DataFrame) -> None:
    """Treemap por gestor_direto quando populado."""
    try:
        import plotly.graph_objects as go
    except ImportError:
        st.error("Plotly não disponível.")
        return

    com_gestor = df[df["gestor_direto"].str.strip() != ""]
    sem_gestor = df[df["gestor_direto"].str.strip() == ""]

    if com_gestor.empty:
        st.info(
            "Nenhum funcionário tem gestor direto cadastrado. "
            "Preencha o campo **Gestor Direto** na ficha do funcionário para usar esta visualização."
        )
        return

    # Nós únicos: empresa → gestor → subordinado
    ids, labels, parents, values = [], [], [], []
    ids.append("Kitagawa"); labels.append("Kitagawa"); parents.append(""); values.append(0)

    gestores = com_gestor["gestor_direto"].unique()
    for g in gestores:
        ids.append(f"gest_{g}"); labels.append(g); parents.append("Kitagawa"); values.append(0)

    for _, row in com_gestor.iterrows():
        uid = f"func_{row['nome']}"
        ids.append(uid); labels.append(row["nome"])
        parents.append(f"gest_{row['gestor_direto']}")
        values.append(1)

    for _, row in sem_gestor.iterrows():
        uid = f"func_sg_{row['nome']}"
        ids.append(uid); labels.append(row["nome"])
        parents.append("Kitagawa")
        values.append(1)

    fig = go.Figure(go.Treemap(
        ids=ids, labels=labels, parents=parents, values=values,
        branchvalues="remainder",
        marker=dict(colorscale="Blues", showscale=False),
        textinfo="label",
        hovertemplate="<b>%{label}</b><br>Subordinados: %{value}<extra></extra>",
        root_color="rgba(0,0,0,0)",
    ))
    fig.update_layout(
        title="Organograma por Gestor Direto",
        margin=dict(l=10, r=10, t=40, b=10),
        height=520,
    )
    return fig


def _tabela_resumo(df: pd.DataFrame) -> None:
    with st.container(border=True):
        st.markdown("#### 📋 Distribuição por Setor")
        if df.empty:
            st.info("Sem dados.")
            return
        resumo = (
            df.groupby("setor")["nome"]
            .count()
            .reset_index()
            .rename(columns={"nome": "Funcionários", "setor": "Setor"})
            .sort_values("Funcionários", ascending=False)
        )
        resumo["% do total"] = (resumo["Funcionários"] / resumo["Funcionários"].sum() * 100).round(1)
        resumo["% do total"] = resumo["% do total"].astype(str) + "%"
        st.dataframe(resumo, use_container_width=True, hide_index=True)
        if _exportar:
            _exportar(resumo, nome="organograma_resumo", key_prefix="org_res",
                      titulo_pdf="Organograma — Resumo por Setor")


def aba_organograma() -> None:
    """Aba principal do organograma."""
    cabecalho_pagina(
        "Organograma",
        subtitulo="Estrutura hierárquica da empresa por setor, função e gestor",
        icone="🏢",
    )

    with st.spinner("Carregando organograma..."):
        df = _carregar_funcionarios()
    n_total = len(df)

    c1, c2 = st.columns([3, 1])
    with c1:
        st.metric("Funcionários ativos", n_total)
    with c2:
        n_setores = df["setor"].nunique() if not df.empty else 0
        st.metric("Setores", n_setores)

    divisor_secao()

    tipo_viz = st.radio(
        "Visualização",
        ["🌳 Treemap (setor/função)", "☀️ Sunburst", "👤 Por Gestor Direto"],
        horizontal=True,
        key="org_viz_tipo",
    )

    if df.empty:
        st.warning("Nenhum funcionário ativo encontrado no banco de dados.")
        return

    with st.container(border=True):
        with st.spinner("Gerando gráfico..."):
            if tipo_viz == "🌳 Treemap (setor/função)":
                _fig = _grafico_treemap(df)
            elif tipo_viz == "☀️ Sunburst":
                _fig = _grafico_sunburst(df)
            else:
                _fig = _grafico_gestor(df)

        if _fig is not None:
            st.plotly_chart(_fig, use_container_width=True)
            try:
                _png = _fig.to_image(format="png", width=1400, height=700, scale=2)
                st.download_button(
                    "⬇️ Baixar PNG",
                    data=_png,
                    file_name=f"organograma_{tipo_viz[:3].strip()}.png",
                    mime="image/png",
                    key="org_dl_png",
                    use_container_width=True,
                )
            except Exception as _e_png:
                st.caption(f"PNG indisponível: {_e_png}")

    divisor_secao()
    _tabela_resumo(df)

    with st.expander("📄 Lista completa", expanded=False):
        colunas = {c: c.capitalize() for c in df.columns if c != "status"}
        _df_lista = df.drop(columns=["status"]).rename(columns=colunas)
        st.dataframe(_df_lista, use_container_width=True, hide_index=True)
        if _exportar:
            _exportar(_df_lista, nome="organograma_lista", key_prefix="org_lst",
                      titulo_pdf="Organograma — Lista Completa")
