# -*- coding: utf-8 -*-
"""
utils/funcionarios_export_tabs.py
====================================
Seções de exportação (Excel e PDF) da aba de funcionários.
Extraído de funcionarios.py — responsabilidade única.
"""
import html as _html_mod
import io
import logging
import re
import streamlit as st
import pandas as pd
from datetime import date, datetime, timedelta
from typing import Optional

from utils.db import get_connection
from utils.download_utils import download_button as _st_download_button
from utils.funcionarios import _fmt_data_br, _invalidar_cache
from utils.funcionarios_exportacao import _gerar_excel_ativos, _gerar_excel_demitidos, _gerar_zip_fichas_todos


# Os Excel eram gerados (query + openpyxl) a cada rerun da aba só para alimentar
# os botões de download. Cacheados; limpos por cache.invalidar("funcionarios").
@st.cache_data(ttl=120, show_spinner=False)
def _excel_ativos_cached() -> bytes:
    return _gerar_excel_ativos()


@st.cache_data(ttl=120, show_spinner=False)
def _excel_demitidos_cached() -> bytes:
    return _gerar_excel_demitidos()


def secao_exportacao() -> None:
    """Seções 3-5 — Exportação de dados dos funcionários."""

    # ─────────────────────────────────────────────────────────
    # ════════════════════════════════════════════════════════════
    # SEÇÃO 3 — EXPORTAR LISTA DE ATIVOS EM EXCEL
    # ════════════════════════════════════════════════════════════
    # 3. EXPORTAR LISTA DE ATIVOS EM EXCEL
    # ─────────────────────────────────────────────────────────
    st.divider()
    col_exp_txt, col_exp_btn = st.columns([3, 1])
    with col_exp_txt:
        st.markdown("#### 📊 Exportar Lista de Colaboradores Ativos")
        st.caption(
            "Gera planilha Excel formatada com todos os colaboradores com status **Ativo**, "
            "incluindo nome, matrícula CBO, função, turno, equipe, escala, CPF, telefone, "
            "admissão, salário e tipo de contrato."
        )
    with col_exp_btn:
        st.write("")
        try:
            dados_xlsx = _excel_ativos_cached()
            _st_download_button(
                label="📥 Baixar Excel — Ativos",
                data=dados_xlsx,
                file_name=f"funcionarios_ativos_{date.today().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                type="primary",
            )
        except Exception as e_xls:
            st.error(f"❌ Erro ao preparar Excel: {e_xls}")

    # ─────────────────────────────────────────────────────────
    # ════════════════════════════════════════════════════════════
    # SEÇÃO 4 — EXPORTAR LISTA DE DEMITIDOS EM EXCEL
    # ════════════════════════════════════════════════════════════
    # 4. EXPORTAR LISTA DE DEMITIDOS EM EXCEL
    # ─────────────────────────────────────────────────────────
    col_dem_txt, col_dem_btn = st.columns([3, 1])
    with col_dem_txt:
        st.markdown("#### 📋 Exportar Lista de Colaboradores Demitidos")
        st.caption(
            "Gera planilha Excel formatada com todos os colaboradores com status **Demitido**, "
            "incluindo nome, matrícula CBO, função, turno, equipe, escala, CPF, telefone, "
            "admissão, data de demissão e salário."
        )
    with col_dem_btn:
        st.write("")
        try:
            dados_dem = _excel_demitidos_cached()
            _st_download_button(
                label="📥 Baixar Excel — Demitidos",
                data=dados_dem,
                file_name=f"funcionarios_demitidos_{date.today().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        except Exception as e_dem:
            st.error(f"❌ Erro ao preparar Excel: {e_dem}")

    # ─────────────────────────────────────────────────────────
    # ════════════════════════════════════════════════════════════
    # SEÇÃO 5 — EXPORTAR FICHAS PDF
    # ════════════════════════════════════════════════════════════
    # 5. EXPORTAR FICHAS PDF — INDIVIDUAL (via cartão) OU ZIP
    # ─────────────────────────────────────────────────────────
    col_pdf_txt, col_pdf_btn = st.columns([3, 1])
    with col_pdf_txt:
        st.markdown("#### 📄 Exportar Fichas PDF de Colaboradores")
        st.caption(
            "Use o botão **📄** em cada cartão para baixar a ficha individual, "
            "ou clique em **🗂️ Gerar ZIP** para obter todas as fichas de ativos "
            "em um único arquivo compactado."
        )
    with col_pdf_btn:
        st.write("")
        if "_zip_fichas_todos" not in st.session_state:
            if st.button(
                "🗂️ Gerar ZIP — Todas as Fichas",
                use_container_width=True,
                key="btn_gerar_zip_fichas",
                help="Gera um arquivo ZIP com a ficha PDF de todos os colaboradores ativos",
            ):
                with st.spinner("Gerando fichas PDF... aguarde."):
                    try:
                        _zip_bytes = _gerar_zip_fichas_todos()
                        st.session_state["_zip_fichas_todos"] = _zip_bytes
                        st.rerun()
                    except Exception as _e_zip:
                        st.error(f"❌ Erro ao gerar ZIP: {_e_zip}")
        else:
            _st_download_button(
                "⬇️ Baixar ZIP — Fichas",
                data=st.session_state["_zip_fichas_todos"],
                file_name=f"fichas_colaboradores_{date.today().strftime('%Y%m%d')}.zip",
                mime="application/zip",
                use_container_width=True,
                type="primary",
                key="dl_zip_fichas",
            )
            if st.button(
                "🔄 Reger ZIP",
                key="btn_reset_zip_fichas",
                use_container_width=True,
                help="Reger o ZIP com os dados mais recentes",
            ):
                del st.session_state["_zip_fichas_todos"]
                st.rerun()

    # ─────────────────────────────────────────────────────────
    # FEATURE 7: IMPORTAR FUNCIONÁRIOS VIA EXCEL
    # ─────────────────────────────────────────────────────────
    st.divider()
    with st.expander("📥 Importar Funcionários via Planilha Excel", expanded=False):
        st.caption(
            "Cadastre vários funcionários de uma só vez fazendo upload de uma planilha .xlsx. "
            "Baixe o modelo abaixo, preencha e envie."
        )

        # Gerar modelo Excel
        def _gerar_modelo_importacao() -> bytes:
            import io as _io
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Funcionários"
            cabecalhos = [
                "nome", "funcao", "turno", "tipo_escala",
                "data_admissao", "salario_base", "equipe",
                "matricula", "telefone", "cpf"
            ]
            exemplos = [
                "JOAO DA SILVA", "OPERADOR", "T.A", "5X2",
                "2025-01-15", "1518.00", "EQUIPE A",
                "MAT001", "(34) 99999-9999", "000.000.000-00"
            ]
            azul = "1F4E79"
            for col, cab in enumerate(cabecalhos, 1):
                cel = ws.cell(row=1, column=col, value=cab.upper())
                cel.font = Font(bold=True, color="FFFFFF", size=10)
                cel.fill = PatternFill("solid", fgColor=azul)
                cel.alignment = Alignment(horizontal="center")
                ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 18
            for col, ex in enumerate(exemplos, 1):
                ws.cell(row=2, column=col, value=ex)
            buf = _io.BytesIO()
            wb.save(buf)
            buf.seek(0)
            return buf.read()

        col_mod, col_up = st.columns([1, 2])
        with col_mod:
            try:
                _modelo_bytes = _gerar_modelo_importacao()
                _st_download_button(
                    "📋 Baixar Modelo Excel",
                    data=_modelo_bytes,
                    file_name="modelo_importacao_funcionarios.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
            except Exception as _em:
                st.caption(f"Erro ao gerar modelo: {_em}")

        with col_up:
            _arquivo_imp = st.file_uploader(
                "📤 Enviar planilha preenchida",
                type=["xlsx", "xls"],
                key="imp_func_upload",
                help="Use o modelo acima ou qualquer planilha com coluna 'nome'.",
            )

        if _arquivo_imp is not None:
            from utils.importar import secao_wizard_importar
            secao_wizard_importar(_arquivo_imp, key_prefix="func_tab")


