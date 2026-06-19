# -*- coding: utf-8 -*-
"""
tests/test_db.py
Testes unitários para utils/db.py usando banco SQLite em memória.

Executar:
    pytest tests/test_db.py -v
"""
import pytest
import sqlite3
from datetime import date
from unittest.mock import patch, MagicMock
from contextlib import contextmanager


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURE: banco em memória — isolado, sem tocar no banco de produção
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    """Conexão SQLite em memória com schema mínimo para os testes."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            funcao TEXT DEFAULT '',
            salario_base REAL DEFAULT 0.0,
            turno TEXT DEFAULT 'T.A',
            equipe TEXT DEFAULT 'A',
            tipo_escala TEXT DEFAULT '5x2',
            data_admissao TEXT,
            data_inicio_escala TEXT,
            status TEXT DEFAULT 'Ativo',
            cpf TEXT,
            matricula TEXT,
            contratado_proprietario TEXT DEFAULT '',
            data_demissao TEXT,
            telefone TEXT,
            tipo_contrato TEXT DEFAULT 'CLT',
            data_fim_experiencia TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT,
            saida TEXT,
            almoco_ida TEXT,
            almoco_retorno TEXT,
            normal REAL DEFAULT 0,
            extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0,
            adicional_noturno REAL DEFAULT 0,
            total_horas REAL DEFAULT 0,
            intervalo REAL DEFAULT 0,
            observacao TEXT DEFAULT '',
            created_at TEXT,
            updated_at TEXT,
            UNIQUE(nome, data)
        );
        CREATE TABLE IF NOT EXISTS registros_ponto (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT,
            saida TEXT,
            almoco_ida TEXT,
            almoco_retorno TEXT,
            normal REAL DEFAULT 0,
            extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0,
            adicional_noturno REAL DEFAULT 0,
            total_horas REAL DEFAULT 0,
            intervalo REAL DEFAULT 0,
            observacao TEXT DEFAULT '',
            created_at TEXT,
            updated_at TEXT,
            UNIQUE(nome, data)
        );
        CREATE TABLE IF NOT EXISTS ferias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data_inicio TEXT NOT NULL,
            data_fim TEXT NOT NULL,
            observacao TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS configuracoes (
            chave TEXT PRIMARY KEY,
            valor TEXT,
            descricao TEXT,
            tipo TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)
    yield conn
    conn.close()


@pytest.fixture
def conn_patch(mem_conn):
    """
    Substitui get_connection() pelo banco em memória via patch.
    Cobre tanto utils.db quanto utils.db_registros, pois db_registros
    importa get_connection diretamente de utils.db e usa seu próprio ref.
    """
    @contextmanager
    def _fake_conn():
        try:
            yield mem_conn
            mem_conn.commit()
        except Exception:
            mem_conn.rollback()
            raise

    with patch("utils.db.get_connection", side_effect=_fake_conn),          patch("utils.db_registros.get_connection", side_effect=_fake_conn):
        yield mem_conn


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: verificar_coluna_existe
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarColunaExiste:
    def test_coluna_existente_retorna_true(self, mem_conn):
        from utils.db import verificar_coluna_existe
        assert verificar_coluna_existe(mem_conn, "funcionarios", "nome") is True

    def test_coluna_inexistente_retorna_false(self, mem_conn):
        from utils.db import verificar_coluna_existe
        assert verificar_coluna_existe(mem_conn, "funcionarios", "coluna_fantasma") is False

    def test_tabela_inexistente_retorna_false(self, mem_conn):
        from utils.db import verificar_coluna_existe
        assert verificar_coluna_existe(mem_conn, "tabela_que_nao_existe", "nome") is False


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: adicionar_coluna_se_nao_existe
# ─────────────────────────────────────────────────────────────────────────────

class TestAdicionarColuna:
    def test_adiciona_coluna_nova(self, mem_conn):
        from utils.db import adicionar_coluna_se_nao_existe, verificar_coluna_existe
        adicionou = adicionar_coluna_se_nao_existe(mem_conn, "funcionarios", "nova_col", "TEXT", "padrao")
        assert adicionou is True
        assert verificar_coluna_existe(mem_conn, "funcionarios", "nova_col") is True

    def test_nao_adiciona_coluna_existente(self, mem_conn):
        from utils.db import adicionar_coluna_se_nao_existe
        adicionou = adicionar_coluna_se_nao_existe(mem_conn, "funcionarios", "nome", "TEXT")
        assert adicionou is False  # já existe

    def test_adiciona_com_default_numerico(self, mem_conn):
        from utils.db import adicionar_coluna_se_nao_existe, verificar_coluna_existe
        adicionar_coluna_se_nao_existe(mem_conn, "registros", "col_real", "REAL", 0.0)
        assert verificar_coluna_existe(mem_conn, "registros", "col_real") is True


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: inserir_registro
# ─────────────────────────────────────────────────────────────────────────────

class TestInserirRegistro:
    """
    inserir_registro() tem assinatura: (conn, dados: dict) -> bool
    O conn vem de get_connection() patcheado pelo fixture conn_patch.
    """

    def _dados(self, **overrides):
        base = dict(
            nome="JOÃO DA SILVA", data=str(date(2026, 3, 10)),
            entrada="08:00", saida="17:00",
            almoco_ida="12:00", almoco_retorno="13:00",
            normal=8.0, extra_50=0.0, extra_100=0.0,
            adicional_noturno=0.0, total_horas=8.0,
        )
        base.update(overrides)
        return base

    def test_insere_registro_basico(self, conn_patch):
        from utils.db_registros import inserir_registro
        ok = inserir_registro(conn_patch, self._dados())
        assert ok is True

    def test_registro_duplicado_nao_duplica(self, conn_patch, mem_conn):
        from utils.db_registros import inserir_registro
        dados = self._dados(nome="MARIA", data="2026-03-10",
                            entrada="07:00", saida="16:00")
        inserir_registro(conn_patch, dados)
        ok = inserir_registro(conn_patch, dados)
        assert ok is True
        count = mem_conn.execute(
            "SELECT COUNT(*) FROM registros WHERE nome='MARIA' AND data='2026-03-10'"
        ).fetchone()[0]
        assert count == 1

    def test_insere_sem_almoco(self, conn_patch):
        from utils.db_registros import inserir_registro
        ok = inserir_registro(conn_patch, self._dados(
            nome="CARLOS", data="2026-03-11",
            entrada="22:00", saida="06:00",
            almoco_ida=None, almoco_retorno=None,
            adicional_noturno=1.6,
        ))
        assert ok is True


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: calcular_jornada (db.py)
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularJornada:
    def test_jornada_normal_8h(self):
        from utils.db import calcular_jornada
        row = {"entrada": "08:00", "saida": "17:00", "almoco_ida": "12:00", "almoco_retorno": "13:00"}
        total, extra = calcular_jornada(row)
        assert total == 8.0
        assert extra == 0.0

    def test_jornada_com_2h_extra(self):
        from utils.db import calcular_jornada
        row = {"entrada": "08:00", "saida": "19:00", "almoco_ida": "12:00", "almoco_retorno": "13:00"}
        total, extra = calcular_jornada(row)
        assert total == 10.0
        assert extra == 2.0

    def test_jornada_sem_almoco_desconto_automatico(self):
        """Sem almoco_ida/retorno e >= 4h → desconta 1h automaticamente."""
        from utils.db import calcular_jornada
        row = {"entrada": "08:00", "saida": "17:00", "almoco_ida": None, "almoco_retorno": None}
        total, extra = calcular_jornada(row)
        assert total == 8.0  # 9h brutas - 1h automático

    def test_jornada_noturna_virada_de_dia(self):
        """Turno noturno: saída < entrada → trata virada de dia corretamente."""
        from utils.db import calcular_jornada
        row = {"entrada": "22:00", "saida": "06:00", "almoco_ida": None, "almoco_retorno": None}
        total, extra = calcular_jornada(row)
        assert total == 7.0  # 8h brutas - 1h automático

    def test_jornada_dados_invalidos_retorna_zero(self):
        """Hora inválida deve retornar 0,0 sem lançar exceção."""
        from utils.db import calcular_jornada
        row = {"entrada": "INVALIDO", "saida": "17:00", "almoco_ida": None, "almoco_retorno": None}
        total, extra = calcular_jornada(row)
        assert total == 0.0
        assert extra == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: verificar_se_e_ferias
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarFerias:
    def test_data_dentro_do_periodo_de_ferias(self, conn_patch, mem_conn):
        mem_conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("ANA", "2026-07-01", "2026-07-30")
        )
        mem_conn.commit()
        from utils.db import verificar_se_e_ferias
        assert verificar_se_e_ferias("ANA", "2026-07-15") is True

    def test_data_fora_do_periodo_de_ferias(self, conn_patch, mem_conn):
        from utils.db import verificar_se_e_ferias
        assert verificar_se_e_ferias("ANA", "2026-08-01") is False

    def test_funcionario_sem_ferias(self, conn_patch):
        from utils.db import verificar_se_e_ferias
        assert verificar_se_e_ferias("FUNCIONARIO_SEM_FERIAS", "2026-03-10") is False
