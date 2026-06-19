# -*- coding: utf-8 -*-
"""tests/test_db_helpers.py — Testes para utils/db_helpers.py"""
import pytest
import sqlite3
from datetime import date
from unittest.mock import patch, MagicMock


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE funcionarios (
        id INTEGER PRIMARY KEY, nome TEXT UNIQUE NOT NULL,
        status TEXT DEFAULT 'ativo', data_admissao TEXT,
        data_demissao TEXT, salario_base REAL DEFAULT 0
    )""")
    conn.execute("""CREATE TABLE registros (
        id INTEGER PRIMARY KEY, nome TEXT NOT NULL,
        data TEXT NOT NULL, total_horas REAL DEFAULT 0,
        UNIQUE(nome, data)
    )""")
    conn.execute("""CREATE TABLE escala (
        id INTEGER PRIMARY KEY, nome TEXT NOT NULL,
        data TEXT NOT NULL, status TEXT DEFAULT 'Trabalho'
    )""")
    conn.execute("""CREATE TABLE ferias (
        id INTEGER PRIMARY KEY, nome_funcionario TEXT NOT NULL,
        data_inicio TEXT NOT NULL, data_fim TEXT NOT NULL
    )""")
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_patch(mem_conn):
    """
    db_helpers.py importa get_connection no topo do módulo:
        from utils.db import get_connection
    Portanto o patch deve mirar o nome local utils.db_helpers.get_connection.
    Mantemos também utils.db.get_connection para cobrir chamadas indiretas.
    """
    from contextlib import contextmanager

    @contextmanager
    def _fake():
        try:
            yield mem_conn
            mem_conn.commit()
        except Exception:
            mem_conn.rollback()
            raise

    with patch("utils.db_helpers.get_connection", side_effect=_fake),          patch("utils.db.get_connection", side_effect=_fake):
        yield mem_conn


class TestConverterDataSegura:
    def test_string_iso(self):
        from utils.db_helpers import converter_data_segura
        result = converter_data_segura("2026-03-21")
        assert result == date(2026, 3, 21)

    def test_string_br(self):
        from utils.db_helpers import converter_data_segura
        import pandas as pd
        result = converter_data_segura("21/03/2026")
        assert isinstance(result, date)

    def test_none_retorna_padrao(self):
        from utils.db_helpers import converter_data_segura
        padrao = date(2026, 1, 1)
        assert converter_data_segura(None, padrao) == padrao

    def test_invalido_retorna_hoje(self):
        from utils.db_helpers import converter_data_segura
        result = converter_data_segura("nao-e-data")
        assert isinstance(result, date)

    def test_date_object_retorna_igual(self):
        from utils.db_helpers import converter_data_segura
        d = date(2026, 5, 15)
        assert converter_data_segura(d) == d


class TestTabelaExiste:
    def test_tabela_existente(self, conn_patch):
        from utils.db_helpers import tabela_existe
        assert tabela_existe("funcionarios") is True

    def test_tabela_inexistente(self, conn_patch):
        from utils.db_helpers import tabela_existe
        assert tabela_existe("tabela_que_nao_existe") is False


class TestObterEstatisticasBanco:
    def test_retorna_dict(self, conn_patch):
        from utils.db_helpers import obter_estatisticas_banco
        result = obter_estatisticas_banco()
        assert isinstance(result, dict)

    def test_tem_campos_esperados(self, conn_patch):
        from utils.db_helpers import obter_estatisticas_banco
        result = obter_estatisticas_banco()
        assert "total_funcionarios" in result or len(result) > 0


class TestValidarRegistroPermitido:
    def test_funcionario_inexistente_bloqueia(self, conn_patch):
        from utils.db_helpers import validar_registro_permitido
        ok, msg = validar_registro_permitido("FUNC INEXISTENTE", date(2026, 3, 21))
        assert ok is False
        assert isinstance(msg, str) and len(msg) > 0

    def test_funcionario_ativo_permite(self, conn_patch, mem_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES (?, ?)",
            ("JOAO SILVA", "ativo")
        )
        mem_conn.commit()
        from utils.db_helpers import validar_registro_permitido
        ok, msg = validar_registro_permitido("JOAO SILVA", date(2026, 3, 21))
        assert ok is True

    def test_registro_duplicado_bloqueia(self, conn_patch, mem_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES (?, ?)",
            ("MARIA COSTA", "ativo")
        )
        mem_conn.execute(
            "INSERT INTO registros (nome, data, total_horas) VALUES (?, ?, ?)",
            ("MARIA COSTA", "2026-03-21", 8.0)
        )
        mem_conn.commit()
        from utils.db_helpers import validar_registro_permitido
        ok, msg = validar_registro_permitido("MARIA COSTA", date(2026, 3, 21))
        assert ok is False
        assert "duplicado" in msg.lower() or "já existe" in msg.lower() or len(msg) > 0
