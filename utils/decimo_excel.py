# -*- coding: utf-8 -*-
"""
utils/decimo_excel.py
======================
Exportação Excel de provisões trabalhistas (DRE contábil) — Sistema Kitagawa.

Extraído de decimo_terceiro.py para reduzir tamanho e melhorar responsividade.
Contém:
  • gerar_excel_dre_provisoes — Gera .xlsx com 3 abas: Resumo / DRE / Lançamentos
"""
from __future__ import annotations
import io
import logging
import os
from collections import defaultdict
from datetime import date

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.drawing.image import Image as XLImage

from utils.formatadores import MESES_PT

logger = logging.getLogger(__name__)

def gerar_excel_dre_provisoes(
    resumos: list[dict],
    mes: int,
    ano: int,
    empresa: str = "KITAGAWA",
) -> bytes:
    """
    Gera Excel de provisões no padrão contábil para escritórios de contabilidade.

    Estrutura:
      Aba 1 — Resumo por Funcionário  (valores numéricos, filtrável)
      Aba 2 — Por Verba / DRE         (agrupado por equipe/CC e verba)
      Aba 3 — Lançamentos Contábeis   (débito / crédito / histórico / valor)

    Args:
        resumos: lista de dicts retornados por calcular_provisoes_mensais(),
                 cada um enriquecido com 'nome', 'funcao', 'equipe'.
        mes, ano: competência de referência.
        empresa:  nome da empresa para o cabeçalho.

    Returns:
        bytes do arquivo .xlsx pronto para download.
    """
    wb = Workbook()
    competencia = f"{mes:02d}/{ano}"
    # ✅ FIX: usa MESES_PT importado de formatadores — fonte única de verdade
    _MESES_IDX = [""] + list(MESES_PT)  # índice 1 = Janeiro, 12 = Dezembro
    mes_nome = _MESES_IDX[mes] if 1 <= mes <= 12 else str(mes)

    # ── Logo Kitagawa ─────────────────────────────────────────────────────────
    _logo_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logo.png")

    # ── Estilos ────────────────────────────────────────────────────────────────
    def _fill(hex_cor: str) -> PatternFill:
        return PatternFill("solid", fgColor=hex_cor)

    def _borda() -> Border:
        thin = Side(style="thin", color="BFBFBF")
        return Border(left=thin, right=thin, top=thin, bottom=thin)

    def _font(bold=False, size=9, color="000000") -> Font:
        return Font(name="Calibri", bold=bold, size=size, color=color)

    st_cab    = {"font": _font(bold=True, size=9, color="FFFFFF"),
                 "fill": _fill("1F4E79"), "alignment": Alignment(horizontal="center", vertical="center", wrap_text=True),
                 "border": _borda()}
    st_total  = {"font": _font(bold=True, size=9, color="FFFFFF"),
                 "fill": _fill("2E75B6"), "alignment": Alignment(horizontal="right", vertical="center"),
                 "border": _borda()}
    st_dado   = {"font": _font(size=9),
                 "alignment": Alignment(horizontal="right", vertical="center"),
                 "border": _borda()}
    st_texto  = {"font": _font(size=9),
                 "alignment": Alignment(horizontal="left", vertical="center"),
                 "border": _borda()}
    st_par    = {"font": _font(size=9),
                 "fill": _fill("EBF3FB"),
                 "alignment": Alignment(horizontal="right", vertical="center"),
                 "border": _borda()}
    st_titulo = {"font": _font(bold=True, size=11, color="1F4E79"),
                 "alignment": Alignment(horizontal="left", vertical="center")}
    st_sub    = {"font": _font(size=9, color="5F5F5F"),
                 "alignment": Alignment(horizontal="left", vertical="center")}
    st_eq_hdr = {"font": _font(bold=True, size=9, color="FFFFFF"),
                 "fill": _fill("375623"),
                 "alignment": Alignment(horizontal="left", vertical="center"),
                 "border": _borda()}

    def _aplicar(cell, estilo: dict):
        for prop, val in estilo.items():
            setattr(cell, prop, val)

    def _col_larguras(ws, larguras: list[int]):
        for i, w in enumerate(larguras, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

    def _titulo_aba(ws, titulo: str, subtitulo: str, ncols: int, logo_path: str = ""):
        # Linha 1 — título principal
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
        c = ws.cell(row=1, column=1, value=titulo)
        _aplicar(c, st_titulo)
        ws.row_dimensions[1].height = 36  # aumentado para acomodar logo
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
        c2 = ws.cell(row=2, column=1, value=subtitulo)
        _aplicar(c2, st_sub)
        ws.row_dimensions[2].height = 14
        # Logo Kitagawa — canto superior esquerdo, sobreposta ao cabeçalho
        if logo_path and os.path.isfile(logo_path):
            try:
                img = XLImage(logo_path)
                img.width  = 36   # px — proporcional ao row height
                img.height = 36
                ws.add_image(img, "A1")
            except Exception as _e_img:
                logger.debug("_titulo_aba: logo não inserida — %s", _e_img)

    FMT_BRL = '#,##0.00'

    # ══════════════════════════════════════════════════════════════════════════
    # ABA 1 — RESUMO POR FUNCIONÁRIO
    # ══════════════════════════════════════════════════════════════════════════
    ws1 = wb.active
    ws1.title = "Resumo por Funcionário"
    ws1.freeze_panes = "A5"
    ws1.sheet_view.showGridLines = False

    CABECALHOS1 = [
        "Funcionário", "Função", "Centro de Custo (Equipe)", "Competência",
        "Salário Base (R$)", "Provisão 13º (R$)", "1/3 s/ 13º (R$)",
        "Provisão Férias (R$)", "1/3 s/ Férias (R$)",
        "FGTS (R$)", "Multa FGTS est. (R$)",
        "INSS Patronal (R$)", "RAT + Terceiros (R$)",
        "Total Encargos (R$)", "Custo Total Mensal (R$)", "% Encargos",
    ]

    _titulo_aba(ws1,
                f"{empresa} — Provisões Trabalhistas — {mes_nome}/{ano}",
                f"Competência: {competencia}  |  Gerado em: {date.today().strftime('%d/%m/%Y')}  |  {len(resumos)} colaborador(es)",
                len(CABECALHOS1),
                logo_path=_logo_path)

    # Cabeçalho
    for col, txt in enumerate(CABECALHOS1, 1):
        c = ws1.cell(row=4, column=col, value=txt)
        _aplicar(c, st_cab)
    ws1.row_dimensions[4].height = 36

    # Dados
    for i, r in enumerate(resumos):
        lin = i + 5
        dados = [
            r["nome"], r.get("funcao",""), r.get("equipe",""), competencia,
            r["salario_base"],   r["provisao_13"],     r["provisao_13_terco"],
            r["provisao_ferias"], r["provisao_ferias_terco"],
            r["provisao_fgts"],  r["provisao_multa_fgts"],
            r["provisao_inss_patronal"], r["provisao_rat_terceiros"],
            r["total_encargos"], r["custo_total_mensal"],
            r["percentual_encargos"] / 100,  # percentual como decimal p/ formato %
        ]
        st_linha = st_par if i % 2 == 0 else st_dado
        for col, val in enumerate(dados, 1):
            c = ws1.cell(row=lin, column=col, value=val)
            if col <= 4:
                _aplicar(c, {**st_texto, **({"fill": _fill("EBF3FB")} if i%2==0 else {})})
            else:
                _aplicar(c, st_linha)
            # Formatos numéricos
            if col in range(5, 16):
                c.number_format = FMT_BRL
            if col == 16:
                c.number_format = '0.0%'

    # Linha de totais
    lin_tot = len(resumos) + 5
    ws1.cell(row=lin_tot, column=1, value="TOTAL GERAL")
    ws1.cell(row=lin_tot, column=2, value="")
    ws1.cell(row=lin_tot, column=3, value="")
    ws1.cell(row=lin_tot, column=4, value="")
    cols_num = list(range(5, 16))
    for col in range(1, len(CABECALHOS1)+1):
        c = ws1.cell(row=lin_tot, column=col)
        if col in cols_num:
            c.value = f"=SUM({get_column_letter(col)}5:{get_column_letter(col)}{lin_tot-1})"
            c.number_format = FMT_BRL
        _aplicar(c, st_total)
    # % encargos médio na col 16
    c16 = ws1.cell(row=lin_tot, column=16,
                   value=f"=N{lin_tot}/E{lin_tot}")
    c16.number_format = '0.0%'
    _aplicar(c16, st_total)

    _col_larguras(ws1, [28,16,16,12, 12,11,11, 11,11, 10,11, 12,11, 13,13, 10])
    ws1.row_dimensions[lin_tot].height = 18

    # ══════════════════════════════════════════════════════════════════════════
    # ABA 2 — POR VERBA / DRE (agrupado por equipe)
    # ══════════════════════════════════════════════════════════════════════════
    ws2 = wb.create_sheet("Por Verba - DRE")
    ws2.sheet_view.showGridLines = False

    VERBAS = [
        ("Salário Base",            "salario_base"),
        ("Provisão 13º Salário",    "provisao_13"),
        ("Provisão 1/3 s/ 13º",     "provisao_13_terco"),
        ("Provisão Férias",         "provisao_ferias"),
        ("Provisão 1/3 s/ Férias",  "provisao_ferias_terco"),
        ("FGTS (8%)",               "provisao_fgts"),
        ("Multa FGTS (est. 40%)",   "provisao_multa_fgts"),
        ("INSS Patronal (20%)",     "provisao_inss_patronal"),
        ("RAT + Terceiros (~5,8%)", "provisao_rat_terceiros"),
        ("Total Encargos",          "total_encargos"),
        ("Custo Total Mensal",      "custo_total_mensal"),
    ]

    _titulo_aba(ws2,
                f"{empresa} — Provisões por Verba (DRE) — {mes_nome}/{ano}",
                "Agrupado por equipe / centro de custo. Valores em R$.",
                6,
                logo_path=_logo_path)

    CABECALHOS2 = ["Verba / Conta", "Base Legal", "Ref. Contábil", "Centro de Custo", "Qtd. Func.", "Valor (R$)"]
    BASE_LEGAL = {
        "salario_base": "CLT art. 457",
        "provisao_13": "Lei 4.090/62",
        "provisao_13_terco": "CF art. 7º XVII",
        "provisao_ferias": "CLT art. 129",
        "provisao_ferias_terco": "CF art. 7º XVII",
        "provisao_fgts": "Lei 8.036/90",
        "provisao_multa_fgts": "Lei 8.036/90 art.18",
        "provisao_inss_patronal": "Lei 8.212/91",
        "provisao_rat_terceiros": "Lei 8.212/91",
        "total_encargos": "—",
        "custo_total_mensal": "—",
    }
    REF_CONTABIL = {
        "salario_base": "6.1.1.01",
        "provisao_13": "6.1.2.01",
        "provisao_13_terco": "6.1.2.02",
        "provisao_ferias": "6.1.3.01",
        "provisao_ferias_terco": "6.1.3.02",
        "provisao_fgts": "6.1.4.01",
        "provisao_multa_fgts": "6.1.4.02",
        "provisao_inss_patronal": "6.1.5.01",
        "provisao_rat_terceiros": "6.1.5.02",
        "total_encargos": "6.1.9.01",
        "custo_total_mensal": "6.1.9.99",
    }

    for col, txt in enumerate(CABECALHOS2, 1):
        c = ws2.cell(row=4, column=col, value=txt)
        _aplicar(c, st_cab)
    ws2.row_dimensions[4].height = 18

    # Agrupa por equipe
    from collections import defaultdict
    por_equipe: dict[str, list] = defaultdict(list)
    for r in resumos:
        eq = r.get("equipe", "SEM EQUIPE") or "SEM EQUIPE"
        por_equipe[eq].append(r)

    lin = 5
    for eq_nome in sorted(por_equipe.keys()):
        grupo = por_equipe[eq_nome]
        # Cabeçalho da equipe
        ws2.merge_cells(start_row=lin, start_column=1, end_row=lin, end_column=6)
        c = ws2.cell(row=lin, column=1, value=f"■  Centro de Custo: {eq_nome}  ({len(grupo)} funcionário(s))")
        _aplicar(c, st_eq_hdr)
        ws2.row_dimensions[lin].height = 16
        lin += 1

        for i, (verba_nome, campo) in enumerate(VERBAS):
            total_verba = round(sum(r[campo] for r in grupo), 2)
            if total_verba == 0:
                continue
            st_l = st_par if i % 2 == 0 else st_dado
            dados_lin = [verba_nome, BASE_LEGAL.get(campo,""), REF_CONTABIL.get(campo,""),
                         eq_nome, len(grupo), total_verba]
            for col, val in enumerate(dados_lin, 1):
                c = ws2.cell(row=lin, column=col, value=val)
                if col <= 4: _aplicar(c, {**st_texto, **({"fill": _fill("EBF3FB")} if i%2==0 else {})})
                elif col == 5: _aplicar(c, st_l); c.alignment = Alignment(horizontal="center")
                else: _aplicar(c, st_l); c.number_format = FMT_BRL
            lin += 1
        lin += 1  # espaço entre equipes

    # Total geral no final
    total_geral = round(sum(r["custo_total_mensal"] for r in resumos), 2)
    c = ws2.cell(row=lin, column=1, value=f"CUSTO TOTAL GERAL — {mes_nome}/{ano}")
    ws2.merge_cells(start_row=lin, start_column=1, end_row=lin, end_column=5)
    _aplicar(c, st_total)
    c_val = ws2.cell(row=lin, column=6, value=total_geral)
    c_val.number_format = FMT_BRL
    _aplicar(c_val, st_total)

    _col_larguras(ws2, [30, 18, 14, 18, 10, 14])

    # ══════════════════════════════════════════════════════════════════════════
    # ABA 3 — LANÇAMENTOS CONTÁBEIS
    # ══════════════════════════════════════════════════════════════════════════
    ws3 = wb.create_sheet("Lançamentos Contábeis")
    ws3.sheet_view.showGridLines = False

    _titulo_aba(ws3,
                f"{empresa} — Lançamentos Contábeis — {mes_nome}/{ano}",
                "Modelo de lançamentos para importação no sistema contábil. Confira contas com seu escritório.",
                7,
                logo_path=_logo_path)

    CABECALHOS3 = ["Data Lançamento", "Conta Débito", "Conta Crédito",
                   "Histórico", "Centro de Custo", "Competência", "Valor (R$)"]
    for col, txt in enumerate(CABECALHOS3, 1):
        c = ws3.cell(row=4, column=col, value=txt)
        _aplicar(c, st_cab)
    ws3.row_dimensions[4].height = 18

    from datetime import date as _date
    hoje_str = _date.today().strftime("%d/%m/%Y")
    LANCAMENTOS = [
        # (conta_debito, conta_credito, historico_template, campo)
        ("6.1.1.01", "2.1.1.01", "Folha {competencia} — Salário Base",         "salario_base"),
        ("6.1.2.01", "2.1.2.01", "Provisão 13º {competencia}",                 "provisao_13"),
        ("6.1.2.02", "2.1.2.02", "Provisão 1/3 s/ 13º {competencia}",          "provisao_13_terco"),
        ("6.1.3.01", "2.1.3.01", "Provisão Férias {competencia}",               "provisao_ferias"),
        ("6.1.3.02", "2.1.3.02", "Provisão 1/3 s/ Férias {competencia}",        "provisao_ferias_terco"),
        ("6.1.4.01", "2.1.4.01", "FGTS a Recolher {competencia}",               "provisao_fgts"),
        ("6.1.4.02", "2.1.4.02", "Provisão Multa FGTS (est.) {competencia}",    "provisao_multa_fgts"),
        ("6.1.5.01", "2.1.5.01", "INSS Patronal a Recolher {competencia}",      "provisao_inss_patronal"),
        ("6.1.5.02", "2.1.5.02", "RAT + Terceiros a Recolher {competencia}",    "provisao_rat_terceiros"),
    ]

    lin = 5
    for eq_nome in sorted(por_equipe.keys()):
        grupo = por_equipe[eq_nome]
        for i, (deb, cred, hist_tpl, campo) in enumerate(LANCAMENTOS):
            total = round(sum(r[campo] for r in grupo), 2)
            if total == 0:
                continue
            hist = hist_tpl.format(competencia=competencia)
            dados = [hoje_str, deb, cred, hist, eq_nome, competencia, total]
            st_l = st_par if i % 2 == 0 else st_dado
            for col, val in enumerate(dados, 1):
                c = ws3.cell(row=lin, column=col, value=val)
                if col <= 6:
                    _aplicar(c, {**st_texto, **({"fill": _fill("EBF3FB")} if i%2==0 else {})})
                else:
                    _aplicar(c, st_l)
                    c.number_format = FMT_BRL
            lin += 1
        lin += 1  # espaço entre CCs

    _col_larguras(ws3, [16, 12, 12, 38, 18, 12, 14])

    # Salva e retorna bytes
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


# ─────────────────────────────────────────────────────────────────────────────
# UI — ABA STREAMLIT PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────


