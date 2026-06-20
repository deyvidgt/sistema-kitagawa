# -*- coding: utf-8 -*-
"""
utils/nine_box.py
==================
9-box matrix — potencial × desempenho.
Lê avaliações do módulo avaliacao_desempenho.py e notas de potencial
armazenadas em `nine_box_potencial`.
"""
from __future__ import annotations

import logging
from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.download_utils import plotly_chart as _plotly_chart
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
    from download_utils import plotly_chart as _plotly_chart
    try:
        from export_utils import botoes_exportar as _exportar
    except ImportError:
        _exportar = None

logger = logging.getLogger(__name__)

_DDL = """
CREATE TABLE IF NOT EXISTS nine_box_potencial (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    funcionario TEXT NOT NULL UNIQUE,
    potencial   REAL NOT NULL DEFAULT 3,
    observacoes TEXT DEFAULT '',
    avaliado_em TEXT DEFAULT ''
);
"""

_QUADRANTES = {
    (3, 3): ("⭐ Alto Pot / Alto Des",      "#1b5e20"),
    (3, 2): ("🚀 Alto Pot / Médio Des",     "#2e7d32"),
    (3, 1): ("🔧 Alto Pot / Baixo Des",     "#f57f17"),
    (2, 3): ("💎 Médio Pot / Alto Des",     "#1565c0"),
    (2, 2): ("✅ Médio Pot / Médio Des",    "#1976d2"),
    (2, 1): ("📈 Médio Pot / Baixo Des",    "#e65100"),
    (1, 3): ("👀 Baixo Pot / Alto Des",     "#6a1b9a"),
    (1, 2): ("⏳ Baixo Pot / Médio Des",    "#7b1fa2"),
    (1, 1): ("⚠️ Baixo Pot / Baixo Des",   "#b71c1c"),
}


def _garantir_tabela() -> None:
    try:
        with get_connection() as conn:
            conn.executescript(_DDL)
    except Exception as e:
        logger.error("nine_box._garantir_tabela: %s", e)


def _escala_3(nota: float) -> int:
    if nota >= 4:
        return 3
    if nota >= 2.5:
        return 2
    return 1


def coletar_nine_box(ciclo_id: Optional[int] = None) -> pd.DataFrame:
    _garantir_tabela()
    try:
        with get_connection() as conn:
            # Nota de desempenho (media das avaliações do ciclo)
            sql_des = """
                SELECT avaliado, AVG(nota_geral) AS nota_desempenho
                FROM avaliacao_respostas
            """
            params: list = []
            if ciclo_id:
                sql_des += " WHERE ciclo_id = ?"
                params.append(ciclo_id)
            sql_des += " GROUP BY avaliado"
            df_des = pd.read_sql(sql_des, conn, params=params)

            # Nota de potencial
            df_pot = pd.read_sql(
                "SELECT funcionario AS avaliado, potencial FROM nine_box_potencial", conn
            )
    except Exception as e:
        logger.error("coletar_nine_box: %s", e)
        return pd.DataFrame()

    if df_des.empty:
        return pd.DataFrame()

    df = df_des.merge(df_pot, on="avaliado", how="left")
    df["potencial"]        = pd.to_numeric(df["potencial"], errors="coerce").fillna(3.0)
    df["nota_desempenho"]  = pd.to_numeric(df["nota_desempenho"], errors="coerce").fillna(3.0)
    df["eixo_des"]         = df["nota_desempenho"].apply(_escala_3)
    df["eixo_pot"]         = df["potencial"].apply(_escala_3)
    df["quadrante_key"]    = list(zip(df["eixo_pot"], df["eixo_des"]))
    df["quadrante"]        = df["quadrante_key"].map(lambda k: _QUADRANTES.get(k, ("Sem dado", "#grey"))[0])
    df["cor_quadrante"]    = df["quadrante_key"].map(lambda k: _QUADRANTES.get(k, ("", "#grey"))[1])
    return df


from typing import Optional


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_nine_box() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "9-Box Matrix",
        subtitulo="Grade potencial × desempenho para gestão de talentos.",
        icone="🎲",
    )

    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]
            ciclos_rows = conn.execute(
                "SELECT id, nome FROM avaliacao_ciclos ORDER BY criado_em DESC"
            ).fetchall() if True else []
    except Exception:
        nomes, ciclos_rows = [], []

    tab_matrix, tab_pot = st.tabs(["📊 Matriz 9-Box", "✏️ Notas de Potencial"])

    with tab_matrix:
        ciclo_opts = {"Todos os ciclos": None}
        for rid, rn in ciclos_rows:
            ciclo_opts[rn] = rid
        ciclo_sel = st.selectbox("Ciclo de avaliação", list(ciclo_opts.keys()), key="nb_ciclo")
        ciclo_id  = ciclo_opts[ciclo_sel]

        df = coletar_nine_box(ciclo_id)
        if df.empty:
            st.info("Sem avaliações para montar a matriz. Cadastre ciclos e avaliações de desempenho, e defina as notas de potencial.")
        else:
            try:
                import plotly.graph_objects as go

                fig = go.Figure()
                # Grade 9 quadrantes
                for i in range(1, 4):
                    for j in range(1, 4):
                        _, cor = _QUADRANTES.get((i, j), ("", "#eeeeee"))
                        fig.add_shape(type="rect",
                                      x0=j-1, x1=j, y0=i-1, y1=i,
                                      fillcolor=cor, opacity=0.15, line_width=1)

                for _, r in df.iterrows():
                    jitter_x = (hash(r["avaliado"]) % 100) / 500
                    jitter_y = (hash(r["avaliado"] + "y") % 100) / 500
                    fig.add_trace(go.Scatter(
                        x=[r["eixo_des"] - 0.5 + jitter_x],
                        y=[r["eixo_pot"] - 0.5 + jitter_y],
                        mode="markers+text",
                        text=[r["avaliado"].split()[0]],
                        textposition="top center",
                        marker=dict(size=14, color=r["cor_quadrante"], symbol="circle"),
                        hovertemplate=(
                            f"<b>{r['avaliado']}</b><br>"
                            f"Desempenho: {r['nota_desempenho']:.1f}<br>"
                            f"Potencial: {r['potencial']:.1f}<br>"
                            f"Quadrante: {r['quadrante']}<extra></extra>"
                        ),
                        showlegend=False,
                    ))

                fig.update_layout(
                    height=500,
                    xaxis=dict(range=[0, 3], tickvals=[0.5, 1.5, 2.5],
                               ticktext=["Baixo Des.", "Médio Des.", "Alto Des."],
                               title="Desempenho"),
                    yaxis=dict(range=[0, 3], tickvals=[0.5, 1.5, 2.5],
                               ticktext=["Baixo Pot.", "Médio Pot.", "Alto Pot."],
                               title="Potencial"),
                    title="9-Box Matrix — Potencial × Desempenho",
                )
                _plotly_chart(fig, file_name="nine_box.png", use_container_width=True)
            except Exception as e:
                st.warning(f"Gráfico indisponível: {e}")

            # Tabela
            _df_9box = df[["avaliado", "nota_desempenho", "potencial", "quadrante"]].rename(columns={
                "avaliado": "Funcionário",
                "nota_desempenho": "Desempenho (0-5)",
                "potencial": "Potencial (0-5)",
                "quadrante": "Quadrante",
            }).sort_values("quadrante")
            st.dataframe(_df_9box, use_container_width=True, hide_index=True)
            if _exportar:
                _exportar(_df_9box, nome="nine_box", key_prefix="nb_tbl",
                          titulo_pdf="9-Box Matrix — Potencial × Desempenho")

    with tab_pot:
        st.markdown("### Definir Nota de Potencial por Funcionário")
        st.info("Nota de potencial: 1–5, onde 5 = alto potencial de crescimento.")
        func_pot = st.selectbox("Funcionário", nomes, key="nb_pot_func")
        nota_pot = st.slider("Nota de potencial", 1.0, 5.0, 3.0, step=0.5, key="nb_pot_nota")
        obs_pot  = st.text_input("Observações", key="nb_pot_obs")

        if st.button("💾 Salvar Potencial", key="nb_pot_salvar"):
            _garantir_tabela()
            try:
                with get_connection() as conn:
                    conn.execute(
                        """INSERT OR REPLACE INTO nine_box_potencial
                           (funcionario, potencial, observacoes, avaliado_em)
                           VALUES (?, ?, ?, ?)""",
                        (func_pot, nota_pot, obs_pot, date.today().isoformat()),
                    )
                st.success(f"✅ Potencial de {func_pot} salvo: {nota_pot}")
            except Exception as e:
                st.error(f"❌ {e}")
