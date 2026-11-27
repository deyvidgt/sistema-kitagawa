# -*- coding: utf-8 -*-
"""
utils/comparativo_folha.py
===========================
Comparativo de folha de pagamento mês a mês — Sistema Kitagawa.

Mostra a evolução da folha com destaque automático para variações
significativas e explicação das causas (extras, rescisões, novos colaboradores).

Uso:
    from utils.comparativo_folha import aba_comparativo_folha
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

# Silencia FutureWarning de downcasting implícito no fillna/ffill/bfill
# (comportamento já correto — aviso removido no pandas 3.0)
try:
    pd.set_option('future.no_silent_downcasting', True)
except Exception:
    pass

from utils.db import get_connection
from utils.formatadores import formatar_moeda, MESES_PT
from utils.download_utils import plotly_chart as _plotly_chart, download_button as _dl_button


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)

_MESES = ["Jan","Fev","Mar","Abr","Mai","Jun","Jul","Ago","Set","Out","Nov","Dez"]


# ─────────────────────────────────────────────────────────────────────────────
# COLETA
# ─────────────────────────────────────────────────────────────────────────────

def coletar_folha_mensal(meses: int = 12) -> pd.DataFrame:
    """Consolida custo de folha por mês a partir dos registros de ponto.

    Retorna DataFrame com colunas:
      ano_mes, mes_label, total_salarios, total_extras, total_bruto,
      total_inss, total_liquido, headcount, admissoes, demissoes
    """
    from datetime import timedelta

    corte = (pd.Timestamp(date.today().replace(day=1)) - pd.DateOffset(months=meses - 1)).strftime("%Y-%m-%d")

    try:
        with get_connection() as conn:
            # Horas e salários por mês
            df_horas = pd.read_sql(
                """
                SELECT
                    SUBSTR(r.data, 1, 7) AS ano_mes,
                    COUNT(DISTINCT r.nome) AS headcount,
                    SUM(COALESCE(r.normal, 0))    AS h_normal,
                    SUM(COALESCE(r.extra_50, 0))  AS h_extra_50,
                    SUM(COALESCE(r.extra_100, 0)) AS h_extra_100,
                    SUM(COALESCE(r.adicional_noturno, 0)) AS h_noturno
                FROM registros_ponto r
                WHERE r.data >= ? AND r.entrada != ''
                GROUP BY ano_mes
                ORDER BY ano_mes
                """,
                conn, params=(corte,),
            )

            # Salários base (último salário de cada funcionário no mês)
            df_sal = pd.read_sql(
                """
                SELECT
                    r.ano_mes,
                    SUM(COALESCE(f.salario_base, 0)) AS total_salarios
                FROM (
                    SELECT DISTINCT nome, SUBSTR(data, 1, 7) AS ano_mes
                    FROM registros_ponto WHERE data >= ?
                ) r
                LEFT JOIN funcionarios f ON f.nome = r.nome
                GROUP BY r.ano_mes
                """,
                conn, params=(corte,),
            )

            # Admissões e demissões por mês
            df_mov = pd.read_sql(
                """
                SELECT
                    SUBSTR(data_admissao, 1, 7) AS ano_mes_adm,
                    COUNT(*) AS admissoes
                FROM funcionarios
                WHERE data_admissao >= ?
                GROUP BY ano_mes_adm
                """,
                conn, params=(corte,),
            )
            df_dem = pd.read_sql(
                """
                SELECT
                    SUBSTR(data_demissao, 1, 7) AS ano_mes_dem,
                    COUNT(*) AS demissoes
                FROM funcionarios
                WHERE data_demissao >= ? AND data_demissao IS NOT NULL
                GROUP BY ano_mes_dem
                """,
                conn, params=(corte,),
            )

    except Exception as e:
        logger.error("coletar_folha_mensal: %s", e)
        return pd.DataFrame()

    if df_horas.empty:
        return pd.DataFrame()

    # Merge
    df = df_horas.merge(df_sal, on="ano_mes", how="left")
    df = df.merge(df_mov.rename(columns={"ano_mes_adm": "ano_mes"}), on="ano_mes", how="left")
    df = df.merge(df_dem.rename(columns={"ano_mes_dem": "ano_mes"}), on="ano_mes", how="left")
    df = df.fillna(0).infer_objects(copy=False)

    # Calcula custo de extras
    try:
        from utils.calculos_pagamento import _Constantes, calcular_valor_hora
        mult50  = _Constantes.MULTIPLICADOR_50
        mult100 = _Constantes.MULTIPLICADOR_100
    except Exception:
        mult50, mult100 = 1.5, 2.0

    # Valor hora médio estimado (headcount pode ser 0)
    df["salario_medio"] = df.apply(
        lambda r: r["total_salarios"] / max(r["headcount"], 1), axis=1
    )
    df["vh_medio"] = df["salario_medio"] / 220.0

    df["custo_extra_50"]  = df["h_extra_50"]  * df["vh_medio"] * mult50
    df["custo_extra_100"] = df["h_extra_100"] * df["vh_medio"] * mult100
    df["total_extras"]    = df["custo_extra_50"] + df["custo_extra_100"]
    df["total_bruto"]     = df["total_salarios"] + df["total_extras"]

    # INSS estimado (alíquota média 12%)
    df["total_inss"]    = df["total_bruto"] * 0.12
    df["total_liquido"] = df["total_bruto"] - df["total_inss"]

    # Label legível
    def _label(ano_mes: str) -> str:
        try:
            ano, mes = ano_mes.split("-")
            return f"{_MESES[int(mes)-1]}/{ano}"
        except Exception:
            return ano_mes

    df["mes_label"] = df["ano_mes"].apply(_label)

    return df[[
        "ano_mes", "mes_label", "headcount",
        "total_salarios", "total_extras", "total_bruto",
        "total_inss", "total_liquido",
        "h_extra_50", "h_extra_100",
        "admissoes", "demissoes",
    ]]


def _variacao(atual: float, anterior: float) -> tuple[float, str]:
    """Retorna (pct_variacao, emoji_tendencia)."""
    if anterior == 0:
        return 0.0, "➡️"
    pct = (atual - anterior) / anterior * 100
    return round(pct, 1), ("📈" if pct > 3 else "📉" if pct < -3 else "➡️")


def _detectar_causas(row: pd.Series, prev: Optional[pd.Series]) -> list[str]:
    """Detecta as principais causas de variação na folha."""
    causas = []
    if prev is None:
        return causas

    delta_extras = row["total_extras"] - prev["total_extras"]
    delta_hc     = row["headcount"]    - prev["headcount"]

    if row["admissoes"] > 0:
        causas.append(f"➕ {int(row['admissoes'])} admissão(ões)")
    if row["demissoes"] > 0:
        causas.append(f"➖ {int(row['demissoes'])} desligamento(s)")
    if abs(delta_hc) > 0 and row["admissoes"] == 0 and row["demissoes"] == 0:
        causas.append(f"👥 Headcount: {int(prev['headcount'])} → {int(row['headcount'])}")
    if abs(delta_extras) > 500:
        sinal = "+" if delta_extras > 0 else ""
        causas.append(f"⏱️ Extras: {sinal}{formatar_moeda(delta_extras)}")

    return causas if causas else ["Variação nos salários base"]


# ─────────────────────────────────────────────────────────────────────────────
# ABA PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

def aba_comparativo_folha() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Comparativo de Folha",
        subtitulo=(
            "Evolução mensal da folha e comparativo de custo entre equipes — "
            "extras, absenteísmo e custo por colaborador."
        ),
        icone="📊",
    )

    tab_mensal, tab_equipe = st.tabs([
        "📅 Mês a Mês",
        "🏭 Por Equipe",
    ])

    with tab_mensal:
        _aba_mensal()

    with tab_equipe:
        try:
            from utils.custo_equipe import aba_custo_por_equipe
            aba_custo_por_equipe()
        except Exception as e:
            st.error(f"Módulo de custo por equipe indisponível: {e}")


def _aba_mensal() -> None:
    col_m, col_eq = st.columns([2, 3])
    with col_m:
        n_meses = st.slider("Meses de histórico", 3, 24, 12, key="cf_meses")
    with col_eq:
        try:
            with get_connection() as conn:
                equipes = [r[0] for r in conn.execute(
                    "SELECT DISTINCT equipe FROM funcionarios WHERE equipe IS NOT NULL ORDER BY equipe"
                ).fetchall()]
        except Exception:
            equipes = []
        equipe_sel = st.multiselect(
            "Filtrar equipes (vazio = todas)",
            equipes, key="cf_equipes",
            placeholder="Todas as equipes",
        )

    with st.spinner("Calculando folha mensal..."):
        df = coletar_folha_mensal(n_meses)

    if df.empty:
        st.info("Sem dados suficientes de ponto para calcular a folha mensal.")
        return

    # ── KPIs do último mês ────────────────────────────────────────────────────
    ultimo = df.iloc[-1]
    anterior = df.iloc[-2] if len(df) >= 2 else None

    var_bruto, emoji_b = _variacao(ultimo["total_bruto"], anterior["total_bruto"] if anterior is not None else 0)
    var_hc,    emoji_h = _variacao(ultimo["headcount"],   anterior["headcount"]   if anterior is not None else 0)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        f"💰 Folha Bruta — {ultimo['mes_label']}",
        formatar_moeda(ultimo["total_bruto"]),
        f"{num_br(var_bruto, '+.1f')}% {emoji_b}",
        delta_color="inverse",
    )
    k2.metric("💸 Custo Extras", formatar_moeda(ultimo["total_extras"]),
              f"{formatar_moeda(ultimo['h_extra_50']+ultimo['h_extra_100'])} horas")
    k3.metric("👥 Headcount", int(ultimo["headcount"]), f"{num_br(var_hc, '+.0f')}% {emoji_h}")
    k4.metric("💳 Folha Líquida (est.)", formatar_moeda(ultimo["total_liquido"]),
              help="Estimativa: bruto − INSS 12%")

    st.divider()

    # ── Gráfico de barras empilhadas ──────────────────────────────────────────
    try:
        import plotly.graph_objects as go
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=df["mes_label"], y=df["total_salarios"],
            name="Salários Base", marker_color="#1565c0",
        ))
        fig.add_trace(go.Bar(
            x=df["mes_label"], y=df["total_extras"],
            name="Horas Extras", marker_color="#e65100",
        ))
        fig.add_trace(go.Scatter(
            x=df["mes_label"], y=df["total_bruto"],
            name="Total Bruto", mode="lines+markers",
            line=dict(color="#2e7d32", width=2), yaxis="y",
        ))
        fig.update_layout(
            barmode="stack", title="Evolução da Folha de Pagamento",
            legend=dict(orientation="h", yanchor="bottom", y=1.02),
            height=400,
        )
        _plotly_chart(fig, file_name="comparativo_folha.png", width="stretch")
    except Exception as e:
        st.warning(f"Gráfico indisponível: {e}")

    # ── Tabela detalhada com variação e causas ────────────────────────────────
    st.markdown("### 📋 Detalhamento Mensal")

    for i, row in df.iterrows():
        prev = df.iloc[i - 1] if i > 0 else None
        var, emoji = _variacao(row["total_bruto"], prev["total_bruto"] if prev is not None else 0)
        causas = _detectar_causas(row, prev)

        cor_borda = "#c62828" if var > 10 else "#2e7d32" if var < -10 else "#1565c0"
        sinal = f"{var:+.1f}%" if prev is not None else "—"

        with st.container():
            c1, c2, c3, c4, c5 = st.columns([2, 2, 2, 1, 3])
            c1.markdown(f"**{row['mes_label']}**")
            c2.markdown(f"💰 {formatar_moeda(row['total_bruto'])}")
            c3.markdown(f"{emoji} {sinal}" if prev is not None else "—")
            c4.markdown(f"👥 {int(row['headcount'])}")
            c5.markdown(" · ".join(causas) if causas else "—")

    st.divider()

    # ── Exportar Excel ────────────────────────────────────────────────────────
    _chave_xl = "_cf_excel"
    if st.button("📥 Exportar Excel", key="cf_export"):
        import io
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            df.rename(columns={
                "mes_label": "Mês", "headcount": "Headcount",
                "total_salarios": "Salários (R$)", "total_extras": "Extras (R$)",
                "total_bruto": "Total Bruto (R$)", "total_liquido": "Líquido Estimado (R$)",
                "admissoes": "Admissões", "demissoes": "Demissões",
            }).to_excel(w, index=False, sheet_name="Comparativo Folha")
        buf.seek(0)
        st.session_state[_chave_xl] = buf.read()

    if _chave_xl in st.session_state:
        _dl_button(
            "⬇️ Baixar Excel",
            data=st.session_state[_chave_xl],
            file_name=f"comparativo_folha_{date.today().strftime('%m%Y')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="cf_dl",
        )
