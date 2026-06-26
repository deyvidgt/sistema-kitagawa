# -*- coding: utf-8 -*-
"""
utils/data_layer.py — Camada de Acesso a Dados do Sistema Kitagawa
===================================================================

✅ SUG 2 — Separação da camada de dados da camada de UI.

Antes, módulos de aba (registro.py, relatorios.py, decimo_terceiro.py, etc.)
executavam queries SQL diretamente em meio ao código Streamlit, misturando
responsabilidades e tornando testes unitários e futuras migrações de banco
muito difíceis.

Este módulo centraliza as operações de leitura mais comuns e reutilizadas,
expondo uma API limpa que:
  • Retorna tipos bem definidos (DataFrame, list, dict, bool)
  • Nunca importa streamlit — pode ser chamado em testes sem contexto UI
  • Trata erros internamente, retornando valores defaults seguros

USO
---
    from utils.data_layer import (
        get_funcionarios_ativos,
        get_registros_mes,
        get_escala_mes,
        get_ferias_funcionario,
        get_saldo_banco_horas,
        funcionario_em_ferias,
        funcionario_existe,
        get_configuracao_funcionario,
    )
"""
from __future__ import annotations

import logging
import time as _time
from datetime import date
from functools import wraps
from typing import Any, Dict, List, Optional

import pandas as pd

from utils.db import get_connection

logger = logging.getLogger(__name__)

_CACHE: dict = {}


def clear_cache() -> None:
    """Limpa todo o cache de data_layer. Útil em testes e após writes."""
    _CACHE.clear()


def _ttl(seconds: int):
    """Process-local TTL cache — no streamlit dependency."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                key = (fn.__name__,) + args + tuple(sorted(kwargs.items()))
            except TypeError:
                return fn(*args, **kwargs)
            entry = _CACHE.get(key)
            now = _time.monotonic()
            if entry and now - entry[0] < seconds:
                return entry[1]
            result = fn(*args, **kwargs)
            _CACHE[key] = (now, result)
            return result
        return wrapper
    return deco


# ─────────────────────────────────────────────────────────────────────────────
# FUNCIONÁRIOS
# ─────────────────────────────────────────────────────────────────────────────

@_ttl(120)
def get_funcionarios_ativos(
    campos: str = "nome, funcao, equipe, turno, tipo_escala, salario_base, "
                  "data_admissao, data_inicio_escala, matricula, status",
) -> pd.DataFrame:
    """
    Retorna DataFrame com todos os funcionários ativos.

    Args:
        campos: colunas a selecionar (default: todas as usadas nas abas)

    Returns:
        DataFrame ordenado por nome. Vazio em caso de erro.
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(
                f"""
                SELECT {campos}
                FROM funcionarios
                WHERE TRIM(UPPER(COALESCE(status, ''))) NOT IN ('DEMITIDO', 'INATIVO')
                ORDER BY nome ASC
                """,
                conn,
            )
    except Exception as e:
        logger.error("data_layer.get_funcionarios_ativos: %s", e)
        return pd.DataFrame()


def funcionario_existe(nome: str) -> bool:
    """Retorna True se o funcionário existe no banco (qualquer status)."""
    try:
        with get_connection() as conn:
            r = conn.execute(
                "SELECT 1 FROM funcionarios WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?))",
                (nome,),
            ).fetchone()
        return r is not None
    except Exception as e:
        logger.error("data_layer.funcionario_existe(%r): %s", nome, e)
        return False


@_ttl(300)
def get_configuracao_funcionario(nome: str) -> Dict[str, Any]:
    """
    Retorna dicionário com dados de configuração de um funcionário.
    Útil para montar parâmetros de cálculo (escala, jornada, admissão).

    Returns:
        dict com chaves: nome, tipo_escala, data_inicio_escala, data_admissao,
        salario_base, turno, equipe. Vazio se não encontrado.
    """
    try:
        with get_connection() as conn:
            row = conn.execute(
                """
                SELECT nome, tipo_escala, data_inicio_escala, data_admissao,
                       salario_base, turno, equipe
                FROM funcionarios
                WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?))
                LIMIT 1
                """,
                (nome,),
            ).fetchone()
        if row:
            cols = ["nome", "tipo_escala", "data_inicio_escala", "data_admissao",
                    "salario_base", "turno", "equipe"]
            return dict(zip(cols, row))
    except Exception as e:
        logger.error("data_layer.get_configuracao_funcionario(%r): %s", nome, e)
    return {}


# ─────────────────────────────────────────────────────────────────────────────
# REGISTROS DE PONTO
# ─────────────────────────────────────────────────────────────────────────────

@_ttl(120)
def get_registros_mes(
    mes: int,
    ano: int,
    nome: Optional[str] = None,
) -> pd.DataFrame:
    """
    Retorna registros de ponto de um mês, opcionalmente filtrados por funcionário.

    Detecta automaticamente o nome canônico da coluna (nome/nome_funcionario)
    para compatibilidade com schemas diferentes.

    Returns:
        DataFrame ordenado por nome, data. Vazio em caso de erro.
    """
    filtro = f"{ano}-{mes:02d}"
    try:
        with get_connection() as conn:
            _cols = [r[1] for r in conn.execute("PRAGMA table_info(registros)").fetchall()]
            _col = "nome_funcionario" if "nome_funcionario" in _cols else "nome"

            params: list = [filtro]
            where_nome = ""
            if nome:
                where_nome = f"AND {_col} = ?"
                params.append(nome)

            return pd.read_sql(
                f"""
                SELECT {_col} AS nome, data, entrada, saida,
                       almoco_ida, almoco_retorno, normal, extra_50, extra_100,
                       adicional_noturno, total_horas, intervalo, observacao, id
                FROM registros
                WHERE strftime('%Y-%m', data) = ?
                {where_nome}
                ORDER BY {_col} ASC, data ASC
                """,
                conn,
                params=params,
            )
    except Exception as e:
        logger.error("data_layer.get_registros_mes(%d/%d): %s", mes, ano, e)
        return pd.DataFrame()


@_ttl(120)
def get_registros_funcionario(nome: str) -> pd.DataFrame:
    """
    Retorna todos os registros de ponto de um funcionário, ordenados por data.
    Substitui o padrão repetido em relatorios.py, ferias.py e outros.
    """
    try:
        with get_connection() as conn:
            _cols = [r[1] for r in conn.execute("PRAGMA table_info(registros)").fetchall()]
            _col = "nome_funcionario" if "nome_funcionario" in _cols else "nome"
            return pd.read_sql(
                f"SELECT * FROM registros WHERE {_col} = ? ORDER BY data ASC",
                conn,
                params=[nome],
            )
    except Exception as e:
        logger.error("data_layer.get_registros_funcionario(%r): %s", nome, e)
        return pd.DataFrame()


def registro_existe(nome: str, data_str: str) -> bool:
    """Retorna True se já existe registro de ponto para (nome, data)."""
    try:
        with get_connection() as conn:
            _cols = [r[1] for r in conn.execute("PRAGMA table_info(registros)").fetchall()]
            _col = "nome_funcionario" if "nome_funcionario" in _cols else "nome"
            r = conn.execute(
                f"SELECT 1 FROM registros WHERE {_col} = ? AND data = ?",
                (nome, data_str),
            ).fetchone()
        return r is not None
    except Exception as e:
        logger.error("data_layer.registro_existe: %s", e)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# ESCALA
# ─────────────────────────────────────────────────────────────────────────────

@_ttl(120)
def get_escala_mes(mes: int, ano: int, nome: Optional[str] = None) -> pd.DataFrame:
    """
    Retorna escala do mês, opcionalmente filtrada por funcionário.

    Returns:
        DataFrame com colunas: nome, data, status. Vazio em caso de erro.
    """
    filtro = f"{ano}-{mes:02d}"
    try:
        with get_connection() as conn:
            params: list = [f"{filtro}%"]
            where_nome = ""
            if nome:
                where_nome = "AND nome = ?"
                params.append(nome)
            return pd.read_sql(
                f"""
                SELECT nome, data, status FROM escala
                WHERE data LIKE ? {where_nome}
                ORDER BY nome, data
                """,
                conn,
                params=params,
            )
    except Exception as e:
        logger.error("data_layer.get_escala_mes(%d/%d): %s", mes, ano, e)
        return pd.DataFrame(columns=["nome", "data", "status"])


@_ttl(60)
def get_status_escala(nome: str, data_alvo: date) -> str:
    """Retorna status de escala de um funcionário em uma data. Padrão: 'FOLGA'."""
    try:
        with get_connection() as conn:
            r = conn.execute(
                "SELECT status FROM escala WHERE nome = ? AND data = ?",
                (nome, str(data_alvo)),
            ).fetchone()
        return (r[0] or "FOLGA") if r else "FOLGA"
    except Exception as e:
        logger.error("data_layer.get_status_escala: %s", e)
        return "FOLGA"


# ─────────────────────────────────────────────────────────────────────────────
# FÉRIAS
# ─────────────────────────────────────────────────────────────────────────────

@_ttl(300)
def get_ferias_funcionario(nome: str) -> pd.DataFrame:
    """
    Retorna todos os períodos de férias de um funcionário.

    Returns:
        DataFrame com colunas: nome_funcionario, data_inicio, data_fim, observacao.
        Vazio em caso de erro ou tabela inexistente.
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """
                SELECT nome_funcionario, data_inicio, data_fim, observacao
                FROM ferias
                WHERE nome_funcionario = ?
                ORDER BY data_inicio ASC
                """,
                conn,
                params=[nome],
            )
    except Exception as e:
        logger.error("data_layer.get_ferias_funcionario(%r): %s", nome, e)
        return pd.DataFrame(columns=["nome_funcionario", "data_inicio", "data_fim", "observacao"])


def funcionario_em_ferias(nome: str, data_str: str) -> bool:
    """
    Retorna True se o funcionário está em férias na data indicada.
    Substitui verificar_se_e_ferias() de db.py — mesma lógica, nome mais descritivo.
    """
    try:
        with get_connection() as conn:
            r = conn.execute(
                """
                SELECT COUNT(*) FROM ferias
                WHERE nome_funcionario = ?
                  AND ? BETWEEN data_inicio AND data_fim
                """,
                (nome, data_str),
            ).fetchone()
        return (r[0] > 0) if r else False
    except Exception as e:
        logger.error("data_layer.funcionario_em_ferias: %s", e)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# BANCO DE HORAS
# ─────────────────────────────────────────────────────────────────────────────

def get_saldo_banco_horas(nome: str) -> float:
    """
    Retorna saldo atual do banco de horas de um funcionário.
    Wrapper de banco_horas.obter_saldo() para uso sem import circular nas abas.
    """
    try:
        from utils.banco_horas import obter_saldo
        return obter_saldo(nome)
    except Exception as e:
        logger.error("data_layer.get_saldo_banco_horas(%r): %s", nome, e)
        return 0.0


# ─────────────────────────────────────────────────────────────────────────────
# FERIADOS
# ─────────────────────────────────────────────────────────────────────────────

@_ttl(1800)
def get_feriados_ano(ano: int) -> pd.DataFrame:
    """Retorna feriados cadastrados no banco para o ano indicado."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT data, descricao, tipo FROM feriados "
                "WHERE strftime('%Y', data) = ? ORDER BY data ASC",
                conn,
                params=[str(ano)],
            )
    except Exception as e:
        logger.error("data_layer.get_feriados_ano(%d): %s", ano, e)
        return pd.DataFrame(columns=["data", "descricao", "tipo"])


# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURAÇÕES DO SISTEMA
# ─────────────────────────────────────────────────────────────────────────────

@_ttl(300)
def get_configuracao_sistema(chave: str, default: Any = None) -> Any:
    """
    Lê um valor da tabela 'configuracoes' do banco.
    Substitui get_configuracao() de db.py com tipo de retorno mais claro.
    """
    try:
        with get_connection() as conn:
            r = conn.execute(
                "SELECT valor FROM configuracoes WHERE chave = ?", (chave,)
            ).fetchone()
        if r:
            return r[0]
    except Exception as e:
        logger.error("data_layer.get_configuracao_sistema(%r): %s", chave, e)
    return default
