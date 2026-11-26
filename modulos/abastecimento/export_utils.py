# =================================================================
# EXPORT_UTILS.PY — Exportação PDF e Excel com logo Kitagawa
# =================================================================
import io
import urllib.parse
import pandas as pd
from datetime import datetime
from pathlib import Path
from versao import VERSAO

_LOGO = Path(__file__).parent / "logo.png"

# Colunas com estas palavras no nome são valores em dinheiro
_PALAVRAS_MONETARIAS = ("r$", "custo", "valor", "total", "preço", "preco",
                        "média", "media")
_FORMATO_EXCEL_BRL = '"R$" #,##0.00'


def _get_logo_path():
    return str(_LOGO) if _LOGO.exists() else None


def eh_monetaria(coluna) -> bool:
    nome = str(coluna).lower()
    return any(p in nome for p in _PALAVRAS_MONETARIAS)


def numero_br(v: float, casas: int = 2) -> str:
    """1234.5 → '1.234,50'"""
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_brl(v, casas: int = 2) -> str:
    """1234.5 → 'R$ 1.234,50'"""
    try:
        return f"R$ {numero_br(float(v), casas)}"
    except (TypeError, ValueError):
        return str(v)


def numero_compacto(v, casas: int = 1) -> str:
    """Sem casas quando o número é inteiro: 59000 → '59.000', 1234.5 → '1.234,5'."""
    v = float(v)
    return numero_br(v, 0 if v.is_integer() else casas)


def tabela_br(df: pd.DataFrame, moeda=(), litros=(), inteiros=(),
              decimais=()) -> pd.DataFrame:
    """Cópia da tabela com números em texto no padrão brasileiro, para exibir
    na tela (o st.dataframe só sabe mostrar 1234.50)."""
    df = df.copy()
    for c in moeda:
        df[c] = df[c].map(lambda v: fmt_brl(v) if pd.notna(v) else "—")
    for c in litros:
        df[c] = df[c].map(lambda v: f"{numero_br(v, 2)} L" if pd.notna(v) else "—")
    for c in inteiros:
        # Horímetro: mostra a casa decimal só quando existe
        df[c] = df[c].map(lambda v: numero_compacto(v) if pd.notna(v) else "—")
    for c in decimais:
        df[c] = df[c].map(lambda v: numero_br(v) if pd.notna(v) and v else "—")
    return df


_DATA_BR = r"^\d{2}/\d{2}/\d{4}( \d{2}:\d{2})?$"


def datas_de_verdade(df: pd.DataFrame) -> pd.DataFrame:
    """Colunas com datas em texto ("06/10/2025") viram datas, para ordenar
    e filtrar certo no Excel. Datas com fuso viram horário local sem fuso."""
    df = df.copy()
    for c in df.columns:
        col = df[c]
        if pd.api.types.is_datetime64_any_dtype(col):
            if getattr(col.dt, "tz", None) is not None:
                df[c] = col.dt.tz_localize(None)
            continue
        if col.dtype == object or pd.api.types.is_string_dtype(col):
            preenchidos = col.dropna().astype(str)
            if len(preenchidos) and preenchidos.str.match(_DATA_BR).all():
                df[c] = pd.to_datetime(col, format="mixed", dayfirst=True, errors="coerce")
    return df


def _fmt_celula(coluna, v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
        return "—"
    if isinstance(v, (pd.Timestamp, datetime)):
        tem_hora = (v.hour, v.minute) != (0, 0)
        return v.strftime("%d/%m/%Y %H:%M" if tem_hora else "%d/%m/%Y")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        nome = str(coluna).lower()
        if eh_monetaria(coluna):
            # Preço por litro costuma ter 3 casas (R$ 6,199)
            return fmt_brl(v, 3 if "litro" in nome else 2)
        if "horímetro" in nome or "horimetro" in nome:
            return numero_compacto(v)
        if isinstance(v, float):
            return numero_br(v)
        return numero_br(v, 0)
    return str(v)


# ── Excel com logo ────────────────────────────────────────────────
def df_to_excel(df: pd.DataFrame, sheet_name: str = "Dados") -> bytes:
    return df_to_excel_multi({sheet_name: df})


def df_to_excel_multi(sheets: dict) -> bytes:
    """Gera Excel com múltiplas abas e logo no cabeçalho."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.drawing.image import Image as XLImage
        from openpyxl.utils import get_column_letter

        header_fill = PatternFill("solid", fgColor="55730F")
        header_font = Font(color="FFFFFF", bold=True, size=11)
        alt_fill    = PatternFill("solid", fgColor="F4F6EF")
        dark_fill   = PatternFill("solid", fgColor="FFFFFF")
        data_font   = Font(color="1E2417", size=10)
        title_font  = Font(color="55730F", bold=True, size=14)
        sub_font    = Font(color="566049", size=9)
        thin = Border(
            left=Side(style="thin",   color="D6DDC9"),
            right=Side(style="thin",  color="D6DDC9"),
            top=Side(style="thin",    color="D6DDC9"),
            bottom=Side(style="thin", color="D6DDC9"))

        logo_path = _get_logo_path()

        for sheet_name, df in sheets.items():
            nome = str(sheet_name)[:31]
            df = datas_de_verdade(df)

            # Linha de início dos dados (após cabeçalho com logo)
            data_start_row = 1

            if logo_path:
                # Escreve com offset para deixar espaço para o logo
                data_start_row = 6
                df.to_excel(writer, index=False, sheet_name=nome,
                             startrow=data_start_row - 1)
            else:
                df.to_excel(writer, index=False, sheet_name=nome)

            ws = writer.sheets[nome]
            ws.sheet_view.showGridLines = False

            if logo_path:
                try:
                    # Insere logo
                    img = XLImage(logo_path)
                    img.width  = 80
                    img.height = 80
                    ws.add_image(img, "A1")
                except Exception:
                    pass

                # Título e subtítulo
                ws["C1"] = "KITAGAWA — Gestão de Abastecimento"
                ws["C1"].font = title_font
                ws["C2"] = f"Relatório: {nome}"
                ws["C2"].font = Font(color="1E293B", bold=True, size=12)
                ws["C3"] = f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}"
                ws["C3"].font = sub_font
                ws["C4"] = f"Total de registros: {len(df)}"
                ws["C4"].font = sub_font

                # Estilo cabeçalho da tabela
                header_row = data_start_row
                for ci, cell in enumerate(ws[header_row], 1):
                    cell.fill      = header_fill
                    cell.font      = header_font
                    cell.border    = thin
                    cell.alignment = Alignment(horizontal="center")
                    ws.column_dimensions[get_column_letter(ci)].width = 18

                # Estilo dados
                for ri in range(header_row + 1, header_row + len(df) + 1):
                    fill = dark_fill if ri % 2 == 0 else alt_fill
                    for cell in ws[ri]:
                        cell.fill      = fill
                        cell.font      = data_font
                        cell.border    = thin
                        cell.alignment = Alignment(horizontal="center")
            else:
                # Sem logo — estilo normal
                for ci, cell in enumerate(ws[1], 1):
                    cell.fill      = header_fill
                    cell.font      = header_font
                    cell.border    = thin
                    cell.alignment = Alignment(horizontal="center")
                    ws.column_dimensions[get_column_letter(ci)].width = 18
                for ri, row in enumerate(ws.iter_rows(min_row=2), 2):
                    fill = dark_fill if ri % 2 == 0 else alt_fill
                    for cell in row:
                        cell.fill      = fill
                        cell.font      = data_font
                        cell.border    = thin
                        cell.alignment = Alignment(horizontal="center")

            # Colunas de custo em formato monetário (R$ 1.234,56) e datas DD/MM/AAAA
            primeira = data_start_row + 1
            for ci, col in enumerate(df.columns, 1):
                formato = None
                if pd.api.types.is_datetime64_any_dtype(df[col]):
                    com_hora = (df[col].dropna().dt.strftime("%H:%M") != "00:00").any()
                    formato = "DD/MM/YYYY HH:MM" if com_hora else "DD/MM/YYYY"
                elif eh_monetaria(col) and pd.api.types.is_numeric_dtype(df[col]):
                    formato = _FORMATO_EXCEL_BRL
                if formato:
                    for ri in range(primeira, primeira + len(df)):
                        ws.cell(row=ri, column=ci).number_format = formato

    return buf.getvalue()


# ── PDF com logo ──────────────────────────────────────────────────
def df_to_pdf(df: pd.DataFrame, titulo: str,
              subtitulo: str = "", landscape: bool = True) -> bytes:
    from reportlab.lib.pagesizes import A4, landscape as rl_landscape
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                    Paragraph, Spacer, Image, HRFlowable)
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_LEFT

    VERDE  = colors.HexColor("#55730F")
    ESCURO = colors.HexColor("#1E293B")
    CINZA  = colors.HexColor("#64748B")
    LINHA  = colors.HexColor("#E2E8F0")

    buf      = io.BytesIO()
    pagesize = rl_landscape(A4) if landscape else A4
    doc = SimpleDocTemplate(buf, pagesize=pagesize,
                            leftMargin=1.5*cm, rightMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)
    stls = getSampleStyleSheet()

    title_style = ParagraphStyle("T", parent=stls["Title"],
                                  fontSize=18, fontName="Helvetica-Bold",
                                  textColor=VERDE, spaceAfter=2, alignment=TA_LEFT)
    rel_style   = ParagraphStyle("T2", parent=stls["Normal"], fontSize=11,
                                  textColor=ESCURO, fontName="Helvetica-Bold")
    sub_style   = ParagraphStyle("S", parent=stls["Normal"], fontSize=9,
                                  textColor=CINZA, spaceAfter=10, alignment=TA_LEFT)

    gerado = (subtitulo or
              f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')} "
              f"· {len(df)} registros")

    elems = []

    # ── Cabeçalho com logo ────────────────────────────────────────
    logo_path = _get_logo_path()
    textos = [Paragraph("KITAGAWA", title_style),
              Paragraph("Sistema de Gestão de Abastecimento", sub_style),
              Paragraph(titulo, rel_style),
              Paragraph(gerado, sub_style)]
    if logo_path:
        header_tbl = Table([[Image(logo_path, width=2.2*cm, height=2.2*cm), textos]],
                           colWidths=[2.5*cm, pagesize[0]-5*cm])
        header_tbl.setStyle(TableStyle([
            ("VALIGN",      (0,0),(-1,-1), "MIDDLE"),
            ("LEFTPADDING", (0,0),(-1,-1), 0),
            ("RIGHTPADDING",(0,0),(-1,-1), 10),
        ]))
        elems.append(header_tbl)
    else:
        elems.extend(textos)

    elems.append(HRFlowable(width="100%", thickness=2, color=VERDE, spaceAfter=10))

    # ── Tabela de dados ───────────────────────────────────────────
    cols   = df.columns.tolist()
    col_w  = [(pagesize[0] - 3*cm) / len(cols)] * len(cols)
    df_pdf = df.tail(500) if len(df) > 500 else df
    numericas = [i for i, c in enumerate(cols)
                 if pd.api.types.is_numeric_dtype(df_pdf[c])]

    data = [cols] + [[_fmt_celula(c, v) for c, v in zip(cols, linha)]
                     for linha in df_pdf.itertuples(index=False)]

    # Linha de TOTAL para colunas de dinheiro e litros (médias não somam)
    somaveis = [i for i in numericas
                if (eh_monetaria(cols[i]) or "litro" in str(cols[i]).lower())
                and not any(m in str(cols[i]).lower() for m in ("média", "media"))]
    tem_total = bool(somaveis) and len(df_pdf) > 1
    if tem_total:
        # Soma a tabela inteira, não só as linhas que cabem no PDF
        total = [""] * len(cols)
        total[0] = "TOTAL" if len(df) == len(df_pdf) else f"TOTAL ({len(df)})"
        for i in somaveis:
            total[i] = _fmt_celula(cols[i], float(df[cols[i]].sum()))
        data.append(total)

    estilo = [
        ("BACKGROUND",    (0,0),(-1,0), VERDE),
        ("TEXTCOLOR",     (0,0),(-1,0), colors.white),
        ("FONTNAME",      (0,0),(-1,0), "Helvetica-Bold"),
        ("FONTSIZE",      (0,0),(-1,0), 8),
        ("ROWBACKGROUNDS",(0,1),(-1,-1), [colors.white, colors.HexColor("#F1F5F9")]),
        ("TEXTCOLOR",     (0,1),(-1,-1), ESCURO),
        ("FONTSIZE",      (0,1),(-1,-1), 7.5),
        ("ALIGN",         (0,0),(-1,-1), "CENTER"),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LINEBELOW",     (0,0),(-1,-1), 0.3, LINHA),
        ("BOX",           (0,0),(-1,-1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING",    (0,0),(-1,-1), 4),
        ("BOTTOMPADDING", (0,0),(-1,-1), 4),
    ]
    # Números alinhados à direita para facilitar a leitura dos valores
    for i in numericas:
        estilo.append(("ALIGN", (i,1), (i,-1), "RIGHT"))
    if tem_total:
        estilo += [
            ("BACKGROUND", (0,-1), (-1,-1), colors.HexColor("#E6EDCF")),
            ("FONTNAME",   (0,-1), (-1,-1), "Helvetica-Bold"),
            ("LINEABOVE",  (0,-1), (-1,-1), 1, VERDE),
        ]

    tbl = Table(data, colWidths=col_w, repeatRows=1)
    tbl.setStyle(TableStyle(estilo))
    elems.append(tbl)

    if len(df) > 500:
        elems.append(Spacer(1, 0.2*cm))
        elems.append(Paragraph(
            f"Exibindo 500 de {len(df)} registros; o TOTAL considera todos. "
            "Use o Excel para a lista completa.", sub_style))

    # Rodapé
    elems.append(Spacer(1, 0.3*cm))
    elems.append(HRFlowable(width="100%", thickness=0.5, color=LINHA))
    elems.append(Paragraph(
        f"Kitagawa · Gestão de Abastecimento v{VERSAO} · {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        ParagraphStyle("foot", parent=stls["Normal"], fontSize=7, textColor=CINZA)))

    doc.build(elems)
    return buf.getvalue()


def botao_whatsapp(texto: str, label: str = "Enviar Resumo via WhatsApp"):
    """Gera um link estilizado para abrir o WhatsApp Web / App com o texto pré-preenchido."""
    texto_encoded = urllib.parse.quote(texto)
    url = f"https://api.whatsapp.com/send?text={texto_encoded}"
    return f'''
    <a href="{url}" target="_blank" style="
        display: inline-flex; align-items: center; gap: 8px;
        background-color: #25D366; color: white; padding: 10px 18px;
        border-radius: 10px; text-decoration: none; font-weight: 700;
        font-size: 14px; box-shadow: 0 4px 12px rgba(37,211,102,0.3);
        margin: 6px 0;
    ">
        💬 {label}
    </a>
    '''
    return buf.getvalue()


# ── Botões de download ────────────────────────────────────────────
def botoes_download(st, df: pd.DataFrame, nome_base: str,
                    titulo_pdf: str, colunas_pdf: list = None,
                    sheets_excel: dict = None):
    data_str = datetime.now().strftime("%Y%m%d")
    c1, c2, _ = st.columns([1, 1, 6])
    df_pdf = df[colunas_pdf] if colunas_pdf else df

    # Os arquivos só são gerados no clique; antes eram montados a cada
    # interação na página (lento com milhares de lançamentos)
    c1.download_button(
        "PDF", lambda: df_to_pdf(df_pdf, titulo_pdf),
        f"{nome_base}_{data_str}.pdf", "application/pdf",
        icon=":material/picture_as_pdf:", width="stretch", on_click="ignore",
        key=f"pdf_{nome_base}")
    c2.download_button(
        "Excel",
        lambda: df_to_excel_multi(sheets_excel) if sheets_excel else df_to_excel(df),
        f"{nome_base}_{data_str}.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        icon=":material/table_view:", width="stretch", on_click="ignore",
        key=f"xlsx_{nome_base}")
