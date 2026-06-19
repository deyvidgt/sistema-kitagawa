# -*- coding: utf-8 -*-
"""
abas/dashboard_dados.py
========================
Constantes visuais e funções de busca de dados (cacheadas) para o Dashboard.

Extraído de dashboard.py (2026.4) para separar responsabilidades:
  • Paleta de cores e constantes visuais Kitagawa
  • Consultas ao banco cacheadas com st.cache_data (TTL 5-10 min)
  • Sem dependência de funções de gráfico ou UI

Importado por dashboard_graficos.py e dashboard.py.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.cache import TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO
except ImportError:
    from db import get_connection
    from cache import TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# PALETA KITAGAWA
# ─────────────────────────────────────────────────────────────────────────────
_AZUL       = "#1F4E79"
_AZUL_MED   = "#2E75B6"
_AZUL_CLA   = "#9DC3E6"
_VERDE      = "#2E7D32"
_LARANJA    = "#E65100"
_VERMELHO   = "#C62828"
_CINZA      = "#546E7A"
_AMARELO    = "#F9A825"

_CORES_STATUS = {
    "Trabalho":  _VERDE,
    "Folga":     _AZUL_CLA,
    "Férias":    "#7B1FA2",
    "Atestado":  _LARANJA,
    "Falta":     _VERMELHO,
    "Dispensa":  _AMARELO,
}
_PLOTLY_TEMPLATE = "plotly_white"

# ─────────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────────
# BUSCA DE DADOS (cacheada 5 min)
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=TTL_DIARIO, show_spinner=False)
def _expr_salario() -> str:
    """Detecta schema e retorna expressão COALESCE correta para salário.

    Schema local (v2): coluna `salario_base` apenas.
    Schema produção (v3.1): pode ter `salario` legado + `salario_base`.
    """
    try:
        with get_connection() as conn:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
        if "salario" in cols and "salario_base" in cols:
            return "COALESCE(salario_base, salario, 0)"
        elif "salario_base" in cols:
            return "COALESCE(salario_base, 0)"
        elif "salario" in cols:
            return "COALESCE(salario, 0)"
        return "0"
    except Exception:
        return "COALESCE(salario_base, 0)"


@st.cache_data(ttl=TTL_MEDIO, show_spinner=False)
def _dados_funcionarios() -> pd.DataFrame:
    # ✅ FIX BUG 3: try/except adicionado — sem ele, erro de banco expõe traceback na UI
    sal = _expr_salario()
    try:
        with get_connection() as conn:
            return pd.read_sql(
                f"""SELECT nome, {sal} AS salario_base,
                          turno, equipe, funcao, tipo_escala, status
                   FROM funcionarios
                   WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')
                   ORDER BY nome""",
                conn,
            )
    except Exception as e:
        logger.warning("_dados_funcionarios: %s", e)
        return pd.DataFrame()


@st.cache_data(ttl=TTL_MEDIO, show_spinner=False)
def _dados_registros(dias: int = 180) -> pd.DataFrame:
    # ✅ FIX BUG 3: try/except adicionado
    corte = (date.today() - timedelta(days=dias)).strftime("%Y-%m-%d")
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT nome, data, normal, extra_50, extra_100,
                          adicional_noturno, total_horas
                   FROM registros
                   WHERE data >= ?
                   ORDER BY data, nome""",
                conn, params=[corte],
            )
    except Exception as e:
        logger.warning("_dados_registros: %s", e)
        return pd.DataFrame()


@st.cache_data(ttl=TTL_MEDIO, show_spinner=False)
def _dados_escala(dias: int = 180) -> pd.DataFrame:  # ✅ MEL 2: 60→180 alinha com _dados_registros
    # ✅ FIX: faltava try/except — se a tabela 'escala' não existir (banco novo ou migração
    # ainda não executada), a exceção propagava e derrubava o dashboard inteiro.
    corte = (date.today() - timedelta(days=dias)).strftime("%Y-%m-%d")
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT nome, data, status FROM escala WHERE data >= ? ORDER BY data",
                conn, params=[corte],
            )
    except Exception as e:
        logger.warning("_dados_escala: %s", e)
        return pd.DataFrame(columns=["nome", "data", "status"])


@st.cache_data(ttl=TTL_MEDIO, show_spinner=False)
def _dados_banco_horas() -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT nome_funcionario AS nome,
                          SUM(CASE WHEN tipo='CREDITO' THEN horas ELSE 0 END) -
                          SUM(CASE WHEN tipo='DEBITO'  THEN horas ELSE 0 END) AS saldo
                   FROM banco_horas GROUP BY nome_funcionario""",
                conn,
            )
    except Exception:
        return pd.DataFrame(columns=["nome", "saldo"])


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────



# ─────────────────────────────────────────────────────────────────────────────
# HISTÓRICO 12 MESES (cacheado 10 min)
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=TTL_LONGO, show_spinner=False)  # ✅ FIX: movido de _grafico_comparativo_12m (renderização) para cá (dados)
def _dados_historico_12m() -> pd.DataFrame:
    """
    Consolida por mês/ano: total_faltas, total_extras (h), custo_extras (R$),
    custo_folha (R$) para todos os funcionários ativos.
    Retorna os últimos 12 meses com dados.
    """
    # from datetime import date  # redundante: já importado no topo
    hoje = date.today()
    # Janela: 13 meses para garantir 12 completos
    data_corte = f"{hoje.year - 1}-{hoje.month:02d}-01"

    try:
        with get_connection() as conn:
            df_r = pd.read_sql(
                """
                SELECT
                    strftime('%Y-%m', data)                          AS mes_ano,
                    COUNT(DISTINCT nome)                             AS funcionarios,
                    SUM(CASE WHEN (COALESCE(entrada,'')=''
                                  OR LOWER(COALESCE(observacao,'')) LIKE '%falta%')
                             AND LOWER(COALESCE(observacao,'')) NOT LIKE '%folga%'
                             AND LOWER(COALESCE(observacao,'')) NOT LIKE '%férias%'
                             THEN 1 ELSE 0 END)                     AS total_faltas,
                    SUM(COALESCE(extra_50, 0) + COALESCE(extra_100, 0)) AS total_extras_h,
                    SUM(COALESCE(normal, 0))                         AS total_normal_h
                FROM registros
                WHERE data >= ?
                GROUP BY mes_ano
                ORDER BY mes_ano ASC
                """,
                conn, params=[data_corte],
            )
            _sal = _expr_salario()
            df_f = pd.read_sql(
                f"SELECT {_sal} AS salario_base FROM funcionarios WHERE UPPER(TRIM(COALESCE(status,'')))='ATIVO'",
                conn,
            )
    except Exception as e:
        logger.warning("_dados_historico_12m: %s", e)
        return pd.DataFrame()

    if df_r.empty:
        return pd.DataFrame()

    # Custo médio por hora (média de todos os ativos)
    try:
        sal_medio = float(df_f["salario_base"].mean() or 0)
        vh = sal_medio / 220
    except Exception:
        vh = 0.0

    df_r["custo_extras"]  = df_r["total_extras_h"] * vh * 1.5
    df_r["custo_folha"]   = df_r["funcionarios"]   * sal_medio + df_r["custo_extras"]

    # Formata rótulo do mês
    meses_abrev = ["Jan","Fev","Mar","Abr","Mai","Jun",
                   "Jul","Ago","Set","Out","Nov","Dez"]
    def _rotulo(my: str) -> str:
        try:
            a, m = my.split("-")
            return f"{meses_abrev[int(m)-1]}/{a[2:]}"
        except Exception:
            return my

    df_r["rotulo"] = df_r["mes_ano"].apply(_rotulo)
    return df_r.tail(12).reset_index(drop=True)


