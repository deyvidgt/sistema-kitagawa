"""DCTFWeb — apuração previdenciária para conferência.

A DCTFWeb **não é um arquivo gerado e transmitido** pelo contribuinte: ela é
montada no eCAC/gov.br a partir do que já foi enviado via eSocial + EFD-Reinf.
Este módulo produz o **relatório de apuração** dos valores previdenciários por
competência (INSS segurados + patronal/CPP + RAT + terceiros), para o usuário
conferir antes de transmitir no eCAC.

Reusa `gfip.calcular_gfip_mes()` (base, INSS patronal, RAT) e soma o INSS dos
segurados (`calculos_trabalhistas.calcular_inss`) e a contribuição a terceiros.
"""

from __future__ import annotations

import pandas as pd

try:
    from utils.gfip import calcular_gfip_mes
except ImportError:
    from gfip import calcular_gfip_mes

try:
    from utils.calculos_trabalhistas import calcular_inss
except ImportError:
    from calculos_trabalhistas import calcular_inss


try:
    from utils.constantes_trabalhistas import encargos_patronais
except ImportError:
    from constantes_trabalhistas import encargos_patronais

TERCEIROS_PADRAO = 0.058  # Sistema S + salário-educação + INCRA (varia por FPAS)



try:
    from utils.formatadores import MESES_DICT
except ImportError:
    from formatadores import MESES_DICT

def _inss_segurado(salario: float) -> float:
    v = calcular_inss(salario)
    if isinstance(v, dict):
        v = v.get("inss", v.get("valor", 0))
    return round(float(v or 0), 2)


def compor_apuracao(df: pd.DataFrame, terceiros_aliq: float) -> tuple:
    """Recebe o df do GFIP (base + patronal + RAT) e compõe a apuração.

    Função pura — não toca no banco. Adiciona `inss_segurado` e `terceiros` e
    retorna (df_detalhado, totais).
    """
    zeros = {"base": 0.0, "inss_segurados": 0.0, "cpp_patronal": 0.0,
             "rat": 0.0, "terceiros": 0.0, "total_previdenciario": 0.0}
    if df is None or df.empty:
        return df, zeros

    df = df.copy()
    df["inss_segurado"] = df["salario_base"].apply(_inss_segurado)
    df["terceiros"] = (df["salario_base"] * terceiros_aliq).round(2)

    totais = {
        "base":          round(float(df["salario_base"].sum()), 2),
        "inss_segurados": round(float(df["inss_segurado"].sum()), 2),
        "cpp_patronal":  round(float(df["inss_patronal"].sum()), 2),
        "rat":           round(float(df["rat"].sum()), 2),
        "terceiros":     round(float(df["terceiros"].sum()), 2),
    }
    totais["total_previdenciario"] = round(
        totais["inss_segurados"] + totais["cpp_patronal"]
        + totais["rat"] + totais["terceiros"], 2)
    return df, totais


def apurar_dctfweb(mes: int, ano: int,
                   terceiros_aliq: float = TERCEIROS_PADRAO) -> tuple:
    """Apura os valores previdenciários da competência. Retorna (df, totais)."""
    df = calcular_gfip_mes(mes, ano)
    return compor_apuracao(df, terceiros_aliq)


# ── UI (Streamlit) ───────────────────────────────────────────────────────────

def aba_dctfweb() -> None:
    import streamlit as st
    from datetime import date

    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    try:
        from utils.formatadores import formatar_moeda
    except ImportError:
        from formatadores import formatar_moeda

    cabecalho_pagina(
        "DCTFWeb — Apuração Previdenciária (conferência)",
        subtitulo="Confira os valores que compõem a DCTFWeb antes de transmitir no eCAC.",
        icone="🧾",
    )

    st.info(
        "ℹ️ A **DCTFWeb é montada no eCAC** a partir do eSocial + EFD-Reinf — este "
        "relatório é para **conferência** dos valores previdenciários da competência, "
        "não substitui a transmissão oficial."
    )

    hoje = date.today()
    c1, c2, c3 = st.columns(3)
    with c1:
        mes = int(st.selectbox("Mês", list(range(1, 13)),
                               index=hoje.month - 1, format_func=MESES_DICT.get, key="dctf_mes"))
    with c2:
        ano = int(st.number_input("Ano", value=hoje.year, min_value=2015,
                                  max_value=hoje.year, step=1, key="dctf_ano"))
    with c3:
        terceiros_pct = st.number_input(
            "Terceiros (%)", value=round(encargos_patronais()["terceiros"] * 100, 2), min_value=0.0,
            max_value=20.0, step=0.1, key="dctf_terc",
            help="Alíquota de contribuição a terceiros conforme o FPAS da empresa.")

    df, tot = apurar_dctfweb(mes, ano, terceiros_pct / 100)

    if df is None or df.empty:
        st.warning("Nenhum funcionário ativo para apurar nesta competência.")
        return

    st.divider()
    k1, k2, k3 = st.columns(3)
    k1.metric("Base de cálculo", formatar_moeda(tot["base"]))
    k2.metric("INSS segurados", formatar_moeda(tot["inss_segurados"]))
    k3.metric(f"CPP patronal ({encargos_patronais()['patronal'] * 100:g}%)",
              formatar_moeda(tot["cpp_patronal"]))
    k4, k5, k6 = st.columns(3)
    k4.metric("RAT", formatar_moeda(tot["rat"]))
    k5.metric("Terceiros", formatar_moeda(tot["terceiros"]))
    k6.metric("💰 Total previdenciário", formatar_moeda(tot["total_previdenciario"]))

    st.divider()
    st.subheader("Detalhe por funcionário")
    vis = df[["nome", "salario_base", "inss_segurado", "inss_patronal",
              "rat", "terceiros"]].rename(columns={
        "nome": "Funcionário", "salario_base": "Base",
        "inss_segurado": "INSS segurado", "inss_patronal": "CPP patronal",
        "rat": "RAT", "terceiros": "Terceiros",
    })
    st.dataframe(vis, width="stretch", hide_index=True)
    st.caption("💡 Confira estes valores com a apuração da DCTFWeb no eCAC. "
               "Divergências geralmente indicam evento faltante no eSocial/EFD-Reinf.")
