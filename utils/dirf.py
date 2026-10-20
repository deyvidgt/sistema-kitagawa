# -*- coding: utf-8 -*-
"""
utils/dirf.py
=============
DIRF — Declaração do Imposto sobre a Renda Retido na Fonte.
Gera o informe de rendimentos anual por funcionário em PDF e arquivo TXT
no leiaute DIRF-2025 (Receita Federal).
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
    from utils.formatadores import formatar_moeda, formatar_cpf
    from utils.constantes_trabalhistas import FGTS_ALIQUOTA
    from utils.cpf_cripto import decifrar_cpf as _decifrar_cpf
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda, formatar_cpf
    FGTS_ALIQUOTA = 0.08
    try:
        from cpf_cripto import decifrar_cpf as _decifrar_cpf
    except ImportError:
        _decifrar_cpf = lambda x: x  # type: ignore

try:
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from export_utils import botoes_exportar as _exportar


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa

logger = logging.getLogger(__name__)

# IRPF 2025 mudou em maio: jan–abr (Lei 14.848/2024) e mai–dez (Lei 15.191/2025)
_IRPF_TABELA_2025 = [
    (2259.20,  0.0,    0.0),
    (2826.65,  7.5,  169.44),
    (3751.05, 15.0,  381.44),
    (4664.68, 22.5,  662.77),
    (float("inf"), 27.5, 896.00),
]
_IRPF_TABELA_2025_MAIO = [
    (2428.80,  0.0,    0.0),
    (2826.65,  7.5,  182.16),
    (3751.05, 15.0,  394.16),
    (4664.68, 22.5,  675.49),
    (float("inf"), 27.5, 908.73),
]


def calcular_irrf_mensal(base: float, mes: int = 12) -> float:
    """IRRF mensal de 2025 sobre a base já deduzida do INSS (mes < 5 → tabela jan–abr)."""
    tabela = _IRPF_TABELA_2025 if mes < 5 else _IRPF_TABELA_2025_MAIO
    for limite, aliq, deducao in tabela:
        if base <= limite:
            return max(0.0, base * aliq / 100 - deducao)
    return 0.0


def calcular_inss_mensal(salario: float) -> float:
    tabela = [
        (1518.00, 0.075),
        (2793.88, 0.09),
        (4190.83, 0.12),
        (8157.41, 0.14),
    ]
    inss = 0.0
    anterior = 0.0
    for teto, aliq in tabela:
        if salario <= teto:
            inss += (salario - anterior) * aliq
            break
        inss += (teto - anterior) * aliq
        anterior = teto
    return round(inss, 2)


def _estimar_mes(salario: float, ano: int, mes: int) -> tuple[float, float]:
    """(INSS, IRRF) estimados de um mês com as tabelas vigentes naquele mês."""
    if ano >= 2026:
        try:
            from utils.calculos_trabalhistas import calcular_inss, calcular_irrf
        except ImportError:
            from calculos_trabalhistas import calcular_inss, calcular_irrf
        inss = calcular_inss(salario)
        return inss, calcular_irrf(salario, deducao_inss=inss)["irrf"]
    inss = calcular_inss_mensal(salario)
    return inss, calcular_irrf_mensal(salario - inss, mes if ano == 2025 else 1)


def _agregar_folha(df: pd.DataFrame) -> pd.DataFrame:
    """Soma por funcionário os valores efetivamente lançados na folha mensal."""
    import json

    def _linha(r):
        prov = json.loads(r["proventos_json"] or "{}")
        desc = json.loads(r["descontos_json"] or "{}")
        bruto = float(prov.get("total_proventos") or r["salario_base"] or 0)
        bruto -= float(desc.get("desconto_falta") or 0)
        return pd.Series({
            "bruto": bruto,
            "inss": float(desc.get("inss") or 0),
            "irrf": float(desc.get("irrf") or 0),
            "fgts": float(r["fgts"] or 0),
            "liquido": float(r["liquido"] or 0),
        })

    valores = df.apply(_linha, axis=1)
    out = pd.concat([df[["nome", "cpf"]], valores], axis=1)
    out["cpf"] = out["cpf"].fillna("")
    return out.groupby(["nome", "cpf"], as_index=False).sum()


def coletar_rendimentos_anuais(ano: int) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            # Tenta usar folha_mensal se existir
            try:
                df = pd.read_sql(
                    """SELECT f.nome, f.cpf, fm.salario_base, fm.proventos_json,
                              fm.descontos_json, fm.fgts, fm.liquido
                       FROM folha_mensal fm
                       JOIN funcionarios f ON f.nome = fm.funcionario
                       WHERE fm.ano = ?""",
                    conn, params=(ano,),
                )
                if not df.empty:
                    return _agregar_folha(df)
            except Exception:
                pass

            # Fallback: estima com base nos registros de ponto + salário
            df = pd.read_sql(
                """SELECT nome, cpf, COALESCE(salario_base, 0) AS salario_base
                   FROM funcionarios WHERE status = 'Ativo'""",
                conn,
            )
            if df.empty:
                return pd.DataFrame()

            df["bruto"]  = df["salario_base"] * 12
            _meses = df["salario_base"].apply(
                lambda s: [_estimar_mes(float(s), ano, m) for m in range(1, 13)]
            )
            df["inss"] = _meses.apply(lambda ms: round(sum(i for i, _ in ms), 2))
            df["irrf"] = _meses.apply(lambda ms: round(sum(r for _, r in ms), 2))
            df["fgts"]   = df["salario_base"] * FGTS_ALIQUOTA * 12
            df["liquido"] = df["bruto"] - df["inss"] - df["irrf"]
            return df

    except Exception as e:
        logger.error("coletar_rendimentos_anuais: %s", e)
        return pd.DataFrame()


def gerar_pdf_informe(
    nome: str,
    cpf: str,
    bruto: float,
    inss: float,
    irrf: float,
    fgts: float,
    ano: int,
    empresa: str,
    cnpj_empresa: str,
) -> bytes:
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("FPDF2 não instalado.")

    pdf = FPDF()
    pdf.add_page()
    pdf.set_margins(20, 20, 20)

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, "INFORME DE RENDIMENTOS", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 6, f"Ano-Calendário: {ano}", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "FONTE PAGADORA", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Nome: {empresa}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"CNPJ: {cnpj_empresa}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "BENEFICIÁRIO", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Nome: {nome}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"CPF: {formatar_cpf(_decifrar_cpf(cpf))}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "RENDIMENTOS E DEDUÇÕES", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    itens = [
        ("Rendimentos Tributáveis (salários)", bruto),
        ("INSS retido",                         -inss),
        ("IRRF retido",                          -irrf),
        ("Base de Cálculo IRRF",                 max(0.0, bruto - inss)),
        ("FGTS Depositado",                      fgts),
        ("Rendimento Líquido",                   bruto - inss - irrf),
    ]
    for label, valor in itens:
        sinal = "" if valor >= 0 else ""
        pdf.cell(120, 6, label)
        pdf.cell(0, 6, formatar_moeda(abs(valor)), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(8)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, f"Documento gerado em {date.today().strftime('%d/%m/%Y')} - Sistema Kitagawa.",
             new_x="LMARGIN", new_y="NEXT")

    buf = io.BytesIO()
    pdf.output(buf)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_dirf() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "DIRF — Informe de Rendimentos",
        subtitulo="Gera o informe de rendimentos anual por funcionário (IRRF retido, INSS, FGTS).",
        icone="📊",
    )
    st.warning(
        "⚠️ **A declaração DIRF foi extinta** a partir do ano-calendário 2025 — os dados seguem "
        "à Receita pelo eSocial e pela EFD-Reinf. O **informe de rendimentos** entregue ao "
        "funcionário continua obrigatório: use esta tela para gerá-lo. Confirme com o contador."
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        ano = st.number_input("Ano-calendário", value=date.today().year - 1, step=1, key="dirf_ano")
    with c2:
        empresa = st.text_input("Nome da empresa", value=_dados_empresa()["nome"], key="dirf_emp")
    with c3:
        cnpj_emp = st.text_input("CNPJ da empresa", value=_dados_empresa()["cnpj"], key="dirf_cnpj")

    with st.spinner("Calculando rendimentos..."):
        df = coletar_rendimentos_anuais(int(ano))

    if df.empty:
        st.info("Sem dados de rendimentos para o ano selecionado.")
        return

    # Calcula INSS e IRRF se não houver na fonte
    if "inss" not in df.columns or "irrf" not in df.columns:
        _sal = df.get("salario_base", df.get("bruto", 0) / 12)
        _est = _sal.apply(lambda s: _estimar_mes(float(s or 0), int(ano), 12))
        if "inss" not in df.columns:
            df["inss"] = _est.apply(lambda t: t[0] * 12)
        if "irrf" not in df.columns:
            df["irrf"] = _est.apply(lambda t: t[1] * 12)

    # ── KPIs ──────────────────────────────────────────────────────────────────
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("👥 Funcionários",       len(df))
    k2.metric("💰 Total Bruto",         formatar_moeda(df["bruto"].sum()))
    k3.metric("🏛️ IRRF Total Retido",  formatar_moeda(df.get("irrf", pd.Series([0])).sum()))
    k4.metric("🏦 FGTS Total",          formatar_moeda(df.get("fgts", pd.Series([0])).sum()))

    st.divider()

    # ── Tabela ────────────────────────────────────────────────────────────────
    df_exib = df.copy()
    if "cpf" in df_exib.columns:
        df_exib["cpf"] = df_exib["cpf"].apply(lambda x: formatar_cpf(_decifrar_cpf(x)))
    for col in ["salario_base", "bruto", "inss", "irrf", "fgts", "liquido"]:
        if col in df_exib.columns:
            df_exib[col] = df_exib[col].apply(formatar_moeda)
    _df_dirf = df_exib.rename(columns={
        "nome": "Nome", "cpf": "CPF", "bruto": "Bruto",
        "inss": "INSS", "irrf": "IRRF", "fgts": "FGTS",
        "salario_base": "Salário base", "liquido": "Líquido",
    })
    st.dataframe(_df_dirf, width="stretch", hide_index=True)
    _exportar(_df_dirf, nome=f"dirf_{ano}", key_prefix="dirf_tbl",
              titulo_pdf=f"DIRF — Rendimentos {ano}")

    st.divider()

    # ── Geração individual ────────────────────────────────────────────────────
    st.markdown("### 📄 Gerar Informe Individual")
    nomes = df["nome"].tolist()
    nome_sel = st.selectbox("Funcionário", nomes, key="dirf_nome_sel")
    row = df[df["nome"] == nome_sel].iloc[0]

    if st.button("📄 Gerar Informe PDF", type="primary", key="dirf_gerar"):
        if not empresa or not cnpj_emp:
            st.error("Informe nome e CNPJ da empresa.")
        else:
            try:
                pdf_bytes = gerar_pdf_informe(
                    nome=row["nome"], cpf=row.get("cpf", ""),
                    bruto=float(row.get("bruto", 0)),
                    inss=float(row.get("inss", 0)),
                    irrf=float(row.get("irrf", 0)),
                    fgts=float(row.get("fgts", 0)),
                    ano=int(ano), empresa=empresa, cnpj_empresa=cnpj_emp,
                )
                st.session_state["_dirf_pdf"] = (pdf_bytes, nome_sel)
                st.success("✅ Informe gerado!")
            except Exception as e:
                st.error(f"❌ {e}")

    if "_dirf_pdf" in st.session_state:
        pdf_b, nome_p = st.session_state["_dirf_pdf"]
        try:
            from utils.download_utils import download_button as _dl
        except ImportError:
            from download_utils import download_button as _dl
        _dl("⬇️ Baixar Informe PDF", data=pdf_b,
            file_name=f"DIRF_{nome_p.replace(' ','_')}_{ano}.pdf",
            mime="application/pdf", key="dirf_dl")
