# -*- coding: utf-8 -*-
"""
utils/exportacao_pdf.py
========================
Geração do PDF consolidado mensal — Sistema Kitagawa.
Extraído de exportacao_consolidada.py para reduzir tamanho e melhorar responsividade.
Contém gerar_pdf_consolidado() com fpdf2.
"""
from __future__ import annotations
from utils.decimo_pdf import _pdf_safe  # sanitiza Latin-1 para fpdf2
import io, logging, calendar, os
from datetime import date, datetime
from typing import Optional

import pandas as pd

from utils.db import get_connection
from utils.calculos import calcular_pagamento, calcular_horas_trabalhadas
from utils.formatadores import formatar_moeda, MESES_PT
# Importações internas — busca de dados e cálculo ficaram em exportacao_excel
# ✅ FIX: import absoluto em vez de relativo (.exportacao_excel) para garantir
# que sys.modules['utils.exportacao_excel'] seja o mesmo objeto em patches de teste.
from utils.exportacao_excel import (
    _buscar_funcionarios_ativos,
    _buscar_registros_mes,
    _buscar_ferias_mes,
    _buscar_escala_mes,
    _calcular_resumo_funcionario,
)

logger = logging.getLogger(__name__)

try:
    from fpdf import FPDF as _FPDF_BASE
except ImportError:
    _FPDF_BASE = object  # type: ignore


class _ConsolidadoPDF(_FPDF_BASE):
    def __init__(self, has_logo: bool, logo_path, nome_mes: str, ano: int, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._has_logo = has_logo
        self._logo_path = logo_path
        self._nome_mes = nome_mes
        self._ano = ano

    def header(self):
        self.set_fill_color(31, 78, 121)
        self.rect(0, 0, 297, 16, "F")
        if self._has_logo:
            self.image(self._logo_path, x=10, y=1.5, w=13, h=13)
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(255, 255, 255)
        self.set_y(4)
        self.cell(0, 8, f"SISTEMA KITAGAWA - FECHAMENTO {self._nome_mes.upper()}/{self._ano}", align="C")
        self.ln(16)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 8,
                  f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}  "
                  f".  Pagina {self.page_no()} / {{nb}}",
                  align="C")


def gerar_pdf_consolidado(mes: int, ano: int) -> bytes:
    """
    Gera PDF com resumo financeiro consolidado de todos os funcionários.
    Usa fpdf2 (já instalado no requirements.txt).

    Returns:
        bytes — conteúdo do arquivo .pdf
    """
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("fpdf2 não instalado. Execute: pip install fpdf2")

    df_func = _buscar_funcionarios_ativos()
    if df_func.empty:
        raise ValueError("Nenhum funcionário ativo encontrado.")

    df_registros = _buscar_registros_mes(mes, ano)
    df_ferias    = _buscar_ferias_mes(mes, ano)
    df_escala    = _buscar_escala_mes(mes, ano)

    resumos = []
    for _, func_row in df_func.iterrows():
        nome     = func_row["nome"]
        sal_base = float(func_row.get("salario_base") or 0)
        res = _calcular_resumo_funcionario(
            nome=nome,
            salario_base=sal_base,
            df_registros_mes=df_registros,
            df_ferias=df_ferias,
            df_escala=df_escala,
            mes=mes,
            ano=ano,
        )
        res["funcao"] = str(func_row.get("funcao", "") or "")
        res["equipe"] = str(func_row.get("equipe", "") or "")
        resumos.append(res)

    nome_mes = MESES_PT[mes - 1]

    # ✅ FIX BUG 30: _sp() definido ANTES da classe PDF.
    # header() é chamado por pdf.add_page() — se _sp() estiver definido depois,
    # qualquer char fora do latin-1 no cabeçalho causa NameError/crash imediato.
    # Helvetica (built-in fpdf2) suporta apenas latin-1; "—" (U+2014) não está nesse range.
    _UNICODE_SUB_PDF = str.maketrans({
        "\u2014": "-",  "\u2013": "-",  "\u2012": "-",  "\u2015": "-",
        "\u201c": '"',  "\u201d": '"',  "\u2018": "'",  "\u2019": "'",
        "\u2026": "...","\u00a0": " ",  "\u2022": "*",  "\u00b7": ".",
    })
    def _sp(v) -> str:
        if not v:
            return ""
        return str(v).translate(_UNICODE_SUB_PDF).encode("latin-1", errors="replace").decode("latin-1")

    # Pré-sanitiza strings usadas no cabeçalho (avaliadas em tempo de criação do PDF)
    _nome_mes_safe = _sp(nome_mes)

    from utils.decimo_pdf import _get_logo_path
    _logo_path = _get_logo_path()
    _has_logo  = _logo_path is not None

    # ── Descontos por funcionário ─────────────────────────────────────────────
    try:
        from utils.descontos import total_descontos as _total_descontos
        for r in resumos:
            r["v_descontos"] = _total_descontos(r["nome"], mes, ano)
            r["v_liquido"]   = round(max(0.0, r["v_bruto"] - r["v_descontos"]), 2)
    except Exception as _e_desc:
        logger.warning("Descontos indisponíveis no PDF consolidado: %s", _e_desc)
        for r in resumos:
            r["v_descontos"] = 0.0
            r["v_liquido"]   = r["v_bruto"]

    pdf = _ConsolidadoPDF(_has_logo, _logo_path, _nome_mes_safe, ano, orientation="L", unit="mm", format="A4")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # ── Resumo geral ──────────────────────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(46, 117, 182)
    pdf.set_text_color(255, 255, 255)

    # ✅ FIX: largura total = 276mm (A4 landscape 297mm - 2×10mm margem = 277mm)
    # Adicionadas colunas "H.ExTot" e "Vlr.ExTot"; "Observ." removida (geralmente vazia)
    # 36+18+12+17+17+17+17+20+20+20+18+20+24+20 = 276mm ✓
    cols = [36, 18, 12, 17, 17, 17, 17, 20, 20, 20, 18, 20, 24, 20]
    headers = [
        "Nome", "Equipe", "Dias",
        "H.Ex.50%", "H.Ex.100%", "H.ExTot", "H.Total",
        "Vlr.Ex.50%", "Vlr.Ex.100%", "Vlr.ExTot", "DSR",
        "Descontos", "Total Bruto", "Liquido",
    ]
    for w, h in zip(cols, headers):
        pdf.cell(w, 7, _sp(h), border=1, align="C", fill=True)
    pdf.ln()

    total_bruto     = 0.0
    total_liquido   = 0.0
    total_dias      = 0
    total_h_ex50    = 0.0
    total_h_ex100   = 0.0
    total_h_extras  = 0.0   # H.ExTot = 50% + 100%
    total_h_total   = 0.0
    total_v_ex50    = 0.0
    total_v_ex100   = 0.0
    total_v_extras  = 0.0   # Vlr.ExTot = 50% + 100%
    total_v_dsr     = 0.0
    total_descontos = 0.0

    for i, r in enumerate(resumos):
        fill = i % 2 == 0
        if fill:
            pdf.set_fill_color(235, 243, 251)
        else:
            pdf.set_fill_color(255, 255, 255)
        pdf.set_text_color(26, 26, 26)
        pdf.set_font("Helvetica", "", 8)

        _h_extot = r.get("h_extras_total", r.get("h_extra_50", 0.0) + r.get("h_extra_100", 0.0))
        _v_extot = r.get("v_extras_total", r.get("v_extra_50", 0.0) + r.get("v_extra_100", 0.0))
        linha_vals = [
            _sp(r["nome"])[:24],
            _sp(r["equipe"])[:12],
            str(r["dias_trabalhados"]),
            f"{r['h_extra_50']:.2f}h",
            f"{r['h_extra_100']:.2f}h",
            f"{_h_extot:.2f}h",          # H.ExTot
            f"{r['h_total']:.2f}h",
            # ✅ FIX BUG 5: formatar_moeda() usa padrão BR (R$ 1.234,56)
            formatar_moeda(r['v_extra_50']),
            formatar_moeda(r['v_extra_100']),
            formatar_moeda(_v_extot),    # Vlr.ExTot
            formatar_moeda(r['v_dsr']),
            formatar_moeda(r.get('v_descontos', 0.0)),
            formatar_moeda(r['v_bruto']),
            formatar_moeda(r.get('v_liquido', r['v_bruto'])),
        ]
        for w, val in zip(cols, linha_vals):
            pdf.cell(w, 6, val, border=1, align="R" if val.startswith("R$") else "L", fill=True)
        pdf.ln()

        # Acumula totais
        total_bruto     += r["v_bruto"]
        total_liquido   += r.get("v_liquido", r["v_bruto"])
        total_dias      += int(r.get("dias_trabalhados", 0))
        total_h_ex50    += r.get("h_extra_50", 0.0)
        total_h_ex100   += r.get("h_extra_100", 0.0)
        total_h_extras  += _h_extot
        total_h_total   += r.get("h_total", 0.0)
        total_v_ex50    += r.get("v_extra_50", 0.0)
        total_v_ex100   += r.get("v_extra_100", 0.0)
        total_v_extras  += _v_extot
        total_v_dsr     += r.get("v_dsr", 0.0)
        total_descontos += r.get("v_descontos", 0.0)

    # Linha de total — 14 colunas com todos os totais de horas extras e valores
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(31, 78, 121)
    pdf.set_text_color(255, 255, 255)
    total_row = [
        "TOTAL GERAL",
        "",
        str(total_dias),
        f"{total_h_ex50:.2f}h",
        f"{total_h_ex100:.2f}h",
        f"{total_h_extras:.2f}h",    # H.ExTot
        f"{total_h_total:.2f}h",
        formatar_moeda(total_v_ex50),
        formatar_moeda(total_v_ex100),
        formatar_moeda(total_v_extras),  # Vlr.ExTot
        formatar_moeda(total_v_dsr),
        formatar_moeda(total_descontos),
        formatar_moeda(total_bruto),
        formatar_moeda(total_liquido),
    ]
    for w, val in zip(cols, total_row):
        pdf.cell(w, 7, val, border=1, align="R" if val.startswith("R$") else "C", fill=True)
    pdf.ln(12)

    # ── Por equipe ────────────────────────────────────────────────────────────
    grupos: dict = {}
    info_map = {row["nome"]: str(row.get("equipe", "") or "") for _, row in df_func.iterrows()}
    for r in resumos:
        eq = info_map.get(r["nome"], "-") or "-"
        grupos.setdefault(eq, []).append(r)

    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(46, 117, 182)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 7, "CONSOLIDADO POR EQUIPE", border=1, align="C", fill=True)
    pdf.ln(9)

    cols_eq = [50, 22, 35, 35, 35, 35, 40]
    headers_eq = ["Equipe", "Qtd.", "Folha Base", "H. Extras", "Vlr. Extras", "DSR", "Total Bruto"]
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(46, 117, 182)
    pdf.set_text_color(255, 255, 255)
    for w, h in zip(cols_eq, headers_eq):
        pdf.cell(w, 6, h, border=1, align="C", fill=True)
    pdf.ln()

    for i, (eq, mems) in enumerate(sorted(grupos.items())):
        pdf.set_font("Helvetica", "", 8)
        pdf.set_fill_color(235, 243, 251 if i % 2 == 0 else 255)
        pdf.set_text_color(26, 26, 26)
        n_eq = len(mems)
        folha  = sum(m["salario_base"] for m in mems)
        h_ext  = sum(m["h_extras_total"] for m in mems)
        v_ext  = sum(m["v_extra_50"] + m["v_extra_100"] for m in mems)
        v_dsr  = sum(m["v_dsr"] for m in mems)
        v_brut = sum(m["v_bruto"] for m in mems)
        row_eq = [_sp(eq)[:22], str(n_eq),
                  formatar_moeda(folha), f"{h_ext:.2f}h",
                  formatar_moeda(v_ext), formatar_moeda(v_dsr), formatar_moeda(v_brut)]
        fill = (i % 2 == 0)
        for w, val in zip(cols_eq, row_eq):
            pdf.cell(w, 6, val, border=1, align="R" if val.startswith("R$") else "L",
                     fill=True)
        pdf.ln()

    buf = io.BytesIO()
    pdf_bytes = pdf.output()
    return bytes(pdf_bytes)


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT — seção a ser inserida em relatorios.py
# ─────────────────────────────────────────────────────────────────────────────

