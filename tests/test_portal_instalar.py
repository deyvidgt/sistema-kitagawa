"""📲 Convite para instalar o Portal: manifest na página de cima (Streamlit Cloud roda o app num iframe)."""
import inspect


def _html_do_convite(monkeypatch):
    import streamlit as st
    import utils.portal_colaborador_ui as ui
    capturado = []
    monkeypatch.setattr(st, "iframe", lambda html, **kw: capturado.append(html))
    ui._convite_instalar()
    assert capturado, "o convite não desenhou nada"
    return capturado[0]


def test_convite_usa_a_pagina_de_cima_e_troca_o_manifest(monkeypatch):
    html = _html_do_convite(monkeypatch)
    assert "w.top" in html                                   # instala a página de cima, não o iframe do app
    assert 'link[rel="manifest"], link[rel="apple-touch-icon"]' in html  # tira o do Streamlit
    assert "beforeinstallprompt" in html and "Meu Portal" in html
    assert "start_url: w.location.href" in html              # ícone abre no link pessoal (com o token)


def test_convite_fica_depois_das_abas():
    import utils.portal_colaborador_ui as ui
    src = inspect.getsource(ui._painel_colaborador)
    assert src.index("st.tabs(") < src.index("_convite_instalar()")
