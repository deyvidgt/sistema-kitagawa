# -*- coding: utf-8 -*-
"""Portal: Meu dia, ponto do dia, assinar pelo celular, holerite comparado, ouvir, modo fácil,
aviso pelo WhatsApp e pedido de adiantamento/vale."""
import sqlite3
import types
from contextlib import contextmanager
from datetime import date

import pytest

import utils.portal_recursos as pr

HOJE = date(2026, 10, 21)  # quarta


@pytest.fixture
def dia(monkeypatch):
    escala = {HOJE: "Trabalho", date(2026, 10, 20): "Trabalho"}
    batidas = {HOJE: {"entrada": "07:02", "almoco_ida": "", "almoco_retorno": "", "saida": ""},
               date(2026, 10, 20): {"entrada": "07:00", "almoco_ida": "11:00", "almoco_retorno": "13:00",
                                    "saida": ""}}
    monkeypatch.setattr(pr, "_status_escala", lambda nome, d: escala.get(d, ""))
    monkeypatch.setattr(pr, "_batidas", lambda nome, d: batidas.get(d, {c: "" for c in pr._ROTULO_BATIDA}))
    monkeypatch.setattr(pr, "_cadastro", lambda nome: {"horario_trabalho": "07:00 às 16:00", "telefone": "(34) 99999-0000"})
    monkeypatch.setattr(pr, "pendentes_assinatura", lambda nome: [{"id": 1}])

    import pandas as pd

    def _consulta(sql, params):
        if "agenda_exames" in sql:
            return pd.DataFrame([{"tipo_exame": "Periódico", "data_prevista": "2026-10-25"}])
        if "cursos_nr" in sql:
            return pd.DataFrame([{"nr_codigo": "NR-31", "data_vencimento": "2026-10-01"},
                                 {"nr_codigo": "NR-06", "data_vencimento": "2027-05-01"}])
        return pd.DataFrame(columns=["epi", "data_validade"])
    monkeypatch.setattr(pr, "_consulta", _consulta)
    return batidas


def test_meu_dia_junta_escala_ponto_assinatura_e_vencimentos(dia):
    d = pr.dados_meu_dia("MARIA", HOJE)
    assert d["status"] == "Trabalho" and d["horario"] == "07:00 às 16:00"
    assert d["batidas"]["entrada"] == "07:02"
    assert d["faltando_ontem"] == ["saída"]           # ontem bateu, mas sem a saída
    assert d["para_assinar"] == 1
    assert d["alertas"] == ["Exame Periódico: 🟡 vence em 4 dias", "Curso NR-31: 🔴 vencido há 20 dias"]
    txt = pr.texto_meu_dia(d)
    assert txt.startswith("Hoje é quarta, 21/10: trabalho, horário 07:00 às 16:00.")
    assert "Seu ponto hoje: entrada 07:02." in txt and "Ontem ficou faltando: saída." in txt
    assert "1 documento para assinar" in txt and "🔴" not in txt  # o leitor de voz não lê emoji


def test_folga_e_dia_sem_batida_ontem_nao_avisam(dia, monkeypatch):
    monkeypatch.setattr(pr, "_status_escala", lambda nome, d: "Folga")
    d = pr.dados_meu_dia("MARIA", HOJE)
    assert d["faltando_ontem"] == []
    assert "horário" not in pr.texto_meu_dia(d) and "Nenhuma batida" not in pr.texto_meu_dia(d)
    dia[date(2026, 10, 20)] = {c: "" for c in pr._ROTULO_BATIDA}   # ontem sem nenhuma batida (falta)
    monkeypatch.setattr(pr, "_status_escala", lambda nome, d: "Trabalho")
    assert pr.dados_meu_dia("MARIA", HOJE)["faltando_ontem"] == []


def test_meu_dia_desenha(dia):
    from streamlit.testing.v1 import AppTest

    def _app():
        from datetime import date as _d
        import utils.portal_recursos as _pr
        _pr.meu_dia("MARIA", _d(2026, 10, 21))
    at = AppTest.from_function(_app, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    txt = " ".join(m.value for m in at.markdown)
    assert "Meu dia" in txt and "07:02" in txt and "documento para assinar" in txt
    assert any("Ajuste de ponto" in w.value for w in at.warning)


# ─── assinar pelo celular ───────────────────────────────────────────────────

@pytest.fixture
def assinaturas(monkeypatch):
    import utils.assinaturas as a
    estado = {"status": "pendente", "concluir": {"ok": True}}
    monkeypatch.setattr(a, "listar", lambda status=None, funcionario=None: [
        {"id": 7, "titulo": "Ficha de EPI", "status": estado["status"], "funcionario": "MARIA"}])
    chamadas = []

    def _concluir(doc_id, pdf, usuario=""):
        chamadas.append((doc_id, usuario))
        return estado["concluir"]
    monkeypatch.setattr(a, "concluir", _concluir)
    return types.SimpleNamespace(estado=estado, chamadas=chamadas)


def test_assinatura_conferida_e_concluida(assinaturas):
    assert pr.receber_assinatura("MARIA", {"doc_id": 7}, [("a.pdf", b"%PDF-1.7 ...")], "e1", None) == \
        "Ficha de EPI assinado"
    assert assinaturas.chamadas == [(7, "Portal do Colaborador")]


def test_assinatura_recusada_com_o_motivo(assinaturas):
    assinaturas.estado["concluir"] = {"ok": False, "erro": "Há pendências na conferência.",
                                      "conferencia": {"problemas": ["O CPF do certificado não é o do funcionário."]}}
    with pytest.raises(ValueError, match="CPF do certificado"):
        pr.receber_assinatura("MARIA", {"doc_id": 7}, [("a.pdf", b"%PDF")], "e1", None)
    with pytest.raises(ValueError, match="não uma foto"):
        pr.receber_assinatura("MARIA", {"doc_id": 7}, [("a.jpg", b"\xff\xd8")], "e1", None)
    with pytest.raises(ValueError, match="não encontrado"):
        pr.receber_assinatura("MARIA", {"doc_id": 99}, [("a.pdf", b"%PDF")], "e1", None)


def test_assinatura_repetida_ou_cancelada(assinaturas):
    assinaturas.estado["status"] = "assinado"   # a confirmação se perdeu e o celular mandou de novo
    assert pr.receber_assinatura("MARIA", {"doc_id": 7}, [("a.pdf", b"%PDF")], "e1", None).endswith("assinado")
    assert assinaturas.chamadas == []
    assinaturas.estado["status"] = "cancelado"
    with pytest.raises(ValueError, match="cancelou"):
        pr.receber_assinatura("MARIA", {"doc_id": 7}, [("a.pdf", b"%PDF")], "e1", None)


def test_instrucoes_de_assinatura_citam_o_portal():
    from utils.assinaturas import instrucoes_funcionario
    assert "Portal do Colaborador" in instrucoes_funcionario("MARIA SILVA", "Ficha de EPI")


# ─── holerite comparado ─────────────────────────────────────────────────────

def test_holerite_mostra_so_o_que_mudou():
    ant = {"total_horas_extras": 4, "total_extras": 80.0, "salario_bruto": 2000.0, "descontos": 50.0}
    atu = {"total_horas_extras": 10.5, "total_extras": 210.0, "salario_bruto": 2130.0, "descontos": 50.0}
    linhas = pr.comparar_holerites(atu, ant)
    assert [l[0] for l in linhas] == ["Horas extras", "Valor das horas extras", "Total bruto (antes dos descontos)"]
    assert linhas[0] == ("Horas extras", "4 h", "10,5 h", "+ 6,5 h")
    assert linhas[2][3] == "+ R$ 130,00"
    assert pr.comparar_holerites(ant, ant) == []


# ─── ouvir ──────────────────────────────────────────────────────────────────

def test_ouvir_escapa_o_texto(monkeypatch):
    capturado = []
    monkeypatch.setattr(pr.st, "iframe", lambda html, **k: capturado.append((html, k)))
    pr.botao_ouvir('Reunião "amanhã" </script><script>alert(1)</script>', "x")
    html, k = capturado[0]
    assert "</script><script>alert" not in html          # não fecha o script
    assert "speechSynthesis" in html and "'pt-BR'" in html and k["height"] == 48


# ─── modo fácil por colaborador ─────────────────────────────────────────────

def test_modo_facil_do_portal_separado_do_rh(monkeypatch):
    import utils.ui_estilo as ue
    import utils.db_config as dbc
    banco = {}
    monkeypatch.setattr(ue, "st", types.SimpleNamespace(session_state={"usuario_logado": "admin"}))
    monkeypatch.setattr(dbc, "get_configuracao", lambda chave, padrao=None: banco.get(chave, padrao))
    monkeypatch.setattr(dbc, "set_configuracao", lambda chave, valor: banco.__setitem__(chave, valor) or True)
    assert ue.definir_modo_facil(True, "portal:MARIA") is True
    assert banco == {"modo_facil:portal:maria": "1"}
    ue.st.session_state.pop("_modo_facil")
    assert ue.modo_facil_ativo("portal:MARIA") is True
    assert ue.modo_facil_ativo() is False                 # o RH logado no mesmo navegador não muda


# ─── aviso pelo WhatsApp ────────────────────────────────────────────────────

def test_link_e_texto_do_whatsapp(monkeypatch):
    assert pr.link_whatsapp("(34) 99999-0000", "oi").startswith("https://wa.me/5534999990000?text=oi")
    assert pr.link_whatsapp("", "oi") == "https://wa.me/?text=oi"
    monkeypatch.setattr(pr, "url_portal", lambda nome: "https://x/?portal=T")
    t = pr.texto_resposta("MARIA SILVA", "Atestado", "aprovado", "Lançado")
    assert t.startswith("Olá, Maria! Seu pedido de atestado foi APROVADO")
    assert "Observação do RH: Lançado" in t and "https://x/?portal=T" in t
    assert "não foi aprovado" in pr.texto_resposta("MARIA", "Vale", "rejeitado")


@pytest.fixture
def banco(monkeypatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.executescript("""
        CREATE TABLE solicitacoes_aprovacao (id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL,
            funcionario TEXT NOT NULL, gestor TEXT, status TEXT NOT NULL DEFAULT 'pendente',
            dados_json TEXT DEFAULT '{}', observacao TEXT DEFAULT '',
            criado_em TEXT NOT NULL DEFAULT (datetime('now','localtime')), resolvido_em TEXT);
    """)

    @contextmanager
    def _fake():
        yield conn
        conn.commit()
    import utils.aprovacao as ap
    monkeypatch.setattr(ap, "get_connection", _fake)
    monkeypatch.setattr(ap, "_audit", None)
    monkeypatch.setattr("utils.webhooks.disparar", lambda *a, **k: 0)
    monkeypatch.setattr(ap.st, "session_state", {})
    yield conn


def test_aprovar_ou_recusar_oferece_aviso_no_whatsapp(banco):
    import utils.aprovacao as ap
    sid = ap.criar_solicitacao("atestado", "MARIA", {})
    assert ap.resolver_solicitacao(sid, "rejeitado", "Ilegível")
    assert ap.st.session_state["_aviso_wa"] == {"funcionario": "MARIA", "tipo": "🩺 Atestado",
                                                "status": "rejeitado", "observacao": "Ilegível"}


# ─── adiantamento / vale ────────────────────────────────────────────────────

def test_aprovar_adiantamento_lanca_em_vales(banco, monkeypatch):
    import utils.aprovacao as ap
    import utils.vales as v
    lancados = []
    monkeypatch.setattr(v, "folha_fechada", lambda func, comp: comp == f"{date.today():%Y-%m}")
    monkeypatch.setattr(v, "lancar_vale", lambda *a, **k: lancados.append((a, k)) or 1)
    sid = ap.criar_solicitacao("adiantamento", "MARIA", {"valor": 300.0, "motivo": "remédio",
                                                         "tipo_vale": "vale"})
    assert ap.aprovar_e_aplicar(sid, "adiantamento", "MARIA", {"valor": 300.0, "motivo": "remédio",
                                                                "tipo_vale": "vale"}) == ""
    (args, kw), = lancados
    assert args[0] == "MARIA" and args[1] == 300.0
    assert args[3] != f"{date.today():%Y-%m}"                # folha do mês fechada → mês seguinte
    assert kw["tipo"] == "vale" and "remédio" in kw["descricao"]
    assert "Vales" in ap.efeito_da_aprovacao("adiantamento", {})
    from utils.portal_colaborador import _resumo_solicitacao
    assert _resumo_solicitacao("adiantamento", {"valor": 1250.5}) == "R$ 1.250,50"
