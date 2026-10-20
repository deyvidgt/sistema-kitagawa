# -*- coding: utf-8 -*-
"""
utils/heatmap_absenteismo.py
=============================
Mapa de calor de absenteísmo — dia da semana × semana do mês.
Mostra padrões de falta e pico de absenteísmo por setor.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Optional

import numpy as np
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


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)

_DIAS_PT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
_SEMANAS = ["1ª semana", "2ª semana", "3ª semana", "4ª semana", "5ª semana"]


def coletar_absenteismo(meses: int = 6, setor: Optional[str] = None) -> pd.DataFrame:
    corte = (date.today() - timedelta(days=meses * 30)).isoformat()
    try:
        with get_connection() as conn:
            sql = """
                SELECT r.data, r.nome, r.entrada, f.equipe
                FROM registros_ponto r
                LEFT JOIN funcionarios f ON r.nome = f.nome
                WHERE r.data >= ?
            """
            params: list = [corte]
            if setor:
                sql += " AND f.equipe = ?"
                params.append(setor)
            df = pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("coletar_absenteismo: %s", e)
        return pd.DataFrame()

    if df.empty:
        return df

    df["data_dt"] = pd.to_datetime(df["data"], errors="coerce")
    df = df.dropna(subset=["data_dt"])
    df["faltou"] = (df["entrada"].isna() | (df["entrada"] == "")).astype(int)
    df["dia_semana"] = df["data_dt"].dt.dayofweek      # 0=Seg
    df["semana_mes"] = (df["data_dt"].dt.day - 1) // 7  # 0=1ª semana
    return df


def montar_heatmap(df: pd.DataFrame) -> Optional[pd.DataFrame]:
    if df.empty:
        return None
    pivot = (df.groupby(["dia_semana", "semana_mes"])["faltou"]
             .mean()
             .mul(100)
             .reset_index()
             .pivot(index="dia_semana", columns="semana_mes", values="faltou"))
    return pivot


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_heatmap_absenteismo() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Mapa de Calor — Absenteísmo",
        subtitulo="Padrão de faltas por dia da semana e semana do mês. Identifica picos e sazonalidades.",
        icone="🔥",
    )
    painel_heatmap()


def painel_heatmap() -> None:
    """Conteúdo do mapa de calor — também é a aba 🔥 Mapa de calor da tela Absenteísmo."""
    st.caption("Padrão de faltas por dia da semana e semana do mês. Identifica picos e sazonalidades.")
    try:
        with get_connection() as conn:
            setores = [r[0] for r in conn.execute(
                "SELECT DISTINCT equipe FROM funcionarios WHERE equipe IS NOT NULL ORDER BY equipe"
            ).fetchall()]
    except Exception:
        setores = []

    c1, c2 = st.columns([1, 2])
    with c1:
        meses = st.slider("Meses de histórico", 1, 24, 6, key="hm_meses")
    with c2:
        setor_sel = st.multiselect("Filtrar setores", setores, key="hm_setores",
                                   placeholder="Todos os setores")

    df_list = []
    if setor_sel:
        for s in setor_sel:
            df_list.append(coletar_absenteismo(meses, s))
        df_raw = pd.concat(df_list, ignore_index=True) if df_list else pd.DataFrame()
    else:
        df_raw = coletar_absenteismo(meses)

    if df_raw.empty:
        st.info("Sem dados de ponto para o período selecionado.")
        return

    # ── KPIs ──────────────────────────────────────────────────────────────────
    total_reg = len(df_raw)
    total_fal = df_raw["faltou"].sum()
    taxa_geral = total_fal / total_reg * 100 if total_reg > 0 else 0

    k1, k2, k3 = st.columns(3)
    k1.metric("📋 Registros analisados", f"{total_reg:,}")
    k2.metric("❌ Total de faltas", int(total_fal))
    k3.metric("📊 Taxa geral de absenteísmo", f"{num_br(taxa_geral, '.1f')}%")

    st.divider()

    # ── Heatmap principal ─────────────────────────────────────────────────────
    pivot = montar_heatmap(df_raw)
    if pivot is not None:
        try:
            import plotly.graph_objects as go
            z = pivot.values
            x_labels = [_SEMANAS[i] for i in pivot.columns if i < len(_SEMANAS)]
            y_labels = [_DIAS_PT[i] for i in pivot.index if i < len(_DIAS_PT)]

            fig = go.Figure(go.Heatmap(
                z=z,
                x=x_labels,
                y=y_labels,
                colorscale="RdYlGn_r",
                text=[[f"{v:.1f}%" if not np.isnan(v) else "" for v in row] for row in z],
                texttemplate="%{text}",
                showscale=True,
                colorbar=dict(title="% Faltas"),
                zmin=0, zmax=30,
            ))
            fig.update_layout(
                title="Mapa de Calor — % de Faltas por Dia × Semana",
                height=380,
                xaxis_title="Semana do mês",
                yaxis_title="Dia da semana",
            )
            _plotly_chart(fig, file_name="heatmap_absenteismo.png", width="stretch")
        except Exception as e:
            st.warning(f"Heatmap indisponível: {e}")

    # ── Top dias com mais faltas ───────────────────────────────────────────────
    st.markdown("### 📊 Ranking de dias por absenteísmo")
    por_dia = (df_raw.groupby("dia_semana")["faltou"]
               .agg(["mean", "sum"])
               .rename(columns={"mean": "taxa", "sum": "total"})
               .reset_index())
    por_dia["Dia"] = por_dia["dia_semana"].apply(
        lambda d: _DIAS_PT[int(d)] if int(d) < len(_DIAS_PT) else str(d)
    )
    por_dia["Taxa (%)"] = (por_dia["taxa"] * 100).round(1)
    por_dia["Total faltas"] = por_dia["total"].astype(int)
    por_dia = por_dia.sort_values("taxa", ascending=False)
    _df_por_dia = por_dia[["Dia", "Taxa (%)", "Total faltas"]]
    st.dataframe(_df_por_dia, width="stretch", hide_index=True)
    if _exportar:
        _exportar(_df_por_dia, nome="absenteismo_por_dia", key_prefix="abs_dia",
                  titulo_pdf="Absenteísmo por Dia da Semana")

    # ── Evolução mensal ───────────────────────────────────────────────────────
    try:
        df_raw["ano_mes"] = df_raw["data_dt"].dt.to_period("M").astype(str)
        evol = (df_raw.groupby("ano_mes")["faltou"].mean().mul(100).reset_index()
                .rename(columns={"ano_mes": "Mês", "faltou": "Taxa (%)"}))
        evol["Taxa (%)"] = evol["Taxa (%)"].round(1)

        import plotly.express as px
        fig2 = px.line(evol, x="Mês", y="Taxa (%)",
                       title="Evolução Mensal do Absenteísmo",
                       markers=True, height=300)
        fig2.add_hline(y=taxa_geral, line_dash="dash",
                       annotation_text=f"Média {taxa_geral:.1f}%")
        _plotly_chart(fig2, file_name="absenteismo_mensal.png", width="stretch")
    except Exception:
        pass
