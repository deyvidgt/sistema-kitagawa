# -*- coding: utf-8 -*-
"""Confirmação do QR Ponto no celular: o link "Ver meu histórico" usa o endereço público do sistema
(funciona fora da rede da empresa) e fica FORA do iframe (dentro dele o toque não navegava)."""
import base64

from tests.test_modulos_estoque import _streamlit_real


def test_link_do_historico_usa_endereco_publico_fora_do_iframe(monkeypatch):
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    import utils.qrponto as q
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(q, "st", st_real)  # outros testes podem ter importado o módulo com um st falso

    monkeypatch.setattr(q, "validar_e_consumir", lambda tok: {"nome": "ANA COSTA", "tipo": "entrada"})
    monkeypatch.setattr(q, "registrar_batida", lambda nome, tipo: (True, None))
    monkeypatch.setattr(q, "_base_url_publica", lambda: "https://sistemarhkitagawa.streamlit.app")

    at = AppTest.from_string("import utils.qrponto as q\nq.processar_qr_se_presente()\n", default_timeout=60)
    at.query_params["qr"] = "tok"
    at.query_params["tipo"] = "entrada"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    links = at.get("link_button")
    assert len(links) == 2
    url = links[0].proto.url
    assert url.startswith("https://sistemarhkitagawa.streamlit.app/?historico=")
    from utils.portal_colaborador import validar_token_portal
    token = url.split("=", 1)[1]
    assert validar_token_portal(token) == "ANA COSTA"          # token assinado, não base64 puro
    # Ponte para o Portal do Colaborador com o mesmo token
    assert links[1].proto.url == f"https://sistemarhkitagawa.streamlit.app/?portal={token}"


def test_historico_nao_aceita_nome_sem_assinatura(monkeypatch):
    """Com o nome em base64 puro dava para abrir o ponto (e agora o Portal) de qualquer funcionário."""
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    import utils.qrponto as q
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(q, "st", st_real)
    nome_b64 = base64.urlsafe_b64encode("ANA COSTA".encode()).decode().rstrip("=")
    at = AppTest.from_string("import utils.qrponto as q\nq.processar_qr_se_presente()\n", default_timeout=60)
    at.query_params["historico"] = nome_b64
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.get("link_button")
    assert any("Link inválido" in e.value for e in at.error)
