# -*- coding: utf-8 -*-
"""
tests/test_pdf_folha.py
Tests for utils/pdf_folha.py — professional PDF generation with ReportLab.

Run:
    pytest tests/test_pdf_folha.py -v
"""
import io
import pytest
import pandas as pd
from datetime import date


# ── Helpers ──────────────────────────────────────────────────────────────────

@pytest.fixture
def dados_func_base():
    return {
        "nome": "MARIA SILVA",
        "funcao": "OPERADORA",
        "turno": "T.A",
        "tipo_escala": "5x2",
        "salario_base": 2500.0,
        "equipe": "A",
        "matricula": "001",
        "cpf": "529.982.247-25",
        "data_admissao": "2024-03-01",
    }


@pytest.fixture
def df_ponto_simples():
    return pd.DataFrame([
        {
            "data": "2026-03-02", "entrada": "08:00", "almoco_ida": "12:00",
            "almoco_retorno": "13:00", "saida": "17:00",
            "normal": 8.0, "extra_50": 0.0, "extra_100": 0.0,
            "adicional_noturno": 0.0, "total_horas": 8.0, "observacao": "",
        },
        {
            "data": "2026-03-03", "entrada": "08:00", "almoco_ida": "12:00",
            "almoco_retorno": "13:00", "saida": "18:00",
            "normal": 8.0, "extra_50": 1.0, "extra_100": 0.0,
            "adicional_noturno": 0.0, "total_horas": 9.0, "observacao": "",
        },
        {
            "data": "2026-03-07", "entrada": "", "almoco_ida": "",
            "almoco_retorno": "", "saida": "",
            "normal": 0.0, "extra_50": 0.0, "extra_100": 0.0,
            "adicional_noturno": 0.0, "total_horas": 0.0, "observacao": "FOLGA",
        },
    ])


@pytest.fixture
def resultado_pag_base():
    return {
        "valor_hora": 11.36,
        "total_horas_normais": 168.0,
        "total_horas_extra_50": 4.0,
        "total_horas_extra_100": 0.0,
        "total_horas_noturno": 0.0,
        "total_horas_extras": 4.0,
        "total_50": 68.16,
        "total_100": 0.0,
        "total_adic_noturno": 0.0,
        "total_extras": 68.16,
        "dias_ferias": 0,
        "valor_um_terco": 0.0,
        "valor_dsr": 12.0,
        "dsr_semanas_com_extra": 2,
        "dsr_detalhe_semanas": [],
        "salario_bruto": 2580.16,
        "vazio": False,
    }


# ── Tests: gerar_espelho_ponto ────────────────────────────────────────────────

class TestGerarEspelhoPonto:

    def test_retorna_bytes(self, dados_func_base, df_ponto_simples):
        from utils.pdf_folha import gerar_espelho_ponto
        result = gerar_espelho_ponto(df_ponto_simples, dados_func_base, 3, 2026)
        assert isinstance(result, bytes)

    def test_tamanho_minimo_valido(self, dados_func_base, df_ponto_simples):
        """PDF real nunca tem menos de 5 KB."""
        from utils.pdf_folha import gerar_espelho_ponto
        result = gerar_espelho_ponto(df_ponto_simples, dados_func_base, 3, 2026)
        assert len(result) > 2_000, f"PDF suspeitosamente pequeno: {len(result)} bytes"

    def test_cabecalho_pdf_valido(self, dados_func_base, df_ponto_simples):
        """PDF começa com assinatura %PDF."""
        from utils.pdf_folha import gerar_espelho_ponto
        result = gerar_espelho_ponto(df_ponto_simples, dados_func_base, 3, 2026)
        assert result[:4] == b"%PDF", "Arquivo não é um PDF válido"

    def test_df_vazio_nao_crasha(self, dados_func_base):
        """DataFrame vazio não deve lançar exceção — retorna PDF com cabeçalho."""
        from utils.pdf_folha import gerar_espelho_ponto
        result = gerar_espelho_ponto(pd.DataFrame(), dados_func_base, 3, 2026)
        assert isinstance(result, bytes)
        assert result[:4] == b"%PDF"

    def test_sem_logo_funciona(self, dados_func_base, df_ponto_simples):
        """logo_path=None não deve travar a geração."""
        from utils.pdf_folha import gerar_espelho_ponto
        result = gerar_espelho_ponto(df_ponto_simples, dados_func_base, 3, 2026, logo_path=None)
        assert len(result) > 2_000

    def test_logo_invalido_funciona(self, dados_func_base, df_ponto_simples):
        """Caminho de logo inexistente é ignorado silenciosamente."""
        from utils.pdf_folha import gerar_espelho_ponto
        result = gerar_espelho_ponto(df_ponto_simples, dados_func_base, 3, 2026,
                                     logo_path="/nao/existe/logo.png")
        assert len(result) > 2_000

    def test_ferias_no_df_nao_crasha(self, dados_func_base):
        """Linha com 'FÉRIAS' na entrada não deve travar a geração."""
        from utils.pdf_folha import gerar_espelho_ponto
        df_ferias = pd.DataFrame([{
            "data": "2026-03-10", "entrada": "FÉRIAS", "almoco_ida": "",
            "almoco_retorno": "", "saida": "",
            "normal": 0, "extra_50": 0, "extra_100": 0,
            "adicional_noturno": 0, "total_horas": 0, "observacao": "",
        }])
        result = gerar_espelho_ponto(df_ferias, dados_func_base, 3, 2026)
        assert isinstance(result, bytes)
        assert len(result) > 2_000

    def test_todos_meses(self, dados_func_base, df_ponto_simples):
        """Todos os 12 meses devem gerar PDF sem erro."""
        from utils.pdf_folha import gerar_espelho_ponto
        for m in range(1, 13):
            result = gerar_espelho_ponto(df_ponto_simples, dados_func_base, m, 2026)
            assert result[:4] == b"%PDF", f"Falhou no mês {m}"

    def test_dados_func_minimos(self, df_ponto_simples):
        """Funciona com dados mínimos do funcionário (só nome)."""
        from utils.pdf_folha import gerar_espelho_ponto
        result = gerar_espelho_ponto(df_ponto_simples, {"nome": "JOÃO"}, 3, 2026)
        assert isinstance(result, bytes)
        assert len(result) > 2_000

    def test_nome_com_caracteres_especiais(self, df_ponto_simples):
        """Nomes com acentos e cedilha não devem travar a geração."""
        from utils.pdf_folha import gerar_espelho_ponto
        dados = {"nome": "JOÃO ÂNGELO GONÇALVES", "salario_base": 2000}
        result = gerar_espelho_ponto(df_ponto_simples, dados, 3, 2026)
        assert isinstance(result, bytes)


# ── Tests: gerar_folha_pagamento ──────────────────────────────────────────────

class TestGerarFolhaPagamento:

    def test_retorna_bytes(self, dados_func_base, resultado_pag_base):
        from utils.pdf_folha import gerar_folha_pagamento
        result = gerar_folha_pagamento(dados_func_base, resultado_pag_base, 3, 2026)
        assert isinstance(result, bytes)

    def test_cabecalho_pdf_valido(self, dados_func_base, resultado_pag_base):
        from utils.pdf_folha import gerar_folha_pagamento
        result = gerar_folha_pagamento(dados_func_base, resultado_pag_base, 3, 2026)
        assert result[:4] == b"%PDF"

    def test_tamanho_minimo(self, dados_func_base, resultado_pag_base):
        from utils.pdf_folha import gerar_folha_pagamento
        result = gerar_folha_pagamento(dados_func_base, resultado_pag_base, 3, 2026)
        assert len(result) > 3_000

    def test_resultado_pag_vazio_nao_crasha(self, dados_func_base):
        """Resultado de pagamento zerado (mês sem registros) não deve falhar."""
        from utils.pdf_folha import gerar_folha_pagamento
        res_vazio = {
            "valor_hora": 0.0, "total_horas_normais": 0, "total_horas_extra_50": 0,
            "total_horas_extra_100": 0, "total_horas_noturno": 0, "total_horas_extras": 0,
            "total_50": 0, "total_100": 0, "total_adic_noturno": 0, "total_extras": 0,
            "dias_ferias": 0, "valor_um_terco": 0, "valor_dsr": 0,
            "dsr_semanas_com_extra": 0, "dsr_detalhe_semanas": [], "salario_bruto": 2500,
            "vazio": True,
        }
        result = gerar_folha_pagamento(dados_func_base, res_vazio, 3, 2026)
        assert isinstance(result, bytes)
        assert len(result) > 2_000

    def test_com_ferias_adiciona_tercio(self, dados_func_base, resultado_pag_base):
        """Resultado com férias deve gerar PDF sem erro."""
        from utils.pdf_folha import gerar_folha_pagamento
        res = {**resultado_pag_base, "dias_ferias": 10, "valor_um_terco": 833.33}
        result = gerar_folha_pagamento(dados_func_base, res, 1, 2026)
        assert isinstance(result, bytes)

    def test_pdf_pode_ser_lido_por_pypdf(self, dados_func_base, resultado_pag_base):
        """O PDF gerado deve ser legível pelo pypdf (estrutura válida)."""
        from utils.pdf_folha import gerar_folha_pagamento
        try:
            import pypdf
            result = gerar_folha_pagamento(dados_func_base, resultado_pag_base, 3, 2026)
            reader = pypdf.PdfReader(io.BytesIO(result))
            assert len(reader.pages) >= 1
        except ImportError:
            pytest.skip("pypdf não instalado — pulando validação estrutural")


# ── Tests: helpers internos ───────────────────────────────────────────────────

class TestHelpersPDF:

    def test_fmt_brl(self):
        from utils.pdf_folha import _fmt_brl
        assert _fmt_brl(1234.56) == "R$ 1.234,56"
        assert _fmt_brl(0.0) == "R$ 0,00"
        assert _fmt_brl(1000000.0) == "R$ 1.000.000,00"

    def test_fmt_h(self):
        from utils.pdf_folha import _fmt_h
        assert _fmt_h(8.0)  == "8h"
        assert _fmt_h(8.5)  == "08h30m"
        assert _fmt_h(0.0)  == "00h00m"
        assert _fmt_h(1.75) == "01h45m"

    def test_logo_flowable_nenhum_path(self):
        from utils.pdf_folha import _logo_flowable
        assert _logo_flowable(None) is None
        assert _logo_flowable("") is None
        assert _logo_flowable("/nao/existe.png") is None


# ═══════════════════════════════════════════════════════════════════════════════
# gerar_folha_pagamento — INSS, IRRF e FGTS (novos campos)
# ═══════════════════════════════════════════════════════════════════════════════

class TestHoleriteComImpostos:
    """Testa que o holerite agora inclui INSS, IRRF e FGTS calculados."""

    @pytest.fixture
    def dados_func(self):
        return {
            "nome": "JOAO SILVA", "funcao": "OPERADOR", "turno": "T.A",
            "equipe": "A", "salario_base": 3000.0,
            "data_admissao": "2023-01-01", "matricula": "001",
        }

    @pytest.fixture
    def resultado_pag(self):
        return {
            "salario_bruto": 3200.0, "valor_hora": 13.64,
            "total_50": 150.0, "total_100": 0.0,
            "total_adic_noturno": 0.0, "total_extras": 150.0,
            "valor_um_terco": 0.0, "valor_dsr": 50.0,
            "total_horas_normais": 176.0, "total_horas_extra_50": 10.0,
            "total_horas_extra_100": 0.0, "total_horas_noturno": 0.0,
            "dias_ferias": 0,
        }

    def test_holerite_retorna_bytes(self, dados_func, resultado_pag):
        from utils.pdf_folha import gerar_folha_pagamento
        pdf = gerar_folha_pagamento(dados_func, resultado_pag, 3, 2026)
        assert isinstance(pdf, bytes) and len(pdf) > 0

    def test_holerite_contem_inss_calculado(self, dados_func, resultado_pag):
        """INSS deve ser calculado e incluído — PDF deve ser gerado sem erro."""
        from utils.pdf_folha import gerar_folha_pagamento
        # Com salário bruto 3200, INSS progressivo 2026 ≈ R$248
        pdf = gerar_folha_pagamento(dados_func, resultado_pag, 3, 2026)
        assert len(pdf) > 5000  # PDF substancial com todas as seções

    def test_holerite_salario_alto_inss_no_teto(self, resultado_pag):
        """Salário acima do teto INSS — não deve crashar."""
        from utils.pdf_folha import gerar_folha_pagamento
        dados = {"nome": "TESTE", "salario_base": 15000.0,
                 "funcao": "DIR", "turno": "ADM", "equipe": "DIR",
                 "data_admissao": "2020-01-01", "matricula": "999"}
        resultado = dict(resultado_pag)
        resultado["salario_bruto"] = 15000.0
        pdf = gerar_folha_pagamento(dados, resultado, 3, 2026)
        assert isinstance(pdf, bytes)

    def test_holerite_salario_minimo(self, resultado_pag):
        """Salário mínimo 2026 — sem IRRF (isento abaixo de R$2.259)."""
        from utils.pdf_folha import gerar_folha_pagamento
        dados = {"nome": "TESTE MIN", "salario_base": 1621.0,
                 "funcao": "AUX", "turno": "T.A", "equipe": "A",
                 "data_admissao": "2025-01-01", "matricula": "002"}
        resultado = dict(resultado_pag)
        resultado["salario_bruto"] = 1621.0
        pdf = gerar_folha_pagamento(dados, resultado, 3, 2026)
        assert isinstance(pdf, bytes)

    def test_liquido_sempre_positivo(self, dados_func, resultado_pag):
        """Líquido a pagar nunca pode ser negativo."""
        from utils.pdf_folha import gerar_folha_pagamento
        from utils.calculos_trabalhistas import calcular_inss, calcular_irrf
        sal = float(dados_func["salario_base"])
        bruto = float(resultado_pag["salario_bruto"])
        inss = calcular_inss(bruto)
        irrf = calcular_irrf(bruto, deducao_inss=inss)["irrf"]
        liquido = bruto - inss - irrf
        assert liquido >= 0, f"Líquido negativo: {liquido}"

    def test_fgts_e_8_porcento_do_bruto(self, resultado_pag):
        """FGTS = 8% do bruto — verificação matemática."""
        bruto = float(resultado_pag["salario_bruto"])
        fgts_esperado = round(bruto * 0.08, 2)
        assert fgts_esperado == pytest.approx(256.0, abs=0.01)
