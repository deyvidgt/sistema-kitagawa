# -*- coding: utf-8 -*-
import sqlite3
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

from utils.migrations_runner import (
    _versao_tuple,
    obter_versao_banco,
    listar_migracoes_pendentes,
    SEQUENCIA_MIGRACOES,
)


class TestVersaoTuple:
    def test_versao_simples(self):
        assert _versao_tuple("2.4") == (2, 4)

    def test_versao_zero(self):
        assert _versao_tuple("0.0") == (0, 0)

    def test_versao_invalida(self):
        assert _versao_tuple("invalida") == (0,)

    def test_comparacao_ordem(self):
        assert _versao_tuple("2.0") < _versao_tuple("2.4")
        assert _versao_tuple("3.0") > _versao_tuple("2.7")


class TestObterVersaoBanco:
    def test_sem_tabela_retorna_zero(self):
        conn = sqlite3.connect(":memory:")
        v = obter_versao_banco(conn)
        assert v == "0.0"
        conn.close()

    def test_com_versao_salva(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE schema_version (versao TEXT, aplicada_em TEXT)"
        )
        conn.execute("INSERT INTO schema_version VALUES ('2.4', '2026-01-01')")
        conn.commit()
        v = obter_versao_banco(conn)
        assert v == "2.4"
        conn.close()

    def test_retorna_ultima_versao(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE schema_version (versao TEXT, aplicada_em TEXT)"
        )
        conn.execute("INSERT INTO schema_version VALUES ('2.3', '2026-01-01')")
        conn.execute("INSERT INTO schema_version VALUES ('2.4', '2026-01-02')")
        conn.commit()
        v = obter_versao_banco(conn)
        # retorna a última pelo rowid
        assert v == "2.4"
        conn.close()


class TestListarMigracoesPendentes:
    def test_banco_zerado_lista_tudo(self):
        conn = sqlite3.connect(":memory:")
        pendentes = listar_migracoes_pendentes(conn)
        assert isinstance(pendentes, list)
        # sem schema_version, todas são pendentes
        assert len(pendentes) == len(SEQUENCIA_MIGRACOES)
        conn.close()

    def test_banco_atualizado_zero_pendentes(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE schema_version (versao TEXT, aplicada_em TEXT)"
        )
        ultima = SEQUENCIA_MIGRACOES[-1][0]
        conn.execute(f"INSERT INTO schema_version VALUES ('{ultima}', '2026-01-01')")
        conn.commit()
        pendentes = listar_migracoes_pendentes(conn)
        assert len(pendentes) == 0
        conn.close()

    def test_pendentes_sao_strings(self):
        conn = sqlite3.connect(":memory:")
        pendentes = listar_migracoes_pendentes(conn)
        for p in pendentes:
            assert isinstance(p, str)
        conn.close()


class TestSequenciaMigracoes:
    def test_nao_vazia(self):
        assert len(SEQUENCIA_MIGRACOES) > 0

    def test_tuplas_de_dois(self):
        for item in SEQUENCIA_MIGRACOES:
            assert len(item) == 2

    def test_versoes_crescentes(self):
        versoes = [v for v, _ in SEQUENCIA_MIGRACOES]
        tuplas = [_versao_tuple(v) for v in versoes]
        assert tuplas == sorted(tuplas)
