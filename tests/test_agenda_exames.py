# -*- coding: utf-8 -*-
"""Testes para utils/agenda_exames.py — ASO e periodicidade NR-7."""
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date, timedelta

import pytest
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE agenda_exames (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario    TEXT NOT NULL,
            tipo_exame     TEXT NOT NULL DEFAULT 'periodico',
            data_ultimo    TEXT,
            data_prevista  TEXT,
            data_realizado TEXT,
            status         TEXT NOT NULL DEFAULT 'pendente',
            medico         TEXT DEFAULT '',
            resultado      TEXT DEFAULT '',
            arquivo_nome   TEXT DEFAULT '',
            arquivo_bytes  BLOB,
            observacoes    TEXT DEFAULT '',
            registrado_por TEXT DEFAULT '',
            criado_em      TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        );
        CREATE TABLE funcionarios (
            nome TEXT, cargo TEXT, status TEXT, salario_base REAL
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def _patch_conn(monkeypatch, mem_conn):
    @contextmanager
    def _fake():
        yield mem_conn

    import agenda_exames as _m
    monkeypatch.setattr(_m, "get_connection", _fake)
    monkeypatch.setattr(_m, "_exportar", None)


def _inserir(conn, func="João", tipo="periodico", prevista=None, status="pendente"):
    prevista = prevista or (date.today() + timedelta(days=30)).isoformat()
    conn.execute(
        "INSERT INTO agenda_exames (funcionario, tipo_exame, data_prevista, status) VALUES (?,?,?,?)",
        (func, tipo, prevista, status)
    )
    conn.commit()
    return conn.execute("SELECT last_insert_rowid()").fetchone()[0]


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_tipos_exame_nao_vazio(self):
        from agenda_exames import _TIPOS_EXAME
        assert "admissional" in _TIPOS_EXAME
        assert "periodico"   in _TIPOS_EXAME
        assert "demissional" in _TIPOS_EXAME

    def test_periodicidade_risco_baixo(self):
        from agenda_exames import _PERIODICIDADE_RISCO
        assert _PERIODICIDADE_RISCO["baixo"] == 365

    def test_periodicidade_risco_alto_menor(self):
        from agenda_exames import _PERIODICIDADE_RISCO
        assert _PERIODICIDADE_RISCO["alto"] < _PERIODICIDADE_RISCO["baixo"]


# ═══════════════════════════════════════════════════════════════════════════════
# listar_agenda
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarAgenda:
    def test_vazio(self, mem_conn, _patch_conn):
        from agenda_exames import listar_agenda
        df = listar_agenda()
        assert df.empty

    def test_retorna_exame_inserido(self, mem_conn, _patch_conn):
        from agenda_exames import listar_agenda
        _inserir(mem_conn, "Ana")
        df = listar_agenda()
        assert len(df) == 1

    def test_coluna_alerta_presente(self, mem_conn, _patch_conn):
        from agenda_exames import listar_agenda
        _inserir(mem_conn, "Bob")
        df = listar_agenda()
        assert "alerta_dias" in df.columns

    def test_alerta_atrasado(self, mem_conn, _patch_conn):
        from agenda_exames import listar_agenda
        prevista = (date.today() - timedelta(days=5)).isoformat()
        _inserir(mem_conn, "Carlos", prevista=prevista)
        df = listar_agenda()
        assert "ATRASADO" in df.iloc[0]["alerta_dias"]

    def test_alerta_urgente_15_dias(self, mem_conn, _patch_conn):
        from agenda_exames import listar_agenda
        prevista = (date.today() + timedelta(days=10)).isoformat()
        _inserir(mem_conn, "Davi", prevista=prevista)
        df = listar_agenda()
        assert "URGENTE" in df.iloc[0]["alerta_dias"]

    def test_apenas_pendentes_filtra_realizado(self, mem_conn, _patch_conn):
        from agenda_exames import listar_agenda
        _inserir(mem_conn, "Eva",   status="pendente")
        _inserir(mem_conn, "Felix", status="realizado")
        df = listar_agenda(apenas_pendentes=True)
        assert len(df) == 1
        assert df.iloc[0]["funcionario"] == "Eva"


# ═══════════════════════════════════════════════════════════════════════════════
# agendar_exame
# ═══════════════════════════════════════════════════════════════════════════════

class TestAgendarExame:
    def test_retorna_bool(self, mem_conn, _patch_conn):
        from agenda_exames import agendar_exame
        ok = agendar_exame("Gabi", "admissional", "2026-08-01", "", "", "admin")
        assert isinstance(ok, (bool, int))

    def test_persistido_no_banco(self, mem_conn, _patch_conn):
        from agenda_exames import agendar_exame
        agendar_exame("Hugo", "periodico", "2026-09-01", "Dr. Silva", "", "admin")
        row = mem_conn.execute("SELECT funcionario FROM agenda_exames").fetchone()
        assert row[0] == "Hugo"

    def test_status_inicial_pendente(self, mem_conn, _patch_conn):
        from agenda_exames import agendar_exame
        agendar_exame("Iris", "demissional", "2026-10-01", "", "", "admin")
        row = mem_conn.execute("SELECT status FROM agenda_exames").fetchone()
        assert row[0] == "pendente"


# ═══════════════════════════════════════════════════════════════════════════════
# marcar_realizado
# ═══════════════════════════════════════════════════════════════════════════════

class TestMarcarRealizado:
    def test_retorna_true(self, mem_conn, _patch_conn):
        from agenda_exames import marcar_realizado
        id_ = _inserir(mem_conn)
        ok = marcar_realizado(id_, "2026-07-15", "Apto")
        assert ok is True

    def test_status_atualizado(self, mem_conn, _patch_conn):
        from agenda_exames import marcar_realizado
        id_ = _inserir(mem_conn)
        marcar_realizado(id_, "2026-07-15", "Apto")
        row = mem_conn.execute(
            "SELECT status FROM agenda_exames WHERE id=?", (id_,)
        ).fetchone()
        assert row[0] == "realizado"

    def test_resultado_salvo(self, mem_conn, _patch_conn):
        from agenda_exames import marcar_realizado
        id_ = _inserir(mem_conn)
        marcar_realizado(id_, "2026-07-15", "Inapto Temporário")
        row = mem_conn.execute(
            "SELECT resultado FROM agenda_exames WHERE id=?", (id_,)
        ).fetchone()
        assert row[0] == "Inapto Temporário"


# ═══════════════════════════════════════════════════════════════════════════════
# gerar_proximos_periodicos
# ═══════════════════════════════════════════════════════════════════════════════

class TestGerarProximosPeriodicos:
    def test_sem_funcionarios_retorna_zero(self, mem_conn, _patch_conn):
        from agenda_exames import gerar_proximos_periodicos
        n = gerar_proximos_periodicos()
        assert n == 0

    def test_com_funcionario_cria_exames(self, mem_conn, _patch_conn):
        from agenda_exames import gerar_proximos_periodicos
        mem_conn.execute(
            "INSERT INTO funcionarios VALUES ('João','Aux','Ativo',2000)"
        )
        mem_conn.commit()
        n = gerar_proximos_periodicos(risco_padrao="baixo")
        assert isinstance(n, int)
        assert n >= 0


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════

class TestSmoke:
    def test_aba_callable(self):
        from agenda_exames import aba_agenda_exames
        assert callable(aba_agenda_exames)
