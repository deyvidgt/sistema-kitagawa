# -*- coding: utf-8 -*-
"""
test_descontos_extra.py
========================
Testes para utils/descontos.py — CRUD de descontos no holerite.

Cobre:
  - criar_tabela_descontos()  — idempotência
  - salvar_descontos()        — inserção e substituição
  - obter_descontos()         — consulta por funcionário/mês
  - total_descontos()         — soma de valores
  - obter_descontos_df()      — exportação em DataFrame

Executar:
    pytest test_descontos_extra.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from unittest.mock import patch


_SCHEMA = """
CREATE TABLE IF NOT EXISTS descontos_holerite (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    mes              INTEGER NOT NULL,
    ano              INTEGER NOT NULL,
    descricao        TEXT    NOT NULL,
    valor            REAL    NOT NULL CHECK(valor >= 0),
    created_at       TEXT    DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(nome_funcionario, mes, ano, descricao)
);
"""


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)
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
    import sys
    # FIX: import flat + registrar em sys.modules[utils.descontos] garante que
    # o bytecode "from utils.descontos import X" no corpo do teste obtenha o
    # mesmo objeto de módulo que foi patchado (evita two-module problem).
    import descontos as _mod
    sys.modules["utils.descontos"] = _mod
    with patch.object(_mod, "get_connection", side_effect=conn_ctx):
        yield
    # Limpar o alias para não persistir entre testes
    sys.modules.pop("utils.descontos", None)


# ═══════════════════════════════════════════════════════════════════════════════
# criar_tabela_descontos
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarTabelaDescontos:

    def test_idempotente(self, patch_conn):
        from utils.descontos import criar_tabela_descontos
        criar_tabela_descontos()
        criar_tabela_descontos()

    def test_tabela_existe_apos_criacao(self, patch_conn, mem_conn):
        from utils.descontos import criar_tabela_descontos
        mem_conn.execute("DROP TABLE IF EXISTS descontos_holerite")
        mem_conn.commit()
        criar_tabela_descontos()
        row = mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='descontos_holerite'"
        ).fetchone()
        assert row is not None


# ═══════════════════════════════════════════════════════════════════════════════
# salvar_descontos
# ═══════════════════════════════════════════════════════════════════════════════

class TestSalvarDescontos:

    def _descs(self, *pares):
        return [{"descricao": d, "valor": v} for d, v in pares]

    def test_retorna_true(self, patch_conn):
        from utils.descontos import salvar_descontos
        ok = salvar_descontos("ANA", 3, 2026, self._descs(("VT", 150.0)))
        assert ok is True

    def test_desconto_persistido(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos
        salvar_descontos("ANA", 3, 2026, self._descs(("VT", 150.0), ("VR", 200.0)))
        rows = mem_conn.execute(
            "SELECT descricao, valor FROM descontos_holerite WHERE nome_funcionario='ANA' ORDER BY valor"
        ).fetchall()
        assert len(rows) == 2
        assert rows[0] == ("VT", 150.0)
        assert rows[1] == ("VR", 200.0)

    def test_substitui_descontos_anteriores(self, patch_conn, mem_conn):
        """Segunda chamada substitui os descontos do mesmo mês."""
        from utils.descontos import salvar_descontos
        salvar_descontos("BOB", 3, 2026, self._descs(("VT", 100.0), ("VR", 150.0)))
        salvar_descontos("BOB", 3, 2026, self._descs(("Plano", 50.0)))
        rows = mem_conn.execute(
            "SELECT descricao FROM descontos_holerite WHERE nome_funcionario='BOB' AND mes=3 AND ano=2026"
        ).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "Plano"

    def test_desconto_valor_zero_ignorado(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos
        salvar_descontos("CARLA", 3, 2026, self._descs(("VT", 0.0), ("VR", 100.0)))
        rows = mem_conn.execute(
            "SELECT COUNT(*) FROM descontos_holerite WHERE nome_funcionario='CARLA'"
        ).fetchone()
        assert rows[0] == 1  # VT com valor 0 não deve ser salvo

    def test_descricao_vazia_ignorada(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos
        salvar_descontos("DANA", 3, 2026, [{"descricao": "", "valor": 100.0}])
        count = mem_conn.execute(
            "SELECT COUNT(*) FROM descontos_holerite WHERE nome_funcionario='DANA'"
        ).fetchone()[0]
        assert count == 0

    def test_lista_vazia_limpa_descontos(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos
        salvar_descontos("EVA", 3, 2026, self._descs(("VT", 100.0)))
        salvar_descontos("EVA", 3, 2026, [])
        count = mem_conn.execute(
            "SELECT COUNT(*) FROM descontos_holerite WHERE nome_funcionario='EVA'"
        ).fetchone()[0]
        assert count == 0

    def test_meses_diferentes_independentes(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos
        salvar_descontos("FRED", 3, 2026, self._descs(("VT", 100.0)))
        salvar_descontos("FRED", 4, 2026, self._descs(("VT", 120.0)))
        count = mem_conn.execute(
            "SELECT COUNT(*) FROM descontos_holerite WHERE nome_funcionario='FRED'"
        ).fetchone()[0]
        assert count == 2


# ═══════════════════════════════════════════════════════════════════════════════
# obter_descontos
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterDescontos:

    def test_retorna_lista(self, patch_conn):
        from utils.descontos import obter_descontos
        result = obter_descontos("ANA", 3, 2026)
        assert isinstance(result, list)

    def test_sem_descontos_retorna_vazio(self, patch_conn):
        from utils.descontos import obter_descontos
        assert obter_descontos("NINGUEM", 3, 2026) == []

    def test_retorna_descontos_corretos(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos, obter_descontos
        salvar_descontos("ANA", 3, 2026, [{"descricao": "VT", "valor": 150.0}])
        descs = obter_descontos("ANA", 3, 2026)
        assert len(descs) == 1
        assert descs[0]["descricao"] == "VT"
        assert descs[0]["valor"] == 150.0

    def test_filtra_por_mes_e_ano(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos, obter_descontos
        salvar_descontos("BOB", 3, 2026, [{"descricao": "VT", "valor": 100.0}])
        salvar_descontos("BOB", 4, 2026, [{"descricao": "VR", "valor": 200.0}])
        descs = obter_descontos("BOB", 3, 2026)
        assert len(descs) == 1
        assert descs[0]["descricao"] == "VT"

    def test_cada_item_tem_descricao_e_valor(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos, obter_descontos
        salvar_descontos("CARLA", 3, 2026, [{"descricao": "Plano", "valor": 75.0}])
        descs = obter_descontos("CARLA", 3, 2026)
        for d in descs:
            assert "descricao" in d
            assert "valor" in d


# ═══════════════════════════════════════════════════════════════════════════════
# total_descontos
# ═══════════════════════════════════════════════════════════════════════════════

class TestTotalDescontos:

    def test_zero_sem_descontos(self, patch_conn):
        from utils.descontos import total_descontos
        assert total_descontos("NINGUEM", 3, 2026) == 0.0

    def test_soma_correta(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos, total_descontos
        salvar_descontos("ANA", 3, 2026, [
            {"descricao": "VT", "valor": 150.0},
            {"descricao": "VR", "valor": 200.0},
            {"descricao": "Plano", "valor": 75.0},
        ])
        assert total_descontos("ANA", 3, 2026) == pytest.approx(425.0, abs=0.01)

    def test_retorna_float(self, patch_conn):
        from utils.descontos import total_descontos
        assert isinstance(total_descontos("ANA", 3, 2026), float)


# ═══════════════════════════════════════════════════════════════════════════════
# obter_descontos_df
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterDescontoDf:

    def test_retorna_dataframe(self, patch_conn):
        from utils.descontos import obter_descontos_df
        df = obter_descontos_df(3, 2026)
        assert hasattr(df, "iterrows")

    def test_sem_descontos_vazio(self, patch_conn):
        from utils.descontos import obter_descontos_df
        df = obter_descontos_df(3, 2026)
        assert len(df) == 0

    def test_inclui_todos_funcionarios(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos, obter_descontos_df
        salvar_descontos("ANA",  3, 2026, [{"descricao": "VT", "valor": 100.0}])
        salvar_descontos("BOB",  3, 2026, [{"descricao": "VT", "valor": 120.0}])
        df = obter_descontos_df(3, 2026)
        assert set(df["nome_funcionario"]) == {"ANA", "BOB"}

    def test_colunas_presentes(self, patch_conn, mem_conn):
        from utils.descontos import salvar_descontos, obter_descontos_df
        salvar_descontos("CARLA", 3, 2026, [{"descricao": "VR", "valor": 80.0}])
        df = obter_descontos_df(3, 2026)
        for col in ("nome_funcionario", "descricao", "valor"):
            assert col in df.columns
