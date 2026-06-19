# -*- coding: utf-8 -*-
"""
analytics_modelos_turnover.py
==============================
Previsão de risco de turnover voluntário — dados + IA + aba Streamlit.
Extraído de analytics_modelos.py (sessão 10, 2026-06-17).
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import plotly_chart as _plotly_chart
except ImportError:
    from download_utils import plotly_chart as _plotly_chart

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

try:
    from formatadores import MESES_PT as _MESES_PT
except Exception:
    try:
        from utils.formatadores import MESES_PT as _MESES_PT
    except Exception:
        _MESES_PT = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho",
                     "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]

logger = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════════════════════
# PREVISÃO DE TURNOVER
# ═════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=TTL_LONGO, show_spinner=False)
def _coletar_dados_turnover(meses: int = 6) -> pd.DataFrame:
    """
    Coleta métricas de comportamento por funcionário para alimentar o modelo
    de risco de turnover.
    """
    corte = (date.today() - timedelta(days=meses * 31)).strftime("%Y-%m-%d")

    try:
        with get_connection() as conn:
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

            try:
                df_at = pd.read_sql(
                    "SELECT nome_funcionario AS nome, COUNT(*) AS n_atestados "
                    "FROM atestados WHERE data_inicio >= ? GROUP BY nome_funcionario",
                    conn, params=[corte],
                )
            except Exception:
                df_at = pd.DataFrame(columns=["nome", "n_atestados"])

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

            try:
                df_oc = pd.read_sql(
                    "SELECT nome_funcionario AS nome, COUNT(*) AS n_ocorrencias "
                    "FROM ocorrencias WHERE data_ocorrencia >= ? GROUP BY nome_funcionario",
                    conn, params=[corte],
                )
            except Exception:
                df_oc = pd.DataFrame(columns=["nome", "n_ocorrencias"])

            try:
                df_fer = pd.read_sql(
                    "SELECT nome_funcionario AS nome, MAX(data_fim) AS ultima_ferias "
                    "FROM ferias GROUP BY nome_funcionario",
                    conn,
                )
            except Exception:
                df_fer = pd.DataFrame(columns=["nome", "ultima_ferias"])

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

        total_dias = len(g)
        faltas = int(
            (
                ((g["entrada"] == "") | g["observacao"].str.upper().str.contains("FALTA", na=False)) &
                ~g["observacao"].str.upper().str.contains("FOLGA|FÉRIAS|DISPENSA", na=False)
            ).sum()
        )
        taxa_falta = round(faltas / total_dias * 100, 1) if total_dias else 0

        meio = total_dias // 2
        atr_1a = int(((g.iloc[:meio]["normal"] > 0) & (g.iloc[:meio]["normal"] < 7)).sum())
        atr_2a = int(((g.iloc[meio:]["normal"] > 0) & (g.iloc[meio:]["normal"] < 7)).sum())
        tendencia_atraso = round((atr_2a - atr_1a) / max(meio, 1) * 100, 1)

        total_h  = g["total_horas"].sum()
        extras_h = g["extra_50"].sum() + g["extra_100"].sum()
        pct_extras = round(extras_h / total_h * 100, 1) if total_h > 0 else 0

        ult_fer = df_fer[df_fer["nome"] == nome]["ultima_ferias"].values
        if len(ult_fer) and ult_fer[0]:
            try:
                d_fer = pd.to_datetime(str(ult_fer[0])).date()
                meses_sem_ferias = max(0, round((hoje - d_fer).days / 30))
            except Exception:
                meses_sem_ferias = 12
        else:
            adm = df_func[df_func["nome"] == nome]["data_admissao"].values
            if len(adm) and adm[0]:
                try:
                    d_adm = pd.to_datetime(str(adm[0])).date()
                    meses_sem_ferias = max(0, round((hoje - d_adm).days / 30))
                except Exception:
                    meses_sem_ferias = 0
            else:
                meses_sem_ferias = 0

        n_at  = int(df_at[df_at["nome"] == nome]["n_atestados"].values[0]) \
                if nome in df_at["nome"].values else 0
        saldo = float(df_bh[df_bh["nome"] == nome]["saldo_bh"].values[0]) \
                if nome in df_bh["nome"].values else 0.0
        n_oc  = int(df_oc[df_oc["nome"] == nome]["n_ocorrencias"].values[0]) \
                if nome in df_oc["nome"].values else 0

        _df_func_row = df_func[df_func["nome"] == nome]
        if _df_func_row.empty:
            continue
        info = _df_func_row.iloc[0]

        score = 0
        score += min(taxa_falta * 2, 30)
        score += min(max(tendencia_atraso, 0) * 0.5, 20)
        score += min(n_at * 5, 20)
        score += min(max(-saldo, 0) * 0.5, 15)
        score += min(max(meses_sem_ferias - 12, 0) * 2, 10)
        score += min(n_oc * 3, 15)
        score = min(round(score), 100)

        nivel = "🟢 Baixo" if score < 30 else ("🟡 Médio" if score < 60 else "🔴 Alto")

        metricas.append({
            "nome":              nome,
            "equipe":            str(info.get("equipe", "") or ""),
            "turno":             str(info.get("turno", "") or ""),
            "funcao":            str(info.get("funcao", "") or ""),
            "taxa_falta_pct":    taxa_falta,
            "tendencia_atraso":  tendencia_atraso,
            "n_atestados":       n_at,
            "saldo_banco_horas": saldo,
            "meses_sem_ferias":  meses_sem_ferias,
            "n_ocorrencias":     n_oc,
            "pct_extras":        pct_extras,
            "score":             score,
            "nivel":             nivel,
        })

    return pd.DataFrame(metricas).sort_values("score", ascending=False)


def _ia_turnover(df: pd.DataFrame, meses: int) -> str:
    """Chama Claude/Groq com dados de risco de turnover."""
    try:
        from utils.analytics_modelos import _chamar_claude
    except ImportError:
        from analytics_modelos import _chamar_claude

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

Forneça:
1. **Diagnóstico geral** — o que os padrões revelam sobre o clima organizacional
2. **Top 3 casos mais urgentes** — análise detalhada e hipótese de causa raiz
3. **Plano de ação 30/60/90 dias** — ações concretas por nível de risco
4. **Alertas para a diretoria** — riscos ocultos ou tendências sistêmicas

Seja direto, use linguagem executiva. Destaque nomes em negrito. Responda em português."""

    return _chamar_claude(prompt, max_tokens=2200)


def aba_previsao_turnover() -> None:
    """Aba de previsão de risco e histórico de turnover voluntário."""
    import plotly.graph_objects as go
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao

    cabecalho_pagina(
        "Turnover",
        subtitulo=(
            "Previsão de risco de desligamento por colaborador ativo "
            "e análise histórica de saídas com distribuição por motivo, equipe e período."
        ),
        icone="📉",
    )

    _tc1, _tc2 = st.columns(2)
    with _tc1:
        if st.button("📊 KPI de Turnover no Dashboard →", key="tv_goto_dash", use_container_width=True):
            st.session_state["_navegar_para_aba"] = "Dashboard"
            st.rerun()
    with _tc2:
        if st.button("📉 Ver Absenteísmo relacionado →", key="tv_goto_abs", use_container_width=True):
            st.session_state["_navegar_para_aba"] = "Absenteísmo"
            st.rerun()
    divisor_secao()

    tab_risco, tab_historico = st.tabs([
        "🔮 Previsão de Risco", "📊 Histórico de Desligamentos"
    ])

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
                    "Faltas: %{customdata[2]}%<extra></extra>"
                ),
                customdata=top15[["nome", "equipe", "taxa_falta_pct"]].values,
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

    with tab_historico:
        try:
            from utils.relatorio_turnover import (
                _coletar_todos_funcionarios, _coletar_demitidos,
                calcular_headcount_mensal, calcular_distribuicao_motivos,
                calcular_por_equipe, calcular_por_funcao, calcular_kpis,
                exportar_excel, exportar_pdf, _fmt_brl, _fmt_meses,
                _painel_editar_motivo, _grafico_turnover_mensal, _grafico_motivos,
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

        _k1, _k2, _k3, _k4, _k5 = st.columns(5)
        _k1.metric("👥 Desligamentos",  _kpis["total_desligados"])
        _k2.metric("📊 Turnover acum.", f"{_kpis['taxa_anual']:.1f}%")
        _k3.metric("⏱️ Tempo médio",    _fmt_meses(_kpis["tempo_medio_meses"]))
        _k4.metric("💰 Custo est.",     _fmt_brl(_kpis["custo_estimado"]))
        _k5.metric("📅 Pico de saídas", f"{_kpis['pico_mes']} ({_kpis['pico_desligados']})")

        st.divider()

        _t1, _t2, _t3, _t4 = st.tabs([
            "📈 Evolução mensal", "🍕 Distribuição",
            "⏱️ Tempo de casa",   "📋 Registros",
        ])

        with _t1:
            _grafico_turnover_mensal(_df_hc, _ano)
            _df_hc_e = _df_hc.copy()
            _df_hc_e["taxa_turnover"] = _df_hc_e["taxa_turnover"].apply(lambda v: f"{v:.2f}%")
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
                        _df_fnc.rename(columns={"funcao":"Função","desligamentos":"Desligamentos"}),
                        use_container_width=True, hide_index=True,
                    )
            _painel_editar_motivo(_df_dem)

        with _t3:
            _validos = _df_dem["meses_empresa"].dropna() if not _df_dem.empty else _pd.Series(dtype=float)
            if _validos.empty:
                st.info("Datas de admissão indisponíveis para calcular permanência.")
            else:
                try:
                    import plotly.graph_objects as _go
                    _fig_h = _go.Figure(_go.Histogram(x=_validos, nbinsx=12,
                                                      marker_color="#2E5FA3", opacity=0.8))
                    _fig_h.update_layout(title="Distribuição do tempo de permanência (meses)",
                                         xaxis_title="Meses na empresa", yaxis_title="Quantidade",
                                         height=280, template="plotly_white",
                                         margin=dict(l=8, r=8, t=44, b=8))
                    _plotly_chart(_fig_h, use_container_width=True)
                except Exception:
                    pass
                _t1m, _t2m, _t3m, _t4m = st.columns(4)
                _t1m.metric("Média",   _fmt_meses(_validos.mean()))
                _t2m.metric("Mediana", _fmt_meses(_validos.median()))
                _t3m.metric("Mínimo",  _fmt_meses(_validos.min()))
                _t4m.metric("Máximo",  _fmt_meses(_validos.max()))

        with _t4:
            if _df_dem.empty:
                st.info("Nenhum desligamento no período.")
            else:
                _mots_f = ["Todos"] + sorted(_df_dem["motivo_saida"].unique().tolist())
                _mot_f  = st.selectbox("Filtrar por motivo", _mots_f, key="hist_lst_mot")
                _df_lst = _df_dem if _mot_f == "Todos" \
                    else _df_dem[_df_dem["motivo_saida"] == _mot_f]
                st.dataframe(_df_lst[["nome","equipe","funcao",
                                       "data_admissao","data_demissao",
                                       "meses_empresa","motivo_saida","salario_base"]],
                             use_container_width=True, hide_index=True)

        st.divider()
        _cx, _cp = st.columns(2)
        with _cx:
            try:
                _xlsx = exportar_excel(_df_dem, _df_hc, _df_mot, _df_eq, _kpis, _ano)
                from utils.download_utils import download_button as _dlb
                _dlb("📥 Exportar Excel", data=_xlsx,
                     file_name=f"turnover_{_ano}" + (f"_{_eq}" if _eq != "Todas" else "") + ".xlsx",
                     mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     key="hist_dl_xlsx", use_container_width=True)
            except Exception as _e:
                st.warning(f"Excel indisponível: {_e}")
        with _cp:
            try:
                _pdf = exportar_pdf(_df_dem, _df_hc, _df_mot, _kpis, _ano)
                from utils.download_utils import download_button as _dlb
                _dlb("📄 Exportar PDF", data=_pdf,
                     file_name=f"turnover_{_ano}" + (f"_{_eq}" if _eq != "Todas" else "") + ".pdf",
                     mime="application/pdf",
                     key="hist_dl_pdf", use_container_width=True)
            except Exception as _e:
                st.warning(f"PDF indisponível: {_e}")
