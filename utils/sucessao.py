# -*- coding: utf-8 -*-
"""
utils/sucessao.py
==================
Planejamento de sucessão — tabela de substitutos por cargo crítico.
Persiste em tabela `plano_sucessao` (criada pela migração 4.0).
"""
from __future__ import annotations

import logging
from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

_DDL = """
CREATE TABLE IF NOT EXISTS plano_sucessao (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    cargo_critico   TEXT NOT NULL,
    titular         TEXT NOT NULL,
    substituto      TEXT NOT NULL,
    prontidao       TEXT NOT NULL DEFAULT 'pronto_12m',
    observacoes     TEXT DEFAULT '',
    registrado_por  TEXT DEFAULT '',
    criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE(cargo_critico, titular, substituto)
);
"""

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

_PRONTIDAO = {
    "pronto_imediato": "✅ Pronto imediato",
    "pronto_12m": "🕐 Pronto em 12 meses",
    "pronto_24m": "🕑 Pronto em 24 meses",
    "em_desenvolvimento": "📚 Em desenvolvimento",
}


def _garantir_tabela() -> None:
    try:
        with get_connection() as conn:
            conn.executescript(_DDL)
    except Exception as e:
        logger.error("sucessao._garantir_tabela: %s", e)


def listar_plano() -> pd.DataFrame:
    _garantir_tabela()
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT * FROM plano_sucessao ORDER BY cargo_critico, prontidao",
                conn,
            )
    except Exception:
        return pd.DataFrame()


def salvar_entrada(cargo_critico: str, titular: str, substituto: str,
                   prontidao: str, observacoes: str, usuario: str) -> bool:
    _garantir_tabela()
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO plano_sucessao
                   (cargo_critico, titular, substituto, prontidao, observacoes, registrado_por)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (cargo_critico, titular, substituto, prontidao, observacoes, usuario),
            )
        return True
    except Exception as e:
        logger.error("salvar_entrada: %s", e)
        return False


def remover_entrada(entry_id: int) -> bool:
    try:
        with get_connection() as conn:
            conn.execute("DELETE FROM plano_sucessao WHERE id = ?", (entry_id,))
        return True
    except Exception as e:
        logger.error("remover_entrada: %s", e)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_sucessao() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Planejamento de Sucessão",
        subtitulo="Mapeie substitutos para cargos críticos e acompanhe a prontidão de cada candidato.",
        icone="🏆",
    )

    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]
            cargos_db = [r[0] for r in conn.execute(
                "SELECT DISTINCT cargo FROM funcionarios WHERE status='Ativo' AND cargo IS NOT NULL ORDER BY cargo"
            ).fetchall()]
    except Exception:
        nomes, cargos_db = [], []

    tab_ver, tab_add = st.tabs(["📋 Plano de Sucessão", "➕ Adicionar Entrada"])

    with tab_ver:
        df = listar_plano()
        if df.empty:
            st.info("Nenhum plano de sucessão cadastrado ainda.")
        else:
            # Agrupar por cargo crítico
            for cargo in df["cargo_critico"].unique():
                sub = df[df["cargo_critico"] == cargo]
                st.markdown(f"#### 🎯 {cargo}")
                for _, r in sub.iterrows():
                    pront_label = _PRONTIDAO.get(r["prontidao"], r["prontidao"])
                    c1, c2, c3, c4 = st.columns([2, 2, 2, 1])
                    c1.markdown(f"**Titular:** {r['titular']}")
                    c2.markdown(f"**Substituto:** {r['substituto']}")
                    c3.markdown(f"**Prontidão:** {pront_label}")
                    if c4.button("🗑️", key=f"suc_del_{r['id']}",
                                 help="Remover esta entrada"):
                        st.session_state["_suc_del_pend"] = int(r["id"])
                        st.rerun()
                    if st.session_state.get("_suc_del_pend") == int(r["id"]):
                        st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
                        _conf_suc = st.checkbox("Confirmar remoção desta entrada", key=f"suc_del_conf_{r['id']}")
                        _b1, _b2 = st.columns(2)
                        if _b1.button("🗑️ Remover", key=f"suc_del_ok_{r['id']}", type="secondary",
                                      disabled=not _conf_suc):
                            remover_entrada(int(r["id"]))
                            st.session_state.pop("_suc_del_pend", None)
                            st.rerun()
                        if _b2.button("Cancelar", key=f"suc_del_cancel_{r['id']}"):
                            st.session_state.pop("_suc_del_pend", None)
                            st.rerun()
                    if r.get("observacoes"):
                        st.caption(f"   {r['observacoes']}")
                st.divider()

            secao_editar_excluir(
                df, "plano_sucessao",
                rotulo=lambda r: f"{r['cargo_critico']} — titular {r['titular']} → substituto {r['substituto']}",
                campos=[
                    Campo("cargo_critico", "Cargo crítico", "opcoes", cargos_db, obrigatorio=True),
                    Campo("titular", "Titular", "opcoes", nomes),
                    Campo("substituto", "Substituto", "opcoes", nomes, obrigatorio=True),
                    Campo("prontidao", "Prontidão", "opcoes", list(_PRONTIDAO), rotulos=_PRONTIDAO),
                    Campo("observacoes", "Observações", "area"),
                ],
                key="suc", permitir_excluir=False,  # remover já fica no 🗑️ de cada linha
                titulo="✏️ Corrigir uma entrada",
            )

    with tab_add:
        st.markdown("### Cadastrar Substituto")
        cargo_input = st.selectbox("Cargo crítico", cargos_db, key="suc_cargo")
        c1, c2 = st.columns(2)
        with c1:
            titular = st.selectbox("Titular atual", nomes, key="suc_titular")
        with c2:
            substituto = st.selectbox("Substituto / Sucessor", nomes, key="suc_substituto")
        prontidao = st.selectbox(
            "Prontidão do substituto",
            list(_PRONTIDAO.keys()),
            format_func=lambda k: _PRONTIDAO[k],
            key="suc_prontidao",
        )
        obs = st.text_area("Observações / plano de desenvolvimento", height=80, key="suc_obs")

        if st.button("✅ Salvar Entrada", type="primary", key="suc_salvar"):
            if titular == substituto:
                st.error("Titular e substituto não podem ser a mesma pessoa.")
            else:
                try:
                    from utils.auth import usuario_logado
                    _user = usuario_logado() or "sistema"
                except Exception:
                    _user = "sistema"
                ok = salvar_entrada(cargo_input, titular, substituto, prontidao, obs, _user)
                if ok:
                    st.success("✅ Entrada salva no plano de sucessão.")
                    st.rerun()
                else:
                    st.error("❌ Falha ao salvar. Verifique os logs.")
