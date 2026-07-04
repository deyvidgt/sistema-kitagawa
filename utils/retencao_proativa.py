# -*- coding: utf-8 -*-
"""
utils/retencao_proativa.py
===========================
Análise de Retenção Proativa — Sistema Kitagawa.

Para cada funcionário com risco alto/crítico de turnover, permite criar ações
de retenção (conversa 1:1, PDI, reajuste, etc.) e rastrear se o score
melhorou após a intervenção.

Tabela: retencao_acoes
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)

TIPOS_ACAO: dict[str, str] = {
    "conversa_1a1":      "🗣️ Conversa individual (1:1)",
    "pdi":               "📋 Plano de Desenvolvimento Individual (PDI)",
    "reajuste_salarial": "💰 Proposta de reajuste salarial",
    "mudanca_funcao":    "🔄 Mudança de função/cargo",
    "plano_carreira":    "🚀 Apresentação de plano de carreira",
    "beneficio_adicional": "🎁 Benefício adicional",
    "reconhecimento":    "⭐ Reconhecimento público / prêmio",
    "outro":             "📝 Outro",
}

STATUS_ACAO: dict[str, str] = {
    "pendente":   "🟡 Pendente",
    "em_andamento": "🔵 Em andamento",
    "concluida":  "✅ Concluída",
    "cancelada":  "❌ Cancelada",
}


# ─────────────────────────────────────────────────────────────────────────────
# DB
# ─────────────────────────────────────────────────────────────────────────────

def _garantir_tabela() -> None:
    """Cria a tabela retencao_acoes se não existir (idempotente)."""
    sql = """
        CREATE TABLE IF NOT EXISTS retencao_acoes (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario   TEXT    NOT NULL,
            tipo_acao     TEXT    NOT NULL,
            descricao     TEXT    DEFAULT '',
            prazo         TEXT    DEFAULT '',
            status        TEXT    NOT NULL DEFAULT 'pendente',
            criado_por    TEXT    DEFAULT '',
            criado_em     TEXT    DEFAULT (datetime('now','localtime')),
            resolvido_em  TEXT    DEFAULT '',
            score_antes   REAL    DEFAULT 0,
            score_depois  REAL    DEFAULT 0,
            observacoes   TEXT    DEFAULT ''
        )
    """
    try:
        with get_connection() as conn:
            conn.execute(sql)
    except Exception as e:
        logger.error("retencao_proativa._garantir_tabela: %s", e)


def registrar_acao(dados: dict) -> int:
    _garantir_tabela()
    sql = """
        INSERT INTO retencao_acoes
            (funcionario, tipo_acao, descricao, prazo, status, criado_por, score_antes, observacoes)
        VALUES
            (:funcionario, :tipo_acao, :descricao, :prazo, :status, :criado_por, :score_antes, :observacoes)
    """
    try:
        with get_connection() as conn:
            cur = conn.execute(sql, dados)
            return cur.lastrowid
    except Exception as e:
        logger.error("retencao_proativa.registrar_acao: %s", e)
        return -1


def listar_acoes(funcionario: str = "", status: str = "") -> pd.DataFrame:
    _garantir_tabela()
    conds, params = ["1=1"], []
    if funcionario:
        conds.append("funcionario=?"); params.append(funcionario)
    if status:
        conds.append("status=?"); params.append(status)
    sql = f"""
        SELECT id, funcionario, tipo_acao, descricao, prazo, status,
               criado_por, criado_em, resolvido_em, score_antes, score_depois
        FROM retencao_acoes
        WHERE {' AND '.join(conds)}
        ORDER BY criado_em DESC
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("retencao_proativa.listar_acoes: %s", e)
        return pd.DataFrame()


def resolver_acao(acao_id: int, status: str, score_depois: float, obs: str = "") -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                "UPDATE retencao_acoes SET status=?, score_depois=?, resolvido_em=?, observacoes=? WHERE id=?",
                (status, score_depois, datetime.now().isoformat()[:19], obs, acao_id),
            )
        return True
    except Exception as e:
        logger.error("retencao_proativa.resolver_acao: %s", e)
        return False


def _acoes_pendentes_por_funcionario() -> dict[str, int]:
    """Retorna {nome: qtd_pendentes} para badge na tabela principal."""
    _garantir_tabela()
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT funcionario, COUNT(*) FROM retencao_acoes "
                "WHERE status IN ('pendente','em_andamento') GROUP BY funcionario"
            ).fetchall()
        return {r[0]: r[1] for r in rows}
    except Exception:
        return {}


# ─────────────────────────────────────────────────────────────────────────────
# UI
# ─────────────────────────────────────────────────────────────────────────────

def _tab_nova_acao(df_criticos: pd.DataFrame) -> None:
    """Formulário de nova ação de retenção para funcionários de alto risco."""
    if df_criticos.empty:
        st.success("✅ Nenhum funcionário com risco crítico ou alto no momento.")
        return

    nomes = df_criticos["nome"].tolist()
    usuario = st.session_state.get("usuario_logado", "Sistema")

    with st.form("ret_nova_acao"):
        c1, c2 = st.columns(2)
        func = c1.selectbox("Funcionário (alto/crítico risco) *", nomes, key="ret_func")
        tipo = c2.selectbox(
            "Tipo de Ação *",
            list(TIPOS_ACAO.keys()),
            format_func=lambda k: TIPOS_ACAO[k],
            key="ret_tipo",
        )
        descricao = st.text_area("Descrição / detalhe da ação", height=80, key="ret_desc")
        prazo = str(st.date_input("Prazo para conclusão", value=date.today(), key="ret_prazo"))
        obs = st.text_area("Observações internas", height=68, key="ret_obs")

        # Pré-preenche o score_antes do funcionário selecionado
        row = df_criticos[df_criticos["nome"] == func]
        score_antes = float(row["score_risco"].iloc[0]) if not row.empty else 0.0
        st.caption(f"Score atual do funcionário: **{score_antes:.0f}/100**")

        submitted = st.form_submit_button("💾 Registrar Ação", type="primary",
                                          use_container_width=True)
        if submitted:
            if not tipo:
                st.error("Selecione o tipo de ação.")
                return
            acao_id = registrar_acao({
                "funcionario": func,
                "tipo_acao": tipo,
                "descricao": descricao,
                "prazo": prazo,
                "status": "pendente",
                "criado_por": usuario,
                "score_antes": score_antes,
                "observacoes": obs,
            })
            if acao_id > 0:
                st.success(f"✅ Ação registrada! ID #{acao_id} — {TIPOS_ACAO[tipo]}")
                st.rerun()
            else:
                st.error("Erro ao registrar ação.")


def _tab_acompanhamento() -> None:
    """Lista ações abertas e permite atualizar status + registrar score_depois."""
    f1, f2 = st.columns(2)
    filt_func = f1.text_input("Filtrar por funcionário", key="ret_acomp_func")
    filt_status = f2.selectbox(
        "Status", ["", "pendente", "em_andamento", "concluida", "cancelada"],
        format_func=lambda x: STATUS_ACAO.get(x, "Todos") if x else "Todos",
        key="ret_acomp_status",
    )

    df = listar_acoes(filt_func, filt_status)
    if df.empty:
        st.info("Nenhuma ação de retenção registrada.")
        return

    df_exib = df.copy()
    df_exib["tipo_acao"] = df_exib["tipo_acao"].map(TIPOS_ACAO).fillna(df_exib["tipo_acao"])
    df_exib["status"]    = df_exib["status"].map(STATUS_ACAO).fillna(df_exib["status"])
    df_exib["delta_score"] = (df_exib["score_depois"] - df_exib["score_antes"]).round(1)

    df_exib.columns = [
        "ID", "Funcionário", "Ação", "Descrição", "Prazo", "Status",
        "Criado por", "Criado em", "Resolvido em", "Score Antes", "Score Depois", "Δ Score",
    ]
    st.dataframe(df_exib, use_container_width=True, hide_index=True)
    st.caption(f"{len(df)} ação(ões)")
    try:
        from utils.export_utils import botoes_exportar as _bex
    except ImportError:
        try:
            from export_utils import botoes_exportar as _bex
        except Exception:
            _bex = None
    if _bex is not None:
        _bex(df_exib, "retencao_proativa", key_prefix="ret_exp",
             titulo="Plano de Retenção Proativa")

    st.divider()
    sel_id = st.selectbox("Selecionar ação pelo ID", df["id"].tolist(), key="ret_sel_id")
    if not sel_id:
        return

    with st.expander("✏️ Atualizar status / registrar resultado"):
        row = df[df["id"] == sel_id].iloc[0]
        st.caption(f"**{TIPOS_ACAO.get(row['tipo_acao'], row['tipo_acao'])}** — "
                   f"{row['funcionario']} | Score antes: {row['score_antes']:.0f}")

        opts_status = list(STATUS_ACAO.keys())
        idx = opts_status.index(row["status"]) if row["status"] in opts_status else 0
        novo_status = st.selectbox("Novo status", opts_status,
                                   format_func=lambda x: STATUS_ACAO.get(x, x),
                                   index=idx, key="ret_novo_status")
        novo_score = st.number_input(
            "Score de risco APÓS a ação (0=ótimo, 100=crítico)",
            min_value=0.0, max_value=100.0,
            value=float(row["score_depois"]) if row["score_depois"] else float(row["score_antes"]),
            step=1.0, key="ret_novo_score",
        )
        nova_obs = st.text_area("Observações do resultado", height=68, key="ret_nova_obs")
        if st.button("💾 Salvar", key="ret_salvar_status"):
            if resolver_acao(sel_id, novo_status, novo_score, nova_obs):
                delta = novo_score - float(row["score_antes"])
                if delta < 0:
                    st.success(f"✅ Ação atualizada! Score melhorou {abs(delta):.0f} pontos. 🎉")
                elif delta > 0:
                    st.warning(f"⚠️ Ação atualizada. Score piorou {delta:.0f} pontos.")
                else:
                    st.success("✅ Ação atualizada.")
                st.rerun()
            else:
                st.error("Erro ao atualizar.")


def _tab_efetividade() -> None:
    """Painel de efetividade: quantas ações resultaram em melhora de score."""
    df = listar_acoes(status="concluida")
    if df.empty:
        st.info("Nenhuma ação concluída ainda. Complete ações para ver a efetividade.")
        return

    df = df.copy()
    df["delta"] = df["score_depois"] - df["score_antes"]

    melhoraram = (df["delta"] < -5).sum()
    neutras    = (df["delta"].abs() <= 5).sum()
    pioraram   = (df["delta"] > 5).sum()
    media_delta = df["delta"].mean()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Concluídas", len(df))
    k2.metric("✅ Score Melhorou", int(melhoraram))
    k3.metric("➡️ Neutras", int(neutras))
    k4.metric("📉 Média Δ Score", f"{media_delta:+.1f}")

    st.divider()
    try:
        import plotly.express as px
        fig = px.scatter(
            df, x="score_antes", y="score_depois", color="tipo_acao",
            hover_data=["funcionario"],
            title="Score Antes × Score Depois (ações concluídas)",
            labels={"score_antes": "Score Antes", "score_depois": "Score Depois"},
            height=350,
        )
        fig.add_shape(type="line", x0=0, y0=0, x1=100, y1=100,
                      line=dict(dash="dash", color="gray"), name="Sem mudança")
        st.plotly_chart(fig, use_container_width=True)
    except Exception:
        pass

    top_tipo = df.groupby("tipo_acao")["delta"].mean().sort_values()
    top_tipo.index = top_tipo.index.map(lambda k: TIPOS_ACAO.get(k, k))
    st.markdown("**Efetividade média por tipo de ação** (negativo = score caiu = bom)")
    st.dataframe(top_tipo.reset_index().rename(columns={"tipo_acao": "Tipo", "delta": "Δ Score Médio"}),
                 use_container_width=True, hide_index=True)


def secao_retencao_proativa(df_criticos: pd.DataFrame) -> None:
    """
    Renderiza a seção de retenção proativa dentro da aba de risco de turnover.
    df_criticos: DataFrame filtrado com score >= 50 (funcionários em risco).
    """
    st.markdown("### 🎯 Retenção Proativa")
    st.caption("Registre ações para funcionários em risco e acompanhe se o score melhora.")

    tab1, tab2, tab3 = st.tabs([
        "➕ Nova Ação", "📋 Acompanhamento", "📊 Efetividade",
    ])
    with tab1:
        _tab_nova_acao(df_criticos)
    with tab2:
        _tab_acompanhamento()
    with tab3:
        _tab_efetividade()


def aba_retencao_proativa() -> None:
    """Facade standalone — carrega df_criticos e chama secao_retencao_proativa."""
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina("🎯 Retenção Proativa", "Ações e tracking de funcionários em risco de turnover")
    try:
        from utils.turnover_risco import _coletar_features, calcular_score_risco
    except ImportError:
        from turnover_risco import _coletar_features, calcular_score_risco
    import streamlit as _st
    with _st.spinner("Calculando scores..."):
        df_raw = _coletar_features()
        df_todos = calcular_score_risco(df_raw) if not df_raw.empty else df_raw
    df_criticos = df_todos[df_todos["score_risco"] >= 50] if not df_todos.empty else df_todos
    if df_criticos.empty:
        _st.success("✅ Nenhum funcionário em risco crítico no momento.")
        return
    secao_retencao_proativa(df_criticos)
