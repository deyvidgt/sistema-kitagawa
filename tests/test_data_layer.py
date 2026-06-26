# -*- coding: utf-8 -*-
"""
test_data_layer.py
===================
Testes unitários para utils/data_layer.py — camada de acesso a dados.

Cobre:
  - get_funcionarios_ativos()      — filtro de status, campos, ordenação
  - funcionario_existe()           — busca case-insensitive
  - get_configuracao_funcionario() — retorno dict por funcionário
  - get_registros_mes()            — filtro por mês/ano e nome
  - registro_existe()              — verificação de duplicata
  - get_escala_mes()               — filtro mês e funcionário
  - get_status_escala()            — status de um dia específico
  - get_ferias_funcionario()       — períodos de férias
  - funcionario_em_ferias()        — verificação de intervalo
  - get_configuracao_sistema()     — leitura de configurações

Executar:
    pytest test_data_layer.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch

import pandas as pd


# ─────────────────────────────────────────────────────────────────────────────
# Schema e Fixtures
# ─────────────────────────────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    nome               TEXT    NOT NULL UNIQUE,
    funcao             TEXT    DEFAULT '',
    equipe             TEXT    DEFAULT '',
    turno              TEXT    DEFAULT '',
    tipo_escala        TEXT    DEFAULT '5X2',
    salario_base       REAL    DEFAULT 0.0,
    data_admissao      TEXT    DEFAULT '',
    data_inicio_escala TEXT    DEFAULT '',
    matricula          TEXT    DEFAULT '',
    status             TEXT    DEFAULT 'ativo'
);
CREATE TABLE IF NOT EXISTS registros (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    nome              TEXT    NOT NULL,
    data              TEXT    NOT NULL,
    entrada           TEXT    DEFAULT '',
    saida             TEXT    DEFAULT '',
    almoco_ida        TEXT    DEFAULT '',
    almoco_retorno    TEXT    DEFAULT '',
    normal            REAL    DEFAULT 0,
    extra_50          REAL    DEFAULT 0,
    extra_100         REAL    DEFAULT 0,
    adicional_noturno REAL    DEFAULT 0,
    total_horas       REAL    DEFAULT 0,
    intervalo         REAL    DEFAULT 0,
    observacao        TEXT    DEFAULT ''
);
CREATE TABLE IF NOT EXISTS escala (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome   TEXT    NOT NULL,
    data   TEXT    NOT NULL,
    status TEXT    NOT NULL,
    UNIQUE(nome, data)
);
CREATE TABLE IF NOT EXISTS ferias (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    data_inicio      TEXT    NOT NULL,
    data_fim         TEXT    NOT NULL,
    observacao       TEXT    DEFAULT ''
);
CREATE TABLE IF NOT EXISTS feriados (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    data      TEXT    NOT NULL UNIQUE,
    descricao TEXT    NOT NULL,
    tipo      TEXT    DEFAULT 'Nacional'
);
CREATE TABLE IF NOT EXISTS configuracoes (
    chave      TEXT PRIMARY KEY,
    valor      TEXT,
    updated_at TEXT DEFAULT (datetime('now'))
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
    import utils.data_layer as _dl
    _dl.clear_cache()
    with patch("utils.data_layer.get_connection", side_effect=conn_ctx):
        yield
    _dl.clear_cache()


@pytest.fixture
def func_padrao(mem_conn):
    """Insere dois funcionários: um ativo e um demitido."""
    mem_conn.executescript("""
        INSERT INTO funcionarios (nome, tipo_escala, salario_base, status, equipe, turno)
        VALUES ('ALICE SILVA', '5X2', 3000.00, 'ativo', 'A', 'T.A');
        INSERT INTO funcionarios (nome, tipo_escala, salario_base, status, equipe, turno)
        VALUES ('BOB COSTA', '6X1', 2500.00, 'DEMITIDO', 'B', 'T.B');
    """)
    mem_conn.commit()


# ═══════════════════════════════════════════════════════════════════════════════
# get_funcionarios_ativos
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetFuncionariosAtivos:

    def test_retorna_dataframe(self, patch_conn):
        from utils.data_layer import get_funcionarios_ativos
        df = get_funcionarios_ativos()
        assert hasattr(df, "iterrows")

    def test_exclui_demitidos(self, patch_conn, func_padrao):
        from utils.data_layer import get_funcionarios_ativos
        df = get_funcionarios_ativos()
        nomes = df["nome"].tolist()
        assert "ALICE SILVA" in nomes
        assert "BOB COSTA" not in nomes

    def test_exclui_inativos(self, patch_conn, mem_conn):
        from utils.data_layer import get_funcionarios_ativos
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES (?,?)",
            ("INATIVO X", "INATIVO")
        )
        mem_conn.commit()
        df = get_funcionarios_ativos()
        assert "INATIVO X" not in df["nome"].tolist()

    def test_ordenado_por_nome(self, patch_conn, mem_conn):
        from utils.data_layer import get_funcionarios_ativos
        mem_conn.executescript("""
            INSERT INTO funcionarios (nome, status) VALUES ('ZILDA', 'ativo');
            INSERT INTO funcionarios (nome, status) VALUES ('ANA', 'ativo');
        """)
        mem_conn.commit()
        df = get_funcionarios_ativos(campos="nome, status")
        nomes = df["nome"].tolist()
        assert nomes == sorted(nomes)

    def test_sem_funcionarios_retorna_vazio(self, patch_conn):
        from utils.data_layer import get_funcionarios_ativos
        df = get_funcionarios_ativos()
        assert len(df) == 0

    def test_campos_customizados(self, patch_conn, func_padrao):
        from utils.data_layer import get_funcionarios_ativos
        df = get_funcionarios_ativos(campos="nome")
        assert "nome" in df.columns
        assert len(df.columns) == 1


# ═══════════════════════════════════════════════════════════════════════════════
# funcionario_existe
# ═══════════════════════════════════════════════════════════════════════════════

class TestFuncionarioExiste:

    def test_retorna_true_para_existente(self, patch_conn, func_padrao):
        from utils.data_layer import funcionario_existe
        assert funcionario_existe("ALICE SILVA") is True

    def test_retorna_false_para_inexistente(self, patch_conn):
        from utils.data_layer import funcionario_existe
        assert funcionario_existe("NINGUEM") is False

    def test_case_insensitive(self, patch_conn, func_padrao):
        from utils.data_layer import funcionario_existe
        assert funcionario_existe("alice silva") is True
        assert funcionario_existe("ALICE SILVA") is True

    def test_inclui_demitidos(self, patch_conn, func_padrao):
        """Deve encontrar qualquer status."""
        from utils.data_layer import funcionario_existe
        assert funcionario_existe("BOB COSTA") is True

    def test_string_vazia_retorna_false(self, patch_conn):
        from utils.data_layer import funcionario_existe
        assert funcionario_existe("") is False


# ═══════════════════════════════════════════════════════════════════════════════
# get_configuracao_funcionario
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetConfiguracaoFuncionario:

    def test_retorna_dict(self, patch_conn, func_padrao):
        from utils.data_layer import get_configuracao_funcionario
        cfg = get_configuracao_funcionario("ALICE SILVA")
        assert isinstance(cfg, dict)

    def test_campos_presentes(self, patch_conn, func_padrao):
        from utils.data_layer import get_configuracao_funcionario
        cfg = get_configuracao_funcionario("ALICE SILVA")
        for campo in ("nome", "tipo_escala", "salario_base"):
            assert campo in cfg, f"Campo ausente: {campo}"

    def test_valores_corretos(self, patch_conn, func_padrao):
        from utils.data_layer import get_configuracao_funcionario
        cfg = get_configuracao_funcionario("ALICE SILVA")
        assert cfg["salario_base"] == 3000.00
        assert cfg["tipo_escala"] == "5X2"

    def test_inexistente_retorna_dict_vazio(self, patch_conn):
        from utils.data_layer import get_configuracao_funcionario
        cfg = get_configuracao_funcionario("NINGUEM")
        assert cfg == {}

    def test_case_insensitive(self, patch_conn, func_padrao):
        from utils.data_layer import get_configuracao_funcionario
        cfg = get_configuracao_funcionario("alice silva")
        assert cfg.get("nome") is not None


# ═══════════════════════════════════════════════════════════════════════════════
# get_registros_mes
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetRegistrosMes:

    def _inserir(self, conn, nome, data, total=8.0):
        conn.execute(
            "INSERT INTO registros (nome, data, entrada, saida, total_horas) VALUES (?,?,?,?,?)",
            (nome, data, "08:00", "17:00", total),
        )
        conn.commit()

    def test_filtra_por_mes_ano(self, patch_conn, mem_conn):
        from utils.data_layer import get_registros_mes
        self._inserir(mem_conn, "ANA", "2026-03-05")
        self._inserir(mem_conn, "ANA", "2026-04-05")
        df = get_registros_mes(3, 2026)
        assert len(df) == 1
        assert df.iloc[0]["data"] == "2026-03-05"

    def test_filtra_por_nome(self, patch_conn, mem_conn):
        from utils.data_layer import get_registros_mes
        self._inserir(mem_conn, "ANA",   "2026-03-05")
        self._inserir(mem_conn, "PEDRO", "2026-03-06")
        df = get_registros_mes(3, 2026, nome="ANA")
        assert len(df) == 1
        assert df.iloc[0]["nome"] == "ANA"

    def test_sem_registros_retorna_vazio(self, patch_conn):
        from utils.data_layer import get_registros_mes
        df = get_registros_mes(3, 2026)
        assert len(df) == 0

    def test_retorna_dataframe(self, patch_conn):
        from utils.data_layer import get_registros_mes
        assert hasattr(get_registros_mes(3, 2026), "iterrows")


# ═══════════════════════════════════════════════════════════════════════════════
# registro_existe
# ═══════════════════════════════════════════════════════════════════════════════

class TestRegistroExiste:

    def test_retorna_true_para_existente(self, patch_conn, mem_conn):
        from utils.data_layer import registro_existe
        mem_conn.execute(
            "INSERT INTO registros (nome, data) VALUES (?,?)", ("FUNC", "2026-03-05")
        )
        mem_conn.commit()
        assert registro_existe("FUNC", "2026-03-05") is True

    def test_retorna_false_para_inexistente(self, patch_conn):
        from utils.data_layer import registro_existe
        assert registro_existe("FUNC", "2026-03-05") is False


# ═══════════════════════════════════════════════════════════════════════════════
# get_escala_mes / get_status_escala
# ═══════════════════════════════════════════════════════════════════════════════

class TestEscala:

    def test_get_escala_mes_retorna_dataframe(self, patch_conn):
        from utils.data_layer import get_escala_mes
        df = get_escala_mes(3, 2026)
        assert hasattr(df, "iterrows")

    def test_get_escala_mes_filtra_mes(self, patch_conn, mem_conn):
        from utils.data_layer import get_escala_mes
        mem_conn.execute(
            "INSERT INTO escala (nome, data, status) VALUES (?,?,?)",
            ("ANA", "2026-03-05", "TRABALHO")
        )
        mem_conn.execute(
            "INSERT INTO escala (nome, data, status) VALUES (?,?,?)",
            ("ANA", "2026-04-05", "FOLGA")
        )
        mem_conn.commit()
        df = get_escala_mes(3, 2026)
        assert len(df) == 1
        assert df.iloc[0]["status"] == "TRABALHO"

    def test_get_status_escala_encontrado(self, patch_conn, mem_conn):
        from utils.data_layer import get_status_escala
        mem_conn.execute(
            "INSERT INTO escala (nome, data, status) VALUES (?,?,?)",
            ("ANA", "2026-03-10", "FÉRIAS")
        )
        mem_conn.commit()
        assert get_status_escala("ANA", date(2026, 3, 10)) == "FÉRIAS"

    def test_get_status_escala_padrao_folga(self, patch_conn):
        from utils.data_layer import get_status_escala
        assert get_status_escala("NINGUEM", date(2026, 3, 10)) == "FOLGA"


# ═══════════════════════════════════════════════════════════════════════════════
# get_ferias_funcionario / funcionario_em_ferias
# ═══════════════════════════════════════════════════════════════════════════════

class TestFerias:

    def _inserir_ferias(self, conn, nome, ini, fim):
        conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            (nome, ini, fim)
        )
        conn.commit()

    def test_get_ferias_retorna_dataframe(self, patch_conn):
        from utils.data_layer import get_ferias_funcionario
        df = get_ferias_funcionario("ANA")
        assert hasattr(df, "iterrows")

    def test_get_ferias_filtra_funcionario(self, patch_conn, mem_conn):
        from utils.data_layer import get_ferias_funcionario
        self._inserir_ferias(mem_conn, "ANA",   "2026-01-01", "2026-01-30")
        self._inserir_ferias(mem_conn, "PEDRO", "2026-02-01", "2026-02-28")
        df = get_ferias_funcionario("ANA")
        assert len(df) == 1
        assert df.iloc[0]["nome_funcionario"] == "ANA"

    def test_funcionario_em_ferias_verdadeiro(self, patch_conn, mem_conn):
        from utils.data_layer import funcionario_em_ferias
        self._inserir_ferias(mem_conn, "ANA", "2026-01-01", "2026-01-30")
        assert funcionario_em_ferias("ANA", "2026-01-15") is True

    def test_funcionario_em_ferias_falso(self, patch_conn, mem_conn):
        from utils.data_layer import funcionario_em_ferias
        self._inserir_ferias(mem_conn, "ANA", "2026-01-01", "2026-01-30")
        assert funcionario_em_ferias("ANA", "2026-02-15") is False

    def test_funcionario_sem_ferias_retorna_false(self, patch_conn):
        from utils.data_layer import funcionario_em_ferias
        assert funcionario_em_ferias("NINGUEM", "2026-03-10") is False

    def test_limite_do_periodo_incluido(self, patch_conn, mem_conn):
        """BETWEEN é inclusivo — data_fim deve contar como férias."""
        from utils.data_layer import funcionario_em_ferias
        self._inserir_ferias(mem_conn, "ANA", "2026-01-10", "2026-01-20")
        assert funcionario_em_ferias("ANA", "2026-01-20") is True
        assert funcionario_em_ferias("ANA", "2026-01-10") is True


# ═══════════════════════════════════════════════════════════════════════════════
# get_configuracao_sistema
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetConfiguracaoSistema:

    def test_retorna_valor_existente(self, patch_conn, mem_conn):
        from utils.data_layer import get_configuracao_sistema
        mem_conn.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES (?,?)",
            ("empresa_nome", "Kitagawa Agro")
        )
        mem_conn.commit()
        assert get_configuracao_sistema("empresa_nome") == "Kitagawa Agro"

    def test_chave_inexistente_retorna_default(self, patch_conn):
        from utils.data_layer import get_configuracao_sistema
        assert get_configuracao_sistema("nao_existe", default="X") == "X"

    def test_default_none_se_nao_fornecido(self, patch_conn):
        from utils.data_layer import get_configuracao_sistema
        assert get_configuracao_sistema("nao_existe") is None

    def test_sobrescreve_chave(self, patch_conn, mem_conn):
        from utils.data_layer import get_configuracao_sistema
        mem_conn.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES (?,?)",
            ("estado", "MG")
        )
        mem_conn.commit()
        val = get_configuracao_sistema("estado")
        assert val == "MG"
