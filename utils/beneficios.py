# -*- coding: utf-8 -*-
"""
utils/beneficios.py
====================
Controle de Vale Transporte (VT) e Vale Alimentação/Refeição (VA/VR).

Regras legais implementadas:
  - VT: desconto máximo 6% do salário base (Lei 7.418/85)
  - VA/VR: sem desconto obrigatório (conforme política da empresa)
  - Cálculo proporcional por dias úteis trabalhados

Migração: tabelas criadas via _garantir_tabelas() (lazy DDL, antes da 4.0 formal).
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.download_utils import exibir_erro as _exibir_erro
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
    try:
        from export_utils import botoes_exportar as _exportar
    except ImportError:
        _exportar = None


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


try:
    from utils.formatadores import formatar_moeda
except ImportError:
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)

_DDL = """
CREATE TABLE IF NOT EXISTS beneficios_tipos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL UNIQUE,
    tipo        TEXT NOT NULL DEFAULT 'va',
    valor_dia   REAL NOT NULL DEFAULT 0,
    operadora   TEXT DEFAULT '',
    ativo       INTEGER DEFAULT 1,
    criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS beneficio_funcionario (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    funcionario     TEXT NOT NULL,
    tipo_id         INTEGER NOT NULL REFERENCES beneficios_tipos(id),
    dias_uteis_mes  INTEGER DEFAULT 22,
    percentual_desc REAL DEFAULT 0,
    ativo           INTEGER DEFAULT 1,
    data_inicio     TEXT DEFAULT '',
    observacoes     TEXT DEFAULT '',
    criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE(funcionario, tipo_id)
);
"""

_TIPOS_BENEFICIO = {
    "vt":           "Vale Transporte",
    "va":           "Vale Alimentação",
    "vr":           "Vale Refeição",
    "plano_saude":  "Plano de Saúde",
    "outros":       "Outros",
}

_VT_DESCONTO_MAX = 0.06  # 6% do salário base (Lei 7.418/85)


def _garantir_tabelas() -> None:
    try:
        with get_connection() as conn:
            conn.executescript(_DDL)
    except Exception as e:
        logger.error("beneficios._garantir_tabelas: %s", e)


# ─────────────────────────────────────────────────────────────────────────────
# REGRAS DE CÁLCULO
# ─────────────────────────────────────────────────────────────────────────────

def calcular_vt_funcionario(
    salario: float,
    valor_dia: float,
    dias_uteis: int = 22,
) -> dict:
    """Calcula VT com desconto de 6% capped no valor do benefício."""
    valor_total = round(valor_dia * dias_uteis, 2)
    desconto_legal = round(salario * _VT_DESCONTO_MAX, 2)
    desconto_real  = min(desconto_legal, valor_total)
    custo_empresa  = round(valor_total - desconto_real, 2)
    return {
        "valor_total":   valor_total,
        "desconto_func": desconto_real,
        "custo_empresa": custo_empresa,
    }


def calcular_beneficios_folha(mes: Optional[int] = None, ano: Optional[int] = None) -> pd.DataFrame:
    """Calcula custo de benefícios para todos os funcionários no mês."""
    _garantir_tabelas()
    hoje = date.today()
    mes  = mes or hoje.month
    ano  = ano or hoje.year

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT bf.funcionario, bt.nome AS beneficio, bt.tipo,
                          bt.valor_dia, bf.dias_uteis_mes, bf.percentual_desc,
                          f.salario_base
                   FROM beneficio_funcionario bf
                   JOIN beneficios_tipos bt ON bt.id = bf.tipo_id
                   LEFT JOIN funcionarios f ON f.nome = bf.funcionario
                   WHERE bf.ativo = 1 AND bt.ativo = 1 AND f.status = 'Ativo'
                   ORDER BY bf.funcionario, bt.tipo""",
                conn,
            )
    except Exception as e:
        logger.error("calcular_beneficios_folha: %s", e)
        return pd.DataFrame()

    if df.empty:
        return df

    def _calcular_row(r: pd.Series) -> pd.Series:
        salario   = float(r.get("salario_base") or 0)
        val_dia   = float(r["valor_dia"])
        dias      = int(r["dias_uteis_mes"])
        pct_desc  = float(r.get("percentual_desc") or 0)
        tipo      = r["tipo"]

        valor_total = round(val_dia * dias, 2)

        if tipo == "vt":
            calc = calcular_vt_funcionario(salario, val_dia, dias)
            desconto = calc["desconto_func"]
        else:
            desconto = round(valor_total * pct_desc / 100, 2)

        custo_emp = round(valor_total - desconto, 2)
        return pd.Series({
            "valor_total":   valor_total,
            "desconto_func": desconto,
            "custo_empresa": custo_emp,
        })

    extras = df.apply(_calcular_row, axis=1)
    df = pd.concat([df, extras], axis=1)
    return df


# ─────────────────────────────────────────────────────────────────────────────
# CRUD
# ─────────────────────────────────────────────────────────────────────────────

def listar_tipos() -> pd.DataFrame:
    _garantir_tabelas()
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT * FROM beneficios_tipos ORDER BY nome", conn
            )
    except Exception:
        return pd.DataFrame()


def salvar_tipo(nome: str, tipo: str, valor_dia: float, operadora: str) -> bool:
    _garantir_tabelas()
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO beneficios_tipos (nome, tipo, valor_dia, operadora) VALUES (?,?,?,?)",
                (nome, tipo, valor_dia, operadora),
            )
        return True
    except Exception as e:
        logger.error("salvar_tipo: %s", e)
        return False


def vincular_funcionario(funcionario: str, tipo_id: int, dias: int,
                         pct_desc: float, inicio: str) -> bool:
    _garantir_tabelas()
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO beneficio_funcionario
                   (funcionario, tipo_id, dias_uteis_mes, percentual_desc, data_inicio)
                   VALUES (?,?,?,?,?)""",
                (funcionario, tipo_id, dias, pct_desc, inicio),
            )
        return True
    except Exception as e:
        logger.error("vincular_funcionario: %s", e)
        return False


def remover_vinculo(funcionario: str, tipo_id: int) -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                "UPDATE beneficio_funcionario SET ativo=0 WHERE funcionario=? AND tipo_id=?",
                (funcionario, tipo_id),
            )
        return True
    except Exception as e:
        logger.error("remover_vinculo: %s", e)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_beneficios() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Benefícios — VT / VA / VR",
        subtitulo="Controle de Vale Transporte e Vale Alimentação com cálculo de desconto legal (6%).",
        icone="🎫",
    )

    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]
    except Exception:
        nomes = []

    hoje = date.today()
    tab_rel, tab_tipos, tab_vincular, tab_simul = st.tabs([
        "📋 Relatório Mensal",
        "⚙️ Tipos de Benefício",
        "👤 Vincular Funcionário",
        "🧮 Simulador VT",
    ])

    with tab_rel:
        c1, c2 = st.columns(2)
        with c1:
            mes_r = st.selectbox("Mês", list(range(1, 13)), index=hoje.month - 1,
                                  format_func=lambda m: ["Jan","Fev","Mar","Abr","Mai","Jun",
                                                          "Jul","Ago","Set","Out","Nov","Dez"][m-1],
                                  key="ben_mes")
        with c2:
            ano_r = st.number_input("Ano", 2020, 2035, hoje.year, key="ben_ano")

        df_fold = calcular_beneficios_folha(int(mes_r), int(ano_r))
        if df_fold.empty:
            st.info("Nenhum benefício configurado. Cadastre tipos e vincule funcionários.")
        else:
            k1, k2, k3 = st.columns(3)
            k1.metric("👥 Funcionários c/ benefício", df_fold["funcionario"].nunique())
            k2.metric("💰 Custo empresa total",
                      f"R$ {num_br(df_fold['custo_empresa'].sum(), ',.2f')}")
            k3.metric("💳 Desconto total funcionários",
                      f"R$ {num_br(df_fold['desconto_func'].sum(), ',.2f')}")

            _df_benef = df_fold[["funcionario", "beneficio", "tipo", "valor_total",
                          "desconto_func", "custo_empresa"]].rename(columns={
                "funcionario": "Funcionário", "beneficio": "Benefício",
                "tipo": "Tipo", "valor_total": "Valor Total (R$)",
                "desconto_func": "Desconto Func. (R$)", "custo_empresa": "Custo Empresa (R$)",
            })
            st.dataframe(_df_benef, width="stretch", hide_index=True)
            if _exportar:
                _exportar(_df_benef, nome="beneficios_folha", key_prefix="benef_fold",
                          titulo_pdf="Benefícios — Resumo por Funcionário",
                          colunas_moeda=["Valor Total (R$)", "Desconto Func. (R$)", "Custo Empresa (R$)"])

            # Exportar Excel
            try:
                import io as _io
                buf = _io.BytesIO()
                df_fold.to_excel(buf, index=False)
                st.download_button("⬇️ Excel", buf.getvalue(),
                                   f"beneficios_{ano_r}_{mes_r:02d}.xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   key="ben_xl")
            except Exception:
                pass

    with tab_tipos:
        st.markdown("### Tipos de Benefício Cadastrados")
        df_tp = listar_tipos()
        if not df_tp.empty:
            _df_tipos = df_tp[["nome", "tipo", "valor_dia", "operadora", "ativo"]].rename(columns={
                "nome": "Nome", "tipo": "Tipo", "valor_dia": "Valor/Dia (R$)",
                "operadora": "Operadora", "ativo": "Ativo",
            })
            st.dataframe(_df_tipos, width="stretch", hide_index=True)
            if _exportar:
                _exportar(_df_tipos, nome="tipos_beneficio", key_prefix="benef_tipos",
                          titulo_pdf="Tipos de Benefício Cadastrados")

        st.markdown("### Cadastrar Novo Tipo")
        c1, c2 = st.columns(2)
        with c1:
            t_nome  = st.text_input("Nome do benefício", key="bt_nome")
        with c2:
            t_tipo  = st.selectbox("Tipo", list(_TIPOS_BENEFICIO.keys()),
                                   format_func=lambda k: _TIPOS_BENEFICIO[k], key="bt_tipo")
        c3, c4 = st.columns(2)
        with c3:
            t_vdia  = st.number_input("Valor por dia útil (R$)", 0.0, 1000.0, step=0.50, key="bt_vdia")
        with c4:
            t_oper  = st.text_input("Operadora / cartão", key="bt_oper")
        if st.button("✅ Salvar Tipo", type="primary", key="bt_salvar"):
            if salvar_tipo(t_nome, t_tipo, t_vdia, t_oper):
                st.success(f"✅ '{t_nome}' cadastrado.")
                st.rerun()
            else:
                st.error("❌ Falha ao salvar.")

    with tab_vincular:
        df_tp2 = listar_tipos()
        if df_tp2.empty:
            st.info("Cadastre tipos de benefício antes de vincular.")
        else:
            opts_tp = dict(zip(df_tp2["nome"], df_tp2["id"]))
            c1, c2 = st.columns(2)
            with c1:
                v_func = st.selectbox("Funcionário", nomes, key="bv_func")
            with c2:
                v_tipo = st.selectbox("Benefício", list(opts_tp.keys()), key="bv_tipo")
            c3, c4, c5 = st.columns(3)
            with c3:
                v_dias = st.number_input("Dias úteis/mês", 1, 31, 22, key="bv_dias")
            with c4:
                v_desc = st.number_input("Desconto % (VA/VR)", 0.0, 100.0, 0.0, key="bv_desc",
                                          help="Para VT o sistema aplica automaticamente 6%")
            with c5:
                v_ini  = st.text_input("Data início", value=hoje.isoformat(), key="bv_ini")
            if st.button("✅ Vincular", type="primary", key="bv_btn"):
                ok = vincular_funcionario(v_func, opts_tp[v_tipo], int(v_dias), v_desc, v_ini)
                if ok:
                    st.success(f"✅ {v_func} vinculado ao benefício '{v_tipo}'.")
                    st.rerun()
                else:
                    st.error("❌ Falha ao vincular.")

    with tab_simul:
        st.markdown("### Simulador de Desconto VT")
        st.info("Simula o desconto máximo legal de 6% do salário base no Vale Transporte (Lei 7.418/85).")
        c1, c2, c3 = st.columns(3)
        with c1:
            s_sal  = st.number_input("Salário base (R$)", 1320.0, 50000.0,
                                     value=2000.0, step=100.0, key="sim_sal")
        with c2:
            s_vdia = st.number_input("Valor do VT/dia (R$)", 0.0, 50.0,
                                     value=8.50, step=0.50, key="sim_vdia")
        with c3:
            s_dias = st.number_input("Dias úteis", 1, 31, 22, key="sim_dias")

        calc = calcular_vt_funcionario(float(s_sal), float(s_vdia), int(s_dias))
        r1, r2, r3 = st.columns(3)
        r1.metric("💳 VT Total",        f"R$ {num_br(calc['valor_total'], ',.2f')}")
        r2.metric("💸 Desconto Func.",  f"R$ {num_br(calc['desconto_func'], ',.2f')}",
                  delta=f"-{num_br(calc['desconto_func']/max(calc['valor_total'],0.01)*100, '.1f')}%",
                  delta_color="inverse")
        r3.metric("🏢 Custo Empresa",   f"R$ {num_br(calc['custo_empresa'], ',.2f')}")
        st.caption(
            f"Desconto aplicado: {formatar_moeda(s_sal*0.06)} (6% do salário) "
            f"{'— limitado ao valor do VT' if s_sal*0.06 > calc['valor_total'] else ''}."
        )
