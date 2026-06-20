# -*- coding: utf-8 -*-
import contextlib
import sqlite3
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

_DDL = """
CREATE TABLE IF NOT EXISTS cat_registros (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo_cat                TEXT,
    funcionario             TEXT,
    cargo                   TEXT,
    setor                   TEXT,
    data_admissao           TEXT,
    salario_base            REAL,
    pis_nis                 TEXT,
    tipo_acidente           TEXT,
    data_acidente           TEXT,
    hora_acidente           TEXT,
    local_acidente          TEXT,
    descricao               TEXT,
    parte_corpo             TEXT,
    agente_causador         TEXT,
    houve_afastamento       INTEGER DEFAULT 0,
    data_inicio_afastamento TEXT,
    dias_afastamento        INTEGER DEFAULT 0,
    obito                   INTEGER DEFAULT 0,
    cid                     TEXT,
    diagnostico             TEXT,
    local_atendimento       TEXT,
    medico_nome             TEXT,
    crm_medico              TEXT,
    status                  TEXT DEFAULT 'registrada',
    numero_cat              TEXT DEFAULT '',
    registrado_por          TEXT,
    observacoes             TEXT,
    criado_em               TEXT DEFAULT (datetime('now','localtime'))
);
"""


def _dados_cat(**extra):
    base = {
        "tipo_cat": "Inicial",
        "funcionario": "João Silva",
        "cargo": "Operador",
        "setor": "Produção",
        "data_admissao": "2020-01-01",
        "salario_base": 2000.0,
        "pis_nis": "12345678901",
        "tipo_acidente": "Típico — ocorrido no trabalho",
        "data_acidente": "2026-06-20",
        "hora_acidente": "08:00",
        "local_acidente": "Galpão principal",
        "descricao": "Queda de nível no pátio",
        "parte_corpo": "Braço / Cotovelo / Antebraço",
        "agente_causador": "Ferramentas manuais",
        "houve_afastamento": 0,
        "data_inicio_afastamento": None,
        "dias_afastamento": 0,
        "obito": 0,
        "cid": "S50",
        "diagnostico": "Contusão",
        "local_atendimento": "UPA Interna",
        "medico_nome": "Dr. Silva",
        "crm_medico": "12345",
        "status": "registrada",
        "numero_cat": "",
        "registrado_por": "admin",
        "observacoes": "",
    }
    base.update(extra)
    return base


@pytest.fixture()
def mem_conn(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(_DDL)
    conn.commit()

    @contextlib.contextmanager
    def fake_gc():
        yield conn

    import utils.cat as _m
    monkeypatch.setattr(_m, "get_connection", fake_gc)
    yield conn
    conn.close()


class TestRegistrarCat:
    def test_retorna_id_positivo(self, mem_conn):
        from utils.cat import registrar_cat
        cid = registrar_cat(_dados_cat())
        assert cid > 0

    def test_ids_crescentes(self, mem_conn):
        from utils.cat import registrar_cat
        c1 = registrar_cat(_dados_cat())
        c2 = registrar_cat(_dados_cat(funcionario="Maria"))
        assert c2 > c1

    def test_persiste_funcionario(self, mem_conn):
        from utils.cat import registrar_cat, obter_cat
        cid = registrar_cat(_dados_cat(funcionario="Antônio"))
        cat = obter_cat(cid)
        assert cat is not None
        assert cat["funcionario"] == "Antônio"


class TestListarCats:
    def test_vazio_inicial(self, mem_conn):
        from utils.cat import listar_cats
        df = listar_cats()
        assert len(df) == 0

    def test_lista_todos(self, mem_conn):
        from utils.cat import registrar_cat, listar_cats
        registrar_cat(_dados_cat())
        registrar_cat(_dados_cat(funcionario="Maria"))
        df = listar_cats()
        assert len(df) == 2

    def test_filtro_funcionario(self, mem_conn):
        from utils.cat import registrar_cat, listar_cats
        registrar_cat(_dados_cat(funcionario="Carlos"))
        registrar_cat(_dados_cat(funcionario="Marta"))
        df = listar_cats(funcionario="Carlos")
        assert len(df) == 1
        assert df.iloc[0]["funcionario"] == "Carlos"

    def test_filtro_status(self, mem_conn):
        from utils.cat import registrar_cat, listar_cats
        registrar_cat(_dados_cat(status="registrada"))
        registrar_cat(_dados_cat(status="encerrada", funcionario="B"))
        df = listar_cats(status="registrada")
        assert len(df) == 1

    def test_colunas_retornadas(self, mem_conn):
        from utils.cat import registrar_cat, listar_cats
        registrar_cat(_dados_cat())
        df = listar_cats()
        for col in ("id", "funcionario", "tipo_cat", "status", "data_acidente"):
            assert col in df.columns


class TestObterCat:
    def test_retorna_dict(self, mem_conn):
        from utils.cat import registrar_cat, obter_cat
        cid = registrar_cat(_dados_cat())
        cat = obter_cat(cid)
        assert isinstance(cat, dict)

    def test_id_inexistente_retorna_none(self, mem_conn):
        from utils.cat import obter_cat
        assert obter_cat(9999) is None

    def test_dados_corretos(self, mem_conn):
        from utils.cat import registrar_cat, obter_cat
        cid = registrar_cat(_dados_cat(descricao="Queda grave"))
        cat = obter_cat(cid)
        assert cat["descricao"] == "Queda grave"
        assert cat["tipo_cat"] == "Inicial"


class TestAtualizarStatusCat:
    def test_retorna_true(self, mem_conn):
        from utils.cat import registrar_cat, atualizar_status_cat
        cid = registrar_cat(_dados_cat())
        ok = atualizar_status_cat(cid, "comunicada_inss", "CAT-2026-001")
        assert ok is True

    def test_status_atualizado(self, mem_conn):
        from utils.cat import registrar_cat, atualizar_status_cat, obter_cat
        cid = registrar_cat(_dados_cat())
        atualizar_status_cat(cid, "encerrada")
        cat = obter_cat(cid)
        assert cat["status"] == "encerrada"

    def test_numero_cat_atualizado(self, mem_conn):
        from utils.cat import registrar_cat, atualizar_status_cat, obter_cat
        cid = registrar_cat(_dados_cat())
        atualizar_status_cat(cid, "comunicada_inss", "CAT-12345")
        cat = obter_cat(cid)
        assert cat["numero_cat"] == "CAT-12345"

    def test_id_inexistente_retorna_true(self, mem_conn):
        from utils.cat import atualizar_status_cat
        # SQLite UPDATE de id inexistente não levanta exceção
        ok = atualizar_status_cat(9999, "encerrada")
        assert ok is True
