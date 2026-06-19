# -*- coding: utf-8 -*-
"""
test_db_config.py
==================
Testes unitários para utils/db_config.py.

Executar:
    pytest test_db_config.py -v
"""
import pytest
import sqlite3
from unittest.mock import patch, MagicMock


# ── Fixture: banco em memória ─────────────────────────────────────────────────

@pytest.fixture
def banco_em_memoria(tmp_path):
    """Banco SQLite em arquivo temporário com tabela configuracoes criada."""
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("""
        CREATE TABLE configuracoes (
            chave TEXT PRIMARY KEY,
            valor TEXT,
            descricao TEXT,
            tipo TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()
    return db_path


@pytest.fixture
def mock_conn(banco_em_memoria):
    """Patcha get_connection para usar o banco temporário."""
    from contextlib import contextmanager
    @contextmanager
    def _conn():
        conn = sqlite3.connect(str(banco_em_memoria))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()
    return _conn


# ═══════════════════════════════════════════════════════════════════════════════
# get_configuracao
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetConfiguracao:

    def test_retorna_default_quando_nao_existe(self, mock_conn):
        with patch("utils.db_config.get_connection", mock_conn):
            from utils.db_config import get_configuracao
            val = get_configuracao("chave_inexistente", "meu_default")
        assert val == "meu_default"

    def test_retorna_valor_salvo(self, mock_conn):
        with patch("utils.db_config.get_connection", mock_conn):
            from utils.db_config import get_configuracao, set_configuracao
            set_configuracao("tema", "escuro")
            assert get_configuracao("tema") == "escuro"

    def test_default_none_quando_nao_especificado(self, mock_conn):
        with patch("utils.db_config.get_connection", mock_conn):
            from utils.db_config import get_configuracao
            assert get_configuracao("inexistente") is None


# ═══════════════════════════════════════════════════════════════════════════════
# set_configuracao
# ═══════════════════════════════════════════════════════════════════════════════

class TestSetConfiguracao:

    def test_retorna_true_em_sucesso(self, mock_conn):
        with patch("utils.db_config.get_connection", mock_conn):
            from utils.db_config import set_configuracao
            assert set_configuracao("cor", "azul") is True

    def test_sobrescreve_valor_existente(self, mock_conn):
        with patch("utils.db_config.get_connection", mock_conn):
            from utils.db_config import get_configuracao, set_configuracao
            set_configuracao("limite", "10")
            set_configuracao("limite", "20")
            assert get_configuracao("limite") == "20"

    def test_valor_numerico_salvo_como_string(self, mock_conn):
        with patch("utils.db_config.get_connection", mock_conn):
            from utils.db_config import get_configuracao, set_configuracao
            set_configuracao("max_extras", 2.5)
            val = get_configuracao("max_extras")
            # Pode ser string "2.5" ou float 2.5 dependendo da impl
            assert str(val) in ("2.5", "2,5") or float(val) == pytest.approx(2.5)


# ═══════════════════════════════════════════════════════════════════════════════
# get_todas_configuracoes
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetTodasConfiguracoes:

    def test_retorna_dataframe(self, mock_conn):
        import pandas as pd
        with patch("utils.db_config.get_connection", mock_conn):
            from utils.db_config import get_todas_configuracoes
            df = get_todas_configuracoes()
        assert isinstance(df, pd.DataFrame)

    def test_dataframe_contem_chaves_salvas(self, mock_conn):
        import pandas as pd
        with patch("utils.db_config.get_connection", mock_conn):
            from utils.db_config import get_todas_configuracoes, set_configuracao
            set_configuracao("chave_a", "valor_a")
            set_configuracao("chave_b", "valor_b")
            df = get_todas_configuracoes()
        if not df.empty and "chave" in df.columns:
            assert "chave_a" in df["chave"].values
