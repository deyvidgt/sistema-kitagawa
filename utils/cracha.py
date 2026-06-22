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
import streamlit as st

from utils.db import get_connection
from utils.download_utils import download_button as _dl_button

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
    FOTO_H = 30.0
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
    BC_Y  = max(_Y_APOS_CARGO + 1.0, H - 15)  # dinâmico — evita overlap com nome longo
    BC_W  = W - 6
    BC_H  = 8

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
    pdf.cell(16, 4, "< DOBRAR >", align="C")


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
    pdf.set_text_color(*cor_fundo); pdf.set_font("Helvetica","B",7)
    partes = nome.upper().split()
    if len(partes) <= 2:
        pdf.set_xy(x+1, y+52); pdf.cell(W-2, 4, _safe(" ".join(partes)), align="C"); yc = y+57
    else:
        meio = len(partes)//2
        pdf.set_xy(x+1, y+51); pdf.cell(W-2, 3.5, _safe(" ".join(partes[:meio])), align="C")
        pdf.set_xy(x+1, y+54.5); pdf.cell(W-2, 3.5, _safe(" ".join(partes[meio:])), align="C"); yc = y+59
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

    Y = _cv("Nome", nome.upper(), Y, h=9)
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

    # Verso espelhado horizontalmente (CTM mirror ao redor do centro do verso)
    cx_pt = (x_v + _W / 2.0) * 2.8346
    pdf._out("q")
    pdf._out(f"-1.0 0 0 1.0 {2.0 * cx_pt:.4f} 0 cm")
    _desenhar_verso_lote(
        pdf, x_v, y,
        nome=nome, matricula=mat, empresa=empresa,
        cpf=cpf_raw, rg=rg_raw, nasc=nasc,
        cor_fundo=cor, incluir_barcode=barcode,
        cnpj_empresa=cnpj, validade=val,
    )
    pdf._out("Q")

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
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Gerador de Crachá",
        subtitulo=(
            "Crachá padrão PVC (54 × 85,6 mm) — retrato. "
            "Frente: foto, nome, cargo, código de barras. "
            "Verso: nome, RG, CPF, instruções, código de barras. "
            "Furo tipo jacaré oval no topo."
        ),
        icone="🪪",
    )

    # ── Carrega funcionários ──────────────────────────────────────────────────
    try:
        with get_connection() as conn:
            df_f = pd.read_sql(
                """SELECT nome, funcao, equipe, matricula,
                          foto_bytes, cpf, rg, data_nascimento
                   FROM funcionarios WHERE status='Ativo'
                   ORDER BY equipe, nome""",
                conn,
            )
    except Exception as e:
        st.error(f"Erro ao carregar funcionários: {e}")
        return

    if df_f.empty:
        st.info("Nenhum funcionário ativo cadastrado.")
        return

    # ── Configurações globais ────────────────────────────────────────────────
    with st.expander("⚙️ Logo e Configurações", expanded=True):
        c1, c2, c3 = st.columns([2, 2, 3])
        with c1:
            logo_file = st.file_uploader(
                "Logo da empresa (PNG/JPG)",
                type=["png", "jpg", "jpeg"],
                key="crc_logo",
                help="Aparece no canto superior da faixa colorida.",
            )
            logo_bytes = logo_file.read() if logo_file else _logo_padrao()
            if logo_bytes:
                st.image(logo_bytes, width=80, caption="Logo")
        with c2:
            cor_hex = st.color_picker("Cor do crachá", value="#1a3a5c", key="crc_cor",
                                      help="Cor da faixa do topo e rodapé")
            _h = cor_hex.lstrip("#")
            cor_fundo_cfg: tuple = tuple(int(_h[i:i+2], 16) for i in (0, 2, 4))
            cnpj_empresa = st.text_input("CNPJ da empresa",
                                         placeholder="00.000.000/0001-00", key="crc_cnpj")
            validade_cfg = st.text_input("Válido até (MM/AAAA)",
                                         placeholder="ex: 12/2026 — opcional", key="crc_val")
        with c3:
            incluir_barcode = st.checkbox("Código de Barras", value=True, key="crc_bc")
            incluir_qr      = st.checkbox("QR Code (nome + cargo + matrícula)", value=False, key="crc_qr")
            mostrar_equipe  = st.checkbox("Mostrar Setor na frente", value=True, key="crc_show_eq")
            gerar_verso     = st.checkbox("Gerar Verso (RG, CPF, instruções)", value=True, key="crc_verso")
            if incluir_qr and not incluir_barcode:
                st.caption("QR centralizado na área inferior do crachá.")
            elif incluir_qr and incluir_barcode:
                st.caption("Barcode à esquerda, QR à direita.")
    cor_fundo = cor_fundo_cfg  # usado abaixo nas gerações

    tab_ind, tab_lote = st.tabs(["🪪 Individual", "📦 Lote por Equipe"])

    # ── INDIVIDUAL ────────────────────────────────────────────────────────────
    with tab_ind:
        c1, c2 = st.columns([3, 2])
        with c1:
            nome_sel = st.selectbox("Funcionário", df_f["nome"].tolist(),
                                    key="crc_func",
                                    label_visibility="collapsed")
        with c2:
            empresa = st.text_input("Empresa", value="Kitagawa", key="crc_empresa")

        row = df_f[df_f["nome"] == nome_sel].iloc[0]

        # Decifra CPF
        cpf_raw = _decifrar_cpf_safe(str(row.get("cpf", "") or ""))
        rg_raw  = str(row.get("rg", "")  or "")
        nasc    = str(row.get("data_nascimento", "") or "")

        # Preview
        fc1, fc2 = st.columns([1, 3])
        foto = row.get("foto_bytes")
        with fc1:
            if foto and isinstance(foto, bytes):
                try:
                    st.image(foto, width=70, caption="Foto")
                except Exception:
                    st.caption("👤")
            else:
                st.caption("👤 Sem foto")
        with fc2:
            st.caption(f"**Cargo:** {row.get('funcao') or '--'}  |  **Equipe:** {row.get('equipe') or '--'}")
            st.caption(f"**Matrícula:** {row.get('matricula') or '--'}  |  **RG:** {rg_raw or '--'}")
            st.caption(f"**CPF:** {_mascarar_cpf(cpf_raw)}  |  **Nasc.:** {_fmt_data_br(nasc) if nasc else '--'}")

        _chave = f"_crc_{nome_sel}"
        if st.button("🪪 Gerar Crachá", type="primary", key="crc_gerar",
                     use_container_width=True):
            with st.spinner("Gerando..."):
                try:
                    pdf = gerar_cracha_pdf(
                        nome=row["nome"],
                        cargo=str(row.get("funcao") or "--"),
                        equipe=str(row.get("equipe") or "--"),
                        matricula=str(row.get("matricula") or "--"),
                        empresa=empresa,
                        foto_bytes=foto if isinstance(foto, bytes) else None,
                        logo_bytes=logo_bytes,
                        cpf=cpf_raw,
                        rg=rg_raw,
                        data_nascimento=nasc,
                        cor_fundo=cor_fundo,
                        incluir_barcode=incluir_barcode,
                        incluir_qr=incluir_qr,
                        gerar_verso=gerar_verso,
                        cnpj_empresa=cnpj_empresa,
                        validade=validade_cfg,
                        mostrar_equipe=mostrar_equipe,
                    )
                    st.session_state[_chave] = pdf
                    st.success(
                        f"✅ Crachá gerado! "
                        f"{'Frente + Verso' if gerar_verso else 'Apenas Frente'} — "
                        f"Tamanho: 54×85,6mm (retrato)"
                    )
                except Exception as e:
                    st.error(f"Erro: {e}")
                    logger.exception("gerar_cracha_pdf: %s", e)

        if _chave in st.session_state:
            _dl_button(
                "⬇️ Baixar PDF do Crachá",
                data=st.session_state[_chave],
                file_name=f"cracha_{nome_sel.replace(' ', '_')}.pdf",
                mime="application/pdf",
                key="crc_dl",
                use_container_width=True,
            )

    # ── LOTE ─────────────────────────────────────────────────────────────────
    with tab_lote:
        equipes = ["Todas"] + sorted(df_f["equipe"].dropna().unique().tolist())
        c1, c2 = st.columns(2)
        equipe_sel   = c1.selectbox("Equipe", equipes, key="crc_equipe_lote")
        empresa_lote = c2.text_input("Empresa (lote)", value="Kitagawa", key="crc_emp_lote")

        df_lote = df_f if equipe_sel == "Todas" else df_f[df_f["equipe"] == equipe_sel]
        n = len(df_lote)
        paginas = max(1, -(-n // 4))
        st.info(
            f"📦 **{n} crachás** → **{paginas} página(s) A4** "
            f"(2×2 por página, com marcas de corte pontilhadas)"
        )

        _chave_lote = f"_crc_lote_{equipe_sel}"
        if st.button("📦 Gerar Lote", type="primary",
                     key="crc_lote_gerar", use_container_width=True):
            with st.spinner(f"Gerando {n} crachás..."):
                try:
                    df_l = df_lote.copy()
                    df_l["cpf"] = df_l["cpf"].apply(
                        lambda x: _decifrar_cpf_safe(str(x)) if x else ""
                    )
                    pdf_lote = gerar_cracha_lote(
                        df_l,
                        empresa=empresa_lote,
                        logo_bytes=logo_bytes,
                        incluir_barcode=incluir_barcode,
                        gerar_verso=gerar_verso,
                        cor_fundo=cor_fundo,
                        incluir_qr=incluir_qr,
                        cnpj_empresa=cnpj_empresa,
                        validade=validade_cfg,
                        mostrar_equipe=mostrar_equipe,
                    )
                    st.session_state[_chave_lote] = pdf_lote
                    st.success(f"✅ {n} crachás em {paginas} página(s) — prontos para cortar e plastificar!")
                except Exception as e:
                    st.error(f"Erro: {e}")

        if _chave_lote in st.session_state:
            _dl_button(
                f"⬇️ Baixar PDF ({n} crachás)",
                data=st.session_state[_chave_lote],
                file_name=f"crachas_{equipe_sel.replace(' ', '_')}.pdf",
                mime="application/pdf",
                key="crc_lote_dl",
                use_container_width=True,
            )

    with st.expander("💡 Dicas", expanded=False):
        st.markdown("""
**Impressão ideal:**
- Papel fotográfico fosco 200g/m² ou papel PVC
- Plastifique após imprimir (laminação a frio ou a quente)
- Use perfurador de papel de 6 mm no centro do furo marcado
- Presilha tipo jacaré encaixa no furo oval do topo

**Para código de barras real:**
```bash
pip install python-barcode Pillow
```

**Para QR Code:**
```bash
pip install qrcode[pil]
```
""")
