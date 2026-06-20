# -*- coding: utf-8 -*-
import contextlib
import sqlite3
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

from utils.quota_social import _pct_pcd_obrigatorio


class TestPctPcdObrigatorio:
    def test_menos_de_100_zero(self):
        assert _pct_pcd_obrigatorio(0) == 0.0
        assert _pct_pcd_obrigatorio(99) == 0.0

    def test_100_funcionarios_2pct(self):
        assert _pct_pcd_obrigatorio(100) == pytest.approx(0.02)

    def test_200_funcionarios_2pct(self):
        assert _pct_pcd_obrigatorio(200) == pytest.approx(0.02)

    def test_201_funcionarios_3pct(self):
        assert _pct_pcd_obrigatorio(201) == pytest.approx(0.03)

    def test_500_funcionarios_3pct(self):
        assert _pct_pcd_obrigatorio(500) == pytest.approx(0.03)

    def test_501_funcionarios_4pct(self):
        assert _pct_pcd_obrigatorio(501) == pytest.approx(0.04)

    def test_1000_funcionarios_4pct(self):
        assert _pct_pcd_obrigatorio(1000) == pytest.approx(0.04)

    def test_1001_funcionarios_5pct(self):
        assert _pct_pcd_obrigatorio(1001) == pytest.approx(0.05)

    def test_grande_empresa_5pct(self):
        assert _pct_pcd_obrigatorio(50_000) == pytest.approx(0.05)


_DDL_FUNC = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    nome    TEXT,
    cargo   TEXT,
    equipe  TEXT,
    status  TEXT DEFAULT 'Ativo',
    pcd     INTEGER DEFAULT 0,
    tipo_cota TEXT DEFAULT ''
);
"""


@pytest.fixture()
def mem_conn(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(_DDL_FUNC)
    conn.commit()

    @contextlib.contextmanager
    def fake_gc():
        yield conn

    import utils.quota_social as _m
    monkeypatch.setattr(_m, "get_connection", fake_gc)
    yield conn
    conn.close()


class TestCalcularQuotas:
    def test_vazio_sem_funcionarios(self, mem_conn):
        from utils.quota_social import calcular_quotas
        r = calcular_quotas()
        assert r["headcount"] == 0
        assert r["pct_pcd_legal"] == 0.0

    def test_menos_de_100_pct_zero(self, mem_conn):
        from utils.quota_social import calcular_quotas
        for i in range(50):
            mem_conn.execute("INSERT INTO funcionarios (nome, status) VALUES (?, 'Ativo')", (f"F{i}",))
        mem_conn.commit()
        r = calcular_quotas()
        assert r["headcount"] == 50
        assert r["pct_pcd_legal"] == 0.0
        assert r["cota_pcd_obrig"] == 0

    def test_100_funcionarios_obriga_2pcd(self, mem_conn):
        from utils.quota_social import calcular_quotas
        for i in range(100):
            mem_conn.execute("INSERT INTO funcionarios (nome, status) VALUES (?, 'Ativo')", (f"F{i}",))
        mem_conn.commit()
        r = calcular_quotas()
        assert r["headcount"] == 100
        assert r["cota_pcd_obrig"] == 2
        assert r["conforme_pcd"] is False  # nenhum PCD cadastrado

    def test_pcd_reduz_deficit(self, mem_conn):
        from utils.quota_social import calcular_quotas
        for i in range(100):
            pcd = 1 if i < 2 else 0
            mem_conn.execute(
                "INSERT INTO funcionarios (nome, status, pcd) VALUES (?, 'Ativo', ?)", (f"F{i}", pcd)
            )
        mem_conn.commit()
        r = calcular_quotas()
        assert r["pcd_atual"] == 2
        assert r["deficit_pcd"] == 0
        assert r["conforme_pcd"] is True

    def test_chaves_retornadas(self, mem_conn):
        from utils.quota_social import calcular_quotas
        r = calcular_quotas()
        for k in ("headcount", "pct_pcd_legal", "cota_pcd_obrig", "pcd_atual",
                  "deficit_pcd", "conforme_pcd", "conforme_aprendiz"):
            assert k in r
