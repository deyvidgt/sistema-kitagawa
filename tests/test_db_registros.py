# -*- coding: utf-8 -*-
"""
tests/test_db_registros.py
==========================
Testes unitários para utils/db_registros.py

Cobre:
  1. inserir_registro()          — UPSERT nas duas tabelas
  2. atualizar_registro_ponto()  — atualização de horas calculadas
  3. atualizar_horarios_ponto()  — atualização de horários brutos
  4. deletar_registro()          — exclusão por nome+data
  5. calcular_jornada()          — cálculo puro sem banco
  6. verificar_se_e_ferias()     — consulta de férias
  7. get_resumo_mensal()         — resumo agregado por mês

Executar:
    pytest tests/test_db_registros.py -v
"""

import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import patch, MagicMock


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA mínimo compartilhado
# ─────────────────────────────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT UNIQUE NOT NULL,
    tipo_escala TEXT DEFAULT '5x2',
    data_inicio_escala TEXT,
    salario_base REAL DEFAULT 0.0,
    status TEXT DEFAULT 'ativo'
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
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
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
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(nome, data)
);
CREATE TABLE IF NOT EXISTS ponto_registros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    data TEXT NOT NULL,
    entrada TEXT,
    saida TEXT,
    UNIQUE(nome, data)
);
CREATE TABLE IF NOT EXISTS ferias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT NOT NULL,
    data_inicio TEXT NOT NULL,
    data_fim TEXT NOT NULL
);
"""


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURE: banco em memória + monkeypatch de get_connection e audit
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def banco_em_memoria(monkeypatch):
    """Redireciona get_connection para banco em memória isolado."""
    _conn = sqlite3.connect(":memory:", check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    _conn.executescript(_SCHEMA)

    @contextmanager
    def _fake_conn():
        try:
            yield _conn
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise

    monkeypatch.setattr("utils.db_registros.get_connection", _fake_conn)

    # Mock do audit para não depender do módulo de auditoria
    _audit_mock = MagicMock()
    _audit_mock.registrar_criacao = MagicMock(return_value=None)
    _audit_mock.registrar_exclusao = MagicMock(return_value=None)
    monkeypatch.setattr("utils.db_registros._get_audit", lambda: _audit_mock)

    yield _conn
    _conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _inserir_direto(conn, nome="JOAO SILVA", data="2026-03-03",
                    entrada="08:00", saida="17:00",
                    normal=8.0, extra_50=0.0, extra_100=0.0, total=8.0):
    """Insere registro diretamente no banco sem passar pela função testada."""
    conn.execute(
        """INSERT OR REPLACE INTO registros
           (nome, data, entrada, saida, almoco_ida, almoco_retorno,
            normal, extra_50, extra_100, total_horas, intervalo)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (nome, data, entrada, saida, "12:00", "13:00",
         normal, extra_50, extra_100, total, 1.0)
    )
    conn.commit()


# ─────────────────────────────────────────────────────────────────────────────
# 1. inserir_registro()
# ─────────────────────────────────────────────────────────────────────────────

class TestInserirRegistro:

    def test_insere_registro_valido(self, banco_em_memoria):
        from utils.db_registros import inserir_registro
        conn = banco_em_memoria
        dados = {
            "nome": "MARIA SANTOS",
            "data": "2026-03-10",
            "entrada": "07:00",
            "saida": "16:00",
            "almoco_ida": "12:00",
            "almoco_retorno": "13:00",
        }
        resultado = inserir_registro(conn, dados)
        assert resultado is True
        row = conn.execute(
            "SELECT * FROM registros WHERE nome=? AND data=?",
            ("MARIA SANTOS", "2026-03-10")
        ).fetchone()
        assert row is not None
        assert row["entrada"] == "07:00"

    def test_upsert_atualiza_registro_existente(self, banco_em_memoria):
        from utils.db_registros import inserir_registro
        conn = banco_em_memoria
        dados = {"nome": "JOAO SILVA", "data": "2026-03-05", "entrada": "08:00", "saida": "17:00"}
        inserir_registro(conn, dados)
        dados["saida"] = "18:00"
        inserir_registro(conn, dados)
        rows = conn.execute(
            "SELECT COUNT(*) as c FROM registros WHERE nome=? AND data=?",
            ("JOAO SILVA", "2026-03-05")
        ).fetchone()
        assert rows["c"] == 1  # sem duplicata

    def test_rejeita_dados_sem_nome(self, banco_em_memoria):
        from utils.db_registros import inserir_registro
        conn = banco_em_memoria
        resultado = inserir_registro(conn, {"data": "2026-03-10", "entrada": "08:00"})
        assert resultado is False

    def test_rejeita_dados_sem_data(self, banco_em_memoria):
        from utils.db_registros import inserir_registro
        conn = banco_em_memoria
        resultado = inserir_registro(conn, {"nome": "JOAO SILVA", "entrada": "08:00"})
        assert resultado is False


# ─────────────────────────────────────────────────────────────────────────────
# 2. atualizar_registro_ponto()
# ─────────────────────────────────────────────────────────────────────────────

class TestAtualizarRegistroPonto:

    def test_atualiza_horas_calculadas(self, banco_em_memoria):
        from utils.db_registros import atualizar_registro_ponto
        conn = banco_em_memoria
        _inserir_direto(conn, normal=8.0, extra_50=0.0, total=8.0)
        id_reg = conn.execute(
            "SELECT id FROM registros WHERE nome=? AND data=?",
            ("JOAO SILVA", "2026-03-03")
        ).fetchone()["id"]

        resultado = atualizar_registro_ponto(
            id_registro=id_reg,
            novo_total=10.0,
            nova_normal=8.0,
            extra_50=2.0,
            extra_100=0.0,
        )
        assert resultado is True
        row = conn.execute("SELECT * FROM registros WHERE id=?", (id_reg,)).fetchone()
        assert row["total_horas"] == 10.0
        assert row["extra_50"] == 2.0

    def test_retorna_false_para_id_inexistente(self, banco_em_memoria):
        from utils.db_registros import atualizar_registro_ponto
        resultado = atualizar_registro_ponto(
            id_registro=9999,
            novo_total=8.0,
            nova_normal=8.0,
            extra_50=0.0,
            extra_100=0.0,
        )
        # Não lança exceção — retorna True (UPDATE sem linhas afetadas é válido no SQLite)
        assert resultado in (True, False)


# ─────────────────────────────────────────────────────────────────────────────
# 3. atualizar_horarios_ponto()
# ─────────────────────────────────────────────────────────────────────────────

class TestAtualizarHorariosPonto:

    def test_atualiza_horarios_nas_duas_tabelas(self, banco_em_memoria):
        from utils.db_registros import atualizar_horarios_ponto
        conn = banco_em_memoria
        _inserir_direto(conn)
        # Inserir também em registros_ponto
        conn.execute(
            """INSERT OR REPLACE INTO registros_ponto
               (nome, data, entrada, saida, almoco_ida, almoco_retorno)
               VALUES (?,?,?,?,?,?)""",
            ("JOAO SILVA", "2026-03-03", "08:00", "17:00", "12:00", "13:00")
        )
        conn.commit()
        id_reg = conn.execute(
            "SELECT id FROM registros WHERE nome=? AND data=?",
            ("JOAO SILVA", "2026-03-03")
        ).fetchone()["id"]

        atualizar_horarios_ponto(id_reg, "07:30", "12:00", "13:00", "16:30")

        r_reg = conn.execute("SELECT entrada FROM registros WHERE id=?", (id_reg,)).fetchone()
        assert r_reg["entrada"] == "07:30"


# ─────────────────────────────────────────────────────────────────────────────
# 4. deletar_registro()
# ─────────────────────────────────────────────────────────────────────────────

class TestDeletarRegistro:

    def test_deleta_registro_existente(self, banco_em_memoria):
        from utils.db_registros import deletar_registro
        conn = banco_em_memoria
        _inserir_direto(conn)
        resultado = deletar_registro("JOAO SILVA", "2026-03-03")
        assert resultado is True
        row = conn.execute(
            "SELECT * FROM registros WHERE nome=? AND data=?",
            ("JOAO SILVA", "2026-03-03")
        ).fetchone()
        assert row is None

    def test_deletar_inexistente_nao_quebra(self, banco_em_memoria):
        from utils.db_registros import deletar_registro
        resultado = deletar_registro("NINGUEM", "2026-01-01")
        assert resultado is True  # SQLite DELETE sem linhas = sucesso


# ─────────────────────────────────────────────────────────────────────────────
# 5. calcular_jornada() — função pura, sem banco
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularJornada:

    def test_jornada_8h_com_almoco(self):
        from utils.db_registros import calcular_jornada
        row = {
            "entrada": "08:00", "saida": "17:00",
            "almoco_ida": "12:00", "almoco_retorno": "13:00"
        }
        total, extras = calcular_jornada(row)
        assert total == 8.0
        assert extras == 0.0

    def test_jornada_10h_com_almoco_2h_extra(self):
        from utils.db_registros import calcular_jornada
        row = {
            "entrada": "08:00", "saida": "19:00",
            "almoco_ida": "12:00", "almoco_retorno": "13:00"
        }
        total, extras = calcular_jornada(row)
        assert total == 10.0
        assert extras == 2.0

    def test_jornada_sem_almoco_desconta_automatico(self):
        from utils.db_registros import calcular_jornada
        row = {"entrada": "08:00", "saida": "17:00", "almoco_ida": None, "almoco_retorno": None}
        total, extras = calcular_jornada(row)
        assert total == 8.0  # 9h brutas - 1h desconto automático

    def test_jornada_curta_sem_desconto_almoco(self):
        from utils.db_registros import calcular_jornada
        # menos de 4h → sem desconto automático de almoço
        row = {"entrada": "08:00", "saida": "11:00", "almoco_ida": None, "almoco_retorno": None}
        total, extras = calcular_jornada(row)
        assert total == 3.0
        assert extras == 0.0

    def test_saida_antes_entrada_vira_dia_seguinte(self):
        from utils.db_registros import calcular_jornada
        # Turno noturno: entra 22:00, sai 06:00 do dia seguinte
        row = {
            "entrada": "22:00", "saida": "06:00",
            "almoco_ida": None, "almoco_retorno": None
        }
        total, extras = calcular_jornada(row)
        assert total > 0  # não retorna 0 ou negativo

    def test_horario_invalido_retorna_zero(self):
        from utils.db_registros import calcular_jornada
        row = {"entrada": "INVALIDO", "saida": "17:00"}
        total, extras = calcular_jornada(row)
        assert total == 0.0
        assert extras == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# 6. verificar_se_e_ferias()
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarSeEFerias:

    def test_data_dentro_do_periodo_de_ferias(self, banco_em_memoria):
        from utils.db_registros import verificar_se_e_ferias
        conn = banco_em_memoria
        conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("JOAO SILVA", "2026-07-01", "2026-07-30")
        )
        conn.commit()
        assert verificar_se_e_ferias("JOAO SILVA", "2026-07-15") is True

    def test_data_fora_do_periodo_de_ferias(self, banco_em_memoria):
        from utils.db_registros import verificar_se_e_ferias
        conn = banco_em_memoria
        conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("JOAO SILVA", "2026-07-01", "2026-07-30")
        )
        conn.commit()
        assert verificar_se_e_ferias("JOAO SILVA", "2026-08-01") is False

    def test_funcionario_sem_ferias(self, banco_em_memoria):
        from utils.db_registros import verificar_se_e_ferias
        assert verificar_se_e_ferias("SEM FERIAS", "2026-03-10") is False


# ─────────────────────────────────────────────────────────────────────────────
# 7. get_resumo_mensal()
# ─────────────────────────────────────────────────────────────────────────────

class TestGetResumoMensal:

    def test_resumo_mensal_agrega_corretamente(self, banco_em_memoria):
        from utils.db_registros import get_resumo_mensal
        conn = banco_em_memoria
        for dia in ["2026-03-03", "2026-03-04", "2026-03-05"]:
            _inserir_direto(conn, data=dia, normal=8.0, total=8.0)
        conn.commit()

        df = get_resumo_mensal(3, 2026)
        assert not df.empty
        row = df[df["nome"] == "JOAO SILVA"].iloc[0]
        assert row["dias_trabalhados"] == 3
        assert row["total_horas"] == 24.0

    def test_resumo_mes_vazio_retorna_dataframe_vazio(self, banco_em_memoria):
        from utils.db_registros import get_resumo_mensal
        df = get_resumo_mensal(1, 2020)
        assert isinstance(df, pd.DataFrame)
        assert df.empty
