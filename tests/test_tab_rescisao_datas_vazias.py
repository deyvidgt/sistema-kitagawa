# -*- coding: utf-8 -*-
"""Rescisão (Pagamentos e Trabalhistas): funcionário sem data de demissão (NaN no DataFrame) não pode
derrubar a tela — o NaN virava NaT e o st.date_input quebrava com "Unknown format code 'd'"."""
from streamlit.testing.v1 import AppTest


def _tela(demissao, admissao):
    import pandas as pd
    import streamlit as st  # noqa: F401
    from abas.tab_rescisao import render
    render(pd.DataFrame({"nome": ["ANA"], "data_admissao": [admissao], "data_demissao": [demissao],
                         "salario_base": [2000.0]}))


def test_sem_data_de_demissao_abre_com_hoje():
    at = AppTest.from_function(_tela, args=(float("nan"), "2024-01-10"), default_timeout=60).run()
    assert not at.exception
    from datetime import date
    assert at.date_input(key="dec_dem_res").value == date.today()


def test_admissao_vazia_avisa_em_vez_de_quebrar():
    at = AppTest.from_function(_tela, args=(None, float("nan")), default_timeout=60).run()
    assert not at.exception
    assert any("admissão inválida" in e.value for e in at.error)


def _tela_aba(modulo, admissao):
    import importlib
    import pandas as pd
    importlib.import_module(modulo).render(pd.DataFrame({
        "nome": ["ANA"], "data_admissao": [admissao], "data_demissao": [None], "salario_base": [2000.0]}))


def test_13_e_ferias_com_admissao_vazia_avisam_em_vez_de_quebrar():
    for modulo in ("abas.tab_decimo_13", "abas.tab_ferias_prop"):
        at = AppTest.from_function(_tela_aba, args=(modulo, float("nan")), default_timeout=60).run()
        assert not at.exception, modulo
        assert any("admissão inválida" in e.value for e in at.error), modulo
