# -*- coding: utf-8 -*-
"""
atestados_importacao_lote.py — Importação em lote de Atestados e ASOs
======================================================================
Sistema Kitagawa v2026.5

Dois modos:
  • Via planilha Excel/CSV — múltiplos registros de uma vez
  • Arquivo por arquivo — upload individual com formulário por arquivo
"""
from __future__ import annotations

import io
import logging
from datetime import date, datetime

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

TIPOS_ASO = [
    "ASO Periódico",
    "ASO Admissional",
    "ASO Demissional",
    "ASO Retorno ao Trabalho",
    "ASO Mudança de Função",
    "Atestado Médico",
    "Atestado de Acompanhamento",
]


def _modelo_xlsx() -> bytes:
    """Planilha modelo de atestados/ASOs em lote."""
    dados = {
        "funcionario":   ["LUIZ MIRANDA FELIPE JUNIOR", "LUIS CARLOS RODRIGUES TEIXEIRA DIAS"],
        "tipo":          ["ASO Periódico", "ASO Periódico"],
        "data_inicio":   ["18/03/2026", "18/03/2026"],
        "data_fim":      ["18/03/2026", "18/03/2026"],
        "dias":          [1, 1],
        "cid":           ["Z00.0", "Z00.0"],
        "descricao_cid": ["Exame médico geral", "Exame médico geral"],
        "medico":        ["Dr. João Silva", "Dr. João Silva"],
        "crm":           ["CRM/MG 12345", "CRM/MG 12345"],
        "observacao":    ["Apto ao trabalho", "Apto ao trabalho"],
    }
    df = pd.DataFrame(dados)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name="Atestados Lote")
        ws = w.sheets["Atestados Lote"]
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 28
    return buf.getvalue()


def _parse_data(val: str) -> date | None:
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(val).strip(), fmt).date()
        except ValueError:
            pass
    return None


def _salvar_lote(registros: list[dict]) -> tuple[int, int]:
    """Salva lista de atestados. Retorna (inseridos, erros)."""
    try:
        from utils.db import get_connection
    except ImportError:
        from db import get_connection

    ok = erros = 0
    with get_connection() as conn:
        for r in registros:
            try:
                conn.execute("""
                    INSERT INTO atestados
                    (nome_funcionario, data_inicio, data_fim, dias, cid,
                     descricao_cid, medico, crm, tipo, observacao,
                     arquivo_bytes, arquivo_nome, arquivo_tipo)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    r["funcionario"], r["data_inicio"], r["data_fim"],
                    r["dias"], r.get("cid",""), r.get("descricao_cid",""),
                    r.get("medico",""), r.get("crm",""), r["tipo"],
                    r.get("observacao",""),
                    r.get("arquivo_bytes"), r.get("arquivo_nome",""),
                    r.get("arquivo_tipo","application/pdf"),
                ))
                ok += 1
            except Exception as _e:
                logger.warning("atestados lote: %s", _e)
                erros += 1
    return ok, erros


def secao_importacao_lote_atestados() -> None:
    """Seção completa de importação em lote de Atestados e ASOs."""
    st.subheader("📦 Importação em Lote — Atestados e ASOs")
    st.caption(
        "Registre ASOs periódicos ou atestados de múltiplos funcionários de uma vez. "
        "Use a aba **Via Planilha** para importações grandes, ou "
        "**Arquivo por Arquivo** para vincular PDFs individuais."
    )

    aba_plan, aba_arq = st.tabs(["📊 Via Planilha", "📎 Arquivo por Arquivo"])

    # ── ABA PLANILHA ────────────────────────────────────────────────────────
    with aba_plan:
        col_dl, _ = st.columns([1, 3])
        with col_dl:
            st.download_button(
                "⬇️ Baixar modelo Excel",
                data=_modelo_xlsx(),
                file_name="modelo_atestados_lote.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
            )
        st.caption("Colunas obrigatórias: `funcionario`, `tipo`, `data_inicio`")

        arq = st.file_uploader(
            "📎 Upload da planilha",
            type=["xlsx", "xls", "csv"],
            key="at_lote_plan",
        )
        if not arq:
            return

        try:
            df = (pd.read_csv(arq, dtype=str) if arq.name.endswith(".csv")
                  else pd.read_excel(arq, dtype=str))
            df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
            df = df.fillna("")
        except Exception as e:
            st.error(f"❌ Não foi possível ler o arquivo: {e}")
            return

        faltam = {"funcionario", "tipo", "data_inicio"} - set(df.columns)
        if faltam:
            st.error(f"❌ Colunas obrigatórias faltando: **{', '.join(sorted(faltam))}**")
            return

        df = df[df["funcionario"].str.strip() != ""]
        st.info(f"📋 **{len(df)} linha(s)** carregadas.")

        # Validar e montar registros
        registros = []
        erros_val = []
        for i, row in df.iterrows():
            d_ini = _parse_data(row.get("data_inicio", ""))
            d_fim = _parse_data(row.get("data_fim", "")) or d_ini
            if not d_ini:
                erros_val.append(f"L{i+2}: data_inicio inválida — '{row.get('data_inicio')}'")
                continue
            try:
                dias = int(float(row.get("dias", 1) or 1))
            except Exception:
                dias = 1

            registros.append({
                "funcionario":   str(row["funcionario"]).strip().upper(),
                "tipo":          str(row.get("tipo", "Atestado Médico")).strip(),
                "data_inicio":   str(d_ini),
                "data_fim":      str(d_fim),
                "dias":          dias,
                "cid":           str(row.get("cid","")).strip(),
                "descricao_cid": str(row.get("descricao_cid","")).strip(),
                "medico":        str(row.get("medico","")).strip(),
                "crm":           str(row.get("crm","")).strip(),
                "observacao":    str(row.get("observacao","")).strip(),
            })

        if erros_val:
            with st.expander(f"⚠️ {len(erros_val)} linha(s) com erro"):
                for e in erros_val:
                    st.caption(e)

        c_ok, c_err = st.columns(2)
        c_ok.metric("✅ Prontos para importar", len(registros))
        c_err.metric("❌ Com erro", len(erros_val))

        if registros and st.button(
            f"💾 Importar {len(registros)} registro(s)",
            key="at_lote_salvar",
            type="primary",
            width="stretch",
        ):
            with st.spinner("Importando..."):
                n_ok, n_err = _salvar_lote(registros)
            if n_ok:
                st.success(f"✅ **{n_ok}** atestado(s) registrado(s)!")
            if n_err:
                st.warning(f"⚠️ **{n_err}** com erro — verifique os logs.")

    # ── ABA ARQUIVO POR ARQUIVO ─────────────────────────────────────────────
    with aba_arq:
        st.caption(
            "Faça upload de PDFs ou imagens de atestados. "
            "Preencha os dados de cada um e salve individualmente."
        )
        try:
            from utils.db import get_connection
        except ImportError:
            from db import get_connection

        with get_connection() as _c:
            _funcs = [r[0] for r in _c.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]

        arquivos = st.file_uploader(
            "📎 Selecione os atestados",
            type=["pdf", "jpg", "jpeg", "png"],
            accept_multiple_files=True,
            key="at_lote_arqs",
        )
        if not arquivos:
            return

        for arq_file in arquivos:
            with st.expander(f"📄 {arq_file.name}", expanded=True):
                c1, c2 = st.columns(2)
                with c1:
                    func   = st.selectbox("👤 Funcionário *", _funcs,
                                          key=f"at_la_f_{arq_file.name}")
                    tipo   = st.selectbox("📋 Tipo *", TIPOS_ASO,
                                          key=f"at_la_t_{arq_file.name}")
                    d_ini  = st.date_input("📅 Data início *",
                                           value=date.today(),
                                           key=f"at_la_di_{arq_file.name}", format="DD/MM/YYYY")
                with c2:
                    d_fim  = st.date_input("📅 Data fim",
                                           value=date.today(),
                                           key=f"at_la_df_{arq_file.name}", format="DD/MM/YYYY")
                    cid    = st.text_input("🔬 CID-10",
                                           key=f"at_la_cid_{arq_file.name}",
                                           help="Código da Classificação Internacional de Doenças")
                    medico = st.text_input("👨‍⚕️ Médico / CRM",
                                           key=f"at_la_med_{arq_file.name}")
                try:
                    dias = (d_fim - d_ini).days + 1
                except Exception:
                    dias = 1
                st.caption(f"Duração: **{dias} dia(s)**")

                if st.button("💾 Salvar este atestado",
                             key=f"at_la_sv_{arq_file.name}",
                             width="stretch", type="primary"):
                    arq_bytes = arq_file.read()
                    n_ok, n_err = _salvar_lote([{
                        "funcionario":   func,
                        "tipo":          tipo,
                        "data_inicio":   str(d_ini),
                        "data_fim":      str(d_fim),
                        "dias":          dias,
                        "cid":           cid,
                        "descricao_cid": "",
                        "medico":        medico,
                        "crm":           "",
                        "observacao":    "",
                        "arquivo_bytes": arq_bytes,
                        "arquivo_nome":  arq_file.name,
                        "arquivo_tipo":  arq_file.type or "application/pdf",
                    }])
                    if n_ok:
                        st.success(f"✅ {arq_file.name} salvo!")
                    else:
                        st.error("❌ Erro ao salvar — verifique os logs.")
