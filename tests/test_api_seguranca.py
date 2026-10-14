# -*- coding: utf-8 -*-
"""API REST (api/main.py): sem chave configurada ela recusa tudo; a antiga chave pública
não vale; nomes de funcionários e batidas do app exigem chave; a página do QR escapa o nome."""
import sqlite3
from contextlib import contextmanager

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def api(monkeypatch):
    import api.main as m
    mem = sqlite3.connect(":memory:", check_same_thread=False)
    mem.executescript("""
        CREATE TABLE funcionarios (nome TEXT, cargo TEXT, funcao TEXT, equipe TEXT, status TEXT,
                                   data_admissao TEXT, salario_base REAL);
        INSERT INTO funcionarios VALUES ('ANA LIMA', 'Op', 'Op', 'A', 'Ativo', '2023-01-01', 2500);
        CREATE TABLE registros_app (id TEXT PRIMARY KEY, nome TEXT, tipo TEXT, timestamp TEXT,
            propriedade TEXT, servico TEXT, maquina TEXT, frente TEXT, horimetro TEXT);
    """)

    @contextmanager
    def _conn():
        yield mem

    monkeypatch.setattr(m, "get_connection", _conn)
    yield m, TestClient(m.app, raise_server_exceptions=False)
    mem.close()


def test_sem_chave_configurada_recusa_tudo(api, monkeypatch):
    _, c = api
    monkeypatch.delenv("KITAGAWA_API_KEY", raising=False)
    assert c.get("/funcionarios", headers={"X-API-Key": "kitagawa-dev-key"}).status_code == 503
    assert c.get("/ping").status_code == 200  # /ping continua aberto (o QR usa para achar a API)


def test_chave_publica_antiga_nao_vale(api, monkeypatch):
    _, c = api
    monkeypatch.setenv("KITAGAWA_API_KEY", "kitagawa-dev-key")
    assert c.get("/funcionarios", headers={"X-API-Key": "kitagawa-dev-key"}).status_code == 503


def test_nomes_e_batidas_do_app_exigem_chave(api, monkeypatch):
    _, c = api
    monkeypatch.setenv("KITAGAWA_API_KEY", "segredo-forte")
    assert c.get("/funcionarios/ativos").status_code == 401
    batida = {"id": "x1", "nome": "ANA LIMA", "tipo": "entrada", "timestamp": "2026-10-14T07:00:00"}
    assert c.post("/ponto", json=batida).status_code == 401
    ok = {"X-API-Key": "segredo-forte"}
    assert c.get("/funcionarios/ativos", headers=ok).json()["funcionarios"] == ["ANA LIMA"]
    assert c.post("/ponto", json=batida, headers=ok).json() == {"ok": True, "id": "x1"}
    assert c.get("/funcionarios", headers={"X-API-Key": "errada"}).status_code == 401


def test_pagina_do_qr_escapa_o_nome(api, monkeypatch):
    _, c = api
    import utils.qrponto as q
    monkeypatch.setattr(q, "validar_e_consumir", lambda t: {"nome": "<script>alert(1)</script>", "tipo": "entrada"})
    monkeypatch.setattr(q, "registrar_batida", lambda nome, tipo: (True, ""))
    html = c.get("/qr", params={"token": "t", "tipo": "entrada"}).text
    assert "<script>alert" not in html and "&lt;Script&gt;" in html
