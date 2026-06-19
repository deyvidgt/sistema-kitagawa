# -*- coding: utf-8 -*-
"""
abas/relatorios_dados.py
=========================
Consultas ao banco cacheadas para o módulo de Relatórios — Sistema Kitagawa.

Extraído de relatorios.py para separar responsabilidades:
  • Sem dependência de Streamlit UI (apenas st.cache_data)
  • Reutilizável por aba_relatorios() e pagina_dashboard_pessoal()

Importado por relatorios.py e relatorios_extra.py.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st


# ─────────────────────────────────────────────────────────────────────────────
# CONSULTAS CACHEADAS (TTL 5 min — evita SELECT desnecessário a cada clique)
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def _carregar_registros_funcionario(nome: str) -> pd.DataFrame:
    """Retorna todos os registros de ponto de um funcionário (cacheado 5 min).

    A coluna canônica da tabela registros é 'nome' (normalizada pela migração 2.6).
    O workaround PRAGMA table_info() foi removido — o schema é garantido pelo
    sistema de migrações ao inicializar o banco.
    """
    from utils.db import get_connection
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT * FROM registros WHERE nome = ? ORDER BY data ASC",
                conn, params=[nome]
            )
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=300, show_spinner=False)
def _carregar_ferias_funcionario(nome: str) -> pd.DataFrame:
    """Retorna os períodos de férias de um funcionário (cacheado 5 min)."""
    from utils.db import get_connection
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT * FROM ferias WHERE nome_funcionario = ? ORDER BY data_inicio ASC",
                conn, params=[nome]
            )
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=300, show_spinner=False)
def _carregar_escala_funcionario(nome: str, filtro_mes: str) -> pd.DataFrame:
    """Retorna a escala de um funcionário num mês (cacheado 5 min)."""
    from utils.db import get_connection
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT data, status FROM escala WHERE nome = ? AND data LIKE ?",
                conn, params=[nome, f"{filtro_mes}%"]
            )
    except Exception:
        return pd.DataFrame(columns=["data", "status"])
