# -*- coding: utf-8 -*-
"""
utils/export_utils.py
=====================
Helpers de exportação reutilizáveis — Excel, CSV e PDF simples.

Uso típico:
    from utils.export_utils import botoes_exportar
    botoes_exportar(df, nome="relatorio_ferias", key_prefix="ferias")
"""
from __future__ import annotations

import io
import logging
from datetime import datetime
from typing import Optional

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

_TIMESTAMP = lambda: datetime.now().strftime("%Y%m%d_%H%M%S")

try:
    from fpdf import FPDF as _FPDF_BASE
except ImportError:
    _FPDF_BASE = object  # type: ignore


class _ExportTabelaPDF(_FPDF_BASE):
    def __init__(self, titulo: str, subtitulo: str, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._titulo = titulo
        self._subtitulo = subtitulo

    def header(self):
        try:
            from utils.pdf_base import inserir_logo as _inserir_logo
        except ImportError:
            from pdf_base import inserir_logo as _inserir_logo
        _inserir_logo(self)
        self.set_font("Helvetica", "B", 14)
        self.cell(0, 10, _pdf_safe(self._titulo), new_x="LMARGIN", new_y="NEXT", align="C")
        if self._subtitulo:
            self.set_font("Helvetica", "", 9)
            self.cell(0, 6, _pdf_safe(self._subtitulo), new_x="LMARGIN", new_y="NEXT", align="C")
        self.set_font("Helvetica", "", 8)
        self.cell(0, 5, f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}",
                  new_x="LMARGIN", new_y="NEXT", align="R")
        self.ln(2)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 7)
        self.cell(0, 5, f"Página {self.page_no()}", align="C")


def _pdf_safe(text: str) -> str:
    """Strip chars unsupported by Helvetica (Latin-1 only). Replaces emoji with '?'."""
    return str(text).encode("latin-1", errors="replace").decode("latin-1")


# ─── Excel ────────────────────────────────────────────────────────────────────

def exportar_excel(
    df: pd.DataFrame,
    nome_planilha: str = "Dados",
    colunas_moeda: Optional[list[str]] = None,
) -> bytes:
    """Converte DataFrame para bytes de arquivo .xlsx.

    Args:
        df:             DataFrame a exportar.
        nome_planilha:  Nome da aba na planilha.
        colunas_moeda:  Colunas numéricas a formatar como moeda (R$).

    Returns:
        bytes do arquivo XLSX.
    """
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=nome_planilha[:31])
        ws = writer.sheets[nome_planilha[:31]]

        # Auto-ajusta largura das colunas
        for col in ws.columns:
            max_len = max(
                (len(str(cell.value)) if cell.value is not None else 0) for cell in col
            )
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 50)

        # Formata colunas de moeda
        if colunas_moeda:
            from openpyxl.styles import numbers as _num
            header_map = {cell.value: cell.column for cell in ws[1]}
            fmt = '_-R$* #,##0.00_-;-R$* #,##0.00_-;_-R$* "-"??_-;_-@_-'
            for col_name in colunas_moeda:
                col_idx = header_map.get(col_name)
                if col_idx:
                    for row in ws.iter_rows(min_row=2, min_col=col_idx, max_col=col_idx):
                        for cell in row:
                            cell.number_format = fmt

        # Faixa de título com logo no topo (insert_rows preserva formatos/estilos)
        try:
            from utils.excel_helpers import banner_logo_topo
        except ImportError:
            from excel_helpers import banner_logo_topo
        banner_logo_topo(ws, f"{nome_planilha.upper()} — KITAGAWA",
                         max(len(df.columns), 1))

    return buf.getvalue()


# ─── CSV ──────────────────────────────────────────────────────────────────────

def exportar_csv(df: pd.DataFrame) -> bytes:
    """Converte DataFrame para bytes CSV com BOM UTF-8 (abre corretamente no Excel BR)."""
    return df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")


# ─── PDF tabular simples ──────────────────────────────────────────────────────

def exportar_pdf_tabela(
    df: pd.DataFrame,
    titulo: str = "Relatório",
    subtitulo: str = "",
    colunas: Optional[list[str]] = None,
) -> Optional[bytes]:
    """Gera PDF simples de tabela via FPDF2.

    Returns:
        bytes do PDF, ou None se FPDF não disponível.
    """
    try:
        from fpdf import FPDF
    except ImportError:
        logger.warning("export_utils: fpdf2 não instalado — PDF tabular indisponível.")
        return None

    df_pdf = df[colunas] if colunas else df
    cols = list(df_pdf.columns)

    if not cols:
        return None

    pdf = _ExportTabelaPDF(titulo, subtitulo, orientation="L", format="A4")
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()

    # Calcula largura de colunas
    page_w = pdf.w - 20
    col_w = page_w / len(cols)

    # Cabeçalho da tabela
    pdf.set_fill_color(30, 80, 160)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8)
    for col in cols:
        pdf.cell(col_w, 7, _pdf_safe(str(col))[:20], border=1, fill=True, align="C")
    pdf.ln()

    # Linhas
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 7)
    for i, row in df_pdf.iterrows():
        if i % 2 == 0:
            pdf.set_fill_color(240, 244, 255)
            fill = True
        else:
            fill = False
        for col in cols:
            val = _pdf_safe(str(row[col]) if row[col] is not None else "")
            pdf.cell(col_w, 6, val[:22], border=1, fill=fill)
        pdf.ln()

    return bytes(pdf.output())


# ─── Widget Streamlit — 3 botões de download ──────────────────────────────────

def botoes_exportar(
    df: pd.DataFrame,
    nome: str = "relatorio",
    key_prefix: str = "",
    titulo_pdf: str = "Relatório",
    subtitulo_pdf: str = "",
    colunas_moeda: Optional[list[str]] = None,
    colunas_pdf: Optional[list[str]] = None,
    mostrar_pdf: bool = True,
) -> None:
    """Renderiza botões Excel / CSV / PDF lado a lado.

    Args:
        df:             DataFrame a exportar.
        nome:           Prefixo do nome de arquivo (sem extensão).
        key_prefix:     Prefixo para chaves Streamlit (evita conflito de key).
        titulo_pdf:     Título no cabeçalho do PDF.
        subtitulo_pdf:  Subtítulo opcional no PDF.
        colunas_moeda:  Colunas a formatar como moeda no Excel.
        colunas_pdf:    Subconjunto de colunas para o PDF (None = todas).
        mostrar_pdf:    False para omitir o botão PDF (relatórios muito largos).
    """
    if df is None or df.empty:
        st.caption("Sem dados para exportar.")
        return

    ts = _TIMESTAMP()
    n_cols = 3 if mostrar_pdf else 2
    cols = st.columns(n_cols)

    # Excel
    with cols[0]:
        try:
            xlsx = exportar_excel(df, nome_planilha=nome[:31], colunas_moeda=colunas_moeda)
            st.download_button(
                "📊 Excel",
                data=xlsx,
                file_name=f"{nome}_{ts}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key=f"{key_prefix}_xlsx_{ts}",
            )
        except Exception as e:
            st.button("📊 Excel (indisponível)", disabled=True, use_container_width=True,
                      key=f"{key_prefix}_xlsx_err")
            logger.warning("export_utils: Excel falhou — %s", e)

    # CSV
    with cols[1]:
        csv_bytes = exportar_csv(df)
        st.download_button(
            "📄 CSV",
            data=csv_bytes,
            file_name=f"{nome}_{ts}.csv",
            mime="text/csv",
            use_container_width=True,
            key=f"{key_prefix}_csv_{ts}",
        )

    # PDF
    if mostrar_pdf:
        with cols[2]:
            try:
                pdf_bytes = exportar_pdf_tabela(
                    df, titulo=titulo_pdf, subtitulo=subtitulo_pdf, colunas=colunas_pdf
                )
                if pdf_bytes:
                    st.download_button(
                        "🖨️ PDF",
                        data=pdf_bytes,
                        file_name=f"{nome}_{ts}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        key=f"{key_prefix}_pdf_{ts}",
                    )
                else:
                    st.button("🖨️ PDF (fpdf2 não instalado)", disabled=True,
                              use_container_width=True, key=f"{key_prefix}_pdf_na")
            except Exception as e:
                st.button("🖨️ PDF (erro)", disabled=True, use_container_width=True,
                          key=f"{key_prefix}_pdf_err")
                logger.warning("export_utils: PDF falhou — %s", e)
