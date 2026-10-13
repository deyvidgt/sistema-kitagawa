# -*- coding: utf-8 -*-
"""CNH do RH no Abastecimento: situacao_cnh (RH) e a ponte sincronia_rh do módulo."""
import sqlite3
from contextlib import contextmanager
from datetime import date

import pytest


@pytest.fixture
def rh(monkeypatch):
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE cnh_funcionarios (id INTEGER PRIMARY KEY, nome_funcionario TEXT, validade TEXT);
        INSERT INTO cnh_funcionarios (nome_funcionario, validade) VALUES
            ('José Antônio', '2027-03-10'), ('MARIA', '2026-10-20'), ('PEDRO', '2026-01-01'), ('SEM DATA', '');
    """)

    @contextmanager
    def _fake():
        yield c

    import utils.pessoas_rh as m
    monkeypatch.setattr(m, "get_connection", _fake)
    m._validades_cnh.clear()
    yield m
    m._validades_cnh.clear()
    c.close()


def test_situacao_cnh(rh):
    hoje = date(2026, 10, 13)
    assert rh.situacao_cnh("JOSE ANTONIO", hoje) == ("ok", "2027-03-10")  # sem acento/maiúscula
    assert rh.situacao_cnh("Maria", hoje) == ("vence", "2026-10-20")
    assert rh.situacao_cnh("PEDRO", hoje) == ("vencido", "2026-01-01")
    assert rh.situacao_cnh("SEM DATA", hoje) == ("sem", None)
    assert rh.situacao_cnh("NINGUEM", hoje) == ("sem", None)


def test_ponte_do_modulo(monkeypatch):
    from modulos.abastecimento import sincronia_rh as s
    monkeypatch.setattr(s, "fonte_pessoas", None)
    monkeypatch.setattr(s, "fonte_cnh", None)
    assert s.funcionarios_ativos() == [] and s.texto_cnh("X") == "— sem CNH no RH"
    monkeypatch.setattr(s, "fonte_pessoas", lambda: {"ativos": ["ANA"], "demitidos": []})
    monkeypatch.setattr(s, "fonte_cnh", lambda n: ("vencido", "2026-01-01"))
    assert s.funcionarios_ativos() == ["ANA"]
    assert s.texto_cnh("ANA") == "🔴 vencida em 01/01/2026"

    def _quebra(n):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(s, "fonte_cnh", _quebra)
    assert s.situacao_cnh("ANA") == ("sem", None)
