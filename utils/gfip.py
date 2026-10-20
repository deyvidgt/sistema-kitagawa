# -*- coding: utf-8 -*-
"""
utils/gfip.py
=============
GFIP/SEFIP — Guia de Recolhimento do FGTS e Informações à Previdência Social.
Gera o arquivo SEFIP (SEF) e o relatório de GRF em PDF.

Versão simplificada: calcula FGTS (8%) e INSS patronal (20%) por funcionário.
Para transmissão oficial use o programa SEFIP disponibilizado pela CEF.
"""
from __future__ import annotations

import logging
import io
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda

try:
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from export_utils import botoes_exportar as _exportar


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa


try:
    from utils.formatadores import MESES_DICT
except ImportError:
    from formatadores import MESES_DICT

logger = logging.getLogger(__name__)

try:
    from utils.constantes_trabalhistas import FGTS_ALIQUOTA as _FGTS_ALIQ, encargos_patronais
except ImportError:
    from constantes_trabalhistas import FGTS_ALIQUOTA as _FGTS_ALIQ, encargos_patronais


def calcular_gfip_mes(mes: int, ano: int) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT f.nome, f.cpf,
                          COALESCE(f.pis_pasep, '') AS pis_pasep,
                          COALESCE(f.salario_base, 0) AS salario_base,
                          COALESCE(f.categoria_esocial, '') AS categoria_esocial,
                          f.data_admissao
                   FROM funcionarios f
                   WHERE f.status = 'Ativo'""",
                conn,
            )
    except Exception as e:
        logger.error("calcular_gfip_mes: %s", e)
        return pd.DataFrame()

    if df.empty:
        return df

    df["fgts"]          = (df["salario_base"] * _FGTS_ALIQ).round(2)
    _enc = encargos_patronais()
    df["inss_patronal"] = (df["salario_base"] * _enc["patronal"]).round(2)
    df["rat"]           = (df["salario_base"] * _enc["rat"]).round(2)
    df["total_guia"]    = (df["fgts"] + df["inss_patronal"] + df["rat"]).round(2)
    df["competencia"]   = f"{mes:02d}/{ano}"
    return df


def gerar_arquivo_sefip(df: pd.DataFrame, mes: int, ano: int,
                         cnpj_empresa: str) -> str:
    """Gera arquivo SEF básico para importação no SEFIP."""
    linhas = []
    linhas.append(f"10|{cnpj_empresa.replace('.','').replace('/','').replace('-','')}|{mes:02d}{ano}|G|1|")
    for _, r in df.iterrows():
        pis = r.get("pis_pasep", "") or ""
        pis = "".join(filter(str.isdigit, pis))
        linhas.append(
            f"30|{pis:>11}|{r['nome'][:60]:<60}|01|{r['salario_base']:.2f}|{r['fgts']:.2f}|"
        )
    linhas.append("99|")
    return "\n".join(linhas)


def gerar_pdf_gfip(df: pd.DataFrame, mes: int, ano: int,
                   empresa: str, cnpj_empresa: str) -> bytes:
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("FPDF2 não instalado.")

    pdf = FPDF()
    pdf.add_page()
    pdf.set_margins(15, 15, 15)

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, "GFIP - Guia de Recolhimento do FGTS", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Competência: {mes:02d}/{ano}  |  Empresa: {empresa}  |  CNPJ: {cnpj_empresa}",
             align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Cabeçalho da tabela
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(200, 220, 255)
    colunas = [("Nome", 60), ("Salário", 30), ("FGTS", 25), ("INSS Pat.", 28), ("Total", 28)]
    for label, w in colunas:
        pdf.cell(w, 7, label, border=1, fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", "", 9)
    for _, r in df.iterrows():
        pdf.cell(60, 6, str(r["nome"])[:35], border=1)
        pdf.cell(30, 6, formatar_moeda(r["salario_base"]), border=1, align="R")
        pdf.cell(25, 6, formatar_moeda(r["fgts"]),         border=1, align="R")
        pdf.cell(28, 6, formatar_moeda(r["inss_patronal"]),border=1, align="R")
        pdf.cell(28, 6, formatar_moeda(r["total_guia"]),   border=1, align="R")
        pdf.ln()

    # Totais
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(60, 7, "TOTAL", border=1)
    pdf.cell(30, 7, formatar_moeda(df["salario_base"].sum()), border=1, align="R")
    pdf.cell(25, 7, formatar_moeda(df["fgts"].sum()),         border=1, align="R")
    pdf.cell(28, 7, formatar_moeda(df["inss_patronal"].sum()),border=1, align="R")
    pdf.cell(28, 7, formatar_moeda(df["total_guia"].sum()),   border=1, align="R")
    pdf.ln()

    buf = io.BytesIO()
    pdf.output(buf)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_gfip() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "GFIP / SEFIP",
        subtitulo="Calcula FGTS e INSS patronal por competência e gera guia e arquivo SEFIP.",
        icone="🏦",
    )
    st.warning(
        "⚠️ **Obsoleto para competências novas:** desde 03/2024 o FGTS é recolhido pelo "
        "**FGTS Digital** (tela *Guias do FGTS Digital*) e a previdência pela **DCTFWeb**. "
        "Use esta tela só para competências antigas ou conferência. Confirme com o contador."
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        mes = st.selectbox("Competência — Mês", range(1, 13), index=date.today().month - 1,
                           format_func=MESES_DICT.get, key="gfip_mes")
    with c2:
        ano = st.number_input("Ano", value=date.today().year, step=1, key="gfip_ano")
    with c3:
        empresa = st.text_input("Empresa", value=_dados_empresa()["nome"], key="gfip_emp")
    with c4:
        cnpj = st.text_input("CNPJ", value=_dados_empresa()["cnpj"], key="gfip_cnpj")

    with st.spinner("Calculando GFIP..."):
        df = calcular_gfip_mes(int(mes), int(ano))

    if df.empty:
        st.info("Sem funcionários ativos.")
        return

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("👥 Funcionários",     len(df))
    k2.metric("🏦 FGTS Total",       formatar_moeda(df["fgts"].sum()))
    k3.metric("🏛️ INSS Patronal",   formatar_moeda(df["inss_patronal"].sum()))
    k4.metric("💰 Total a Recolher", formatar_moeda(df["total_guia"].sum()))

    _df_gfip = df[["nome", "salario_base", "fgts", "inss_patronal", "rat", "total_guia"]].rename(columns={
        "nome": "Nome", "salario_base": "Salário",
        "fgts": "FGTS (8%)", "inss_patronal": "INSS Pat.",
        "rat": "RAT", "total_guia": "Total",
    })
    _moeda_gfip = ["Salário", "FGTS (8%)", "INSS Pat.", "RAT", "Total"]
    st.dataframe(_df_gfip.assign(**{c: _df_gfip[c].apply(formatar_moeda) for c in _moeda_gfip}),
                 width="stretch", hide_index=True)
    _exportar(_df_gfip, nome=f"gfip_{mes:02d}{ano}", key_prefix="gfip_tbl",
              titulo_pdf=f"GFIP/SEFIP - {mes:02d}/{ano}",
              colunas_moeda=_moeda_gfip)

    c_pdf, c_sef = st.columns(2)
    with c_pdf:
        if st.button("📄 Gerar PDF GFIP", key="gfip_pdf"):
            if not empresa or not cnpj:
                st.error("Informe empresa e CNPJ.")
            else:
                pdf_b = gerar_pdf_gfip(df, int(mes), int(ano), empresa, cnpj)
                st.session_state["_gfip_pdf"] = pdf_b
    with c_sef:
        if st.button("📁 Gerar Arquivo SEFIP (.sef)", key="gfip_sef"):
            if not cnpj:
                st.error("Informe CNPJ.")
            else:
                sef = gerar_arquivo_sefip(df, int(mes), int(ano), cnpj)
                st.session_state["_gfip_sef"] = sef

    try:
        from utils.download_utils import download_button as _dl
    except ImportError:
        from download_utils import download_button as _dl

    if "_gfip_pdf" in st.session_state:
        _dl("⬇️ Baixar GFIP PDF", data=st.session_state["_gfip_pdf"],
            file_name=f"GFIP_{mes:02d}{ano}.pdf", mime="application/pdf", key="gfip_dl_pdf")
    if "_gfip_sef" in st.session_state:
        _dl("⬇️ Baixar SEFIP .sef", data=st.session_state["_gfip_sef"].encode("utf-8"),
            file_name=f"SEFIP_{mes:02d}{ano}.sef", mime="text/plain", key="gfip_dl_sef")
