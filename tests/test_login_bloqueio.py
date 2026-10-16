# -*- coding: utf-8 -*-
"""Bloqueio de tentativas no login (utils/auth_ui._tela_login).

O IP vem do X-Forwarded-For, que quem acessa pode trocar a cada tentativa —
por isso o bloqueio também conta as falhas por usuário.
"""
from streamlit.testing.v1 import AppTest


def _app():
    import itertools
    import streamlit as st
    from utils import auth_ui as A

    if "_ips" not in st.session_state:
        A._tentativas_por_ip.clear()
        st.session_state._ips = itertools.count()
    # Cada tentativa chega com um IP diferente (X-Forwarded-For forjado)
    A._ip_cliente = lambda: f"10.0.0.{next(st.session_state._ips)}"
    h, s = A._hash_senha("certa")
    A._buscar_usuario = lambda u: ({"usuario": "admin", "hash": h, "salt": s, "nivel": "admin"}
                                   if u == "admin" else None)
    A._registrar_acesso = lambda *a, **k: None
    A._tela_login()


def _tentar(at, usuario, senha):
    at.text_input[0].input(usuario)
    at.text_input[1].input(senha)
    next(b for b in at.button if "Entrar" in b.label).click().run()


def test_trocar_ip_nao_escapa_do_bloqueio_por_usuario():
    at = AppTest.from_function(_app, default_timeout=60).run()
    for _ in range(5):
        _tentar(at, "admin", "errada")
    _tentar(at, "admin", "certa")
    assert "autenticado" not in at.session_state
    assert any("Muitas tentativas" in e.value for e in at.error)


def test_outro_usuario_nao_e_bloqueado():
    at = AppTest.from_function(_app, default_timeout=60).run()
    for _ in range(5):
        _tentar(at, "fulano", "errada")
    _tentar(at, "admin", "certa")
    assert at.session_state["autenticado"] is True
