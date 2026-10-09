"""Registro das páginas do módulo, para que uma tela possa levar o usuário a outra.

Dentro do sistema RH o módulo é uma aba só; a tela atual fica em st.session_state[CHAVE_PAGINA]
(no lugar do st.navigation/st.switch_page do app separado).
"""
from dataclasses import dataclass
from typing import Callable

import streamlit as st

CHAVE_PAGINA = "_mec_pagina"


@dataclass
class Pagina:
    chave: str
    fn: Callable
    title: str
    icon: str

    @property
    def url_path(self):
        return self.chave

    def run(self):
        self.fn()


# Preenchido pela integracao.py (chave -> Pagina), só com as telas que o perfil pode abrir.
PAGINAS = {}


def ir_para(chave, **estado):
    """Guarda valores no session_state (ex.: peça pré-selecionada) e troca de tela."""
    for nome, valor in estado.items():
        st.session_state[nome] = valor
    if chave in PAGINAS:
        st.session_state[CHAVE_PAGINA] = chave
        st.rerun()
    elif PAGINAS:
        st.toast("Seu perfil de usuário não tem acesso a essa tela.", icon="🔒")
    else:
        st.rerun()


def link_pagina(pagina, label=None, icon=None, use_container_width=False, help=None):
    """Substitui o st.page_link: botão que abre a tela do módulo."""
    rotulo = f"{icon or pagina.icon} {label or pagina.title}"
    if st.button(rotulo, key=f"_mec_link_{pagina.chave}_{label}", use_container_width=use_container_width, help=help):
        ir_para(pagina.chave)
