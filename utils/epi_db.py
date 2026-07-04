# -*- coding: utf-8 -*-
"""
utils/epi_db.py
================
Constantes, schema e helpers de banco de dados para o módulo de EPI.

Extraído de epi.py (2026.4):
  • TIPOS_EPI, TAMANHOS_PADRAO, DIAS_ALERTA_VENCIMENTO, ESTOQUE_MINIMO_PADRAO
  • _criar_tabelas()               — schema idempotente
  • _listar_funcionarios_ativos()  — lista de nomes ativos
  • _listar_epis_ativos()          — DataFrame de EPIs ativos
  • _fmt_data()                    — formata data ISO → BR
  • _df_to_excel()                 — exporta DataFrame para bytes .xlsx
  • _sp()                          — sanitizador de texto para FPDF (latin-1)

Importado por epi_pdf.py e epi.py.
"""
from __future__ import annotations

import io
import json
import logging
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd

from utils.db import get_connection
from utils.decimo_pdf import _pdf_safe

logger = logging.getLogger(__name__)


TIPOS_EPI: list[str] = [
    "Capacete de Segurança",
    "Luva de Proteção",
    "Óculos de Segurança",
    "Protetor Auricular",
    "Máscara Respiratória / PFF",
    "Bota de Segurança",
    "Colete Refletivo",
    "Cinto de Segurança / Talabarte",
    "Uniforme / Macacão",
    "Avental de Proteção",
    "Mangote",
    "Protetor Facial",
    "Calçado de Segurança",
    "Touca Árabe / Balaclava",
    "Joelheira / Cotoveleira",
    "Outros",
]

TAMANHOS_PADRAO = ["PP", "P", "M", "G", "GG", "XGG", "34", "36", "38", "40", "42", "44", "46", "Único"]

DIAS_ALERTA_VENCIMENTO = 30   # avisa quando faltam ≤ 30 dias para o CA vencer
ESTOQUE_MINIMO_PADRAO  = 3    # padrão se não configurado por EPI


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

def _criar_tabelas() -> None:
    """Cria tabelas de EPI. Idempotente."""
    with get_connection() as conn:
        # ── Catálogo de EPIs ──────────────────────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS epis (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                nome            TEXT    NOT NULL,
                tipo            TEXT    NOT NULL DEFAULT 'Outros',
                ca_numero       TEXT    DEFAULT '',
                ca_validade     TEXT    DEFAULT '',
                descricao       TEXT    DEFAULT '',
                estoque         INTEGER DEFAULT 0,
                estoque_minimo  INTEGER DEFAULT 3,
                ativo           INTEGER DEFAULT 1,
                created_at      TEXT    DEFAULT (datetime('now','localtime')),
                updated_at      TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        # ── Entregas / Fichas ─────────────────────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS entrega_epi (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario     TEXT    NOT NULL,
                epi_id          INTEGER NOT NULL,
                tamanho         TEXT    DEFAULT '',
                quantidade      INTEGER DEFAULT 1,
                data_entrega    TEXT    NOT NULL,
                data_validade   TEXT    DEFAULT '',
                devolvido       INTEGER DEFAULT 0,
                data_devolucao  TEXT    DEFAULT '',
                motivo_troca    TEXT    DEFAULT '',
                responsavel     TEXT    DEFAULT '',
                observacao      TEXT    DEFAULT '',
                created_at      TEXT    DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (epi_id) REFERENCES epis(id)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_entrega_func
            ON entrega_epi (funcionario)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_entrega_epi
            ON entrega_epi (epi_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_entrega_data
            ON entrega_epi (data_entrega)
        """)


try:
    _criar_tabelas()
except Exception as _e_schema:
    logger.warning("epi: falha ao criar tabelas no import: %s", _e_schema)


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _listar_funcionarios_ativos() -> list[str]:
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome FROM funcionarios "
                "WHERE UPPER(TRIM(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO') "
                "ORDER BY nome"
            ).fetchall()
        return [r[0] for r in rows]
    except Exception as e:
        logger.warning("epi._listar_funcionarios: %s", e)
        return []


def _listar_epis_ativos() -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT id, nome, tipo, ca_numero, ca_validade, estoque FROM epis WHERE ativo=1 ORDER BY nome",
                conn,
            )
    except Exception:
        return pd.DataFrame()


def _fmt_data(d: str) -> str:
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        # ✅ FIX: retornar "-" em vez de "—" (em-dash U+2014) — FPDF/Helvetica
        # usa codificação Latin-1 e não suporta caracteres fora do range 0-255.
        return d or "-"


def _df_to_excel(df: pd.DataFrame, sheet: str = "EPI") -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name=sheet)
        try:
            from utils.excel_helpers import banner_logo_topo
        except ImportError:
            from excel_helpers import banner_logo_topo
        banner_logo_topo(w.sheets[sheet], f"{sheet.upper()} — KITAGAWA", len(df.columns))
    buf.seek(0)
    return buf.read()


# ─────────────────────────────────────────────────────────────────────────────
# PDF — FICHA DE EPI POR FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────────────────────

def _sp(text) -> str:
    """Sanitiza texto para FPDF (latin-1 / Helvetica)."""
    _SUB = str.maketrans({
        "\u2014": "-", "\u2013": "-", "\u201c": '"', "\u201d": '"',
        "\u2018": "'", "\u2019": "'", "\u2026": "...", "\u00a0": " ",
        "\u00e7": "c", "\u00e3": "a", "\u00e2": "a", "\u00ea": "e",
        "\u00f5": "o", "\u00f3": "o", "\u00fa": "u", "\u00ed": "i",
    })
    if not text:
        return "-"
    s = str(text).translate(_SUB)
    return s.encode("latin-1", errors="replace").decode("latin-1")

