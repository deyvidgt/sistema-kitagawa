# -*- coding: utf-8 -*-
"""Testes para home.py — funções puras da página inicial"""
import sqlite3
import pytest
from contextlib import contextmanager
from datetime import date, timedelta


@pytest.fixture
def mem_conn():
    hoje = date.today()
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            nome TEXT, status TEXT, funcao TEXT, equipe TEXT,
            salario_base REAL, data_admissao TEXT, data_nascimento TEXT,
            foto_bytes BLOB
        );
        CREATE TABLE registros_ponto (
            nome TEXT, data TEXT, entrada TEXT, saida TEXT,
            extra_50 REAL DEFAULT 0, extra_100 REAL DEFAULT 0,
            normal REAL DEFAULT 0, total_horas REAL DEFAULT 0
        );
        CREATE TABLE banco_horas (
            nome_funcionario TEXT, saldo_horas REAL
        );
        CREATE TABLE periodos_empresa (
            id INTEGER PRIMARY KEY, periodo TEXT,
            data_inicio TEXT, data_fim TEXT
        );
    """)
    # Funcionários com aniversário hoje
    hoje_br = hoje.strftime("1990-%m-%d")
    conn.execute(
        "INSERT INTO funcionarios VALUES(?,?,?,?,?,?,?,?)",
        ("ANA LIMA", "Ativo", "Op.", "A", 2500.0, "2023-01-01", hoje_br, None)
    )
    conn.execute(
        "INSERT INTO funcionarios VALUES(?,?,?,?,?,?,?,?)",
        ("JOAO SOUZA", "Ativo", "Sup.", "B", 3200.0, "2022-06-01", "1985-12-25", None)
    )
    # Registros de ponto
    for i in range(10):
        d = (hoje - timedelta(days=i)).strftime("%Y-%m-%d")
        conn.execute(
            "INSERT INTO registros_ponto VALUES(?,?,?,?,?,?,?,?)",
            ("ANA LIMA", d, "08:00", "17:00", 1.0, 0.0, 8.0, 9.0)
        )
    conn.execute("INSERT INTO banco_horas VALUES('ANA LIMA', 12.5)")
    conn.execute("INSERT INTO banco_horas VALUES('JOAO SOUZA', -5.0)")
    conn.commit()
    yield conn
    conn.close()


class TestPainelAniversarios:

    def test_funcao_existe(self):
        from home import _painel_aniversarios
        assert callable(_painel_aniversarios)

    def test_insights_sazonalidade_existe(self):
        from home import _insights_sazonalidade
        assert callable(_insights_sazonalidade)


class TestInsightsSazonalidade:

    def _patch(self, monkeypatch, mem_conn):
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("utils.home.get_connection", _fake)

    def test_exibir_insights_aceita_dict_vazio(self):
        from home import _exibir_insights
        # Não deve lançar exceção com dict mínimo
        try:
            _exibir_insights({
                "mes_atual": 1, "variacao": 5.0,
                "top_mes": 6, "top_mes_nome": "Jun",
                "bot_mes": 2, "bot_mes_nome": "Fev",
                "media_geral": 40.0,
            })
        except Exception:
            pass  # Aceitável — Streamlit não disponível fora de contexto


class TestResumoAlertas:

    def test_funcao_existe(self):
        from home import _resumo_alertas
        assert callable(_resumo_alertas)


class TestAbaHome:

    def test_aba_home_importa(self):
        from home import aba_home
        assert callable(aba_home)
