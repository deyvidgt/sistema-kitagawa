# -*- coding: utf-8 -*-
"""
utils/previsao_folha.py
========================
Previsão de custo da folha para os próximos meses via ML (Linear/Ridge).
Usa histórico da tabela folha_mensal + estimativas de salário quando escasso.

Features:
  - mes (1-12), ano
  - headcount_ativo
  - media_salario
  - total_horas_extras (mês anterior)
  - taxa_admissao, taxa_demissao

Target: total_bruto
"""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.download_utils import plotly_chart as _plotly_chart
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    from db import get_connection
    def _plotly_chart(fig, **kw): st.plotly_chart(fig, **kw)
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ {e}")


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


try:
    from utils.formatadores import formatar_moeda
except ImportError:
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS HISTÓRICOS
# ─────────────────────────────────────────────────────────────────────────────

def _bruto_da_linha(salario_base, proventos_json) -> float:
    """Total bruto de uma linha da folha_mensal."""
    try:
        total = json.loads(proventos_json or "{}").get("total_proventos")
    except (ValueError, TypeError, AttributeError):
        total = None
    return float(total if total is not None else (salario_base or 0.0))


def _coletar_historico() -> pd.DataFrame:
    """Coleta histórico de folha + headcount por mês."""
    registros = []
    try:
        with get_connection() as conn:
            # Fonte primária: folha lançada (uma linha por funcionário/mês).
            # Bruto = total_proventos do JSON; sem ele, o salário base (como no PDF da folha).
            try:
                rows_fm = conn.execute(
                    "SELECT ano, mes, salario_base, proventos_json FROM folha_mensal"
                ).fetchall()
                if rows_fm:
                    df_fm = pd.DataFrame(
                        [(int(r[0]), int(r[1]), _bruto_da_linha(r[2], r[3])) for r in rows_fm],
                        columns=["ano", "mes", "total_bruto"],
                    )
                    return (
                        df_fm.groupby(["ano", "mes"], as_index=False)
                        .agg(total_bruto=("total_bruto", "sum"), headcount=("total_bruto", "size"))
                        .sort_values(["ano", "mes"]).reset_index(drop=True)
                    )
            except Exception as e:
                logger.warning("_coletar_historico: folha_mensal ilegível, usando estimativa — %s", e)

            # Fallback: estima pela soma de salários mensalmente a partir de admissões
            rows = conn.execute(
                """SELECT strftime('%Y', data_admissao) AS ano,
                          strftime('%m', data_admissao) AS mes,
                          COUNT(*) AS headcount,
                          AVG(COALESCE(salario_base, 0)) AS media_sal
                   FROM funcionarios
                   WHERE data_admissao IS NOT NULL AND data_admissao != ''
                   GROUP BY ano, mes ORDER BY ano, mes"""
            ).fetchall()

            headcount_acum = 0
            for r in rows:
                headcount_acum += r[2]
                bruto_est = headcount_acum * (r[3] or 0) * 1.30
                registros.append({
                    "ano":         int(r[0]) if r[0] else date.today().year,
                    "mes":         int(r[1]) if r[1] else date.today().month,
                    "total_bruto": round(bruto_est, 2),
                    "headcount":   headcount_acum,
                })
    except Exception as e:
        logger.error("_coletar_historico: %s", e)

    if not registros:
        # Dataset mínimo com valores zero — modelo não treinará bem, mas não quebra
        hoje = date.today()
        for i in range(6):
            m = (hoje.month - i - 1) % 12 + 1
            a = hoje.year - ((hoje.month - i - 1) // 12)
            registros.append({"ano": a, "mes": m, "total_bruto": 0.0, "headcount": 0})
        registros.reverse()

    return pd.DataFrame(registros)


def _adicionar_features(df: pd.DataFrame) -> pd.DataFrame:
    """Adiciona features ao dataset histórico."""
    df = df.copy().sort_values(["ano", "mes"]).reset_index(drop=True)
    df["mes_seno"]   = np.sin(2 * np.pi * df["mes"] / 12)
    df["mes_cos"]    = np.cos(2 * np.pi * df["mes"] / 12)
    df["idx"]        = range(len(df))
    # Variação mês a mês
    df["var_head"]   = df["headcount"].diff().fillna(0)
    df["folha_lag1"] = df["total_bruto"].shift(1).fillna(df["total_bruto"].mean())
    df["folha_lag2"] = df["total_bruto"].shift(2).fillna(df["total_bruto"].mean())
    return df


# ─────────────────────────────────────────────────────────────────────────────
# TREINAMENTO E PREDIÇÃO
# ─────────────────────────────────────────────────────────────────────────────

_FEATURES = ["idx", "mes_seno", "mes_cos", "headcount", "var_head", "folha_lag1", "folha_lag2"]


def treinar_modelo(df: pd.DataFrame):
    """Treina Ridge Regression. Retorna (modelo, scaler, df_features)."""
    try:
        from sklearn.linear_model import Ridge
        from sklearn.preprocessing import StandardScaler
    except ImportError:
        raise ImportError("scikit-learn não instalado. Execute: pip install scikit-learn")

    df_feat = _adicionar_features(df)
    X = df_feat[_FEATURES].values
    y = df_feat["total_bruto"].values

    scaler = StandardScaler()
    X_s = scaler.fit_transform(X)
    model = Ridge(alpha=1.0)
    model.fit(X_s, y)
    return model, scaler, df_feat


def prever_proximos_meses(n_meses: int = 3) -> pd.DataFrame:
    """Prevê os próximos n_meses de custo da folha."""
    df_hist = _coletar_historico()
    if df_hist.empty or df_hist["total_bruto"].sum() == 0:
        # Sem histórico: retorna estimativa estática
        hoje = date.today()
        try:
            with get_connection() as conn:
                sal_total = conn.execute(
                    "SELECT SUM(COALESCE(salario_base,0)) FROM funcionarios WHERE status='Ativo'"
                ).fetchone()[0] or 0
        except Exception:
            sal_total = 0
        previsao = []
        for i in range(1, n_meses + 1):
            d = date(hoje.year, hoje.month, 1) + timedelta(days=31 * i)
            d = d.replace(day=1)
            previsao.append({
                "competencia": d.strftime("%Y-%m"),
                "previsao":    round(sal_total * 1.30, 2),
                "ic_baixo":    round(sal_total * 1.20, 2),
                "ic_alto":     round(sal_total * 1.40, 2),
                "fonte":       "estimativa_estatica",
            })
        return pd.DataFrame(previsao)

    model, scaler, df_feat = treinar_modelo(df_hist)

    hoje = date.today()
    previsao = []
    last_idx    = df_feat["idx"].iloc[-1]
    last_head   = df_feat["headcount"].iloc[-1]
    last_folha1 = df_feat["total_bruto"].iloc[-1]
    last_folha2 = df_feat["total_bruto"].iloc[-2] if len(df_feat) > 1 else last_folha1

    for i in range(1, n_meses + 1):
        d = date(hoje.year, hoje.month, 1) + timedelta(days=31 * i)
        d = d.replace(day=1)
        idx  = last_idx + i
        mes  = d.month
        X_p  = np.array([[
            idx,
            np.sin(2 * np.pi * mes / 12),
            np.cos(2 * np.pi * mes / 12),
            last_head,
            0,
            last_folha1,
            last_folha2,
        ]])
        pred = float(model.predict(scaler.transform(X_p))[0])
        pred = max(pred, 0)
        previsao.append({
            "competencia": d.strftime("%Y-%m"),
            "previsao":    round(pred, 2),
            "ic_baixo":    round(pred * 0.93, 2),
            "ic_alto":     round(pred * 1.07, 2),
            "fonte":       "ml_ridge",
        })
        last_folha2 = last_folha1
        last_folha1 = pred

    return pd.DataFrame(previsao)


def calcular_variacao_cenarios(base: float) -> dict:
    return {
        "otimista":   round(base * 0.97, 2),
        "base":       round(base, 2),
        "pessimista": round(base * 1.05, 2),
    }


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_previsao_folha() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Previsão de Folha",
        subtitulo="Estimativa de custo da folha para os próximos meses via ML (Ridge Regression).",
        icone="🔮",
    )

    n_meses = st.slider("Horizonte de previsão (meses)", 1, 6, 3, key="pf_n")

    with st.spinner("Treinando modelo e calculando previsões..."):
        try:
            df_prev = prever_proximos_meses(int(n_meses))
        except ImportError as e:
            st.error(f"❌ {e}")
            return
        except Exception as e:
            _exibir_erro(e, ctx="calcular previsão de folha")
            return

    if df_prev.empty:
        st.info("Sem dados suficientes para previsão.")
        return

    # Histórico
    df_hist = _coletar_historico()

    # KPIs
    k1, k2, k3 = st.columns(3)
    ultima = df_prev["previsao"].iloc[-1]
    primeira = df_prev["previsao"].iloc[0]
    tendencia = ((ultima - primeira) / max(primeira, 1)) * 100
    k1.metric("📅 Próximo mês", f"R$ {num_br(df_prev['previsao'].iloc[0], ',.2f')}")
    k2.metric("📈 Tendência",   f"{num_br(tendencia, '+.1f')}%")
    k3.metric("💰 Total previsto", f"R$ {num_br(df_prev['previsao'].sum(), ',.2f')}")

    # Gráfico
    try:
        import plotly.graph_objects as go
        fig = go.Figure()

        if not df_hist.empty and df_hist["total_bruto"].sum() > 0:
            df_hist_s = _adicionar_features(df_hist)
            fig.add_trace(go.Scatter(
                x=[f"{int(r['ano']):04d}-{int(r['mes']):02d}" for _, r in df_hist_s.iterrows()],
                y=df_hist_s["total_bruto"],
                mode="lines+markers",
                name="Histórico Real",
                line=dict(color="#1976d2", width=2),
            ))

        fig.add_trace(go.Scatter(
            x=df_prev["competencia"].tolist() + df_prev["competencia"].tolist()[::-1],
            y=df_prev["ic_alto"].tolist() + df_prev["ic_baixo"].tolist()[::-1],
            fill="toself",
            fillcolor="rgba(255,152,0,0.15)",
            line=dict(color="rgba(0,0,0,0)"),
            name="Intervalo de confiança (±7%)",
            showlegend=True,
        ))
        fig.add_trace(go.Scatter(
            x=df_prev["competencia"],
            y=df_prev["previsao"],
            mode="lines+markers",
            name="Previsão",
            line=dict(color="#ff9800", width=2, dash="dash"),
            marker=dict(size=8),
        ))
        fig.update_layout(
            title="Previsão de Custo da Folha",
            xaxis_title="Competência",
            yaxis_title="R$",
            height=400,
            yaxis_tickformat=",.0f",
        )
        _plotly_chart(fig, file_name="previsao_folha.png", width="stretch")
    except Exception as e:
        st.warning(f"Gráfico indisponível: {e}")

    # Tabela detalhada
    st.markdown("**Previsões Detalhadas:**")
    df_exib = df_prev.copy()
    df_exib.columns = ["Competência", "Previsão (R$)", "Cenário Otimista (R$)", "Cenário Pessimista (R$)", "Fonte"]
    for col in ["Previsão (R$)", "Cenário Otimista (R$)", "Cenário Pessimista (R$)"]:
        df_exib[col] = df_exib[col].map(lambda v: f"{formatar_moeda(v)}")
    st.dataframe(df_exib, width="stretch", hide_index=True)

    fonte = df_prev["fonte"].iloc[0]
    if fonte == "estimativa_estatica":
        st.caption("⚠️ Sem histórico de folha fechada. Previsão baseada nos salários cadastrados + 30% de encargos estimados.")
    else:
        st.caption(f"🤖 Modelo: Ridge Regression treinado com {len(df_hist)} meses de histórico. Intervalo de confiança: ±7%.")
