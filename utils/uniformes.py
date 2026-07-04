# -*- coding: utf-8 -*-
"""
utils/uniformes.py
===================
Gestão de uniformes por funcionário — Sistema Kitagawa.

Controle de entrega, renovação e estoque de uniformes (NR31 §15.1).
Estrutura análoga ao módulo EPI.

Tabelas:
    catalogo_uniformes  — catálogo de peças disponíveis
    entrega_uniforme    — histórico de entrega por funcionário
"""
from __future__ import annotations

import io
import logging
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.download_utils import exibir_erro as _exibir_erro, download_button as _dl_btn
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
    _dl_btn = st.download_button

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

logger = logging.getLogger(__name__)

TIPOS_UNIFORME = [
    "Camisa / Camiseta",
    "Calça / Bermuda",
    "Bota / Sapato",
    "Boné / Chapéu",
    "Macacão / Avental",
    "Colete",
    "Jaqueta / Casaco",
    "Meias",
    "Outros",
]

TAMANHOS = ["PP", "P", "M", "G", "GG", "XGG", "34", "36", "38", "40", "42", "44", "46", "Único"]

DIAS_ALERTA_RENOVACAO = 30
VIDA_UTIL_PADRAO_MESES = 6


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _criar_tabelas() -> None:
    """Cria tabelas de uniformes. Idempotente."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS catalogo_uniformes (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                nome            TEXT    NOT NULL,
                tipo            TEXT    NOT NULL DEFAULT 'Outros',
                descricao       TEXT    DEFAULT '',
                estoque         INTEGER DEFAULT 0,
                estoque_minimo  INTEGER DEFAULT 2,
                vida_util_meses INTEGER DEFAULT 6,
                ativo           INTEGER DEFAULT 1,
                created_at      TEXT    DEFAULT (datetime('now','localtime')),
                updated_at      TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS entrega_uniforme (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario     TEXT    NOT NULL,
                uniforme_id     INTEGER NOT NULL,
                tamanho         TEXT    DEFAULT '',
                quantidade      INTEGER DEFAULT 1,
                data_entrega    TEXT    NOT NULL,
                data_renovacao  TEXT    DEFAULT '',
                responsavel     TEXT    DEFAULT '',
                observacao      TEXT    DEFAULT '',
                devolvido       INTEGER DEFAULT 0,
                data_devolucao  TEXT    DEFAULT '',
                created_at      TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_entrega_unif_func ON entrega_uniforme(funcionario)"
        )


def _fmt(d: str) -> str:
    """ISO → dd/mm/aaaa."""
    if not d:
        return "—"
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return d


def _renovacao(data_entrega: str, vida_util_meses: int) -> str:
    """Calcula data de renovação a partir da entrega e vida útil."""
    if not data_entrega or vida_util_meses <= 0:
        return ""
    try:
        dt = datetime.strptime(data_entrega[:10], "%Y-%m-%d").date()
        from dateutil.relativedelta import relativedelta
        return str(dt + relativedelta(months=vida_util_meses))
    except Exception:
        # fallback sem dateutil
        try:
            dt = datetime.strptime(data_entrega[:10], "%Y-%m-%d").date()
            dias = vida_util_meses * 30
            return str(dt + timedelta(days=dias))
        except Exception:
            return ""


def _df_to_excel(df: pd.DataFrame, sheet: str = "Uniformes") -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name=sheet)
        try:
            from utils.excel_helpers import banner_logo_topo
        except ImportError:
            from excel_helpers import banner_logo_topo
        banner_logo_topo(w.sheets[sheet], f"{sheet.upper()} — KITAGAWA", len(df.columns))
    return buf.getvalue()


def _listar_uniformes_ativos() -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql(
            "SELECT id, nome, tipo, estoque, estoque_minimo, vida_util_meses "
            "FROM catalogo_uniformes WHERE ativo=1 ORDER BY tipo, nome",
            conn,
        )


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÕES DE UI
# ─────────────────────────────────────────────────────────────────────────────

def _secao_catalogo() -> None:
    st.subheader("👕 Catálogo de Uniformes")
    st.caption("Cadastre peças disponíveis e defina estoque mínimo e vida útil.")

    with st.expander("➕ Cadastrar nova peça", expanded=False):
        with st.form("form_novo_uniforme", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                nome_unif = st.text_input("🏷️ Nome / Descrição *", max_chars=100,
                                          placeholder="Ex: Camisa polo azul manga curta")
                tipo_unif = st.selectbox("📂 Tipo", TIPOS_UNIFORME)
                estoque   = st.number_input("📦 Estoque inicial", min_value=0, value=0, step=1)
            with c2:
                descricao     = st.text_area("📝 Observação", max_chars=200, height=80)
                estoque_min   = st.number_input("⚠️ Estoque mínimo", min_value=0, value=2, step=1)
                vida_util     = st.number_input("⏳ Vida útil (meses)", min_value=0, value=VIDA_UTIL_PADRAO_MESES,
                                                step=1, help="0 = sem prazo de renovação")
            if st.form_submit_button("💾 Cadastrar", type="primary", use_container_width=True):
                if not nome_unif.strip():
                    st.error("❌ Nome obrigatório.")
                else:
                    try:
                        with get_connection() as conn:
                            conn.execute(
                                "INSERT INTO catalogo_uniformes "
                                "(nome, tipo, descricao, estoque, estoque_minimo, vida_util_meses) "
                                "VALUES (?,?,?,?,?,?)",
                                (nome_unif.strip(), tipo_unif, descricao.strip(),
                                 estoque, estoque_min, vida_util),
                            )
                        if _audit:
                            try:
                                _audit.registrar_criacao("catalogo_uniformes", 0, {"nome": nome_unif.strip(), "tipo": tipo_unif, "estoque": estoque})
                            except Exception:
                                pass
                        st.success(f"✅ **{nome_unif}** cadastrado.")
                        st.rerun()
                    except Exception as e:
                        _exibir_erro(e, "cadastrar uniforme")

    st.divider()
    try:
        df = _listar_uniformes_ativos()
    except Exception as e:
        _exibir_erro(e, "listar uniformes")
        return

    if df.empty:
        st.info("Nenhum uniforme cadastrado. Use o formulário acima.")
        return

    # Métricas
    c1, c2, c3 = st.columns(3)
    c1.metric("Peças cadastradas", len(df))
    c2.metric("Estoque total (un.)", int(df["estoque"].sum()))
    criticos = df[df["estoque"] < df["estoque_minimo"]]
    c3.metric("Estoque abaixo do mínimo", len(criticos),
              delta=len(criticos) if len(criticos) else None,
              delta_color="inverse" if len(criticos) else "off")

    st.dataframe(
        df.rename(columns={
            "nome": "Uniforme", "tipo": "Tipo",
            "estoque": "Estoque", "estoque_minimo": "Mínimo",
            "vida_util_meses": "Vida útil (m)",
        }).drop(columns=["id"]),
        use_container_width=True, hide_index=True,
    )

    # Edição rápida de estoque
    if not df.empty:
        st.divider()
        st.markdown("**✏️ Atualizar estoque**")
        opts = {f"{r['nome']} ({r['tipo']})": r["id"] for _, r in df.iterrows()}
        sel  = st.selectbox("Selecione", list(opts.keys()), key="cat_unif_sel")
        row  = df[df["id"] == opts[sel]].iloc[0]
        nc1, nc2 = st.columns(2)
        novo_est  = nc1.number_input("Novo estoque", min_value=0, value=int(row["estoque"]), key="unif_est_novo")
        novo_min  = nc2.number_input("Novo mínimo",  min_value=0, value=int(row["estoque_minimo"]), key="unif_min_novo")
        if st.button("💾 Salvar", key="unif_salvar_est"):
            try:
                with get_connection() as conn:
                    conn.execute(
                        "UPDATE catalogo_uniformes SET estoque=?, estoque_minimo=?, "
                        "updated_at=datetime('now','localtime') WHERE id=?",
                        (novo_est, novo_min, opts[sel]),
                    )
                st.success("✅ Atualizado.")
                st.rerun()
            except Exception as e:
                _exibir_erro(e, "atualizar uniforme")


def _secao_entrega() -> None:
    st.subheader("📋 Registrar Entrega")

    funcionarios = listar_nomes_funcionarios_ativos()
    df_unif      = _listar_uniformes_ativos()

    if not funcionarios:
        st.warning("Nenhum funcionário ativo.")
        return
    if df_unif.empty:
        st.warning("Nenhum uniforme no catálogo. Cadastre em **Catálogo** primeiro.")
        return

    unif_opts = {
        f"{r['nome']} ({r['tipo']}) — estoque: {r['estoque']}": r["id"]
        for _, r in df_unif.iterrows()
    }

    with st.form("form_entrega_unif", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            func_sel    = st.selectbox("👤 Funcionário *", funcionarios)
            unif_sel_k  = st.selectbox("👕 Uniforme *", list(unif_opts.keys()))
            tamanho     = st.selectbox("📏 Tamanho", TAMANHOS)
            quantidade  = st.number_input("📦 Quantidade", min_value=1, value=1, step=1)
        with c2:
            data_ent    = st.date_input("📅 Data de Entrega", value=date.today(), format="DD/MM/YYYY")
            responsavel = st.text_input("👔 Responsável", max_chars=100)
            observacao  = st.text_area("💬 Observação", max_chars=200, height=80)
        submitted = st.form_submit_button("💾 Registrar Entrega", type="primary", use_container_width=True)

    if submitted:
        unif_id  = unif_opts[unif_sel_k]
        unif_row = df_unif[df_unif["id"] == unif_id].iloc[0]
        if int(unif_row["estoque"]) < quantidade:
            st.error(f"❌ Estoque insuficiente (disponível: {int(unif_row['estoque'])}).")
            return
        vida_util = int(unif_row["vida_util_meses"])
        dt_renov  = _renovacao(str(data_ent), vida_util) if vida_util > 0 else ""
        try:
            with get_connection() as conn:
                conn.execute(
                    "INSERT INTO entrega_uniforme "
                    "(funcionario, uniforme_id, tamanho, quantidade, data_entrega, "
                    "data_renovacao, responsavel, observacao) VALUES (?,?,?,?,?,?,?,?)",
                    (func_sel, unif_id, tamanho, quantidade, str(data_ent),
                     dt_renov, responsavel.strip(), observacao.strip()),
                )
                conn.execute(
                    "UPDATE catalogo_uniformes SET estoque=MAX(0, estoque-?), "
                    "updated_at=datetime('now','localtime') WHERE id=?",
                    (quantidade, unif_id),
                )
            if _audit:
                try:
                    _audit.registrar_criacao("entrega_uniforme", 0, {"funcionario": func_sel, "uniforme_id": unif_id, "quantidade": quantidade, "data_entrega": str(data_ent)})
                except Exception:
                    pass
            renovacao_info = f" (renovar em {_fmt(dt_renov)})" if dt_renov else ""
            st.success(
                f"✅ **{int(quantidade)}x {unif_row['nome']}** entregue a **{func_sel}**"
                f"{renovacao_info}."
            )
            st.rerun()
        except Exception as e:
            _exibir_erro(e, "registrar entrega de uniforme")


def _secao_ficha() -> None:
    st.subheader("👤 Ficha por Funcionário")

    funcionarios = listar_nomes_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo.")
        return

    func_sel = st.selectbox("👤 Selecione o funcionário", funcionarios, key="ficha_unif_func")

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT u.nome as uniforme, u.tipo, e.tamanho, e.quantidade,
                       e.data_entrega, e.data_renovacao, e.responsavel, e.observacao,
                       e.devolvido, e.data_devolucao, e.id
                FROM entrega_uniforme e
                JOIN catalogo_uniformes u ON u.id = e.uniforme_id
                WHERE e.funcionario = ? AND e.devolvido = 0
                ORDER BY e.data_entrega DESC
                """,
                conn, params=[func_sel],
            )
    except Exception as e:
        _exibir_erro(e, "buscar ficha")
        return

    if df.empty:
        st.info(f"Nenhum uniforme registrado para **{func_sel}**.")
    else:
        hoje = date.today()

        def _status_renov(v: str) -> str:
            if not v:
                return "—"
            try:
                dt = datetime.strptime(v[:10], "%Y-%m-%d").date()
                dias = (dt - hoje).days
                if dias < 0:
                    return f"⛔ Vencido ({_fmt(v)})"
                elif dias <= DIAS_ALERTA_RENOVACAO:
                    return f"⚠️ Renova em {dias}d ({_fmt(v)})"
                return f"✅ {_fmt(v)}"
            except Exception:
                return v

        df_show = df.copy()
        df_show["Entrega"]   = df_show["data_entrega"].apply(_fmt)
        df_show["Renovação"] = df_show["data_renovacao"].apply(_status_renov)

        st.dataframe(
            df_show[["uniforme","tipo","tamanho","quantidade","Entrega","Renovação","responsavel"]].rename(
                columns={"uniforme":"Uniforme","tipo":"Tipo","tamanho":"Tam.",
                         "quantidade":"Qtd.","responsavel":"Responsável"}
            ),
            use_container_width=True, hide_index=True,
        )

        # Devolução
        st.divider()
        st.markdown("**↩️ Registrar Devolução**")
        dev_opts = {
            f"{r['uniforme']} — tam. {r['tamanho'] or '—'} — entregue em {_fmt(r['data_entrega'])}": r["id"]
            for _, r in df.iterrows()
        }
        sel_dev = st.selectbox("Item", list(dev_opts.keys()), key="unif_dev_sel")
        mot_dev = st.text_input("Motivo", max_chars=200, key="unif_dev_mot")
        if st.button("↩️ Confirmar Devolução", key="unif_dev_btn"):
            reg_id = dev_opts[sel_dev]
            try:
                with get_connection() as conn:
                    reg = conn.execute(
                        "SELECT uniforme_id, quantidade FROM entrega_uniforme WHERE id=?", (reg_id,)
                    ).fetchone()
                    if reg:
                        conn.execute(
                            "UPDATE entrega_uniforme SET devolvido=1, data_devolucao=?, "
                            "observacao=COALESCE(observacao,'') || ' | Dev.: ' || ? WHERE id=?",
                            (str(hoje), mot_dev.strip(), reg_id),
                        )
                        conn.execute(
                            "UPDATE catalogo_uniformes SET estoque=estoque+?, "
                            "updated_at=datetime('now','localtime') WHERE id=?",
                            (reg[1], reg[0]),
                        )
                if _audit:
                    try:
                        _audit.registrar_edicao("entrega_uniforme", reg_id, {"devolvido": 0}, {"devolvido": 1, "data_devolucao": str(hoje)})
                    except Exception:
                        pass
                st.success("✅ Devolução registrada.")
                st.rerun()
            except Exception as e:
                _exibir_erro(e, "registrar devolução")

    # Export
    _dl_btn(
        "📊 Exportar Excel",
        data=_df_to_excel(df, "Uniformes"),
        file_name=f"uniformes_{func_sel.replace(' ','_')}_{date.today()}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def _secao_alertas() -> None:
    st.subheader("⚠️ Alertas de Renovação")

    hoje   = date.today()
    limite = hoje + timedelta(days=DIAS_ALERTA_RENOVACAO)

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT e.funcionario, u.nome as uniforme, u.tipo,
                       e.tamanho, e.data_entrega, e.data_renovacao
                FROM entrega_uniforme e
                JOIN catalogo_uniformes u ON u.id = e.uniforme_id
                WHERE e.devolvido = 0 AND e.data_renovacao != ''
                ORDER BY e.data_renovacao
                """,
                conn,
            )
            df_est = pd.read_sql(
                "SELECT nome, tipo, estoque, estoque_minimo FROM catalogo_uniformes WHERE ativo=1",
                conn,
            )
    except Exception as e:
        _exibir_erro(e, "alertas de uniforme")
        return

    # Renovações
    st.markdown("### ⏳ Renovações de Uniformes")
    if df.empty:
        st.info("Nenhum registro com data de renovação.")
    else:
        def _clf(v: str):
            try:
                dt = datetime.strptime(v[:10], "%Y-%m-%d").date()
                dias = (dt - hoje).days
                if dias < 0:
                    return "⛔ Vencido"
                elif dt <= limite:
                    return f"⚠️ {dias}d"
                return "✅ OK"
            except Exception:
                return "—"

        df["Status"]   = df["data_renovacao"].apply(_clf)
        df["Renovação"] = df["data_renovacao"].apply(_fmt)
        df["Entrega"]   = df["data_entrega"].apply(_fmt)

        criticos = df[~df["Status"].str.startswith("✅")]
        c1, c2 = st.columns(2)
        c1.metric("Vencidos/Próximos", len(criticos),
                  delta=len(criticos) if len(criticos) else None,
                  delta_color="inverse" if len(criticos) else "off")
        c2.metric("Em dia", len(df) - len(criticos))

        if not criticos.empty:
            st.warning("**Renovações pendentes:**")
            st.dataframe(
                criticos[["funcionario","uniforme","tamanho","Entrega","Renovação","Status"]].rename(
                    columns={"funcionario":"Funcionário","uniforme":"Uniforme","tamanho":"Tam."}
                ),
                use_container_width=True, hide_index=True,
            )
        else:
            st.success("✅ Todos os uniformes dentro do prazo de renovação.")

    # Estoque crítico
    st.divider()
    st.markdown("### 📦 Estoque")
    if not df_est.empty:
        df_est["estoque"]        = pd.to_numeric(df_est["estoque"], errors="coerce").fillna(0).astype(int)
        df_est["estoque_minimo"] = pd.to_numeric(df_est["estoque_minimo"], errors="coerce").fillna(0).astype(int)
        df_critico = df_est[df_est["estoque"] < df_est["estoque_minimo"]]
        if df_critico.empty:
            st.success("✅ Todos os estoques acima do mínimo.")
        else:
            st.warning("**Estoque abaixo do mínimo:**")
            st.dataframe(
                df_critico.rename(columns={"nome":"Uniforme","tipo":"Tipo",
                                           "estoque":"Estoque","estoque_minimo":"Mínimo"}),
                use_container_width=True, hide_index=True,
            )


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_uniformes() -> None:
    """Aba de Gestão de Uniformes. Chamada pelo app.py."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    _criar_tabelas()

    cabecalho_pagina(
        "Gestão de Uniformes",
        subtitulo="Controle de entrega, renovação e estoque de uniformes (NR31 §15.1).",
        icone="👕",
    )

    tab1, tab2, tab3, tab4 = st.tabs([
        "👕 Catálogo",
        "📋 Registrar Entrega",
        "👤 Ficha por Funcionário",
        "⚠️ Alertas",
    ])

    with tab1:
        _secao_catalogo()
    with tab2:
        _secao_entrega()
    with tab3:
        _secao_ficha()
    with tab4:
        _secao_alertas()
