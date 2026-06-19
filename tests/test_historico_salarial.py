# -*- coding: utf-8 -*-
"""
test_historico_salarial.py
===========================
Testes unitários para utils/historico_salarial.py.

Cobre:
  - registrar_reajuste()          — inserção e validação de regras de negócio
  - obter_historico()             — consulta por funcionário
  - obter_historico_todos()       — consulta global
  - ultimo_salario_registrado()   — salário mais recente
  - excluir_registro()            — remoção por ID
  - _fmt_brl()                    — formatação monetária BR

Executar:
    pytest test_historico_salarial.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch


# ─────────────────────────────────────────────────────────────────────────────
# Schema mínimo para os testes
# ─────────────────────────────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS historico_salarial (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    data_reajuste    TEXT    NOT NULL DEFAULT (date('now')),
    salario_anterior REAL    NOT NULL DEFAULT 0.0,
    salario_novo     REAL    NOT NULL DEFAULT 0.0,
    percentual       REAL    GENERATED ALWAYS AS (
        CASE WHEN salario_anterior > 0
             THEN ROUND((salario_novo - salario_anterior) / salario_anterior * 100, 2)
             ELSE 0.0
        END
    ) VIRTUAL,
    motivo           TEXT    NOT NULL DEFAULT '',
    observacao       TEXT    DEFAULT '',
    responsavel      TEXT    DEFAULT '',
    created_at       TEXT    DEFAULT CURRENT_TIMESTAMP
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
    """Patcha get_connection em historico_salarial para usar o banco em memória."""
    with patch("utils.historico_salarial.get_connection", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# _fmt_brl — pura, sem I/O
# ═══════════════════════════════════════════════════════════════════════════════

class TestFmtBrl:
    def test_valor_inteiro(self):
        from utils.historico_salarial import _fmt_brl
        assert _fmt_brl(1000.00) == "R$ 1.000,00"

    def test_valor_decimal(self):
        from utils.historico_salarial import _fmt_brl
        assert _fmt_brl(2500.50) == "R$ 2.500,50"

    def test_valor_pequeno(self):
        from utils.historico_salarial import _fmt_brl
        assert _fmt_brl(100.0) == "R$ 100,00"

    def test_retorna_string(self):
        from utils.historico_salarial import _fmt_brl
        assert isinstance(_fmt_brl(500.0), str)


# ═══════════════════════════════════════════════════════════════════════════════
# registrar_reajuste
# ═══════════════════════════════════════════════════════════════════════════════

class TestRegistrarReajuste:

    def test_retorna_true_em_sucesso(self, patch_conn):
        from utils.historico_salarial import registrar_reajuste
        ok = registrar_reajuste("João Silva", 2500.00, 2750.00, motivo="Dissídio")
        assert ok is True

    def test_mesmo_salario_retorna_false(self, patch_conn):
        from utils.historico_salarial import registrar_reajuste
        ok = registrar_reajuste("João Silva", 2500.00, 2500.00)
        assert ok is False

    def test_registro_persistido(self, patch_conn, mem_conn):
        from utils.historico_salarial import registrar_reajuste
        registrar_reajuste("Maria Souza", 3000.00, 3300.00, motivo="Mérito")
        row = mem_conn.execute(
            "SELECT salario_anterior, salario_novo, motivo FROM historico_salarial"
            " WHERE nome_funcionario = ?", ("Maria Souza",)
        ).fetchone()
        assert row is not None
        assert row[0] == 3000.00
        assert row[1] == 3300.00
        assert row[2] == "Mérito"

    def test_data_customizada(self, patch_conn, mem_conn):
        from utils.historico_salarial import registrar_reajuste
        data_esp = date(2025, 3, 15)
        registrar_reajuste("Ana Lima", 2000.00, 2200.00, data_reajuste=data_esp)
        row = mem_conn.execute(
            "SELECT data_reajuste FROM historico_salarial WHERE nome_funcionario = ?",
            ("Ana Lima",)
        ).fetchone()
        assert row[0] == "2025-03-15"

    def test_multiplos_reajustes_mesmo_funcionario(self, patch_conn, mem_conn):
        from utils.historico_salarial import registrar_reajuste
        registrar_reajuste("Pedro Costa", 2000.00, 2200.00)
        registrar_reajuste("Pedro Costa", 2200.00, 2400.00)
        count = mem_conn.execute(
            "SELECT COUNT(*) FROM historico_salarial WHERE nome_funcionario = ?",
            ("Pedro Costa",)
        ).fetchone()[0]
        assert count == 2

    def test_reajuste_negativo_registrado(self, patch_conn):
        """Redução salarial (raro mas legal) deve ser registrada."""
        from utils.historico_salarial import registrar_reajuste
        ok = registrar_reajuste("Teste", 3000.00, 2800.00, motivo="Acordo")
        assert ok is True

    def test_campos_opcionais_aceitos(self, patch_conn):
        from utils.historico_salarial import registrar_reajuste
        ok = registrar_reajuste(
            "Carlos Ferreira", 1800.00, 2000.00,
            motivo="Promoção",
            observacao="Passou para supervisor",
            responsavel="RH Central",
        )
        assert ok is True


# ═══════════════════════════════════════════════════════════════════════════════
# obter_historico
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterHistorico:

    def _inserir(self, mem_conn, nome, ant, novo, data="2025-01-01"):
        mem_conn.execute(
            "INSERT INTO historico_salarial (nome_funcionario, data_reajuste, "
            "salario_anterior, salario_novo, motivo) VALUES (?,?,?,?,?)",
            (nome, data, ant, novo, "Teste"),
        )
        mem_conn.commit()

    def test_retorna_dataframe(self, patch_conn, mem_conn):
        import pandas as pd
        from utils.historico_salarial import obter_historico
        self._inserir(mem_conn, "Func1", 2000, 2200)
        df = obter_historico("Func1")
        assert hasattr(df, "iterrows"), "Esperava DataFrame"

    def test_retorna_apenas_funcionario_filtrado(self, patch_conn, mem_conn):
        from utils.historico_salarial import obter_historico
        self._inserir(mem_conn, "Func A", 2000, 2200)
        self._inserir(mem_conn, "Func B", 3000, 3300)
        df = obter_historico("Func A")
        assert len(df) == 1

    def test_funcionario_sem_historico_retorna_vazio(self, patch_conn):
        from utils.historico_salarial import obter_historico
        df = obter_historico("Ninguém")
        assert len(df) == 0

    def test_ordem_decrescente_por_data(self, patch_conn, mem_conn):
        from utils.historico_salarial import obter_historico
        self._inserir(mem_conn, "Func X", 2000, 2100, "2025-01-01")
        self._inserir(mem_conn, "Func X", 2100, 2200, "2025-06-01")
        df = obter_historico("Func X")
        assert df.iloc[0]["data_reajuste"] >= df.iloc[1]["data_reajuste"]

    def test_colunas_presentes(self, patch_conn, mem_conn):
        from utils.historico_salarial import obter_historico
        self._inserir(mem_conn, "Func Y", 1800, 2000)
        df = obter_historico("Func Y")
        for col in ("data_reajuste", "salario_anterior", "salario_novo", "motivo"):
            assert col in df.columns, f"Coluna ausente: {col}"


# ═══════════════════════════════════════════════════════════════════════════════
# obter_historico_todos
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterHistoricoTodos:

    def test_retorna_todos_os_funcionarios(self, patch_conn, mem_conn):
        from utils.historico_salarial import obter_historico_todos
        for nome in ("Alice", "Bruno", "Carla"):
            mem_conn.execute(
                "INSERT INTO historico_salarial (nome_funcionario, data_reajuste, "
                "salario_anterior, salario_novo, motivo) VALUES (?,?,?,?,?)",
                (nome, "2025-01-01", 2000, 2200, "Dissídio"),
            )
        mem_conn.commit()
        df = obter_historico_todos()
        assert len(df) == 3

    def test_sem_registros_retorna_vazio(self, patch_conn):
        from utils.historico_salarial import obter_historico_todos
        df = obter_historico_todos()
        assert len(df) == 0


# ═══════════════════════════════════════════════════════════════════════════════
# ultimo_salario_registrado
# ═══════════════════════════════════════════════════════════════════════════════

class TestUltimoSalarioRegistrado:

    def test_retorna_salario_mais_recente(self, patch_conn, mem_conn):
        from utils.historico_salarial import ultimo_salario_registrado
        mem_conn.executescript("""
            INSERT INTO historico_salarial
                (nome_funcionario, data_reajuste, salario_anterior, salario_novo, motivo)
            VALUES ('Func Z', '2025-01-01', 2000, 2200, 'Primeiro');
            INSERT INTO historico_salarial
                (nome_funcionario, data_reajuste, salario_anterior, salario_novo, motivo)
            VALUES ('Func Z', '2025-06-01', 2200, 2500, 'Segundo');
        """)
        mem_conn.commit()
        sal = ultimo_salario_registrado("Func Z")
        assert sal == 2500.00

    def test_sem_historico_retorna_none(self, patch_conn):
        from utils.historico_salarial import ultimo_salario_registrado
        sal = ultimo_salario_registrado("Desconhecido")
        assert sal is None

    def test_retorna_float(self, patch_conn, mem_conn):
        from utils.historico_salarial import ultimo_salario_registrado
        mem_conn.execute(
            "INSERT INTO historico_salarial (nome_funcionario, data_reajuste, "
            "salario_anterior, salario_novo, motivo) VALUES (?,?,?,?,?)",
            ("Func W", "2025-03-01", 1800, 2000, "Reajuste"),
        )
        mem_conn.commit()
        sal = ultimo_salario_registrado("Func W")
        assert isinstance(sal, float)


# ═══════════════════════════════════════════════════════════════════════════════
# excluir_registro
# ═══════════════════════════════════════════════════════════════════════════════

class TestExcluirRegistro:

    def test_exclui_por_id(self, patch_conn, mem_conn):
        from utils.historico_salarial import excluir_registro
        mem_conn.execute(
            "INSERT INTO historico_salarial (nome_funcionario, data_reajuste, "
            "salario_anterior, salario_novo, motivo) VALUES (?,?,?,?,?)",
            ("Func Del", "2025-01-01", 2000, 2200, "Teste"),
        )
        mem_conn.commit()
        id_reg = mem_conn.execute("SELECT id FROM historico_salarial").fetchone()[0]
        ok = excluir_registro(id_reg)
        assert ok is True
        count = mem_conn.execute("SELECT COUNT(*) FROM historico_salarial").fetchone()[0]
        assert count == 0

    def test_id_inexistente_retorna_true(self, patch_conn):
        """DELETE sem linhas afetadas não é erro — retorna True."""
        from utils.historico_salarial import excluir_registro
        ok = excluir_registro(99999)
        assert ok is True


# ═══════════════════════════════════════════════════════════════════════════════
# Caminhos de erro — cobre exceções silenciosas
# ═══════════════════════════════════════════════════════════════════════════════

class TestCaminhoDeErro:
    """Garante que as funções retornam valores seguros quando o banco falha."""

    def _patch_erro(self):
        """Context manager que faz get_connection levantar exceção."""
        from contextlib import contextmanager
        @contextmanager
        def _ctx_erro():
            raise RuntimeError("Banco indisponível simulado")
            yield  # noqa: unreachable
        return _ctx_erro

    def test_registrar_reajuste_falha_retorna_false(self):
        from utils.historico_salarial import registrar_reajuste
        from unittest.mock import patch
        import utils.historico_salarial as _mod
        with patch.object(_mod, "get_connection", side_effect=self._patch_erro()):
            ok = registrar_reajuste("ANA", 2000.0, 2500.0)
        assert ok is False

    def test_obter_historico_falha_retorna_dataframe_vazio(self):
        from utils.historico_salarial import obter_historico
        from unittest.mock import patch
        import utils.historico_salarial as _mod
        with patch.object(_mod, "get_connection", side_effect=self._patch_erro()):
            df = obter_historico("ANA")
        assert len(df) == 0

    def test_obter_historico_todos_falha_retorna_vazio(self):
        from utils.historico_salarial import obter_historico_todos
        from unittest.mock import patch
        import utils.historico_salarial as _mod
        with patch.object(_mod, "get_connection", side_effect=self._patch_erro()):
            df = obter_historico_todos()
        assert len(df) == 0

    def test_ultimo_salario_falha_retorna_none(self):
        from utils.historico_salarial import ultimo_salario_registrado
        from unittest.mock import patch
        import utils.historico_salarial as _mod
        with patch.object(_mod, "get_connection", side_effect=self._patch_erro()):
            resultado = ultimo_salario_registrado("ANA")
        assert resultado is None

    def test_excluir_registro_falha_retorna_false(self):
        from utils.historico_salarial import excluir_registro
        from unittest.mock import patch
        import utils.historico_salarial as _mod
        with patch.object(_mod, "get_connection", side_effect=self._patch_erro()):
            ok = excluir_registro(999)
        assert ok is False
