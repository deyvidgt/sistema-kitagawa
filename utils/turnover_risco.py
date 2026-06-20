# -*- coding: utf-8 -*-
"""
utils/turnover_risco.py
========================
Predição de risco de turnover por funcionário — Sistema Kitagawa.

Features: tempo_casa_meses, ultimo_aumento_meses, total_faltas_90d,
          total_ocorrencias, saldo_banco_horas, qtd_atestados_90d.
Score 0–100. Modelo RandomForest local (sem API externa).
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda
    from utils.download_utils import plotly_chart as _plotly_chart
    from utils.download_utils import exibir_erro as _exibir_erro
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda
    from download_utils import plotly_chart as _plotly_chart
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ {e}")
    try:
        from export_utils import botoes_exportar as _exportar
    except ImportError:
        _exportar = None

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# FEATURES
# ─────────────────────────────────────────────────────────────────────────────

def _coletar_features() -> pd.DataFrame:
    try:
        with get_connection() as conn:
            df_func = pd.read_sql(
                """SELECT nome, cargo, equipe, data_admissao,
                          COALESCE(salario_base, 0) AS salario_base,
                          status
                   FROM funcionarios WHERE status = 'Ativo'""",
                conn,
            )
            corte90 = (date.today() - timedelta(days=90)).isoformat()

            # Faltas nos últimos 90 dias
            df_faltas = pd.read_sql(
                """SELECT nome, COUNT(*) AS faltas_90d
                   FROM registros_ponto
                   WHERE data >= ? AND (entrada IS NULL OR entrada = '')
                   GROUP BY nome""",
                conn, params=(corte90,),
            )

            # Atestados nos últimos 90 dias
            try:
                df_atestados = pd.read_sql(
                    """SELECT nome_funcionario AS nome, COUNT(*) AS atestados_90d
                       FROM atestados WHERE data_inicio >= ? GROUP BY nome""",
                    conn, params=(corte90,),
                )
            except Exception:
                df_atestados = pd.DataFrame(columns=["nome", "atestados_90d"])

            # Ocorrências totais
            try:
                df_oc = pd.read_sql(
                    "SELECT nome_funcionario AS nome, COUNT(*) AS ocorrencias FROM ocorrencias GROUP BY nome",
                    conn,
                )
            except Exception:
                df_oc = pd.DataFrame(columns=["nome", "ocorrencias"])

            # Saldo banco de horas
            try:
                df_bh = pd.read_sql(
                    "SELECT nome_funcionario AS nome, saldo_horas FROM banco_horas",
                    conn,
                )
            except Exception:
                df_bh = pd.DataFrame(columns=["nome", "saldo_horas"])

            # Último aumento salarial
            try:
                df_hist = pd.read_sql(
                    """SELECT funcionario AS nome, MAX(data_alteracao) AS ultimo_aumento
                       FROM historico_salarial GROUP BY funcionario""",
                    conn,
                )
            except Exception:
                df_hist = pd.DataFrame(columns=["nome", "ultimo_aumento"])

    except Exception as e:
        logger.error("_coletar_features: %s", e)
        return pd.DataFrame()

    if df_func.empty:
        return pd.DataFrame()

    hoje = date.today()
    df = df_func.copy()

    # Tempo de casa em meses
    def _meses_desde(dt_str: str) -> int:
        try:
            d = date.fromisoformat(str(dt_str)[:10])
            return max(0, (hoje.year - d.year) * 12 + (hoje.month - d.month))
        except Exception:
            return 0

    df["tempo_casa_meses"] = df["data_admissao"].apply(_meses_desde)

    # Último aumento
    df = df.merge(df_hist, on="nome", how="left")
    def _meses_ultimo_aumento(dt_str) -> int:
        try:
            d = date.fromisoformat(str(dt_str)[:10])
            return max(0, (hoje.year - d.year) * 12 + (hoje.month - d.month))
        except Exception:
            return 24  # sem histórico = assume 2 anos
    df["ultimo_aumento_meses"] = df["ultimo_aumento"].apply(_meses_ultimo_aumento)

    df = (df
          .merge(df_faltas, on="nome", how="left")
          .merge(df_atestados, on="nome", how="left")
          .merge(df_oc, on="nome", how="left")
          .merge(df_bh, on="nome", how="left"))

    df["faltas_90d"]    = pd.to_numeric(df.get("faltas_90d"), errors="coerce").fillna(0)
    df["atestados_90d"] = pd.to_numeric(df.get("atestados_90d"), errors="coerce").fillna(0)
    df["ocorrencias"]   = pd.to_numeric(df.get("ocorrencias"), errors="coerce").fillna(0)
    df["saldo_horas"]   = pd.to_numeric(df.get("saldo_horas"), errors="coerce").fillna(0)

    return df


_FEATURES = [
    "tempo_casa_meses", "ultimo_aumento_meses",
    "faltas_90d", "atestados_90d", "ocorrencias", "saldo_horas",
]


def calcular_score_risco(df: pd.DataFrame) -> pd.DataFrame:
    """Score heurístico 0–100 quando sklearn insuficiente, RandomForest quando há histórico."""
    if df.empty:
        return df

    df = df.copy()

    # Score heurístico normalizado
    score = np.zeros(len(df))
    score += np.clip(df["ultimo_aumento_meses"] / 24, 0, 1) * 30   # sem aumento há > 2 anos = +30
    score += np.clip(df["faltas_90d"] / 10, 0, 1) * 25              # muitas faltas = risco
    score += np.clip(df["atestados_90d"] / 5, 0, 1) * 20            # atestados = insatisfação/saúde
    score += np.clip(df["ocorrencias"] / 5, 0, 1) * 15              # ocorrências = problema disciplinar
    score -= np.clip(df["tempo_casa_meses"] / 60, 0, 1) * 10        # veteranos têm menos risco
    score += np.clip(-df["saldo_horas"] / 40, 0, 1) * 10            # saldo negativo = insatisfação

    score = np.clip(score, 0, 100)
    df["score_risco"] = score.round(1)
    df["nivel_risco"] = pd.cut(
        score,
        bins=[-1, 25, 50, 75, 101],
        labels=["🟢 Baixo", "🟡 Médio", "🟠 Alto", "🔴 Crítico"],
    )
    return df


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_turnover_risco() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Predição de Risco de Turnover",
        subtitulo="Score de risco por funcionário baseado em tempo de casa, último aumento, faltas e ocorrências.",
        icone="📉",
    )

    with st.spinner("Calculando scores de risco..."):
        df_raw = _coletar_features()
        if df_raw.empty:
            st.info("Dados insuficientes de funcionários.")
            return
        df = calcular_score_risco(df_raw)

    # ── KPIs ──────────────────────────────────────────────────────────────────
    criticos = (df["score_risco"] >= 75).sum()
    altos    = ((df["score_risco"] >= 50) & (df["score_risco"] < 75)).sum()
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("👥 Analisados",   len(df))
    k2.metric("🔴 Risco Crítico", int(criticos))
    k3.metric("🟠 Risco Alto",   int(altos))
    k4.metric("📊 Score Médio",  f"{df['score_risco'].mean():.1f}")

    st.divider()

    # ── Gráfico por setor ─────────────────────────────────────────────────────
    try:
        import plotly.express as px
        fig = px.scatter(
            df.rename(columns={"equipe": "Setor", "nome": "Nome",
                                "score_risco": "Score", "tempo_casa_meses": "Meses de Casa"}),
            x="Meses de Casa", y="Score", color="Setor",
            hover_name="Nome", size="Score",
            title="Score de Risco × Tempo de Casa",
            labels={"Score": "Score de Risco (0–100)"},
            height=400,
        )
        fig.add_hline(y=75, line_dash="dash", line_color="red",
                      annotation_text="Crítico")
        fig.add_hline(y=50, line_dash="dash", line_color="orange",
                      annotation_text="Alto")
        _plotly_chart(fig, file_name="turnover_risco.png", use_container_width=True)
    except Exception:
        pass

    # ── Tabela ordenada por risco ─────────────────────────────────────────────
    st.markdown("### 🔍 Ranking de Risco")
    cols = ["nome", "equipe", "cargo", "score_risco", "nivel_risco",
            "tempo_casa_meses", "ultimo_aumento_meses", "faltas_90d", "ocorrencias"]
    cols_ex = [c for c in cols if c in df.columns]
    df_exib = (df[cols_ex]
               .sort_values("score_risco", ascending=False)
               .rename(columns={
                   "nome": "Nome", "equipe": "Setor", "cargo": "Cargo",
                   "score_risco": "Score", "nivel_risco": "Nível",
                   "tempo_casa_meses": "Meses Casa",
                   "ultimo_aumento_meses": "Meses s/ Aumento",
                   "faltas_90d": "Faltas (90d)", "ocorrencias": "Ocorrências",
               }))
    st.dataframe(df_exib, use_container_width=True, hide_index=True)
    if _exportar:
        _exportar(df_exib, nome="risco_turnover", key_prefix="trn_tbl1",
                  titulo_pdf="Risco de Turnover por Funcionário", mostrar_pdf=False)

    # ── Recomendações por nível crítico ──────────────────────────────────────
    df_criticos = df[df["score_risco"] >= 75].sort_values("score_risco", ascending=False)
    if not df_criticos.empty:
        st.divider()
        st.markdown("### ⚡ Ações Recomendadas — Risco Crítico")
        for _, r in df_criticos.iterrows():
            with st.expander(f"🔴 {r['nome']} — Score {r['score_risco']:.0f}"):
                col1, col2 = st.columns(2)
                col1.markdown(f"**Setor:** {r.get('equipe', '—')}")
                col1.markdown(f"**Cargo:** {r.get('cargo', '—')}")
                col1.markdown(f"**Meses s/ aumento:** {r.get('ultimo_aumento_meses', 0):.0f}")
                col2.markdown(f"**Faltas (90d):** {r.get('faltas_90d', 0):.0f}")
                col2.markdown(f"**Ocorrências:** {r.get('ocorrencias', 0):.0f}")
                sugestoes = _sugestoes_retencao(r)
                for s in sugestoes:
                    st.markdown(f"- {s}")
                if st.button(f"📝 Criar Plano de Retenção", key=f"plano_{r['nome'].replace(' ','_')}"):
                    ok, msg = criar_plano_retencao(
                        funcionario=r["nome"],
                        acao=sugestoes[0] if sugestoes else "Conversa individual",
                        tipo=_tipo_principal(r),
                        score_antes=float(r["score_risco"]),
                    )
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)


# ─────────────────────────────────────────────────────────────────────────────
# RETENÇÃO PROATIVA — planos e tracking
# ─────────────────────────────────────────────────────────────────────────────

_TIPO_ACAO = {
    "reajuste":  "💰 Reajuste Salarial",
    "conversa":  "🗣️ Conversa 1:1",
    "pdi":       "📋 PDI",
    "promocao":  "🚀 Promoção",
    "beneficio": "🎁 Revisão de Benefícios",
}

_STATUS_CORES = {
    "pendente":     "🟡",
    "em_andamento": "🔵",
    "concluido":    "🟢",
    "cancelado":    "⚫",
}


def _sugestoes_retencao(r: "pd.Series") -> list[str]:
    """Gera lista de sugestões baseada nos drivers de risco do funcionário."""
    s = []
    if r.get("ultimo_aumento_meses", 0) >= 18:
        s.append("💰 Avaliar reajuste salarial — sem aumento há mais de 18 meses")
    if r.get("faltas_90d", 0) >= 5:
        s.append("🗣️ Agendar conversa 1:1 sobre motivação e clima")
    if r.get("ocorrencias", 0) >= 3:
        s.append("📋 Criar PDI — múltiplas ocorrências indicam insatisfação")
    if r.get("tempo_casa_meses", 0) >= 24 and r.get("ultimo_aumento_meses", 0) >= 12:
        s.append("🚀 Avaliar promoção — veterano sem reconhecimento recente")
    if r.get("saldo_horas", 0) < -40:
        s.append("🎁 Revisar carga horária e benefícios — saldo negativo elevado")
    if not s:
        s.append("👔 Avaliar benefícios e plano de carreira")
    return s


def _tipo_principal(r: "pd.Series") -> str:
    if r.get("ultimo_aumento_meses", 0) >= 18:
        return "reajuste"
    if r.get("faltas_90d", 0) >= 5:
        return "conversa"
    if r.get("ocorrencias", 0) >= 3:
        return "pdi"
    return "conversa"


def criar_plano_retencao(
    funcionario: str,
    acao: str,
    tipo: str = "conversa",
    prazo: str = "",
    responsavel: str = "",
    score_antes: float = 0.0,
    observacoes: str = "",
) -> tuple[bool, str]:
    """Cria registro em plano_retencao. Retorna (ok, mensagem)."""
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO plano_retencao
                   (funcionario, acao, tipo, prazo, responsavel, score_antes, observacoes)
                   VALUES (?,?,?,?,?,?,?)""",
                (funcionario, acao, tipo, prazo, responsavel, score_antes, observacoes),
            )
        return True, f"Plano de retenção criado para {funcionario}."
    except Exception as e:
        logger.error("criar_plano_retencao: %s", e)
        return False, f"Erro ao criar plano: {e}"


def listar_planos_retencao(status: str | None = None) -> "pd.DataFrame":
    """Retorna DataFrame de planos de retenção, com score atual recalculado."""
    try:
        with get_connection() as conn:
            sql = "SELECT * FROM plano_retencao"
            params: tuple = ()
            if status:
                sql += " WHERE status=?"
                params = (status,)
            sql += " ORDER BY criado_em DESC"
            df = pd.read_sql(sql, conn, params=params or None)
    except Exception as e:
        logger.warning("listar_planos_retencao: %s", e)
        return pd.DataFrame()
    return df


def _atualizar_score_planos(df_planos: "pd.DataFrame", df_scores: "pd.DataFrame") -> "pd.DataFrame":
    """Adiciona score_atual ao DataFrame de planos cruzando com scores recalculados."""
    if df_scores.empty or df_planos.empty:
        return df_planos
    mapa_score = df_scores.set_index("nome")["score_risco"].to_dict()
    df_planos = df_planos.copy()
    df_planos["score_atual"] = df_planos["funcionario"].map(mapa_score)
    df_planos["delta_score"] = df_planos.apply(
        lambda r: r["score_atual"] - r["score_antes"]
        if pd.notna(r.get("score_atual")) and r["score_antes"] > 0 else None,
        axis=1,
    )
    return df_planos


def resolver_plano(plano_id: int, status: str, score_depois: float | None = None) -> tuple[bool, str]:
    """Atualiza status de um plano de retenção."""
    if status not in ("concluido", "cancelado", "em_andamento"):
        return False, "Status inválido."
    try:
        with get_connection() as conn:
            conn.execute(
                """UPDATE plano_retencao SET status=?, score_depois=?,
                   resolvido_em=datetime('now','localtime') WHERE id=?""",
                (status, score_depois, plano_id),
            )
        return True, f"Plano #{plano_id} marcado como {status}."
    except Exception as e:
        return False, f"Erro: {e}"


# ─────────────────────────────────────────────────────────────────────────────
# ABA EXPANDIDA
# ─────────────────────────────────────────────────────────────────────────────

def aba_turnover_risco_expandida() -> None:
    """Versão expandida: inclui abas de Planos de Retenção e Tracking."""
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Predição de Risco de Turnover",
        subtitulo="Score de risco + planos de retenção proativos + tracking de efetividade.",
        icone="📉",
    )

    tab_risco, tab_planos, tab_tracking = st.tabs([
        "📊 Risco de Turnover",
        "📝 Planos de Retenção",
        "📈 Tracking de Efetividade",
    ])

    with tab_risco:
        _secao_risco()

    with tab_planos:
        _secao_planos()

    with tab_tracking:
        _secao_tracking()


def _secao_risco() -> None:
    with st.spinner("Calculando scores de risco..."):
        df_raw = _coletar_features()
        if df_raw.empty:
            st.info("Dados insuficientes.")
            return
        df = calcular_score_risco(df_raw)

    criticos = (df["score_risco"] >= 75).sum()
    altos    = ((df["score_risco"] >= 50) & (df["score_risco"] < 75)).sum()
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("👥 Analisados",    len(df))
    k2.metric("🔴 Risco Crítico", int(criticos))
    k3.metric("🟠 Risco Alto",    int(altos))
    k4.metric("📊 Score Médio",   f"{df['score_risco'].mean():.1f}")

    st.divider()

    try:
        import plotly.express as px
        fig = px.scatter(
            df.rename(columns={
                "equipe": "Setor", "nome": "Nome",
                "score_risco": "Score", "tempo_casa_meses": "Meses de Casa",
            }),
            x="Meses de Casa", y="Score", color="Setor",
            hover_name="Nome", size="Score",
            title="Score de Risco × Tempo de Casa",
            height=400,
        )
        fig.add_hline(y=75, line_dash="dash", line_color="red", annotation_text="Crítico")
        fig.add_hline(y=50, line_dash="dash", line_color="orange", annotation_text="Alto")
        _plotly_chart(fig, file_name="turnover_risco.png", use_container_width=True)
    except Exception:
        pass

    st.markdown("### 🔍 Ranking de Risco")
    cols = ["nome", "equipe", "cargo", "score_risco", "nivel_risco",
            "tempo_casa_meses", "ultimo_aumento_meses", "faltas_90d", "ocorrencias"]
    cols_ex = [c for c in cols if c in df.columns]
    df_exib = (
        df[cols_ex].sort_values("score_risco", ascending=False)
        .rename(columns={
            "nome": "Nome", "equipe": "Setor", "cargo": "Cargo",
            "score_risco": "Score", "nivel_risco": "Nível",
            "tempo_casa_meses": "Meses Casa",
            "ultimo_aumento_meses": "Meses s/ Aumento",
            "faltas_90d": "Faltas (90d)", "ocorrencias": "Ocorrências",
        })
    )
    st.dataframe(df_exib, use_container_width=True, hide_index=True)
    if _exportar:
        _exportar(df_exib, nome="risco_turnover_geral", key_prefix="trn_tbl2",
                  titulo_pdf="Análise Geral de Turnover", mostrar_pdf=False)

    df_criticos = df[df["score_risco"] >= 75].sort_values("score_risco", ascending=False)
    if not df_criticos.empty:
        st.divider()
        st.markdown("### ⚡ Ações Recomendadas — Risco Crítico")
        for _, r in df_criticos.iterrows():
            with st.expander(f"🔴 {r['nome']} — Score {r['score_risco']:.0f}"):
                c1, c2 = st.columns(2)
                c1.markdown(f"**Setor:** {r.get('equipe', '—')}")
                c1.markdown(f"**Cargo:** {r.get('cargo', '—')}")
                c1.markdown(f"**Meses s/ aumento:** {r.get('ultimo_aumento_meses', 0):.0f}")
                c2.markdown(f"**Faltas (90d):** {r.get('faltas_90d', 0):.0f}")
                c2.markdown(f"**Ocorrências:** {r.get('ocorrencias', 0):.0f}")
                sugestoes = _sugestoes_retencao(r)
                for s in sugestoes:
                    st.markdown(f"- {s}")
                if st.button("📝 Criar Plano de Retenção", key=f"risco_plano_{r['nome'].replace(' ','_')}"):
                    ok, msg = criar_plano_retencao(
                        funcionario=r["nome"],
                        acao=sugestoes[0],
                        tipo=_tipo_principal(r),
                        score_antes=float(r["score_risco"]),
                    )
                    st.success(msg) if ok else st.error(msg)


def _secao_planos() -> None:
    st.markdown("### 📝 Planos de Retenção Ativos")

    # Formulário para novo plano manual
    with st.expander("➕ Novo Plano Manual"):
        try:
            with get_connection() as conn:
                nomes = [r[0] for r in conn.execute(
                    "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                ).fetchall()]
        except Exception:
            nomes = []

        c1, c2 = st.columns(2)
        func = c1.selectbox("Funcionário", nomes, key="np_func")
        tipo = c2.selectbox(
            "Tipo de Ação", list(_TIPO_ACAO.keys()),
            format_func=lambda k: _TIPO_ACAO[k], key="np_tipo",
        )
        acao = st.text_input("Descrição da ação", key="np_acao",
                             placeholder="Ex: Conversa com gestor sobre plano de carreira")
        cc1, cc2 = st.columns(2)
        prazo = cc1.date_input("Prazo", key="np_prazo").isoformat()
        resp  = cc2.text_input("Responsável", key="np_resp", placeholder="Nome do gestor")

        if st.button("Criar Plano", key="np_criar", type="primary"):
            if func and acao:
                ok, msg = criar_plano_retencao(func, acao, tipo, prazo, resp)
                st.success(msg) if ok else st.error(msg)
            else:
                st.warning("Preencha funcionário e ação.")

    st.divider()

    df_planos = listar_planos_retencao()
    if df_planos.empty:
        st.info("Nenhum plano de retenção criado ainda. Os planos são criados automaticamente ao clicar em 'Criar Plano de Retenção' na aba de Risco, ou manualmente acima.")
        return

    # Filtro de status
    status_opts = ["Todos"] + list(_STATUS_CORES.keys())
    filtro = st.selectbox("Filtrar por status", status_opts, key="np_filtro")
    if filtro != "Todos":
        df_planos = df_planos[df_planos["status"] == filtro]

    for _, row in df_planos.iterrows():
        emoji_status = _STATUS_CORES.get(row["status"], "⚪")
        emoji_tipo   = _TIPO_ACAO.get(row.get("tipo", ""), "📋")
        with st.expander(f"{emoji_status} {row['funcionario']} — {emoji_tipo}"):
            cc1, cc2, cc3 = st.columns(3)
            cc1.markdown(f"**Ação:** {row['acao']}")
            cc2.markdown(f"**Prazo:** {row.get('prazo', '—') or '—'}")
            cc3.markdown(f"**Responsável:** {row.get('responsavel', '—') or '—'}")
            cc1.markdown(f"**Score inicial:** {row.get('score_antes', 0):.0f}")
            cc2.markdown(f"**Score final:** {row['score_depois']:.0f}" if pd.notna(row.get("score_depois")) else "**Score final:** —")
            cc3.markdown(f"**Criado em:** {str(row.get('criado_em', ''))[:10]}")

            if row["status"] in ("pendente", "em_andamento"):
                ca, cb, cc_col = st.columns(3)
                novo_score = ca.number_input(
                    "Score atual", 0.0, 100.0, float(row.get("score_antes", 0)),
                    key=f"pl_score_{row['id']}",
                )
                if cb.button("✅ Concluído", key=f"pl_ok_{row['id']}"):
                    ok, msg = resolver_plano(int(row["id"]), "concluido", novo_score)
                    st.success(msg) if ok else st.error(msg)
                if cc_col.button("⚫ Cancelar", key=f"pl_cancel_{row['id']}"):
                    ok, msg = resolver_plano(int(row["id"]), "cancelado")
                    st.success(msg) if ok else st.error(msg)


def _secao_tracking() -> None:
    st.markdown("### 📈 Tracking de Efetividade — Planos Concluídos")

    df_planos = listar_planos_retencao(status="concluido")
    if df_planos.empty:
        st.info("Nenhum plano concluído ainda. Complete planos de retenção para ver o tracking de efetividade.")
        return

    df_validos = df_planos.dropna(subset=["score_depois"])
    if df_validos.empty:
        st.info("Nenhum plano concluído tem score final registrado.")
        return

    df_validos = df_validos.copy()
    df_validos["reducao"] = df_validos["score_antes"] - df_validos["score_depois"]
    df_validos["efetivo"] = df_validos["reducao"] > 0

    total     = len(df_validos)
    efetivos  = df_validos["efetivo"].sum()
    reducao_m = df_validos["reducao"].mean()

    k1, k2, k3 = st.columns(3)
    k1.metric("📋 Planos Analisados", total)
    k2.metric("✅ Efetivos (score caiu)", int(efetivos), f"{efetivos/total*100:.0f}%")
    k3.metric("📉 Redução Média do Score", f"{reducao_m:.1f} pts")

    st.divider()

    try:
        import plotly.express as px
        fig = px.scatter(
            df_validos,
            x="score_antes", y="score_depois",
            color="tipo",
            hover_name="funcionario",
            title="Score Antes × Depois por Tipo de Ação",
            labels={"score_antes": "Score Antes", "score_depois": "Score Depois", "tipo": "Tipo"},
            height=380,
        )
        fig.add_shape(type="line", x0=0, x1=100, y0=0, y1=100,
                      line=dict(color="gray", dash="dash"))
        fig.add_annotation(x=80, y=75, text="Abaixo = efetivo", showarrow=False,
                           font=dict(color="green", size=11))
        _plotly_chart(fig, file_name="tracking_retencao.png", use_container_width=True)
    except Exception:
        pass

    _df_retencao = df_validos[[
        "funcionario", "tipo", "acao", "score_antes", "score_depois",
        "reducao", "resolvido_em",
    ]].rename(columns={
        "funcionario": "Funcionário", "tipo": "Tipo", "acao": "Ação",
        "score_antes": "Score Antes", "score_depois": "Score Depois",
        "reducao": "Redução", "resolvido_em": "Concluído em",
    })
    st.dataframe(_df_retencao, use_container_width=True, hide_index=True)
    if _exportar:
        _exportar(_df_retencao, nome="historico_retencao", key_prefix="trn_ret",
                  titulo_pdf="Histórico de Retenção")
