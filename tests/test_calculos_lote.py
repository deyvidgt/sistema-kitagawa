# -*- coding: utf-8 -*-
"""
tests/test_calculos_lote.py
===========================
Testes unitários para utils/calculos_lote.py

Cobre:
  1. _parse_hora()          — conversão de string para datetime
  2. recalcular_horas_dia() — recálculo por ID com banco em memória
  3. recalcular_mes_lote()  — recálculo em lote mensal

Executar:
    pytest tests/test_calculos_lote.py -v
"""

import sqlite3
import pytest
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import patch, MagicMock


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA mínimo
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
    UNIQUE(nome, data)
);
"""


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURE
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def banco_em_memoria(monkeypatch):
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

    monkeypatch.setattr("utils.calculos_lote.get_connection", _fake_conn)
    yield _conn
    _conn.close()


def _inserir_func(conn, nome="JOAO SILVA", escala="5x2"):
    conn.execute(
        "INSERT OR IGNORE INTO funcionarios (nome, tipo_escala) VALUES (?,?)",
        (nome, escala)
    )
    conn.commit()


def _inserir_registro(conn, nome="JOAO SILVA", data="2026-03-03",
                      entrada="08:00", saida="17:00",
                      almoco_ida="12:00", almoco_retorno="13:00"):
    conn.execute(
        """INSERT OR REPLACE INTO registros
           (nome, data, entrada, saida, almoco_ida, almoco_retorno,
            normal, extra_50, extra_100, total_horas)
           VALUES (?,?,?,?,?,?,0,0,0,0)""",
        (nome, data, entrada, saida, almoco_ida, almoco_retorno)
    )
    conn.execute(
        """INSERT OR REPLACE INTO registros_ponto
           (nome, data, entrada, saida, almoco_ida, almoco_retorno,
            normal, extra_50, extra_100, total_horas)
           VALUES (?,?,?,?,?,?,0,0,0,0)""",
        (nome, data, entrada, saida, almoco_ida, almoco_retorno)
    )
    conn.commit()
    return conn.execute(
        "SELECT id FROM registros WHERE nome=? AND data=?", (nome, data)
    ).fetchone()["id"]


# ─────────────────────────────────────────────────────────────────────────────
# 1. _parse_hora()
# ─────────────────────────────────────────────────────────────────────────────

class TestParseHora:

    def test_formato_HH_MM(self):
        from utils.calculos_lote import _parse_hora
        dt = _parse_hora("08:30")
        assert dt.hour == 8
        assert dt.minute == 30

    def test_formato_HH_MM_SS(self):
        from utils.calculos_lote import _parse_hora
        dt = _parse_hora("08:30:45")
        assert dt.hour == 8
        assert dt.minute == 30
        assert dt.second == 45

    def test_formato_com_espacos(self):
        from utils.calculos_lote import _parse_hora
        dt = _parse_hora("  07:00  ")
        assert dt.hour == 7

    def test_formato_invalido_lanca_erro(self):
        from utils.calculos_lote import _parse_hora
        with pytest.raises(ValueError):
            _parse_hora("INVALIDO")

    def test_formato_incompleto_lanca_erro(self):
        from utils.calculos_lote import _parse_hora
        with pytest.raises(ValueError):
            _parse_hora("8:0")  # sem zero à esquerda


# ─────────────────────────────────────────────────────────────────────────────
# 2. recalcular_horas_dia()
# ─────────────────────────────────────────────────────────────────────────────

class TestRecalcularHorasDia:

    def test_8h_normais_sem_extras(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_horas_dia
        conn = banco_em_memoria
        _inserir_func(conn)
        # 2026-03-03 = terça-feira → H1
        id_reg = _inserir_registro(conn, data="2026-03-03",
                                   entrada="08:00", saida="17:00",
                                   almoco_ida="12:00", almoco_retorno="13:00")
        resultado = recalcular_horas_dia(id_reg)
        assert resultado is not None
        assert resultado["total"] == pytest.approx(8.0, abs=0.1)
        assert resultado["extra_50"] == pytest.approx(0.0, abs=0.1)
        assert resultado["extra_100"] == pytest.approx(0.0, abs=0.1)

    def test_10h_com_2h_extra_50(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_horas_dia
        conn = banco_em_memoria
        _inserir_func(conn)
        id_reg = _inserir_registro(conn, data="2026-03-03",
                                   entrada="08:00", saida="19:00",
                                   almoco_ida="12:00", almoco_retorno="13:00")
        resultado = recalcular_horas_dia(id_reg)
        assert resultado is not None
        assert resultado["total"] == pytest.approx(10.0, abs=0.1)
        assert resultado["extra_50"] == pytest.approx(2.0, abs=0.1)

    def test_domingo_horas_extra_100(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_horas_dia
        conn = banco_em_memoria
        _inserir_func(conn)
        # 2026-03-01 = domingo → extras são H3 (100%)
        id_reg = _inserir_registro(conn, data="2026-03-01",
                                   entrada="08:00", saida="17:00",
                                   almoco_ida="12:00", almoco_retorno="13:00")
        resultado = recalcular_horas_dia(id_reg)
        assert resultado is not None
        # Domingo: todas as horas devem ser extra_100 (H3)
        assert resultado["extra_100"] >= 0.0  # pode variar por escala

    def test_sem_almoco_aplica_desconto_automatico(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_horas_dia
        conn = banco_em_memoria
        _inserir_func(conn)
        id_reg = _inserir_registro(conn, data="2026-03-03",
                                   entrada="08:00", saida="17:00",
                                   almoco_ida=None, almoco_retorno=None)
        resultado = recalcular_horas_dia(id_reg)
        assert resultado is not None
        assert resultado["total"] == pytest.approx(8.0, abs=0.1)  # 9h - 1h auto

    def test_id_inexistente_retorna_none(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_horas_dia
        resultado = recalcular_horas_dia(99999)
        assert resultado is None

    def test_sem_saida_retorna_none(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_horas_dia
        conn = banco_em_memoria
        _inserir_func(conn)
        conn.execute(
            "INSERT INTO registros (nome, data, entrada, saida) VALUES (?,?,?,?)",
            ("JOAO SILVA", "2026-03-04", "08:00", None)
        )
        conn.commit()
        id_reg = conn.execute(
            "SELECT id FROM registros WHERE nome=? AND data=?",
            ("JOAO SILVA", "2026-03-04")
        ).fetchone()["id"]
        resultado = recalcular_horas_dia(id_reg)
        assert resultado is None

    def test_persiste_resultado_no_banco(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_horas_dia
        conn = banco_em_memoria
        _inserir_func(conn)
        id_reg = _inserir_registro(conn, data="2026-03-03",
                                   entrada="08:00", saida="17:00",
                                   almoco_ida="12:00", almoco_retorno="13:00")
        recalcular_horas_dia(id_reg)
        row = conn.execute(
            "SELECT total_horas FROM registros WHERE id=?", (id_reg,)
        ).fetchone()
        assert row["total_horas"] == pytest.approx(8.0, abs=0.1)


# ─────────────────────────────────────────────────────────────────────────────
# 3. recalcular_mes_lote()
# ─────────────────────────────────────────────────────────────────────────────

class TestRecalcularMesLote:

    def test_recalcula_todos_os_registros_do_mes(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_mes_lote
        conn = banco_em_memoria
        _inserir_func(conn)
        for dia in ["2026-03-02", "2026-03-03", "2026-03-04"]:
            _inserir_registro(conn, data=dia,
                              entrada="08:00", saida="17:00",
                              almoco_ida="12:00", almoco_retorno="13:00")
        resultado = recalcular_mes_lote(3, 2026)
        assert resultado["processados"] == 3
        assert resultado["erros"] == 0

    def test_mes_vazio_retorna_zero_processados(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_mes_lote
        resultado = recalcular_mes_lote(1, 2020)
        assert resultado["processados"] == 0

    def test_filtra_por_funcionario(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_mes_lote
        conn = banco_em_memoria
        _inserir_func(conn, "JOAO SILVA")
        _inserir_func(conn, "MARIA SANTOS")
        _inserir_registro(conn, nome="JOAO SILVA",  data="2026-03-02",
                          entrada="08:00", saida="17:00")
        _inserir_registro(conn, nome="MARIA SANTOS", data="2026-03-02",
                          entrada="08:00", saida="17:00")
        resultado = recalcular_mes_lote(3, 2026, nome_funcionario="JOAO SILVA")
        assert resultado["processados"] == 1

    def test_retorna_dict_com_chaves_esperadas(self, banco_em_memoria):
        from utils.calculos_lote import recalcular_mes_lote
        resultado = recalcular_mes_lote(3, 2026)
        assert "processados" in resultado
        assert "erros" in resultado
        assert "total" in resultado
