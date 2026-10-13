# -*- coding: utf-8 -*-
"""Alerta de banco de horas crítico: saldo = créditos − débitos (a tabela guarda lançamentos)."""
import sqlite3
from contextlib import contextmanager

import pytest


@pytest.fixture
def conn(monkeypatch):
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, telefone TEXT, status TEXT);
        CREATE TABLE banco_horas (id INTEGER PRIMARY KEY, nome_funcionario TEXT, data TEXT,
                                  tipo TEXT, horas REAL);
        INSERT INTO funcionarios (nome, telefone, status) VALUES
            ('Ana', '5544999990000', 'ATIVO'), ('Bia', '', 'ATIVO'), ('Caio', '', 'DEMITIDO');
        INSERT INTO banco_horas (nome_funcionario, data, tipo, horas) VALUES
            ('Ana', '2026-10-01', 'CREDITO', 50), ('Ana', '2026-10-02', 'DEBITO', 5),
            ('Bia', '2026-10-01', 'CREDITO', 10),
            ('Caio', '2026-10-01', 'CREDITO', 90);
    """)

    @contextmanager
    def _fake():
        yield c

    import utils.alertas_whatsapp as m
    monkeypatch.setattr(m, "get_connection", _fake)
    yield c
    c.close()


def test_lista_so_quem_passa_do_limite(conn):
    from utils.alertas_whatsapp import verificar_banco_horas_critico
    res = verificar_banco_horas_critico(40.0, "5544000000000")
    assert [r["nome"] for r in res] == ["Ana"]
    assert res[0]["saldo"] == 45.0
    assert "wa.me/5544999990000" in res[0]["link_wha"]


def test_saldo_negativo_tambem_alerta(conn):
    conn.execute("INSERT INTO banco_horas (nome_funcionario, data, tipo, horas) VALUES ('Bia','2026-10-03','DEBITO',60)")
    from utils.alertas_whatsapp import verificar_banco_horas_critico
    res = verificar_banco_horas_critico(40.0, "5544000000000")
    assert {r["nome"]: r["saldo"] for r in res} == {"Ana": 45.0, "Bia": -50.0}
    # sem telefone próprio, usa o do gestor
    assert "wa.me/5544000000000" in [r for r in res if r["nome"] == "Bia"][0]["link_wha"]


def test_envio_api_desligado_no_modo_demo(monkeypatch):
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    from abas.whatsapp import _enviar_via_api
    assert _enviar_via_api("5544999990000", "oi")["ok"] is False
