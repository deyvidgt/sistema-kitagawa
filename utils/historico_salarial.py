# -*- coding: utf-8 -*-
"""
utils/historico_salarial.py
============================
Controle de histórico de reajustes salariais — Sistema Kitagawa.

Funcionalidades:
  • Tabela `historico_salarial` com versionamento automático por funcionário
  • Registro automático ao alterar salario_base em `funcionarios`
  • Gráfico de evolução salarial individual (Plotly)
  • Aba Streamlit integrada à tela de Funcionários

Uso:
    from utils.historico_salarial import (
        registrar_reajuste,
        obter_historico,
        aba_historico_salarial,
    )

    # Ao alterar salário:
    registrar_reajuste(
        nome="João Silva",
        salario_anterior=2500.00,
        salario_novo=2750.00,
        motivo="Dissídio 2026",
        responsavel="Gestor RH",
    )
"""
from __future__ import annotations

import logging
import math
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st
from utils.download_utils import plotly_chart as _plotly_chart


from utils.db import get_connection

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

MOTIVOS_REAJUSTE = [
    "Dissídio coletivo",
    "Promoção de cargo",
    "Mérito / desempenho",
    "Equiparação salarial",
    "Negociação individual",
    "Reajuste de mercado",
    "Admissão (salário inicial)",
    "Outro",
]


def criar_tabela() -> None:
    """Cria tabela historico_salarial se não existir. Idempotente."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS historico_salarial (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT    NOT NULL,
                data_reajuste    TEXT    NOT NULL DEFAULT (date('now')),
                salario_anterior REAL    NOT NULL DEFAULT 0.0,
                salario_novo     REAL    NOT NULL DEFAULT 0.0,
                percentual       REAL    GENERATED ALWAYS AS (
                    CASE WHEN salario_anterior > 0
                         THEN ROUND((salario_novo - salario_anterior) / salario_anterior * 100, 2)
                         ELSE 0.0
                    END
                ) VIRTUAL,
                motivo           TEXT    NOT NULL DEFAULT '',
                observacao       TEXT    DEFAULT '',
                responsavel      TEXT    DEFAULT '',
                created_at       TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_hs_func_data
            ON historico_salarial (nome_funcionario, data_reajuste)
        """)
    logger.debug("historico_salarial: tabela verificada.")


# Garante que a tabela existe ao importar o módulo
try:
    criar_tabela()
except Exception as _e:
    logger.warning("historico_salarial: falha ao criar tabela — %s", _e)


# ─────────────────────────────────────────────────────────────────────────────
# CRUD
# ─────────────────────────────────────────────────────────────────────────────

def registrar_reajuste(
    nome: str,
    salario_anterior: float,
    salario_novo: float,
    motivo: str = "",
    observacao: str = "",
    responsavel: str = "",
    data_reajuste: Optional[date] = None,
) -> bool:
    """
    Registra um reajuste salarial. Retorna True em caso de sucesso.

    Deve ser chamada ANTES de atualizar salario_base na tabela funcionarios
    para garantir rastreabilidade do valor anterior.

    Exemplo:
        registrar_reajuste("João", 2500.0, 2750.0, motivo="Dissídio 2026")
    """
    if math.isclose(salario_anterior, salario_novo, rel_tol=1e-9):
        return False  # sem mudança real, não registra

    # ✅ Validação: salários negativos não fazem sentido em histórico
    if salario_anterior < 0 or salario_novo < 0:
        logger.error("historico_salarial.registrar_reajuste: salário negativo "
                     "(anterior=%.2f novo=%.2f) para %s", salario_anterior, salario_novo, nome)
        return False

    data_str = str(data_reajuste or date.today())
    try:
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO historico_salarial
                    (nome_funcionario, data_reajuste, salario_anterior,
                     salario_novo, motivo, observacao, responsavel)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (nome, data_str, round(salario_anterior, 2),
                 round(salario_novo, 2), motivo, observacao, responsavel),
            )
        if _audit:
            try:
                _audit.registrar_criacao("historico_salarial", 0, {"nome": nome, "anterior": salario_anterior, "novo": salario_novo, "motivo": motivo})
            except Exception:
                pass
        logger.info(
            "historico_salarial: reajuste registrado — %s | R$ %.2f → R$ %.2f | %s",
            nome, salario_anterior, salario_novo, motivo,
        )
        return True
    except Exception as e:
        logger.error("historico_salarial.registrar_reajuste: %s", e)
        return False


def obter_historico(nome: str) -> pd.DataFrame:
    """Retorna o histórico de reajustes de um funcionário, mais recente primeiro."""
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT
                    data_reajuste,
                    salario_anterior,
                    salario_novo,
                    percentual,
                    motivo,
                    observacao,
                    responsavel,
                    created_at
                FROM historico_salarial
                WHERE nome_funcionario = ?
                ORDER BY data_reajuste DESC, id DESC
                """,
                conn,
                params=(nome,),
            )
        return df
    except Exception as e:
        logger.warning("historico_salarial.obter_historico(%r): %s", nome, e)
        return pd.DataFrame()


def obter_historico_todos() -> pd.DataFrame:
    """Retorna histórico completo de todos os funcionários."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """
                SELECT
                    nome_funcionario, data_reajuste, salario_anterior,
                    salario_novo, percentual, motivo, responsavel
                FROM historico_salarial
                ORDER BY data_reajuste DESC, nome_funcionario
                """,
                conn,
            )
    except Exception as e:
        logger.warning("historico_salarial.obter_historico_todos: %s", e)
        return pd.DataFrame()


def ultimo_salario_registrado(nome: str) -> Optional[float]:
    """
    Retorna o valor de ``salario_novo`` mais recente em ``historico_salarial``.

    ⚠️  Fonte: tabela ``historico_salarial``, coluna ``salario_novo``.
        Pode divergir de ``funcionarios.salario_base`` se o cadastro do
        funcionário for alterado sem passar por :func:`registrar_reajuste`.
        Para obter o salário vigente no cadastro use :func:`_salario_atual_db`.
    """
    try:
        with get_connection() as conn:
            row = conn.execute(
                """
                SELECT salario_novo FROM historico_salarial
                WHERE nome_funcionario = ?
                ORDER BY data_reajuste DESC, id DESC LIMIT 1
                """,
                (nome,),
            ).fetchone()
        return round(row[0], 2) if row else None
    except Exception as e:
        logger.warning("historico_salarial.ultimo_salario: %s", e)
        return None


def excluir_registro(id_registro: int) -> bool:
    """Remove um registro do histórico pelo ID."""
    try:
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM historico_salarial WHERE id = ?", (id_registro,)
            )
        if _audit:
            try:
                _audit.registrar_exclusao("historico_salarial", id_registro, {})
            except Exception:
                pass
        return True
    except Exception as e:
        logger.error("historico_salarial.excluir: %s", e)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _listar_funcionarios() -> list[str]:
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome FROM funcionarios ORDER BY nome"
            ).fetchall()
        return [r[0] for r in rows]
    except Exception:
        return []


def _salario_atual_db(nome: str) -> float:
    """
    Lê ``salario_base`` diretamente de ``funcionarios`` — fonte canônica.

    Use esta função sempre que precisar do salário vigente no cadastro.
    Não confundir com :func:`ultimo_salario_registrado`, que lê
    ``historico_salarial.salario_novo`` e pode estar desatualizada.
    """
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT COALESCE(salario_base, 0) AS salario_base FROM funcionarios WHERE nome = ?", (nome,)
            ).fetchone()
        return round(row[0], 2) if row else 0.0
    except Exception:
        return 0.0


# ─────────────────────────────────────────────────────────────────────────────
# GRÁFICO
# ─────────────────────────────────────────────────────────────────────────────

def _grafico_evolucao(df: pd.DataFrame, nome: str) -> None:
    """Renderiza gráfico de linha com a evolução salarial."""
    try:
        import plotly.graph_objects as go
    except ImportError:
        st.info("Instale plotly para visualizar o gráfico: pip install plotly")
        return

    if df.empty:
        st.info("Nenhum histórico registrado para exibir o gráfico.")
        return

    df_plot = df.sort_values("data_reajuste").copy()
    df_plot["data_reajuste"] = pd.to_datetime(df_plot["data_reajuste"])

    # Adiciona o ponto atual (salario_base de funcionarios) como último marco
    # do gráfico. A chave "salario_novo" é usada apenas para compatibilidade
    # com o eixo Y do gráfico — não representa uma coluna da tabela histórico.
    sal_atual = _salario_atual_db(nome)  # funcionarios.salario_base
    if sal_atual and sal_atual != df_plot["salario_novo"].iloc[-1]:
        hoje = pd.Timestamp(date.today())
        df_plot = pd.concat([
            df_plot,
            pd.DataFrame([{
                "data_reajuste": hoje,
                "salario_novo":  sal_atual,  # salario_base atual mapeado ao eixo Y
                "motivo":        "Atual",
                "percentual":    0,
            }])
        ], ignore_index=True)

    hover = df_plot.apply(
        lambda r: (
            f"<b>{_fmt_brl(r['salario_novo'])}</b><br>"
            f"{r.get('motivo','') or ''}<br>"
            f"{r['data_reajuste'].strftime('%d/%m/%Y')}"
        ), axis=1
    )

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df_plot["data_reajuste"],
        y=df_plot["salario_novo"],
        mode="lines+markers",
        line=dict(color="#1f4e79", width=2.5),
        marker=dict(size=9, color="#2e86de", line=dict(width=2, color="white")),
        hovertext=hover,
        hoverinfo="text",
        name="Salário",
    ))

    fig.update_layout(
        title=dict(text=f"Evolução salarial — {nome}", font_size=14, x=0.0),
        xaxis=dict(title="", showgrid=False, tickformat="%b/%Y"),
        yaxis=dict(
            title="R$",
            showgrid=True,
            gridcolor="rgba(0,0,0,0.06)",
            tickformat=",.0f",
            tickprefix="R$ ",
        ),
        plot_bgcolor="white",
        paper_bgcolor="rgba(0,0,0,0)",
        height=320,
        margin=dict(l=10, r=10, t=40, b=10),
        hovermode="x unified",
    )
    _plotly_chart(fig, width="stretch")


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def secao_historico_salarial() -> None:
    """
    Seção de histórico salarial — pode ser incorporada na aba Funcionários
    ou em Pagamentos e Trabalhistas.

    Uso em app.py:
        from utils.historico_salarial import secao_historico_salarial
        # dentro da aba Funcionários:
        secao_historico_salarial()
    """
    st.subheader("📈 Histórico Salarial")
    st.caption("Reajustes, dissídios e promoções por colaborador.")

    funcionarios = _listar_funcionarios()
    if not funcionarios:
        st.warning("Nenhum funcionário cadastrado.")
        return

    tab_consulta, tab_registrar, tab_geral = st.tabs([
        "🔍 Consultar histórico",
        "➕ Registrar reajuste",
        "📋 Visão geral",
    ])

    # ── TAB: CONSULTAR ────────────────────────────────────────────────────────
    with tab_consulta:
        col_sel, col_info = st.columns([2, 1])
        with col_sel:
            # Sincronizar com funcionário ativo
            _func_ativo_hsal_func_sel = st.session_state.get("kitagawa_func_ativo")
            nome_sel = st.selectbox(
                "Funcionário", funcionarios, key="hs_func_sel"
            )
            if nome_sel:
                st.session_state["kitagawa_func_ativo"] = nome_sel

        with col_info:
            sal_atual = _salario_atual_db(nome_sel)
            st.metric("Salário atual", _fmt_brl(sal_atual))

        df = obter_historico(nome_sel)
        if df.empty:
            st.info(
                f"Nenhum reajuste registrado para **{nome_sel}**. "
                "Use a aba **Registrar reajuste** para iniciar o histórico."
            )
        else:
            _grafico_evolucao(df, nome_sel)

            # Calcula variação total
            sal_inicial = float(df["salario_anterior"].iloc[-1])  # mais antigo
            var_total = (
                (sal_atual - sal_inicial) / sal_inicial * 100
                if sal_inicial > 0 else 0.0
            )

            m1, m2, m3 = st.columns(3)
            m1.metric("Salário inicial registrado", _fmt_brl(sal_inicial))
            m2.metric("Reajustes registrados", len(df))
            m3.metric(
                "Variação total",
                f"{num_br(var_total, '+.1f')}%",
                delta_color="normal",
            )

            st.markdown("---")

            # Tabela formatada
            df_exib = df.rename(columns={
                "data_reajuste":    "Data",
                "salario_anterior": "Anterior (R$)",
                "salario_novo":     "Novo (R$)",
                "percentual":       "Reajuste (%)",
                "motivo":           "Motivo",
                "observacao":       "Obs.",
                "responsavel":      "Responsável",
            })
            for col in ("Anterior (R$)", "Novo (R$)"):
                if col in df_exib.columns:
                    df_exib[col] = df_exib[col].apply(
                        lambda v: _fmt_brl(float(v)) if pd.notna(v) else ""
                    )
            if "Reajuste (%)" in df_exib.columns:
                df_exib["Reajuste (%)"] = df_exib["Reajuste (%)"].apply(
                    lambda v: f"{float(v):+.2f}%" if pd.notna(v) else ""
                )

            st.dataframe(
                df_exib[[c for c in [
                    "Data", "Anterior (R$)", "Novo (R$)", "Reajuste (%)",
                    "Motivo", "Obs.", "Responsável"
                ] if c in df_exib.columns]], width="stretch",
                hide_index=True,
            )

            # Opção de excluir registro
            with st.expander("🗑️ Remover registro incorreto"):
                try:
                    ids_raw = pd.read_sql(
                        "SELECT id, data_reajuste, salario_novo, motivo "
                        "FROM historico_salarial WHERE nome_funcionario = ? "
                        "ORDER BY data_reajuste DESC",
                        __import__("sqlite3").connect(
                            __import__("utils.db", fromlist=["_DB_PATH"])
                        ),
                        params=(nome_sel,),
                    )
                except Exception:
                    ids_raw = pd.DataFrame()

                with get_connection() as conn:
                    ids_rows = conn.execute(
                        "SELECT id, data_reajuste, salario_novo, motivo "
                        "FROM historico_salarial WHERE nome_funcionario = ? "
                        "ORDER BY data_reajuste DESC",
                        (nome_sel,),
                    ).fetchall()

                if ids_rows:
                    opcoes = {
                        f"ID {r[0]} — {r[1]} — {_fmt_brl(r[2])} — {r[3] or '(sem motivo)'}": r[0]
                        for r in ids_rows
                    }
                    sel_del = st.selectbox(
                        "Selecione o registro", list(opcoes.keys()), key="hs_del_sel"
                    )
                    st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
                    conf_del = st.checkbox("Confirmar exclusão do registro selecionado", key="hs_del_conf")
                    if st.button("🗑️ Remover este registro", key="hs_del_btn", type="secondary",
                                 disabled=not conf_del):
                        if excluir_registro(opcoes[sel_del]):
                            st.success("Registro removido.")
                            st.rerun()
                        else:
                            st.error("❌ Não foi possível remover o registro. Verifique os logs do sistema.")

    # ── TAB: REGISTRAR ────────────────────────────────────────────────────────
    with tab_registrar:
        st.markdown("Registre manualmente um reajuste salarial. O salário no cadastro **não é alterado** aqui — atualize-o em **Funcionários**.")

        r_col1, r_col2 = st.columns(2)
        with r_col1:
            r_nome = st.selectbox(
                "Funcionário", funcionarios, key="hs_reg_nome"
            )
            # sal_base_atual: lê funcionarios.salario_base — fonte canônica do
            # salário vigente. Torna-se o campo salario_anterior no registro
            # histórico, pois será o valor *antes* do reajuste que está sendo lançado.
            sal_base_atual = _salario_atual_db(r_nome)
            st.info(f"Salário atual no cadastro: **{_fmt_brl(sal_base_atual)}**")
            r_sal_novo = st.number_input(
                "Novo salário (R$)", min_value=0.01,
                value=sal_base_atual or 1320.0,
                step=50.0, format="%.2f", key="hs_reg_sal"
            )
        with r_col2:
            r_data = st.date_input(
                "Data do reajuste", value=date.today(), key="hs_reg_data", format="DD/MM/YYYY")
            r_motivo = st.selectbox(
                "Motivo", MOTIVOS_REAJUSTE, key="hs_reg_motivo"
            )
            r_responsavel = st.text_input(
                "Registrado por", key="hs_reg_resp",
                placeholder="Nome do gestor / RH",
            )

        r_obs = st.text_area(
            "Observação (opcional)", key="hs_reg_obs", height=68,
            placeholder="Ex.: Dissídio 2026 — sentença normativa da categoria...",
        )

        if not math.isclose(r_sal_novo, sal_base_atual, rel_tol=1e-9):
            delta_pct = (r_sal_novo - sal_base_atual) / sal_base_atual * 100 if sal_base_atual else 0
            st.metric(
                "Reajuste calculado",
                _fmt_brl(r_sal_novo),
                delta=f"{num_br(delta_pct, '+.1f')}%",
            )

        if st.button("💾 Salvar reajuste", key="hs_reg_salvar", type="primary"):
            if r_sal_novo <= 0:
                st.error("O novo salário deve ser maior que zero.")
            elif math.isclose(r_sal_novo, sal_base_atual, rel_tol=1e-9):
                st.warning("O novo salário é igual ao atual — nenhum reajuste registrado.")
            else:
                ok = registrar_reajuste(
                    nome=r_nome,
                    salario_anterior=sal_base_atual,  # funcionarios.salario_base vigente
                    salario_novo=r_sal_novo,
                    motivo=r_motivo,
                    observacao=r_obs,
                    responsavel=r_responsavel,
                    data_reajuste=r_data,
                )
                if ok:
                    st.success(
                        f"✅ Reajuste de **{_fmt_brl(sal_base_atual)}** → **{_fmt_brl(r_sal_novo)}** "
                        f"registrado para **{r_nome}**."
                    )
                    st.info(
                        "⚠️ Lembre-se de atualizar também o campo **Salário Base** "
                        "em **👥 Funcionários** para que os cálculos de folha utilizem o novo valor."
                    )
                    st.rerun()
                else:
                    st.error("Falha ao salvar. Verifique os logs.")

    # ── TAB: VISÃO GERAL ──────────────────────────────────────────────────────
    with tab_geral:
        df_all = obter_historico_todos()
        if df_all.empty:
            st.info("Nenhum reajuste registrado ainda.")
            return

        st.caption(f"Total de reajustes registrados: **{len(df_all)}**")

        # Filtro por período
        g1, g2 = st.columns(2)
        # ✅ FIX BUG #17: pd.to_datetime().dt.year.min() retorna NaN quando todas
        # as datas são inválidas → int(NaN) levanta ValueError crashando o slider.
        # errors='coerce' garante NaT em vez de exception; fillna() protege o int().
        _anos = pd.to_datetime(df_all["data_reajuste"], errors="coerce").dt.year.dropna()
        ano_min = int(_anos.min()) if not _anos.empty else date.today().year
        ano_max = int(_anos.max()) if not _anos.empty else date.today().year
        ano_filtro = g1.slider(
            "Ano", ano_min, ano_max, ano_max, key="hs_ano_filtro"
        )
        df_all["data_reajuste"] = pd.to_datetime(df_all["data_reajuste"])
        df_filtrado = df_all[df_all["data_reajuste"].dt.year == ano_filtro].copy()

        if df_filtrado.empty:
            st.info(f"Nenhum reajuste em {ano_filtro}.")
            return

        df_filtrado["data_reajuste"] = df_filtrado["data_reajuste"].dt.strftime("%d/%m/%Y")
        df_filtrado["salario_anterior"] = df_filtrado["salario_anterior"].apply(_fmt_brl)
        df_filtrado["salario_novo"]     = df_filtrado["salario_novo"].apply(_fmt_brl)
        df_filtrado["percentual"]       = df_filtrado["percentual"].apply(
            lambda v: f"{float(v):+.2f}%" if pd.notna(v) else ""
        )
        df_filtrado = df_filtrado.rename(columns={
            "nome_funcionario": "Funcionário",
            "data_reajuste":    "Data",
            "salario_anterior": "Anterior",
            "salario_novo":     "Novo",
            "percentual":       "Reajuste",
            "motivo":           "Motivo",
            "responsavel":      "Registrado por",
        })
        st.dataframe(df_filtrado, width="stretch", hide_index=True)

        # Export
        csv = df_filtrado.to_csv(index=False, encoding="utf-8-sig")
        st.download_button(
            "📥 Exportar CSV",
            data=csv,
            file_name=f"historico_salarial_{ano_filtro}.csv",
            mime="text/csv",
            key="hs_exp_csv",
        )


def aba_historico_salarial() -> None:
    """Facade standalone para histórico salarial."""
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina("📈 Histórico Salarial", "Evolução salarial por funcionário")
    secao_historico_salarial()
