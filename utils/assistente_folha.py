# -*- coding: utf-8 -*-
"""
utils/assistente_folha.py
=========================
Assistente de lançamento de folha a partir dos registros de ponto.

Fluxo:
  1. Usuário escolhe competência (mês/ano).
  2. O sistema agrega os registros de ponto (horas normais, extras, noturno, faltas).
  3. Junta com salario_base dos funcionários ativos.
  4. Calcula prévia completa de proventos/descontos via calcular_folha_funcionario().
  5. Usuário revisa, ajusta adicional de periculosidade/insalubridade individualmente.
  6. "Lançar Folha" persiste tudo em folha_mensal (status='rascunho').
"""
from __future__ import annotations

import json
import logging
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.folha_mensal import calcular_folha_funcionario, salvar_folha, MESES
except ImportError:
    from folha_mensal import calcular_folha_funcionario, salvar_folha, MESES

try:
    from utils.formatadores import formatar_moeda
except ImportError:
    try:
        from formatadores import formatar_moeda
    except ImportError:
        def formatar_moeda(v): return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Lógica de negócio
# ─────────────────────────────────────────────────────────────────────────────

def apurar_ponto(mes: int, ano: int) -> pd.DataFrame:
    """
    Agrega registros de ponto de todos os funcionários para a competência dada.

    Retorna DataFrame com colunas:
      nome, salario_base, horas_normais, horas_extra50, horas_extra100,
      horas_noturno, faltas, dias_trabalhados
    """
    mes_str = f"{mes:02d}"
    ano_str = str(ano)

    sql_ponto = """
        SELECT
            r.nome,
            COALESCE(SUM(r.normal), 0)           AS horas_normais,
            COALESCE(SUM(r.extra_50), 0)          AS horas_extra50,
            COALESCE(SUM(r.extra_100), 0)         AS horas_extra100,
            COALESCE(SUM(r.adicional_noturno), 0) AS horas_noturno,
            COUNT(*)                               AS dias_no_periodo,
            SUM(CASE WHEN r.entrada IS NULL AND r.saida IS NULL THEN 1 ELSE 0 END)
                                                   AS faltas
        FROM registros r
        WHERE strftime('%Y', r.data) = ?
          AND strftime('%m', r.data) = ?
        GROUP BY r.nome
        ORDER BY r.nome
    """

    sql_func = """
        SELECT nome, COALESCE(salario_base, 0) AS salario_base
        FROM funcionarios
        WHERE status = 'Ativo'
    """

    try:
        with get_connection() as conn:
            df_ponto = pd.read_sql(sql_ponto, conn, params=[ano_str, mes_str])
            df_func  = pd.read_sql(sql_func,  conn)
    except Exception as e:
        logger.error("apurar_ponto: %s", e)
        return pd.DataFrame()

    if df_ponto.empty:
        return pd.DataFrame()

    # Join: mantém todos os funcionários que bateram ponto,
    # preenche salario_base = 0 quando não encontrado em funcionarios
    merged = df_ponto.merge(df_func, on="nome", how="left")
    merged["salario_base"] = merged["salario_base"].fillna(0.0)
    return merged


def calcular_previa(
    df_ponto: pd.DataFrame,
    ajustes: Optional[dict] = None,
    vales: Optional[dict] = None,
    pensoes: Optional[dict] = None,
) -> pd.DataFrame:
    """
    Recebe o DataFrame de `apurar_ponto` mais um dict de ajustes opcionais por funcionário.

    ajustes = {
        "NOME FUNC": {
            "adicional_periculosidade": True/False,
            "adicional_insalubridade": "" | "minimo" | "medio" | "maximo",
            "vt": float,
            "va_vr": float,
            "outros_proventos": float,
        }
    }

    vales = {"NOME FUNC": total} — adiantamentos/vales do mês (utils.vales), descontados.

    Retorna DataFrame com os resultados calculados + colunas auxiliares.
    """
    if ajustes is None:
        ajustes = {}
    vales = vales or {}
    pensoes = pensoes or {}  # {"NOME FUNC": [regras]} — utils.pensao.regras_da_competencia

    rows = []
    for _, r in df_ponto.iterrows():
        nome = r["nome"]
        adj  = ajustes.get(nome, {})
        calc = calcular_folha_funcionario(
            salario_base=float(r["salario_base"]),
            horas_extras_50=float(r["horas_extra50"]),
            horas_extras_100=float(r["horas_extra100"]),
            adicional_noturno_h=float(r["horas_noturno"]),
            adicional_periculosidade=bool(adj.get("adicional_periculosidade", False)),
            adicional_insalubridade=str(adj.get("adicional_insalubridade", "")),
            vt=float(adj.get("vt", 0.0)),
            va_vr=float(adj.get("va_vr", 0.0)),
            outros_proventos=float(adj.get("outros_proventos", 0.0)),
            faltas=int(r["faltas"]),
            adiantamentos=float(vales.get(nome, 0.0)),
            pensoes=pensoes.get(nome),
        )
        rows.append({
            "nome":           nome,
            "salario_base":   r["salario_base"],
            "horas_normais":  r["horas_normais"],
            "horas_extra50":  r["horas_extra50"],
            "horas_extra100": r["horas_extra100"],
            "faltas":         r["faltas"],
            **calc,
        })

    return pd.DataFrame(rows) if rows else pd.DataFrame()


def lancar_folha(
    df_previa: pd.DataFrame,
    mes: int,
    ano: int,
    usuario: str = "",
) -> tuple[int, int]:
    """
    Persiste a prévia na tabela folha_mensal (status='rascunho').
    Retorna (sucessos, erros).
    """
    ok = err = 0
    for _, r in df_previa.iterrows():
        proventos = {
            "salario_base":             r.get("salario_base", 0),
            "horas_extras_50":          r.get("horas_extras_50", 0),
            "horas_extras_100":         r.get("horas_extras_100", 0),
            "adicional_noturno":        r.get("adicional_noturno", 0),
            "adicional_periculosidade": r.get("adicional_periculosidade", 0),
            "adicional_insalubridade":  r.get("adicional_insalubridade", 0),
            "outros_proventos":         r.get("outros_proventos", 0),
            "total_proventos":          r.get("total_proventos", 0),
        }
        descontos = {
            "desconto_falta": r.get("desconto_falta", 0),
            "inss":           r.get("inss", 0),
            "irrf":           r.get("irrf", 0),
            "desconto_vt":    r.get("desconto_vt", 0),
            "adiantamentos":  r.get("adiantamentos", 0),
            "pensao_alimenticia": r.get("pensao_alimenticia", 0),
            "pensao_detalhe": r.get("pensao_detalhe") or {},
            "total_descontos":r.get("total_descontos", 0),
        }
        dados = {
            "funcionario":    r["nome"],
            "mes":            mes,
            "ano":            ano,
            "salario_base":   r.get("salario_base", 0),
            "proventos_json": json.dumps(proventos, ensure_ascii=False),
            "descontos_json": json.dumps(descontos, ensure_ascii=False),
            "fgts":           r.get("fgts", 0),
            "liquido":        r.get("liquido", 0),
            "status":         "rascunho",
            "registrado_por": usuario,
            "observacoes":    "Lançado pelo Assistente de Folha via Ponto",
        }
        rid = salvar_folha(dados)
        if rid and rid > 0:
            ok += 1
        else:
            err += 1
    return ok, err


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_assistente_folha() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "Assistente de Folha — Ponto",
        subtitulo="Calcula a prévia da folha mensal a partir dos registros de ponto.",
        icone="🧮",
    )

    from datetime import date as _date
    hoje = _date.today()

    # ── Seleção de competência ────────────────────────────────────────────────
    with st.form("form_competencia"):
        c1, c2, c3 = st.columns([2, 2, 1])
        with c1:
            mes_sel = st.selectbox(
                "Mês",
                list(range(1, 13)),
                index=hoje.month - 1,
                format_func=lambda m: MESES[m - 1],
                key="af_mes",
            )
        with c2:
            ano_sel = st.number_input(
                "Ano", min_value=2020, max_value=hoje.year + 1,
                value=hoje.year, step=1, key="af_ano",
            )
        with c3:
            st.markdown("<br>", unsafe_allow_html=True)
            apurar = st.form_submit_button(
                "📊 Apurar Ponto", type="primary", width="stretch"
            )

    if apurar or "af_df_ponto" in st.session_state:
        if apurar:
            df_ponto = apurar_ponto(int(mes_sel), int(ano_sel))
            st.session_state["af_df_ponto"] = df_ponto
            st.session_state["af_mes_sel"]  = int(mes_sel)
            st.session_state["af_ano_sel"]  = int(ano_sel)
            st.session_state.pop("af_ajustes", None)

        df_ponto = st.session_state.get("af_df_ponto", pd.DataFrame())
        mes_comp = st.session_state.get("af_mes_sel", mes_sel)
        ano_comp = st.session_state.get("af_ano_sel", ano_sel)

        if df_ponto.empty:
            st.warning(
                f"Nenhum registro de ponto encontrado para {MESES[mes_comp - 1]}/{ano_comp}."
            )
            return

        st.markdown(
            f"**{len(df_ponto)} funcionário(s)** com ponto registrado em "
            f"{MESES[mes_comp - 1]}/{ano_comp}"
        )

        # ── Tabela de resumo de ponto ─────────────────────────────────────────
        with st.expander("Resumo do Ponto Apurado", expanded=False):
            st.dataframe(
                df_ponto[["nome", "horas_normais", "horas_extra50",
                           "horas_extra100", "horas_noturno", "faltas"]].rename(
                    columns={
                        "nome": "Funcionário",
                        "horas_normais": "H. Normais",
                        "horas_extra50": "HE 50%",
                        "horas_extra100": "HE 100%",
                        "horas_noturno": "Ad. Noturno",
                        "faltas": "Faltas",
                    }
                ),
                width="stretch",
                hide_index=True,
            )

        # ── Ajustes por funcionário ───────────────────────────────────────────
        ajustes = st.session_state.get("af_ajustes", {})

        with st.expander("Ajustes Individuais (opcional)", expanded=False):
            st.caption(
                "Marque adicional de periculosidade/insalubridade para funcionários específicos."
            )
            for _, row in df_ponto.iterrows():
                nome = row["nome"]
                adj  = ajustes.get(nome, {})
                with st.container():
                    st.markdown(f"**{nome}** — Salário base: {formatar_moeda(row['salario_base'])}")
                    ca, cb, cc, cd = st.columns([2, 2, 2, 2])
                    with ca:
                        perig = st.checkbox(
                            "Periculosidade (+30%)",
                            value=bool(adj.get("adicional_periculosidade", False)),
                            key=f"af_perig_{nome}",
                        )
                    with cb:
                        insalub_opts = {"": "Nenhum", "minimo": "Insalub. Mín (10%)",
                                        "medio": "Insalub. Méd (20%)", "maximo": "Insalub. Máx (40%)"}
                        insalub = st.selectbox(
                            "Insalubridade",
                            list(insalub_opts.keys()),
                            format_func=lambda k: insalub_opts[k],
                            index=list(insalub_opts.keys()).index(adj.get("adicional_insalubridade", "")),
                            key=f"af_insalub_{nome}",
                        )
                    with cc:
                        vt = st.number_input(
                            "VT (R$)", min_value=0.0, step=10.0,
                            value=float(adj.get("vt", 0.0)),
                            key=f"af_vt_{nome}",
                        )
                    with cd:
                        outros = st.number_input(
                            "Outros proventos", min_value=0.0, step=10.0,
                            value=float(adj.get("outros_proventos", 0.0)),
                            key=f"af_outros_{nome}",
                        )
                    ajustes[nome] = {
                        "adicional_periculosidade": perig,
                        "adicional_insalubridade":  insalub,
                        "vt":                       vt,
                        "outros_proventos":         outros,
                    }
                    st.divider()

            st.session_state["af_ajustes"] = ajustes

        # ── Prévia da folha ───────────────────────────────────────────────────
        try:
            from utils.vales import total_vales_por_funcionario
            from utils.pensao import regras_da_competencia
        except ImportError:
            from vales import total_vales_por_funcionario
            from pensao import regras_da_competencia
        df_previa = calcular_previa(df_ponto, ajustes, total_vales_por_funcionario(int(mes_comp), int(ano_comp)),
                                    regras_da_competencia(int(mes_comp), int(ano_comp)))

        if df_previa.empty:
            return

        st.markdown("#### Prévia da Folha")
        col_display = [
            "nome", "salario_base", "total_proventos",
            "inss", "irrf", "fgts", "liquido",
        ]
        col_labels = {
            "nome": "Funcionário",
            "salario_base": "Salário Base",
            "total_proventos": "Proventos",
            "inss": "INSS",
            "irrf": "IRRF",
            "fgts": "FGTS",
            "liquido": "Líquido",
            "adiantamentos": "Vales",
            "pensao_alimenticia": "Pensão",
        }
        for extra in ("adiantamentos", "pensao_alimenticia"):  # só aparecem quando alguém tem
            if extra in df_previa.columns and df_previa[extra].fillna(0).sum() > 0:
                col_display.insert(col_display.index("fgts"), extra)
        df_exibir = df_previa[col_display].copy()
        for col in [c for c in col_display if c != "nome"]:
            df_exibir[col] = df_exibir[col].apply(formatar_moeda)
        df_exibir.rename(columns=col_labels, inplace=True)

        st.dataframe(df_exibir, width="stretch", hide_index=True)

        # Totais
        total_liq = df_previa["liquido"].sum()
        total_fgts = df_previa["fgts"].sum()
        m1, m2, m3 = st.columns(3)
        m1.metric("Total Líquido", formatar_moeda(total_liq))
        m2.metric("Total FGTS",    formatar_moeda(total_fgts))
        m3.metric("Funcionários",  len(df_previa))

        # ── Lançar folha ─────────────────────────────────────────────────────
        st.divider()
        st.warning(
            "⚠️ Ao lançar, os dados serão gravados como **Rascunho** em Folha Mensal. "
            "Registros existentes para esta competência serão substituídos.",
        )
        confirmar = st.checkbox(
            f"Confirmar lançamento da folha de {MESES[mes_comp - 1]}/{ano_comp}",
            key="af_confirmar",
        )
        if st.button(
            "🚀 Lançar Folha",
            type="primary",
            disabled=not confirmar,
            key="af_lancar",
            width="content",
        ):
            try:
                usuario = st.session_state.get("usuario_logado", "")
                ok, err = lancar_folha(df_previa, mes_comp, ano_comp, usuario)
                if ok > 0:
                    st.success(
                        f"✅ {ok} registro(s) lançado(s) com sucesso em Folha Mensal "
                        f"({MESES[mes_comp - 1]}/{ano_comp})."
                    )
                if err > 0:
                    st.error(f"❌ {err} registro(s) falharam. Verifique os logs.")
                # Limpa estado após lançamento
                for k in ("af_df_ponto", "af_ajustes", "af_mes_sel", "af_ano_sel"):
                    st.session_state.pop(k, None)
            except Exception as e:
                st.error(f"❌ Erro ao lançar folha: {e}")
                logger.exception("aba_assistente_folha.lancar: %s", e)
