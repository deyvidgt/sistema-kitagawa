# -*- coding: utf-8 -*-
"""
guia_fgts.py — Módulo de gestão das Guias do FGTS Digital (GFD)
=================================================================
Sistema Kitagawa v2026.5

Funcionalidades:
  • Registro de guias mensais (competência, valor, vencimento, status)
  • Alerta de guias próximas do vencimento ou não pagas
  • Histórico de recolhimentos por competência
  • Armazenamento do PDF da guia em exports/Guia do FGTS/
  • Dashboard com resumo financeiro do FGTS

Estrutura da guia GFD:
  Competência → mês/ano de referência da folha
  Vencimento  → geralmente dia 20 do mês seguinte
  Trabalhadores → total de vínculos ativos naquele mês
  Valor mensal → 8% da folha total
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


try:
    from utils.formatadores import formatar_moeda
except ImportError:
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.uploads_manager import (
        salvar_em_pasta_global, garantir_pastas_globais,
    )
    _UPLOADS_OK = True
except ImportError:
    try:
        from uploads_manager import salvar_em_pasta_global, garantir_pastas_globais
        _UPLOADS_OK = True
    except ImportError:
        _UPLOADS_OK = False

# ── Banco de dados ────────────────────────────────────────────────────────────

def _garantir_tabela(conn) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS guias_fgts (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            competencia     TEXT    NOT NULL,        -- 'YYYY-MM' ex: '2026-04'
            identificador   TEXT    DEFAULT '',      -- 0126050736535175-6
            num_trabalhadores INTEGER DEFAULT 0,
            valor_mensal    REAL    DEFAULT 0.0,
            valor_rescisorio REAL   DEFAULT 0.0,
            valor_total     REAL    DEFAULT 0.0,
            vencimento      TEXT    DEFAULT '',      -- 'YYYY-MM-DD'
            data_pagamento  TEXT    DEFAULT '',      -- preenchido ao marcar pago
            pago            INTEGER DEFAULT 0,       -- 0=pendente, 1=pago
            arquivo_nome    TEXT    DEFAULT '',
            arquivo_bytes   BLOB,
            observacao      TEXT    DEFAULT '',
            created_at      TIMESTAMP DEFAULT (datetime('now','localtime')),
            UNIQUE(competencia)
        );
        CREATE INDEX IF NOT EXISTS idx_fgts_competencia
            ON guias_fgts (competencia);
        CREATE INDEX IF NOT EXISTS idx_fgts_vencimento
            ON guias_fgts (vencimento);
    """)


def salvar_guia(
    competencia: str,
    valor_mensal: float,
    vencimento: str,
    num_trabalhadores: int = 0,
    valor_rescisorio: float = 0.0,
    identificador: str = "",
    observacao: str = "",
    arquivo_bytes: Optional[bytes] = None,
    arquivo_nome: str = "",
) -> bool:
    """
    Insere ou atualiza uma Guia do FGTS. UPSERT por competência.

    Args:
        competencia: 'YYYY-MM' (ex: '2026-04')
        valor_mensal: FGTS mensal em R$
        vencimento:   data de vencimento 'YYYY-MM-DD'
        ...
    """
    valor_total = round(valor_mensal + valor_rescisorio, 2)
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            conn.execute("""
                INSERT INTO guias_fgts
                  (competencia, identificador, num_trabalhadores,
                   valor_mensal, valor_rescisorio, valor_total,
                   vencimento, observacao, arquivo_bytes, arquivo_nome)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(competencia) DO UPDATE SET
                  identificador     = excluded.identificador,
                  num_trabalhadores = excluded.num_trabalhadores,
                  valor_mensal      = excluded.valor_mensal,
                  valor_rescisorio  = excluded.valor_rescisorio,
                  valor_total       = excluded.valor_total,
                  vencimento        = excluded.vencimento,
                  observacao        = excluded.observacao,
                  arquivo_bytes     = COALESCE(excluded.arquivo_bytes, arquivo_bytes),
                  arquivo_nome      = COALESCE(NULLIF(excluded.arquivo_nome,''), arquivo_nome)
            """, (
                competencia, identificador, num_trabalhadores,
                valor_mensal, valor_rescisorio, valor_total,
                vencimento, observacao,
                arquivo_bytes, arquivo_nome,
            ))
        return True
    except Exception as e:
        logger.exception("guia_fgts: erro ao salvar guia %s: %s", competencia, e)
        return False


def marcar_pago(competencia: str, data_pagamento: Optional[str] = None) -> bool:
    """Marca uma guia como paga."""
    data = data_pagamento or str(date.today())
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            conn.execute(
                "UPDATE guias_fgts SET pago=1, data_pagamento=? WHERE competencia=?",
                (data, competencia),
            )
        return True
    except Exception as e:
        logger.exception("guia_fgts: erro ao marcar pago: %s", e)
        return False


def listar_guias(ano: Optional[int] = None) -> pd.DataFrame:
    """Retorna DataFrame com todas as guias, com status calculado."""
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            sql = "SELECT * FROM guias_fgts"
            params: tuple = ()
            if ano:
                sql += " WHERE competencia LIKE ?"
                params = (f"{ano}-%",)
            sql += " ORDER BY competencia DESC"
            df = pd.read_sql(sql, conn, params=params)
    except Exception:
        return pd.DataFrame()

    if df.empty:
        return df

    hoje = date.today()
    def _status(row) -> str:
        if row["pago"]:
            return f"✅ Pago em {row['data_pagamento']}"
        try:
            venc = date.fromisoformat(row["vencimento"])
            dias = (venc - hoje).days
            if dias < 0:  return f"🔴 VENCIDA há {abs(dias)}d"
            if dias <= 5: return f"🔴 Vence em {dias}d — URGENTE"
            if dias <= 15: return f"🟡 Vence em {dias}d"
            return f"🟢 Vence em {dias}d"
        except Exception:
            return "⚪ Sem data"

    df["Status"]       = df.apply(_status, axis=1)
    df["competencia_fmt"] = df["competencia"].apply(
        lambda c: f"{c[5:7]}/{c[:4]}" if len(c) == 7 else c
    )
    return df


def alertas_fgts() -> list[dict]:
    """
    Retorna guias pendentes próximas do vencimento ou vencidas.
    Integra com dashboard_alertas.py.
    """
    alertas = []
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            rows = conn.execute("""
                SELECT competencia, valor_total, vencimento
                FROM guias_fgts
                WHERE pago = 0 AND vencimento != ''
                ORDER BY vencimento ASC
            """).fetchall()
    except Exception:
        return []

    hoje = date.today()
    for comp, valor, venc_str in rows:
        try:
            venc = date.fromisoformat(venc_str)
            dias = (venc - hoje).days
            if dias <= 15:
                nivel = "critico" if dias <= 5 or dias < 0 else "atencao"
                comp_fmt = f"{comp[5:7]}/{comp[:4]}" if len(comp) == 7 else comp
                alertas.append({
                    "competencia": comp,
                    "competencia_fmt": comp_fmt,
                    "valor": valor,
                    "vencimento": venc_str,
                    "dias_restantes": dias,
                    "nivel": nivel,
                    "mensagem": (
                        f"FGTS {comp_fmt} VENCIDA há {abs(dias)}d — {formatar_moeda(valor)}"
                        if dias < 0 else
                        f"FGTS {comp_fmt} vence em {dias}d — {formatar_moeda(valor)} — venc. {venc_str}"
                    ),
                })
        except ValueError:
            pass
    return alertas


# ── Interface Streamlit ───────────────────────────────────────────────────────

def aba_guia_fgts() -> None:
    """Aba de gestão das Guias do FGTS Digital."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Guias do FGTS Digital",
        subtitulo="GFD — Guia para Depósito do FGTS | Vencimento: dia 20 de cada mês",
        icone="🏦",
    )

    # Alertas no topo
    alertas = alertas_fgts()
    if alertas:
        for a in alertas:
            fn = st.error if a["nivel"] == "critico" else st.warning
            fn(f"**FGTS {a['competencia_fmt']}** — {a['mensagem']}")

    tab_hist, tab_nova, tab_dash = st.tabs([
        "📋 Histórico",
        "➕ Registrar Guia",
        "📊 Dashboard",
    ])

    # ── HISTÓRICO ────────────────────────────────────────────────────────────
    with tab_hist:
        ano_sel = st.selectbox(
            "Ano", list(range(date.today().year, 2023, -1)),
            key="fgts_ano_hist"
        )
        df = listar_guias(ano_sel)

        if df.empty:
            st.info(f"Nenhuma guia registrada para {ano_sel}.")
        else:
            # Métricas
            c1, c2, c3, c4 = st.columns(4)
            total_guias  = len(df)
            total_valor  = df["valor_total"].sum()
            pagas        = df["pago"].sum()
            pendentes    = total_guias - pagas
            c1.metric("Guias registradas", total_guias)
            c2.metric("✅ Pagas", int(pagas))
            c3.metric("⏳ Pendentes", int(pendentes))
            c4.metric("💰 Total recolhido", f"R$ {num_br(df[df['pago']==1]['valor_total'].sum(), ',.2f')}")

            # Tabela
            exibir = df[[
                "competencia_fmt","num_trabalhadores",
                "valor_mensal","valor_rescisorio","valor_total",
                "vencimento","Status"
            ]].rename(columns={
                "competencia_fmt":    "Competência",
                "num_trabalhadores":  "Funcionários",
                "valor_mensal":       "FGTS Mensal",
                "valor_rescisorio":   "FGTS Rescisório",
                "valor_total":        "Total (R$)",
                "vencimento":         "Vencimento",
            })
            st.dataframe(exibir, width="stretch", hide_index=True)

            # Marcar como pago
            st.divider()
            pendentes_df = df[df["pago"] == 0]
            if not pendentes_df.empty:
                comp_pagar = st.selectbox(
                    "Marcar como paga",
                    pendentes_df["competencia"].tolist(),
                    format_func=lambda c: f"{c[5:7]}/{c[:4]} — {formatar_moeda(pendentes_df[pendentes_df['competencia']==c]['valor_total'].values[0])}",
                    key="fgts_comp_pagar",
                )
                col_data, col_btn = st.columns([2, 1])
                with col_data:
                    data_pag = st.date_input(
                        "Data do pagamento", value=date.today(),
                        format="DD/MM/YYYY", key="fgts_data_pag"
                    )
                with col_btn:
                    st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
                    if st.button("✅ Confirmar pagamento", key="fgts_btn_pagar", type="primary"):
                        if marcar_pago(comp_pagar, str(data_pag)):
                            st.success(f"✅ FGTS {comp_pagar} marcado como pago em {data_pag}!")
                            st.rerun()

    # ── REGISTRAR GUIA ───────────────────────────────────────────────────────
    with tab_nova:
        st.subheader("➕ Registrar nova Guia do FGTS")

        with st.form("form_fgts", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                ano_g  = st.number_input("Ano",  value=date.today().year, min_value=2020, max_value=2035, key="fgts_ano")
                mes_g  = st.selectbox("Competência (mês)", list(range(1, 13)),
                                      format_func=lambda m: f"{m:02d}",
                                      index=max(0, date.today().month - 2),
                                      key="fgts_mes")
                n_func = st.number_input("Nº de trabalhadores", min_value=0, value=35, key="fgts_nfunc")
                id_guia = st.text_input("Identificador da guia", placeholder="0126050736535175-6", key="fgts_id")

            with col2:
                val_men  = st.number_input("FGTS Mensal (R$)", min_value=0.0, value=0.0, format="%.2f", key="fgts_val_men")
                val_res  = st.number_input("FGTS Rescisório (R$)", min_value=0.0, value=0.0, format="%.2f", key="fgts_val_res")
                venc_g   = st.date_input("Vencimento", value=date.today(), format="DD/MM/YYYY", key="fgts_venc")
                obs_g    = st.text_input("Observação", key="fgts_obs")

            arq_g = st.file_uploader(
                "📎 PDF da Guia GFD (salvo em exports/Guia do FGTS/)",
                type=["pdf"], key="fgts_arq"
            )

            total_calc = val_men + val_res
            if total_calc > 0:
                st.info(f"💰 Total calculado: **{formatar_moeda(total_calc)}**")

            if st.form_submit_button("💾 Salvar Guia", type="primary", width="stretch"):
                if val_men <= 0:
                    st.error("❌ Informe o valor do FGTS Mensal.")
                else:
                    competencia = f"{int(ano_g)}-{int(mes_g):02d}"
                    arq_bytes = arq_g.read() if arq_g else None
                    arq_nome  = arq_g.name  if arq_g else f"FGTS_{competencia}.pdf"

                    with st.spinner("💾 Salvando guia..."):
                        ok = salvar_guia(
                            competencia=competencia,
                            valor_mensal=val_men,
                            vencimento=str(venc_g),
                            num_trabalhadores=int(n_func),
                            valor_rescisorio=val_res,
                            identificador=id_guia.strip(),
                            observacao=obs_g.strip(),
                            arquivo_bytes=arq_bytes,
                            arquivo_nome=arq_nome,
                        )

                        # Salvar PDF em disco
                        if ok and arq_bytes and _UPLOADS_OK:
                            try:
                                garantir_pastas_globais()
                                nome_disco = f"FGTS_{competencia}.pdf"
                                salvar_em_pasta_global("GUIA DO FGTS", nome_disco, arq_bytes)
                            except Exception as e_d:
                                logger.warning("guia_fgts: falha ao salvar em disco: %s", e_d)

                    if ok:
                        st.success(
                            f"✅ Guia **{int(mes_g):02d}/{int(ano_g)}** registrada — "
                            f"{int(n_func)} trabalhadores — {formatar_moeda(total_calc)} — "
                            f"vence {venc_g.strftime('%d/%m/%Y')}"
                        )
                        st.rerun()
                    else:
                        st.error("❌ Erro ao salvar. Verifique os logs.")

    # ── DASHBOARD ────────────────────────────────────────────────────────────
    with tab_dash:
        df_all = listar_guias()
        if df_all.empty:
            st.info("Nenhuma guia registrada ainda.")
        else:
            st.subheader("📊 Evolução do FGTS")
            try:
                import plotly.graph_objects as go
                df_sorted = df_all.sort_values("competencia")
                fig = go.Figure()
                fig.add_bar(
                    x=df_sorted["competencia_fmt"],
                    y=df_sorted["valor_mensal"],
                    name="FGTS Mensal",
                    marker_color="#1F4E79",
                )
                fig.add_bar(
                    x=df_sorted["competencia_fmt"],
                    y=df_sorted["valor_rescisorio"],
                    name="FGTS Rescisório",
                    marker_color="#E65100",
                )
                fig.update_layout(
                    barmode="stack", height=350,
                    xaxis_title="Competência",
                    yaxis_title="R$",
                    showlegend=True,
                )
                st.plotly_chart(fig, width="stretch")
            except Exception:
                st.dataframe(
                    df_all[["competencia_fmt","valor_total","Status"]],
                    width="stretch", hide_index=True,
                )

            # Resumo anual
            st.subheader("📋 Resumo por ano")
            df_all["ano"] = df_all["competencia"].str[:4]
            resumo = df_all.groupby("ano").agg(
                guias=("id","count"),
                total_recolhido=("valor_total","sum"),
                media_trabalhadores=("num_trabalhadores","mean"),
            ).reset_index()
            resumo.columns = ["Ano","Guias","Total Recolhido (R$)","Média Trabalhadores"]
            st.dataframe(resumo, width="stretch", hide_index=True)
