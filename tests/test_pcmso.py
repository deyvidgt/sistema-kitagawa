# -*- coding: utf-8 -*-
"""
tests/test_pcmso.py
===================
Testes para utils/pcmso.py — constantes, schema DB e operacoes de tabela.

Complementa test_pcmso_calculos.py (que ja cobre _calcular_status_vigencia,
_badge_vigencia, _exportar_periodicidade_excel).

Cobre:
  - Constantes: _DOCS, _DOC_INFO, _TIPOS_EXAME, _TIPOS_EXAME_LABEL
  - _FUNCOES_PADRAO_PGRTR — estrutura e campos obrigatorios
  - _criar_tabelas()       — tabelas criadas no banco em memoria
  - _migrar_tabelas()      — colunas adicionadas sem destruir dados
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Fixture: banco em memoria com schema minimo para pcmso
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn(monkeypatch):
    """Redireciona get_connection para banco em memoria e executa _criar_tabelas."""
    conn = sqlite3.connect(":memory:")

    @contextmanager
    def _fake():
        yield conn

    monkeypatch.setattr("utils.pcmso.get_connection", _fake)
    # Recria tabelas no banco de memoria
    from utils.pcmso import _criar_tabelas
    _criar_tabelas()
    yield conn
    conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# Constantes
# ─────────────────────────────────────────────────────────────────────────────

class TestConstantes:

    def test_docs_tem_tres_tipos(self):
        from utils.pcmso import _DOCS
        assert set(_DOCS) == {"PGRTR", "PCMSO", "LTCAT"}

    def test_doc_info_tem_chaves_obrigatorias(self):
        from utils.pcmso import _DOC_INFO
        obrigatorias = {"icone", "nome_completo", "base_legal", "vigencia_meses", "descricao"}
        for doc, info in _DOC_INFO.items():
            ausentes = obrigatorias - set(info.keys())
            assert not ausentes, f"{doc}: chaves ausentes {ausentes}"

    def test_vigencia_meses_e_inteiro_positivo(self):
        from utils.pcmso import _DOC_INFO
        for doc, info in _DOC_INFO.items():
            assert isinstance(info["vigencia_meses"], int)
            assert info["vigencia_meses"] > 0

    def test_tipos_exame_tem_cinco(self):
        from utils.pcmso import _TIPOS_EXAME
        assert set(_TIPOS_EXAME) == {"AD", "PR", "RT", "MR", "DM"}

    def test_tipos_exame_label_cobre_todos(self):
        from utils.pcmso import _TIPOS_EXAME, _TIPOS_EXAME_LABEL
        for tipo in _TIPOS_EXAME:
            assert tipo in _TIPOS_EXAME_LABEL, f"label ausente para tipo '{tipo}'"

    def test_tipos_exame_label_valores_sao_strings(self):
        from utils.pcmso import _TIPOS_EXAME_LABEL
        for k, v in _TIPOS_EXAME_LABEL.items():
            assert isinstance(v, str) and len(v) > 0


# ─────────────────────────────────────────────────────────────────────────────
# _FUNCOES_PADRAO_PGRTR
# ─────────────────────────────────────────────────────────────────────────────

class TestFuncoesPadraoPGRTR:

    def test_e_lista_nao_vazia(self):
        from utils.pcmso import _FUNCOES_PADRAO_PGRTR
        assert isinstance(_FUNCOES_PADRAO_PGRTR, list)
        assert len(_FUNCOES_PADRAO_PGRTR) > 0

    def test_cada_item_tem_campos_obrigatorios(self):
        from utils.pcmso import _FUNCOES_PADRAO_PGRTR
        for item in _FUNCOES_PADRAO_PGRTR:
            assert "funcao" in item, f"'funcao' ausente em {item}"
            assert "cbo"    in item, f"'cbo' ausente em {item}"
            assert "qtd"    in item, f"'qtd' ausente em {item}"

    def test_qtd_e_inteiro_positivo(self):
        from utils.pcmso import _FUNCOES_PADRAO_PGRTR
        for item in _FUNCOES_PADRAO_PGRTR:
            assert isinstance(item["qtd"], int) and item["qtd"] > 0

    def test_cbo_e_string_numerica(self):
        from utils.pcmso import _FUNCOES_PADRAO_PGRTR
        for item in _FUNCOES_PADRAO_PGRTR:
            assert isinstance(item["cbo"], str) and item["cbo"].strip().isdigit(), \
                f"CBO invalido: {item['cbo']!r}"

    def test_funcoes_unicas(self):
        from utils.pcmso import _FUNCOES_PADRAO_PGRTR
        nomes = [item["funcao"] for item in _FUNCOES_PADRAO_PGRTR]
        assert len(nomes) == len(set(nomes)), "funcoes duplicadas em _FUNCOES_PADRAO_PGRTR"


# ─────────────────────────────────────────────────────────────────────────────
# _criar_tabelas
# ─────────────────────────────────────────────────────────────────────────────

class TestCriarTabelas:

    def test_sst_documentos_criada(self, mem_conn):
        cur = mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='sst_documentos'"
        )
        assert cur.fetchone() is not None

    def test_pcmso_medico_criada(self, mem_conn):
        cur = mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='pcmso_medico'"
        )
        assert cur.fetchone() is not None

    def test_pcmso_funcoes_criada(self, mem_conn):
        cur = mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='pcmso_funcoes'"
        )
        assert cur.fetchone() is not None

    def test_sst_documentos_tem_colunas_obrigatorias(self, mem_conn):
        cols = {row[1] for row in mem_conn.execute("PRAGMA table_info(sst_documentos)")}
        for col in ("id", "tipo", "data_inicio", "data_fim", "arquivo_bytes"):
            assert col in cols, f"coluna '{col}' ausente em sst_documentos"

    def test_pcmso_funcoes_tem_coluna_riscos(self, mem_conn):
        cols = {row[1] for row in mem_conn.execute("PRAGMA table_info(pcmso_funcoes)")}
        assert "riscos" in cols
        assert "exames" in cols

    def test_idempotente(self, mem_conn, monkeypatch):
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("utils.pcmso.get_connection", _fake)
        from utils.pcmso import _criar_tabelas
        _criar_tabelas()  # segunda chamada nao deve levantar excecao
        cur = mem_conn.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='sst_documentos'"
        )
        assert cur.fetchone()[0] == 1


# ─────────────────────────────────────────────────────────────────────────────
# _migrar_tabelas
# ─────────────────────────────────────────────────────────────────────────────

class TestMigrarTabelas:

    def test_adiciona_coluna_cbo(self, mem_conn, monkeypatch):
        # Remove coluna cbo se existir (recria schema sem ela)
        mem_conn.executescript("""
            DROP TABLE IF EXISTS pcmso_funcoes;
            CREATE TABLE pcmso_funcoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                funcao TEXT NOT NULL
            );
        """)

        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("utils.pcmso.get_connection", _fake)

        from utils.pcmso import _migrar_tabelas
        _migrar_tabelas()

        cols = {row[1] for row in mem_conn.execute("PRAGMA table_info(pcmso_funcoes)")}
        assert "cbo" in cols

    def test_adiciona_coluna_aposentadoria_especial(self, mem_conn, monkeypatch):
        mem_conn.executescript("""
            DROP TABLE IF EXISTS pcmso_funcoes;
            CREATE TABLE pcmso_funcoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                funcao TEXT NOT NULL
            );
        """)

        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("utils.pcmso.get_connection", _fake)

        from utils.pcmso import _migrar_tabelas
        _migrar_tabelas()

        cols = {row[1] for row in mem_conn.execute("PRAGMA table_info(pcmso_funcoes)")}
        assert "aposentadoria_especial" in cols

    def test_idempotente_coluna_ja_existe(self, mem_conn, monkeypatch):
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("utils.pcmso.get_connection", _fake)

        from utils.pcmso import _migrar_tabelas
        _migrar_tabelas()
        _migrar_tabelas()  # segunda chamada nao levanta excecao

    def test_dados_existentes_nao_sao_destruidos(self, mem_conn, monkeypatch):
        mem_conn.executescript("""
            DROP TABLE IF EXISTS pcmso_funcoes;
            CREATE TABLE pcmso_funcoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                funcao TEXT NOT NULL
            );
            INSERT INTO pcmso_funcoes (funcao) VALUES ('Operador');
        """)

        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("utils.pcmso.get_connection", _fake)

        from utils.pcmso import _migrar_tabelas
        _migrar_tabelas()

        count = mem_conn.execute("SELECT COUNT(*) FROM pcmso_funcoes").fetchone()[0]
        assert count == 1
