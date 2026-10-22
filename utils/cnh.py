# -*- coding: utf-8 -*-
"""
cnh.py — Módulo de gestão de CNH dos funcionários
====================================================
Sistema Kitagawa v2026.5

Funcionalidades:
  • Cadastro de CNH com número, categoria, validade e arquivo (PDF/JPG)
  • Alerta automático de vencimento (30, 60, 90 dias)
  • Listagem de motoristas com CNH válida/vencida
  • Importação em lote via script
  • Integração com arquivo_digital.py e dashboard_alertas.py

Categorias CNH relevantes para o agronegócio:
  B → veículos leves (até 3.500 kg)
  C → caminhões e veículos pesados sem passageiros
  D → ônibus, vans com passageiros (≥ 8 lugares)
  E → combinações (carretas, treminhão, bi-trem)
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.uploads_manager import (
        salvar_no_funcionario, garantir_pasta_funcionario,
        salvar_em_pasta_global, garantir_pastas_globais, gerar_nome_cnh,
    )
    _UPLOADS_OK = True
except ImportError:
    try:
        from uploads_manager import (
            salvar_no_funcionario, garantir_pasta_funcionario,
            salvar_em_pasta_global, garantir_pastas_globais, gerar_nome_cnh,
        )
        _UPLOADS_OK = True
    except ImportError:
        _UPLOADS_OK = False

# ── Constantes ────────────────────────────────────────────────────────────────
CATEGORIAS_CNH = ["A", "AB", "B", "C", "D", "E", "ACC"]

ALERTA_DIAS   = 90   # alertar N dias antes do vencimento
CRITICO_DIAS  = 30   # crítico se vence em ≤ N dias

# ── Banco de dados ────────────────────────────────────────────────────────────

def _garantir_tabela(conn) -> None:
    """Cria tabela cnh_funcionarios se não existir (executada no startup)."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS cnh_funcionarios (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario     TEXT    NOT NULL,
            numero_registro      TEXT    DEFAULT '',
            categoria            TEXT    DEFAULT '',
            validade             TEXT    DEFAULT '',
            data_emissao         TEXT    DEFAULT '',
            primeira_habilitacao TEXT    DEFAULT '',
            arquivo_nome         TEXT    DEFAULT '',
            arquivo_bytes        BLOB,
            arquivo_tipo         TEXT    DEFAULT 'application/pdf',
            observacao           TEXT    DEFAULT '',
            created_at           TIMESTAMP DEFAULT (datetime('now','localtime')),
            updated_at           TIMESTAMP DEFAULT (datetime('now','localtime')),
            UNIQUE(nome_funcionario)
        );
        CREATE INDEX IF NOT EXISTS idx_cnh_validade ON cnh_funcionarios (validade);
    """)


def excluir_cnh(nome_funcionario: str) -> bool:
    """Apaga a CNH do funcionário (lançada no funcionário errado, por exemplo)."""
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "SELECT numero_registro, categoria, validade FROM cnh_funcionarios WHERE nome_funcionario=?",
                (nome_funcionario,),
            )
            antes = cur.fetchone()
            if not antes:
                return False
            conn.execute("DELETE FROM cnh_funcionarios WHERE nome_funcionario=?", (nome_funcionario,))
        try:
            try:
                from utils.audit import audit as _audit
            except ImportError:
                from audit import audit as _audit
            _audit.registrar_exclusao("cnh_funcionarios", 0, {
                "nome_funcionario": nome_funcionario, "numero_registro": antes[0],
                "categoria": antes[1], "validade": antes[2]})
        except Exception:
            logger.warning("auditoria não registrada (cnh_funcionarios)", exc_info=True)
        return True
    except Exception as e:
        logger.exception("cnh: erro ao excluir CNH de %s: %s", nome_funcionario, e)
        return False


def salvar_cnh(
    nome_funcionario: str,
    numero_registro: str = "",
    categoria: str = "",
    validade: str = "",
    data_emissao: str = "",
    primeira_habilitacao: str = "",
    observacao: str = "",
    arquivo_bytes: Optional[bytes] = None,
    arquivo_nome: str = "",
    arquivo_tipo: str = "application/pdf",
) -> bool:
    """
    Insere ou atualiza registro de CNH. Usa UPSERT (única CNH por funcionário).

    Returns:
        True se gravado com sucesso.
    """
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            conn.execute("""
                INSERT INTO cnh_funcionarios
                  (nome_funcionario, numero_registro, categoria, validade,
                   data_emissao, primeira_habilitacao, observacao,
                   arquivo_bytes, arquivo_nome, arquivo_tipo, updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,datetime('now','localtime'))
                ON CONFLICT(nome_funcionario) DO UPDATE SET
                  numero_registro      = excluded.numero_registro,
                  categoria            = excluded.categoria,
                  validade             = excluded.validade,
                  data_emissao         = excluded.data_emissao,
                  primeira_habilitacao = excluded.primeira_habilitacao,
                  observacao           = excluded.observacao,
                  arquivo_bytes        = COALESCE(excluded.arquivo_bytes, arquivo_bytes),
                  arquivo_nome         = COALESCE(NULLIF(excluded.arquivo_nome,''), arquivo_nome),
                  arquivo_tipo         = COALESCE(NULLIF(excluded.arquivo_tipo,''), arquivo_tipo),
                  updated_at           = datetime('now','localtime')
            """, (
                nome_funcionario, numero_registro, categoria, validade,
                data_emissao, primeira_habilitacao, observacao,
                arquivo_bytes, arquivo_nome, arquivo_tipo,
            ))
        return True
    except Exception as e:
        logger.exception("cnh: erro ao salvar CNH de %s: %s", nome_funcionario, e)
        return False


def obter_cnh(nome_funcionario: str) -> Optional[dict]:
    """Retorna dados da CNH de um funcionário ou None se não cadastrada."""
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            row = conn.execute(
                "SELECT * FROM cnh_funcionarios WHERE nome_funcionario = ?",
                (nome_funcionario,),
            ).fetchone()
            if row:
                cols = [d[1] for d in conn.execute(
                    "PRAGMA table_info(cnh_funcionarios)"
                ).fetchall()]
                return dict(zip(cols, row))
    except Exception as e:
        logger.exception("cnh: erro ao obter CNH de %s: %s", nome_funcionario, e)
    return None


def listar_cnh() -> pd.DataFrame:
    """Retorna DataFrame com todas as CNHs cadastradas e status de validade."""
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            df = pd.read_sql("""
                SELECT
                    nome_funcionario AS "Funcionário",
                    numero_registro  AS "Nº Registro",
                    categoria        AS "Categoria",
                    validade         AS "Validade",
                    data_emissao     AS "Emissão",
                    primeira_habilitacao AS "1ª Habilitação",
                    arquivo_nome     AS "Arquivo"
                FROM cnh_funcionarios
                ORDER BY validade ASC
            """, conn)
    except Exception:
        df = pd.DataFrame()

    if df.empty:
        return df

    hoje = date.today()
    def _status(val_str: str) -> str:
        try:
            val = date.fromisoformat(val_str)
            dias = (val - hoje).days
            if dias < 0:       return "🔴 VENCIDA"
            if dias <= CRITICO_DIAS:  return f"🔴 Vence em {dias}d"
            if dias <= ALERTA_DIAS:   return f"🟡 Vence em {dias}d"
            return f"🟢 Válida ({dias}d)"
        except Exception:
            return "⚪ Sem data"

    df["Status"] = df["Validade"].apply(_status)
    return df


def alertas_cnh_vencimento() -> list[dict]:
    """
    Retorna lista de alertas para CNHs que vencem em ≤ ALERTA_DIAS dias.
    Integra com dashboard_alertas.py.

    Returns:
        Lista de dicts: {funcionario, validade, dias_restantes, categoria, nivel}
    """
    alertas = []
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            rows = conn.execute("""
                SELECT nome_funcionario, categoria, validade
                FROM cnh_funcionarios
                WHERE validade != '' AND validade IS NOT NULL
                ORDER BY validade ASC
            """).fetchall()
    except Exception:
        return []

    hoje = date.today()
    for nome, cat, val_str in rows:
        try:
            val = date.fromisoformat(val_str)
            dias = (val - hoje).days
            if dias <= ALERTA_DIAS:
                nivel = "critico" if dias <= CRITICO_DIAS or dias < 0 else "atencao"
                alertas.append({
                    "funcionario": nome,
                    "categoria": cat,
                    "validade": val_str,
                    "dias_restantes": dias,
                    "nivel": nivel,
                    "mensagem": (
                        f"CNH {cat} vencida há {abs(dias)} dia(s)"
                        if dias < 0 else
                        f"CNH {cat} vence em {dias} dia(s) ({val_str})"
                    ),
                })
        except ValueError:
            pass

    return alertas


# ── Interface Streamlit ───────────────────────────────────────────────────────

def aba_cnh() -> None:
    """Aba de gestão de CNH — chamada a partir do menu de navegação."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Gestão de CNH",
        subtitulo="Carteira Nacional de Habilitação — rastreamento de validade e categoria",
        icone="🚗",
    )

    # Alertas ativos no topo
    alertas = alertas_cnh_vencimento()
    if alertas:
        criticos = [a for a in alertas if a["nivel"] == "critico"]
        atencao  = [a for a in alertas if a["nivel"] == "atencao"]
        if criticos:
            with st.expander(f"🔴 {len(criticos)} CNH(s) crítica(s) — ação urgente", expanded=True):
                for a in criticos:
                    st.error(f"**{a['funcionario']}** — {a['mensagem']}")
        if atencao:
            with st.expander(f"🟡 {len(atencao)} CNH(s) com vencimento próximo"):
                for a in atencao:
                    st.warning(f"**{a['funcionario']}** — {a['mensagem']}")

    tab_lista, tab_cadastro, tab_lote = st.tabs([
        "📋 Listagem",
        "➕ Cadastrar / Atualizar",
        "📦 Importação em lote",
    ])

    # ── ABA LISTAGEM ──────────────────────────────────────────────────────────
    with tab_lista:
        df = listar_cnh()
        if df.empty:
            st.info("Nenhuma CNH cadastrada ainda. Use a aba **Cadastrar** para adicionar.")
        else:
            # Métricas rápidas
            c1, c2, c3, c4 = st.columns(4)
            total = len(df)
            vencidas  = df["Status"].str.startswith("🔴 VENCIDA").sum()
            criticas  = df["Status"].str.contains("🔴 Vence").sum()
            validas   = df["Status"].str.startswith("🟢").sum()
            c1.metric("Total cadastradas", total)
            c2.metric("🟢 Válidas", validas)
            c3.metric("🟡 Atenção (≤90d)", (total - validas - vencidas - criticas))
            c4.metric("🔴 Críticas/Vencidas", vencidas + criticas)

            st.dataframe(
                df[["Funcionário","Categoria","Validade","Status","Nº Registro","1ª Habilitação"]],
                width="stretch",
                hide_index=True,
            )

            # Atalho rápido: selecionar funcionário para ir à ficha ou cadastro
            st.markdown("**Ação rápida:**")
            col_fn, col_btn1, col_btn2 = st.columns([3, 1, 1])
            with col_fn:
                _funcs_lista = df["Funcionário"].tolist()
                _func_ativo_lista = st.session_state.get("kitagawa_func_ativo")
                _idx_lista = _funcs_lista.index(_func_ativo_lista) if _func_ativo_lista in _funcs_lista else 0
                _func_escolhido = st.selectbox(
                    "Selecionar", _funcs_lista, index=_idx_lista,
                    key="cnh_lista_sel", label_visibility="collapsed"
                )
            with col_btn1:
                if st.button("✏️ Editar CNH", key="cnh_lista_editar", width="stretch"):
                    st.session_state["kitagawa_func_ativo"] = _func_escolhido
                    st.rerun()  # vai para aba Cadastrar com funcionário pré-selecionado
            with col_btn2:
                if st.button("📁 Ver Ficha", key="cnh_lista_ficha", width="stretch"):
                    st.session_state["kitagawa_func_ativo"] = _func_escolhido
                    st.session_state["_navegar_para_aba"] = "Ficha do Funcionário"
                    st.rerun()

            with st.expander(f"🗑️ Excluir a CNH de {_func_escolhido}"):
                st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
                _conf_cnh = st.checkbox("Confirmar exclusão desta CNH", key=f"cnh_del_conf_{_func_escolhido}")
                if st.button("🗑️ Excluir CNH", key=f"cnh_del_{_func_escolhido}", type="secondary",
                             disabled=not _conf_cnh):
                    if excluir_cnh(_func_escolhido):
                        st.toast(f"CNH de {_func_escolhido} excluída.", icon="🗑️")
                        st.rerun()
                    else:
                        st.error("❌ Não foi possível excluir a CNH.")

            # Download Excel
            try:
                import io
                buf = io.BytesIO()
                df.drop(columns=["Arquivo"], errors="ignore").to_excel(buf, index=False)
                st.download_button(
                    "📥 Exportar Excel",
                    data=buf.getvalue(),
                    file_name=f"CNH_{date.today()}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            except Exception:
                pass

    # ── ABA CADASTRO ──────────────────────────────────────────────────────────
    with tab_cadastro:
        # Seleção de funcionário
        try:
            with get_connection() as conn:
                funcs = [r[0] for r in conn.execute(
                    "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                ).fetchall()]
        except Exception:
            funcs = []

        if not funcs:
            st.warning("Nenhum funcionário ativo encontrado.")
        else:
            # Ler funcionário ativo compartilhado
            _func_ativo = st.session_state.get("kitagawa_func_ativo")
            _idx_cnh = funcs.index(_func_ativo) if _func_ativo in funcs else 0
            func_sel = st.selectbox("👤 Funcionário", funcs, index=_idx_cnh,
                                    key="cnh_func_sel")
            # Sincronizar funcionário ativo ao mudar seleção
            if func_sel:
                st.session_state["kitagawa_func_ativo"] = func_sel

            # Pré-preencher se já cadastrado
            existente = obter_cnh(func_sel) or {}

            with st.form("form_cnh", clear_on_submit=False):
                col1, col2 = st.columns(2)
                with col1:
                    numero = st.text_input(
                        "🔢 Nº Registro CNH",
                        value=existente.get("numero_registro", ""),
                        max_chars=20,
                        help="Número de registro impresso na carteira",
                        key="cnh_numero",
                    )
                    categoria = st.selectbox(
                        "🏷️ Categoria",
                        CATEGORIAS_CNH,
                        index=CATEGORIAS_CNH.index(existente["categoria"])
                              if existente.get("categoria") in CATEGORIAS_CNH else 0,
                        help="Categoria habilitada. Categoria D = ônibus/vans com passageiros. E = combinações.",
                        key="cnh_cat",
                    )
                    validade = st.date_input(
                        "📅 Validade",
                        value=date.fromisoformat(existente["validade"])
                              if existente.get("validade") else date.today(),
                        format="DD/MM/YYYY",
                        key="cnh_val",
                    )

                with col2:
                    emissao = st.date_input(
                        "📅 Data de Emissão",
                        value=date.fromisoformat(existente["data_emissao"])
                              if existente.get("data_emissao") else date.today(),
                        format="DD/MM/YYYY",
                        key="cnh_emissao",
                    )
                    primeira_hab = st.date_input(
                        "📅 1ª Habilitação",
                        value=date.fromisoformat(existente["primeira_habilitacao"])
                              if existente.get("primeira_habilitacao") else date.today(),
                        format="DD/MM/YYYY",
                        key="cnh_primeira",
                    )
                    obs = st.text_input(
                        "💬 Observação",
                        value=existente.get("observacao", ""),
                        key="cnh_obs",
                    )

                arquivo = st.file_uploader(
                    "📎 Arquivo da CNH (PDF ou imagem) — salvo em uploads/CNH/{ano}/",
                    type=["pdf", "jpg", "jpeg", "png"],
                    key="cnh_arquivo",
                )

                if st.form_submit_button("💾 Salvar CNH", type="primary", width="stretch"):
                    arq_bytes = arquivo.read() if arquivo else None
                    arq_nome  = arquivo.name   if arquivo else existente.get("arquivo_nome", "")
                    arq_tipo  = arquivo.type   if arquivo else existente.get("arquivo_tipo", "application/pdf")

                    with st.spinner("💾 Salvando..."):
                        ok = salvar_cnh(
                            nome_funcionario=func_sel,
                            numero_registro=numero.strip(),
                            categoria=categoria,
                            validade=str(validade),
                            data_emissao=str(emissao),
                            primeira_habilitacao=str(primeira_hab),
                            observacao=obs.strip(),
                            arquivo_bytes=arq_bytes,
                            arquivo_nome=arq_nome,
                            arquivo_tipo=arq_tipo,
                        )

                        # Salvar arquivo em disco também
                        if ok and arq_bytes and _UPLOADS_OK:
                            try:
                                nome_arq = gerar_nome_cnh(func_sel)
                                garantir_pasta_funcionario(func_sel)
                                salvar_no_funcionario(func_sel, "CNH", nome_arq, arq_bytes)
                                garantir_pastas_globais()
                                salvar_em_pasta_global("CNH", nome_arq, arq_bytes, subfuncionario=func_sel)
                            except Exception as e_disk:
                                logger.warning("cnh: falha ao salvar em disco: %s", e_disk)

                    if ok:
                        dias_val = (validade - date.today()).days
                        status_msg = (
                            "🔴 VENCIDA" if dias_val < 0
                            else f"🟢 válida por {dias_val} dias"
                        )
                        st.success(
                            f"✅ CNH de **{func_sel}** salva — "
                            f"Categoria {categoria} | Validade: {validade.strftime('%d/%m/%Y')} ({status_msg})"
                        )
                        st.session_state["kitagawa_func_ativo"] = func_sel
                        st.session_state["cnh_salva_recente"] = func_sel
                    else:
                        st.error("❌ Erro ao salvar. Verifique os logs.")

    # ── ABA IMPORTAÇÃO EM LOTE ────────────────────────────────────────────────
    # Botões pós-salvamento de CNH (fora do form para evitar erro de st.button em form)
    if st.session_state.get("cnh_salva_recente"):
        _func_cnh_ok = st.session_state["cnh_salva_recente"]
        col_ok1, col_ok2 = st.columns(2)
        with col_ok1:
            if st.button("📁 Ver Ficha do Funcionário", key="cnh_pos_salvar_ficha",
                         width="stretch"):
                st.session_state["_navegar_para_aba"] = "Ficha do Funcionário"
                st.session_state.pop("cnh_salva_recente", None)
                st.rerun()
        with col_ok2:
            if st.button("🔄 Nova CNH", key="cnh_pos_salvar_novo",
                         width="stretch"):
                st.session_state.pop("cnh_salva_recente", None)
                st.rerun()

    with tab_lote:
        st.subheader("📦 Importar CNHs em lote")
        st.caption(
            "Cadastre múltiplas CNHs de uma vez — faça upload de vários "
            "arquivos e preencha os dados de cada um."
        )

        # Buscar funcionários ativos
        try:
            with get_connection() as _conn_lote:
                _garantir_tabela(_conn_lote)
                _funcs_lote = [r[0] for r in _conn_lote.execute(
                    "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                ).fetchall()]
        except Exception:
            _funcs_lote = []

        if not _funcs_lote:
            st.warning("Nenhum funcionário ativo encontrado.")
        else:
            st.info(
                "📋 Para cada funcionário, selecione o arquivo da CNH e preencha "
                "categoria e validade. Clique **Salvar** ao final."
            )

            # Upload de múltiplos arquivos
            arquivos_lote = st.file_uploader(
                "📎 Selecione os arquivos de CNH (PDF ou foto)",
                type=["pdf", "jpg", "jpeg", "png"],
                accept_multiple_files=True,
                key="cnh_lote_upload",
            )

            if arquivos_lote:
                st.markdown(f"**{len(arquivos_lote)} arquivo(s) carregado(s) — preencha os dados:**")
                st.divider()

                _lote_dados = []
                for i, arq in enumerate(arquivos_lote):
                    with st.expander(f"📄 {arq.name}", expanded=True):
                        col1, col2, col3 = st.columns(3)
                        with col1:
                            _func_ativo_lote = st.session_state.get("kitagawa_func_ativo")
                            _idx_l = _funcs_lote.index(_func_ativo_lote) if _func_ativo_lote in _funcs_lote else 0
                            _fn = st.selectbox(
                                "👤 Funcionário",
                                _funcs_lote,
                                index=_idx_l,
                                key=f"cnh_lote_func_{i}",
                            )
                        with col2:
                            _cat = st.selectbox(
                                "🏷️ Categoria",
                                CATEGORIAS_CNH,
                                key=f"cnh_lote_cat_{i}",
                            )
                        with col3:
                            _val = st.date_input(
                                "📅 Validade",
                                value=date.today(),
                                format="DD/MM/YYYY",
                                key=f"cnh_lote_val_{i}",
                            )
                        _num = st.text_input(
                            "🔢 Nº Registro (opcional)",
                            key=f"cnh_lote_num_{i}",
                        )
                        _lote_dados.append((_fn, _cat, _val, _num, arq))

                st.divider()
                _col_salvar, _col_limpar = st.columns([2, 1])
                with _col_salvar:
                    if st.button(
                        f"💾 Salvar {len(arquivos_lote)} CNH(s)",
                        key="cnh_lote_salvar",
                        type="primary",
                        width="stretch",
                    ):
                        _ok_count = _err_count = 0
                        with st.spinner(f"💾 Salvando {len(arquivos_lote)} CNH(s)..."):
                            for (_fn, _cat, _val, _num, _arq) in _lote_dados:
                                _bytes = _arq.read()
                                _ext   = "." + _arq.name.rsplit(".", 1)[-1].lower()
                                _tipo  = "image/jpeg" if _ext in (".jpg", ".jpeg") else "application/pdf"
                                _nome  = gerar_nome_cnh(_fn).replace(".pdf", _ext)

                                _res = salvar_cnh(
                                    nome_funcionario=_fn,
                                    numero_registro=_num.strip(),
                                    categoria=_cat,
                                    validade=str(_val),
                                    arquivo_bytes=_bytes,
                                    arquivo_nome=_nome,
                                    arquivo_tipo=_tipo,
                                )
                                if _res and _UPLOADS_OK:
                                    try:
                                        garantir_pasta_funcionario(_fn)
                                        salvar_no_funcionario(_fn, "CNH", _nome, _bytes)
                                        garantir_pastas_globais()
                                        salvar_em_pasta_global("CNH", _nome, _bytes, subfuncionario=_fn)
                                    except Exception as _e_d:
                                        logger.warning("cnh lote: disco: %s", _e_d)

                                if _res:
                                    _ok_count += 1
                                else:
                                    _err_count += 1

                        if _ok_count:
                            st.success(f"✅ {_ok_count} CNH(s) salva(s) com sucesso!")
                        if _err_count:
                            st.error(f"❌ {_err_count} CNH(s) com erro — verifique os logs.")
                        if _ok_count:
                            st.rerun()

                with _col_limpar:
                    st.caption("Para recomeçar, remova os arquivos acima.")
            else:
                st.markdown("""
                #### Como usar

                1. Clique em **Browse files** acima
                2. Selecione todos os arquivos de CNH de uma vez (PDF ou foto)
                3. Para cada arquivo, selecione o **funcionário** e preencha **categoria** e **validade**
                4. Clique **Salvar** — tudo é registrado no banco e salvo nas pastas

                > 💡 Dica: selecione múltiplos arquivos segurando **Ctrl** no seletor de arquivos.
                """)
