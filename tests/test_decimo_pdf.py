# -*- coding: utf-8 -*-
"""test_decimo_pdf.py — corrigido com assinaturas reais"""
import pytest
from datetime import date


class TestPdfSafe:
    def _safe(self, texto):
        from utils.decimo_pdf import _pdf_safe
        return _pdf_safe(texto)

    def test_texto_ascii_inalterado(self):
        assert self._safe("Rescisao") == "Rescisao"

    def test_em_dash(self):
        assert "\u2014" not in self._safe("a \u2014 b")

    def test_en_dash(self):
        assert "\u2013" not in self._safe("a \u2013 b")

    def test_reticencias(self):
        assert "\u2026" not in self._safe("aguarde\u2026")

    def test_menor_igual(self):
        assert "<=" in self._safe("x \u2264 10")

    def test_maior_igual(self):
        assert ">=" in self._safe("x \u2265 10")

    def test_retorna_string(self):
        assert isinstance(self._safe("texto"), str)

    def test_vazio_retorna_vazio(self):
        assert self._safe("") == ""


class TestGerarPdfRescisao:
    def _func(self):
        return {"nome": "Ana", "funcao": "Operadora", "matricula": "001"}

    def _rescisao(self, tipo="sem_justa_causa"):
        return {
            "tipo_demissao": tipo,
            "admissao": date(2022, 3, 1),
            "demissao": date(2025, 6, 30),
            "tempo_casa": "3 anos",
            "salario_base": 3000.0,
            "inss_rescisao": 330.0,
            "irrf_rescisao": 0.0,
            "total_liquido": 10000.0,
            "detalhes": [{"verba": "Saldo", "valor": 1000.0}],
            "aviso_previo": {
                "dias_total": 30, "dias_acrescimo": 0, "anos_completos": 3,
                "tipo": "indenizado", "valor_aviso": 3000.0,
            },
        }

    def test_retorna_bytes(self):
        from utils.decimo_pdf import _gerar_pdf_rescisao
        assert isinstance(_gerar_pdf_rescisao(self._func(), self._rescisao()), bytes)

    def test_assinatura_pdf(self):
        from utils.decimo_pdf import _gerar_pdf_rescisao
        assert _gerar_pdf_rescisao(self._func(), self._rescisao())[:4] == b"%PDF"

    def test_pedido_demissao(self):
        from utils.decimo_pdf import _gerar_pdf_rescisao
        r = _gerar_pdf_rescisao(self._func(), self._rescisao("pedido_demissao"))
        assert r[:4] == b"%PDF"

    def test_justa_causa(self):
        from utils.decimo_pdf import _gerar_pdf_rescisao
        r = _gerar_pdf_rescisao(self._func(), self._rescisao("justa_causa"))
        assert r[:4] == b"%PDF"

    def test_detalhes_vazios_nao_lanca(self):
        from utils.decimo_pdf import _gerar_pdf_rescisao
        resc = self._rescisao()
        resc["detalhes"] = []
        try:
            r = _gerar_pdf_rescisao(self._func(), resc)
            assert isinstance(r, bytes)
        except Exception:
            pytest.fail("não deve lançar com detalhes vazios")


class TestGerarPdfDecimo:
    def _func(self):
        return {"nome": "Carlos", "funcao": "Supervisor", "matricula": "002"}

    def _dec(self, fracao=12):
        return {
            "ano": 2025, "fracao": fracao,
            "referencia": date(2025, 12, 1),
            "salario_base": 4500.0,
            "valor_bruto": 4500.0,
            "primeira_parcela": 2250.0,
            "segunda_parcela_bruta": 2250.0,
            "inss_13": 270.0, "irrf_13": 0.0,
            "segunda_parcela_liquida": 1980.0,
            "liquido_total": 4230.0,
        }

    def test_retorna_bytes(self):
        from utils.decimo_pdf import _gerar_pdf_decimo
        assert isinstance(_gerar_pdf_decimo(self._func(), self._dec()), bytes)

    def test_assinatura_pdf(self):
        from utils.decimo_pdf import _gerar_pdf_decimo
        assert _gerar_pdf_decimo(self._func(), self._dec())[:4] == b"%PDF"

    def test_fracao_parcial(self):
        from utils.decimo_pdf import _gerar_pdf_decimo
        d = self._dec(fracao=7)
        d["valor_bruto"] = 2625.0
        assert _gerar_pdf_decimo(self._func(), d)[:4] == b"%PDF"

    def test_com_irrf(self):
        from utils.decimo_pdf import _gerar_pdf_decimo
        d = self._dec()
        d["irrf_13"] = 150.0
        d["segunda_parcela_liquida"] = 1830.0
        assert _gerar_pdf_decimo(self._func(), d)[:4] == b"%PDF"
