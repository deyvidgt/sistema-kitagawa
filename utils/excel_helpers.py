# -*- coding: utf-8 -*-
"""
excel_helpers.py — Utilitários compartilhados para geração de Excel
====================================================================
Sistema Kitagawa v2026.5
Helpers de formatação de célula, queries de dados e utilidades.
"""
from __future__ import annotations
import calendar
import logging
from datetime import date, datetime, time
from typing import Any, Optional

import pandas as pd

logger = logging.getLogger(__name__)

# Import de get_connection com fallback para estrutura real (utils/) e plana (raiz)
try:
    from utils.db import get_connection
except ImportError:
    try:
        from db import get_connection
    except ImportError:
        get_connection = None  # type: ignore

try:
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    _OPENPYXL_OK = True
except ImportError:
    Font = PatternFill = Alignment = Border = Side = get_column_letter = None  # type: ignore
    _OPENPYXL_OK = False

# ── Paleta de cores (hex sem #) ───────────────────────────────────────────────
COR_CABECALHO     = "1F4E79"   # azul escuro (cabeçalho principal Kitagawa)
COR_HEADER        = "1F4E79"   # alias de COR_CABECALHO
COR_SUBHEADER     = "2E75B6"   # azul médio (subcabeçalho)
COR_EQUIPE        = "D6E4F0"   # azul muito claro (agrupador de equipe)
COR_TOTAL         = "1F4E79"   # azul escuro (linha de total)
COR_LINHAS_PAR    = "EBF3FB"   # zebra clara
COR_LINHAS_IMPAR  = "FFFFFF"   # branco
COR_ALERTA        = "FCE4D6"   # laranja claro (horas extras altas)
COR_FERIAS        = "E2EFDA"   # verde claro (dias de férias)
COR_TEXTO_BRANCO  = "FFFFFF"
COR_TEXTO_ESCURO  = "1A1A1A"
COR_TEXTO_TOTAL   = "FFFFFF"
COR_BORDA         = "BFBFBF"

LIMITE_EXTRAS_ALERTA = 40.0   # horas extras acima deste valor → cor de alerta


def _fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_color)


def _font(bold=False, color=COR_TEXTO_ESCURO, size=10, name="Arial") -> Font:
    return Font(bold=bold, color=color, size=size, name=name)


def _border_thin() -> Border:
    s = Side(style="thin", color=COR_BORDA)
    return Border(left=s, right=s, top=s, bottom=s)


def _border_medium() -> Border:
    m = Side(style="medium", color=COR_CABECALHO)
    return Border(left=m, right=m, top=m, bottom=m)


def _alinhar(horizontal="left", vertical="center", wrap=False) -> Alignment:
    return Alignment(horizontal=horizontal, vertical=vertical, wrap_text=wrap)


def _moeda_fmt(ws, cell):
    """Aplica formato de moeda BR à célula."""
    cell.number_format = '#,##0.00'


def _aplicar_cabecalho(ws, linha: int, colunas: list[str],
                        fill_hex=COR_CABECALHO, font_size=10):
    """Escreve e formata uma linha de cabeçalho."""
    for col_idx, texto in enumerate(colunas, start=1):
        cel = ws.cell(row=linha, column=col_idx, value=texto)
        cel.fill = _fill(fill_hex)
        cel.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=font_size)
        cel.alignment = _alinhar("center")
        cel.border = _border_thin()


def inserir_logo(ws, anchor: str = "A1", size: int = 36) -> bool:
    """Insere o logo Kitagawa (logo.png) ancorado numa célula da planilha.

    Reusa o localizador robusto de pdf_base.get_logo_path(). Silencioso e
    tolerante — retorna False se o logo não existir ou a lib de imagem faltar.
    Ideal ancorar em "A1" de abas com linha de título alta (>=36px).
    """
    try:
        from openpyxl.drawing.image import Image as _XLImage
    except Exception:
        return False
    try:
        from utils.pdf_base import get_logo_path
    except ImportError:
        try:
            from pdf_base import get_logo_path
        except ImportError:
            get_logo_path = None  # type: ignore
    path = get_logo_path() if get_logo_path else None
    if not path:
        return False
    try:
        img = _XLImage(path)
        img.width = size
        img.height = size
        ws.add_image(img, anchor)
        return True
    except Exception as e:
        logger.debug("inserir_logo: falha ao inserir — %s", e)
        return False


def banner_logo_topo(ws, titulo: str, ncols: int,
                     cor_hex: str = COR_CABECALHO) -> None:
    """Insere uma faixa de título (com logo Kitagawa) no topo de uma aba já
    preenchida por df.to_excel (cabeçalho na linha 1). Empurra os dados uma
    linha para baixo — use só em planilhas de leitura, não em modelos de import.
    """
    try:
        from openpyxl.utils import get_column_letter as _gcl
    except Exception:
        return
    n = max(int(ncols), 1)
    ws.insert_rows(1)
    ws.merge_cells(f"A1:{_gcl(n)}1")
    c = ws["A1"]
    c.value = titulo
    c.fill = _fill(cor_hex)
    c.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=12)
    c.alignment = _alinhar("center")
    ws.row_dimensions[1].height = 26
    inserir_logo(ws, "A1", size=22)


def _autofit(ws, min_width=8, max_width=40):
    """Ajusta largura de colunas aproximadamente."""
    for col_cells in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            try:
                v = str(cell.value) if cell.value is not None else ""
                max_len = max(max_len, len(v))
            except Exception:
                pass
        ws.column_dimensions[col_letter].width = max(min_width, min(max_len + 2, max_width))


# ─────────────────────────────────────────────────────────────────────────────
# BUSCA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _buscar_funcionarios_ativos() -> pd.DataFrame:
    """Retorna todos os funcionários ativos com dados básicos."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """
                SELECT id, nome, funcao, equipe, turno, tipo_escala,
                       salario_base, data_admissao, matricula
                FROM funcionarios
                WHERE TRIM(UPPER(COALESCE(status, ''))) NOT IN ('DEMITIDO', 'INATIVO', 'DEMISSÃO')
                ORDER BY equipe, nome
                """,
                conn,
            )
    except Exception as e:
        logger.error("_buscar_funcionarios_ativos: %s", e)
        raise ValueError(f"Erro ao buscar funcionários: {e}") from e


def _buscar_registros_mes(mes: int, ano: int) -> pd.DataFrame:
    """Retorna todos os registros de ponto do mês para todos os funcionários."""
    filtro = f"{ano}-{mes:02d}"
    try:
        with get_connection() as conn:
            # ✅ FIX: detecta dinamicamente se a coluna é 'nome' ou 'nome_funcionario'
            # e normaliza para 'nome' no resultado — _calcular_resumo_funcionario
            # espera sempre a coluna 'nome'.
            _cols = [r[1] for r in conn.execute("PRAGMA table_info(registros)").fetchall()]
            _col = "nome_funcionario" if "nome_funcionario" in _cols else "nome"
            return pd.read_sql(
                f"""
                SELECT {_col} AS nome, data, entrada, saida, almoco_ida, almoco_retorno,
                       normal, extra_50, extra_100, adicional_noturno,
                       total_horas, observacao
                FROM registros
                WHERE strftime('%Y-%m', data) = ?
                ORDER BY {_col}, data
                """,
                conn,
                params=[filtro],
            )
    except Exception as e:
        logger.error("_buscar_registros_mes(%s/%s): %s", mes, ano, e)
        raise ValueError(f"Erro ao buscar registros do mês: {e}") from e


def _buscar_ferias_mes(mes: int, ano: int) -> pd.DataFrame:
    """Retorna períodos de férias que se sobrepõem ao mês."""
    primeiro = f"{ano}-{mes:02d}-01"
    _, ultimo_d = calendar.monthrange(ano, mes)
    ultimo = f"{ano}-{mes:02d}-{ultimo_d:02d}"
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """
                SELECT nome_funcionario, data_inicio, data_fim
                FROM ferias
                WHERE data_inicio <= ? AND data_fim >= ?
                """,
                conn,
                params=[ultimo, primeiro],
            )
    except Exception:
        return pd.DataFrame(columns=["nome_funcionario", "data_inicio", "data_fim"])


def _buscar_escala_mes(mes: int, ano: int) -> pd.DataFrame:
    """Retorna escala (status por dia) do mês."""
    filtro = f"{ano}-{mes:02d}"
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT nome, data, status FROM escala WHERE data LIKE ?",
                conn,
                params=[f"{filtro}%"],
            )
    except Exception:
        return pd.DataFrame(columns=["nome", "data", "status"])


# ─────────────────────────────────────────────────────────────────────────────
# CÁLCULO RESUMIDO POR FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────────────────────

