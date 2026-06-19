# -*- coding: utf-8 -*-
"""
utils/decimo_pdf.py
====================
Geração de PDFs trabalhistas — Sistema Kitagawa.

Extraído de decimo_terceiro.py para reduzir tamanho e melhorar responsividade.
Contém:
  • _pdf_safe        — sanitiza strings para Latin-1 (fpdf2)
  • _gerar_pdf_rescisao — PDF do Termo de Rescisão Contratual
  • _gerar_pdf_decimo   — PDF do extrato de 13º Salário
"""
from __future__ import annotations
import logging, os
from datetime import datetime

from fpdf import FPDF
try:
    from utils.pdf_base import KitagawaPDF as _KitagawaPDF
except ImportError:
    try:
        from pdf_base import KitagawaPDF as _KitagawaPDF
    except ImportError:
        _KitagawaPDF = FPDF

from utils.formatadores import formatar_moeda
from utils.calculos_trabalhistas import _TIPOS_DEMISSAO

logger = logging.getLogger(__name__)

# Mapeamento completo de caracteres Unicode comuns → equivalentes Latin-1/ASCII
_UNICODE_MAP = {
    "\u2014": " - ",   # — em dash
    "\u2013": " - ",   # – en dash
    "\u2212": "-",     # − menos matemático
    "\u2011": "-",     # ‑ hífen não-quebrável
    "\u2010": "-",     # ‐ hífen
    "\u2019": "'",     # ' aspas direita
    "\u2018": "'",     # ' aspas esquerda
    "\u201C": '"',     # " aspas duplas esquerda
    "\u201D": '"',     # " aspas duplas direita
    "\u2026": "...",   # … reticências
    "\u00D7": "x",     # × multiplicação
    "\u2264": "<=",    # ≤
    "\u2265": ">=",    # ≥
    "\u00B0": "o",     # ° grau
    "\u2122": "(TM)",  # ™
    "\u00AE": "(R)",   # ®
    "\u00A9": "(C)",   # ©
    "\u2022": "*",     # • bullet
    "\u25CF": "*",     # ● círculo
    "\u2192": "->",   # →
    "\u2190": "<-",   # ←
    "\u2713": "OK",   # ✓
    "\u2714": "OK",   # ✔
    "\u2717": "X",    # ✗
    "\u2718": "X",    # ✘
    "\u00B1": "+/-",  # ±
    "\u00BD": "1/2",  # ½
    "\u00BC": "1/4",  # ¼
    "\u00BE": "3/4",  # ¾
    "\u20AC": "EUR",  # €
    "\u00A3": "GBP",  # £
    "\u00A5": "JPY",  # ¥
}


def _pdf_safe(texto: str) -> str:
    """
    Sanitiza string para Latin-1 (compatível com fontes Helvetica/Times do fpdf2).

    1. Substitui caracteres Unicode comuns por equivalentes legíveis (tabela acima).
    2. Remove via encode/decode latin-1 qualquer caractere residual fora do range,
       evitando FPDFUnicodeEncodingException em produção.
    """
    s = str(texto) if texto is not None else ""
    for uni, asc in _UNICODE_MAP.items():
        s = s.replace(uni, asc)
    # Fallback final: descarta bytes fora do range Latin-1
    return s.encode("latin-1", errors="ignore").decode("latin-1")




def _get_logo_path() -> str | None:
    """
    Localiza logo.png tentando múltiplos caminhos:
      1. Mesmo diretório deste arquivo (decimo_pdf.py)
      2. Diretório pai (para estrutura utils/decimo_pdf.py → raiz)
      3. Variável de ambiente KITAGAWA_ROOT (definida pelo launcher)
      4. Diretório de trabalho atual
    Retorna o caminho absoluto se encontrado, None caso contrário.
    """
    candidatos = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png"),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logo.png"),
        os.path.join(os.environ.get("KITAGAWA_ROOT", ""), "logo.png"),
        os.path.join(os.getcwd(), "logo.png"),
    ]
    for c in candidatos:
        if c and os.path.isfile(c):
            return c
    return None

def _gerar_pdf_rescisao(dados_func: dict, rescisao: dict) -> bytes:
    """Gera PDF do Termo de Rescisão com fpdf2."""

    _logo_path = _get_logo_path()

    class PDF(FPDF):  # usa FPDF direto (formato customizado)
        def header(self):
            # Fundo azul escuro
            self.set_fill_color(26, 58, 92)
            self.rect(0, 0, 210, 18, "F")
            if _logo_path:
                self.image(_logo_path, x=8, y=2, w=14, h=14)
            self.set_font("Helvetica", "B", 12)
            self.set_text_color(255, 255, 255)
            self.set_y(5)
            self.cell(0, 8, _pdf_safe("SISTEMA KITAGAWA — TERMO DE RESCISÃO CONTRATUAL"), align="C")
            self.ln(18)
            self.set_text_color(0, 0, 0)

        def footer(self):
            self.set_y(-14)
            self.set_font("Helvetica", "", 8)
            self.set_text_color(140, 140, 140)
            self.cell(0, 6,
                      f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')} - "
                      f"Documento informativo, não substitui homologação sindical ou judicial.",
                      align="C")

    pdf = PDF(unit="mm", format="A4")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    tipo_label = _TIPOS_DEMISSAO.get(rescisao["tipo_demissao"], rescisao["tipo_demissao"])

    # ── Dados do funcionário ─────────────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_fill_color(46, 109, 164)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 8, "DADOS DO COLABORADOR", fill=True, align="C")
    pdf.ln(10)

    def _campo(label, valor, larg_label=60):
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(larg_label, 6, label, border="B")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(0, 0, 0)
        pdf.cell(0, 6, str(valor), border="B")
        pdf.ln(7)

    _campo("Nome:", dados_func.get("nome", ""))
    _campo("Função:", dados_func.get("funcao", ""))
    _campo("Matrícula:", dados_func.get("matricula", "-"))
    _campo("Data de Admissão:", rescisao["admissao"].strftime("%d/%m/%Y"))
    _campo("Data de Demissão:", rescisao["demissao"].strftime("%d/%m/%Y"))
    _campo("Tempo de Casa:", rescisao["tempo_casa"])
    _campo("Tipo de Rescisão:", tipo_label)
    _campo("Salário Base:", formatar_moeda(rescisao["salario_base"]))
    pdf.ln(4)

    # ── Verbas rescisórias ───────────────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_fill_color(46, 109, 164)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 8, "VERBAS RESCISÓRIAS", fill=True, align="C")
    pdf.ln(10)

    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(220, 235, 248)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(130, 6, "Descrição", fill=True, border=1)
    pdf.cell(60, 6, "Valor (R$)", fill=True, border=1, align="R")
    pdf.ln(6)

    for i, item in enumerate(rescisao["detalhes"]):
        fill = (i % 2 == 0)
        pdf.set_fill_color(245, 250, 255) if fill else pdf.set_fill_color(255, 255, 255)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(130, 6, _pdf_safe(item["verba"]), border=1, fill=True)
        pdf.cell(60, 6, formatar_moeda(item["valor"]), border=1, align="R", fill=True)
        pdf.ln(6)

    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(200, 220, 240)
    pdf.cell(130, 6, "(-) INSS sobre rescisao", border=1, fill=True)
    pdf.cell(60, 6, f"-{formatar_moeda(rescisao['inss_rescisao'])}", border=1, align="R", fill=True)
    pdf.ln(6)
    # ✅ FIX: linha de IRRF adicionada — antes ausente; agora calculado por calcular_irrf()
    _irrf_res_pdf = rescisao.get("irrf_rescisao", 0)
    if _irrf_res_pdf > 0:
        _det_irrf = rescisao.get("irrf_rescisao_detalhes", {})
        _aliq_ef  = _det_irrf.get("aliquota_efetiva", 0)
        pdf.set_fill_color(200, 220, 240)
        pdf.cell(130, 6,
                 f"(-) IRRF sobre rescisao (aliq. efetiva {_aliq_ef:.2f}%)",
                 border=1, fill=True)
        pdf.cell(60, 6, f"-{formatar_moeda(_irrf_res_pdf)}", border=1, align="R", fill=True)
        pdf.ln(6)
    pdf.ln(2)

    pdf.set_font("Helvetica", "B", 11)
    pdf.set_fill_color(26, 58, 92)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(130, 8, "TOTAL LÍQUIDO A RECEBER", border=1, fill=True)
    pdf.cell(60, 8, formatar_moeda(rescisao["total_liquido"]), border=1, align="R", fill=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(12)

    # ── Aviso prévio ─────────────────────────────────────────────────────────
    av = rescisao["aviso_previo"]
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(46, 109, 164)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 7, "AVISO PREVIO - Lei 12.506/2011", fill=True, align="C")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(8)
    pdf.set_font("Helvetica", "", 9)
    pdf.multi_cell(0, 5,
        f"Dias de aviso: {av['dias_total']} dias "
        f"(30 dias base + {av['dias_acrescimo']} dias acrescimo - "
        f"{av['anos_completos']} ano(s) completo(s))\n"
        f"Tipo: {'Indenizado' if av['tipo'] == 'indenizado' else 'Trabalhado'}\n"
        f"Valor: {formatar_moeda(av['valor_aviso'])}"
    )
    pdf.ln(6)

    # ── Assinaturas ───────────────────────────────────────────────────────────
    pdf.ln(10)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_draw_color(0, 0, 0)
    pdf.cell(90, 5, "", border="T", align="C")
    pdf.cell(10)
    pdf.cell(90, 5, "", border="T", align="C")
    pdf.ln(5)
    pdf.cell(90, 5, "Assinatura do Empregado", align="C")
    pdf.cell(10)
    pdf.cell(90, 5, "Assinatura do Empregador", align="C")
    pdf.ln(12)
    pdf.cell(0, 5,
             f"Data: ___/___/______   Local: ___________________________________",
             align="C")
    pdf.ln(8)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(120, 120, 120)
    pdf.multi_cell(0, 4,
        "* Documento de caráter informativo gerado pelo Sistema Kitagawa. "
        "Valores sujeitos a revisão por contador ou advogado trabalhista. "
        "Não dispensa homologação no sindicato da categoria para contratos acima de 1 ano.",
        align="C"
    )

    return bytes(pdf.output())



def _gerar_pdf_decimo(dados_func: dict, dec: dict) -> bytes:
    """Gera PDF do extrato de 13º salário."""

    _logo_path = _get_logo_path()

    class PDF(FPDF):  # usa FPDF direto (formato customizado)
        def header(self):
            self.set_fill_color(26, 58, 92)
            self.rect(0, 0, 210, 18, "F")
            if _logo_path:
                self.image(_logo_path, x=8, y=2, w=14, h=14)
            self.set_font("Helvetica", "B", 12)
            self.set_text_color(255, 255, 255)
            self.set_y(5)
            self.cell(0, 8, f"SISTEMA KITAGAWA - 13o SALARIO {dec['ano']}", align="C")
            self.ln(18)
            self.set_text_color(0, 0, 0)

        def footer(self):
            self.set_y(-12)
            self.set_font("Helvetica", "", 8)
            self.set_text_color(140, 140, 140)
            self.cell(0, 5,
                      f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}",
                      align="C")

    pdf = PDF(unit="mm", format="A4")
    pdf.add_page()

    def _linha(label, valor, negrito=False, destaque=False):
        pdf.set_font("Helvetica", "B" if negrito else "", 10)
        if destaque:
            pdf.set_fill_color(26, 58, 92)
            pdf.set_text_color(255, 255, 255)
        else:
            pdf.set_fill_color(240, 246, 252) if negrito else pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(0, 0, 0)
        pdf.cell(120, 7, label, border=1, fill=True)
        pdf.set_font("Helvetica", "B" if (negrito or destaque) else "", 10)
        pdf.cell(60, 7, formatar_moeda(valor), border=1, align="R", fill=True)
        pdf.set_text_color(0, 0, 0)
        pdf.ln(7)

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 7, f"Funcionário: {dados_func.get('nome', '')}", ln=True)
    pdf.cell(0, 7, f"Competencia: {dec['fracao']} meses - Ref: {dec['referencia'].strftime('%d/%m/%Y')}", ln=True)
    pdf.ln(4)

    _linha("Salário Base", dec["salario_base"])
    _linha(f"13º Bruto ({dec['fracao']} avos)", dec["valor_bruto"], negrito=True)
    pdf.ln(3)
    _linha("1a Parcela (50% do bruto proporcional - ate 30/Nov)", dec["primeira_parcela"])
    _linha("2a Parcela Bruta", dec["segunda_parcela_bruta"])
    _linha("(-) INSS sobre 2a Parcela", -dec["inss_13"])
    # ✅ FIX: linha de IRRF adicionada — antes ausente porque calcular_irrf() não existia
    if dec.get("irrf_13", 0) > 0:
        _linha("(-) IRRF sobre 2a Parcela", -dec["irrf_13"])
    _linha("2a Parcela Liquida", dec["segunda_parcela_liquida"], negrito=True)
    pdf.ln(3)
    _linha("TOTAL LIQUIDO DO 13o", dec["liquido_total"], negrito=True, destaque=True)

    return bytes(pdf.output())


# ─────────────────────────────────────────────────────────────────────────────
# EXPORTAÇÃO DRE — EXCEL CONTÁBIL
# ─────────────────────────────────────────────────────────────────────────────


