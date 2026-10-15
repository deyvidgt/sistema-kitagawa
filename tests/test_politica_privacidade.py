"""Política de Privacidade abre sem login em ?privacidade (exigida pelo Google OAuth)."""
from pathlib import Path

import pytest

from utils import politica_privacidade as pp


class _Parou(Exception):
    pass


def _st(monkeypatch, params):
    import streamlit as st
    mostrado = []
    monkeypatch.setattr(st, "query_params", params)
    monkeypatch.setattr(st, "markdown", lambda t, **k: mostrado.append(t))
    monkeypatch.setattr(st, "stop", lambda: (_ for _ in ()).throw(_Parou()))
    return mostrado


def test_sem_parametro_segue_o_app(monkeypatch):
    _st(monkeypatch, {})
    assert pp.processar_privacidade_se_presente() is False


def test_com_parametro_mostra_a_politica_e_para(monkeypatch):
    mostrado = _st(monkeypatch, {"privacidade": ""})
    with pytest.raises(_Parou):
        pp.processar_privacidade_se_presente()
    assert "Política de Privacidade" in mostrado[0] and "Uso Limitado" in mostrado[0]


def test_app_chama_antes_do_login():
    app = (Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")
    assert app.index("\nprocessar_privacidade_se_presente()") < app.index("\nexigir_login()")
