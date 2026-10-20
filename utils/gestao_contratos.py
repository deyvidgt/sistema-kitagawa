# -*- coding: utf-8 -*-
"""
utils/gestao_contratos.py
==========================
Gestão de contratos — validade, renovação automática,
alertas 30/60/90 dias antes do vencimento.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
    try:
        from export_utils import botoes_exportar as _exportar
    except ImportError:
        _exportar = None

logger = logging.getLogger(__name__)

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

_DDL = """
CREATE TABLE IF NOT EXISTS contratos_rh (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    funcionario     TEXT NOT NULL,
    tipo            TEXT NOT NULL DEFAULT 'clt_experiencia',
    data_inicio     TEXT NOT NULL,
    data_fim        TEXT,
    valor_mensal    REAL DEFAULT 0,
    objeto          TEXT DEFAULT '',
    renovacao_auto  INTEGER DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'ativo',
    registrado_por  TEXT DEFAULT '',
    observacoes     TEXT DEFAULT '',
    criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_contratos_func ON contratos_rh (funcionario);
CREATE INDEX IF NOT EXISTS idx_contratos_venc ON contratos_rh (data_fim);
"""

_TIPOS = {
    "clt_experiencia":  "CLT — Experiência",
    "clt_determinado":  "CLT — Prazo Determinado",
    "clt_temporario":   "CLT — Temporário",
    "prestacao":        "Prestação de Serviços (PJ)",
    "estagio":          "Estágio",
    "aprendiz":         "Jovem Aprendiz",
}


def _garantir_tabela() -> None:
    try:
        with get_connection() as conn:
            conn.executescript(_DDL)
    except Exception as e:
        logger.error("gestao_contratos._garantir_tabela: %s", e)


def listar_contratos(apenas_ativos: bool = True) -> pd.DataFrame:
    _garantir_tabela()
    try:
        with get_connection() as conn:
            sql = "SELECT * FROM contratos_rh"
            if apenas_ativos:
                sql += " WHERE status = 'ativo'"
            sql += " ORDER BY data_fim ASC"
            df = pd.read_sql(sql, conn)
    except Exception:
        return pd.DataFrame()

    if df.empty:
        return df

    hoje = date.today()
    def _dias_para_vencer(dt_str) -> Optional[int]:
        try:
            return (date.fromisoformat(str(dt_str)[:10]) - hoje).days
        except Exception:
            return None

    df["dias_vencer"] = df["data_fim"].apply(_dias_para_vencer)
    df["alerta"] = df["dias_vencer"].apply(
        lambda d: "🔴 CRÍTICO" if d is not None and d <= 30 else
                  "🟠 ALTO"    if d is not None and d <= 60 else
                  "🟡 AVISO"   if d is not None and d <= 90 else
                  "🟢 OK"      if d is not None else "♾️ Indeterminado"
    )
    return df


def salvar_contrato(funcionario: str, tipo: str, inicio: str, fim: Optional[str],
                    valor: float, objeto: str, renovacao_auto: bool,
                    obs: str, usuario: str) -> bool:
    _garantir_tabela()
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO contratos_rh
                   (funcionario, tipo, data_inicio, data_fim, valor_mensal,
                    objeto, renovacao_auto, observacoes, registrado_por)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (funcionario, tipo, inicio, fim or None, valor,
                 objeto, 1 if renovacao_auto else 0, obs, usuario),
            )
        return True
    except Exception as e:
        logger.error("salvar_contrato: %s", e)
        return False


def encerrar_contrato(contrato_id: int, motivo: str) -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                "UPDATE contratos_rh SET status = 'encerrado', observacoes = ? WHERE id = ?",
                (motivo, contrato_id),
            )
        return True
    except Exception as e:
        logger.error("encerrar_contrato: %s", e)
        return False


def gerar_alertas_contratos() -> list[dict]:
    df = listar_contratos()
    alertas = []
    for _, r in df.iterrows():
        dias = r.get("dias_vencer")
        if dias is not None and dias <= 90:
            alertas.append({
                "funcionario": r["funcionario"],
                "tipo": _TIPOS.get(r["tipo"], r["tipo"]),
                "vencimento": r["data_fim"],
                "dias": dias,
                "alerta": r["alerta"],
            })
    return alertas


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_gestao_contratos() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Gestão de Contratos",
        subtitulo="Controle de vencimento de contratos com alertas 30/60/90 dias e renovação automática.",
        icone="📜",
    )

    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]
    except Exception:
        nomes = []

    tab_lista, tab_alertas, tab_novo = st.tabs([
        "📋 Contratos Ativos",
        "🔔 Alertas de Vencimento",
        "➕ Novo Contrato",
    ])

    with tab_lista:
        filtro = st.toggle("Mostrar apenas ativos", value=True, key="gc_ativo")
        df = listar_contratos(apenas_ativos=filtro)
        if df.empty:
            st.info("Nenhum contrato cadastrado.")
        else:
            df_exib = df[["funcionario", "tipo", "data_inicio", "data_fim",
                          "dias_vencer", "alerta", "renovacao_auto"]].copy()
            df_exib["tipo"] = df_exib["tipo"].map(lambda t: _TIPOS.get(t, t))
            df_exib["renovacao_auto"] = df_exib["renovacao_auto"].map({1: "✅", 0: "❌"})
            _df_contratos = df_exib.rename(columns={
                "funcionario": "Funcionário", "tipo": "Tipo",
                "data_inicio": "Início", "data_fim": "Fim",
                "dias_vencer": "Dias p/ Vencer", "alerta": "Status",
                "renovacao_auto": "Renovação Auto",
            })
            st.dataframe(_df_contratos, width="stretch", hide_index=True)
            if _exportar:
                _exportar(_df_contratos, nome="gestao_contratos", key_prefix="ctrt_tbl",
                          titulo_pdf="Gestão de Contratos")

            secao_editar_excluir(
                df, "contratos_rh",
                rotulo=lambda r: f"#{r['id']} {r['funcionario']} — {_TIPOS.get(r['tipo'], r['tipo'])} "
                                 f"— {r['data_inicio']} a {r['data_fim'] or 'indeterminado'} ({r['status']})",
                campos=[
                    Campo("tipo", "Tipo", "opcoes", list(_TIPOS), rotulos=_TIPOS),
                    Campo("status", "Status", "opcoes", ["ativo", "encerrado"],
                          rotulos={"ativo": "Ativo", "encerrado": "Encerrado"}),
                    Campo("data_inicio", "Início", "data", obrigatorio=True),
                    Campo("data_fim", "Fim (vazio = indeterminado)", "data"),
                    Campo("valor_mensal", "Valor mensal (R$)", "numero"),
                    Campo("renovacao_auto", "Renovação automática", "sim_nao"),
                    Campo("objeto", "Objeto / função", "area"),
                    Campo("observacoes", "Observações", "area"),
                ],
                key="gc", titulo="✏️ Corrigir ou excluir um contrato",
            )

            # Encerrar contrato
            ids = df["id"].tolist()
            nomes_c = df["funcionario"].tolist()
            opts_enc = {f"#{i} {n}": i for i, n in zip(ids, nomes_c)}
            sel_enc  = st.selectbox("Encerrar contrato", ["—"] + list(opts_enc.keys()), key="gc_enc_sel")
            if sel_enc != "—":
                motivo_enc = st.text_input("Motivo do encerramento", key="gc_enc_mot")
                if st.checkbox("Confirmar encerramento", key="gc_enc_conf"):
                    if st.button("❌ Encerrar", key="gc_enc_btn", type="secondary"):
                        encerrar_contrato(opts_enc[sel_enc], motivo_enc)
                        st.success("✅ Contrato encerrado.")
                        st.rerun()

    with tab_alertas:
        alertas = gerar_alertas_contratos()
        if not alertas:
            st.success("✅ Nenhum contrato vencendo nos próximos 90 dias.")
        else:
            for a in sorted(alertas, key=lambda x: x["dias"]):
                cor = "error" if a["dias"] <= 30 else "warning" if a["dias"] <= 60 else "info"
                getattr(st, cor)(
                    f"{a['alerta']} **{a['funcionario']}** — {a['tipo']} — "
                    f"vence em **{a['dias']} dias** ({a['vencimento']})"
                )

    with tab_novo:
        st.markdown("### Cadastrar Novo Contrato")
        c1, c2 = st.columns(2)
        with c1:
            func = st.selectbox("Funcionário", nomes, key="gc_n_func")
        with c2:
            tipo = st.selectbox("Tipo", list(_TIPOS.keys()),
                                format_func=lambda k: _TIPOS[k], key="gc_n_tipo")
        c3, c4 = st.columns(2)
        with c3:
            inicio = st.date_input("Data início", value=date.today(),
                                   format="DD/MM/YYYY", key="gc_n_ini").isoformat()
        with c4:
            _fim = st.date_input("Data fim (vazio = indeterminado)", value=None,
                                 format="DD/MM/YYYY", key="gc_n_fim")
            fim = _fim.isoformat() if _fim else ""
        valor = st.number_input("Valor mensal (R$)", min_value=0.0, step=100.0, key="gc_n_val")
        objeto = st.text_area("Objeto / função", height=68, key="gc_n_obj")
        ren_auto = st.checkbox("Renovação automática ao vencer", key="gc_n_ren")
        obs = st.text_input("Observações", key="gc_n_obs")

        if st.button("✅ Salvar Contrato", type="primary", key="gc_n_salvar"):
            try:
                from utils.auth import usuario_logado
                _user = usuario_logado() or "sistema"
            except Exception:
                _user = "sistema"
            ok = salvar_contrato(func, tipo, inicio, fim or None, valor, objeto, ren_auto, obs, _user)
            if ok:
                st.success("✅ Contrato salvo.")
                st.rerun()
            else:
                st.error("❌ Falha ao salvar.")
