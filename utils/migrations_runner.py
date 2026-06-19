# -*- coding: utf-8 -*-
"""
migrations_runner.py — Orquestrador de migrações do banco de dados
====================================================================
Sistema Kitagawa v2026.5

Separa a ORDEM e LÓGICA de execução das migrações das próprias migrações.
As funções de migração permanecem em migrations.py por compatibilidade,
mas novos projetos podem usar este runner para execução sequencial testável.

Uso:
    from migrations_runner import executar_migracoes_sequenciais

    # Em db.py ou startup:
    with get_connection() as conn:
        executar_migracoes_sequenciais(conn)
"""
from __future__ import annotations

import logging
import sqlite3
from typing import Callable

logger = logging.getLogger(__name__)

# Sequência ordenada de migrações (versão → função)
# Manter em ordem crescente — nunca remover ou reordenar entradas existentes.
SEQUENCIA_MIGRACOES: list[tuple[str, str]] = [
    ("2.0", "migrar_para_2_0"),
    ("2.1", "migrar_para_2_1"),
    ("2.2", "migrar_para_2_2"),
    ("2.3", "migrar_para_2_3"),
    ("2.4", "migrar_para_2_4"),
    ("2.5", "migrar_para_2_5"),
    ("2.6", "migrar_para_2_6"),
    ("2.7", "migrar_para_2_7"),
    # Adicione novas versões aqui — nunca altere as existentes
]


def _versao_tuple(v: str) -> tuple[int, ...]:
    """Converte "2.4" → (2, 4) para comparação ordenada."""
    try:
        return tuple(int(x) for x in v.split("."))
    except ValueError:
        return (0,)


def obter_versao_banco(conn: sqlite3.Connection) -> str:
    """Retorna a versão atual do banco ou '0.0' se não encontrada."""
    try:
        row = conn.execute(
            "SELECT versao FROM schema_version ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        return row[0] if row else "0.0"
    except Exception:
        return "0.0"


def executar_migracoes_sequenciais(
    conn: sqlite3.Connection,
    versao_alvo: str | None = None,
    dry_run: bool = False,
) -> list[str]:
    """
    Executa migrações pendentes em ordem sequencial.

    Args:
        conn:         conexão SQLite aberta.
        versao_alvo:  executa até essa versão (inclusive). None = todas.
        dry_run:      apenas lista o que seria executado, sem modificar.

    Returns:
        Lista de versões efetivamente aplicadas.
    """
    try:
        from utils.migrations import (
            migrar_para_2_0, migrar_para_2_1, migrar_para_2_2,
            migrar_para_2_3, migrar_para_2_4, migrar_para_2_5,
            migrar_para_2_6, migrar_para_2_7, _salvar_versao,
        )
    except ImportError:
        from migrations import (
            migrar_para_2_0, migrar_para_2_1, migrar_para_2_2,
            migrar_para_2_3, migrar_para_2_4, migrar_para_2_5,
            migrar_para_2_6, migrar_para_2_7, _salvar_versao,
        )

    _fn_map: dict[str, Callable] = {
        "migrar_para_2_0": migrar_para_2_0,
        "migrar_para_2_1": migrar_para_2_1,
        "migrar_para_2_2": migrar_para_2_2,
        "migrar_para_2_3": migrar_para_2_3,
        "migrar_para_2_4": migrar_para_2_4,
        "migrar_para_2_5": migrar_para_2_5,
        "migrar_para_2_6": migrar_para_2_6,
        "migrar_para_2_7": migrar_para_2_7,
    }

    versao_atual = _versao_tuple(obter_versao_banco(conn))
    alvo = _versao_tuple(versao_alvo) if versao_alvo else _versao_tuple("99.99")
    aplicadas: list[str] = []

    for versao_str, fn_name in SEQUENCIA_MIGRACOES:
        v_tuple = _versao_tuple(versao_str)
        if v_tuple <= versao_atual:
            continue  # já aplicada
        if v_tuple > alvo:
            break  # além do alvo

        fn = _fn_map.get(fn_name)
        if fn is None:
            logger.warning("migrations_runner: função %s não encontrada.", fn_name)
            continue

        if dry_run:
            logger.info("migrations_runner [dry-run]: aplicaria %s", versao_str)
        else:
            try:
                fn(conn)
                _salvar_versao(conn, versao_str)
                aplicadas.append(versao_str)
                logger.info("migrations_runner: migração %s aplicada.", versao_str)
            except Exception as e:
                logger.error(
                    "migrations_runner: falha em %s — %s", versao_str, e
                )
                raise

    return aplicadas


def listar_migracoes_pendentes(conn: sqlite3.Connection) -> list[str]:
    """Retorna lista de versões ainda não aplicadas ao banco."""
    versao_atual = _versao_tuple(obter_versao_banco(conn))
    return [
        v for v, _ in SEQUENCIA_MIGRACOES
        if _versao_tuple(v) > versao_atual
    ]
