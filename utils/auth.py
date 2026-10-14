# -*- coding: utf-8 -*-
"""
utils/auth.py
==============
Controle de Acesso do Sistema Kitagawa.

Módulo dividido em 2026.4 para separar lógica de negócio da UI:
  • auth_core.py — token, cookie, hash, DB, gestão de usuários, estado de sessão
  • auth_ui.py   — telas de login, painel de usuários, formulários de senha
  • auth.py      — re-exports para retrocompatibilidade (imports externos inalterados)

Uso (inalterado):
    from utils.auth import exigir_login, nivel_acesso
    exigir_login()
"""
import logging
import importlib
import sys as _sys


def _importar_resiliente(*nomes_modulo):
    """Importa auth_core/auth_ui resistindo a reentrâncias de import da Streamlit Cloud.

    Em cold start, `from utils.auth_core import ...` às vezes levanta
    KeyError('utils.auth_core') em importlib._load_unlocked — o módulo é removido
    do sys.modules a meio do próprio import. O fallback flat `from auth_core import`
    NÃO funciona na cloud (só a raiz do repo está no sys.path, não utils/), deixando
    o app sem rede de segurança. Aqui tentamos cada nome (qualificado e flat),
    limpando o estado parcial e re-tentando o import antes de desistir.
    """
    ultimo_erro = None
    for _mod in nomes_modulo:
        for _ in range(2):
            try:
                return importlib.import_module(_mod)
            except (ImportError, KeyError) as _e:
                ultimo_erro = _e
                _sys.modules.pop(_mod, None)  # descarta import parcial para o retry
    raise ultimo_erro


def _reexportar(modulo, nomes):
    _g = globals()
    for _n in nomes:
        _g[_n] = getattr(modulo, _n)


_reexportar(
    _importar_resiliente("utils.auth_core", "auth_core"),
    (
        # Constantes
        "_STORAGE_KEY", "_TOKEN_TTL_HORAS", "NIVEIS", "ABAS_OPERADOR",
        "_USERS_DB_NAME", "_PBKDF2_ITERACOES", "_PBKDF2_PREFIX",
        # Token / cookie
        "_secret_key", "_gerar_token", "_validar_token",
        "_injetar_leitor_cookie", "_injetar_gravador_cookie", "_apagar_cookie",
        "_restaurar_sessao_do_token",
        # Hash
        "_hash_senha", "_verificar_senha",
        # DB
        "_get_users_db_path", "_get_db_path", "_conn",
        "_criar_tabela_usuarios", "_migrar_usuarios_do_banco_principal",
        "_contar_usuarios", "_existe_algum_usuario", "_registrar_acesso", "_buscar_usuario", "_listar_usuarios",
        # Gestão pública
        "criar_usuario", "alterar_senha", "alterar_senha_gestor",
        "desativar_usuario", "reativar_usuario", "excluir_usuario",
        # Estado de sessão
        "esta_autenticado", "nivel_acesso", "usuario_logado",
        "pode_acessar_aba", "logout", "obter_log_acessos",
    ),
)

_reexportar(
    _importar_resiliente("utils.auth_ui", "auth_ui"),
    ("exigir_login", "renderizar_painel_usuarios", "renderizar_alterar_senha_operador"),
)

__all__ = [
    "exigir_login", "nivel_acesso", "usuario_logado", "pode_acessar_aba",
    "logout", "criar_usuario", "alterar_senha", "alterar_senha_gestor",
    "desativar_usuario", "reativar_usuario", "excluir_usuario",
    "renderizar_painel_usuarios", "renderizar_alterar_senha_operador",
    "obter_log_acessos", "NIVEIS", "ABAS_OPERADOR",
    # Privados usados em reset_usuario.py e testes
    "_hash_senha", "_verificar_senha", "_get_users_db_path", "_get_db_path",
    "_criar_tabela_usuarios", "_buscar_usuario", "_contar_usuarios", "_existe_algum_usuario",
    "_listar_usuarios", "_USERS_DB_NAME",
]
