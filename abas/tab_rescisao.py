# -*- coding: utf-8 -*-
"""
abas/tab_rescisao.py
====================
Tab "Rescisão Contratual" extraída de decimo_terceiro.py.
"""
from __future__ import annotations
import logging

try:
    from utils.constantes_trabalhistas import (
        SALARIO_MINIMO, JORNADA_MENSAL, FGTS_ALIQUOTA,
        ADICIONAL_NOTURNO, ADICIONAL_HORA_EXTRA_50, ADICIONAL_HORA_EXTRA_100,
    )
except ImportError:
    try:
        from constantes_trabalhistas import (
            SALARIO_MINIMO, JORNADA_MENSAL, FGTS_ALIQUOTA,
            ADICIONAL_NOTURNO, ADICIONAL_HORA_EXTRA_50, ADICIONAL_HORA_EXTRA_100,
        )
    except ImportError:
        SALARIO_MINIMO = 1518.00
        JORNADA_MENSAL = 220.0
        FGTS_ALIQUOTA  = 0.08
        ADICIONAL_NOTURNO = 0.20
        ADICIONAL_HORA_EXTRA_50 = 0.50
        ADICIONAL_HORA_EXTRA_100 = 1.00

from datetime import date

import pandas as pd
import streamlit as st

from utils.calculos_trabalhistas import calcular_rescisao, descricao_aviso, _TIPOS_DEMISSAO
from utils.trct import gerar_trct
from utils.formatadores import formatar_moeda
from utils.download_utils import botao_imprimir_pdf, download_button as _dl_button
logger = logging.getLogger(__name__)


def render(df_func: pd.DataFrame) -> None:
    """Renderiza a seção de rescisão contratual."""
    st.subheader("📋 Rescisão Contratual")
    st.caption(
        "Calcula todas as verbas rescisórias conforme CLT + "
        "Lei 13.467/2017 (Reforma Trabalhista). INSS e IRRF progressivos 2026."
    )

    col_fr, col_tr = st.columns([2, 1])
    with col_fr:
        nome_res = st.selectbox("👤 Funcionário", df_func["nome"].tolist(), key="dec_func_res")
    with col_tr:
        tipo_res = st.selectbox(
            "Tipo de Desligamento",
            options=list(_TIPOS_DEMISSAO.keys()),
            format_func=lambda k: _TIPOS_DEMISSAO[k],
            key="dec_tipo_res",
        )

    _df = df_func[df_func["nome"] == nome_res]
    if _df.empty:
        st.warning("⚠️ Funcionário não encontrado no cadastro.")
        return
    func_res = _df.iloc[0]

    admissao_res = None
    try:
        admissao_res = pd.to_datetime(func_res["data_admissao"]).date()
    except Exception:
        st.error("❌ Data de admissão inválida.")

    data_dem_default = date.today()
    try:
        if func_res.get("data_demissao"):
            data_dem_default = pd.to_datetime(func_res["data_demissao"]).date()
    except Exception:
        pass

    col_dr, col_sr, col_bh, col_fg = st.columns(4)
    with col_dr:
        demissao_res = st.date_input("Data de Demissão", value=data_dem_default, key="dec_dem_res", format="DD/MM/YYYY")
    with col_sr:
        salario_res = st.number_input("Salário Base (R$)",
                                      value=float(func_res.get("salario_base") or 0),
                                      min_value=0.0, step=100.0, key="dec_sal_res")
    with col_bh:
        banco_horas = st.number_input("Saldo Banco de Horas (h)",
                                       value=0.0, step=0.5, key="dec_bh_res",
                                       help="Positivo = horas a pagar. Negativo = desconto.")
    with col_fg:
        # ✅ FIX: estimativa automática do saldo FGTS baseada em 8% × salário × meses trabalhados.
        # O usuário ainda pode editar — mas não começa com zero (que resulta em multa R$0,00).
        _fgts_estimado = 0.0
        if admissao_res and salario_res > 0 and demissao_res and demissao_res >= admissao_res:
            try:
                from dateutil.relativedelta import relativedelta as _rd
                _meses = _rd(demissao_res, admissao_res).years * 12 + _rd(demissao_res, admissao_res).months
            except ImportError:
                _meses = max(0, (demissao_res - admissao_res).days // 30)
            _fgts_estimado = round(salario_res * FGTS_ALIQUOTA * max(_meses, 1), 2)
        fgts_acum = st.number_input(
            "FGTS Acumulado (R$)",
            value=_fgts_estimado, min_value=0.0, step=100.0,
            key="dec_fgts_res",
            help=(
                "Saldo total na conta FGTS para calcular a multa de 40%. "
                "Valor pré-preenchido com estimativa (8% × salário × meses). "
                "Ajuste com o saldo real do extrato FGTS."
            ),
        )

    try:
        from abas.rescisao import _ferias_gozadas, _vales_do_mes, campos_aviso_e_descontos
    except ImportError:
        from rescisao import _ferias_gozadas, _vales_do_mes, campos_aviso_e_descontos
    _per_goz, _dias_goz = _ferias_gozadas(nome_res)
    per_gozados_res = st.number_input(
        "🏖️ Períodos de férias já gozados",
        min_value=0, value=int(_per_goz), step=1, key="dec_per_goz_res",
        help=(
            f"Sugestão a partir das férias registradas no sistema ({_dias_goz} dias). "
            "Períodos completos não gozados entram como férias vencidas; "
            "os que passaram do prazo concessivo são pagos em dobro (CLT art. 137)."
        ),
    )
    extras = campos_aviso_e_descontos(tipo_res, "dec_res", _vales_do_mes(nome_res, demissao_res))

    if admissao_res and salario_res > 0 and demissao_res >= admissao_res:
        # ✅ FIX: sem try/except, qualquer erro em calcular_rescisao expunha
        # traceback completo na tela do usuário (dados internos + stack trace).
        try:
            res = calcular_rescisao(
                salario_base=salario_res,
                admissao=admissao_res,
                demissao=demissao_res,
                tipo_demissao=tipo_res,
                saldo_banco_horas=banco_horas,
                fgts_acumulado=fgts_acum,
                periodos_gozados=int(per_gozados_res),
                **extras,
            )
        except Exception as _e_res:
            st.error(f"❌ Erro ao calcular rescisão: {_e_res}")
            return
        av = res["aviso_previo"]

        st.divider()
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Tempo de Casa", res["tempo_casa"])
        m2.metric("Aviso Prévio", descricao_aviso(res).split(" - ")[0],
                  help=descricao_aviso(res))
        m3.metric("Total Bruto", formatar_moeda(res["total_bruto"]))
        _irrf_res = res.get("irrf_rescisao", 0)
        _delta_desc = (
            f"−{formatar_moeda(res['inss_rescisao'])} INSS"
            + (f" | −{formatar_moeda(_irrf_res)} IRRF" if _irrf_res > 0 else "")
            + (f" | −{formatar_moeda(res['total_descontos'])} outros" if res.get("total_descontos") else "")
        )
        m4.metric("💵 Líquido a Receber", formatar_moeda(res["total_liquido"]), delta=_delta_desc)

        st.markdown("#### Verbas Rescisórias")
        df_verbas = pd.DataFrame(res["detalhes"])
        df_verbas["valor"] = df_verbas["valor"].apply(formatar_moeda)
        df_verbas.columns = ["Descrição", "Valor"]
        st.dataframe(df_verbas, width="stretch", hide_index=True)

        col_inss, col_irrf, col_tot = st.columns([2, 2, 1])
        with col_inss:
            st.info(f"INSS sobre rescisão: {formatar_moeda(res['inss_rescisao'])}")
        with col_irrf:
            if _irrf_res > 0:
                _det = res.get("irrf_rescisao_detalhes", {})
                st.info(f"IRRF: {formatar_moeda(_irrf_res)} "
                        f"(alíq. efetiva {_det.get('aliquota_efetiva', 0):.2f}%)")
            else:
                st.info("IRRF: isento (base abaixo de R$ 2.259,20)")
        with col_tot:
            st.success(f"**Líquido: {formatar_moeda(res['total_liquido'])}**")
        for _d in res.get("descontos", []):
            st.write(f"• (−) {_d['desconto']}: {formatar_moeda(_d['valor'])}")
        st.caption(f"⏰ Pagar até **{res['prazo_pagamento']:%d/%m/%Y}** (CLT art. 477, §6º).")

        st.markdown("#### Aviso Prévio — Lei 12.506/2011")
        st.table(pd.DataFrame([{
            "Dias Base": 30,
            "Anos Completos": av["anos_completos"],
            "Acréscimo (3 dias/ano)": av["dias_acrescimo"],
            "Nesta rescisão": descricao_aviso(res),
            "Valor": formatar_moeda(res["aviso_valor"]),
        }]))

        st.divider()

        _chave_pdf_res = f"_pdf_res_{nome_res}_{demissao_res}"
        col_btn_res, col_dl_res = st.columns([1, 1])
        with col_btn_res:
            if st.button("📄 Gerar TRCT para assinatura (PDF)", key="btn_pdf_res",
                         width="stretch"):
                with st.spinner("Gerando PDF…"):
                    try:
                        st.session_state[_chave_pdf_res] = gerar_trct(nome_res, res)
                    except Exception as _e_res_pdf:
                        st.error(f"❌ Erro ao gerar PDF: {_e_res_pdf}")

        with col_dl_res:
            if _chave_pdf_res in st.session_state:
                _dl_button(
                    "⬇️ Baixar TRCT",
                    data=st.session_state[_chave_pdf_res],
                    file_name=f"TRCT_{nome_res.replace(' ', '_')}_{demissao_res}.pdf",
                    mime="application/pdf",
                    key="dl_pdf_res",
                    width="stretch",
                )
                botao_imprimir_pdf(st.session_state[_chave_pdf_res])

    elif admissao_res and demissao_res < admissao_res:
        st.error("❌ A data de demissão não pode ser anterior à admissão.")
