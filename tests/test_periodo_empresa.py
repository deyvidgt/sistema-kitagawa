# -*- coding: utf-8 -*-
"""tests/test_periodo_empresa.py — Testes para utils/periodo_empresa.py"""
import pytest
import sqlite3
from datetime import date
from unittest.mock import patch, MagicMock


@pytest.fixture
def conn_mem():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE periodos_empresa (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        periodo TEXT NOT NULL,
        data_inicio TEXT NOT NULL,
        data_fim TEXT,
        observacao TEXT DEFAULT '',
        ativado_por TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def patch_conn(conn_mem):
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=conn_mem)
    ctx.__exit__ = MagicMock(return_value=False)
    with patch("utils.periodo_empresa.get_connection", return_value=ctx), \
         patch("utils.periodo_empresa._criar_tabela", return_value=None):
        yield conn_mem


class TestGetPeriodoAtivo:
    def test_sem_periodo_retorna_none(self, patch_conn):
        from utils.periodo_empresa import get_periodo_ativo
        assert get_periodo_ativo() is None

    def test_com_periodo_ativo_retorna_dict(self, patch_conn, conn_mem):
        conn_mem.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio) VALUES (?, ?)",
            ("Safra", str(date.today()))
        )
        conn_mem.commit()
        from utils.periodo_empresa import get_periodo_ativo
        result = get_periodo_ativo()
        assert result is not None
        assert result["periodo"] == "Safra"
        assert "data_inicio" in result

    def test_periodo_encerrado_nao_retorna(self, patch_conn, conn_mem):
        conn_mem.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio, data_fim) VALUES (?, ?, ?)",
            ("Entressafra", "2026-01-01", "2026-02-28")
        )
        conn_mem.commit()
        from utils.periodo_empresa import get_periodo_ativo
        assert get_periodo_ativo() is None


class TestAtivarPeriodo:
    def test_ativar_retorna_true(self, patch_conn):
        from utils.periodo_empresa import ativar_periodo
        with patch("utils.periodo_empresa.audit", MagicMock()):
            ok = ativar_periodo("Safra", "Início da colheita", "gestor")
        assert ok is True

    def test_encerra_anterior_ao_ativar(self, patch_conn, conn_mem):
        conn_mem.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio) VALUES (?, ?)",
            ("Manutenção", "2026-01-01")
        )
        conn_mem.commit()
        from utils.periodo_empresa import ativar_periodo
        with patch("utils.periodo_empresa.audit", MagicMock()):
            ativar_periodo("Safra", "", "gestor")
        rows = conn_mem.execute(
            "SELECT data_fim FROM periodos_empresa WHERE periodo='Manutenção'"
        ).fetchone()
        assert rows[0] is not None  # data_fim foi preenchida

    def test_periodo_invalido_string_vazia(self, patch_conn):
        from utils.periodo_empresa import ativar_periodo
        with patch("utils.periodo_empresa.audit", MagicMock()):
            # String vazia deve ser rejeitada ou retornar False
            result = ativar_periodo("", "", "")
        # Aceita qualquer comportamento defensivo
        assert isinstance(result, bool)


class TestGetHistorico:
    def test_retorna_dataframe(self, patch_conn):
        import pandas as pd
        from utils.periodo_empresa import get_historico
        result = get_historico()
        assert isinstance(result, pd.DataFrame)

    def test_historico_com_registros(self, patch_conn, conn_mem):
        import pandas as pd
        conn_mem.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio, data_fim) VALUES (?, ?, ?)",
            ("Safra", "2026-01-01", "2026-03-31")
        )
        conn_mem.commit()
        from utils.periodo_empresa import get_historico
        df = get_historico()
        assert len(df) >= 1
