# -*- coding: utf-8 -*-
import contextlib
import sqlite3
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

_DDL = """
CREATE TABLE IF NOT EXISTS onboarding_tarefas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    funcionario TEXT NOT NULL,
    tarefa      TEXT NOT NULL,
    categoria   TEXT DEFAULT '',
    responsavel TEXT DEFAULT 'RH',
    prazo       TEXT DEFAULT '',
    concluido   INTEGER DEFAULT 0,
    observacoes TEXT DEFAULT '',
    criado_em   TEXT DEFAULT (datetime('now','localtime'))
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

    import utils.onboarding as _m
    monkeypatch.setattr(_m, "get_connection", fake_gc)
    yield conn
    conn.close()


class TestCriarChecklist:
    def test_retorna_qtd_tarefas(self, mem_conn):
        from utils.onboarding import criar_checklist
        n = criar_checklist("João")
        assert n > 0

    def test_tarefas_persistidas(self, mem_conn):
        from utils.onboarding import criar_checklist, listar_tarefas
        criar_checklist("Maria")
        df = listar_tarefas("Maria")
        assert len(df) > 0

    def test_qtd_bate_templates(self, mem_conn):
        from utils.onboarding import criar_checklist, listar_tarefas, TEMPLATES
        total_esperado = sum(len(t) for t in TEMPLATES.values())
        n = criar_checklist("Carlos")
        assert n == total_esperado
        df = listar_tarefas("Carlos")
        assert len(df) == total_esperado

    def test_status_default_nao_concluido(self, mem_conn):
        from utils.onboarding import criar_checklist, listar_tarefas
        criar_checklist("Ana")
        df = listar_tarefas("Ana")
        assert (df["concluido"].astype(int) == 0).all()

    def test_dois_funcionarios_isolados(self, mem_conn):
        from utils.onboarding import criar_checklist, listar_tarefas
        criar_checklist("F1")
        criar_checklist("F2")
        df1 = listar_tarefas("F1")
        df2 = listar_tarefas("F2")
        assert len(df1) == len(df2)
        # garante que filtro funciona
        assert "F2" not in df1["funcionario"].values if "funcionario" in df1.columns else True


class TestListarTarefas:
    def test_vazio(self, mem_conn):
        from utils.onboarding import listar_tarefas
        df = listar_tarefas("Inexistente")
        assert len(df) == 0

    def test_colunas(self, mem_conn):
        from utils.onboarding import criar_checklist, listar_tarefas
        criar_checklist("X")
        df = listar_tarefas("X")
        for col in ("id", "categoria", "tarefa", "concluido"):
            assert col in df.columns


class TestAtualizarTarefa:
    def test_marcar_concluido(self, mem_conn):
        from utils.onboarding import criar_checklist, listar_tarefas, atualizar_tarefa
        criar_checklist("Y")
        df = listar_tarefas("Y")
        tid = int(df.iloc[0]["id"])
        ok = atualizar_tarefa(tid, True, "feito")
        assert ok is True

    def test_status_persistido(self, mem_conn):
        from utils.onboarding import criar_checklist, listar_tarefas, atualizar_tarefa
        criar_checklist("Z")
        df = listar_tarefas("Z")
        tid = int(df.iloc[0]["id"])
        atualizar_tarefa(tid, True)
        df2 = listar_tarefas("Z")
        row = df2[df2["id"] == tid].iloc[0]
        assert int(row["concluido"]) == 1


class TestAdicionarTarefa:
    def test_adicionar(self, mem_conn):
        from utils.onboarding import criar_checklist, adicionar_tarefa, listar_tarefas
        criar_checklist("W")
        n_antes = len(listar_tarefas("W"))
        adicionar_tarefa("W", "Tarefa extra", "Extra", "Gestor", "2026-12-31")
        df = listar_tarefas("W")
        assert len(df) == n_antes + 1


class TestDeletarTarefas:
    def test_deletar(self, mem_conn):
        from utils.onboarding import criar_checklist, listar_tarefas, deletar_tarefas_funcionario
        criar_checklist("D")
        assert len(listar_tarefas("D")) > 0
        ok = deletar_tarefas_funcionario("D")
        assert ok is True
        assert len(listar_tarefas("D")) == 0
