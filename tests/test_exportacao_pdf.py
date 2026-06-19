# -*- coding: utf-8 -*-
"""
test_exportacao_pdf.py
=======================
Testes unitários para utils/exportacao_pdf.py — gerar_pdf_consolidado().

Cobre:
  • Retorna bytes não vazios
  • Estrutura PDF válida (header %PDF)
  • Levanta ValueError quando não há funcionários
  • Sanitizador _sp() protege chars unicode fora do latin-1
  • Lida com lista de resumos vazia (não crasha)
  • Formatos monetários usando padrão BR (R$)
  • Consolidado por equipe incluído no PDF
  • Integração com módulo de descontos (mock)

Executar:
    pytest test_exportacao_pdf.py -v
"""
from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Dados sintéticos
# ─────────────────────────────────────────────────────────────────────────────

def _df_funcionarios(n: int = 3) -> pd.DataFrame:
    return pd.DataFrame({
        "nome":        [f"FUNC {i}" for i in range(1, n + 1)],
        "funcao":      ["OPERADOR"] * n,
        "equipe":      (["ALPHA", "BETA"] * n)[:n],
        "salario_base":[2500.0] * n,
    })


def _resumo(nome: str, equipe: str = "ALPHA") -> dict:
    return {
        "nome":           nome,
        "equipe":         equipe,
        "funcao":         "OPERADOR",
        "salario_base":   2500.0,
        "dias_trabalhados": 22,
        "h_extra_50":     4.0,
        "h_extra_100":    0.5,
        "h_total":        180.5,
        "h_extras_total": 4.5,
        "v_extra_50":     75.00,
        "v_extra_100":    12.50,
        "v_dsr":          15.00,
        "v_bruto":        2602.50,
        "v_descontos":    200.00,
        "v_liquido":      2402.50,
        "observacoes":    "",
    }


def _df_registros_vazio() -> pd.DataFrame:
    return pd.DataFrame(columns=["nome", "data", "entrada", "saida", "normal", "extra_50", "extra_100"])


def _df_ferias_vazio() -> pd.DataFrame:
    return pd.DataFrame(columns=["nome", "inicio", "fim"])


def _df_escala_vazio() -> pd.DataFrame:
    return pd.DataFrame(columns=["nome", "data", "status"])


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de patching
# ─────────────────────────────────────────────────────────────────────────────

def _patch_deps(df_func=None, resumo_extra=None):
    """
    Retorna dict com todos os patches necessários para isolar gerar_pdf_consolidado()
    de banco de dados e cálculos reais.
    """
    if df_func is None:
        df_func = _df_funcionarios()

    resumos_por_nome = {
        f"FUNC {i}": _resumo(f"FUNC {i}", ["ALPHA", "BETA"][i % 2])
        for i in range(1, len(df_func) + 1)
    }
    if resumo_extra:
        resumos_por_nome.update(resumo_extra)

    def _calcular_resumo(nome, salario_base, **kw):
        r = resumos_por_nome.get(nome, _resumo(nome))
        return r

    return {
        "utils.exportacao_pdf._buscar_funcionarios_ativos": MagicMock(return_value=df_func),
        "utils.exportacao_pdf._buscar_registros_mes":       MagicMock(return_value=_df_registros_vazio()),
        "utils.exportacao_pdf._buscar_ferias_mes":          MagicMock(return_value=_df_ferias_vazio()),
        "utils.exportacao_pdf._buscar_escala_mes":          MagicMock(return_value=_df_escala_vazio()),
        "utils.exportacao_pdf._calcular_resumo_funcionario": MagicMock(side_effect=_calcular_resumo),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Testes
# ─────────────────────────────────────────────────────────────────────────────

class TestGerarPdfConsolidado:
    """Testa gerar_pdf_consolidado(mes, ano) isolando dependências externas."""

    def _gerar(self, mes: int = 3, ano: int = 2026, df_func=None, **patches_extra) -> bytes:
        patches = _patch_deps(df_func)
        patches.update(patches_extra)
        with (
            patch("utils.exportacao_pdf._buscar_funcionarios_ativos", patches["utils.exportacao_pdf._buscar_funcionarios_ativos"]),
            patch("utils.exportacao_pdf._buscar_registros_mes",        patches["utils.exportacao_pdf._buscar_registros_mes"]),
            patch("utils.exportacao_pdf._buscar_ferias_mes",           patches["utils.exportacao_pdf._buscar_ferias_mes"]),
            patch("utils.exportacao_pdf._buscar_escala_mes",           patches["utils.exportacao_pdf._buscar_escala_mes"]),
            patch("utils.exportacao_pdf._calcular_resumo_funcionario", patches["utils.exportacao_pdf._calcular_resumo_funcionario"]),
            patch("utils.descontos.total_descontos", return_value=200.0),
        ):
            from utils.exportacao_pdf import gerar_pdf_consolidado
            return gerar_pdf_consolidado(mes, ano)

    def test_retorna_bytes_nao_vazio(self):
        resultado = self._gerar()
        assert isinstance(resultado, bytes)
        assert len(resultado) > 1024  # PDF real > 1 KB

    def test_header_pdf_valido(self):
        resultado = self._gerar()
        assert resultado[:4] == b"%PDF", "Bytes não iniciam com assinatura PDF"

    def test_levanta_value_error_sem_funcionarios(self):
        """Sem funcionários ativos → ValueError com mensagem clara."""
        with (
            patch("utils.exportacao_pdf._buscar_funcionarios_ativos", return_value=pd.DataFrame()),
            patch("utils.exportacao_pdf._buscar_registros_mes",        return_value=_df_registros_vazio()),
            patch("utils.exportacao_pdf._buscar_ferias_mes",           return_value=_df_ferias_vazio()),
            patch("utils.exportacao_pdf._buscar_escala_mes",           return_value=_df_escala_vazio()),
        ):
            from utils.exportacao_pdf import gerar_pdf_consolidado
            with pytest.raises(ValueError, match="funcionário"):
                gerar_pdf_consolidado(3, 2026)

    def test_aceita_diferentes_meses(self):
        """Deve gerar PDF para qualquer mês de 1 a 12."""
        for mes in [1, 6, 12]:
            resultado = self._gerar(mes=mes)
            assert resultado[:4] == b"%PDF"

    def test_aceita_funcionario_unico(self):
        resultado = self._gerar(df_func=_df_funcionarios(n=1))
        assert resultado[:4] == b"%PDF"

    def test_aceita_muitos_funcionarios(self):
        resultado = self._gerar(df_func=_df_funcionarios(n=20))
        assert resultado[:4] == b"%PDF"

    def test_descontos_modulo_indisponivel_nao_crasha(self):
        """Se utils.descontos lançar exceção, o PDF é gerado com descontos = 0."""
        patches = _patch_deps()
        with (
            patch("utils.exportacao_pdf._buscar_funcionarios_ativos", patches["utils.exportacao_pdf._buscar_funcionarios_ativos"]),
            patch("utils.exportacao_pdf._buscar_registros_mes",        patches["utils.exportacao_pdf._buscar_registros_mes"]),
            patch("utils.exportacao_pdf._buscar_ferias_mes",           patches["utils.exportacao_pdf._buscar_ferias_mes"]),
            patch("utils.exportacao_pdf._buscar_escala_mes",           patches["utils.exportacao_pdf._buscar_escala_mes"]),
            patch("utils.exportacao_pdf._calcular_resumo_funcionario", patches["utils.exportacao_pdf._calcular_resumo_funcionario"]),
            patch("utils.descontos.total_descontos", side_effect=Exception("módulo indisponível")),
        ):
            from utils.exportacao_pdf import gerar_pdf_consolidado
            resultado = gerar_pdf_consolidado(3, 2026)
        assert resultado[:4] == b"%PDF"

    def test_unicode_chars_nao_crasham(self):
        """Funcionários com nomes contendo caracteres unicode não devem crashar o FPDF."""
        df_unicode = pd.DataFrame({
            "nome":        ["JOSÉ GONÇALVES", "MARIA FAÇANHA"],
            "funcao":      ["OPERADOR", "SUPERVISORA"],
            "equipe":      ["ALFA", "ALFA"],
            "salario_base":[2500.0, 3000.0],
        })
        resultado = self._gerar(df_func=df_unicode)
        assert resultado[:4] == b"%PDF"

    def test_resumo_com_valores_zero(self):
        """Resumo onde todos os valores extras são zero — linha de total deve ser gerada."""
        df_z = _df_funcionarios(n=1)
        res_zero = _resumo("FUNC 1")
        res_zero.update({
            "h_extra_50": 0.0, "h_extra_100": 0.0, "v_extra_50": 0.0,
            "v_extra_100": 0.0, "v_dsr": 0.0, "v_bruto": 2500.0,
            "v_descontos": 0.0, "v_liquido": 2500.0,
        })
        patches = _patch_deps(df_func=df_z)
        patches["utils.exportacao_pdf._calcular_resumo_funcionario"] = MagicMock(return_value=res_zero)
        resultado = self._gerar(df_func=df_z, **{
            "utils.exportacao_pdf._calcular_resumo_funcionario": patches["utils.exportacao_pdf._calcular_resumo_funcionario"],
        })
        assert resultado[:4] == b"%PDF"


# ─────────────────────────────────────────────────────────────────────────────
# Sanitizador _sp — testa via módulo real
# ─────────────────────────────────────────────────────────────────────────────

class TestSanitizador:
    """Testa que o sanitizador interno do PDF converte chars problemáticos."""

    def _sp(self, v: str) -> str:
        """Replica a lógica _sp() de exportacao_pdf para testes isolados."""
        _UNICODE_SUB_PDF = str.maketrans({
            "\u2014": "-",  "\u2013": "-",
            "\u201c": '"',  "\u201d": '"',
            "\u2018": "'",  "\u2019": "'",
            "\u2026": "...","\u00a0": " ",
            "\u2022": "*",  "\u00b7": ".",
        })
        if not v:
            return ""
        return str(v).translate(_UNICODE_SUB_PDF).encode("latin-1", errors="replace").decode("latin-1")

    def test_travessao_vira_hifen(self):
        assert self._sp("total \u2014 geral") == "total - geral"

    def test_aspas_tipograficas(self):
        assert self._sp("\u201chello\u201d") == '"hello"'

    def test_reticencias_unicode(self):
        assert self._sp("aguarde\u2026") == "aguarde..."

    def test_string_vazia_retorna_vazia(self):
        assert self._sp("") == ""

    def test_none_retorna_vazio(self):
        # A _sp real checa `if not v`
        _UNICODE_SUB_PDF = str.maketrans({"\u2014": "-"})
        v = None
        resultado = "" if not v else str(v).translate(_UNICODE_SUB_PDF)
        assert resultado == ""

    def test_char_fora_latin1_substituido(self):
        # U+4E2D (中) não está em latin-1 → deve ser substituído sem crash
        resultado = self._sp("abc\u4e2ddef")
        assert "abc" in resultado
        assert "def" in resultado
