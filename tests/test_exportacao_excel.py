# -*- coding: utf-8 -*-
"""
tests/test_exportacao_excel.py
==============================
Testes unitários para utils/exportacao_excel.py

Foco nas funções puras e na lógica de cálculo — sem gerar arquivos reais.
A geração completa do Excel (gerar_excel_consolidado) é coberta por testes
de integração que exigem banco com dados reais.

Cobre:
  1. Helpers de estilo   — _fill, _font, _border_thin, _alinhar
  2. _calcular_resumo_funcionario() — lógica de agregação financeira
  3. _autofit()          — ajuste de largura de colunas

Executar:
    pytest tests/test_exportacao_excel.py -v
"""

import pytest
import sqlite3
import pandas as pd
from contextlib import contextmanager
from datetime import date
from unittest.mock import MagicMock, patch


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURE: monkeypatch de get_connection para _calcular_resumo_funcionario
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def mock_db(monkeypatch):
    """Evita conexão com banco real nos testes de estilo e cálculo."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row

    @contextmanager
    def _fake():
        yield conn

    monkeypatch.setattr("utils.exportacao_excel.get_connection", _fake)
    yield conn
    conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS para montar DataFrames de teste
# ─────────────────────────────────────────────────────────────────────────────

def _df_registros(nome="JOAO SILVA", dias=5, extra_50=0.0, extra_100=0.0, noturno=0.0):
    """DataFrame mínimo simulando registros mensais de um funcionário."""
    rows = []
    for i in range(dias):
        rows.append({
            "nome": nome,
            "data": f"2026-03-{i+2:02d}",
            "entrada": "08:00", "saida": "17:00",
            "almoco_ida": "12:00", "almoco_retorno": "13:00",
            "normal": 8.0,
            "extra_50": extra_50,
            "extra_100": extra_100,
            "adicional_noturno": noturno,
            "total_horas": 8.0 + extra_50 + extra_100,
        })
    return pd.DataFrame(rows)


def _df_ferias_vazio():
    return pd.DataFrame(columns=["nome_funcionario", "data_inicio", "data_fim"])


def _df_escala_vazio():
    return pd.DataFrame(columns=["nome", "data", "status"])


# ─────────────────────────────────────────────────────────────────────────────
# 1. Helpers de estilo (sem banco)
# ─────────────────────────────────────────────────────────────────────────────

class TestHelpersEstilo:

    def test_fill_retorna_pattern_fill(self):
        from utils.exportacao_excel import _fill
        from openpyxl.styles import PatternFill
        resultado = _fill("1F4E79")
        assert isinstance(resultado, PatternFill)
        assert resultado.fgColor.rgb.endswith("1F4E79")

    def test_font_bold(self):
        from utils.exportacao_excel import _font
        from openpyxl.styles import Font
        f = _font(bold=True)
        assert isinstance(f, Font)
        assert f.bold is True

    def test_font_nao_bold_por_padrao(self):
        from utils.exportacao_excel import _font
        f = _font()
        assert f.bold is False

    def test_border_thin_retorna_border(self):
        from utils.exportacao_excel import _border_thin
        from openpyxl.styles import Border
        b = _border_thin()
        assert isinstance(b, Border)
        assert b.left is not None

    def test_border_medium_mais_largo_que_thin(self):
        from utils.exportacao_excel import _border_thin, _border_medium
        thin = _border_thin()
        medium = _border_medium()
        assert thin.left.border_style == "thin"
        assert medium.left.border_style == "medium"

    def test_alinhar_retorna_alignment(self):
        from utils.exportacao_excel import _alinhar
        from openpyxl.styles import Alignment
        al = _alinhar(horizontal="center", vertical="center")
        assert isinstance(al, Alignment)
        assert al.horizontal == "center"

    def test_alinhar_wrap_text(self):
        from utils.exportacao_excel import _alinhar
        al = _alinhar(wrap=True)
        assert al.wrap_text is True


# ─────────────────────────────────────────────────────────────────────────────
# 2. _calcular_resumo_funcionario()
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularResumoFuncionario:

    def _chamar(self, nome="JOAO SILVA", salario=3000.0,
                df_reg=None, df_fer=None, df_esc=None, mes=3, ano=2026):
        from utils.exportacao_excel import _calcular_resumo_funcionario
        return _calcular_resumo_funcionario(
            nome=nome,
            salario_base=salario,
            df_registros_mes=df_reg if df_reg is not None else _df_registros(nome),
            df_ferias=df_fer if df_fer is not None else _df_ferias_vazio(),
            df_escala=df_esc if df_esc is not None else _df_escala_vazio(),
            mes=mes,
            ano=ano,
        )

    def test_retorna_dicionario(self):
        res = self._chamar()
        assert isinstance(res, dict)

    def test_dias_trabalhados_corretos(self):
        df = _df_registros(dias=5)
        res = self._chamar(df_reg=df)
        assert res["dias_trabalhados"] == 5

    def test_total_horas_correto(self):
        df = _df_registros(dias=4)  # 4 dias × 8h = 32h
        res = self._chamar(df_reg=df)
        assert res["total_horas"] == pytest.approx(32.0, abs=0.5)

    def test_extras_50_acumulam(self):
        df = _df_registros(dias=3, extra_50=2.0)  # 3 dias × 2h = 6h extras 50%
        res = self._chamar(df_reg=df)
        assert res["h_extra_50"] == pytest.approx(6.0, abs=0.1)

    def test_extras_100_acumulam(self):
        df = _df_registros(dias=2, extra_100=3.0)
        res = self._chamar(df_reg=df)
        assert res["h_extra_100"] == pytest.approx(6.0, abs=0.1)

    def test_sem_registros_retorna_zeros(self):
        df_vazio = pd.DataFrame(columns=[
            "nome", "data", "entrada", "saida", "normal",
            "extra_50", "extra_100", "adicional_noturno", "total_horas"
        ])
        res = self._chamar(df_reg=df_vazio)
        assert res["dias_trabalhados"] == 0
        assert res["total_horas"] == 0.0

    def test_dias_ferias_contados(self):
        df_fer = pd.DataFrame([{
            "nome_funcionario": "JOAO SILVA",
            "data_inicio": "2026-03-10",
            "data_fim": "2026-03-20",
        }])
        res = self._chamar(df_fer=df_fer)
        assert res["dias_ferias"] == 11  # 10 a 20 inclusive

    def test_dias_ferias_parcialmente_no_mes(self):
        # Férias começam antes do mês e terminam no meio
        df_fer = pd.DataFrame([{
            "nome_funcionario": "JOAO SILVA",
            "data_inicio": "2026-02-20",
            "data_fim": "2026-03-05",
        }])
        res = self._chamar(df_fer=df_fer)
        assert res["dias_ferias"] == 5  # 01 a 05/03

    def test_dias_atestado_e_falta_da_escala(self):
        df_esc = pd.DataFrame([
            {"nome": "JOAO SILVA", "data": "2026-03-03", "status": "ATESTADO"},
            {"nome": "JOAO SILVA", "data": "2026-03-04", "status": "FALTA"},
            {"nome": "JOAO SILVA", "data": "2026-03-05", "status": "TRABALHOU"},
        ])
        res = self._chamar(df_esc=df_esc)
        assert res["dias_atestado"] == 1
        assert res["dias_falta"] == 1

    def test_chaves_obrigatorias_presentes(self):
        res = self._chamar()
        chaves = [
            "dias_trabalhados", "total_horas", "h_normal", "h_extra_50",
            "h_extra_100", "dias_ferias", "dias_atestado", "dias_falta",
        ]
        for chave in chaves:
            assert chave in res, f"Chave ausente: {chave}"


# ─────────────────────────────────────────────────────────────────────────────
# 3. _autofit()
# ─────────────────────────────────────────────────────────────────────────────

class TestAutofit:

    def test_autofit_ajusta_largura_das_colunas(self):
        from utils.exportacao_excel import _autofit
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["Nome do Funcionário", "Salário", "Horas Extras"])
        ws.append(["JOAO DA SILVA SANTOS", 3000.0, 42.5])
        _autofit(ws, min_width=8, max_width=40)
        # Verifica que colunas têm largura definida dentro dos limites
        for col in ws.columns:
            letter = col[0].column_letter
            width = ws.column_dimensions[letter].width
            assert 8 <= width <= 40, f"Coluna {letter} com largura fora do limite: {width}"

    def test_autofit_respeita_max_width(self):
        from utils.exportacao_excel import _autofit
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        # Texto muito longo
        ws.append(["A" * 200])
        _autofit(ws, min_width=8, max_width=30)
        width = ws.column_dimensions["A"].width
        assert width <= 30

    def test_autofit_respeita_min_width(self):
        from utils.exportacao_excel import _autofit
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["X"])  # conteúdo pequeno
        _autofit(ws, min_width=15, max_width=40)
        width = ws.column_dimensions["A"].width
        assert width >= 15
