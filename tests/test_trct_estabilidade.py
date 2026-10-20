# -*- coding: utf-8 -*-
"""Rescisão: TRCT em PDF e estabilidade provisória (gestante, maternidade/adoção, acidente B91)."""
import sqlite3
from contextlib import contextmanager
from datetime import date

import pytest


@pytest.fixture
def banco(monkeypatch):
    c = sqlite3.connect(":memory:", check_same_thread=False)  # AppTest roda em outra thread
    c.executescript("""
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, funcao TEXT, cpf TEXT, pis TEXT,
            salario_base REAL, data_admissao TEXT, status TEXT);
        INSERT INTO funcionarios (nome, funcao, salario_base, data_admissao, status) VALUES
            ('ANA', 'TRATORISTA', 3000, '2023-03-10', 'ATIVO'),
            ('BRUNO', 'AUXILIAR', 2000, '2024-01-02', 'ATIVO');
        CREATE TABLE ferias (nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT);
        CREATE TABLE afastamentos_inss (id INTEGER PRIMARY KEY AUTOINCREMENT, funcionario TEXT, tipo TEXT,
            data_inicio TEXT, data_fim TEXT, status TEXT DEFAULT 'em_andamento');
    """)

    @contextmanager
    def _fake():
        yield c

    import utils.afastamentos as af
    import utils.documentos_rh as d
    import utils.trct as t
    monkeypatch.setattr(af, "get_connection", _fake)
    monkeypatch.setattr(d, "get_connection", _fake)
    empresa = {"nome": "KITAGAWA AGRO", "cnpj": "12.345.678/0001-90", "endereco": "Rod. X, Passos"}
    monkeypatch.setattr(d, "_dados_empresa", lambda: empresa)
    monkeypatch.setattr(t, "_dados_empresa", lambda: empresa)
    yield c
    c.close()


def _af(c, func, tipo, ini, fim="", status="em_andamento"):
    c.execute("INSERT INTO afastamentos_inss (funcionario, tipo, data_inicio, data_fim, status) "
              "VALUES (?, ?, ?, ?, ?)", (func, tipo, ini, fim, status))


# ── Estabilidade ─────────────────────────────────────────────────────────────

def test_gestante_estavel_ate_5_meses_apos_o_parto_previsto(banco):
    from utils.afastamentos import TIPO_GESTACAO, estabilidades
    _af(banco, "ANA", TIPO_GESTACAO, "2026-05-01", "2026-12-20")
    [e] = estabilidades(date(2026, 10, 20), "ANA")
    assert e["ate"] == date(2027, 5, 20) and "Gestante" in e["motivo"]
    assert estabilidades(date(2027, 5, 21), "ANA") == []  # acabou
    assert estabilidades(date(2026, 4, 30), "ANA") == []  # antes da confirmação


def test_maternidade_e_adocao_5_meses_do_inicio(banco):
    from utils.afastamentos import estabilidades
    _af(banco, "ANA", "Licença Maternidade (B71)", "2026-08-10", "2026-12-07")
    _af(banco, "BRUNO", "Licença Adoção", "2026-09-01", "2026-12-29")
    itens = {i["funcionario"]: i["ate"] for i in estabilidades(date(2026, 10, 20))}
    assert itens == {"ANA": date(2027, 1, 10), "BRUNO": date(2027, 2, 1)}


def test_acidente_b91_afastado_e_12_meses_apos_alta(banco):
    from utils.afastamentos import estabilidades
    _af(banco, "ANA", "Auxílio-Doença por Acidente de Trabalho (B91)", "2026-09-01")
    _af(banco, "BRUNO", "Auxílio-Doença por Acidente de Trabalho (B91)", "2025-01-10", "2025-12-31", "encerrado")
    itens = {i["funcionario"]: i["ate"] for i in estabilidades(date(2026, 10, 20))}
    assert itens == {"ANA": None, "BRUNO": date(2026, 12, 31)}


def test_ignora_indeferido_e_tipos_sem_estabilidade(banco):
    from utils.afastamentos import estabilidades
    _af(banco, "ANA", "Licença Maternidade (B71)", "2026-08-10", "2026-12-07", "indeferido")
    _af(banco, "ANA", "Auxílio-Doença (B31)", "2026-10-01", "2026-10-30")
    _af(banco, "ANA", "Licença Paternidade", "2026-10-01", "2026-10-05")
    assert estabilidades(date(2026, 10, 20)) == []


# ── TRCT ─────────────────────────────────────────────────────────────────────

def _resultado(**kw):
    from utils.calculos_trabalhistas import calcular_rescisao
    args = dict(salario_base=3000, admissao=date(2023, 3, 10), demissao=date(2026, 10, 20),
                tipo_demissao="sem_justa_causa", fgts_acumulado=8000, periodos_gozados=0, saldo_banco_horas=12)
    args.update(kw)
    return calcular_rescisao(**args)


def test_trct_numa_pagina_com_fgts_fora_do_liquido(banco, monkeypatch):
    import utils.trct as t
    textos = []
    original = t.KitagawaPDF.cell

    def _cell(self, *a, **k):
        textos.append(str(k.get("text", k.get("txt", a[2] if len(a) > 2 else ""))))
        return original(self, *a, **k)

    monkeypatch.setattr(t.KitagawaPDF, "cell", _cell)
    r = _resultado()
    pdf = t.gerar_trct("ANA", r)
    assert pdf.startswith(b"%PDF") and b"/Count 1" in pdf  # a pior rescisão (9 verbas) cabe numa página
    assert "Saldo de Salário" in textos and "R$ 3.000,00" in textos
    assert not any(x.startswith(("FGTS do mês", "Multa FGTS")) for x in textos)  # vão na nota, não nas verbas
    assert any("R$" in x and x.replace("R$", "").strip().replace(".", "").replace(",", "").isdigit()
               for x in textos)
    liquido = f"R$ {r['total_liquido']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    assert liquido in textos


def test_trct_sem_cadastro_sai_so_com_o_nome(banco):
    from utils.trct import gerar_trct
    assert gerar_trct("FULANO FORA DO CADASTRO", _resultado(tipo_demissao="pedido_demissao")).startswith(b"%PDF")


# ── Tela ─────────────────────────────────────────────────────────────────────

@pytest.fixture
def tela(banco, monkeypatch):
    from tests.test_modulos_estoque import _streamlit_real
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    import abas.rescisao as resc
    import utils.banco_horas as bh

    @contextmanager
    def _fake():
        yield banco

    monkeypatch.setattr(resc, "st", st_real)
    monkeypatch.setattr(resc, "get_connection", _fake)
    monkeypatch.setattr(bh, "obter_saldo", lambda nome: 0.0)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string("from abas.rescisao import aba_rescisao\naba_rescisao()\n", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_tela_avisa_estabilidade_e_gera_trct(tela, banco):
    from utils.afastamentos import TIPO_GESTACAO
    _af(banco, "ANA", TIPO_GESTACAO, "2026-05-01", "2026-12-20")
    at = tela
    at.selectbox(key="rescisao_func").set_value("ANA")
    at.date_input(key="rescisao_demissao").set_value(date(2026, 10, 20))
    at.button(key="FormSubmitter:form_rescisao-🧮 Calcular Rescisão").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("estabilidade provisória" in e.value for e in at.error)
    assert "⬇️ Gerar TRCT para assinatura (PDF)" in [b.proto.label for b in at.get("download_button")]


def test_tela_sem_estabilidade_nao_avisa(tela):
    at = tela
    at.selectbox(key="rescisao_func").set_value("BRUNO")
    at.button(key="FormSubmitter:form_rescisao-🧮 Calcular Rescisão").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error
    assert "⬇️ Gerar TRCT para assinatura (PDF)" in [b.proto.label for b in at.get("download_button")]


def test_pagamentos_e_trabalhistas_gera_o_mesmo_trct(banco, monkeypatch):
    """A aba Rescisão de Pagamentos e Trabalhistas usa o TRCT de utils/trct.py (um documento só)."""
    from tests.test_modulos_estoque import _streamlit_real
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    import abas.tab_rescisao as tr
    import abas.rescisao as resc  # campos_aviso_e_descontos vem de lá
    import utils.trct as t
    monkeypatch.setattr(tr, "st", st_real)
    monkeypatch.setattr(resc, "st", st_real)
    gerados = []
    original = t.gerar_trct
    monkeypatch.setattr(tr, "gerar_trct", lambda nome, res: gerados.append(nome) or original(nome, res))
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(
        "import pandas as pd\nfrom abas.tab_rescisao import render\n"
        "render(pd.DataFrame([{'nome': 'ANA', 'funcao': 'TRATORISTA', 'salario_base': 3000.0,"
        " 'data_admissao': '2023-03-10', 'data_demissao': ''}]))\n", default_timeout=60)
    at.run()
    at.button(key="btn_pdf_res").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert gerados == ["ANA"]
    assert "⬇️ Baixar TRCT" in [b.proto.label for b in at.get("download_button")]
