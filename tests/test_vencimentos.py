"""Painel único de vencimentos + aviso semanal no WhatsApp."""
import sqlite3
from contextlib import contextmanager
from datetime import date

import pytest

from utils import vencimentos as v

HOJE = date(2026, 10, 14)  # quarta-feira


@pytest.fixture
def banco(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE epis (id INTEGER PRIMARY KEY, nome TEXT, ca_numero TEXT, ca_validade TEXT, ativo INTEGER);
        CREATE TABLE entrega_epi (funcionario TEXT, epi_id INTEGER, data_validade TEXT, devolvido INTEGER);
        CREATE TABLE documentos_funcionario (nome_func TEXT, tipo_doc TEXT, arquivo_nome TEXT, validade TEXT);
        INSERT INTO epis VALUES (1, 'Respirador PFF2', '12345', '2026-10-01', 1);
        INSERT INTO epis VALUES (2, 'Bota', '999', '2030-01-01', 1);
        INSERT INTO entrega_epi VALUES ('ANA', 1, '2026-10-20', 0);
        INSERT INTO entrega_epi VALUES ('BRUNO', 1, '2026-10-20', 1);  -- devolvido: fora
        INSERT INTO documentos_funcionario VALUES ('CARLOS', 'Certificado', 'cert.pdf', '2026-11-30');
        INSERT INTO documentos_funcionario VALUES ('CARLOS', 'Outro', 'x.pdf', '2027-06-01');
    """)

    @contextmanager
    def _conn():
        yield conn

    monkeypatch.setattr(v, "get_connection", _conn)
    import utils.atestados as at, utils.cursos_nr as nr, utils.cnh as cnh, utils.dashboard_alertas as da
    monkeypatch.setattr(at, "relatorio_asos_vencimento", lambda: [
        {"funcionario": "DIEGO", "funcao": "Tratorista", "proximo_aso": "2026-10-10",
         "dias_restantes": -4, "status": "VENCIDO"},
        {"funcionario": "ELIS", "funcao": "Rural", "proximo_aso": "2027-08-01",
         "dias_restantes": 291, "status": "OK"},
        {"funcionario": "FABIO", "funcao": "Rural", "proximo_aso": None,
         "dias_restantes": None, "status": "SEM_ASO"},
    ])
    monkeypatch.setattr(nr, "alertas_cursos_nr", lambda dias_alerta, dias_critico: [
        {"funcionario": "GABI", "nr_codigo": "NR-31", "nr_nome": "Máquinas",
         "vencimento": "2026-10-24", "dias": 10},
    ])
    monkeypatch.setattr(cnh, "alertas_cnh_vencimento", lambda: [
        {"funcionario": "HUGO", "categoria": "D", "validade": "2026-12-30", "dias_restantes": 77},
    ])
    monkeypatch.setattr(da, "alertas_experiencia_vencendo", lambda dias: [
        {"nome": "IVO", "dias_restantes": 5, "data_fim": date(2026, 10, 19)},
    ])
    return conn


def test_junta_todas_as_fontes_no_mesmo_formato(banco):
    dados = v.listar_vencimentos(janela=60, hoje=HOJE)
    assert dados["falhas"] == []
    assert dados["sem_aso"] == 1
    por_tipo = {(i["tipo"], i["funcionario"]) for i in dados["itens"]}
    assert por_tipo == {("ASO", "DIEGO"), ("NR", "GABI"), ("Experiência", "IVO"),
                        ("EPI", "ANA"), ("CA do EPI", "—"), ("Documento", "CARLOS")}
    # CNH vence em 77 dias, fora da janela de 60
    for i in dados["itens"]:
        assert set(i) == {"tipo", "funcionario", "descricao", "vencimento", "dias", "nivel"}


def test_ordena_vencidos_primeiro_e_classifica(banco):
    itens = v.listar_vencimentos(janela=90, hoje=HOJE)["itens"]
    assert [i["dias"] for i in itens] == sorted(i["dias"] for i in itens)
    nivel = {i["funcionario"]: i["nivel"] for i in itens}
    assert nivel["DIEGO"] == "vencido"
    assert nivel["IVO"] == "critico"      # 5 dias
    assert nivel["HUGO"] == "atencao"     # 77 dias
    assert nivel["—"] == "vencido"        # CA vencido em 01/10


def test_fonte_com_erro_vira_aviso_e_nao_derruba_o_resto(banco, monkeypatch):
    import utils.cnh as cnh
    monkeypatch.setattr(cnh, "alertas_cnh_vencimento", lambda: 1 / 0)
    dados = v.listar_vencimentos(janela=90, hoje=HOJE)
    assert dados["falhas"] == ["CNH"]
    assert any(i["tipo"] == "NR" for i in dados["itens"])


def test_resumo_whatsapp(banco):
    texto = v.montar_resumo(v.listar_vencimentos(janela=60, hoje=HOJE), HOJE)
    assert "14/10/2026" in texto
    assert "DIEGO" in texto and "venceu há 4d" in texto
    assert "1 funcionário(s) sem ASO" in texto


def test_resumo_vazio():
    assert "Nada vencido" in v.montar_resumo({"itens": [], "sem_aso": 0, "falhas": []}, HOJE)


@pytest.fixture
def cfg(monkeypatch):
    valores = {}
    monkeypatch.setattr(v, "_cfg_get", lambda k, p="": valores.get(k, p))
    monkeypatch.setattr(v, "_cfg_set", lambda k, val: valores.__setitem__(k, val) or True)
    return valores


def test_envio_semanal_so_quando_ligado_no_dia_e_uma_vez(cfg):
    assert not v.envio_semanal_devido(HOJE)                      # desligado
    cfg.update({v.CHAVE_ATIVO: "1", v.CHAVE_DIA_SEMANA: "4"})   # sexta
    assert not v.envio_semanal_devido(HOJE)                      # quarta < sexta
    cfg[v.CHAVE_DIA_SEMANA] = "0"                                # segunda
    assert v.envio_semanal_devido(HOJE)                          # já passou da segunda
    cfg[v.CHAVE_ULTIMA_SEMANA] = v.semana_iso(HOJE)
    assert not v.envio_semanal_devido(HOJE)                      # já enviado nesta semana


def test_verificar_e_enviar_marca_a_semana(cfg, banco, monkeypatch):
    enviados = []
    monkeypatch.setattr(v, "enviar_resumo", lambda tel, txt: enviados.append((tel, txt)) or {"ok": True})
    cfg.update({v.CHAVE_ATIVO: "1", v.CHAVE_DIA_SEMANA: "0", v.CHAVE_TEL_GESTOR: "44999990000"})
    assert v.verificar_e_enviar_semanal(HOJE) is True
    assert enviados[0][0] == "44999990000" and "Vencimentos" in enviados[0][1]
    assert v.verificar_e_enviar_semanal(HOJE) is False           # segunda chamada na semana
    assert len(enviados) == 1


def test_modo_demo_nao_envia(monkeypatch):
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    assert v.enviar_resumo("44999990000", "x")["ok"] is False


def test_tela_abre_e_mostra_os_itens(monkeypatch):
    from tests.test_modulos_estoque import _streamlit_real
    _streamlit_real(monkeypatch)
    from streamlit.testing.v1 import AppTest

    itens = [v._item("ASO", "DIEGO", "ASO periódico", "2026-10-10", HOJE),
             v._item("NR", "GABI", "NR-31 — Máquinas", "2026-10-24", HOJE)]
    monkeypatch.setattr(v, "listar_vencimentos",
                        lambda janela=60, hoje=None: {"itens": itens, "sem_aso": 2, "falhas": ["CNH"]})
    monkeypatch.setattr(v, "_cfg_get", lambda k, p="": {v.CHAVE_TEL_GESTOR: "44999990000"}.get(k, p))

    at = AppTest.from_string("from utils.vencimentos import aba_vencimentos\naba_vencimentos()\n",
                             default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("CNH" in w.value for w in at.warning)            # fonte que falhou é avisada
    assert [m.value for m in at.metric][:2] == ["1", "1"]       # 1 vencido, 1 crítico
    assert at.dataframe[0].value["Funcionário"].tolist() == ["DIEGO", "GABI"]
    link = at.get("link_button")[0].proto.url
    assert link.startswith("https://wa.me/5544999990000?text=")
