# -*- coding: utf-8 -*-
"""
utils/simulador_reajuste.py
===========================
Simulador de reajuste salarial em lote — Sistema Kitagawa.

Aplica % de reajuste por departamento/cargo inteiro, mostra impacto
antes de salvar. Confirmação obrigatória antes de persistir.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda
    from utils.download_utils import plotly_chart as _plotly_chart
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda
    from download_utils import plotly_chart as _plotly_chart
    try:
        from export_utils import botoes_exportar as _exportar
    except ImportError:
        _exportar = None

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# COLETA
# ─────────────────────────────────────────────────────────────────────────────

def listar_funcionarios_para_reajuste(
    filtro_setor: Optional[str] = None,
    filtro_cargo: Optional[str] = None,
) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            sql = """
                SELECT nome, cargo, equipe AS setor,
                       COALESCE(salario_base, 0) AS salario_atual,
                       data_admissao
                FROM funcionarios
                WHERE status = 'Ativo'
            """
            params: list = []
            if filtro_setor:
                sql += " AND equipe = ?"
                params.append(filtro_setor)
            if filtro_cargo:
                sql += " AND cargo = ?"
                params.append(filtro_cargo)
            sql += " ORDER BY equipe, cargo, nome"
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("listar_funcionarios_para_reajuste: %s", e)
        return pd.DataFrame()


def calcular_impacto(df: pd.DataFrame, pct: float) -> pd.DataFrame:
    df = df.copy()
    df["salario_novo"] = df["salario_atual"] * (1 + pct / 100)
    df["diferenca"]    = df["salario_novo"] - df["salario_atual"]
    return df


def aplicar_reajuste(df_reajuste: pd.DataFrame, motivo: str, usuario: str) -> int:
    """Persiste os novos salários. Retorna nº de registros atualizados."""
    atualizados = 0
    try:
        with get_connection() as conn:
            for _, row in df_reajuste.iterrows():
                conn.execute(
                    "UPDATE funcionarios SET salario_base = ? WHERE nome = ? AND status = 'Ativo'",
                    (round(row["salario_novo"], 2), row["nome"]),
                )
                # Registra no histórico salarial se tabela existir
                try:
                    conn.execute(
                        """INSERT OR IGNORE INTO historico_salarial
                           (nome_funcionario, data_reajuste, salario_anterior, salario_novo, motivo, responsavel)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (
                            row["nome"],
                            date.today().isoformat(),
                            round(row["salario_atual"], 2),
                            round(row["salario_novo"], 2),
                            motivo or "Reajuste em lote",
                            usuario or "sistema",
                        ),
                    )
                except Exception as e:
                    logger.warning("aplicar_reajuste: salário de '%s' alterado sem histórico: %s",
                                   row["nome"], e)
                atualizados += 1
    except Exception as e:
        logger.error("aplicar_reajuste: %s", e)
    return atualizados


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_simulador_reajuste() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Simulador de Reajuste Salarial",
        subtitulo="Simule o impacto de um reajuste % em departamento ou cargo inteiro antes de aplicar.",
        icone="💹",
    )

    # ── Filtros ──────────────────────────────────────────────────────────────
    try:
        with get_connection() as conn:
            setores = [r[0] for r in conn.execute(
                "SELECT DISTINCT equipe FROM funcionarios WHERE status='Ativo' AND equipe IS NOT NULL ORDER BY equipe"
            ).fetchall()]
            cargos = [r[0] for r in conn.execute(
                "SELECT DISTINCT cargo FROM funcionarios WHERE status='Ativo' AND cargo IS NOT NULL ORDER BY cargo"
            ).fetchall()]
    except Exception:
        setores, cargos = [], []

    c1, c2, c3, c4 = st.columns([2, 2, 1, 1])
    with c1:
        setor_sel = st.selectbox("Filtrar por setor", ["Todos"] + setores, key="sim_setor")
    with c2:
        cargo_sel = st.selectbox("Filtrar por cargo", ["Todos"] + cargos, key="sim_cargo")
    with c3:
        pct = st.number_input("Reajuste (%)", min_value=0.01, max_value=100.0,
                              value=5.0, step=0.5, key="sim_pct")
    with c4:
        motivo = st.text_input("Motivo", value="Dissídio coletivo", key="sim_motivo")

    df_base = listar_funcionarios_para_reajuste(
        filtro_setor=setor_sel if setor_sel != "Todos" else None,
        filtro_cargo=cargo_sel if cargo_sel != "Todos" else None,
    )

    if df_base.empty:
        st.info("Nenhum funcionário encontrado com os filtros selecionados.")
        return

    df_sim = calcular_impacto(df_base, pct)

    # ── KPIs ─────────────────────────────────────────────────────────────────
    total_atual  = df_sim["salario_atual"].sum()
    total_novo   = df_sim["salario_novo"].sum()
    total_dif    = total_novo - total_atual
    custo_anual  = total_dif * 13.33  # inclui 13º e 1/3 férias aprox

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("👥 Funcionários afetados", len(df_sim))
    k2.metric("💰 Folha atual (total)", formatar_moeda(total_atual))
    k3.metric("💰 Folha nova (total)",  formatar_moeda(total_novo),
              f"+{formatar_moeda(total_dif)}/mês")
    k4.metric("📅 Custo adicional anual (est.)", formatar_moeda(custo_anual))

    st.divider()

    # ── Gráfico comparativo por setor ─────────────────────────────────────────
    if not df_sim.empty and "setor" in df_sim.columns:
        try:
            import plotly.graph_objects as go
            grp = df_sim.groupby("setor")[["salario_atual", "salario_novo"]].sum().reset_index()
            fig = go.Figure()
            fig.add_trace(go.Bar(x=grp["setor"], y=grp["salario_atual"],
                                 name="Atual", marker_color="#1565c0"))
            fig.add_trace(go.Bar(x=grp["setor"], y=grp["salario_novo"],
                                 name="Novo", marker_color="#2e7d32"))
            fig.update_layout(barmode="group", title=f"Impacto do reajuste de {pct}% por setor",
                              height=350)
            _plotly_chart(fig, file_name="simulador_reajuste.png", width="stretch")
        except Exception:
            pass

    # ── Tabela de preview ─────────────────────────────────────────────────────
    st.markdown("### 📋 Preview dos novos salários")
    df_exib = df_sim[["nome", "setor", "cargo", "salario_atual", "salario_novo", "diferenca"]].copy()
    df_exib["salario_atual"] = df_exib["salario_atual"].apply(formatar_moeda)
    df_exib["salario_novo"]  = df_exib["salario_novo"].apply(formatar_moeda)
    df_exib["diferenca"]     = df_exib["diferenca"].apply(lambda v: f"+{formatar_moeda(v)}")
    df_exib.columns = ["Nome", "Setor", "Cargo", "Salário Atual", "Novo Salário", "Diferença"]
    st.dataframe(df_exib, width="stretch", hide_index=True)
    if _exportar:
        _exportar(df_exib, nome="simulador_reajuste", key_prefix="sim_tbl",
                  titulo_pdf="Simulação de Reajuste Salarial")

    st.divider()

    # ── Confirmação e aplicação ───────────────────────────────────────────────
    st.warning(f"⚠️ Esta ação atualizará o salário de **{len(df_sim)} funcionários** com {pct}% de reajuste.")
    confirmar = st.checkbox(
        f"Confirmar reajuste de {pct}% para {len(df_sim)} funcionário(s)",
        key="sim_confirmar"
    )
    if st.button("✅ Aplicar Reajuste", type="primary",
                 disabled=not confirmar, key="sim_aplicar"):
        try:
            from utils.auth import usuario_logado
            _user = usuario_logado() or "sistema"
        except Exception:
            _user = "sistema"
        n = aplicar_reajuste(df_sim, motivo, _user)
        if n > 0:
            st.success(f"✅ Reajuste de {pct}% aplicado em {n} funcionário(s) com sucesso!")
            st.session_state["sim_confirmar"] = False
            st.rerun()
        else:
            st.error("❌ Falha ao aplicar reajuste. Verifique os logs.")
