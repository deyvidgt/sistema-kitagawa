# -*- coding: utf-8 -*-
"""
utils/tabelas_legais_ui.py
==========================
Interface para visualizar e editar as tabelas legais (INSS, IRRF, salário mínimo).

Lê/escreve tabelas_legais.json na raiz do projeto.
Sem migration — usa o arquivo JSON existente.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import streamlit as st

logger = logging.getLogger(__name__)

_JSON_PATH: Path | None = None


def _caminho_json() -> Path:
    global _JSON_PATH
    if _JSON_PATH and _JSON_PATH.exists():
        return _JSON_PATH
    # Estratégia: procura em sys.executable dir (PyInstaller) ou relativo ao módulo
    import sys, os
    candidatos = [
        Path(os.path.abspath(__file__)).parent.parent / "tabelas_legais.json",
        Path(sys.executable).parent / "tabelas_legais.json" if getattr(sys,"frozen",False) else None,
    ]
    for p in candidatos:
        if p and p.exists():
            _JSON_PATH = p
            return p
    # Fallback: cria na raiz relativa ao módulo
    fallback = Path(os.path.abspath(__file__)).parent.parent / "tabelas_legais.json"
    _JSON_PATH = fallback
    return fallback


def _ler_tabelas() -> dict:
    try:
        return json.loads(_caminho_json().read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("tabelas_legais.ler: %s", e)
        return {}


def _salvar_tabelas(dados: dict) -> bool:
    try:
        _caminho_json().write_text(
            json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return True
    except Exception as e:
        logger.error("tabelas_legais.salvar: %s", e)
        return False


# ─── UI ──────────────────────────────────────────────────────────────────────

def _secao_inss(tabelas: dict) -> dict:
    st.markdown("### 📊 Tabela INSS")
    inss = tabelas.get("inss_2026", tabelas.get("inss", {}))
    if not inss:
        st.warning("Dados INSS não encontrados no JSON."); return tabelas

    faixas = inss.get("faixas", [])
    sal_min = inss.get("salario_minimo", 1621.00)
    teto = inss.get("teto", 8475.55)

    c1, c2 = st.columns(2)
    novo_min = c1.number_input("Salário Mínimo (R$)", value=float(sal_min),
                                format="%.2f", step=10.0, key="tl_sal_min")
    novo_teto = c2.number_input("Teto do Salário de Contribuição (R$)", value=float(teto),
                                 format="%.2f", step=10.0, key="tl_teto")

    st.markdown("**Faixas de Contribuição Progressiva:**")
    novos_faixas = []
    for i, faixa in enumerate(faixas):
        cf1, cf2, cf3, cf4 = st.columns([2, 2, 2, 1])
        de = cf1.number_input(f"De (R$) #{i+1}", value=float(faixa.get("de", 0)),
                               format="%.2f", key=f"tl_f_de_{i}")
        ate = cf2.number_input(f"Até (R$) #{i+1}", value=float(faixa.get("ate", 0)),
                                format="%.2f", key=f"tl_f_ate_{i}")
        aliq = cf3.number_input(f"Alíquota (%) #{i+1}", value=float(faixa.get("aliquota", 0)),
                                 min_value=0.0, max_value=30.0, format="%.1f",
                                 key=f"tl_f_al_{i}")
        novos_faixas.append({"de": de, "ate": ate, "aliquota": aliq})

    chave_inss = "inss_2026" if "inss_2026" in tabelas else "inss"
    tabelas[chave_inss] = {
        **inss,
        "salario_minimo": novo_min,
        "teto": novo_teto,
        "faixas": novos_faixas,
    }
    return tabelas


def _secao_irrf(tabelas: dict) -> dict:
    st.markdown("### 📊 Tabela IRRF")
    irrf = tabelas.get("irrf_2026", tabelas.get("irrf", {}))
    if not irrf:
        st.warning("Dados IRRF não encontrados no JSON."); return tabelas

    isencao = irrf.get("isencao_ate", 2428.80)
    deduc_dep = irrf.get("deducao_dependente", 189.59)
    simplif = irrf.get("desconto_simplificado", 528.00)

    ci1, ci2, ci3 = st.columns(3)
    novo_isen = ci1.number_input("Isenção até (R$)", value=float(isencao),
                                  format="%.2f", key="tl_irrf_isen")
    novo_dep = ci2.number_input("Dedução por Dependente (R$)", value=float(deduc_dep),
                                 format="%.2f", key="tl_irrf_dep")
    novo_simpl = ci3.number_input("Desconto Simplificado (R$)", value=float(simplif),
                                   format="%.2f", key="tl_irrf_simpl")

    faixas_irrf = irrf.get("faixas", [])
    st.markdown("**Faixas IRRF:**")
    novas_faixas = []
    for i, f in enumerate(faixas_irrf):
        rf1, rf2, rf3, rf4 = st.columns([2, 2, 1, 2])
        de = rf1.number_input(f"De #{i+1}", value=float(f.get("de",0)), format="%.2f",
                               key=f"tl_irrf_de_{i}")
        ate = rf2.number_input(f"Até #{i+1}", value=float(f.get("ate",0)), format="%.2f",
                                key=f"tl_irrf_ate_{i}")
        aliq = rf3.number_input(f"Alíq% #{i+1}", value=float(f.get("aliquota",0)),
                                 min_value=0.0, max_value=40.0, format="%.1f",
                                 key=f"tl_irrf_al_{i}")
        ded = rf4.number_input(f"Ded. #{i+1}", value=float(f.get("deducao",0)), format="%.2f",
                                key=f"tl_irrf_ded_{i}")
        novas_faixas.append({"de": de, "ate": ate, "aliquota": aliq, "deducao": ded})

    chave_irrf = "irrf_2026" if "irrf_2026" in tabelas else "irrf"
    tabelas[chave_irrf] = {
        **irrf,
        "isencao_ate": novo_isen,
        "deducao_dependente": novo_dep,
        "desconto_simplificado": novo_simpl,
        "faixas": novas_faixas,
    }
    return tabelas


def _secao_outros(tabelas: dict) -> dict:
    st.markdown("### 📋 Outros Valores Legais")
    c1, c2 = st.columns(2)

    sal_min_geral = tabelas.get("salario_minimo", 1621.00)
    novo_sal = c1.number_input("Salário Mínimo Nacional (R$)", value=float(sal_min_geral),
                                format="%.2f", key="tl_sal_geral")

    fgts = tabelas.get("fgts_aliquota", 0.08)
    novo_fgts = c2.number_input("FGTS (%)", value=float(fgts)*100,
                                 min_value=0.0, max_value=20.0, format="%.1f",
                                 key="tl_fgts") / 100

    tabelas["salario_minimo"] = novo_sal
    tabelas["fgts_aliquota"] = novo_fgts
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
        "Atualize sempre que houver mudança na legislação."
    )

    tabelas = _ler_tabelas()
    if not tabelas:
        st.error("Arquivo tabelas_legais.json não encontrado ou inválido."); return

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
        if st.button("💾 Salvar Alterações", type="primary", use_container_width=True,
                     key="tl_salvar"):
            if _salvar_tabelas(tabelas):
                st.success("✅ Tabelas atualizadas com sucesso!")
                st.cache_data.clear()
            else:
                st.error("Erro ao salvar. Verifique as permissões do arquivo.")
    with col_json:
        if st.button("👀 Visualizar JSON atual", use_container_width=True, key="tl_json"):
            st.json(tabelas)
