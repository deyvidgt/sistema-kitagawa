# -*- coding: utf-8 -*-
"""Testes para utils/gestao_contratos.py — contratos com alertas 30/60/90 dias."""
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
        CREATE TABLE contratos_rh (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario     TEXT NOT NULL,
            tipo            TEXT NOT NULL DEFAULT 'clt_experiencia',
            data_inicio     TEXT NOT NULL,
            data_fim        TEXT,
            valor_mensal    REAL DEFAULT 0,
            objeto          TEXT DEFAULT '',
            renovacao_auto  INTEGER DEFAULT 0,
            status          TEXT NOT NULL DEFAULT 'ativo',
            registrado_por  TEXT DEFAULT '',
            observacoes     TEXT DEFAULT '',
            criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_contratos_func ON contratos_rh (funcionario);
        CREATE INDEX IF NOT EXISTS idx_contratos_venc ON contratos_rh (data_fim);
        CREATE TABLE funcionarios (nome TEXT, cargo TEXT, status TEXT, salario_base REAL);
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def _patch_conn(monkeypatch, mem_conn):
    @contextmanager
    def _fake():
        yield mem_conn

    import gestao_contratos as _m
    monkeypatch.setattr(_m, "get_connection", _fake)
    monkeypatch.setattr(_m, "_exportar", None)


def _inserir(conn, funcionario="João", tipo="clt_experiencia",
             inicio="2026-01-01", fim=None, status="ativo"):
    conn.execute(
        "INSERT INTO contratos_rh (funcionario, tipo, data_inicio, data_fim, status) VALUES (?,?,?,?,?)",
        (funcionario, tipo, inicio, fim, status)
    )
    conn.commit()
    return conn.execute("SELECT last_insert_rowid()").fetchone()[0]


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_tipos_nao_vazio(self):
        from gestao_contratos import _TIPOS
        assert len(_TIPOS) >= 4

    def test_clt_experiencia_presente(self):
        from gestao_contratos import _TIPOS
        assert "clt_experiencia" in _TIPOS


# ═══════════════════════════════════════════════════════════════════════════════
# listar_contratos
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarContratos:
    def test_vazio(self, mem_conn, _patch_conn):
        from gestao_contratos import listar_contratos
        df = listar_contratos()
        assert df.empty

    def test_retorna_ativo(self, mem_conn, _patch_conn):
        from gestao_contratos import listar_contratos
        _inserir(mem_conn, "Ana")
        df = listar_contratos()
        assert len(df) == 1

    def test_filtra_encerrado(self, mem_conn, _patch_conn):
        from gestao_contratos import listar_contratos
        _inserir(mem_conn, "Ana", status="ativo")
        _inserir(mem_conn, "Bob", status="encerrado")
        df = listar_contratos(apenas_ativos=True)
        assert len(df) == 1
        assert df.iloc[0]["funcionario"] == "Ana"

    def test_coluna_alerta_critico_30_dias(self, mem_conn, _patch_conn):
        from gestao_contratos import listar_contratos
        fim = (date.today() + timedelta(days=20)).isoformat()
        _inserir(mem_conn, "Carlos", fim=fim)
        df = listar_contratos()
        assert "CRÍTICO" in df.iloc[0]["alerta"]

    def test_coluna_alerta_alto_60_dias(self, mem_conn, _patch_conn):
        from gestao_contratos import listar_contratos
        fim = (date.today() + timedelta(days=50)).isoformat()
        _inserir(mem_conn, "Davi", fim=fim)
        df = listar_contratos()
        assert "ALTO" in df.iloc[0]["alerta"]

    def test_coluna_alerta_ok_futuro(self, mem_conn, _patch_conn):
        from gestao_contratos import listar_contratos
        fim = (date.today() + timedelta(days=120)).isoformat()
        _inserir(mem_conn, "Eva", fim=fim)
        df = listar_contratos()
        assert "OK" in df.iloc[0]["alerta"]

    def test_sem_data_fim_indeterminado(self, mem_conn, _patch_conn):
        from gestao_contratos import listar_contratos
        _inserir(mem_conn, "Felix", fim=None)
        df = listar_contratos()
        assert "Indeterminado" in df.iloc[0]["alerta"]


# ═══════════════════════════════════════════════════════════════════════════════
# salvar_contrato
# ═══════════════════════════════════════════════════════════════════════════════

class TestSalvarContrato:
    def test_retorna_true(self, mem_conn, _patch_conn):
        from gestao_contratos import salvar_contrato
        ok = salvar_contrato("Ana", "clt_experiencia", "2026-01-01", "2026-07-01",
                             3000, "Operacional", False, "", "admin")
        assert ok is True

    def test_persistido_no_banco(self, mem_conn, _patch_conn):
        from gestao_contratos import salvar_contrato
        salvar_contrato("Bob", "estagio", "2026-01-01", None,
                        1500, "", False, "", "admin")
        row = mem_conn.execute("SELECT funcionario FROM contratos_rh").fetchone()
        assert row[0] == "Bob"

    def test_renovacao_auto_salva(self, mem_conn, _patch_conn):
        from gestao_contratos import salvar_contrato
        salvar_contrato("Carlos", "clt_experiencia", "2026-01-01", "2026-07-01",
                        3000, "", True, "", "admin")
        row = mem_conn.execute("SELECT renovacao_auto FROM contratos_rh").fetchone()
        assert row[0] == 1


# ═══════════════════════════════════════════════════════════════════════════════
# encerrar_contrato
# ═══════════════════════════════════════════════════════════════════════════════

class TestEncerrarContrato:
    def test_encerra_retorna_true(self, mem_conn, _patch_conn):
        from gestao_contratos import encerrar_contrato
        id_ = _inserir(mem_conn, "Davi")
        assert encerrar_contrato(id_, "Demissão") is True

    def test_status_atualizado(self, mem_conn, _patch_conn):
        from gestao_contratos import encerrar_contrato
        id_ = _inserir(mem_conn, "Eva")
        encerrar_contrato(id_, "Motivo X")
        row = mem_conn.execute(
            "SELECT status FROM contratos_rh WHERE id=?", (id_,)
        ).fetchone()
        assert row[0] == "encerrado"


# ═══════════════════════════════════════════════════════════════════════════════
# gerar_alertas_contratos
# ═══════════════════════════════════════════════════════════════════════════════

class TestGerarAlertas:
    def test_sem_contratos_retorna_lista_vazia(self, mem_conn, _patch_conn):
        from gestao_contratos import gerar_alertas_contratos
        assert gerar_alertas_contratos() == []

    def test_contrato_dentro_90_dias_gera_alerta(self, mem_conn, _patch_conn):
        from gestao_contratos import gerar_alertas_contratos
        fim = (date.today() + timedelta(days=45)).isoformat()
        _inserir(mem_conn, "Felix", fim=fim)
        alertas = gerar_alertas_contratos()
        assert len(alertas) == 1
        assert alertas[0]["funcionario"] == "Felix"

    def test_contrato_alem_90_dias_sem_alerta(self, mem_conn, _patch_conn):
        from gestao_contratos import gerar_alertas_contratos
        fim = (date.today() + timedelta(days=120)).isoformat()
        _inserir(mem_conn, "Gabi", fim=fim)
        assert gerar_alertas_contratos() == []

    def test_alerta_contem_dias(self, mem_conn, _patch_conn):
        from gestao_contratos import gerar_alertas_contratos
        fim = (date.today() + timedelta(days=20)).isoformat()
        _inserir(mem_conn, "Hugo", fim=fim)
        alertas = gerar_alertas_contratos()
        assert "dias" in alertas[0]


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════

class TestSmoke:
    def test_aba_callable(self):
        from gestao_contratos import aba_gestao_contratos
        assert callable(aba_gestao_contratos)
