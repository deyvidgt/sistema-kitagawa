# -*- coding: utf-8 -*-
import contextlib
import sqlite3
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

_DDL = """
CREATE TABLE IF NOT EXISTS plano_sucessao (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    cargo_critico   TEXT NOT NULL,
    titular         TEXT NOT NULL,
    substituto      TEXT NOT NULL,
    prontidao       TEXT NOT NULL DEFAULT 'pronto_12m',
    observacoes     TEXT DEFAULT '',
    registrado_por  TEXT DEFAULT '',
    criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE(cargo_critico, titular, substituto)
);
"""


@pytest.fixture()
def mem_conn(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(_DDL)
    conn.commit()

    @contextlib.contextmanager
    def fake_gc():
        yield conn

    import utils.sucessao as _m
    monkeypatch.setattr(_m, "get_connection", fake_gc)
    yield conn
    conn.close()


class TestListarPlano:
    def test_vazio_inicial(self, mem_conn):
        from utils.sucessao import listar_plano
        df = listar_plano()
        assert len(df) == 0

    def test_retorna_dataframe(self, mem_conn):
        import pandas as pd
        from utils.sucessao import listar_plano
        df = listar_plano()
        assert isinstance(df, pd.DataFrame)


class TestSalvarEntrada:
    def test_retorna_true(self, mem_conn):
        from utils.sucessao import salvar_entrada
        ok = salvar_entrada("CEO", "Dr. Silva", "Ana", "pronto_imediato", "", "admin")
        assert ok is True

    def test_persiste(self, mem_conn):
        from utils.sucessao import salvar_entrada, listar_plano
        salvar_entrada("Gerente TI", "Carlos", "Marina", "pronto_12m", "Excelente", "rh")
        df = listar_plano()
        assert len(df) == 1
        assert df.iloc[0]["cargo_critico"] == "Gerente TI"
        assert df.iloc[0]["titular"] == "Carlos"
        assert df.iloc[0]["substituto"] == "Marina"

    def test_multiplas_entradas(self, mem_conn):
        from utils.sucessao import salvar_entrada, listar_plano
        salvar_entrada("CEO", "A", "B", "pronto_imediato", "", "admin")
        salvar_entrada("CFO", "C", "D", "pronto_24m", "", "admin")
        df = listar_plano()
        assert len(df) == 2

    def test_upsert_mesmo_trio(self, mem_conn):
        from utils.sucessao import salvar_entrada, listar_plano
        salvar_entrada("CTO", "X", "Y", "pronto_12m", "", "admin")
        salvar_entrada("CTO", "X", "Y", "pronto_imediato", "Atualizado", "admin")
        df = listar_plano()
        # UNIQUE(cargo_critico, titular, substituto) → INSERT OR REPLACE → 1 linha
        assert len(df) == 1
        assert df.iloc[0]["prontidao"] == "pronto_imediato"

    def test_observacoes_salvas(self, mem_conn):
        from utils.sucessao import salvar_entrada, listar_plano
        salvar_entrada("COO", "P", "Q", "pronto_12m", "Precisa de mentoria", "rh")
        df = listar_plano()
        assert "Precisa de mentoria" in df.iloc[0]["observacoes"]


class TestRemoverEntrada:
    def test_retorna_true(self, mem_conn):
        from utils.sucessao import salvar_entrada, listar_plano, remover_entrada
        salvar_entrada("CEO", "A", "B", "pronto_imediato", "", "admin")
        df = listar_plano()
        eid = int(df.iloc[0]["id"])
        ok = remover_entrada(eid)
        assert ok is True

    def test_remove_linha(self, mem_conn):
        from utils.sucessao import salvar_entrada, listar_plano, remover_entrada
        salvar_entrada("CFO", "X", "Y", "pronto_12m", "", "admin")
        df = listar_plano()
        eid = int(df.iloc[0]["id"])
        remover_entrada(eid)
        df2 = listar_plano()
        assert len(df2) == 0

    def test_remove_id_correto(self, mem_conn):
        from utils.sucessao import salvar_entrada, listar_plano, remover_entrada
        salvar_entrada("CEO", "A", "B", "pronto_imediato", "", "admin")
        salvar_entrada("CFO", "C", "D", "pronto_12m", "", "admin")
        df = listar_plano()
        # remove o primeiro
        eid = int(df.iloc[0]["id"])
        remover_entrada(eid)
        df2 = listar_plano()
        assert len(df2) == 1

    def test_id_inexistente_retorna_true(self, mem_conn):
        from utils.sucessao import remover_entrada
        ok = remover_entrada(9999)
        assert ok is True
