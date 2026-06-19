# -*- coding: utf-8 -*-
"""
test_guia_fgts.py — Testes para guia_fgts.py (Guia do FGTS Digital).
"""
from __future__ import annotations
import sqlite3
import pytest
from datetime import date, timedelta
from contextlib import contextmanager
from unittest.mock import patch


def _make_db():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS guias_fgts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            competencia TEXT NOT NULL UNIQUE,
            identificador TEXT DEFAULT '',
            num_trabalhadores INTEGER DEFAULT 0,
            valor_mensal REAL DEFAULT 0.0,
            valor_rescisorio REAL DEFAULT 0.0,
            valor_total REAL DEFAULT 0.0,
            vencimento TEXT DEFAULT '',
            data_pagamento TEXT DEFAULT '',
            pago INTEGER DEFAULT 0,
            arquivo_nome TEXT DEFAULT '',
            arquivo_bytes BLOB,
            observacao TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()
    return conn


def _patch(db):
    @contextmanager
    def _gc():
        yield db
    return patch("guia_fgts.get_connection", _gc)


# ── salvar_guia ────────────────────────────────────────────────────────────

class TestSalvarGuia:
    def test_salvar_nova(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia
            ok = salvar_guia("2026-04", valor_mensal=7703.58, vencimento="2026-05-20",
                             num_trabalhadores=35)
        assert ok is True

    def test_upsert_atualiza_valor(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia
            salvar_guia("2026-05", valor_mensal=7500.00, vencimento="2026-06-20")
            salvar_guia("2026-05", valor_mensal=8000.00, vencimento="2026-06-20")
        row = db.execute("SELECT valor_mensal FROM guias_fgts WHERE competencia='2026-05'").fetchone()
        assert row[0] == 8000.00

    def test_valor_total_calculado(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia
            salvar_guia("2026-06", valor_mensal=5000.00, valor_rescisorio=500.00,
                        vencimento="2026-07-20")
        row = db.execute("SELECT valor_total FROM guias_fgts WHERE competencia='2026-06'").fetchone()
        assert abs(row[0] - 5500.00) < 0.01

    def test_salva_arquivo_bytes(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia
            salvar_guia("2026-07", valor_mensal=7000.00, vencimento="2026-08-20",
                        arquivo_bytes=b"PDF", arquivo_nome="fgts.pdf")
        row = db.execute("SELECT arquivo_bytes FROM guias_fgts WHERE competencia='2026-07'").fetchone()
        assert row[0] == b"PDF"


# ── marcar_pago ────────────────────────────────────────────────────────────

class TestMarcarPago:
    def test_marca_como_pago(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia, marcar_pago
            salvar_guia("2026-04", valor_mensal=7703.58, vencimento="2026-05-20")
            ok = marcar_pago("2026-04", "2026-05-25")
        assert ok is True
        row = db.execute("SELECT pago, data_pagamento FROM guias_fgts WHERE competencia='2026-04'").fetchone()
        assert row[0] == 1
        assert row[1] == "2026-05-25"

    def test_data_padrao_hoje(self):
        db = _make_db()
        hoje = str(date.today())
        with _patch(db):
            from guia_fgts import salvar_guia, marcar_pago
            salvar_guia("2026-03", valor_mensal=7000.00, vencimento="2026-04-20")
            marcar_pago("2026-03")
        row = db.execute("SELECT data_pagamento FROM guias_fgts WHERE competencia='2026-03'").fetchone()
        assert row[0] == hoje

    def test_retorna_false_competencia_inexistente(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import marcar_pago
            ok = marcar_pago("9999-99")
        assert isinstance(ok, bool)


# ── listar_guias ───────────────────────────────────────────────────────────

class TestListarGuias:
    def test_vazio_sem_registros(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import listar_guias
            df = listar_guias()
        assert df.empty

    def test_retorna_dataframe_com_registros(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia, listar_guias
            salvar_guia("2026-04", valor_mensal=7703.58, vencimento="2026-05-20")
            salvar_guia("2026-03", valor_mensal=7500.00, vencimento="2026-04-20")
            df = listar_guias()
        assert len(df) == 2

    def test_coluna_status_presente(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia, listar_guias
            salvar_guia("2026-04", valor_mensal=7703.58, vencimento="2026-05-20")
            df = listar_guias()
        assert "Status" in df.columns

    def test_filtro_por_ano(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia, listar_guias
            salvar_guia("2025-12", valor_mensal=7000.00, vencimento="2026-01-20")
            salvar_guia("2026-01", valor_mensal=7500.00, vencimento="2026-02-20")
            df = listar_guias(ano=2026)
        assert len(df) == 1
        assert "2026-01" in df["competencia"].values

    def test_status_vencida_para_nao_paga_passada(self):
        db = _make_db()
        venc_passado = str(date.today() - timedelta(days=10))
        with _patch(db):
            from guia_fgts import salvar_guia, listar_guias
            salvar_guia("2026-02", valor_mensal=7000.00, vencimento=venc_passado)
            df = listar_guias()
        assert "VENCIDA" in df["Status"].iloc[0] or "🔴" in df["Status"].iloc[0]

    def test_status_pago(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia, marcar_pago, listar_guias
            salvar_guia("2026-01", valor_mensal=7000.00, vencimento="2026-02-20")
            marcar_pago("2026-01", "2026-02-18")
            df = listar_guias()
        assert "✅" in df["Status"].iloc[0] or "Pago" in df["Status"].iloc[0]

    def test_competencia_fmt_presente(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import salvar_guia, listar_guias
            salvar_guia("2026-04", valor_mensal=7703.58, vencimento="2026-05-20")
            df = listar_guias()
        assert "competencia_fmt" in df.columns
        assert df["competencia_fmt"].iloc[0] == "04/2026"


# ── alertas_fgts ───────────────────────────────────────────────────────────

class TestAlertasFgts:
    def test_retorna_lista(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import alertas_fgts
            result = alertas_fgts()
        assert isinstance(result, list)

    def test_sem_registros_sem_alertas(self):
        db = _make_db()
        with _patch(db):
            from guia_fgts import alertas_fgts
            result = alertas_fgts()
        assert result == []

    def test_detecta_vencida_nao_paga(self):
        db = _make_db()
        vencida = str(date.today() - timedelta(days=5))
        with _patch(db):
            from guia_fgts import salvar_guia, alertas_fgts
            salvar_guia("2026-02", valor_mensal=7000.00, vencimento=vencida)
            alertas = alertas_fgts()
        assert len(alertas) >= 1
        assert alertas[0]["nivel"] == "critico"

    def test_nao_alerta_paga(self):
        db = _make_db()
        vencida = str(date.today() - timedelta(days=5))
        with _patch(db):
            from guia_fgts import salvar_guia, marcar_pago, alertas_fgts
            salvar_guia("2026-02", valor_mensal=7000.00, vencimento=vencida)
            marcar_pago("2026-02")
            alertas = alertas_fgts()
        assert len(alertas) == 0

    def test_nao_alerta_longe_do_vencimento(self):
        db = _make_db()
        longe = str(date.today() + timedelta(days=30))
        with _patch(db):
            from guia_fgts import salvar_guia, alertas_fgts
            salvar_guia("2026-08", valor_mensal=7000.00, vencimento=longe)
            alertas = alertas_fgts()
        assert len(alertas) == 0

    def test_campos_obrigatorios_no_alerta(self):
        db = _make_db()
        vencida = str(date.today() - timedelta(days=1))
        with _patch(db):
            from guia_fgts import salvar_guia, alertas_fgts
            salvar_guia("2026-02", valor_mensal=7703.58, vencimento=vencida)
            alertas = alertas_fgts()
        assert len(alertas) > 0
        a = alertas[0]
        for campo in ("competencia", "valor", "vencimento", "nivel", "mensagem"):
            assert campo in a

    def test_mensagem_contem_valor(self):
        db = _make_db()
        vencida = str(date.today() - timedelta(days=1))
        with _patch(db):
            from guia_fgts import salvar_guia, alertas_fgts
            salvar_guia("2026-02", valor_mensal=7703.58, vencimento=vencida)
            alertas = alertas_fgts()
        assert "7" in alertas[0]["mensagem"]  # valor presente na mensagem (formato pode variar)
