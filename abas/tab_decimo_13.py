# -*- coding: utf-8 -*-
"""
abas/tab_decimo_13.py
=====================
Tab "13º Salário" extraída de decimo_terceiro.py.
Chame render(df_func) dentro do bloco `with tab1:` do orquestrador.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

from utils.calculos_trabalhistas import calcular_decimo_terceiro
from utils.decimo_pdf import _gerar_pdf_decimo
from utils.formatadores import formatar_moeda
from utils.download_utils import download_button as _dl_button


def render(df_func: pd.DataFrame) -> None:
    """Renderiza a seção de cálculo do 13º salário."""
    st.subheader("💰 Cálculo do 13º Salário")
    st.caption(
        "Lei 4.090/62 + Lei 4.749/65 — meses com ≥ 15 dias trabalhados "
        "contam como mês cheio. INSS e IRRF progressivos 2026 aplicados sobre a 2ª parcela."
    )

    col_f, col_a = st.columns([2, 1])
    with col_f:
        nome_13 = st.selectbox("👤 Funcionário", df_func["nome"].tolist(), key="dec_func_13")
    with col_a:
        ano_13 = st.number_input("Ano", min_value=2020, max_value=2100,
                                 value=date.today().year, key="dec_ano_13")

    _df = df_func[df_func["nome"] == nome_13]
    if _df.empty:
        st.warning("⚠️ Funcionário não encontrado no cadastro.")
        return
    func_13 = _df.iloc[0]

    admissao_13 = None
    _adm = pd.to_datetime(func_13.get("data_admissao"), errors="coerce")  # vazia (NaN) vira NaT
    if pd.notna(_adm):
        admissao_13 = _adm.date()
    else:
        st.error("❌ Data de admissão inválida. Corrija o cadastro do funcionário.")

    salario_13 = float(func_13.get("salario_base") or 0)
    if salario_13 <= 0:
        st.warning("⚠️ Salário base zerado. Atualize o cadastro para calcular corretamente.")

    col_s, col_r = st.columns(2)
    with col_s:
        salario_13 = st.number_input("Salário Base (R$)", value=salario_13,
                                     min_value=0.0, step=100.0, key="dec_sal_13")
    with col_r:
        ref_13 = st.date_input(
            "Data de Referência",
            value=date(int(ano_13), 12, 1),
            key="dec_ref_13",
            help="Padrão: 01/12 do ano para cálculo completo.", format="DD/MM/YYYY")

    if admissao_13 and salario_13 > 0:
        dec = calcular_decimo_terceiro(salario_13, admissao_13,
                                       referencia=ref_13, ano=int(ano_13))
        st.divider()

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Meses Computados", f"{dec['meses_computados']}/12")
        m2.metric("13º Bruto", formatar_moeda(dec["valor_bruto"]))
        _irrf_13 = dec.get("irrf_13", 0)
        if _irrf_13 > 0:
            m3.metric("INSS + IRRF (2ª parc.)",
                      formatar_moeda(dec["inss_13"] + _irrf_13),
                      delta=f"INSS {formatar_moeda(dec['inss_13'])} | IRRF {formatar_moeda(_irrf_13)}")
        else:
            m3.metric("INSS (2ª parc.)", formatar_moeda(dec["inss_13"]))
        m4.metric("💵 Líquido Total", formatar_moeda(dec["liquido_total"]),
                  delta=None if dec["meses_computados"] == 12 else f"Proporcional ({dec['fracao']})")

        st.markdown("#### Detalhamento")
        dados_tabela = [
            {"Verba": "Salário Base Mensal",                 "Valor": formatar_moeda(dec["salario_base"])},
            {"Verba": f"13º Bruto ({dec['fracao']} avos)",  "Valor": formatar_moeda(dec["valor_bruto"])},
            {"Verba": "1ª Parcela (50% do bruto proporcional — pagar até 30/Nov)",
                                                             "Valor": formatar_moeda(dec["primeira_parcela"])},
            {"Verba": "2ª Parcela Bruta",                   "Valor": formatar_moeda(dec["segunda_parcela_bruta"])},
            {"Verba": "(-) INSS sobre 2ª Parcela",          "Valor": f"−{formatar_moeda(dec['inss_13'])}"},
        ]
        if _irrf_13 > 0:
            dados_tabela.append({
                "Verba": f"(-) IRRF sobre 2ª Parcela (alíq. efetiva "
                         f"{dec.get('irrf_13_detalhes', {}).get('aliquota_efetiva', 0):.2f}%)",
                "Valor": f"−{formatar_moeda(_irrf_13)}",
            })
        dados_tabela += [
            {"Verba": "2ª Parcela Líquida", "Valor": formatar_moeda(dec["segunda_parcela_liquida"])},
            {"Verba": "✅ TOTAL LÍQUIDO",   "Valor": formatar_moeda(dec["liquido_total"])},
        ]
        st.dataframe(pd.DataFrame(dados_tabela), width="stretch", hide_index=True)

        if dec["proporcional"]:
            st.info(
                f"ℹ️ Cálculo proporcional: {dec['meses_computados']} meses trabalhados "
                f"no ano {int(ano_13)}. Referência: {ref_13.strftime('%d/%m/%Y')}."
            )

        st.divider()

        # ── PDF do 13º ────────────────────────────────────────────────────────
        # Chave única por funcionário + ano garante que trocar de funcionário
        # ou ano invalida o PDF armazenado e força nova geração.
        _chave_pdf13 = f"_pdf13_{nome_13}_{int(ano_13)}"

        col_btn13, col_dl13 = st.columns([1, 1])
        with col_btn13:
            if st.button("📄 Gerar PDF do 13º", key="btn_pdf_13",
                         width="stretch"):
                with st.spinner("Gerando PDF…"):
                    try:
                        st.session_state[_chave_pdf13] = _gerar_pdf_decimo(
                            func_13.to_dict(), dec
                        )
                    except Exception as _e13:
                        st.error(f"❌ Erro ao gerar PDF: {_e13}")

        # Botão de download persiste enquanto o PDF estiver no session_state
        # (não some no rerun causado pelo clique em "Baixar PDF")
        with col_dl13:
            if _chave_pdf13 in st.session_state:
                _dl_button(
                    "⬇️ Baixar PDF",
                    data=st.session_state[_chave_pdf13],
                    file_name=f"13_salario_{nome_13.replace(' ', '_')}_{int(ano_13)}.pdf",
                    mime="application/pdf",
                    key="dl_pdf_13",
                    width="stretch",
                )
                botao_imprimir_pdf(st.session_state[_chave_pdf13])
