# -*- coding: utf-8 -*-
"""Testes para utils/beneficios.py — VT/VA/VR e cálculos legais."""
import sqlite3
import sys
from contextlib import contextmanager

import pandas as pd
import pytest
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_vt_funcionario — lógica pura, sem DB
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularVtFuncionario:
    def _calc(self, salario, valor_dia, dias=22):
        from beneficios import calcular_vt_funcionario
        return calcular_vt_funcionario(salario, valor_dia, dias)

    def test_retorna_dict_com_chaves(self):
        r = self._calc(3000, 10)
        assert {"valor_total", "desconto_func", "custo_empresa"} <= r.keys()

    def test_valor_total_correto(self):
        r = self._calc(3000, 10, 22)
        assert r["valor_total"] == 220.0

    def test_desconto_6pct_do_salario(self):
        # 6% de 3000 = 180; valor_total = 220 → desconto = 180
        r = self._calc(3000, 10, 22)
        assert r["desconto_func"] == 180.0

    def test_desconto_capped_no_valor_total(self):
        # 6% de 100 = 6; valor_total = 2 → desconto = 2 (capped)
        r = self._calc(100, 0.1, 20)
        assert r["desconto_func"] <= r["valor_total"]

    def test_custo_empresa_eq_total_menos_desconto(self):
        r = self._calc(2000, 8, 20)
        assert abs(r["custo_empresa"] - (r["valor_total"] - r["desconto_func"])) < 0.01

    def test_salario_zero_desconto_zero(self):
        r = self._calc(0, 10, 22)
        assert r["desconto_func"] == 0.0

    def test_salario_muito_alto_nao_excede_valor_total(self):
        # salário alto → desconto legal > valor_total → capeia em valor_total
        r = self._calc(1_000_000, 5, 22)
        assert r["desconto_func"] == r["valor_total"]
        assert r["custo_empresa"] == 0.0

    def test_dias_uteis_zero(self):
        r = self._calc(3000, 10, 0)
        assert r["valor_total"] == 0.0
        assert r["desconto_func"] == 0.0

    def test_retorno_roundado(self):
        r = self._calc(1500, 7.33, 22)
        for v in r.values():
            assert round(v, 2) == v


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes e estrutura
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_desconto_max_6pct(self):
        from beneficios import _VT_DESCONTO_MAX
        assert _VT_DESCONTO_MAX == 0.06

    def test_tipos_beneficio_nao_vazio(self):
        from beneficios import _TIPOS_BENEFICIO
        assert "vt" in _TIPOS_BENEFICIO
        assert "va" in _TIPOS_BENEFICIO
        assert "vr" in _TIPOS_BENEFICIO

    def test_ddl_contém_tabelas(self):
        from beneficios import _DDL
        assert "beneficios_tipos"    in _DDL
        assert "beneficio_funcionario" in _DDL


# ═══════════════════════════════════════════════════════════════════════════════
# CRUD com banco em memória
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE beneficios_tipos (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            nome      TEXT NOT NULL UNIQUE,
            tipo      TEXT NOT NULL DEFAULT 'va',
            valor_dia REAL NOT NULL DEFAULT 0,
            operadora TEXT DEFAULT '',
            ativo     INTEGER DEFAULT 1,
            criado_em TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        );
        CREATE TABLE beneficio_funcionario (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario     TEXT NOT NULL,
            tipo_id         INTEGER NOT NULL,
            dias_uteis_mes  INTEGER DEFAULT 22,
            percentual_desc REAL DEFAULT 0,
            ativo           INTEGER DEFAULT 1,
            data_inicio     TEXT DEFAULT '',
            observacoes     TEXT DEFAULT '',
            criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            UNIQUE(funcionario, tipo_id)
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

    import beneficios as _m
    monkeypatch.setattr(_m, "get_connection", _fake)
    monkeypatch.setattr(_m, "_exportar", None)


class TestListarTipos:
    def test_vazio(self, mem_conn, _patch_conn):
        from beneficios import listar_tipos
        df = listar_tipos()
        assert df.empty

    def test_apos_insert(self, mem_conn, _patch_conn):
        from beneficios import listar_tipos
        mem_conn.execute(
            "INSERT INTO beneficios_tipos (nome, tipo, valor_dia) VALUES ('VT Linha 1','vt',10)"
        )
        mem_conn.commit()
        df = listar_tipos()
        assert len(df) == 1
        assert df.iloc[0]["nome"] == "VT Linha 1"

    def test_inclui_todos_incluindo_inativo(self, mem_conn, _patch_conn):
        # listar_tipos retorna todos (sem filtro de ativo) — comportamento real do módulo
        from beneficios import listar_tipos
        mem_conn.execute(
            "INSERT INTO beneficios_tipos (nome, tipo, valor_dia, ativo) VALUES ('VA','va',15,0)"
        )
        mem_conn.commit()
        df = listar_tipos()
        assert len(df) == 1
        assert df.iloc[0]["ativo"] == 0


class TestSalvarTipo:
    def test_salva_retorna_true(self, mem_conn, _patch_conn):
        from beneficios import salvar_tipo
        ok = salvar_tipo("VR Empresa", "vr", 12.5, "OperadoraX")
        assert ok is True

    def test_registrado_no_banco(self, mem_conn, _patch_conn):
        from beneficios import salvar_tipo
        salvar_tipo("VA", "va", 8.0, "")
        row = mem_conn.execute("SELECT nome FROM beneficios_tipos").fetchone()
        assert row[0] == "VA"


class TestVincularRemover:
    def _criar_tipo(self, conn):
        cur = conn.execute(
            "INSERT INTO beneficios_tipos (nome, tipo, valor_dia) VALUES ('VT','vt',10)"
        )
        conn.commit()
        return cur.lastrowid

    def test_vincular_retorna_true(self, mem_conn, _patch_conn):
        from beneficios import vincular_funcionario
        tipo_id = self._criar_tipo(mem_conn)
        ok = vincular_funcionario("Ana", tipo_id, 22, 0.0, "")
        assert ok is True

    def test_duplicata_nao_lanca(self, mem_conn, _patch_conn):
        from beneficios import vincular_funcionario
        tipo_id = self._criar_tipo(mem_conn)
        vincular_funcionario("Ana", tipo_id, 22, 0.0, "")
        # Segundo insert deve ser ignorado (OR IGNORE ou False)
        ok = vincular_funcionario("Ana", tipo_id, 22, 0.0, "")
        assert isinstance(ok, bool)

    def test_remover_vinculo(self, mem_conn, _patch_conn):
        from beneficios import vincular_funcionario, remover_vinculo
        tipo_id = self._criar_tipo(mem_conn)
        vincular_funcionario("Carlos", tipo_id, 22, 0.0, "")
        ok = remover_vinculo("Carlos", tipo_id)
        assert ok is True


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════

class TestSmoke:
    def test_aba_callable(self):
        from beneficios import aba_beneficios
        assert callable(aba_beneficios)
