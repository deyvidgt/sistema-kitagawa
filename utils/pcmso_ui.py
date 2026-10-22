# -*- coding: utf-8 -*-
"""
utils/pcmso_ui.py
Camada de apresentação Streamlit — PGRTR, PCMSO e LTCAT.
Contém as seções de interface e aba_pcmso().
"""
from __future__ import annotations

from html import escape as _esc_html
import io
import logging
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

from utils.download_utils import download_button as _dl_btn

try:
    from utils.pcmso import _DOCS, _DOC_INFO, _ENQUADRAMENTO_OPTS, _EXAMES_PADRAO, _FUNCOES_PADRAO_PGRTR, _RISCOS_PADRAO, _TIPOS_EXAME, _TIPOS_EXAME_LABEL, _badge_vigencia, _calcular_status_vigencia, _exportar_periodicidade_excel, _get_bytes_documento, _get_medico, _listar_documentos, _listar_funcoes, _remover_documento, _salvar_documento, _salvar_funcoes, _salvar_medico
except ImportError:
    from pcmso import _DOCS, _DOC_INFO, _ENQUADRAMENTO_OPTS, _EXAMES_PADRAO, _FUNCOES_PADRAO_PGRTR, _RISCOS_PADRAO, _TIPOS_EXAME, _TIPOS_EXAME_LABEL, _badge_vigencia, _calcular_status_vigencia, _exportar_periodicidade_excel, _get_bytes_documento, _get_medico, _listar_documentos, _listar_funcoes, _remover_documento, _salvar_documento, _salvar_funcoes, _salvar_medico

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÕES DA INTERFACE
# ─────────────────────────────────────────────────────────────────────────────

def _secao_painel_vigencia() -> None:
    """Cards de status de vigência dos 3 documentos."""
    docs = _listar_documentos()
    # Pega o mais recente de cada tipo
    mais_recentes: dict[str, dict] = {}
    for d in docs:
        if d["tipo"] not in mais_recentes:
            mais_recentes[d["tipo"]] = d

    cols = st.columns(3)
    for i, tipo in enumerate(_DOCS):
        info = _DOC_INFO[tipo]
        doc = mais_recentes.get(tipo)
        with cols[i]:
            status, dias, cor = _calcular_status_vigencia(
                doc["data_fim"] if doc else None
            )
            st.markdown(
                f"""
                <div style="border:2px solid {cor};border-radius:10px;padding:14px 12px;
                            background:{'rgba(220,50,50,.08)' if status in ('vencido','critico') else 'var(--card-bg, #f8fff8)'};
                            margin-bottom:6px;">
                  <div style="font-size:26px;text-align:center">{info['icone']}</div>
                  <div style="font-weight:700;font-size:14px;text-align:center">{tipo}</div>
                  <div style="font-size:11px;color:#666;text-align:center;margin-bottom:8px">
                      {info['nome_completo'][:38]}…</div>
                  <div style="text-align:center;font-size:12px;font-weight:600;color:{cor}">
                      {_badge_vigencia(doc['data_fim'] if doc else None)}
                  </div>
                  {'<div style="font-size:11px;text-align:center;color:#666;margin-top:4px">Vigência: '
                   + (doc['data_inicio'] or '—') + ' → ' + (doc['data_fim'] or '—') + '</div>'
                   if doc else '<div style="font-size:11px;text-align:center;color:#aaa">Nenhum documento cadastrado</div>'}
                </div>
                """,
                unsafe_allow_html=True,
            )


def _secao_upload(tipo: str) -> None:
    """Formulário de upload de um documento SST."""
    info = _DOC_INFO[tipo]
    st.markdown(f"#### {info['icone']} Novo documento — {tipo}")
    st.caption(f"**{info['nome_completo']}** · {info['base_legal']}")

    with st.form(key=f"form_upload_{tipo}", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            ano_base = st.number_input(
                "Ano base", min_value=2020, max_value=2035,
                value=date.today().year, step=1, key=f"ano_{tipo}"
            )
            data_inicio = st.date_input(
                "Início da vigência", value=date.today(), key=f"inicio_{tipo}", format="DD/MM/YYYY"
            )
        with col2:
            data_fim = st.date_input(
                "Fim da vigência",
                value=date.today() + timedelta(days=365),
                key=f"fim_{tipo}", format="DD/MM/YYYY"
            )
            resp_nome = st.text_input(
                "Responsável técnico (nome)",
                placeholder="Ex.: Dr. Denilson Barbosa de Paula" if tipo == "PCMSO"
                            else "Ex.: Eng. Bárbara R. Menezes",
                key=f"resp_nome_{tipo}"
            )

        resp_reg = st.text_input(
            "Registro profissional (CRM / CREA)",
            placeholder="Ex.: CRM 32861 MG" if tipo == "PCMSO" else "CREA 5069952796 SP",
            key=f"resp_reg_{tipo}"
        )
        obs = st.text_area("Observações", height=68, key=f"obs_{tipo}")

        arquivo = st.file_uploader(
            f"📎 Arquivo PDF do {tipo}",
            type=["pdf"],
            key=f"arq_{tipo}",
        )

        salvar = st.form_submit_button(f"💾 Salvar {tipo}", type="primary",
                                       width="stretch")

    if salvar:
        if not arquivo:
            st.error("Selecione um arquivo PDF antes de salvar.")
            return
        usuario = st.session_state.get("usuario_logado", "sistema")
        doc_id = _salvar_documento(
            tipo=tipo,
            ano_base=int(ano_base),
            data_inicio=data_inicio.isoformat(),
            data_fim=data_fim.isoformat(),
            responsavel_nome=resp_nome,
            responsavel_registro=resp_reg,
            arquivo_nome=arquivo.name,
            arquivo_bytes=arquivo.read(),
            arquivo_mime=arquivo.type or "application/pdf",
            usuario=usuario,
            observacoes=obs,
        )
        if doc_id:
            st.success(f"✅ {tipo} salvo com sucesso! (ID {doc_id})")
            st.rerun()
        else:
            st.error(f"❌ Não foi possível salvar o documento {tipo}. Verifique os logs do sistema.")


def _secao_lista_documentos(tipo: str) -> None:
    """Lista os documentos de um tipo com opções de download e remoção."""
    docs = _listar_documentos(tipo)
    if not docs:
        st.info(f"Nenhum documento {tipo} cadastrado ainda.")
        return

    for doc in docs:
        status, dias, cor = _calcular_status_vigencia(doc["data_fim"])
        with st.expander(
            f"{_badge_vigencia(doc['data_fim'])}  ·  Ano {doc['ano_base'] or '—'}  "
            f"·  {doc['arquivo_nome'] or 'sem arquivo'}  "
            f"·  {doc['tamanho_kb'] or 0:.0f} KB",
            expanded=(status in ("vencido", "critico")),
        ):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown(f"**Vigência:** {doc['data_inicio']} → {doc['data_fim']}")
                st.markdown(f"**Responsável:** {doc['responsavel_nome'] or '—'} "
                            f"({doc['responsavel_registro'] or '—'})")
                st.markdown(f"**Upload:** {doc['data_upload']} por {doc['usuario_upload'] or '—'}")
                if doc["observacoes"]:
                    st.caption(f"📝 {doc['observacoes']}")
            with c2:
                # Download
                arq_bytes = _get_bytes_documento(doc["id"])
                if arq_bytes:
                    _dl_btn(
                        f"⬇️ Baixar {doc['arquivo_nome']}",
                        data=arq_bytes,
                        file_name=doc["arquivo_nome"],
                        mime="application/pdf",
                        width="stretch",
                    )
                # Botão médico (só PCMSO)
                if tipo == "PCMSO":
                    if st.button("🩺 Editar Médico", key=f"btn_med_{doc['id']}",
                                 width="stretch"):
                        st.session_state[f"_editar_medico_{doc['id']}"] = True
                # Remoção
                if st.button("🗑️ Remover", key=f"rem_{doc['id']}",
                             width="stretch"):
                    st.session_state[f"_confirmar_rem_{doc['id']}"] = True

            # Confirmação de remoção
            if st.session_state.get(f"_confirmar_rem_{doc['id']}"):
                st.warning("⚠️ Confirmar remoção? Esta ação não pode ser desfeita.")
                cc1, cc2 = st.columns(2)
                with cc1:
                    if st.button("✅ Confirmar", key=f"conf_rem_{doc['id']}",
                                 type="primary"):
                        _remover_documento(doc["id"])
                        st.session_state.pop(f"_confirmar_rem_{doc['id']}", None)
                        st.rerun()
                with cc2:
                    if st.button("❌ Cancelar", key=f"canc_rem_{doc['id']}"):
                        st.session_state.pop(f"_confirmar_rem_{doc['id']}", None)
                        st.rerun()

            # Edição de médico (PCMSO)
            if tipo == "PCMSO" and st.session_state.get(f"_editar_medico_{doc['id']}"):
                _form_medico(doc["id"])


def _form_medico(doc_id: int) -> None:
    """Formulário inline de cadastro do médico responsável pelo PCMSO."""
    med = _get_medico(doc_id) or {}
    st.markdown("---")
    st.markdown("##### 🩺 Médico Responsável pelo PCMSO")
    with st.form(key=f"form_medico_{doc_id}", clear_on_submit=False):
        c1, c2 = st.columns(2)
        with c1:
            nome = st.text_input("Nome", value=med.get("nome_medico", ""),
                                 placeholder="Dr. Denilson Barbosa de Paula")
            crm  = st.text_input("CRM", value=med.get("crm", ""),
                                 placeholder="32861 MG")
        with c2:
            tel  = st.text_input("Telefone", value=med.get("telefone", ""),
                                 placeholder="(34) 3413-1459")
            email = st.text_input("E-mail", value=med.get("email", ""))
        vi = st.text_input("Vigência início (YYYY-MM-DD)",
                           value=med.get("vigencia_inicio", ""))
        vf = st.text_input("Vigência fim (YYYY-MM-DD)",
                           value=med.get("vigencia_fim", ""))
        ok = st.form_submit_button("💾 Salvar Médico", type="primary")
    if ok:
        if _salvar_medico(doc_id, nome, crm, tel, email, vi, vf):
            st.success("✅ Médico salvo.")
            st.session_state.pop(f"_editar_medico_{doc_id}", None)
            st.rerun()
        else:
            st.error("❌ Não foi possível salvar o médico responsável. Verifique os logs do sistema.")


def _secao_funcoes_pcmso() -> None:
    """Gerencia as funções/cargos cobertos pelo PCMSO mais recente."""
    import json as _json

    docs_pcmso = _listar_documentos("PCMSO")
    if not docs_pcmso:
        st.info("Cadastre um documento PCMSO primeiro.")
        return

    doc_opts = {
        f"PCMSO {d['ano_base']} — {d['data_inicio']} → {d['data_fim']}": d["id"]
        for d in docs_pcmso
    }
    sel = st.selectbox("Selecionar PCMSO", list(doc_opts.keys()),
                       key="pcmso_sel_doc_func")
    doc_id = doc_opts[sel]

    # Médico responsável (readonly)
    med = _get_medico(doc_id)
    if med:
        st.info(
            f"🩺 **Médico:** {med['nome_medico']} · CRM {med['crm']} · "
            f"☎️ {med['telefone'] or '—'}"
        )

    funcoes = _listar_funcoes(doc_id)

    # Tabela de funções existentes
    if funcoes:
        st.markdown(f"**{len(funcoes)} função(ões) cadastrada(s):**")
        df_view = pd.DataFrame([{
            "Função":         f["funcao"],
            "CBO":            f.get("cbo", ""),
            "Setor":          f.get("setor", ""),
            "Masc.":          f["total_masc"],
            "Fem.":           f["total_fem"],
            "Total":          f["total_masc"] + f["total_fem"],
            "Exames":         len(f["exames"]),
            "Freq. (m)":      f["frequencia_meses"],
            "Apos. Especial": f.get("aposentadoria_especial", "")[:35],
        } for f in funcoes])
        st.dataframe(df_view, width="stretch", hide_index=True)

        # Exportação
        xls_bytes = _exportar_periodicidade_excel(funcoes)
        _dl_btn(
            "📥 Exportar Planilha de Periodicidade (.xlsx)",
            data=xls_bytes,
            file_name=f"periodicidade_exames_{date.today()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
        )
    else:
        st.info("Nenhuma função cadastrada para este PCMSO ainda.")

    st.markdown("---")
    st.markdown("##### ➕ Adicionar / atualizar função")

    # Atalho: importar cargos do PGRTR vigente
    with st.expander("⚡ Importar cargos padrão do PGRTR Kitagawa"):
        st.caption(
            "Pré-carrega os 8 cargos identificados no PGRTR 2025/2026 "
            "(Tratoristas, Operadores, Motoristas, Mecânicos)."
        )
        if st.button("📋 Importar todos os cargos do PGRTR", width="stretch"):
            cargos_importados = []
            for cargo in _FUNCOES_PADRAO_PGRTR:
                cargos_importados.append({
                    "funcao": cargo["funcao"],
                    "cbo": cargo["cbo"],
                    "setor": "Rural / Agricultura",
                    "total_masc": cargo["qtd"],
                    "total_fem": 0,
                    "riscos": [
                        "Ruído contínuo ou intermitente",
                        "Vibração de corpo inteiro (VCI — aren)",
                        "Radiação Ultravioleta",
                        "Intempéries (sol / chuva)",
                        "Mecânicos / acidentes em geral",
                        "Animais Peçonhentos",
                        "Risco ergonômico",
                    ],
                    "exames": _EXAMES_PADRAO,
                    "frequencia_meses": 12,
                    "tipos_exame": _TIPOS_EXAME,
                    "aposentadoria_especial": "Não ensejador de aposentadoria especial",
                })
            existentes = {f["funcao"] for f in funcoes}
            novos = [c for c in cargos_importados if c["funcao"] not in existentes]
            if novos:
                if _salvar_funcoes(doc_id, funcoes + novos):
                    st.success(f"✅ {len(novos)} cargo(s) importado(s) do PGRTR.")
                    st.rerun()
            else:
                st.info("Todos os cargos do PGRTR já estão cadastrados.")

    with st.form("form_funcao_pcmso", clear_on_submit=True):
        c1, c2, c3 = st.columns([3, 2, 2])
        with c1:
            funcao = st.text_input("Função / Cargo *",
                                   placeholder="Ex.: Tratorista")
            setor  = st.text_input("Setor / Ambiente",
                                   placeholder="Ex.: Ambiente Externo (Cana)")
        with c2:
            cbo = st.text_input("CBO",
                                placeholder="Ex.: 641015",
                                help="Código Brasileiro de Ocupações")
            total_masc = st.number_input("Qtd. Masc.", min_value=0, value=0, step=1)
        with c3:
            total_fem  = st.number_input("Qtd. Fem.",  min_value=0, value=0, step=1)

        exames_sel = st.multiselect(
            "Exames complementares obrigatórios",
            options=_EXAMES_PADRAO,
            default=_EXAMES_PADRAO, placeholder="Escolha uma ou mais opções",
        )
        riscos_sel = st.multiselect(
            "Riscos ocupacionais",
            options=_RISCOS_PADRAO,
            default=["Ruído contínuo ou intermitente",
                     "Mecânicos / acidentes em geral",
                     "Radiação Ultravioleta", "Intempéries (sol / chuva)"], placeholder="Escolha uma ou mais opções",
        )
        enquadramento = st.selectbox(
            "Enquadramento — Aposentadoria Especial (LTCAT / IN INSS 77/2015)",
            options=_ENQUADRAMENTO_OPTS,
            index=0,
            help="Resultado do LTCAT para esta função",
        )
        freq = st.selectbox("Frequência dos periódicos",
                            [6, 12, 24, 36], index=1,
                            format_func=lambda x: f"{x} meses")
        tipos = st.multiselect("Tipos de exame", _TIPOS_EXAME,
                               default=_TIPOS_EXAME,
                               format_func=lambda x: f"{x} — {_TIPOS_EXAME_LABEL[x]}", placeholder="Escolha uma ou mais opções")
        salvar_f = st.form_submit_button("💾 Salvar Função", type="primary",
                                         width="stretch")

    if salvar_f:
        if not funcao.strip():
            st.error("Informe o nome da função.")
            return
        nova = [{
            "funcao": funcao.strip(),
            "cbo": cbo.strip(),
            "setor": setor.strip(),
            "total_masc": int(total_masc),
            "total_fem": int(total_fem),
            "riscos": riscos_sel,
            "exames": exames_sel,
            "frequencia_meses": freq,
            "tipos_exame": tipos,
            "aposentadoria_especial": enquadramento,
        }]
        # Mescla com as existentes (substitui se mesmo nome)
        existentes = [f for f in funcoes if f["funcao"] != funcao.strip()]
        if _salvar_funcoes(doc_id, existentes + nova):
            st.success(f"✅ Função '{funcao}' salva.")
            st.rerun()
        else:
            st.error(f"❌ Não foi possível salvar a função '{funcao}'. Verifique os logs do sistema.")


def _secao_planilha_periodicidade() -> None:
    """Exibe e exporta a planilha de periodicidade de exames."""
    docs_pcmso = _listar_documentos("PCMSO")
    if not docs_pcmso:
        st.info("Cadastre um PCMSO com funções para gerar a planilha.")
        return

    doc_opts = {
        f"PCMSO {d['ano_base']} — {d['data_inicio']} → {d['data_fim']}": d["id"]
        for d in docs_pcmso
    }
    sel = st.selectbox("Selecionar PCMSO", list(doc_opts.keys()),
                       key="pcmso_sel_planilha")
    doc_id = doc_opts[sel]
    funcoes = _listar_funcoes(doc_id)

    if not funcoes:
        st.info("Nenhuma função cadastrada para este PCMSO.")
        return

    # Renderiza tabela estilo PCMSO
    st.markdown("### 📋 Planilha de Periodicidade dos Exames")

    for f in funcoes:
        total = f["total_masc"] + f["total_fem"]
        riscos_txt = ", ".join(f["riscos"]) if f["riscos"] else "—"
        exames = f["exames"] or ["—"]
        tipos  = f["tipos_exame"]

        st.markdown(
            f"<div style='background:#1565C0;color:#fff;padding:7px 12px;"
            f"border-radius:6px 6px 0 0;font-weight:700;font-size:13px'>"
            f"{_esc_html(str(f['funcao'].upper()))}"
            f"{_esc_html(str((' — ' + f['setor']) if f.get('setor') else ''))}"
            f"</div>",
            unsafe_allow_html=True,
        )

        # Cabeçalho da mini-tabela
        cols_h = st.columns([1, 1, 1, 3, 6, 2, 1, 1, 1, 1, 1])
        for lbl, col in zip(
            ["Masc.", "Fem.", "Total", "Riscos", "Exame",
             "Freq.", "AD", "PR", "RT", "MR", "DM"],
            cols_h
        ):
            col.markdown(f"<small><b>{lbl}</b></small>", unsafe_allow_html=True)

        for i, ex in enumerate(exames):
            cols_r = st.columns([1, 1, 1, 3, 6, 2, 1, 1, 1, 1, 1])
            vals = [
                f["total_masc"] if i == 0 else "",
                f["total_fem"]  if i == 0 else "",
                total           if i == 0 else "",
                riscos_txt      if i == 0 else "",
                ex,
                f"{f['frequencia_meses']}m",
                "✓" if "AD" in tipos else "",
                "✓" if "PR" in tipos else "",
                "✓" if "RT" in tipos else "",
                "✓" if "MR" in tipos else "",
                "✓" if "DM" in tipos else "",
            ]
            for col, v in zip(cols_r, vals):
                col.markdown(f"<small>{v}</small>", unsafe_allow_html=True)

        st.markdown("<div style='margin-bottom:14px'></div>", unsafe_allow_html=True)

    # Legenda
    st.caption(
        "**AD** = Admissional · **PR** = Periódico · **RT** = Retorno ao Trabalho · "
        "**MR** = Mudança de Risco · **DM** = Demissional"
    )

    xls_bytes = _exportar_periodicidade_excel(funcoes)
    _dl_btn(
        "📥 Exportar Planilha (.xlsx)",
        data=xls_bytes,
        file_name=f"periodicidade_exames_{date.today()}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def _secao_arquivos_pasta() -> None:
    """Arquivos da pasta PGRTR-PCMSO-LTCAT (disco + Google Drive), inclusive os
    que foram postos direto no Drive sem passar pelo cadastro acima."""
    try:
        from utils.uploads_manager import listar_pasta_global, widget_baixar_arquivo, url_drive, pasta_global
    except ImportError:
        from uploads_manager import listar_pasta_global, widget_baixar_arquivo, url_drive, pasta_global
    st.markdown("### 📂 Arquivos na pasta PGRTR-PCMSO-LTCAT")
    st.caption("Tudo o que está na pasta, inclusive o que foi enviado direto ao Drive. "
               "Para o documento entrar no painel de vigência, cadastre-o em ➕ Novo.")
    try:
        arqs = listar_pasta_global("PGRTR,PCMSO,LTCAT")
    except Exception as e:
        st.warning(f"Não foi possível listar a pasta: {e}")
        return
    if not arqs:
        st.info("Nenhum arquivo na pasta ainda.")
    else:
        df = pd.DataFrame(arqs)[["ano", "nome", "tamanho_kb", "data_mod"]]
        df.columns = ["Ano", "Arquivo", "Tamanho (KB)", "Modificado"]
        st.dataframe(df, width="stretch", hide_index=True)
        widget_baixar_arquivo(arqs, "pcmso_baixar_pasta")
    url = url_drive(pasta_global("PGRTR,PCMSO,LTCAT"))
    if url:
        st.link_button("📂 Abrir no Drive", url=url, width="stretch")


def aba_pcmso() -> None:
    """Aba principal de gestão de PGRTR, PCMSO e LTCAT."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "PGRTR · PCMSO · LTCAT — Programas de SST",
        subtitulo=(
            "Gestão dos Programas Técnicos de Segurança e Saúde no Trabalho  ·  "
            "NR-07 · NR-09 · Art. 58 Lei 8.213/91"
        ),
        icone="🩺",
    )

    # ── Painel de vigência ──────────────────────────────────────────────────
    _secao_painel_vigencia()
    st.markdown("---")

    # ── Tabs principais ─────────────────────────────────────────────────────
    tab_docs, tab_pcmso, tab_planilha = st.tabs([
        "📁 Documentos",
        "🩺 Dados do PCMSO",
        "📋 Planilha de Periodicidade",
    ])

    # ── Tab 1: Documentos ───────────────────────────────────────────────────
    with tab_docs:
        for tipo in _DOCS:
            info = _DOC_INFO[tipo]
            st.markdown(
                f"### {info['icone']} {tipo} — {info['nome_completo']}"
            )
            st.caption(f"📋 {info['base_legal']}  ·  {info['descricao']}")

            sub_lista, sub_upload = st.tabs(
                [f"📂 Documentos cadastrados", f"➕ Novo {tipo}"]
            )
            with sub_lista:
                _secao_lista_documentos(tipo)
            with sub_upload:
                _secao_upload(tipo)

            st.markdown("---")

        _secao_arquivos_pasta()

    # ── Tab 2: Dados PCMSO ──────────────────────────────────────────────────
    with tab_pcmso:
        st.markdown(
            "Registre as **funções cobertas pelo PCMSO**, os exames obrigatórios "
            "por cargo, os riscos ocupacionais identificados e o médico responsável."
        )
        _secao_funcoes_pcmso()

    # ── Tab 3: Planilha ─────────────────────────────────────────────────────
    with tab_planilha:
        _secao_planilha_periodicidade()
