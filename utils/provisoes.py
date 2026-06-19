# -*- coding: utf-8 -*-
"""
utils/provisoes.py
==================
Provisões automáticas de folha — 13º, férias e rescisão por funcionário.

Calcula em tempo real com base no salário_base e data_admissao.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda
    from utils.download_utils import plotly_chart as _plotly_chart
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda
    from download_utils import plotly_chart as _plotly_chart

logger = logging.getLogger(__name__)

_FGTS_ALIQ    = 0.08
_INSS_MED     = 0.12   # alíquota média estimada
_FERIAS_CONST = 1 / 3  # adicional de 1/3 sobre férias
_DECIMO_CONST = 1 / 12  # provisionado mensalmente


def calcular_provisoes_funcionario(
    salario: float,
    data_admissao: str,
    ref: Optional[date] = None,
) -> dict:
    """Calcula provisões acumuladas desde admissão até data de referência."""
    ref = ref or date.today()
    try:
        adm = date.fromisoformat(str(data_admissao)[:10])
    except Exception:
        adm = ref

    meses = max(0, (ref.year - adm.year) * 12 + (ref.month - adm.month))
    frac_mes = meses % 12  # meses no ano corrente para 13º

    # 13º proporcional (meses no ano corrente / 12)
    decimo = salario * (frac_mes / 12) if frac_mes > 0 else salario * _DECIMO_CONST

    # Férias proporcionais
    meses_ferias = meses % 12
    ferias = salario * (meses_ferias / 12) * (1 + _FERIAS_CONST)

    # Rescisão estimada: FGTS acumulado (8% × salário × meses) + aviso prévio
    fgts_acum  = salario * _FGTS_ALIQ * meses
    aviso_prev = salario  # 1 mês de salário como provisão de aviso prévio
    multa_fgts = fgts_acum * 0.40  # multa rescisória 40%

    total = decimo + ferias + fgts_acum + aviso_prev + multa_fgts

    return {
        "meses_trabalhados": meses,
        "decimo_proporcional": round(decimo, 2),
        "ferias_proporcionais": round(ferias, 2),
        "fgts_acumulado": round(fgts_acum, 2),
        "multa_fgts_40pct": round(multa_fgts, 2),
        "aviso_previo": round(aviso_prev, 2),
        "total_provisao": round(total, 2),
    }


def coletar_provisoes_empresa(filtro_setor: Optional[str] = None) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            sql = """
                SELECT nome, cargo, equipe AS setor,
                       COALESCE(salario_base, 0) AS salario_base,
                       data_admissao
                FROM funcionarios WHERE status = 'Ativo'
            """
            params: list = []
            if filtro_setor:
                sql += " AND equipe = ?"
                params.append(filtro_setor)
            df = pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("coletar_provisoes: %s", e)
        return pd.DataFrame()

    if df.empty:
        return df

    rows = []
    for _, r in df.iterrows():
        p = calcular_provisoes_funcionario(r["salario_base"], r.get("data_admissao", ""))
        rows.append({
            "nome": r["nome"],
            "setor": r.get("setor", ""),
            "cargo": r.get("cargo", ""),
            "salario_base": r["salario_base"],
            **p,
        })
    return pd.DataFrame(rows)


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_provisoes() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Provisões Automáticas",
        subtitulo="13º salário, férias proporcionais e rescisão estimada por funcionário em tempo real.",
        icone="📑",
    )

    try:
        with get_connection() as conn:
            setores = [r[0] for r in conn.execute(
                "SELECT DISTINCT equipe FROM funcionarios WHERE status='Ativo' AND equipe IS NOT NULL ORDER BY equipe"
            ).fetchall()]
    except Exception:
        setores = []

    c1, c2 = st.columns([2, 1])
    with c1:
        setor_sel = st.selectbox("Filtrar setor", ["Todos"] + setores, key="prov_setor")
    with c2:
        ref_date = st.date_input("Data de referência", value=date.today(), key="prov_ref")

    with st.spinner("Calculando provisões..."):
        df = coletar_provisoes_empresa(
            filtro_setor=setor_sel if setor_sel != "Todos" else None
        )

    if df.empty:
        st.info("Sem dados de funcionários ativos.")
        return

    # ── KPIs totais ───────────────────────────────────────────────────────────
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("👥 Funcionários",        len(df))
    k2.metric("🎄 13º Provisionado",    formatar_moeda(df["decimo_proporcional"].sum()))
    k3.metric("🌴 Férias Provisionadas", formatar_moeda(df["ferias_proporcionais"].sum()))
    k4.metric("🏦 FGTS Acumulado",      formatar_moeda(df["fgts_acumulado"].sum()))
    k5.metric("⚠️ Total Provisão",      formatar_moeda(df["total_provisao"].sum()))

    st.divider()

    # ── Gráfico por setor ─────────────────────────────────────────────────────
    try:
        import plotly.graph_objects as go
        grp = df.groupby("setor")[["decimo_proporcional", "ferias_proporcionais",
                                    "fgts_acumulado", "aviso_previo"]].sum().reset_index()
        fig = go.Figure()
        for col, label, cor in [
            ("decimo_proporcional",  "13º",    "#1565c0"),
            ("ferias_proporcionais", "Férias", "#2e7d32"),
            ("fgts_acumulado",       "FGTS",   "#e65100"),
            ("aviso_previo",         "Aviso",  "#6a1b9a"),
        ]:
            fig.add_trace(go.Bar(x=grp["setor"], y=grp[col], name=label, marker_color=cor))
        fig.update_layout(barmode="stack", title="Provisões por Setor", height=380)
        _plotly_chart(fig, file_name="provisoes_setor.png", use_container_width=True)
    except Exception:
        pass

    # ── Tabela detalhada ──────────────────────────────────────────────────────
    st.markdown("### 📋 Detalhamento por Funcionário")
    df_exib = df.copy()
    for col in ["salario_base", "decimo_proporcional", "ferias_proporcionais",
                "fgts_acumulado", "multa_fgts_40pct", "aviso_previo", "total_provisao"]:
        df_exib[col] = df_exib[col].apply(formatar_moeda)
    df_exib["meses_trabalhados"] = df["meses_trabalhados"].astype(int)

    st.dataframe(
        df_exib.rename(columns={
            "nome": "Nome", "setor": "Setor", "cargo": "Cargo",
            "salario_base": "Salário", "meses_trabalhados": "Meses",
            "decimo_proporcional": "13º", "ferias_proporcionais": "Férias",
            "fgts_acumulado": "FGTS", "multa_fgts_40pct": "Multa 40%",
            "aviso_previo": "Aviso", "total_provisao": "Total",
        }),
        use_container_width=True,
        hide_index=True,
    )

    # ── Export Excel ──────────────────────────────────────────────────────────
    if st.button("📥 Exportar Excel", key="prov_export"):
        import io
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            df.to_excel(w, index=False, sheet_name="Provisões")
        buf.seek(0)
        st.session_state["_prov_xl"] = buf.read()
    if "_prov_xl" in st.session_state:
        try:
            from utils.download_utils import download_button as _dl
        except ImportError:
            from download_utils import download_button as _dl
        _dl("⬇️ Baixar Excel", data=st.session_state["_prov_xl"],
            file_name=f"provisoes_{date.today().strftime('%m%Y')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="prov_dl")
