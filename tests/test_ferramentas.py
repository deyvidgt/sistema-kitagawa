# -*- coding: utf-8 -*-
"""Testes para utils/ferramentas.py — ferramentas rastreáveis."""
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.ferramentas import (
    TIPOS_FERRAMENTA, STATUS_FERRAMENTA, CONDICOES,
    criar_tabelas_ferramentas, cadastrar_ferramenta, listar_ferramentas,
    entregar_ferramenta, devolver_ferramenta, listar_historico,
    contar_por_status,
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
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

        return _ctx()

    monkeypatch.setattr("utils.ferramentas.get_connection", _conn)
    criar_tabelas_ferramentas()
    return db_file


def _cadastra(db, numero="FC-001", tipo="Facão de Corte", cond="Boa"):
    cadastrar_ferramenta(numero=numero, tipo=tipo, condicao=cond)


# ── Constantes ────────────────────────────────────────────────────────────────

class TestConstantes:
    def test_tipos_nao_vazio(self):
        assert len(TIPOS_FERRAMENTA) > 0

    def test_facao_no_tipos(self):
        assert any("Facão" in t or "facao" in t.lower() for t in TIPOS_FERRAMENTA)

    def test_status_tem_disponivel(self):
        assert "Disponível" in STATUS_FERRAMENTA

    def test_status_tem_em_uso(self):
        assert "Em uso" in STATUS_FERRAMENTA

    def test_status_tem_extraviado(self):
        assert "Extraviado" in STATUS_FERRAMENTA

    def test_condicoes_4_niveis(self):
        assert len(CONDICOES) == 4


# ── cadastrar ─────────────────────────────────────────────────────────────────

class TestCadastrar:
    def test_cadastra_ok(self, db):
        cadastrar_ferramenta(numero="FC-001", tipo="Facão de Corte")
        df = listar_ferramentas()
        assert len(df) == 1

    def test_numero_upcase(self, db):
        cadastrar_ferramenta(numero="fc-001", tipo="Facão de Corte")
        df = listar_ferramentas()
        assert df.iloc[0]["numero"] == "FC-001"

    def test_numero_unique_levanta(self, db):
        cadastrar_ferramenta(numero="FC-001", tipo="Facão de Corte")
        with pytest.raises(Exception):
            cadastrar_ferramenta(numero="FC-001", tipo="Podão")

    def test_status_inicial_disponivel(self, db):
        cadastrar_ferramenta(numero="FC-001", tipo="Facão de Corte")
        df = listar_ferramentas()
        assert df.iloc[0]["status"] == "Disponível"


# ── listar ────────────────────────────────────────────────────────────────────

class TestListar:
    def test_vazio_sem_dados(self, db):
        assert listar_ferramentas().empty

    def test_filtro_status(self, db):
        _cadastra(db, "FC-001")
        _cadastra(db, "FC-002")
        df_disp = listar_ferramentas(status="Disponível")
        assert len(df_disp) == 2

    def test_filtro_exclui_outros_status(self, db):
        _cadastra(db, "FC-001")
        df_manut = listar_ferramentas(status="Em manutenção")
        assert df_manut.empty


# ── entregar / devolver ───────────────────────────────────────────────────────

class TestEntregarDevolver:
    def test_entrega_muda_status_para_em_uso(self, db):
        _cadastra(db, "FC-001")
        df = listar_ferramentas()
        fid = int(df.iloc[0]["id"])
        entregar_ferramenta(fid, "FC-001", "Ana", "2026-01-15", "Boa", "supervisor")
        df2 = listar_ferramentas()
        assert df2.iloc[0]["status"] == "Em uso"

    def test_entrega_registra_funcionario_atual(self, db):
        _cadastra(db, "FC-001")
        df = listar_ferramentas()
        fid = int(df.iloc[0]["id"])
        entregar_ferramenta(fid, "FC-001", "Carlos", "2026-01-15", "Boa")
        df2 = listar_ferramentas()
        assert df2.iloc[0]["funcionario_atual"] == "Carlos"

    def test_devolucao_boa_libera_disponivel(self, db):
        _cadastra(db, "FC-001")
        df = listar_ferramentas()
        fid = int(df.iloc[0]["id"])
        entregar_ferramenta(fid, "FC-001", "Ana", "2026-01-15", "Boa")
        devolver_ferramenta(fid, "Boa", "2026-01-20")
        df2 = listar_ferramentas()
        assert df2.iloc[0]["status"] == "Disponível"

    def test_devolucao_ruim_vai_manutencao(self, db):
        _cadastra(db, "FC-001")
        df = listar_ferramentas()
        fid = int(df.iloc[0]["id"])
        entregar_ferramenta(fid, "FC-001", "Ana", "2026-01-15", "Boa")
        devolver_ferramenta(fid, "Ruim", "2026-01-20")
        df2 = listar_ferramentas()
        assert df2.iloc[0]["status"] == "Em manutenção"

    def test_historico_registrado_na_entrega(self, db):
        _cadastra(db, "FC-001")
        df = listar_ferramentas()
        fid = int(df.iloc[0]["id"])
        entregar_ferramenta(fid, "FC-001", "Ana", "2026-01-15", "Boa")
        hist = listar_historico(ferramenta_id=fid)
        assert len(hist) == 1
        assert hist.iloc[0]["funcionario"] == "Ana"

    def test_filtrar_historico_por_funcionario(self, db):
        for i, nome in enumerate(["Ana", "Bruno", "Carla"], start=1):
            _cadastra(db, f"FC-{i:03d}")
            df = listar_ferramentas(status="Disponível")
            fid = int(df.iloc[-1]["id"])
            entregar_ferramenta(fid, f"FC-{i:03d}", nome, "2026-01-15", "Boa")
        hist_ana = listar_historico(funcionario="Ana")
        assert len(hist_ana) == 1
        assert hist_ana.iloc[0]["funcionario"] == "Ana"


# ── contar_por_status ─────────────────────────────────────────────────────────

class TestContarPorStatus:
    def test_vazio_retorna_dict(self, db):
        result = contar_por_status()
        assert isinstance(result, dict)

    def test_conta_disponivel(self, db):
        _cadastra(db, "FC-001")
        _cadastra(db, "FC-002")
        result = contar_por_status()
        assert result.get("Disponível", 0) == 2
