# -*- coding: utf-8 -*-
"""
utils/epi_pdf.py
=================
Geração de PDF da Ficha de Controle e Entrega de EPI — Sistema Kitagawa.

Formato baseado no modelo físico usado pela Fazenda 3K / Irmãos Kitagawa Ltda.
Layout idêntico ao formulário impresso:
  • Cabeçalho: empresa, CNPJ, logotipo, nº registro, data ADM
  • Declaração com espaço para data e assinatura do funcionário
  • Tabela: Data Retirei | DEV | Qtd. | Descrição | Validade | Nº CA | Assinatura
  • Linhas em branco para futuras entregas
  • Rodapé legal NR-6

Exportado por: epi.py → _secao_ficha()
"""
from __future__ import annotations

try:
    from utils.pdf_base import KitagawaPDF as _KitagawaPDF
except ImportError:
    _KitagawaPDF = None

import logging
from datetime import datetime
from typing import Optional

from fpdf import FPDF
try:
    from utils.pdf_base import KitagawaPDF as _KitagawaPDF
except ImportError:
    try:
        from pdf_base import KitagawaPDF as _KitagawaPDF
    except ImportError:
        _KitagawaPDF = FPDF

from utils.epi_db import _sp, _fmt_data

logger = logging.getLogger(__name__)

try:
    from utils.pdf_base import get_logo_path as _get_logo_path
except ImportError:
    from pdf_base import get_logo_path as _get_logo_path

# ── Constantes da empresa (sobrescritas por empresa_nome/empresa_cnpj das Configurações) ──
_EMPRESA_NOME  = "MARCELO KITAGAWA E OUTRO"
_EMPRESA_CNPJ  = "80.014.078/0001-86"
_EMPRESA_SECAO = "FAZENDA"
_EMPRESA_MARCA = "Fazenda 3K"


def _config_empresa(chave: str, padrao: str) -> str:
    try:
        from utils.db import get_configuracao
        return get_configuracao(chave) or padrao
    except Exception:
        return padrao

_DECLARACAO = (
    "Confirmo que recebi os EPI's (Equipamentos de protecao Individual) para meu uso "
    "obrigatorio, observando as recomendacoes da NR 06. "
    "Declaro ciente que terei que devolvê-los caso ocorra meu desligamento da empresa."
)


class _EpiPDF(FPDF):
    """FPDF customizado para ficha de entrega de EPI — cabeçalho manual no corpo."""

    def header(self):
        pass  # cabeçalho gerado manualmente no corpo do PDF

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 6.5)
        self.set_text_color(130, 130, 130)
        self.cell(
            0, 4,
            f"Emitida em {datetime.now().strftime('%d/%m/%Y %H:%M')}  |  "
            "NR-6 (Portaria MTE 3.214/78) - Conservar durante toda a vigencia do vinculo "
            "e minimo 20 anos apos a rescisao.",
            align="C",
        )
        self.set_text_color(0, 0, 0)


def _safe(v) -> str:
    """Converte qualquer valor para string segura para PDF."""
    if v is None or (isinstance(v, float) and v != v):
        return ""
    return str(v).strip()


def gerar_ficha_epi_pdf(
    funcionario: str,
    funcao: str,
    setor: str,
    matricula: str,
    entregas: list[dict],
    data_adm: str = "",
    nr_registro: str = "0",
) -> bytes:
    """
    Gera Ficha de Controle e Entrega de EPI no formato físico da Fazenda 3K.

    Args:
        funcionario:  Nome completo do colaborador.
        funcao:       Cargo / função.
        setor:        Setor / equipe (usa _EMPRESA_SECAO se vazio).
        matricula:    Número de registro interno.
        entregas:     Lista de dicts com os EPIs entregues.
        data_adm:     Data de admissão (ISO ou BR).
        nr_registro:  Número de registro (padrão "0").
    """

    pdf = _EpiPDF(unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()
    pdf.set_margins(10, 10, 10)

    W = 190  # largura útil

    # ─────────────────────────────────────────────────────────────────────────
    # BLOCO 1 — Cabeçalho principal
    # ─────────────────────────────────────────────────────────────────────────
    # Linha 1: logotipo | título | CNPJ | IE
    # ie_w precisa comportar "DATA ADM: dd/mm/aaaa" — antes era 20mm e o texto
    # transbordava para fora da página. Rebalanceado para 38mm.
    logo_w  = 30
    titulo_w = 82
    cnpj_w  = 40
    ie_w    = W - logo_w - titulo_w - cnpj_w  # = 38

    h_hdr = 8

    empresa_nome = _config_empresa("empresa_nome", _EMPRESA_NOME)
    empresa_cnpj = _config_empresa("empresa_cnpj", _EMPRESA_CNPJ)

    # Célula logotipo
    y0 = pdf.get_y()
    pdf.set_font("Helvetica", "B", 7)
    pdf.cell(logo_w, h_hdr * 2, "", border=1)
    logo = _get_logo_path()
    try:
        # logo quadrado centralizado na célula (14 mm dentro de 30x16)
        pdf.image(logo, 10 + (logo_w - 14) / 2, y0 + 1, 14)
    except Exception:
        pdf.set_xy(10, y0 + h_hdr / 2)
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(logo_w, h_hdr, _EMPRESA_MARCA, border=0, align="C")

    # célula título
    pdf.set_xy(10 + logo_w, y0)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_fill_color(255, 255, 255)
    pdf.cell(titulo_w, h_hdr * 2, "FICHA DE CONTROLE E ENTREGA DE EPI",
             border=1, align="C", fill=True)

    # célula CNPJ
    pdf.set_xy(10 + logo_w + titulo_w, y0)
    pdf.set_font("Helvetica", "", 7)
    pdf.cell(cnpj_w, h_hdr, f"CNPJ: {empresa_cnpj}", border="TLR", align="L")
    pdf.set_xy(10 + logo_w + titulo_w, y0 + h_hdr)
    pdf.cell(cnpj_w, h_hdr, f"N\u00b0 DE REGISTRO: {_safe(nr_registro)}", border="BLR", align="L")

    # célula IE
    pdf.set_xy(10 + logo_w + titulo_w + cnpj_w, y0)
    pdf.cell(ie_w, h_hdr, "IE:", border="TR", align="L")
    pdf.set_xy(10 + logo_w + titulo_w + cnpj_w, y0 + h_hdr)
    pdf.set_font("Helvetica", "B", 6.5)
    pdf.cell(ie_w, h_hdr,
             f"DATA ADM: {_fmt_data(data_adm) if data_adm else '___/___/______'}",
             border="BR", align="L")

    pdf.ln(h_hdr * 2 - h_hdr)  # posiciona após o bloco duplo
    pdf.set_xy(10, y0 + h_hdr * 2)

    # Linha 2: Empresa | N° Registro (já incorporado acima)
    pdf.set_font("Helvetica", "B", 8)
    pdf.cell(W, 6, f"  EMPRESA: {_safe(empresa_nome).upper()}", border=1, fill=False)
    pdf.ln(6)

    # Linha 3: Nome
    pdf.set_font("Helvetica", "B", 7)
    pdf.cell(18, 6, "NOME:", border=1)
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(W - 18, 6, f"  {_safe(funcionario).upper()}", border=1)
    pdf.ln(6)

    # Linha 4: Função | Seção
    pdf.set_font("Helvetica", "B", 7)
    pdf.cell(18, 6, "FUNC\u00c3O:", border=1)
    pdf.set_font("Helvetica", "", 8)
    func_w = 65
    pdf.cell(func_w, 6, f"  {_safe(funcao).upper()}", border=1)
    pdf.set_font("Helvetica", "B", 7)
    pdf.cell(18, 6, "SE\u00c7\u00c3O:", border=1)
    pdf.set_font("Helvetica", "", 8)
    secao_txt = _safe(setor) if setor else _EMPRESA_SECAO
    pdf.cell(W - 18 - func_w - 18, 6, f"  {secao_txt}", border=1)
    pdf.ln(6)

    # ─────────────────────────────────────────────────────────────────────────
    # BLOCO 2 — Declaração + assinatura
    # ─────────────────────────────────────────────────────────────────────────
    y_decl = pdf.get_y()
    pdf.set_font("Helvetica", "", 6.5)
    pdf.set_fill_color(252, 252, 252)
    pdf.multi_cell(W, 3.8, _DECLARACAO, border=1, fill=True)
    pdf.set_font("Helvetica", "B", 7)
    data_hoje = datetime.now().strftime("%d/%m/%Y")
    # Duas c\u00e9lulas expl\u00edcitas (DATA | ASSINATURA) a partir da margem esquerda \u2014
    # antes era uma c\u00e9lula s\u00f3 cujo texto transbordava pela direita da p\u00e1gina.
    pdf.set_x(10)
    pdf.cell(45, 6, f"  DATA: {data_hoje}", border=1)
    pdf.cell(W - 45, 6,
             "  ASSINATURA DO FUNCION\u00c1RIO: " + "_" * 55,
             border=1)
    pdf.ln(6)

    # ─────────────────────────────────────────────────────────────────────────
    # BLOCO 3 — Tabela de EPIs
    # ─────────────────────────────────────────────────────────────────────────
    # Cabeçalho duplo igual ao formulário físico
    #  Col widths (total = W = 190):
    #  [Data Retirei=22] [DEV=14] [Qtd=12] [Unid/EPI=70] [Validade=24] [CA=22] [Assinatura=26]
    cw = [22, 14, 12, 70, 24, 22, 26]
    assert sum(cw) == W, f"soma das colunas = {sum(cw)}, esperado {W}"

    # Linha de cabeçalho 1
    pdf.set_fill_color(220, 220, 220)
    pdf.set_font("Helvetica", "B", 7)
    pdf.set_text_color(0, 0, 0)

    # "Data" ocupa as 2 primeiras cols
    pdf.cell(cw[0] + cw[1], 5, "Data", border=1, align="C", fill=True)
    pdf.cell(cw[2], 10, "QUANT.", border=1, align="C", fill=True)
    pdf.cell(cw[3], 10, "PRODUTO", border=1, align="C", fill=True)
    pdf.cell(cw[4], 10, "VALIDADE", border=1, align="C", fill=True)
    pdf.cell(cw[5], 10, "N\u00b0 DO C.A.", border=1, align="C", fill=True)
    pdf.cell(cw[6], 10, "ASSINATURA", border=1, align="C", fill=True)
    pdf.ln(5)

    # Linha de cabeçalho 2 (sub-divisão de Data)
    pdf.cell(cw[0], 5, "RETIREI", border=1, align="C", fill=True)
    pdf.cell(cw[1], 5, "DEV", border=1, align="C", fill=True)
    # as outras colunas já ocuparam 10px de altura — usar células vazias para alinhar
    pdf.cell(cw[2], 0, "", border=0)
    pdf.cell(cw[3], 0, "", border=0)
    pdf.cell(cw[4], 0, "", border=0)
    pdf.cell(cw[5], 0, "", border=0)
    pdf.cell(cw[6], 0, "", border=0)
    pdf.ln(5)

    # Linhas de entrega
    pdf.set_font("Helvetica", "", 7)
    pdf.set_fill_color(255, 255, 255)

    alt_fill = False
    for e in entregas:
        pdf.set_fill_color(248, 248, 248) if alt_fill else pdf.set_fill_color(255, 255, 255)

        dt_ret  = _fmt_data(_safe(e.get("data_entrega", "")))
        dt_dev  = _fmt_data(_safe(e.get("data_devolucao", ""))) if e.get("devolvido") else ""
        qtd     = str(int(e.get("quantidade", 1)))
        desc    = _safe(e.get("nome_epi", "")).upper()
        validade = _fmt_data(_safe(e.get("data_validade", "")))
        ca      = _safe(e.get("ca_numero", ""))

        pdf.cell(cw[0], 6, dt_ret,   border=1, align="C", fill=alt_fill)
        pdf.cell(cw[1], 6, dt_dev,   border=1, align="C", fill=alt_fill)
        pdf.cell(cw[2], 6, qtd,      border=1, align="C", fill=alt_fill)
        pdf.cell(cw[3], 6, desc[:45],border=1, align="L", fill=alt_fill)
        pdf.cell(cw[4], 6, validade, border=1, align="C", fill=alt_fill)
        pdf.cell(cw[5], 6, ca,       border=1, align="C", fill=alt_fill)
        pdf.cell(cw[6], 6, "",       border=1, fill=alt_fill)
        pdf.ln(6)
        alt_fill = not alt_fill

    # Linhas em branco para futuras entregas
    linhas_extras = max(5, 14 - len(entregas))
    pdf.set_fill_color(255, 255, 255)
    for _ in range(linhas_extras):
        for w in cw:
            pdf.cell(w, 6, "", border=1)
        pdf.ln(6)

    return bytes(pdf.output())


class _CatalogoEpiPDF(FPDF):
    """Catálogo de EPIs em A4 paisagem — logo e título em todas as páginas."""

    def header(self):
        logo = _get_logo_path()
        if logo:
            try:
                self.image(logo, 10, 7, 14)
            except Exception:
                pass
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 7, "CATÁLOGO DE EPIs", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 8.5)
        self.cell(0, 5, f"{_safe(_config_empresa('empresa_nome', _EMPRESA_NOME)).upper()}  -  "
                        f"CNPJ {_config_empresa('empresa_cnpj', _EMPRESA_CNPJ)}",
                  align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(5)

    def footer(self):
        self.set_y(-10)
        self.set_font("Helvetica", "I", 7)
        self.set_text_color(130, 130, 130)
        self.cell(0, 4, f"Emitido em {datetime.now().strftime('%d/%m/%Y %H:%M')}  |  Página {self.page_no()}",
                  align="C")
        self.set_text_color(0, 0, 0)


def gerar_catalogo_epi_pdf(epis: list[dict]) -> bytes:
    """Catálogo de EPIs (nome, tipo, CA, validade do CA, estoque, mínimo, situação) em PDF.

    ``epis``: registros da tabela ``epis`` (como em epi.py → _secao_catalogo).
    """
    hoje = datetime.now().strftime("%Y-%m-%d")
    pdf = _CatalogoEpiPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    cols = [("EPI", 92), ("TIPO", 52), ("Nº DO C.A.", 26), ("VALIDADE C.A.", 28),
            ("ESTOQUE", 20), ("MÍNIMO", 19), ("SITUAÇÃO", 40)]

    def _cabecalho():
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_fill_color(58, 125, 44)
        pdf.set_text_color(255, 255, 255)
        for titulo, w in cols:
            pdf.cell(w, 7, titulo, border=1, align="C", fill=True)
        pdf.ln(7)
        pdf.set_text_color(0, 0, 0)

    _cabecalho()
    pdf.set_font("Helvetica", "", 8)
    for i, e in enumerate(epis):
        if pdf.get_y() > 190:
            pdf.add_page()
            _cabecalho()
            pdf.set_font("Helvetica", "", 8)
        val = _safe(e.get("ca_validade"))[:10]
        est, minimo = int(e.get("estoque") or 0), int(e.get("estoque_minimo") or 0)
        if not int(e.get("ativo", 1) or 0):
            situacao = "Inativo"
        elif val and val < hoje:
            situacao = "CA vencido"
        elif est < minimo:
            situacao = "Estoque baixo"
        else:
            situacao = "OK"
        pdf.set_fill_color(238, 246, 230) if i % 2 else pdf.set_fill_color(255, 255, 255)
        linha = [_safe(e.get("nome")).upper()[:55], _safe(e.get("tipo"))[:32], _safe(e.get("ca_numero")),
                 _fmt_data(val) if val else "-", str(est), str(minimo), situacao]
        for (titulo, w), txt in zip(cols, linha):
            if titulo == "SITUAÇÃO" and situacao != "OK":
                pdf.set_text_color(200, 60, 20)
            pdf.cell(w, 6, txt, border=1, align="L" if titulo in ("EPI", "TIPO") else "C", fill=True)
            pdf.set_text_color(0, 0, 0)
        pdf.ln(6)

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(0, 5, f"Total: {len(epis)} EPI(s)  |  Estoque total: "
                   f"{sum(int(e.get('estoque') or 0) for e in epis)} unidade(s)")
    return bytes(pdf.output())
