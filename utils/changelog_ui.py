# -*- coding: utf-8 -*-
"""
utils/changelog_ui.py
=====================
Exibe o CHANGELOG.md do sistema na interface Streamlit.
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

try:
    from utils.ui_estilo import cabecalho_pagina
except ImportError:
    from ui_estilo import cabecalho_pagina

_CHANGELOG_PATH = Path(__file__).parent.parent / "CHANGELOG.md"


def aba_changelog() -> None:
    cabecalho_pagina("Changelog", subtitulo="Histórico de versões do Sistema Kitagawa", icone="📋")

    if not _CHANGELOG_PATH.exists():
        st.warning("Arquivo CHANGELOG.md não encontrado.")
        return

    conteudo = _CHANGELOG_PATH.read_text(encoding="utf-8")
    versoes = conteudo.split("\n## ")

    # Primeira seção (cabeçalho do arquivo)
    if versoes:
        intro = versoes[0].strip()
        if intro:
            versoes = versoes[1:]  # descarta o # Changelog cabeçalho

    for i, bloco in enumerate(versoes):
        linhas = bloco.strip().split("\n")
        titulo = linhas[0].strip()
        corpo  = "\n".join(linhas[1:]).strip()

        # Destaca a versão mais recente
        expanded = (i == 0)
        with st.expander(f"## {titulo}" if i == 0 else titulo, expanded=expanded):
            if corpo:
                st.markdown(corpo)
            else:
                st.caption("Sem detalhes.")

    st.divider()
    st.download_button(
        "📥 Baixar CHANGELOG.md",
        data=conteudo.encode("utf-8"),
        file_name="CHANGELOG.md",
        mime="text/markdown",
        use_container_width=True,
    )
