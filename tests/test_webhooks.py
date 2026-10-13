# -*- coding: utf-8 -*-
"""utils/webhooks.py — disparo a partir das telas, cadastro e histórico (sem rede: requests falso)."""
import hashlib
import hmac
import json
import sqlite3
import sys
import threading
from contextlib import contextmanager
from types import SimpleNamespace

import pytest


@pytest.fixture
def conn(monkeypatch):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.executescript("""
        CREATE TABLE webhooks_config (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE,
            url TEXT NOT NULL, evento TEXT NOT NULL, ativo INTEGER DEFAULT 1, secret TEXT DEFAULT '',
            criado_em TEXT NOT NULL DEFAULT (datetime('now','localtime')));
        CREATE TABLE webhooks_log (id INTEGER PRIMARY KEY AUTOINCREMENT, webhook_id INTEGER,
            evento TEXT NOT NULL, payload_json TEXT DEFAULT '{}', status_code INTEGER, resposta TEXT DEFAULT '',
            criado_em TEXT NOT NULL DEFAULT (datetime('now','localtime')));
    """)
    lock = threading.Lock()

    @contextmanager
    def _fake():
        with lock:
            yield c
            c.commit()

    import utils.webhooks as m
    monkeypatch.setattr(m, "get_connection", _fake)
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    yield c
    c.close()


@pytest.fixture
def posts(monkeypatch):
    enviados = []

    def _post(url, data=None, headers=None, timeout=None):
        enviados.append({"url": url, "corpo": data.decode("utf-8"), "headers": headers})
        return SimpleNamespace(status_code=200, text="ok")

    monkeypatch.setitem(sys.modules, "requests", SimpleNamespace(post=_post))
    return enviados


def _esperar_threads():
    for t in threading.enumerate():
        if t.name.startswith("webhook-"):
            t.join(timeout=5)


def test_dispara_so_para_o_evento_certo_e_assina(conn, posts):
    from utils import webhooks as wh
    wh.cadastrar("Planilha", "https://exemplo.com/a", "funcionario.admitido", "s3gredo")
    wh.cadastrar("Outro", "https://exemplo.com/b", "funcionario.desligado")
    assert wh.disparar("funcionario.admitido", {"nome": "ANA"}) == 1
    _esperar_threads()
    assert len(posts) == 1
    p = posts[0]
    assert p["url"] == "https://exemplo.com/a"
    assert json.loads(p["corpo"]) == {"evento": "funcionario.admitido", "nome": "ANA"}
    esperado = "sha256=" + hmac.new(b"s3gredo", p["corpo"].encode(), hashlib.sha256).hexdigest()
    assert p["headers"]["X-Kitagawa-Signature"] == esperado
    log = wh.ultimos_envios()
    assert log[0]["webhook"] == "Planilha" and log[0]["status"] == 200


def test_sem_webhook_nao_envia(conn, posts):
    from utils import webhooks as wh
    assert wh.disparar("funcionario.admitido", {}) == 0
    assert posts == []


def test_modo_demo_nao_envia(conn, posts, monkeypatch):
    from utils import webhooks as wh
    wh.cadastrar("Planilha", "https://exemplo.com/a", "funcionario.admitido")
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    assert wh.disparar("funcionario.admitido", {}) == 0


def test_cadastro_valida(conn):
    from utils import webhooks as wh
    with pytest.raises(ValueError):
        wh.cadastrar("X", "ftp://exemplo.com", "funcionario.admitido")
    with pytest.raises(ValueError):
        wh.cadastrar("X", "https://exemplo.com", "evento.inventado")
    wh.cadastrar("X", "https://exemplo.com", "solicitacao.aprovada")
    wid = wh.listar()[0]["id"]
    wh.remover(wid)
    assert wh.listar() == []


def test_banco_fora_nao_quebra_quem_chama(monkeypatch):
    import utils.webhooks as m

    @contextmanager
    def _quebrado():
        raise RuntimeError("sem banco")
        yield

    monkeypatch.setattr(m, "get_connection", _quebrado)
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    assert m.disparar("funcionario.admitido", {}) == 0
