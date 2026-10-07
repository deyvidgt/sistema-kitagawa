# -*- coding: utf-8 -*-
"""
utils/arquivo_digital.py
=========================
Arquivo digital de documentos por funcionário — Sistema Kitagawa.

Armazena documentos (PDF, imagens) diretamente no banco SQLite como BLOB.
Tipos suportados: RG, CPF, CTPS, ASO, Atestado, Contrato, EPI, Outros.

Uso:
    from utils.arquivo_digital import aba_arquivo_digital
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection
from utils.download_utils import download_button as _dl_button

try:
    from utils.uploads_manager import (
        pasta_global, salvar_em_pasta_global, listar_pasta_global,
        abrir_pasta_global, garantir_pastas_globais,
        PASTAS_GLOBAIS, ICONES_PASTA_GLOBAL,
        gerar_nome_folha_ponto, gerar_nome_guia_fgts,
        gerar_nome_ordem_servico, gerar_nome_periodico, gerar_nome_cnh,
    )
    _PASTAS_GLOBAIS_OK = True
except ImportError:
    _PASTAS_GLOBAIS_OK = False

try:
    from utils.uploads_manager import (
        salvar_arquivo_disco as _salvar_disco,
        salvar_documento_funcionario as _salvar_func,
        garantir_pasta_funcionario as _garantir_func,
        widget_explorador_uploads as _widget_pastas,
        widget_ficha_funcionario as _widget_ficha,
        widget_painel_360 as _widget_p360,
        pasta_para_tipo as _pasta_tipo,
        garantir_pastas as _garantir_pastas,
        garantir_pastas_todos_funcionarios as _garantir_todos,
        CATEGORIAS_FUNCIONARIO as _CATS_FUNC,
        DRIVE_URL_GLOBAL as _DRIVE_URL_GLOBAL,
    )
    _UPLOADS_MGR = True
except Exception:
    _UPLOADS_MGR = False
    _DRIVE_URL_GLOBAL = "https://drive.google.com/drive/folders/1QFL1NshnW6-w4Dh02ZClJPLIBM0ZrR5C"

logger = logging.getLogger(__name__)

_TIPOS_DOC = [
    "RG / Identidade",
    "CPF",
    "CTPS",
    "ASO (Atestado de Saúde Ocupacional)",
    "Atestado Médico",
    "Contrato de Trabalho",
    "Termo de Advertência",
    "Ficha de EPI",
    "Certificado de Treinamento",
    "Laudo PPRA / PCMSO",
    "Declaração de Residência",
    "Outros",
]

_ICONES_TIPO = {
    "RG / Identidade": "🪪",
    "CPF": "📋",
    "CTPS": "📒",
    "ASO (Atestado de Saúde Ocupacional)": "🏥",
    "Atestado Médico": "💊",
    "Contrato de Trabalho": "✍️",
    "Termo de Advertência": "⚠️",
    "Ficha de EPI": "🦺",
    "Certificado de Treinamento": "🎓",
    "Laudo PPRA / PCMSO": "🔬",
    "Declaração de Residência": "🏠",
    "Outros": "📄",
}

_MAX_BYTES = 10 * 1024 * 1024  # 10 MB por arquivo


# 1× por processo (era 1 ida ao banco a cada chamada, 3× por clique na aba).
# Guarda a get_connection usada para que testes que trocam o banco recriem.
_tabela_criada_em = None


def _criar_tabela() -> None:
    """Cria a tabela de documentos se não existir."""
    global _tabela_criada_em
    if _tabela_criada_em is get_connection:
        return
    try:
        with get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS documentos_funcionario (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    nome_func     TEXT    NOT NULL,
                    tipo_doc      TEXT    NOT NULL,
                    descricao     TEXT,
                    arquivo_nome  TEXT    NOT NULL,
                    arquivo_bytes BLOB    NOT NULL,
                    arquivo_mime  TEXT    DEFAULT 'application/pdf',
                    data_upload   TEXT    DEFAULT (date('now')),
                    validade      TEXT,
                    usuario_upload TEXT,
                    tamanho_kb    INTEGER
                )
            """)
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_doc_func ON documentos_funcionario(nome_func)"
            )
        _tabela_criada_em = get_connection
    except Exception as e:
        logger.error("arquivo_digital._criar_tabela: %s", e)


def listar_documentos(nome_func: str) -> pd.DataFrame:
    """Lista os documentos de um funcionário."""
    _criar_tabela()
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT id, tipo_doc, descricao, arquivo_nome,
                          arquivo_mime, data_upload, validade,
                          usuario_upload, tamanho_kb
                   FROM documentos_funcionario
                   WHERE nome_func = ?
                   ORDER BY tipo_doc, data_upload DESC""",
                conn, params=(nome_func,),
            )
    except Exception as e:
        logger.error("listar_documentos: %s", e)
        return pd.DataFrame()


def salvar_documento(
    nome_func: str,
    tipo_doc: str,
    arquivo_nome: str,
    arquivo_bytes: bytes,
    arquivo_mime: str,
    descricao: str = "",
    validade: str = "",
    usuario: str = "",
) -> bool:
    """Salva um documento no banco. Retorna True se OK."""
    _criar_tabela()
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO documentos_funcionario
                   (nome_func, tipo_doc, descricao, arquivo_nome,
                    arquivo_bytes, arquivo_mime, data_upload, validade,
                    usuario_upload, tamanho_kb)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    nome_func, tipo_doc, descricao, arquivo_nome,
                    arquivo_bytes, arquivo_mime,
                    date.today().strftime("%Y-%m-%d"),
                    validade or None,
                    usuario or None,
                    len(arquivo_bytes) // 1024,
                ),
            )
        logger.info("arquivo_digital: salvo '%s' para '%s'", arquivo_nome, nome_func)
        return True
    except Exception as e:
        logger.error("salvar_documento: %s", e)
        return False


def excluir_documento(doc_id: int) -> bool:
    """Remove um documento pelo ID."""
    try:
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM documentos_funcionario WHERE id=?", (doc_id,)
            )
        return True
    except Exception as e:
        logger.error("excluir_documento: %s", e)
        return False


def buscar_bytes(doc_id: int) -> Optional[bytes]:
    """Retorna os bytes de um documento."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT arquivo_bytes FROM documentos_funcionario WHERE id=?",
                (doc_id,),
            ).fetchone()
        return row[0] if row else None
    except Exception as e:
        logger.error("buscar_bytes: %s", e)
        return None


def alertas_validade(dias: int = 30) -> pd.DataFrame:
    """Retorna documentos com validade vencendo nos próximos N dias."""
    _criar_tabela()
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT nome_func, tipo_doc, arquivo_nome, validade
                   FROM documentos_funcionario
                   WHERE validade IS NOT NULL
                   AND date(validade) <= date('now', ? || ' days')
                   AND date(validade) >= date('now')
                   ORDER BY validade""",
                conn, params=(f"+{dias}",),
            )
    except Exception as e:
        logger.error("alertas_validade: %s", e)
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# ABA PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

def aba_arquivo_digital() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Pasta Digital do Funcionário",
        subtitulo=(
            "Ficha completa por colaborador — dados, ASOs, EPI, cursos, "
            "ocorrências, documentos pessoais e arquivos em disco, tudo integrado."
        ),
        icone="📁",
    )

    _criar_tabela()

    # ── Seleção de funcionário ─────────────────────────────────────────────
    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios ORDER BY nome"
            ).fetchall()]
    except Exception:
        nomes = []

    # Garantir pastas de todos os funcionários cadastrados (idempotente)
    if _UPLOADS_MGR:
        try:
            _garantir_todos(nomes)
        except Exception:
            pass

    if not nomes:
        st.info("Nenhum funcionário cadastrado.")
        return

    tab_360, tab_ficha, tab_upload, tab_alert, tab_pastas, tab_global = st.tabs([
        "🎯 Visão 360°",
        "🗂️ Ficha Detalhada",
        "📤 Upload de Documentos",
        "⚠️ Validade Próxima",
        "📂 Pastas por Categoria",
        "🗄️ Pastas Globais",
    ])

    # Selectbox compartilhado ENTRE as tabs — definido fora delas
    _func_ativo = st.session_state.get("kitagawa_func_ativo")
    _idx_inicial = nomes.index(_func_ativo) if _func_ativo and _func_ativo in nomes else 0
    col_sel_top, col_btn_top = st.columns([4, 1])
    with col_sel_top:
        nome_sel = st.selectbox(
            "👤 Funcionário", nomes,
            index=_idx_inicial,
            key="ficha_func_sel",
        )
        if nome_sel:
            st.session_state["kitagawa_func_ativo"] = nome_sel
    with col_btn_top:
        if st.button("← Funcionários", key="ficha_volta_func",
                     type="secondary", use_container_width=True,
                     help="Voltar para lista de Funcionários"):
            st.session_state["_navegar_para_aba"] = "Funcionários"
            st.rerun()

    # ── ABA PAINEL 360° ──────────────────────────────────────────────────
    with tab_360:
        _widget_p360(nome_sel)

    # ── ABA FICHA COMPLETA ────────────────────────────────────────────────
    with tab_ficha:
        st.divider()

        # Botão criar pasta — cria localmente e no Drive (se configurado)
        _c_criar, _ = st.columns([1, 5])
        with _c_criar:
            if st.button("📁 Criar pasta", key="criar_pasta_func",
                         use_container_width=True,
                         help="Cria a pasta do funcionário no Google Drive ou em disco"):
                if _UPLOADS_MGR and nome_sel:
                    _garantir_func(nome_sel)  # garante localmente sempre
                    _drive_ok = False
                    try:
                        try:
                            from utils.storage_drive import (
                                _modo_drive as _dm,
                                garantir_pasta_funcionario_drive as _gfd,
                                url_pasta_funcionario_drive as _upd,
                            )
                        except (ImportError, KeyError):
                            from storage_drive import (
                                _modo_drive as _dm,
                                garantir_pasta_funcionario_drive as _gfd,
                                url_pasta_funcionario_drive as _upd,
                            )
                        if _dm():
                            from utils.uploads_manager import _sanitizar_nome as _san
                            _nome_san = _san(nome_sel)
                            _fid = _gfd(_nome_san)
                            if _fid:
                                _url = _upd(_nome_san)
                                if _url:
                                    st.session_state[f"_drive_url_{_nome_san}"] = _url
                                _drive_ok = True
                    except Exception:
                        pass
                    if _drive_ok:
                        st.success(f"✅ Pasta criada no Google Drive para **{nome_sel}**.")
                    else:
                        st.success(f"✅ Pasta criada/verificada em disco para **{nome_sel}**.")

        if nome_sel:
            if _UPLOADS_MGR:
                _widget_ficha(nome_sel)
            else:
                # Fallback: apenas documentos do banco
                st.warning("Módulo uploads_manager indisponível — exibindo apenas banco.")
                df_docs = listar_documentos(nome_sel)
                if df_docs.empty:
                    st.info("Nenhum documento cadastrado.")
                else:
                    st.dataframe(df_docs, use_container_width=True, hide_index=True)

    # ── ABA UPLOAD ─────────────────────────────────────────────────────────
    with tab_upload:
        _func_ativo_up = st.session_state.get("kitagawa_func_ativo", None)
        _idx_up = nomes.index(_func_ativo_up) if _func_ativo_up and _func_ativo_up in nomes else 0
        nome_up = st.selectbox(
            "Funcionário", nomes, key="arq_func_sel",
            index=_idx_up, label_visibility="collapsed"
        )
        if nome_up:
            st.session_state["kitagawa_func_ativo"] = nome_up
        if not nome_up:
            st.stop()

        # Documentos já cadastrados (compacto)
        df_docs = listar_documentos(nome_up)
        if not df_docs.empty:
            with st.expander(f"📋 {len(df_docs)} documento(s) já cadastrado(s)", expanded=False):
                for _, doc in df_docs.iterrows():
                    icone = _ICONES_TIPO.get(doc["tipo_doc"], "📄")
                    c1, c2, c3 = st.columns([4, 1, 1])
                    c1.markdown(
                        f"{icone} **{doc['tipo_doc']}** — `{doc['arquivo_nome']}` "
                        f"({doc.get('tamanho_kb', 0)} KB)"
                    )
                    if c2.button("⬇️", key=f"btn_dl_{doc['id']}"):
                        b = buscar_bytes(int(doc["id"]))
                        if b:
                            st.session_state[f"_dl_{doc['id']}"] = b
                    if f"_dl_{doc['id']}" in st.session_state:
                        _dl_button(
                            f"💾 {doc['arquivo_nome']}",
                            data=st.session_state[f"_dl_{doc['id']}"],
                            file_name=doc["arquivo_nome"],
                            mime=doc.get("arquivo_mime", "application/pdf"),
                            key=f"dl_arq_{doc['id']}",
                        )
                    if c3.button("🗑️", key=f"btn_del_{doc['id']}"):
                        st.session_state[f"conf_del_{doc['id']}"] = True
                    if st.session_state.get(f"conf_del_{doc['id']}"):
                        st.warning("Confirmar exclusão?")
                        cc1, cc2 = st.columns(2)
                        if cc1.button("✅ Sim", key=f"del_sim_{doc['id']}"):
                            if excluir_documento(int(doc["id"])):
                                st.success("Excluído.")
                                st.rerun()
                        if cc2.button("❌ Não", key=f"del_nao_{doc['id']}"):
                            del st.session_state[f"conf_del_{doc['id']}"]
                            st.rerun()

        # Formulário de upload
        st.divider()
        st.markdown("### ➕ Adicionar Documento")
        with st.form(key="form_upload_doc", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                tipo_doc = st.selectbox("Tipo de Documento", _TIPOS_DOC, key="arq_tipo")
                descricao = st.text_input(
                    "Descrição (opcional)", placeholder="Ex: ASO admissional 2026"
                )
            with c2:
                validade = st.text_input(
                    "Validade (opcional)", placeholder="AAAA-MM-DD",
                    help="Para ASO, certidões, CNH, etc."
                )
                arquivo = st.file_uploader(
                    "Arquivo (PDF, JPG, PNG — máx 10 MB)",
                    type=["pdf", "jpg", "jpeg", "png", "webp", "doc", "docx"],
                    key="arq_upload_file",
                )
            enviado = st.form_submit_button(
                "📤 Salvar Documento", type="primary", use_container_width=True
            )

        if enviado and arquivo:
            bytes_arq = arquivo.read()
            if len(bytes_arq) > _MAX_BYTES:
                st.error(f"❌ Arquivo muito grande ({len(bytes_arq)//1024} KB). Limite: 10 MB.")
            else:
                try:
                    from utils.auth import usuario_logado
                    user = usuario_logado()
                except Exception:
                    user = ""

                # 1) Salvar no banco
                ok = salvar_documento(
                    nome_func=nome_up, tipo_doc=tipo_doc,
                    arquivo_nome=arquivo.name, arquivo_bytes=bytes_arq,
                    arquivo_mime=arquivo.type or "application/octet-stream",
                    descricao=descricao,
                    validade=validade.strip() if validade else "",
                    usuario=user,
                )
                if ok:
                    # 2) Salvar na pasta do funcionário em disco
                    if _UPLOADS_MGR:
                        try:
                            _salvar_func(
                                nome=nome_up,
                                tipo_doc=tipo_doc,
                                nome_arquivo=arquivo.name,
                                conteudo=bytes_arq,
                            )
                            # 3) Também na pasta por categoria global (uploads/)
                            _salvar_disco(
                                tipo_doc=tipo_doc,
                                nome_arquivo=arquivo.name,
                                conteudo=bytes_arq,
                                nome_funcionario=nome_up,
                            )
                        except Exception as _e:
                            logger.warning("arquivo_digital: disco falhou: %s", _e)

                    # 4) Upload para o Google Drive (se configurado)
                    _drive_up = False
                    try:
                        try:
                            from utils.storage_drive import (
                                upload_documento_funcionario as _up_drive,
                                _modo_drive as _dm,
                            )
                        except (ImportError, KeyError):
                            from storage_drive import (
                                upload_documento_funcionario as _up_drive,
                                _modo_drive as _dm,
                            )
                        if _dm():
                            try:
                                from utils.uploads_manager import _sanitizar_nome as _san
                            except (ImportError, KeyError):
                                from uploads_manager import _sanitizar_nome as _san
                            _drive_up = _up_drive(
                                _san(nome_up), tipo_doc, arquivo.name,
                                bytes_arq, arquivo.type or "application/octet-stream",
                            )
                    except Exception as _e_d:
                        logger.warning("arquivo_digital: drive upload: %s", _e_d)

                    if _drive_up:
                        st.success(
                            f"✅ `{arquivo.name}` salvo no banco e enviado ao **Google Drive**!"
                        )
                    elif _UPLOADS_MGR:
                        st.success(
                            f"✅ `{arquivo.name}` salvo no banco e em "
                            f"`exports/funcionarios/{nome_up}/`!"
                        )
                    else:
                        st.success(f"✅ `{arquivo.name}` salvo com sucesso!")
                    st.rerun()
                else:
                    st.error("❌ Erro ao salvar o documento.")
        elif enviado and not arquivo:
            st.warning("⚠️ Selecione um arquivo para enviar.")

    # ── ABA VALIDADE PRÓXIMA ──────────────────────────────────────────────
    with tab_alert:
        st.markdown("### ⚠️ Documentos com Validade Próxima ou Vencida")
        dias_alert = st.slider(
            "Alertar documentos vencendo em até (dias):", 7, 90, 30,
            key="arq_dias_alert"
        )
        df_alert = alertas_validade(dias_alert)
        if df_alert.empty:
            st.success(f"✅ Nenhum documento vencendo nos próximos {dias_alert} dias.")
        else:
            st.warning(f"⚠️ {len(df_alert)} documento(s) próximo(s) do vencimento!")
            for _, row in df_alert.iterrows():
                d_val = pd.to_datetime(row["validade"])
                delta = (d_val - pd.Timestamp.today()).days
                emoji = "🔴" if delta < 0 else "🟡" if delta < 15 else "🟠"
                st.markdown(
                    f"{emoji} **{row['nome_func']}** — {row['tipo_doc']} "
                    f"(`{row['arquivo_nome']}`) | Vence: {row['validade']} "
                    f"({'vencido' if delta < 0 else f'em {delta}d'})"
                )

    # ── ABA PASTAS GLOBAIS ────────────────────────────────────────────────
    with tab_global:
        st.subheader("🗄️ Pastas Globais de exports/")
        st.caption(
            "Documentos que não são por funcionário específico — "
            "válidos para toda a empresa ou lotes de arquivos."
        )

        _pastas_disp = ["AMBIENTAL", "CNH", "folha de ponto", "GUIA DO FGTS", "ORDEM DE SERVIÇO", "PERIODICOS"]
        _icones_g = {"AMBIENTAL":"🌿","CNH":"🚗","folha de ponto":"🗓️","GUIA DO FGTS":"🏦","ORDEM DE SERVIÇO":"📋","PERIODICOS":"🩺"}

        col_sel_g, col_func_g = st.columns([1, 1])
        with col_sel_g:
            pasta_sel = st.selectbox(
                "📁 Pasta",
                _pastas_disp,
                format_func=lambda p: f"{_icones_g.get(p,'📁')} {p}",
                key="arqdig_pasta_global",
            )
        with col_func_g:
            try:
                from utils.db import get_connection as _gc_g
            except ImportError:
                from db import get_connection as _gc_g
            try:
                with _gc_g() as _conn_g:
                    _lista_funcs_g = [r[0] for r in _conn_g.execute(
                        "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                    ).fetchall()]
            except Exception:
                _lista_funcs_g = []
            func_pasta_g = st.selectbox(
                "👤 Funcionário (opcional)",
                ["— Geral (sem funcionário) —"] + _lista_funcs_g,
                key="arqdig_func_global",
            )
            _func_g = None if func_pasta_g.startswith("—") else func_pasta_g

        arquivo_g = st.file_uploader(
            f"📎 Arquivo para {_icones_g.get(pasta_sel,'📁')} {pasta_sel}",
            type=["pdf", "png", "jpg", "jpeg", "xlsx", "docx"],
            key="arqdig_arquivo_global",
        )

        if arquivo_g:
            nome_sugerido = arquivo_g.name
            if pasta_sel == "folha de ponto" and _func_g:
                from datetime import date as _dt_g
                nome_sugerido = gerar_nome_folha_ponto(_func_g, _dt_g.today().month, _dt_g.today().year)
            elif pasta_sel == "GUIA DO FGTS" and _func_g:
                from datetime import date as _dt_g
                nome_sugerido = gerar_nome_guia_fgts(_func_g, _dt_g.today().month, _dt_g.today().year)
            elif pasta_sel == "CNH" and _func_g:
                nome_sugerido = gerar_nome_cnh(_func_g)
            elif pasta_sel == "ORDEM DE SERVIÇO" and _func_g:
                nome_sugerido = gerar_nome_ordem_servico(_func_g)
            elif pasta_sel == "PERIODICOS" and _func_g:
                from datetime import date as _dt_g
                nome_sugerido = gerar_nome_periodico(_func_g, "Exame", _dt_g.today().year)

            nome_final = st.text_input(
                "📝 Nome do arquivo", value=nome_sugerido, key="arqdig_nome_global"
            )

            if st.button(f"💾 Salvar em {pasta_sel}", key="arqdig_salvar_global", type="primary"):
                with st.spinner(f"💾 Salvando em {pasta_sel}..."):
                    try:
                        if not _PASTAS_GLOBAIS_OK:
                            st.error("❌ Módulo de pastas globais não disponível.")
                        else:
                            garantir_pastas_globais()
                            caminho = salvar_em_pasta_global(
                                pasta_sel,
                                nome_final or arquivo_g.name,
                                arquivo_g.read(),
                                subfuncionario=_func_g,
                            )
                            st.success(
                                f"✅ Arquivo salvo: `{caminho.name}` "
                                f"em **{pasta_sel}**"
                                + (f" → {_func_g}" if _func_g else "")
                            )
                    except Exception as _e_g:
                        logger.exception("arquivo_digital: erro ao salvar em pasta global")
                        st.error(f"❌ Erro ao salvar: {_e_g}")

        # Listar arquivos da pasta selecionada
        st.markdown("---")
        st.markdown(f"**📂 Arquivos em {_icones_g.get(pasta_sel,'📁')} {pasta_sel}:**")
        try:
            if _PASTAS_GLOBAIS_OK:
                _arqs_g = listar_pasta_global(pasta_sel)
                if not _arqs_g:
                    st.info(f"Nenhum arquivo em {pasta_sel} ainda.")
                else:
                    import pandas as pd
                    _df_g = pd.DataFrame(_arqs_g)[["funcionario","nome","tamanho_kb","data_mod"]]
                    _df_g.columns = ["Funcionário","Arquivo","Tamanho (KB)","Modificado"]
                    st.dataframe(_df_g, use_container_width=True, hide_index=True)

                    st.link_button(
                        f"📂 Abrir no Drive",
                        url=_DRIVE_URL_GLOBAL,
                        use_container_width=True,
                    )
        except Exception as _e_list:
            st.warning(f"Não foi possível listar a pasta: {_e_list}")

    # ── ABA PASTAS POR CATEGORIA ──────────────────────────────────────────
    with tab_pastas:
        st.markdown("### 📂 Organização de Arquivos por Categoria Global")
        st.caption(
            "Pastas físicas em `exports/` organizadas por tipo de documento SST. "
            "Complementa a pasta individual de cada funcionário em `exports/funcionarios/`."
        )
        if _UPLOADS_MGR:
            _garantir_pastas()
            _widget_pastas()
        else:
            st.info("Módulo `uploads_manager` não disponível.")
