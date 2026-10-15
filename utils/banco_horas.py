# -*- coding: utf-8 -*-
"""
banco_horas.py — Banco de Horas
================================
Controle de saldo de horas extras acumuladas vs. horas compensadas.
Fundamento legal: CLT art. 59, §2º — prazo máximo 6 meses para compensação.

Fluxo:
  • Crédito  → horas extras aprovadas entram automaticamente (ou manualmente)
  • Débito   → gestor registra compensação (saída antecipada, folga etc.)
  • Saldo    → créditos − débitos por funcionário
  • Alerta   → saldo acima de LIMITE_ALERTA_HORAS ou crédito com mais de
               LIMITE_DIAS_COMPENSACAO dias sem compensar
"""
import logging
import streamlit as st
import pandas as pd
from datetime import date, datetime, timedelta
from typing import Optional
from utils.db import get_connection
from utils.cache import get_funcionarios_cached, invalidar, TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO

logger = logging.getLogger(__name__)

# ✅ Constantes de política — altere aqui para ajustar os alertas sem tocar na lógica.
# CLT art. 59 §2º: compensação em até 6 meses (≈180 dias).
# Limite de 40h é prática de mercado para acionar alerta preventivo.
LIMITE_ALERTA_HORAS: float = 40.0     # saldo acima deste valor gera aviso
LIMITE_DIAS_COMPENSACAO: int  = 180   # crédito sem compensar além deste prazo gera erro


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

def criar_tabela_banco_horas() -> None:
    """Cria tabelas de banco de horas. Idempotente."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS banco_horas (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT    NOT NULL,
                data             TEXT    NOT NULL,
                tipo             TEXT    NOT NULL CHECK(tipo IN ('CREDITO','DEBITO')),
                horas            REAL    NOT NULL CHECK(horas > 0),
                origem           TEXT    NOT NULL DEFAULT 'MANUAL',
                -- CREDITO: 'EXTRA_50', 'EXTRA_100', 'FERIADO', 'MANUAL'
                -- DEBITO:  'COMPENSACAO', 'FOLGA_COMPENSATORIA', 'MANUAL'
                descricao        TEXT    DEFAULT '',
                aprovado_por     TEXT    DEFAULT '',
                referencia_id    INTEGER DEFAULT NULL,
                -- ID do registro de ponto que gerou o crédito (rastreabilidade)
                created_at       TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_bh_func_data
            ON banco_horas (nome_funcionario, data)
        """)
        # ✅ MEL 1: índice UNIQUE em (nome_funcionario, referencia_id) impede créditos
        # duplicados no banco mesmo em condições de corrida ou duplo clique.
        # SQLite permite múltiplos NULLs em colunas UNIQUE — lançamentos manuais
        # (referencia_id IS NULL) não são afetados; apenas os vindos do ponto são protegidos.
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_bh_ref_unico
            ON banco_horas (nome_funcionario, referencia_id)
            WHERE referencia_id IS NOT NULL
        """)


# ─────────────────────────────────────────────────────────────────────────────
# CRUD
# ─────────────────────────────────────────────────────────────────────────────

def obter_saldo(nome: str) -> float:
    """Retorna saldo atual em horas do funcionário.

    ✅ MEL3 FIX: except agora loga o erro antes de retornar 0.0, tornando
    problemas de schema (tabela ausente, coluna faltando) visíveis nos logs.
    """
    try:
        with get_connection() as conn:
            row = conn.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN tipo='CREDITO' THEN horas ELSE 0 END), 0)
                  - COALESCE(SUM(CASE WHEN tipo='DEBITO'  THEN horas ELSE 0 END), 0)
                FROM banco_horas
                WHERE nome_funcionario = ?
            """, (nome,)).fetchone()
        return round(float(row[0]) if row else 0.0, 2)  # ✅ FIX: garante float mesmo quando SQL retorna int 0
    except Exception as e:
        logger.warning("obter_saldo(%r): falha ao consultar banco de horas — %s", nome, e)
        return 0.0


def registrar_lancamento(
    nome: str,
    tipo: str,        # 'CREDITO' ou 'DEBITO'
    horas: float,
    data: date,
    origem: str = "MANUAL",
    descricao: str = "",
    aprovado_por: str = "",
    referencia_id: Optional[int] = None,
) -> bool:
    """Insere crédito ou débito no banco de horas. Retorna True se OK.

    Quando `referencia_id` é fornecido (crédito originado do ponto), usa
    INSERT OR IGNORE — o índice UNIQUE idx_bh_ref_unico garante idempotência
    mesmo em condição de corrida ou duplo clique. ✅ MEL 1
    """
    # ✅ Validações de entrada
    if tipo not in ("CREDITO", "DEBITO"):
        logger.error("banco_horas.registrar_lancamento: tipo inválido '%s'", tipo)
        return False
    if abs(horas) < 1e-9:  # float-safe zero check
        logger.debug("banco_horas.registrar_lancamento: horas=0 ignorado para %s", nome)
        return True  # silencioso — não é erro mas também não insere
    try:
        # ✅ MEL 1: INSERT OR IGNORE para lançamentos com referencia_id (vindos do ponto)
        # impede duplicatas silenciosamente; lançamentos manuais usam INSERT normal.
        _cmd = "INSERT OR IGNORE" if referencia_id is not None else "INSERT"
        with get_connection() as conn:
            _SQL_CMD = {"INSERT": "INSERT", "INSERT OR IGNORE": "INSERT OR IGNORE"}
            _cmd_safe = _SQL_CMD.get(_cmd, "INSERT")  # nunca interpolação de input externo
            conn.execute(f"""
                {_cmd_safe} INTO banco_horas
                (nome_funcionario, data, tipo, horas, origem, descricao, aprovado_por, referencia_id)
                VALUES (?,?,?,?,?,?,?,?)
            """, (nome, str(data), tipo, round(abs(horas), 2),
                  origem, descricao, aprovado_por, referencia_id))
        return True
    except Exception as e:
        logger.error("banco_horas.registrar_lancamento: %s", e)
        return False


def obter_extrato(nome: str, limit: int = 100) -> pd.DataFrame:
    """Retorna extrato cronológico do funcionário."""
    try:
        with get_connection() as conn:
            return pd.read_sql("""
                SELECT id, data, tipo, horas, origem, descricao, aprovado_por, created_at
                FROM banco_horas
                WHERE nome_funcionario = ?
                ORDER BY data DESC, id DESC
                LIMIT ?
            """, conn, params=[nome, limit])
    except Exception as e:
        logger.warning("banco_horas.obter_extrato(%r): %s", nome, e)
        return pd.DataFrame()


@st.cache_data(ttl=TTL_CURTO, show_spinner=False)
def obter_saldos_todos() -> pd.DataFrame:
    """Retorna saldo de todos os funcionários ativos. Cache de 2 min."""
    try:
        with get_connection() as conn:
            return pd.read_sql("""
                SELECT
                    f.nome,
                    f.funcao,
                    f.equipe,
                    ROUND(
                        COALESCE(SUM(CASE WHEN b.tipo='CREDITO' THEN b.horas ELSE 0 END), 0)
                      - COALESCE(SUM(CASE WHEN b.tipo='DEBITO'  THEN b.horas ELSE 0 END), 0),
                    2) AS saldo_horas
                FROM funcionarios f
                LEFT JOIN banco_horas b ON b.nome_funcionario = f.nome
                WHERE UPPER(TRIM(f.status)) = 'ATIVO'
                GROUP BY f.nome, f.funcao, f.equipe
                ORDER BY saldo_horas DESC
            """, conn)
    except Exception as e:
        logger.warning("banco_horas.obter_saldos_todos: %s", e)
        return pd.DataFrame()


@st.cache_data(ttl=TTL_MEDIO, show_spinner=False)
def creditos_vencendo(dias_limite: int = 180) -> pd.DataFrame:
    """Retorna créditos com mais de `dias_limite` dias sem compensação. Cache de 5 min."""
    corte = str(date.today() - timedelta(days=dias_limite))
    try:
        with get_connection() as conn:
            return pd.read_sql("""
                SELECT nome_funcionario, data, horas, descricao
                FROM banco_horas
                WHERE tipo = 'CREDITO'
                  AND data <= ?
                ORDER BY data ASC
            """, conn, params=[corte])
    except Exception as e:
        logger.warning("banco_horas.creditos_vencendo: %s", e)
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# IMPORTAÇÃO AUTOMÁTICA DE EXTRAS DO PONTO
# ─────────────────────────────────────────────────────────────────────────────

def importar_extras_do_ponto(nome: str, mes: int, ano: int) -> int:
    """
    Lê registros do mês na tabela `registros` e cria créditos no banco de horas
    para as horas extras ainda não importadas.
    Retorna quantidade de lançamentos criados.
    """
    try:
        mes_str = f"{ano}-{mes:02d}"
        with get_connection() as conn:
            # ✅ FIX Bug 4: detecta dinamicamente se a coluna é 'nome' ou 'nome_funcionario'
            # (igual à lógica já usada em registro.py para evitar 0 importações silenciosas)
            _cols_r = [r[1] for r in conn.execute("PRAGMA table_info(registros)").fetchall()]
            _col_nome = "nome_funcionario" if "nome_funcionario" in _cols_r else "nome"

            # DataFrame pelo cursor: pd.read_sql com a conexão do libsql (Turso)
            # emite um UserWarning a cada chamada — e isto roda 1× por funcionário.
            _cur = conn.execute(f"""
                SELECT id, data, extra_50, extra_100
                FROM registros
                WHERE {_col_nome} = ?
                  AND strftime('%Y-%m', data) = ?
                  AND (extra_50 > 0 OR extra_100 > 0)
            """, (nome, mes_str))
            df = pd.DataFrame(_cur.fetchall(), columns=[d[0] for d in _cur.description])

            if df.empty:
                return 0

            # IDs já importados para este funcionário
            importados = conn.execute("""
                SELECT referencia_id FROM banco_horas
                WHERE nome_funcionario = ? AND referencia_id IS NOT NULL
            """, (nome,)).fetchall()
            ids_importados = {r[0] for r in importados}

            novos = []
            for _, row in df.iterrows():
                if int(row["id"]) in ids_importados:
                    continue
                data_ref = pd.to_datetime(row["data"]).date()
                total_extras = float(row.get("extra_50", 0)) + float(row.get("extra_100", 0))
                if total_extras <= 0:
                    continue
                novos.append((
                    nome, str(data_ref), "CREDITO", round(abs(total_extras), 2), "EXTRA_PONTO",
                    f"Importado do ponto {data_ref} (H50={row.get('extra_50',0):.2f} H100={row.get('extra_100',0):.2f})",
                    "", int(row["id"]),
                ))

            # Grava todos na MESMA conexão, num único INSERT multi-linha — antes era
            # registrar_lancamento() por linha (1 conexão = 1 ida ao Turso cada).
            # Roda 1×/hora em background pelo auto-sync do ponto.
            for i in range(0, len(novos), 200):
                lote = novos[i:i + 200]
                conn.execute(
                    "INSERT OR IGNORE INTO banco_horas "
                    "(nome_funcionario, data, tipo, horas, origem, descricao, aprovado_por, referencia_id) "
                    "VALUES " + ",".join(["(?,?,?,?,?,?,?,?)"] * len(lote)),
                    [v for ln in lote for v in ln],
                )
        return len(novos)
    except Exception as e:
        logger.error("importar_extras_do_ponto: %s", e)
        return 0


def _listar_funcionarios_ativos() -> list:
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome FROM funcionarios WHERE UPPER(TRIM(status))='ATIVO' ORDER BY nome"
            ).fetchall()
        return [r[0] for r in rows]
    except Exception:
        return []


def importar_extras_todos_funcionarios(mes: int, ano: int) -> dict:
    """
    FEATURE 5 — Importação automática em lote para todos os funcionários ativos.
    Percorre todos os ativos e importa horas extras do ponto para o banco de horas.

    Returns:
        dict com 'total_lancamentos', 'funcionarios_com_extras', 'funcionarios_sem_extras'
    """
    funcionarios = _listar_funcionarios_ativos()
    total = 0
    com_extras = []
    sem_extras = []

    for nome in funcionarios:
        n = importar_extras_do_ponto(nome, mes, ano)
        if n > 0:
            total += n
            com_extras.append((nome, n))
        else:
            sem_extras.append(nome)

    logger.info(
        "banco_horas.importar_lote: %d/%d funcionários com extras em %02d/%d — %d lançamentos",
        len(com_extras), len(funcionarios), mes, ano, total
    )

    # ✅ SUG 4: registra o fechamento em lote na auditoria.
    # Sem isso, não havia rastro de quem/quando executou o fechamento de mês.
    try:
        from utils.audit import audit
        audit.registrar_evento(
            operacao="IMPORT_EXTRAS_LOTE",
            descricao=(
                f"Importação em lote banco de horas {mes:02d}/{ano} — "
                f"{len(com_extras)}/{len(funcionarios)} funcionários | "
                f"{total} lançamentos criados"
            ),
        )
    except Exception as _e_aud_bh:
        logger.debug("banco_horas: auditoria lote falhou — %s", _e_aud_bh)

    return {
        "total_lancamentos": total,
        "funcionarios_com_extras": com_extras,
        "funcionarios_sem_extras": sem_extras,
    }


# ─────────────────────────────────────────────────────────────────────────────
# INTERFACE STREAMLIT — implementação em utils/banco_horas_ui.py
# ─────────────────────────────────────────────────────────────────────────────

def aba_banco_horas() -> None:
    """Facade — implementação em utils/banco_horas_ui.py."""
    try:
        from utils.banco_horas_ui import aba_banco_horas as _fn
    except ImportError:
        from banco_horas_ui import aba_banco_horas as _fn
    _fn()


