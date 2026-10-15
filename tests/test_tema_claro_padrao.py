"""Tema claro é o padrão: tela de login abre clara e a nuvem não segue o modo escuro do aparelho."""
import tomllib
from pathlib import Path

from utils import auth_ui


def test_login_abre_claro_e_botao_oferece_o_escuro(monkeypatch):
    import streamlit as st
    estado, botoes, css = {}, [], []
    monkeypatch.setattr(st, "session_state", estado)
    monkeypatch.setattr(st, "markdown", lambda html, **k: css.append(html))
    monkeypatch.setattr(st, "button", lambda rotulo, **k: botoes.append(rotulo))
    auth_ui._botao_tema_login()
    assert botoes == ["🌙 Tema escuro"]
    assert "rgba(238,243,250,0.90)" in css[0]          # CSS do login claro aplicado
    auth_ui._alternar_tema_login()
    assert estado["_login_claro"] is False and estado["_tema_kitagawa"] == "🌙 Escuro"


def test_config_toml_versionado_fixa_o_tema_claro():
    raiz = Path(__file__).resolve().parent.parent
    cfg = tomllib.loads((raiz / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["base"] == "light"
    assert "server" not in cfg      # não mexe na porta / limite de upload da nuvem
