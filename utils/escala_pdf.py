import logging
logger = logging.getLogger(__name__)
# -*- coding: utf-8 -*-
"""
escala_pdf.py
==============
Geração de PDFs e HTML de escalas mensais — Sistema Kitagawa.

Extraído de escala.py para reduzir tamanho e melhorar responsividade.
Contém:
  • _gerar_pdf_individual          — PDF A4 calendário mensal por funcionário
  • _renderizar_calendario_html    — HTML interativo do mapa de escala
  • _gerar_pdf_consolidado_escala  — PDF A4 paisagem com todos os funcionários
"""
import calendar
from utils.decimo_pdf import _pdf_safe, _get_logo_path  # sanitiza Latin-1 e localiza logo
from datetime import date
import pandas as pd

# ✅ FIX: import holidays protegido — módulo pesado e opcional
try:
    import holidays
    _HOLIDAYS_OK = True
except ImportError:
    holidays = None  # type: ignore
    _HOLIDAYS_OK = False

try:
    from fpdf import FPDF
except ImportError:
    FPDF = None  # type: ignore


class _EscalaConsolidadaPDF(FPDF if FPDF is not None else object):
    def __init__(self, n_funcs: int, ultimo_dia: int, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._n_funcs = n_funcs
        self._ultimo_dia = ultimo_dia

    def footer(self):
        from datetime import date as _d
        self.set_y(-10)
        self.set_font("Helvetica", "I", 6)
        self.set_text_color(160, 160, 160)
        self.cell(0, 5,
                  f"Sistema Kitagawa  |  Gerado em {_d.today().strftime('%d/%m/%Y')}"
                  f"  |  {self._n_funcs} funcionario(s)  |  {self._ultimo_dia} dias",
                  align="C")
        self.set_text_color(0, 0, 0)

try:
    from utils.pdf_base import KitagawaPDF as _KitagawaPDF
except ImportError:
    try:
        from pdf_base import KitagawaPDF as _KitagawaPDF
    except ImportError:
        _KitagawaPDF = FPDF

# ✅ FIX: NOMES_MESES derivado de formatadores (fonte única de verdade)
try:
    from utils.formatadores import MESES_DICT as NOMES_MESES, DIAS_SEMANA_ABREV as NOMES_DIAS_SEMANA
except Exception:
    NOMES_MESES = {
        1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
        5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
        9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
    }
    NOMES_DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

def _gerar_pdf_individual(
    nome: str,
    escala_func: dict,
    ano_f: int,
    mes_f: int,
    feriados_br,
) -> bytes:
    """
    Gera um PDF de calendário mensal individual para um funcionário.
    Layout em grade (Dom→Sáb), igual ao modelo de referência.
    Usa coordenadas manuais (pdf.rect + set_xy) para evitar desalinhamento.
    """
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.add_page()

    MARGEM = 10
    LARGURA_UTIL = pdf.w - 2 * MARGEM   # ~190 mm
    COLS = 7
    CEL_W = LARGURA_UTIL / COLS          # ~27 mm por coluna
    CAB_H = 10                            # altura do cabeçalho de dia da semana
    CEL_H = 28                            # altura de cada célula de dia

    nome_mes = NOMES_MESES[mes_f]
    ultimo_dia = calendar.monthrange(ano_f, mes_f)[1]

    # ── Logo ──────────────────────────────────────────────────
    _logo = _get_logo_path()

    # ---------------------------------------------------------
    # CABEÇALHO DO DOCUMENTO
    # ---------------------------------------------------------
    # Faixa preta — título principal
    pdf.set_xy(MARGEM, MARGEM)
    pdf.set_fill_color(20, 20, 20)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(LARGURA_UTIL, 12, "SISTEMA KITAGAWA", align="C",
             fill=True, new_x="LMARGIN", new_y="NEXT")

    # Logo sobreposta à faixa preta (canto esquerdo)
    if _logo:
        pdf.image(_logo, x=MARGEM + 1, y=MARGEM + 1, w=10, h=10)

    # Faixa cinza escura — mês/ano
    pdf.set_fill_color(65, 65, 65)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(LARGURA_UTIL, 8,
             f"ESCALA DE FOLGAS  {nome_mes.upper()} / {ano_f}",
             align="C", fill=True, new_x="LMARGIN", new_y="NEXT")

    # Faixa cinza claro — nome do funcionário
    pdf.set_fill_color(230, 230, 230)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(LARGURA_UTIL, 9, f"Funcionario: {nome}",
             align="L", fill=True, border=1,
             new_x="LMARGIN", new_y="NEXT")

    Y_GRID_START = pdf.get_y() + 4   # y onde a grade começa

    # ---------------------------------------------------------
    # CABEÇALHO DOS DIAS DA SEMANA
    # Dom | Seg | Ter | Qua | Qui | Sex | Sáb
    # (domingo à esquerda, igual ao modelo de referência)
    # ---------------------------------------------------------
    DIAS_SEMANA_LABELS = ["DOMINGO", "SEGUNDA", "TERCA", "QUARTA", "QUINTA", "SEXTA", "SABADO"]
    # Índice weekday() do Python: 0=Seg … 6=Dom
    # Mapeamento coluna→weekday: Dom=6, Seg=0, Ter=1, Qua=2, Qui=3, Sex=4, Sáb=5
    COL_PARA_WEEKDAY = [6, 0, 1, 2, 3, 4, 5]

    for col, label in enumerate(DIAS_SEMANA_LABELS):
        x = MARGEM + col * CEL_W
        # Domingo em vermelho, resto em preto
        if col == 0:
            pdf.set_fill_color(210, 30, 30)
            pdf.set_text_color(255, 255, 255)
        else:
            pdf.set_fill_color(40, 40, 40)
            pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_xy(x, Y_GRID_START)
        pdf.cell(CEL_W, CAB_H, label, border=1, align="C",
                 fill=True, new_x="RIGHT", new_y="TOP")

    Y_DIAS_START = Y_GRID_START + CAB_H

    # ---------------------------------------------------------
    # PRIMEIRO DIA DA SEMANA DO MÊS
    # Nosso grid começa em Domingo (col 0), então:
    # weekday() Python: Seg=0 … Dom=6
    # col_inicio = (weekday + 1) % 7   (Dom→0, Seg→1, … Sáb→6)
    # ---------------------------------------------------------
    wd_primeiro = date(ano_f, mes_f, 1).weekday()   # 0=Seg … 6=Dom
    col_inicio = (wd_primeiro + 1) % 7              # coluna da grade

    total_trabalho = 0
    total_folga = 0
    total_ferias = 0
    total_atestado = 0

    semana_atual = 0
    col_atual = col_inicio

    for dia_num in range(1, ultimo_dia + 1):
        data_cel = date(ano_f, mes_f, dia_num)
        data_str = data_cel.strftime("%Y-%m-%d")
        status = escala_func.get(data_str, "Trabalho")

        e_feriado = data_cel in feriados_br
        e_domingo = (col_atual == 0)
        e_sabado  = (col_atual == 6)

        # ── Cor de fundo e texto ──
        if status in ("FÉRIAS", "FERIAS"):
            bg = (221, 160, 221); fg = (80, 0, 80)
            label_status = "FERIAS"; total_ferias += 1
        elif "Folga" in status or status == "F":
            bg = (135, 206, 235); fg = (0, 60, 120)
            label_status = "FOLGA"; total_folga += 1
        elif status == "Atestado":
            bg = (241, 196, 15); fg = (0, 0, 0)
            label_status = "ATESTADO"; total_atestado += 1
        elif status == "Dispensa":
            bg = (155, 89, 182); fg = (255, 255, 255)
            label_status = "DISPENSA"
        elif status == "Falta":
            bg = (231, 76, 60); fg = (255, 255, 255)
            label_status = "FALTA"
        else:
            # Trabalho
            if e_feriado:
                bg = (255, 220, 220); fg = (180, 0, 0)
            elif e_domingo:
                bg = (255, 255, 255); fg = (200, 0, 0)
            else:
                bg = (255, 255, 255); fg = (0, 0, 0)
            label_status = "TRABALHO"; total_trabalho += 1

        # ── Coordenadas da célula ──
        cx = MARGEM + col_atual * CEL_W
        cy = Y_DIAS_START + semana_atual * CEL_H

        # Retângulo preenchido
        pdf.set_fill_color(*bg)
        pdf.rect(cx, cy, CEL_W, CEL_H, style="FD")

        # Número do dia (canto superior esquerdo)
        num_cor = (200, 0, 0) if (e_domingo or e_feriado) else (60, 60, 60)
        pdf.set_text_color(*num_cor)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_xy(cx + 2, cy + 2)
        pdf.cell(CEL_W - 4, 6, str(dia_num), align="L")

        # Nome do feriado (pequeno, abaixo do número)
        if e_feriado:
            nome_fer = str(feriados_br.get(data_cel, "Feriado"))
            nome_fer = nome_fer[:14]
            pdf.set_text_color(180, 0, 0)
            pdf.set_font("Helvetica", "I", 5)
            pdf.set_xy(cx + 1, cy + 8)
            pdf.cell(CEL_W - 2, 4, nome_fer, align="C")

        # Label do status (centralizado verticalmente na célula)
        pdf.set_text_color(*fg)
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_xy(cx, cy + (CEL_H / 2) + 1)
        pdf.cell(CEL_W, 6, label_status, align="C")

        # Avança para próxima coluna/semana
        col_atual += 1
        if col_atual == 7:
            col_atual = 0
            semana_atual += 1

    # Células vazias da última semana (se o mês não terminar em Sábado)
    if col_atual > 0:
        while col_atual < 7:
            cx = MARGEM + col_atual * CEL_W
            cy = Y_DIAS_START + semana_atual * CEL_H
            pdf.set_fill_color(248, 248, 248)
            pdf.rect(cx, cy, CEL_W, CEL_H, style="FD")
            col_atual += 1

    # ---------------------------------------------------------
    # RODAPÉ — TOTALIZADORES
    # Calcula posição Y após o último row de semana desenhado
    # ---------------------------------------------------------
    total_rows = (col_inicio + ultimo_dia + 6) // 7
    y_rod = Y_DIAS_START + total_rows * CEL_H + 6

    pdf.set_xy(MARGEM, y_rod)
    pdf.set_fill_color(40, 40, 40)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(LARGURA_UTIL, 7, "RESUMO DO MES", align="C",
             fill=True, new_x="LMARGIN", new_y="NEXT")

    larg_r = LARGURA_UTIL / 4
    dados_resumo = [
        (f"Trabalho: {total_trabalho} d", (220, 245, 220), (0, 100, 0)),
        (f"Folga:    {total_folga} d",    (200, 230, 250), (0, 60, 120)),
        (f"Ferias:   {total_ferias} d",   (240, 200, 240), (80, 0, 80)),
        (f"Atestado: {total_atestado} d", (255, 240, 150), (100, 80, 0)),
    ]
    x_rod = MARGEM
    y_rod2 = pdf.get_y()
    for texto, (rb, gb, bb), (rt, gt, bt) in dados_resumo:
        pdf.set_fill_color(rb, gb, bb)
        pdf.set_text_color(rt, gt, bt)
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_xy(x_rod, y_rod2)
        pdf.cell(larg_r, 9, texto, border=1, align="C", fill=True)
        x_rod += larg_r

    # ---------------------------------------------------------
    # LINHA DE ASSINATURA
    # ---------------------------------------------------------
    y_ass = y_rod2 + 15
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_xy(MARGEM + 5, y_ass)
    pdf.cell(80, 6, "_" * 38, align="C")
    pdf.set_xy(MARGEM + LARGURA_UTIL / 2 + 5, y_ass)
    pdf.cell(80, 6, "_" * 38, align="C")

    pdf.set_font("Helvetica", "", 8)
    pdf.set_xy(MARGEM + 5, y_ass + 6)
    pdf.cell(80, 5, "Assinatura do Funcionario", align="C")
    pdf.set_xy(MARGEM + LARGURA_UTIL / 2 + 5, y_ass + 6)
    pdf.cell(80, 5, "Assinatura do Responsavel", align="C")

    return bytes(pdf.output())



def _renderizar_calendario_html(
    df_mapa: "pd.DataFrame",
    ano_f: int,
    mes_f: int,
    feriados_br,
    equipe_filtro: str = "Todas",
) -> str:
    """
    Gera HTML puro de um calendário mensal por equipe.
    Cada funcionário é uma linha; cada dia do mês é uma célula colorida.
    Retorna string HTML para uso com st.html() (envolvida em div scrollável em escala.py).
    """
    import calendar as _cal
    from datetime import date as _date  # alias local — date já importado no topo

    NOMES_MESES_LOC = ["","Janeiro","Fevereiro","Março","Abril","Maio","Junho",
                        "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]
    DIAS_SEMANA_ABR = ["Seg","Ter","Qua","Qui","Sex","Sáb","Dom"]

    hoje = _date.today()
    ultimo_dia = _cal.monthrange(ano_f, mes_f)[1]
    dias = [_date(ano_f, mes_f, d) for d in range(1, ultimo_dia + 1)]

    # Paleta de cores
    COR = {
        "Trabalho":  ("#d4edda", "#155724", "T"),
        "Folga":     ("#cce5ff", "#004085", "F"),
        "FÉRIAS":    ("#e2d9f3", "#4a235a", "V"),
        "Atestado":  ("#fff3cd", "#856404", "A"),
        "Falta":     ("#f8d7da", "#721c24", "X"),
        "Dispensa":  ("#d1ecf1", "#0c5460", "D"),
        "Feriado":   ("#fde8e8", "#c0392b", "🎉"),
        "Dom":       ("#f2f2f2", "#888888", ""),
        "default":   ("#ffffff", "#333333", ""),
    }

    def _cor(status: str, data: _date) -> tuple:
        s = str(status).strip()
        if s in ("FÉRIAS", "FERIAS"):
            return COR["FÉRIAS"]
        if s in COR:
            return COR[s]
        if data in feriados_br:
            return COR["Feriado"]
        if data.weekday() == 6:
            return COR["Dom"]
        return COR["Trabalho"]  # padrão — dia de trabalho

    # Filtrar por equipe
    df = df_mapa.copy()
    cols_dia = [c for c in df.columns if str(c).isdigit()]

    # Obter equipes únicas dos dados (precisamos da coluna equipe se existir)
    # df_mapa vem de escala com col "Funcionário" e dias — não tem equipe.
    # Mas podemos agrupar por inicial do nome ou sem agrupamento.
    # Implementamos sem equipe-grouping aqui, filtro já foi feito antes.

    if df.empty or not cols_dia:
        return "<p style='color:gray'>Nenhum dado de escala para exibir.</p>"

    # CSS
    css = """
    <style>
    .cal-wrap{font-family:'Segoe UI',sans-serif;overflow-x:auto;margin-top:8px}
    .cal-table{border-collapse:collapse;width:100%;font-size:11px}
    .cal-table th{background:#1a3a5c;color:#fff;padding:4px 2px;text-align:center;
                  font-weight:600;white-space:nowrap;min-width:28px;border:1px solid #0d2540}
    .cal-table th.th-nome{text-align:left;padding-left:8px;min-width:160px;background:#1F4E79}
    .cal-table td{padding:3px 2px;text-align:center;border:1px solid #dee2e6;
                  vertical-align:middle;white-space:nowrap}
    .cal-table td.td-nome{text-align:left;padding-left:8px;font-weight:500;
                          color:#1a3a5c;background:#f8f9fa;border-right:2px solid #1a3a5c}
    .cal-table tr:hover td{filter:brightness(0.93)}
    .dia-hoje{outline:2px solid #FF8C00 !important;outline-offset:-2px;font-weight:700}
    .cal-table td.td-tot{font-weight:700;background:#e9ecef;color:#1a3a5c}
    .legend{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 10px;font-size:11px}
    .leg-item{display:flex;align-items:center;gap:4px}
    .leg-box{width:14px;height:14px;border-radius:3px;border:1px solid rgba(0,0,0,.15)}
    </style>
    """

    # Legenda
    leg_items = [
        ("#d4edda","#155724","Trabalho"),
        ("#cce5ff","#004085","Folga"),
        ("#e2d9f3","#4a235a","Férias"),
        ("#fff3cd","#856404","Atestado"),
        ("#f8d7da","#721c24","Falta"),
        ("#fde8e8","#c0392b","Feriado"),
        ("#f2f2f2","#888888","Domingo"),
    ]
    legenda = '<div class="legend">' + "".join(
        f'<div class="leg-item">'
        f'<div class="leg-box" style="background:{bg};color:{fg}"></div>'
        f'<span style="color:{fg}">{label}</span>'
        f'</div>' for bg, fg, label in leg_items
    ) + "</div>"

    # Cabeçalho da tabela
    titulo = f'<h4 style="color:#1a3a5c;margin:4px 0 2px">'              f'📅 {NOMES_MESES_LOC[mes_f]} / {ano_f}'              f'{"  —  Equipe: " + equipe_filtro if equipe_filtro != "Todas" else ""}</h4>'

    html = f'{css}{titulo}{legenda}<div class="cal-wrap"><table class="cal-table"><thead><tr>'
    html += '<th class="th-nome">Funcionário</th>'

    for d in dias:
        wd_abr = DIAS_SEMANA_ABR[d.weekday()]
        e_hoj  = "dia-hoje" if d == hoje else ""
        bg_th  = " style='background:#c0392b'" if d in feriados_br else (
                  " style='background:#555'" if d.weekday() == 6 else "")
        html += f'<th class="{e_hoj}"{bg_th}>{wd_abr}<br>{d.day}</th>'

    html += '<th style="background:#0d2540">Total<br>Folgas</th></tr></thead><tbody>'

    # Linhas por funcionário
    for i, row in df.iterrows():
        nome_func = str(row.get("Funcionário", ""))
        total_folgas = int(row.get("Total Folgas", 0))

        tr_bg = "background:#fdfdfd" if i % 2 == 0 else "background:#f5f8fc"
        html += f'<tr style="{tr_bg}">'
        html += f'<td class="td-nome">{nome_func}</td>'

        for d in dias:
            col_key = str(d.day).zfill(2) if str(d.day).zfill(2) in df.columns else str(d.day)
            status = str(row.get(col_key, "")).strip()
            bg, fg, sigla = _cor(status, d)

            e_hoj = "dia-hoje" if d == hoje else ""
            # Tooltip com status completo
            title_attr = f' title="{nome_func} — {d.strftime("%d/%m")} — {status or "Trabalho"}"'
            html += (
                f'<td class="{e_hoj}" style="background:{bg};color:{fg}"'
                f'{title_attr}>{sigla}</td>'
            )

        html += f'<td class="td-tot">{total_folgas}</td>'
        html += '</tr>'

    html += '</tbody></table></div>'
    return html



def _gerar_pdf_consolidado_escala(
    df_mapa: "pd.DataFrame",
    escala_por_func: dict,
    ano_f: int,
    mes_f: int,
    feriados_br,
) -> bytes:
    """
    PDF A4 paisagem — todos os funcionários × todos os dias do mês.
    Ideal para imprimir e colar na parede ou enviar ao gestor.

    Melhorias v2:
      - Logo Kitagawa no cabeçalho
      - Faixa azul com degradê de seções
      - Colunas de Sáb/Dom destacadas
      - Feriados com fundo vermelho claro e asterisco
      - Legenda colorida na base com bordas
      - Rodapé com data de geração
      - Altura de linha adaptativa com nome truncado inteligente
    """
    import calendar as _cal
    from datetime import date as _date

    ultimo_dia  = _cal.monthrange(ano_f, mes_f)[1]
    nome_mes    = NOMES_MESES[mes_f]
    nomes_funcs = list(escala_por_func.keys())
    n_funcs     = len(nomes_funcs)

    # ── Logo ──────────────────────────────────────────────────────────────────
    _logo = _get_logo_path()

    # ── Instância PDF ─────────────────────────────────────────────────────────
    pdf = _EscalaConsolidadaPDF(n_funcs, ultimo_dia, orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)   # ✅ FIX: auto=True gerava 1 página por célula quando
    pdf.add_page()                         #  as últimas linhas ultrapassavam a margem do rodapé.
                                           #  Coordenadas absolutas (set_xy) não precisam de auto-break.

    # ── Dimensões ─────────────────────────────────────────────────────────────
    MARGEM   = 8
    UTIL_W   = pdf.w - 2 * MARGEM           # ~281 mm
    NOME_W   = 40                            # coluna nome
    DIA_W    = (UTIL_W - NOME_W) / ultimo_dia
    # ✅ FIX: min reduzido de 4.8 → 3.5 para até ~50 funcionários caberem em A4 paisagem
    LIN_H    = max(3.5, min(6.8, 130 / max(n_funcs, 1)))

    # Paleta de cores
    AZ1      = (26,  58,  92)   # azul escuro Kitagawa
    AZ2      = (46, 117, 182)   # azul médio
    AZ3      = (91, 155, 213)   # azul claro cabeçalho dias
    BRANCO   = (255, 255, 255)
    CINZA_L  = (245, 247, 250)
    CINZA_M  = (230, 234, 240)

    COR_STATUS = {
        "Trabalho": ((215, 240, 215), (20, 100, 20),   "T"),
        "Folga":    ((197, 224, 250), (10,  60, 130),  "F"),
        "FÉRIAS":   ((225, 200, 240), (80,   0, 120),  "V"),
        "FERIAS":   ((225, 200, 240), (80,   0, 120),  "V"),
        "Atestado": ((255, 243, 176), (100,  70,   0), "A"),
        "Falta":    ((255, 196, 196), (160,   0,   0), "X"),
        "Dispensa": ((195, 240, 240), (0,   100, 100), "D"),
    }

    # ── CABEÇALHO ─────────────────────────────────────────────────────────────
    H_HEADER = 16
    pdf.set_fill_color(*AZ1)
    pdf.rect(0, 0, pdf.w, H_HEADER, "F")

    # Logo à esquerda
    if _logo:
        pdf.image(_logo, x=4, y=1.5, w=13, h=13)

    # Título centralizado
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(*BRANCO)
    pdf.set_xy(MARGEM + (14 if _logo else 0), 3)
    pdf.cell(UTIL_W - (14 if _logo else 0), 10,
             _pdf_safe(f"ESCALA DE TRABALHO  -  {nome_mes.upper()} / {ano_f}"),
             align="C")
    pdf.set_text_color(0, 0, 0)

    # Subtítulo azul médio
    Y_SUB = H_HEADER
    pdf.set_fill_color(*AZ2)
    pdf.set_text_color(*BRANCO)
    pdf.set_font("Helvetica", "I", 7)
    pdf.rect(0, Y_SUB, pdf.w, 5, "F")
    pdf.set_xy(MARGEM, Y_SUB)
    pdf.cell(UTIL_W, 5,
             f"{n_funcs} funcionario(s)  |  {ultimo_dia} dias  |"
             f"  Gerado em {_date.today().strftime('%d/%m/%Y')}",
             align="C")
    pdf.set_text_color(0, 0, 0)

    Y_TABELA = Y_SUB + 6  # onde começa a tabela

    # ── CABEÇALHO DOS DIAS ────────────────────────────────────────────────────
    DIAS_ABR = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sab", "Dom"]

    # Célula "Funcionário"
    pdf.set_xy(MARGEM, Y_TABELA)
    pdf.set_fill_color(*AZ1)
    pdf.set_text_color(*BRANCO)
    pdf.set_font("Helvetica", "B", 7)
    pdf.cell(NOME_W, LIN_H * 2, "Funcionario", border=1, align="C", fill=True)

    # Linha 1 do header dias — abreviatura do dia da semana
    for d in range(1, ultimo_dia + 1):
        data_d = _date(ano_f, mes_f, d)
        wd     = data_d.weekday()
        e_fer  = data_d in feriados_br
        e_dom  = (wd == 6)
        e_sab  = (wd == 5)

        if e_fer:
            pdf.set_fill_color(220, 80, 80);  pdf.set_text_color(*BRANCO)
        elif e_dom:
            pdf.set_fill_color(180, 60, 60);  pdf.set_text_color(*BRANCO)
        elif e_sab:
            pdf.set_fill_color(*AZ3);         pdf.set_text_color(*BRANCO)
        else:
            pdf.set_fill_color(*AZ1);         pdf.set_text_color(*BRANCO)

        pdf.set_xy(MARGEM + NOME_W + (d - 1) * DIA_W, Y_TABELA)
        pdf.set_font("Helvetica", "B", 5)
        pdf.cell(DIA_W, LIN_H, DIAS_ABR[wd], border=1, align="C", fill=True,
                 new_x="RIGHT", new_y="TOP")

    # Linha 2 do header — número do dia
    pdf.set_xy(MARGEM + NOME_W, Y_TABELA + LIN_H)
    for d in range(1, ultimo_dia + 1):
        data_d = _date(ano_f, mes_f, d)
        wd     = data_d.weekday()
        e_fer  = data_d in feriados_br
        e_dom  = (wd == 6)
        e_sab  = (wd == 5)

        if e_fer:
            pdf.set_fill_color(235, 100, 100); pdf.set_text_color(*BRANCO)
        elif e_dom:
            pdf.set_fill_color(200, 80, 80);   pdf.set_text_color(*BRANCO)
        elif e_sab:
            pdf.set_fill_color(*AZ2);          pdf.set_text_color(*BRANCO)
        else:
            pdf.set_fill_color(*AZ2);          pdf.set_text_color(*BRANCO)

        pdf.set_font("Helvetica", "B", 7)
        pdf.cell(DIA_W, LIN_H, str(d), border=1, align="C", fill=True,
                 new_x="RIGHT", new_y="TOP")

    Y_DADOS = Y_TABELA + LIN_H * 2

    # ── LINHAS POR FUNCIONÁRIO ────────────────────────────────────────────────
    for i, nome_func in enumerate(nomes_funcs):
        esc_func  = escala_por_func.get(nome_func, {})
        y_lin     = Y_DADOS + i * LIN_H
        bg_nome   = CINZA_L if i % 2 == 0 else BRANCO

        # Célula nome — tenta encurtar ao necessário
        nome_exib = nome_func
        pdf.set_font("Helvetica", "B", 6)
        # truncar para caber em NOME_W (estimativa: ~2.1 px/char em 6pt)
        while len(nome_exib) > 1 and pdf.get_string_width(nome_exib) > (NOME_W - 2):
            nome_exib = nome_exib[:-1]

        pdf.set_xy(MARGEM, y_lin)
        pdf.set_fill_color(*bg_nome)
        pdf.set_text_color(20, 20, 20)
        pdf.cell(NOME_W, LIN_H, _pdf_safe(nome_exib), border=1, align="L", fill=True)

        # Células dos dias
        for d in range(1, ultimo_dia + 1):
            data_d = _date(ano_f, mes_f, d)
            data_s = data_d.strftime("%Y-%m-%d")
            status = esc_func.get(data_s, "Trabalho")
            e_fer  = data_d in feriados_br
            wd     = data_d.weekday()
            e_dom  = (wd == 6)
            e_sab  = (wd == 5)

            if status in COR_STATUS:
                bg, fg, sigla = COR_STATUS[status]
            elif e_fer:
                bg, fg, sigla = (255, 170, 170), (140, 0, 0), "*"
            elif e_dom:
                bg = (CINZA_M if i % 2 == 0 else (238, 238, 240))
                fg, sigla = (120, 0, 0), ""
            elif e_sab:
                bg = ((210, 228, 245) if i % 2 == 0 else (220, 235, 250))
                fg, sigla = (10, 60, 130), ""
            else:
                bg = bg_nome
                fg, sigla = (40, 40, 40), "T"

            pdf.set_fill_color(*bg)
            pdf.set_text_color(*fg)
            pdf.set_font("Helvetica", "B", 6)
            pdf.set_xy(MARGEM + NOME_W + (d - 1) * DIA_W, y_lin)
            pdf.cell(DIA_W, LIN_H, sigla, border=1, align="C", fill=True)

    # ── LEGENDA ───────────────────────────────────────────────────────────────
    y_leg = Y_DADOS + n_funcs * LIN_H + 3
    if y_leg < (pdf.h - 14):
        itens = [
            ("T",  (215, 240, 215), (20, 100, 20),  "Trabalho"),
            ("F",  (197, 224, 250), (10,  60, 130), "Folga"),
            ("V",  (225, 200, 240), (80,   0, 120), "Ferias"),
            ("A",  (255, 243, 176), (100,  70,   0),"Atestado"),
            ("X",  (255, 196, 196), (160,   0,   0),"Falta"),
            ("D",  (195, 240, 240), (0,  100, 100), "Dispensa"),
            ("*",  (255, 170, 170), (140,   0,   0),"Feriado"),
        ]
        # Barra de título da legenda
        pdf.set_xy(MARGEM, y_leg)
        pdf.set_fill_color(*AZ1)
        pdf.set_text_color(*BRANCO)
        pdf.set_font("Helvetica", "B", 6)
        pdf.cell(26, 5, _pdf_safe("LEGENDA"), border=1, align="C", fill=True)
        pdf.set_text_color(0, 0, 0)

        pdf.set_xy(MARGEM + 26, y_leg)
        for sigla, bg, fg, rotulo in itens:
            pdf.set_fill_color(*bg)
            pdf.set_text_color(*fg)
            pdf.set_font("Helvetica", "B", 6)
            pdf.cell(6, 5, sigla, border=1, align="C", fill=True)
            pdf.set_fill_color(250, 250, 250)
            pdf.set_text_color(40, 40, 40)
            pdf.set_font("Helvetica", "", 6)
            pdf.cell(18, 5, rotulo, border=1, align="L", fill=True)
            pdf.cell(2, 5, "")  # espaço

    return bytes(pdf.output())


# =====================================================
# FUNÇÃO PRINCIPAL DA ABA
# =====================================================


