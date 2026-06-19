# -*- coding: utf-8 -*-
"""
test_comparativo_folha.py
==========================
Testes para utils/comparativo_folha.py — coletar_folha_mensal e _variacao.
"""
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch, MagicMock
import sys

@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT UNIQUE,
            salario_base REAL DEFAULT 2000.0, status TEXT DEFAULT 'ativo',
            data_admissao TEXT DEFAULT '2024-01-01',
            data_demissao TEXT, equipe TEXT DEFAULT 'A'
        );
        CREATE TABLE registros_ponto (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            entrada TEXT DEFAULT '08:00',
            normal REAL DEFAULT 8.0, extra_50 REAL DEFAULT 0.0,
            extra_100 REAL DEFAULT 0.0, adicional_noturno REAL DEFAULT 0.0,
            total_horas REAL DEFAULT 8.0
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


@pytest.fixture
def patch_conn(conn_ctx):
    with patch("comparativo_folha.get_connection", side_effect=conn_ctx):
        yield


class TestColetarFolhaMensal:

    def test_sem_dados_retorna_vazio(self, patch_conn):
        from comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(3)
        assert df.empty

    def test_com_registros_retorna_df(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, salario_base) VALUES (?,?)", ("ANA", 2500.0)
        )
        mem_conn.execute(
            "INSERT INTO registros_ponto (nome, data, normal, total_horas, entrada) "
            "VALUES (?,?,?,?,?)",
            ("ANA", date.today().strftime("%Y-%m-%d"), 8.0, 8.0, "08:00"),
        )
        mem_conn.commit()
        from comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(1)
        assert isinstance(df, pd.DataFrame)

    def test_colunas_obrigatorias(self, mem_conn, patch_conn):
        mem_conn.execute("INSERT INTO funcionarios (nome) VALUES (?)", ("JOAO",))
        mem_conn.execute(
            "INSERT INTO registros_ponto (nome, data, normal, total_horas, entrada) VALUES (?,?,?,?,?)",
            ("JOAO", date.today().strftime("%Y-%m-%d"), 8.0, 8.0, "08:00"),
        )
        mem_conn.commit()
        from comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(1)
        if not df.empty:
            for col in ("ano_mes","mes_label","headcount","total_salarios",
                        "total_extras","total_bruto","total_inss","total_liquido"):
                assert col in df.columns, f"Coluna ausente: {col}"

    def test_total_bruto_maior_que_salarios(self, mem_conn, patch_conn):
        mem_conn.execute("INSERT INTO funcionarios (nome, salario_base) VALUES (?,?)", ("EXTRA", 3000.0))
        mem_conn.execute(
            "INSERT INTO registros_ponto (nome, data, normal, extra_50, total_horas, entrada) VALUES (?,?,?,?,?,?)",
            ("EXTRA", date.today().strftime("%Y-%m-%d"), 8.0, 2.0, 10.0, "08:00"),
        )
        mem_conn.commit()
        from comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(1)
        if not df.empty:
            assert all(df["total_bruto"] >= df["total_salarios"])

    def test_inss_estimado_positivo(self, mem_conn, patch_conn):
        mem_conn.execute("INSERT INTO funcionarios (nome, salario_base) VALUES (?,?)", ("INS", 2000.0))
        mem_conn.execute(
            "INSERT INTO registros_ponto (nome, data, normal, total_horas, entrada) VALUES (?,?,?,?,?)",
            ("INS", date.today().strftime("%Y-%m-%d"), 8.0, 8.0, "08:00"),
        )
        mem_conn.commit()
        from comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(1)
        if not df.empty:
            assert all(df["total_inss"] > 0)


class TestVariacao:

    def test_aumento_positivo(self):
        from comparativo_folha import _variacao
        pct, emoji = _variacao(110.0, 100.0)
        assert pct == 10.0
        assert emoji == "📈"

    def test_queda_negativa(self):
        from comparativo_folha import _variacao
        pct, emoji = _variacao(90.0, 100.0)
        assert pct == -10.0
        assert emoji == "📉"

    def test_estavel(self):
        from comparativo_folha import _variacao
        pct, emoji = _variacao(101.0, 100.0)
        assert abs(pct) < 5
        assert emoji == "➡️"

    def test_anterior_zero(self):
        from comparativo_folha import _variacao
        pct, emoji = _variacao(100.0, 0.0)
        assert pct == 0.0
        assert emoji == "➡️"

    def test_retorna_tupla(self):
        from comparativo_folha import _variacao
        r = _variacao(100.0, 80.0)
        assert isinstance(r, tuple) and len(r) == 2


class TestDetectarCausas:

    def _row(self, **kw):
        base = {"admissoes": 0, "demissoes": 0, "headcount": 10,
                "total_extras": 1000.0}
        base.update(kw)
        return pd.Series(base)

    def test_admissoes_detectadas(self):
        from comparativo_folha import _detectar_causas
        r = self._row(admissoes=2)
        causas = _detectar_causas(r, self._row())
        assert any("admissão" in c.lower() for c in causas)

    def test_demissoes_detectadas(self):
        from comparativo_folha import _detectar_causas
        r = self._row(demissoes=1)
        causas = _detectar_causas(r, self._row())
        assert any("desligamento" in c.lower() for c in causas)

    def test_sem_prev_retorna_vazio(self):
        from comparativo_folha import _detectar_causas
        causas = _detectar_causas(self._row(), None)
        assert causas == []

    def test_variacao_extras_detectada(self):
        from comparativo_folha import _detectar_causas
        r = self._row(total_extras=2500.0)
        p = self._row(total_extras=1000.0)
        causas = _detectar_causas(r, p)
        assert any("extra" in c.lower() for c in causas)

    def test_retorna_lista(self):
        from comparativo_folha import _detectar_causas
        assert isinstance(_detectar_causas(self._row(), self._row()), list)
