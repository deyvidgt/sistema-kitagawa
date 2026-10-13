# -*- coding: utf-8 -*-
"""
utils/analytics_ia.py
======================
Análises avançadas com IA — Sistema Kitagawa.

Funcionalidades:
  1. _prever_faltas_ia()       — Previsão de probabilidade de falta por colaborador
                                  usando histórico e Anthropic Claude
  2. _analisar_padroes_atraso() — Detecta padrões recorrentes de atraso (dia da
                                  semana, turno, período do mês)

A tela que usa estas funções é a IA Avançada (utils/analytics_ia_avancado.py).
"""
from __future__ import annotations
from utils.cache import TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO

import logging
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st


from utils.db import get_connection

logger = logging.getLogger(__name__)

# ── Dias da semana em português ───────────────────────────────────────────────
_DIAS_PT = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=TTL_MEDIO, show_spinner=False)
def _historico_registros(meses: int = 6) -> pd.DataFrame:
    """Retorna registros dos últimos N meses para análise."""
    corte = (date.today() - timedelta(days=meses * 31)).strftime("%Y-%m-%d")
    try:
        with get_connection() as conn:
            # ✅ FIX: pd.read_sql com conexão sqlite3 DBAPI2 gera UserWarning no
            # pandas moderno (requer SQLAlchemy engine). Usa cursor diretamente.
            cur = conn.execute(
                """
                SELECT r.nome, r.data,
                       COALESCE(r.entrada, '')       AS entrada,
                       COALESCE(r.normal, 0)         AS normal,
                       COALESCE(r.extra_50, 0)       AS extra_50,
                       COALESCE(r.extra_100, 0)      AS extra_100,
                       COALESCE(r.observacao, '')    AS observacao,
                       f.equipe, f.turno, f.tipo_escala
                FROM registros r
                LEFT JOIN funcionarios f ON UPPER(TRIM(f.nome)) = UPPER(TRIM(r.nome))
                WHERE r.data >= ?
                ORDER BY r.nome, r.data ASC
                """,
                [corte],
            )
            cols = [d[0] for d in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=cols)
    except Exception as e:
        logger.warning("_historico_registros: %s", e)
        return pd.DataFrame()


def _enriquecer(df: pd.DataFrame) -> pd.DataFrame:
    """Adiciona colunas derivadas: dia_semana, semana_mes, é_falta, é_atraso."""
    if df.empty:
        return df
    df = df.copy()
    df["data_dt"]    = pd.to_datetime(df["data"], errors="coerce")
    df["dia_semana"] = df["data_dt"].dt.dayofweek.map(lambda d: _DIAS_PT[d] if 0 <= d <= 6 else "?")
    df["semana_mes"] = df["data_dt"].dt.day.apply(lambda d: f"S{(d-1)//7+1}")
    df["e_falta"]    = (
        (df["entrada"] == "") |
        df["observacao"].str.upper().str.contains("FALTA", na=False)
    ) & ~df["observacao"].str.upper().str.contains("FOLGA|FÉRIAS|DISPENSA", na=False)
    # Atraso: trabalhou, mas menos de 7h (jornada < 87.5% das 8h padrão)
    df["e_atraso"]   = (df["normal"] > 0) & (df["normal"] < 7.0)
    return df


# ─────────────────────────────────────────────────────────────────────────────
# 1. PREVISÃO DE FALTAS (IA)
# ─────────────────────────────────────────────────────────────────────────────

def _resumo_historico_por_func(df: pd.DataFrame) -> list[dict]:
    """
    Consolida o histórico por funcionário para enviar à IA.
    Retorna lista de dicts com estatísticas por colaborador.
    Retorna [] para DataFrame vazio ou sem a coluna 'nome'.
    """
    if df.empty or "nome" not in df.columns:
        return []
    resumos = []
    for nome, grupo in df.groupby("nome"):
        total_dias    = len(grupo)
        total_faltas  = int(grupo["e_falta"].sum())
        total_atrasos = int(grupo["e_atraso"].sum())
        tx_falta      = round(total_faltas  / total_dias * 100, 1) if total_dias else 0
        tx_atraso     = round(total_atrasos / total_dias * 100, 1) if total_dias else 0

        # Dias da semana com mais faltas
        if total_faltas > 0:
            faltas_por_dia = grupo[grupo["e_falta"]]["dia_semana"].value_counts()
            pior_dia = faltas_por_dia.index[0] if not faltas_por_dia.empty else "N/A"
        else:
            pior_dia = "—"

        # Tendência: compara primeira e segunda metade do período
        meio   = total_dias // 2
        f_pri  = int(grupo.iloc[:meio]["e_falta"].sum())  if meio else 0
        f_seg  = int(grupo.iloc[meio:]["e_falta"].sum())
        tendencia = "piora" if f_seg > f_pri else ("melhora" if f_seg < f_pri else "estável")

        resumos.append({
            "nome":           nome,
            "total_dias":     total_dias,
            "total_faltas":   total_faltas,
            "taxa_falta_pct": tx_falta,
            "total_atrasos":  total_atrasos,
            "taxa_atraso_pct":tx_atraso,
            "pior_dia_semana":pior_dia,
            "tendencia":      tendencia,
            "equipe":         grupo["equipe"].iloc[0] if "equipe" in grupo.columns else "",
            "turno":          grupo["turno"].iloc[0]  if "turno"  in grupo.columns else "",
        })
    return resumos


def _prever_faltas_ia(resumos: list[dict], meses_analise: int) -> str:
    """
    Chama Claude ou Groq para gerar previsão de faltas com base nos resumos.
    Retorna o texto da análise ou mensagem de erro.
    """
    try:
        import requests as _req
    except ImportError:
        return "❌ Módulo 'requests' não instalado."

    # Obtém API key Claude
    api_key = ""
    try:
        import streamlit as _st
        api_key = _st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        pass
    if not api_key:
        import os
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    # Monta prompt antes da checagem de key — Groq também usa o mesmo prompt
    linhas = []
    for r in resumos:
        linhas.append(
            f"- {r['nome']} | Equipe: {r['equipe']} | Turno: {r['turno']} "
            f"| Faltas: {r['total_faltas']} ({r['taxa_falta_pct']}%) "
            f"| Atrasos: {r['total_atrasos']} ({r['taxa_atraso_pct']}%) "
            f"| Pior dia: {r['pior_dia_semana']} | Tendência: {r['tendencia']}"
        )

    prompt = f"""Você é um especialista em RH e análise preditiva de absenteísmo.

Com base nos dados históricos dos últimos {meses_analise} meses abaixo, forneça:

1. **Top 5 colaboradores com maior risco de falta no próximo mês** — com probabilidade estimada (%) e justificativa curta (1 linha cada)
2. **Padrões gerais identificados** — dias da semana, turnos ou equipes com maior concentração de faltas
3. **Recomendações preventivas concretas** — ações que o gestor pode tomar AGORA para reduzir absenteísmo
4. **Score de risco geral da equipe** — baixo / médio / alto com base nos índices

DADOS:
{chr(10).join(linhas)}

Seja direto, use listas e destaque os nomes em negrito. Responda em português."""

    # Tenta Groq primeiro (gratuito)
    try:
        from utils.llm_local import chamar_groq, verificar_groq
    except ImportError:
        from llm_local import chamar_groq, verificar_groq
    if verificar_groq():
        resultado = chamar_groq(prompt, max_tokens=1800)
        if resultado:
            return resultado

    if not api_key:
        return (
            "⚠️ Configure `GROQ_API_KEY` (gratuito em console.groq.com) ou "
            "`ANTHROPIC_API_KEY` em `.streamlit/secrets.toml` para habilitar análise por IA."
        )

    # Fallback: Claude (pago)
    try:
        resp = _req.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 1800,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=40,
        )
        if resp.status_code == 200:
            return resp.json()["content"][0]["text"]
        return f"❌ Erro API ({resp.status_code}): {resp.text[:300]}"
    except Exception as e:
        return f"❌ Falha na chamada: {e}"


# ─────────────────────────────────────────────────────────────────────────────
# 2. ANÁLISE DE PADRÃO DE ATRASOS
# ─────────────────────────────────────────────────────────────────────────────

def _detectar_padroes_atraso(df: pd.DataFrame) -> dict:
    """
    Detecta colaboradores com padrão recorrente de atraso.
    Retorna dict com:
      - 'por_dia':   DataFrame dia_semana × frequência
      - 'por_func':  DataFrame por funcionário (quais dias e frequência)
      - 'por_turno': DataFrame turno × freq
      - 'criticos':  lista de nomes com padrão confirmado (≥3 ocorrências no mesmo dia)
    """
    df_a = df[df["e_atraso"]].copy()
    if df_a.empty:
        return {"por_dia": pd.DataFrame(), "por_func": pd.DataFrame(),
                "por_turno": pd.DataFrame(), "criticos": []}

    # Frequência geral por dia da semana
    por_dia = (
        df_a.groupby("dia_semana")
        .size()
        .reset_index(name="atrasos")
        .sort_values("atrasos", ascending=False)
    )

    # Por funcionário: quais dias ele mais atrasa
    por_func_dia = (
        df_a.groupby(["nome", "dia_semana"])
        .size()
        .reset_index(name="ocorrencias")
        .sort_values(["nome", "ocorrencias"], ascending=[True, False])
    )

    # Colaboradores com padrão confirmado: ≥ 3 atrasos no mesmo dia
    criticos_df = por_func_dia[por_func_dia["ocorrencias"] >= 3]
    criticos = criticos_df["nome"].unique().tolist()

    # Resumo por funcionário
    por_func = (
        df_a.groupby("nome")
        .agg(
            total_atrasos=("e_atraso", "count"),
            dias_afetados=("dia_semana", "nunique"),
            pior_dia=("dia_semana", lambda x: x.value_counts().index[0]
                       if not x.empty else "—"),
        )
        .reset_index()
        .sort_values("total_atrasos", ascending=False)
    )

    # Por turno
    por_turno = pd.DataFrame()
    if "turno" in df_a.columns:
        por_turno = (
            df_a.groupby("turno")
            .size()
            .reset_index(name="atrasos")
            .sort_values("atrasos", ascending=False)
        )

    return {
        "por_dia":   por_dia,
        "por_func":  por_func,
        "por_turno": por_turno,
        "criticos":  criticos,
        "detalhe_criticos": por_func_dia[por_func_dia["nome"].isin(criticos)] if criticos else pd.DataFrame(),
    }
