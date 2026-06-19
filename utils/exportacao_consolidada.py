# -*- coding: utf-8 -*-
"""
utils/exportacao_consolidada.py
================================
Exportação consolidada mensal — Sistema Kitagawa.

✅ REFACTOR fase 1: funções de geração Excel/PDF extraídas para submódulos.
Este arquivo mantém apenas a UI Streamlit (secao_exportacao_consolidada).
As funções de geração são importadas de exportacao_excel e exportacao_pdf.

Uso (em relatorios.py ou qualquer aba):
    from utils.exportacao_consolidada import secao_exportacao_consolidada
    from utils.exportacao_excel import gerar_excel_consolidado
    from utils.exportacao_pdf import gerar_pdf_consolidado
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional

import streamlit as st

from utils.exportacao_excel import (  # noqa: F401
    gerar_excel_consolidado,
    _buscar_funcionarios_ativos,
    _buscar_registros_mes,
    _buscar_ferias_mes,
    _buscar_escala_mes,
    _calcular_resumo_funcionario,
    _aba_resumo_geral,
    _aba_por_equipe,
    _aba_individual,
    _aba_indice,
)
from utils.exportacao_pdf import gerar_pdf_consolidado  # noqa: F401
from utils.formatadores import MESES_PT

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT — seção a ser inserida em relatorios.py
# ─────────────────────────────────────────────────────────────────────────────

def secao_exportacao_consolidada():
    """
    Renderiza a seção de exportação consolidada mensal.
    Chame esta função dentro de aba_relatorios() em relatorios.py.
    """
    st.subheader("📦 Exportação Consolidada Mensal")
    st.caption(
        "Gera um arquivo Excel com **todos os colaboradores** do mês: "
        "resumo geral, agrupamento por equipe e espelho de ponto individual."
    )

    meses_pt = [
        "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
        "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
    ]
    hoje = date.today()

    col1, col2, col3 = st.columns([2, 2, 3])
    with col1:
        mes_sel = st.selectbox(
            "📅 Mês", meses_pt,
            index=hoje.month - 1,
            key="exp_cons_mes",
        )
    with col2:
        ano_sel = st.number_input(
            "Ano", min_value=2020, max_value=2100,
            value=hoje.year, key="exp_cons_ano",
        )
    with col3:
        incluir_ind = st.checkbox(
            "Incluir aba individual por funcionário",
            value=True,
            key="exp_cons_individual",
            help="Gera uma aba com espelho de ponto detalhado para cada colaborador. "
                 "Para equipes grandes (>30 func.), desmarque para gerar mais rápido.",
        )

    mes_num = meses_pt.index(mes_sel) + 1
    nome_arquivo_base = f"kitagawa_{mes_sel.lower()}_{ano_sel}"

    col_xlsx, col_pdf = st.columns(2)

    with col_xlsx:
        if st.button(
            "📊 Gerar Excel Consolidado",
            type="primary",
            use_container_width=True,
            key="btn_exp_cons_xlsx",
        ):
            barra = st.progress(0, text="Iniciando geração...")
            try:
                def _prog(v):
                    barra.progress(v, text=f"Calculando... {int(v * 100)}%")

                with st.spinner("Gerando planilha consolidada..."):
                    xlsx_bytes = gerar_excel_consolidado(
                        mes=mes_num,
                        ano=int(ano_sel),
                        incluir_individuais=incluir_ind,
                        progresso_callback=_prog,
                    )

                barra.progress(1.0, text="Concluído!")
                st.success(
                    f"✅ Excel gerado com sucesso — {mes_sel}/{ano_sel}"
                )
                st.download_button(
                    label="⬇️ Baixar Excel",
                    data=xlsx_bytes,
                    file_name=f"{nome_arquivo_base}_consolidado.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="dl_exp_cons_xlsx",
                )
            except Exception as e:
                barra.empty()
                st.error(f"❌ Erro ao gerar Excel: {e}")
                logger.exception("Erro gerar_excel_consolidado: %s", e)

    with col_pdf:
        if st.button(
            "📕 Gerar PDF Consolidado",
            use_container_width=True,
            key="btn_exp_cons_pdf",
        ):
            try:
                with st.spinner("Gerando PDF consolidado..."):
                    pdf_bytes = gerar_pdf_consolidado(
                        mes=mes_num,
                        ano=int(ano_sel),
                    )
                st.success(f"✅ PDF gerado — {mes_sel}/{ano_sel}")
                st.download_button(
                    label="⬇️ Baixar PDF",
                    data=pdf_bytes,
                    file_name=f"{nome_arquivo_base}_consolidado.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key="dl_exp_cons_pdf",
                )
            except Exception as e:
                st.error(f"❌ Erro ao gerar PDF: {e}")
                logger.exception("Erro gerar_pdf_consolidado: %s", e)

    # Dica de uso
    with st.expander("ℹ️ O que cada aba contém?"):
        st.markdown("""
| Aba | Conteúdo |
|---|---|
| **Índice** | Legenda de cores, lista de abas e data de geração |
| **Resumo Geral** | Uma linha por funcionário com todos os totais: horas normais, extras 50%/100%, noturno, DSR, 1/3 férias e **total bruto** |
| **Por Equipe** | Agrupamento financeiro consolidado por equipe/setor, com alertas de extras excessivas |
| **[Nome do funcionário]** | Espelho de ponto diário completo + resumo financeiro individual |

**Legenda de cores no Excel:**
- 🟠 Linha laranja → funcionário com mais de 40h extras (risco trabalhista)
- 🟢 Linha verde → dias de férias
- ⬜ Zebra azul/branco → dias úteis alternados
        """)
