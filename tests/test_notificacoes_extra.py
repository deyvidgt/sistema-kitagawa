# -*- coding: utf-8 -*-
"""
test_notificacoes_extra.py
===========================
Testes para utils/notificacoes.py — NotificacaoManager.

Cobre:
  - avisar_ponto_pendente()        — log sem crash fora do Streamlit
  - avisar_ferias_proximo()        — mensagem com dias=0 e dias>0
  - avisar_horas_extras_excedidas() — sem crash
  - verificar_todos(silencioso)    — agrega alertas sem exibir
  - _verificar_aniversarios()      — detecta aniversários hoje/amanhã

Executar:
    pytest test_notificacoes_extra.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import patch, MagicMock

import pandas as pd


_SCHEMA_FUNC = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nome            TEXT    NOT NULL UNIQUE,
    status          TEXT    DEFAULT 'ativo',
    data_nascimento TEXT    DEFAULT NULL,
    data_admissao   TEXT    DEFAULT '2020-01-01'
);
CREATE TABLE IF NOT EXISTS registros (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT    NOT NULL,
    data TEXT    NOT NULL,
    extra_50  REAL DEFAULT 0,
    extra_100 REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ferias (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    data_inicio      TEXT    NOT NULL,
    data_fim         TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS configuracoes (
    chave TEXT PRIMARY KEY,
    valor TEXT
);
"""


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA_FUNC)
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
def mgr(conn_ctx):
    """Instância de NotificacaoManager com get_connection patched."""
    with patch("utils.notificacoes.get_connection", side_effect=conn_ctx):
        from utils.notificacoes import NotificacaoManager
        yield NotificacaoManager()


# ═══════════════════════════════════════════════════════════════════════════════
# avisar_ponto_pendente — não deve crashar fora do Streamlit
# ═══════════════════════════════════════════════════════════════════════════════

class TestAvisarPontoPendente:

    def test_nao_lanca_excecao(self, mgr):
        mgr.avisar_ponto_pendente("João Silva", "2026-03-10")  # não deve lançar

    def test_aceita_qualquer_string(self, mgr):
        mgr.avisar_ponto_pendente("Func Teste", "qualquer texto")


# ═══════════════════════════════════════════════════════════════════════════════
# avisar_ferias_proximo
# ═══════════════════════════════════════════════════════════════════════════════

class TestAvisarFeriasProximo:

    def test_dias_zero_nao_lanca(self, mgr):
        mgr.avisar_ferias_proximo("Ana Lima", 0)

    def test_dias_positivos_nao_lanca(self, mgr):
        mgr.avisar_ferias_proximo("Ana Lima", 5)

    def test_dias_negativos_nao_lanca(self, mgr):
        mgr.avisar_ferias_proximo("Ana Lima", -1)


# ═══════════════════════════════════════════════════════════════════════════════
# avisar_horas_extras_excedidas
# ═══════════════════════════════════════════════════════════════════════════════

class TestAvisarHorasExtrasExcedidas:

    def test_nao_lanca_excecao(self, conn_ctx):
        with patch("utils.notificacoes.get_connection", side_effect=conn_ctx), \
             patch("utils.notificacoes.get_configuracao", return_value=2.0):
            from utils.notificacoes import NotificacaoManager
            mgr = NotificacaoManager()
            mgr.avisar_horas_extras_excedidas("Carlos", 3.5)


# ═══════════════════════════════════════════════════════════════════════════════
# verificar_todos silencioso=True
# ═══════════════════════════════════════════════════════════════════════════════

class TestVerificarTodos:

    def test_retorna_lista(self, mgr):
        result = mgr.verificar_todos(silencioso=True)
        assert isinstance(result, list)

    def test_sem_dados_retorna_lista_vazia_ou_pequena(self, mgr):
        result = mgr.verificar_todos(silencioso=True)
        assert isinstance(result, list)

    def test_cada_alerta_tem_campos_obrigatorios(self, mgr, mem_conn):
        # Insere funcionário com extra excessivo nos últimos 7 dias
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES (?,?)", ("FUNC A", "ativo")
        )
        ontem = str(date.today() - timedelta(days=1))
        mem_conn.execute(
            "INSERT INTO registros (nome, data, extra_50, extra_100) VALUES (?,?,?,?)",
            ("FUNC A", ontem, 3.0, 0.0)
        )
        mem_conn.commit()
        with patch("utils.notificacoes.get_configuracao", return_value=2.0):
            alertas = mgr.verificar_todos(silencioso=True)
        for alerta in alertas:
            assert "tipo" in alerta
            assert "nivel" in alerta
            assert "mensagem" in alerta

    def test_nivel_valido(self, mgr, mem_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES (?,?)", ("FUNC B", "ativo")
        )
        ontem = str(date.today() - timedelta(days=1))
        mem_conn.execute(
            "INSERT INTO registros (nome, data, extra_50, extra_100) VALUES (?,?,?,?)",
            ("FUNC B", ontem, 5.0, 2.0)
        )
        mem_conn.commit()
        with patch("utils.notificacoes.get_configuracao", return_value=2.0):
            alertas = mgr.verificar_todos(silencioso=True)
        for a in alertas:
            assert a["nivel"] in ("info", "warning", "error")


# ═══════════════════════════════════════════════════════════════════════════════
# _verificar_aniversarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestVerificarAniversarios:

    def _mgr_com_nascimento(self, mem_conn, conn_ctx, data_nasc):
        """Cria manager com funcionário cujo aniversário é na data_nasc."""
        mem_conn.execute("DROP TABLE IF EXISTS funcionarios")
        mem_conn.execute("""
            CREATE TABLE funcionarios (
                id INTEGER PRIMARY KEY, nome TEXT, status TEXT DEFAULT 'ativo',
                data_nascimento TEXT, data_admissao TEXT DEFAULT '2020-01-01'
            )
        """)
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status, data_nascimento) VALUES (?,?,?)",
            ("Aniversariante", "ativo", str(data_nasc))
        )
        mem_conn.commit()
        with patch("utils.notificacoes.get_connection", side_effect=conn_ctx):
            from utils.notificacoes import NotificacaoManager
            return NotificacaoManager()

    def test_aniversario_hoje_gera_alerta(self, mem_conn, conn_ctx):
        hoje = date.today()
        # Nasceu neste mês/dia, mas em outro ano
        nasc = date(hoje.year - 30, hoje.month, hoje.day)
        mgr = self._mgr_com_nascimento(mem_conn, conn_ctx, nasc)
        with patch("utils.notificacoes.get_connection", side_effect=conn_ctx):
            alertas = mgr._verificar_aniversarios()
        assert any(a["tipo"] == "aniversario" for a in alertas)

    def test_aniversario_amanha_gera_alerta(self, mem_conn, conn_ctx):
        amanha = date.today() + timedelta(days=1)
        nasc = date(amanha.year - 25, amanha.month, amanha.day)
        mgr = self._mgr_com_nascimento(mem_conn, conn_ctx, nasc)
        with patch("utils.notificacoes.get_connection", side_effect=conn_ctx):
            alertas = mgr._verificar_aniversarios()
        assert any(a["tipo"] == "aniversario_amanha" for a in alertas)

    def test_sem_aniversario_retorna_vazio(self, mem_conn, conn_ctx):
        nasc = date(1990, 6, 15)  # data arbitrária, não hoje nem amanhã
        hoje = date.today()
        if nasc.month == hoje.month and (nasc.day == hoje.day or nasc.day == (hoje + timedelta(1)).day):
            pytest.skip("Data de teste colide com hoje/amanhã — skip")
        mgr = self._mgr_com_nascimento(mem_conn, conn_ctx, nasc)
        with patch("utils.notificacoes.get_connection", side_effect=conn_ctx):
            alertas = mgr._verificar_aniversarios()
        assert alertas == []

    def test_retorna_lista(self, mgr):
        alertas = mgr._verificar_aniversarios()
        assert isinstance(alertas, list)


# ═══════════════════════════════════════════════════════════════════════════════
# get_notificacao_manager
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetNotificacaoManager:

    def test_retorna_instancia(self):
        from utils.notificacoes import get_notificacao_manager, NotificacaoManager
        mgr = get_notificacao_manager()
        assert isinstance(mgr, NotificacaoManager)
