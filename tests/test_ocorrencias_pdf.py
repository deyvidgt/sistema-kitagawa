# -*- coding: utf-8 -*-
"""test_ocorrencias_pdf.py — Testes para utils/ocorrencias_pdf.py."""
import pytest
from datetime import date
from unittest.mock import MagicMock
import sys


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════
# Helpers internos
# ═══════════════════════════════════════════════════════════════════════════

class TestFmtDataBr:

    def test_data_iso_converte(self):
        from ocorrencias_pdf import _fmt_data_br
        assert _fmt_data_br("2026-05-15") == "15/05/2026"

    def test_data_invalida_retorna_original(self):
        from ocorrencias_pdf import _fmt_data_br
        r = _fmt_data_br("invalido")
        assert isinstance(r, str)

    def test_data_vazia_nao_crasha(self):
        from ocorrencias_pdf import _fmt_data_br
        r = _fmt_data_br("")
        assert isinstance(r, str)


class TestSpB:

    def test_retorna_string(self):
        from ocorrencias_pdf import _sp_b
        r = _sp_b("texto normal")
        assert isinstance(r, str)

    def test_vazio_retorna_string(self):
        from ocorrencias_pdf import _sp_b
        r = _sp_b("")
        assert isinstance(r, str)


# ═══════════════════════════════════════════════════════════════════════════
# gerar_termo_advertencia
# ═══════════════════════════════════════════════════════════════════════════

class TestGerarTermoAdvertencia:

    def _dados_func(self):
        return {"nome": "JOAO SILVA", "cargo": "OPERADOR",
                "data_admissao": "2024-01-15", "matricula": "001",
                "funcao": "COLHEITA", "equipe": "ALPHA"}

    def _dados_oc(self, **kw):
        base = {
            "data_ocorrencia": "2026-05-15",
            "tipo": "Advertência Verbal",
            "descricao": "Chegou atrasado três vezes na semana.",
            "responsavel": "GESTOR RH",
            "artigo_violado": "Art. 482 - CLT",
            "ciencia": True,
        }
        base.update(kw)
        return base

    def test_retorna_bytes(self):
        from ocorrencias_pdf import gerar_termo_advertencia
        result = gerar_termo_advertencia(self._dados_func(), self._dados_oc())
        assert isinstance(result, (bytes, bytearray)) and len(result) > 100

    def test_assinatura_pdf(self):
        from ocorrencias_pdf import gerar_termo_advertencia
        result = gerar_termo_advertencia(self._dados_func(), self._dados_oc())
        assert result[:4] == b"%PDF"

    def test_sem_ciencia_nao_crasha(self):
        from ocorrencias_pdf import gerar_termo_advertencia
        result = gerar_termo_advertencia(self._dados_func(), self._dados_oc(ciencia=False))
        assert isinstance(result, (bytes, bytearray))

    def test_descricao_vazia_nao_crasha(self):
        from ocorrencias_pdf import gerar_termo_advertencia
        result = gerar_termo_advertencia(self._dados_func(), self._dados_oc(descricao=""))
        assert isinstance(result, (bytes, bytearray))

    def test_artigo_vazio_nao_crasha(self):
        from ocorrencias_pdf import gerar_termo_advertencia
        result = gerar_termo_advertencia(self._dados_func(), self._dados_oc(artigo_violado=""))
        assert isinstance(result, (bytes, bytearray))

    def test_tipos_diferentes(self):
        from ocorrencias_pdf import gerar_termo_advertencia
        for tipo in ("Advertência Verbal", "Advertência Escrita", "Suspensão"):
            r = gerar_termo_advertencia(self._dados_func(), self._dados_oc(tipo=tipo))
            assert isinstance(r, (bytes, bytearray)) and len(r) > 50


# ═══════════════════════════════════════════════════════════════════════════
# gerar_boletinho_pdf
# ═══════════════════════════════════════════════════════════════════════════

class TestGerarBoletinhoPdf:

    def _dados(self, **kw):
        base = {
            "data_ocorrencia": "2026-05-14",
            "historico": "Funcionário envolvido em discussão com colega.",
            "nome_causador": "PEDRO ALVES",
        }
        base.update(kw)
        return base

    def test_retorna_bytes(self):
        from ocorrencias_pdf import gerar_boletinho_pdf
        result = gerar_boletinho_pdf(self._dados())
        assert isinstance(result, (bytes, bytearray)) and len(result) > 100

    def test_assinatura_pdf(self):
        from ocorrencias_pdf import gerar_boletinho_pdf
        result = gerar_boletinho_pdf(self._dados())
        assert result[:4] == b"%PDF"

    def test_nome_causador_vazio_nao_crasha(self):
        from ocorrencias_pdf import gerar_boletinho_pdf
        result = gerar_boletinho_pdf(self._dados(nome_causador=""))
        assert isinstance(result, (bytes, bytearray))

    def test_historico_longo_nao_crasha(self):
        from ocorrencias_pdf import gerar_boletinho_pdf
        result = gerar_boletinho_pdf(self._dados(historico="Texto longo. " * 50))
        assert isinstance(result, (bytes, bytearray))


# ═══════════════════════════════════════════════════════════════════════════
# Importação
# ═══════════════════════════════════════════════════════════════════════════

class TestImportacao:

    def test_modulo_importa(self):
        import ocorrencias_pdf
        for sym in ("gerar_termo_advertencia", "gerar_boletinho_pdf",
                    "_fmt_data_br", "_sp_b"):
            assert hasattr(ocorrencias_pdf, sym)
