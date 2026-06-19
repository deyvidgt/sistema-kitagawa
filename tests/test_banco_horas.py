# -*- coding: utf-8 -*-
"""
tests/test_banco_horas.py
Tests for utils/banco_horas.py

Run:
    pytest tests/test_banco_horas.py -v
"""
import sqlite3
import pytest
import pandas as pd
from datetime import date, timedelta
from contextlib import contextmanager
from unittest.mock import patch


# ── Fixture: banco SQLite em memória ────────────────────────────────────────

@pytest.fixture(autouse=True)
def banco_em_memoria(monkeypatch):
    """
    Redireciona get_connection para um banco em memória com esquema mínimo.
    """
    conn_global = sqlite3.connect(":memory:", check_same_thread=False)
    conn_global.executescript("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            nome    TEXT UNIQUE NOT NULL,
            funcao  TEXT DEFAULT '',
            equipe  TEXT DEFAULT '',
            status  TEXT DEFAULT 'ativo'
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
        CREATE TABLE IF NOT EXISTS registros (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            nome       TEXT    NOT NULL,
            data       TEXT    NOT NULL,
            extra_50   REAL    DEFAULT 0,
            extra_100  REAL    DEFAULT 0,
            UNIQUE(nome, data)
        );
        CREATE INDEX IF NOT EXISTS idx_bh_func_data
        ON banco_horas (nome_funcionario, data);
        INSERT INTO funcionarios (nome, funcao, equipe, status) VALUES
            ('JOAO SILVA', 'OPERADOR', 'A', 'ativo'),
            ('MARIA COSTA', 'ANALISTA', 'B', 'ativo'),
            ('PEDRO INATIVO', 'AJUDANTE', 'C', 'inativo');
    """)
    conn_global.commit()

    @contextmanager
    def _fake_get_connection():
        try:
            yield conn_global
            conn_global.commit()
        except Exception:
            conn_global.rollback()
            raise

    monkeypatch.setattr("utils.banco_horas.get_connection", _fake_get_connection)
    yield conn_global
    conn_global.close()


# ── Tests: obter_saldo ───────────────────────────────────────────────────────

class TestObterSaldo:

    def test_saldo_zero_sem_lancamentos(self):
        from utils.banco_horas import obter_saldo
        assert obter_saldo("JOAO SILVA") == 0.0

    def test_saldo_apos_credito(self, banco_em_memoria):
        from utils.banco_horas import obter_saldo, registrar_lancamento
        registrar_lancamento("JOAO SILVA", "CREDITO", 4.0, date(2026, 3, 1))
        assert obter_saldo("JOAO SILVA") == 4.0

    def test_saldo_apos_credito_e_debito(self, banco_em_memoria):
        from utils.banco_horas import obter_saldo, registrar_lancamento
        registrar_lancamento("JOAO SILVA", "CREDITO", 8.0, date(2026, 3, 1))
        registrar_lancamento("JOAO SILVA", "DEBITO",  3.0, date(2026, 3, 5))
        assert obter_saldo("JOAO SILVA") == 5.0

    def test_saldo_negativo_possivel(self, banco_em_memoria):
        from utils.banco_horas import obter_saldo, registrar_lancamento
        registrar_lancamento("JOAO SILVA", "CREDITO", 2.0, date(2026, 3, 1))
        registrar_lancamento("JOAO SILVA", "DEBITO",  5.0, date(2026, 3, 5))
        assert obter_saldo("JOAO SILVA") == -3.0

    def test_saldo_funcionario_inexistente_retorna_zero(self):
        from utils.banco_horas import obter_saldo
        assert obter_saldo("NOME QUE NAO EXISTE") == 0.0

    def test_saldos_independentes_por_funcionario(self, banco_em_memoria):
        from utils.banco_horas import obter_saldo, registrar_lancamento
        registrar_lancamento("JOAO SILVA",  "CREDITO", 10.0, date(2026, 3, 1))
        registrar_lancamento("MARIA COSTA", "CREDITO",  3.0, date(2026, 3, 1))
        assert obter_saldo("JOAO SILVA")  == 10.0
        assert obter_saldo("MARIA COSTA") ==  3.0


# ── Tests: registrar_lancamento ──────────────────────────────────────────────

class TestRegistrarLancamento:

    def test_credito_retorna_true(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento
        ok = registrar_lancamento("JOAO SILVA", "CREDITO", 2.0, date(2026, 3, 1))
        assert ok is True

    def test_debito_retorna_true(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento
        ok = registrar_lancamento("JOAO SILVA", "DEBITO", 1.5, date(2026, 3, 2))
        assert ok is True

    def test_lancamento_persiste_no_banco(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento
        registrar_lancamento("MARIA COSTA", "CREDITO", 3.5, date(2026, 3, 3),
                             descricao="Hora extra feriado", aprovado_por="GESTOR")
        row = banco_em_memoria.execute(
            "SELECT tipo, horas, descricao FROM banco_horas WHERE nome_funcionario='MARIA COSTA'"
        ).fetchone()
        assert row is not None
        assert row[0] == "CREDITO"
        assert row[1] == 3.5
        assert "feriado" in row[2].lower()

    def test_horas_fracionadas_aceitas(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento, obter_saldo
        registrar_lancamento("JOAO SILVA", "CREDITO", 0.25, date(2026, 3, 4))
        assert obter_saldo("JOAO SILVA") == pytest.approx(0.25)

    def test_acumulacao_de_varios_creditos(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento, obter_saldo
        for i in range(5):
            registrar_lancamento("JOAO SILVA", "CREDITO", 1.0, date(2026, 3, i + 1))
        assert obter_saldo("JOAO SILVA") == 5.0

    def test_referencia_id_armazenada(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento
        registrar_lancamento("JOAO SILVA", "CREDITO", 2.0, date(2026, 3, 1), referencia_id=42)
        row = banco_em_memoria.execute(
            "SELECT referencia_id FROM banco_horas WHERE nome_funcionario='JOAO SILVA'"
        ).fetchone()
        assert row[0] == 42


# ── Tests: obter_extrato ─────────────────────────────────────────────────────

class TestObterExtrato:

    def test_extrato_vazio_retorna_dataframe(self, banco_em_memoria):
        from utils.banco_horas import obter_extrato
        df = obter_extrato("JOAO SILVA")
        assert isinstance(df, pd.DataFrame)

    def test_extrato_com_lancamentos(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento, obter_extrato
        registrar_lancamento("JOAO SILVA", "CREDITO", 4.0, date(2026, 3, 1))
        registrar_lancamento("JOAO SILVA", "DEBITO",  2.0, date(2026, 3, 2))
        df = obter_extrato("JOAO SILVA")
        assert len(df) == 2

    def test_extrato_colunas_obrigatorias(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento, obter_extrato
        registrar_lancamento("JOAO SILVA", "CREDITO", 1.0, date(2026, 3, 1))
        df = obter_extrato("JOAO SILVA")
        for col in ("id", "data", "tipo", "horas", "origem"):
            assert col in df.columns, f"Coluna '{col}' ausente no extrato"

    def test_extrato_ordenado_por_data_desc(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento, obter_extrato
        registrar_lancamento("JOAO SILVA", "CREDITO", 1.0, date(2026, 3, 1))
        registrar_lancamento("JOAO SILVA", "CREDITO", 2.0, date(2026, 3, 15))
        df = obter_extrato("JOAO SILVA")
        assert df.iloc[0]["data"] >= df.iloc[1]["data"]


# ── Tests: obter_saldos_todos ────────────────────────────────────────────────

class TestObterSaldosTodos:

    def test_retorna_dataframe(self, banco_em_memoria):
        from utils.banco_horas import obter_saldos_todos
        df = obter_saldos_todos()
        assert isinstance(df, pd.DataFrame)

    def test_inclui_so_ativos(self, banco_em_memoria):
        from utils.banco_horas import obter_saldos_todos
        df = obter_saldos_todos()
        nomes = df["nome"].tolist()
        assert "PEDRO INATIVO" not in nomes

    def test_saldo_correto_na_visao_geral(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento, obter_saldos_todos
        registrar_lancamento("JOAO SILVA",  "CREDITO", 6.0, date(2026, 3, 1))
        registrar_lancamento("JOAO SILVA",  "DEBITO",  2.0, date(2026, 3, 5))
        registrar_lancamento("MARIA COSTA", "CREDITO", 3.0, date(2026, 3, 1))
        # ✅ FIX: obter_saldos_todos tem @st.cache_data(ttl=120).
        # Chamadas anteriores no mesmo processo podem retornar resultado em cache
        # com banco vazio. Limpa o cache antes de consultar.
        try:
            obter_saldos_todos.clear()
        except AttributeError:
            pass
        df = obter_saldos_todos()
        saldo_joao  = float(df[df["nome"] == "JOAO SILVA"]["saldo_horas"].iloc[0])
        saldo_maria = float(df[df["nome"] == "MARIA COSTA"]["saldo_horas"].iloc[0])
        assert saldo_joao  == pytest.approx(4.0)
        assert saldo_maria == pytest.approx(3.0)


# ── Tests: creditos_vencendo ─────────────────────────────────────────────────

class TestCreditosVencendo:

    def test_credito_antigo_aparece(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento, creditos_vencendo
        data_velha = date.today() - timedelta(days=200)
        registrar_lancamento("JOAO SILVA", "CREDITO", 5.0, data_velha)
        df = creditos_vencendo(180)
        assert len(df) >= 1

    def test_credito_recente_nao_aparece(self, banco_em_memoria):
        from utils.banco_horas import registrar_lancamento, creditos_vencendo
        data_recente = date.today() - timedelta(days=30)
        registrar_lancamento("JOAO SILVA", "CREDITO", 5.0, data_recente)
        df = creditos_vencendo(180)
        # só o crédito antigo (se houver); o recente não deve aparecer
        datas = pd.to_datetime(df["data"]).dt.date.tolist()
        assert data_recente not in datas

    def test_retorna_dataframe_vazio_sem_criticos(self, banco_em_memoria):
        from utils.banco_horas import creditos_vencendo
        df = creditos_vencendo(180)
        assert isinstance(df, pd.DataFrame)


# ── Tests: importar_extras_do_ponto ─────────────────────────────────────────

class TestImportarExtrasNoPonto:

    def _inserir_registros(self, conn, nome, mes_ano_pairs):
        for data_str, e50, e100 in mes_ano_pairs:
            conn.execute(
                "INSERT OR IGNORE INTO registros (nome, data, extra_50, extra_100) VALUES (?,?,?,?)",
                (nome, data_str, e50, e100)
            )
        conn.commit()

    def test_importa_lancamentos_novos(self, banco_em_memoria):
        from utils.banco_horas import importar_extras_do_ponto, obter_saldo
        self._inserir_registros(banco_em_memoria, "JOAO SILVA", [
            ("2026-03-03", 1.0, 0.0),
            ("2026-03-04", 0.5, 0.5),
        ])
        n = importar_extras_do_ponto("JOAO SILVA", 3, 2026)
        assert n == 2
        assert obter_saldo("JOAO SILVA") == pytest.approx(2.0)

    def test_nao_duplica_ja_importados(self, banco_em_memoria):
        from utils.banco_horas import importar_extras_do_ponto
        self._inserir_registros(banco_em_memoria, "JOAO SILVA", [
            ("2026-03-03", 2.0, 0.0),
        ])
        n1 = importar_extras_do_ponto("JOAO SILVA", 3, 2026)
        n2 = importar_extras_do_ponto("JOAO SILVA", 3, 2026)  # segunda chamada
        assert n1 == 1
        assert n2 == 0  # não reimporta

    def test_sem_extras_retorna_zero(self, banco_em_memoria):
        from utils.banco_horas import importar_extras_do_ponto
        self._inserir_registros(banco_em_memoria, "JOAO SILVA", [
            ("2026-03-03", 0.0, 0.0),
        ])
        n = importar_extras_do_ponto("JOAO SILVA", 3, 2026)
        assert n == 0

    def test_mes_sem_registros_retorna_zero(self, banco_em_memoria):
        from utils.banco_horas import importar_extras_do_ponto
        n = importar_extras_do_ponto("JOAO SILVA", 2, 2026)  # fevereiro sem registros
        assert n == 0


# ── Exportação CSV — Saldos ──────────────────────────────────────────────────
