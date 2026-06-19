# -*- coding: utf-8 -*-
"""
test_db_funcionarios.py
=======================
Testes unitários para utils/db_funcionarios.py — Sistema Kitagawa.

Cobre:
  • get_funcionarios()          — leitura filtrada por status
  • buscar_funcionarios()       — alias/compatibilidade
  • inserir_funcionario()       — inserção, validação, duplicata
  • atualizar_funcionario()     — atualização parcial de campos
  • desativar_funcionario()     — soft delete (status → inativo)

Estratégia:
  - get_connection() é patcheado via fixture conn_patch (conftest.py)
  - _get_audit() é patcheado para evitar dependência de cadeia de audit
  - Nenhum arquivo de banco real é tocado

Executar:
    pytest tests/test_db_funcionarios.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch, MagicMock


# ---------------------------------------------------------------------------
# Fixtures locais — conn_patch cobre utils.db; aqui precisamos cobrir
# utils.db_funcionarios.get_connection (que importa de utils.db)
# ---------------------------------------------------------------------------

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id                      INTEGER PRIMARY KEY AUTOINCREMENT,
            nome                    TEXT UNIQUE NOT NULL,
            funcao                  TEXT DEFAULT '',
            cargo                   TEXT DEFAULT '',
            salario_base            REAL DEFAULT 0.0,
            carga_horaria           TEXT DEFAULT '44h',
            turno                   TEXT DEFAULT 'T.A',
            equipe                  TEXT DEFAULT 'A',
            tipo_escala             TEXT DEFAULT '5x2',
            data_admissao           TEXT,
            data_inicio_escala      TEXT,
            status                  TEXT DEFAULT 'ativo',
            cpf                     TEXT,
            matricula               TEXT,
            contratado_proprietario TEXT DEFAULT '',
            data_demissao           TEXT,
            telefone                TEXT,
            tipo_contrato           TEXT DEFAULT 'CLT',
            data_fim_experiencia    TEXT,
            created_at              TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at              TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def db_patch(mem_conn):
    """Patcha get_connection e audit para isolar db_funcionarios completamente."""
    @contextmanager
    def _fake_conn():
        try:
            yield mem_conn
            mem_conn.commit()
        except Exception:
            mem_conn.rollback()
            raise

    audit_mock = MagicMock()

    with patch("utils.db_funcionarios.get_connection", side_effect=_fake_conn), \
         patch("utils.db_funcionarios._get_audit", return_value=audit_mock), \
         patch("utils.db_funcionarios._invalidar_cache"):
        yield mem_conn


def _inserir_direto(conn, nome, status="ativo", salario=2500.0):
    """Insere funcionário diretamente no banco sem passar pela função de negócio."""
    conn.execute(
        "INSERT INTO funcionarios (nome, status, salario_base) VALUES (?, ?, ?)",
        (nome, status, salario),
    )
    conn.commit()


# ═══════════════════════════════════════════════════════════════════════════════
# get_funcionarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetFuncionarios:

    def test_retorna_dataframe(self, db_patch):
        from utils.db_funcionarios import get_funcionarios
        import pandas as pd
        resultado = get_funcionarios()
        assert isinstance(resultado, pd.DataFrame)

    def test_banco_vazio_retorna_df_vazio(self, db_patch):
        from utils.db_funcionarios import get_funcionarios
        df = get_funcionarios()
        assert len(df) == 0

    def test_filtra_ativos(self, db_patch):
        _inserir_direto(db_patch, "Ana Ativa", "ATIVO")
        _inserir_direto(db_patch, "Bob Inativo", "INATIVO")
        from utils.db_funcionarios import get_funcionarios
        df = get_funcionarios(status="ativo")
        assert len(df) == 1
        assert df.iloc[0]["nome"] == "Ana Ativa"

    def test_filtra_inativos(self, db_patch):
        _inserir_direto(db_patch, "Ana Ativa", "ATIVO")
        _inserir_direto(db_patch, "Bob Inativo", "INATIVO")
        from utils.db_funcionarios import get_funcionarios
        df = get_funcionarios(status="inativo")
        assert len(df) == 1
        assert df.iloc[0]["nome"] == "Bob Inativo"

    def test_status_todos_retorna_ambos(self, db_patch):
        _inserir_direto(db_patch, "Ana Ativa", "ATIVO")
        _inserir_direto(db_patch, "Bob Inativo", "INATIVO")
        from utils.db_funcionarios import get_funcionarios
        df = get_funcionarios(status="todos")
        assert len(df) == 2

    def test_resultado_ordenado_por_nome(self, db_patch):
        _inserir_direto(db_patch, "Zico", "ATIVO")
        _inserir_direto(db_patch, "Ana", "ATIVO")
        from utils.db_funcionarios import get_funcionarios
        df = get_funcionarios(status="todos")
        nomes = df["nome"].tolist()
        assert nomes == sorted(nomes)


# ═══════════════════════════════════════════════════════════════════════════════
# buscar_funcionarios — alias de get_funcionarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestBuscarFuncionarios:

    def test_retorna_dataframe(self, db_patch):
        from utils.db_funcionarios import buscar_funcionarios
        import pandas as pd
        df = buscar_funcionarios()
        assert isinstance(df, pd.DataFrame)

    def test_retorna_coluna_nome(self, db_patch):
        from utils.db_funcionarios import buscar_funcionarios
        df = buscar_funcionarios()
        assert "nome" in df.columns

    def test_mesmo_resultado_que_get_ativos(self, db_patch):
        _inserir_direto(db_patch, "Carlos", "ATIVO")
        from utils.db_funcionarios import buscar_funcionarios, get_funcionarios
        assert len(buscar_funcionarios()) == len(get_funcionarios())


# ═══════════════════════════════════════════════════════════════════════════════
# inserir_funcionario
# ═══════════════════════════════════════════════════════════════════════════════

class TestInserirFuncionario:

    def test_insere_funcionario_valido(self, db_patch):
        from utils.db_funcionarios import inserir_funcionario
        resultado = inserir_funcionario({"nome": "Novo Func", "salario_base": 3000.0})
        assert resultado is True

    def test_funcionario_aparece_no_banco(self, db_patch):
        from utils.db_funcionarios import inserir_funcionario, get_funcionarios
        inserir_funcionario({"nome": "Clarice", "salario_base": 2000.0})
        df = get_funcionarios(status="todos")
        assert "Clarice" in df["nome"].tolist()

    def test_nome_vazio_retorna_false(self, db_patch):
        from utils.db_funcionarios import inserir_funcionario
        assert inserir_funcionario({"nome": "", "salario_base": 2000.0}) is False

    def test_nome_apenas_espacos_retorna_false(self, db_patch):
        from utils.db_funcionarios import inserir_funcionario
        assert inserir_funcionario({"nome": "   ", "salario_base": 2000.0}) is False

    def test_nome_ausente_retorna_false(self, db_patch):
        from utils.db_funcionarios import inserir_funcionario
        assert inserir_funcionario({"salario_base": 2000.0}) is False

    def test_duplicata_retorna_false(self, db_patch):
        from utils.db_funcionarios import inserir_funcionario
        inserir_funcionario({"nome": "Duplicado"})
        resultado = inserir_funcionario({"nome": "Duplicado"})
        assert resultado is False

    def test_defaults_sao_aplicados(self, db_patch):
        from utils.db_funcionarios import inserir_funcionario, get_funcionarios
        inserir_funcionario({"nome": "Simples"})
        df = get_funcionarios(status="todos")
        row = df[df["nome"] == "Simples"].iloc[0]
        assert row["equipe"] == "A"
        assert row["tipo_escala"] == "5x2"


# ═══════════════════════════════════════════════════════════════════════════════
# atualizar_funcionario
# ═══════════════════════════════════════════════════════════════════════════════

class TestAtualizarFuncionario:

    def _inserir_e_obter_id(self, conn, nome="Func Teste"):
        conn.execute("INSERT INTO funcionarios (nome, status) VALUES (?, 'ativo')", (nome,))
        conn.commit()
        row = conn.execute("SELECT id FROM funcionarios WHERE nome=?", (nome,)).fetchone()
        return row["id"]

    def test_atualiza_campo_simples(self, db_patch):
        fid = self._inserir_e_obter_id(db_patch)
        from utils.db_funcionarios import atualizar_funcionario
        resultado = atualizar_funcionario(fid, {"funcao": "Supervisor"})
        assert resultado is True
        row = db_patch.execute("SELECT funcao FROM funcionarios WHERE id=?", (fid,)).fetchone()
        assert row["funcao"] == "Supervisor"

    def test_atualiza_salario(self, db_patch):
        fid = self._inserir_e_obter_id(db_patch)
        from utils.db_funcionarios import atualizar_funcionario
        atualizar_funcionario(fid, {"salario_base": 5000.0})
        row = db_patch.execute("SELECT salario_base FROM funcionarios WHERE id=?", (fid,)).fetchone()
        assert row["salario_base"] == 5000.0

    def test_id_inexistente_retorna_true_sem_erro(self, db_patch):
        """SQLite UPDATE de ID inexistente não lança exceção — deve retornar True."""
        from utils.db_funcionarios import atualizar_funcionario
        resultado = atualizar_funcionario(99999, {"funcao": "Ghost"})
        assert resultado is True

    def test_atualiza_updated_at(self, db_patch):
        fid = self._inserir_e_obter_id(db_patch)
        from utils.db_funcionarios import atualizar_funcionario
        atualizar_funcionario(fid, {"funcao": "Operador"})
        row = db_patch.execute("SELECT updated_at FROM funcionarios WHERE id=?", (fid,)).fetchone()
        assert row["updated_at"] is not None


# ═══════════════════════════════════════════════════════════════════════════════
# desativar_funcionario — soft delete
# ═══════════════════════════════════════════════════════════════════════════════

class TestDesativarFuncionario:

    def _inserir_ativo(self, conn, nome="Funcionario Ativo"):
        conn.execute("INSERT INTO funcionarios (nome, status) VALUES (?, 'ativo')", (nome,))
        conn.commit()
        return conn.execute("SELECT id FROM funcionarios WHERE nome=?", (nome,)).fetchone()["id"]

    def test_retorna_true(self, db_patch):
        fid = self._inserir_ativo(db_patch)
        from utils.db_funcionarios import desativar_funcionario
        assert desativar_funcionario(fid) is True

    def test_status_muda_para_inativo(self, db_patch):
        fid = self._inserir_ativo(db_patch)
        from utils.db_funcionarios import desativar_funcionario
        desativar_funcionario(fid)
        row = db_patch.execute("SELECT status FROM funcionarios WHERE id=?", (fid,)).fetchone()
        assert row["status"].lower() == "inativo"

    def test_registro_nao_e_removido(self, db_patch):
        """Soft delete — o funcionário ainda existe no banco."""
        fid = self._inserir_ativo(db_patch)
        from utils.db_funcionarios import desativar_funcionario
        desativar_funcionario(fid)
        count = db_patch.execute("SELECT COUNT(*) FROM funcionarios WHERE id=?", (fid,)).fetchone()[0]
        assert count == 1

    def test_nao_aparece_em_get_ativos_apos_desativar(self, db_patch):
        fid = self._inserir_ativo(db_patch, "Para Desativar")
        from utils.db_funcionarios import desativar_funcionario, get_funcionarios
        desativar_funcionario(fid)
        df = get_funcionarios(status="ativo")
        assert "Para Desativar" not in df["nome"].tolist()
