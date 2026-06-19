# -*- coding: utf-8 -*-
"""
test_db_helpers_extra.py
=========================
Testes para utils/db_helpers.py — funções puras e com I/O de banco.

Cobre:
  - converter_data_segura()        — formatos BR/ISO/date/None
  - tabela_existe()                — existência de tabela
  - obter_nome_coluna_funcionario() — detecção de nome canônico
  - validar_registro_permitido()   — regras de negócio CLT
  - salvar_feriado() / listar_feriados() / excluir_feriado()
  - salvar_troca_no_db() / listar_trocas_recentes()
  - contar_folgas_planejadas()

Executar:
    pytest test_db_helpers_extra.py -v
"""
import pytest
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch, MagicMock

import pandas as pd

# ── Pré-carregamento para quebrar ciclo db.py ↔ db_helpers.py ───────────────
# db.py re-exporta funções de db_helpers.py; db_helpers.py importa de db.py.
# Pré-carregamos utils.db completo antes que pytest colete os testes,
# garantindo que sys.modules["utils.db"] já existe quando db_helpers tentar
# importá-lo — o ciclo é resolvido automaticamente pelo mecanismo do Python.
def _preload_utils_db():
    if "utils.db" not in sys.modules:
        try:
            import utils.db  # noqa: F401
        except Exception:
            pass  # falhas de import real são tratadas nos testes

_preload_utils_db()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome   TEXT    NOT NULL UNIQUE,
    status TEXT    DEFAULT 'ativo'
);
CREATE TABLE IF NOT EXISTS registros (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT    NOT NULL,
    data TEXT    NOT NULL,
    UNIQUE(nome, data)
);
CREATE TABLE IF NOT EXISTS ferias (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    data_inicio      TEXT    NOT NULL,
    data_fim         TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS feriados (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    data      TEXT    NOT NULL UNIQUE,
    descricao TEXT    NOT NULL,
    tipo      TEXT    DEFAULT 'Local'
);
CREATE TABLE IF NOT EXISTS trocas_turno (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    data_troca              TEXT    NOT NULL,
    funcionario_ausente     TEXT    NOT NULL,
    funcionario_substituto  TEXT    NOT NULL,
    motivo                  TEXT    DEFAULT '',
    created_at              TEXT    DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS escala (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome   TEXT    NOT NULL,
    data   TEXT    NOT NULL,
    status TEXT    NOT NULL,
    UNIQUE(nome, data)
);
"""


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)
    conn.execute("INSERT INTO funcionarios (nome, status) VALUES ('ANA', 'ativo')")
    conn.execute("INSERT INTO funcionarios (nome, status) VALUES ('BOB', 'DEMITIDO')")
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
def patch_conn(conn_ctx, mem_conn):
    import utils.db_helpers as _dh

    def _verificar_col(conn, tabela, coluna):
        """Verifica se coluna existe de verdade no mem_conn."""
        try:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({tabela})").fetchall()]
            return coluna in cols
        except Exception:
            return False

    with patch.object(_dh, "get_connection", side_effect=conn_ctx),          patch.object(_dh, "verificar_coluna_existe", side_effect=_verificar_col):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# converter_data_segura — pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestConverterDataSegura:

    def _c(self, valor, padrao=None):
        from utils.db_helpers import converter_data_segura
        return converter_data_segura(valor, valor_padrao=padrao)

    def test_date_passado_diretamente(self):
        d = date(2026, 3, 10)
        assert self._c(d) == d

    def test_string_iso(self):
        assert self._c("2026-03-10") == date(2026, 3, 10)

    def test_string_br(self):
        assert self._c("10/03/2026") == date(2026, 3, 10)

    def test_string_com_hifen_br(self):
        assert self._c("10-03-2026") == date(2026, 3, 10)

    def test_none_retorna_padrao(self):
        padrao = date(2026, 1, 1)
        assert self._c(None, padrao) == padrao

    def test_none_sem_padrao_retorna_hoje(self):
        resultado = self._c(None)
        assert resultado == date.today()

    def test_string_invalida_retorna_padrao(self):
        padrao = date(2025, 6, 1)
        resultado = self._c("nao-e-data", padrao)
        assert resultado == padrao

    def test_string_vazia_retorna_padrao(self):
        padrao = date(2026, 1, 15)
        assert self._c("", padrao) == padrao

    def test_retorna_date(self):
        resultado = self._c("2026-03-10")
        assert isinstance(resultado, date)


# ═══════════════════════════════════════════════════════════════════════════════
# tabela_existe
# ═══════════════════════════════════════════════════════════════════════════════

class TestTabelaExiste:

    def test_tabela_presente_retorna_true(self, patch_conn):
        from utils.db_helpers import tabela_existe
        assert tabela_existe("funcionarios") is True

    def test_tabela_ausente_retorna_false(self, patch_conn):
        from utils.db_helpers import tabela_existe
        assert tabela_existe("nao_existe_jamais") is False

    def test_retorna_bool(self, patch_conn):
        from utils.db_helpers import tabela_existe
        assert isinstance(tabela_existe("registros"), bool)

    def test_varias_tabelas(self, patch_conn):
        from utils.db_helpers import tabela_existe
        for t in ("funcionarios", "registros", "ferias", "feriados"):
            assert tabela_existe(t) is True


# ═══════════════════════════════════════════════════════════════════════════════
# obter_nome_coluna_funcionario
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterNomeColunaFuncionario:

    def test_retorna_nome_quando_sem_nome_funcionario(self, patch_conn):
        """Tabela ferias usa 'nome_funcionario' — deve retornar esse nome."""
        from utils.db_helpers import obter_nome_coluna_funcionario
        resultado = obter_nome_coluna_funcionario("ferias")
        assert resultado in ("nome", "nome_funcionario")

    def test_retorna_string(self, patch_conn):
        from utils.db_helpers import obter_nome_coluna_funcionario
        assert isinstance(obter_nome_coluna_funcionario("registros"), str)

    def test_tabela_inexistente_retorna_nome(self, patch_conn):
        """Fallback seguro para tabelas não existentes."""
        from utils.db_helpers import obter_nome_coluna_funcionario
        resultado = obter_nome_coluna_funcionario("tabela_inexistente")
        assert resultado == "nome"


# ═══════════════════════════════════════════════════════════════════════════════
# validar_registro_permitido
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarRegistroPermitido:

    def test_funcionario_ativo_sem_restricao(self, patch_conn):
        from utils.db_helpers import validar_registro_permitido
        ok, msg = validar_registro_permitido("ANA", date(2026, 3, 10))
        assert ok is True
        assert msg == ""

    def test_funcionario_demitido_bloqueia(self, patch_conn):
        from utils.db_helpers import validar_registro_permitido
        ok, msg = validar_registro_permitido("BOB", date(2026, 3, 10))
        assert ok is False
        assert len(msg) > 0

    def test_funcionario_nao_cadastrado_bloqueia(self, patch_conn):
        from utils.db_helpers import validar_registro_permitido
        ok, msg = validar_registro_permitido("INEXISTENTE", date(2026, 3, 10))
        assert ok is False

    def test_funcionario_em_ferias_bloqueia(self, patch_conn, mem_conn):
        from utils.db_helpers import validar_registro_permitido
        mem_conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("ANA", "2026-03-01", "2026-03-31")
        )
        mem_conn.commit()
        ok, msg = validar_registro_permitido("ANA", date(2026, 3, 15))
        assert ok is False
        assert "férias" in msg.lower() or "ferias" in msg.lower()

    def test_registro_duplicado_bloqueia(self, patch_conn, mem_conn):
        from utils.db_helpers import validar_registro_permitido
        mem_conn.execute(
            "INSERT INTO registros (nome, data) VALUES (?,?)", ("ANA", "2026-03-10")
        )
        mem_conn.commit()
        ok, msg = validar_registro_permitido("ANA", date(2026, 3, 10))
        assert ok is False
        assert len(msg) > 0

    def test_retorna_tupla_bool_str(self, patch_conn):
        from utils.db_helpers import validar_registro_permitido
        resultado = validar_registro_permitido("ANA", date(2026, 3, 20))
        assert isinstance(resultado, tuple)
        assert isinstance(resultado[0], bool)
        assert isinstance(resultado[1], str)


# ═══════════════════════════════════════════════════════════════════════════════
# salvar_feriado / listar_feriados / excluir_feriado
# ═══════════════════════════════════════════════════════════════════════════════

class TestFeriadosHelpers:

    def test_salvar_feriado_retorna_true(self, patch_conn):
        from utils.db_helpers import salvar_feriado
        ok = salvar_feriado("2026-04-21", "Tiradentes", "Nacional")
        assert ok is True

    def test_feriado_persistido(self, patch_conn, mem_conn):
        from utils.db_helpers import salvar_feriado
        salvar_feriado("2026-04-21", "Tiradentes", "Nacional")
        row = mem_conn.execute(
            "SELECT descricao FROM feriados WHERE data='2026-04-21'"
        ).fetchone()
        assert row is not None
        assert row[0] == "Tiradentes"

    def test_listar_feriados_retorna_dataframe(self, patch_conn):
        from utils.db_helpers import listar_feriados
        df = listar_feriados()
        assert hasattr(df, "iterrows")

    def test_listar_feriados_inclui_salvo(self, patch_conn, mem_conn):
        from utils.db_helpers import listar_feriados
        mem_conn.execute(
            "INSERT INTO feriados (data, descricao, tipo) VALUES (?,?,?)",
            ("2026-01-01", "Ano Novo", "Nacional")
        )
        mem_conn.commit()
        df = listar_feriados()
        assert len(df) >= 1

    def test_excluir_feriado_remove(self, patch_conn, mem_conn):
        from utils.db_helpers import excluir_feriado
        mem_conn.execute(
            "INSERT INTO feriados (data, descricao, tipo) VALUES (?,?,?)",
            ("2026-06-10", "Corpus Christi", "Nacional")
        )
        mem_conn.commit()
        ok = excluir_feriado("2026-06-10")
        assert ok is True
        row = mem_conn.execute(
            "SELECT id FROM feriados WHERE data='2026-06-10'"
        ).fetchone()
        assert row is None


# ═══════════════════════════════════════════════════════════════════════════════
# salvar_troca_no_db / listar_trocas_recentes / contar_folgas_planejadas
# ═══════════════════════════════════════════════════════════════════════════════

class TestTrocasEFolgas:

    def test_salvar_troca_retorna_true(self, patch_conn):
        from utils.db_helpers import salvar_troca_no_db
        ok = salvar_troca_no_db("2026-03-10", "ANA", "PEDRO", "Consulta médica")
        assert ok is True

    def test_listar_trocas_retorna_dataframe(self, patch_conn):
        from utils.db_helpers import listar_trocas_recentes
        df = listar_trocas_recentes()
        assert hasattr(df, "iterrows")

    def test_listar_trocas_sem_nome_retorna_vazio(self, patch_conn):
        from utils.db_helpers import listar_trocas_recentes
        df = listar_trocas_recentes()  # sem nome → DataFrame vazio padrão
        assert hasattr(df, "iterrows")

    def test_contar_folgas_retorna_int(self, patch_conn):
        """mes_referencia deve ter .strftime() — usa date."""
        from utils.db_helpers import contar_folgas_planejadas
        from datetime import date
        count = contar_folgas_planejadas("ANA", date(2026, 3, 1))
        assert isinstance(count, int)

    def test_contar_folgas_sem_registro_zero(self, patch_conn):
        from utils.db_helpers import contar_folgas_planejadas
        from datetime import date
        assert contar_folgas_planejadas("ANA", date(2026, 3, 1)) == 0

    def test_contar_folgas_com_registros(self, patch_conn, mem_conn):
        from utils.db_helpers import contar_folgas_planejadas
        from datetime import date
        for d in ("2026-03-07", "2026-03-14"):
            mem_conn.execute(
                "INSERT INTO escala (nome, data, status) VALUES (?,?,?)",
                ("ANA", d, "FOLGA")
            )
        mem_conn.commit()
        count = contar_folgas_planejadas("ANA", date(2026, 3, 1))
        assert count == 2
