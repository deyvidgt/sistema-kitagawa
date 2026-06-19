# -*- coding: utf-8 -*-
"""test_burnout_detector.py — Testes para utils/burnout_detector.py."""
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import patch, MagicMock
import sys


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT UNIQUE,
            salario_base REAL DEFAULT 2000.0, status TEXT DEFAULT 'ativo',
            equipe TEXT DEFAULT 'A'
        );
        CREATE TABLE registros_ponto (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            normal REAL DEFAULT 8.0, extra_50 REAL DEFAULT 0.0,
            extra_100 REAL DEFAULT 0.0, adicional_noturno REAL DEFAULT 0.0,
            total_horas REAL DEFAULT 8.0, entrada TEXT DEFAULT '08:00'
        );
        CREATE TABLE atestados (
            id INTEGER PRIMARY KEY, nome_funcionario TEXT,
            data_inicio TEXT, dias INTEGER DEFAULT 1
        );
        CREATE TABLE ocorrencias (
            id INTEGER PRIMARY KEY, nome_funcionario TEXT,
            data_ocorrencia TEXT, tipo TEXT DEFAULT 'Advertência Verbal'
        );
        CREATE TABLE banco_horas (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            horas REAL DEFAULT 0.0, tipo TEXT DEFAULT 'credito'
        );
        CREATE TABLE escala (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            status TEXT DEFAULT 'Trabalho'
        );
    """)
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
    with patch("burnout_detector.get_connection", side_effect=conn_ctx):
        yield


def _d(delta: int) -> str:
    return (date.today() - timedelta(days=delta)).strftime("%Y-%m-%d")


# ═══════════════════════════════════════════════════════════════════════════
# ScoreBurnout
# ═══════════════════════════════════════════════════════════════════════════

class TestScoreBurnout:

    def test_dataclass_campos(self):
        from burnout_detector import ScoreBurnout
        s = ScoreBurnout(
            nome="ANA", score_total=45, nivel="atencao",
            emoji="🟡", cor="#FF9800",
            indicadores={}, recomendacao="Monitorar.",
        )
        assert s.nome == "ANA"
        assert s.score_total == 45
        assert s.nivel == "atencao"

    def test_score_total_zero(self):
        from burnout_detector import ScoreBurnout
        s = ScoreBurnout(nome="B", score_total=0, nivel="normal",
                         emoji="🟢", cor="#4CAF50",
                         indicadores={}, recomendacao="")
        assert s.score_total == 0

    def test_score_total_alto(self):
        from burnout_detector import ScoreBurnout
        s = ScoreBurnout(nome="C", score_total=80, nivel="critico",
                         emoji="🔴", cor="#F44336",
                         indicadores={}, recomendacao="Urgente.")
        assert s.score_total == 80


# ═══════════════════════════════════════════════════════════════════════════
# calcular_score_burnout
# ═══════════════════════════════════════════════════════════════════════════

class TestCalcularScoreBurnout:

    def test_retorna_score_burnout(self, patch_conn):
        from burnout_detector import calcular_score_burnout, ScoreBurnout
        result = calcular_score_burnout("QUALQUER")
        assert isinstance(result, ScoreBurnout)

    def test_score_total_nao_negativo(self, patch_conn):
        from burnout_detector import calcular_score_burnout
        s = calcular_score_burnout("NOVO")
        assert s.score_total >= 0

    def test_nivel_e_string(self, patch_conn):
        from burnout_detector import calcular_score_burnout
        s = calcular_score_burnout("OK")
        assert isinstance(s.nivel, str) and len(s.nivel) > 0

    def test_nome_preservado(self, patch_conn):
        from burnout_detector import calcular_score_burnout
        s = calcular_score_burnout("JOAO SILVA")
        assert s.nome == "JOAO SILVA"

    def test_indicadores_e_dict(self, patch_conn):
        from burnout_detector import calcular_score_burnout
        s = calcular_score_burnout("TESTE")
        assert isinstance(s.indicadores, dict)

    def test_recomendacao_e_string(self, patch_conn):
        from burnout_detector import calcular_score_burnout
        s = calcular_score_burnout("TESTE2")
        assert isinstance(s.recomendacao, str)


# ═══════════════════════════════════════════════════════════════════════════
# calcular_todos
# ═══════════════════════════════════════════════════════════════════════════

class TestCalcularTodos:

    def test_retorna_lista(self, patch_conn):
        from burnout_detector import calcular_todos
        result = calcular_todos()
        assert isinstance(result, list)

    def test_cada_item_e_score_burnout(self, patch_conn):
        from burnout_detector import calcular_todos, ScoreBurnout
        result = calcular_todos()
        for item in result:
            assert isinstance(item, ScoreBurnout)

    def test_limite_parametro(self, patch_conn):
        from burnout_detector import calcular_todos
        result = calcular_todos(limite=5)
        assert isinstance(result, list)
        assert len(result) <= 5


# ═══════════════════════════════════════════════════════════════════════════
# Sub-scores individuais
# ═══════════════════════════════════════════════════════════════════════════

class TestSubScores:

    def test_score_extras_com_horas(self):
        from burnout_detector import _score_extras
        # recebe float: total de horas extras em 30 dias
        r, desc = _score_extras(20.0)
        assert isinstance(r, (int, float)) and r >= 0
        assert isinstance(desc, str)

    def test_score_extras_zero(self):
        from burnout_detector import _score_extras
        r, _ = _score_extras(0.0)
        assert r == 0

    def test_score_atestados(self):
        from burnout_detector import _score_atestados
        # recebe (total_atestados, total_dias)
        r, desc = _score_atestados(3, 10)
        assert isinstance(r, (int, float)) and r >= 0

    def test_score_atestados_zero(self):
        from burnout_detector import _score_atestados
        r, _ = _score_atestados(0, 0)
        assert r == 0

    def test_score_ocorrencias(self):
        from burnout_detector import _score_ocorrencias
        r, desc = _score_ocorrencias(2)
        assert isinstance(r, (int, float)) and r >= 0

    def test_score_faltas(self):
        from burnout_detector import _score_faltas
        r, desc = _score_faltas(3)
        assert r > 0

    def test_score_banco_horas_negativo(self):
        from burnout_detector import _score_banco_horas
        r, desc = _score_banco_horas(-10.0)
        assert isinstance(r, (int, float)) and r >= 0

    def test_score_banco_horas_positivo_zero(self):
        from burnout_detector import _score_banco_horas
        r, _ = _score_banco_horas(5.0)
        assert r == 0

    def test_score_dias_sem_folga(self):
        from burnout_detector import _score_dias_sem_folga
        r, desc = _score_dias_sem_folga(10)
        assert isinstance(r, (int, float)) and r >= 0


# ═══════════════════════════════════════════════════════════════════════════
# Importação
# ═══════════════════════════════════════════════════════════════════════════

class TestImportacao:

    def test_modulo_importa(self):
        import burnout_detector
        for sym in ("ScoreBurnout", "calcular_score_burnout",
                    "calcular_todos", "aba_burnout"):
            assert hasattr(burnout_detector, sym)
