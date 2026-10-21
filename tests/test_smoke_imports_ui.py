# -*- coding: utf-8 -*-
"""
Smoke tests de import das telas/módulos mexidos recentemente.

Não renderizam Streamlit — apenas garantem que os módulos IMPORTAM sem erro e
que as funções públicas existem e são chamáveis. Pega a classe de regressão do
crash de cold-start (`KeyError` no import de utils.auth / auth_core / auth_ui na
Streamlit Cloud) e imports quebrados após refatorações de UI.
"""
import importlib

import pytest


@pytest.mark.parametrize("nome", [
    "exigir_login", "logout", "nivel_acesso", "usuario_logado", "pode_acessar_aba",
])
def test_utils_auth_reexporta_nomes(nome):
    mod = importlib.import_module("utils.auth")
    assert callable(getattr(mod, nome)), f"utils.auth.{nome} ausente ou não-chamável"


def test_auth_core_e_ui_importam():
    ac = importlib.import_module("utils.auth_core")
    au = importlib.import_module("utils.auth_ui")
    assert callable(ac.criar_usuario)
    assert callable(au.exigir_login)


@pytest.mark.parametrize("modulo, funcao", [
    ("utils.rbac_config_ui", "aba_usuarios_permissoes"),
    ("utils.rbac_config_ui", "_secao_reset_emergencia"),
    ("utils.rbac_config_ui", "_secao_sessao_ttl"),
    ("utils.portal_colaborador", "aba_portal_colaborador"),
    ("utils.portal_colaborador_ui", "aba_portal_colaborador"),
    ("utils.portal_colaborador_ui", "_painel_colaborador"),
    ("utils.portal_colaborador_ui", "_tab_meus_dados"),
    ("abas.configuracoes", "aba_configuracoes"),
])
def test_telas_importam_e_expoem_funcao(modulo, funcao):
    mod = importlib.import_module(modulo)
    assert callable(getattr(mod, funcao)), f"{modulo}.{funcao} ausente ou não-chamável"
