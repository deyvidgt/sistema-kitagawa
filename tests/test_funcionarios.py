# -*- coding: utf-8 -*-
"""
tests/test_funcionarios.py
Testes de integração para operações de funcionários (utils/db.py).

Usa banco SQLite em memória para não afetar dados reais.

Executar:
    pytest tests/test_funcionarios.py -v
"""

import pytest
import sqlite3
from unittest.mock import patch, MagicMock
from contextlib import contextmanager

# -----------------------------------------------------------------------
# Fixture: banco em memória que substitui o banco real durante os testes
# -----------------------------------------------------------------------

@pytest.fixture(autouse=True)
def banco_em_memoria(tmp_path, monkeypatch):
    """
    Cria um banco SQLite temporário e redireciona get_connection() para ele.
    Roda automaticamente em todos os testes deste módulo.
    """
    db_path = str(tmp_path / "test.db")

    # Cria estrutura mínima necessária
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            nome            TEXT UNIQUE NOT NULL,
            cargo           TEXT DEFAULT '',
            funcao          TEXT DEFAULT '',
            matricula       TEXT DEFAULT '',
            salario_base    REAL DEFAULT 0.0,
            carga_horaria   TEXT DEFAULT '44h',
            turno           TEXT DEFAULT 'diurno',
            equipe          TEXT DEFAULT 'A',
            tipo_escala     TEXT DEFAULT '5x2',
            data_admissao   TEXT,
            data_inicio_escala TEXT,
            status          TEXT DEFAULT 'Ativo',
            created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at      TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS historico_alteracoes (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            tabela      TEXT,
            registro_id INTEGER,
            acao        TEXT,
            usuario     TEXT,
            dados_antigos TEXT,
            dados_novos   TEXT,
            timestamp   TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()
    conn.close()

    # Substitui DB_NAME e get_connection() pelo banco temporário
    @contextmanager
    def _fake_get_connection():
        c = sqlite3.connect(db_path, check_same_thread=False)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    # ✅ FIX BUG 39: DB_NAME agora é pouco usado (db.py usa get_db_path() após BUG 2).
    # O patch crítico é get_connection — mantemos DB_NAME por compatibilidade remanescente.
    monkeypatch.setattr("utils.db.DB_NAME", db_path)
    monkeypatch.setattr("utils.db.get_connection", _fake_get_connection)
    monkeypatch.setattr("utils.db.db_manager.get_connection", _fake_get_connection)
    # ✅ FIX: inserir/atualizar/desativar_funcionario vivem em db_funcionarios.py
    # que importa get_connection com seu próprio namespace — deve ser patchado aqui.
    try:
        monkeypatch.setattr("utils.db_funcionarios.get_connection", _fake_get_connection)
    except (AttributeError, ImportError):
        pass
    # Patch também em utils.funcionarios se existir
    try:
        monkeypatch.setattr("utils.funcionarios.get_connection", _fake_get_connection)
    except (AttributeError, ImportError):
        pass  # módulo ainda não importado — get_connection virá via utils.db

    # Silencia chamadas de st.error / st.success durante testes
    monkeypatch.setattr("streamlit.error", lambda *a, **kw: None)
    monkeypatch.setattr("streamlit.success", lambda *a, **kw: None)
    monkeypatch.setattr("streamlit.warning", lambda *a, **kw: None)

    yield db_path


# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

def _dados_funcionario(**extras):
    base = {
        "nome": "JOÃO SILVA",
        "matricula": "001",
        "funcao": "Operador",
        "turno": "T.A",
        "salario_base": 2500.00,
        "tipo_escala": "5x2",
        "status": "Ativo",
    }
    base.update(extras)
    return base


def _buscar_no_banco(db_path, nome):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM funcionarios WHERE nome = ?", (nome,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


# -----------------------------------------------------------------------
# Testes de inserção
# -----------------------------------------------------------------------

class TestInserirFuncionario:

    def test_inserir_funcionario_novo(self, banco_em_memoria):
        from utils.db import inserir_funcionario
        dados = _dados_funcionario()
        resultado = inserir_funcionario(dados)
        assert resultado is True

    def test_funcionario_persistido_no_banco(self, banco_em_memoria):
        from utils.db import inserir_funcionario
        dados = _dados_funcionario(nome="MARIA SOUZA")
        inserir_funcionario(dados)
        salvo = _buscar_no_banco(banco_em_memoria, "MARIA SOUZA")
        assert salvo is not None
        assert salvo["nome"] == "MARIA SOUZA"
        assert salvo["salario_base"] == 2500.00

    def test_inserir_duplicado_retorna_false(self, banco_em_memoria):
        from utils.db import inserir_funcionario
        dados = _dados_funcionario(nome="CARLOS LIMA")
        inserir_funcionario(dados)
        resultado = inserir_funcionario(dados)   # segundo insert deve falhar
        assert resultado is False

    def test_inserir_sem_nome_retorna_false(self, banco_em_memoria):
        from utils.db import inserir_funcionario
        dados = _dados_funcionario(nome="")
        resultado = inserir_funcionario(dados)
        assert resultado is False

    def test_dados_padrao_aplicados(self, banco_em_memoria):
        """Inserção com dados mínimos — sistema deve preencher defaults."""
        from utils.db import inserir_funcionario
        inserir_funcionario({"nome": "ANA PAULA"})
        salvo = _buscar_no_banco(banco_em_memoria, "ANA PAULA")
        assert salvo is not None
        assert salvo["status"] == "Ativo"
        assert salvo["tipo_escala"] == "5x2"


# -----------------------------------------------------------------------
# Testes de atualização
# -----------------------------------------------------------------------

class TestAtualizarFuncionario:

    def _inserir_e_buscar_id(self, banco_em_memoria, nome="PEDRO ALVES"):
        from utils.db import inserir_funcionario
        inserir_funcionario(_dados_funcionario(nome=nome))
        row = _buscar_no_banco(banco_em_memoria, nome)
        return row["id"]

    def test_atualizar_salario(self, banco_em_memoria):
        from utils.db import atualizar_funcionario
        func_id = self._inserir_e_buscar_id(banco_em_memoria)
        resultado = atualizar_funcionario(func_id, {"salario_base": 3500.00})
        assert resultado is True
        salvo = _buscar_no_banco(banco_em_memoria, "PEDRO ALVES")
        assert salvo["salario_base"] == 3500.00

    def test_atualizar_status_para_inativo(self, banco_em_memoria):
        from utils.db import atualizar_funcionario
        func_id = self._inserir_e_buscar_id(banco_em_memoria)
        atualizar_funcionario(func_id, {"status": "inativo"})
        salvo = _buscar_no_banco(banco_em_memoria, "PEDRO ALVES")
        assert salvo["status"] == "inativo"

    def test_atualizar_id_inexistente_retorna_true(self, banco_em_memoria):
        """UPDATE em ID que não existe não lança exceção (SQLite aceita sem erro)."""
        from utils.db import atualizar_funcionario
        resultado = atualizar_funcionario(99999, {"salario_base": 1000.0})
        assert resultado is True  # Sem erro, mas sem efeito


# -----------------------------------------------------------------------
# Testes de desativação (soft delete)
# -----------------------------------------------------------------------

class TestDesativarFuncionario:

    def test_desativar_muda_status(self, banco_em_memoria):
        from utils.db import inserir_funcionario, desativar_funcionario
        inserir_funcionario(_dados_funcionario(nome="LUCAS FERREIRA"))
        func_id = _buscar_no_banco(banco_em_memoria, "LUCAS FERREIRA")["id"]

        desativar_funcionario(func_id)

        salvo = _buscar_no_banco(banco_em_memoria, "LUCAS FERREIRA")
        assert salvo["status"] == "inativo"

    def test_desativar_nao_exclui_registro(self, banco_em_memoria):
        """Soft delete — o funcionário ainda existe no banco."""
        from utils.db import inserir_funcionario, desativar_funcionario
        inserir_funcionario(_dados_funcionario(nome="BEATRIZ COSTA"))
        func_id = _buscar_no_banco(banco_em_memoria, "BEATRIZ COSTA")["id"]

        desativar_funcionario(func_id)

        salvo = _buscar_no_banco(banco_em_memoria, "BEATRIZ COSTA")
        assert salvo is not None


# -----------------------------------------------------------------------
# Testes do valor hora (integração calculos + dados)
# -----------------------------------------------------------------------

class TestValorHora:

    def test_valor_hora_2500(self):
        """R$ 2500 / 220h = R$ 11,36/h."""
        from utils.calculos import calcular_valor_hora
        assert calcular_valor_hora(2500.00) == pytest.approx(11.36, abs=0.01)

    def test_valor_hora_salario_minimo_2025(self):
        """Salário mínimo 2025 = R$ 1518 → R$ 6,90/h."""
        from utils.calculos import calcular_valor_hora
        assert calcular_valor_hora(1518.00) == pytest.approx(6.90, abs=0.01)


# ==========================================================================
# M18 + M19 — Testes de integração com banco em memória + fixtures limpas
# ==========================================================================

@pytest.fixture
def conn_memoria():
    """
    Fixture que fornece uma conexão SQLite pura em memória para testes de
    integração baixo nível. Cada teste começa com banco limpo.
    """
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            funcao TEXT DEFAULT '',
            matricula TEXT DEFAULT '',
            salario_base REAL DEFAULT 0.0,
            turno TEXT DEFAULT 'diurno',
            equipe TEXT DEFAULT 'A',
            tipo_escala TEXT DEFAULT '5x2',
            data_admissao TEXT,
            data_inicio_escala TEXT,
            status TEXT DEFAULT 'ativo',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE registros (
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
        CREATE TABLE escala (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            status TEXT NOT NULL,
            observacao TEXT,
            UNIQUE(nome, data)
        );
        CREATE TABLE ferias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data_inicio TEXT NOT NULL,
            data_fim TEXT NOT NULL
        );
    """)
    conn.commit()
    yield conn
    conn.close()


class TestIntegracaoBancoDados:
    """Testes de integração que validam operações no banco SQLite em memória."""

    def test_inserir_e_recuperar_funcionario(self, conn_memoria):
        """Inserir um funcionário e buscar deve retornar os dados corretos."""
        conn_memoria.execute(
            "INSERT INTO funcionarios (nome, salario_base, tipo_escala) VALUES (?, ?, ?)",
            ("ROBERTO FARIA", 3000.0, "5x2")
        )
        conn_memoria.commit()
        row = conn_memoria.execute(
            "SELECT nome, salario_base FROM funcionarios WHERE nome = ?", ("ROBERTO FARIA",)
        ).fetchone()
        assert row is not None
        assert row[0] == "ROBERTO FARIA"
        assert row[1] == 3000.0

    def test_inserir_funcionario_duplicado_viola_unique(self, conn_memoria):
        """Inserir nome duplicado deve lançar IntegrityError."""
        conn_memoria.execute(
            "INSERT INTO funcionarios (nome) VALUES (?)", ("ANA LIMA",)
        )
        conn_memoria.commit()
        with pytest.raises(sqlite3.IntegrityError):
            conn_memoria.execute(
                "INSERT INTO funcionarios (nome) VALUES (?)", ("ANA LIMA",)
            )
            conn_memoria.commit()

    def test_inserir_registro_ponto(self, conn_memoria):
        """Inserir registro de ponto deve ser recuperável."""
        conn_memoria.execute(
            "INSERT INTO registros (nome, data, entrada, saida, normal, extra_50, total_horas) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("JOAO SILVA", "2026-03-01", "08:00", "17:00", 8.0, 0.0, 8.0)
        )
        conn_memoria.commit()
        row = conn_memoria.execute(
            "SELECT total_horas FROM registros WHERE nome = ? AND data = ?",
            ("JOAO SILVA", "2026-03-01")
        ).fetchone()
        assert row is not None
        assert row[0] == 8.0

    def test_registro_ponto_unique_por_nome_data(self, conn_memoria):
        """Dois registros do mesmo funcionário na mesma data violam UNIQUE."""
        conn_memoria.execute(
            "INSERT INTO registros (nome, data, total_horas) VALUES (?, ?, ?)",
            ("MARIA COSTA", "2026-03-01", 8.0)
        )
        conn_memoria.commit()
        with pytest.raises(sqlite3.IntegrityError):
            conn_memoria.execute(
                "INSERT INTO registros (nome, data, total_horas) VALUES (?, ?, ?)",
                ("MARIA COSTA", "2026-03-01", 4.0)
            )
            conn_memoria.commit()

    def test_soft_delete_via_status(self, conn_memoria):
        """Desativar via status não remove o registro."""
        conn_memoria.execute(
            "INSERT INTO funcionarios (nome, status) VALUES (?, ?)",
            ("CARLOS MELO", "ativo")
        )
        conn_memoria.commit()
        conn_memoria.execute(
            "UPDATE funcionarios SET status = 'inativo' WHERE nome = ?",
            ("CARLOS MELO",)
        )
        conn_memoria.commit()
        row = conn_memoria.execute(
            "SELECT status FROM funcionarios WHERE nome = ?", ("CARLOS MELO",)
        ).fetchone()
        assert row is not None
        assert row[0] == "inativo"

    def test_verificar_ferias_between(self, conn_memoria):
        """Verificação de férias usando BETWEEN deve funcionar corretamente."""
        conn_memoria.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?, ?, ?)",
            ("BEATRIZ LIMA", "2026-03-10", "2026-03-20")
        )
        conn_memoria.commit()
        result = conn_memoria.execute(
            "SELECT COUNT(*) FROM ferias WHERE nome_funcionario = ? "
            "AND ? BETWEEN data_inicio AND data_fim",
            ("BEATRIZ LIMA", "2026-03-15")
        ).fetchone()[0]
        assert result == 1

    def test_ferias_fora_do_periodo(self, conn_memoria):
        """Data fora do período de férias não deve retornar resultado."""
        conn_memoria.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?, ?, ?)",
            ("BEATRIZ LIMA", "2026-03-10", "2026-03-20")
        )
        conn_memoria.commit()
        result = conn_memoria.execute(
            "SELECT COUNT(*) FROM ferias WHERE nome_funcionario = ? "
            "AND ? BETWEEN data_inicio AND data_fim",
            ("BEATRIZ LIMA", "2026-04-01")
        ).fetchone()[0]
        assert result == 0

    def test_escala_upsert_substitui_status(self, conn_memoria):
        """INSERT OR REPLACE na escala deve atualizar registro existente."""
        conn_memoria.execute(
            "INSERT INTO escala (nome, data, status) VALUES (?, ?, ?)",
            ("PEDRO SOUZA", "2026-03-01", "Trabalho")
        )
        conn_memoria.commit()
        conn_memoria.execute(
            "INSERT OR REPLACE INTO escala (nome, data, status) VALUES (?, ?, ?)",
            ("PEDRO SOUZA", "2026-03-01", "Folga")
        )
        conn_memoria.commit()
        row = conn_memoria.execute(
            "SELECT status FROM escala WHERE nome = ? AND data = ?",
            ("PEDRO SOUZA", "2026-03-01")
        ).fetchone()
        assert row[0] == "Folga"
