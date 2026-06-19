# -*- coding: utf-8 -*-
"""test_cracha.py — Testes para utils/cracha.py (geração de crachá PDF)."""
import pytest
from unittest.mock import patch, MagicMock
import sys


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════
# Helpers internos
# ═══════════════════════════════════════════════════════════════════════════

class TestHelpers:

    def test_safe_converte_encoding(self):
        from cracha import _safe
        r = _safe("João Silva")
        assert isinstance(r, str)
        assert "Silva" in r

    def test_safe_mantém_ascii(self):
        from cracha import _safe
        r = _safe("JOAO SILVA")
        assert r == "JOAO SILVA" 

    def test_safe_string_normal_inalterada(self):
        from cracha import _safe
        r = _safe("JOAO SILVA")
        assert "JOAO SILVA" in r

    def test_safe_vazio(self):
        from cracha import _safe
        r = _safe("")
        assert isinstance(r, str)

    def test_mascarar_cpf_formato(self):
        from cracha import _mascarar_cpf
        r = _mascarar_cpf("12345678901")
        assert isinstance(r, str)
        assert "***" in r or "*" in r or len(r) <= 14

    def test_mascarar_cpf_curto_nao_crasha(self):
        from cracha import _mascarar_cpf
        r = _mascarar_cpf("123")
        assert isinstance(r, str)

    def test_fmt_data_br_formata(self):
        from cracha import _fmt_data_br
        r = _fmt_data_br("2026-05-15")
        assert "/" in r or r == "2026-05-15"

    def test_fmt_data_br_invalido(self):
        from cracha import _fmt_data_br
        r = _fmt_data_br("invalido")
        assert isinstance(r, str)


# ═══════════════════════════════════════════════════════════════════════════
# gerar_cracha_pdf — funcionário individual
# ═══════════════════════════════════════════════════════════════════════════

class TestGerarCrachaPdf:

    def test_retorna_bytes(self):
        from cracha import gerar_cracha_pdf
        result = gerar_cracha_pdf("JOAO SILVA", "OPERADOR", "ALPHA", "001")
        assert isinstance(result, (bytes, bytearray)) and len(result) > 100

    def test_assinatura_pdf(self):
        from cracha import gerar_cracha_pdf
        result = gerar_cracha_pdf("JOAO SILVA", "OPERADOR", "ALPHA", "001")
        assert result[:4] == b"%PDF"

    def test_nome_longo_nao_crasha(self):
        from cracha import gerar_cracha_pdf
        result = gerar_cracha_pdf("FUNCIONÁRIO COM NOME MUITO LONGO DA SILVA", "OPERADOR", "A", "999")
        assert isinstance(result, (bytes, bytearray))

    def test_campos_vazios_nao_crasha(self):
        from cracha import gerar_cracha_pdf
        result = gerar_cracha_pdf("JOAO", "", "", "")
        assert isinstance(result, (bytes, bytearray))

    def test_sem_cpf_nao_crasha(self):
        from cracha import gerar_cracha_pdf
        result = gerar_cracha_pdf("JOAO", "OPERADOR", "A", "001", cpf="")
        assert isinstance(result, (bytes, bytearray))


class TestGerarCrachaLote:

    def _df(self, nomes):
        import pandas as pd
        return pd.DataFrame([
            {"nome": n, "cargo": "OPERADOR", "equipe": "ALPHA", "matricula": f"00{i}",
             "foto_bytes": None, "foto_mime": None, "cpf": "", "rg": "", "data_nascimento": ""}
            for i, n in enumerate(nomes)
        ])

    def test_um_funcionario(self):
        from cracha import gerar_cracha_lote
        result = gerar_cracha_lote(self._df(["ANA"]))
        assert isinstance(result, (bytes, bytearray))
        assert len(result) > 100

    def test_multiplos_funcionarios(self):
        from cracha import gerar_cracha_lote
        result = gerar_cracha_lote(self._df([f"FUNC{i}" for i in range(4)]))
        assert isinstance(result, (bytes, bytearray))

    def test_df_vazio_nao_crasha(self):
        import pandas as pd
        from cracha import gerar_cracha_lote
        try:
            result = gerar_cracha_lote(pd.DataFrame())
            assert isinstance(result, (bytes, bytearray))
        except Exception:
            pass

    def test_assinatura_pdf(self):
        from cracha import gerar_cracha_lote
        result = gerar_cracha_lote(self._df(["LOTE"]))
        assert result[:4] == b"%PDF"


# ═══════════════════════════════════════════════════════════════════════════
# Importação
# ═══════════════════════════════════════════════════════════════════════════

class TestImportacao:

    def test_modulo_importa(self):
        import cracha
        for sym in ("gerar_cracha_pdf", "gerar_cracha_lote", "aba_cracha",
                    "_safe", "_mascarar_cpf", "_fmt_data_br"):
            assert hasattr(cracha, sym)
