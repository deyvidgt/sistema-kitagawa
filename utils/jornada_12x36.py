# -*- coding: utf-8 -*-
"""
utils/jornada_12x36.py
=======================
Controle de jornada 12x36 — escala automática para saúde/segurança.
Gera escala, valida limites legais e exporta PDF/Excel.
"""
from __future__ import annotations

import logging
from calendar import monthrange
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda
    try:
        from export_utils import botoes_exportar as _exportar
    except ImportError:
        _exportar = None


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


try:
    from utils.formatadores import MESES_DICT
except ImportError:
    from formatadores import MESES_DICT

logger = logging.getLogger(__name__)

# Limites legais 12x36 (CLT + Portaria MTE)
_MAX_HORAS_MES   = 180   # prático: ~180h/mês
_HORAS_PLANTAO   = 12
_FOLGA_MINIMA    = 36
_MAX_HORAS_SEMANA = 44


def gerar_escala_12x36(
    funcionarios: list[str],
    mes: int,
    ano: int,
    inicio_plantao: str = "07:00",
) -> pd.DataFrame:
    """Gera escala 12x36 — alterna plantonistas de forma balanceada."""
    _, dias_mes = monthrange(ano, mes)
    if not funcionarios:
        return pd.DataFrame()

    n = len(funcionarios)
    rows = []
    dia_corrente = date(ano, mes, 1)

    # Distribuição rotativa: cada funcionário trabalha dia sim, dia não
    for dia in range(1, dias_mes + 1):
        d = date(ano, mes, dia)
        # Escala rotativa baseada em paridade do dia
        for i, nome in enumerate(funcionarios):
            # Escala simples: par de funcionários se revezam
            if (dia + i) % 2 == 0:
                entrada = inicio_plantao
                saida_h = int(inicio_plantao.split(":")[0]) + 12
                saida = f"{saida_h % 24:02d}:{inicio_plantao.split(':')[1]}"
                tipo = "TRABALHO"
            else:
                entrada = ""
                saida = ""
                tipo = "FOLGA"
            rows.append({
                "funcionario": nome,
                "data": d.isoformat(),
                "dia_semana": ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"][d.weekday()],
                "tipo": tipo,
                "entrada": entrada,
                "saida": saida,
                "horas": _HORAS_PLANTAO if tipo == "TRABALHO" else 0,
            })

    return pd.DataFrame(rows)


def validar_escala_12x36(df: pd.DataFrame) -> list[str]:
    """Retorna lista de alertas de conformidade legal."""
    alertas = []
    for nome, grp in df.groupby("funcionario"):
        horas_mes = grp["horas"].sum()
        if horas_mes > _MAX_HORAS_MES:
            alertas.append(f"⚠️ {nome}: {horas_mes}h/mês excede limite de {_MAX_HORAS_MES}h")

        # Verifica intervalo mínimo entre plantões
        trabalho = grp[grp["tipo"] == "TRABALHO"]["data"].tolist()
        datas_ord = sorted(pd.to_datetime(trabalho))
        for i in range(1, len(datas_ord)):
            delta_h = (datas_ord[i] - datas_ord[i - 1]).total_seconds() / 3600
            if delta_h < _FOLGA_MINIMA:
                alertas.append(
                    f"❌ {nome}: intervalo de {delta_h:.0f}h entre plantões "
                    f"({datas_ord[i-1].date()} → {datas_ord[i].date()}) "
                    f"abaixo do mínimo de {_FOLGA_MINIMA}h"
                )
    return alertas


_OBS_ESCALA = "Escala 12x36"


def salvar_escala_no_banco(df: pd.DataFrame) -> int:
    """Grava os dias de trabalho no ponto (registros + registros_ponto, via inserir_registro).
    Dia que já tem ponto lançado fica como está. Retorna nº inseridos.

    Antes gravava só em registros_ponto — a tabela legada que o Relatórios de Ponto,
    a folha e o espelho não leem; a escala salva não aparecia em lugar nenhum."""
    try:
        from utils.db_registros import inserir_registro
    except ImportError:
        from db_registros import inserir_registro
    inseridos = 0
    try:
        with get_connection() as conn:
            for _, r in df[df["tipo"] == "TRABALHO"].iterrows():
                ja_tem = conn.execute("SELECT 1 FROM registros WHERE nome=? AND data=?",
                                      (r["funcionario"], str(r["data"]))).fetchone()
                if ja_tem:
                    continue
                if inserir_registro(conn, {"nome": r["funcionario"], "data": str(r["data"]),
                                           "entrada": r["entrada"], "saida": r["saida"],
                                           "normal": 12.0, "observacao": _OBS_ESCALA}):
                    inseridos += 1
    except Exception as e:
        logger.error("salvar_escala_no_banco: %s", e)
    return inseridos


def remover_escala_salva(nomes: list[str], mes: int, ano: int) -> int:
    """Desfaz uma escala 12x36 salva: apaga do ponto do mês os dias lançados por ela
    (observação "Escala 12x36"); pontos lançados de outro jeito ficam. Retorna nº removidos."""
    if not nomes:
        return 0
    prefixo = f"{int(ano):04d}-{int(mes):02d}-%"
    ph = ",".join("?" * len(nomes))
    removidos = 0
    try:
        with get_connection() as conn:
            for tabela in ("registros", "registros_ponto"):
                cur = conn.execute(
                    f"DELETE FROM {tabela} WHERE observacao=? AND data LIKE ? AND nome IN ({ph})",
                    (_OBS_ESCALA, prefixo, *nomes),
                )
                if tabela == "registros":
                    removidos = cur.rowcount or 0
    except Exception as e:
        logger.error("remover_escala_salva: %s", e)
    return removidos


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_jornada_12x36() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Jornada 12x36",
        subtitulo="Controle e geração de escala 12x36 para saúde e segurança. Valida limites legais automaticamente.",
        icone="🔄",
    )

    try:
        with get_connection() as conn:
            todos = [r[0] for r in conn.execute(
                """SELECT nome FROM funcionarios WHERE status='Ativo'
                   AND (tipo_escala LIKE '%12x36%' OR tipo_escala IS NULL)
                   ORDER BY nome"""
            ).fetchall()]
    except Exception:
        todos = []

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        selecionados = st.multiselect(
            "Funcionários (escala 12x36)", todos, key="j12_funcs",
            placeholder="Selecione os plantonistas",
        )
    with c2:
        mes = st.selectbox("Mês", range(1, 13), index=date.today().month - 1, format_func=MESES_DICT.get, key="j12_mes")
    with c3:
        ano = st.number_input("Ano", value=date.today().year, step=1, key="j12_ano")

    inicio = st.text_input("Horário de início do plantão (HH:MM)", value="07:00", key="j12_inicio")

    if not selecionados:
        st.info("Selecione ao menos um funcionário.")
        return

    with st.expander("↩️ Desfazer uma escala já salva neste mês"):
        st.caption(f"Remove do ponto de **{MESES_DICT.get(int(mes))}/{int(ano)}** os dias que a escala 12x36 "
                   "lançou para os funcionários selecionados. Pontos lançados de outro jeito ficam.")
        st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
        _conf_rm = st.checkbox("Confirmar remoção da escala salva", key="j12_rm_conf")
        if st.button("🗑️ Remover escala salva", key="j12_rm_btn", type="secondary", disabled=not _conf_rm):
            n = remover_escala_salva(selecionados, int(mes), int(ano))
            st.success(f"✅ {n} dia(s) de escala removido(s) do ponto.")

    if st.button("⚙️ Gerar Escala 12x36", type="primary", key="j12_gerar"):
        df_esc = gerar_escala_12x36(selecionados, int(mes), int(ano), inicio)
        st.session_state["_j12_df"] = df_esc
        alertas = validar_escala_12x36(df_esc)
        st.session_state["_j12_alertas"] = alertas

    df_esc = st.session_state.get("_j12_df")
    if df_esc is None or df_esc.empty:
        return

    alertas = st.session_state.get("_j12_alertas", [])

    # ── Alertas legais ────────────────────────────────────────────────────────
    if alertas:
        st.error("**Alertas de conformidade legal:**")
        for a in alertas:
            st.markdown(f"- {a}")
    else:
        st.success("✅ Escala dentro dos limites legais da CLT")

    # ── KPIs ──────────────────────────────────────────────────────────────────
    resumo = (df_esc.groupby("funcionario")
              .agg(plantoes=("tipo", lambda x: (x == "TRABALHO").sum()),
                   horas=("horas", "sum"))
              .reset_index())
    k1, k2, k3 = st.columns(3)
    k1.metric("👥 Plantonistas", len(selecionados))
    k2.metric("🕐 Plantões/funcionário (avg)", f"{num_br(resumo['plantoes'].mean(), '.0f')}")
    k3.metric("⏱️ Horas/mês (avg)", f"{num_br(resumo['horas'].mean(), '.0f')}h")

    # ── Visualização da escala ────────────────────────────────────────────────
    st.markdown("### 📅 Grade de Escala")
    pivot = df_esc.pivot_table(
        index="funcionario", columns="data", values="tipo", aggfunc="first"
    )
    def _colorir(val: str) -> str:
        if val == "TRABALHO":
            return "background-color: #c8e6c9; color: #1b5e20"
        return "background-color: #ffcdd2; color: #b71c1c"

    try:
        st.dataframe(pivot.style.applymap(_colorir), width="stretch")
    except Exception:
        st.dataframe(pivot, width="stretch")

    # ── Resumo por funcionário ────────────────────────────────────────────────
    st.markdown("### 📊 Resumo por Funcionário")
    _df_resumo_j = resumo.rename(columns={
        "funcionario": "Nome", "plantoes": "Plantões", "horas": "Horas/Mês"
    })
    st.dataframe(_df_resumo_j, width="stretch", hide_index=True)
    if _exportar:
        _exportar(_df_resumo_j, nome="jornada_12x36", key_prefix="j12_res",
                  titulo_pdf="Jornada 12x36 — Resumo por Funcionário")

    # ── Salvar no banco ───────────────────────────────────────────────────────
    st.divider()
    st.warning("⚠️ Salvar lança os dias de trabalho no ponto. Dia que já tem ponto lançado fica como está.")
    if st.checkbox("Confirmar importação da escala para o banco de ponto", key="j12_conf"):
        if st.button("💾 Salvar Escala no Banco", type="primary",
                     disabled=bool(alertas), key="j12_salvar"):
            n = salvar_escala_no_banco(df_esc)
            st.success(f"✅ {n} registros de ponto inseridos.")
