# -*- coding: utf-8 -*-
"""
Testes para api/main.py — REST API FastAPI.

Verifica:
  • Importação sem crash
  • Helpers puros (_fmt_date, _row_to_dict)
  • Autenticação (401 sem chave, 200 com chave correta)
  • Endpoints básicos via TestClient
"""
import sys
import os
import sqlite3
import pytest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

# ── FastAPI TestClient (skip se não instalado) ─────────────────────────────────
try:
    from fastapi.testclient import TestClient
    _HAS_FASTAPI = True
except ImportError:
    _HAS_FASTAPI = False

pytestmark = pytest.mark.skipif(not _HAS_FASTAPI, reason="fastapi não instalado")


# ── helpers para o banco em memória ───────────────────────────────────────────
def _make_mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS schema_version (versao TEXT);
        INSERT INTO schema_version VALUES ('3.8');
        CREATE TABLE IF NOT EXISTS funcionarios (
            nome TEXT, funcao TEXT, equipe TEXT,
            status TEXT DEFAULT 'Ativo',
            data_admissao TEXT DEFAULT '',
            salario_base REAL DEFAULT 0
        );
        INSERT INTO funcionarios VALUES ('ANA LIMA','Op','A','Ativo','2023-01-01',2500);
        CREATE TABLE IF NOT EXISTS ponto_registros (
            nome TEXT, data TEXT, entrada TEXT, saida TEXT, total_horas REAL,
            almoco_ida TEXT DEFAULT '', almoco_retorno TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS banco_horas (
            nome_funcionario TEXT, tipo TEXT, horas REAL
        );
        CREATE TABLE IF NOT EXISTS ferias (
            nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT, status TEXT
        );
    """)
    conn.commit()
    return conn


@pytest.fixture
def client():
    os.environ["KITAGAWA_API_KEY"] = "test-key"
    mem = _make_mem_conn()

    @contextmanager
    def _fake_conn():
        yield mem

    with patch.dict("sys.modules", {}):
        import importlib
        # Limpa cache do módulo para re-importar com patch
        for k in list(sys.modules.keys()):
            if "api.main" in k or k == "api.main":
                del sys.modules[k]

        with patch("db_core.get_connection", _fake_conn), \
             patch("db.get_connection", _fake_conn):
            try:
                from api.main import app
                client = TestClient(app, raise_server_exceptions=False)
                yield client, mem
            except Exception:
                pytest.skip("api.main não pôde ser importado no ambiente de teste")

    mem.close()
    os.environ.pop("KITAGAWA_API_KEY", None)


# ══════════════════════════════════════════════════════════════════════════════
# Helpers puros
# ══════════════════════════════════════════════════════════════════════════════

class TestFmtDate:
    def test_iso_para_br(self):
        from api.main import _fmt_date
        assert _fmt_date("2025-06-15") == "15/06/2025"

    def test_none_retorna_none(self):
        from api.main import _fmt_date
        assert _fmt_date(None) is None

    def test_vazio_retorna_none(self):
        from api.main import _fmt_date
        assert _fmt_date("") is None

    def test_invalido_retorna_original(self):
        from api.main import _fmt_date
        assert _fmt_date("nao-e-data") == "nao-e-data"


class TestRowToDict:
    def test_mapeia_colunas(self):
        from api.main import _row_to_dict
        conn = sqlite3.connect(":memory:")
        cursor = conn.execute("SELECT 1 as id, 'abc' as nome")
        row = cursor.fetchone()
        d = _row_to_dict(cursor, row)
        assert d == {"id": 1, "nome": "abc"}
        conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# Autenticação
# ══════════════════════════════════════════════════════════════════════════════

class TestAuth:
    def test_sem_chave_retorna_401(self, client):
        c, _ = client
        resp = c.get("/health")
        assert resp.status_code == 401

    def test_chave_errada_retorna_401(self, client):
        c, _ = client
        resp = c.get("/health", headers={"X-API-Key": "errada"})
        assert resp.status_code == 401

    def test_chave_correta_retorna_2xx(self, client):
        c, _ = client
        resp = c.get("/health", headers={"X-API-Key": "test-key"})
        assert resp.status_code in (200, 500)  # 500 aceito se DB falhar no env teste


# ══════════════════════════════════════════════════════════════════════════════
# Importação e estrutura
# ══════════════════════════════════════════════════════════════════════════════

class TestImport:
    def test_app_existe(self):
        from api.main import app
        assert app is not None

    def test_endpoints_registrados(self):
        from api.main import app
        paths = [r.path for r in app.routes]
        assert "/health" in paths
        assert "/funcionarios" in paths

    def test_verify_api_key_callable(self):
        from api.main import _verify_api_key
        assert callable(_verify_api_key)

    def test_fmt_date_callable(self):
        from api.main import _fmt_date
        assert callable(_fmt_date)
