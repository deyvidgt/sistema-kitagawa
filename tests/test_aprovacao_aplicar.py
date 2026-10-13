# -*- coding: utf-8 -*-
"""Aprovar férias / abono / troca de escala grava o efeito (tabela ferias e escala)."""
import json
import sqlite3
import sys
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


class _Conn(sqlite3.Connection):
    eventos: list


@pytest.fixture
def conn(monkeypatch):
    c = _Conn(":memory:")
    c.executescript("""
        CREATE TABLE solicitacoes_aprovacao (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, funcionario TEXT NOT NULL,
            gestor TEXT, status TEXT NOT NULL DEFAULT 'pendente', dados_json TEXT DEFAULT '{}',
            observacao TEXT DEFAULT '', criado_em TEXT, resolvido_em TEXT);
        CREATE TABLE ferias (id INTEGER PRIMARY KEY AUTOINCREMENT, nome_funcionario TEXT,
            data_inicio TEXT, data_fim TEXT, observacao TEXT, periodo_numero INTEGER, ciclo_inicio TEXT);
        CREATE TABLE escala (id INTEGER PRIMARY KEY, nome TEXT, data TEXT, status TEXT, UNIQUE(nome, data));
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT);
        INSERT INTO funcionarios (nome) VALUES ('Ana'), ('Bruno');
    """)

    @contextmanager
    def _fake():
        yield c

    import aprovacao as m
    monkeypatch.setattr(m, "get_connection", _fake)
    monkeypatch.setattr(m, "_audit", None)
    monkeypatch.setattr(m, "_invalidar", lambda *a: None)
    eventos = []
    monkeypatch.setattr("utils.webhooks.disparar", lambda ev, p: eventos.append((ev, p)) or 1)
    c.eventos = eventos
    yield c
    c.close()


def _pedido(m, tipo, dados):
    return m.criar_solicitacao(tipo, "Ana", dados)


def _status(c, id_):
    return c.execute("SELECT status FROM solicitacoes_aprovacao WHERE id=?", (id_,)).fetchone()[0]


def _escala(c, nome):
    return dict(c.execute("SELECT data, status FROM escala WHERE nome=? ORDER BY data", (nome,)).fetchall())


class TestFerias:
    def test_aprovar_grava_ferias_e_escala(self, conn):
        import aprovacao as m
        id_ = _pedido(m, "ferias", {"inicio": "2026-11-02", "fim": "2026-11-04", "dias": 3})
        assert m.aprovar_e_aplicar(id_, "ferias", "Ana", {"inicio": "2026-11-02", "fim": "2026-11-04"}) == ""
        assert conn.execute("SELECT data_inicio, data_fim FROM ferias").fetchall() == [("2026-11-02", "2026-11-04")]
        assert _escala(conn, "Ana") == {"2026-11-02": "Férias", "2026-11-03": "Férias", "2026-11-04": "Férias"}
        assert _status(conn, id_) == "aprovado"
        assert conn.eventos == [("solicitacao.aprovada", {"id": id_, "tipo": "ferias", "funcionario": "Ana",
                                                         "dados": {"inicio": "2026-11-02", "fim": "2026-11-04", "dias": 3}})]

    def test_pedido_do_portal_usa_data_inicio(self, conn):
        import aprovacao as m
        dados = {"data_inicio": "2026-12-01", "data_fim": "2026-12-02", "origem": "portal_colaborador"}
        id_ = _pedido(m, "ferias", dados)
        assert m.aprovar_e_aplicar(id_, "ferias", "Ana", dados) == ""
        assert conn.execute("SELECT COUNT(*) FROM ferias").fetchone()[0] == 1

    def test_conflito_nao_aprova(self, conn):
        import aprovacao as m
        conn.execute("INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES ('Ana','2026-11-01','2026-11-10')")
        id_ = _pedido(m, "ferias", {})
        erro = m.aprovar_e_aplicar(id_, "ferias", "Ana", {"inicio": "2026-11-05", "fim": "2026-11-06"})
        assert "Conflita" in erro
        assert _status(conn, id_) == "pendente"
        assert conn.execute("SELECT COUNT(*) FROM ferias").fetchone()[0] == 1

    def test_fim_antes_do_inicio(self, conn):
        import aprovacao as m
        id_ = _pedido(m, "ferias", {})
        assert m.aprovar_e_aplicar(id_, "ferias", "Ana", {"inicio": "2026-11-05", "fim": "2026-11-01"})
        assert _status(conn, id_) == "pendente"


class TestAbono:
    def test_dia_vira_dispensa(self, conn):
        import aprovacao as m
        conn.execute("INSERT INTO escala (nome, data, status) VALUES ('Ana', '2026-10-05', 'Falta')")
        id_ = _pedido(m, "abono_falta", {})
        assert m.aprovar_e_aplicar(id_, "abono_falta", "Ana", {"data": "2026-10-05", "motivo": "x"}) == ""
        assert _escala(conn, "Ana") == {"2026-10-05": "Dispensa"}

    def test_periodo_do_portal(self, conn):
        import aprovacao as m
        id_ = _pedido(m, "abono_falta", {})
        assert m.aprovar_e_aplicar(id_, "abono_falta", "Ana",
                                   {"data_inicio": "2026-10-05", "data_fim": "2026-10-06"}) == ""
        assert _escala(conn, "Ana") == {"2026-10-05": "Dispensa", "2026-10-06": "Dispensa"}


class TestTrocaEscala:
    def test_troca_com_substituto(self, conn):
        import aprovacao as m
        dados = {"data_original": "2026-10-10", "data_nova": "2026-10-11", "substituto": "bruno"}
        id_ = _pedido(m, "troca_escala", dados)
        assert m.aprovar_e_aplicar(id_, "troca_escala", "Ana", dados) == ""
        assert _escala(conn, "Ana") == {"2026-10-10": "Folga", "2026-10-11": "Trabalho"}
        assert _escala(conn, "Bruno") == {"2026-10-10": "Trabalho"}

    def test_substituto_desconhecido_e_ignorado(self, conn):
        import aprovacao as m
        dados = {"data_original": "2026-10-10", "data_nova": "2026-10-11", "substituto": "Fulano"}
        id_ = _pedido(m, "troca_escala", dados)
        assert m.aprovar_e_aplicar(id_, "troca_escala", "Ana", dados) == ""
        assert _escala(conn, "Fulano") == {}

    def test_datas_iguais(self, conn):
        import aprovacao as m
        dados = {"data_original": "2026-10-10", "data_nova": "2026-10-10"}
        id_ = _pedido(m, "troca_escala", dados)
        assert m.aprovar_e_aplicar(id_, "troca_escala", "Ana", dados)
        assert _status(conn, id_) == "pendente"


class TestHoraExtra:
    def test_so_aprova_sem_gravar(self, conn):
        import aprovacao as m
        id_ = _pedido(m, "hora_extra", {"data": "2026-10-10", "horas": 2})
        assert m.aprovar_e_aplicar(id_, "hora_extra", "Ana", {"data": "2026-10-10", "horas": 2}) == ""
        assert _status(conn, id_) == "aprovado"
        assert conn.execute("SELECT COUNT(*) FROM escala").fetchone()[0] == 0

    def test_efeito_explica_autorizacao(self):
        import aprovacao as m
        assert "autorização" in m.efeito_da_aprovacao("hora_extra", {})
        assert m.efeito_da_aprovacao("documento", {}) == ""
