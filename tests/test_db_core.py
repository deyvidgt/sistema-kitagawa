# -*- coding: utf-8 -*-
"""Testes para utils/db_core.py — conexão SQLite e validação de hora."""
import sys
import sqlite3
import pytest
from unittest.mock import MagicMock


# ── mock streamlit (evita ImportError em módulos que o importam) ───────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    monkeypatch.setitem(sys.modules, "streamlit", MagicMock())


# ══════════════════════════════════════════════════════════════════════════════
# _hora_valida
# ══════════════════════════════════════════════════════════════════════════════

class TestHoraValida:
    def _hv(self, v):
        from db_core import _hora_valida
        return _hora_valida(v)

    def test_hora_valida(self):
        assert self._hv("08:30") is True

    def test_hora_meia_noite(self):
        assert self._hv("00:00") is True

    def test_hora_limite(self):
        assert self._hv("23:59") is True

    def test_hora_invalida_24(self):
        assert self._hv("24:00") is False

    def test_hora_minuto_invalido(self):
        assert self._hv("10:60") is False

    def test_formato_errado(self):
        assert self._hv("8:30") is False

    def test_vazio_e_valido(self):
        assert self._hv("") is True

    def test_none_e_valido(self):
        assert self._hv(None) is True

    def test_texto_invalido(self):
        assert self._hv("abc") is False


# ══════════════════════════════════════════════════════════════════════════════
# get_connection
# ══════════════════════════════════════════════════════════════════════════════

class TestGetConnection:
    def test_retorna_conexao_sqlite(self, tmp_path):
        from db_core import get_connection
        import db_core as _m
        db_file = str(tmp_path / "test.db")

        original = _m._obter_db_path
        _m._obter_db_path = lambda: db_file
        try:
            with get_connection() as conn:
                assert isinstance(conn, sqlite3.Connection)
        finally:
            _m._obter_db_path = original

    def test_wal_mode_ativo(self, tmp_path):
        from db_core import get_connection
        import db_core as _m
        db_file = str(tmp_path / "test_wal.db")

        original = _m._obter_db_path
        _m._obter_db_path = lambda: db_file
        try:
            with get_connection() as conn:
                modo = conn.execute("PRAGMA journal_mode").fetchone()[0]
                assert modo.lower() == "wal"
        finally:
            _m._obter_db_path = original

    def test_commit_automatico(self, tmp_path):
        from db_core import get_connection
        import db_core as _m
        db_file = str(tmp_path / "test_commit.db")

        original = _m._obter_db_path
        _m._obter_db_path = lambda: db_file
        try:
            with get_connection() as conn:
                conn.execute("CREATE TABLE t (x INTEGER)")
                conn.execute("INSERT INTO t VALUES (42)")
            # nova conexão — dados devem persistir
            conn2 = sqlite3.connect(db_file)
            row = conn2.execute("SELECT x FROM t").fetchone()
            conn2.close()
            assert row is not None and row[0] == 42
        finally:
            _m._obter_db_path = original

    def test_rollback_em_excecao(self, tmp_path):
        from db_core import get_connection
        import db_core as _m
        db_file = str(tmp_path / "test_rb.db")

        original = _m._obter_db_path
        _m._obter_db_path = lambda: db_file
        try:
            # cria tabela fora do cm para ter algo para checar
            conn0 = sqlite3.connect(db_file)
            conn0.execute("CREATE TABLE t (x INTEGER)")
            conn0.commit()
            conn0.close()

            with pytest.raises(ValueError):
                with get_connection() as conn:
                    conn.execute("INSERT INTO t VALUES (1)")
                    raise ValueError("forçando rollback")

            conn2 = sqlite3.connect(db_file)
            rows = conn2.execute("SELECT * FROM t").fetchall()
            conn2.close()
            assert rows == []
        finally:
            _m._obter_db_path = original


# ══════════════════════════════════════════════════════════════════════════════
# _obter_db_path
# ══════════════════════════════════════════════════════════════════════════════

class TestObterDbPath:
    def test_retorna_string(self):
        from db_core import _obter_db_path
        r = _obter_db_path()
        assert isinstance(r, str)
        assert len(r) > 0

    def test_termina_com_db(self):
        from db_core import _obter_db_path
        r = _obter_db_path()
        assert r.endswith(".db")


def _secrets_que_falham(mensagem):
    class _Secrets:
        def get(self, *_a, **_k):
            raise RuntimeError(mensagem)
    return __import__("types").SimpleNamespace(secrets=_Secrets())


def test_secrets_ilegivel_avisa_no_log(monkeypatch, caplog):
    """secrets.toml quebrado na nuvem faria o app cair calado no SQLite local."""
    import sys
    import utils.db_core as dc
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    monkeypatch.setitem(sys.modules, "streamlit", _secrets_que_falham("Error parsing secrets file"))
    monkeypatch.setattr(dc, "_aviso_secrets_dado", False)
    with caplog.at_level("WARNING"):
        dc._obter_credenciais_turso()
    assert "secrets do Turso" in caplog.text


def test_sem_secrets_nao_avisa(monkeypatch, caplog):
    import sys
    import utils.db_core as dc
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    monkeypatch.setitem(sys.modules, "streamlit", _secrets_que_falham("No secrets found. Valid paths..."))
    monkeypatch.setattr(dc, "_aviso_secrets_dado", False)
    with caplog.at_level("WARNING"):
        dc._obter_credenciais_turso()
    assert "secrets do Turso" not in caplog.text
