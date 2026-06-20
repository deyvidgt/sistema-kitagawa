# -*- coding: utf-8 -*-
"""Testes para utils/advertencia.py — advertências e suspensões formais."""
import sqlite3
import sys
from contextlib import contextmanager

import pytest
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE advertencias (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo             TEXT NOT NULL,
            funcionario      TEXT NOT NULL,
            cargo            TEXT DEFAULT '',
            setor            TEXT DEFAULT '',
            data_ocorrencia  TEXT NOT NULL DEFAULT (date('now')),
            motivo           TEXT DEFAULT '',
            descricao        TEXT DEFAULT '',
            dias_suspensao   INTEGER DEFAULT 0,
            testemunha_1     TEXT DEFAULT '',
            testemunha_2     TEXT DEFAULT '',
            status           TEXT NOT NULL DEFAULT 'ativa',
            registrado_por   TEXT DEFAULT '',
            observacoes      TEXT DEFAULT '',
            criado_em        TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_adv_funcionario ON advertencias (funcionario);
        CREATE INDEX IF NOT EXISTS idx_adv_status ON advertencias (status);
        CREATE INDEX IF NOT EXISTS idx_adv_data ON advertencias (data_ocorrencia);
        CREATE TABLE funcionarios (nome TEXT, cargo TEXT, setor TEXT, status TEXT, salario_base REAL);
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def _patch_conn(monkeypatch, mem_conn):
    @contextmanager
    def _fake():
        yield mem_conn

    import advertencia as _m
    monkeypatch.setattr(_m, "get_connection", _fake)
    monkeypatch.setattr(_m, "_exibir_erro", MagicMock())
    monkeypatch.setattr(_m, "_dl_btn", MagicMock())


def _dados(tipo="Advertência Escrita", func="João Silva"):
    return {
        "tipo": tipo, "funcionario": func, "cargo": "Auxiliar",
        "setor": "Produção", "data_ocorrencia": "2026-06-01",
        "motivo": "Atraso reiterado", "descricao": "Terceiro atraso no mês.",
        "dias_suspensao": 0, "testemunha_1": "", "testemunha_2": "",
        "registrado_por": "admin", "observacoes": "",
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_tipos_nao_vazio(self):
        from advertencia import TIPOS
        assert len(TIPOS) >= 3

    def test_suspensao_presente(self):
        from advertencia import TIPOS
        assert any("Suspensão" in t for t in TIPOS)

    def test_motivos_padrao_nao_vazio(self):
        from advertencia import MOTIVOS_PADRAO
        assert len(MOTIVOS_PADRAO) > 0

    def test_status_labels_cobre_ciclo(self):
        from advertencia import STATUS_LABELS
        assert "ativa"     in STATUS_LABELS
        assert "cancelada" in STATUS_LABELS
        assert "cumprida"  in STATUS_LABELS


# ═══════════════════════════════════════════════════════════════════════════════
# registrar_advertencia
# ═══════════════════════════════════════════════════════════════════════════════

class TestRegistrarAdvertencia:
    def test_retorna_id_positivo(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia
        id_ = registrar_advertencia(_dados())
        assert isinstance(id_, int)
        assert id_ > 0

    def test_persistido_no_banco(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia
        registrar_advertencia(_dados())
        row = mem_conn.execute("SELECT tipo, funcionario FROM advertencias").fetchone()
        assert row[0] == "Advertência Escrita"
        assert row[1] == "João Silva"

    def test_status_inicial_ativa(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia
        registrar_advertencia(_dados())
        row = mem_conn.execute("SELECT status FROM advertencias").fetchone()
        assert row[0] == "ativa"

    def test_suspensao_com_dias(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia
        d = _dados(tipo="Suspensão")
        d["dias_suspensao"] = 3
        registrar_advertencia(d)
        row = mem_conn.execute("SELECT dias_suspensao FROM advertencias").fetchone()
        assert row[0] == 3


# ═══════════════════════════════════════════════════════════════════════════════
# listar_advertencias
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarAdvertencias:
    def test_vazio(self, mem_conn, _patch_conn):
        from advertencia import listar_advertencias
        df = listar_advertencias()
        assert df.empty

    def test_retorna_todos(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia, listar_advertencias
        registrar_advertencia(_dados("Advertência Escrita", "Ana"))
        registrar_advertencia(_dados("Suspensão", "Bob"))
        df = listar_advertencias()
        assert len(df) == 2

    def test_filtro_funcionario(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia, listar_advertencias
        registrar_advertencia(_dados(func="Ana"))
        registrar_advertencia(_dados(func="Bob"))
        df = listar_advertencias(funcionario="Ana")
        assert len(df) == 1
        assert df.iloc[0]["funcionario"] == "Ana"

    def test_filtro_tipo(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia, listar_advertencias
        registrar_advertencia(_dados("Advertência Escrita", "Ana"))
        registrar_advertencia(_dados("Suspensão", "Bob"))
        df = listar_advertencias(tipo="Suspensão")
        assert len(df) == 1


# ═══════════════════════════════════════════════════════════════════════════════
# obter_advertencia
# ═══════════════════════════════════════════════════════════════════════════════

class TestObterAdvertencia:
    def test_retorna_dict(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia, obter_advertencia
        id_ = registrar_advertencia(_dados())
        r = obter_advertencia(id_)
        assert isinstance(r, dict)
        assert r["funcionario"] == "João Silva"

    def test_id_inexistente_retorna_none(self, mem_conn, _patch_conn):
        from advertencia import obter_advertencia
        assert obter_advertencia(99999) is None


# ═══════════════════════════════════════════════════════════════════════════════
# atualizar_status
# ═══════════════════════════════════════════════════════════════════════════════

class TestAtualizarStatus:
    def test_retorna_true(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia, atualizar_status
        id_ = registrar_advertencia(_dados())
        assert atualizar_status(id_, "cumprida") is True

    def test_status_atualizado_no_banco(self, mem_conn, _patch_conn):
        from advertencia import registrar_advertencia, atualizar_status
        id_ = registrar_advertencia(_dados())
        atualizar_status(id_, "cancelada")
        row = mem_conn.execute(
            "SELECT status FROM advertencias WHERE id=?", (id_,)
        ).fetchone()
        assert row[0] == "cancelada"


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════

class TestSmoke:
    def test_aba_callable(self):
        from advertencia import aba_advertencias
        assert callable(aba_advertencias)
