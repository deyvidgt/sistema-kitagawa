# -*- coding: utf-8 -*-
"""
abas/tab_ferias_prop.py
=======================
Tab "Férias Proporcionais" extraída de decimo_terceiro.py.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from utils.calculos_trabalhistas import calcular_ferias_proporcionais
from utils.formatadores import formatar_moeda


def render(df_func: pd.DataFrame) -> None:
    """Renderiza a seção de cálculo de férias proporcionais."""
    st.subheader("🏖️ Férias Proporcionais")
    st.caption(
        "CLT art. 146/147 — 2,5 dias por mês aquisitivo (máx 30 dias). "
        "Inclui 1/3 constitucional sobre todos os valores."
    )

    col_ff, col_rf = st.columns([2, 1])
    with col_ff:
        nome_fer = st.selectbox("👤 Funcionário", df_func["nome"].tolist(), key="dec_func_fer")
    with col_rf:
        ref_fer = st.date_input(
            "Data de Referência", value=date.today(), key="dec_ref_fer",
            help="Data base do cálculo. Para rescisão, use a data de demissão.", format="DD/MM/YYYY")

    _df = df_func[df_func["nome"] == nome_fer]
    if _df.empty:
        st.warning("⚠️ Funcionário não encontrado no cadastro.")
        return
    func_fer = _df.iloc[0]

    _adm = pd.to_datetime(func_fer.get("data_admissao"), errors="coerce")  # vazia (NaN) vira NaT
    if pd.isna(_adm):
        st.error("❌ Data de admissão inválida.")
        return
    admissao_fer = _adm.date()

    salario_fer = float(func_fer.get("salario_base") or 0)
    col_sf = st.columns(1)[0]
    salario_fer = st.number_input("Salário Base (R$)", value=salario_fer,
                                  min_value=0.0, step=100.0, key="dec_sal_fer")

    if salario_fer > 0:
        fer = calcular_ferias_proporcionais(salario_fer, admissao_fer, referencia=ref_fer)

        st.divider()
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Meses Aquisitivos", fer["meses_proporcional"])
        m2.metric("Dias de Férias", fer["dias_proporcional"])
        m3.metric("Períodos Completos", fer["periodos_completos"])
        m4.metric("💵 Total Férias", formatar_moeda(fer["total_ferias"]))

        st.markdown("#### Detalhamento")
        dados_fer = [
            {"Descrição": f"Férias Vencidas ({fer['periodos_completos']} período(s) completo(s))",
             "Qtd.": f"{fer['periodos_completos'] * 30} dias",
             "Base": formatar_moeda(fer["valor_vencidas_base"]),
             "1/3 Constitucional": formatar_moeda(fer["valor_um_terco_venc"]),
             "Total": formatar_moeda(fer["valor_vencidas_total"])},
            {"Descrição": f"Férias Proporcionais ({fer['meses_proporcional']} meses → {fer['dias_proporcional']} dias)",
             "Qtd.": f"{fer['dias_proporcional']} dias",
             "Base": formatar_moeda(fer["valor_proporcional_base"]),
             "1/3 Constitucional": formatar_moeda(fer["valor_um_terco_prop"]),
             "Total": formatar_moeda(fer["valor_proporcional_total"])},
            {"Descrição": "✅ TOTAL FÉRIAS",
             "Qtd.": "—", "Base": "—", "1/3 Constitucional": "—",
             "Total": formatar_moeda(fer["total_ferias"])},
        ]
        st.dataframe(pd.DataFrame(dados_fer), width="stretch", hide_index=True)

        if fer["periodos_completos"] > 0:
            st.warning(
                f"⚠️ {func_fer['nome']} tem **{fer['periodos_completos']} período(s) aquisitivo(s) completo(s)** "
                "não gozado(s). Risco de pagamento em dobro conforme CLT art. 137."
            )

        st.info(
            f"ℹ️ Cálculo de referência: {admissao_fer.strftime('%d/%m/%Y')} (admissão) → "
            f"{ref_fer.strftime('%d/%m/%Y')} (referência)"
        )
