# -*- coding: utf-8 -*-
"""
utils/ocorrencias_db.py
========================
Constantes, schema e helpers de banco de dados para o módulo de Ocorrências.

Extraído de ocorrencias.py (2026.4) para separar responsabilidades:
  • Constantes: TIPOS_OCORRENCIA, GRAVIDADES, TIPOS_ADVERTENCIA, LIMITE_ALERTA
  • Criação de tabelas (idempotente — executado no import)
  • Migração de artigo_violado
  • Helpers: _listar_funcionarios_ativos, _contagem_advertencias, _df_to_excel, etc.

Importado por ocorrencias_pdf.py e ocorrencias.py.
"""
from __future__ import annotations

import io
import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd

from utils.db import get_connection

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────────────────────────────────────

TIPOS_OCORRENCIA = [
    "Advertência Verbal",
    "Advertência Escrita",
    "Suspensão",
    "Elogio / Reconhecimento",
    "Ocorrência Geral",
    "Falta Injustificada",
    "Atraso Recorrente",
    "Descumprimento de Norma",
    "Conflito Interpessoal",
    "Dano ao Patrimônio",
    "Acidente de Trabalho",
]

GRAVIDADES = {
    "Advertência Verbal":       ("🟡", "Baixa",  "#F9A825"),
    "Advertência Escrita":      ("🟠", "Média",  "#E65100"),
    "Suspensão":                ("🔴", "Alta",   "#C62828"),
    "Elogio / Reconhecimento":  ("🟢", "—",      "#2E7D32"),
    "Ocorrência Geral":         ("⚪", "Info",   "#546E7A"),
    "Falta Injustificada":      ("🟠", "Média",  "#E65100"),
    "Atraso Recorrente":        ("🟡", "Baixa",  "#F9A825"),
    "Descumprimento de Norma":  ("🟠", "Média",  "#E65100"),
    "Conflito Interpessoal":    ("🟠", "Média",  "#E65100"),
    "Dano ao Patrimônio":       ("🔴", "Alta",   "#C62828"),
    "Acidente de Trabalho":     ("🔴", "Alta",   "#C62828"),
}

# Advertências que contam para o limite de risco de justa causa
TIPOS_ADVERTENCIA = {
    "Advertência Verbal", "Advertência Escrita",
    "Suspensão", "Falta Injustificada",
}
LIMITE_ALERTA = 3   # ≥ 3 advertências → alerta de risco


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

def _criar_tabela() -> None:
    """Cria a tabela de ocorrências. Idempotente."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ocorrencias (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT    NOT NULL,
                data_ocorrencia  TEXT    NOT NULL,
                tipo             TEXT    NOT NULL,
                gravidade        TEXT    NOT NULL DEFAULT 'Média',
                descricao        TEXT    NOT NULL DEFAULT '',
                providencia      TEXT    DEFAULT '',
                responsavel      TEXT    DEFAULT '',
                testemunhas      TEXT    DEFAULT '',
                dias_suspensao   INTEGER DEFAULT 0,
                artigo_violado   TEXT    DEFAULT '',
                -- Ex.: "CLT art. 482, alínea b" ou "Regulamento Interno §12"
                ciencia_func     INTEGER DEFAULT 0,
                -- 1 = funcionário assinou ciência, 0 = recusou/pendente
                arquivo_bytes    BLOB,
                arquivo_nome     TEXT    DEFAULT '',
                arquivo_tipo     TEXT    DEFAULT '',
                observacao       TEXT    DEFAULT '',
                status           TEXT    DEFAULT 'Ativo',
                -- 'Ativo' | 'Cancelado' | 'Cumprido'
                created_at       TEXT    DEFAULT (datetime('now','localtime')),
                updated_at       TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_oco_func_data
            ON ocorrencias (nome_funcionario, data_ocorrencia)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_oco_tipo
            ON ocorrencias (tipo)
        """)


# ✅ FIX 7: chamada única no import do módulo — garante que a tabela existe
# antes de qualquer uso, sem repetir CREATE TABLE em cada render da aba.
try:
    _criar_tabela()
except Exception as _e_schema:
    logger.warning("ocorrencias: falha ao criar tabela no import: %s", _e_schema)

# ── Migração: artigo_violado (adicionado em 2026.4) ──────────────────────────
try:
    from utils.db import adicionar_coluna_se_nao_existe, verificar_coluna_existe
    with get_connection() as _conn_mig:
        if not verificar_coluna_existe(_conn_mig, "ocorrencias", "artigo_violado"):
            adicionar_coluna_se_nao_existe(
                _conn_mig, "ocorrencias", "artigo_violado", "TEXT DEFAULT ''"
            )
            logger.info("ocorrencias: coluna artigo_violado adicionada via migração.")
except Exception as _e_mig:
    logger.warning("ocorrencias: migração artigo_violado — %s", _e_mig)

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _listar_funcionarios_ativos() -> list[str]:
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome FROM funcionarios WHERE UPPER(TRIM(COALESCE(status,''))) NOT IN "
                "('DEMITIDO','INATIVO') ORDER BY nome"
            ).fetchall()
        return [r[0] for r in rows]
    except Exception as e:
        logger.warning("ocorrencias._listar_funcionarios_ativos: %s", e)
        return []


def _listar_todos_funcionarios() -> list[str]:
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome FROM funcionarios ORDER BY nome"
            ).fetchall()
        return [r[0] for r in rows]
    except Exception as e:
        logger.warning("ocorrencias._listar_todos_funcionarios: %s", e)
        return []


def _contagem_advertencias(nome: str) -> int:
    """Conta advertências e suspensões ativas do funcionário."""
    try:
        with get_connection() as conn:
            r = conn.execute(
                """SELECT COUNT(*) FROM ocorrencias
                   WHERE nome_funcionario = ?
                     AND tipo IN ('Advertência Verbal','Advertência Escrita',
                                  'Suspensão','Falta Injustificada')
                     AND UPPER(TRIM(COALESCE(status,''))) = 'ATIVO'""",
                (nome,),
            ).fetchone()
        return int(r[0]) if r else 0
    except Exception as _e:
        logger.warning("_contagem_advertencias(%s): %s", nome, _e)
        return 0


def _icone_tipo(tipo: str) -> str:
    emoji, _, _ = GRAVIDADES.get(tipo, ("⚪", "Info", "#546E7A"))
    return emoji


def _df_to_excel(df: pd.DataFrame, sheet: str = "Ocorrências") -> bytes:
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



def _criar_tabela_boletinhos() -> None:
    """Cria tabela de boletinhos de acidente. Idempotente."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS boletinhos_acidente (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                data_ocorrencia     TEXT NOT NULL,
                horario             TEXT DEFAULT '',
                setor               TEXT DEFAULT '',
                local               TEXT DEFAULT '',
                equipamento         TEXT DEFAULT '',
                func_responsavel    TEXT DEFAULT '',
                nome_causador       TEXT DEFAULT '',
                matricula           TEXT DEFAULT '',
                funcao              TEXT DEFAULT '',
                frota               TEXT DEFAULT '',
                km                  TEXT DEFAULT '',
                historico           TEXT DEFAULT '',
                testemunha1         TEXT DEFAULT '',
                testemunha2         TEXT DEFAULT '',
                chefia              TEXT DEFAULT '',
                resp_descricao      TEXT DEFAULT '',
                status              TEXT DEFAULT 'Ativo',
                created_at          TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_bolet_data
            ON boletinhos_acidente (data_ocorrencia)
        """)


try:
    _criar_tabela_boletinhos()
except Exception as _e_b:
    logger.warning("ocorrencias: falha ao criar tabela boletinhos: %s", _e_b)


# ─────────────────────────────────────────────────────────────────────────────
# TABELA DE HISTÓRICO DE EDIÇÕES
# ─────────────────────────────────────────────────────────────────────────────

def _criar_tabela_edicoes() -> None:
    """
    Cria a tabela de auditoria de edições de ocorrências. Idempotente.

    Cada linha representa uma alteração de campo em uma ocorrência:
      - quem editou (editado_por)
      - quando (editado_em)
      - qual campo mudou (campo)
      - valor anterior e novo (valor_anterior / valor_novo)
    """
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ocorrencias_edicoes (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                ocorrencia_id   INTEGER NOT NULL,
                campo           TEXT    NOT NULL DEFAULT '',
                valor_anterior  TEXT    DEFAULT '',
                valor_novo      TEXT    DEFAULT '',
                editado_por     TEXT    NOT NULL DEFAULT '',
                editado_em      TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
                observacao      TEXT    DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_oc_ed_oc_id
            ON ocorrencias_edicoes (ocorrencia_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_oc_ed_editado_em
            ON ocorrencias_edicoes (editado_em DESC)
        """)


try:
    _criar_tabela_edicoes()
except Exception as _e_ed:
    logger.warning("ocorrencias: falha ao criar tabela edicoes: %s", _e_ed)


def registrar_edicao(
    ocorrencia_id: int,
    campo: str,
    valor_anterior: str,
    valor_novo: str,
    editado_por: str,
    observacao: str = "",
) -> bool:
    """
    Grava uma linha no log de edições da ocorrência.

    Args:
        ocorrencia_id:  ID da ocorrência alterada.
        campo:          Nome do campo alterado (ex.: "status", "descricao").
        valor_anterior: Valor antes da alteração.
        valor_novo:     Valor após a alteração.
        editado_por:    Login ou nome do usuário que fez a alteração.
        observacao:     Comentário opcional sobre o motivo da edição.

    Returns:
        True se gravado com sucesso, False caso contrário.
    """
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO ocorrencias_edicoes
                   (ocorrencia_id, campo, valor_anterior, valor_novo,
                    editado_por, editado_em, observacao)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    int(ocorrencia_id),
                    str(campo),
                    str(valor_anterior) if valor_anterior is not None else "",
                    str(valor_novo)     if valor_novo     is not None else "",
                    str(editado_por),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    str(observacao),
                ),
            )
        return True
    except Exception as e:
        logger.warning("registrar_edicao(id=%s, campo=%s): %s", ocorrencia_id, campo, e)
        return False


def obter_historico_edicoes(ocorrencia_id: int) -> pd.DataFrame:
    """
    Retorna o histórico de edições de uma ocorrência como DataFrame,
    ordenado do mais recente para o mais antigo.

    Colunas: campo, valor_anterior, valor_novo, editado_por, editado_em, observacao
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT campo, valor_anterior, valor_novo,
                          editado_por, editado_em, observacao
                   FROM ocorrencias_edicoes
                   WHERE ocorrencia_id = ?
                   ORDER BY editado_em DESC""",
                conn,
                params=[int(ocorrencia_id)],
            )
    except Exception as e:
        logger.warning("obter_historico_edicoes(id=%s): %s", ocorrencia_id, e)
        return pd.DataFrame()

