# -*- coding: utf-8 -*-
"""
utils/cargos_salarios.py
=========================
Plano de cargos e salários — faixas por cargo, posição do funcionário
na faixa salarial, semáforo abaixo/dentro/acima.

Persiste em tabela `plano_cargos` (migração 4.0).
"""
from __future__ import annotations

import logging
from datetime import date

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

_DDL = """
CREATE TABLE IF NOT EXISTS plano_cargos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cargo       TEXT NOT NULL UNIQUE,
    nivel       TEXT NOT NULL DEFAULT 'operacional',
    faixa_min   REAL NOT NULL DEFAULT 0,
    faixa_mid   REAL NOT NULL DEFAULT 0,
    faixa_max   REAL NOT NULL DEFAULT 0,
    cbo         TEXT DEFAULT '',
    descricao   TEXT DEFAULT '',
    criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
"""

_NIVEIS = ["assistente", "analista", "especialista", "coordenador", "gerente", "diretor", "operacional"]


def _garantir_tabela() -> None:
    try:
        with get_connection() as conn:
            conn.executescript(_DDL)
    except Exception as e:
        logger.error("cargos_salarios._garantir_tabela: %s", e)


def listar_plano() -> pd.DataFrame:
    _garantir_tabela()
    try:
        with get_connection() as conn:
            return pd.read_sql("SELECT * FROM plano_cargos ORDER BY nivel, cargo", conn)
    except Exception:
        return pd.DataFrame()


def salvar_cargo(cargo: str, nivel: str, fmin: float, fmid: float, fmax: float,
                 cbo: str, descricao: str) -> bool:
    _garantir_tabela()
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO plano_cargos
                   (cargo, nivel, faixa_min, faixa_mid, faixa_max, cbo, descricao)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (cargo, nivel, fmin, fmid, fmax, cbo, descricao),
            )
        return True
    except Exception as e:
        logger.error("salvar_cargo: %s", e)
        return False


def remover_cargo(cargo_id: int) -> bool:
    try:
        with get_connection() as conn:
            conn.execute("DELETE FROM plano_cargos WHERE id = ?", (cargo_id,))
        return True
    except Exception as e:
        logger.error("remover_cargo: %s", e)
        return False


def analise_posicao_faixa(df_plano: pd.DataFrame) -> pd.DataFrame:
    """Cruza funcionários ativos com o plano de cargos — semáforo de posição."""
    try:
        with get_connection() as conn:
            df_func = pd.read_sql(
                "SELECT nome, cargo, COALESCE(salario_base,0) AS salario FROM funcionarios WHERE status='Ativo'",
                conn,
            )
    except Exception:
        return pd.DataFrame()

    if df_func.empty or df_plano.empty:
        return pd.DataFrame()

    df = df_func.merge(df_plano[["cargo", "faixa_min", "faixa_mid", "faixa_max"]],
                       on="cargo", how="left")

    def _semaforo(row: pd.Series) -> str:
        s = row["salario"]
        if pd.isna(row.get("faixa_min")):
            return "⚪ Sem faixa"
        if s < row["faixa_min"]:
            return "🔴 Abaixo"
        if s <= row["faixa_mid"]:
            return "🟢 Faixa mínima"
        if s <= row["faixa_max"]:
            return "🟡 Faixa média/máx"
        return "🔵 Acima"

    def _posicao_pct(row: pd.Series) -> float:
        if pd.isna(row.get("faixa_min")) or row.get("faixa_max", 0) == row.get("faixa_min", 0):
            return 0.0
        return round(
            (row["salario"] - row["faixa_min"]) / (row["faixa_max"] - row["faixa_min"]) * 100, 1
        )

    df["posicao"] = df.apply(_semaforo, axis=1)
    df["compa_ratio"] = df.apply(
        lambda r: round(r["salario"] / r["faixa_mid"] * 100, 1) if r.get("faixa_mid", 0) > 0 else 0.0,
        axis=1,
    )
    return df


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_cargos_salarios() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Plano de Cargos e Salários",
        subtitulo="Defina faixas salariais por cargo e monitore a posição de cada funcionário na faixa (compa-ratio).",
        icone="📐",
    )

    tab_plano, tab_analise, tab_add = st.tabs([
        "📋 Plano de Cargos",
        "📊 Análise de Posição",
        "➕ Cadastrar / Editar",
    ])

    df_plano = listar_plano()

    with tab_plano:
        if df_plano.empty:
            st.info("Nenhum cargo cadastrado no plano. Use a aba 'Cadastrar / Editar'.")
        else:
            df_exib = df_plano.copy()
            for c in ["faixa_min", "faixa_mid", "faixa_max"]:
                df_exib[c] = df_exib[c].apply(formatar_moeda)
            _df_plano = df_exib.rename(columns={
                "cargo": "Cargo", "nivel": "Nível",
                "faixa_min": "Mínimo", "faixa_mid": "Médio",
                "faixa_max": "Máximo", "cbo": "CBO",
            }).drop(columns=["id", "descricao", "criado_em"], errors="ignore")
            st.dataframe(_df_plano, use_container_width=True, hide_index=True)
            if _exportar:
                _exportar(_df_plano, nome="plano_cargos_salarios", key_prefix="cs_plano",
                          titulo_pdf="Plano de Cargos e Salários")

    with tab_analise:
        df_pos = analise_posicao_faixa(df_plano)
        if df_pos.empty:
            st.info("Sem dados para análise. Cadastre faixas salariais e funcionários ativos.")
        else:
            abaixo = (df_pos["posicao"] == "🔴 Abaixo").sum()
            acima  = (df_pos["posicao"] == "🔵 Acima").sum()
            k1, k2, k3 = st.columns(3)
            k1.metric("🔴 Abaixo da faixa", int(abaixo))
            k2.metric("🟢 Na faixa",        int(len(df_pos) - abaixo - acima))
            k3.metric("🔵 Acima da faixa",  int(acima))

            try:
                import plotly.express as px
                fig = px.bar(
                    df_pos.sort_values("compa_ratio"),
                    x="nome", y="compa_ratio", color="posicao",
                    title="Compa-ratio por Funcionário (100% = salário médio da faixa)",
                    labels={"compa_ratio": "Compa-ratio (%)", "nome": "Funcionário"},
                    height=400,
                )
                fig.add_hline(y=100, line_dash="dash", line_color="gray")
                _plotly_chart(fig, file_name="compa_ratio.png", use_container_width=True)
            except Exception:
                pass

            _df_analise = df_pos[["nome", "cargo", "salario", "faixa_min", "faixa_max",
                 "posicao", "compa_ratio"]].rename(columns={
                "nome": "Nome", "cargo": "Cargo", "salario": "Salário",
                "faixa_min": "Mín", "faixa_max": "Máx",
                "posicao": "Posição", "compa_ratio": "Compa-ratio (%)",
            })
            st.dataframe(_df_analise, use_container_width=True, hide_index=True)
            if _exportar:
                _exportar(_df_analise, nome="analise_compa_ratio", key_prefix="cs_analise",
                          titulo_pdf="Análise Compa-ratio")

    with tab_add:
        st.markdown("### Cadastrar / Atualizar Cargo")
        cargo_nome = st.text_input("Nome do cargo", key="cs_cargo")
        nivel      = st.selectbox("Nível", _NIVEIS, key="cs_nivel")
        c1, c2, c3 = st.columns(3)
        with c1:
            fmin = st.number_input("Faixa mínima (R$)", min_value=0.0, step=100.0, key="cs_min")
        with c2:
            fmid = st.number_input("Faixa média (R$)",  min_value=0.0, step=100.0, key="cs_mid")
        with c3:
            fmax = st.number_input("Faixa máxima (R$)", min_value=0.0, step=100.0, key="cs_max")
        cbo  = st.text_input("CBO (opcional)", key="cs_cbo")
        desc = st.text_area("Descrição / responsabilidades", height=80, key="cs_desc")

        if st.button("✅ Salvar Cargo", type="primary", key="cs_salvar"):
            if not cargo_nome:
                st.error("Informe o nome do cargo.")
            elif fmin > fmax:
                st.error("Faixa mínima não pode ser maior que a máxima.")
            else:
                ok = salvar_cargo(cargo_nome, nivel, fmin, fmid, fmax, cbo, desc)
                if ok:
                    st.success(f"✅ Cargo '{cargo_nome}' salvo no plano.")
                    st.rerun()
                else:
                    st.error("❌ Falha ao salvar.")

        if not df_plano.empty:
            st.divider()
            st.markdown("**Remover cargo do plano**")
            cargo_rem = st.selectbox("Cargo a remover", df_plano["cargo"].tolist(), key="cs_rem")
            st.warning("⚠️ Ação permanente.")
            if st.checkbox("Confirmar remoção", key="cs_rem_conf"):
                if st.button("🗑️ Remover", key="cs_rem_btn", type="secondary"):
                    id_rem = int(df_plano[df_plano["cargo"] == cargo_rem]["id"].iloc[0])
                    ok = remover_cargo(id_rem)
                    if ok:
                        st.success(f"✅ '{cargo_rem}' removido.")
                        st.rerun()
