# -*- coding: utf-8 -*-
"""
relatorios_calculos.py — Funções puras de cálculo para relatórios de ponto
============================================================================
Sistema Kitagawa v2026.5
Extraído de relatorios.py — funções testáveis sem Streamlit.
"""
from __future__ import annotations
import logging
from datetime import date, time, datetime
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

try:
    from utils.db import get_connection
except Exception:
    from db import get_connection


def aplicar_ferias_no_ponto(
    df_ponto: pd.DataFrame, df_ferias: pd.DataFrame
) -> pd.DataFrame:
    if df_ferias.empty or df_ponto.empty:
        return df_ponto
    df_temp = df_ponto.copy()
    datas = pd.to_datetime(df_temp["data"], errors="coerce").dt.date

    mask_total = pd.Series(False, index=df_temp.index)
    for _, fer in df_ferias.iterrows():
        try:
            d_ini = pd.to_datetime(fer["data_inicio"]).date()
            d_fim = pd.to_datetime(fer["data_fim"]).date()
            mask_total |= (datas >= d_ini) & (datas <= d_fim)
        except Exception:
            continue

    for col in ["entrada", "saida", "almoco_ida", "almoco_retorno"]:
        if col in df_temp.columns:
            df_temp.loc[mask_total, col] = "FÉRIAS"
    for col in ["normal", "extra_50", "extra_100", "total_horas"]:
        if col in df_temp.columns:
            df_temp.loc[mask_total, col] = 0
    return df_temp


def obter_status_salvo_escala(nome: str, data_alvo: date) -> str:
    """Busca status na escala. Se não achar nada, assume FOLGA."""
    try:
        with get_connection() as conn:
            query = "SELECT status FROM escala WHERE nome = ? AND data = ?"
            res = conn.execute(query, (nome, str(data_alvo))).fetchone()
            return res[0] if (res and res[0]) else "FOLGA"
    except Exception:
        return "FOLGA"


def calcular_metricas_presenca(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"total": 0, "trabalhados": 0, "folgas": 0, "ferias": 0}
    total = len(df)
    folgas = df[
        df["entrada"].astype(str).str.contains("FOLGA", case=False, na=False)
    ].shape[0]
    ferias = df[
        df["entrada"].astype(str).str.contains("FÉRIAS", case=False, na=False)
    ].shape[0]
    trabalhados = total - folgas - ferias
    return {
        "total": total,
        "trabalhados": trabalhados,
        "folgas": folgas,
        "ferias": ferias,
    }


def converter_str_para_time(valor) -> Optional[time]:
    try:
        if pd.isna(valor) or str(valor).strip() in ["FOLGA", "FÉRIAS", ""]:
            return None
        return datetime.strptime(str(valor), "%H:%M").time()
    except Exception:
        return None
