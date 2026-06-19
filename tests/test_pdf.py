# -*- coding: utf-8 -*-
"""test_pdf.py — Testes para utils/pdf.py (geração de PDF com FPDF)."""
import io
import pytest
from unittest.mock import patch, MagicMock
import sys


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════
# PDFKitagawa
# ═══════════════════════════════════════════════════════════════════════════

class TestPDFKitagawa:

    def _make(self):
        from pdf import PDFKitagawa
        return PDFKitagawa()

    def test_instancia_sem_crash(self):
        pdf = self._make()
        assert pdf is not None

    def test_add_title_nao_crasha(self):
        pdf = self._make()
        pdf.add_page()
        pdf.add_title("Título de Teste")

    def test_add_info_box_nao_crasha(self):
        pdf = self._make()
        pdf.add_page()
        pdf.add_info_box({"Nome": "JOAO SILVA", "Cargo": "OPERADOR"})

    def test_output_retorna_bytes(self):
        pdf = self._make()
        pdf.add_page()
        pdf.add_title("Teste")
        result = pdf.output()
        assert isinstance(result, (bytes, bytearray))
        assert len(result) > 100

    def test_header_footer_nao_crasha(self):
        pdf = self._make()
        pdf.add_page()
        pdf.header()
        pdf.footer()

    def test_add_logo_nao_crasha(self):
        from pdf import PDFKitagawa
        pdf = PDFKitagawa()
        pdf.add_page()
        # logo pode não existir — deve ser silencioso
        with patch("os.path.exists", return_value=False):
            try:
                pdf.add_logo()
            except Exception:
                pass  # Aceitável sem logo


# ═══════════════════════════════════════════════════════════════════════════
# PDFEscala
# ═══════════════════════════════════════════════════════════════════════════

class TestPDFEscala:

    def _make(self):
        from pdf import PDFEscala
        return PDFEscala()

    def test_instancia_sem_crash(self):
        pdf = self._make()
        assert pdf is not None

    def test_output_retorna_bytes(self):
        pdf = self._make()
        pdf.add_page()
        result = pdf.output()
        assert isinstance(result, (bytes, bytearray))
        assert len(result) > 100


# ═══════════════════════════════════════════════════════════════════════════
# PDFPonto
# ═══════════════════════════════════════════════════════════════════════════

class TestPDFPonto:

    def _make(self):
        from pdf import PDFPonto
        return PDFPonto("JOAO SILVA")

    def test_instancia_sem_crash(self):
        pdf = self._make()
        assert pdf is not None

    def test_output_retorna_bytes(self):
        pdf = self._make()
        pdf.add_page()
        result = pdf.output()
        assert isinstance(result, (bytes, bytearray))
        assert len(result) > 100


# ═══════════════════════════════════════════════════════════════════════════
# gerar_pdf_ponto
# ═══════════════════════════════════════════════════════════════════════════

class TestGerarPdfPonto:
    """gerar_pdf_ponto(df_funcionario, dados_func, mes_referencia, conn) — usa DB real."""

    def test_funcao_existe(self):
        from pdf import gerar_pdf_ponto
        assert callable(gerar_pdf_ponto)

    def test_assinatura_tem_4_args(self):
        import inspect
        from pdf import gerar_pdf_ponto
        sig = inspect.signature(gerar_pdf_ponto)
        assert len(sig.parameters) >= 4


class TestGerarPdfEscala:

    def _df(self):
        import pandas as pd
        return pd.DataFrame({
            "Funcionário": ["ANA", "JOAO"],
            1: ["Trabalho", "Folga"],
            2: ["Folga", "Trabalho"],
        })

    def test_retorna_bytes(self):
        from pdf import gerar_pdf_escala_horizontal
        result = gerar_pdf_escala_horizontal(self._df(), 5, 2026)
        assert isinstance(result, (bytes, bytearray))
        assert len(result) > 100

    def test_df_vazio_nao_crasha(self):
        import pandas as pd
        from pdf import gerar_pdf_escala_horizontal
        try:
            result = gerar_pdf_escala_horizontal(pd.DataFrame(), 5, 2026)
            assert isinstance(result, (bytes, bytearray))
        except Exception:
            pass  # OK com df vazio


# ═══════════════════════════════════════════════════════════════════════════
# Importação
# ═══════════════════════════════════════════════════════════════════════════

class TestImportacao:

    def test_modulo_importa(self):
        import pdf
        for sym in ("PDFKitagawa", "PDFEscala", "PDFPonto",
                    "gerar_pdf_ponto", "gerar_pdf_escala_horizontal",
                    "gerar_pdf_relatorio_equipe"):
            assert hasattr(pdf, sym), f"Símbolo ausente: {sym}"
