# -*- coding: utf-8 -*-
"""
utils/decimo_terceiro.py
=========================
Orquestrador de Pagamentos e Trabalhistas — Sistema Kitagawa.

Cada tab foi extraída para um módulo próprio em abas/:

  abas/tab_decimo_13.py   — 13º Salário
  abas/tab_ferias_prop.py — Férias Proporcionais
  abas/tab_rescisao.py    — Rescisão Contratual
  abas/tab_provisoes.py   — Provisões da Equipe
  abas/tab_descontos.py   — Descontos do Holerite
  abas/tab_holerite.py    — Gerar Holerite PDF

Re-exporta as funções de cálculo e geração de documentos para
compatibilidade retroativa com imports existentes.
"""

from __future__ import annotations

import logging

import pandas as pd
import streamlit as st

from utils.db import get_connection
from utils.db_funcionarios import get_funcionarios as _listar_funcionarios  # ✅ consolidado: elimina duplicata

# ── Re-exportações de cálculo trabalhista ────────────────────────────────────
from utils.calculos_trabalhistas import (  # noqa: F401
    _carregar_tabela_inss,
    _carregar_tabela_irrf,
    calcular_inss,
    calcular_irrf,
    _anos_meses_dias,
    _meses_trabalhados_no_ano,
    _meses_aquisitivos_ferias,
    calcular_decimo_terceiro,
    calcular_ferias_proporcionais,
    calcular_aviso_previo,
    calcular_rescisao,
    _verbas_por_tipo,
    calcular_provisoes_mensais,
    _TIPOS_DEMISSAO,
)

# ── Re-exportações de PDF / Excel ────────────────────────────────────────────
from utils.decimo_pdf import (   # noqa: F401
    _pdf_safe,
    _gerar_pdf_rescisao,
    _gerar_pdf_decimo,
)
from utils.decimo_excel import gerar_excel_dre_provisoes  # noqa: F401

logger = logging.getLogger(__name__)

# ── Importações dos módulos de tab ───────────────────────────────────────────
from abas.tab_decimo_13   import render as _render_decimo_13
from abas.tab_ferias_prop import render as _render_ferias_prop
from abas.tab_rescisao    import render as _render_rescisao
from abas.tab_provisoes   import render as _render_provisoes
from abas.tab_descontos   import render as _render_descontos
from abas.tab_holerite    import render as _render_holerite


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS COMPARTILHADOS
# ─────────────────────────────────────────────────────────────────────────────



# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_decimo_terceiro() -> None:
    """Ponto de entrada chamado pelo app.py."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Pagamentos e Trabalhistas",
        subtitulo=(
            "Holerite · Descontos · 13º Salário · Férias · Rescisão · Provisões — "
            "conforme CLT, Lei 4.090/62, Lei 12.506/2011 e tabela INSS/IRRF 2026."
        ),
        icone="💰",
    )

    df_func = _listar_funcionarios("todos")  # ✅ todos os funcionários (ativos+demitidos) para 13º proporcional
    if df_func.empty:
        st.warning("⚠️ Nenhum funcionário cadastrado.")
        return

    st.markdown("""
        <style>
        div[data-testid="stTabs"] button[data-baseweb="tab"] p {
            font-size: 1.05rem !important;
            font-weight: 600 !important;
        }
        div[data-testid="stTabs"] button[data-baseweb="tab"] {
            padding: 10px 20px !important;
        }
        </style>
    """, unsafe_allow_html=True)

    tab1, tab2, tab3, tab4, tab5, tab6, tab_comp = st.tabs([
        "💰 13º Salário",
        "🏖️ Férias Proporcionais",
        "📋 Rescisão Contratual",
        "📊 Provisões da Equipe",
        "💸 Descontos do Holerite",
        "🧾 Gerar Holerite PDF",
        "📊 Comparativo de Folha",
    ])

    with tab1:
        _render_decimo_13(df_func)
    with tab2:
        _render_ferias_prop(df_func)
    with tab3:
        _render_rescisao(df_func)
    with tab4:
        _render_provisoes(df_func)
    with tab5:
        _render_descontos(df_func)
    with tab6:
        _render_holerite(df_func)
    with tab_comp:
        # aba_comparativo_folha já contém duas sub-abas:
        #   📅 Mês a Mês  |  🏭 Por Equipe (custo por equipe)
        from utils.comparativo_folha import aba_comparativo_folha
        aba_comparativo_folha()
