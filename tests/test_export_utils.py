# -*- coding: utf-8 -*-
"""Testes para utils/export_utils.py — exportação Excel/CSV/PDF."""
import sys
import io

import pandas as pd
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def df_simples():
    return pd.DataFrame({
        "nome":    ["Alice", "Bob", "Carlos"],
        "salario": [3000.0, 4500.0, 2800.0],
        "setor":   ["TI", "RH", "Produção"],
    })


# ═══════════════════════════════════════════════════════════════════════════════
# exportar_csv
# ═══════════════════════════════════════════════════════════════════════════════

class TestExportarCsv:
    def _fn(self, df):
        from export_utils import exportar_csv
        return exportar_csv(df)

    def test_retorna_bytes(self, df_simples):
        result = self._fn(df_simples)
        assert isinstance(result, bytes)

    def test_bom_utf8(self, df_simples):
        result = self._fn(df_simples)
        assert result[:3] == b"\xef\xbb\xbf"

    def test_conteudo_decodificavel(self, df_simples):
        result = self._fn(df_simples)
        text = result.decode("utf-8-sig")
        assert "Alice" in text
        assert "Bob"   in text

    def test_colunas_presentes(self, df_simples):
        result = self._fn(df_simples)
        text = result.decode("utf-8-sig")
        assert "nome" in text
        assert "salario" in text

    def test_df_vazio_nao_lanca(self):
        from export_utils import exportar_csv
        result = exportar_csv(pd.DataFrame())
        assert isinstance(result, bytes)


# ═══════════════════════════════════════════════════════════════════════════════
# exportar_excel
# ═══════════════════════════════════════════════════════════════════════════════

class TestExportarExcel:
    def _fn(self, df, nome_planilha="Dados"):
        from export_utils import exportar_excel
        return exportar_excel(df, nome_planilha=nome_planilha)

    def test_retorna_bytes(self, df_simples):
        result = self._fn(df_simples)
        assert isinstance(result, bytes)

    def test_bytes_nao_vazio(self, df_simples):
        result = self._fn(df_simples)
        assert len(result) > 0

    def test_xlsx_magic_bytes(self, df_simples):
        result = self._fn(df_simples)
        # PK header = XLSX (ZIP-based)
        assert result[:2] == b"PK"

    def test_df_vazio_nao_lanca(self):
        from export_utils import exportar_excel
        result = exportar_excel(pd.DataFrame())
        assert isinstance(result, bytes)

    def test_nome_planilha_customizado(self, df_simples):
        result = self._fn(df_simples, nome_planilha="Junho 2026")
        assert isinstance(result, bytes)


# ═══════════════════════════════════════════════════════════════════════════════
# exportar_pdf_tabela
# ═══════════════════════════════════════════════════════════════════════════════

class TestExportarPdfTabela:
    def _fn(self, df, titulo="Relatório"):
        from export_utils import exportar_pdf_tabela
        return exportar_pdf_tabela(df, titulo=titulo)

    def test_retorna_bytes(self, df_simples):
        result = self._fn(df_simples)
        assert isinstance(result, bytes)

    def test_pdf_magic_bytes(self, df_simples):
        result = self._fn(df_simples)
        assert result[:4] == b"%PDF"

    def test_df_vazio_retorna_bytes_ou_none(self):
        from export_utils import exportar_pdf_tabela
        result = exportar_pdf_tabela(pd.DataFrame(), titulo="Vazio")
        assert result is None or isinstance(result, bytes)

    def test_colunas_muitas_nao_lanca(self):
        from export_utils import exportar_pdf_tabela
        df = pd.DataFrame({f"col{i}": range(5) for i in range(15)})
        result = exportar_pdf_tabela(df, titulo="Muitas colunas")
        assert isinstance(result, bytes)


# ═══════════════════════════════════════════════════════════════════════════════
# _TIMESTAMP helper
# ═══════════════════════════════════════════════════════════════════════════════

class TestTimestamp:
    def test_formato_correto(self):
        from export_utils import _TIMESTAMP
        ts = _TIMESTAMP()
        assert len(ts) == 15          # YYYYmmdd_HHMMSS
        assert "_" in ts

    def test_apenas_digitos_e_underscore(self):
        from export_utils import _TIMESTAMP
        ts = _TIMESTAMP()
        assert all(c.isdigit() or c == "_" for c in ts)


# ═══════════════════════════════════════════════════════════════════════════════
# botoes_exportar — smoke (só verifica callable, não executa UI)
# ═══════════════════════════════════════════════════════════════════════════════

class TestBotoesExportar:
    def test_callable(self):
        from export_utils import botoes_exportar
        assert callable(botoes_exportar)
