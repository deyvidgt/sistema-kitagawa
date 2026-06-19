# -*- coding: utf-8 -*-
"""
tests/test_migrations.py
Testes unitários para utils/migrations.py — fluxo de migrações do schema.

Executar:
    pytest tests/test_migrations.py -v
"""
import pytest
import sqlite3
from unittest.mock import patch
from contextlib import contextmanager


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURE: banco em memória com schema mínimo
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            status TEXT DEFAULT 'Ativo',
            salario_base REAL DEFAULT 0.0
        );
        CREATE TABLE IF NOT EXISTS registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT,
            saida TEXT,
            normal REAL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS escala (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            status TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ponto_registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS configuracoes (
            chave TEXT PRIMARY KEY,
            valor TEXT,
            descricao TEXT,
            tipo TEXT
        );
    """)
    yield conn
    conn.close()


@pytest.fixture
def conn_patch(mem_conn):
    @contextmanager
    def _fake():
        try:
            yield mem_conn
            mem_conn.commit()
        except Exception:
            mem_conn.rollback()
            raise
    with patch("utils.migrations.get_connection", side_effect=_fake):
        yield mem_conn


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: obter_colunas
# ─────────────────────────────────────────────────────────────────────────────

class TestObterColunas:
    def test_retorna_colunas_existentes(self, mem_conn):
        from utils.migrations import obter_colunas
        cols = obter_colunas(mem_conn, "funcionarios")
        assert "nome" in cols
        assert "status" in cols

    def test_tabela_inexistente_retorna_lista_vazia(self, mem_conn):
        from utils.migrations import obter_colunas
        cols = obter_colunas(mem_conn, "tabela_fantasma")
        assert cols == []


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: obter_versao_atual / salvar_versao
# ─────────────────────────────────────────────────────────────────────────────

class TestVersao:
    def test_versao_inicial_e_zero(self, mem_conn):
        from utils.migrations import obter_versao_atual
        # ✅ FIX: obter_versao_atual retorna "0.0" quando tabela não existe (não "0")
        assert obter_versao_atual(mem_conn) == "0.0"

    def test_salvar_e_recuperar_versao(self, mem_conn):
        from utils.migrations import obter_versao_atual, _salvar_versao
        _salvar_versao(mem_conn, "2.3")
        assert obter_versao_atual(mem_conn) == "2.3"

    def test_versao_tuple_comparacao(self):
        from utils.migrations import _versao_tuple
        assert _versao_tuple("2.10") > _versao_tuple("2.9")
        assert _versao_tuple("3.0") > _versao_tuple("2.99")
        assert _versao_tuple("1.0") == _versao_tuple("1.0")


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: migrar_para_2_3 (idempotência)
# ─────────────────────────────────────────────────────────────────────────────

class TestMigrarPara23:
    def test_adiciona_colunas_em_funcionarios(self, mem_conn):
        from utils.migrations import migrar_para_2_3, obter_colunas
        migrar_para_2_3(mem_conn)
        cols = obter_colunas(mem_conn, "funcionarios")
        assert "data_fim_experiencia" in cols
        assert "tipo_contrato" in cols

    def test_cria_tabela_banco_horas(self, mem_conn):
        from utils.migrations import migrar_para_2_3
        migrar_para_2_3(mem_conn)
        tabelas = {r[0] for r in mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        assert "banco_horas" in tabelas

    def test_cria_tabela_atestados(self, mem_conn):
        from utils.migrations import migrar_para_2_3
        migrar_para_2_3(mem_conn)
        tabelas = {r[0] for r in mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        assert "atestados" in tabelas

    def test_cria_tabela_descontos_holerite(self, mem_conn):
        """✅ FIX: descontos_holerite foi adicionada à migração 2.3 — deve existir após a migração."""
        from utils.migrations import migrar_para_2_3
        migrar_para_2_3(mem_conn)
        tabelas = {r[0] for r in mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        assert "descontos_holerite" in tabelas

    def test_cria_tabela_ocorrencias(self, mem_conn):
        """✅ FIX: ocorrencias foi adicionada à migração 2.3 — deve existir após a migração."""
        from utils.migrations import migrar_para_2_3
        migrar_para_2_3(mem_conn)
        tabelas = {r[0] for r in mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        assert "ocorrencias" in tabelas

    def test_migracao_e_idempotente(self, mem_conn):
        """Rodar a migração duas vezes não deve lançar exceção."""
        from utils.migrations import migrar_para_2_3
        migrar_para_2_3(mem_conn)
        migrar_para_2_3(mem_conn)  # segunda chamada deve ser no-op

    def test_migracao_pula_se_ja_aplicada(self, mem_conn):
        """Se versão >= 2.3, migrar_para_2_3 deve retornar sem alterar nada."""
        from utils.migrations import migrar_para_2_3, _salvar_versao, obter_colunas
        _salvar_versao(mem_conn, "2.3")
        # Remove coluna tipo_contrato para confirmar que não é re-adicionada
        # (SQLite não suporta DROP COLUMN em versões antigas, mas podemos checar via contagem)
        cols_antes = obter_colunas(mem_conn, "funcionarios")
        migrar_para_2_3(mem_conn)
        cols_depois = obter_colunas(mem_conn, "funcionarios")
        assert len(cols_antes) == len(cols_depois)  # nenhuma coluna adicionada



# ─────────────────────────────────────────────────────────────────────────────
# TESTES: migrar_para_2_4
# ─────────────────────────────────────────────────────────────────────────────

class TestMigrarPara24:
    def test_grava_versao_2_4(self, mem_conn):
        """Após rodar a migração 2.4, versão gravada deve ser '2.4'."""
        from utils.migrations import migrar_para_2_4, obter_versao_atual
        migrar_para_2_4(mem_conn)
        assert obter_versao_atual(mem_conn) == "2.4"

    def test_idempotente(self, mem_conn):
        """Rodar duas vezes não levanta exceção e versão continua 2.4."""
        from utils.migrations import migrar_para_2_4, obter_versao_atual
        migrar_para_2_4(mem_conn)
        migrar_para_2_4(mem_conn)
        assert obter_versao_atual(mem_conn) == "2.4"

    def test_pula_se_ja_aplicada(self, mem_conn):
        """Se versão já >= 2.4, não faz nada (sem erro)."""
        from utils.migrations import migrar_para_2_4, _salvar_versao, obter_versao_atual
        _salvar_versao(mem_conn, "2.4")
        versao_antes = obter_versao_atual(mem_conn)
        migrar_para_2_4(mem_conn)
        assert obter_versao_atual(mem_conn) == versao_antes


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: migrar_para_2_5 — índice de performance em registros(nome, data)
# ─────────────────────────────────────────────────────────────────────────────

class TestMigrarPara25:
    def test_cria_indice_registros_nome_data(self, mem_conn):
        """Migração 2.5 deve criar o índice idx_registros_nome_data."""
        from utils.migrations import migrar_para_2_5
        migrar_para_2_5(mem_conn)
        indices = {
            r[1] for r in mem_conn.execute(
                "SELECT type, name FROM sqlite_master WHERE type='index'"
            ).fetchall()
        }
        assert "idx_registros_nome_data" in indices

    def test_grava_versao_2_5(self, mem_conn):
        """Após migração 2.5, versão deve ser '2.5'."""
        from utils.migrations import migrar_para_2_5, obter_versao_atual
        migrar_para_2_5(mem_conn)
        assert obter_versao_atual(mem_conn) == "2.5"

    def test_idempotente(self, mem_conn):
        """Rodar 2.5 duas vezes não levanta exceção (CREATE INDEX IF NOT EXISTS)."""
        from utils.migrations import migrar_para_2_5, obter_versao_atual
        migrar_para_2_5(mem_conn)
        migrar_para_2_5(mem_conn)
        assert obter_versao_atual(mem_conn) == "2.5"

    def test_pula_se_ja_aplicada(self, mem_conn):
        """Se versão >= 2.5, a migração não deve re-executar."""
        from utils.migrations import migrar_para_2_5, _salvar_versao, obter_versao_atual
        _salvar_versao(mem_conn, "2.5")
        migrar_para_2_5(mem_conn)
        # Versão não deve ter sido alterada
        assert obter_versao_atual(mem_conn) == "2.5"

    def test_indice_acelera_consulta_por_nome_e_data(self, mem_conn):
        """Consulta WHERE nome=? AND data LIKE deve usar o índice (EXPLAIN QUERY PLAN)."""
        from utils.migrations import migrar_para_2_5
        # Popula 50 registros
        mem_conn.executemany(
            "INSERT INTO registros (nome, data, entrada, saida, normal) VALUES (?,?,?,?,?)",
            [(f"FUNC_{i%5}", f"2026-{(i%12)+1:02d}-{(i%28)+1:02d}", "08:00", "17:00", 8.0)
             for i in range(50)],
        )
        mem_conn.commit()
        migrar_para_2_5(mem_conn)
        plan = mem_conn.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM registros WHERE nome=? AND data LIKE ?",
            ("FUNC_0", "2026-03-%"),
        ).fetchall()
        plan_text = " ".join(str(r) for r in plan).upper()
        # O plano deve mencionar o índice ou SEARCH (não SCAN completo)
        assert "SEARCH" in plan_text or "IDX_REGISTROS" in plan_text


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: inicializar_banco_otimizado — com asserções reais
# ─────────────────────────────────────────────────────────────────────────────

class TestInicializarBancoOtimizado:
    """
    Cada teste reseta _migracoes_executadas antes de rodar para garantir
    que inicializar_banco_otimizado execute de verdade (a flag de módulo
    evita re-execução em produção, mas nos testes precisamos de execução fresh).
    """

    def setup_method(self):
        """Reseta o flag de módulo antes de cada teste desta classe."""
        import utils.migrations as _mig
        _mig._migracoes_executadas = False

    def test_executa_sem_excecao(self, conn_patch):
        """inicializar_banco_otimizado não deve lançar exceção."""
        from utils.migrations import inicializar_banco_otimizado
        inicializar_banco_otimizado()

    def test_e_idempotente(self, conn_patch):
        """Chamar duas vezes consecutivas não deve lançar exceção."""
        from utils.migrations import inicializar_banco_otimizado
        inicializar_banco_otimizado()
        import utils.migrations as _mig
        _mig._migracoes_executadas = False  # força segunda execução real
        inicializar_banco_otimizado()

    def test_schema_version_gravada(self, conn_patch):
        """Após execução, tabela schema_version deve ter ao menos uma linha."""
        from utils.migrations import inicializar_banco_otimizado
        inicializar_banco_otimizado()
        rows = conn_patch.execute(
            "SELECT versao FROM schema_version"
        ).fetchall()
        assert len(rows) >= 1
        assert rows[0][0] != ""  # versão não pode ser string vazia

    def test_tabelas_core_existem_apos_init(self, conn_patch):
        """As tabelas fundamentais devem existir após inicialização."""
        from utils.migrations import inicializar_banco_otimizado
        inicializar_banco_otimizado()
        tabelas = {r[0] for r in conn_patch.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        for tabela_esperada in ("funcionarios", "registros", "escala"):
            assert tabela_esperada in tabelas, f"Tabela '{tabela_esperada}' não encontrada"

    def test_flag_migracoes_executadas_e_setada(self, conn_patch):
        """Após execução, o flag de módulo deve ser True (evita re-execução)."""
        import utils.migrations as _mig_mod
        _mig_mod._migracoes_executadas = False  # reset para garantir execução
        from utils.migrations import inicializar_banco_otimizado
        inicializar_banco_otimizado()
        assert _mig_mod._migracoes_executadas is True


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: migrar_para_2_6 — normalização nome_funcionario → nome em registros
# ─────────────────────────────────────────────────────────────────────────────

class TestMigrarPara2_6:
    """Testa a migração 2.6 que normaliza a coluna nome_funcionario → nome."""

    def _prep(self, conn) -> None:
        """Cria schema_version e registra versão 2.5 para acionar a 2.6."""
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_version (
                versao TEXT PRIMARY KEY,
                data_aplicacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        from utils.migrations import _salvar_versao
        _salvar_versao(conn, "2.5")

    def test_nao_executa_se_versao_atual_ja_e_2_6(self, mem_conn):
        """Se o banco já está em 2.6, a migração é um no-op."""
        from utils.migrations import migrar_para_2_6, _salvar_versao, obter_versao_atual
        mem_conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_version (
                versao TEXT PRIMARY KEY,
                data_aplicacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        _salvar_versao(mem_conn, "2.6")
        # Banco só tem coluna 'nome' — migrar_para_2_6 não deve adicionar nem errar
        migrar_para_2_6(mem_conn)
        assert obter_versao_atual(mem_conn) == "2.6"

    def test_schema_ja_canônico_nome_nada_muda(self, mem_conn):
        """Banco com coluna 'nome' (já canônico) — migração registra 2.6 sem tocar."""
        self._prep(mem_conn)
        from utils.migrations import migrar_para_2_6, obter_versao_atual
        migrar_para_2_6(mem_conn)
        cols = [r[1] for r in mem_conn.execute("PRAGMA table_info(registros)").fetchall()]
        assert "nome" in cols
        assert obter_versao_atual(mem_conn) == "2.6"

    def test_renomeia_nome_funcionario_para_nome(self, mem_conn):
        """Banco legado com 'nome_funcionario' deve ter a coluna renomeada para 'nome'."""
        self._prep(mem_conn)
        # Recriar registros SEM 'nome', COM 'nome_funcionario'
        mem_conn.execute("DROP TABLE IF EXISTS registros")
        mem_conn.execute("""
            CREATE TABLE registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT NOT NULL,
                data TEXT NOT NULL
            )
        """)
        mem_conn.execute("INSERT INTO registros (nome_funcionario, data) VALUES ('JOAO', '2026-01-01')")
        mem_conn.commit()

        from utils.migrations import migrar_para_2_6, obter_versao_atual
        migrar_para_2_6(mem_conn)

        cols = [r[1] for r in mem_conn.execute("PRAGMA table_info(registros)").fetchall()]
        # Após migração deve existir 'nome' (seja por RENAME ou cópia)
        assert "nome" in cols, f"Coluna 'nome' não encontrada após migração. Colunas: {cols}"
        assert obter_versao_atual(mem_conn) == "2.6"

    def test_dados_preservados_apos_migracao(self, mem_conn):
        """Os dados da coluna nome_funcionario devem estar em 'nome' após a migração."""
        self._prep(mem_conn)
        mem_conn.execute("DROP TABLE IF EXISTS registros")
        mem_conn.execute("""
            CREATE TABLE registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT NOT NULL,
                data TEXT NOT NULL
            )
        """)
        mem_conn.execute("INSERT INTO registros (nome_funcionario, data) VALUES ('MARIA', '2026-02-01')")
        mem_conn.commit()

        from utils.migrations import migrar_para_2_6
        migrar_para_2_6(mem_conn)

        rows = mem_conn.execute("SELECT nome FROM registros").fetchall()
        assert rows, "Nenhuma linha encontrada após migração"
        assert rows[0][0] == "MARIA", f"Dado não preservado: {rows[0][0]}"

    def test_ambas_colunas_sincroniza_nome(self, mem_conn):
        """Se 'nome' existe mas está NULL, copia de 'nome_funcionario'."""
        self._prep(mem_conn)
        mem_conn.execute("DROP TABLE IF EXISTS registros")
        mem_conn.execute("""
            CREATE TABLE registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT,
                nome_funcionario TEXT NOT NULL,
                data TEXT NOT NULL
            )
        """)
        mem_conn.execute(
            "INSERT INTO registros (nome, nome_funcionario, data) VALUES (NULL, 'PEDRO', '2026-03-01')"
        )
        mem_conn.commit()

        from utils.migrations import migrar_para_2_6
        migrar_para_2_6(mem_conn)

        rows = mem_conn.execute("SELECT nome FROM registros").fetchall()
        assert rows[0][0] == "PEDRO", f"Sincronização falhou: {rows[0][0]}"


# ═══════════════════════════════════════════════════════════════════════════════
# executar_migracoes (nova função)
# ═══════════════════════════════════════════════════════════════════════════════

class TestExecutarMigracoes:

    @pytest.fixture
    def conn_patch(self, mem_conn):
        from contextlib import contextmanager
        @contextmanager
        def _conn():
            yield mem_conn
        return _conn

    def test_executa_sem_excecao(self, conn_patch):
        import utils.migrations as m
        m._migracoes_executadas = False
        with patch("utils.migrations.get_connection", conn_patch):
            from utils.migrations import executar_migracoes
            executar_migracoes()  # não deve lançar

    def test_flag_e_setada_apos_execucao(self, conn_patch):
        import utils.migrations as m
        m._migracoes_executadas = False
        with patch("utils.migrations.get_connection", conn_patch):
            from utils.migrations import executar_migracoes
            executar_migracoes()
        assert m._migracoes_executadas is True

    def test_nao_executa_segunda_vez(self, conn_patch):
        import utils.migrations as m
        m._migracoes_executadas = True
        contador = {"calls": 0}
        original = conn_patch
        def conn_contadora():
            contador["calls"] += 1
            return original()
        with patch("utils.migrations.get_connection", conn_contadora):
            from utils.migrations import executar_migracoes
            executar_migracoes()
        assert contador["calls"] == 0, "Não deve chamar get_connection se já executou"

    def test_cria_tabela_schema_version(self, conn_patch, mem_conn):
        import utils.migrations as m
        m._migracoes_executadas = False
        with patch("utils.migrations.get_connection", conn_patch):
            from utils.migrations import executar_migracoes
            executar_migracoes()
        tabelas = [r[0] for r in mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()]
        assert "schema_version" in tabelas


# ═══════════════════════════════════════════════════════════════════════════════
# migração 2.7 — data_nascimento
# ═══════════════════════════════════════════════════════════════════════════════

class TestMigracao27:

    def test_adiciona_coluna_data_nascimento(self, mem_conn):
        """Verifica que a migração 2.7 adiciona data_nascimento em funcionarios."""
        import utils.migrations as m
        m._migracoes_executadas = False

        # Garante que a tabela funcionarios existe sem data_nascimento
        mem_conn.execute("""
            CREATE TABLE IF NOT EXISTS funcionarios (
                id INTEGER PRIMARY KEY, nome TEXT, status TEXT
            )
        """)
        mem_conn.commit()

        from contextlib import contextmanager
        @contextmanager
        def _conn():
            yield mem_conn

        with patch("utils.migrations.get_connection", _conn):
            from utils.migrations import executar_migracoes
            executar_migracoes()

        cols = [r[1] for r in mem_conn.execute(
            "PRAGMA table_info(funcionarios)"
        ).fetchall()]
        assert "data_nascimento" in cols, "Coluna data_nascimento deve existir após migração 2.7"

    def test_idempotente_com_coluna_existente(self, mem_conn):
        """Rodar a migração 2.7 duas vezes não deve causar erro."""
        import utils.migrations as m

        mem_conn.execute("""
            CREATE TABLE IF NOT EXISTS funcionarios (
                id INTEGER PRIMARY KEY, nome TEXT,
                data_nascimento TEXT
            )
        """)
        mem_conn.commit()

        from contextlib import contextmanager
        @contextmanager
        def _conn():
            yield mem_conn

        m._migracoes_executadas = False
        with patch("utils.migrations.get_connection", _conn):
            from utils.migrations import executar_migracoes
            executar_migracoes()

        # Segunda chamada — flag já setada, não deve reprocessar
        m._migracoes_executadas = False
        with patch("utils.migrations.get_connection", _conn):
            executar_migracoes()  # não deve lançar
