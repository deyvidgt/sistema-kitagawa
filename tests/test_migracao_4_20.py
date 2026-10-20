# -*- coding: utf-8 -*-
"""Migração 4.20: reside_propriedade sem o DEFAULT 'Própria' da migração 2.8."""
import sqlite3

import pytest


@pytest.fixture
def banco(monkeypatch):
    import utils.migrations as m
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE funcionarios (nome TEXT, reside_propriedade TEXT DEFAULT 'Própria')")
    c.executemany("INSERT INTO funcionarios VALUES (?, ?)",
                  [("ANA", "Própria"), ("BRUNO", "Sim"), ("CARLOS", "Não"), ("DANI", "Nao"), ("EDU", None)])
    gravadas = []
    monkeypatch.setattr(m, "obter_versao_atual", lambda conn: "4.19")
    monkeypatch.setattr(m, "_salvar_versao", lambda conn, v: gravadas.append(v))
    m.migrar_para_4_20(c)
    assert gravadas == ["4.20"]
    return c


def _reside(c, nome):
    return c.execute("SELECT reside_propriedade FROM funcionarios WHERE nome = ?", (nome,)).fetchone()[0]


def test_propria_e_nao_sem_acento_viram_nao(banco):
    assert _reside(banco, "ANA") == "Não"
    assert _reside(banco, "DANI") == "Não"


def test_sim_nao_e_vazio_ficam_como_estao(banco):
    assert _reside(banco, "BRUNO") == "Sim"
    assert _reside(banco, "CARLOS") == "Não"
    assert _reside(banco, "EDU") is None


def test_insercao_sem_o_campo_fica_nao(banco):
    # importação/recrutamento inserem sem reside_propriedade: o DEFAULT antigo dava 'Própria'
    banco.execute("INSERT INTO funcionarios (nome) VALUES ('NOVO')")
    assert _reside(banco, "NOVO") == "Não"


def test_insercao_com_sim_nao_e_alterada(banco):
    banco.execute("INSERT INTO funcionarios VALUES ('MORA', 'Sim')")
    assert _reside(banco, "MORA") == "Sim"
