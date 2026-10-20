# -*- coding: utf-8 -*-
"""Aviso prévio (trabalhado/indenizado, pedido de demissão), descontos, contratos a prazo,
IRRF da rescisão, documento de aviso prévio e rescisões registradas."""
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta

import pytest

ADM = date(2018, 3, 1)       # 8 anos completos em 20/10/2026 → aviso de 54 dias
DEM = date(2026, 10, 20)


def _r(tipo="sem_justa_causa", **kw):
    from utils.calculos_trabalhistas import calcular_rescisao
    args = dict(salario_base=3000.0, admissao=ADM, demissao=DEM, tipo_demissao=tipo,
                fgts_acumulado=10000.0, periodos_gozados=8)
    args.update(kw)
    return calcular_rescisao(**args)


def _texto_pdf(pdf: bytes) -> str:
    fitz = pytest.importorskip("fitz")
    with fitz.open(stream=pdf, filetype="pdf") as d:
        return " ".join(" ".join(p.get_text().split()) for p in d)


# ── IRRF ─────────────────────────────────────────────────────────────────────

def test_aviso_indenizado_nao_entra_no_irrf():
    """Lei 7.713/88, art. 6º, V: aviso prévio indenizado é isento."""
    r = _r(salario_base=12000.0)
    assert r["aviso_valor"] == pytest.approx(12000 / 30 * 54, abs=0.01)
    base = r["irrf_rescisao_detalhes"]["base_calculo"]
    assert base <= r["saldo_salario"] + 0.01  # só o saldo, sem os R$ 21.600 do aviso


# ── Aviso prévio ─────────────────────────────────────────────────────────────

def test_sem_justa_causa_indenizado_projeta_todos_os_dias():
    r = _r()
    assert r["aviso_modo"] == "indenizado"
    assert r["data_projetada"] == DEM + timedelta(days=54)


def test_aviso_trabalhado_indeniza_e_projeta_so_o_acrescimo():
    r = _r(aviso_modo="trabalhado")
    assert r["aviso_valor"] == pytest.approx(3000 / 30 * 24, abs=0.01)  # 24 dias da Lei 12.506
    assert r["data_projetada"] == DEM + timedelta(days=24)
    assert any("acréscimo de 24 dias" in d["verba"] for d in r["detalhes"])
    assert r["multa_fgts"] == pytest.approx(4000.0)


def test_pedido_de_demissao_nao_cumprido_desconta_30_dias():
    cumprido = _r("pedido_demissao")
    nao = _r("pedido_demissao", aviso_modo="nao_cumprido")
    dispensado = _r("pedido_demissao", aviso_modo="dispensado")
    assert cumprido["aviso_modo"] == "cumprido" and cumprido["descontos"] == []
    assert dispensado["descontos"] == []
    assert nao["descontos"] == [{"desconto": "Aviso prévio não cumprido — CLT art. 487, §2º", "valor": 3000.0}]
    assert nao["total_liquido"] == pytest.approx(cumprido["total_liquido"] - 3000.0, abs=0.01)
    assert cumprido["aviso_valor"] == 0 and cumprido["data_projetada"] == DEM


def test_modo_de_aviso_que_nao_cabe_no_tipo_levanta_erro():
    with pytest.raises(ValueError, match="Aviso prévio"):
        _r("pedido_demissao", aviso_modo="indenizado")


@pytest.mark.parametrize("tipo,kw,esperado", [
    ("sem_justa_causa", {}, "Indenizado - 54 dias"),
    ("sem_justa_causa", {"aviso_modo": "trabalhado"}, "Trabalhado - 30 dias + 24 dias indenizados"),
    ("acordo", {}, "Indenizado pela metade - 27 de 54 dias"),
    ("pedido_demissao", {}, "Cumprido pelo empregado - 30 dias"),
    ("pedido_demissao", {"aviso_modo": "nao_cumprido"}, "Não cumprido - 30 dias descontados"),
    ("pedido_demissao", {"aviso_modo": "dispensado"}, "Dispensado pelo empregador"),
    ("justa_causa", {}, "Não se aplica"),
    ("termino_contrato", {}, "Não se aplica"),
])
def test_descricao_do_aviso(tipo, kw, esperado):
    from utils.calculos_trabalhistas import descricao_aviso
    assert descricao_aviso(_r(tipo, **kw)) == esperado


# ── Descontos, FGTS e prazo ──────────────────────────────────────────────────

def test_adiantamento_do_13_e_vales_saem_do_liquido():
    base = _r()
    r = _r(adiantamento_13=1200.0, outros_descontos=250.0)
    assert r["total_descontos"] == 1450.0
    assert r["total_liquido"] == pytest.approx(base["total_liquido"] - 1450.0, abs=0.01)
    with pytest.raises(ValueError, match="negativos"):
        _r(outros_descontos=-1)


def test_fgts_do_mes_sobre_saldo_13_e_aviso_e_prazo_de_10_dias():
    r = _r()
    base = r["saldo_salario"] + r["decimo_terceiro_prop"] + r["aviso_valor"]
    assert r["fgts_mes"] == pytest.approx(base * 0.08, abs=0.01)
    assert r["prazo_pagamento"] == date(2026, 10, 30)


# ── Contratos a prazo ────────────────────────────────────────────────────────

def test_termino_de_contrato_sem_aviso_nem_multa_e_safra_opcional():
    adm = date(2026, 5, 1)   # 5 meses e 20 dias → 6/12 (fração > 14 dias)
    r = _r("termino_contrato", admissao=adm)
    assert r["aviso_valor"] == 0 and r["multa_fgts"] == 0 and r["indenizacao_safra"] == 0
    safra = _r("termino_contrato", admissao=adm, indenizacao_safra=True)
    assert safra["indenizacao_safra"] == pytest.approx(3000 / 12 * 6, abs=0.01)
    assert safra["total_liquido"] == pytest.approx(r["total_liquido"] + 1500.0, abs=0.01)


def test_rescisao_antecipada_pelo_empregador_e_pelo_empregado():
    fim = DEM + timedelta(days=60)
    emp = _r("antecipada_empregador", admissao=date(2026, 9, 1), data_fim_contrato=fim)
    assert emp["indenizacao_479"] == pytest.approx(3000 / 30 * 60 / 2, abs=0.01)
    assert emp["multa_fgts"] == pytest.approx(4000.0)
    func = _r("antecipada_empregado", admissao=date(2026, 9, 1), data_fim_contrato=fim)
    assert func["descontos"][0]["valor"] == pytest.approx(3000.0)
    assert func["multa_fgts"] == 0
    with pytest.raises(ValueError, match="término previsto"):
        _r("antecipada_empregador", admissao=date(2026, 9, 1))


# ── TRCT ─────────────────────────────────────────────────────────────────────

@pytest.fixture
def docs(monkeypatch):
    import utils.documentos_rh as d
    import utils.trct as t
    empresa = {"nome": "KITAGAWA AGRO", "cnpj": "12.345.678/0001-90", "endereco": "Rod. X, Passos"}
    monkeypatch.setattr(d, "_dados_empresa", lambda: empresa)
    monkeypatch.setattr(t, "_dados_empresa", lambda: empresa)
    monkeypatch.setattr(d, "_dados_funcionario", lambda nome: {
        "nome": nome, "cpf": "52998224725", "funcao": "TRATORISTA", "data_admissao": "2018-03-01"})
    monkeypatch.setattr(t, "_dados_funcionario", d._dados_funcionario)
    import utils.aviso_previo as a
    monkeypatch.setattr(a, "_dados_funcionario", d._dados_funcionario)
    monkeypatch.setattr(a, "_dados_empresa", lambda: empresa)


def test_trct_com_aviso_certo_descontos_e_prazo(docs):
    from utils.trct import gerar_trct
    jc = _texto_pdf(gerar_trct("ANA", _r("justa_causa")))
    assert "Aviso prévio: Não se aplica" in jc and "Aviso prévio: Trabalhado" not in jc
    pd_ = _texto_pdf(gerar_trct("ANA", _r("pedido_demissao", aviso_modo="nao_cumprido", outros_descontos=200)))
    assert "Não cumprido - 30 dias descontados" in pd_
    assert "Aviso prévio não cumprido" in pd_ and "Vales e adiantamentos do mês" in pd_
    assert "até 30/10/2026" in pd_


# ── Documento de aviso prévio ────────────────────────────────────────────────

def test_aviso_comeca_no_dia_seguinte():
    from utils.aviso_previo import datas_aviso
    d = datas_aviso(date(2026, 10, 20), 24)
    assert (d["inicio"], d["fim"], d["projecao"]) == (date(2026, 10, 21), date(2026, 11, 19), date(2026, 12, 13))


def test_aviso_trabalhado_rural_com_acrescimo_indenizado(docs):
    from utils.aviso_previo import gerar_aviso_previo
    t = _texto_pdf(gerar_aviso_previo("ANA", "empregador_trabalhado", DEM))
    assert "AVISO PRÉVIO DO EMPREGADOR" in t and "TRABALHADO" in t
    assert "21/10/2026 a 19/11/2026" in t
    assert "1 (um) dia de folga por semana" in t and "5.889/73" in t
    assert "mais 24 dias de aviso" in t and "13/12/2026" in t
    assert "Testemunha 1" in t and "Ciente em" in t and "CPF 529.982.247-25" in t


def test_aviso_indenizado_e_pedido_de_demissao(docs):
    from utils.aviso_previo import gerar_aviso_previo
    ind = _texto_pdf(gerar_aviso_previo("ANA", "empregador_indenizado", DEM))
    assert "INDENIZADO" in ind and "54 dias" in ind and "13/12/2026" in ind
    ped = _texto_pdf(gerar_aviso_previo("ANA", "pedido_demissao", DEM, opcao_pedido="nao_cumprir"))
    assert "PEDIDO DE DEMISSÃO" in ped and "será descontado" in ped and "Recebido em" in ped
    with pytest.raises(ValueError):
        gerar_aviso_previo("ANA", "outra", DEM)


# ── Rescisões registradas ────────────────────────────────────────────────────

@pytest.fixture
def banco_resc(monkeypatch):
    from utils.migrations import migrar_para_4_19
    import utils.migrations as m
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE schema_version (versao TEXT, aplicada_em TEXT, descricao TEXT)")
    monkeypatch.setattr(m, "obter_versao_atual", lambda conn: "4.18")
    monkeypatch.setattr(m, "_salvar_versao", lambda conn, v: conn.execute(
        "INSERT INTO schema_version (versao) VALUES (?)", (v,)))
    migrar_para_4_19(c)
    assert c.execute("SELECT versao FROM schema_version").fetchone() == ("4.19",)

    @contextmanager
    def _fake():
        yield c
        c.commit()

    import utils.rescisoes_registro as rr
    monkeypatch.setattr(rr, "get_connection", _fake)
    yield c
    c.close()


def test_registrar_e_ler_a_rescisao_com_as_datas(banco_resc):
    import utils.rescisoes_registro as rr
    r = _r(aviso_modo="trabalhado")
    rid = rr.registrar_rescisao("ANA", r, "admin")
    df = rr.listar_rescisoes()
    assert df.iloc[0]["aviso"] == "Trabalhado - 30 dias + 24 dias indenizados"
    assert df.iloc[0]["prazo_pagamento"] == "2026-10-30"
    salvo = rr.resultado_salvo(rid)
    assert salvo["demissao"] == DEM and salvo["data_projetada"] == DEM + timedelta(days=24)
    assert salvo["total_liquido"] == r["total_liquido"]


@pytest.mark.parametrize("pago,hoje,esperado", [
    (None, date(2026, 10, 25), "🟡 Faltam 5 dia(s)"),
    (None, date(2026, 10, 30), "🟡 Vence hoje"),
    (None, date(2026, 10, 31), "🔴 Atrasada"),
    ("2026-10-29", date(2026, 11, 5), "✅ Paga no prazo"),
    ("2026-11-02", date(2026, 11, 5), "🟠 Paga com atraso"),
])
def test_situacao_do_prazo(pago, hoje, esperado):
    from utils.rescisoes_registro import situacao_prazo
    assert situacao_prazo("2026-10-30", pago, hoje).startswith(esperado)


# ── Telas ────────────────────────────────────────────────────────────────────

@pytest.fixture
def telas(monkeypatch):
    from tests.test_modulos_estoque import _streamlit_real
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    c = sqlite3.connect(":memory:", check_same_thread=False)  # AppTest roda em outra thread
    c.executescript("""
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, funcao TEXT, cpf TEXT,
            salario_base REAL, data_admissao TEXT, status TEXT);
        INSERT INTO funcionarios (nome, funcao, salario_base, data_admissao, status)
            VALUES ('ANA', 'TRATORISTA', 3000, '2018-03-01', 'ATIVO');
        CREATE TABLE ferias (nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT);
        CREATE TABLE afastamentos_inss (id INTEGER PRIMARY KEY, funcionario TEXT, tipo TEXT,
            data_inicio TEXT, data_fim TEXT, status TEXT);
        CREATE TABLE vales (id INTEGER PRIMARY KEY, funcionario TEXT, data TEXT, competencia TEXT,
            tipo TEXT, valor REAL, descricao TEXT, registrado_por TEXT);
        INSERT INTO vales (funcionario, data, competencia, tipo, valor) VALUES ('ANA', '2026-10-05', '2026-10', 'vale', 150);
        CREATE TABLE rescisoes (id INTEGER PRIMARY KEY AUTOINCREMENT, funcionario TEXT, tipo TEXT,
            data_demissao TEXT, aviso TEXT, total_bruto REAL, total_liquido REAL, prazo_pagamento TEXT,
            pago_em TEXT, observacao TEXT DEFAULT '', dados_json TEXT, registrado_por TEXT);
    """)

    @contextmanager
    def _fake():
        yield c

    import abas.rescisao as resc
    import utils.afastamentos as af
    import utils.banco_horas as bh
    import utils.desligamento as dsl
    import utils.desligamento_ui as dui
    import utils.documentos_rh as d
    import utils.download_utils as du
    import utils.rescisoes_registro as rr
    import utils.vales as v
    for mod in (resc, af, d, rr, v):
        monkeypatch.setattr(mod, "get_connection", _fake)
    for mod in (resc, dui, du, rr):
        monkeypatch.setattr(mod, "st", st_real)
    monkeypatch.setattr(bh, "obter_saldo", lambda nome: 0.0)
    monkeypatch.setattr(dui, "listar_nomes_funcionarios_ativos", lambda: ["ANA"])
    import pandas as pd
    monkeypatch.setattr(dsl, "pendencias", lambda nome: {"epi": pd.DataFrame()})
    monkeypatch.setattr(dsl, "pendencias_modulos", lambda nome: {})
    yield c
    c.close()


def test_calculadora_vem_do_desligamento_e_registra(telas):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string("from abas.rescisao import aba_rescisao\naba_rescisao()\n", default_timeout=60)
    at.session_state["_rescisao_preset"] = {"nome": "ANA", "data": DEM, "tipo": "pedido_demissao"}
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.date_input(key="rescisao_demissao").value == DEM
    assert at.selectbox(key="rescisao_tipo").value.startswith("Pedido de Demissão")
    assert at.number_input(key="rescisao_vales").value == 150.0   # vales de outubro
    at.radio(key="rescisao_aviso_modo").set_value("nao_cumprido")
    at.button(key="FormSubmitter:form_rescisao-🧮 Calcular Rescisão").click().run()
    assert not at.exception, [e.value for e in at.exception]
    textos = " ".join(m.value for m in at.markdown)
    assert "Não cumprido - 30 dias descontados" in textos and "Vales e adiantamentos do mês" in textos
    at.button(key="rescisao_registrar").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert telas.execute("SELECT funcionario, aviso, prazo_pagamento FROM rescisoes").fetchall() == [
        ("ANA", "Não cumprido - 30 dias descontados", "2026-10-30")]


def test_desligamento_gera_aviso_previo_e_leva_para_a_calculadora(telas):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string("from utils.desligamento_ui import aba_desligamento\naba_desligamento()\n",
                             default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    at.selectbox(key="dsl_avp_mod").set_value("empregador_trabalhado").run()
    assert any(c.value.startswith("Cumpre de") for c in at.caption)
    assert at.radio(key="dsl_avp_red").value == "rural"   # padrão: Lei 5.889/73
    at.button(key="dsl_avp_gerar").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert "⬇️ Baixar aviso prévio (PDF)" in [b.proto.label for b in at.get("download_button")]
    at.selectbox(key="dsl_motivo").set_value("Pedido de Demissão").run()
    at.button(key="dsl_rescisao").click().run()
    preset = at.session_state["_rescisao_preset"]
    assert preset["nome"] == "ANA" and preset["tipo"] == "pedido_demissao"
