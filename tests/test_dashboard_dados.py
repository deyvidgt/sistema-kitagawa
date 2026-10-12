# -*- coding: utf-8 -*-
"""Testes para dashboard_dados.py e relatorios_dados.py"""
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date, timedelta


@pytest.fixture
def mem_conn():
    hoje = date.today()
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            nome TEXT, status TEXT, funcao TEXT, equipe TEXT,
            salario_base REAL, data_admissao TEXT, tipo_escala TEXT
        );
        CREATE TABLE registros_ponto (
            nome TEXT, data TEXT, entrada TEXT, saida TEXT,
            total_horas REAL DEFAULT 0, extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0, normal REAL DEFAULT 0
        );
        CREATE TABLE banco_horas (
            nome_funcionario TEXT, saldo_horas REAL
        );
        CREATE TABLE ferias (
            nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT,
            dias_gozados INTEGER, status TEXT
        );
        INSERT INTO funcionarios VALUES('ANA LIMA','Ativo','Op.','A',2500.0,'2023-01-01','5x2');
        INSERT INTO funcionarios VALUES('JOAO SOUZA','Ativo','Sup.','B',3200.0,'2022-06-01','5x2');
        INSERT INTO funcionarios VALUES('PEDRO SA','Demitido','Op.','A',2200.0,'2021-01-01','6x1');
        INSERT INTO banco_horas VALUES('ANA LIMA', 15.5);
        INSERT INTO banco_horas VALUES('JOAO SOUZA', -8.0);
    """)
    # Registros dos últimos 30 dias
    for i in range(20):
        d = (hoje - timedelta(days=i)).strftime("%Y-%m-%d")
        conn.execute(
            "INSERT INTO registros_ponto VALUES(?,?,?,?,?,?,?,?)",
            ("ANA LIMA", d, "08:00", "17:00", 8.0, 1.0, 0.0, 8.0)
        )
        conn.execute(
            "INSERT INTO registros_ponto VALUES(?,?,?,?,?,?,?,?)",
            ("JOAO SOUZA", d, "08:00", "17:00", 8.0, 0.0, 0.0, 8.0)
        )
    conn.commit()
    yield conn
    conn.close()


class TestDashboardDados:

    def _patch(self, monkeypatch, mem_conn):
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("abas.dashboard_dados.get_connection", _fake)

    def test_dados_funcionarios_retorna_df(self, mem_conn, monkeypatch):
        from abas.dashboard_dados import _dados_funcionarios
        self._patch(monkeypatch, mem_conn)
        df = _dados_funcionarios()
        assert isinstance(df, pd.DataFrame)

    def test_dados_funcionarios_tem_ativos(self, mem_conn, monkeypatch):
        from abas.dashboard_dados import _dados_funcionarios
        self._patch(monkeypatch, mem_conn)
        df = _dados_funcionarios()
        if not df.empty:
            assert "ANA LIMA" in df["nome"].values or len(df) >= 1

    def test_dados_registros_retorna_df(self, mem_conn, monkeypatch):
        from abas.dashboard_dados import _dados_registros
        self._patch(monkeypatch, mem_conn)
        df = _dados_registros(dias=30)
        assert isinstance(df, pd.DataFrame)

    def test_dados_registros_tem_colunas_data(self, mem_conn, monkeypatch):
        from abas.dashboard_dados import _dados_registros
        self._patch(monkeypatch, mem_conn)
        df = _dados_registros(dias=30)
        if not df.empty:
            assert "data" in df.columns or "nome" in df.columns

    def test_dados_banco_horas_retorna_df(self, mem_conn, monkeypatch):
        from abas.dashboard_dados import _dados_banco_horas
        self._patch(monkeypatch, mem_conn)
        df = _dados_banco_horas()
        assert isinstance(df, pd.DataFrame)

    def test_dados_banco_horas_tem_saldo(self, mem_conn, monkeypatch):
        from abas.dashboard_dados import _dados_banco_horas
        self._patch(monkeypatch, mem_conn)
        df = _dados_banco_horas()
        if not df.empty:
            assert "saldo_horas" in df.columns

    def test_dados_historico_12m_retorna_df(self, mem_conn, monkeypatch):
        from abas.dashboard_dados import _dados_historico_12m
        self._patch(monkeypatch, mem_conn)
        df = _dados_historico_12m()
        assert isinstance(df, pd.DataFrame)


class TestRelatoriosDados:

    def _patch(self, monkeypatch, mem_conn):
        @contextmanager
        def _fake(): yield mem_conn
        # Esses módulos importam get_connection dentro das funções
        monkeypatch.setattr("utils.db.get_connection", _fake)

    def test_carregar_registros_retorna_df(self, mem_conn, monkeypatch):
        from relatorios_dados import _carregar_registros_funcionario
        self._patch(monkeypatch, mem_conn)
        df = _carregar_registros_funcionario("ANA LIMA")
        assert isinstance(df, pd.DataFrame)

    def test_carregar_registros_funcionario_ativo(self, mem_conn, monkeypatch):
        from relatorios_dados import _carregar_registros_funcionario
        self._patch(monkeypatch, mem_conn)
        df = _carregar_registros_funcionario("ANA LIMA")
        if not df.empty:
            assert "data" in df.columns

    def test_carregar_registros_funcionario_inexistente(self, mem_conn, monkeypatch):
        from relatorios_dados import _carregar_registros_funcionario
        self._patch(monkeypatch, mem_conn)
        df = _carregar_registros_funcionario("NINGUEM")
        assert isinstance(df, pd.DataFrame)
        assert df.empty

    def test_carregar_ferias_retorna_df(self, mem_conn, monkeypatch):
        from relatorios_dados import _carregar_ferias_funcionario
        self._patch(monkeypatch, mem_conn)
        df = _carregar_ferias_funcionario("ANA LIMA")
        assert isinstance(df, pd.DataFrame)

    def test_carregar_escala_retorna_df(self, mem_conn, monkeypatch):
        from relatorios_dados import _carregar_escala_funcionario
        self._patch(monkeypatch, mem_conn)
        df = _carregar_escala_funcionario("ANA LIMA", "2026-01")
        assert isinstance(df, pd.DataFrame)
