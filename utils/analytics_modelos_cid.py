# -*- coding: utf-8 -*-
"""
analytics_modelos_cid.py
=========================
Coleta e análise de atestados por CID-10 — dados + IA.
A aba Streamlit completa vive em analytics_ia_avancado.py (aba_cid_ia).
Extraído de analytics_modelos.py (sessão 10, 2026-06-17).
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.cache import TTL_LONGO
except Exception:
    try:
        from db import get_connection
        from cache import TTL_LONGO
    except Exception:
        get_connection = None
        TTL_LONGO = 3600

logger = logging.getLogger(__name__)

# Grupos CID-10 mais comuns em ambiente agroindustrial
_GRUPOS_CID = {
    "J": "🤧 Respiratórias (Gripe/Covid)",
    "M": "💪 Musculoesqueléticas (LER/Lombar)",
    "F": "🧠 Saúde Mental (Ansiedade/Depressão)",
    "K": "❤️ Digestivas",
    "S": "🩹 Lesões/Acidentes",
    "Z": "📋 Consultas/Preventivos",
    "R": "❓ Sintomas Inespecíficos",
    "G": "🧬 Neurológicas",
    "I": "❤️ Circulatórias",
    "L": "🌡️ Dermatológicas",
}


@st.cache_data(ttl=TTL_LONGO, show_spinner=False)
def _coletar_dados_cid(meses: int = 12) -> pd.DataFrame:
    """Coleta atestados com CID, enriquece com dados do funcionário."""
    corte = (date.today() - timedelta(days=meses * 31)).strftime("%Y-%m-%d")
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT
                    a.nome_funcionario AS nome,
                    a.data_inicio,
                    a.dias,
                    UPPER(TRIM(a.cid))          AS cid,
                    COALESCE(a.descricao_cid,'') AS descricao_cid,
                    COALESCE(a.tipo,'Médico')    AS tipo,
                    f.equipe,
                    f.turno,
                    f.funcao
                FROM atestados a
                LEFT JOIN funcionarios f
                    ON UPPER(TRIM(f.nome)) = UPPER(TRIM(a.nome_funcionario))
                WHERE a.data_inicio >= ?
                ORDER BY a.data_inicio DESC
                """,
                conn, params=[corte],
            )
    except Exception as e:
        logger.error("_coletar_dados_cid: %s", e)
        return pd.DataFrame()

    if df.empty:
        return df

    df["data_dt"]    = pd.to_datetime(df["data_inicio"], errors="coerce")
    df["mes"]        = df["data_dt"].dt.month
    df["dia_semana"] = df["data_dt"].dt.dayofweek
    df["grupo_cid"]  = df["cid"].str[:1].map(_GRUPOS_CID).fillna("🔹 Outros")
    df["cid_base"]   = df["cid"].str[:3]

    return df


def _ia_cid(df: pd.DataFrame, meses: int) -> str:
    """Chama Claude com análise de atestados por CID."""
    try:
        from utils.analytics_modelos import _chamar_claude
    except ImportError:
        from analytics_modelos import _chamar_claude

    if df.empty:
        return "Sem dados de atestados para analisar."

    por_grupo = (
        df.groupby("grupo_cid")
        .agg(atestados=("nome","count"), dias=("dias","sum"))
        .reset_index()
        .sort_values("dias", ascending=False)
    )

    por_cid = (
        df.groupby(["cid_base","descricao_cid"])
        .agg(atestados=("nome","count"), dias=("dias","sum"),
             func_distintos=("nome","nunique"))
        .reset_index()
        .sort_values("dias", ascending=False)
        .head(10)
    )

    _dias_pt = ["Segunda","Terça","Quarta","Quinta","Sexta","Sábado","Domingo"]
    por_dia = (
        df.groupby("dia_semana")
        .agg(atestados=("nome","count"))
        .reset_index()
    )
    por_dia["dia_nome"] = por_dia["dia_semana"].map(lambda d: _dias_pt[d] if 0<=d<=6 else "?")

    por_equipe = (
        df[df["equipe"].notna() & (df["equipe"] != "")]
        .groupby("equipe")
        .agg(atestados=("nome","count"), dias=("dias","sum"))
        .reset_index()
        .sort_values("dias", ascending=False)
    )

    recorrentes = (
        df.groupby("nome")
        .agg(n=("nome","count"), dias_total=("dias","sum"),
             cids=("cid_base", lambda x: ", ".join(x.unique()[:4])))
        .reset_index()
        .query("n >= 3")
        .sort_values("dias_total", ascending=False)
    )

    def _fmt_df(d, cols) -> str:
        if d.empty:
            return "Nenhum dado."
        return "\n".join(
            "• " + " | ".join(f"{c}: {str(row[c])}" for c in cols)
            for _, row in d.iterrows()
        )

    prompt = f"""Você é um médico do trabalho e especialista em saúde ocupacional.

Analise os dados de atestados médicos dos últimos {meses} meses:

**POR GRUPO DE DOENÇA (CID-10):**
{_fmt_df(por_grupo, ['grupo_cid','atestados','dias'])}

**TOP 10 CIDs MAIS FREQUENTES:**
{_fmt_df(por_cid, ['cid_base','descricao_cid','atestados','dias','func_distintos'])}

**CONCENTRAÇÃO POR DIA DA SEMANA:**
{_fmt_df(por_dia[['dia_nome','atestados']], ['dia_nome','atestados'])}

**CONCENTRAÇÃO POR EQUIPE:**
{_fmt_df(por_equipe, ['equipe','atestados','dias'])}

**FUNCIONÁRIOS COM RECORRÊNCIA (≥3 atestados):**
{_fmt_df(recorrentes, ['nome','n','dias_total','cids'])}

Forneça:
1. **Diagnóstico do perfil de saúde** — principais grupos de risco
2. **Detecção de padrões suspeitos** — picos em segunda-feira, concentração por equipe
3. **Riscos ocupacionais identificados** — CIDs com causa raiz no trabalho
4. **Funcionários com atenção prioritária** — frequência de atestados
5. **Recomendações preventivas** — ações de saúde ocupacional, CIPA, ergonomia
6. **ROI estimado** — custo do absenteísmo e potencial de redução

Seja preciso e use linguagem técnica de saúde ocupacional. Responda em português."""

    return _chamar_claude(prompt, max_tokens=2200)
