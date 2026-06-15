# -*- coding: utf-8 -*-
"""
analytics_modelos.py — Coleta de dados e chamadas à API de IA
=============================================================
Sistema Kitagawa v2026.5
Extraído de analytics_ia_avancado.py — camada de dados e IA sem UI.
Funções puras testáveis independente de Streamlit.
"""
from __future__ import annotations
import logging
import os
from datetime import date, datetime, timedelta
from typing import Optional, List, Dict

from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st
from datetime import date, datetime

try:
    from utils.download_utils import plotly_chart as _plotly_chart
except ImportError:
    from download_utils import plotly_chart as _plotly_chart

try:
    from utils.db import get_connection
    from utils.cache import TTL_LONGO, TTL_MEDIO, TTL_CURTO
except Exception:
    try:
        from db import get_connection
        from cache import TTL_LONGO, TTL_MEDIO, TTL_CURTO
    except Exception:
        get_connection = None
        TTL_LONGO = 3600
        TTL_MEDIO = 600
        TTL_CURTO = 60

logger = logging.getLogger(__name__)

# ── Constantes compartilhadas ─────────────────────────────────────────────────
try:
    from formatadores import MESES_PT as _MESES_PT
except Exception:
    try:
        from utils.formatadores import MESES_PT as _MESES_PT
    except Exception:
        _MESES_PT = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho",
                     "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]


def _chamar_claude(prompt: str, max_tokens: int = 2000) -> str:
    """Envia prompt para Claude e retorna o texto da resposta."""
    try:
        import requests as _req
    except ImportError:
        return "❌ Módulo 'requests' não instalado."

    api_key = ""
    try:
        api_key = st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        pass
    if not api_key:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        return (
            "⚠️ Chave `ANTHROPIC_API_KEY` não configurada em "
            "`.streamlit/secrets.toml` ou variável de ambiente."
        )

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
                "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=60,
        )
        if resp.status_code == 200:
            return resp.json()["content"][0]["text"]
        return f"❌ Erro API ({resp.status_code}): {resp.text[:300]}"
    except Exception as e:
        return f"❌ Falha na chamada: {e}"


# ═════════════════════════════════════════════════════════════════════════════
# 1.  PREVISÃO DE TURNOVER
# ═════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=TTL_LONGO, show_spinner=False)
def _coletar_dados_turnover(meses: int = 6) -> pd.DataFrame:
    """
    Coleta métricas de comportamento por funcionário para alimentar o modelo
    de risco de turnover.

    Indicadores coletados:
      • atrasos_crescentes  — comparação primeira vs segunda metade do período
      • taxa_falta          — % de dias com falta
      • total_atestados     — quantidade de atestados médicos
      • saldo_banco_horas   — positivo = crédito / negativo = débito
      • meses_sem_ferias    — tempo desde as últimas férias registradas
      • total_ocorrencias   — advertências e suspensões no período
      • h_extras_pct        — % de horas extras sobre total trabalhado (sobrecarga)
    """
    corte = (date.today() - timedelta(days=meses * 31)).strftime("%Y-%m-%d")

    try:
        with get_connection() as conn:
            # Registros de ponto
            df_reg = pd.read_sql(
                """
                SELECT r.nome, r.data,
                       COALESCE(r.normal, 0)    AS normal,
                       COALESCE(r.extra_50, 0)  AS extra_50,
                       COALESCE(r.extra_100, 0) AS extra_100,
                       COALESCE(r.total_horas, 0) AS total_horas,
                       COALESCE(r.observacao, '') AS observacao,
                       COALESCE(r.entrada, '')    AS entrada
                FROM registros r
                WHERE r.data >= ?
                ORDER BY r.nome, r.data
                """,
                conn, params=[corte],
            )

            # Atestados
            try:
                df_at = pd.read_sql(
                    "SELECT nome_funcionario AS nome, COUNT(*) AS n_atestados "
                    "FROM atestados WHERE data_inicio >= ? GROUP BY nome_funcionario",
                    conn, params=[corte],
                )
            except Exception:
                df_at = pd.DataFrame(columns=["nome", "n_atestados"])

            # Banco de horas
            try:
                df_bh = pd.read_sql(
                    """
                    SELECT nome_funcionario AS nome,
                        ROUND(
                            SUM(CASE WHEN tipo='CREDITO' THEN horas ELSE 0 END) -
                            SUM(CASE WHEN tipo='DEBITO'  THEN horas ELSE 0 END)
                        , 2) AS saldo_bh
                    FROM banco_horas
                    GROUP BY nome_funcionario
                    """,
                    conn,
                )
            except Exception:
                df_bh = pd.DataFrame(columns=["nome", "saldo_bh"])

            # Ocorrências (advertências)
            try:
                df_oc = pd.read_sql(
                    "SELECT nome_funcionario AS nome, COUNT(*) AS n_ocorrencias "
                    "FROM ocorrencias WHERE data_ocorrencia >= ? GROUP BY nome_funcionario",
                    conn, params=[corte],
                )
            except Exception:
                df_oc = pd.DataFrame(columns=["nome", "n_ocorrencias"])

            # Última férias
            try:
                df_fer = pd.read_sql(
                    "SELECT nome_funcionario AS nome, MAX(data_fim) AS ultima_ferias "
                    "FROM ferias GROUP BY nome_funcionario",
                    conn,
                )
            except Exception:
                df_fer = pd.DataFrame(columns=["nome", "ultima_ferias"])

            # Dados cadastrais
            df_func = pd.read_sql(
                "SELECT nome, equipe, turno, funcao, data_admissao, COALESCE(salario_base, 0) AS salario_base "
                "FROM funcionarios WHERE UPPER(TRIM(status))='ATIVO'",
                conn,
            )

    except Exception as e:
        logger.error("_coletar_dados_turnover: %s", e)
        return pd.DataFrame()

    if df_reg.empty or df_func.empty:
        return pd.DataFrame()

    hoje = date.today()
    metricas = []

    for nome, g in df_reg.groupby("nome"):
        if nome not in df_func["nome"].values:
            continue

        total_dias   = len(g)
        faltas = int(
            (
                ((g["entrada"] == "") | g["observacao"].str.upper().str.contains("FALTA", na=False)) &
                ~g["observacao"].str.upper().str.contains("FOLGA|FÉRIAS|DISPENSA", na=False)
            ).sum()
        )
        taxa_falta   = round(faltas / total_dias * 100, 1) if total_dias else 0

        # Atraso crescente: compara 1ª e 2ª metade
        meio = total_dias // 2
        atr_1a = int(((g.iloc[:meio]["normal"] > 0) & (g.iloc[:meio]["normal"] < 7)).sum())
        atr_2a = int(((g.iloc[meio:]["normal"] > 0) & (g.iloc[meio:]["normal"] < 7)).sum())
        tendencia_atraso = round((atr_2a - atr_1a) / max(meio, 1) * 100, 1)

        # % de horas extras
        total_h  = g["total_horas"].sum()
        extras_h = g["extra_50"].sum() + g["extra_100"].sum()
        pct_extras = round(extras_h / total_h * 100, 1) if total_h > 0 else 0

        # Meses sem férias
        ult_fer = df_fer[df_fer["nome"] == nome]["ultima_ferias"].values
        if len(ult_fer) and ult_fer[0]:
            try:
                d_fer = pd.to_datetime(str(ult_fer[0])).date()
                meses_sem_ferias = max(0, round((hoje - d_fer).days / 30))
            except Exception:
                meses_sem_ferias = 12
        else:
            # Usa data de admissão como referência
            adm = df_func[df_func["nome"] == nome]["data_admissao"].values
            if len(adm) and adm[0]:
                try:
                    d_adm = pd.to_datetime(str(adm[0])).date()
                    meses_sem_ferias = max(0, round((hoje - d_adm).days / 30))
                except Exception:
                    meses_sem_ferias = 0
            else:
                meses_sem_ferias = 0

        # Dados complementares
        n_at  = int(df_at[df_at["nome"] == nome]["n_atestados"].values[0]) \
                if nome in df_at["nome"].values else 0
        saldo = float(df_bh[df_bh["nome"] == nome]["saldo_bh"].values[0]) \
                if nome in df_bh["nome"].values else 0.0
        n_oc  = int(df_oc[df_oc["nome"] == nome]["n_ocorrencias"].values[0]) \
                if nome in df_oc["nome"].values else 0

        _df_func_row = df_func[df_func["nome"] == nome]
        if _df_func_row.empty:
            continue  # funcionário sem dados cadastrais — pula
        info  = _df_func_row.iloc[0]

        # --- Score heurístico local (complementa a IA) ---
        score = 0
        score += min(taxa_falta * 2, 30)            # até 30 pts — faltas
        score += min(max(tendencia_atraso, 0) * 0.5, 20)  # até 20 pts — atrasos crescentes
        score += min(n_at * 5, 20)                  # até 20 pts — atestados
        score += min(max(-saldo, 0) * 0.5, 15)      # até 15 pts — banco negativo
        score += min(max(meses_sem_ferias - 12, 0) * 2, 10)  # até 10 pts — férias vencidas
        score += min(n_oc * 3, 15)                  # até 15 pts — ocorrências
        score = min(round(score), 100)

        nivel = "🟢 Baixo" if score < 30 else ("🟡 Médio" if score < 60 else "🔴 Alto")

        metricas.append({
            "nome":             nome,
            "equipe":           str(info.get("equipe", "") or ""),
            "turno":            str(info.get("turno", "") or ""),
            "funcao":           str(info.get("funcao", "") or ""),
            "taxa_falta_pct":   taxa_falta,
            "tendencia_atraso": tendencia_atraso,
            "n_atestados":      n_at,
            "saldo_banco_horas":saldo,
            "meses_sem_ferias": meses_sem_ferias,
            "n_ocorrencias":    n_oc,
            "pct_extras":       pct_extras,
            "score":            score,
            "nivel":            nivel,
        })

    return pd.DataFrame(metricas).sort_values("score", ascending=False)


def _ia_turnover(df: pd.DataFrame, meses: int) -> str:
    """Chama Claude com dados de risco de turnover."""
    alto_risco  = df[df["score"] >= 60].head(8)
    medio_risco = df[(df["score"] >= 30) & (df["score"] < 60)].head(5)

    def _fmt(row) -> str:
        return (
            f"• **{row['nome']}** (Score {row['score']}/100 | {row['nivel']}) | "
            f"Equipe: {row['equipe']} | Turno: {row['turno']} | "
            f"Faltas: {row['taxa_falta_pct']}% | "
            f"Atestados: {row['n_atestados']} | "
            f"Banco de horas: {row['saldo_banco_horas']:+.1f}h | "
            f"Meses sem férias: {row['meses_sem_ferias']} | "
            f"Ocorrências: {row['n_ocorrencias']} | "
            f"Tendência de atraso: {row['tendencia_atraso']:+.1f}%"
        )

    bloco_alto  = "\n".join(_fmt(r) for _, r in alto_risco.iterrows())  if not alto_risco.empty  else "Nenhum"
    bloco_medio = "\n".join(_fmt(r) for _, r in medio_risco.iterrows()) if not medio_risco.empty else "Nenhum"

    prompt = f"""Você é um especialista em gestão de pessoas e previsão de turnover voluntário.

Analise os dados dos últimos {meses} meses e forneça um relatório executivo de risco de pedido de demissão:

**COLABORADORES DE ALTO RISCO (Score ≥ 60/100):**
{bloco_alto}

**COLABORADORES DE MÉDIO RISCO (Score 30-59/100):**
{bloco_medio}

**Métricas usadas no score:**
- Taxa de falta (peso alto)
- Tendência crescente de atrasos (peso médio)
- Número de atestados médicos (peso médio)
- Saldo negativo no banco de horas (peso médio)
- Meses sem usufruir férias (peso baixo — mas >12 meses é alerta legal)
- Ocorrências disciplinares (peso médio — conflito ou desengajamento)

Forneça:
1. **Diagnóstico geral** — o que os padrões revelam sobre o clima organizacional
2. **Top 3 casos mais urgentes** — com análise detalhada do perfil de cada um e hipótese de causa raiz
3. **Plano de ação 30/60/90 dias** — ações concretas por nível de risco
4. **Alertas para a diretoria** — riscos ocultos ou tendências sistêmicas

Seja direto, use linguagem executiva. Destaque nomes em negrito. Responda em português."""

    return _chamar_claude(prompt, max_tokens=2200)


def aba_previsao_turnover() -> None:
    """Aba de previsão de risco e histórico de turnover voluntário."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    import plotly.graph_objects as go

    cabecalho_pagina(
        "Turnover",
        subtitulo=(
            "Previsão de risco de desligamento por colaborador ativo "
            "e análise histórica de saídas com distribuição por motivo, equipe e período."
        ),
        icone="📉",
    )

    # ── Navegação cruzada ────────────────────────────────────────────────────
    _tc1, _tc2 = st.columns(2)
    with _tc1:
        if st.button("📊 KPI de Turnover no Dashboard →", key="tv_goto_dash", use_container_width=True,
                     help="Dashboard → 🔄 Turnover (taxa histórica dos últimos 12 meses)"):
            st.session_state["_navegar_para_aba"] = "Dashboard"
            st.rerun()
    with _tc2:
        if st.button("📉 Ver Absenteísmo relacionado →", key="tv_goto_abs", use_container_width=True,
                     help="Absenteísmo é um dos fatores do score de risco — analise em conjunto"):
            st.session_state["_navegar_para_aba"] = "Absenteísmo"
            st.rerun()
    divisor_secao()

    tab_risco, tab_historico = st.tabs([
        "🔮 Previsão de Risco", "📊 Histórico de Desligamentos"
    ])

    # ─────────────────────────────────────────────────────────────────────────
    # TAB 1 — PREVISÃO DE RISCO (conteúdo original)
    # ─────────────────────────────────────────────────────────────────────────
    with tab_risco:
        col_cfg, col_info = st.columns([1, 2])
        with col_cfg:
            meses = st.slider("Período de análise (meses)", 2, 12, 6, key="tv_meses")
        with col_info:
            st.info(
                "**Score 0–29** 🟢 Baixo risco  |  "
                "**Score 30–59** 🟡 Médio risco  |  "
                "**Score 60–100** 🔴 Alto risco",
                icon="📊",
            )

        with st.spinner("Calculando scores de risco..."):
            df = _coletar_dados_turnover(meses)

        if df.empty:
            st.warning("⚠️ Dados insuficientes. Verifique se há registros de ponto nos últimos meses.")
        else:
            alto   = int((df["score"] >= 60).sum())
            medio  = int(((df["score"] >= 30) & (df["score"] < 60)).sum())
            baixo  = int((df["score"] < 30).sum())
            media  = round(df["score"].mean(), 1)

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("🔴 Alto risco",  alto)
            k2.metric("🟡 Médio risco", medio)
            k3.metric("🟢 Baixo risco", baixo)
            k4.metric("📊 Score médio", f"{media}/100")

            st.divider()

            top15 = df.head(15)
            cores = [
                "#ef4444" if s >= 60 else "#f97316" if s >= 30 else "#22c55e"
                for s in top15["score"]
            ]
            fig = go.Figure(go.Bar(
                x=top15["score"],
                y=top15["nome"].apply(lambda n: n.split()[0] if n else n),
                orientation="h",
                marker_color=cores,
                text=top15["score"].apply(lambda s: f"{s}/100"),
                textposition="outside",
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Score: %{x}/100<br>"
                    "Equipe: %{customdata[1]}<br>"
                    "Turno: %{customdata[2]}<br>"
                    "Faltas: %{customdata[3]}%<br>"
                    "Atestados: %{customdata[4]}<br>"
                    "Banco de horas: %{customdata[5]}h<extra></extra>"
                ),
                customdata=top15[["nome", "equipe", "turno",
                                   "taxa_falta_pct", "n_atestados",
                                   "saldo_banco_horas"]].values,
            ))
            fig.add_vline(x=30, line_dash="dash", line_color="#f97316",
                          annotation_text="Médio", annotation_position="top")
            fig.add_vline(x=60, line_dash="dash", line_color="#ef4444",
                          annotation_text="Alto",  annotation_position="top")
            fig.update_layout(
                title="🏆 Score de Risco de Turnover — Top 15 colaboradores",
                height=420, template="plotly_white",
                margin=dict(t=50, b=20, l=10, r=80),
                xaxis=dict(title="Score de Risco (0–100)", range=[0, 115]),
                yaxis=dict(autorange="reversed"),
            )
            _plotly_chart(fig, use_container_width=True)

            with st.expander("📋 Tabela completa — todos os colaboradores"):
                df_exib = df[[
                    "nivel", "score", "nome", "equipe", "turno", "funcao",
                    "taxa_falta_pct", "n_atestados", "saldo_banco_horas",
                    "meses_sem_ferias", "n_ocorrencias", "pct_extras",
                ]].copy()
                df_exib.columns = [
                    "Risco", "Score", "Nome", "Equipe", "Turno", "Função",
                    "Falta %", "Atestados", "Banco Horas (h)",
                    "Meses s/ Férias", "Ocorrências", "% Extras",
                ]
                st.dataframe(df_exib, use_container_width=True, hide_index=True)

            st.divider()
            st.markdown("### 🤖 Análise de Risco com IA")
            st.caption(
                "A IA interpreta os scores, identifica causas raiz e propõe "
                "um plano de ação 30/60/90 dias para reduzir o risco de desligamentos."
            )
            col_btn, col_aviso = st.columns([1, 2])
            with col_btn:
                gerar = st.button(
                    "🤖 Gerar Análise de Turnover",
                    type="primary", use_container_width=True,
                    key="btn_turnover_ia",
                )
            with col_aviso:
                st.caption(
                    f"Analisando **{len(df)} colaboradores** | "
                    f"**{alto}** em alto risco | **{medio}** em médio risco"
                )

            if gerar:
                with st.spinner("Analisando padrões e gerando recomendações..."):
                    resultado = _ia_turnover(df, meses)
                st.session_state["_ia_turnover_result"] = resultado

            if "_ia_turnover_result" in st.session_state:
                st.markdown("---")
                st.markdown(st.session_state["_ia_turnover_result"])
                if st.button("🗑️ Limpar análise", key="btn_tv_limpar"):
                    del st.session_state["_ia_turnover_result"]
                    st.rerun()

    # ─────────────────────────────────────────────────────────────────────────
    # TAB 2 — HISTÓRICO DE DESLIGAMENTOS (relatorio_turnover.py)
    # ─────────────────────────────────────────────────────────────────────────
    with tab_historico:
        try:
            from utils.relatorio_turnover import (
                _coletar_todos_funcionarios,
                _coletar_demitidos,
                calcular_headcount_mensal,
                calcular_distribuicao_motivos,
                calcular_por_equipe,
                calcular_por_funcao,
                calcular_kpis,
                exportar_excel,
                exportar_pdf,
                _fmt_brl,
                _fmt_meses,
                _painel_editar_motivo,
                _grafico_turnover_mensal,
                _grafico_motivos,
                MOTIVOS_SAIDA,
            )
        except ImportError as _e:
            st.warning(f"Módulo relatorio_turnover não disponível: {_e}")
            return

        from datetime import date as _date
        import math as _math
        import pandas as _pd

        _hoje = _date.today()
        _anos = list(range(_hoje.year, 2019, -1))

        col_a, col_e, col_btn = st.columns([1, 2, 1])
        with col_a:
            _ano = st.selectbox("Ano", _anos, key="hist_tv_ano")
        with col_e:
            _df_todos = _coletar_todos_funcionarios()
            _equipes = ["Todas"] + sorted(
                _df_todos["equipe"].dropna().unique().tolist()
            ) if not _df_todos.empty else ["Todas"]
            _eq = st.selectbox("Equipe", _equipes, key="hist_tv_eq")
        with col_btn:
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            _gerar = st.button("🔍 Gerar", type="primary", use_container_width=True, key="hist_tv_gerar")

        _chave = f"hist_tv_{_ano}_{_eq}"
        if _gerar or _chave not in st.session_state:
            with st.spinner("Calculando histórico..."):
                _df_dem = _coletar_demitidos(ano=_ano)
                if _eq != "Todas" and not _df_dem.empty:
                    _df_dem = _df_dem[_df_dem["equipe"] == _eq].copy()
                _df_base = _df_todos if (_eq == "Todas" or _df_todos.empty) \
                    else _df_todos[_df_todos["equipe"] == _eq].copy()
                _df_hc   = calcular_headcount_mensal(_df_base, _ano)
                _df_mot  = calcular_distribuicao_motivos(_df_dem)
                _df_eq   = calcular_por_equipe(_df_dem)
                _df_fnc  = calcular_por_funcao(_df_dem)
                _kpis    = calcular_kpis(_df_dem, _df_hc)
                st.session_state[_chave] = dict(
                    df_dem=_df_dem, df_hc=_df_hc, df_mot=_df_mot,
                    df_eq=_df_eq, df_fnc=_df_fnc, kpis=_kpis,
                )

        _d = st.session_state.get(_chave, {})
        if not _d:
            st.info("Defina os filtros e clique em **🔍 Gerar**.")
            return

        _df_dem = _d["df_dem"]; _df_hc = _d["df_hc"]
        _df_mot = _d["df_mot"]; _df_eq  = _d["df_eq"]
        _df_fnc = _d["df_fnc"]; _kpis   = _d["kpis"]

        if _df_dem.empty and _df_hc["desligados"].sum() == 0:
            st.info(f"Nenhum desligamento em {_ano}"
                    + (f" — equipe {_eq}." if _eq != "Todas" else "."))
            return

        # KPIs
        _k1, _k2, _k3, _k4, _k5 = st.columns(5)
        _k1.metric("👥 Desligamentos",        _kpis["total_desligados"])
        _k2.metric("📊 Turnover acum.",
                   f"{_kpis['taxa_anual']:.1f}%",
                   delta="acima do ideal" if _kpis["taxa_anual"] > 15 else "dentro do esperado",
                   delta_color="inverse" if _kpis["taxa_anual"] > 15 else "normal")
        _k3.metric("⏱️ Tempo médio",          _fmt_meses(_kpis["tempo_medio_meses"]))
        _k4.metric("💰 Custo reposição est.", _fmt_brl(_kpis["custo_estimado"]))
        _k5.metric("📅 Pico de saídas",
                   f"{_kpis['pico_mes']} ({_kpis['pico_desligados']})")

        st.divider()

        _t1, _t2, _t3, _t4 = st.tabs([
            "📈 Evolução mensal", "🍕 Distribuição",
            "⏱️ Tempo de casa",   "📋 Registros",
        ])

        with _t1:
            _grafico_turnover_mensal(_df_hc, _ano)
            _df_hc_e = _df_hc.copy()
            _df_hc_e["taxa_turnover"] = _df_hc_e["taxa_turnover"].apply(
                lambda v: f"{v:.2f}%"
            )
            st.dataframe(
                _df_hc_e[["mes_label","ativos_inicio","admitidos",
                           "desligados","taxa_turnover"]].rename(
                    columns={"mes_label":"Mês","ativos_inicio":"Ativos (início)",
                             "admitidos":"Admitidos","desligados":"Desligados",
                             "taxa_turnover":"Taxa Turnover"}), use_container_width=True, hide_index=True,
            )

        with _t2:
            _c1, _c2 = st.columns(2)
            with _c1:
                st.markdown("##### Por motivo de saída")
                _grafico_motivos(_df_mot)
            with _c2:
                st.markdown("##### Por equipe")
                if not _df_eq.empty:
                    _df_eq_e = _df_eq.copy()
                    _df_eq_e["tempo_medio_meses"] = _df_eq_e["tempo_medio_meses"].apply(
                        lambda m: _fmt_meses(m) if not _math.isnan(m) else "N/A"
                    )
                    _df_eq_e["custo_estimado"] = _df_eq_e["custo_estimado"].apply(_fmt_brl)
                    _df_eq_e.columns = ["Equipe","Desligamentos","Tempo Médio","Custo Est."]
                    st.dataframe(_df_eq_e, use_container_width=True, hide_index=True)
                st.markdown("##### Por função")
                if not _df_fnc.empty:
                    st.dataframe(
                        _df_fnc.rename(columns={"funcao":"Função","desligamentos":"Desligamentos"}), use_container_width=True, hide_index=True,
                    )
            _painel_editar_motivo(_df_dem)

        with _t3:
            _validos = _df_dem["meses_empresa"].dropna() if not _df_dem.empty else _pd.Series(dtype=float)
            if _validos.empty:
                st.info("Datas de admissão indisponíveis para calcular permanência.")
            else:
                try:
                    _fig_h = go.Figure(go.Histogram(
                        x=_validos, nbinsx=12,
                        marker_color="#2E5FA3", opacity=0.8,
                    ))
                    _fig_h.update_layout(
                        title="Distribuição do tempo de permanência (meses)",
                        xaxis_title="Meses na empresa", yaxis_title="Quantidade",
                        height=280, template="plotly_white",
                        margin=dict(l=8, r=8, t=44, b=8),
                    )
                    _plotly_chart(_fig_h, use_container_width=True)
                except Exception:
                    pass
                _t1m, _t2m, _t3m, _t4m = st.columns(4)
                _t1m.metric("Média",   _fmt_meses(_validos.mean()))
                _t2m.metric("Mediana", _fmt_meses(_validos.median()))
                _t3m.metric("Mínimo",  _fmt_meses(_validos.min()))
                _t4m.metric("Máximo",  _fmt_meses(_validos.max()))

                _faixas = [
                    ("< 3 meses",   _validos[_validos < 3]),
                    ("3–6 meses",   _validos[(_validos >= 3)  & (_validos < 6)]),
                    ("6–12 meses",  _validos[(_validos >= 6)  & (_validos < 12)]),
                    ("1–2 anos",    _validos[(_validos >= 12) & (_validos < 24)]),
                    ("> 2 anos",    _validos[_validos >= 24]),
                ]
                _tot_v = len(_validos)
                st.dataframe(_pd.DataFrame([{
                    "Faixa": lbl,
                    "Quantidade": len(g),
                    "Percentual": f"{len(g)/_tot_v*100:.1f}%" if _tot_v else "0%",
                } for lbl, g in _faixas]), use_container_width=True, hide_index=True)

        with _t4:
            if _df_dem.empty:
                st.info("Nenhum desligamento no período.")
            else:
                _mots_f = ["Todos"] + sorted(_df_dem["motivo_saida"].unique().tolist())
                _mot_f  = st.selectbox("Filtrar por motivo", _mots_f, key="hist_lst_mot")
                _df_lst = _df_dem if _mot_f == "Todos" \
                    else _df_dem[_df_dem["motivo_saida"] == _mot_f]
                _df_e   = _df_lst[["nome","equipe","funcao",
                                    "data_admissao","data_demissao",
                                    "meses_empresa","motivo_saida","salario_base"]].copy()
                _df_e["data_admissao"] = _df_e["data_admissao"].dt.strftime("%d/%m/%Y")
                _df_e["data_demissao"] = _df_e["data_demissao"].dt.strftime("%d/%m/%Y")
                _df_e["meses_empresa"] = _df_e["meses_empresa"].apply(
                    lambda m: _fmt_meses(m) if not _math.isnan(float(m)) else "N/A"
                )
                _df_e["salario_base"] = _df_e["salario_base"].apply(_fmt_brl)
                _df_e.columns = ["Nome","Equipe","Função","Admissão","Demissão",
                                  "Tempo","Motivo","Salário"]
                st.dataframe(_df_e, use_container_width=True, hide_index=True)
                st.caption(f"{len(_df_lst)} registro(s)")

        st.divider()

        # Exportações
        _cx, _cp = st.columns(2)
        with _cx:
            try:
                _xlsx = exportar_excel(_df_dem, _df_hc, _df_mot, _df_eq, _kpis, _ano)
                from utils.download_utils import download_button as _dlb
                _dlb("📥 Exportar Excel", data=_xlsx,
                     file_name=f"turnover_{_ano}"
                               + (f"_{_eq}" if _eq != "Todas" else "") + ".xlsx",
                     mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     key="hist_dl_xlsx", use_container_width=True)
            except Exception as _e:
                st.warning(f"Excel indisponível: {_e}")
        with _cp:
            try:
                _pdf = exportar_pdf(_df_dem, _df_hc, _df_mot, _kpis, _ano)
                from utils.download_utils import download_button as _dlb
                _dlb("📄 Exportar PDF", data=_pdf,
                     file_name=f"turnover_{_ano}"
                               + (f"_{_eq}" if _eq != "Todas" else "") + ".pdf",
                     mime="application/pdf",
                     key="hist_dl_pdf", use_container_width=True)
            except Exception as _e:
                st.warning(f"PDF indisponível: {_e}")


# ═════════════════════════════════════════════════════════════════════════════
# 2.  ANÁLISE DE SAZONALIDADE (SAFRA / ENTRESSAFRA)
# ═════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=TTL_LONGO, show_spinner=False)
def _coletar_dados_sazonalidade(anos: int = 2) -> pd.DataFrame:
    """Coleta horas trabalhadas e extras por mês/ano dos últimos N anos."""
    corte = (date.today() - timedelta(days=anos * 366)).strftime("%Y-%m-%d")
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT
                    strftime('%Y', data)          AS ano,
                    CAST(strftime('%m', data) AS INTEGER) AS mes,
                    f.equipe,
                    f.turno,
                    COUNT(*)                      AS dias_trabalhados,
                    SUM(COALESCE(r.normal, 0))    AS h_normal,
                    SUM(COALESCE(r.extra_50, 0))  AS h_extra_50,
                    SUM(COALESCE(r.extra_100, 0)) AS h_extra_100,
                    SUM(COALESCE(r.total_horas,0)) AS h_total
                FROM registros r
                LEFT JOIN funcionarios f ON UPPER(TRIM(f.nome)) = UPPER(TRIM(r.nome))
                WHERE r.data >= ? AND r.entrada != ''
                GROUP BY ano, mes, f.equipe, f.turno
                ORDER BY ano, mes
                """,
                conn, params=[corte],
            )

            # Períodos operacionais cadastrados
            try:
                df_per = pd.read_sql(
                    "SELECT periodo, data_inicio, data_fim FROM periodos_empresa ORDER BY data_inicio",
                    conn,
                )
            except Exception:
                df_per = pd.DataFrame(columns=["periodo", "data_inicio", "data_fim"])

        return df, df_per
    except Exception as e:
        logger.error("_coletar_dados_sazonalidade: %s", e)
        return pd.DataFrame(), pd.DataFrame()


def _ia_sazonalidade(df_mensal: pd.DataFrame, df_per: pd.DataFrame,
                     proximo_mes: int, proximo_ano: int) -> str:
    """Chama Claude com dados de sazonalidade e solicita projeção."""
    # Resumo por mês/ano
    linhas = []
    for _, r in df_mensal.iterrows():
        extras = r["h_extra_50"] + r["h_extra_100"]
        linhas.append(
            f"{_MESES_PT[int(r['mes'])-1]}/{r['ano']} | "
            f"H.Normal: {r['h_normal']:.0f}h | "
            f"H.Extras: {extras:.0f}h ({round(extras/max(r['h_total'],1)*100,1)}%) | "
            f"Dias trabalhados: {int(r['dias_trabalhados'])}"
        )

    # Períodos registrados
    periodos_str = "Nenhum período registrado."
    if not df_per.empty:
        periodos_str = "\n".join(
            f"• {r['periodo']}: {r['data_inicio']} → {r.get('data_fim','em aberto')}"
            for _, r in df_per.iterrows()
        )

    prompt = f"""Você é um especialista em planejamento de força de trabalho agroindustrial.

Analise os dados históricos de horas trabalhadas abaixo e:
1. **Identifique os padrões de sazonalidade** — quais meses são de alta/baixa demanda
2. **Correlacione com os períodos operacionais** cadastrados (safra/entressafra/manutenção)
3. **Projete a demanda para {_MESES_PT[proximo_mes-1]}/{proximo_ano}** — horas extras estimadas, necessidade de pessoal adicional
4. **Recomendações práticas** — quando programar férias, quando contratar temporários, quando fazer manutenção preventiva
5. **Alerta de riscos** — se o próximo mês histórico for de alta demanda, alertar com antecedência

**HISTÓRICO MENSAL DE HORAS:**
{chr(10).join(linhas)}

**PERÍODOS OPERACIONAIS CADASTRADOS:**
{periodos_str}

Seja objetivo e use números concretos nas projeções. Responda em português."""

    return _chamar_claude(prompt, max_tokens=2000)


def aba_sazonalidade_ia() -> None:
    """Aba de análise de sazonalidade com projeção de demanda."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    import plotly.graph_objects as go

    cabecalho_pagina(
        "Análise de Sazonalidade — Safra & Entressafra",
        subtitulo=(
            "Identifica padrões históricos de demanda de horas, correlaciona com "
            "períodos operacionais e projeta a necessidade de força de trabalho."
        ),
        icone="📊",
    )

    col_c1, col_c2 = st.columns(2)
    with col_c1:
        anos = st.slider("Anos de histórico", 1, 3, 2, key="saz_anos")
    with col_c2:
        hoje = date.today()
        prox_mes = (hoje.month % 12) + 1
        prox_ano = hoje.year + (1 if prox_mes == 1 else 0)
        st.info(f"📅 Projeção para: **{_MESES_PT[prox_mes-1]}/{prox_ano}**")

    with st.spinner("Carregando histórico..."):
        resultado = _coletar_dados_sazonalidade(anos)
        if isinstance(resultado, tuple):
            df_raw, df_per = resultado
        else:
            df_raw, df_per = pd.DataFrame(), pd.DataFrame()

    if df_raw.empty:
        st.warning("⚠️ Dados insuficientes. Registre ponto por pelo menos 3 meses.")
        return

    df_raw["extras_total"] = df_raw["h_extra_50"] + df_raw["h_extra_100"]
    df_raw["pct_extras"]   = (
        df_raw["extras_total"] / df_raw["h_total"].replace(0, 1) * 100
    ).round(1)
    df_raw["periodo_label"] = (
        df_raw["mes"].apply(lambda m: _MESES_PT[int(m)-1]) + "/" + df_raw["ano"].astype(str)
    )

    # Agrupa por mês/ano (soma equipes/turnos)
    df_mensal = (
        df_raw.groupby(["ano", "mes", "periodo_label"])
        .agg(
            h_normal=("h_normal", "sum"),
            h_extra_50=("h_extra_50", "sum"),
            h_extra_100=("h_extra_100", "sum"),
            h_total=("h_total", "sum"),
            dias_trabalhados=("dias_trabalhados", "sum"),
        )
        .reset_index()
        .sort_values(["ano", "mes"])
    )
    df_mensal["extras_total"] = df_mensal["h_extra_50"] + df_mensal["h_extra_100"]
    df_mensal["pct_extras"]   = (
        df_mensal["extras_total"] / df_mensal["h_total"].replace(0, 1) * 100
    ).round(1)

    # ── Gráfico de área empilhada ─────────────────────────────────────────────
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df_mensal["periodo_label"], y=df_mensal["h_normal"],
        name="Horas Normais", marker_color="#3b82f6",
    ))
    fig.add_trace(go.Bar(
        x=df_mensal["periodo_label"], y=df_mensal["h_extra_50"],
        name="Extras 50%", marker_color="#f97316",
    ))
    fig.add_trace(go.Bar(
        x=df_mensal["periodo_label"], y=df_mensal["h_extra_100"],
        name="Extras 100%", marker_color="#ef4444",
    ))
    fig.update_layout(
        barmode="stack",
        title="📈 Distribuição de Horas por Mês",
        height=360, template="plotly_white",
        margin=dict(t=50, b=40, l=10, r=10),
        xaxis_tickangle=-45,
        yaxis_title="Horas",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    _plotly_chart(fig, use_container_width=True)

    # ── Heatmap % extras por mês ──────────────────────────────────────────────
    col_h1, col_h2 = st.columns(2)
    with col_h1:
        # Top meses de alta demanda
        top_alta = df_mensal.nlargest(3, "extras_total")
        st.markdown("#### 🔥 Meses de maior demanda")
        for _, r in top_alta.iterrows():
            st.metric(
                r["periodo_label"],
                f"{r['extras_total']:.0f}h extras",
                delta=f"{r['pct_extras']:.1f}% do total",
            )

    with col_h2:
        top_baixa = df_mensal.nsmallest(3, "extras_total")
        st.markdown("#### 🌿 Meses de menor demanda")
        for _, r in top_baixa.iterrows():
            st.metric(
                r["periodo_label"],
                f"{r['extras_total']:.0f}h extras",
                delta=f"{r['pct_extras']:.1f}% do total",
            )

    # Períodos cadastrados
    if not df_per.empty:
        st.divider()
        st.markdown("#### 🗓️ Períodos Operacionais Cadastrados")
        st.dataframe(
            df_per.rename(columns={
                "periodo": "Período",
                "data_inicio": "Início",
                "data_fim": "Fim",
            }), use_container_width=True, hide_index=True,
        )

    divisor_secao()

    # ── IA: projeção e recomendações ──────────────────────────────────────────
    st.markdown("### 🤖 Projeção e Recomendações com IA")
    st.caption(
        "A IA correlaciona o histórico com os períodos operacionais e projeta "
        "a demanda de horas e força de trabalho para o próximo mês."
    )

    col_btn, col_info = st.columns([1, 2])
    with col_btn:
        gerar_saz = st.button(
            "🤖 Gerar Análise de Sazonalidade",
            type="primary", use_container_width=True,
            key="btn_saz_ia",
        )
    with col_info:
        st.caption(
            f"Histórico de **{len(df_mensal)} meses** analisado | "
            f"Total: **{df_mensal['h_total'].sum():.0f}h** trabalhadas"
        )

    if gerar_saz:
        with st.spinner("Analisando sazonalidade e gerando projeções..."):
            resultado_ia = _ia_sazonalidade(df_mensal, df_per, prox_mes, prox_ano)
        st.session_state["_ia_sazonalidade_result"] = resultado_ia

    if "_ia_sazonalidade_result" in st.session_state:
        st.markdown("---")
        st.markdown(st.session_state["_ia_sazonalidade_result"])
        if st.button("🗑️ Limpar análise", key="btn_saz_limpar"):
            del st.session_state["_ia_sazonalidade_result"]
            st.rerun()


# ═════════════════════════════════════════════════════════════════════════════
# 3.  ANÁLISE DE ABSENTEÍSMO POR CID
# ═════════════════════════════════════════════════════════════════════════════

# Grupos CID-10 mais comuns em ambiente agroindustrial
_GRUPOS_CID = {
    "J": "🤧 Respiratórias (Gripe/Covid)",
    "M": "💪 Musculoesqueléticas (LER/Lombar)",
    "F": "🧠 Saúde Mental (Ansiedade/Depressão)",
    "K": "🫀 Digestivas",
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
    df["dia_semana"] = df["data_dt"].dt.dayofweek  # 0=Seg, 6=Dom
    df["grupo_cid"]  = df["cid"].str[:1].map(_GRUPOS_CID).fillna("🔹 Outros")
    df["cid_base"]   = df["cid"].str[:3]           # ex: J11, M54

    return df


def _ia_cid(df: pd.DataFrame, meses: int) -> str:
    """Chama Claude com análise de atestados por CID."""
    if df.empty:
        return "Sem dados de atestados para analisar."

    # Resumo por grupo CID
    por_grupo = (
        df.groupby("grupo_cid")
        .agg(atestados=("nome","count"), dias=("dias","sum"))
        .reset_index()
        .sort_values("dias", ascending=False)
    )

    # Top CIDs específicos
    por_cid = (
        df.groupby(["cid_base","descricao_cid"])
        .agg(atestados=("nome","count"), dias=("dias","sum"),
             func_distintos=("nome","nunique"))
        .reset_index()
        .sort_values("dias", ascending=False)
        .head(10)
    )

    # Padrão por dia da semana (suspeita de oportunismo)
    _dias_pt = ["Segunda","Terça","Quarta","Quinta","Sexta","Sábado","Domingo"]
    por_dia = (
        df.groupby("dia_semana")
        .agg(atestados=("nome","count"))
        .reset_index()
    )
    por_dia["dia_nome"] = por_dia["dia_semana"].map(lambda d: _dias_pt[d] if 0<=d<=6 else "?")

    # Concentração por equipe
    por_equipe = (
        df[df["equipe"].notna() & (df["equipe"] != "")]
        .groupby("equipe")
        .agg(atestados=("nome","count"), dias=("dias","sum"))
        .reset_index()
        .sort_values("dias", ascending=False)
    )

    # Funcionários com recorrência (≥3 atestados)
    recorrentes = (
        df.groupby("nome")
        .agg(n=("nome","count"), dias_total=("dias","sum"),
             cids=("cid_base", lambda x: ", ".join(x.unique()[:4])))
        .reset_index()
        .query("n >= 3")
        .sort_values("dias_total", ascending=False)
    )

    # Formata blocos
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
1. **Diagnóstico do perfil de saúde da equipe** — principais grupos de risco
2. **Detecção de padrões suspeitos** — picos em segunda-feira (possível oportunismo), concentração por equipe (problema de ambiente)
3. **Riscos ocupacionais identificados** — quais CIDs podem ter causa raiz no trabalho (ergonomia, esforço repetitivo, exposição, clima)
4. **Funcionários que precisam de atenção médica prioritária** — com frequência de atestados
5. **Recomendações preventivas concretas** — ações de saúde ocupacional, CIPA, ergonomia
6. **ROI estimado** — custo do absenteísmo atual e potencial de redução com as ações sugeridas

Seja preciso e use linguagem técnica de saúde ocupacional. Responda em português."""

    return _chamar_claude(prompt, max_tokens=2200)
