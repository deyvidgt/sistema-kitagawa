# -*- coding: utf-8 -*-
"""Testes para utils/cargos_salarios.py — plano de cargos e compa-ratio."""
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


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE plano_cargos (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            cargo     TEXT NOT NULL UNIQUE,
            nivel     TEXT NOT NULL DEFAULT 'operacional',
            faixa_min REAL NOT NULL DEFAULT 0,
            faixa_mid REAL NOT NULL DEFAULT 0,
            faixa_max REAL NOT NULL DEFAULT 0,
            cbo       TEXT DEFAULT '',
            descricao TEXT DEFAULT '',
            criado_em TEXT NOT NULL DEFAULT (datetime('now','localtime'))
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

    import cargos_salarios as _m
    monkeypatch.setattr(_m, "get_connection", _fake)
    monkeypatch.setattr(_m, "_exportar", None)
    monkeypatch.setattr(_m, "_plotly_chart", MagicMock())
    monkeypatch.setattr(_m, "formatar_moeda", lambda v: f"R$ {v:.2f}")


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_niveis_nao_vazio(self):
        from cargos_salarios import _NIVEIS
        assert len(_NIVEIS) > 0

    def test_operacional_presente(self):
        from cargos_salarios import _NIVEIS
        assert "operacional" in _NIVEIS


# ═══════════════════════════════════════════════════════════════════════════════
# listar_plano
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarPlano:
    def test_vazio(self, mem_conn, _patch_conn):
        from cargos_salarios import listar_plano
        df = listar_plano()
        assert df.empty

    def test_retorna_cargo_inserido(self, mem_conn, _patch_conn):
        from cargos_salarios import listar_plano
        mem_conn.execute(
            "INSERT INTO plano_cargos (cargo, nivel, faixa_min, faixa_mid, faixa_max) VALUES (?,?,?,?,?)",
            ("Analista", "analista", 3000, 4000, 5000)
        )
        mem_conn.commit()
        df = listar_plano()
        assert len(df) == 1
        assert df.iloc[0]["cargo"] == "Analista"


# ═══════════════════════════════════════════════════════════════════════════════
# salvar_cargo
# ═══════════════════════════════════════════════════════════════════════════════

class TestSalvarCargo:
    def test_retorna_true(self, mem_conn, _patch_conn):
        from cargos_salarios import salvar_cargo
        ok = salvar_cargo("Assistente", "assistente", 2000, 2500, 3000, "", "")
        assert ok is True

    def test_persistido(self, mem_conn, _patch_conn):
        from cargos_salarios import salvar_cargo
        salvar_cargo("Coordenador", "coordenador", 8000, 10000, 12000, "252515", "Lidera")
        row = mem_conn.execute("SELECT cargo FROM plano_cargos").fetchone()
        assert row[0] == "Coordenador"

    def test_upsert_nao_duplica(self, mem_conn, _patch_conn):
        from cargos_salarios import salvar_cargo
        salvar_cargo("Analista", "analista", 3000, 4000, 5000, "", "")
        salvar_cargo("Analista", "analista", 3500, 4500, 5500, "", "Versão 2")
        count = mem_conn.execute("SELECT COUNT(*) FROM plano_cargos").fetchone()[0]
        assert count == 1


# ═══════════════════════════════════════════════════════════════════════════════
# remover_cargo
# ═══════════════════════════════════════════════════════════════════════════════

class TestRemoverCargo:
    def test_remove_retorna_true(self, mem_conn, _patch_conn):
        from cargos_salarios import remover_cargo
        cur = mem_conn.execute(
            "INSERT INTO plano_cargos (cargo, nivel, faixa_min, faixa_mid, faixa_max) VALUES ('X','op',1,2,3)"
        )
        mem_conn.commit()
        assert remover_cargo(cur.lastrowid) is True

    def test_banco_vazio_apos_remocao(self, mem_conn, _patch_conn):
        from cargos_salarios import remover_cargo
        cur = mem_conn.execute(
            "INSERT INTO plano_cargos (cargo, nivel, faixa_min, faixa_mid, faixa_max) VALUES ('Y','op',1,2,3)"
        )
        mem_conn.commit()
        remover_cargo(cur.lastrowid)
        assert mem_conn.execute("SELECT COUNT(*) FROM plano_cargos").fetchone()[0] == 0


# ═══════════════════════════════════════════════════════════════════════════════
# analise_posicao_faixa — lógica de semáforo
# ═══════════════════════════════════════════════════════════════════════════════

class TestAnalisePosicaoFaixa:
    def _plano(self):
        return pd.DataFrame({
            "cargo":     ["Analista"],
            "faixa_min": [3000.0],
            "faixa_mid": [4000.0],
            "faixa_max": [5000.0],
        })

    def test_abaixo_da_faixa(self, mem_conn, _patch_conn):
        from cargos_salarios import analise_posicao_faixa
        mem_conn.execute(
            "INSERT INTO funcionarios VALUES ('Ana','Analista','Ativo',2500)"
        )
        mem_conn.commit()
        df = analise_posicao_faixa(self._plano())
        assert "Abaixo" in df.iloc[0]["posicao"]

    def test_dentro_faixa_minima(self, mem_conn, _patch_conn):
        from cargos_salarios import analise_posicao_faixa
        mem_conn.execute(
            "INSERT INTO funcionarios VALUES ('Bob','Analista','Ativo',3500)"
        )
        mem_conn.commit()
        df = analise_posicao_faixa(self._plano())
        assert "mínima" in df.iloc[0]["posicao"]

    def test_acima_da_faixa(self, mem_conn, _patch_conn):
        from cargos_salarios import analise_posicao_faixa
        mem_conn.execute(
            "INSERT INTO funcionarios VALUES ('Carlos','Analista','Ativo',6000)"
        )
        mem_conn.commit()
        df = analise_posicao_faixa(self._plano())
        assert "Acima" in df.iloc[0]["posicao"]

    def test_compa_ratio_calculado(self, mem_conn, _patch_conn):
        from cargos_salarios import analise_posicao_faixa
        mem_conn.execute(
            "INSERT INTO funcionarios VALUES ('Davi','Analista','Ativo',4000)"
        )
        mem_conn.commit()
        df = analise_posicao_faixa(self._plano())
        assert df.iloc[0]["compa_ratio"] == 100.0

    def test_sem_faixa_retorna_branco(self, mem_conn, _patch_conn):
        from cargos_salarios import analise_posicao_faixa
        mem_conn.execute(
            "INSERT INTO funcionarios VALUES ('Eva','Cargo Sem Faixa','Ativo',3000)"
        )
        mem_conn.commit()
        df = analise_posicao_faixa(self._plano())
        row = df[df["nome"] == "Eva"]
        if not row.empty:
            assert "Sem faixa" in row.iloc[0]["posicao"]

    def test_plano_vazio_retorna_df_vazio(self, mem_conn, _patch_conn):
        from cargos_salarios import analise_posicao_faixa
        df = analise_posicao_faixa(pd.DataFrame())
        assert df.empty


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════

class TestSmoke:
    def test_aba_callable(self):
        from cargos_salarios import aba_cargos_salarios
        assert callable(aba_cargos_salarios)
