# -*- coding: utf-8 -*-
"""
test_ocorrencias_db_extra.py
=============================
Testes adicionais para utils/ocorrencias_db.py — constantes, helpers e DB.
"""
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch


# ── Banco em memória ───────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT UNIQUE,
            status TEXT DEFAULT 'ativo'
        );
        CREATE TABLE ocorrencias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data_ocorrencia TEXT NOT NULL,
            tipo TEXT NOT NULL,
            descricao TEXT DEFAULT '',
            responsavel TEXT DEFAULT '',
            ciencia INTEGER DEFAULT 0,
            artigo_violado TEXT DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE ocorrencias_edicoes (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            ocorrencia_id   INTEGER NOT NULL,
            campo           TEXT    NOT NULL DEFAULT '',
            valor_anterior  TEXT    DEFAULT '',
            valor_novo      TEXT    DEFAULT '',
            editado_por     TEXT    NOT NULL DEFAULT '',
            editado_em      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
            observacao      TEXT    DEFAULT ''
        );
        CREATE TABLE ocorrencias_boletinhos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_ocorrencia TEXT,
            nome_causador TEXT DEFAULT '',
            historico TEXT DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
    """)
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
    with patch("ocorrencias_db.get_connection", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════
# Constantes e estruturas
# ═══════════════════════════════════════════════════════════════════════════

class TestConstantes:

    def test_gravidades_existe(self):
        from ocorrencias_db import GRAVIDADES
        assert isinstance(GRAVIDADES, dict)
        assert len(GRAVIDADES) > 0

    def test_tipos_advertencia_subset_gravidades(self):
        from ocorrencias_db import GRAVIDADES, TIPOS_ADVERTENCIA
        for t in TIPOS_ADVERTENCIA:
            assert t in GRAVIDADES

    def test_gravidade_tem_tres_campos(self):
        from ocorrencias_db import GRAVIDADES
        for tipo, val in GRAVIDADES.items():
            assert len(val) == 3, f"{tipo} deve ter (emoji, label, cor)"

    def test_limite_alerta_positivo(self):
        from ocorrencias_db import LIMITE_ALERTA
        assert LIMITE_ALERTA > 0

    def test_tipos_ocorrencia_lista(self):
        from ocorrencias_db import TIPOS_OCORRENCIA
        assert isinstance(TIPOS_OCORRENCIA, list)
        assert len(TIPOS_OCORRENCIA) > 0


# ═══════════════════════════════════════════════════════════════════════════
# _icone_tipo
# ═══════════════════════════════════════════════════════════════════════════

class TestIconeTipo:

    def test_advertencia_verbal(self):
        from ocorrencias_db import _icone_tipo
        r = _icone_tipo("Advertência Verbal")
        assert isinstance(r, str) and len(r) > 0

    def test_suspensao(self):
        from ocorrencias_db import _icone_tipo
        r = _icone_tipo("Suspensão")
        assert isinstance(r, str)

    def test_tipo_desconhecido(self):
        from ocorrencias_db import _icone_tipo
        r = _icone_tipo("TIPO_INEXISTENTE_XYZ")
        assert isinstance(r, str)


# ═══════════════════════════════════════════════════════════════════════════
# registrar_edicao
# ═══════════════════════════════════════════════════════════════════════════

class TestRegistrarEdicao:

    def test_registra_edicao(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo) VALUES (?,?,?)",
            ("ANA", "2026-05-01", "Advertência Verbal"),
        )
        mem_conn.commit()
        oc_id = mem_conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        from ocorrencias_db import registrar_edicao
        registrar_edicao(oc_id, "tipo", "Advertência Verbal", "Suspensão", "admin")

        row = mem_conn.execute(
            "SELECT * FROM ocorrencias_edicoes WHERE ocorrencia_id=?", (oc_id,)
        ).fetchone()
        assert row is not None

    def test_campos_salvos(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo) VALUES (?,?,?)",
            ("JOAO", "2026-05-02", "Elogio / Reconhecimento"),
        )
        mem_conn.commit()
        oc_id = mem_conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        from ocorrencias_db import registrar_edicao
        registrar_edicao(oc_id, "descricao", "antes", "depois", "gestor")

        row = mem_conn.execute(
            "SELECT campo, valor_anterior, valor_novo, editado_por "
            "FROM ocorrencias_edicoes WHERE ocorrencia_id=?", (oc_id,)
        ).fetchone()
        assert row[0] == "descricao"
        assert row[1] == "antes"
        assert row[2] == "depois"
        assert row[3] == "gestor"


# ═══════════════════════════════════════════════════════════════════════════
# obter_historico_edicoes
# ═══════════════════════════════════════════════════════════════════════════

class TestObterHistoricoEdicoes:

    def test_sem_edicoes_retorna_vazio(self, patch_conn):
        from ocorrencias_db import obter_historico_edicoes
        df = obter_historico_edicoes(99999)
        assert isinstance(df, pd.DataFrame)
        assert df.empty

    def test_com_edicoes_retorna_df(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo) VALUES (?,?,?)",
            ("MARIA", "2026-05-03", "Suspensão"),
        )
        mem_conn.commit()
        oc_id = mem_conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        mem_conn.execute(
            "INSERT INTO ocorrencias_edicoes (ocorrencia_id, campo) VALUES (?,?)",
            (oc_id, "tipo"),
        )
        mem_conn.commit()

        from ocorrencias_db import obter_historico_edicoes
        df = obter_historico_edicoes(oc_id)
        assert len(df) == 1


# ═══════════════════════════════════════════════════════════════════════════
# _df_to_excel
# ═══════════════════════════════════════════════════════════════════════════

class TestDfToExcel:

    def test_retorna_bytes(self):
        from ocorrencias_db import _df_to_excel
        df = pd.DataFrame({"col1": [1, 2], "col2": ["a", "b"]})
        result = _df_to_excel(df)
        assert isinstance(result, bytes) and len(result) > 0

    def test_df_vazio_nao_crasha(self):
        from ocorrencias_db import _df_to_excel
        df = pd.DataFrame()
        result = _df_to_excel(df)
        assert isinstance(result, bytes)


# ═══════════════════════════════════════════════════════════════════════════
# Importação
# ═══════════════════════════════════════════════════════════════════════════

class TestImportacao:

    def test_modulo_importa(self):
        import ocorrencias_db
        for sym in ("GRAVIDADES","TIPOS_ADVERTENCIA","TIPOS_OCORRENCIA",
                    "LIMITE_ALERTA","_icone_tipo","registrar_edicao",
                    "obter_historico_edicoes","_df_to_excel"):
            assert hasattr(ocorrencias_db, sym), f"Símbolo ausente: {sym}"
