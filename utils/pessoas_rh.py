# -*- coding: utf-8 -*-
"""
utils/pessoas_rh.py — dados do RH que os módulos de estoque leem (somente leitura).

Os módulos (modulos/mecanica, modulos/insumos) têm bancos próprios e não importam o
RH diretamente: o integracao.py de cada um liga estas funções aos ganchos do módulo.
  • pessoas_rh()  — funcionários ativos e demitidos (listas de pessoas dos módulos)
  • situacao_nr31(nome) — curso NR-31 do aplicador de agrotóxico (aviso no Insumos)
  • situacao_cnh(nome) — validade da CNH do condutor (aviso no Abastecimento)
"""
from __future__ import annotations

import logging
import re
import unicodedata
from datetime import date

import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

_INATIVOS = ("DEMITIDO", "INATIVO")  # mesmo critério de cache.listar_nomes_funcionarios_ativos
DIAS_AVISO_NR31 = 30


def chave_nome(nome) -> str:
    """Chave de comparação: sem acento, maiúscula, só letras e números (igual à do Insumos)."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", str(nome or ""))
                         if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]", "", sem_acento.upper())


@st.cache_data(ttl=300, show_spinner=False)
def pessoas_rh() -> dict:
    """{"ativos": [...], "demitidos": [...]} — nomes como estão no cadastro do RH."""
    try:
        with get_connection() as conn:
            linhas = conn.execute(
                "SELECT nome, COALESCE(status, '') FROM funcionarios WHERE TRIM(COALESCE(nome, '')) <> ''"
            ).fetchall()
    except Exception as e:
        logger.warning("pessoas_rh: %s", e)
        return {"ativos": [], "demitidos": []}
    ativos = sorted({n.strip() for n, s in linhas if str(s).strip().upper() not in _INATIVOS})
    demitidos = sorted({n.strip() for n, s in linhas if str(s).strip().upper() in _INATIVOS} - set(ativos))
    return {"ativos": ativos, "demitidos": demitidos}


@st.cache_data(ttl=300, show_spinner=False)
def _vencimentos_nr31() -> dict:
    """{chave_nome: maior data de vencimento (AAAA-MM-DD) entre os cursos NR-31 ativos}."""
    try:
        with get_connection() as conn:
            linhas = conn.execute(
                "SELECT nome_funcionario, MAX(data_vencimento) FROM cursos_nr "
                "WHERE UPPER(TRIM(nr_codigo)) LIKE 'NR-31%' AND COALESCE(ativo, 1) = 1 "
                "GROUP BY nome_funcionario"
            ).fetchall()
    except Exception as e:  # tabela ainda não criada (banco novo)
        logger.warning("_vencimentos_nr31: %s", e)
        return {}
    venc: dict = {}
    for nome, data in linhas:
        k = chave_nome(nome)
        if k and data and str(data) > venc.get(k, ""):
            venc[k] = str(data)[:10]
    return venc


def situacao_nr31(nome, hoje: date | None = None) -> tuple[str, str | None]:
    """("ok" | "vence" | "vencido" | "sem", vencimento). "vence" = nos próximos 30 dias."""
    venc = _vencimentos_nr31().get(chave_nome(nome))
    if not venc:
        return "sem", None
    try:
        dias = (date.fromisoformat(venc) - (hoje or date.today())).days
    except ValueError:
        return "sem", None
    if dias < 0:
        return "vencido", venc
    return ("vence" if dias <= DIAS_AVISO_NR31 else "ok"), venc


DIAS_AVISO_CNH = 30


@st.cache_data(ttl=300, show_spinner=False)
def _validades_cnh() -> dict:
    """{chave_nome: validade (AAAA-MM-DD)} da tabela cnh_funcionarios."""
    try:
        with get_connection() as conn:
            linhas = conn.execute(
                "SELECT nome_funcionario, validade FROM cnh_funcionarios WHERE TRIM(COALESCE(validade, '')) <> ''"
            ).fetchall()
    except Exception as e:  # tabela ainda não criada (banco novo)
        logger.warning("_validades_cnh: %s", e)
        return {}
    return {chave_nome(n): str(v)[:10] for n, v in linhas if chave_nome(n)}


def situacao_cnh(nome, hoje: date | None = None) -> tuple[str, str | None]:
    """("ok" | "vence" | "vencido" | "sem", validade). "vence" = nos próximos 30 dias."""
    venc = _validades_cnh().get(chave_nome(nome))
    if not venc:
        return "sem", None
    try:
        dias = (date.fromisoformat(venc) - (hoje or date.today())).days
    except ValueError:
        return "sem", None
    if dias < 0:
        return "vencido", venc
    return ("vence" if dias <= DIAS_AVISO_CNH else "ok"), venc
