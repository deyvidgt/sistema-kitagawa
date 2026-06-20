# -*- coding: utf-8 -*-
"""
utils/db_registros.py
=====================
CRUD de registros de ponto e funções de estatística — extraído de db.py.

Cobre as tabelas: registros, registros_ponto, ponto_registros, ferias.
Nenhuma dependência de Streamlit.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Tuple

import pandas as pd

try:
    from utils.db_core import get_connection, _hora_valida
except ImportError:
    from db_core import get_connection, _hora_valida

logger = logging.getLogger(__name__)


def _get_audit():
    """Lazy import — evita circular import com utils.db."""
    try:
        from utils.audit import audit
    except ImportError:
        from audit import audit
    return audit


def _get_jornada_padrao() -> float:
    try:
        from utils.calculos import JORNADA_PADRAO
        return JORNADA_PADRAO
    except Exception:
        return 8.0


# ─────────────────────────────────────────────────────────────────────────────
# PONTO_REGISTROS (tabela OCR/Dashboard)
# ─────────────────────────────────────────────────────────────────────────────

def get_ponto_registros(
    nome: Optional[str] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
) -> pd.DataFrame:
    """Retorna registros de ponto simples (tabela ponto_registros)."""
    where, params = [], []
    if nome:
        where.append("nome=?");      params.append(nome)
    if data_inicio:
        where.append("data>=?");     params.append(data_inicio)
    if data_fim:
        where.append("data<=?");     params.append(data_fim)
    suffix = (" WHERE " + " AND ".join(where)) if where else ""
    query  = f"SELECT * FROM ponto_registros{suffix} ORDER BY data DESC, nome"
    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=params)


def inserir_ponto_registro(dados: Dict[str, Any]) -> bool:
    """Insere/atualiza registro na tabela ponto_registros (UPSERT)."""
    try:
        with get_connection() as conn:
            dados["updated_at"] = datetime.now().isoformat()
            dados.setdefault("created_at", datetime.now().isoformat())
            colunas       = ", ".join(dados.keys())
            placeholders  = ", ".join(["?"] * len(dados))
            update_clause = ", ".join(f"{k}=excluded.{k}" for k in dados.keys())
            conn.execute(
                f"INSERT INTO ponto_registros ({colunas}) VALUES ({placeholders}) "
                f"ON CONFLICT(nome, data) DO UPDATE SET {update_clause}",
                list(dados.values()),
            )
            row = conn.execute(
                "SELECT id FROM ponto_registros WHERE nome=? AND data=?",
                (dados["nome"], dados["data"]),
            ).fetchone()
            _get_audit().registrar_criacao("ponto_registros", row[0] if row else 0, dados)
            logger.info("Ponto registrado: %s - %s", dados["nome"], dados["data"])
            return True
    except Exception as e:
        logger.error("Erro ao inserir ponto: %s", e)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# REGISTROS (tabela principal do sistema)
# ─────────────────────────────────────────────────────────────────────────────

# Conjunto canônico de colunas da tabela `registros`
_COLUNAS_REGISTROS = frozenset({
    "nome", "data", "entrada", "saida",
    "almoco_ida", "almoco_retorno",
    "normal", "extra_50", "extra_100",
    "adicional_noturno", "total_horas",
    "intervalo", "observacao",
    "created_at", "updated_at",
})


def get_registros(
    nome: Optional[str] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
) -> pd.DataFrame:
    """Retorna registros com cálculos de horas (tabela registros)."""
    where, params = [], []
    if nome:
        where.append("nome=?");      params.append(nome)
    if data_inicio:
        where.append("data>=?");     params.append(data_inicio)
    if data_fim:
        where.append("data<=?");     params.append(data_fim)
    suffix = (" WHERE " + " AND ".join(where)) if where else ""
    query  = f"SELECT * FROM registros{suffix} ORDER BY data DESC, nome"
    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=params)


def inserir_registro(conn: sqlite3.Connection, dados: Dict[str, Any]) -> bool:
    """Insere nas tabelas registros_ponto (legado) E registros (principal).

    Args:
        conn: conexão SQLite aberta (repassada pelo chamador para garantir atomicidade)
        dados: campos do registro

    Returns:
        True em caso de sucesso, False caso contrário.
    """
    try:
        agora = datetime.now().isoformat()

        # Valida campos de hora antes de qualquer escrita
        campos_hora = {
            "entrada":        dados.get("entrada"),
            "saida":          dados.get("saida"),
            "almoco_ida":     dados.get("almoco_ida"),
            "almoco_retorno": dados.get("almoco_retorno"),
        }
        invalidos = [c for c, v in campos_hora.items() if not _hora_valida(v)]
        if invalidos:
            logger.error("inserir_registro: hora inválida nos campos %s", invalidos)
            return False

        dados_limpos = dict(dados)
        dados_limpos["updated_at"] = agora
        dados_limpos.setdefault("created_at", agora)

        cursor = conn.cursor()

        # 1. registros_ponto (compatibilidade legado)
        colunas      = ", ".join(dados_limpos.keys())
        placeholders = ", ".join(["?"] * len(dados_limpos))
        update_cl    = ", ".join(
            f"{k}=excluded.{k}" for k in dados_limpos.keys()
            if k not in ("id", "created_at")
        )
        cursor.execute(
            f"INSERT INTO registros_ponto ({colunas}) VALUES ({placeholders}) "
            f"ON CONFLICT(nome, data) DO UPDATE SET {update_cl}",
            list(dados_limpos.values()),
        )

        # 2. registros (tabela principal)
        dados_reg    = {k: v for k, v in dados_limpos.items() if k in _COLUNAS_REGISTROS}
        cols_r       = ", ".join(dados_reg.keys())
        ph_r         = ", ".join(["?"] * len(dados_reg))
        update_cl_r  = ", ".join(
            f"{k}=excluded.{k}" for k in dados_reg.keys()
            if k not in ("id", "created_at")
        )
        cursor.execute(
            f"INSERT INTO registros ({cols_r}) VALUES ({ph_r}) "
            f"ON CONFLICT(nome, data) DO UPDATE SET {update_cl_r}",
            list(dados_reg.values()),
        )

        return True
    except Exception as e:
        logger.error("Erro ao inserir registro: %s", e, exc_info=True)
        return False


def atualizar_registro_ponto(
    id_registro: int,
    novo_total: float,
    nova_normal: float,
    extra_50: float,
    extra_100: float,
    novo_intervalo: float = 0.0,
) -> bool:
    """Atualiza horas calculadas nas duas tabelas de ponto."""
    try:
        sql   = "SET total_horas=?, normal=?, extra_50=?, extra_100=?, intervalo=? WHERE id=?"
        params = (novo_total, nova_normal, extra_50, extra_100, novo_intervalo, id_registro)
        with get_connection() as conn:
            conn.execute(f"UPDATE registros_ponto {sql}", params)
            conn.execute(f"UPDATE registros {sql}", params)
        logger.info("Registro %s atualizado.", id_registro)
        return True
    except Exception as e:
        logger.error("Erro ao atualizar registro %s: %s", id_registro, e)
        return False


def atualizar_horarios_ponto(
    id_registro: int,
    entrada: Optional[str],
    almoco_ida: Optional[str],
    almoco_retorno: Optional[str],
    saida: Optional[str],
) -> None:
    """Atualiza horários brutos de um registro em registros_ponto E registros.

    ✅ FIX: a versão anterior atualizava apenas `registros_ponto`, deixando
    a tabela principal `registros` com horários desatualizados. Relatórios,
    holerites e cálculos de pagamento lêem de `registros` — a divergência
    causava valores incorretos de horas extras e adicional noturno após edição.
    """
    # ✅ FIX: variável `params` era criada mas nunca usada — os valores eram
    # passados inline nas duas chamadas execute(). Removida para evitar confusão.
    agora = datetime.now().isoformat()
    with get_connection() as conn:
        conn.execute(
            "UPDATE registros_ponto "
            "SET entrada=?, almoco_ida=?, almoco_retorno=?, saida=?, updated_at=? "
            "WHERE id=?",
            (entrada, almoco_ida, almoco_retorno, saida, agora, id_registro),
        )
        # Sincroniza também com a tabela principal de cálculos
        conn.execute(
            "UPDATE registros "
            "SET entrada=?, almoco_ida=?, almoco_retorno=?, saida=?, updated_at=? "
            "WHERE id=?",
            (entrada, almoco_ida, almoco_retorno, saida, agora, id_registro),
        )
    logger.info("Horários do registro %s atualizados em ambas as tabelas.", id_registro)


def listar_registros_ponto(limite: int = 5000) -> pd.DataFrame:
    """Retorna registros de ponto mais recentes (limitado para performance)."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT * FROM registros_ponto ORDER BY data DESC LIMIT ?",
                conn, params=[limite],
            )
    except Exception as e:
        logger.error("Erro ao ler registros de ponto: %s", e)
        return pd.DataFrame()


def listar_registros_por_filtro(nome_funcionario: str, mes: int, ano: int) -> pd.DataFrame:
    """Registros mensais de um funcionário para relatório.

    Usa BETWEEN com datas ISO (YYYY-MM-DD) para que o índice
    idx_registros_ponto_nome_data seja utilizado pelo SQLite.
    strftime() em WHERE impede uso de índice (full-table scan).
    """
    try:
        import calendar
        _, ultimo_dia = calendar.monthrange(ano, mes)
        data_ini = f"{ano}-{mes:02d}-01"
        data_fim = f"{ano}-{mes:02d}-{ultimo_dia:02d}"
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT * FROM registros_ponto
                   WHERE nome=? AND data BETWEEN ? AND ?
                   ORDER BY data ASC""",
                conn, params=(nome_funcionario, data_ini, data_fim),
            )
    except Exception as e:
        logger.error("Erro ao filtrar registros: %s", e)
        return pd.DataFrame()


def deletar_registro(nome: str, data: str) -> bool:
    """Remove um registro de ponto de ambas as tabelas (registros + registros_ponto).

    ✅ FIX: a versão anterior deletava apenas de `registros`, deixando o registro
    órfão em `registros_ponto`. Isso causava reapareção do registro após sincronização
    ou recálculo em lote, pois sincronizar_ponto_para_registros recopia de registros_ponto.
    """
    try:
        with get_connection() as conn:
            conn.execute("DELETE FROM registros WHERE nome=? AND data=?", (nome, data))
            conn.execute("DELETE FROM registros_ponto WHERE nome=? AND data=?", (nome, data))
            _get_audit().registrar_exclusao("registros", 0, {"nome": nome, "data": data})
            logger.info("Registro deletado de ambas as tabelas: %s - %s", nome, data)
            return True
    except Exception as e:
        logger.error("Erro ao deletar registro: %s", e)
        return False


def sincronizar_ponto_para_registros(nome: str, data: str) -> bool:
    """Copia dados de ponto_registros → registros para cálculo e análises."""
    try:
        with get_connection() as conn:
            df = pd.read_sql_query(
                "SELECT * FROM ponto_registros WHERE nome=? AND data=?",
                conn, params=[nome, data],
            )
            if df.empty:
                return False
            ponto = df.iloc[0]
            return inserir_registro(conn, {
                "nome":       ponto["nome"],
                "data":       ponto["data"],
                "entrada":    ponto["entrada"],
                "saida":      ponto["saida"],
                "total_horas": ponto["total_horas"],
                "observacao": "Sincronizado de ponto_registros",
            })
    except Exception as e:
        logger.error("Erro ao sincronizar: %s", e)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# CÁLCULO DE JORNADA
# ─────────────────────────────────────────────────────────────────────────────

def calcular_jornada(row: Dict[str, Any]) -> Tuple[float, float]:
    """Calcula horas trabalhadas e extras a partir dos horários do registro.

    Returns:
        (horas_trabalhadas, horas_extras)
    """
    def _parse(texto: str) -> datetime:
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                return datetime.strptime(str(texto).strip(), fmt)
            except ValueError:
                continue
        raise ValueError(f"Formato inválido: {texto}")

    try:
        ent = _parse(row["entrada"])
        sai = _parse(row["saida"])
        if sai <= ent:
            sai += timedelta(days=1)

        alm_ida = row.get("almoco_ida")
        alm_ret = row.get("almoco_retorno")
        if alm_ida and alm_ret:
            ai = _parse(alm_ida)
            ar = _parse(alm_ret)
            if ar <= ai:
                ar += timedelta(days=1)
            intervalo = ar - ai
        else:
            bruto_h   = (sai - ent).total_seconds() / 3600
            intervalo = timedelta(hours=1) if bruto_h >= 4.0 else timedelta(0)

        total_h = ((sai - ent) - intervalo).total_seconds() / 3600
        extras  = max(0.0, total_h - _get_jornada_padrao())
        return round(total_h, 2), round(extras, 2)
    except Exception as e:
        logger.error("Erro no cálculo de jornada: %s", e)
        return 0.0, 0.0


# ─────────────────────────────────────────────────────────────────────────────
# ESTATÍSTICAS E RELATÓRIOS
# ─────────────────────────────────────────────────────────────────────────────

def get_estatisticas_funcionario(nome: str, data_inicio: str, data_fim: str) -> pd.DataFrame:
    """Estatísticas de horas de um funcionário em um intervalo de datas."""
    with get_connection() as conn:
        return pd.read_sql_query(
            """SELECT COUNT(*) as dias_trabalhados,
                      SUM(normal) as total_normal,
                      SUM(extra_50) as total_extra_50,
                      SUM(extra_100) as total_extra_100,
                      SUM(adicional_noturno) as total_noturno,
                      SUM(total_horas) as total_horas
               FROM registros WHERE nome=? AND data>=? AND data<=?""",
            conn, params=[nome, data_inicio, data_fim],
        )


def get_resumo_mensal(mes: int, ano: int) -> pd.DataFrame:
    """Resumo mensal de horas de todos os funcionários.

    Usa BETWEEN com datas ISO para aproveitar o índice idx_registros_nome_data.
    """
    import calendar
    _, ultimo_dia = calendar.monthrange(ano, mes)
    data_ini = f"{ano}-{mes:02d}-01"
    data_fim = f"{ano}-{mes:02d}-{ultimo_dia:02d}"
    with get_connection() as conn:
        return pd.read_sql_query(
            """SELECT nome,
                      COUNT(*) as dias_trabalhados,
                      SUM(total_horas) as total_horas,
                      SUM(extra_50) as horas_extra_50,
                      SUM(extra_100) as horas_extra_100
               FROM registros
               WHERE data BETWEEN ? AND ?
               GROUP BY nome ORDER BY nome""",
            conn, params=[data_ini, data_fim],
        )


def verificar_se_e_ferias(nome_func: str, data_verificar: str) -> bool:
    """Retorna True se a data cai dentro de algum período de férias do funcionário."""
    with get_connection() as conn:
        resultado = conn.execute(
            """SELECT COUNT(*) FROM ferias
               WHERE nome_funcionario=? AND ? BETWEEN data_inicio AND data_fim""",
            (nome_func, str(data_verificar)),
        ).fetchone()
        return bool(resultado and resultado[0] > 0)
