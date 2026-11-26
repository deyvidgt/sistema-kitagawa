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
import os
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

logger = logging.getLogger(__name__)

import re as _re

_analyze_done = False
_aviso_secrets_dado = False


def _run_analyze_once(conn) -> None:
    global _analyze_done
    if _analyze_done:
        return
    try:
        conn.execute("PRAGMA analysis_limit=400;")
        conn.execute("ANALYZE;")
        _analyze_done = True
    except Exception:
        pass


def _executar_com_retry(func, max_tentativas=3, espera_base=0.5):

    """Executa uma função de banco de dados com retry exponencial para falhas transientes de rede (Turso)."""
    import time
    for tentativa in range(1, max_tentativas + 1):
        try:
            return func()
        except Exception as e:
            msg = str(e).lower()
            transiente = "stream not found" in msg or "connection" in msg or "timeout" in msg
            if transiente and tentativa < max_tentativas:
                tempo = espera_base * (2 ** (tentativa - 1))
                logger.warning("db_core: falha transiente no banco (tentativa %d/%d): %s. Re-tentando em %.1fs...", tentativa, max_tentativas, e, tempo)
                time.sleep(tempo)
            else:
                raise


_REGEX_HORA = _re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _obter_credenciais_turso() -> tuple:
    """Retorna (url, token) do Turso de st.secrets ou env, ou (None, None).

    Aceita apenas strings não-vazias — rejeita MagicMock e valores falsy
    que aparecem em testes onde streamlit está mockado.
    """
    url = token = None
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return None, None  # modo demonstração: nunca o banco da nuvem
    try:
        import streamlit as st
        raw_url = st.secrets.get("TURSO_DATABASE_URL")
        raw_token = st.secrets.get("TURSO_AUTH_TOKEN")
        if isinstance(raw_url, str) and raw_url:
            url = raw_url
        if isinstance(raw_token, str) and raw_token:
            token = raw_token
    except Exception as e:
        # Sem secrets.toml (desktop/testes) é normal: segue para as variáveis de ambiente.
        # Arquivo ilegível não: sem este aviso a produção cairia calada no SQLite local.
        global _aviso_secrets_dado
        if not _aviso_secrets_dado and not str(e).startswith("No secrets found"):
            _aviso_secrets_dado = True
            logger.warning("db_core: não foi possível ler os secrets do Turso (%s).", e)
    if not url:
        url = os.environ.get("TURSO_DATABASE_URL") or None
        token = os.environ.get("TURSO_AUTH_TOKEN") or None
    return url, token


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
def get_connection() -> Iterator[Any]:
    """
    Context manager para conexões seguras com o banco.

    Usa Turso (libSQL remoto) quando TURSO_DATABASE_URL e TURSO_AUTH_TOKEN
    estão disponíveis em st.secrets ou variáveis de ambiente.
    Cai para SQLite local quando não há credenciais Turso.

    PRAGMAs de arquivo (WAL, journal_mode) são ignorados em modo remoto —
    o servidor Turso gerencia o storage. foreign_keys é ativado em ambos os
    modos (best-effort: falha silenciosa se o driver não suportar).

    Yields:
        Conexão aberta (sqlite3.Connection ou libsql Connection).

    Raises:
        Exception: em caso de falha na transação (após rollback).
    """
    conn = None
    url, token = _obter_credenciais_turso()
    if url and token:
        try:
            import libsql  # type: ignore[import]
            conn = libsql.connect(url, auth_token=token)
            logger.debug("db_core: conexão Turso ativa")
        except Exception as exc:
            logger.warning(
                "db_core: Turso indisponível (%s); usando SQLite local", exc
            )
            conn = None

    if conn is None:
        _db_path = _obter_db_path()
        conn = sqlite3.connect(_db_path, timeout=30, check_same_thread=False)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
        except Exception:
            pass
        try:
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA cache_size=-16000;")
            conn.execute("PRAGMA temp_store=MEMORY;")
        except Exception:
            pass
        _run_analyze_once(conn)

    try:
        conn.execute("PRAGMA foreign_keys = ON;")
    except Exception:
        pass

    try:
        yield conn
        conn.commit()
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        # O stream HTTP do Turso cai em operações longas/ociosas ("stream not
        # found"). É transiente e esperado (ver CLAUDE.md); os chamadores
        # (boot/migração/threads de background) já tratam e re-tentam. Loga em
        # WARNING para não soar como alarme; demais erros seguem em ERROR.
        # O `raise` é preservado — o controle de fluxo NÃO muda.
        if "stream not found" in str(e).lower():
            logger.warning("db_core: stream Turso caiu (transiente): %s", e)
        else:
            logger.error("db_core: erro na transação: %s", e)
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass
