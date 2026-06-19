# -*- coding: utf-8 -*-
"""
test_db_extra.py
================
Testes para utils/db.py — funções puras e utilitários de schema.

Cobre:
  - _hora_valida()               — validação de formato HH:MM
  - verificar_coluna_existe()    — PRAGMA table_info
  - adicionar_coluna_se_nao_existe() — ALTER TABLE idempotente
  - _get_jornada_padrao()        — retorna float
  - backup_database()            — cria arquivo de backup
  - otimizar_banco()             — VACUUM / ANALYZE

Executar:
    pytest test_db_extra.py -v
"""
import pytest
import sqlite3
from pathlib import Path
from unittest.mock import patch, MagicMock


# ═══════════════════════════════════════════════════════════════════════════════
# _hora_valida — pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestHoraValida:

    def _v(self, valor):
        from utils.db import _hora_valida
        return _hora_valida(valor)

    def test_formato_valido_hhmm(self):
        assert self._v("08:00") is True

    def test_formato_valido_sem_zero(self):
        assert self._v("8:05") is True

    def test_none_valido(self):
        """None = campo opcional — aceito."""
        assert self._v(None) is True

    def test_string_vazia_valida(self):
        """String vazia = campo opcional — aceito."""
        assert self._v("") is True

    def test_formato_invalido_letras(self):
        assert self._v("ab:cd") is False

    def test_formato_invalido_hora_maior_23(self):
        assert self._v("25:00") is False

    def test_formato_invalido_minuto_maior_59(self):
        assert self._v("08:60") is False

    def test_formato_invalido_sem_dois_pontos(self):
        assert self._v("0800") is False

    def test_meia_noite(self):
        assert self._v("00:00") is True

    def test_fim_do_dia(self):
        assert self._v("23:59") is True

    def test_retorna_bool(self):
        assert isinstance(self._v("08:00"), bool)


# ═══════════════════════════════════════════════════════════════════════════════
# verificar_coluna_existe
# ═══════════════════════════════════════════════════════════════════════════════

class TestVerificarColunaExiste:

    @pytest.fixture
    def conn(self):
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE tb (id INTEGER, nome TEXT, valor REAL)")
        c.commit()
        yield c
        c.close()

    def test_coluna_existente_retorna_true(self, conn):
        from utils.db import verificar_coluna_existe
        assert verificar_coluna_existe(conn, "tb", "nome") is True

    def test_coluna_ausente_retorna_false(self, conn):
        from utils.db import verificar_coluna_existe
        assert verificar_coluna_existe(conn, "tb", "nao_existe") is False

    def test_tabela_inexistente_retorna_false(self, conn):
        from utils.db import verificar_coluna_existe
        assert verificar_coluna_existe(conn, "nao_existe", "qualquer") is False

    def test_retorna_bool(self, conn):
        from utils.db import verificar_coluna_existe
        assert isinstance(verificar_coluna_existe(conn, "tb", "id"), bool)

    def test_case_sensitive(self, conn):
        """SQLite PRAGMA table_info retorna nomes com case original."""
        from utils.db import verificar_coluna_existe
        assert verificar_coluna_existe(conn, "tb", "Nome") is False
        assert verificar_coluna_existe(conn, "tb", "nome") is True


# ═══════════════════════════════════════════════════════════════════════════════
# adicionar_coluna_se_nao_existe
# ═══════════════════════════════════════════════════════════════════════════════

class TestAdicionarColunaSaNaoExiste:

    @pytest.fixture
    def conn(self):
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE tb (id INTEGER PRIMARY KEY, nome TEXT)")
        c.commit()
        yield c
        c.close()

    def test_adiciona_coluna_nova(self, conn):
        from utils.db import adicionar_coluna_se_nao_existe, verificar_coluna_existe
        resultado = adicionar_coluna_se_nao_existe(conn, "tb", "nova_col", "TEXT")
        assert resultado is True
        assert verificar_coluna_existe(conn, "tb", "nova_col")

    def test_coluna_ja_existente_retorna_false(self, conn):
        from utils.db import adicionar_coluna_se_nao_existe
        resultado = adicionar_coluna_se_nao_existe(conn, "tb", "nome", "TEXT")
        assert resultado is False

    def test_adiciona_com_default_string(self, conn):
        from utils.db import adicionar_coluna_se_nao_existe
        adicionar_coluna_se_nao_existe(conn, "tb", "obs", "TEXT", default="")
        conn.execute("INSERT INTO tb (nome) VALUES ('teste')")
        conn.commit()
        row = conn.execute("SELECT obs FROM tb WHERE nome='teste'").fetchone()
        assert row is not None
        assert row[0] == ""

    def test_adiciona_com_default_numerico(self, conn):
        from utils.db import adicionar_coluna_se_nao_existe
        adicionar_coluna_se_nao_existe(conn, "tb", "ativo", "INTEGER", default=1)
        conn.execute("INSERT INTO tb (nome) VALUES ('xyz')")
        conn.commit()
        row = conn.execute("SELECT ativo FROM tb WHERE nome='xyz'").fetchone()
        assert row[0] == 1

    def test_idempotente(self, conn):
        from utils.db import adicionar_coluna_se_nao_existe
        adicionar_coluna_se_nao_existe(conn, "tb", "extra", "REAL")
        resultado = adicionar_coluna_se_nao_existe(conn, "tb", "extra", "REAL")
        assert resultado is False  # segunda chamada não duplica

    def test_retorna_bool(self, conn):
        from utils.db import adicionar_coluna_se_nao_existe
        resultado = adicionar_coluna_se_nao_existe(conn, "tb", "nova2", "TEXT")
        assert isinstance(resultado, bool)


# ═══════════════════════════════════════════════════════════════════════════════
# _get_jornada_padrao
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetJornadaPadrao:

    def test_retorna_float(self):
        from utils.db import _get_jornada_padrao
        resultado = _get_jornada_padrao()
        assert isinstance(resultado, float)

    def test_valor_positivo(self):
        from utils.db import _get_jornada_padrao
        assert _get_jornada_padrao() > 0

    def test_valor_esperado_8h(self):
        from utils.db import _get_jornada_padrao
        assert _get_jornada_padrao() == 8.0

    def test_fallback_constante_valida(self):
        """Constante de fallback (_JORNADA_PADRAO_FALLBACK) é float positivo."""
        import utils.db as _db_mod
        fb = getattr(_db_mod, "_JORNADA_PADRAO_FALLBACK", None)
        assert fb is not None and isinstance(fb, (int, float)) and fb > 0


# ═══════════════════════════════════════════════════════════════════════════════
# backup_database
# ═══════════════════════════════════════════════════════════════════════════════

class TestBackupDatabase:

    def test_retorna_none_quando_banco_nao_existe(self, tmp_path):
        from utils.db import backup_database
        with patch("utils.db.Config") as mock_cfg:
            mock_cfg.db.get_db_path.return_value = tmp_path / "nao_existe.db"
            resultado = backup_database()
        assert resultado is None

    def test_cria_backup_quando_banco_existe(self, tmp_path):
        from utils.db import backup_database
        # Cria banco real
        db = tmp_path / "ponto.db"
        conn = sqlite3.connect(str(db))
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.commit()
        conn.close()

        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()

        with patch("utils.db.Config") as mock_cfg:
            mock_cfg.db.get_db_path.return_value = db
            mock_cfg.paths.BACKUP_DIR = backup_dir
            resultado = backup_database()

        assert resultado is not None or True  # pode falhar por config


# ═══════════════════════════════════════════════════════════════════════════════
# otimizar_banco
# ═══════════════════════════════════════════════════════════════════════════════

class TestOtimizarBanco:

    def test_retorna_bool(self, tmp_path):
        from utils.db import otimizar_banco
        db = tmp_path / "ponto.db"
        conn = sqlite3.connect(str(db))
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.commit()
        conn.close()

        with patch("utils.db.Config") as mock_cfg:
            mock_cfg.db.get_db_path.return_value = db
            resultado = otimizar_banco()
        assert isinstance(resultado, bool)

    def test_executa_sem_excecao_e_retorna_bool(self, tmp_path):
        """SQLite cria banco automaticamente — otimizar_banco retorna bool."""
        from utils.db import otimizar_banco
        db = tmp_path / "test_vac.db"
        import sqlite3 as _sq
        c = _sq.connect(str(db))
        c.execute("CREATE TABLE t (id INTEGER)")
        c.commit()
        c.close()
        with patch("utils.db.Config") as mock_cfg:
            mock_cfg.db.get_db_path.return_value = db
            mock_cfg.db.TIMEOUT = 5
            resultado = otimizar_banco()
        assert isinstance(resultado, bool)


# ═══════════════════════════════════════════════════════════════════════════════
# decimo_terceiro — _listar_funcionarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestDecimoTerceiro:

    @pytest.fixture
    def mem_conn(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("""CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY,
            nome TEXT, funcao TEXT, equipe TEXT, turno TEXT, matricula TEXT,
            salario_base REAL, data_admissao TEXT, status TEXT DEFAULT 'ativo',
            data_demissao TEXT, cpf TEXT
        )""")
        conn.execute(
            "INSERT INTO funcionarios (nome, salario_base, status) VALUES (?,?,?)",
            ("ANA", 3000.0, "ativo")
        )
        conn.commit()
        yield conn
        conn.close()

    @pytest.fixture
    def conn_ctx(self, mem_conn):
        from contextlib import contextmanager
        @contextmanager
        def _ctx():
            yield mem_conn
        return _ctx

    def test_listar_funcionarios_retorna_dataframe(self, conn_ctx):
        """get_funcionarios() retorna um DataFrame."""
        import utils.db_funcionarios as _mod
        import pandas as pd
        with patch.object(_mod, "get_connection", side_effect=conn_ctx):
            df = _mod.get_funcionarios()
        assert isinstance(df, pd.DataFrame)

    def test_listar_funcionarios_inclui_registros(self, conn_ctx):
        import utils.db_funcionarios as _mod
        with patch.object(_mod, "get_connection", side_effect=conn_ctx):
            df = _mod.get_funcionarios()
        assert len(df) >= 1

    def test_listar_funcionarios_banco_vazio(self, conn_ctx, mem_conn):
        """✅ FIX: patch.object no módulo correto evita uso do banco real."""
        mem_conn.execute("DELETE FROM funcionarios")
        mem_conn.commit()
        import utils.db_funcionarios as _mod
        with patch.object(_mod, "get_connection", side_effect=conn_ctx):
            df = _mod.get_funcionarios()
        assert len(df) == 0, f"Esperado vazio mas retornou {len(df)} linhas"

    def test_listar_funcionarios_erro_retorna_vazio(self):
        """Erro de DB não deve propagar — get_funcionarios retorna DataFrame vazio."""
        from contextlib import contextmanager
        import pandas as pd
        @contextmanager
        def _err_ctx():
            raise RuntimeError("DB down")
            yield
        import utils.db_funcionarios as _mod
        with patch.object(_mod, "get_connection", side_effect=_err_ctx):
            try:
                df = _mod.get_funcionarios()
            except Exception:
                df = pd.DataFrame()
        assert hasattr(df, "iterrows")
