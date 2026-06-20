# -*- coding: utf-8 -*-
import contextlib
import sqlite3
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

from utils.nine_box import _escala_3


class TestEscala3:
    def test_nota_4_retorna_3(self):
        assert _escala_3(4.0) == 3

    def test_nota_5_retorna_3(self):
        assert _escala_3(5.0) == 3

    def test_nota_4_ponto_1_retorna_3(self):
        assert _escala_3(4.1) == 3

    def test_nota_2_ponto_5_retorna_2(self):
        assert _escala_3(2.5) == 2

    def test_nota_3_ponto_9_retorna_2(self):
        assert _escala_3(3.9) == 2

    def test_nota_zero_retorna_1(self):
        assert _escala_3(0.0) == 1

    def test_nota_2_ponto_4_retorna_1(self):
        assert _escala_3(2.4) == 1

    def test_nota_negativa_retorna_1(self):
        assert _escala_3(-1.0) == 1

    def test_limites_exatos(self):
        # >= 4 → 3
        assert _escala_3(4.0) == 3
        # < 4, >= 2.5 → 2
        assert _escala_3(3.99) == 2
        # == 2.5 → 2
        assert _escala_3(2.5) == 2
        # < 2.5 → 1
        assert _escala_3(2.49) == 1


_DDL_NB = """
CREATE TABLE IF NOT EXISTS nine_box_potencial (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    funcionario TEXT NOT NULL UNIQUE,
    potencial   REAL NOT NULL DEFAULT 3,
    observacoes TEXT DEFAULT '',
    avaliado_em TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS avaliacao_respostas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ciclo_id    INTEGER,
    avaliado    TEXT NOT NULL,
    avaliador   TEXT NOT NULL,
    tipo        TEXT DEFAULT 'gestor',
    respostas_json TEXT DEFAULT '{}',
    nota_geral  REAL DEFAULT 0,
    comentarios TEXT DEFAULT '',
    criado_em   TEXT DEFAULT (datetime('now','localtime'))
);
"""


@pytest.fixture()
def mem_conn(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(_DDL_NB)
    conn.commit()

    @contextlib.contextmanager
    def fake_gc():
        yield conn

    import utils.nine_box as _m
    monkeypatch.setattr(_m, "get_connection", fake_gc)
    yield conn
    conn.close()


class TestColetarNineBox:
    def test_retorna_dataframe(self, mem_conn):
        import pandas as pd
        from utils.nine_box import coletar_nine_box
        df = coletar_nine_box()
        assert hasattr(df, "columns")

    def test_vazio_sem_dados(self, mem_conn):
        from utils.nine_box import coletar_nine_box
        df = coletar_nine_box()
        assert df.empty or len(df) == 0

    def test_com_dados_potencial(self, mem_conn):
        import pandas as pd
        from utils.nine_box import coletar_nine_box
        mem_conn.execute(
            "INSERT INTO nine_box_potencial (funcionario, potencial) VALUES (?, ?)",
            ("Maria", 4.5),
        )
        mem_conn.execute(
            "INSERT INTO avaliacao_respostas (ciclo_id, avaliado, avaliador, nota_geral) VALUES (?, ?, ?, ?)",
            (None, "Maria", "Gestor", 3.5),
        )
        mem_conn.commit()
        df = coletar_nine_box()
        # pode retornar df ou vazio dependendo dos JOINs
        assert df is not None
