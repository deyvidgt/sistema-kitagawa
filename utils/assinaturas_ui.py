# -*- coding: utf-8 -*-
"""assinaturas_ui.py — Tela ✍️ Assinaturas gov.br e botão "Enviar para assinatura"."""
from __future__ import annotations

import urllib.parse

import pandas as pd
import streamlit as st

try:
    from utils import assinaturas as _a
except ImportError:
    import assinaturas as _a

try:
    from utils.ui_estilo import cabecalho_pagina
except ImportError:
    from ui_estilo import cabecalho_pagina

try:
    from utils.download_utils import download_button as _dl_btn
except ImportError:
    _dl_btn = st.download_button


def _usuario() -> str:
    return st.session_state.get("usuario_logado", "") or ""


def _link_wa(tel: str, texto: str) -> str:
    d = "".join(c for c in (tel or "") if c.isdigit())
    if not d:
        return ""
    if not d.startswith("55"):
        d = "55" + d
    return f"https://wa.me/{d}?text={urllib.parse.quote(texto)}"


# ─────────────────────────────────────────────────────────────────────────────
# BOTÃO PARA AS TELAS QUE GERAM PDF
# ─────────────────────────────────────────────────────────────────────────────

def _registrar_cb(tipo, funcionario, titulo, arquivo_nome, pdf, usuario) -> None:
    """on_click: roda no próximo run mesmo se o botão não for redesenhado
    (nas telas em que o PDF só aparece dentro de um `if st.button`)."""
    try:
        doc_id = _a.registrar_pendente(tipo, funcionario, titulo, arquivo_nome, pdf, usuario)
    except ValueError as e:
        st.toast(f"❌ {e}", icon="✍️")
        return
    if doc_id > 0:
        st.toast(f"✍️ Enviado para assinatura (#{doc_id}). Acompanhe em ✍️ Assinaturas gov.br.", icon="✅")
    else:
        st.toast("❌ Não foi possível registrar o documento para assinatura.", icon="✍️")


def botao_enviar_assinatura(tipo: str, funcionario: str, titulo: str, arquivo_nome: str,
                            pdf: bytes, key: str) -> None:
    st.button("✍️ Enviar para assinatura gov.br", key=key, width="stretch",
              on_click=_registrar_cb,
              args=(tipo, funcionario, titulo, arquivo_nome, pdf, _usuario()),
              help="Guarda este PDF como pendente. O funcionário assina no gov.br "
                   "(assinador.iti.br) e o RH anexa o arquivo assinado em ✍️ Assinaturas gov.br.")


# ─────────────────────────────────────────────────────────────────────────────
# TELA
# ─────────────────────────────────────────────────────────────────────────────

def _rotulo(d: dict) -> str:
    return f"#{d['id']} — {d['funcionario']} — {d['titulo']} ({str(d['criado_em'])[:10]})"


def _tab_pendentes() -> None:
    pend = _a.listar("pendente")
    if not pend:
        st.success("✅ Nenhum documento aguardando assinatura.")
        st.caption("Use o botão ✍️ **Enviar para assinatura gov.br** em Contrato PDF, Advertências, "
                   "EPI (ficha) ou Ordem de Serviço (aba Pendentes).")
        return
    st.caption(f"{len(pend)} documento(s) aguardando o funcionário assinar.")
    escolhido = st.selectbox("Documento", pend, format_func=_rotulo, key="ass_sel")
    if not escolhido:
        return
    doc_id = escolhido["id"]

    st.markdown("**1. Envie o PDF e as instruções ao funcionário**")
    c1, c2 = st.columns(2)
    pdf = _a.obter_pdf(doc_id) or b""
    with c1:
        _dl_btn("⬇️ Baixar PDF para enviar", data=pdf, file_name=escolhido["arquivo_nome"],
                mime="application/pdf", key=f"ass_dl_{doc_id}", width="stretch")
    texto = _a.instrucoes_funcionario(escolhido["funcionario"], escolhido["titulo"])
    tel = _a.telefone_funcionario(escolhido["funcionario"])
    with c2:
        link = _link_wa(tel, texto)
        if link:
            st.link_button("💬 Mandar instruções no WhatsApp", link, width="stretch")
        else:
            st.button("💬 Mandar instruções no WhatsApp", disabled=True, width="stretch",
                      key=f"ass_wa_off_{doc_id}", help="Funcionário sem telefone no cadastro.")
    with st.expander("Ver as instruções"):
        st.code(texto, language=None)
        st.caption("O PDF vai como anexo no WhatsApp, depois da mensagem.")

    st.markdown("**2. Anexe o PDF assinado que o funcionário devolveu**")
    arq = st.file_uploader("PDF assinado no gov.br", type=["pdf"], key=f"ass_up_{doc_id}")
    if arq is not None:
        dados = arq.getvalue()
        res = _a.conferir(doc_id, dados)
        for a in res["analise"]["assinaturas"]:
            selo = "🇧🇷 gov.br" if a["govbr"] else "🔐 ICP-Brasil / outro"
            st.markdown(f"- **{a['nome']}** · CPF {a['cpf'] or 'não identificado'} · {selo} "
                        f"· emissor: {a['emissor']}")
        k1, k2, k3 = st.columns(3)
        k1.metric("CPF confere", "Sim" if res["cpf_confere"] else "Não")
        k2.metric("Mesmo documento", "Sim" if res["mesmo_documento"] else "Não confirmado")
        k3.metric("Conteúdo íntegro",
                  "Sim" if any(a["integridade"] for a in res["analise"]["assinaturas"]) else "Não")
        for p in res["problemas"]:
            st.warning(f"⚠️ {p}")
        st.caption(f"Validação jurídica completa (cadeia do certificado): [{_a.URL_VALIDADOR}]"
                   f"({_a.URL_VALIDADOR}).")
        if res["analise"]["assinado"]:
            confirmar = True
            if res["problemas"]:
                confirmar = st.checkbox("Conferi o documento e quero registrar mesmo com as pendências acima",
                                        key=f"ass_conf_{doc_id}")
            if st.button("✅ Registrar como assinado", type="primary", key=f"ass_ok_{doc_id}",
                         disabled=not confirmar):
                r = _a.concluir(doc_id, dados, _usuario(), confirmar_pendencias=bool(res["problemas"]))
                if r["ok"]:
                    st.success("✅ Assinatura registrada e cópia guardada no Arquivo Digital.")
                    st.rerun()
                else:
                    st.error(f"❌ {r['erro']}")

    with st.expander("🚫 Cancelar este pedido de assinatura"):
        motivo = st.text_input("Motivo", key=f"ass_mot_{doc_id}")
        conf = st.checkbox("Confirmar cancelamento", key=f"ass_canc_conf_{doc_id}")
        if st.button("🚫 Cancelar pedido", key=f"ass_canc_{doc_id}", disabled=not conf):
            if _a.cancelar(doc_id, _usuario(), motivo):
                st.rerun()


def _tab_historico() -> None:
    docs = _a.listar()
    if not docs:
        st.info("Nenhum documento enviado para assinatura ainda.")
        return
    df = pd.DataFrame(docs)
    f1, f2 = st.columns(2)
    status = f1.multiselect("Situação", list(_a.STATUS), format_func=_a.STATUS.get, key="ass_h_st", placeholder="Todas")
    busca = f2.text_input("Funcionário", key="ass_h_busca")
    if status:
        df = df[df["status"].isin(status)]
    if busca.strip():
        df = df[df["funcionario"].str.contains(busca.strip(), case=False, na=False, regex=False)]
    st.dataframe(pd.DataFrame({
        "#": df["id"], "Situação": df["status"].map(_a.STATUS), "Funcionário": df["funcionario"],
        "Documento": df["titulo"], "Enviado em": df["criado_em"].astype(str).str[:16],
        "Assinado em": df["assinado_em"].fillna("").astype(str).str[:16],
        "Assinado por": df["signatario_nome"].fillna(""),
        "CPF confere": df["cpf_confere"].map({1: "Sim", 0: "Não"}).fillna(""),
        "Observação": df["observacao"],
    }), hide_index=True, width="stretch")

    assinados = [d for d in docs if d["status"] == "assinado"]
    if assinados:
        sel = st.selectbox("Baixar documento assinado", assinados, format_func=_rotulo, key="ass_h_sel")
        if sel:
            pdf = _a.obter_pdf(sel["id"], assinado=True)
            if pdf:
                _dl_btn("⬇️ Baixar PDF assinado", data=pdf,
                        file_name=sel["arquivo_nome"].replace(".pdf", "") + "_assinado.pdf",
                        mime="application/pdf", key=f"ass_h_dl_{sel['id']}")


def aba_assinaturas() -> None:
    cabecalho_pagina(
        "Assinaturas gov.br",
        subtitulo="Contrato, OS NR-01, advertência e ficha de EPI assinados pelo funcionário no gov.br.",
        icone="✍️",
    )
    st.info(
        "O funcionário assina com a conta gov.br dele no assinador oficial do ITI "
        f"([{_a.URL_ASSINADOR}]({_a.URL_ASSINADOR})) e devolve o PDF. O sistema confere a "
        "assinatura, o CPF e se é o mesmo documento, e arquiva no Arquivo Digital.",
        icon="ℹ️",
    )
    tab_p, tab_h = st.tabs(["⏳ Aguardando assinatura", "📚 Histórico"])
    with tab_p:
        _tab_pendentes()
    with tab_h:
        _tab_historico()
