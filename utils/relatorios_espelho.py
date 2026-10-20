# -*- coding: utf-8 -*-
"""
relatorios_espelho.py — Espelho de ponto mensal em PDF e tela
=============================================================
Sistema Kitagawa v2026.5

Gera o espelho de ponto individual por funcionário e mês:
  • Visualização em tela (tabela formatada com totais)
  • Exportação em PDF para arquivamento e assinatura
  • Download direto via st.download_button
"""
from __future__ import annotations

import io
import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)

NOME_EMPRESA  = "MARCELO KITAGAWA E OUTRO"
CNPJ_EMPRESA  = "80.014.078/0001-86"
COLUNAS_PONTO = ["data", "entrada", "saida", "almoco_ida", "almoco_retorno",
                 "normal", "extra_50", "extra_100", "adicional_noturno", "total_horas"]

try:
    from fpdf import FPDF as _FPDF_BASE
except ImportError:
    _FPDF_BASE = object  # type: ignore


class _EspelhoPDF(_FPDF_BASE):
    def header(self):
        try:
            from utils.pdf_base import inserir_logo as _inserir_logo
        except ImportError:
            from pdf_base import inserir_logo as _inserir_logo
        _inserir_logo(self)
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 8, NOME_EMPRESA, new_x="LMARGIN", new_y="NEXT", align="C")
        self.set_font("Helvetica", "", 9)
        self.cell(0, 5, f"CNPJ: {CNPJ_EMPRESA}", new_x="LMARGIN", new_y="NEXT", align="C")
        self.set_font("Helvetica", "B", 11)
        self.cell(0, 7, "ESPELHO DE PONTO MENSAL", new_x="LMARGIN", new_y="NEXT", align="C")
        self.set_draw_color(180, 180, 180)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(2)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5,
                  f"Sistema Kitagawa · Gerado em {date.today().strftime('%d/%m/%Y')} · Pág. {self.page_no()}",
                  align="C")


try:
    from utils.formatadores import MESES_DICT as MESES_PT
except ImportError:
    from formatadores import MESES_DICT as MESES_PT


# ── Gerador de PDF ────────────────────────────────────────────────────────────

def _gerar_pdf_espelho(
    nome: str,
    mes: int,
    ano: int,
    df: pd.DataFrame,
    funcao: str = "",
    equipe: str = "",
) -> bytes:
    """Gera PDF do espelho de ponto. Retorna bytes do arquivo."""
    try:
        from fpdf import FPDF  # noqa: F401 — verifica disponibilidade
    except ImportError:
        raise ImportError("fpdf2 não instalado — pip install fpdf2")

    pdf = _EspelhoPDF(orientation="L", format="A4")
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_font("Helvetica", "", 10)

    # Cabeçalho do funcionário
    mes_nome = MESES_PT.get(mes, str(mes))
    pdf.set_fill_color(240, 240, 240)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(90, 7, f"Funcionário: {nome}", border=1, fill=True)
    pdf.cell(60, 7, f"Função: {funcao or '--'}", border=1, fill=True)
    pdf.cell(57, 7, f"Setor: {equipe or '--'}", border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(90, 7, f"Competência: {mes_nome}/{ano}", border=1, fill=True)
    pdf.cell(117, 7, f"Emissão: {date.today().strftime('%d/%m/%Y')}", border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # Cabeçalho da tabela
    cabecalhos = ["Data", "Dia", "Entrada", "Saída", "Alm. Saída", "Alm. Ret.",
                  "Horas Norm.", "Extra 50%", "Extra 100%", "Add. Not.", "Total"]
    larguras   = [20, 12, 18, 18, 18, 18, 22, 18, 22, 18, 20]

    pdf.set_font("Helvetica", "B", 8)
    pdf.set_fill_color(220, 220, 220)
    for cab, larg in zip(cabecalhos, larguras):
        pdf.cell(larg, 6, cab, border=1, align="C", fill=True)
    pdf.ln()

    # Linhas de dados
    pdf.set_font("Helvetica", "", 8)
    dias_pt = {0:"Seg",1:"Ter",2:"Qua",3:"Qui",4:"Sex",5:"Sáb",6:"Dom"}
    fill = False
    totais = {"normal":0.0,"extra_50":0.0,"extra_100":0.0,"adicional_noturno":0.0,"total_horas":0.0}

    for _, row in df.iterrows():
        data_val = str(row.get("data",""))
        try:
            d = date.fromisoformat(data_val[:10])
            data_fmt = d.strftime("%d/%m/%Y")
            dia_sem  = dias_pt.get(d.weekday(), "")
            is_fim   = d.weekday() >= 5
        except Exception:
            data_fmt = data_val[:10]
            dia_sem  = ""
            is_fim   = False

        if is_fim:
            pdf.set_fill_color(245, 230, 230)
        elif fill:
            pdf.set_fill_color(248, 248, 248)
        else:
            pdf.set_fill_color(255, 255, 255)

        def _h(col: str) -> str:
            v = row.get(col, 0)
            if pd.isna(v) or v == 0:
                return ""
            try:
                return f"{float(v):.2f}h"
            except Exception:
                return str(v)

        vals = [
            data_fmt, dia_sem,
            str(row.get("entrada","--")), str(row.get("saida","--")),
            str(row.get("almoco_ida","--")), str(row.get("almoco_retorno","--")),
            _h("normal"), _h("extra_50"), _h("extra_100"),
            _h("adicional_noturno"), _h("total_horas"),
        ]

        for val, larg in zip(vals, larguras):
            pdf.cell(larg, 5, str(val), border=1, align="C", fill=True)
        pdf.ln()
        fill = not fill

        for col in totais:
            try:
                totais[col] += float(row.get(col, 0) or 0)
            except Exception:
                pass

    # Linha de totais
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_fill_color(220, 235, 220)
    pdf.cell(sum(larguras[:6]), 6, "TOTAIS DO MÊS", border=1, align="R", fill=True)
    for col, larg in zip(["normal","extra_50","extra_100","adicional_noturno","total_horas"], larguras[6:]):
        v = totais[col]
        pdf.cell(larg, 6, f"{v:.2f}h" if v else "--", border=1, align="C", fill=True)
    pdf.ln(8)

    # Resumo financeiro (se houver salário)
    t_norm  = totais["normal"]
    t_e50   = totais["extra_50"]
    t_e100  = totais["extra_100"]
    t_not   = totais["adicional_noturno"]
    t_total = totais["total_horas"]
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, f"Total horas: {t_total:.2f}h  |  Normais: {t_norm:.2f}h  |  "
             f"Extra 50%: {t_e50:.2f}h  |  Extra 100%: {t_e100:.2f}h  |  "
             f"Ad. Noturno: {t_not:.2f}h", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)

    # Área de assinatura
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(130, 5, "_" * 55, new_x="RIGHT", new_y="TOP")
    pdf.cell(0, 5, "_" * 45, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(130, 5, "Assinatura do Colaborador", new_x="RIGHT", new_y="TOP")
    pdf.cell(0, 5, "Responsável / RH", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(0, 4,
        "Declaro que os registros acima são fiéis ao meu horário de trabalho no período indicado.",
        ln=True)

    buf = io.BytesIO()
    pdf.output(buf)
    return buf.getvalue()


# ── Interface Streamlit ───────────────────────────────────────────────────────

def _secao_espelho_ponto(
    df_ponto: pd.DataFrame,
    nome_sel: str,
    mes_ref_num: int,
    ano_ref: int,
    total_horas_mes: float = 0.0,
    funcao: str = "",
    equipe: str = "",
) -> None:
    """
    Renderiza o espelho de ponto na aba de Relatórios.

    Args:
        df_ponto:        DataFrame com colunas de ponto do mês filtrado.
        nome_sel:        Nome do funcionário.
        mes_ref_num:     Número do mês (1-12).
        ano_ref:         Ano de referência.
        total_horas_mes: Total de horas calculado.
        funcao:          Função do colaborador.
        equipe:          Equipe/setor do colaborador.
    """
    mes_nome = MESES_PT.get(int(mes_ref_num), str(mes_ref_num))

    # Cabeçalho
    col_info, col_btn = st.columns([5, 2])
    with col_info:
        st.markdown(
            f"**{nome_sel}** &nbsp;·&nbsp; {mes_nome}/{ano_ref}"
            f"{' &nbsp;·&nbsp; ' + funcao if funcao else ''}"
        )
    with col_btn:
        # Botão de download do PDF
        try:
            _df_pdf = df_ponto.copy()
            for col in COLUNAS_PONTO:
                if col not in _df_pdf.columns:
                    _df_pdf[col] = 0 if col in ("normal","extra_50","extra_100",
                                                  "adicional_noturno","total_horas") else ""

            pdf_bytes = _gerar_pdf_espelho(
                nome=nome_sel, mes=int(mes_ref_num), ano=int(ano_ref),
                df=_df_pdf, funcao=funcao, equipe=equipe,
            )
            nome_arquivo = (
                f"Espelho_{nome_sel.split()[0]}_{int(mes_ref_num):02d}_{ano_ref}.pdf"
            )
            st.download_button(
                label="📄 Baixar PDF",
                data=pdf_bytes,
                file_name=nome_arquivo,
                mime="application/pdf",
                key=f"dl_espelho_{nome_sel}_{mes_ref_num}_{ano_ref}",
                width="stretch",
                type="primary",
            )
            botao_imprimir_pdf(pdf_bytes)
        except Exception as _e_pdf:
            logger.warning("espelho: PDF: %s", _e_pdf)
            st.warning("⚠️ PDF indisponível — fpdf2 não instalado.")

    # Tabela visual
    if df_ponto is None or df_ponto.empty:
        st.info("Nenhum registro de ponto para o período selecionado.")
        return

    # Preparar exibição
    df_exib = pd.DataFrame()
    try:
        df_exib["Data"]       = pd.to_datetime(df_ponto["data"], errors="coerce").dt.strftime("%d/%m/%Y")
        df_exib["Entrada"]    = df_ponto.get("entrada", "")
        df_exib["Saída"]      = df_ponto.get("saida", "")
        df_exib["Alm. Saída"] = df_ponto.get("almoco_ida", "")
        df_exib["Alm. Ret."]  = df_ponto.get("almoco_retorno", "")

        def _fmt_h(col: str) -> pd.Series:
            raw = df_ponto[col] if col in df_ponto.columns else pd.Series([0]*len(df_ponto))
            s = pd.to_numeric(raw, errors="coerce").fillna(0)
            return s.apply(lambda v: f"{v:.2f}h" if v > 0 else "--")

        df_exib["Normais"]    = _fmt_h("normal")
        df_exib["Extra 50%"]  = _fmt_h("extra_50")
        df_exib["Extra 100%"] = _fmt_h("extra_100")
        df_exib["Ad. Not."]   = _fmt_h("adicional_noturno")
        df_exib["Total"]      = _fmt_h("total_horas")
    except Exception as _e_tab:
        logger.warning("espelho: tabela: %s", _e_tab)
        df_exib = df_ponto

    st.dataframe(df_exib, width="stretch", hide_index=True)

    # Totais
    t_norm  = pd.to_numeric(df_ponto["normal"]  if "normal"   in df_ponto.columns else pd.Series([0]), errors="coerce").fillna(0).sum()
    t_e50   = pd.to_numeric(df_ponto["extra_50"] if "extra_50" in df_ponto.columns else pd.Series([0]), errors="coerce").fillna(0).sum()
    t_e100  = pd.to_numeric(df_ponto["extra_100"] if "extra_100" in df_ponto.columns else pd.Series([0]), errors="coerce").fillna(0).sum()
    t_not   = pd.to_numeric(df_ponto["adicional_noturno"] if "adicional_noturno" in df_ponto.columns else pd.Series([0]), errors="coerce").fillna(0).sum()
    t_total = float(total_horas_mes) if total_horas_mes else \
              pd.to_numeric(df_ponto.get("total_horas", 0), errors="coerce").fillna(0).sum()

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("⏱️ Total",      f"{num_br(t_total, '.2f')}h")
    c2.metric("✅ Normais",     f"{num_br(t_norm, '.2f')}h")
    c3.metric("💛 Extra 50%",  f"{num_br(t_e50, '.2f')}h")
    c4.metric("🔴 Extra 100%", f"{num_br(t_e100, '.2f')}h")
    c5.metric("🌙 Noturno",    f"{num_br(t_not, '.2f')}h")
