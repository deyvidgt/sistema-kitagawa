# -*- coding: utf-8 -*-
import contextlib
import json
import sqlite3
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

_DDL = """
CREATE TABLE IF NOT EXISTS avaliacao_ciclos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL,
    periodo     TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'aberto',
    perguntas_json TEXT DEFAULT '[]',
    criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS avaliacao_respostas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ciclo_id    INTEGER NOT NULL REFERENCES avaliacao_ciclos(id),
    avaliado    TEXT NOT NULL,
    avaliador   TEXT NOT NULL,
    tipo        TEXT NOT NULL DEFAULT 'gestor',
    respostas_json TEXT DEFAULT '{}',
    nota_geral  REAL DEFAULT 0,
    comentarios TEXT DEFAULT '',
    criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE(ciclo_id, avaliado, avaliador)
);
"""

_PERGUNTAS = [
    {"id": 1, "texto": "Qualidade do trabalho", "peso": 1},
    {"id": 2, "texto": "Comprometimento", "peso": 1},
]


@pytest.fixture()
def mem_conn(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(_DDL)
    conn.commit()

    @contextlib.contextmanager
    def fake_gc():
        yield conn

    import utils.avaliacao_desempenho as _m
    monkeypatch.setattr(_m, "get_connection", fake_gc)
    yield conn
    conn.close()


class TestListarCiclos:
    def test_vazio_inicial(self, mem_conn):
        from utils.avaliacao_desempenho import listar_ciclos
        df = listar_ciclos()
        assert len(df) == 0

    def test_retorna_dataframe(self, mem_conn):
        from utils.avaliacao_desempenho import listar_ciclos
        import pandas as pd
        df = listar_ciclos()
        assert isinstance(df, pd.DataFrame)


class TestCriarCiclo:
    def test_retorna_id_positivo(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo
        cid = criar_ciclo("Ciclo 2026-1", "2026-01 a 2026-06", _PERGUNTAS)
        assert cid > 0

    def test_ciclo_aparece_no_listar(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo, listar_ciclos
        criar_ciclo("Ciclo A", "2026-01 a 2026-06", _PERGUNTAS)
        df = listar_ciclos()
        assert len(df) == 1
        assert df.iloc[0]["nome"] == "Ciclo A"

    def test_dois_ciclos(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo, listar_ciclos
        criar_ciclo("Ciclo A", "2026-01 a 2026-06", _PERGUNTAS)
        criar_ciclo("Ciclo B", "2026-07 a 2026-12", _PERGUNTAS)
        df = listar_ciclos()
        assert len(df) == 2

    def test_perguntas_salvas_como_json(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo
        cid = criar_ciclo("Ciclo JSON", "2026-01", _PERGUNTAS)
        row = mem_conn.execute(
            "SELECT perguntas_json FROM avaliacao_ciclos WHERE id=?", (cid,)
        ).fetchone()
        perguntas = json.loads(row["perguntas_json"])
        assert len(perguntas) == 2


class TestSalvarResposta:
    def test_salvar_retorna_true(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo, salvar_resposta
        cid = criar_ciclo("Ciclo R", "2026-01", _PERGUNTAS)
        ok = salvar_resposta(cid, "Maria", "Gestor José",
                             "gestor", {"1": 4, "2": 3}, "Bom trabalho")
        assert ok is True

    def test_nota_geral_calculada(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo, salvar_resposta, resultado_ciclo
        cid = criar_ciclo("Ciclo N", "2026-01", _PERGUNTAS)
        # notas 4 e 3, média = 3.5
        salvar_resposta(cid, "Pedro", "Gestor X", "gestor", {"1": 4, "2": 3}, "")
        df = resultado_ciclo(cid)
        assert len(df) == 1
        assert df.iloc[0]["nota_geral"] == pytest.approx(3.5)

    def test_upsert_mesma_dupla(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo, salvar_resposta, resultado_ciclo
        cid = criar_ciclo("Ciclo U", "2026-01", _PERGUNTAS)
        salvar_resposta(cid, "Ana", "Gestor Y", "gestor", {"1": 2, "2": 2}, "")
        salvar_resposta(cid, "Ana", "Gestor Y", "gestor", {"1": 5, "2": 5}, "Revisado")
        df = resultado_ciclo(cid)
        # UNIQUE(ciclo_id, avaliado, avaliador) → INSERT OR REPLACE → 1 registro
        assert len(df) == 1
        assert df.iloc[0]["nota_geral"] == pytest.approx(5.0)

    def test_multiplos_avaliadores(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo, salvar_resposta, resultado_ciclo
        cid = criar_ciclo("Ciclo M", "2026-01", _PERGUNTAS)
        salvar_resposta(cid, "Bia", "Gestor A", "gestor", {"1": 4, "2": 4}, "")
        salvar_resposta(cid, "Bia", "Par B", "par", {"1": 3, "2": 3}, "")
        df = resultado_ciclo(cid)
        assert len(df) == 2


class TestResultadoCiclo:
    def test_vazio_sem_respostas(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo, resultado_ciclo
        cid = criar_ciclo("Ciclo V", "2026-01", _PERGUNTAS)
        df = resultado_ciclo(cid)
        assert len(df) == 0

    def test_colunas_retornadas(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo, salvar_resposta, resultado_ciclo
        cid = criar_ciclo("Ciclo C", "2026-01", _PERGUNTAS)
        salvar_resposta(cid, "Lu", "G", "gestor", {"1": 3, "2": 3}, "ok")
        df = resultado_ciclo(cid)
        for col in ("avaliado", "avaliador", "tipo", "nota_geral"):
            assert col in df.columns

    def test_comentarios_salvos(self, mem_conn):
        from utils.avaliacao_desempenho import criar_ciclo, salvar_resposta, resultado_ciclo
        cid = criar_ciclo("Ciclo K", "2026-01", _PERGUNTAS)
        salvar_resposta(cid, "Flo", "G", "gestor", {"1": 4, "2": 4}, "Excelente!")
        df = resultado_ciclo(cid)
        assert "Excelente!" in df.iloc[0]["comentarios"]
