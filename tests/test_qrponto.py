# -*- coding: utf-8 -*-
"""tests/test_qrponto.py — Testes para utils/qrponto.py"""
import pytest
import sqlite3
import time
from unittest.mock import patch, MagicMock


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE qr_tokens (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        token     TEXT UNIQUE NOT NULL,
        nome      TEXT NOT NULL,
        tipo      TEXT NOT NULL,
        expira_em INTEGER NOT NULL,
        usado     INTEGER NOT NULL DEFAULT 0,
        criado_em INTEGER NOT NULL DEFAULT (strftime('%s','now'))
    )""")
    conn.execute("""CREATE TABLE rate_limit_qr (
        ip        TEXT NOT NULL,
        timestamp INTEGER NOT NULL
    )""")
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture(autouse=True)
def _mock_st():
    """Garante que st.secrets.get() retorne '' para qrponto (fallback seguro para hostname)."""
    import sys, types, importlib
    # Garante que o módulo qrponto está carregado
    qr_mod = sys.modules.get("qrponto") or importlib.import_module("qrponto")
    _secrets = types.SimpleNamespace(get=lambda k, d=None: d)
    _st = types.SimpleNamespace(
        secrets=_secrets,
        cache_data=lambda **kw: (lambda f: f),
        cache_resource=lambda **kw: (lambda f: f),
    )
    st_orig = getattr(qr_mod, "st", None)
    qr_mod.st = _st
    yield
    if st_orig is not None:
        qr_mod.st = st_orig


@pytest.fixture
def patch_db(mem_conn):
    """Redireciona _conn() e _criar_tabela() para banco em memória."""
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=mem_conn)
    ctx.__exit__  = MagicMock(return_value=False)
    with patch("qrponto._conn", return_value=mem_conn), \
         patch("qrponto._criar_tabela", return_value=None), \
         patch("qrponto._limpar_tokens_expirados", return_value=None):
        yield mem_conn


# ── Constantes ────────────────────────────────────────────────────────────

class TestConstantes:
    def test_validade_positiva(self):
        from qrponto import VALIDADE_SEGUNDOS
        assert VALIDADE_SEGUNDOS > 0

    def test_tipos_batida_completos(self):
        from qrponto import TIPOS_BATIDA
        assert "entrada" in TIPOS_BATIDA
        assert "saida" in TIPOS_BATIDA
        assert len(TIPOS_BATIDA) >= 4


# ── Gerar token ───────────────────────────────────────────────────────────

class TestGerarToken:
    def test_retorna_string(self, patch_db):
        from qrponto import gerar_token
        token = gerar_token("JOAO SILVA", "entrada")
        assert isinstance(token, str) and len(token) > 0

    def test_tokens_diferentes_para_nomes_diferentes(self, patch_db):
        from qrponto import gerar_token
        t1 = gerar_token("JOAO SILVA", "entrada")
        t2 = gerar_token("MARIA COSTA", "entrada")
        assert t1 != t2

    def test_token_e_hexadecimal(self, patch_db):
        from qrponto import gerar_token
        token = gerar_token("JOAO SILVA", "entrada")
        assert all(c in "0123456789abcdef" for c in token)

    def test_token_salvo_no_banco(self, patch_db, mem_conn):
        from qrponto import gerar_token
        gerar_token("JOAO SILVA", "saida")
        row = mem_conn.execute("SELECT nome, tipo FROM qr_tokens").fetchone()
        assert row[0] == "JOAO SILVA"
        assert row[1] == "saida"

    def test_novo_token_substitui_anterior(self, patch_db, mem_conn):
        from qrponto import gerar_token
        gerar_token("JOAO SILVA", "entrada")
        gerar_token("JOAO SILVA", "entrada")  # segundo token para mesma pessoa/tipo
        rows = mem_conn.execute(
            "SELECT COUNT(*) FROM qr_tokens WHERE nome='JOAO SILVA' AND tipo='entrada' AND usado=0"
        ).fetchone()
        assert rows[0] == 1  # só o último deve permanecer


# ── Validar e consumir ────────────────────────────────────────────────────

class TestValidarEConsumir:
    def test_token_valido_retorna_dados(self, patch_db, mem_conn):
        from qrponto import gerar_token, validar_e_consumir
        token = gerar_token("JOAO SILVA", "entrada")
        with patch("qrponto._verificar_rate_limit", return_value=False), \
             patch("qrponto._obter_ip_cliente", return_value="127.0.0.1"), \
             patch("qrponto._registrar_falha_rate_limit", return_value=None):
            result = validar_e_consumir(token)
        assert result is not None
        assert result["nome"] == "JOAO SILVA"
        assert result["tipo"] == "entrada"

    def test_token_invalido_retorna_none(self, patch_db):
        from qrponto import validar_e_consumir
        with patch("qrponto._verificar_rate_limit", return_value=False), \
             patch("qrponto._obter_ip_cliente", return_value="127.0.0.1"), \
             patch("qrponto._registrar_falha_rate_limit", return_value=None):
            result = validar_e_consumir("token_que_nao_existe")
        assert result is None

    def test_token_ja_usado_retorna_none(self, patch_db, mem_conn):
        from qrponto import gerar_token, validar_e_consumir
        token = gerar_token("MARIA COSTA", "saida")
        mem_conn.execute("UPDATE qr_tokens SET usado=1 WHERE token=?", (token,))
        mem_conn.commit()
        with patch("qrponto._verificar_rate_limit", return_value=False), \
             patch("qrponto._obter_ip_cliente", return_value="127.0.0.1"), \
             patch("qrponto._registrar_falha_rate_limit", return_value=None):
            result = validar_e_consumir(token)
        assert result is None

    def test_token_expirado_retorna_none(self, patch_db, mem_conn):
        from qrponto import gerar_token, validar_e_consumir
        token = gerar_token("ANA LIMA", "entrada")
        # Força expiração retroativa
        mem_conn.execute("UPDATE qr_tokens SET expira_em=1 WHERE token=?", (token,))
        mem_conn.commit()
        with patch("qrponto._verificar_rate_limit", return_value=False), \
             patch("qrponto._obter_ip_cliente", return_value="127.0.0.1"), \
             patch("qrponto._registrar_falha_rate_limit", return_value=None):
            result = validar_e_consumir(token)
        assert result is None

    def test_rate_limit_ativo_retorna_none(self, patch_db):
        from qrponto import validar_e_consumir
        with patch("qrponto._verificar_rate_limit", return_value=True), \
             patch("utils.qrponto._criar_tabela", return_value=None):
            result = validar_e_consumir("qualquer_token")
        assert result is None

    def test_consumo_marca_como_usado(self, patch_db, mem_conn):
        from qrponto import gerar_token, validar_e_consumir
        token = gerar_token("PEDRO", "almoco_ida")
        with patch("qrponto._verificar_rate_limit", return_value=False), \
             patch("qrponto._obter_ip_cliente", return_value="127.0.0.1"), \
             patch("qrponto._registrar_falha_rate_limit", return_value=None):
            validar_e_consumir(token)
        row = mem_conn.execute("SELECT usado FROM qr_tokens WHERE token=?", (token,)).fetchone()
        assert row[0] == 1


# ── URL e QR HTML ─────────────────────────────────────────────────────────

class TestUrlEQr:
    def test_url_batida_contem_token(self):
        from qrponto import url_batida
        url = url_batida("abc123", "entrada")
        assert "abc123" in url
        assert "entrada" in url

    def test_qr_html_retorna_string(self):
        from qrponto import _qr_html
        html = _qr_html("https://example.com/batida?token=abc")
        assert isinstance(html, str) and len(html) > 0


def test_token_consumido_le_o_banco(patch_db):
    """Regressão: _token_consumido usava get_connection (não importado) e sempre dizia 'não usado'."""
    import qrponto
    patch_db.execute("INSERT INTO qr_tokens (token, nome, tipo, expira_em, usado) VALUES ('t-usado','A','entrada',9999999999,1)")
    patch_db.execute("INSERT INTO qr_tokens (token, nome, tipo, expira_em, usado) VALUES ('t-livre','A','entrada',9999999999,0)")
    assert qrponto._token_consumido("t-usado") is True
    assert qrponto._token_consumido("t-livre") is False
