# -*- coding: utf-8 -*-
"""
utils/pdi.py
============
PDI — Plano de Desenvolvimento Individual.
Vinculado à avaliação de desempenho. Persiste em `pdi` e `pdi_acoes`.
"""
from __future__ import annotations

import json
import logging
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

_DDL = """
CREATE TABLE IF NOT EXISTS pdi (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    funcionario     TEXT NOT NULL,
    ciclo           TEXT NOT NULL DEFAULT '',
    objetivo_geral  TEXT NOT NULL,
    prazo           TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'em_andamento',
    gestor          TEXT DEFAULT '',
    criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS pdi_acoes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    pdi_id      INTEGER NOT NULL REFERENCES pdi(id),
    descricao   TEXT NOT NULL,
    responsavel TEXT DEFAULT '',
    prazo       TEXT DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pendente',
    criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
"""

_STATUS_PDI   = ["em_andamento", "concluido", "cancelado", "suspenso"]
_STATUS_ACAO  = ["pendente", "em_andamento", "concluida", "cancelada"]
_STATUS_EMOJI = {"pendente": "⏳", "em_andamento": "🔄",
                 "concluida": "✅", "cancelada": "❌",
                 "em_andamento_pdi": "📋", "concluido": "🏆", "suspenso": "⏸️"}


def _garantir_tabelas() -> None:
    try:
        with get_connection() as conn:
            conn.executescript(_DDL)
    except Exception as e:
        logger.error("pdi._garantir_tabelas: %s", e)


def listar_pdis(funcionario: Optional[str] = None) -> pd.DataFrame:
    _garantir_tabelas()
    try:
        with get_connection() as conn:
            sql = "SELECT * FROM pdi"
            params: list = []
            if funcionario:
                sql += " WHERE funcionario = ?"
                params.append(funcionario)
            sql += " ORDER BY criado_em DESC"
            return pd.read_sql(sql, conn, params=params)
    except Exception:
        return pd.DataFrame()


def listar_acoes(pdi_id: int) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT * FROM pdi_acoes WHERE pdi_id = ? ORDER BY prazo",
                conn, params=(pdi_id,),
            )
    except Exception:
        return pd.DataFrame()


def criar_pdi(funcionario: str, objetivo: str, prazo: str,
              ciclo: str, gestor: str) -> int:
    _garantir_tabelas()
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO pdi (funcionario, ciclo, objetivo_geral, prazo, gestor) VALUES (?,?,?,?,?)",
                (funcionario, ciclo, objetivo, prazo, gestor),
            )
            return cur.lastrowid or 0
    except Exception as e:
        logger.error("criar_pdi: %s", e)
        return 0


def adicionar_acao(pdi_id: int, descricao: str, responsavel: str, prazo: str) -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO pdi_acoes (pdi_id, descricao, responsavel, prazo) VALUES (?,?,?,?)",
                (pdi_id, descricao, responsavel, prazo),
            )
        return True
    except Exception as e:
        logger.error("adicionar_acao: %s", e)
        return False


def atualizar_status_acao(acao_id: int, novo_status: str) -> bool:
    try:
        with get_connection() as conn:
            conn.execute("UPDATE pdi_acoes SET status = ? WHERE id = ?", (novo_status, acao_id))
        return True
    except Exception:
        return False


def atualizar_status_pdi(pdi_id: int, novo_status: str) -> bool:
    try:
        with get_connection() as conn:
            conn.execute("UPDATE pdi SET status = ? WHERE id = ?", (novo_status, pdi_id))
        return True
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_pdi() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "PDI — Plano de Desenvolvimento Individual",
        subtitulo="Crie e acompanhe o PDI de cada colaborador com ações, responsáveis e prazos.",
        icone="📚",
    )

    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]
    except Exception:
        nomes = []

    tab_listar, tab_novo, tab_acoes = st.tabs(["📋 PDIs Ativos", "➕ Novo PDI", "⚙️ Ações"])

    with tab_listar:
        func_filtro = st.selectbox("Filtrar por funcionário", ["Todos"] + nomes, key="pdi_filtro")
        df_pdis = listar_pdis(func_filtro if func_filtro != "Todos" else None)

        if df_pdis.empty:
            st.info("Nenhum PDI cadastrado.")
        else:
            for _, p in df_pdis.iterrows():
                emoji = _STATUS_EMOJI.get(p["status"], "📋")
                with st.expander(f"{emoji} {p['funcionario']} — {p['objetivo_geral'][:60]}", expanded=False):
                    col1, col2, col3 = st.columns(3)
                    col1.markdown(f"**Ciclo:** {p.get('ciclo','—')}")
                    col2.markdown(f"**Prazo:** {p.get('prazo','—')}")
                    col3.markdown(f"**Gestor:** {p.get('gestor','—')}")

                    df_ac = listar_acoes(int(p["id"]))
                    if not df_ac.empty:
                        st.markdown("**Ações:**")
                        for _, a in df_ac.iterrows():
                            emo = _STATUS_EMOJI.get(a["status"], "⏳")
                            c1, c2, c3 = st.columns([4, 2, 2])
                            c1.markdown(f"{emo} {a['descricao']}")
                            c2.markdown(f"📅 {a.get('prazo','—')}")
                            novo_st = c3.selectbox(
                                "Status", _STATUS_ACAO,
                                index=_STATUS_ACAO.index(a["status"]) if a["status"] in _STATUS_ACAO else 0,
                                key=f"pdi_ac_st_{a['id']}",
                                label_visibility="collapsed",
                            )
                            if novo_st != a["status"]:
                                atualizar_status_acao(int(a["id"]), novo_st)
                                st.rerun()

                    novo_st_pdi = st.selectbox(
                        "Status do PDI", _STATUS_PDI,
                        index=_STATUS_PDI.index(p["status"]) if p["status"] in _STATUS_PDI else 0,
                        key=f"pdi_st_{p['id']}",
                    )
                    if novo_st_pdi != p["status"]:
                        atualizar_status_pdi(int(p["id"]), novo_st_pdi)
                        st.rerun()

    with tab_novo:
        st.markdown("### Criar Novo PDI")
        c1, c2 = st.columns(2)
        with c1:
            func = st.selectbox("Funcionário", nomes, key="pdi_n_func")
        with c2:
            gestor = st.selectbox("Gestor responsável", [""] + nomes, key="pdi_n_gestor")
        objetivo = st.text_area("Objetivo geral do PDI", height=80, key="pdi_n_obj")
        ciclo    = st.text_input("Ciclo / referência", placeholder="2026-1", key="pdi_n_ciclo")
        _prazo = st.date_input("Prazo final", value=None, format="DD/MM/YYYY", key="pdi_n_prazo")
        prazo = _prazo.isoformat() if _prazo else ""

        if st.button("✅ Criar PDI", type="primary", key="pdi_n_criar"):
            if not func or not objetivo:
                st.error("Informe o funcionário e o objetivo.")
            else:
                pid = criar_pdi(func, objetivo, prazo, ciclo, gestor)
                if pid:
                    st.success(f"✅ PDI criado (ID {pid}).")
                    st.session_state["_pdi_id_novo"] = pid
                    st.rerun()
                else:
                    st.error("❌ Falha ao criar PDI.")

    with tab_acoes:
        df_todos = listar_pdis()
        if df_todos.empty:
            st.info("Nenhum PDI para adicionar ações.")
        else:
            opts = {f"#{p['id']} {p['funcionario']} — {p['objetivo_geral'][:40]}": p["id"]
                    for _, p in df_todos.iterrows()}
            sel = st.selectbox("PDI", list(opts.keys()), key="pdi_ac_sel")
            pdi_id = int(opts[sel])
            try:
                try:
                    from utils.pdf_documentos import gerar_pdf_pdi
                except ImportError:
                    from pdf_documentos import gerar_pdf_pdi
                _pdi = df_todos[df_todos["id"] == pdi_id].iloc[0].to_dict()
                _pdf_pdi = gerar_pdf_pdi(_pdi, listar_acoes(pdi_id).to_dict("records"))
                st.download_button("📄 Baixar este PDI (PDF)", mime="application/pdf", key=f"pdi_pdf_{pdi_id}",
                                   data=_pdf_pdi,
                                   file_name=f"PDI_{_pdi['funcionario'].replace(' ', '_')}.pdf")
                botao_imprimir_pdf(_pdf_pdi)
            except Exception as e:
                logger.warning("pdi: PDF — %s", e)
                st.caption("⚠️ Não foi possível gerar o PDF do PDI.")

            st.markdown("### Adicionar Ação ao PDI")
            desc  = st.text_input("Descrição da ação", key="pdi_ac_desc")
            c1, c2 = st.columns(2)
            with c1:
                resp  = st.selectbox("Responsável", [""] + nomes, key="pdi_ac_resp")
            with c2:
                _prazo_ac = st.date_input("Prazo", value=None, format="DD/MM/YYYY", key="pdi_ac_prazo")
                prazo_ac = _prazo_ac.isoformat() if _prazo_ac else ""

            if st.button("➕ Adicionar Ação", key="pdi_ac_add"):
                if not desc:
                    st.error("Informe a descrição da ação.")
                else:
                    ok = adicionar_acao(pdi_id, desc, resp, prazo_ac)
                    if ok:
                        st.success("✅ Ação adicionada.")
                        st.rerun()

            secao_editar_excluir(
                listar_acoes(pdi_id), "pdi_acoes",
                rotulo=lambda r: f"{_STATUS_EMOJI.get(r['status'], '⏳')} {r['descricao'][:60]} — prazo {r['prazo'] or '—'}",
                campos=[
                    Campo("descricao", "Descrição da ação", obrigatorio=True),
                    Campo("responsavel", "Responsável", "opcoes", [""] + nomes),
                    Campo("prazo", "Prazo", "data"),
                    Campo("status", "Status", "opcoes", _STATUS_ACAO),
                ],
                key=f"pdi_acao_{pdi_id}", titulo="✏️ Corrigir ou excluir uma ação deste PDI",
            )
            secao_editar_excluir(
                df_todos[df_todos["id"] == pdi_id], "pdi",
                rotulo=lambda r: f"#{r['id']} {r['funcionario']} — {r['objetivo_geral'][:50]}",
                campos=[
                    Campo("objetivo_geral", "Objetivo geral", "area", obrigatorio=True),
                    Campo("ciclo", "Ciclo / referência"), Campo("prazo", "Prazo final", "data"),
                    Campo("gestor", "Gestor responsável", "opcoes", [""] + nomes),
                    Campo("status", "Status", "opcoes", _STATUS_PDI),
                ],
                key=f"pdi_{pdi_id}", dependentes=[("pdi_acoes", "pdi_id")],
                titulo="✏️ Corrigir ou excluir este PDI (com as ações)",
            )
