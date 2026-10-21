# -*- coding: utf-8 -*-
"""📷 Folha de ponto pelo Portal (utils/folha_ponto_foto.py): envio, leitura, comparação, aprovação e papel."""
import io
import json
import sqlite3
from contextlib import contextmanager

import pandas as pd
import pytest
from PIL import Image


@pytest.fixture
def banco(monkeypatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)  # o AppTest roda a tela em outra thread
    conn.executescript("""
        CREATE TABLE solicitacoes_aprovacao (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, funcionario TEXT NOT NULL,
            gestor TEXT, status TEXT NOT NULL DEFAULT 'pendente', dados_json TEXT DEFAULT '{}',
            observacao TEXT DEFAULT '', criado_em TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            resolvido_em TEXT);
        CREATE TABLE registros (id INTEGER PRIMARY KEY, nome TEXT, data TEXT, entrada TEXT,
            almoco_ida TEXT, almoco_retorno TEXT, saida TEXT);
        INSERT INTO registros (nome, data, entrada, almoco_ida, almoco_retorno, saida) VALUES
            ('MARIA', '2026-10-05', '07:00', '11:00', '13:00', '17:00'),
            ('MARIA', '2026-10-06', '07:00', '11:00', '13:00', '17:00'),
            ('MARIA', '2026-10-07', '07:00', '11:00', '13:00', '17:00'),
            ('JOAO',  '2026-10-08', '06:00', NULL, NULL, '14:00');
    """)
    from migrations import migrar_para_4_12
    migrar_para_4_12(conn)
    conn.commit()

    @contextmanager
    def _fake():
        yield conn
        conn.commit()

    import utils.aprovacao as ap
    import utils.folha_ponto_foto as fp
    monkeypatch.setattr(ap, "get_connection", _fake)
    monkeypatch.setattr(fp, "get_connection", _fake)
    monkeypatch.setattr(ap, "_audit", None)
    monkeypatch.setattr("utils.webhooks.disparar", lambda *a, **k: 0)
    yield conn
    conn.close()


def _jpg(w=1200, h=800, cor="white"):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), cor).save(buf, format="JPEG")
    return buf.getvalue()


def _pdf(paginas=1):
    from fpdf import FPDF
    pdf = FPDF()
    for _ in range(paginas):
        pdf.add_page()
    return bytes(pdf.output())


def _dados(banco, sid):
    return json.loads(banco.execute("SELECT dados_json FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()[0])


# ─── envio ──────────────────────────────────────────────────────────────────

def test_montar_pdf_junta_fotos_e_paginas_de_pdf():
    from utils import folha_ponto_foto as fp
    from abas.registro_importacao import _paginas_pdf
    pdf, n = fp.montar_pdf([("a.jpg", _jpg(3000, 2000)), ("b.pdf", _pdf(2))])
    assert n == 3 and len(_paginas_pdf(pdf)) == 3


def test_montar_pdf_limita_paginas():
    from utils import folha_ponto_foto as fp
    with pytest.raises(ValueError, match="No máximo"):
        fp.montar_pdf([("x.pdf", _pdf(fp.MAX_PAGINAS + 1))])


def test_enviar_folha_cria_pedido_com_a_folha_anexada(banco):
    from utils import folha_ponto_foto as fp
    import utils.aprovacao as ap
    sid = fp.enviar_folha("MARIA", 10, 2026, [("folha.jpg", _jpg())], gestor="CHEFE")
    row = banco.execute("SELECT tipo, funcionario, gestor, status FROM solicitacoes_aprovacao WHERE id=?",
                        (sid,)).fetchone()
    assert row == ("folha_ponto", "MARIA", "CHEFE", "pendente")
    assert _dados(banco, sid) == {"mes": 10, "ano": 2026, "paginas": 1, "folha_fisica": "aguardando",
                                  "origem": "portal_colaborador"}
    anexo = ap.obter_anexo(sid)
    assert anexo["nome_arquivo"] == "folha_ponto_10-2026.pdf" and anexo["conteudo"].startswith(b"%PDF")


# ─── leitura ────────────────────────────────────────────────────────────────

def test_ler_folha_guarda_os_horarios_lidos(banco, monkeypatch):
    from utils import folha_ponto_foto as fp
    import utils.ocr_ponto_melhorado as ocr
    chamadas = []

    def _ler(caminho, nome, mes=None, ano=None):
        chamadas.append((nome, mes, ano))
        return [{"nome": nome, "data": "2026-10-05", "entrada": "07:00", "saida": "17:00",
                 "alm_ida": "11:00", "alm_ret": "13:00"}]
    monkeypatch.setattr(ocr, "ler_horarios_folha", _ler)
    sid = fp.enviar_folha("MARIA", 10, 2026, [("folha.jpg", _jpg())])
    dados = fp.ler_folha(sid, "MARIA", _dados(banco, sid))
    assert chamadas == [("MARIA", 10, 2026)]
    assert dados["leitura"] == {"2026-10-05": {"entrada": "07:00", "almoco_ida": "11:00",
                                               "almoco_retorno": "13:00", "saida": "17:00"}}
    assert _dados(banco, sid)["leitura"] == dados["leitura"]


def test_ler_folha_sem_easyocr_avisa_e_nao_quebra(banco, monkeypatch):
    from utils import folha_ponto_foto as fp
    import utils.ocr_ponto_melhorado as ocr

    def _sem(*a, **k):
        raise ModuleNotFoundError("No module named 'easyocr'")
    monkeypatch.setattr(ocr, "ler_horarios_folha", _sem)
    sid = fp.enviar_folha("MARIA", 10, 2026, [("folha.jpg", _jpg())])
    dados = fp.ler_folha(sid, "MARIA", _dados(banco, sid))
    assert "leitura" not in dados and "não está disponível" in dados["leitura_erro"]


# ─── comparação e aprovação ─────────────────────────────────────────────────

_LEITURA = {
    "2026-10-05": {"entrada": "07:00", "almoco_ida": "11:00", "almoco_retorno": "13:00", "saida": "17:00"},
    "2026-10-06": {"entrada": "07:00", "almoco_ida": "11:00", "almoco_retorno": "13:00", "saida": "18:30"},
    "2026-10-09": {"entrada": "07:10", "almoco_ida": "", "almoco_retorno": "", "saida": "16:00"},
}


def test_comparar_classifica_cada_dia(banco):
    from utils import folha_ponto_foto as fp
    sistema = fp.registros_do_mes("maria", 10, 2026)
    assert set(sistema) == {"2026-10-05", "2026-10-06", "2026-10-07"}  # só da MARIA, nome sem caixa
    t = fp.comparar(_LEITURA, sistema, 10, 2026).set_index("data")
    assert len(t) == 31
    assert (t.loc["2026-10-05", "situacao"], t.loc["2026-10-05", "usar"]) == (fp.IGUAL, fp.SISTEMA)
    assert t.loc["2026-10-06", "situacao"] == fp.DIFERENTE and pd.isna(t.loc["2026-10-06", "usar"])
    assert (t.loc["2026-10-07", "situacao"], t.loc["2026-10-07", "usar"]) == (fp.SO_SISTEMA, fp.SISTEMA)
    assert (t.loc["2026-10-09", "situacao"], t.loc["2026-10-09", "usar"]) == (fp.SO_FOLHA, fp.FOLHA)
    assert t.loc["2026-10-06", "sistema"] == "07:00 · 11:00 · 13:00 · 17:00"
    assert t.loc["2026-10-06", "saida"] == "18:30"
    assert t.loc["2026-10-05", "dia"] == "05/10 seg"


def _preparar(banco, monkeypatch):
    from utils import folha_ponto_foto as fp
    lancados = []
    monkeypatch.setattr(fp, "aplicar_ajuste_ponto", lambda nome, d: lancados.append((nome, d["data"], d["horarios"])))
    sid = fp.enviar_folha("MARIA", 10, 2026, [("folha.jpg", _jpg())])
    sistema = fp.registros_do_mes("MARIA", 10, 2026)
    return fp, sid, sistema, fp.comparar(_LEITURA, sistema, 10, 2026), lancados


def test_dia_diferente_exige_decisao_do_rh(banco, monkeypatch):
    fp, sid, sistema, tabela, lancados = _preparar(banco, monkeypatch)
    ok, problemas, n = fp.aprovar_folha(sid, "MARIA", tabela, sistema)
    assert not ok and n == 0 and lancados == []
    assert problemas == ["06/10 ter: escolha Folha ou Sistema"]
    assert banco.execute("SELECT status FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()[0] == "pendente"


def test_aprovar_lanca_so_os_dias_da_folha_que_mudam(banco, monkeypatch):
    fp, sid, sistema, tabela, lancados = _preparar(banco, monkeypatch)
    tabela.loc[tabela["data"] == "2026-10-06", "usar"] = fp.FOLHA
    ok, problemas, n = fp.aprovar_folha(sid, "MARIA", tabela, sistema)
    assert ok and problemas == [] and n == 2
    assert [(d, h["saida"]) for _, d, h in lancados] == [("2026-10-06", "18:30"), ("2026-10-09", "16:00")]
    status, obs = banco.execute("SELECT status, observacao FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()
    assert status == "aprovado" and "2 dia(s)" in obs
    assert _dados(banco, sid)["folha_fisica"] == "aguardando"  # o papel continua pendente


def test_horario_invalido_na_folha_nao_aprova(banco, monkeypatch):
    fp, sid, sistema, tabela, lancados = _preparar(banco, monkeypatch)
    tabela.loc[tabela["data"] == "2026-10-06", "usar"] = fp.SISTEMA
    tabela.loc[tabela["data"] == "2026-10-09", "entrada"] = "7h1"
    ok, problemas, _ = fp.aprovar_folha(sid, "MARIA", tabela, sistema)
    assert not ok and lancados == [] and "09/10 sex" in problemas[0] and "HH:MM" in problemas[0]


# ─── folha de papel ─────────────────────────────────────────────────────────

def test_folhas_de_papel_ate_marcar_recebida(banco):
    from utils import folha_ponto_foto as fp
    import utils.aprovacao as ap
    s1 = fp.enviar_folha("MARIA", 10, 2026, [("f.jpg", _jpg())])
    s2 = fp.enviar_folha("JOAO", 9, 2026, [("f.jpg", _jpg())])
    s3 = fp.enviar_folha("ANA", 9, 2026, [("f.jpg", _jpg())])
    ap.resolver_solicitacao(s3, "rejeitado", "ilegível")
    assert {f["id"] for f in fp.folhas_aguardando()} == {s1, s2}
    fp.marcar_folha_recebida(s2, _dados(banco, s2), "rh.ana")
    assert [f["id"] for f in fp.folhas_aguardando()] == [s1]
    d = _dados(banco, s2)
    assert d["folha_fisica"] == "recebida" and d["recebida_por"] == "rh.ana" and d["mes"] == 9


def test_resumo_no_portal():
    from utils.portal_colaborador import _resumo_solicitacao
    assert _resumo_solicitacao("folha_ponto", {"mes": 9, "ano": 2026, "folha_fisica": "aguardando"}) == \
        "09/2026 · entregue o papel ao RH"
    assert _resumo_solicitacao("folha_ponto", {"mes": 9, "ano": 2026, "folha_fisica": "recebida"}) == \
        "09/2026 · papel entregue"


def _app_rh():
    import json as _json
    import streamlit as st
    import utils.folha_ponto_foto as fp
    sid = st.session_state["sid"]
    dados = _json.loads(fp.listar_solicitacoes(tipo="folha_ponto").iloc[0]["dados_json"])
    fp.acoes_rh({"id": sid, "funcionario": "MARIA"}, dados)


def test_tela_do_rh_compara_e_aprova(banco, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from utils import folha_ponto_foto as fp
    lancados = []
    monkeypatch.setattr(fp, "aplicar_ajuste_ponto", lambda nome, d: lancados.append(d["data"]))
    sid = fp.enviar_folha("MARIA", 10, 2026, [("folha.jpg", _jpg())])
    fp._atualizar_dados(sid, {**_dados(banco, sid), "leitura": _LEITURA})

    at = AppTest.from_function(_app_rh, default_timeout=60)
    at.session_state["sid"] = sid
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("1 dia(s) diferente(s)" in m.value for m in at.markdown)
    next(b for b in at.button if b.label == "✅ Aprovar e lançar").click().run()
    assert any("escolha Folha ou Sistema" in e.value for e in at.error)   # 06/10 sem decisão
    assert lancados == []


def _app_portal():
    import utils.folha_ponto_foto as fp
    fp.formulario_portal("MARIA")


def test_formulario_do_portal_abre(banco):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_function(_app_portal, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.selectbox(key="portal_fp_mes").value is not None


def test_receber_envio_cria_folha_com_envio_id(banco):
    from utils import folha_ponto_foto as fp
    titulo = fp.receber("MARIA", {"mes": 9, "ano": 2026}, [("f.jpg", _jpg())], "env-1", None)
    assert titulo == "Folha de ponto de 09/2026"
    sid = banco.execute("SELECT id FROM solicitacoes_aprovacao").fetchone()[0]
    assert _dados(banco, sid)["envio_id"] == "env-1"
    with pytest.raises(ValueError, match="mês"):
        fp.receber("MARIA", {"mes": 13, "ano": 2026}, [("f.jpg", _jpg())], "env-2", None)


def test_rh_nao_cria_folha_pela_tela_de_aprovacoes():
    import inspect
    import utils.aprovacao as ap
    assert "_TIPOS_DO_PORTAL" in inspect.getsource(ap._secao_nova_solicitacao)
    assert "folha_ponto" in ap._TIPOS_DO_PORTAL
    assert ap._TIPOS["folha_ponto"] == "📷 Folha de Ponto"
