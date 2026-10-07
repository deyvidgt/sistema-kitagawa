# -*- coding: utf-8 -*-
"""
UI Streamlit da importação de funcionários (wizard com preview + confirmação).
Lógica pura (leitura, validação, gravação) fica em utils/importar.py.
"""

try:
    from utils.importar import validar_preview_importacao, importar_da_planilha
except ImportError:
    from importar import validar_preview_importacao, importar_da_planilha


def secao_wizard_importar(arquivo, key_prefix: str = "wiz") -> None:
    """
    Wizard de importação de funcionários com preview e confirmação.
    Mostra 10 linhas + resumo de validação; exige clique em Confirmar antes de importar.

    Args:
        arquivo: objeto de arquivo retornado pelo st.file_uploader
        key_prefix: prefixo único para as chaves de session_state/widgets
    """
    import streamlit as st

    step_key = f"_{key_prefix}_step"
    fname_key = f"_{key_prefix}_fname"

    # Reinicia wizard se o arquivo mudou
    arquivo_nome = getattr(arquivo, "name", str(arquivo))
    if st.session_state.get(fname_key) != arquivo_nome:
        st.session_state[fname_key] = arquivo_nome
        st.session_state[step_key] = 0

    step = st.session_state.get(step_key, 0)

    if step == 0:
        # ── Etapa 1: Preview + validação ──────────────────────────────────────
        with st.spinner("Lendo arquivo…"):
            info = validar_preview_importacao(arquivo)

        if info["erros"]:
            for err in info["erros"]:
                st.error(f"❌ {err}")
            return

        st.caption(
            f"**{info['total_linhas']} linha(s)** encontradas. "
            f"Exibindo as primeiras {min(10, info['total_linhas'])}:"
        )
        st.dataframe(info["preview"], use_container_width=True, hide_index=True)

        # Resumo de mapeamento de colunas
        col_a, col_b = st.columns(2)
        with col_a:
            if info["colunas_reconhecidas"]:
                st.success(
                    "**Colunas reconhecidas:**\n"
                    + "\n".join(
                        f"- {orig} → `{dest}`"
                        for orig, dest in info["colunas_reconhecidas"].items()
                    )
                )
        with col_b:
            if info["colunas_ignoradas"]:
                st.warning(
                    "**Colunas ignoradas (não mapeadas):**\n"
                    + "\n".join(f"- {c}" for c in info["colunas_ignoradas"])
                )

        if st.button("✅ Confirmar e Importar", type="primary",
                     use_container_width=True, key=f"{key_prefix}_confirm"):
            st.session_state[step_key] = 1
            st.rerun()

    else:
        # ── Etapa 2: Executar importação ───────────────────────────────────────
        with st.spinner("Importando funcionários…"):
            try:
                qtd = importar_da_planilha(arquivo)
                if qtd > 0:
                    st.success(f"✅ {qtd} funcionário(s) importado(s) com sucesso!")
                    try:
                        from utils.cache import invalidar
                        invalidar("funcionarios")
                    except Exception:
                        pass
                else:
                    st.warning("⚠️ Nenhum funcionário importado. Verifique o formato.")
            except Exception as e:
                st.error(f"❌ Erro na importação: {e}")

        if st.button("↩️ Importar outro arquivo", key=f"{key_prefix}_reset"):
            st.session_state[step_key] = 0
            st.rerun()


def aba_importar() -> None:
    """Aba standalone do wizard de importação de funcionários."""
    import streamlit as st
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina("📥 Importar Funcionários", "Wizard de importação via planilha Excel/CSV")
    arquivo = st.file_uploader(
        "Selecione a planilha (.xlsx ou .csv)",
        type=["xlsx", "xls", "csv"],
        key="importar_arq_standalone",
    )
    if arquivo:
        secao_wizard_importar(arquivo, key_prefix="standalone_wiz")
    else:
        st.info("📎 Faça upload de uma planilha para iniciar o wizard de importação.")
