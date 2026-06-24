# -*- coding: utf-8 -*-
"""
utils/registros_app.py — Leituras de ponto + horímetro recebidas do app móvel.
"""
from __future__ import annotations

from datetime import date, timedelta

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection


# ─────────────────────────────────────────────────────────────────────────────
# DB
# ─────────────────────────────────────────────────────────────────────────────

def listar_registros(data_ini: str, data_fim: str, maquina: str = "", nome: str = "") -> list[dict]:
    filtros = ["date(timestamp) BETWEEN ? AND ?"]
    params: list = [data_ini, data_fim]
    if maquina:
        filtros.append("maquina = ?"); params.append(maquina)
    if nome:
        filtros.append("nome = ?"); params.append(nome)
    where = " AND ".join(filtros)
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT id, nome, tipo, timestamp, propriedade, servico,
                   maquina, frente, horimetro, recebido_em
            FROM registros_app WHERE {where}
            ORDER BY timestamp DESC
            """,
            params,
        ).fetchall()
    cols = ["id", "nome", "tipo", "timestamp", "propriedade", "servico",
            "maquina", "frente", "horimetro", "recebido_em"]
    return [dict(zip(cols, r)) for r in rows]


def listar_maquinas() -> list[str]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT maquina FROM registros_app WHERE maquina != '' ORDER BY maquina"
        ).fetchall()
    return [r[0] for r in rows]


def ultimas_leituras_horimetro() -> list[dict]:
    """Última leitura de horímetro por máquina (entrada + saída mais recentes)."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT maquina,
                   MAX(CASE WHEN tipo LIKE '%Entrada%' THEN horimetro END) as hor_entrada,
                   MAX(CASE WHEN tipo LIKE '%Saída%'   THEN horimetro END) as hor_saida,
                   MAX(timestamp) as ultima_leitura,
                   COUNT(DISTINCT nome) as operadores
            FROM registros_app
            WHERE maquina != '' AND horimetro != '' AND horimetro != 'N/A'
            GROUP BY maquina
            ORDER BY ultima_leitura DESC
            """
        ).fetchall()
    cols = ["maquina", "hor_entrada", "hor_saida", "ultima_leitura", "operadores"]
    return [dict(zip(cols, r)) for r in rows]


# ─────────────────────────────────────────────────────────────────────────────
# UI
# ─────────────────────────────────────────────────────────────────────────────

def aba_registros_app() -> None:
    try:
        import streamlit as st
        import pandas as pd
    except ImportError:
        return

    st.subheader("📱 Ponto + Horímetro — App Móvel")

    tab_reg, tab_hor = st.tabs(["📋 Registros", "⏱️ Horímetro por Máquina"])

    # ── Registros ─────────────────────────────────────────────────────────────
    with tab_reg:
        c1, c2, c3, c4 = st.columns([1, 1, 1, 1])
        with c1:
            d_ini = st.date_input("De", value=date.today() - timedelta(days=7), key="rap_ini")
        with c2:
            d_fim = st.date_input("Até", value=date.today(), key="rap_fim")
        with c3:
            maquinas = [""] + listar_maquinas()
            filtro_maq = st.selectbox("Máquina", maquinas, key="rap_maq",
                                      format_func=lambda x: "Todas" if x == "" else x)
        with c4:
            filtro_nome = st.text_input("Funcionário", key="rap_nome", placeholder="Buscar...")

        registros = listar_registros(str(d_ini), str(d_fim), filtro_maq, filtro_nome.strip())

        if not registros:
            st.info("Nenhum registro no período.")
        else:
            df = pd.DataFrame(registros)
            df["Data"] = pd.to_datetime(df["timestamp"]).dt.strftime("%d/%m/%Y")
            df["Hora"] = pd.to_datetime(df["timestamp"]).dt.strftime("%H:%M")
            df["Horímetro"] = df["horimetro"].replace("", "—").replace("N/A", "N/A")

            st.caption(f"{len(df)} registros")
            st.dataframe(
                df[["Data", "Hora", "nome", "tipo", "maquina", "frente", "Horímetro", "propriedade", "servico"]].rename(columns={
                    "nome": "Funcionário", "tipo": "Tipo", "maquina": "Máquina",
                    "frente": "Frente", "propriedade": "Propriedade", "servico": "Serviço",
                }),
                use_container_width=True,
                hide_index=True,
            )

            try:
                import io
                buf = io.BytesIO()
                df.to_excel(buf, index=False)
                st.download_button("⬇️ Exportar Excel", buf.getvalue(),
                                   f"registros_app_{d_ini}_{d_fim}.xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            except Exception:
                pass

    # ── Horímetro ─────────────────────────────────────────────────────────────
    with tab_hor:
        st.caption("Última leitura de horímetro registrada por máquina (Entrada e Saída).")
        leituras = ultimas_leituras_horimetro()

        if not leituras:
            st.info("Nenhuma leitura de horímetro registrada ainda.")
        else:
            df_h = pd.DataFrame(leituras)
            df_h["Última leitura"] = pd.to_datetime(df_h["ultima_leitura"]).dt.strftime("%d/%m/%Y %H:%M")
            df_h["Horas trabalhadas"] = df_h.apply(
                lambda r: _calc_horas(r["hor_entrada"], r["hor_saida"]), axis=1
            )
            st.dataframe(
                df_h[["maquina", "hor_entrada", "hor_saida", "Horas trabalhadas", "Última leitura", "operadores"]].rename(columns={
                    "maquina": "Máquina", "hor_entrada": "Horímetro Entrada",
                    "hor_saida": "Horímetro Saída", "operadores": "Operadores",
                }),
                use_container_width=True,
                hide_index=True,
            )


def _calc_horas(entrada: str, saida: str) -> str:
    try:
        h_in = float(str(entrada).replace(",", "."))
        h_out = float(str(saida).replace(",", "."))
        diff = h_out - h_in
        return f"{diff:.1f}h" if diff >= 0 else "—"
    except Exception:
        return "—"
