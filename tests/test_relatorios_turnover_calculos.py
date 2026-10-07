# -*- coding: utf-8 -*-
"""
Testes para utils/relatorios_calculos.py e utils/turnover_calculos.py.
Funções puras extraídas de módulos de relatório — sem dependência de Streamlit.
"""
import sys
import sqlite3
import pytest
from contextlib import contextmanager
from datetime import date
from unittest.mock import MagicMock

import pandas as pd


# ── mock streamlit ─────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ══════════════════════════════════════════════════════════════════════════════
# turnover_calculos — garantir_coluna_motivo_saida
# ══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def mem_func():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE funcionarios (nome TEXT, status TEXT, data_admissao TEXT, data_desligamento TEXT)"
    )
    conn.execute(
        "INSERT INTO funcionarios VALUES ('ANA LIMA','Ativo','2023-01-01',NULL)"
    )
    conn.execute(
        "INSERT INTO funcionarios VALUES ('PEDRO SA','DEMITIDO','2022-05-10','2025-01-15')"
    )
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def _patch_turnover(monkeypatch, mem_func):
    @contextmanager
    def _fake():
        yield mem_func
    import turnover_calculos as _m
    monkeypatch.setattr(_m, "get_connection", _fake)


class TestGarantirColunaMotivoSaida:
    def test_adiciona_coluna(self, mem_func, _patch_turnover):
        from turnover_calculos import garantir_coluna_motivo_saida
        garantir_coluna_motivo_saida()
        cols = {r[1] for r in mem_func.execute("PRAGMA table_info(funcionarios)").fetchall()}
        assert "motivo_saida" in cols

    def test_idempotente(self, _patch_turnover):
        from turnover_calculos import garantir_coluna_motivo_saida
        garantir_coluna_motivo_saida()
        garantir_coluna_motivo_saida()  # não deve lançar


class TestTurnoverImport:
    def test_importa(self):
        import turnover_calculos
        assert turnover_calculos is not None

    def test_garantir_callable(self):
        from turnover_calculos import garantir_coluna_motivo_saida
        assert callable(garantir_coluna_motivo_saida)


# ══════════════════════════════════════════════════════════════════════════════
# relatorios_calculos — aplicar_ferias_no_ponto (se exportado no nível correto)
# ══════════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════════
# escala_ia — smoke
# ══════════════════════════════════════════════════════════════════════════════

class TestEscalaIa:
    def test_importa(self):
        import escala_ia
        assert escala_ia is not None

    def test_sugerir_callable(self):
        from escala_ia import _sugerir_escala_ia
        assert callable(_sugerir_escala_ia)

    def test_sem_api_key_retorna_string(self):
        from escala_ia import _sugerir_escala_ia
        import os
        os.environ.pop("ANTHROPIC_API_KEY", None)
        df_funcs = pd.DataFrame({"nome": ["ANA"], "tipo_escala": ["5x2"], "turno": ["Diurno"], "equipe": ["A"]})
        df_escala = pd.DataFrame(columns=["nome", "data", "status"])
        resultado = _sugerir_escala_ia(df_funcs, df_escala, 2025, 6)
        assert isinstance(resultado, str)
        assert len(resultado) > 0
