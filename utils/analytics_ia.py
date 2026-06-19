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
  3. aba_analytics_ia()        — UI Streamlit para as duas análises

Uso em app.py:
    from utils.analytics_ia import aba_analytics_ia
    # roteamento: "Analytics IA" → aba_analytics_ia()
"""
from __future__ import annotations
from utils.cache import TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO

import logging
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st
from utils.download_utils import plotly_chart as _plotly_chart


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


# ─────────────────────────────────────────────────────────────────────────────
# UI STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_analytics_ia() -> None:
    """
    Aba de Analytics com IA — Previsão de faltas e padrão de atrasos.
    Pode ser incorporada no Dashboard ou como aba autônoma.
    """
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    import plotly.graph_objects as go
    import plotly.express as px

    cabecalho_pagina(
        "Analytics & IA — Faltas e Atrasos",
        subtitulo=(
            "Análise preditiva baseada no histórico de ponto. "
            "Configure `GROQ_API_KEY` (gratuito) em ⚙️ Configurações → aba 🤖 IA."
        ),
        icone="🤖",
    )

    # ── Configurações ─────────────────────────────────────────────────────────
    col_cfg1, col_cfg2 = st.columns(2)
    meses = col_cfg1.slider(
        "Meses de histórico para análise", 2, 12, 6, key="ai_meses"
    )
    limiar_atraso = col_cfg2.slider(
        "Limiar de atraso: horas trabalhadas < (h)", 4.0, 7.5, 7.0,
        step=0.5, key="ai_limiar",
        help="Dias com menos que este valor de horas normais são considerados atraso."
    )

    df_raw = _historico_registros(meses)
    if df_raw.empty:
        st.warning("⚠️ Nenhum registro de ponto encontrado para o período selecionado.")
        return

    df = _enriquecer(df_raw)
    # Reaplica limiar personalizado
    df["e_atraso"] = (df["normal"] > 0) & (df["normal"] < limiar_atraso)

    n_func = df["nome"].nunique()
    n_dias = df["data"].nunique()
    total_faltas  = int(df["e_falta"].sum())
    total_atrasos = int(df["e_atraso"].sum())

    # KPIs rápidos
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("👥 Colaboradores", n_func)
    k2.metric("📅 Dias analisados", n_dias)
    k3.metric("❌ Total faltas", total_faltas)
    k4.metric("⏰ Total atrasos", total_atrasos)

    divisor_secao()

    # ═══════════════════════════════════════════════════════════════
    # SEÇÃO 1 — PADRÃO DE ATRASOS
    # ═══════════════════════════════════════════════════════════════
    with st.expander("⏰ Análise de Padrão de Atrasos", expanded=True):
        padroes = _detectar_padroes_atraso(df)

        if padroes["por_dia"].empty:
            st.success("✅ Nenhum atraso detectado no período.")
        else:
            col_g1, col_g2 = st.columns(2)

            with col_g1:
                # Gráfico de barras — atrasos por dia da semana
                df_dia = padroes["por_dia"]
                ordem_dias = ["Segunda","Terça","Quarta","Quinta","Sexta","Sábado","Domingo"]
                df_dia["ordem"] = df_dia["dia_semana"].apply(
                    lambda d: ordem_dias.index(d) if d in ordem_dias else 99
                )
                df_dia = df_dia.sort_values("ordem")
                fig_dia = px.bar(
                    df_dia, x="dia_semana", y="atrasos",
                    title="🗓️ Atrasos por dia da semana",
                    color="atrasos",
                    color_continuous_scale=["#fef9c3","#ef4444"],
                    labels={"dia_semana": "Dia", "atrasos": "Ocorrências"},
                )
                fig_dia.update_layout(
                    height=280, showlegend=False, margin=dict(t=40,b=10,l=10,r=10),
                    template="plotly_white", coloraxis_showscale=False,
                )
                _plotly_chart(fig_dia, use_container_width=True)

            with col_g2:
                if not padroes["por_turno"].empty:
                    fig_turno = px.pie(
                        padroes["por_turno"], names="turno", values="atrasos",
                        title="🔄 Atrasos por turno",
                        color_discrete_sequence=px.colors.qualitative.Set2,
                    )
                    fig_turno.update_layout(height=280, margin=dict(t=40,b=10,l=10,r=10))
                    _plotly_chart(fig_turno, use_container_width=True)

            # Colaboradores com padrão confirmado
            if padroes["criticos"]:
                st.markdown(
                    f"### 🚨 Padrão confirmado — {len(padroes['criticos'])} colaborador(es)"
                )
                st.caption("Atrasa ≥ 3 vezes no mesmo dia da semana:")
                for nome in padroes["criticos"]:
                    det = padroes["detalhe_criticos"][
                        padroes["detalhe_criticos"]["nome"] == nome
                    ][["dia_semana","ocorrencias"]].head(3)
                    dias_str = ", ".join(
                        f"{r['dia_semana']} ({r['ocorrencias']}x)"
                        for _, r in det.iterrows()
                    )
                    st.error(f"🔴 **{nome}** — {dias_str}")
            else:
                st.success("✅ Nenhum colaborador com padrão recorrente confirmado (< 3 ocorrências no mesmo dia).")

            # Tabela por funcionário
            if not padroes["por_func"].empty:
                st.markdown("**📋 Detalhamento por funcionário**")
                st.dataframe(
                    padroes["por_func"].rename(columns={
                        "nome": "Funcionário",
                        "total_atrasos": "Total Atrasos",
                        "dias_afetados": "Dias afetados",
                        "pior_dia": "Dia mais frequente",
                    }),
                    hide_index=True,
                    use_container_width=True,
                )

    divisor_secao()

    # ═══════════════════════════════════════════════════════════════
    # SEÇÃO 2 — PREVISÃO DE FALTAS (IA)
    # ═══════════════════════════════════════════════════════════════
    with st.expander("🔮 Previsão de Faltas com IA", expanded=True):
        st.info(
            "A IA analisa o histórico de cada colaborador e prevê quais têm maior "
            "probabilidade de faltar no próximo mês, com recomendações preventivas.",
            icon="🤖",
        )

        # Gráfico de barras de taxa de falta por funcionário
        resumos = _resumo_historico_por_func(df)
        if resumos:
            df_res = pd.DataFrame(resumos).sort_values("taxa_falta_pct", ascending=False)
            top10  = df_res.head(10)

            cores = ["#ef4444" if t >= 20 else "#f97316" if t >= 10 else "#22c55e"
                     for t in top10["taxa_falta_pct"]]

            fig_prev = go.Figure(go.Bar(
                x=top10["taxa_falta_pct"],
                y=top10["nome"].apply(lambda n: n.split()[0]),
                orientation="h",
                marker_color=cores,
                text=top10["taxa_falta_pct"].apply(lambda v: f"{v:.1f}%"),
                textposition="outside",
            ))
            fig_prev.update_layout(
                title="📊 Taxa de falta histórica — Top 10 colaboradores",
                height=300, template="plotly_white",
                margin=dict(t=45,b=10,l=10,r=60),
                xaxis_title="Taxa de falta (%)",
                yaxis=dict(autorange="reversed"),
            )
            _plotly_chart(fig_prev, use_container_width=True)
            st.caption("🔴 ≥20% alto risco · 🟠 ≥10% médio risco · 🟢 <10% baixo risco")

        col_btn, col_info = st.columns([2, 3])
        with col_info:
            st.caption(
                f"Análise baseada em **{len(resumos)} colaboradores** "
                f"e **{meses} meses** de histórico."
            )
        with col_btn:
            gerar = st.button(
                "🤖 Gerar Previsão com IA",
                type="primary",
                use_container_width=True,
                key="btn_prever_faltas",
            )

        if gerar:
            with st.spinner("Analisando padrões e gerando previsão..."):
                resultado = _prever_faltas_ia(resumos, meses)
            st.session_state["_ia_previsao_faltas"] = resultado

        if "_ia_previsao_faltas" in st.session_state:
            st.markdown("---")
            st.markdown("### 📋 Análise da IA")
            st.markdown(st.session_state["_ia_previsao_faltas"])
            if st.button("🗑️ Limpar análise", key="btn_limpar_ia_faltas"):
                del st.session_state["_ia_previsao_faltas"]
                st.rerun()
