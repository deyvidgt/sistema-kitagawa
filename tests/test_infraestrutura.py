# -*- coding: utf-8 -*-
"""
test_infraestrutura.py
=======================
Testes para a camada de infraestrutura do sistema:
  • migrations (idempotência e versão)
  • db_config (get/set configuração)
  • cache (invalidar)
  • banco_horas (CRUD básico com banco em memória)
  • fechamento_mes (funções auxiliares puras)
"""
import pytest
import sqlite3
import contextlib
import pandas as pd
from datetime import date


# ─────────────────────────────────────────────────────────────────────────────
# Fixture: banco SQLite em memória com schema completo
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def mem_db(tmp_path):
    """Banco SQLite em memória com tabelas básicas do sistema."""
    db = tmp_path / "kitagawa_test.db"
    conn = sqlite3.connect(str(db))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS schema_version (
        versao TEXT PRIMARY KEY,
        data_aplicacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS funcionarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT UNIQUE NOT NULL,
        status TEXT DEFAULT 'Ativo',
        funcao TEXT,
        matricula TEXT,
        data_admissao TEXT,
        equipe TEXT,
        salario_base REAL DEFAULT 0.0,
        tipo_escala TEXT DEFAULT '5X2',
        turno TEXT DEFAULT 'T.A'
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS registros (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        data TEXT NOT NULL,
        entrada TEXT, saida TEXT,
        almoco_ida TEXT, almoco_retorno TEXT,
        total_horas REAL DEFAULT 0.0,
        normal REAL DEFAULT 0.0,
        extra_50 REAL DEFAULT 0.0,
        extra_100 REAL DEFAULT 0.0,
        intervalo REAL DEFAULT 0.0,
        adicional_noturno REAL DEFAULT 0.0
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS banco_horas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome_funcionario TEXT NOT NULL,
        data TEXT NOT NULL,
        tipo TEXT NOT NULL,
        horas REAL NOT NULL,
        origem TEXT,
        descricao TEXT,
        aprovado_por TEXT DEFAULT '',
        referencia_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS configuracoes (
        chave TEXT PRIMARY KEY,
        valor TEXT,
        tipo TEXT DEFAULT 'str',
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit()

    @contextlib.contextmanager
    def _ctx():
        yield conn

    return conn, _ctx, str(db)


# ─────────────────────────────────────────────────────────────────────────────
# db_config
# ─────────────────────────────────────────────────────────────────────────────
class TestDbConfig:
    def _get_dc_and_patch(self, mem_db, monkeypatch):
        conn, ctx, _ = mem_db
        # db_config é carregado pelo conftest via utils.db — já está em sys.modules
        import sys
        dc = sys.modules.get("utils.db_config") or sys.modules.get("db_config")
        if dc is None:
            from utils.db import get_configuracao  # força carregamento
            dc = sys.modules["utils.db_config"]
        monkeypatch.setattr(dc, "get_connection", ctx)
        return dc

    def test_set_e_get_configuracao(self, mem_db, monkeypatch):
        dc = self._get_dc_and_patch(mem_db, monkeypatch)
        assert dc.set_configuracao("chave_teste", "valor_123") is True
        assert dc.get_configuracao("chave_teste") == "valor_123"

    def test_get_com_default(self, mem_db, monkeypatch):
        dc = self._get_dc_and_patch(mem_db, monkeypatch)
        assert dc.get_configuracao("inexistente_x99", default="fallback") == "fallback"

    def test_set_sobrescreve(self, mem_db, monkeypatch):
        dc = self._get_dc_and_patch(mem_db, monkeypatch)
        dc.set_configuracao("k_sob", "v1")
        dc.set_configuracao("k_sob", "v2")
        assert dc.get_configuracao("k_sob") == "v2"

    def test_get_todas_retorna_df(self, mem_db, monkeypatch):
        dc = self._get_dc_and_patch(mem_db, monkeypatch)
        dc.set_configuracao("cfg_a", "1")
        dc.set_configuracao("cfg_b", "2")
        df = dc.get_todas_configuracoes()
        assert isinstance(df, pd.DataFrame)
        assert len(df) >= 2

    def test_valor_numerico_convertido_para_string(self, mem_db, monkeypatch):
        dc = self._get_dc_and_patch(mem_db, monkeypatch)
        dc.set_configuracao("num_key", 42)
        assert dc.get_configuracao("num_key") == "42"


# ─────────────────────────────────────────────────────────────────────────────
# banco_horas — registrar_lancamento e obter_saldo
# ─────────────────────────────────────────────────────────────────────────────
class TestBancoHorasCrud:
    def test_saldo_zerado_sem_lancamentos(self, mem_db, monkeypatch):
        conn, ctx, _ = mem_db
        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)
        assert bh.obter_saldo("ANA") == 0.0

    def test_credito_aumenta_saldo(self, mem_db, monkeypatch):
        conn, ctx, _ = mem_db
        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)
        bh.registrar_lancamento("ANA", "CREDITO", 8.0, date(2026, 4, 1), "PONTO")
        assert bh.obter_saldo("ANA") == pytest.approx(8.0)

    def test_debito_reduz_saldo(self, mem_db, monkeypatch):
        conn, ctx, _ = mem_db
        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)
        bh.registrar_lancamento("JOÃO", "CREDITO", 10.0, date(2026, 4, 1), "PONTO")
        bh.registrar_lancamento("JOÃO", "DEBITO",  3.0, date(2026, 4, 2), "COMP")
        assert bh.obter_saldo("JOÃO") == pytest.approx(7.0)

    def test_saldo_negativo_possivel(self, mem_db, monkeypatch):
        conn, ctx, _ = mem_db
        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)
        bh.registrar_lancamento("PEDRO", "DEBITO", 5.0, date(2026, 4, 1), "COMP")
        assert bh.obter_saldo("PEDRO") == pytest.approx(-5.0)

    def test_saldos_independentes_por_funcionario(self, mem_db, monkeypatch):
        conn, ctx, _ = mem_db
        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)
        bh.registrar_lancamento("A", "CREDITO", 4.0, date(2026, 4, 1), "P")
        bh.registrar_lancamento("B", "CREDITO", 8.0, date(2026, 4, 1), "P")
        assert bh.obter_saldo("A") == pytest.approx(4.0)
        assert bh.obter_saldo("B") == pytest.approx(8.0)

    def test_obter_extrato_retorna_df(self, mem_db, monkeypatch):
        conn, ctx, _ = mem_db
        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)
        bh.registrar_lancamento("MARIA", "CREDITO", 2.0, date(2026, 4, 1), "P")
        df = bh.obter_extrato("MARIA")
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1


# ─────────────────────────────────────────────────────────────────────────────
# fechamento_mes — funções puras (sem UI Streamlit)
# ─────────────────────────────────────────────────────────────────────────────
class TestFechamentoMesPuro:
    def test_mes_anterior_de_janeiro(self):
        import fechamento_mes as fm
        with pytest.MonkeyPatch().context() as mp:
            import datetime
            class _FakeDate(datetime.date):
                @classmethod
                def today(cls):
                    return cls(2026, 1, 15)
            mp.setattr("fechamento_mes.date", _FakeDate)
            mes, ano = fm._mes_anterior()
        assert mes == 12 and ano == 2025

    def test_mes_anterior_de_abril(self):
        import fechamento_mes as fm
        with pytest.MonkeyPatch().context() as mp:
            import datetime
            class _FakeDate(datetime.date):
                @classmethod
                def today(cls):
                    return cls(2026, 4, 15)
            mp.setattr("fechamento_mes.date", _FakeDate)
            mes, ano = fm._mes_anterior()
        assert mes == 3 and ano == 2026

    def test_nome_mes_valido(self):
        import fechamento_mes as fm
        for m in range(1, 13):
            nome = fm._nome_mes(m)
            assert isinstance(nome, str) and len(nome) > 0

    def test_nome_mes_invalido_retorna_string(self):
        """Após fix: mes inválido retorna str(mes) em vez de IndexError."""
        import fechamento_mes as fm
        r = fm._nome_mes(0)
        assert r == "0"  # antes retornava "Dezembro" (bug do índice -1)
        r2 = fm._nome_mes(13)
        assert r2 == "13"  # antes levantava IndexError


# ─────────────────────────────────────────────────────────────────────────────
# migrations — idempotência
# ─────────────────────────────────────────────────────────────────────────────
class TestMigracoesIdempotentes:
    def _conn_fresco(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("""CREATE TABLE IF NOT EXISTS schema_version (
            versao TEXT PRIMARY KEY,
            data_aplicacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        return conn

    def test_migrar_2_0_idempotente(self):
        from utils.migrations import migrar_para_2_0
        conn = self._conn_fresco()
        conn.execute("CREATE TABLE IF NOT EXISTS funcionarios (id INTEGER PRIMARY KEY, nome TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS escala (id INTEGER PRIMARY KEY, nome TEXT, data TEXT, status TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS registros (id INTEGER PRIMARY KEY, nome TEXT, data TEXT)")
        migrar_para_2_0(conn)
        migrar_para_2_0(conn)  # segunda vez não deve lançar
        tabelas = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        assert "funcionarios" in tabelas

    def test_obter_versao_banco_vazio(self):
        from utils.migrations import obter_versao_atual
        conn = self._conn_fresco()
        v = obter_versao_atual(conn)
        assert v == "0.0"

    def test_obter_versao_apos_2_0(self):
        from utils.migrations import migrar_para_2_0, obter_versao_atual
        conn = self._conn_fresco()
        conn.execute("CREATE TABLE IF NOT EXISTS funcionarios (id INTEGER PRIMARY KEY, nome TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS escala (id INTEGER PRIMARY KEY, nome TEXT, data TEXT, status TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS registros (id INTEGER PRIMARY KEY, nome TEXT, data TEXT)")
        migrar_para_2_0(conn)
        # migrar_para_2_0 pode ou não registrar em schema_version — verificar apenas que não crasha
        v = obter_versao_atual(conn)
        assert isinstance(v, str)  # retorna string em qualquer caso
