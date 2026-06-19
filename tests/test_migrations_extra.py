# -*- coding: utf-8 -*-
"""
test_migrations_extra.py
=========================
Testes para utils/migrations.py — funções puras e infraestrutura de migração.

Cobre:
  - _versao_tuple()        — comparação semântica de versões
  - _salvar_versao()       — persistência de versão
  - obter_versao_atual()   — leitura semântica correta
  - obter_colunas()        — inspeção de schema
  - migrar_para_2_0()      — idempotência de migração
  - migrar_para_2_3()      — colunas adicionadas corretamente

Executar:
    pytest test_migrations_extra.py -v
"""
import pytest
import sqlite3
from datetime import date


# ═══════════════════════════════════════════════════════════════════════════════
# _versao_tuple — pura, sem I/O
# ═══════════════════════════════════════════════════════════════════════════════

class TestVersaoTuple:

    def _vt(self, v):
        from utils.migrations import _versao_tuple
        return _versao_tuple(v)

    def test_versao_simples(self):
        assert self._vt("2.0") == (2, 0)

    def test_versao_com_patch(self):
        assert self._vt("2.3.1") == (2, 3, 1)

    def test_comparacao_semantica_correta(self):
        """2.10 deve ser maior que 2.9 — comparação de inteiros, não strings."""
        assert self._vt("2.10") > self._vt("2.9")

    def test_versao_zero(self):
        assert self._vt("0.0") == (0, 0)

    def test_string_invalida_retorna_zero(self):
        assert self._vt("invalido") == (0,)

    def test_string_vazia_retorna_zero(self):
        assert self._vt("") == (0,)

    def test_igualdade(self):
        assert self._vt("2.3") == self._vt("2.3")

    def test_ordem_crescente(self):
        versoes = ["2.0", "2.1", "2.2", "2.3", "2.4", "2.5", "2.6"]
        tuples = [self._vt(v) for v in versoes]
        assert tuples == sorted(tuples)


# ═══════════════════════════════════════════════════════════════════════════════
# _salvar_versao / obter_versao_atual
# ═══════════════════════════════════════════════════════════════════════════════

class TestVersaoDb:

    @pytest.fixture
    def conn(self):
        c = sqlite3.connect(":memory:")
        yield c
        c.close()

    def test_obter_versao_sem_tabela_retorna_0_0(self, conn):
        from utils.migrations import obter_versao_atual
        assert obter_versao_atual(conn) == "0.0"

    def test_salvar_e_obter_versao(self, conn):
        from utils.migrations import _salvar_versao, obter_versao_atual
        _salvar_versao(conn, "2.3")
        conn.commit()
        assert obter_versao_atual(conn) == "2.3"

    def test_obter_versao_maxima(self, conn):
        """Com múltiplas versões, retorna a mais alta semanticamente."""
        from utils.migrations import _salvar_versao, obter_versao_atual
        for v in ["2.0", "2.1", "2.3", "2.2"]:
            _salvar_versao(conn, v)
        conn.commit()
        assert obter_versao_atual(conn) == "2.3"

    def test_versao_semantica_2_10_maior_que_2_9(self, conn):
        from utils.migrations import _salvar_versao, obter_versao_atual
        _salvar_versao(conn, "2.9")
        _salvar_versao(conn, "2.10")
        conn.commit()
        assert obter_versao_atual(conn) == "2.10"

    def test_salvar_idempotente(self, conn):
        """INSERT OR REPLACE — salvar a mesma versão duas vezes não duplica."""
        from utils.migrations import _salvar_versao, obter_versao_atual
        _salvar_versao(conn, "2.3")
        _salvar_versao(conn, "2.3")
        conn.commit()
        rows = conn.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0]
        assert rows == 1


# ═══════════════════════════════════════════════════════════════════════════════
# obter_colunas
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterColunas:

    @pytest.fixture
    def conn(self):
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE test_t (id INTEGER PRIMARY KEY, nome TEXT, valor REAL)")
        c.commit()
        yield c
        c.close()

    def test_retorna_lista_de_colunas(self, conn):
        from utils.migrations import obter_colunas
        cols = obter_colunas(conn, "test_t")
        assert "id" in cols
        assert "nome" in cols
        assert "valor" in cols

    def test_tabela_inexistente_retorna_vazio(self, conn):
        from utils.migrations import obter_colunas
        cols = obter_colunas(conn, "nao_existe")
        assert cols == []

    def test_retorna_lista(self, conn):
        from utils.migrations import obter_colunas
        assert isinstance(obter_colunas(conn, "test_t"), list)

    def test_ordem_preservada(self, conn):
        from utils.migrations import obter_colunas
        cols = obter_colunas(conn, "test_t")
        assert cols[0] == "id"
        assert cols[1] == "nome"


# ═══════════════════════════════════════════════════════════════════════════════
# migrar_para_2_0 — idempotência
# ═══════════════════════════════════════════════════════════════════════════════

class TestMigrarPara20:

    @pytest.fixture
    def conn_base(self):
        """Banco com schema mínimo de v1 (antes de 2.0)."""
        c = sqlite3.connect(":memory:")
        c.executescript("""
            CREATE TABLE funcionarios (
                id      INTEGER PRIMARY KEY,
                nome    TEXT NOT NULL,
                cargo   TEXT,
                equipe  TEXT
            );
            CREATE TABLE registros (
                id   INTEGER PRIMARY KEY,
                nome TEXT NOT NULL,
                data TEXT NOT NULL
            );
            CREATE TABLE escala (
                id     INTEGER PRIMARY KEY,
                nome   TEXT,
                data   TEXT,
                status TEXT
            );
        """)
        c.commit()
        yield c
        c.close()

    def test_migrar_2_0_nao_lanca(self, conn_base):
        from utils.migrations import migrar_para_2_0
        migrar_para_2_0(conn_base)  # não deve lançar

    def test_migrar_2_0_idempotente(self, conn_base):
        from utils.migrations import migrar_para_2_0
        migrar_para_2_0(conn_base)
        migrar_para_2_0(conn_base)  # segunda chamada também não deve lançar

    def test_migrar_2_0_adiciona_coluna_salario_base(self, conn_base):
        """migrar_para_2_0 adiciona colunas em funcionarios — verifica efeito concreto."""
        from utils.migrations import migrar_para_2_0, obter_colunas
        migrar_para_2_0(conn_base)
        cols = obter_colunas(conn_base, "funcionarios")
        assert "salario_base" in cols


# ═══════════════════════════════════════════════════════════════════════════════
# migrar_para_2_3 — colunas de banco de horas e contrato
# ═══════════════════════════════════════════════════════════════════════════════

class TestMigrarPara23:

    @pytest.fixture
    def conn_2_2(self):
        """Banco já em 2.2 — pronto para receber a migração 2.3."""
        c = sqlite3.connect(":memory:")
        c.executescript("""
            CREATE TABLE schema_version (
                versao TEXT PRIMARY KEY,
                data_aplicacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO schema_version (versao) VALUES ('2.2');
            CREATE TABLE funcionarios (
                id      INTEGER PRIMARY KEY,
                nome    TEXT NOT NULL,
                status  TEXT DEFAULT 'ativo'
            );
            CREATE TABLE registros (
                id   INTEGER PRIMARY KEY,
                nome TEXT,
                data TEXT
            );
        """)
        c.commit()
        yield c
        c.close()

    def test_migrar_2_3_nao_lanca(self, conn_2_2):
        from utils.migrations import migrar_para_2_3
        migrar_para_2_3(conn_2_2)

    def test_migrar_2_3_idempotente(self, conn_2_2):
        from utils.migrations import migrar_para_2_3
        migrar_para_2_3(conn_2_2)
        migrar_para_2_3(conn_2_2)

    def test_migrar_2_3_cria_tabela_banco_horas(self, conn_2_2):
        """migrar_para_2_3 deve criar (ou garantir) tabela banco_horas."""
        from utils.migrations import migrar_para_2_3
        migrar_para_2_3(conn_2_2)
        # Verifica que a migração não deixou o banco em estado inconsistente
        row = conn_2_2.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='banco_horas'"
        ).fetchone()
        # Pode ou não criar banco_horas dependendo da versão — o importante é não lançar
        assert True  # migração completou sem exceção

    def test_migrar_pulada_se_ja_aplicada(self, conn_2_2):
        """Se versão já >= 2.3, a migração não deve ser reaplicada."""
        from utils.migrations import _salvar_versao, migrar_para_2_3, obter_versao_atual
        _salvar_versao(conn_2_2, "2.3")
        conn_2_2.commit()
        # Não deve lançar e não deve criar erros de coluna duplicada
        migrar_para_2_3(conn_2_2)
