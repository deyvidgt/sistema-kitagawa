# -*- coding: utf-8 -*-
"""
test_periodo_empresa_extra.py
==============================
Testes para utils/periodo_empresa.py — CRUD de períodos operacionais.

Cobre:
  - _criar_tabela()    — idempotência
  - get_periodo_ativo() — período sem data_fim
  - ativar_periodo()   — encerra anterior e inicia novo
  - get_historico()    — lista ordenada
  - _dias_no_periodo_atual() — cálculo de dias

Executar:
    pytest test_periodo_empresa_extra.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch

import pandas as pd


_SCHEMA = """
CREATE TABLE IF NOT EXISTS periodos_empresa (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    periodo     TEXT    NOT NULL,
    data_inicio TEXT    NOT NULL,
    data_fim    TEXT,
    observacao  TEXT    DEFAULT '',
    ativado_por TEXT    DEFAULT '',
    created_at  TEXT    DEFAULT CURRENT_TIMESTAMP
);
"""


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


@pytest.fixture
def patch_conn(conn_ctx):
    targets = [
        "utils.periodo_empresa.get_connection",
    ]
    patchers = [patch(t, side_effect=conn_ctx) for t in targets]
    for p in patchers:
        p.start()
    # silencia audit
    with patch("utils.periodo_empresa.audit"):
        yield
    for p in patchers:
        p.stop()


# ═══════════════════════════════════════════════════════════════════════════════
# _criar_tabela
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarTabela:

    def test_idempotente(self, patch_conn):
        from utils.periodo_empresa import _criar_tabela
        _criar_tabela()
        _criar_tabela()  # segunda chamada não deve lançar


# ═══════════════════════════════════════════════════════════════════════════════
# get_periodo_ativo
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetPeriodoAtivo:

    def test_retorna_none_sem_registros(self, patch_conn):
        from utils.periodo_empresa import get_periodo_ativo
        assert get_periodo_ativo() is None

    def test_retorna_periodo_sem_data_fim(self, patch_conn, mem_conn):
        from utils.periodo_empresa import get_periodo_ativo
        mem_conn.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio) VALUES (?,?)",
            ("Safra", "2026-01-01")
        )
        mem_conn.commit()
        r = get_periodo_ativo()
        assert r is not None
        assert r["periodo"] == "Safra"

    def test_ignora_periodo_com_data_fim(self, patch_conn, mem_conn):
        from utils.periodo_empresa import get_periodo_ativo
        mem_conn.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio, data_fim) VALUES (?,?,?)",
            ("Safra", "2025-01-01", "2025-12-31")
        )
        mem_conn.commit()
        assert get_periodo_ativo() is None

    def test_retorna_dict_com_campos(self, patch_conn, mem_conn):
        from utils.periodo_empresa import get_periodo_ativo
        mem_conn.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio, observacao) VALUES (?,?,?)",
            ("Entressafra", "2026-03-01", "Início da entressafra")
        )
        mem_conn.commit()
        r = get_periodo_ativo()
        for campo in ("id", "periodo", "data_inicio", "observacao"):
            assert campo in r, f"Campo ausente: {campo}"


# ═══════════════════════════════════════════════════════════════════════════════
# ativar_periodo
# ═══════════════════════════════════════════════════════════════════════════════

class TestAtivarPeriodo:

    def test_retorna_true_em_sucesso(self, patch_conn):
        from utils.periodo_empresa import ativar_periodo
        ok = ativar_periodo("Safra", observacao="Início da safra", ativado_por="Gestor")
        assert ok is True

    def test_insere_novo_periodo(self, patch_conn, mem_conn):
        from utils.periodo_empresa import ativar_periodo
        ativar_periodo("Safra")
        row = mem_conn.execute(
            "SELECT periodo FROM periodos_empresa WHERE data_fim IS NULL"
        ).fetchone()
        assert row is not None
        assert row[0] == "Safra"

    def test_encerra_periodo_anterior(self, patch_conn, mem_conn):
        from utils.periodo_empresa import ativar_periodo
        mem_conn.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio) VALUES (?,?)",
            ("Safra", "2025-01-01")
        )
        mem_conn.commit()
        ativar_periodo("Entressafra")
        # Período anterior deve ter data_fim preenchida
        row = mem_conn.execute(
            "SELECT data_fim FROM periodos_empresa WHERE periodo='Safra'"
        ).fetchone()
        assert row[0] is not None

    def test_apenas_um_periodo_ativo_por_vez(self, patch_conn, mem_conn):
        from utils.periodo_empresa import ativar_periodo
        ativar_periodo("Safra")
        ativar_periodo("Entressafra")
        count = mem_conn.execute(
            "SELECT COUNT(*) FROM periodos_empresa WHERE data_fim IS NULL"
        ).fetchone()[0]
        assert count == 1

    def test_campos_opcionais_persistidos(self, patch_conn, mem_conn):
        from utils.periodo_empresa import ativar_periodo
        ativar_periodo("Safra", observacao="Obs teste", ativado_por="RH")
        row = mem_conn.execute(
            "SELECT observacao, ativado_por FROM periodos_empresa"
        ).fetchone()
        assert row[0] == "Obs teste"
        assert row[1] == "RH"


# ═══════════════════════════════════════════════════════════════════════════════
# get_historico
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetHistorico:

    def test_retorna_dataframe(self, patch_conn):
        from utils.periodo_empresa import get_historico
        df = get_historico()
        assert hasattr(df, "iterrows")

    def test_sem_registros_retorna_vazio(self, patch_conn):
        from utils.periodo_empresa import get_historico
        df = get_historico()
        assert len(df) == 0

    def test_registros_aparecem(self, patch_conn, mem_conn):
        from utils.periodo_empresa import get_historico
        mem_conn.executescript("""
            INSERT INTO periodos_empresa (periodo, data_inicio, data_fim)
            VALUES ('Safra', '2025-01-01', '2025-06-30');
            INSERT INTO periodos_empresa (periodo, data_inicio)
            VALUES ('Entressafra', '2025-07-01');
        """)
        mem_conn.commit()
        df = get_historico()
        assert len(df) == 2

    def test_limit_respeitado(self, patch_conn, mem_conn):
        from utils.periodo_empresa import get_historico
        for i in range(5):
            mem_conn.execute(
                "INSERT INTO periodos_empresa (periodo, data_inicio, data_fim) VALUES (?,?,?)",
                ("Safra", f"2024-0{i+1}-01", f"2024-0{i+1}-28")
            )
        mem_conn.commit()
        df = get_historico(limit=3)
        assert len(df) == 3

    def test_colunas_obrigatorias(self, patch_conn, mem_conn):
        from utils.periodo_empresa import get_historico
        mem_conn.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio) VALUES (?,?)",
            ("Manutenção", "2026-01-01")
        )
        mem_conn.commit()
        df = get_historico()
        for col in ("periodo", "data_inicio", "data_fim"):
            assert col in df.columns


# ═══════════════════════════════════════════════════════════════════════════════
# _dias_no_periodo_atual
# ═══════════════════════════════════════════════════════════════════════════════

class TestDiasNoPeriodoAtual:

    def test_sem_periodo_retorna_none(self, patch_conn):
        from utils.periodo_empresa import _dias_no_periodo_atual
        assert _dias_no_periodo_atual() is None

    def test_com_periodo_retorna_int(self, patch_conn, mem_conn):
        from utils.periodo_empresa import _dias_no_periodo_atual
        mem_conn.execute(
            "INSERT INTO periodos_empresa (periodo, data_inicio) VALUES (?,?)",
            ("Safra", str(date.today()))
        )
        mem_conn.commit()
        dias = _dias_no_periodo_atual()
        assert isinstance(dias, int)
        assert dias >= 0
