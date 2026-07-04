# -*- coding: utf-8 -*-
"""
utils/cracha.py
================
Gerador de crachá estilo PVC profissional — Sistema Kitagawa.

Layout seguindo o padrão brasileiro:
  FRENTE: furo jacaré oval no topo, logo, foto, nome, cargo, código de barras
  VERSO:  nome completo, RG, CPF, instruções, código de barras, empresa

Orientação: RETRATO (54 mm × 85,6 mm) — padrão ISO 7810 ID-1 vertical.

Uso:
    from utils.cracha import aba_cracha
"""
from __future__ import annotations

import io
import logging
from datetime import date
from typing import Optional

import pandas as pd

from utils.db import get_connection

logger = logging.getLogger(__name__)

# ── Dimensões ISO 7810 em retrato ─────────────────────────────────────────────
_W = 54.0    # largura  mm
_H = 85.6   # altura   mm

# ── Paleta ────────────────────────────────────────────────────────────────────
_AZUL     = (26,  58,  92)
_VERDE    = (144, 198,  85)
_BRANCO   = (255, 255, 255)
_CINZA_BG = (240, 243, 246)
_CINZA_TX = (80,  80,  80)
_CINZA_LN = (200, 200, 200)


def _safe(s: str) -> str:
    return (s or "").encode("latin-1", errors="replace").decode("latin-1")


def _mascarar_cpf(cpf: str) -> str:
    """Retorna CPF formatado XXX.XXX.XXX-XX. Retorna '--' se inválido."""
    d = "".join(c for c in (cpf or "") if c.isdigit())
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    if cpf and len(cpf) > 2:
        return "--"   # estava criptografado ou inválido
    return "--"


def _decifrar_cpf_safe(cpf_raw: str) -> str:
    """Tenta descriptografar o CPF; retorna string limpa ou vazio."""
    if not cpf_raw:
        return ""
    # Se já são 11 dígitos, não precisa descriptografar
    if cpf_raw.isdigit() and len(cpf_raw) == 11:
        return cpf_raw
    try:
        from utils.cpf_cripto import decifrar_cpf
        resultado = decifrar_cpf(cpf_raw)
        return resultado or ""
    except Exception:
        return ""


def _fmt_data_br(d: str) -> str:
    try:
        return date.fromisoformat(d[:10]).strftime("%d/%m/%Y")
    except Exception:
        return d or ""


# ─────────────────────────────────────────────────────────────────────────────
# FURO TIPO JACARÉ (oval horizontal)
# ─────────────────────────────────────────────────────────────────────────────

def _furo_jacare(pdf, cx: float, cy: float,
                 rw: float = 5.0, rh: float = 2.2) -> None:
    """Furo tipo jacaré: elipse horizontal larga, com borda e relevo."""
    # Sombra / borda externa (cinza escuro)
    pdf.set_fill_color(140, 140, 140)
    pdf.ellipse(cx - rw - 0.5, cy - rh - 0.5, (rw + 0.5) * 2, (rh + 0.5) * 2, "F")
    # Anel externo cinza claro
    pdf.set_fill_color(210, 210, 210)
    pdf.ellipse(cx - rw, cy - rh, rw * 2, rh * 2, "F")
    # Buraco branco (interior)
    pdf.set_fill_color(*_BRANCO)
    pdf.ellipse(cx - rw + 0.8, cy - rh + 0.5, (rw - 0.8) * 2, (rh - 0.5) * 2, "F")


# ─────────────────────────────────────────────────────────────────────────────
# QR CODE
# ─────────────────────────────────────────────────────────────────────────────

def _gerar_qr(texto: str) -> bytes:
    try:
        import qrcode
        qr = qrcode.QRCode(version=1,
                           error_correction=qrcode.constants.ERROR_CORRECT_M,
                           box_size=3, border=1)
        qr.add_data(texto)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO(); img.save(buf, format="PNG"); return buf.getvalue()
    except Exception:
        return b""


# ─────────────────────────────────────────────────────────────────────────────
# CÓDIGO DE BARRAS
# ─────────────────────────────────────────────────────────────────────────────

def _gerar_barcode(texto: str) -> bytes:
    try:
        import barcode
        from barcode.writer import ImageWriter
        bc = barcode.get("code128", str(texto), writer=ImageWriter())
        buf = io.BytesIO()
        bc.write(buf, options={"write_text": False, "module_width": 0.25,
                               "module_height": 8.0, "quiet_zone": 2.0})
        return buf.getvalue()
    except Exception:
        return b""


# ─────────────────────────────────────────────────────────────────────────────
# GERAÇÃO DA FRENTE DO CRACHÁ
# ─────────────────────────────────────────────────────────────────────────────

def _frente(pdf, nome: str, cargo: str, equipe: str, matricula: str,
            empresa: str, foto_bytes: Optional[bytes],
            logo_bytes: Optional[bytes], cpf: str,
            data_nascimento: str, cor_fundo: tuple,
            incluir_qr: bool, incluir_barcode: bool,
            mostrar_equipe: bool = True) -> None:

    W, H = _W, _H
    pdf.add_page()

    # ── Fundo branco total ─────────────────────────────────────────────────
    pdf.set_fill_color(*_BRANCO)
    pdf.rect(0, 0, W, H, "F")

    # ── Faixa colorida do topo (logo + empresa) ────────────────────────────
    FAIXA_H = 20.0
    pdf.set_fill_color(*cor_fundo)
    pdf.rect(0, 0, W, FAIXA_H, "F")

    # Furo tipo jacaré no topo centralizado
    _furo_jacare(pdf, W / 2, 4.5, rw=5.5, rh=2.0)

    # Logo da empresa (canto esquerdo da faixa)
    LOGO_X, LOGO_Y, LOGO_W, LOGO_H = 2, 7, 14, 10
    if logo_bytes:
        try:
            pdf.image(io.BytesIO(logo_bytes), x=LOGO_X, y=LOGO_Y,
                      w=LOGO_W, h=LOGO_H, keep_aspect_ratio=True)
        except Exception:
            logo_bytes = None
    if not logo_bytes:
        # Placeholder K
        pdf.set_fill_color(*_VERDE)
        pdf.rect(LOGO_X, LOGO_Y + 1, 12, 8, "F")
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*_BRANCO)
        pdf.set_xy(LOGO_X, LOGO_Y + 2)
        pdf.cell(12, 6, "K", align="C")

    # Nome da empresa à direita do logo
    pdf.set_text_color(*_BRANCO)
    pdf.set_font("Helvetica", "B", 7)
    pdf.set_xy(LOGO_X + LOGO_W + 1, LOGO_Y + 1)
    pdf.cell(W - LOGO_X - LOGO_W - 3, 5, _safe(empresa.upper()), align="L")

    # ── Foto do funcionário (grande, centralizada abaixo da faixa) ─────────
    FOTO_W = 26.0
    FOTO_H = 26.0
    FOTO_X = (W - FOTO_W) / 2
    FOTO_Y = FAIXA_H + 4

    pdf.set_draw_color(*_CINZA_LN)
    pdf.set_line_width(0.3)

    if foto_bytes:
        try:
            pdf.image(io.BytesIO(foto_bytes), x=FOTO_X, y=FOTO_Y,
                      w=FOTO_W, h=FOTO_H)
            pdf.rect(FOTO_X, FOTO_Y, FOTO_W, FOTO_H)  # borda
        except Exception:
            foto_bytes = None

    if not foto_bytes:
        pdf.set_fill_color(*_CINZA_BG)
        pdf.rect(FOTO_X, FOTO_Y, FOTO_W, FOTO_H, "FD")
        # Silhueta simples
        pdf.set_fill_color(180, 185, 195)
        pdf.ellipse(FOTO_X + 9, FOTO_Y + 4, 8, 8, "F")      # cabeça
        pdf.rect(FOTO_X + 5, FOTO_Y + 13, 16, 12, "F")       # corpo

    # ── Nome do funcionário ────────────────────────────────────────────────
    Y_NOME = FOTO_Y + FOTO_H + 4

    # Nome em azul, negrito, centralizado
    pdf.set_text_color(*cor_fundo)
    pdf.set_font("Helvetica", "B", 9)
    partes = nome.upper().split()
    # Quebra em no máx. 2 linhas
    if len(partes) <= 2:
        pdf.set_xy(1, Y_NOME)
        pdf.cell(W - 2, 5, _safe(" ".join(partes)), align="C")
        Y_CARGO = Y_NOME + 5
    else:
        meio = len(partes) // 2
        l1 = " ".join(partes[:meio])
        l2 = " ".join(partes[meio:])
        pdf.set_xy(1, Y_NOME)
        pdf.cell(W - 2, 4, _safe(l1), align="C")
        pdf.set_xy(1, Y_NOME + 4)
        pdf.cell(W - 2, 4, _safe(l2), align="C")
        Y_CARGO = Y_NOME + 9

    # ── Cargo (fundo verde, texto escuro) ─────────────────────────────────
    pdf.set_fill_color(*_VERDE)
    pdf.set_text_color(30, 30, 30)
    pdf.set_font("Helvetica", "B", 7)
    pdf.rect(2, Y_CARGO + 1, W - 4, 6, "F")
    pdf.set_xy(2, Y_CARGO + 1)
    pdf.cell(W - 4, 6, _safe(cargo.upper()), align="C")

    # ── Equipe / Setor abaixo do cargo ────────────────────────────────────
    _Y_APOS_CARGO = Y_CARGO + 8   # cargo pill: rect em Y_CARGO+1, h=6 → fim em Y_CARGO+7
    if mostrar_equipe and equipe and equipe.strip() not in ("", "--"):
        pdf.set_font("Helvetica", "", 5.0)
        pdf.set_text_color(*_CINZA_TX)
        pdf.set_xy(1, _Y_APOS_CARGO)
        pdf.cell(W - 2, 3.5, _safe(f"Setor: {equipe}"), align="C")
        _Y_APOS_CARGO += 4.0

    # ── Código de barras / QR na base ────────────────────────────────────
    BC_W  = W - 6
    BC_H  = 8
    # Ancorado à base (H-18), desce se o conteúdo for alto (nome longo em 2 linhas),
    # mas nunca passa do cartão: teto garante barcode + matrícula dentro da borda.
    BC_Y  = min(max(_Y_APOS_CARGO + 1.0, H - 18), H - BC_H - 4.0)

    if incluir_barcode and incluir_qr and matricula:
        bc_bytes = _gerar_barcode(matricula)
        qr_bytes = _gerar_qr(f"{nome}|{cargo}|{equipe}|{matricula}")
        if bc_bytes:
            try:
                pdf.image(io.BytesIO(bc_bytes), x=3, y=BC_Y, w=BC_W - 12, h=BC_H)
            except Exception:
                bc_bytes = b""
        if qr_bytes:
            try:
                _qr_y = min(BC_Y - 1.5, H - 11.5)
                pdf.image(io.BytesIO(qr_bytes), x=W - 12, y=_qr_y, w=10, h=10)
            except Exception:
                pass
    elif incluir_barcode and matricula:
        bc_bytes = _gerar_barcode(matricula)
        if bc_bytes:
            try:
                pdf.image(io.BytesIO(bc_bytes), x=3, y=BC_Y, w=BC_W, h=BC_H)
            except Exception:
                bc_bytes = b""
        if not bc_bytes:
            pdf.set_fill_color(230, 230, 230)
            pdf.rect(3, BC_Y, BC_W, BC_H, "F")
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_text_color(40, 40, 40)
            pdf.set_xy(3, BC_Y + 2)
            pdf.cell(BC_W, 5, _safe(f"#{matricula}"), align="C")
    elif incluir_qr:
        qr_bytes = _gerar_qr(f"{nome}|{cargo}|{equipe}|{matricula}")
        if qr_bytes:
            try:
                _qr_y = min(BC_Y - 3, H - 15)
                pdf.image(io.BytesIO(qr_bytes), x=(W - 12) / 2, y=_qr_y, w=12, h=12)
            except Exception:
                pass
    else:
        pdf.set_font("Helvetica", "", 5)
        pdf.set_text_color(*_CINZA_TX)
        pdf.set_xy(1, BC_Y + 2)
        pdf.cell(W - 2, 3, _safe(f"Emitido: {date.today().strftime('%d/%m/%Y')}"), align="C")

    # Número da matrícula abaixo do barcode
    pdf.set_font("Helvetica", "", 5.5)
    pdf.set_text_color(*_CINZA_TX)
    pdf.set_xy(1, BC_Y + BC_H + 0.5)
    pdf.cell(W - 2, 3, _safe(matricula), align="C")

    # Linha decorativa no topo da área de dados
    pdf.set_fill_color(*_VERDE)
    pdf.rect(0, FAIXA_H, W, 1.0, "F")


# ─────────────────────────────────────────────────────────────────────────────
# GERAÇÃO DO VERSO DO CRACHÁ
# ─────────────────────────────────────────────────────────────────────────────

def _verso(pdf, nome: str, matricula: str, empresa: str,
           cpf: str, rg: str, data_nascimento: str,
           cor_fundo: tuple, incluir_barcode: bool,
           cnpj_empresa: str = "", validade: str = "") -> None:

    W, H = _W, _H
    pdf.add_page()

    # Fundo branco
    pdf.set_fill_color(*_BRANCO)
    pdf.rect(0, 0, W, H, "F")

    # Faixa superior (mesma cor do fundo)
    pdf.set_fill_color(*cor_fundo)
    pdf.rect(0, 0, W, 10, "F")

    # Furo jacaré no verso também
    _furo_jacare(pdf, W / 2, 4.5, rw=5.5, rh=2.0)

    Y = 13

    def _campo(label: str, valor: str, y_ref: float, h: float = 12) -> float:
        """Desenha um campo com label e valor em box arredondado."""
        # Label
        pdf.set_font("Helvetica", "", 5.5)
        pdf.set_text_color(*_CINZA_TX)
        pdf.set_xy(3, y_ref)
        pdf.cell(W - 6, 4, _safe(label), align="L")
        # Box
        pdf.set_draw_color(*_CINZA_LN)
        pdf.set_line_width(0.3)
        pdf.rect(3, y_ref + 3.5, W - 6, h, "D")
        # Valor
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_text_color(20, 20, 20)
        pdf.set_xy(3, y_ref + 3.5)
        pdf.cell(W - 6, h, _safe(valor), align="C")
        return y_ref + 3.5 + h + 2.5

    # Nome completo
    Y = _campo("Nome", nome.upper(), Y, h=10)

    # RG
    Y = _campo("RG", rg or "--", Y, h=8)

    # CPF
    Y = _campo("CPF", _mascarar_cpf(cpf) if cpf else "--", Y, h=8)

    # Nascimento (se houver)
    if data_nascimento:
        Y = _campo("Data de Nascimento", _fmt_data_br(data_nascimento), Y, h=8)

    # Validade (se informada)
    if validade:
        Y = _campo("Valido ate", validade, Y, h=7)

    # Instruções
    Y += 1
    pdf.set_fill_color(252, 248, 240)
    pdf.rect(3, Y, W - 6, 18, "FD")
    pdf.set_font("Helvetica", "I", 5.5)
    pdf.set_text_color(100, 80, 40)
    instrucoes = (
        "Este cracha e de uso pessoal.\n"
        "E obrigatorio o uso durante a sua\n"
        "permanencia na empresa.\n"
        "Em caso de perda ou extravio\n"
        "comunique imediatamente ao RH."
    )
    pdf.set_xy(4, Y + 2)
    pdf.multi_cell(W - 8, 3.5, instrucoes, align="C")
    Y += 20

    # Rodapé com empresa + CNPJ (se disponível)
    _footer_h = 9 if cnpj_empresa else 7
    pdf.set_fill_color(*cor_fundo)
    pdf.set_text_color(*_BRANCO)
    pdf.rect(0, Y, W, _footer_h, "F")
    pdf.set_font("Helvetica", "B", 6)
    pdf.set_xy(1, Y + (0.5 if cnpj_empresa else 1))
    pdf.cell(W - 2, 3.5, _safe(empresa.upper()), align="C")
    if cnpj_empresa:
        pdf.set_font("Helvetica", "", 5)
        pdf.set_xy(1, Y + 4.5)
        pdf.cell(W - 2, 3, _safe(f"CNPJ: {cnpj_empresa}"), align="C")
    Y += _footer_h + 1

    # Código de barras no verso
    if incluir_barcode and matricula:
        bc_bytes = _gerar_barcode(matricula)
        BC_H = 10
        if bc_bytes:
            try:
                pdf.image(io.BytesIO(bc_bytes), x=3, y=Y, w=W - 6, h=BC_H)
                pdf.set_font("Helvetica", "", 5)
                pdf.set_text_color(*_CINZA_TX)
                pdf.set_xy(1, Y + BC_H + 0.5)
                pdf.cell(W - 2, 3, _safe(matricula), align="C")
            except Exception:
                pass
        else:
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(40, 40, 40)
            pdf.set_xy(1, Y + 2)
            pdf.cell(W - 2, 6, _safe(f"Mat.: {matricula}"), align="C")


# ─────────────────────────────────────────────────────────────────────────────
# FUNÇÃO PÚBLICA — CRACHÁ COMPLETO (FRENTE + VERSO)
# ─────────────────────────────────────────────────────────────────────────────

def gerar_cracha_pdf(
    nome: str,
    cargo: str,
    equipe: str,
    matricula: str,
    empresa: str = "Kitagawa",
    foto_bytes: Optional[bytes] = None,
    logo_bytes: Optional[bytes] = None,
    cpf: str = "",
    rg: str = "",
    data_nascimento: str = "",
    cor_fundo: tuple = _AZUL,
    incluir_qr: bool = False,
    incluir_barcode: bool = True,
    gerar_verso: bool = True,
    cnpj_empresa: str = "",
    validade: str = "",
    mostrar_equipe: bool = True,
) -> bytes:
    """Gera crachá em PDF (retrato 54×85,6mm) com frente e verso opcionais."""
    from fpdf import FPDF

    pdf = FPDF(orientation="P", unit="mm", format=(_W, _H))
    pdf.set_auto_page_break(False)

    _frente(pdf, nome, cargo, equipe, matricula, empresa,
            foto_bytes, logo_bytes, cpf, data_nascimento,
            cor_fundo, incluir_qr, incluir_barcode, mostrar_equipe)

    if gerar_verso:
        _verso(pdf, nome, matricula, empresa, cpf, rg,
               data_nascimento, cor_fundo, incluir_barcode,
               cnpj_empresa, validade)

    return bytes(pdf.output())


# ─────────────────────────────────────────────────────────────────────────────
# LOTE — FRENTE + VERSO LADO A LADO (dobrar, furar, plastificar)
# ─────────────────────────────────────────────────────────────────────────────
#
#   ┌──────────┐  ◀dobrar▶  ║espelho║
#   │  FRENTE  │  - - - - - │ VERSO │
#   └──────────┘            └───────┘
#
# 2 pares por página A4. Imprimir → dobrar → furar → plastificar.
# ─────────────────────────────────────────────────────────────────────────────

_GAP_DOBRA = 8.0
_X_FRENTE  = (210.0 - (_W * 2 + _GAP_DOBRA)) / 2.0   # ~42mm
_Y_LINHA1  = 18.0
_Y_LINHA2  = _Y_LINHA1 + _H + 22.0


def _linha_dobra(pdf, y: float) -> None:
    x = _X_FRENTE + _W + _GAP_DOBRA / 2.0
    pdf.set_draw_color(120, 120, 120)
    pdf.set_line_width(0.2)
    pdf.dashed_line(x, y - 4, x, y + _H + 4, 2.0, 2.0)
    pdf.set_font("Helvetica", "", 5)
    pdf.set_text_color(120, 120, 120)
    pdf.set_xy(x - 8, y - 7)
    pdf.cell(16, 4, "< CORTAR >", align="C")


def _marca_corte_par(pdf, y: float) -> None:
    x = _X_FRENTE
    W2 = _W * 2 + _GAP_DOBRA
    pdf.set_draw_color(190, 190, 190)
    pdf.set_line_width(0.15)
    for yy in [y, y + _H]:
        pdf.dashed_line(x - 5, yy, x - 1, yy, 1.5, 1.5)
        pdf.dashed_line(x + W2 + 1, yy, x + W2 + 5, yy, 1.5, 1.5)
    for xx in [x, x + W2]:
        pdf.dashed_line(xx, y - 5, xx, y - 1, 1.5, 1.5)
        pdf.dashed_line(xx, y + _H + 1, xx, y + _H + 5, 1.5, 1.5)




def _nome_em_linhas(nome: str) -> list:
    """1 linha se o nome tem <=2 palavras; senão parte em 2 linhas balanceadas."""
    partes = nome.upper().split()
    if len(partes) <= 2:
        return [" ".join(partes)]
    meio = len(partes) // 2
    return [" ".join(partes[:meio]), " ".join(partes[meio:])]


def _fit_size(pdf, linhas: list, max_w: float, style: str,
              size_ini: float, size_min: float) -> float:
    """Maior corpo de fonte (<=size_ini) em que TODAS as linhas cabem em max_w."""
    s = size_ini
    while s > size_min:
        pdf.set_font("Helvetica", style, s)
        if all(pdf.get_string_width(_safe(l)) <= max_w for l in linhas):
            return s
        s -= 0.25
    return size_min


def _desenhar_frente_lote(pdf, x: float, y: float, nome: str, cargo: str,
                          equipe: str, matricula: str, empresa: str,
                          foto_bytes, logo_bytes, cpf: str, rg: str,
                          nasc: str, cor_fundo: tuple,
                          incluir_barcode: bool,
                          incluir_qr: bool = False,
                          mostrar_equipe: bool = True) -> None:
    """Frente de um crachá em posição (x,y) absoluta no PDF A4."""
    W, H = _W, _H
    pdf.set_fill_color(*_BRANCO); pdf.rect(x, y, W, H, "F")
    pdf.set_fill_color(*cor_fundo); pdf.rect(x, y, W, 20, "F")
    pdf.set_fill_color(*_VERDE); pdf.rect(x, y + 20, W, 0.8, "F")
    _furo_jacare(pdf, x + W / 2, y + 4.5, rw=5.5, rh=2.0)
    if logo_bytes:
        try: pdf.image(io.BytesIO(logo_bytes), x=x+2, y=y+7, w=13, h=9, keep_aspect_ratio=True)
        except Exception: logo_bytes = None
    if not logo_bytes:
        pdf.set_fill_color(*_VERDE); pdf.rect(x+2, y+8, 10, 7, "F")
        pdf.set_font("Helvetica","B",8); pdf.set_text_color(*_BRANCO)
        pdf.set_xy(x+2, y+9); pdf.cell(10, 5, "K", align="C")
    pdf.set_font("Helvetica","B",5.5); pdf.set_text_color(*_BRANCO)
    pdf.set_xy(x+16, y+10); pdf.cell(W-18, 4, _safe(empresa[:18].upper()), align="L")
    FX = x + (W-22)/2; FY = y + 23
    foto_ok = False
    if foto_bytes and isinstance(foto_bytes, bytes):
        try:
            pdf.image(io.BytesIO(foto_bytes), x=FX, y=FY, w=22, h=26)
            pdf.set_draw_color(*_CINZA_LN); pdf.set_line_width(0.2)
            pdf.rect(FX, FY, 22, 26); foto_ok = True
        except Exception as _ep:
            logger.warning("cracha: falha ao renderizar foto no PDF: %s", _ep)
    if not foto_ok:
        pdf.set_fill_color(*_CINZA_BG); pdf.rect(FX, FY, 22, 26, "FD")
        pdf.set_fill_color(180,185,195)
        pdf.ellipse(FX+7, FY+3.5, 8, 8, "F"); pdf.rect(FX+4, FY+12, 14, 10, "F")
    pdf.set_text_color(*cor_fundo)
    lnome = _nome_em_linhas(nome)
    snome = _fit_size(pdf, lnome, W-2, "B", 7.0, 4.0)  # encolhe até caber nomes grandes
    pdf.set_font("Helvetica","B",snome)
    if len(lnome) == 1:
        pdf.set_xy(x+1, y+52); pdf.cell(W-2, 4, _safe(lnome[0]), align="C"); yc = y+57
    else:
        pdf.set_xy(x+1, y+51); pdf.cell(W-2, 3.5, _safe(lnome[0]), align="C")
        pdf.set_xy(x+1, y+54.5); pdf.cell(W-2, 3.5, _safe(lnome[1]), align="C"); yc = y+59
    pdf.set_fill_color(*_VERDE); pdf.set_text_color(30,30,30)
    pdf.set_font("Helvetica","B",5.5); pdf.rect(x+2, yc, W-4, 5, "F")
    pdf.set_xy(x+2, yc); pdf.cell(W-4, 5, _safe(cargo[:26].upper()), align="C")
    # Equipe / setor abaixo do cargo
    _yac = yc + 5.5
    if mostrar_equipe and equipe and equipe.strip() not in ("", "--"):
        pdf.set_font("Helvetica","",4.5); pdf.set_text_color(*_CINZA_TX)
        pdf.set_xy(x+1, _yac); pdf.cell(W-2, 3, _safe(f"Setor: {equipe[:22]}"), align="C")
        _yac += 3.5
    BY = max(_yac + 0.5, y + H - 14)
    if incluir_barcode and incluir_qr and matricula:
        bc_bytes = _gerar_barcode(matricula)
        qr_bytes = _gerar_qr(f"{nome}|{cargo}|{equipe}|{matricula}")
        if bc_bytes:
            try: pdf.image(io.BytesIO(bc_bytes), x=x+3, y=BY, w=W-18, h=7)
            except Exception: bc_bytes = b""
        if qr_bytes:
            try: pdf.image(io.BytesIO(qr_bytes), x=x+W-13, y=BY-1.5, w=10, h=10)
            except Exception: pass
    elif incluir_barcode and matricula:
        bc_bytes = _gerar_barcode(matricula)
        if bc_bytes:
            try: pdf.image(io.BytesIO(bc_bytes), x=x+3, y=BY, w=W-6, h=8)
            except Exception: bc_bytes = b""
        if not bc_bytes:
            pdf.set_fill_color(220,220,220); pdf.rect(x+3, BY, W-6, 8, "F")
            pdf.set_font("Helvetica","B",6); pdf.set_text_color(40,40,40)
            pdf.set_xy(x+3, BY+2); pdf.cell(W-6, 4, _safe(f"#{matricula}"), align="C")
    elif incluir_qr:
        qr_bytes = _gerar_qr(f"{nome}|{cargo}|{equipe}|{matricula}")
        if qr_bytes:
            try: pdf.image(io.BytesIO(qr_bytes), x=x+(W-12)/2, y=BY-1, w=12, h=12)
            except Exception: pass
    pdf.set_font("Helvetica","",4.5); pdf.set_text_color(*_CINZA_TX)
    pdf.set_xy(x+1, y+H-4.5); pdf.cell(W-2, 3, _safe(matricula), align="C")


def _desenhar_verso_lote(pdf, x: float, y: float, nome: str, matricula: str,
                         empresa: str, cpf: str, rg: str, nasc: str,
                         cor_fundo: tuple, incluir_barcode: bool,
                         cnpj_empresa: str = "", validade: str = "") -> None:
    """Verso de um crachá em posição (x,y) absoluta no PDF A4."""
    W, H = _W, _H
    pdf.set_fill_color(*_BRANCO); pdf.rect(x, y, W, H, "F")
    pdf.set_fill_color(*cor_fundo); pdf.rect(x, y, W, 10, "F")
    _furo_jacare(pdf, x + W/2, y+4.5, rw=5.5, rh=2.0)
    Y = y + 13

    def _cv(label, valor, y_ref, h=7):
        pdf.set_font("Helvetica","",5); pdf.set_text_color(*_CINZA_TX)
        pdf.set_xy(x+3, y_ref); pdf.cell(W-6, 3.5, _safe(label), align="L")
        pdf.set_draw_color(*_CINZA_LN); pdf.set_line_width(0.25)
        pdf.rect(x+3, y_ref+3.2, W-6, h, "D")
        pdf.set_font("Helvetica","B",7); pdf.set_text_color(20,20,20)
        pdf.set_xy(x+3, y_ref+3.2); pdf.cell(W-6, h, _safe(valor or "--"), align="C")
        return y_ref + 3.2 + h + 2

    # Nome — encolhe e quebra em 2 linhas para caber nomes grandes na caixa
    _lnome = _nome_em_linhas(nome)
    _snome = _fit_size(pdf, _lnome, W-8, "B", 7.0, 4.0)
    pdf.set_font("Helvetica","",5); pdf.set_text_color(*_CINZA_TX)
    pdf.set_xy(x+3, Y); pdf.cell(W-6, 3.5, "Nome", align="L")
    pdf.set_draw_color(*_CINZA_LN); pdf.set_line_width(0.25)
    pdf.rect(x+3, Y+3.2, W-6, 9, "D")
    pdf.set_font("Helvetica","B",_snome); pdf.set_text_color(20,20,20)
    if len(_lnome) == 1:
        pdf.set_xy(x+3, Y+3.2); pdf.cell(W-6, 9, _safe(_lnome[0]), align="C")
    else:
        _lh = _snome * 0.45
        _y0 = Y + 3.2 + (9 - 2*_lh) / 2
        pdf.set_xy(x+3, _y0);      pdf.cell(W-6, _lh, _safe(_lnome[0]), align="C")
        pdf.set_xy(x+3, _y0+_lh);  pdf.cell(W-6, _lh, _safe(_lnome[1]), align="C")
    Y = Y + 3.2 + 9 + 2
    Y = _cv("RG", rg or "--", Y)
    Y = _cv("CPF", _mascarar_cpf(cpf) if cpf else "--", Y)
    if nasc: Y = _cv("Data de Nascimento", _fmt_data_br(nasc), Y)
    if validade: Y = _cv("Valido ate", validade, Y, h=6)
    Y += 1
    pdf.set_fill_color(252,248,240); pdf.rect(x+3, Y, W-6, 14, "FD")
    pdf.set_font("Helvetica","I",4.8); pdf.set_text_color(100,80,40)
    pdf.set_xy(x+4, Y+1.5)
    pdf.multi_cell(W-8, 2.8, (
        "Este cracha e de uso pessoal.\n"
        "E obrigatorio o uso durante a sua\n"
        "permanencia na empresa.\n"
        "Em caso de perda ou extravio\n"
        "comunique ao RH imediatamente."
    ), align="C")
    Y += 16
    _rf_h = min(9 if cnpj_empresa else 6, y + H - Y - 14)
    if _rf_h > 2:
        pdf.set_fill_color(*cor_fundo); pdf.set_text_color(*_BRANCO)
        pdf.rect(x, Y, W, _rf_h, "F")
        pdf.set_font("Helvetica","B",5.5)
        pdf.set_xy(x+1, Y + (0.5 if cnpj_empresa else 1))
        pdf.cell(W-2, 3.5, _safe(empresa.upper()), align="C")
        if cnpj_empresa:
            pdf.set_font("Helvetica","",4.5)
            pdf.set_xy(x+1, Y + 4.5)
            pdf.cell(W-2, 3, _safe(f"CNPJ: {cnpj_empresa}"), align="C")
        Y += _rf_h + 1
    if incluir_barcode and matricula and Y+9 < y+H:
        bc_bytes = _gerar_barcode(matricula)
        if bc_bytes:
            try: pdf.image(io.BytesIO(bc_bytes), x=x+3, y=Y, w=W-6, h=8)
            except Exception: bc_bytes = b""
        if not bc_bytes:
            pdf.set_fill_color(220,220,220); pdf.rect(x+3, Y, W-6, 8, "F")
            pdf.set_font("Helvetica","B",6); pdf.set_text_color(40,40,40)
            pdf.set_xy(x+3, Y+2); pdf.cell(W-6, 4, _safe(matricula), align="C")
        pdf.set_font("Helvetica","",4.5); pdf.set_text_color(*_CINZA_TX)
        pdf.set_xy(x+1, Y+8.5); pdf.cell(W-2, 3, _safe(matricula), align="C")

def _par_cracha(pdf, y: float, row) -> None:
    """Desenha um par frente+verso numa linha do A4."""
    x_f = _X_FRENTE
    x_v = _X_FRENTE + _W + _GAP_DOBRA

    cpf_raw      = _decifrar_cpf_safe(str(row.get("cpf", "") or ""))
    rg_raw       = str(row.get("rg", "") or "")
    nasc         = str(row.get("data_nascimento", "") or "")
    foto         = row.get("foto_bytes")
    nome         = str(row.get("nome", "Funcionário"))
    cargo        = str(row.get("funcao") or "--")
    equipe       = str(row.get("equipe") or "--")
    mat          = str(row.get("matricula") or "--")
    empresa      = str(row.get("_empresa", "Kitagawa"))
    cor          = row.get("_cor_fundo", _AZUL)
    barcode      = row.get("_barcode", True)
    logo         = row.get("_logo_bytes")
    incl_qr      = row.get("_incl_qr", False)
    mostrar_eq   = row.get("_mostrar_equipe", True)
    cnpj         = str(row.get("_cnpj", "") or "")
    val          = str(row.get("_validade", "") or "")

    # Frente (normal)
    _desenhar_frente_lote(
        pdf, x_f, y,
        nome=nome, cargo=cargo, equipe=equipe, matricula=mat,
        empresa=empresa,
        foto_bytes=foto if isinstance(foto, bytes) else None,
        logo_bytes=logo if isinstance(logo, bytes) else None,
        cpf=cpf_raw, rg=rg_raw, nasc=nasc,
        cor_fundo=cor, incluir_barcode=barcode,
        incluir_qr=incl_qr, mostrar_equipe=mostrar_eq,
    )

    # Verso na orientação normal — montagem sem dobra (corta e cola as costas)
    _desenhar_verso_lote(
        pdf, x_v, y,
        nome=nome, matricula=mat, empresa=empresa,
        cpf=cpf_raw, rg=rg_raw, nasc=nasc,
        cor_fundo=cor, incluir_barcode=barcode,
        cnpj_empresa=cnpj, validade=val,
    )

    _linha_dobra(pdf, y)
    _marca_corte_par(pdf, y)


def gerar_cracha_lote(
    df_funcs: pd.DataFrame,
    empresa: str = "Kitagawa",
    logo_bytes: Optional[bytes] = None,
    incluir_barcode: bool = True,
    gerar_verso: bool = True,
    cor_fundo: tuple = _AZUL,
    incluir_qr: bool = False,
    cnpj_empresa: str = "",
    validade: str = "",
    mostrar_equipe: bool = True,
) -> bytes:
    """Gera PDF A4 com frente+verso lado a lado para dobrar e plastificar.

    Layout: 2 pares por página A4.
    Imprimir → dobrar na linha tracejada → furar → plastificar.
    Sem impressão dupla face.
    """
    from fpdf import FPDF

    # Injeta metadados de configuração em cada linha do df
    df = df_funcs.copy()
    df["_empresa"]        = empresa
    df["_barcode"]        = incluir_barcode
    df["_cor_fundo"]      = [cor_fundo] * len(df)
    df["_logo_bytes"]     = [logo_bytes] * len(df)
    df["_incl_qr"]        = incluir_qr
    df["_mostrar_equipe"] = mostrar_equipe
    df["_cnpj"]           = cnpj_empresa
    df["_validade"]       = validade

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(False)

    rows = list(df.iterrows())
    grupos = [rows[i:i+2] for i in range(0, max(len(rows), 1), 2)]

    for grupo in grupos:
        pdf.add_page()
        for idx, (_, row) in enumerate(grupo):
            y = _Y_LINHA1 if idx == 0 else _Y_LINHA2
            if gerar_verso:
                _par_cracha(pdf, y, row)
            else:
                # Só frente, centralizada
                cpf_raw = _decifrar_cpf_safe(str(row.get("cpf", "") or ""))
                _desenhar_frente_lote(
                    pdf, _X_FRENTE, y,
                    nome=str(row.get("nome", "Func.")),
                    cargo=str(row.get("funcao") or "--"),
                    equipe=str(row.get("equipe") or "--"),
                    matricula=str(row.get("matricula") or "--"),
                    empresa=empresa,
                    foto_bytes=row.get("foto_bytes") if isinstance(row.get("foto_bytes"), bytes) else None,
                    logo_bytes=logo_bytes if isinstance(logo_bytes, bytes) else None,
                    cpf=cpf_raw, rg=str(row.get("rg","") or ""),
                    nasc=str(row.get("data_nascimento","") or ""),
                    cor_fundo=cor_fundo, incluir_barcode=incluir_barcode,
                    incluir_qr=incluir_qr, mostrar_equipe=mostrar_equipe,
                )
                _marca_corte_par(pdf, y)

    if not rows:
        pdf.add_page()

    return bytes(pdf.output())

# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def _logo_padrao() -> Optional[bytes]:
    import os, sys
    pastas = [
        os.path.dirname(os.path.abspath(__file__)),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."),
    ]
    if getattr(sys, "frozen", False):
        pastas.insert(0, os.path.dirname(sys.executable))
    for p in pastas:
        arq = os.path.join(p, "logo.png")
        if os.path.isfile(arq):
            try:
                return open(arq, "rb").read()
            except Exception:
                pass
    return None



def aba_cracha() -> None:
    """Facade — implementação em utils/cracha_ui.py."""
    try:
        from utils.cracha_ui import aba_cracha as _fn
    except ImportError:
        from cracha_ui import aba_cracha as _fn
    _fn()
