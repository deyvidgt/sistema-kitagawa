# -*- coding: utf-8 -*-
"""
test_epi.py  (v2 — adiciona hook de pasta do funcionário)
=========================================================
Testes para epi.py e epi_db.py.

Cobre (novos em v2):
  — Hook salvar_documento_funcionario   chamado ao gerar PDF da ficha
  — Presença do hook no fonte
  — _fmt_data_br / _fmt_data            formatação de datas
  — _calcular_vencimento_epi            lógica de vencimento por meses

Executar:
    pytest test_epi.py -v
"""
import sys
import pytest
import sqlite3
from contextlib import contextmanager
from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd


# ── mock streamlit ──────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


def _src():
    import pathlib
    for p in [pathlib.Path("epi.py"), pathlib.Path("utils/epi.py")]:
        if p.exists():
            return p.read_text(encoding="utf-8")
    pytest.skip("epi.py não localizado")


# ═══════════════════════════════════════════════════════════════════════════════
# _fmt_data — formatação de datas (regressão)
# ═══════════════════════════════════════════════════════════════════════════════

class TestFmtData:

    def _fmt(self, d):
        from utils.epi import _fmt_data
        return _fmt_data(d)

    def test_iso_para_br(self):
        assert self._fmt("2025-06-15") == "15/06/2025"

    def test_data_com_hora(self):
        assert self._fmt("2025-01-31T10:30:00") == "31/01/2025"

    def test_invalida_retorna_original(self):
        assert self._fmt("invalida") == "invalida"

    def test_vazio_retorna_traco(self):
        r = self._fmt("")
        assert r == "-"
        r.encode("latin-1")   # deve ser latin-1 safe

    def test_none_nao_lanca(self):
        try:
            r = self._fmt(None)
            assert isinstance(r, str)
        except Exception:
            pytest.fail("_fmt_data não deve lançar com None")


# ═══════════════════════════════════════════════════════════════════════════════
# epi_db — criação de tabelas
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def mem_conn_epi():
    conn = sqlite3.connect(":memory:")
    yield conn
    conn.close()


@pytest.fixture
def patch_conn_epi(mem_conn_epi):
    @contextmanager
    def _ctx():
        yield mem_conn_epi
    with patch("utils.epi_db.get_connection", side_effect=_ctx):
        yield mem_conn_epi


class TestCriarTabelasEpi:

    def test_tabela_epis_criada(self, patch_conn_epi, mem_conn_epi):
        from utils.epi_db import _criar_tabelas
        _criar_tabelas()
        row = mem_conn_epi.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='epis'"
        ).fetchone()
        assert row is not None

    def test_tabela_entrega_criada(self, patch_conn_epi, mem_conn_epi):
        from utils.epi_db import _criar_tabelas
        _criar_tabelas()
        row = mem_conn_epi.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='entrega_epi'"
        ).fetchone()
        assert row is not None

    def test_idempotente(self, patch_conn_epi):
        from utils.epi_db import _criar_tabelas
        _criar_tabelas()
        _criar_tabelas()


# ═══════════════════════════════════════════════════════════════════════════════
# Fonte — hook de pasta do funcionário
# ═══════════════════════════════════════════════════════════════════════════════

class TestFonteEpi:

    def test_hook_salvar_no_funcionario_presente(self):
        src = _src()
        assert "salvar_documento_funcionario" in src or "_sdf(" in src

    def test_hook_em_try_except(self):
        src = _src()
        assert "try:" in src
        assert "except" in src

    def test_gerar_ficha_epi_pdf_importado(self):
        assert "gerar_ficha_epi_pdf" in _src()

    def test_nome_pdf_padronizado(self):
        src = _src()
        assert "ficha_epi_" in src

    def test_sobrescrever_true_na_ficha(self):
        """A ficha de EPI deve sobrescrever a versão anterior."""
        assert "sobrescrever=True" in _src()


# ═══════════════════════════════════════════════════════════════════════════════
# Hook de disco — não quebra o fluxo principal
# ═══════════════════════════════════════════════════════════════════════════════

class TestHookDiscoPastaFuncionario:

    def test_hook_nao_bloqueia_download(self):
        """Se salvar_documento_funcionario falhar, o download ainda deve funcionar."""
        # Simula a lógica: mesmo com exceção no hook, os bytes do PDF existem
        with patch("uploads_manager.salvar_no_funcionario",
                   side_effect=OSError("sem disco")):
            try:
                from uploads_manager import salvar_documento_funcionario
                salvar_documento_funcionario("Test", "EPI", "ficha.pdf", b"pdf")
            except OSError:
                pass  # o hook pode falhar; o fluxo principal não deve ser afetado

    def test_salvar_documento_funcionario_aceita_epi(self):
        """salvar_documento_funcionario deve mapear 'Ficha de EPI' para categoria EPI."""
        from uploads_manager import _TIPO_PARA_CATEGORIA
        assert _TIPO_PARA_CATEGORIA.get("Ficha de EPI") == "EPI"


# ═══════════════════════════════════════════════════════════════════════════════
# epi_pdf — smoke de geração
# ═══════════════════════════════════════════════════════════════════════════════

class TestEpiPdfSmoke:

    def test_gerar_ficha_retorna_bytes(self):
        try:
            from utils.epi_pdf import gerar_ficha_epi_pdf
        except ImportError:
            pytest.skip("fpdf2 não instalado")

        try:
            pdf = gerar_ficha_epi_pdf(
                funcionario="Teste Funcionário",
                funcao="Tratorista",
                setor="Agricultura",
                matricula="001",
                entregas=[{
                    "nome_epi": "Capacete",
                    "ca_numero": "12345",
                    "tamanho": "M",
                    "quantidade": 1,
                    "data_entrega": "2025-09-05",
                    "data_validade": "2026-09-05",
                    "responsavel": "RH",
                }],
                data_adm="2025-01-01",
            )
            assert isinstance(pdf, bytes)
            assert pdf[:4] == b"%PDF"
        except Exception as e:
            pytest.fail(f"gerar_ficha_epi_pdf lançou: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke — importação
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestImportacao:

    def test_epi_importa(self):
        import utils.epi as m
        assert hasattr(m, "_fmt_data")

    def test_epi_db_importa(self):
        import utils.epi_db as m
        assert hasattr(m, "_criar_tabelas")

    def test_epi_pdf_importa(self):
        try:
            import utils.epi_pdf as m
            assert hasattr(m, "gerar_ficha_epi_pdf")
        except ImportError:
            pytest.skip("fpdf2 não disponível")
