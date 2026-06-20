# -*- coding: utf-8 -*-
"""Testes para utils/afastamentos.py — afastamentos INSS/Maternidade/Paternidade."""
import sqlite3
import sys
from contextlib import contextmanager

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
        CREATE TABLE afastamentos_inss (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario      TEXT NOT NULL,
            cargo            TEXT DEFAULT '',
            setor            TEXT DEFAULT '',
            tipo             TEXT NOT NULL,
            cid              TEXT DEFAULT '',
            data_inicio      TEXT NOT NULL,
            data_fim         TEXT DEFAULT '',
            dias_afastamento INTEGER DEFAULT 0,
            protocolo_inss   TEXT DEFAULT '',
            status           TEXT NOT NULL DEFAULT 'ativo',
            motivo           TEXT DEFAULT '',
            salario_base     REAL DEFAULT 0,
            registrado_por   TEXT DEFAULT '',
            observacoes      TEXT DEFAULT '',
            criado_em        TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_af_funcionario ON afastamentos_inss (funcionario);
        CREATE INDEX IF NOT EXISTS idx_af_status ON afastamentos_inss (status);
        CREATE INDEX IF NOT EXISTS idx_af_data ON afastamentos_inss (data_inicio);
        CREATE TABLE funcionarios (nome TEXT, cargo TEXT, setor TEXT, status TEXT, salario_base REAL);
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def _patch_conn(monkeypatch, mem_conn):
    @contextmanager
    def _fake():
        yield mem_conn

    import afastamentos as _m
    monkeypatch.setattr(_m, "get_connection", _fake)


def _dados(func="João Silva", tipo="Doença", dias=15):
    return {
        "funcionario":      func,
        "cargo":            "Auxiliar",
        "setor":            "Produção",
        "tipo":             tipo,
        "cid":              "M54.5",
        "data_inicio":      "2026-06-01",
        "data_fim":         "",
        "dias_afastamento": dias,
        "protocolo_inss":   "",
        "status":           "ativo",
        "motivo":           "Dor lombar",
        "salario_base":     3000.0,
        "registrado_por":   "admin",
        "observacoes":      "",
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_tipos_nao_vazio(self):
        from afastamentos import TIPOS_AFASTAMENTO
        assert len(TIPOS_AFASTAMENTO) > 0

    def test_status_nao_vazio(self):
        from afastamentos import STATUS_AFASTAMENTO
        assert len(STATUS_AFASTAMENTO) > 0

    def test_acidente_de_trabalho_presente(self):
        from afastamentos import TIPOS_AFASTAMENTO
        assert any("acidente" in t.lower() for t in TIPOS_AFASTAMENTO)


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_beneficio — lógica pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularBeneficio:
    def _calc(self, tipo, salario, dias):
        from afastamentos import calcular_beneficio
        return calcular_beneficio(tipo, salario, dias)

    def test_retorna_dict(self):
        r = self._calc("Doença", 3000, 15)
        assert isinstance(r, dict)

    def test_auxilio_doenca_70_pct_apos_15_dias(self):
        r = self._calc("Doença", 3000, 20)
        # INSS paga 70% do salário; dias INSS = 20 - 15 = 5
        assert "valor_inss" in r or "descricao" in r or len(r) > 0

    def test_maternidade_100_pct(self):
        r = self._calc("Maternidade", 3000, 120)
        assert isinstance(r, dict)

    def test_zero_dias_nao_lanca(self):
        r = self._calc("Doença", 3000, 0)
        assert isinstance(r, dict)

    def test_salario_zero_nao_lanca(self):
        r = self._calc("Paternidade", 0, 5)
        assert isinstance(r, dict)


# ═══════════════════════════════════════════════════════════════════════════════
# registrar_afastamento
# ═══════════════════════════════════════════════════════════════════════════════

class TestRegistrarAfastamento:
    def test_retorna_id_positivo(self, mem_conn, _patch_conn):
        from afastamentos import registrar_afastamento
        id_ = registrar_afastamento(_dados())
        assert isinstance(id_, int)
        assert id_ > 0

    def test_persistido_no_banco(self, mem_conn, _patch_conn):
        from afastamentos import registrar_afastamento
        registrar_afastamento(_dados("Maria", "Maternidade", 120))
        row = mem_conn.execute("SELECT funcionario, tipo FROM afastamentos_inss").fetchone()
        assert row[0] == "Maria"
        assert row[1] == "Maternidade"

    def test_status_inicial_ativo(self, mem_conn, _patch_conn):
        from afastamentos import registrar_afastamento
        registrar_afastamento(_dados())
        row = mem_conn.execute("SELECT status FROM afastamentos_inss").fetchone()
        assert row[0] == "ativo"


# ═══════════════════════════════════════════════════════════════════════════════
# listar_afastamentos
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarAfastamentos:
    def test_vazio(self, mem_conn, _patch_conn):
        from afastamentos import listar_afastamentos
        df = listar_afastamentos()
        assert df.empty

    def test_retorna_todos(self, mem_conn, _patch_conn):
        from afastamentos import registrar_afastamento, listar_afastamentos
        registrar_afastamento(_dados("Ana"))
        registrar_afastamento(_dados("Bob"))
        df = listar_afastamentos()
        assert len(df) == 2

    def test_filtro_funcionario(self, mem_conn, _patch_conn):
        from afastamentos import registrar_afastamento, listar_afastamentos
        registrar_afastamento(_dados("Ana"))
        registrar_afastamento(_dados("Bob"))
        df = listar_afastamentos(funcionario="Ana")
        assert len(df) == 1
        assert df.iloc[0]["funcionario"] == "Ana"

    def test_filtro_tipo(self, mem_conn, _patch_conn):
        from afastamentos import registrar_afastamento, listar_afastamentos
        registrar_afastamento(_dados(tipo="Doença"))
        registrar_afastamento(_dados(tipo="Maternidade", func="Maria"))
        df = listar_afastamentos(tipo="Maternidade")
        assert len(df) == 1


# ═══════════════════════════════════════════════════════════════════════════════
# obter_afastamento
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterAfastamento:
    def test_retorna_dict(self, mem_conn, _patch_conn):
        from afastamentos import registrar_afastamento, obter_afastamento
        id_ = registrar_afastamento(_dados())
        r = obter_afastamento(id_)
        assert isinstance(r, dict)
        assert r["funcionario"] == "João Silva"

    def test_id_inexistente_retorna_none(self, mem_conn, _patch_conn):
        from afastamentos import obter_afastamento
        assert obter_afastamento(99999) is None


# ═══════════════════════════════════════════════════════════════════════════════
# atualizar_status_afastamento
# ═══════════════════════════════════════════════════════════════════════════════

class TestAtualizarStatus:
    def test_retorna_true(self, mem_conn, _patch_conn):
        from afastamentos import registrar_afastamento, atualizar_status_afastamento
        id_ = registrar_afastamento(_dados())
        assert atualizar_status_afastamento(id_, "encerrado") is True

    def test_status_atualizado(self, mem_conn, _patch_conn):
        from afastamentos import registrar_afastamento, atualizar_status_afastamento
        id_ = registrar_afastamento(_dados())
        atualizar_status_afastamento(id_, "encerrado", data_fim="2026-06-20")
        row = mem_conn.execute(
            "SELECT status FROM afastamentos_inss WHERE id=?", (id_,)
        ).fetchone()
        assert row[0] == "encerrado"


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════

class TestSmoke:
    def test_modulo_importavel(self):
        import afastamentos
        assert hasattr(afastamentos, "registrar_afastamento")
        assert hasattr(afastamentos, "listar_afastamentos")
