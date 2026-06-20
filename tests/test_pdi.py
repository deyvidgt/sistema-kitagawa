# -*- coding: utf-8 -*-
import contextlib
import sqlite3
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

_DDL = """
CREATE TABLE IF NOT EXISTS pdi (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    funcionario     TEXT NOT NULL,
    ciclo           TEXT NOT NULL DEFAULT '',
    objetivo_geral  TEXT NOT NULL,
    prazo           TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'em_andamento',
    gestor          TEXT DEFAULT '',
    criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS pdi_acoes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    pdi_id      INTEGER NOT NULL REFERENCES pdi(id),
    descricao   TEXT NOT NULL,
    responsavel TEXT DEFAULT '',
    prazo       TEXT DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pendente',
    criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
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

    import utils.pdi as _m
    monkeypatch.setattr(_m, "get_connection", fake_gc)
    yield conn
    conn.close()


class TestCriarPdi:
    def test_retorna_id_positivo(self, mem_conn):
        from utils.pdi import criar_pdi
        pid = criar_pdi("João", "Melhorar liderança", "2026-12-31", "2026-1", "Maria")
        assert pid > 0

    def test_ids_crescentes(self, mem_conn):
        from utils.pdi import criar_pdi
        p1 = criar_pdi("A", "Objetivo A", "2026-12-31", "2026-1", "")
        p2 = criar_pdi("B", "Objetivo B", "2026-12-31", "2026-1", "")
        assert p2 > p1

    def test_persiste_no_banco(self, mem_conn):
        from utils.pdi import criar_pdi, listar_pdis
        criar_pdi("Carlos", "Crescer na área", "2026-12-31", "2026-2", "")
        df = listar_pdis("Carlos")
        assert len(df) == 1
        assert df.iloc[0]["funcionario"] == "Carlos"

    def test_status_default_em_andamento(self, mem_conn):
        from utils.pdi import criar_pdi, listar_pdis
        criar_pdi("D", "Objetivo D", "2026-12-31", "2026-1", "")
        df = listar_pdis("D")
        assert df.iloc[0]["status"] == "em_andamento"


class TestListarPdis:
    def test_vazio_sem_dados(self, mem_conn):
        from utils.pdi import listar_pdis
        df = listar_pdis()
        assert len(df) == 0

    def test_filtro_funcionario(self, mem_conn):
        from utils.pdi import criar_pdi, listar_pdis
        criar_pdi("Ana", "Obj Ana", "2026-12-31", "2026-1", "")
        criar_pdi("Bruno", "Obj Bruno", "2026-12-31", "2026-1", "")
        df = listar_pdis("Ana")
        assert len(df) == 1
        assert df.iloc[0]["funcionario"] == "Ana"

    def test_sem_filtro_retorna_todos(self, mem_conn):
        from utils.pdi import criar_pdi, listar_pdis
        criar_pdi("Ana", "Obj Ana", "2026-12-31", "2026-1", "")
        criar_pdi("Bruno", "Obj Bruno", "2026-12-31", "2026-1", "")
        df = listar_pdis()
        assert len(df) == 2


class TestAdicionarAcao:
    def test_adicionar_retorna_true(self, mem_conn):
        from utils.pdi import criar_pdi, adicionar_acao
        pid = criar_pdi("X", "Obj X", "2026-12-31", "2026-1", "")
        ok = adicionar_acao(pid, "Ler livro de liderança", "X", "2026-09-30")
        assert ok is True

    def test_acao_persiste(self, mem_conn):
        from utils.pdi import criar_pdi, adicionar_acao, listar_acoes
        pid = criar_pdi("Y", "Obj Y", "2026-12-31", "2026-1", "")
        adicionar_acao(pid, "Fazer curso", "Y", "2026-10-31")
        df = listar_acoes(pid)
        assert len(df) == 1
        assert "Fazer curso" in df.iloc[0]["descricao"]

    def test_multiplas_acoes(self, mem_conn):
        from utils.pdi import criar_pdi, adicionar_acao, listar_acoes
        pid = criar_pdi("Z", "Obj Z", "2026-12-31", "2026-1", "")
        adicionar_acao(pid, "Ação 1", "Z", "2026-09-01")
        adicionar_acao(pid, "Ação 2", "Z", "2026-10-01")
        adicionar_acao(pid, "Ação 3", "Z", "2026-11-01")
        df = listar_acoes(pid)
        assert len(df) == 3

    def test_status_default_pendente(self, mem_conn):
        from utils.pdi import criar_pdi, adicionar_acao, listar_acoes
        pid = criar_pdi("W", "Obj W", "2026-12-31", "2026-1", "")
        adicionar_acao(pid, "Ação pendente", "W", "2026-12-01")
        df = listar_acoes(pid)
        assert df.iloc[0]["status"] == "pendente"


class TestAtualizarStatusAcao:
    def test_atualizar_retorna_true(self, mem_conn):
        from utils.pdi import criar_pdi, adicionar_acao, listar_acoes, atualizar_status_acao
        pid = criar_pdi("R", "Obj R", "2026-12-31", "2026-1", "")
        adicionar_acao(pid, "Ação R", "R", "2026-12-01")
        df = listar_acoes(pid)
        acao_id = int(df.iloc[0]["id"])
        ok = atualizar_status_acao(acao_id, "concluida")
        assert ok is True

    def test_status_atualizado(self, mem_conn):
        from utils.pdi import criar_pdi, adicionar_acao, listar_acoes, atualizar_status_acao
        pid = criar_pdi("S", "Obj S", "2026-12-31", "2026-1", "")
        adicionar_acao(pid, "Ação S", "S", "2026-12-01")
        df = listar_acoes(pid)
        acao_id = int(df.iloc[0]["id"])
        atualizar_status_acao(acao_id, "em_andamento")
        df2 = listar_acoes(pid)
        assert df2.iloc[0]["status"] == "em_andamento"


class TestAtualizarStatusPdi:
    def test_status_atualizado(self, mem_conn):
        from utils.pdi import criar_pdi, listar_pdis, atualizar_status_pdi
        pid = criar_pdi("T", "Obj T", "2026-12-31", "2026-1", "")
        atualizar_status_pdi(pid, "concluido")
        df = listar_pdis("T")
        assert df.iloc[0]["status"] == "concluido"
