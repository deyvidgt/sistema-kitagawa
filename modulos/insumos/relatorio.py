"""Relatórios em PDF (fpdf2) e Word (python-docx) a partir das mesmas tabelas exportadas para Excel."""
from __future__ import annotations

import io
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from .utils import fmt_moeda

PASTA = Path(__file__).resolve().parent
LOGO = next((p for p in (PASTA.parents[1] / "logo.png",) if p.exists()), None)  # logo única na raiz do RH
EMPRESA = "Kitagawa · Controle de Insumos"

_TROCAS = {"–": "-", "—": "-", "›": ">", "‹": "<", "→": "->", "⟷": "<->", "≤": "<=", "≥": ">=", "“": '"',
           "”": '"', "‘": "'", "’": "'", "…": "...", "•": "-", "×": "x"}


ROTULOS = {
    "id": "Nº", "data": "Data", "tipo": "Tipo", "produto": "Produto", "classe": "Classe", "quantidade": "Qtd",
    "unidade": "Un.", "local": "Local", "local_destino": "Destino", "fazenda": "Fazenda",
    "funcionario": "Funcionário", "validade": "Validade", "validade_obs": "Anotação", "lote": "Lote",
    "nota_fiscal": "NF", "fornecedor": "Fornecedor", "valor_unitario": "Valor unit.", "observacao": "Observação",
    "usuario": "Lançado por", "motivo": "Motivo", "cultura": "Cultura", "talhao": "Talhão", "area_ha": "Área (ha)",
    "data_colheita": "Colheita prev.", "hora_aplicacao": "Hora", "afeta_estoque": "Afeta estoque",
    "origem": "Origem", "criado_em": "Criado em", "principio_ativo": "Princípio ativo",
    "estoque_minimo": "Mínimo", "minimo_origem": "Mínimo vem de", "classe_toxicologica": "Classe toxicológica",
    "grupo_quimico": "Grupo químico", "modo_acao": "Modo de ação", "concentracao": "Concentração",
    "qtd_lancada": "Qtd lançada", "saldo": "Saldo", "consumo": "Consumo", "saidas": "Nº saídas",
    "consumo_dia": "Consumo/dia", "dias_restantes": "Dura (dias)", "acaba_em": "Acaba em",
    "ultima_saida": "Última saída", "sugestao_compra": "Sugestão compra", "situacao": "Situação",
    "data_hora": "Data/hora", "acao": "Ação", "entidade": "O quê", "registro_id": "Registro",
    "descricao": "Descrição", "lancamentos": "Lançamentos", "carencia_dias": "Carência (d)",
    "reentrada_horas": "Reentrada (h)", "dose_ha": "Dose/ha", "dose_unidade": "Un. dose", "embalagem": "Embalagem",
    "conteudo_embalagem": "Conteúdo emb.", "ativo": "Ativo", "nome": "Nome", "mes": "Mês", "recebido": "Recebido",
}

_RE_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::\d{2})?)?$")


def _texto(v) -> str:
    """Valor da célula como texto no padrão brasileiro."""
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
        return ""
    if isinstance(v, (pd.Timestamp, datetime)):
        if pd.isna(v):
            return ""
        return v.strftime("%d/%m/%Y %H:%M") if (v.hour or v.minute) else v.strftime("%d/%m/%Y")
    if isinstance(v, date):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, bool):
        return "Sim" if v else "Não"
    if isinstance(v, float):
        if v.is_integer():
            return f"{int(v):,}".replace(",", ".")
        t = f"{v:,.3f}".rstrip("0").rstrip(".")  # até 3 casas (2,8 kg · 0,005 L)
        return t.replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(v, int):
        return f"{v:,}".replace(",", ".")
    s = str(v)
    m = _RE_ISO.match(s)
    if m:  # datas guardadas como texto (2026-10-05 -> 05/10/2026)
        a, mes, d, h, mi = m.groups()
        return f"{d}/{mes}/{a}" + (f" {h}:{mi}" if h else "")
    return s


def _latin1(s: str) -> str:
    """As fontes padrão do PDF só têm caracteres latinos: troca símbolos e remove emojis."""
    for a, b in _TROCAS.items():
        s = s.replace(a, b)
    s = s.encode("latin-1", "ignore").decode("latin-1")
    return re.sub(r"\s{2,}", " ", s).strip()


def _limpar(df: pd.DataFrame) -> pd.DataFrame:
    """Tira colunas internas (*_id) e colunas totalmente vazias."""
    df = df.drop(columns=[c for c in df.columns if str(c).endswith("_id") or str(c).startswith("_")], errors="ignore")
    vazias = [c for c in df.columns if df[c].map(_texto).eq("").all()]
    df = df.drop(columns=vazias)
    for c in df.columns:  # colunas de dinheiro em R$
        if "valor" in str(c).lower() and pd.api.types.is_numeric_dtype(df[c]):
            df[c] = df[c].map(fmt_moeda)
    return df


def _titulo_coluna(c) -> str:
    c = str(c)
    if c in ROTULOS:
        return ROTULOS[c]
    return c.replace("_", " ").capitalize() if c.islower() else c


def _rodape_info(usuario: str | None) -> str:
    return f"Gerado em {datetime.now():%d/%m/%Y %H:%M}" + (f" por {usuario}" if usuario else "")


# ---------------------------------------------------------------- PDF
def _larguras(pdf, colunas: list[str], linhas: list[list[str]], fonte: float) -> list[float]:
    """Largura natural de cada coluna (mm); se não couber na página, só as colunas largas encolhem.

    Assim número, data e unidade nunca quebram linha; quem quebra é observação, descrição etc.
    """
    amostra = linhas[:400]
    nat = []
    for i, c in enumerate(colunas):
        pdf.set_font("helvetica", "B", fonte)
        cab = max(pdf.get_string_width(p) for p in (c.split() or [""]))  # maior palavra do título
        pdf.set_font("helvetica", "", fonte)
        conteudo = max([pdf.get_string_width(l[i]) for l in amostra] + [0])
        nat.append(min(max(cab, conteudo), 70) + 2.5)
    disponivel = pdf.epw
    if sum(nat) <= disponivel:
        return nat
    estreitas = [w if w <= 22 else 0 for w in nat]
    largas = [w if w > 22 else 0 for w in nat]
    sobra = disponivel - sum(estreitas)
    if sobra > 0 and sum(largas):
        fator = sobra / sum(largas)
        return [w if w <= 22 else max(w * fator, 14) for w in nat]
    fator = disponivel / sum(nat)  # muitas colunas: encolhe todas por igual
    return [w * fator for w in nat]



def para_pdf(abas: dict[str, pd.DataFrame], titulo: str, usuario: str | None = None) -> bytes:
    from fpdf import FPDF
    from fpdf.fonts import FontFace

    info = _rodape_info(usuario)

    class PDF(FPDF):
        def header(self):
            if LOGO:
                self.image(str(LOGO), x=10, y=7, h=13)
            self.set_xy(28 if LOGO else 10, 8)
            self.set_font("helvetica", "B", 13)
            self.cell(0, 6, _latin1(titulo), new_x="LMARGIN", new_y="NEXT")
            self.set_x(28 if LOGO else 10)
            self.set_font("helvetica", "", 8)
            self.set_text_color(90, 90, 90)
            self.cell(0, 5, _latin1(f"{EMPRESA}  |  {info}"), new_x="LMARGIN", new_y="NEXT")
            self.set_text_color(0, 0, 0)
            self.set_draw_color(46, 125, 50)
            self.set_line_width(0.6)
            self.line(10, 23, self.w - 10, 23)
            self.set_y(27)

        def footer(self):
            self.set_y(-10)
            self.set_font("helvetica", "I", 7)
            self.set_text_color(120, 120, 120)
            self.cell(0, 5, f"Página {self.page_no()}/{{nb}}", align="R")

    pdf = PDF(orientation="L", unit="mm", format="A4")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=14)
    pdf.add_page()
    for nome, df in abas.items():
        df = _limpar(df)
        if len(abas) > 1 or nome.lower() not in titulo.lower():
            pdf.set_font("helvetica", "B", 10)
            pdf.cell(0, 7, _latin1(f"{nome}  ({len(df)} linha(s))"), new_x="LMARGIN", new_y="NEXT")
        if df.empty:
            pdf.set_font("helvetica", "I", 8)
            pdf.cell(0, 6, "Sem dados.", new_x="LMARGIN", new_y="NEXT")
            continue
        colunas = [_latin1(_titulo_coluna(c)) for c in df.columns]
        linhas = [[_latin1(_texto(v)) for v in linha] for linha in df.itertuples(index=False)]
        fonte = 7 if len(colunas) <= 10 else 6
        pdf.set_font("helvetica", "", fonte)
        larguras = _larguras(pdf, colunas, linhas, fonte)
        numericas = {i for i, c in enumerate(df.columns) if pd.api.types.is_numeric_dtype(df[c])}
        with pdf.table(col_widths=larguras, width=sum(larguras), align="LEFT", line_height=fonte * 0.55, text_align="LEFT", padding=0.8,
                       headings_style=FontFace(emphasis="BOLD", color=255, fill_color=(46, 125, 50)),
                       cell_fill_color=(241, 246, 239), cell_fill_mode="ROWS", borders_layout="HORIZONTAL_LINES",
                       first_row_as_headings=True, repeat_headings=1) as tabela:
            cab = tabela.row()
            for c in colunas:
                cab.cell(c)
            for l in linhas:
                r = tabela.row()
                for i, v in enumerate(l):
                    r.cell(v, align="RIGHT" if i in numericas else "LEFT")
        pdf.ln(5)
    return bytes(pdf.output())


# ---------------------------------------------------------------- Word
def para_docx(abas: dict[str, pd.DataFrame], titulo: str, usuario: str | None = None) -> bytes:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for m in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, m, Cm(1.5))
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(9)

    cab = sec.header.paragraphs[0]
    if LOGO:
        cab.add_run().add_picture(str(LOGO), height=Cm(1.1))
    r = cab.add_run(f"   {EMPRESA}")
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(90, 90, 90)

    h = doc.add_heading(titulo, level=1)
    h.runs[0].font.color.rgb = RGBColor(46, 125, 50)
    p = doc.add_paragraph(_rodape_info(usuario))
    p.runs[0].font.color.rgb = RGBColor(110, 110, 110)
    p.runs[0].font.size = Pt(8)

    def sombrear(celula, cor):
        tc = celula._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), cor)
        tc.append(shd)

    for nome, df in abas.items():
        df = _limpar(df)
        if len(abas) > 1 or nome.lower() not in titulo.lower():
            doc.add_heading(f"{nome} ({len(df)} linha(s))", level=2)
        if df.empty:
            doc.add_paragraph("Sem dados.")
            continue
        numericas = {i for i, c in enumerate(df.columns) if pd.api.types.is_numeric_dtype(df[c])}
        tamanho = Pt(8 if len(df.columns) <= 10 else 7)
        tabela = doc.add_table(rows=1, cols=len(df.columns))
        tabela.style = "Table Grid"
        for i, c in enumerate(df.columns):
            cel = tabela.rows[0].cells[i]
            cel.text = ""
            run = cel.paragraphs[0].add_run(_titulo_coluna(c))
            run.bold = True
            run.font.size = tamanho
            run.font.color.rgb = RGBColor(255, 255, 255)
            sombrear(cel, "2E7D32")
        # repete o cabeçalho em cada página
        trPr = tabela.rows[0]._tr.get_or_add_trPr()
        rep = OxmlElement("w:tblHeader")
        rep.set(qn("w:val"), "true")
        trPr.append(rep)
        for n, linha in enumerate(df.itertuples(index=False)):
            cells = tabela.add_row().cells
            for i, v in enumerate(linha):
                par = cells[i].paragraphs[0]
                run = par.add_run(_texto(v))
                run.font.size = tamanho
                if i in numericas:
                    par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                if n % 2:
                    sombrear(cells[i], "F1F6EF")
        doc.add_paragraph()

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
