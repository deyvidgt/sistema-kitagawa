# -*- coding: utf-8 -*-
"""Módulos de 2026-10: migração 4.15, vales na folha, recrutamento, desligamento e e-mail."""
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace

import pytest


@pytest.fixture
def banco(monkeypatch):
    """Banco em memória já migrado até a 4.15 (cursor imitando o libsql: não iterável)."""
    from utils.migrations import migrar_para_4_15
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE schema_version (versao TEXT PRIMARY KEY, data_aplicacao TIMESTAMP);
        INSERT INTO schema_version (versao) VALUES ('4.14');
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT, funcao TEXT, equipe TEXT,
            salario_base REAL, data_admissao TEXT, data_inicio_escala TEXT, cpf TEXT, telefone TEXT,
            tipo_contrato TEXT, status TEXT, data_demissao TEXT, motivo_saida TEXT, updated_at TEXT);
        CREATE TABLE folha_mensal (id INTEGER PRIMARY KEY, funcionario TEXT, mes INTEGER, ano INTEGER, status TEXT);
        CREATE TABLE entrega_epi (id INTEGER PRIMARY KEY, funcionario TEXT, epi_id INTEGER, quantidade INTEGER,
            data_entrega TEXT, devolvido INTEGER DEFAULT 0, data_devolucao TEXT, motivo_troca TEXT);
        CREATE TABLE epis (id INTEGER PRIMARY KEY, nome TEXT, estoque INTEGER, updated_at TEXT);
        CREATE TABLE entrega_uniforme (id INTEGER PRIMARY KEY, funcionario TEXT, uniforme_id INTEGER, quantidade INTEGER,
            data_entrega TEXT, devolvido INTEGER DEFAULT 0, data_devolucao TEXT, observacao TEXT);
        CREATE TABLE catalogo_uniformes (id INTEGER PRIMARY KEY, nome TEXT, estoque INTEGER, updated_at TEXT);
        CREATE TABLE ferramentas (id INTEGER PRIMARY KEY, numero TEXT, tipo TEXT, marca TEXT, status TEXT,
            condicao TEXT, funcionario_atual TEXT);
        INSERT INTO funcionarios (nome, funcao, salario_base, data_admissao, status) VALUES
            ('ANA', 'TRATORISTA', 3000, '2024-01-10', 'Ativo'), ('BIA', 'AUXILIAR', 2000, '2025-02-01', 'Ativo');
    """)

    class _Cur:
        def __init__(self, cur):
            self._c = cur
            self.description = cur.description
            self.lastrowid = cur.lastrowid
            self.rowcount = cur.rowcount

        def fetchone(self):
            return self._c.fetchone()

        def fetchall(self):
            return self._c.fetchall()

    class _Conn:
        def execute(self, *a):
            return _Cur(c.execute(*a))

    migrar_para_4_15(_Conn())

    @contextmanager
    def _fake():
        yield c

    import utils.vales as v
    import utils.recrutamento as r
    import utils.desligamento as d
    import utils.email_envio as e
    for m in (v, r, d):
        monkeypatch.setattr(m, "get_connection", _fake)
        monkeypatch.setattr(m, "_audit", None)
    monkeypatch.setattr("utils.webhooks.disparar", lambda *a, **k: 0)
    monkeypatch.setattr("utils.cache.invalidar", lambda *a, **k: None)
    monkeypatch.setattr("utils.db.get_connection", _fake)
    monkeypatch.setattr(e, "get_configuracao", lambda k, d=None: d)
    yield c
    c.close()


def test_migracao_4_15(banco):
    tabelas = {r[0] for r in banco.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert {"recrutamento_vagas", "recrutamento_candidatos", "vales"} <= tabelas
    assert "email" in {r[1] for r in banco.execute("PRAGMA table_info(funcionarios)").fetchall()}
    assert banco.execute("SELECT 1 FROM schema_version WHERE versao='4.15'").fetchone()


# ── Vales ─────────────────────────────────────────────────────────────────────

def test_vales_somam_na_competencia_e_travam_com_folha_fechada(banco):
    from utils import vales
    vales.lancar_vale("ANA", 150, date(2026, 10, 5), "2026-10")
    vales.lancar_vale("ANA", 50, date(2026, 10, 9), "2026-10", "vale", "mercado")
    vales.lancar_vale("BIA", 80, date(2026, 10, 9), "2026-11")
    assert vales.total_vales_por_funcionario(10, 2026) == {"ANA": 200.0}
    df = vales.listar_vales("2026-10")
    assert list(df["descontado"]) == [0, 0]

    banco.execute("INSERT INTO folha_mensal (funcionario, mes, ano, status) VALUES ('ANA', 10, 2026, 'fechada')")
    assert list(vales.listar_vales("2026-10")["descontado"]) == [1, 1]
    with pytest.raises(ValueError, match="fechada"):
        vales.lancar_vale("ANA", 10, date(2026, 10, 20), "2026-10")
    with pytest.raises(ValueError, match="descontado"):
        vales.excluir_vale(int(df["id"].iloc[0]))


def test_adiantamento_em_lote_nao_repete(banco):
    from utils import vales
    assert vales.adiantamento_em_lote(40, date(2026, 10, 15), "2026-10") == 2
    assert vales.total_vales_por_funcionario(10, 2026) == {"ANA": 1200.0, "BIA": 800.0}
    assert vales.adiantamento_em_lote(40, date(2026, 10, 15), "2026-10") == 0


def test_folha_desconta_adiantamentos():
    from utils.folha_mensal import calcular_folha_funcionario
    sem = calcular_folha_funcionario(salario_base=3000)
    com = calcular_folha_funcionario(salario_base=3000, adiantamentos=1200)
    assert com["adiantamentos"] == 1200
    assert round(sem["liquido"] - com["liquido"], 2) == 1200
    assert com["inss"] == sem["inss"]  # vale não muda a base de INSS


def test_recibo_do_vale(banco, monkeypatch):
    from utils import vales
    import utils.documentos_rh as drh
    monkeypatch.setattr(drh, "_dados_empresa", lambda: {"nome": "KITAGAWA", "cnpj": "", "endereco": ""})
    vid = vales.lancar_vale("ANA", 150, date(2026, 10, 5), "2026-10")
    assert vales.recibo_vale(vid)[:4] == b"%PDF"


# ── Recrutamento ──────────────────────────────────────────────────────────────

def test_recrutamento_contrata_aprovados_em_lote(banco, monkeypatch):
    from utils import recrutamento as rec
    monkeypatch.setattr("utils.onboarding.criar_checklist", lambda nome, *a, **k: 0)
    vid = rec.criar_vaga("Colheita café", "colhedor", "campo", 3, "rural_safra", "café 26/27", 1800)
    a = rec.adicionar_candidato(vid, "joão", telefone="(35) 99999-0000")
    b = rec.adicionar_candidato(vid, "maria")
    c = rec.adicionar_candidato(vid, "pedro")
    rec.mudar_etapa(a, "aprovado")
    rec.mudar_etapa(b, "aprovado")
    rec.mudar_etapa(c, "reprovado")
    with pytest.raises(ValueError, match="não está aprovado"):
        rec.contratar(c, date(2026, 11, 3))
    ok, erros = rec.contratar_aprovados(vid, date(2026, 11, 3))
    assert sorted(ok) == ["JOÃO", "MARIA"] and erros == []
    f = banco.execute("SELECT funcao, equipe, salario_base, tipo_contrato, status, telefone FROM funcionarios "
                      "WHERE nome='JOÃO'").fetchone()
    assert f == ("COLHEDOR", "CAMPO", 1800.0, "rural_safra", "Ativo", "35999990000")
    vaga = rec.listar_vagas().iloc[0]
    assert int(vaga["contratados"]) == 2 and int(vaga["candidatos"]) == 3
    # contratado não volta de etapa nem sai da lista
    rec.mudar_etapa(a, "reprovado")
    rec.excluir_candidato(a)
    assert banco.execute("SELECT etapa FROM recrutamento_candidatos WHERE id=?", (a,)).fetchone()[0] == "contratado"


def test_recrutamento_valida(banco):
    from utils import recrutamento as rec
    with pytest.raises(ValueError):
        rec.criar_vaga("", "x")
    vid = rec.criar_vaga("Vaga", "AUX")
    with pytest.raises(ValueError, match="CPF"):
        rec.adicionar_candidato(vid, "ZÉ", cpf="111.111.111-11")
    cid = rec.adicionar_candidato(vid, "ANA")  # mesmo nome de quem já é funcionário
    rec.mudar_etapa(cid, "aprovado")
    with pytest.raises(ValueError, match="Já existe"):
        rec.contratar(cid, date(2026, 11, 3))


# ── Desligamento ──────────────────────────────────────────────────────────────

def test_desligamento_pendencias_devolucao_e_baixa(banco, monkeypatch):
    from utils import desligamento as dsl
    banco.executescript("""
        INSERT INTO epis (id, nome, estoque) VALUES (1, 'Luva', 10);
        INSERT INTO entrega_epi (funcionario, epi_id, quantidade, data_entrega) VALUES ('ANA', 1, 2, '2026-09-01');
        INSERT INTO catalogo_uniformes (id, nome, estoque) VALUES (1, 'Camisa', 5);
        INSERT INTO entrega_uniforme (funcionario, uniforme_id, quantidade, data_entrega) VALUES ('ANA', 1, 3, '2026-09-01');
        INSERT INTO ferramentas (numero, tipo, marca, status, funcionario_atual) VALUES ('F1', 'Facão', '', 'Em uso', 'ANA');
    """)
    p = dsl.pendencias("ANA")
    assert (len(p["epi"]), len(p["uniforme"]), len(p["ferramenta"])) == (1, 1, 1)
    dsl.devolver("epi", int(p["epi"]["id"].iloc[0]))
    dsl.devolver("uniforme", int(p["uniforme"]["id"].iloc[0]))
    assert banco.execute("SELECT estoque FROM epis").fetchone()[0] == 12
    assert banco.execute("SELECT estoque FROM catalogo_uniformes").fetchone()[0] == 8
    dsl.devolver("epi", int(p["epi"]["id"].iloc[0]))  # devolver de novo não repõe em dobro
    assert banco.execute("SELECT estoque FROM epis").fetchone()[0] == 12

    agendados = []
    monkeypatch.setattr("utils.agenda_exames.agendar_exame", lambda *a: agendados.append(a) or True)
    with pytest.raises(ValueError, match="antes da admissão"):
        dsl.efetivar("ANA", date(2020, 1, 1), "Pedido de Demissão")
    dsl.efetivar("ANA", date(2026, 10, 31), "Pedido de Demissão", "rh", agendar_demissional=True)
    assert banco.execute("SELECT status, data_demissao, motivo_saida FROM funcionarios WHERE nome='ANA'").fetchone() \
        == ("DEMITIDO", "2026-10-31", "Pedido de Demissão")
    assert agendados and agendados[0][1] == "demissional"
    with pytest.raises(ValueError, match="já está desligad"):
        dsl.efetivar("ANA", date(2026, 10, 31), "Outro")


# ── E-mail ────────────────────────────────────────────────────────────────────

def test_email_envia_com_anexo(banco, monkeypatch):
    import utils.email_envio as em
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    monkeypatch.setattr(em, "configuracao", lambda: {"host": "smtp.x", "porta": "587", "usuario": "rh@x.com",
                                                     "senha": "s", "remetente": "rh@x.com", "origem": "banco"})
    enviados = []

    class _SMTP:
        def __init__(self, host, porta, timeout=None):
            enviados.append((host, porta))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            pass

        def login(self, u, s):
            pass

        def send_message(self, msg):
            enviados.append(msg)

    monkeypatch.setattr(em.smtplib, "SMTP", _SMTP)
    em.enviar("ana@x.com", "Aviso", "corpo", [("a.pdf", b"%PDF-1", "application/pdf")])
    msg = enviados[1]
    assert msg["To"] == "ana@x.com" and msg["Subject"] == "Aviso"
    assert [p.get_filename() for p in msg.iter_attachments()] == ["a.pdf"]

    with pytest.raises(ValueError):
        em.enviar("nao-e-email", "x", "y")
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    with pytest.raises(RuntimeError, match="demonstração"):
        em.enviar("ana@x.com", "x", "y")


def test_email_sem_configuracao(banco, monkeypatch):
    import utils.email_envio as em
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    monkeypatch.setitem(sys.modules, "streamlit", SimpleNamespace(secrets={}))
    assert em.configurado() is False
    with pytest.raises(RuntimeError, match="não configurado"):
        em.enviar("ana@x.com", "x", "y")
    banco.execute("UPDATE funcionarios SET email='ana@x.com' WHERE nome='ANA'")
    assert em.email_do_funcionario("ANA") == "ana@x.com"
