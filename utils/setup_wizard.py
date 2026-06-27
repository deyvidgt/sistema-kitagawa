# -*- coding: utf-8 -*-
"""
utils/setup_wizard.py
=====================
Wizard de configuração inicial do sistema.

Guia o administrador pelos passos mínimos para colocar o sistema em produção:
  Passo 0 — Dados da empresa
  Passo 1 — Jornada e ponto
  Passo 2 — Confirmação

Detecta automaticamente se o sistema já foi configurado
(chave `empresa_nome` presente em `configuracoes`).
"""
from __future__ import annotations

import logging

import streamlit as st

try:
    from utils.db_config import get_configuracao, set_configuracao
except ImportError:
    from db_config import get_configuracao, set_configuracao

logger = logging.getLogger(__name__)

# Chave usada para detectar se o wizard foi concluído
_CHAVE_CONCLUIDO = "wizard_concluido"

# Passo atual no session_state
_SK_PASSO = "_wizard_passo"


def wizard_concluido() -> bool:
    """True se o setup inicial já foi feito."""
    return bool(get_configuracao(_CHAVE_CONCLUIDO))


def _salvar_empresa(nome: str, cnpj: str, endereco: str) -> None:
    set_configuracao("empresa_nome", nome.strip())
    set_configuracao("empresa_cnpj", cnpj.strip())
    set_configuracao("empresa_endereco", endereco.strip())


def _salvar_jornada(horas: int, inicio: str, fim: str, intervalo: int) -> None:
    set_configuracao("jornada_padrao", str(horas))
    set_configuracao("horario_inicio", inicio)
    set_configuracao("horario_fim", fim)
    set_configuracao("intervalo_almoco_min", str(intervalo))


# ─── Passos ──────────────────────────────────────────────────────────────────

def _passo_empresa() -> None:
    st.markdown("### 1 de 3 — Dados da Empresa")
    st.info(
        "Estas informações aparecem nos PDFs de contratos, folhas e relatórios.",
        icon="ℹ️",
    )

    nome_atual = get_configuracao("empresa_nome", "")
    cnpj_atual = get_configuracao("empresa_cnpj", "")
    end_atual  = get_configuracao("empresa_endereco", "")

    nome     = st.text_input("Nome / Razão Social *", value=nome_atual, key="wiz_emp_nome")
    cnpj     = st.text_input("CNPJ", value=cnpj_atual, placeholder="00.000.000/0001-00",
                              key="wiz_emp_cnpj")
    endereco = st.text_input("Endereço completo", value=end_atual, key="wiz_emp_end")

    col_prox, _ = st.columns([1, 3])
    with col_prox:
        if st.button("Próximo →", type="primary", key="wiz_btn_emp",
                     use_container_width=True, disabled=not nome.strip()):
            _salvar_empresa(nome, cnpj, endereco)
            st.session_state[_SK_PASSO] = 1
            st.rerun()


def _passo_jornada() -> None:
    st.markdown("### 2 de 3 — Jornada e Ponto")
    st.info(
        "Define os padrões usados no espelho de ponto e cálculo de horas extras.",
        icon="ℹ️",
    )

    horas_atual    = int(get_configuracao("jornada_padrao", 8))
    inicio_atual   = get_configuracao("horario_inicio", "08:00")
    fim_atual      = get_configuracao("horario_fim", "17:00")
    intervalo_atual = int(get_configuracao("intervalo_almoco_min", 60))

    c1, c2 = st.columns(2)
    with c1:
        horas = st.number_input("Horas diárias", min_value=4, max_value=12,
                                value=horas_atual, step=1, key="wiz_jorn_h")
        inicio = st.text_input("Hora de entrada", value=inicio_atual,
                                placeholder="08:00", key="wiz_jorn_ini")
    with c2:
        intervalo = st.number_input("Intervalo almoço (min)", min_value=0,
                                    max_value=120, value=intervalo_atual,
                                    step=15, key="wiz_jorn_int")
        fim = st.text_input("Hora de saída", value=fim_atual,
                             placeholder="17:00", key="wiz_jorn_fim")

    col_ant, col_prox, _ = st.columns([1, 1, 2])
    with col_ant:
        if st.button("← Voltar", key="wiz_btn_jorn_v", use_container_width=True):
            st.session_state[_SK_PASSO] = 0
            st.rerun()
    with col_prox:
        if st.button("Próximo →", type="primary", key="wiz_btn_jorn",
                     use_container_width=True):
            _salvar_jornada(horas, inicio, fim, intervalo)
            st.session_state[_SK_PASSO] = 2
            st.rerun()


def _passo_confirmacao() -> None:
    st.markdown("### 3 de 3 — Confirmar Configuração")

    nome_emp = get_configuracao("empresa_nome", "—")
    cnpj_emp = get_configuracao("empresa_cnpj", "—")
    jornada  = get_configuracao("jornada_padrao", "—")
    inicio   = get_configuracao("horario_inicio", "—")
    fim      = get_configuracao("horario_fim", "—")
    intervalo = get_configuracao("intervalo_almoco_min", "—")

    st.success("Tudo pronto! Revise os dados e clique em **Concluir**.")

    st.markdown("**Empresa**")
    st.table({
        "Campo": ["Razão Social", "CNPJ"],
        "Valor": [nome_emp, cnpj_emp],
    })

    st.markdown("**Jornada**")
    st.table({
        "Campo": ["Horas/dia", "Entrada", "Saída", "Intervalo"],
        "Valor": [f"{jornada}h", inicio, fim, f"{intervalo} min"],
    })

    col_ant, col_ok, _ = st.columns([1, 1, 2])
    with col_ant:
        if st.button("← Voltar", key="wiz_btn_conf_v", use_container_width=True):
            st.session_state[_SK_PASSO] = 1
            st.rerun()
    with col_ok:
        if st.button("✅ Concluir", type="primary", key="wiz_btn_ok",
                     use_container_width=True):
            set_configuracao(_CHAVE_CONCLUIDO, "1")
            st.session_state[_SK_PASSO] = 0
            st.balloons()
            st.success("Sistema configurado! Você já pode usar todos os módulos.")
            st.rerun()


# ─── ABA PÚBLICA ─────────────────────────────────────────────────────────────

def aba_setup_wizard() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "Configuração Inicial",
        subtitulo="Configure os dados essenciais para começar a usar o sistema.",
        icone="⚙️",
    )

    if wizard_concluido():
        st.success("✅ Sistema configurado. Para alterar, edite os campos abaixo e clique em Concluir novamente.")
        # Permite reconfigurar sem forçar o passo
        if "wiz_reconfig" not in st.session_state:
            if st.button("🔄 Reconfigurar", key="wiz_reconf_btn"):
                st.session_state["wiz_reconfig"] = True
                st.session_state[_SK_PASSO] = 0
                st.rerun()
            return

    # Barra de progresso
    passo = st.session_state.get(_SK_PASSO, 0)
    passos = ["Empresa", "Jornada", "Confirmar"]
    st.progress((passo + 1) / len(passos),
                text=f"Passo {passo + 1} de {len(passos)}: {passos[passo]}")
    st.divider()

    if passo == 0:
        _passo_empresa()
    elif passo == 1:
        _passo_jornada()
    else:
        _passo_confirmacao()
