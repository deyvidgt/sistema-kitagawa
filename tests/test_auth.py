# -*- coding: utf-8 -*-
"""
test_auth.py
============
Testes unitários para utils/auth.py — Sistema Kitagawa.
Foca nas funções puras (hash, verificação) sem dependência de Streamlit.

Notas de implementação:
  • _hash_senha() usa PBKDF2-HMAC-SHA256 (260 000 iterações, NIST SP 800-132).
    O hash retornado tem o formato "pbkdf2:<64 hex chars>" (71 chars totais).
    O prefixo "pbkdf2:" distingue do hash legado SHA-256 (64 chars, sem prefixo).
  • auth.py usa banco dedicado (kitagawa_usuarios.db) com tabela "usuarios_sistema".
    Testes que exercem criar_usuario/alterar_senha patcheiam _conn() com um
    context manager que retorna uma conexão em memória com o schema correto.
"""
import hashlib
import pytest
import sqlite3
from contextlib import contextmanager
from unittest.mock import patch, MagicMock


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def conn_usuarios():
    """
    Banco SQLite em memória com a tabela 'usuarios_sistema' (schema real de auth.py).
    Usado nos testes de criar_usuario e alterar_senha.
    """
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS usuarios_sistema (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario     TEXT    UNIQUE NOT NULL,
            hash_senha  TEXT    NOT NULL,
            salt        TEXT    NOT NULL,
            nivel       TEXT    NOT NULL DEFAULT 'operador',
            ativo       INTEGER NOT NULL DEFAULT 1,
            created_at  TEXT    DEFAULT CURRENT_TIMESTAMP,
            updated_at  TEXT    DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def fake_conn(conn_usuarios):
    """
    Context manager que substitui _conn() em auth.py pelo banco em memória.
    auth.py usa "with _conn() as conn:" — portanto _conn precisa retornar
    um context manager, não uma conexão direta.
    """
    @contextmanager
    def _ctx():
        try:
            yield conn_usuarios
            conn_usuarios.commit()
        except Exception:
            conn_usuarios.rollback()
            raise

    return _ctx


# ─────────────────────────────────────────────────────────────────────────────
# HASH DE SENHA
# ─────────────────────────────────────────────────────────────────────────────

class TestHashSenha:

    def test_retorna_dois_valores(self):
        from utils.auth import _hash_senha
        resultado = _hash_senha("senha123")
        assert len(resultado) == 2

    def test_hash_tem_prefixo_pbkdf2(self):
        """PBKDF2 retorna "pbkdf2:<hex>" — prefixo obrigatório."""
        from utils.auth import _hash_senha
        hash_hex, _ = _hash_senha("senha123")
        assert hash_hex.startswith("pbkdf2:"), (
            f"Hash deveria começar com 'pbkdf2:', mas é: {hash_hex[:20]!r}"
        )

    def test_hash_parte_hex_valida(self):
        """A parte após o prefixo deve ser hexadecimal puro."""
        from utils.auth import _hash_senha
        hash_hex, salt_hex = _hash_senha("senha123")
        parte_hex = hash_hex.removeprefix("pbkdf2:")
        assert all(c in "0123456789abcdef" for c in parte_hex), (
            f"Parte hex inválida: {parte_hex!r}"
        )
        assert all(c in "0123456789abcdef" for c in salt_hex)

    def test_hash_comprimento_com_prefixo(self):
        """PBKDF2-SHA256 → 32 bytes → 64 hex chars; total com prefixo = 71."""
        from utils.auth import _hash_senha
        hash_hex, _ = _hash_senha("qualquer")
        parte_hex = hash_hex.removeprefix("pbkdf2:")
        assert len(parte_hex) == 64, (
            f"Parte hex deveria ter 64 chars, tem {len(parte_hex)}"
        )
        assert len(hash_hex) == 71  # "pbkdf2:" (7) + 64

    def test_mesmo_input_salt_diferente_gera_hashes_diferentes(self):
        from utils.auth import _hash_senha
        hash1, _ = _hash_senha("senha123")
        hash2, _ = _hash_senha("senha123")
        assert hash1 != hash2  # salts aleatórios → hashes distintos

    def test_salt_fixo_gera_hash_deterministico(self):
        from utils.auth import _hash_senha
        salt = "a" * 64  # 32 bytes em hex
        hash1, _ = _hash_senha("senha123", salt=salt)
        hash2, _ = _hash_senha("senha123", salt=salt)
        assert hash1 == hash2

    def test_senhas_diferentes_hashes_diferentes(self):
        from utils.auth import _hash_senha
        salt = "b" * 64
        hash1, _ = _hash_senha("senha1", salt=salt)
        hash2, _ = _hash_senha("senha2", salt=salt)
        assert hash1 != hash2


# ─────────────────────────────────────────────────────────────────────────────
# VERIFICAÇÃO DE SENHA
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarSenha:

    def test_senha_correta_retorna_true(self):
        from utils.auth import _hash_senha, _verificar_senha
        hash_hex, salt = _hash_senha("minha_senha")
        assert _verificar_senha("minha_senha", hash_hex, salt) is True

    def test_senha_errada_retorna_false(self):
        from utils.auth import _hash_senha, _verificar_senha
        hash_hex, salt = _hash_senha("minha_senha")
        assert _verificar_senha("senha_errada", hash_hex, salt) is False

    def test_hash_legado_sha256(self):
        """Hashes legados (64 hex chars, sem prefixo) devem continuar funcionando."""
        from utils.auth import _verificar_senha
        salt = "meu_salt_legado"
        senha = "senha_legada"
        hash_legado = hashlib.sha256(f"{salt}{senha}".encode()).hexdigest()
        assert len(hash_legado) == 64
        assert _verificar_senha(senha, hash_legado, salt) is True

    def test_hash_legado_senha_errada(self):
        from utils.auth import _verificar_senha
        salt = "meu_salt_legado"
        hash_legado = hashlib.sha256(f"{salt}certo".encode()).hexdigest()
        assert _verificar_senha("errado", hash_legado, salt) is False

    def test_case_sensitive(self):
        from utils.auth import _hash_senha, _verificar_senha
        hash_hex, salt = _hash_senha("Senha")
        assert _verificar_senha("senha", hash_hex, salt) is False
        assert _verificar_senha("SENHA", hash_hex, salt) is False


# ─────────────────────────────────────────────────────────────────────────────
# CRIAR USUÁRIO
# ─────────────────────────────────────────────────────────────────────────────

class TestCriarUsuario:

    def test_criar_usuario_retorna_sucesso(self, fake_conn):
        from utils.auth import criar_usuario
        with patch("utils.auth_core._conn", fake_conn):
            ok, msg = criar_usuario("gestor1", "SenhaForte@123", "gestor")
        assert ok is True
        assert isinstance(msg, str)

    def test_usuario_duplicado_retorna_erro(self, fake_conn):
        from utils.auth import criar_usuario
        with patch("utils.auth_core._conn", fake_conn):
            criar_usuario("gestor1", "SenhaForte@123", "gestor")
            ok, msg = criar_usuario("gestor1", "OutraSenha@456", "gestor")
        assert ok is False
        assert isinstance(msg, str)

    def test_senha_fraca_retorna_erro(self, fake_conn):
        from utils.auth import criar_usuario
        with patch("utils.auth_core._conn", fake_conn):
            ok, msg = criar_usuario("user1", "123", "operador")
        assert ok is False
        assert isinstance(msg, str)

    def test_nivel_invalido_retorna_erro(self, fake_conn):
        from utils.auth import criar_usuario
        with patch("utils.auth_core._conn", fake_conn):
            ok, msg = criar_usuario("user2", "SenhaForte@123", "superadmin")
        assert ok is False

    def test_usuario_criado_existe_no_banco(self, fake_conn, conn_usuarios):
        from utils.auth import criar_usuario
        with patch("utils.auth_core._conn", fake_conn):
            ok, _ = criar_usuario("novo_user", "Senha@Valida99", "operador")
        assert ok is True
        row = conn_usuarios.execute(
            "SELECT usuario, nivel FROM usuarios_sistema WHERE usuario=?", ("novo_user",)
        ).fetchone()
        assert row is not None
        assert row[1] == "operador"


# ─────────────────────────────────────────────────────────────────────────────
# ALTERAR SENHA
# ─────────────────────────────────────────────────────────────────────────────

class TestAlterarSenha:

    def _setup_usuario(self, fake_conn, usuario="gestor1", senha="SenhaForte@123"):
        from utils.auth import criar_usuario
        with patch("utils.auth_core._conn", fake_conn):
            criar_usuario(usuario, senha, "gestor")

    def test_alterar_senha_correta(self, fake_conn):
        from utils.auth import alterar_senha
        self._setup_usuario(fake_conn)
        with patch("utils.auth_core._conn", fake_conn):
            ok, msg = alterar_senha("gestor1", "SenhaForte@123", "NovaSenha@456")
        assert ok is True
        assert isinstance(msg, str)

    def test_senha_atual_errada(self, fake_conn):
        from utils.auth import alterar_senha
        self._setup_usuario(fake_conn)
        with patch("utils.auth_core._conn", fake_conn):
            ok, msg = alterar_senha("gestor1", "SenhaErrada@999", "NovaSenha@456")
        assert ok is False

    def test_usuario_inexistente(self, fake_conn):
        from utils.auth import alterar_senha
        with patch("utils.auth_core._conn", fake_conn):
            ok, msg = alterar_senha("nao_existe", "senha", "nova")
        assert ok is False

    def test_nova_senha_muito_curta(self, fake_conn):
        from utils.auth import alterar_senha
        self._setup_usuario(fake_conn)
        with patch("utils.auth_core._conn", fake_conn):
            ok, msg = alterar_senha("gestor1", "SenhaForte@123", "ab")
        assert ok is False
