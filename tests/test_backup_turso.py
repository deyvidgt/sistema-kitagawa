# -*- coding: utf-8 -*-
"""Testes de utils/backup_turso.py — backup do banco na nuvem (Turso → .zip/Drive).

O "Turso" é simulado por um sqlite3 em memória; o Drive pelo modo local do
storage_drive apontado para tmp_path.
"""
import io
import sqlite3
import zipfile
from datetime import datetime

import pytest

from utils import backup_turso as BT
from utils import storage_drive as SD


def _origem():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT)")
    c.execute("CREATE INDEX idx_nome ON funcionarios(nome)")
    c.executemany("INSERT INTO funcionarios (nome) VALUES (?)", [("Ana",), ("Bruno",)])
    c.execute("CREATE TABLE vazia (id INTEGER PRIMARY KEY)")
    c.commit()
    return c


@pytest.fixture
def drive_local(tmp_path, monkeypatch):
    monkeypatch.setattr(SD, "_modo_drive", lambda: False)
    monkeypatch.setattr(SD, "_raiz_local", lambda: tmp_path)
    return tmp_path


class TestGerarBackupZip:
    def test_zip_contem_banco_com_dados(self, tmp_path):
        dados, nome, info = BT.gerar_backup_zip(_origem())
        assert nome.startswith("backup_turso_") and nome.endswith(".zip")
        assert info["linhas"] == 2 and info["divergentes"] == []
        with zipfile.ZipFile(io.BytesIO(dados)) as zf:
            (interno,) = zf.namelist()
            assert interno == nome.replace(".zip", ".db")
            destino = tmp_path / interno
            destino.write_bytes(zf.read(interno))
        c = sqlite3.connect(destino)
        assert {r[0] for r in c.execute("SELECT nome FROM funcionarios")} == {"Ana", "Bruno"}
        assert c.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='idx_nome'"
        ).fetchone()[0] == 1
        c.close()


class TestDrive:
    def test_retencao_mantem_os_mais_recentes(self, drive_local, monkeypatch):
        monkeypatch.setattr(BT, "MANTER_NO_DRIVE", 3)
        for dia in range(1, 6):
            assert BT.enviar_para_drive(b"x", f"backup_turso_202610{dia:02d}_020000.zip")
        nomes = [b["nome"] for b in BT.listar_backups_drive()]
        assert nomes == [
            "backup_turso_20261005_020000.zip",
            "backup_turso_20261004_020000.zip",
            "backup_turso_20261003_020000.zip",
        ]

    def test_backup_do_dia_feito(self, drive_local):
        assert not BT.backup_do_dia_feito()
        hoje = datetime.now().strftime("%Y%m%d")
        BT.enviar_para_drive(b"x", f"backup_turso_{hoje}_101010.zip")
        assert BT.backup_do_dia_feito()


class TestAutomatico:
    def test_sem_turso_nao_faz_nada(self, monkeypatch):
        monkeypatch.setattr(BT, "turso_ativo", lambda: False)
        assert BT.executar_backup_automatico() == "sem_turso"

    def test_sem_drive_nao_faz_nada(self, monkeypatch):
        monkeypatch.setattr(BT, "turso_ativo", lambda: True)
        monkeypatch.setattr(BT, "drive_disponivel", lambda: False)
        assert BT.executar_backup_automatico() == "sem_drive"

    def test_faz_uma_vez_por_dia(self, drive_local, monkeypatch):
        monkeypatch.setattr(BT, "turso_ativo", lambda: True)
        monkeypatch.setattr(BT, "drive_disponivel", lambda: True)
        monkeypatch.setattr(BT, "_registrar_historico", lambda *a: None)
        orig = BT.gerar_backup_zip
        monkeypatch.setattr(BT, "gerar_backup_zip", lambda: orig(_origem()))
        assert BT.executar_backup_automatico() == "ok"
        assert len(BT.listar_backups_drive()) == 1
        assert BT.executar_backup_automatico() == "ja_feito"
        assert len(BT.listar_backups_drive()) == 1
