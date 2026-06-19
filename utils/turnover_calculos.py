# -*- coding: utf-8 -*-
"""
turnover_calculos.py — Funções puras de cálculo de turnover
============================================================
Sistema Kitagawa v2026.5
Extraído de relatorio_turnover.py — sem dependência de Streamlit ou PDF.
Todas as funções são testáveis isoladamente.
"""
from __future__ import annotations
import logging
from datetime import date
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

_FATOR_CUSTO_REPOSICAO = 1.5

try:
    from formatadores import MESES_PT as _MESES_PT
except Exception:
    _MESES_PT = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho",
                 "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]

try:
    from utils.db import get_connection
except Exception:
    from db import get_connection

def garantir_coluna_motivo_saida() -> None:
    """
    Adiciona ``motivo_saida TEXT DEFAULT ''`` à tabela ``funcionarios``
    se ainda não existir. Idempotente — seguro chamar múltiplas vezes.
    """
    try:
        with get_connection() as conn:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
            if "motivo_saida" not in cols:
                conn.execute(
                    "ALTER TABLE funcionarios ADD COLUMN motivo_saida TEXT DEFAULT ''"
                )
                logger.info("✓ Coluna 'motivo_saida' adicionada em funcionarios.")
    except Exception as e:
        logger.warning("garantir_coluna_motivo_saida: %s", e)


# Executa ao importar — garante que a coluna existe sem depender de app.py
try:
    garantir_coluna_motivo_saida()
except Exception:
    pass


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _coletar_todos_funcionarios() -> pd.DataFrame:
    """
    Retorna todos os funcionários (ativos + demitidos) com as colunas
    necessárias para os cálculos de turnover.
    Colunas garantidas: nome, status, equipe, funcao, salario_base,
    data_admissao, data_demissao, motivo_saida.
    """
    try:
        with get_connection() as conn:
            cols_db = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
            motivo_col = "motivo_saida" if "motivo_saida" in cols_db else "'' AS motivo_saida"
            df = pd.read_sql(
                f"""
                SELECT
                    nome,
                    COALESCE(TRIM(status), 'Ativo')           AS status,
                    COALESCE(TRIM(equipe), 'Sem equipe')      AS equipe,
                    COALESCE(TRIM(funcao), 'Não informado')   AS funcao,
                    COALESCE(salario_base, 0.0)               AS salario_base,
                    data_admissao,
                    data_demissao,
                    {motivo_col}
                FROM funcionarios
                ORDER BY nome
                """,
                conn,
            )
        return df
    except Exception as e:
        logger.error("_coletar_todos_funcionarios: %s", e)
        return pd.DataFrame()


def _coletar_demitidos(ano: Optional[int] = None) -> pd.DataFrame:
    """
    Retorna apenas funcionários demitidos com ``data_demissao`` válida.
    Se ``ano`` for fornecido, filtra pelo ano de demissão.
    """
    df = _coletar_todos_funcionarios()
    if df.empty:
        return df

    # Filtra demitidos
    mask_status = df["status"].str.upper().str.strip().isin({"DEMITIDO", "INATIVO"})
    df = df[mask_status].copy()

    # Converte datas
    df["data_demissao"] = pd.to_datetime(df["data_demissao"], errors="coerce")
    df["data_admissao"] = pd.to_datetime(df["data_admissao"], errors="coerce")

    # Descarta sem data_demissao
    df = df[df["data_demissao"].notna()].copy()

    if ano:
        df = df[df["data_demissao"].dt.year == ano].copy()

    # Campos derivados
    df["ano_demissao"] = df["data_demissao"].dt.year
    df["mes_demissao"] = df["data_demissao"].dt.month
    df["ano_mes"]      = df["data_demissao"].dt.to_period("M")

    df["motivo_saida"] = (
        df["motivo_saida"].fillna("").str.strip()
        .replace("", "Não informado")
    )

    # Tempo de permanência em meses
    def _meses_empresa(row) -> float:
        if pd.isna(row["data_admissao"]) or pd.isna(row["data_demissao"]):
            return float("nan")
        delta = row["data_demissao"] - row["data_admissao"]
        return max(0.0, delta.days / 30.44)

    df["meses_empresa"] = df.apply(_meses_empresa, axis=1)

    return df.sort_values("data_demissao", ascending=False).reset_index(drop=True)


# ─────────────────────────────────────────────────────────────────────────────
# CÁLCULOS DE TURNOVER
# ─────────────────────────────────────────────────────────────────────────────

def calcular_headcount_mensal(df_todos: pd.DataFrame, ano: int) -> pd.DataFrame:
    """
    Reconstrói o headcount ativo mês a mês ao longo de ``ano``.

    Para cada mês M:
      • Ativos no início de M = funcionários admitidos antes de M
        e ainda não demitidos (ou demitidos depois de M).
      • Admitidos em M = data_admissao no mês M.
      • Desligados em M = data_demissao no mês M, entre demitidos/inativos.

    Retorna DataFrame com colunas:
        mes, mes_label, ativos_inicio, admitidos, desligados, taxa_turnover
    """
    df = df_todos.copy()
    if df.empty:
        return pd.DataFrame([{
            "mes": m, "mes_label": _MESES_PT[m - 1],
            "ativos_inicio": 0, "admitidos": 0,
            "desligados": 0, "taxa_turnover": 0.0,
        } for m in range(1, 13)])

    df["data_admissao"] = pd.to_datetime(df["data_admissao"], errors="coerce")
    df["data_demissao"] = pd.to_datetime(df["data_demissao"], errors="coerce")
    mask_dem = df["status"].str.upper().str.strip().isin({"DEMITIDO", "INATIVO"})

    rows = []
    for mes in range(1, 13):
        inicio = pd.Timestamp(year=ano, month=mes, day=1)
        if mes == 12:
            fim = pd.Timestamp(year=ano + 1, month=1, day=1)
        else:
            fim = pd.Timestamp(year=ano, month=mes + 1, day=1)

        # Ativos no início do mês
        adm_antes = df["data_admissao"] < inicio
        dem_depois = (
            df["data_demissao"].isna() |
            (df["data_demissao"] >= inicio)
        )
        ativos_inicio = int((adm_antes & dem_depois).sum())

        # Admitidos neste mês
        admitidos = int(
            ((df["data_admissao"] >= inicio) & (df["data_admissao"] < fim)).sum()
        )

        # Desligados neste mês (somente demitidos)
        desligados = int(
            (mask_dem & (df["data_demissao"] >= inicio) & (df["data_demissao"] < fim)).sum()
        )

        # Taxa de turnover: desligados / média do período * 100
        media_headcount = ativos_inicio + admitidos / 2
        taxa = round(desligados / media_headcount * 100, 2) if media_headcount > 0 else 0.0

        rows.append({
            "mes":          mes,
            "mes_label":    _MESES_PT[mes - 1],
            "ativos_inicio": ativos_inicio,
            "admitidos":    admitidos,
            "desligados":   desligados,
            "taxa_turnover": taxa,
        })

    return pd.DataFrame(rows)


def calcular_distribuicao_motivos(df_demitidos: pd.DataFrame) -> pd.DataFrame:
    """
    Agrupa desligamentos por ``motivo_saida`` com contagem e percentual.
    """
    if df_demitidos.empty:
        return pd.DataFrame(columns=["motivo", "total", "percentual"])
    total = len(df_demitidos)
    resumo = (
        df_demitidos.groupby("motivo_saida")
        .size()
        .reset_index(name="total")
        .rename(columns={"motivo_saida": "motivo"})
        .sort_values("total", ascending=False)
    )
    resumo["percentual"] = (resumo["total"] / total * 100).round(1)
    return resumo


def calcular_por_equipe(df_demitidos: pd.DataFrame) -> pd.DataFrame:
    if df_demitidos.empty:
        return pd.DataFrame()
    return (
        df_demitidos.groupby("equipe")
        .agg(
            desligamentos=("nome", "count"),
            tempo_medio_meses=("meses_empresa", "mean"),
            custo_estimado=("salario_base", lambda s: (s * _FATOR_CUSTO_REPOSICAO).sum()),
        )
        .reset_index()
        .sort_values("desligamentos", ascending=False)
    )


def calcular_por_funcao(df_demitidos: pd.DataFrame) -> pd.DataFrame:
    if df_demitidos.empty:
        return pd.DataFrame()
    return (
        df_demitidos.groupby("funcao")
        .agg(desligamentos=("nome", "count"))
        .reset_index()
        .sort_values("desligamentos", ascending=False)
    )


def calcular_kpis(df_demitidos: pd.DataFrame, df_headcount: pd.DataFrame) -> dict:
    """
    Retorna dict com os KPIs principais do período.
    """
    total_desligados = len(df_demitidos)
    taxa_anual = df_headcount["taxa_turnover"].sum()  # somatório mensal ≈ taxa anual

    meses_media = df_demitidos["meses_empresa"].dropna() \
        if not df_demitidos.empty and "meses_empresa" in df_demitidos.columns \
        else pd.Series(dtype=float)
    tempo_medio = round(meses_media.mean(), 1) if not meses_media.empty else 0.0

    custo_total = (
        (df_demitidos["salario_base"] * _FATOR_CUSTO_REPOSICAO).sum()
        if not df_demitidos.empty else 0.0
    )

    # Mês com mais desligamentos
    pico = df_headcount.loc[df_headcount["desligados"].idxmax()] \
        if not df_headcount.empty and df_headcount["desligados"].max() > 0 \
        else None

    # Motivo mais frequente
    motivos = calcular_distribuicao_motivos(df_demitidos)
    motivo_top = motivos.iloc[0]["motivo"] if not motivos.empty else "N/A"

    return {
        "total_desligados":  total_desligados,
        "taxa_anual":        round(taxa_anual, 1),
        "tempo_medio_meses": tempo_medio,
        "custo_estimado":    round(custo_total, 2),
        "pico_mes":          pico["mes_label"] if pico is not None else "N/A",
        "pico_desligados":   int(pico["desligados"]) if pico is not None else 0,
        "motivo_top":        motivo_top,
    }


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS DE FORMATAÇÃO
# ─────────────────────────────────────────────────────────────────────────────
