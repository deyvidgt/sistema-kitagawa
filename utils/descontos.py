# -*- coding: utf-8 -*-
"""
descontos.py — Gestão de Descontos do Holerite
================================================
Armazena e recupera descontos mensais por funcionário:
  Unimed/plano de saúde, vale-transporte, adiantamento, pensão, outros.

Os descontos são inseridos pelo usuário na aba Relatórios antes de gerar
o holerite, e ficam salvos no banco para referência futura.
"""
import logging
from typing import List, Dict, Optional
import pandas as pd
from utils.db import get_connection

try:
    from utils.constantes_trabalhistas import (
        SALARIO_MINIMO, JORNADA_MENSAL, FGTS_ALIQUOTA,
        ADICIONAL_NOTURNO, MULTIPLICADOR_HE_50, MULTIPLICADOR_HE_100,
    )
except ImportError:
    from constantes_trabalhistas import (
        SALARIO_MINIMO, JORNADA_MENSAL, FGTS_ALIQUOTA,
        ADICIONAL_NOTURNO, MULTIPLICADOR_HE_50, MULTIPLICADOR_HE_100,
    )

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

def criar_tabela_descontos() -> None:
    """Cria tabela de descontos. Idempotente."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS descontos_holerite (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT    NOT NULL,
                mes              INTEGER NOT NULL,
                ano              INTEGER NOT NULL,
                descricao        TEXT    NOT NULL,
                valor            REAL    NOT NULL CHECK(valor >= 0),
                created_at       TEXT    DEFAULT (datetime('now','localtime')),
                UNIQUE(nome_funcionario, mes, ano, descricao)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_desc_func_mes_ano
            ON descontos_holerite (nome_funcionario, mes, ano)
        """)


# ─────────────────────────────────────────────────────────────────────────────
# CRUD
# ─────────────────────────────────────────────────────────────────────────────

def salvar_descontos(nome: str, mes: int, ano: int, descontos: List[Dict]) -> bool:
    """
    Substitui todos os descontos do funcionário para o mês/ano informado.

    Args:
        nome:      nome do funcionário
        mes, ano:  período de referência
        descontos: lista de dicts com chaves 'descricao' e 'valor'

    Returns:
        True se OK
    """
    try:
        with get_connection() as conn:
            # Remove os anteriores do mês
            conn.execute(
                "DELETE FROM descontos_holerite WHERE nome_funcionario=? AND mes=? AND ano=?",
                (nome, mes, ano)
            )
            for d in descontos:
                descricao = str(d.get("descricao", "")).strip()
                valor = float(d.get("valor") or 0)
                if descricao and valor > 0:
                    conn.execute(
                        """
                        INSERT INTO descontos_holerite (nome_funcionario, mes, ano, descricao, valor)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (nome, mes, ano, descricao, round(valor, 2))
                    )
        return True
    except Exception as e:
        logger.error("descontos.salvar_descontos(%s, %s/%s): %s", nome, mes, ano, e)
        return False


def obter_descontos(nome: str, mes: int, ano: int) -> List[Dict]:
    """
    Retorna lista de descontos salvos para o funcionário no mês.

    Returns:
        Lista de dicts com 'descricao' e 'valor'. Vazia se não houver.
    """
    try:
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT descricao, valor
                FROM descontos_holerite
                WHERE nome_funcionario=? AND mes=? AND ano=?
                ORDER BY id ASC
                """,
                (nome, mes, ano)
            ).fetchall()
        return [{"descricao": r[0], "valor": r[1]} for r in rows]
    except Exception as e:
        logger.warning("descontos.obter_descontos(%s, %s/%s): %s", nome, mes, ano, e)
        return []


def total_descontos(nome: str, mes: int, ano: int) -> float:
    """Retorna soma dos descontos do funcionário no mês."""
    return round(float(sum(d["valor"] for d in obter_descontos(nome, mes, ano))), 2)  # ✅ FIX: garante float mesmo quando sum=0


def obter_descontos_df(mes: int, ano: int) -> pd.DataFrame:
    """Retorna todos os descontos de todos os funcionários no mês (para exportação)."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """
                SELECT nome_funcionario, descricao, valor
                FROM descontos_holerite
                WHERE mes=? AND ano=?
                ORDER BY nome_funcionario, id
                """,
                conn, params=[mes, ano]
            )
    except Exception as e:
        logger.warning("descontos.obter_descontos_df(%s/%s): %s", mes, ano, e)
        return pd.DataFrame()
