# -*- coding: utf-8 -*-
"""
utils/db_funcionarios.py
========================
CRUD de funcionários — extraído de db.py.

Importa get_connection() de utils.db (CORE) e expõe apenas operações
relativas à tabela `funcionarios`. Nenhuma dependência de Streamlit.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from typing import Dict, Any, Optional

import pandas as pd

try:
    from utils.db_core import get_connection
except (ImportError, KeyError):
    from db_core import get_connection

logger = logging.getLogger(__name__)


def _get_audit():
    """Lazy import — evita circular import com utils.db."""
    try:
        from utils.audit import audit
    except ImportError:
        from audit import audit
    return audit


def _invalidar_cache() -> None:
    try:
        from utils.cache import invalidar
        invalidar("funcionarios")
    except Exception as _e_cache:
        logger.debug("db_funcionarios: invalidar cache: %s", _e_cache)


# ─────────────────────────────────────────────────────────────────────────────
# LEITURA
# ─────────────────────────────────────────────────────────────────────────────

_COLUNAS_LISTAGEM = (
    "id, nome, funcao, setor, status, data_admissao, data_demissao, telefone, "
    "COALESCE(salario_base, 0) AS salario_base"
)

def get_funcionarios(status: str = "ativo", colunas: str = "*") -> pd.DataFrame:
    """Retorna funcionários filtrados por status.

    Args:
        status: 'ativo', 'inativo', 'demitido' ou 'todos'
        colunas: colunas SQL a selecionar; use _COLUNAS_LISTAGEM para evitar
                 carregar CPF/documentos desnecessariamente em contextos de listagem.
    """
    sel = colunas
    with get_connection() as conn:
        if status == "todos":
            return pd.read_sql(f"SELECT {sel} FROM funcionarios ORDER BY nome ASC", conn)
        return pd.read_sql(
            f"SELECT {sel} FROM funcionarios WHERE TRIM(UPPER(status)) = ? ORDER BY nome ASC",
            conn, params=[status.upper()],
        )


def buscar_funcionarios() -> pd.DataFrame:
    """Alias de get_funcionarios() — mantém compatibilidade com código legado."""
    try:
        return get_funcionarios()
    except Exception as e:
        logger.error("Erro ao buscar funcionários: %s", e)
        return pd.DataFrame(columns=["nome"])


# ─────────────────────────────────────────────────────────────────────────────
# ESCRITA
# ─────────────────────────────────────────────────────────────────────────────

def inserir_funcionario(dados: Dict[str, Any]) -> bool:
    """Insere novo funcionário no banco.

    Returns:
        True em caso de sucesso, False em caso de erro ou duplicata.
    """
    # ✅ FIX: nome vazio ou ausente deve ser rejeitado antes de tentar o INSERT;
    # o SQLite aceita strings vazias em colunas NOT NULL, portanto a validação
    # precisa ser explícita aqui (não depende de constraint do banco).
    nome = str(dados.get("nome", "")).strip()
    if not nome:
        logger.warning("inserir_funcionario: nome vazio ou ausente — operação rejeitada.")
        return False

    try:
        with get_connection() as conn:
            agora = datetime.now().isoformat()
            dados["created_at"] = agora
            dados["updated_at"] = agora
            dados.setdefault("cargo",         "")
            dados.setdefault("funcao",        "")
            dados.setdefault("salario_base",  0.0)
            dados.setdefault("carga_horaria", "44h")
            dados.setdefault("turno",         "diurno")
            dados.setdefault("equipe",        "A")
            dados.setdefault("tipo_escala",   "5x2")
            dados.setdefault("status",        "Ativo")

            colunas      = ", ".join(dados.keys())
            placeholders = ", ".join(["?"] * len(dados))
            c = conn.cursor()
            c.execute(
                f"INSERT INTO funcionarios ({colunas}) VALUES ({placeholders})",
                list(dados.values()),
            )
            _get_audit().registrar_criacao("funcionarios", c.lastrowid, dados)
            logger.info("Funcionário inserido: %s", dados.get("nome"))
            _invalidar_cache()
            return True

    except sqlite3.IntegrityError:
        logger.warning("Funcionário '%s' já existe.", dados.get("nome"))
        return False
    except Exception as e:
        logger.error("Erro ao inserir funcionário: %s", e)
        return False


def atualizar_funcionario(funcionario_id: int, dados: Dict[str, Any]) -> bool:
    """Atualiza dados de um funcionário pelo id.

    Returns:
        True em caso de sucesso, False caso contrário.
    """
    try:
        with get_connection() as conn:
            # ✅ FIX: captura estado anterior ANTES da atualização para auditoria completa.
            # Antes sempre passava {} como dados_anteriores, tornando o log de auditoria
            # inútil para rastrear quais campos foram alterados e de qual valor.
            _row_ant = conn.execute(
                "SELECT * FROM funcionarios WHERE id=?", (funcionario_id,)
            ).fetchone()
            _cols_ant = [d[0] for d in conn.execute(
                "SELECT * FROM funcionarios LIMIT 0"
            ).description or []]
            dados_anteriores = dict(zip(_cols_ant, _row_ant)) if _row_ant else {}

            dados["updated_at"] = datetime.now().isoformat()
            set_clause = ", ".join(f"{k}=?" for k in dados.keys())
            conn.execute(
                f"UPDATE funcionarios SET {set_clause} WHERE id=?",
                list(dados.values()) + [funcionario_id],
            )
            _get_audit().registrar_edicao("funcionarios", funcionario_id, dados_anteriores, dados)
            logger.info("Funcionário atualizado: ID %s", funcionario_id)
            _invalidar_cache()
            return True
    except Exception as e:
        logger.error("Erro ao atualizar funcionário: %s", e)
        return False


def desativar_funcionario(funcionario_id: int) -> bool:
    """Desativa um funcionário (soft delete — status → 'inativo')."""
    return atualizar_funcionario(funcionario_id, {"status": "inativo"})


# ─────────────────────────────────────────────────────────────────────────────
# BUSCA FILTRADA
# ─────────────────────────────────────────────────────────────────────────────

def buscar_filtrado(
    setor: Optional[str] = None,
    status: Optional[str] = None,
    sal_min: Optional[float] = None,
    sal_max: Optional[float] = None,
    funcao: Optional[str] = None,
    equipe: Optional[str] = None,
) -> pd.DataFrame:
    """Busca funcionários com múltiplos critérios combinados.

    Parâmetros opcionais — só os informados viram filtros.
    status='todos' remove qualquer filtro de status.
    status=None (padrão) exclui DEMITIDO e INATIVO automaticamente.
    Retorna DataFrame com as colunas de _COLUNAS_LISTAGEM.
    """
    conds: list = []
    params: list = []

    if status and status.strip().lower() == "todos":
        pass
    elif status:
        conds.append("TRIM(UPPER(COALESCE(status,''))) = UPPER(?)")
        params.append(status.strip())
    else:
        conds.append("TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')")

    if setor:
        conds.append("UPPER(TRIM(COALESCE(setor,''))) LIKE UPPER(?)")
        params.append(f"%{setor.strip()}%")
    if sal_min is not None:
        conds.append("COALESCE(salario_base, 0) >= ?")
        params.append(sal_min)
    if sal_max is not None:
        conds.append("COALESCE(salario_base, 0) <= ?")
        params.append(sal_max)
    if funcao:
        conds.append("UPPER(TRIM(COALESCE(funcao,''))) LIKE UPPER(?)")
        params.append(f"%{funcao.strip()}%")
    if equipe:
        conds.append("UPPER(TRIM(COALESCE(equipe,''))) = UPPER(?)")
        params.append(equipe.strip())

    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    sql = f"SELECT {_COLUNAS_LISTAGEM} FROM funcionarios {where} ORDER BY nome ASC"

    try:
        with get_connection() as conn:
            if params:
                return pd.read_sql(sql, conn, params=params)
            return pd.read_sql(sql, conn)
    except Exception as e:
        logger.error("buscar_filtrado: %s", e)
        return pd.DataFrame()
