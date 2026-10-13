# -*- coding: utf-8 -*-
"""Férias: editar/excluir (com a escala junto) e aviso/recibo em PDF."""
import sqlite3
from contextlib import contextmanager
from datetime import date

import pytest


@pytest.fixture
def conn(monkeypatch):
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE ferias (id INTEGER PRIMARY KEY AUTOINCREMENT, nome_funcionario TEXT,
            data_inicio TEXT, data_fim TEXT, observacao TEXT, periodo_numero INTEGER, ciclo_inicio TEXT);
        CREATE TABLE escala (id INTEGER PRIMARY KEY, nome TEXT, data TEXT, status TEXT, UNIQUE(nome, data));
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, funcao TEXT, cpf TEXT,
            salario_base REAL, data_admissao TEXT, dependentes_salario_familia INTEGER, status TEXT);
        INSERT INTO funcionarios (nome, funcao, salario_base, data_admissao, dependentes_salario_familia, status)
            VALUES ('ANA', 'TRATORISTA', 3000, '2023-03-10', 0, 'ATIVO'), ('BIA', 'AUXILIAR', 0, '2024-01-02', 0, 'ATIVO');
        INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES
            ('ANA', '2026-11-02', '2026-11-04'), ('ANA', '2026-12-10', '2026-12-20');
        INSERT INTO escala (nome, data, status) VALUES
            ('ANA', '2026-11-02', 'Férias'), ('ANA', '2026-11-03', 'Férias'), ('ANA', '2026-11-04', 'Férias'),
            ('ANA', '2026-11-05', 'Trabalho');
    """)

    @contextmanager
    def _fake():
        yield c

    import abas.ferias as f
    import utils.documentos_rh as d
    monkeypatch.setattr(f, "get_connection", _fake)
    monkeypatch.setattr(f, "_audit", None)
    monkeypatch.setattr(f, "_invalidar_ferias", lambda: None)
    monkeypatch.setattr(d, "get_connection", _fake)
    monkeypatch.setattr(d, "_dados_empresa",
                        lambda: {"nome": "KITAGAWA AGRO", "cnpj": "12.345.678/0001-90", "endereco": "Rod. X, Passos"})
    yield c
    c.close()


def _escala(c):
    return dict(c.execute("SELECT data, status FROM escala WHERE nome='ANA' ORDER BY data").fetchall())


def test_excluir_tira_da_escala_so_os_dias_de_ferias(conn):
    from abas.ferias import excluir_ferias
    excluir_ferias(1)
    assert conn.execute("SELECT COUNT(*) FROM ferias").fetchone()[0] == 1
    assert _escala(conn) == {"2026-11-05": "Trabalho"}


def test_editar_move_a_escala(conn):
    from abas.ferias import editar_ferias
    editar_ferias(1, date(2026, 11, 3), date(2026, 11, 6), "ajustada")
    assert conn.execute("SELECT data_inicio, data_fim, observacao FROM ferias WHERE id=1").fetchone() == \
        ("2026-11-03", "2026-11-06", "ajustada")
    assert _escala(conn) == {"2026-11-03": "Férias", "2026-11-04": "Férias",
                             "2026-11-05": "Férias", "2026-11-06": "Férias"}


def test_editar_recusa_conflito_e_datas_invertidas(conn):
    from abas.ferias import editar_ferias
    with pytest.raises(ValueError, match="Conflita"):
        editar_ferias(1, date(2026, 12, 1), date(2026, 12, 12))
    with pytest.raises(ValueError, match="antes do início"):
        editar_ferias(1, date(2026, 11, 5), date(2026, 11, 1))
    assert conn.execute("SELECT data_inicio FROM ferias WHERE id=1").fetchone()[0] == "2026-11-02"


def test_periodo_aquisitivo():
    from utils.documentos_rh import periodo_aquisitivo
    assert periodo_aquisitivo(date(2023, 3, 10), date(2026, 11, 2)) == (date(2025, 3, 10), date(2026, 3, 9))
    assert periodo_aquisitivo(date(2026, 3, 10), date(2026, 11, 2)) is None  # antes de 1 ano
    assert periodo_aquisitivo(None, date(2026, 11, 2), "2024-05-01") == (date(2024, 5, 1), date(2025, 4, 30))


def test_valores_ferias():
    from utils.documentos_rh import valores_ferias
    v = valores_ferias(3000, 30)
    assert (v["ferias"], v["terco"], v["bruto"]) == (3000.0, 1000.0, 4000.0)
    assert v["inss"] > 0
    assert v["liquido"] == round(v["bruto"] - v["inss"] - v["irrf"], 2)


def test_aviso_e_recibo_geram_pdf(conn):
    from utils.documentos_rh import aviso_ferias, recibo_ferias
    assert aviso_ferias("ANA", "2026-11-02", "2026-11-04", hoje=date(2026, 10, 1))[:4] == b"%PDF"
    assert recibo_ferias("ANA", "2026-11-02", "2026-11-04", hoje=date(2026, 10, 30))[:4] == b"%PDF"
    assert recibo_ferias("BIA", "2026-11-02", "2026-11-04") is None  # sem salário no cadastro
