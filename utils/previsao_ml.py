# -*- coding: utf-8 -*-
"""
utils/previsao_ml.py
=====================
Previsão de faltas com Machine Learning local — Sistema Kitagawa.

Usa apenas scikit-learn (sem dependência de API externa).
Modelo: RandomForest treinado com histórico de registros do próprio banco.

Features usadas:
  - dia_da_semana (0=seg, 6=dom)
  - mes
  - semana_do_mes
  - tipo_escala (5x2=0, 6x1=1, 12x36=2, ...)
  - media_faltas_ultimos_30d
  - media_faltas_mesmo_dia_semana
  - banco_horas_saldo
  - total_atestados_ultimos_90d
  - total_ocorrencias

Uso:
    from utils.previsao_ml import previsao_faltas_ml, aba_previsao_ml
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
import streamlit as st

from utils.db import get_connection
from utils.download_utils import plotly_chart as _plotly_chart

logger = logging.getLogger(__name__)

# Mapeamento de escala → número
_ESCALAS_NUM = {"5x2": 0, "adm": 0, "6x1": 1, "4x2": 2, "12x36": 3, "24x48": 4, "3x3": 5}


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _coletar_dataset(meses: int = 12) -> pd.DataFrame:
    """Monta o dataset de registros para treino/predição.

    Retorna DataFrame com colunas de features e 'faltou' (0/1).
    """
    corte = (date.today() - timedelta(days=meses * 30)).strftime("%Y-%m-%d")

    try:
        with get_connection() as conn:
            # Registros de ponto
            df_r = pd.read_sql(
                """SELECT r.nome, r.data, r.entrada, r.saida,
                          r.total_horas, f.tipo_escala, f.equipe, f.turno
                   FROM registros_ponto r
                   LEFT JOIN funcionarios f ON r.nome = f.nome
                   WHERE r.data >= ?
                   ORDER BY r.nome, r.data""",
                conn, params=(corte,),
            )

            # Atestados (afastamentos)
            try:
                df_at = pd.read_sql(
                    "SELECT nome_funcionario, data_inicio, data_fim FROM atestados WHERE data_inicio >= ?",
                    conn, params=(corte,),
                )
            except Exception:
                df_at = pd.DataFrame(columns=["nome_funcionario", "data_inicio", "data_fim"])

            # Banco de horas
            try:
                df_bh = pd.read_sql(
                    "SELECT nome_funcionario, SUM(CASE tipo WHEN 'CREDITO' THEN horas WHEN 'DEBITO' THEN -horas ELSE 0 END) AS saldo_horas "
                    "FROM banco_horas GROUP BY nome_funcionario",
                    conn,
                )
            except Exception:
                df_bh = pd.DataFrame(columns=["nome_funcionario", "saldo_horas"])

            # Ocorrências
            try:
                df_oc = pd.read_sql(
                    "SELECT nome_funcionario, COUNT(*) as total FROM ocorrencias GROUP BY nome_funcionario",
                    conn,
                )
            except Exception:
                df_oc = pd.DataFrame(columns=["nome_funcionario", "total"])

    except Exception as e:
        logger.error("_coletar_dataset: %s", e)
        return pd.DataFrame()

    if df_r.empty:
        return pd.DataFrame()

    df_r["data"] = pd.to_datetime(df_r["data"], errors="coerce")
    df_r = df_r.dropna(subset=["data"])

    # Marca falta: sem entrada E sem saída
    df_r["faltou"] = (
        df_r["entrada"].isna() | (df_r["entrada"] == "")
    ).astype(int)

    # Features de data
    df_r["dia_semana"]   = df_r["data"].dt.dayofweek
    df_r["mes"]          = df_r["data"].dt.month
    df_r["semana_mes"]   = (df_r["data"].dt.day - 1) // 7

    # Escala numérica
    df_r["escala_num"]   = df_r["tipo_escala"].str.lower().map(_ESCALAS_NUM).fillna(0).astype(float)

    # Media de faltas dos últimos 30 dias por funcionário
    def _media_faltas(group: pd.DataFrame) -> pd.Series:
        group = group.sort_values("data").reset_index(drop=True)
        result = []
        for i in range(len(group)):
            janela = group.iloc[max(0, i-30):i]
            media = janela["faltou"].mean() if not janela.empty else 0.0
            result.append(media)
        return pd.Series(result, index=group.index)

    df_r["media_faltas_30d"] = (
        df_r.sort_values(["nome", "data"])
        .groupby("nome", group_keys=False)["faltou"]
        .transform(lambda g: pd.Series(
            [g.iloc[max(0,i-30):i].mean() if i > 0 else 0.0
             for i in range(len(g))],
            index=g.index
        ))
    )

    # Media de faltas no mesmo dia da semana
    df_r["media_faltas_dia"] = (
        df_r.groupby(["nome", "dia_semana"])["faltou"]
        .transform("mean")
        .fillna(0.0)
    )

    # Atestados nos últimos 90 dias
    df_at["data_inicio"] = pd.to_datetime(df_at["data_inicio"], errors="coerce")
    corte90 = date.today() - timedelta(days=90)
    df_at_90 = df_at[df_at["data_inicio"] >= pd.Timestamp(corte90)]
    at_count = df_at_90.groupby("nome_funcionario").size().reset_index(name="atestados_90d")
    df_r = df_r.merge(at_count, left_on="nome", right_on="nome_funcionario", how="left")
    df_r["atestados_90d"] = df_r["atestados_90d"].fillna(0).astype(float)

    # Saldo banco de horas
    df_r = df_r.merge(df_bh, left_on="nome", right_on="nome_funcionario", how="left")
    df_r["saldo_horas"] = pd.to_numeric(df_r["saldo_horas"], errors="coerce").fillna(0.0)

    # Ocorrências
    df_r = df_r.merge(df_oc, left_on="nome", right_on="nome_funcionario", how="left")
    df_r["total_ocorrencias"] = pd.to_numeric(df_r["total"], errors="coerce").fillna(0.0)

    return df_r


_FEATURES = [
    "dia_semana", "mes", "semana_mes",
    "escala_num", "media_faltas_30d", "media_faltas_dia",
    "saldo_horas", "atestados_90d", "total_ocorrencias",
]


# ─────────────────────────────────────────────────────────────────────────────
# TREINO E PREDIÇÃO
# ─────────────────────────────────────────────────────────────────────────────

def _treinar_modelo(df: pd.DataFrame):
    """Treina RandomForestClassifier com os dados históricos.

    Returns:
        (modelo, importancias_dict) ou (None, None) se dados insuficientes.
    """
    try:
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.model_selection import train_test_split
        from sklearn.metrics import classification_report
    except ImportError:
        return None, None

    df_clean = df[_FEATURES + ["faltou"]].dropna()
    if len(df_clean) < 50:
        return None, None

    X = df_clean[_FEATURES]
    y = df_clean["faltou"]

    if y.nunique() < 2:
        return None, None

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    model = RandomForestClassifier(
        n_estimators=100,
        max_depth=8,
        min_samples_leaf=5,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)

    # Log de acurácia
    acc = model.score(X_test, y_test)
    logger.info("previsao_ml: acurácia %s%%", round(acc * 100, 1))

    importancias = dict(zip(_FEATURES, model.feature_importances_))
    return model, importancias


def _prever_proximos_dias(model, df_recente: pd.DataFrame, dias: int):
    """Probabilidade de falta de cada funcionário nos próximos `dias` dias.

    Monta todas as linhas (funcionário × dia) e chama predict_proba UMA vez —
    antes era uma chamada por célula (~260 com 37 funcionários), cada uma
    pagando o overhead do RandomForest com n_jobs=-1 (~5s no total).

    Returns:
        (datas, probs) — probs[i][j] = prob. do funcionário i no dia j,
        ou probs=None se a predição falhar.
    """
    datas = [date.today() + timedelta(days=delta) for delta in range(1, dias + 1)]
    linhas = []
    for _, row in df_recente.iterrows():
        for d in datas:
            linhas.append({
                "dia_semana":        d.weekday(),
                "mes":               d.month,
                "semana_mes":        (d.day - 1) // 7,
                "escala_num":        row.get("escala_num", 0),
                "media_faltas_30d":  row.get("media_faltas_30d", 0),
                "media_faltas_dia":  row.get("media_faltas_dia", 0),
                "saldo_horas":       row.get("saldo_horas", 0),
                "atestados_90d":     row.get("atestados_90d", 0),
                "total_ocorrencias": row.get("total_ocorrencias", 0),
            })
    if not linhas:
        return datas, []
    try:
        p = model.predict_proba(pd.DataFrame(linhas)[_FEATURES])[:, 1]
    except Exception:
        return datas, None
    return datas, [p[i * dias:(i + 1) * dias] for i in range(len(df_recente))]


def previsao_faltas_ml(
    proximo_dias: int = 7,
) -> dict[str, list[dict]]:
    """Prevê probabilidade de falta de cada funcionário nos próximos dias.

    Returns:
        {nome_funcionario: [{"data": ..., "prob": float, "risco": str}]}
    """
    df = _coletar_dataset(meses=6)
    if df.empty:
        return {}

    model, _ = _treinar_modelo(df)
    if model is None:
        return {}

    resultado: dict[str, list[dict]] = {}

    # Dados mais recentes de cada funcionário
    df_recente = df.sort_values("data").groupby("nome").last().reset_index()

    datas, probs = _prever_proximos_dias(model, df_recente, proximo_dias)
    for i, nome in enumerate(df_recente["nome"]):
        previsoes = []
        for j, d in enumerate(datas):
            prob = float(probs[i][j]) if probs is not None else 0.0

            risco = "alto" if prob > 0.5 else "médio" if prob > 0.25 else "baixo"
            previsoes.append({
                "data":  d.strftime("%Y-%m-%d"),
                "prob":  round(prob * 100, 1),
                "risco": risco,
            })
        resultado[nome] = previsoes

    return resultado


# ─────────────────────────────────────────────────────────────────────────────
# INTEGRAÇÃO COM ALERTAS — dispara automaticamente no dashboard
# ─────────────────────────────────────────────────────────────────────────────

def alertas_ml(limiar: float = 0.70) -> list:
    """
    Treina o modelo e retorna lista de AlertaRH para funcionários com
    probabilidade de falta superior ao limiar nos próximos 7 dias.

    Chamado por GeradorAlertasRH.gerar_todos_alertas() — o modelo roda
    em background sem exibir nada na tela.

    Args:
        limiar: Probabilidade mínima (0–1) para gerar alerta. Padrão 0.70 (70%).

    Returns:
        Lista de AlertaRH prontos para injetar no dashboard.
        Vazia se sklearn não estiver instalado, dados insuficientes ou
        nenhum funcionário ultrapassar o limiar.
    """
    try:
        from utils.dashboard_alertas import AlertaRH
    except Exception:
        return []

    try:
        df = _coletar_dataset(meses=6)
        if df.empty or len(df) < 50:
            return []

        model, _ = _treinar_modelo(df)
        if model is None:
            return []
    except Exception as e:
        logger.warning("alertas_ml: falha ao treinar — %s", e)
        return []

    alertas: list = []
    df_recente = df.sort_values("data").groupby("nome").last().reset_index()

    datas, probs = _prever_proximos_dias(model, df_recente, 7)  # próximos 7 dias
    if probs is None:
        return []
    for i, nome in enumerate(df_recente["nome"]):
        prob_max = 0.0
        dia_pico: str = ""

        for j, d in enumerate(datas):
            prob = float(probs[i][j])
            if prob > prob_max:
                prob_max = prob
                dia_pico = d.strftime("%d/%m/%Y")

        if prob_max >= limiar:
            pct = round(prob_max * 100, 1)
            severidade = "CRÍTICA" if prob_max >= 0.85 else "ALTA"
            alertas.append(AlertaRH(
                tipo="PREVISAO_FALTA_ML",
                severidade=severidade,
                funcionario=nome,
                mensagem=(
                    f"ML prevê {pct}% de probabilidade de falta "
                    f"(pico: {dia_pico})"
                ),
                acao_sugerida=(
                    "Contactar o colaborador preventivamente ou verificar "
                    "banco de horas, atestados e ocorrências recentes."
                ),
            ))

    logger.info("alertas_ml: %d alerta(s) gerado(s) (limiar=%.0f%%)",
                len(alertas), limiar * 100)
    return alertas


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_previsao_ml() -> None:
    """Renderiza a aba de previsão de faltas com ML."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Previsão de Faltas — Machine Learning",
        subtitulo=(
            "Modelo RandomForest treinado com o histórico do próprio banco. "
            "Prevê a probabilidade de falta de cada funcionário nos próximos dias — "
            "sem depender de API externa."
        ),
        icone="🤖",
    )

    col1, col2 = st.columns([2, 1])
    with col1:
        meses_treino = st.slider("Meses de histórico para treinar", 3, 24, 6, key="ml_meses")
    with col2:
        dias_prev = st.slider("Dias a prever", 3, 14, 7, key="ml_dias")

    if st.button("🧠 Treinar e Prever", type="primary", key="ml_rodar"):
        with st.spinner("Coletando dados e treinando modelo..."):
            try:
                from sklearn.ensemble import RandomForestClassifier
            except ImportError:
                st.error("❌ `scikit-learn` não instalado. Execute: `pip install scikit-learn`")
                return

            df = _coletar_dataset(meses=meses_treino)
            if df.empty or len(df) < 50:
                st.warning("⚠️ Dados insuficientes para treinar o modelo. Cadastre mais registros de ponto.")
                return

            model, importancias = _treinar_modelo(df)
            if model is None:
                st.warning("⚠️ Não foi possível treinar o modelo. Verifique se há faltas registradas no histórico.")
                return

            resultado = previsao_faltas_ml(dias_prev)

        # Acurácia e importâncias
        try:
            from sklearn.model_selection import train_test_split
            df_clean = df[_FEATURES + ["faltou"]].dropna()
            X = df_clean[_FEATURES]
            y = df_clean["faltou"]
            _, X_test, _, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
            acc = round(model.score(X_test, y_test) * 100, 1)
            total_amostras = len(df_clean)
            taxa_falta = round(y.mean() * 100, 1)
        except Exception:
            acc = 0.0
            total_amostras = len(df)
            taxa_falta = 0.0

        mc1, mc2, mc3 = st.columns(3)
        mc1.metric("📊 Acurácia do Modelo", f"{acc}%")
        mc2.metric("📋 Amostras de Treino", f"{total_amostras:,}")
        mc3.metric("📉 Taxa Histórica de Falta", f"{taxa_falta}%")

        # Top importâncias das features
        if importancias:
            st.markdown("**🔍 Fatores mais influentes na previsão:**")
            _labels_pt = {
                "dia_semana": "Dia da semana",
                "mes": "Mês do ano",
                "semana_mes": "Semana do mês",
                "escala_num": "Tipo de escala",
                "media_faltas_30d": "Histórico recente (30d)",
                "media_faltas_dia": "Padrão no dia da semana",
                "saldo_horas": "Saldo banco de horas",
                "atestados_90d": "Atestados recentes",
                "total_ocorrencias": "Ocorrências acumuladas",
            }
            df_imp = pd.DataFrame([
                {"Feature": _labels_pt.get(k, k), "Importância": round(v * 100, 1)}
                for k, v in sorted(importancias.items(), key=lambda x: -x[1])
            ])
            st.dataframe(df_imp, width="stretch", hide_index=True)

        if not resultado:
            st.info("Sem previsões disponíveis.")
            return

        # Tabela de risco por funcionário
        st.markdown("---")
        st.markdown(f"### 📅 Previsão para os próximos {dias_prev} dias")

        rows_tabela = []
        for nome, previsoes in resultado.items():
            prob_max = max(p["prob"] for p in previsoes)
            dias_risco = sum(1 for p in previsoes if p["risco"] in ("alto", "médio"))
            risco_emoji = "🔴" if prob_max > 50 else "🟠" if prob_max > 25 else "🟢"
            rows_tabela.append({
                "Funcionário": nome,
                "Risco Máximo": f"{risco_emoji} {prob_max:.0f}%",
                "Dias em Alerta": dias_risco,
                "_prob": prob_max,
            })

        df_tab = (
            pd.DataFrame(rows_tabela)
            .sort_values("_prob", ascending=False)
            .drop(columns=["_prob"])
        )
        st.dataframe(df_tab, width="stretch", hide_index=True)

        # Detalhe por funcionário (expander)
        st.markdown("### 🔎 Detalhamento por funcionário")
        alto_risco = {n: p for n, p in resultado.items()
                      if any(x["prob"] > 25 for x in p)}

        for nome, previsoes in sorted(alto_risco.items(),
                                      key=lambda x: -max(p["prob"] for p in x[1]))[:10]:
            max_prob = max(p["prob"] for p in previsoes)
            with st.expander(
                f"{'🔴' if max_prob > 50 else '🟠'} {nome} — risco máximo {max_prob:.0f}%",
                expanded=max_prob > 50,
            ):
                df_p = pd.DataFrame(previsoes)
                df_p["data"] = pd.to_datetime(df_p["data"]).dt.strftime("%d/%m/%Y (%a)")
                df_p["risco_emoji"] = df_p["risco"].map(
                    {"alto": "🔴", "médio": "🟠", "baixo": "🟢"}
                )
                df_p["Probabilidade"] = df_p["prob"].apply(lambda x: f"{x:.1f}%")
                df_p = df_p.rename(columns={"data": "Data", "risco_emoji": "Nível"})
                st.dataframe(
                    df_p[["Data", "Probabilidade", "Nível"]],
                    width="stretch",
                    hide_index=True,
                )
