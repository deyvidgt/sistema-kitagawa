# -*- coding: utf-8 -*-
"""📶 Envio leve do Portal (utils/envio_leve.py) e atestado/documento pessoal (utils/documentos_portal.py).

O lado do celular (JS: compactar, guardar no IndexedDB, reenviar) é conferido no navegador; aqui fica
o lado do servidor: validação dos arquivos, envio repetido, recusa e os pedidos que viram.
"""
import base64
import io
import json
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta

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
    """)
    from migrations import migrar_para_4_12
    migrar_para_4_12(conn)
    conn.commit()

    @contextmanager
    def _fake():
        yield conn
        conn.commit()

    import utils.aprovacao as ap
    import utils.atestados as at
    import utils.documentos_portal as dp
    import utils.envio_leve as el
    import utils.folha_ponto_foto as fp
    for mod in (ap, at, dp, el, fp):
        monkeypatch.setattr(mod, "get_connection", _fake)
    monkeypatch.setattr(ap, "_audit", None)
    monkeypatch.setattr("utils.webhooks.disparar", lambda *a, **k: 0)
    yield conn
    conn.close()


def _jpg():
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), "white").save(buf, format="JPEG")
    return buf.getvalue()


def _envio(id_="e1", tipo="atestado", dono="MARIA", meta=None, arquivos=None):
    return {"id": id_, "tipo": tipo, "dono": dono, "meta": meta or {},
            "arquivos": arquivos if arquivos is not None else
            [{"nome": "a.jpg", "mime": "image/jpeg", "b64": base64.b64encode(_jpg()).decode()}]}


def _pedidos(banco):
    return [(r[0], r[1], json.loads(r[2])) for r in
            banco.execute("SELECT tipo, funcionario, dados_json FROM solicitacoes_aprovacao ORDER BY id")]


# ─── arquivos do envio ──────────────────────────────────────────────────────

def test_arquivos_decodifica_e_confere():
    from utils import envio_leve as el
    assert el.arquivos(_envio())[0][0] == "a.jpg"
    for ruim, msg in [([], "nenhum"),
                      ([{"nome": "x.exe", "mime": "application/x-msdownload", "b64": "AA=="}], "não aceito"),
                      ([{"nome": "x.jpg", "mime": "image/jpeg", "b64": "%%%"}], "corrompido"),
                      ([{"nome": "x.jpg", "mime": "image/jpeg", "b64": ""}], "vazio")]:
        with pytest.raises(ValueError, match=msg):
            el.arquivos(_envio(arquivos=ruim))
    with pytest.raises(ValueError, match="no máximo"):
        el.arquivos(_envio(arquivos=_envio()["arquivos"] * (el.MAX_ARQUIVOS + 1)))


def test_ja_recebido_pelo_envio_id(banco):
    from utils import envio_leve as el
    from utils import documentos_portal as dp
    assert not el.ja_recebido("e1")
    dp.receber_documento("MARIA", {"documento": "CPF"}, [("a.jpg", _jpg())], "e1", None)
    assert el.ja_recebido("e1") and not el.ja_recebido("e2")


# ─── atestado e documento pessoal ───────────────────────────────────────────

def test_receber_atestado_cria_pedido_com_a_foto(banco):
    from utils import documentos_portal as dp
    import utils.aprovacao as ap
    ini = date.today() - timedelta(days=1)
    titulo = dp.receber_atestado("MARIA", {"inicio": ini.isoformat(), "dias": 3, "cid": " j11 ",
                                           "observacao": "gripe"}, [("a.jpg", _jpg())], "e1", "CHEFE")
    assert titulo.startswith(f"Atestado de {ini:%d/%m/%Y}") and "3 dias" in titulo
    (tipo, nome, dados), = _pedidos(banco)
    assert (tipo, nome) == ("atestado", "MARIA")
    assert dados["data_fim"] == (ini + timedelta(days=2)).isoformat() and dados["cid"] == "J11"
    assert dados["envio_id"] == "e1" and dados["origem"] == "portal_colaborador"
    sid = banco.execute("SELECT id FROM solicitacoes_aprovacao").fetchone()[0]
    assert ap.obter_anexo(sid)["conteudo"].startswith(b"%PDF")


def test_atestado_invalido_e_recusado(banco):
    from utils import documentos_portal as dp
    for meta, msg in [({"inicio": "ontem", "dias": 1}, "inválidos"), ({"inicio": date.today().isoformat(),
                                                                       "dias": 0}, "entre 1"),
                      ({"inicio": (date.today() + timedelta(days=90)).isoformat(), "dias": 1}, "futuro")]:
        with pytest.raises(ValueError, match=msg):
            dp.receber_atestado("MARIA", meta, [("a.jpg", _jpg())], "e1", None)
    assert _pedidos(banco) == []


def test_aprovar_atestado_lanca_em_atestados(banco):
    from utils import documentos_portal as dp
    dp.receber_atestado("MARIA", {"inicio": "2026-10-01", "dias": 2}, [("a.jpg", _jpg())], "e1", None)
    sid = banco.execute("SELECT id FROM solicitacoes_aprovacao").fetchone()[0]
    assert dp.aprovar_atestado(sid, "MARIA", date(2026, 10, 2), date(2026, 10, 1)) == "o fim é antes do início"
    assert dp.aprovar_atestado(sid, "MARIA", date(2026, 10, 1), date(2026, 10, 3), "J11", "Dr. X", "123") == ""
    row = banco.execute("SELECT nome_funcionario, data_inicio, data_fim, dias, cid, medico, arquivo_tipo "
                        "FROM atestados").fetchone()
    assert row == ("MARIA", "2026-10-01", "2026-10-03", 3, "J11", "Dr. X", "application/pdf")
    assert banco.execute("SELECT status FROM solicitacoes_aprovacao").fetchone()[0] == "aprovado"


def test_aprovar_documento_vai_para_a_pasta_digital(banco, monkeypatch):
    from utils import documentos_portal as dp
    import utils.arquivo_digital as ad
    salvos = []
    monkeypatch.setattr(ad, "salvar_documento", lambda *a, **k: salvos.append(a) or True)
    assert dp.receber_documento("MARIA", {"documento": "CNH", "descricao": "renovada"},
                                [("a.jpg", _jpg())], "e1", None) == "CNH"
    with pytest.raises(ValueError, match="inválido"):
        dp.receber_documento("MARIA", {"documento": "Passaporte"}, [("a.jpg", _jpg())], "e2", None)
    sid = banco.execute("SELECT id FROM solicitacoes_aprovacao").fetchone()[0]
    assert dp.aprovar_documento(sid, "MARIA", "CNH", "renovada", "2031-01-01", "rh.ana") == ""
    nome, tipo_doc, _arq, conteudo, mime, descr, validade, usuario = salvos[0]
    assert (nome, tipo_doc, mime, descr, validade, usuario) == \
        ("MARIA", "Outros", "application/pdf", "CNH — renovada", "2031-01-01", "rh.ana")
    assert conteudo.startswith(b"%PDF")


# ─── recebimento no Portal (distribuidor) ───────────────────────────────────

def _app_receber():
    import streamlit as st
    from utils.portal_colaborador_ui import _receber_envio
    _receber_envio("MARIA", st.session_state.pop("envio", None))
    st.write(f"ack={st.session_state.get('_envio_leve_ack', [])}")
    st.write(f"rec={st.session_state.get('_envio_leve_recusados', {})}")
    st.write(f"chegou={st.session_state.get('_envio_leve_chegou')}")


def _rodar(envio):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_function(_app_receber, default_timeout=60)
    at.session_state["envio"] = envio
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return " ".join(m.value for m in at.markdown)


def test_portal_cria_o_pedido_e_confirma(banco, monkeypatch):
    monkeypatch.setattr("abas.tab_holerite._dados_cadastrais", lambda nome: {"gestor_direto": "CHEFE"})
    txt = _rodar(_envio(meta={"inicio": "2026-10-01", "dias": 1}))
    assert "ack=['e1']" in txt and "chegou=Atestado de 01/10/2026 (1 dia)" in txt
    (tipo, _, dados), = _pedidos(banco)
    assert tipo == "atestado" and dados["envio_id"] == "e1"
    assert banco.execute("SELECT gestor FROM solicitacoes_aprovacao").fetchone()[0] == "CHEFE"


def test_portal_envio_repetido_so_confirma(banco, monkeypatch):
    monkeypatch.setattr("abas.tab_holerite._dados_cadastrais", lambda nome: {})
    _rodar(_envio(meta={"inicio": "2026-10-01", "dias": 1}))
    txt = _rodar(_envio(meta={"inicio": "2026-10-01", "dias": 1}))  # ack perdido: o celular mandou de novo
    assert "ack=['e1']" in txt
    assert len(_pedidos(banco)) == 1


def test_portal_recusa_envio_invalido(banco, monkeypatch):
    monkeypatch.setattr("abas.tab_holerite._dados_cadastrais", lambda nome: {})
    txt = _rodar(_envio(tipo="documento_pessoal", meta={"documento": "Passaporte"}))
    assert "rec={'e1': 'tipo de documento inválido'}" in txt and "ack=[]" in txt
    assert _pedidos(banco) == []


def test_portal_falha_passageira_nao_confirma(banco, monkeypatch):
    import utils.documentos_portal as dp
    monkeypatch.setattr("abas.tab_holerite._dados_cadastrais", lambda nome: {})

    def _cai(*a, **k):
        raise ConnectionError("Turso fora do ar")
    monkeypatch.setattr(dp, "receber_atestado", _cai)
    txt = _rodar(_envio(meta={"inicio": "2026-10-01", "dias": 1}))
    assert "ack=[]" in txt and "rec={}" in txt  # nem confirma nem recusa: o celular tenta de novo


def test_portal_abas_em_linhas():
    import inspect
    import utils.portal_colaborador_ui as ui
    from utils import ui_estilo
    src = inspect.getsource(ui._painel_colaborador)
    assert src.index("abas_em_linhas()") < src.index("st.tabs(")
    css = ui_estilo._CSS_ABAS_EM_LINHAS
    assert "repeat(5" in css and "word-break: normal" in css   # celular: 5 por linha, sem partir palavra
    assert "min-height: 44px" in css and 'aria-selected="true"' in css  # toque de 44px e aba escolhida destacada


def test_tipos_do_portal_fora_do_formulario_do_rh():
    import utils.aprovacao as ap
    assert set(ap._TIPOS_DO_PORTAL) == {"folha_ponto", "atestado", "documento_pessoal", "adiantamento"}
    assert ap._TIPOS["atestado"] == "🩺 Atestado" and ap._TIPOS["documento_pessoal"] == "🪪 Documento Pessoal"
