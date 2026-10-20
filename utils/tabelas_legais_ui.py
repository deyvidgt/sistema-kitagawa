# -*- coding: utf-8 -*-
"""
utils/tabelas_legais_ui.py
==========================
Interface para visualizar e editar as tabelas legais (INSS, IRRF, salário mínimo).

Lê/grava via constantes_trabalhistas: banco (chave "tabelas_legais") + tabelas_legais.json.
"""
from __future__ import annotations

import copy
import logging

import streamlit as st


logger = logging.getLogger(__name__)


def _ler_tabelas() -> dict:
    try:
        from utils.constantes_trabalhistas import carregar_tabelas_do_json
    except ImportError:
        from constantes_trabalhistas import carregar_tabelas_do_json
    # cópia: o editor altera o dict e ele não pode vazar para os cálculos antes de salvar
    return copy.deepcopy(carregar_tabelas_do_json())


def _salvar_tabelas(dados: dict) -> bool:
    try:
        from utils.constantes_trabalhistas import salvar_tabelas_legais
    except ImportError:
        from constantes_trabalhistas import salvar_tabelas_legais
    return salvar_tabelas_legais(dados)


def _brl(v: float) -> str:
    return f"R${v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(v: float) -> str:
    return f"{v * 100:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


# Formato do tabelas_legais.json: cada faixa guarda só o "teto" e a alíquota em
# fração (0.075 = 7,5%); o "de" de uma faixa é o teto da anterior + R$0,01.
def _secao_inss(tabelas: dict) -> dict:
    st.markdown("### 📊 Tabela INSS")
    inss = tabelas.get("inss", {})
    if not inss:
        st.warning("Dados INSS não encontrados."); return tabelas

    novo_teto = st.number_input("Teto do Salário de Contribuição (R$)",
                                value=float(inss.get("teto_contribuicao", 8475.55)),
                                format="%.2f", step=10.0, key="tl_teto")

    st.markdown("**Faixas de Contribuição Progressiva:**")
    novas_faixas, de = [], 0.0
    for i, faixa in enumerate(inss.get("faixas", [])):
        cf1, cf2, cf3 = st.columns(3)
        cf1.text_input(f"De (R$) #{i+1}", value=_brl(de), disabled=True, key=f"tl_f_de_{i}")
        ate = cf2.number_input(f"Até (R$) #{i+1}", value=float(faixa.get("teto", 0)),
                               min_value=0.0, format="%.2f", key=f"tl_f_ate_{i}")
        aliq = cf3.number_input(f"Alíquota (%) #{i+1}", value=float(faixa.get("aliquota", 0)) * 100,
                                min_value=0.0, max_value=30.0, step=0.5, format="%.2f",
                                key=f"tl_f_al_{i}") / 100
        desc = (f"Até {_brl(ate)}" if i == 0 else f"{_brl(de)} a {_brl(ate)}") + f" → {_pct(aliq)}"
        novas_faixas.append({**faixa, "teto": round(ate, 2), "aliquota": round(aliq, 6), "descricao": desc})
        de = round(ate + 0.01, 2)

    tabelas["inss"] = {**inss, "teto_contribuicao": novo_teto, "faixas": novas_faixas}
    return tabelas


def _secao_irrf(tabelas: dict) -> dict:
    st.markdown("### 📊 Tabela IRRF")
    irrf = tabelas.get("irrf", {})
    if not irrf:
        st.warning("Dados IRRF não encontrados."); return tabelas

    ci1, ci2 = st.columns(2)
    novo_dep = ci1.number_input("Dedução por Dependente (R$)",
                                value=float(irrf.get("deducao_por_dependente", 189.59)),
                                format="%.2f", key="tl_irrf_dep")
    novo_simpl = ci2.number_input("Desconto Simplificado (R$)",
                                  value=float(irrf.get("desconto_simplificado", 607.20)),
                                  format="%.2f", key="tl_irrf_simpl")

    st.markdown("**Faixas IRRF:**")
    st.caption("A última faixa não tem limite (\"acima de\").")
    faixas = irrf.get("faixas", [])
    novas_faixas, de = [], 0.0
    for i, f in enumerate(faixas):
        ultima = i == len(faixas) - 1
        rf1, rf2, rf3, rf4 = st.columns(4)
        rf1.text_input(f"De #{i+1}", value=_brl(de), disabled=True, key=f"tl_irrf_de_{i}")
        if ultima:
            rf2.text_input(f"Até #{i+1}", value="sem limite", disabled=True, key=f"tl_irrf_ate_{i}")
            ate = float(f.get("teto", 99999.99))
        else:
            ate = rf2.number_input(f"Até #{i+1}", value=float(f.get("teto", 0)), min_value=0.0,
                                   format="%.2f", key=f"tl_irrf_ate_{i}")
        aliq = rf3.number_input(f"Alíquota (%) #{i+1}", value=float(f.get("aliquota", 0)) * 100,
                                min_value=0.0, max_value=40.0, step=0.5, format="%.2f",
                                key=f"tl_irrf_al_{i}") / 100
        ded = rf4.number_input(f"Dedução (R$) #{i+1}", value=float(f.get("deducao", 0)),
                               min_value=0.0, format="%.2f", key=f"tl_irrf_ded_{i}")
        desc = "Isento" if aliq == 0 else _pct(aliq)
        novas_faixas.append({**f, "teto": round(ate, 2), "aliquota": round(aliq, 6),
                             "deducao": round(ded, 2), "descricao": desc})
        de = round(ate + 0.01, 2)

    tabelas["irrf"] = {**irrf, "deducao_por_dependente": novo_dep,
                       "desconto_simplificado": novo_simpl, "faixas": novas_faixas}
    return tabelas


def _secao_outros(tabelas: dict) -> dict:
    st.markdown("### 📋 Outros Valores Legais")
    outros = tabelas.get("outros", {})
    c1, c2 = st.columns(2)
    novo_sal = c1.number_input("Salário Mínimo Nacional (R$)",
                               value=float(outros.get("salario_minimo", 1621.00)),
                               format="%.2f", key="tl_sal_geral")
    novo_fgts = c2.number_input("FGTS (%)", value=float(outros.get("fgts_aliquota", 0.08)) * 100,
                                min_value=0.0, max_value=20.0, format="%.1f",
                                key="tl_fgts") / 100

    tabelas["outros"] = {**outros, "salario_minimo": novo_sal, "fgts_aliquota": novo_fgts}
    return tabelas


def aba_tabelas_legais() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        try:
            from ui_estilo import cabecalho_pagina
        except ImportError:
            def cabecalho_pagina(t, s="", i=""): st.title(f"{i} {t}")

    cabecalho_pagina("Tabelas Legais", "INSS, IRRF e Valores Trabalhistas Vigentes", "📑")

    st.info(
        "As tabelas são aplicadas nos cálculos de holerite, 13º, férias e rescisão. "
        "Atualize sempre que houver mudança na legislação. A virada de ano (estimativa pelo INPC) "
        "fica em ⚙️ Configurações → ⚖️ Legais."
    )

    tabelas = _ler_tabelas()
    if not tabelas:
        st.error("Tabelas legais não encontradas (banco e tabelas_legais.json)."); return

    tab1, tab2, tab3 = st.tabs(["📊 INSS", "📊 IRRF", "📋 Outros"])

    with tab1:
        tabelas = _secao_inss(tabelas)
    with tab2:
        tabelas = _secao_irrf(tabelas)
    with tab3:
        tabelas = _secao_outros(tabelas)

    st.markdown("---")
    col_sal, col_json = st.columns(2)
    with col_sal:
        if st.button("💾 Salvar Alterações", type="primary", width="stretch",
                     key="tl_salvar"):
            if _salvar_tabelas(tabelas):
                st.success("✅ Tabelas atualizadas com sucesso!")
                st.cache_data.clear()
            else:
                st.error("Erro ao salvar. Verifique as permissões do arquivo.")
    with col_json:
        if st.button("👀 Visualizar JSON atual", width="stretch", key="tl_json"):
            st.json(tabelas)
