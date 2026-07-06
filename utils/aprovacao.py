# -*- coding: utf-8 -*-
"""
utils/aprovacao.py — Fluxo de aprovação de solicitações RH
===========================================================
DB helpers + UI (aba_aprovacoes) em módulo único.

Tipos:
    ferias        — Período de férias
    hora_extra    — Autorização de hora extra
    abono_falta   — Abono de falta justificada
    troca_escala  — Troca de turno / escala

Ciclo: pendente → aprovado | rejeitado
"""
from __future__ import annotations

import json
import logging
from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils.ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
except ImportError:
    from ui_estilo import cabecalho_pagina, card_metrica, divisor_secao

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

logger = logging.getLogger(__name__)

_TIPOS: dict[str, str] = {
    "ferias":       "🌴 Férias",
    "hora_extra":   "⏰ Hora Extra",
    "abono_falta":  "📋 Abono de Falta",
    "troca_escala": "🔄 Troca de Escala",
    "documento":    "📄 Documento",
    "correcao_cadastral": "✏️ Correção Cadastral",
}

_STATUS_LABEL: dict[str, str] = {
    "pendente":  "⏳ Pendente",
    "aprovado":  "✅ Aprovado",
    "rejeitado": "❌ Rejeitado",
}

_STATUS_COLOR: dict[str, str] = {
    "pendente":  "alerta",
    "aprovado":  "ok",
    "rejeitado": "perigo",
}


# ─── DB helpers ───────────────────────────────────────────────────────────────

def criar_solicitacao(
    tipo: str,
    funcionario: str,
    dados: dict,
    gestor: str | None = None,
) -> int:
    """Insere nova solicitação. Retorna o ID gerado."""
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO solicitacoes_aprovacao (tipo, funcionario, gestor, dados_json)
            VALUES (?, ?, ?, ?)
            """,
            (tipo, funcionario, gestor, json.dumps(dados, ensure_ascii=False)),
        )
        novo_id = cur.lastrowid or 0
    try:
        if _audit:
            _audit.registrar_criacao(
                "solicitacoes_aprovacao", novo_id,
                {"tipo": tipo, "funcionario": funcionario, "gestor": gestor, **dados},
            )
    except Exception:
        pass
    return novo_id


def listar_solicitacoes(
    status: str | None = None,
    funcionario: str | None = None,
    tipo: str | None = None,
    limite: int = 500,
) -> pd.DataFrame:
    """Retorna solicitações como DataFrame."""
    conds, params = [], []
    if status:
        conds.append("status = ?")
        params.append(status)
    if funcionario:
        conds.append("funcionario = ?")
        params.append(funcionario)
    if tipo:
        conds.append("tipo = ?")
        params.append(tipo)
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    sql = f"SELECT * FROM solicitacoes_aprovacao {where} ORDER BY criado_em DESC LIMIT {int(limite)}"
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("listar_solicitacoes: %s", e)
        return pd.DataFrame()


def resolver_solicitacao(id_: int, novo_status: str, observacao: str = "") -> bool:
    """Aprova ou rejeita uma solicitação pendente. Retorna True em sucesso."""
    if novo_status not in ("aprovado", "rejeitado"):
        return False
    try:
        with get_connection() as conn:
            conn.execute(
                """
                UPDATE solicitacoes_aprovacao
                SET status = ?,
                    observacao = ?,
                    resolvido_em = datetime('now','localtime')
                WHERE id = ? AND status = 'pendente'
                """,
                (novo_status, observacao, id_),
            )
        try:
            if _audit:
                _audit.registrar_edicao(
                    "solicitacoes_aprovacao", id_,
                    {"status": "pendente"},
                    {"status": novo_status, "observacao": observacao},
                )
        except Exception:
            pass
        return True
    except Exception as e:
        logger.error("resolver_solicitacao: %s", e)
        return False


def _contar_pendentes() -> int:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM solicitacoes_aprovacao WHERE status = 'pendente'"
            ).fetchone()
            return row[0] if row else 0
    except Exception:
        return 0


# ─── UI ───────────────────────────────────────────────────────────────────────

def _secao_nova_solicitacao(usuario: str) -> None:
    with st.container(border=True):
        st.markdown("#### 📝 Nova Solicitação")
        nomes = listar_nomes_funcionarios_ativos()
        if not nomes:
            st.info("Nenhum funcionário ativo encontrado.")
            return

        c1, c2 = st.columns(2)
        with c1:
            func = st.selectbox(
                "Funcionário", nomes,
                index=nomes.index(usuario) if usuario in nomes else 0,
                key="aprov_func",
            )
        with c2:
            tipo_key = st.selectbox(
                "Tipo de solicitação",
                list(_TIPOS.keys()),
                format_func=lambda k: _TIPOS[k],
                key="aprov_tipo",
            )

        dados: dict = {}

        if tipo_key == "ferias":
            c3, c4 = st.columns(2)
            with c3:
                dados["inicio"] = str(st.date_input("Início", value=date.today(), key="aprov_ferias_ini"))
            with c4:
                dados["fim"] = str(st.date_input("Fim", value=date.today(), key="aprov_ferias_fim"))
            dados["dias"] = (
                (date.fromisoformat(dados["fim"]) - date.fromisoformat(dados["inicio"])).days + 1
            )

        elif tipo_key == "hora_extra":
            c3, c4 = st.columns(2)
            with c3:
                dados["data"] = str(st.date_input("Data", value=date.today(), key="aprov_he_data"))
            with c4:
                dados["horas"] = st.number_input("Horas extras", min_value=0.5, max_value=12.0,
                                                  value=1.0, step=0.5, key="aprov_he_h")

        elif tipo_key == "abono_falta":
            dados["data"] = str(st.date_input("Data da falta", value=date.today(), key="aprov_ab_data"))
            dados["motivo"] = st.text_input("Motivo", key="aprov_ab_motivo")

        elif tipo_key == "troca_escala":
            c3, c4 = st.columns(2)
            with c3:
                dados["data_original"] = str(st.date_input("Data original", key="aprov_te_orig"))
            with c4:
                dados["data_nova"] = str(st.date_input("Nova data", key="aprov_te_nova"))
            dados["substituto"] = st.text_input("Substituto (opcional)", key="aprov_te_sub")

        observacao = st.text_area("Observação (opcional)", height=68, key="aprov_obs")
        if observacao:
            dados["observacao_solicitante"] = observacao

        if st.button("📤 Enviar Solicitação", type="primary", use_container_width=True,
                     key="aprov_btn_enviar"):
            try:
                novo_id = criar_solicitacao(tipo_key, func, dados)
                st.success(f"✅ Solicitação #{novo_id} enviada. Aguardando aprovação do gestor.")
                st.rerun()
            except Exception as e:
                _exibir_erro(e, "enviar a solicitação")


def _secao_pendentes(is_gestor: bool) -> None:
    df = listar_solicitacoes(status="pendente")
    n = len(df)

    with st.container(border=True):
        st.markdown(f"#### ⏳ Pendentes ({n})")
        if df.empty:
            st.success("Nenhuma solicitação pendente.")
            return

        for _, row in df.iterrows():
            dados = json.loads(row.get("dados_json") or "{}")
            tipo_label = _TIPOS.get(row["tipo"], row["tipo"])
            with st.expander(
                f"{tipo_label} — **{row['funcionario']}** · {row['criado_em'][:10]}",
                expanded=False,
            ):
                # Detalhes da solicitação
                if row["tipo"] == "ferias":
                    st.write(f"**Período:** {dados.get('inicio')} → {dados.get('fim')} "
                             f"({dados.get('dias', '?')} dias)")
                elif row["tipo"] == "hora_extra":
                    st.write(f"**Data:** {dados.get('data')} · **Horas:** {dados.get('horas')}")
                elif row["tipo"] == "abono_falta":
                    st.write(f"**Data:** {dados.get('data')} · **Motivo:** {dados.get('motivo', '—')}")
                elif row["tipo"] == "troca_escala":
                    st.write(f"**De:** {dados.get('data_original')} → **Para:** {dados.get('data_nova')}")
                    if dados.get("substituto"):
                        st.write(f"**Substituto:** {dados['substituto']}")
                elif row["tipo"] == "documento":
                    st.write(f"**Documento:** {dados.get('documento', '—')}")
                    if dados.get("motivo"):
                        st.write(f"**Observação:** {dados['motivo']}")
                elif row["tipo"] == "correcao_cadastral":
                    st.write(f"**Campo:** {dados.get('campo', '—')} · "
                             f"**Valor correto:** {dados.get('valor_correto', '—')}")
                if dados.get("observacao_solicitante"):
                    st.caption(f"💬 {dados['observacao_solicitante']}")

                if is_gestor:
                    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{row['id']}")
                    c_ap, c_rej = st.columns(2)
                    with c_ap:
                        if st.button("✅ Aprovar", key=f"aprov_ok_{row['id']}",
                                     type="primary", use_container_width=True):
                            if resolver_solicitacao(int(row["id"]), "aprovado", obs):
                                st.success("Aprovado.")
                                st.rerun()
                    with c_rej:
                        if st.button("❌ Rejeitar", key=f"aprov_rej_{row['id']}",
                                     use_container_width=True):
                            if resolver_solicitacao(int(row["id"]), "rejeitado", obs):
                                st.warning("Rejeitado.")
                                st.rerun()
                else:
                    st.info("Aguardando decisão do gestor.")


def _secao_historico(usuario: str, is_gestor: bool) -> None:
    df = listar_solicitacoes() if is_gestor else listar_solicitacoes(funcionario=usuario)
    df = df[df["status"] != "pendente"] if not df.empty else df

    with st.container(border=True):
        st.markdown("#### 📜 Histórico")

        if df.empty:
            st.info("Nenhuma solicitação resolvida.")
            return

        # Filtros rápidos
        c1, c2 = st.columns(2)
        with c1:
            filtro_status = st.selectbox(
                "Status", ["Todos", "aprovado", "rejeitado"],
                format_func=lambda s: _STATUS_LABEL.get(s, s.capitalize()),
                key="hist_status_fil",
            )
        with c2:
            filtro_tipo = st.selectbox(
                "Tipo", ["Todos"] + list(_TIPOS.keys()),
                format_func=lambda k: _TIPOS.get(k, k.capitalize()),
                key="hist_tipo_fil",
            )

        if filtro_status != "Todos":
            df = df[df["status"] == filtro_status]
        if filtro_tipo != "Todos":
            df = df[df["tipo"] == filtro_tipo]

        if df.empty:
            st.info("Nenhum resultado para os filtros selecionados.")
            return

        colunas = {
            "id": "ID", "tipo": "Tipo", "funcionario": "Funcionário",
            "status": "Status", "criado_em": "Criado em", "resolvido_em": "Resolvido em",
            "observacao": "Obs. Gestor",
        }
        df_exib = df[[c for c in colunas if c in df.columns]].rename(columns=colunas)
        df_exib["Tipo"] = df_exib["Tipo"].map(lambda k: _TIPOS.get(k, k))
        df_exib["Status"] = df_exib["Status"].map(lambda s: _STATUS_LABEL.get(s, s))
        st.dataframe(df_exib, use_container_width=True, hide_index=True)

        # Exportar
        try:
            from utils.export_utils import botoes_exportar
        except ImportError:
            from export_utils import botoes_exportar
        botoes_exportar(
            df_exib, nome="historico_aprovacoes", key_prefix="aprov_hist",
            titulo_pdf="Histórico de Aprovações",
        )


def aba_aprovacoes() -> None:
    """Aba principal do fluxo de aprovação."""
    cabecalho_pagina(
        "Fluxo de Aprovação",
        subtitulo="Solicitações de férias, hora extra, abono e troca de escala",
        icone="✅",
    )

    try:
        from utils.auth import usuario_logado, nivel_acesso
    except ImportError:
        try:
            from auth import usuario_logado, nivel_acesso
        except ImportError:
            usuario_logado = lambda: "Usuário"
            nivel_acesso = lambda: "operador"

    usuario = usuario_logado()
    is_gestor = nivel_acesso() == "gestor"

    # Métricas rápidas
    n_pend = _contar_pendentes()
    try:
        df_total = listar_solicitacoes()
        n_aprov = len(df_total[df_total["status"] == "aprovado"]) if not df_total.empty else 0
        n_rej = len(df_total[df_total["status"] == "rejeitado"]) if not df_total.empty else 0
    except Exception:
        n_aprov = n_rej = 0

    c1, c2, c3 = st.columns(3)
    with c1:
        card_metrica("Pendentes", str(n_pend), icone="⏳",
                     status="alerta" if n_pend > 0 else "ok")
    with c2:
        card_metrica("Aprovadas", str(n_aprov), icone="✅", status="ok")
    with c3:
        card_metrica("Rejeitadas", str(n_rej), icone="❌",
                     status="perigo" if n_rej > 0 else "")

    divisor_secao()

    tab_nova, tab_pend, tab_hist = st.tabs([
        "📝 Nova Solicitação", "⏳ Pendentes", "📜 Histórico",
    ])
    with tab_nova:
        _secao_nova_solicitacao(usuario)
    with tab_pend:
        _secao_pendentes(is_gestor)
    with tab_hist:
        _secao_historico(usuario, is_gestor)
