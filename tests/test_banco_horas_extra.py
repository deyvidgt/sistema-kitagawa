# -*- coding: utf-8 -*-
"""
test_banco_horas_extra.py
==========================
Testes unitários para utils/banco_horas.py.

Cobre:
  - criar_tabela_banco_horas()  — idempotência
  - obter_saldo()               — crédito, débito, saldo zero
  - registrar_lancamento()      — inserção, idempotência por referencia_id
  - obter_extrato()             — ordenação, limite
  - obter_saldos_todos()        — JOIN com funcionários ativos
  - creditos_vencendo()         — filtro de data

Executar:
    pytest test_banco_horas_extra.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import patch

import pandas as pd


# ─────────────────────────────────────────────────────────────────────────────
# Schema e Fixtures
# ─────────────────────────────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome   TEXT    NOT NULL UNIQUE,
    funcao TEXT    DEFAULT '',
    equipe TEXT    DEFAULT '',
    status TEXT    DEFAULT 'ativo'
);
CREATE TABLE IF NOT EXISTS banco_horas (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    data             TEXT    NOT NULL,
    tipo             TEXT    NOT NULL CHECK(tipo IN ('CREDITO','DEBITO')),
    horas            REAL    NOT NULL CHECK(horas > 0),
    origem           TEXT    NOT NULL DEFAULT 'MANUAL',
    descricao        TEXT    DEFAULT '',
    aprovado_por     TEXT    DEFAULT '',
    referencia_id    INTEGER DEFAULT NULL,
    created_at       TEXT    DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_bh_ref_unico
    ON banco_horas (nome_funcionario, referencia_id)
    WHERE referencia_id IS NOT NULL;
"""


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)
    conn.execute("INSERT INTO funcionarios (nome, status) VALUES ('ANA', 'ativo')")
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
    with patch("utils.banco_horas.get_connection", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# criar_tabela_banco_horas
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarTabelaBancoHoras:

    def test_idempotente(self, patch_conn):
        from utils.banco_horas import criar_tabela_banco_horas
        criar_tabela_banco_horas()
        criar_tabela_banco_horas()  # segunda chamada não deve lançar

    def test_tabela_existe_apos_criacao(self, patch_conn, mem_conn):
        from utils.banco_horas import criar_tabela_banco_horas
        mem_conn.execute("DROP TABLE IF EXISTS banco_horas")
        mem_conn.commit()
        criar_tabela_banco_horas()
        row = mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='banco_horas'"
        ).fetchone()
        assert row is not None


# ═══════════════════════════════════════════════════════════════════════════════
# obter_saldo
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterSaldo:

    def _add(self, conn, nome, tipo, horas, data="2026-03-05"):
        conn.execute(
            "INSERT INTO banco_horas (nome_funcionario, data, tipo, horas) VALUES (?,?,?,?)",
            (nome, data, tipo, horas)
        )
        conn.commit()

    def test_saldo_zero_sem_lancamentos(self, patch_conn):
        from utils.banco_horas import obter_saldo
        assert obter_saldo("ANA") == 0.0

    def test_credito_simples(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_saldo
        self._add(mem_conn, "ANA", "CREDITO", 4.0)
        assert obter_saldo("ANA") == pytest.approx(4.0, abs=0.01)

    def test_debito_reduz_saldo(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_saldo
        self._add(mem_conn, "ANA", "CREDITO", 8.0)
        self._add(mem_conn, "ANA", "DEBITO",  3.0)
        assert obter_saldo("ANA") == pytest.approx(5.0, abs=0.01)

    def test_saldo_negativo_possivel(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_saldo
        self._add(mem_conn, "ANA", "DEBITO", 5.0)
        assert obter_saldo("ANA") == pytest.approx(-5.0, abs=0.01)

    def test_funcionario_inexistente_retorna_zero(self, patch_conn):
        from utils.banco_horas import obter_saldo
        assert obter_saldo("NINGUEM") == 0.0

    def test_retorna_float(self, patch_conn):
        from utils.banco_horas import obter_saldo
        assert isinstance(obter_saldo("ANA"), float)

    def test_multiplos_lancamentos_acumulam(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_saldo
        for h in [2.0, 3.0, 1.5]:
            self._add(mem_conn, "ANA", "CREDITO", h)
        assert obter_saldo("ANA") == pytest.approx(6.5, abs=0.01)


# ═══════════════════════════════════════════════════════════════════════════════
# registrar_lancamento
# ═══════════════════════════════════════════════════════════════════════════════

class TestRegistrarLancamento:

    def test_retorna_true_em_sucesso(self, patch_conn):
        from utils.banco_horas import registrar_lancamento
        ok = registrar_lancamento("ANA", "CREDITO", 4.0, date(2026, 3, 5))
        assert ok is True

    def test_lancamento_persistido(self, patch_conn, mem_conn):
        from utils.banco_horas import registrar_lancamento
        registrar_lancamento("ANA", "CREDITO", 2.5, date(2026, 3, 5))
        row = mem_conn.execute(
            "SELECT horas, tipo FROM banco_horas WHERE nome_funcionario='ANA'"
        ).fetchone()
        assert row is not None
        assert row[0] == 2.5
        assert row[1] == "CREDITO"

    def test_idempotente_com_referencia_id(self, patch_conn, mem_conn):
        """INSERT OR IGNORE: mesmo referencia_id não duplica."""
        from utils.banco_horas import registrar_lancamento
        registrar_lancamento("ANA", "CREDITO", 2.0, date(2026, 3, 5), referencia_id=42)
        registrar_lancamento("ANA", "CREDITO", 2.0, date(2026, 3, 5), referencia_id=42)
        count = mem_conn.execute(
            "SELECT COUNT(*) FROM banco_horas WHERE referencia_id=42"
        ).fetchone()[0]
        assert count == 1

    def test_sem_referencia_id_permite_duplicata(self, patch_conn, mem_conn):
        """Lançamentos manuais (sem referencia_id) podem ser duplicados."""
        from utils.banco_horas import registrar_lancamento
        registrar_lancamento("ANA", "CREDITO", 2.0, date(2026, 3, 5))
        registrar_lancamento("ANA", "CREDITO", 2.0, date(2026, 3, 5))
        count = mem_conn.execute(
            "SELECT COUNT(*) FROM banco_horas WHERE referencia_id IS NULL"
        ).fetchone()[0]
        assert count == 2

    def test_horas_arredondadas(self, patch_conn, mem_conn):
        from utils.banco_horas import registrar_lancamento
        registrar_lancamento("ANA", "CREDITO", 2.3333333, date(2026, 3, 5))
        row = mem_conn.execute("SELECT horas FROM banco_horas").fetchone()
        assert row[0] == pytest.approx(2.33, abs=0.01)

    def test_debito_persistido(self, patch_conn, mem_conn):
        from utils.banco_horas import registrar_lancamento
        registrar_lancamento("ANA", "DEBITO", 1.5, date(2026, 3, 5),
                             descricao="Folga compensatória")
        row = mem_conn.execute(
            "SELECT tipo, descricao FROM banco_horas"
        ).fetchone()
        assert row[0] == "DEBITO"
        assert row[1] == "Folga compensatória"


# ═══════════════════════════════════════════════════════════════════════════════
# obter_extrato
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterExtrato:

    def _add(self, conn, nome, tipo, horas, data):
        conn.execute(
            "INSERT INTO banco_horas (nome_funcionario, data, tipo, horas) VALUES (?,?,?,?)",
            (nome, data, tipo, horas)
        )
        conn.commit()

    def test_retorna_dataframe(self, patch_conn):
        from utils.banco_horas import obter_extrato
        assert hasattr(obter_extrato("ANA"), "iterrows")

    def test_filtra_funcionario(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_extrato
        self._add(mem_conn, "ANA", "CREDITO", 2.0, "2026-03-05")
        self._add(mem_conn, "BOB", "CREDITO", 3.0, "2026-03-05")
        df = obter_extrato("ANA")
        assert len(df) == 1

    def test_sem_lancamentos_retorna_vazio(self, patch_conn):
        from utils.banco_horas import obter_extrato
        df = obter_extrato("ANA")
        assert len(df) == 0

    def test_limit_respeitado(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_extrato
        for i in range(10):
            self._add(mem_conn, "ANA", "CREDITO", 1.0, f"2026-03-{i+1:02d}")
        df = obter_extrato("ANA", limit=3)
        assert len(df) == 3

    def test_ordenado_mais_recente_primeiro(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_extrato
        self._add(mem_conn, "ANA", "CREDITO", 1.0, "2026-03-01")
        self._add(mem_conn, "ANA", "CREDITO", 1.0, "2026-03-15")
        df = obter_extrato("ANA")
        assert df.iloc[0]["data"] >= df.iloc[1]["data"]


# ═══════════════════════════════════════════════════════════════════════════════
# obter_saldos_todos
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterSaldosTodos:

    def test_retorna_dataframe(self, patch_conn):
        from utils.banco_horas import obter_saldos_todos
        obter_saldos_todos.clear()
        df = obter_saldos_todos()
        assert hasattr(df, "iterrows")

    def test_inclui_funcionarios_ativos(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_saldos_todos
        obter_saldos_todos.clear()
        df = obter_saldos_todos()
        assert "ANA" in df["nome"].values

    def test_saldo_correto_no_df(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_saldos_todos, registrar_lancamento
        registrar_lancamento("ANA", "CREDITO", 6.0, date(2026, 3, 5))
        obter_saldos_todos.clear()
        df = obter_saldos_todos()
        saldo = df.loc[df["nome"] == "ANA", "saldo_horas"].values[0]
        assert saldo == pytest.approx(6.0, abs=0.01)

    def test_nao_inclui_inativos(self, patch_conn, mem_conn):
        from utils.banco_horas import obter_saldos_todos
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES ('INATIVO', 'INATIVO')"
        )
        mem_conn.commit()
        obter_saldos_todos.clear()
        df = obter_saldos_todos()
        assert "INATIVO" not in df["nome"].values


# ═══════════════════════════════════════════════════════════════════════════════
# creditos_vencendo
# ═══════════════════════════════════════════════════════════════════════════════

class TestCreditosVencendo:

    def _add(self, conn, nome, horas, data, tipo="CREDITO"):
        conn.execute(
            "INSERT INTO banco_horas (nome_funcionario, data, tipo, horas) VALUES (?,?,?,?)",
            (nome, data, tipo, horas)
        )
        conn.commit()

    def test_retorna_dataframe(self, patch_conn):
        from utils.banco_horas import creditos_vencendo
        creditos_vencendo.clear()
        df = creditos_vencendo(dias_limite=180)
        assert hasattr(df, "iterrows")

    def test_credito_antigo_incluido(self, patch_conn, mem_conn):
        from utils.banco_horas import creditos_vencendo
        # Data muito antiga — deve ser incluída
        self._add(mem_conn, "ANA", 4.0, "2020-01-01")
        creditos_vencendo.clear()
        df = creditos_vencendo(dias_limite=30)
        creditos_vencendo.clear()
        assert len(df) >= 1

    def test_credito_recente_excluido(self, patch_conn, mem_conn):
        from utils.banco_horas import creditos_vencendo
        from datetime import date
        self._add(mem_conn, "ANA", 4.0, str(date.today()))
        creditos_vencendo.clear()
        df = creditos_vencendo(dias_limite=30)
        creditos_vencendo.clear()
        assert len(df) == 0

    def test_debito_nao_incluido(self, patch_conn, mem_conn):
        from utils.banco_horas import creditos_vencendo
        self._add(mem_conn, "ANA", 4.0, "2020-01-01", tipo="DEBITO")
        creditos_vencendo.clear()
        df = creditos_vencendo(dias_limite=30)
        creditos_vencendo.clear()
        assert len(df) == 0


# ═══════════════════════════════════════════════════════════════════════════════
# importar_extras_do_ponto
# ═══════════════════════════════════════════════════════════════════════════════

class TestImportarExtrasDoPonto:

    _SCHEMA_REG = """
    CREATE TABLE IF NOT EXISTS registros (
        id   INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT    NOT NULL,
        data TEXT    NOT NULL,
        extra_50  REAL DEFAULT 0,
        extra_100 REAL DEFAULT 0
    );
    """

    @pytest.fixture
    def mem_conn_reg(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript(
            TestObterSaldo._SCHEMA if hasattr(TestObterSaldo, '_SCHEMA') else
            """
            CREATE TABLE IF NOT EXISTS funcionarios (id INTEGER PRIMARY KEY, nome TEXT, status TEXT DEFAULT 'ativo');
            CREATE TABLE IF NOT EXISTS banco_horas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT NOT NULL,
                data TEXT NOT NULL,
                tipo TEXT NOT NULL,
                horas REAL NOT NULL,
                origem TEXT DEFAULT 'MANUAL',
                descricao TEXT DEFAULT '',
                aprovado_por TEXT DEFAULT '',
                referencia_id INTEGER DEFAULT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_bh_ref_unico
                ON banco_horas (nome_funcionario, referencia_id)
                WHERE referencia_id IS NOT NULL;
            CREATE TABLE IF NOT EXISTS registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                data TEXT NOT NULL,
                extra_50 REAL DEFAULT 0,
                extra_100 REAL DEFAULT 0
            );
            """
        )
        conn.execute("INSERT INTO funcionarios (nome, status) VALUES ('ANA', 'ativo')")
        conn.commit()
        yield conn
        conn.close()

    @pytest.fixture
    def conn_ctx_reg(self, mem_conn_reg):
        @contextmanager
        def _ctx():
            yield mem_conn_reg
        return _ctx

    def test_sem_extras_retorna_zero(self, conn_ctx_reg):
        from utils.banco_horas import importar_extras_do_ponto
        import utils.banco_horas as _mod
        with patch.object(_mod, "get_connection", side_effect=conn_ctx_reg):
            resultado = importar_extras_do_ponto("ANA", 3, 2026)
        assert resultado == 0

    def test_importa_extras_existentes(self, conn_ctx_reg, mem_conn_reg):
        from utils.banco_horas import importar_extras_do_ponto
        import utils.banco_horas as _mod
        mem_conn_reg.execute(
            "INSERT INTO registros (nome, data, extra_50, extra_100) VALUES (?,?,?,?)",
            ("ANA", "2026-03-05", 2.0, 0.0)
        )
        mem_conn_reg.commit()
        with patch.object(_mod, "get_connection", side_effect=conn_ctx_reg):
            resultado = importar_extras_do_ponto("ANA", 3, 2026)
        assert resultado == 1

    def test_idempotente_segunda_chamada_zero(self, conn_ctx_reg, mem_conn_reg):
        from utils.banco_horas import importar_extras_do_ponto
        import utils.banco_horas as _mod
        mem_conn_reg.execute(
            "INSERT INTO registros (nome, data, extra_50, extra_100) VALUES (?,?,?,?)",
            ("ANA", "2026-03-05", 2.0, 0.0)
        )
        mem_conn_reg.commit()
        with patch.object(_mod, "get_connection", side_effect=conn_ctx_reg):
            r1 = importar_extras_do_ponto("ANA", 3, 2026)
        with patch.object(_mod, "get_connection", side_effect=conn_ctx_reg):
            r2 = importar_extras_do_ponto("ANA", 3, 2026)
        assert r1 == 1
        assert r2 == 0  # idempotente por referencia_id


# ═══════════════════════════════════════════════════════════════════════════════
# importar_extras_todos_funcionarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestImportarExtrasTodosFuncionarios:

    def test_retorna_dict_com_campos(self, patch_conn):
        from utils.banco_horas import importar_extras_todos_funcionarios
        import utils.banco_horas as _mod
        with patch.object(_mod, "_listar_funcionarios_ativos", return_value=[]), \
             patch.object(_mod, "importar_extras_do_ponto", return_value=0):
            resultado = importar_extras_todos_funcionarios(3, 2026)
        assert "total_lancamentos" in resultado
        assert "funcionarios_com_extras" in resultado
        assert "funcionarios_sem_extras" in resultado

    def test_sem_funcionarios_zero_total(self, patch_conn):
        from utils.banco_horas import importar_extras_todos_funcionarios
        import utils.banco_horas as _mod
        with patch.object(_mod, "_listar_funcionarios_ativos", return_value=[]):
            resultado = importar_extras_todos_funcionarios(3, 2026)
        assert resultado["total_lancamentos"] == 0

    def test_acumula_lancamentos(self, patch_conn):
        from utils.banco_horas import importar_extras_todos_funcionarios
        import utils.banco_horas as _mod
        with patch.object(_mod, "_listar_funcionarios_ativos", return_value=["ANA", "BOB"]), \
             patch.object(_mod, "importar_extras_do_ponto", return_value=3):
            resultado = importar_extras_todos_funcionarios(3, 2026)
        assert resultado["total_lancamentos"] == 6
        assert len(resultado["funcionarios_com_extras"]) == 2
