# -*- coding: utf-8 -*-
"""
abas/compliance.py
===================
Dashboard de Compliance SST/RH — Sistema Kitagawa.

Visão única de todos os vencimentos críticos:
  • CNH (categorias e validades)
  • Cursos NR (certificados e renovações)
  • EPI (Certificado de Aprovação vencido)
  • Férias vencidas não gozadas (período aquisitivo completo sem uso)

Cada seção usa semáforo: 🔴 vencido · 🟡 vence em 30d · 🟢 OK
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.download_utils import exibir_erro as _exibir_erro, download_button as _dl_btn
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
    _dl_btn = st.download_button

logger = logging.getLogger(__name__)

_PRAZO_CRITICO = 30   # dias → vermelho
_PRAZO_ALERTA  = 90   # dias → amarelo


def _fmt(d: str) -> str:
    if not d:
        return "—"
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return d


def _semaforo(validade: str, hoje: date) -> str:
    if not validade:
        return "—"
    try:
        dt = datetime.strptime(validade[:10], "%Y-%m-%d").date()
        dias = (dt - hoje).days
        if dias < 0:
            return f"🔴 Vencido em {_fmt(validade)}"
        elif dias <= _PRAZO_CRITICO:
            return f"🟡 Vence em {dias}d ({_fmt(validade)})"
        elif dias <= _PRAZO_ALERTA:
            return f"🟡 Vence em {dias}d ({_fmt(validade)})"
        return f"🟢 {_fmt(validade)}"
    except Exception:
        return validade


def _classificar(validade: str, hoje: date) -> str:
    """Retorna categoria para filtro: vencido / critico / alerta / ok."""
    if not validade:
        return "sem_data"
    try:
        dt = datetime.strptime(validade[:10], "%Y-%m-%d").date()
        dias = (dt - hoje).days
        if dias < 0:
            return "vencido"
        elif dias <= _PRAZO_CRITICO:
            return "critico"
        elif dias <= _PRAZO_ALERTA:
            return "alerta"
        return "ok"
    except Exception:
        return "sem_data"


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÕES
# ─────────────────────────────────────────────────────────────────────────────

def _secao_cnh(hoje: date) -> pd.DataFrame:
    st.subheader("🚗 CNH — Carteira Nacional de Habilitação")

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT c.nome_funcionario as funcionario,
                       c.categoria, c.numero_registro as numero,
                       c.validade,
                       COALESCE(f.cargo, f.funcao, '') as funcao,
                       COALESCE(f.equipe, '') as equipe
                FROM cnh_funcionarios c
                LEFT JOIN funcionarios f ON f.nome = c.nome_funcionario
                WHERE TRIM(UPPER(COALESCE(f.status,''))) NOT IN ('DEMITIDO', 'INATIVO')
                ORDER BY c.validade ASC
                """,
                conn,
            )
    except Exception as e:
        st.info("ℹ️ Módulo CNH não disponível ou sem registros.")
        return pd.DataFrame()

    if df.empty:
        st.info("Nenhum registro de CNH. Cadastre em **CNH**.")
        return pd.DataFrame()

    df["clf"]      = df["validade"].apply(lambda v: _classificar(v, hoje))
    df["Status"]   = df["validade"].apply(lambda v: _semaforo(v, hoje))
    df["Validade"] = df["validade"].apply(_fmt)

    n_venc = len(df[df["clf"] == "vencido"])
    n_crit = len(df[df["clf"] == "critico"])
    n_ok   = len(df[df["clf"] == "ok"])

    c1, c2, c3 = st.columns(3)
    c1.metric("🔴 Vencidas", n_venc,  delta=n_venc  if n_venc  else None, delta_color="inverse" if n_venc  else "off")
    c2.metric("🟡 Críticas (≤30d)", n_crit, delta=n_crit if n_crit else None, delta_color="inverse" if n_crit else "off")
    c3.metric("🟢 Em dia", n_ok)

    pendentes = df[df["clf"].isin(["vencido", "critico"])]
    if not pendentes.empty:
        st.dataframe(
            pendentes[["funcionario","funcao","equipe","categoria","Validade","Status"]].rename(
                columns={"funcionario":"Funcionário","funcao":"Cargo","equipe":"Equipe","categoria":"Cat."}
            ),
            use_container_width=True, hide_index=True,
        )

    with st.expander("Ver todos os registros CNH"):
        st.dataframe(
            df[["funcionario","funcao","categoria","Validade","Status"]].rename(
                columns={"funcionario":"Funcionário","funcao":"Cargo","categoria":"Cat."}
            ),
            use_container_width=True, hide_index=True,
        )

    return df


def _secao_nr(hoje: date) -> pd.DataFrame:
    st.subheader("📚 Cursos NR — Treinamentos Regulamentadores")

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT c.nome_funcionario as funcionario,
                       c.nr_codigo as nr, c.nr_nome as curso,
                       c.data_realizacao as realizacao,
                       c.data_vencimento as validade,
                       COALESCE(f.cargo, f.funcao, '') as funcao
                FROM cursos_nr c
                LEFT JOIN funcionarios f ON f.nome = c.nome_funcionario
                WHERE c.ativo = 1
                  AND TRIM(UPPER(COALESCE(f.status,''))) NOT IN ('DEMITIDO','INATIVO')
                ORDER BY c.data_vencimento ASC NULLS LAST
                """,
                conn,
            )
    except Exception as e:
        st.info("ℹ️ Módulo Cursos NR não disponível ou sem registros.")
        return pd.DataFrame()

    if df.empty:
        st.info("Nenhum treinamento NR registrado.")
        return pd.DataFrame()

    df["clf"]      = df["validade"].apply(lambda v: _classificar(v, hoje) if v else "sem_data")
    df["Status"]   = df["validade"].apply(lambda v: _semaforo(v, hoje) if v else "⚪ Sem prazo")
    df["Validade"] = df["validade"].apply(_fmt)
    df["Realizado"] = df["realizacao"].apply(_fmt)

    n_venc = len(df[df["clf"] == "vencido"])
    n_crit = len(df[df["clf"] == "critico"])
    n_ok   = len(df[df["clf"].isin(["ok", "sem_data"])])

    c1, c2, c3 = st.columns(3)
    c1.metric("🔴 Vencidos", n_venc,  delta=n_venc  if n_venc  else None, delta_color="inverse" if n_venc  else "off")
    c2.metric("🟡 Críticos (≤30d)", n_crit, delta=n_crit if n_crit else None, delta_color="inverse" if n_crit else "off")
    c3.metric("🟢 Em dia / Sem prazo", n_ok)

    pendentes = df[df["clf"].isin(["vencido", "critico"])]
    if not pendentes.empty:
        st.dataframe(
            pendentes[["funcionario","funcao","nr","curso","Realizado","Validade","Status"]].rename(
                columns={"funcionario":"Funcionário","funcao":"Cargo","nr":"NR","curso":"Treinamento",
                         "Realizado":"Realizado em"}
            ),
            use_container_width=True, hide_index=True,
        )

    with st.expander("Ver todos os treinamentos NR"):
        st.dataframe(
            df[["funcionario","nr","curso","Realizado","Validade","Status"]].rename(
                columns={"funcionario":"Funcionário","nr":"NR","curso":"Treinamento","Realizado":"Realizado em"}
            ),
            use_container_width=True, hide_index=True,
        )

    return df


def _secao_epi(hoje: date) -> pd.DataFrame:
    st.subheader("🦺 EPI — Certificados de Aprovação (CA)")

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT nome, tipo, ca_numero, ca_validade as validade, estoque
                FROM epis WHERE ativo=1 AND ca_validade != ''
                ORDER BY ca_validade ASC
                """,
                conn,
            )
    except Exception as e:
        st.info("ℹ️ Módulo EPI não disponível ou sem registros.")
        return pd.DataFrame()

    if df.empty:
        st.info("Nenhum EPI com CA cadastrado.")
        return pd.DataFrame()

    df["clf"]      = df["validade"].apply(lambda v: _classificar(v, hoje))
    df["Status CA"] = df["validade"].apply(lambda v: _semaforo(v, hoje))
    df["Validade CA"] = df["validade"].apply(_fmt)

    n_venc = len(df[df["clf"] == "vencido"])
    n_crit = len(df[df["clf"] == "critico"])
    n_ok   = len(df[df["clf"] == "ok"])

    c1, c2, c3 = st.columns(3)
    c1.metric("🔴 CAs Vencidos", n_venc,  delta=n_venc  if n_venc  else None, delta_color="inverse" if n_venc  else "off")
    c2.metric("🟡 Críticos (≤30d)", n_crit, delta=n_crit if n_crit else None, delta_color="inverse" if n_crit else "off")
    c3.metric("🟢 Em dia", n_ok)

    pendentes = df[df["clf"].isin(["vencido", "critico"])]
    if not pendentes.empty:
        st.dataframe(
            pendentes[["nome","tipo","ca_numero","Validade CA","estoque","Status CA"]].rename(
                columns={"nome":"EPI","tipo":"Tipo","ca_numero":"Nº CA",
                         "Validade CA":"Validade","estoque":"Estoque"}
            ),
            use_container_width=True, hide_index=True,
        )

    with st.expander("Ver todos os EPIs"):
        st.dataframe(
            df[["nome","tipo","ca_numero","Validade CA","Status CA"]].rename(
                columns={"nome":"EPI","tipo":"Tipo","ca_numero":"Nº CA","Validade CA":"Validade"}
            ),
            use_container_width=True, hide_index=True,
        )

    return df


def _secao_ferias(hoje: date) -> pd.DataFrame:
    """Funcionários com período aquisitivo completo (≥12m) sem férias agendadas."""
    st.subheader("🏖️ Férias — Períodos Aquisitivos Vencidos")

    try:
        with get_connection() as conn:
            df_func = pd.read_sql(
                """
                SELECT nome, COALESCE(cargo, funcao, '') as funcao,
                       COALESCE(equipe,'') as equipe,
                       data_admissao
                FROM funcionarios
                WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')
                  AND data_admissao IS NOT NULL AND data_admissao != ''
                ORDER BY nome
                """,
                conn,
            )
            df_ferias = pd.read_sql(
                "SELECT nome_funcionario, data_inicio, data_fim FROM ferias "
                "WHERE data_inicio >= ? ORDER BY nome_funcionario, data_inicio",
                conn,
                params=[str(hoje)],
            )
    except Exception as e:
        st.info("ℹ️ Dados de férias não disponíveis.")
        return pd.DataFrame()

    if df_func.empty:
        st.info("Nenhum funcionário ativo com admissão registrada.")
        return pd.DataFrame()

    ferias_agendadas = set(df_ferias["nome_funcionario"].tolist())

    resultados = []
    for _, row in df_func.iterrows():
        try:
            adm = datetime.strptime(row["data_admissao"][:10], "%Y-%m-%d").date()
        except Exception:
            continue
        meses = (hoje.year - adm.year) * 12 + (hoje.month - adm.month)
        if hoje.day < adm.day:
            meses -= 1
        periodos = meses // 12
        if periodos < 1:
            continue
        # Tem ≥1 período aquisitivo completo — verifica se tem férias agendadas
        has_ferias = row["nome"] in ferias_agendadas
        resultados.append({
            "funcionario": row["nome"],
            "funcao": row["funcao"],
            "equipe": row["equipe"],
            "admissao": _fmt(row["data_admissao"]),
            "periodos": periodos,
            "ferias_agendadas": "✅ Sim" if has_ferias else "🔴 Não",
        })

    if not resultados:
        st.success("✅ Nenhum funcionário com período aquisitivo vencido.")
        return pd.DataFrame()

    df_r = pd.DataFrame(resultados)
    sem_ferias = df_r[df_r["ferias_agendadas"] == "🔴 Não"]

    c1, c2 = st.columns(2)
    c1.metric("🔴 Sem férias agendadas", len(sem_ferias),
              delta=len(sem_ferias) if len(sem_ferias) else None,
              delta_color="inverse" if len(sem_ferias) else "off")
    c2.metric("✅ Com férias agendadas", len(df_r) - len(sem_ferias))

    if not sem_ferias.empty:
        st.warning("**Funcionários com período aquisitivo vencido sem férias agendadas:**")
        st.dataframe(
            sem_ferias[["funcionario","funcao","equipe","admissao","periodos"]].rename(
                columns={"funcionario":"Funcionário","funcao":"Cargo","equipe":"Equipe",
                         "admissao":"Admissão","periodos":"Períodos Vencidos"}
            ),
            use_container_width=True, hide_index=True,
        )

    return df_r


# ─────────────────────────────────────────────────────────────────────────────
# VISÃO CONSOLIDADA POR FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────────────────────

def _secao_consolidada(hoje: date) -> None:
    st.subheader("👤 Visão Consolidada por Funcionário")
    st.caption("Semáforo de compliance geral — 🔴 tem pendência crítica · 🟢 tudo em dia.")

    try:
        with get_connection() as conn:
            nomes_ativos = [
                r[0] for r in conn.execute(
                    "SELECT nome FROM funcionarios WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO') ORDER BY nome"
                ).fetchall()
            ]
            # CNH
            df_cnh = pd.read_sql(
                "SELECT nome_funcionario, validade FROM cnh_funcionarios", conn
            )
            # NR
            df_nr = pd.read_sql(
                "SELECT nome_funcionario, data_vencimento FROM cursos_nr WHERE ativo=1", conn
            )
    except Exception:
        st.info("Dados insuficientes para visão consolidada.")
        return

    if not nomes_ativos:
        return

    def _worst(vals):
        clfs = [_classificar(v, hoje) for v in vals if v]
        if "vencido" in clfs:
            return "🔴"
        if "critico" in clfs or "alerta" in clfs:
            return "🟡"
        if clfs:
            return "🟢"
        return "⚪"

    rows = []
    for nome in nomes_ativos:
        cnh_vals = df_cnh[df_cnh["nome_funcionario"] == nome]["validade"].tolist()
        nr_vals  = df_nr[df_nr["nome_funcionario"] == nome]["data_vencimento"].tolist()
        rows.append({
            "Funcionário": nome,
            "CNH":         _worst(cnh_vals) if cnh_vals else "⚪",
            "Cursos NR":   _worst(nr_vals)  if nr_vals  else "⚪",
        })

    df_consol = pd.DataFrame(rows)
    df_criticos = df_consol[
        df_consol.apply(lambda r: "🔴" in r.values or "🟡" in r.values, axis=1)
    ]

    if df_criticos.empty:
        st.success("✅ Nenhuma pendência crítica de compliance.")
    else:
        st.dataframe(df_criticos, use_container_width=True, hide_index=True)

    with st.expander("Ver todos os funcionários"):
        st.dataframe(df_consol, use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_compliance() -> None:
    """Aba de Dashboard de Compliance SST/RH. Chamada pelo app.py."""
    try:
        from utils.ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, card_metrica, divisor_secao

    cabecalho_pagina(
        "Dashboard de Compliance SST/RH",
        subtitulo="Vencimentos críticos: CNH · Cursos NR · EPI (CA) · Férias. Atualizado em tempo real.",
        icone="✅",
    )

    hoje = date.today()

    # Resumo executivo no topo
    try:
        with get_connection() as conn:
            n_cnh_venc = conn.execute(
                "SELECT COUNT(*) FROM cnh_funcionarios c "
                "JOIN funcionarios f ON f.nome=c.nome_funcionario "
                "WHERE c.validade < ? AND TRIM(UPPER(COALESCE(f.status,''))) NOT IN ('DEMITIDO','INATIVO')",
                (str(hoje),)
            ).fetchone()[0]
            n_nr_venc = conn.execute(
                "SELECT COUNT(*) FROM cursos_nr c "
                "JOIN funcionarios f ON f.nome=c.nome_funcionario "
                "WHERE c.data_vencimento < ? AND c.ativo=1 "
                "AND TRIM(UPPER(COALESCE(f.status,''))) NOT IN ('DEMITIDO','INATIVO')",
                (str(hoje),)
            ).fetchone()[0]
            n_epi_venc = conn.execute(
                "SELECT COUNT(*) FROM epis WHERE ca_validade < ? AND ativo=1",
                (str(hoje),)
            ).fetchone()[0]
    except Exception:
        n_cnh_venc = n_nr_venc = n_epi_venc = 0

    col_res = st.columns(3)
    with col_res[0]:
        card_metrica(
            "CNH Vencidas", str(n_cnh_venc),
            delta="✅ Em dia" if n_cnh_venc == 0 else "⚠️ Ação necessária",
            icone="🚗",
            status="ok" if n_cnh_venc == 0 else "perigo",
        )
    with col_res[1]:
        card_metrica(
            "NRs Vencidos", str(n_nr_venc),
            delta="✅ Em dia" if n_nr_venc == 0 else "⚠️ Ação necessária",
            icone="📚",
            status="ok" if n_nr_venc == 0 else "perigo",
        )
    with col_res[2]:
        card_metrica(
            "CA EPI Vencidos", str(n_epi_venc),
            delta="✅ Em dia" if n_epi_venc == 0 else "⚠️ Ação necessária",
            icone="🦺",
            status="ok" if n_epi_venc == 0 else "perigo",
        )

    divisor_secao("Detalhamento por módulo")

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "🚗 CNH",
        "📚 Cursos NR",
        "🦺 EPI (CA)",
        "🏖️ Férias",
        "👤 Consolidado",
    ])

    with tab1:
        _secao_cnh(hoje)
    with tab2:
        _secao_nr(hoje)
    with tab3:
        _secao_epi(hoje)
    with tab4:
        _secao_ferias(hoje)
    with tab5:
        _secao_consolidada(hoje)
