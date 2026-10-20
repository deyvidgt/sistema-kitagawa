# -*- coding: utf-8 -*-
"""
epi_importacao_lote.py — Importação em lote de fichas de EPI
============================================================
Sistema Kitagawa v2026.5
Upload múltiplo de fichas de entrega de EPI com formulário por arquivo.
"""
from __future__ import annotations
import io
import logging
from datetime import date

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)


def _modelo_xlsx() -> bytes:
    """Planilha modelo de EPI em lote."""
    dados = {
        "funcionario":    ["LUIZ MIRANDA FELIPE JUNIOR", "LUIS CARLOS RODRIGUES TEIXEIRA DIAS"],
        "epi_nome":       ["Protetor auricular", "Máscara azul"],
        "ca_numero":      ["11512", "10578"],
        "data_entrega":   ["15/05/2026", "15/05/2026"],
        "data_validade":  ["15/05/2028", "15/06/2027"],
        "quantidade":     [1, 2],
        "motivo":         ["Uso diário", "Uso diário"],
    }
    df = pd.DataFrame(dados)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name="EPI Lote")
    return buf.getvalue()


def secao_importacao_lote_epi() -> None:
    """Seção de importação em lote de EPI via planilha ou múltiplos arquivos."""
    st.subheader("📦 Importação em Lote — EPI")
    st.caption("Registre múltiplas entregas de EPI de uma vez via planilha ou upload individual.")

    aba_plan, aba_arq = st.tabs(["📊 Via Planilha", "📎 Arquivo por Arquivo"])

    # ── ABA PLANILHA ────────────────────────────────────────────────────────
    with aba_plan:
        col_dl, _ = st.columns([1, 3])
        with col_dl:
            st.download_button("⬇️ Modelo Excel", _modelo_xlsx(),
                               file_name="modelo_epi_lote.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               width="stretch")

        arq = st.file_uploader("📎 Upload da planilha", type=["xlsx","xls","csv"],
                               key="epi_lote_plan")
        if not arq:
            return

        try:
            df = pd.read_csv(arq, dtype=str) if arq.name.endswith(".csv")                  else pd.read_excel(arq, dtype=str)
            df.columns = [c.strip().lower().replace(" ","_") for c in df.columns]
        except Exception as e:
            st.error(f"Erro ao ler arquivo: {e}")
            return

        obrig = {"funcionario","epi_nome","data_entrega"}
        faltam = obrig - set(df.columns)
        if faltam:
            st.error(f"Colunas obrigatórias faltando: {', '.join(sorted(faltam))}")
            return

        df = df.fillna("").copy()
        st.info(f"📋 **{len(df)} linha(s)** carregadas.")
        st.dataframe(df, width="stretch", hide_index=True)

        if st.button("💾 Importar todos", key="epi_lote_salvar", type="primary",
                     width="stretch"):
            try:
                from utils.db import get_connection
            except ImportError:
                from db import get_connection
            try:
                from utils.epi_db import salvar_entrega
            except ImportError:
                try:
                    from epi_db import salvar_entrega
                except ImportError:
                    st.error("Módulo epi_db não encontrado.")
                    return

            ok = err = 0
            prog = st.progress(0)
            with get_connection() as conn:
                for i, row in df.iterrows():
                    try:
                        dados = {
                            "funcionario":   str(row.get("funcionario","")).strip(),
                            "epi_nome":      str(row.get("epi_nome","")).strip(),
                            "ca_numero":     str(row.get("ca_numero","")).strip(),
                            "data_entrega":  str(row.get("data_entrega",""))[:10],
                            "data_validade": str(row.get("data_validade",""))[:10],
                            "quantidade":    int(row.get("quantidade", 1) or 1),
                            "motivo":        str(row.get("motivo","")).strip(),
                            "devolvido":     0,
                        }
                        salvar_entrega(conn, dados)
                        ok += 1
                    except Exception as _e:
                        err += 1
                    prog.progress((i+1)/len(df))
            prog.empty()
            if ok:
                st.success(f"✅ {ok} entrega(s) registrada(s)!")
            if err:
                st.warning(f"⚠️ {err} linha(s) com erro.")

    # ── ABA ARQUIVO POR ARQUIVO ─────────────────────────────────────────────
    with aba_arq:
        st.caption("Faça upload de fichas de EPI individuais (PDF ou imagem).")
        try:
            from utils.db import get_connection
        except ImportError:
            from db import get_connection

        with get_connection() as _c:
            _funcs = [r[0] for r in _c.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]

        arquivos = st.file_uploader("📎 Selecione as fichas",
                                    type=["pdf","jpg","jpeg","png"],
                                    accept_multiple_files=True,
                                    key="epi_lote_arqs")
        if not arquivos:
            return

        for arq in arquivos:
            with st.expander(f"📄 {arq.name}", expanded=True):
                c1, c2 = st.columns(2)
                with c1:
                    func = st.selectbox("Funcionário", _funcs, key=f"epi_la_{arq.name}")
                    epi_nome = st.text_input("Nome do EPI", key=f"epi_ln_{arq.name}")
                    ca = st.text_input("Nº CA", key=f"epi_lca_{arq.name}",
                                       help="Certificado de Aprovação emitido pelo MTE")
                with c2:
                    dt_ent = st.date_input("Data entrega", value=date.today(),
                                           key=f"epi_lde_{arq.name}", format="DD/MM/YYYY")
                    dt_val = st.date_input("Validade", value=None,
                                           key=f"epi_ldv_{arq.name}", format="DD/MM/YYYY")
                    qtd = st.number_input("Quantidade", min_value=1, value=1,
                                          key=f"epi_lq_{arq.name}")

                if st.button("💾 Salvar este EPI", key=f"epi_lsv_{arq.name}",
                             width="stretch"):
                    try:
                        from utils.epi_db import salvar_entrega
                    except ImportError:
                        from epi_db import salvar_entrega
                    try:
                        with get_connection() as _conn:
                            salvar_entrega(_conn, {
                                "funcionario":   func,
                                "epi_nome":      epi_nome,
                                "ca_numero":     ca,
                                "data_entrega":  str(dt_ent),
                                "data_validade": str(dt_val) if dt_val else "",
                                "quantidade":    qtd,
                                "arquivo_bytes": arq.read(),
                                "arquivo_nome":  arq.name,
                                "devolvido":     0,
                            })
                        st.success(f"✅ {arq.name} salvo!")
                    except Exception as _e:
                        st.error(f"Erro: {_e}")
