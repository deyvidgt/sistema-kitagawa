# -*- coding: utf-8 -*-
"""O botão "📁 Ver ficha de <nome>" em Atestados, Ocorrências e EPI acompanha o funcionário escolhido.

Antes o seletor ficava dentro do st.form: a troca só chegava ao código no envio e o botão continuava
com o nome anterior. Lista de funcionários fixa — nenhum teste aqui lê banco.
"""
import pandas as pd
import pytest

from tests.test_modulos_estoque import _streamlit_real

FUNCS = ["ANA COSTA", "BRUNO DIAS"]

TELAS = [
    ("utils.atestados", "_secao_novo_atestado", "at_func", "ficha_btn_at"),
    ("utils.ocorrencias_ui", "_secao_nova_ocorrencia", "oc_func", "ficha_btn_oc"),
    ("utils.epi", "_secao_entrega", "ent_func", "ficha_btn_epi"),
]


@pytest.mark.parametrize("modulo,secao,seletor,botao", TELAS)
def test_botao_ver_ficha_acompanha_funcionario(monkeypatch, modulo, secao, seletor, botao):
    _streamlit_real(monkeypatch)
    import importlib
    from streamlit.testing.v1 import AppTest

    import streamlit as st_real
    mod = importlib.import_module(modulo)
    monkeypatch.setattr(mod, "st", st_real)  # outros testes podem ter importado o módulo com um st falso
    monkeypatch.setattr(mod, "_listar_funcionarios_ativos", lambda: list(FUNCS))
    if modulo == "utils.epi":
        monkeypatch.setattr(mod, "_listar_epis_ativos", lambda: pd.DataFrame([{
            "id": 1, "nome": "Luva", "ca_numero": "123", "estoque": 5, "tipo": "Mãos",
            "ca_validade": None, "estoque_minimo": 1}]))

    at = AppTest.from_string(f"import {modulo} as m\nm.{secao}()\n", default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.button(key=botao).label == "📁 Ver ficha de ANA COSTA"

    at.selectbox(key=seletor).select("BRUNO DIAS").run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.button(key=botao).label == "📁 Ver ficha de BRUNO DIAS"
    assert at.session_state["kitagawa_func_ativo"] == "BRUNO DIAS"  # é quem a ficha abre
