# -*- coding: utf-8 -*-
"""
utils/contrato_pdf.py
=====================
Geração de contrato de trabalho em PDF — CTPS, prazo determinado, experiência.
Usa FPDF2 (mesma dependência já usada pelo sistema).
"""
from __future__ import annotations

import logging
import io
from datetime import date, timedelta
from typing import Optional

import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda, formatar_cpf
    from utils.cpf_cripto import decifrar_cpf
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda, formatar_cpf
    from cpf_cripto import decifrar_cpf

logger = logging.getLogger(__name__)

_TIPOS_CONTRATO = {
    "clt_indeterminado": "CLT — Prazo Indeterminado",
    "clt_experiencia":   "CLT — Contrato de Experiência (90 dias)",
    "clt_determinado":   "CLT — Prazo Determinado",
    "clt_temporario":    "CLT — Temporário (Lei 6019/74)",
    "rural_safra":       "Rural — Contrato de Safra (Lei 5.889/73)",
}

_EMPRESA_PADRAO = "EMPRESA"  # sobrescrito via Configurações quando disponível


def _empresa_nome() -> str:
    try:
        from utils.db import get_configuracao
        return get_configuracao("empresa_nome") or _EMPRESA_PADRAO
    except Exception:
        return _EMPRESA_PADRAO


def gerar_pdf_contrato(
    nome: str,
    cpf: str,
    cargo: str,
    salario: float,
    data_admissao: str,
    tipo: str = "clt_indeterminado",
    prazo_dias: int = 90,
    empresa_nome: Optional[str] = None,
    empresa_cnpj: Optional[str] = None,
    observacoes: str = "",
    atividade_safra: str = "",
) -> bytes:
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("FPDF2 não instalado. Execute: pip install fpdf2")

    emp = empresa_nome or _empresa_nome()
    # Fonte Helvetica core só suporta latin-1 — substitui em-dash por hífen
    tipo_label = _TIPOS_CONTRATO.get(tipo, tipo).replace("—", "-")
    adm = data_admissao[:10] if data_admissao else date.today().isoformat()
    adm_fmt = "/".join(reversed(adm.split("-")))

    if tipo == "clt_experiencia":
        prazo_dias = 90
        vencimento = (date.fromisoformat(adm) + timedelta(days=prazo_dias)).strftime("%d/%m/%Y")
    elif tipo in ("clt_determinado", "rural_safra"):
        vencimento = (date.fromisoformat(adm) + timedelta(days=prazo_dias)).strftime("%d/%m/%Y")
    else:
        vencimento = "Indeterminado"

    pdf = FPDF()
    pdf.add_page()
    pdf.set_margins(25, 20, 25)
    pdf.set_auto_page_break(auto=True, margin=20)

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    # Cabeçalho
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, emp.upper(), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    if empresa_cnpj:
        pdf.cell(0, 5, f"CNPJ: {empresa_cnpj}", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, f"CONTRATO DE TRABALHO - {tipo_label.upper()}", align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # Corpo
    pdf.set_font("Helvetica", "", 11)
    linhas = [
        f"Entre as partes abaixo qualificadas:",
        "",
        f"EMPREGADOR: {emp}",
        f"CNPJ: {empresa_cnpj or 'N/A'}",
        "",
        f"EMPREGADO: {nome}",
        f"CPF: {cpf or 'N/A'}",
        "",
        "Fica celebrado o presente CONTRATO INDIVIDUAL DE TRABALHO, "
        f"na modalidade {tipo_label}, mediante as seguintes cláusulas:",
        "",
        f"CLÁUSULA 1ª — CARGO: O EMPREGADO é contratado para exercer a função de {cargo}.",
        "",
        f"CLÁUSULA 2ª — REMUNERAÇÃO: Salário mensal de {formatar_moeda(salario)}, "
        "pago até o 5º dia útil do mês subsequente.",
        "",
        f"CLÁUSULA 3ª — VIGÊNCIA: Este contrato inicia-se em {adm_fmt} "
        f"com término em {vencimento}.",
        "",
        "CLÁUSULA 4ª — JORNADA: 44 horas semanais, conforme escala definida pelo EMPREGADOR, "
        "respeitados os intervalos previstos na CLT.",
        "",
        "CLÁUSULA 5ª — REGIME: CLT (Decreto-Lei 5.452/1943) e demais legislações aplicáveis.",
        "",
    ]
    if tipo == "rural_safra":
        safra = atividade_safra.strip() or "a ser indicada pelo EMPREGADOR"
        linhas[linhas.index("CLÁUSULA 5ª — REGIME: CLT (Decreto-Lei 5.452/1943) e demais legislações aplicáveis.")] = (
            "CLÁUSULA 5ª — REGIME: trabalho rural, Lei 5.889/1973, e, no que couber, a CLT.")
        vig = [i for i, l in enumerate(linhas) if l.startswith("CLÁUSULA 3ª")][0]
        linhas[vig] = (
            f"CLÁUSULA 3ª — VIGÊNCIA (CONTRATO DE SAFRA): Este contrato inicia-se em {adm_fmt} e vigorará "
            f"durante a safra de {safra}, com término previsto em {vencimento}. Por depender das variações "
            "estacionais da atividade agrária (Lei 5.889/1973, art. 14, parágrafo único), o término poderá "
            "ocorrer antes ou depois da data prevista, conforme o fim efetivo da safra.")
        linhas += [
            "CLÁUSULA 6ª — TÉRMINO: Encerrada a safra, o contrato extingue-se de pleno direito, "
            "sendo pagas as verbas devidas (saldo de salário, 13º salário e férias proporcionais "
            "com 1/3), além da liberação do FGTS.",
            "",
        ]
    if tipo == "clt_experiencia":
        linhas += [
            "CLÁUSULA 6ª — PRORROGAÇÃO: Ao término do prazo de experiência, "
            "o contrato poderá ser prorrogado por igual período, nos termos do art. 451 da CLT.",
            "",
        ]
    if observacoes:
        linhas += [f"OBSERVAÇÕES: {observacoes}", ""]

    linhas += [
        "Por estarem assim justos e contratados, assinam o presente instrumento em 2 vias.",
        "",
        f"Local e data: _________________, {date.today().strftime('%d/%m/%Y')}",
    ]

    for linha in linhas:
        if linha == "":
            pdf.ln(2.5)   # espaçador enxuto — não gasta uma linha inteira
        else:
            pdf.multi_cell(0, 5.5, linha.replace("—", "-"), new_x="LMARGIN", new_y="NEXT")

    # Assinaturas lado a lado (texto com sublinhados não cabia na largura e quebrava em 2 linhas)
    pdf.ln(16)
    larg = (pdf.w - pdf.l_margin - pdf.r_margin - 10) / 2
    x2 = pdf.l_margin + larg + 10
    y = pdf.get_y()
    pdf.line(pdf.l_margin, y, pdf.l_margin + larg, y)
    pdf.line(x2, y, x2 + larg, y)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_xy(pdf.l_margin, y + 1)
    pdf.cell(larg, 5, "EMPREGADOR", align="C")
    pdf.set_x(x2)
    pdf.cell(larg, 5, "EMPREGADO", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(larg, 5, emp[:45].replace("—", "-"), align="C")
    pdf.set_x(x2)
    pdf.cell(larg, 5, nome[:45], align="C", new_x="LMARGIN", new_y="NEXT")

    buf = io.BytesIO()
    pdf.output(buf)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_contrato_pdf() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Geração de Contrato de Trabalho",
        subtitulo="Gera contrato em PDF — prazo indeterminado, experiência, determinado, temporário ou de safra.",
        icone="📝",
    )

    try:
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT nome, COALESCE(NULLIF(TRIM(cargo), ''), funcao), COALESCE(salario_base,0),
                          data_admissao, cpf
                   FROM funcionarios
                   WHERE UPPER(TRIM(COALESCE(status,''))) NOT IN ('DEMITIDO', 'INATIVO')
                   ORDER BY nome"""
            ).fetchall()
        func_map = {r[0]: r for r in rows}
    except Exception:
        func_map = {}

    c1, c2 = st.columns([2, 1])
    with c1:
        nome_sel = st.selectbox("Funcionário", list(func_map.keys()), key="ct_nome")
    with c2:
        tipo = st.selectbox(
            "Tipo de contrato",
            list(_TIPOS_CONTRATO.keys()),
            format_func=lambda k: _TIPOS_CONTRATO[k],
            key="ct_tipo",
        )

    dados = func_map.get(nome_sel, ("", "", 0.0, "", ""))
    cargo    = st.text_input("Cargo",   value=dados[1] if dados[1] else "", key="ct_cargo")
    salario  = st.number_input("Salário (R$)", value=float(dados[2]) if dados[2] else 0.0,
                                step=100.0, key="ct_sal")
    try:
        from utils.documentos_rh import _data as _ler_data
    except ImportError:
        from documentos_rh import _data as _ler_data
    data_adm = st.date_input("Data de admissão", value=_ler_data(dados[3]) or date.today(),
                             format="DD/MM/YYYY", key="ct_adm").isoformat()
    cpf_val  = st.text_input("CPF", value=formatar_cpf(decifrar_cpf(dados[4])) if dados[4] else "", key="ct_cpf")

    c3, c4 = st.columns(2)
    with c3:
        empresa_nome = st.text_input("Nome da empresa", value=_empresa_nome(), key="ct_emp")
    with c4:
        empresa_cnpj = st.text_input("CNPJ da empresa", value="", key="ct_cnpj")

    prazo = 90
    safra = ""
    if tipo == "rural_safra":
        c5, c6 = st.columns(2)
        safra = c5.text_input("Safra / cultura", placeholder="Ex.: café 2026/2027", key="ct_safra")
        prazo = c6.number_input("Duração prevista (dias)", value=120, step=15, min_value=1, key="ct_prazo_safra",
                                help="Só para a data prevista de término: o contrato acaba quando a safra acabar.")
    elif tipo in ("clt_determinado", "clt_experiencia"):
        prazo = st.number_input("Prazo (dias)", value=90, step=30, min_value=1, key="ct_prazo")

    obs = st.text_area("Observações adicionais", height=80, key="ct_obs")

    if st.button("📄 Gerar Contrato PDF", type="primary", key="ct_gerar"):
        try:
            pdf_bytes = gerar_pdf_contrato(
                nome=nome_sel, cpf=cpf_val, cargo=cargo, salario=salario,
                data_admissao=data_adm, tipo=tipo, prazo_dias=int(prazo),
                empresa_nome=empresa_nome, empresa_cnpj=empresa_cnpj,
                observacoes=obs, atividade_safra=safra,
            )
            st.session_state["_ct_pdf"] = pdf_bytes
            st.success("✅ Contrato gerado com sucesso!")
        except Exception as e:
            st.error(f"❌ Erro ao gerar PDF: {e}")

    if "_ct_pdf" in st.session_state:
        try:
            from utils.download_utils import download_button as _dl
        except ImportError:
            from download_utils import download_button as _dl
        _arq_ct = f"contrato_{nome_sel.replace(' ', '_')}_{date.today().strftime('%Y%m%d')}.pdf"
        _dl(
            "⬇️ Baixar Contrato PDF",
            data=st.session_state["_ct_pdf"],
            file_name=_arq_ct,
            mime="application/pdf",
            key="ct_dl",
        )
        botao_imprimir_pdf(st.session_state["_ct_pdf"])
        try:
            from utils.assinaturas import botao_enviar_assinatura as _assinar
        except ImportError:
            from assinaturas import botao_enviar_assinatura as _assinar
        _assinar("contrato", nome_sel, "Contrato de trabalho", _arq_ct,
                 st.session_state["_ct_pdf"], key="ct_assinar")
        try:
            from utils.email_envio import botao_enviar as _enviar_email
        except ImportError:
            from email_envio import botao_enviar as _enviar_email
        _enviar_email(nome_sel, "Contrato de trabalho",
                      f"Olá, {nome_sel}.\n\nSegue o seu contrato de trabalho para conferência.\n\nRH",
                      [(_arq_ct, st.session_state["_ct_pdf"], "application/pdf")], chave="ct_email")
