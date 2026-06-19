# -*- coding: utf-8 -*-
"""
test_auth_core.py
==================
Testes para utils/auth_core.py — funções de autenticação puras
(criar, alterar, desativar usuários, tokens JWT-like).
"""
import sqlite3
import pytest
import hashlib
from contextlib import contextmanager
from unittest.mock import patch


# ── Banco em memória com schema correto ───────────────────────────────────

@pytest.fixture
def mem_db():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE usuarios_sistema (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario     TEXT UNIQUE NOT NULL,
            hash_senha  TEXT NOT NULL DEFAULT '',
            salt        TEXT NOT NULL DEFAULT '',
            nivel       TEXT DEFAULT 'operador',
            ativo       INTEGER DEFAULT 1,
            created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_db):
    @contextmanager
    def _ctx():
        yield mem_db
    return _ctx


@pytest.fixture
def patch_auth_conn(conn_ctx):
    with patch("auth_core._conn", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════
# criar_usuario
# ═══════════════════════════════════════════════════════════════════════════

class TestCriarUsuario:

    def test_cria_com_sucesso(self, patch_auth_conn):
        from auth_core import criar_usuario
        ok, msg = criar_usuario("novousr", "Senha@123", "operador")
        assert ok is True

    def test_duplicado_retorna_erro(self, mem_db, patch_auth_conn):
        from auth_core import criar_usuario
        criar_usuario("dup", "Senha@123", "operador")
        ok, msg = criar_usuario("dup", "OutraSenha1", "operador")
        assert ok is False

    def test_senha_curta_retorna_erro(self, patch_auth_conn):
        from auth_core import criar_usuario
        ok, msg = criar_usuario("usr2", "ab", "operador")
        assert ok is False

    def test_nivel_invalido_retorna_erro(self, patch_auth_conn):
        from auth_core import criar_usuario
        ok, msg = criar_usuario("usr3", "Senha@123", "superadmin")
        assert ok is False

    def test_retorna_tupla_bool_str(self, patch_auth_conn):
        from auth_core import criar_usuario
        r = criar_usuario("usr4", "Senha@123", "gestor")
        assert isinstance(r, tuple)
        assert isinstance(r[0], bool)
        assert isinstance(r[1], str)


# ═══════════════════════════════════════════════════════════════════════════
# alterar_senha
# ═══════════════════════════════════════════════════════════════════════════

class TestAlterarSenha:

    def test_altera_com_sucesso(self, patch_auth_conn):
        from auth_core import criar_usuario, alterar_senha
        criar_usuario("usr_alt", "Senha@123", "operador")
        ok, msg = alterar_senha("usr_alt", "Senha@123", "NovaSenha@999")
        assert ok is True

    def test_senha_atual_errada(self, patch_auth_conn):
        from auth_core import criar_usuario, alterar_senha
        criar_usuario("usr_err", "Senha@123", "operador")
        ok, msg = alterar_senha("usr_err", "ERRADA", "NovaSenha@999")
        assert ok is False

    def test_usuario_inexistente(self, patch_auth_conn):
        from auth_core import alterar_senha
        ok, msg = alterar_senha("nao_existe", "qualquer", "nova")
        assert ok is False

    def test_nova_senha_muito_curta(self, patch_auth_conn):
        from auth_core import criar_usuario, alterar_senha
        criar_usuario("usr_cur", "Senha@123", "operador")
        ok, msg = alterar_senha("usr_cur", "Senha@123", "abc")
        assert ok is False


# ═══════════════════════════════════════════════════════════════════════════
# desativar / reativar
# ═══════════════════════════════════════════════════════════════════════════

class TestDesativarReativar:

    def test_desativar_usuario(self, patch_auth_conn):
        from auth_core import criar_usuario, desativar_usuario
        criar_usuario("des_usr", "Senha@123", "operador")
        ok, _ = desativar_usuario("des_usr")
        assert ok is True

    def test_desativar_inexistente(self, patch_auth_conn):
        from auth_core import desativar_usuario
        result = desativar_usuario("fantasma")
        # Pode retornar True (sem erro) ou False (não encontrado) — depende da impl.
        assert isinstance(result, tuple) and len(result) == 2

    def test_reativar_usuario(self, patch_auth_conn):
        from auth_core import criar_usuario, desativar_usuario, reativar_usuario
        criar_usuario("reat_usr", "Senha@123", "operador")
        desativar_usuario("reat_usr")
        ok, _ = reativar_usuario("reat_usr")
        assert ok is True


# ═══════════════════════════════════════════════════════════════════════════
# _validar_token
# ═══════════════════════════════════════════════════════════════════════════

class TestValidarToken:

    def test_token_invalido_retorna_none(self):
        from auth_core import _validar_token
        assert _validar_token("token_falso") is None

    def test_token_vazio_retorna_none(self):
        from auth_core import _validar_token
        assert _validar_token("") is None

    def test_token_mal_formatado(self):
        from auth_core import _validar_token
        assert _validar_token("a.b.c.d.e") is None


# ═══════════════════════════════════════════════════════════════════════════
# Importação
# ═══════════════════════════════════════════════════════════════════════════

class TestImportacao:

    def test_modulo_importa(self):
        import auth_core
        for fn in ("criar_usuario","alterar_senha","desativar_usuario",
                   "reativar_usuario","_validar_token"):
            assert hasattr(auth_core, fn), f"Função ausente: {fn}"
