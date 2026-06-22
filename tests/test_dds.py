# -*- coding: utf-8 -*-
"""Testes para utils/dds.py — Diálogo Diário de Segurança."""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.dds import (
    TEMAS_SUGERIDOS, criar_tabela_dds, registrar_dds,
    listar_dds, contar_dds_hoje,
)


@pytest.fixture
def db(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"

    def _conn():
        import contextlib

        @contextlib.contextmanager
        def _ctx():
            conn = sqlite3.connect(str(db_file))
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

        return _ctx()

    monkeypatch.setattr("utils.dds.get_connection", _conn)
    criar_tabela_dds()
    return db_file


# ── Constantes ────────────────────────────────────────────────────────────────

class TestTemasSugeridos:
    def test_lista_nao_vazia(self):
        assert len(TEMAS_SUGERIDOS) > 0

    def test_tem_epi(self):
        assert any("EPI" in t or "epi" in t.lower() for t in TEMAS_SUGERIDOS)

    def test_tem_calor(self):
        assert any("calor" in t.lower() or "hidrat" in t.lower() for t in TEMAS_SUGERIDOS)

    def test_tem_outros(self):
        assert "Outros (digitar tema)" in TEMAS_SUGERIDOS


# ── registrar_dds ─────────────────────────────────────────────────────────────

class TestRegistrarDds:
    def test_retorna_id_inteiro(self, db):
        _id = registrar_dds("2026-01-15", "Manhã", "Frente A",
                            "João", "EPI", ["Ana", "Pedro"])
        assert isinstance(_id, int)
        assert _id > 0

    def test_ids_incrementais(self, db):
        id1 = registrar_dds("2026-01-15","Manhã","","João","EPI",["A"])
        id2 = registrar_dds("2026-01-15","Tarde","","Maria","Calor",["B"])
        assert id2 > id1

    def test_salva_participantes_json(self, db):
        registrar_dds("2026-01-15","Manhã","","J","Tema",["Ana","Carlos","Pedro"])
        df = listar_dds()
        parts = json.loads(df.iloc[0]["participantes"])
        assert "Ana" in parts
        assert "Carlos" in parts
        assert len(parts) == 3

    def test_participantes_vazio_ok(self, db):
        _id = registrar_dds("2026-01-15","Manhã","","J","Tema",[])
        assert _id > 0

    def test_observacoes_opcionais(self, db):
        _id = registrar_dds("2026-01-15","Manhã","","J","Tema",["A"])
        assert _id > 0

    def test_observacoes_salvas(self, db):
        registrar_dds("2026-01-15","Manhã","","J","Tema",["A"],"obs importante")
        df = listar_dds()
        assert df.iloc[0]["observacoes"] == "obs importante"


# ── listar_dds ────────────────────────────────────────────────────────────────

class TestListarDds:
    def test_vazio_sem_dados(self, db):
        df = listar_dds()
        assert df.empty

    def test_retorna_registro(self, db):
        registrar_dds("2026-01-15","Manhã","A","J","Tema",["X"])
        df = listar_dds()
        assert len(df) == 1

    def test_ordena_mais_recente_primeiro(self, db):
        registrar_dds("2026-01-10","Manhã","","J","Tema",["X"])
        registrar_dds("2026-01-20","Manhã","","J","Tema",["X"])
        df = listar_dds()
        assert df.iloc[0]["data"] == "2026-01-20"

    def test_coluna_qtd_participantes(self, db):
        registrar_dds("2026-01-15","Manhã","","J","Tema",["A","B","C"])
        df = listar_dds()
        assert "_qtd_part" in df.columns
        assert df.iloc[0]["_qtd_part"] == 3

    def test_limit_respeitado(self, db):
        for i in range(10):
            registrar_dds(f"2026-01-{i+1:02d}","Manhã","","J","T",["X"])
        df = listar_dds(limit=5)
        assert len(df) == 5

    def test_campos_presentes(self, db):
        registrar_dds("2026-01-15","Manhã","A","João","Tema EPI",["X"])
        df = listar_dds()
        for col in ["id","data","turno","condutor","tema","participantes"]:
            assert col in df.columns
