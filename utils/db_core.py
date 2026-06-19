# -*- coding: utf-8 -*-
"""
db_core.py — Conexão SQLite pura sem dependências internas
===========================================================
Sistema Kitagawa v2026.5

Existe para quebrar imports circulares entre db.py, db_config.py,
db_funcionarios.py e db_registros.py.

Regra: este módulo NÃO importa NENHUM outro módulo interno do projeto.
Apenas stdlib + config.py (que também não importa módulos internos).

Qualquer módulo que precisa só de get_connection() deve importar daqui:
    from utils.db_core import get_connection

db.py re-exporta tudo daqui para compatibilidade total.
"""
from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from typing import Iterator

logger = logging.getLogger(__name__)

import re as _re

_REGEX_HORA = _re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _hora_valida(valor) -> bool:
    """Retorna True se valor é HH:MM válido ou None/string vazia (campo opcional)."""
    if not valor:
        return True
    return bool(_REGEX_HORA.match(str(valor).strip()))


# ── Caminho do banco ──────────────────────────────────────────────────────────
_DB_FILENAME = "ponto_funcionarios.db"


def _obter_db_path() -> str:
    """Retorna caminho absoluto do banco de dados principal.

    Ordem de prioridade (determinística):
    1. Config.db.get_db_path()  — fonte canônica
    2. CWD / ponto_funcionarios.db
    3. dois níveis acima de utils/  — instalação padrão
    4. CWD como fallback (cria novo banco na primeira conexão)
    """
    try:
        from config import Config
        return str(Config.db.get_db_path())
    except Exception:
        import os
        from pathlib import Path
        candidates = [
            Path(os.getcwd()) / _DB_FILENAME,
            Path(__file__).resolve().parent.parent / _DB_FILENAME,
        ]
        for cand in candidates:
            if cand.exists():
                logger.debug("db_core: banco encontrado em %s", cand)
                return str(cand)
        fallback = str(Path(os.getcwd()) / _DB_FILENAME)
        logger.warning("db_core: banco não encontrado; será criado em %s", fallback)
        return fallback


# ── Context manager de conexão ────────────────────────────────────────────────
@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """
    Context manager para conexões seguras com o banco SQLite.

    Idêntico ao de db.py — mas sem importar nenhum módulo interno,
    eliminando o risco de import circular.

    Yields:
        sqlite3.Connection: conexão aberta com WAL ativado.

    Raises:
        sqlite3.Error: em caso de falha no banco.
    """
    _db_path = _obter_db_path()
    conn = sqlite3.connect(_db_path, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")

    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error("db_core: erro na transação: %s", e)
        raise
    finally:
        conn.close()
