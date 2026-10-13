# -*- coding: utf-8 -*-
"""Configurações → 🔗 Integrações: e-mail (SMTP) e webhooks (avisos a sistemas externos)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils import webhooks as wh
except ImportError:
    import webhooks as wh

try:
    from utils import email_envio as em
except ImportError:
    import email_envio as em


def _secao_email() -> None:
    st.markdown("#### ✉️ E-mail")
    st.caption("Usado para enviar aviso e recibo de férias e contratos ao funcionário "
               "(o e-mail dele fica no cadastro). Gmail: servidor smtp.gmail.com, porta 587 e uma "
               "**senha de app** gerada na conta Google.")
    cfg = em.configuracao()
    if cfg["origem"] == "secrets":
        st.info(f"Configurado pelos Secrets do servidor ({cfg['usuario']}). Para mudar, edite a seção [email].")
    else:
        with st.form("form_email_cfg"):
            c1, c2 = st.columns([3, 1])
            host = c1.text_input("Servidor SMTP", value=cfg["host"], placeholder="smtp.gmail.com")
            porta = c2.number_input("Porta", value=int(cfg["porta"] or 587), min_value=1, max_value=65535, step=1)
            c3, c4 = st.columns(2)
            usuario = c3.text_input("Usuário", value=cfg["usuario"], placeholder="rh@empresa.com.br")
            senha = c4.text_input("Senha", type="password",
                                  placeholder="(guardada — deixe vazio para manter)" if cfg["senha"] else "")
            remetente = st.text_input("Remetente (opcional)", value=cfg["remetente"] if cfg["remetente"] != cfg["usuario"] else "",
                                      placeholder="Se vazio, usa o usuário")
            if st.form_submit_button("💾 Salvar e-mail", type="primary"):
                try:
                    em.salvar_configuracao(host, porta, usuario, senha, remetente)
                    st.success("Configuração salva.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
                except Exception as e:
                    _exibir_erro(e, ctx="salvar a configuração de e-mail")
    if em.configurado():
        t1, t2 = st.columns([3, 1], vertical_alignment="bottom")
        destino = t1.text_input("Testar: enviar e-mail para", key="email_teste_para")
        if t2.button("✉️ Enviar teste", key="email_teste_btn", width="stretch"):
            try:
                em.enviar(destino, "Teste — Sistema Kitagawa", "E-mail de teste do Sistema Kitagawa: está funcionando.")
                st.success(f"✅ Enviado para {destino}.")
            except Exception as e:
                st.error(f"❌ Não foi possível enviar. Motivo: {e}")


def _secao_webhooks() -> None:
    st.markdown("#### 🔗 Webhooks")
    st.caption("Avisa outro sistema (planilha, automação, contabilidade) quando algo acontece no RH. "
               "O sistema envia um POST em JSON para o endereço cadastrado.")
    try:
        lista = wh.listar()
    except Exception as e:
        _exibir_erro(e, ctx="ler os webhooks")
        return

    with st.form("form_webhook_novo", clear_on_submit=True):
        c1, c2 = st.columns(2)
        nome = c1.text_input("Nome", placeholder="Ex.: Planilha de admissões")
        evento = c2.selectbox("Quando avisar", list(wh.EVENTOS), format_func=lambda e: wh.EVENTOS[e])
        url = st.text_input("Endereço (URL)", placeholder="https://...")
        secret = st.text_input("Segredo (opcional)", type="password",
                               help="Se preenchido, cada envio leva o cabeçalho X-Kitagawa-Signature "
                                    "(HMAC-SHA256 do corpo) para o outro sistema conferir a origem.")
        if st.form_submit_button("➕ Cadastrar webhook", type="primary"):
            try:
                wh.cadastrar(nome, url, evento, secret)
                st.success("Webhook cadastrado.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
            except Exception as e:
                _exibir_erro(e, ctx="cadastrar o webhook")

    if not lista:
        st.info("Nenhum webhook cadastrado.")
        return

    st.dataframe(
        pd.DataFrame([{"Nome": w["nome"], "Evento": wh.EVENTOS.get(w["evento"], w["evento"]),
                       "Endereço": w["url"], "Ativo": "Sim" if w["ativo"] else "Não"} for w in lista]),
        hide_index=True, width="stretch",
    )
    c1, c2 = st.columns([2, 1])
    alvo = c1.selectbox("Remover webhook", lista, format_func=lambda w: f"{w['nome']} — {w['url']}",
                        key="wh_rem_sel")
    st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
    confirmar = st.checkbox("Confirmar remoção do webhook", key="wh_rem_conf")
    if c2.button("🗑️ Remover", key="wh_rem_btn", type="secondary", disabled=not confirmar):
        try:
            wh.remover(alvo["id"])
            st.rerun()
        except Exception as e:
            _exibir_erro(e, ctx="remover o webhook")

    with st.expander("📜 Últimos envios"):
        try:
            envios = wh.ultimos_envios()
        except Exception as e:
            _exibir_erro(e, ctx="ler o histórico de envios")
            envios = []
        if envios:
            st.dataframe(pd.DataFrame(envios).rename(columns={
                "quando": "Quando", "webhook": "Webhook", "evento": "Evento",
                "status": "Resposta HTTP", "resposta": "Detalhe"}), hide_index=True, width="stretch")
        else:
            st.caption("Nenhum envio ainda.")


def aba_integracoes() -> None:
    _secao_email()
    st.divider()
    _secao_webhooks()
