# -*- coding: utf-8 -*-
"""Férias: venda de 1/3 (abono pecuniário, CLT art. 143) e férias coletivas (art. 139)."""
import sqlite3
from contextlib import contextmanager
from datetime import date

import pytest


@pytest.fixture
def conn(monkeypatch):
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE ferias (id INTEGER PRIMARY KEY AUTOINCREMENT, nome_funcionario TEXT,
            data_inicio TEXT, data_fim TEXT, observacao TEXT, periodo_numero INTEGER, ciclo_inicio TEXT,
            abono_dias INTEGER NOT NULL DEFAULT 0, coletiva INTEGER NOT NULL DEFAULT 0,
            UNIQUE(nome_funcionario, data_inicio));
        CREATE TABLE escala (id INTEGER PRIMARY KEY, nome TEXT, data TEXT, status TEXT, UNIQUE(nome, data));
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, funcao TEXT, cpf TEXT,
            salario_base REAL, data_admissao TEXT, dependentes_salario_familia INTEGER, status TEXT);
        INSERT INTO funcionarios (nome, funcao, salario_base, data_admissao, dependentes_salario_familia, status)
            VALUES ('ANA', 'TRATORISTA', 3000, '2023-03-10', 0, 'ATIVO');
        INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES ('BIA', '2026-12-05', '2026-12-20');
        INSERT INTO escala (nome, data, status) VALUES ('ANA', '2026-12-01', 'Trabalho');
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


# ── Abono pecuniário ─────────────────────────────────────────────────────────

def test_abono_entra_no_liquido_sem_inss_nem_irrf():
    from utils.documentos_rh import valores_ferias
    sem = valores_ferias(3000, 20)
    com = valores_ferias(3000, 20, abono_dias=10)
    assert com["abono"] == 1000.0
    assert com["terco_abono"] == 333.33
    # descontos só sobre férias + 1/3 (CLT art. 144: abono não integra a remuneração)
    assert (com["inss"], com["irrf"], com["bruto"]) == (sem["inss"], sem["irrf"], sem["bruto"])
    assert com["liquido"] == round(sem["liquido"] + 1000 + 333.33, 2)
    assert sem["abono"] == 0 and sem["terco_abono"] == 0


def test_aviso_e_recibo_com_dias_vendidos(conn):
    from utils.documentos_rh import aviso_ferias, recibo_ferias
    aviso = aviso_ferias("ANA", "2026-11-02", "2026-11-21", abono_dias=10)
    recibo = recibo_ferias("ANA", "2026-11-02", "2026-11-21", abono_dias=10)
    assert aviso.startswith(b"%PDF") and recibo.startswith(b"%PDF")
    # recibo com abono tem mais linhas que o sem abono
    assert len(recibo) > len(recibo_ferias("ANA", "2026-11-02", "2026-11-21"))


# ── Férias coletivas ─────────────────────────────────────────────────────────

def test_coletivas_gravam_todos_e_preenchem_a_escala(conn):
    from abas.ferias import lancar_ferias_coletivas
    gravados, pulados = lancar_ferias_coletivas(["ANA", "CAIO"], date(2026, 12, 1), date(2026, 12, 10),
                                                "Entressafra")
    assert gravados == ["ANA", "CAIO"] and pulados == {}
    rows = conn.execute("SELECT nome_funcionario, observacao, coletiva FROM ferias "
                        "WHERE coletiva = 1 ORDER BY nome_funcionario").fetchall()
    assert rows == [("ANA", "Férias coletivas | Entressafra", 1), ("CAIO", "Férias coletivas | Entressafra", 1)]
    escala_ana = conn.execute("SELECT COUNT(*) FROM escala WHERE nome='ANA' AND status='Férias'").fetchone()[0]
    assert escala_ana == 10  # inclusive o dia 01/12, que era 'Trabalho'


def test_coletivas_pulam_quem_ja_tem_ferias_no_periodo(conn):
    from abas.ferias import lancar_ferias_coletivas
    gravados, pulados = lancar_ferias_coletivas(["ANA", "BIA"], date(2026, 12, 1), date(2026, 12, 10))
    assert gravados == ["ANA"]
    assert "2026-12-05" in pulados["BIA"]
    assert conn.execute("SELECT COUNT(*) FROM ferias WHERE nome_funcionario='BIA'").fetchone()[0] == 1


def test_coletivas_no_maximo_dois_periodos_por_ano(conn):
    from abas.ferias import lancar_ferias_coletivas
    lancar_ferias_coletivas(["ANA"], date(2026, 1, 5), date(2026, 1, 14))
    lancar_ferias_coletivas(["ANA"], date(2026, 6, 1), date(2026, 6, 10))
    gravados, pulados = lancar_ferias_coletivas(["ANA"], date(2026, 12, 1), date(2026, 12, 10))
    assert gravados == [] and "2 férias coletivas em 2026" in pulados["ANA"]
    # no ano seguinte pode de novo
    assert lancar_ferias_coletivas(["ANA"], date(2027, 1, 4), date(2027, 1, 13))[0] == ["ANA"]


def test_coletivas_recusam_periodo_invalido(conn):
    from abas.ferias import lancar_ferias_coletivas
    with pytest.raises(ValueError, match="10 dias"):
        lancar_ferias_coletivas(["ANA"], date(2026, 12, 1), date(2026, 12, 9))
    with pytest.raises(ValueError, match="antes do início"):
        lancar_ferias_coletivas(["ANA"], date(2026, 12, 10), date(2026, 12, 1))
    assert conn.execute("SELECT COUNT(*) FROM ferias WHERE coletiva = 1").fetchone()[0] == 0


# ── Migração 4.18 ────────────────────────────────────────────────────────────

def test_migracao_4_18_cria_colunas_uma_vez():
    from utils.migrations import migrar_para_4_18
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE schema_version (versao TEXT PRIMARY KEY, data_aplicacao TIMESTAMP);
        INSERT INTO schema_version (versao) VALUES ('4.17');
        CREATE TABLE ferias (id INTEGER PRIMARY KEY, nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT);
        INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES ('ANA', '2026-01-01', '2026-01-30');
    """)
    migrar_para_4_18(c)
    migrar_para_4_18(c)  # idempotente
    cols = [r[1] for r in c.execute("PRAGMA table_info(ferias)").fetchall()]
    assert "abono_dias" in cols and "coletiva" in cols
    assert c.execute("SELECT abono_dias, coletiva FROM ferias").fetchone() == (0, 0)
    assert c.execute("SELECT 1 FROM schema_version WHERE versao='4.18'").fetchone()


# ── Termo de venda (requerimento de abono pecuniário) ────────────────────────

def test_termo_de_venda_gera_pdf_com_e_sem_salario(conn):
    from utils.documentos_rh import termo_abono_pecuniario
    com_salario = termo_abono_pecuniario("ANA", "2026-11-02", "2026-11-21", 10)
    sem_cadastro = termo_abono_pecuniario("ZE", "2026-11-02", "2026-11-21", 10)  # não está em funcionarios
    assert com_salario.startswith(b"%PDF") and sem_cadastro.startswith(b"%PDF")
    assert len(com_salario) > len(sem_cadastro)  # com salário traz o parágrafo do valor estimado


# ── Tela (AppTest) ───────────────────────────────────────────────────────────

@pytest.fixture
def tela(monkeypatch):
    from tests.test_modulos_estoque import _streamlit_real
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    c = sqlite3.connect(":memory:", check_same_thread=False)  # AppTest roda em outra thread
    c.executescript("""
        CREATE TABLE ferias (id INTEGER PRIMARY KEY AUTOINCREMENT, nome_funcionario TEXT,
            data_inicio TEXT, data_fim TEXT, observacao TEXT DEFAULT '', periodo_numero INTEGER,
            ciclo_inicio TEXT DEFAULT '', abono_dias INTEGER NOT NULL DEFAULT 0,
            coletiva INTEGER NOT NULL DEFAULT 0, UNIQUE(nome_funcionario, data_inicio));
        CREATE TABLE escala (id INTEGER PRIMARY KEY, nome TEXT, data TEXT, status TEXT, UNIQUE(nome, data));
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, funcao TEXT, cpf TEXT, equipe TEXT,
            salario_base REAL, data_admissao TEXT, dependentes_salario_familia INTEGER, status TEXT);
        INSERT INTO funcionarios (nome, funcao, equipe, salario_base, data_admissao, dependentes_salario_familia, status)
            VALUES ('ANA', 'TRATORISTA', 'A', 3000, '2023-03-10', 0, 'ATIVO'),
                   ('CAIO', 'AUXILIAR', 'B', 2000, '2024-02-01', 0, 'ATIVO');
        INSERT INTO ferias (nome_funcionario, data_inicio, data_fim, abono_dias)
            VALUES ('ANA', '2026-11-02', '2026-11-21', 10);
    """)

    @contextmanager
    def _fake():
        yield c

    import abas.ferias as f
    import utils.documentos_rh as d
    import utils.alertas_whatsapp as aw
    monkeypatch.setattr(f, "st", st_real)
    monkeypatch.setattr(f, "get_connection", _fake)
    monkeypatch.setattr(f, "_audit", None)
    monkeypatch.setattr(f, "_invalidar_ferias", lambda: None)
    monkeypatch.setattr(d, "get_connection", _fake)
    monkeypatch.setattr(d, "_dados_empresa",
                        lambda: {"nome": "KITAGAWA AGRO", "cnpj": "12.345.678/0001-90", "endereco": "Rod. X, Passos"})
    monkeypatch.setattr(aw, "painel_alertas_ferias_whatsapp", lambda: None)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string("from abas.ferias import aba_ferias\naba_ferias()\n", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    yield at, c
    c.close()


def test_tela_mostra_termo_de_venda_nos_documentos(tela):
    at, _ = tela
    assert any("+ 10 vendidos" in m.value for m in at.markdown)
    at.button(key="ferias_docs_1").click().run()
    assert not at.exception, [e.value for e in at.exception]
    rotulos = [b.proto.label for b in at.get("download_button")]
    assert "⬇️ Termo de venda de férias (PDF)" in rotulos


def test_tela_lanca_ferias_coletivas_da_equipe(tela):
    at, c = tela
    at.selectbox(key="ferias_col_equipe").set_value("B").run()
    assert at.multiselect(key="ferias_col_nomes_B").value == ["CAIO"]
    at.date_input(key="ferias_col_ini").set_value(date(2026, 12, 1))
    at.date_input(key="ferias_col_fim").set_value(date(2026, 12, 10))
    at.button(key="ferias_col_gravar").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert c.execute("SELECT nome_funcionario FROM ferias WHERE coletiva = 1").fetchall() == [("CAIO",)]
    assert any("1 funcionário" in s.value for s in at.success)


# ── Comunicado de férias coletivas (4 testemunhas) ───────────────────────────

def test_periodos_coletivas_agrupam_por_periodo(conn):
    from abas.ferias import lancar_ferias_coletivas, periodos_ferias_coletivas
    lancar_ferias_coletivas(["CAIO", "ANA"], date(2026, 12, 1), date(2026, 12, 10), "Entressafra")
    lancar_ferias_coletivas(["ANA"], date(2026, 6, 1), date(2026, 6, 10))
    assert periodos_ferias_coletivas() == [
        {"inicio": "2026-12-01", "fim": "2026-12-10", "nomes": ["ANA", "CAIO"], "observacao": "Entressafra"},
        {"inicio": "2026-06-01", "fim": "2026-06-10", "nomes": ["ANA"], "observacao": ""},
    ]


def test_comunicado_tem_quatro_testemunhas_e_quebra_pagina(conn, monkeypatch):
    import utils.documentos_rh as d
    assert d.TESTEMUNHAS_COLETIVAS >= 4
    textos = []
    original = d.KitagawaPDF.cell

    def _cell(self, *a, **k):
        texto = k.get("text", k.get("txt", a[2] if len(a) > 2 else ""))
        textos.append(str(texto))
        return original(self, *a, **k)

    monkeypatch.setattr(d.KitagawaPDF, "cell", _cell)
    pdf = d.comunicado_ferias_coletivas([f"FUNC {i}" for i in range(30)], "2026-12-01", "2026-12-20")
    assert pdf.startswith(b"%PDF")
    assert [t for t in textos if t.startswith("Testemunha ")] == [f"Testemunha {n}" for n in range(1, 5)]
    assert b"/Count 2" in pdf  # 30 nomes não cabem numa página


def test_tela_gera_comunicado_das_coletivas(tela):
    at, c = tela
    c.execute("INSERT INTO ferias (nome_funcionario, data_inicio, data_fim, observacao, coletiva) "
              "VALUES ('CAIO', '2026-12-01', '2026-12-10', 'Férias coletivas', 1)")
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    rotulos = [b.proto.label for b in at.get("download_button")]
    assert "⬇️ Gerar comunicado de férias coletivas (PDF)" in rotulos
