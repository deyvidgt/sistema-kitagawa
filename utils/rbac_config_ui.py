# -*- coding: utf-8 -*-
"""
utils/rbac_config_ui.py
========================
UI de configuração de permissões RBAC — Sistema Kitagawa.

Acesso restrito a nível gestor.
"""
from __future__ import annotations

import logging

import streamlit as st

try:
    from utils.rbac import PERFIS, _ABAS_POR_PERFIL, pode_acessar, perfil_efetivo
    from utils.auth_core import _conn, _listar_usuarios
except ImportError:
    from rbac import PERFIS, _ABAS_POR_PERFIL, pode_acessar, perfil_efetivo
    from auth_core import _conn, _listar_usuarios

logger = logging.getLogger(__name__)


def _listar_usuarios_perfil() -> list[dict]:
    try:
        with _conn() as conn:
            rows = conn.execute(
                "SELECT usuario, nivel, perfil, ativo FROM usuarios_sistema ORDER BY usuario"
            ).fetchall()
        return [
            {
                "usuario": r[0],
                "nivel":   r[1],
                "perfil":  r[2] or r[1],   # fallback para nivel se perfil não definido
                "ativo":   bool(r[3]),
            }
            for r in rows
        ]
    except Exception as e:
        logger.warning("rbac_config_ui._listar_usuarios_perfil: %s", e)
        return []


def _salvar_perfil(usuario: str, perfil: str) -> tuple[bool, str]:
    if perfil not in PERFIS:
        return False, f"Perfil inválido: {perfil}"
    try:
        with _conn() as conn:
            n = conn.execute(
                "UPDATE usuarios_sistema SET perfil=? WHERE LOWER(usuario)=LOWER(?)",
                (perfil, usuario),
            ).rowcount
        if n == 0:
            return False, "Usuário não encontrado."
        return True, f"Perfil de '{usuario}' atualizado para **{PERFIS[perfil]}**."
    except Exception as e:
        return False, f"Erro: {e}"


def aba_rbac() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "Permissões por Módulo (RBAC)",
        subtitulo="Defina qual perfil cada usuário possui e quais módulos cada perfil pode acessar.",
        icone="🔐",
    )

    tab_users, tab_mapa = st.tabs(["👥 Usuários × Perfis", "📋 Mapa de Acesso"])

    with tab_users:
        _secao_usuarios()

    with tab_mapa:
        _secao_mapa()


def _secao_usuarios() -> None:
    st.markdown("Selecione o perfil de cada usuário. Clique **Salvar** para confirmar.")
    st.caption("💡 Perfil **Gestor** tem acesso total. Os demais perfis limitam quais módulos o usuário vê no menu.")

    usuarios = _listar_usuarios_perfil()
    if not usuarios:
        st.info("Nenhum usuário cadastrado.")
        return

    perfis_opts = list(PERFIS.keys())
    perfis_labels = {k: v for k, v in PERFIS.items()}

    for u in usuarios:
        if not u["ativo"]:
            continue
        perfil_atual = u["perfil"] if u["perfil"] in PERFIS else u["nivel"]
        c1, c2, c3 = st.columns([2, 3, 1])
        c1.markdown(f"**{u['usuario']}**  \n`{u['nivel']}`")
        idx = perfis_opts.index(perfil_atual) if perfil_atual in perfis_opts else 0
        novo = c2.selectbox(
            "Perfil",
            options=perfis_opts,
            index=idx,
            format_func=lambda p: perfis_labels.get(p, p),
            key=f"rbac_sel_{u['usuario']}",
            label_visibility="collapsed",
        )
        if c3.button("Salvar", key=f"rbac_sv_{u['usuario']}"):
            ok, msg = _salvar_perfil(u["usuario"], novo)
            if ok:
                st.success(msg)
            else:
                st.error(msg)


def _secao_mapa() -> None:
    st.markdown("### Módulos liberados por perfil")

    for perfil_key, label in PERFIS.items():
        if perfil_key == "gestor":
            st.markdown(f"**{label}** — acesso total a todos os módulos")
            continue
        abas = _ABAS_POR_PERFIL.get(perfil_key)
        if not abas:
            continue
        with st.expander(f"**{label}** — {len(abas)} módulos"):
            cols = st.columns(3)
            for i, aba in enumerate(sorted(abas)):
                cols[i % 3].markdown(f"• {aba}")
