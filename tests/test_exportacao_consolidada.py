# -*- coding: utf-8 -*-
"""
test_exportacao_consolidada.py
===============================
Testes unitários para utils/exportacao_consolidada.py.

Cobre:
  - _calcular_resumo_funcionario (lógica pura de resumo financeiro)
  - gerar_excel_consolidado (smoke test — verifica que gera bytes válidos de xlsx)
  - gerar_pdf_consolidado (smoke test — verifica que gera bytes não-vazios)
  - Funções auxiliares de busca (via mock)

Executar:
    pytest test_exportacao_consolidada.py -v
"""

import pytest
import sqlite3
import io
from datetime import date
from contextlib import contextmanager
from unittest.mock import patch, MagicMock
import pandas as pd


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    """Banco em memória com schema mínimo."""
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            funcao TEXT DEFAULT 'OPERADOR',
            equipe TEXT DEFAULT 'A',
            turno TEXT DEFAULT 'T.A',
            tipo_escala TEXT DEFAULT '5x2',
            salario_base REAL DEFAULT 1621.00,
            data_admissao TEXT DEFAULT '2025-01-01',
            matricula TEXT DEFAULT '',
            status TEXT DEFAULT 'ativo'
        );
        CREATE TABLE registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT, saida TEXT,
            almoco_ida TEXT, almoco_retorno TEXT,
            normal REAL DEFAULT 0,
            extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0,
            adicional_noturno REAL DEFAULT 0,
            total_horas REAL DEFAULT 0,
            observacao TEXT DEFAULT '',
            UNIQUE(nome, data)
        );
        CREATE TABLE ferias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data_inicio TEXT NOT NULL,
            data_fim TEXT NOT NULL,
            observacao TEXT DEFAULT ''
        );
        CREATE TABLE escala (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            status TEXT NOT NULL,
            UNIQUE(nome, data)
        );
    """)
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


@pytest.fixture
def func_ativo(mem_conn):
    """Insere um funcionário ativo e retorna o nome."""
    mem_conn.execute(
        "INSERT INTO funcionarios (nome, salario_base, equipe) VALUES (?,?,?)",
        ("ANA SOUZA", 3000.00, "EQUIPE A"),
    )
    mem_conn.commit()
    return "ANA SOUZA"


@pytest.fixture
def registros_marco(mem_conn, func_ativo):
    """Insere 5 dias de ponto para ANA em março/2026."""
    dias = [
        ("2026-03-02", "08:00", "17:00", 8.0, 0.0),
        ("2026-03-03", "08:00", "19:00", 8.0, 2.0),
        ("2026-03-04", "08:00", "17:00", 8.0, 0.0),
        ("2026-03-05", "08:00", "17:00", 8.0, 0.0),
        ("2026-03-06", "08:00", "17:00", 8.0, 0.0),
    ]
    for data, ent, sai, nor, e50 in dias:
        mem_conn.execute(
            "INSERT INTO registros (nome, data, entrada, saida, normal, extra_50, total_horas) "
            "VALUES (?,?,?,?,?,?,?)",
            ("ANA SOUZA", data, ent, sai, nor, e50, nor + e50),
        )
    mem_conn.commit()


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _calcular_resumo_funcionario
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularResumoFuncionario:

    def _chamar(self, nome, salario, df_reg, df_fer=None, df_esc=None, mes=3, ano=2026):
        from utils.exportacao_consolidada import _calcular_resumo_funcionario
        return _calcular_resumo_funcionario(
            nome=nome,
            salario_base=salario,
            df_registros_mes=df_reg,
            df_ferias=df_fer if df_fer is not None else pd.DataFrame(columns=["nome_funcionario", "data_inicio", "data_fim"]),
            df_escala=df_esc if df_esc is not None else pd.DataFrame(columns=["nome", "data", "status"]),
            mes=mes,
            ano=ano,
        )

    def test_resumo_sem_registros(self):
        res = self._chamar("JOSE", 2000.0, pd.DataFrame())
        assert res["nome"] == "JOSE"
        assert res["dias_trabalhados"] == 0
        assert res["h_total"] == 0.0
        assert res["salario_base"] == 2000.0

    def test_resumo_com_5_dias_normais(self):
        df_reg = pd.DataFrame([
            {"nome": "MARIA", "data": f"2026-03-{d:02d}", "entrada": "08:00",
             "saida": "17:00", "normal": 8.0, "extra_50": 0.0, "extra_100": 0.0,
             "adicional_noturno": 0.0, "total_horas": 8.0}
            for d in range(2, 7)  # dias 2 a 6
        ])
        res = self._chamar("MARIA", 3000.0, df_reg)
        assert res["dias_trabalhados"] == 5
        assert res["h_total"] == 40.0
        assert res["h_extra_50"] == 0.0

    def test_resumo_com_horas_extras(self):
        df_reg = pd.DataFrame([
            {"nome": "PEDRO", "data": "2026-03-02", "entrada": "08:00", "saida": "19:00",
             "normal": 8.0, "extra_50": 2.0, "extra_100": 0.0,
             "adicional_noturno": 0.0, "total_horas": 10.0},
        ])
        res = self._chamar("PEDRO", 2200.0, df_reg)
        assert res["h_extra_50"] == 2.0
        assert res["h_extras_total"] == 2.0
        assert res["v_extra_50"] > 0.0

    def test_resumo_com_ferias_no_mes(self):
        df_reg = pd.DataFrame(columns=["nome", "data", "normal", "extra_50",
                                        "extra_100", "adicional_noturno", "total_horas"])
        df_fer = pd.DataFrame([{
            "nome_funcionario": "LUCIA",
            "data_inicio": "2026-03-01",
            "data_fim":    "2026-03-31",
        }])
        res = self._chamar("LUCIA", 2500.0, df_reg, df_fer=df_fer)
        # Férias de 31 dias no mês de março (31 dias)
        assert res["dias_ferias"] == 31

    def test_resumo_dias_atestado_da_escala(self):
        df_reg = pd.DataFrame()
        df_esc = pd.DataFrame([
            {"nome": "CARLOS", "data": "2026-03-10", "status": "Atestado"},
            {"nome": "CARLOS", "data": "2026-03-11", "status": "Atestado"},
        ])
        res = self._chamar("CARLOS", 1800.0, df_reg, df_esc=df_esc)
        assert res["dias_atestado"] == 2

    def test_resumo_dias_falta_da_escala(self):
        df_reg = pd.DataFrame()
        df_esc = pd.DataFrame([
            {"nome": "PAULA", "data": "2026-03-05", "status": "Falta"},
        ])
        res = self._chamar("PAULA", 2000.0, df_reg, df_esc=df_esc)
        assert res["dias_falta"] == 1

    def test_resumo_ignora_registros_de_outro_funcionario(self):
        """Registros de outro funcionário no DataFrame não devem entrar no resumo."""
        df_reg = pd.DataFrame([
            {"nome": "OUTRO",   "data": "2026-03-02", "normal": 8.0, "extra_50": 1.0,
             "extra_100": 0.0, "adicional_noturno": 0.0, "total_horas": 9.0},
            {"nome": "CORRETO", "data": "2026-03-03", "normal": 8.0, "extra_50": 0.0,
             "extra_100": 0.0, "adicional_noturno": 0.0, "total_horas": 8.0},
        ])
        res = self._chamar("CORRETO", 2000.0, df_reg)
        assert res["dias_trabalhados"] == 1
        assert res["h_total"] == 8.0


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _buscar_registros_mes (via mock)
# ─────────────────────────────────────────────────────────────────────────────

class TestBuscarRegistrosMes:

    def test_retorna_registros_do_mes(self, mem_conn, conn_ctx, func_ativo, registros_marco):
        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import _buscar_registros_mes
            df = _buscar_registros_mes(3, 2026)
        assert not df.empty
        assert (df["nome"] == "ANA SOUZA").all()
        assert len(df) == 5

    def test_mes_sem_registros_retorna_vazio(self, mem_conn, conn_ctx, func_ativo):
        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import _buscar_registros_mes
            df = _buscar_registros_mes(1, 2026)  # janeiro sem registros
        assert df.empty

    def test_banco_inacessivel_levanta_valueerror(self):
        with patch("utils.exportacao_excel.get_connection", side_effect=Exception("offline")), \
             patch("utils.exportacao_pdf.get_connection", side_effect=Exception("offline")):
            from utils.exportacao_consolidada import _buscar_registros_mes
            with pytest.raises(ValueError, match="Erro ao buscar registros"):
                _buscar_registros_mes(3, 2026)


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _buscar_funcionarios_ativos (via mock)
# ─────────────────────────────────────────────────────────────────────────────

class TestBuscarFuncionariosAtivos:

    def test_retorna_ativos(self, mem_conn, conn_ctx, func_ativo):
        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import _buscar_funcionarios_ativos
            df = _buscar_funcionarios_ativos()
        assert not df.empty
        assert "ANA SOUZA" in df["nome"].values

    def test_ignora_demitidos(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES (?,?)",
            ("DEMITIDO SILVA", "DEMITIDO"),
        )
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES (?,?)",
            ("ATIVO COSTA", "ativo"),
        )
        mem_conn.commit()
        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import _buscar_funcionarios_ativos
            df = _buscar_funcionarios_ativos()
        nomes = df["nome"].tolist()
        assert "ATIVO COSTA" in nomes
        assert "DEMITIDO SILVA" not in nomes


# ─────────────────────────────────────────────────────────────────────────────
# TESTES SMOKE: gerar_excel_consolidado
# ─────────────────────────────────────────────────────────────────────────────

class TestGerarExcelConsolidado:

    def test_gera_bytes_xlsx_valido(self, mem_conn, conn_ctx, func_ativo, registros_marco):
        """Smoke test: gera o Excel completo e verifica que é um .xlsx válido."""
        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import gerar_excel_consolidado
            resultado = gerar_excel_consolidado(mes=3, ano=2026, incluir_individuais=False)

        assert isinstance(resultado, bytes)
        assert len(resultado) > 0
        # Cabeçalho magic de ZIP/XLSX: PK
        assert resultado[:2] == b"PK"

    def test_gera_xlsx_com_abas_individuais(self, mem_conn, conn_ctx, func_ativo, registros_marco):
        """Com incluir_individuais=True deve gerar aba para o funcionário."""
        from openpyxl import load_workbook
        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import gerar_excel_consolidado
            resultado = gerar_excel_consolidado(mes=3, ano=2026, incluir_individuais=True)

        wb = load_workbook(io.BytesIO(resultado))
        # Deve ter pelo menos: Índice, Resumo Geral, Por Equipe + aba do funcionário
        assert len(wb.sheetnames) >= 3
        # Uma das abas deve conter o nome do funcionário (truncado a 30 chars)
        nomes_abas = " ".join(wb.sheetnames)
        assert "ANA" in nomes_abas.upper()

    def test_sem_funcionarios_levanta_valueerror(self, mem_conn, conn_ctx):
        """Sem funcionários ativos deve lançar ValueError."""
        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import gerar_excel_consolidado
            with pytest.raises(ValueError, match="Nenhum funcionário ativo"):
                gerar_excel_consolidado(mes=3, ano=2026)

    def test_progresso_callback_e_chamado(self, mem_conn, conn_ctx, func_ativo, registros_marco):
        """progresso_callback deve ser chamado ao menos uma vez."""
        chamadas = []
        def _cb(pct):
            chamadas.append(pct)

        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import gerar_excel_consolidado
            gerar_excel_consolidado(mes=3, ano=2026, incluir_individuais=False,
                                    progresso_callback=_cb)
        assert len(chamadas) >= 1
        assert chamadas[-1] == 1.0  # último valor deve ser 1.0 (100%)


# ─────────────────────────────────────────────────────────────────────────────
# TESTES SMOKE: gerar_pdf_consolidado
# ─────────────────────────────────────────────────────────────────────────────

class TestGerarPdfConsolidado:

    def test_gera_bytes_pdf_valido(self, mem_conn, conn_ctx, func_ativo, registros_marco):
        """Smoke test: gera o PDF consolidado e verifica assinatura %PDF."""
        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import gerar_pdf_consolidado
            resultado = gerar_pdf_consolidado(mes=3, ano=2026)

        assert isinstance(resultado, bytes)
        assert len(resultado) > 100
        assert resultado[:4] == b"%PDF"

    def test_sem_funcionarios_levanta_valueerror(self, mem_conn, conn_ctx):
        with patch("utils.exportacao_excel.get_connection", conn_ctx), \
             patch("utils.exportacao_pdf.get_connection", conn_ctx):
            from utils.exportacao_consolidada import gerar_pdf_consolidado
            with pytest.raises(ValueError):
                gerar_pdf_consolidado(mes=3, ano=2026)
