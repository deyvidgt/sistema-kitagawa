# -*- coding: utf-8 -*-
"""Proteções do sistema na nuvem (Turso): backup antes de limpar e checagem de backup."""
import contextlib
import sqlite3
from datetime import datetime, timedelta

import pytest


def _conn_com_historico(linhas):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE backup_history (arquivo TEXT, criado_em TEXT)")
    db.executemany("INSERT INTO backup_history VALUES (?,?)", linhas)

    @contextlib.contextmanager
    def _gc():
        yield db
    return _gc


@pytest.fixture
def nuvem(monkeypatch):
    import utils.backup_turso as bt
    monkeypatch.setattr(bt, "turso_ativo", lambda: True)
    return bt


class TestCheckBackupNuvem:
    def test_usa_historico_da_nuvem(self, nuvem, monkeypatch):
        import utils.db as db
        from utils.health import check_backup_recente
        recente = (datetime.now() - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")
        monkeypatch.setattr(db, "get_connection", _conn_com_historico(
            [("backup_ponto_x.db", "2020-01-01 00:00:00"), ("backup_turso_1.zip", recente)]))
        r = check_backup_recente()
        assert r["status"] == "ok" and "backup_turso_1.zip" in r["mensagem"]

    def test_backup_antigo_da_nuvem_vira_erro(self, nuvem, monkeypatch):
        import utils.db as db
        from utils.health import check_backup_recente
        velho = (datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
        monkeypatch.setattr(db, "get_connection", _conn_com_historico([("backup_turso_1.zip", velho)]))
        assert check_backup_recente()["status"] == "error"

    def test_sem_backup_da_nuvem_avisa(self, nuvem, monkeypatch):
        import utils.db as db
        from utils.health import check_backup_recente
        monkeypatch.setattr(db, "get_connection", _conn_com_historico([]))
        r = check_backup_recente()
        assert r["status"] == "warning" and "nuvem" in r["mensagem"]


class TestBackupAntesDeApagar:
    def test_falha_no_backup_da_nuvem_cancela(self, nuvem, monkeypatch):
        import abas.configuracoes as cfg

        def _falha(*a, **k):
            raise RuntimeError("stream caiu")
        monkeypatch.setattr(nuvem, "gerar_backup_manual", _falha)
        monkeypatch.setattr(nuvem, "drive_disponivel", lambda: False)
        assert cfg._backup_antes_de_apagar("limpeza_registros") is False

    def test_backup_da_nuvem_ok_libera(self, nuvem, monkeypatch):
        import abas.configuracoes as cfg
        chamadas = []

        def _ok(enviar, tipo="turso_manual"):
            chamadas.append(tipo)
            return b"zip", "backup_turso_x.zip", {}, False
        monkeypatch.setattr(nuvem, "gerar_backup_manual", _ok)
        monkeypatch.setattr(nuvem, "drive_disponivel", lambda: False)
        assert cfg._backup_antes_de_apagar("limpeza_registros") is True
        assert chamadas == ["pre_limpeza_registros"]
