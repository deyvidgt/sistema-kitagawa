# -*- coding: utf-8 -*-
"""
utils/db_config.py
==================
Configurações do sistema e histórico de alterações — extraído de db.py.

Cobre as tabelas: configuracoes, historico_alteracoes.
Nenhuma dependência de Streamlit.
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Optional, Any

import pandas as pd

try:
    from utils.db_core import get_connection
except ImportError:
    from db_core import get_connection

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURAÇÕES
# ─────────────────────────────────────────────────────────────────────────────

# Cache process-wide de TODAS as configurações (1 query em vez de 1 conexão por
# chave — no Turso cada conexão é uma ida à rede; a aba Férias lia 7 chaves por
# render). Invalidado por set_configuracao(); TTL cobre escritas diretas na
# tabela feitas por outros módulos. Atrelado à get_connection em uso para que
# testes que trocam o banco (monkeypatch) não vejam dados de outro banco.
_CFG_TTL = 60  # segundos
_cfg_cache: dict = {"conn_fn": None, "ts": 0.0, "dados": None}


def invalidar_cache_configuracoes() -> None:
    """Força a próxima get_configuracao() a reler o banco."""
    _cfg_cache["dados"] = None


def _configuracoes() -> dict:
    """{chave: (valor, tipo)} de todas as configurações (cacheado)."""
    import time as _t
    agora = _t.time()
    c = _cfg_cache
    if c["dados"] is not None and c["conn_fn"] is get_connection and agora - c["ts"] < _CFG_TTL:
        return c["dados"]
    with get_connection() as conn:
        rows = conn.execute("SELECT chave, valor, tipo FROM configuracoes").fetchall()
    dados = {r[0]: (r[1], r[2]) for r in rows}
    c.update(conn_fn=get_connection, ts=agora, dados=dados)
    return dados


def get_configuracao(chave: str, default: Optional[Any] = None) -> Any:
    """Retorna o valor de uma configuração do banco.

    Converte automaticamente para float/int conforme a coluna `tipo`.

    Args:
        chave: chave da configuração
        default: valor retornado se a chave não existir
    """
    try:
        dados = _configuracoes()
        if chave not in dados:
            return default
        valor, tipo = dados[chave]
        if tipo == "float":
            return float(valor)
        if tipo == "int":
            return int(valor)
        return valor
    except Exception as e:
        logger.error("Erro ao buscar configuração '%s': %s", chave, e)
        return default


def set_configuracao(chave: str, valor: Any) -> bool:
    """Persiste ou atualiza uma configuração no banco (UPSERT).

    Args:
        chave: chave da configuração
        valor: valor a armazenar (convertido para string)

    Returns:
        True em caso de sucesso, False caso contrário.
    """
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO configuracoes (chave, valor, updated_at)
                   VALUES (?, ?, datetime('now','localtime'))
                   ON CONFLICT(chave) DO UPDATE SET
                       valor=excluded.valor,
                       updated_at=datetime('now','localtime')""",
                (chave, str(valor)),
            )
            logger.info("Configuração atualizada: %s = %s", chave, valor)
        invalidar_cache_configuracoes()
        return True
    except Exception as e:
        logger.error("Erro ao salvar configuração '%s': %s", chave, e)
        return False


def get_json_config(chave: str, default: Optional[Any] = None) -> Any:
    """Lê uma configuração gravada como JSON (vazia ou inválida → default).

    Usada para ajustes que antes ficavam em arquivo no servidor (tabelas legais,
    ordem do menu, favoritos, tema): no Streamlit Cloud o disco volta ao original
    a cada reinício, o banco não.
    """
    bruto = get_configuracao(chave)
    if not bruto:
        return default
    try:
        import json
        return json.loads(bruto)
    except Exception:
        logger.warning("Configuração '%s' com JSON inválido — ignorada.", chave)
        return default


def set_json_config(chave: str, valor: Any) -> bool:
    """Grava `valor` como JSON (None apaga, voltando ao padrão)."""
    import json
    return set_configuracao(chave, "" if valor is None else json.dumps(valor, ensure_ascii=False))


def get_todas_configuracoes() -> pd.DataFrame:
    """Retorna todas as configurações armazenadas no banco."""
    with get_connection() as conn:
        return pd.read_sql_query("SELECT * FROM configuracoes", conn)


def dados_empresa() -> dict:
    """Dados cadastrais da empresa — fonte única para módulos legais.

    Persistidos pelo Wizard de Configuração Inicial (`setup_wizard.py`).
    """
    return {
        "nome": (get_configuracao("empresa_nome", "") or "").strip(),
        "cnpj": (get_configuracao("empresa_cnpj", "") or "").strip(),
        "endereco": (get_configuracao("empresa_endereco", "") or "").strip(),
    }


def empresa_configurada() -> bool:
    """True se nome e CNPJ da empresa estão preenchidos (mínimo p/ obrigações)."""
    d = dados_empresa()
    cnpj_digitos = "".join(c for c in d["cnpj"] if c.isdigit())
    return bool(d["nome"] and cnpj_digitos)


# ─────────────────────────────────────────────────────────────────────────────
# HISTÓRICO DE ALTERAÇÕES
# ─────────────────────────────────────────────────────────────────────────────

def registrar_historico(
    conn: sqlite3.Connection,
    tabela: str,
    registro_id: int,
    acao: str,
    dados_antigos: Optional[str] = None,
    dados_novos: Optional[str] = None,
    usuario: Optional[str] = None,
) -> None:
    """Registra uma alteração na tabela historico_alteracoes.

    Falhas são apenas logadas — não levantam exceção para não interromper
    a operação principal.

    Args:
        conn: conexão SQLite aberta (repassada pelo chamador)
        tabela: nome da tabela afetada
        registro_id: id do registro modificado
        acao: 'CREATE', 'UPDATE' ou 'DELETE'
        dados_antigos: JSON com dados anteriores (opcional)
        dados_novos: JSON com dados novos (opcional)
        usuario: nome do usuário responsável (opcional)
    """
    try:
        conn.execute(
            """INSERT INTO historico_alteracoes
               (tabela, registro_id, acao, usuario, dados_antigos, dados_novos)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (tabela, registro_id, acao, usuario, dados_antigos, dados_novos),
        )
    except Exception as e:
        logger.warning("Erro ao registrar histórico: %s", e)


def get_historico(tabela: Optional[str] = None, limite: int = 100) -> pd.DataFrame:
    """Retorna histórico de alterações em ordem cronológica reversa.

    Args:
        tabela: filtro por nome de tabela (None = todas)
        limite: número máximo de registros
    """
    query  = "SELECT * FROM historico_alteracoes WHERE 1=1"
    params = []
    if tabela:
        query += " AND tabela=?"
        params.append(tabela)
    query += f" ORDER BY timestamp DESC LIMIT {int(limite)}"
    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=params)
