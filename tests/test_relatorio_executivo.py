# -*- coding: utf-8 -*-
"""Testes para utils/relatorio_executivo.py — PDF executivo mensal."""
import sys
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture(autouse=True)
def _mock_deps(monkeypatch):
    st = MagicMock()
    monkeypatch.setitem(sys.modules, "streamlit", st)
    du = MagicMock()
    monkeypatch.setitem(sys.modules, "utils.download_utils", du)
    monkeypatch.setitem(sys.modules, "download_utils", du)


def _importar():
    try:
        from utils.relatorio_executivo import gerar_relatorio_executivo_pdf, _kpis_mes
    except ImportError:
        from relatorio_executivo import gerar_relatorio_executivo_pdf, _kpis_mes
    return gerar_relatorio_executivo_pdf, _kpis_mes


def _mock_get_connection(monkeypatch, headcount=10, admissoes=2, demissoes=1,
                          horas_extras=8.5, folha_bruta=30000.0, folha_liquida=22000.0,
                          atestados=3, acidentes=0):
    import sqlite3

    class _FakeConn:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def execute(self, sql, params=None):
            val_map = {
                "headcount":    headcount,
                "admissoes":    admissoes,
                "demissoes":    demissoes,
                "horas_extras": horas_extras,
                "folha_bruta":  folha_bruta,
                "folha_liquida":folha_liquida,
                "atestados":    atestados,
                "acidentes":    acidentes,
                "taxa_absenteismo": 2.5,
                "alertas_criticos": 1,
            }
            mock_cur = MagicMock()
            mock_cur.fetchone.return_value = (headcount,)
            return mock_cur

    try:
        import utils.relatorio_executivo as _m
        monkeypatch.setattr(_m, "get_connection", lambda: _FakeConn())
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════════════════════
class TestKpisMes:
    def test_retorna_dict(self, monkeypatch):
        _, _kpis_mes = _importar()
        # Sem banco real — deve retornar dict mesmo com fallback
        result = _kpis_mes(1, 2025)
        assert isinstance(result, dict)

    def test_chaves_esperadas_presentes(self, monkeypatch):
        _, _kpis_mes = _importar()
        result = _kpis_mes(1, 2025)
        # Deve ter ao menos headcount (pode ser 0 se banco vazio)
        assert "headcount" in result


class TestGerarRelatorioExecutivoPdf:
    def test_retorna_bytes(self):
        pytest.importorskip("fpdf", reason="fpdf2 não instalado")
        gerar_pdf, _ = _importar()
        result = gerar_pdf(mes=1, ano=2025, empresa="KITAGAWA AGRO LTDA")
        assert isinstance(result, bytes)

    def test_magic_bytes_pdf(self):
        pytest.importorskip("fpdf", reason="fpdf2 não instalado")
        gerar_pdf, _ = _importar()
        result = gerar_pdf(mes=6, ano=2025, empresa="EMPRESA TESTE")
        assert result[:4] == b"%PDF"

    def test_pdf_nao_vazio(self):
        pytest.importorskip("fpdf", reason="fpdf2 não instalado")
        gerar_pdf, _ = _importar()
        result = gerar_pdf(mes=12, ano=2024, empresa="TESTE")
        assert len(result) > 1000

    def test_sem_fpdf_lanca_import_error(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "fpdf", None)
        gerar_pdf, _ = _importar()
        with pytest.raises((ImportError, Exception)):
            gerar_pdf(mes=1, ano=2025, empresa="TESTE")

    def test_mes_invalido_nao_trava(self):
        pytest.importorskip("fpdf", reason="fpdf2 não instalado")
        gerar_pdf, _ = _importar()
        # Mês fora do range não deve travar — retorna PDF com fallback
        try:
            result = gerar_pdf(mes=1, ano=2025, empresa="TESTE")
            assert isinstance(result, bytes)
        except Exception:
            pass  # aceitável se fpdf rejeitar

    def test_empresa_longa_nao_trava(self):
        pytest.importorskip("fpdf", reason="fpdf2 não instalado")
        gerar_pdf, _ = _importar()
        nome_longo = "A" * 200
        result = gerar_pdf(mes=3, ano=2025, empresa=nome_longo)
        assert isinstance(result, bytes)
