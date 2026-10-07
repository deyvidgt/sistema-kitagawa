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


# ── restauração ───────────────────────────────────────────────────────────────

def _backup_em_arquivo(tmp_path):
    """Gera um backup real (zip) a partir da origem e devolve os bytes."""
    dados, _nome, _info = BT.gerar_backup_zip(_origem())
    return dados


class _Flaky:
    """Conexão cujo stream cai nas primeiras `quedas` escritas (simula o Turso)."""
    def __init__(self, conn, estado):
        self._c, self._e = conn, estado

    def _talvez_cair(self):
        if self._e["quedas"] > 0:
            self._e["quedas"] -= 1
            raise RuntimeError("stream not found")

    def execute(self, sql, *a):
        if sql.startswith("INSERT"):
            self._talvez_cair()
        return self._c.execute(sql, *a)

    def executemany(self, sql, linhas):
        self._talvez_cair()
        return self._c.executemany(sql, linhas)

    def commit(self):
        self._c.commit()


class TestRestaurar:
    def test_extrair_zip_e_db(self, tmp_path):
        z = _backup_em_arquivo(tmp_path)
        cam = BT.extrair_banco(z, str(tmp_path))
        assert BT.resumo_banco(cam)["funcionarios"] == 2
        db_puro = open(cam, "rb").read()
        sub = tmp_path / "sub"; sub.mkdir()
        assert BT.resumo_banco(BT.extrair_banco(db_puro, str(sub)))["funcionarios"] == 2

    def test_extrair_rejeita_arquivo_invalido(self, tmp_path):
        with pytest.raises(ValueError):
            BT.extrair_banco(b"isto nao e um banco", str(tmp_path))

    def test_extrair_rejeita_banco_sem_funcionarios(self, tmp_path):
        outro = tmp_path / "outro.db"
        c = sqlite3.connect(outro); c.execute("CREATE TABLE x (a)"); c.commit(); c.close()
        sub = tmp_path / "sub"; sub.mkdir()
        with pytest.raises(ValueError):
            BT.extrair_banco(outro.read_bytes(), str(sub))

    def test_restaura_substituindo_dados_atuais(self, tmp_path):
        cam = BT.extrair_banco(_backup_em_arquivo(tmp_path), str(tmp_path))
        nuvem = sqlite3.connect(":memory:")
        nuvem.execute("CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT)")
        nuvem.executemany("INSERT INTO funcionarios (nome) VALUES (?)", [("X",), ("Y",), ("Z",)])
        nuvem.commit()
        res = BT.restaurar_banco(cam, conectar=lambda: nuvem)
        assert res["divergentes"] == []
        assert {r[0] for r in nuvem.execute("SELECT nome FROM funcionarios")} == {"Ana", "Bruno"}
        assert nuvem.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='idx_nome'"
        ).fetchone()[0] == 1

    def test_reconecta_e_refaz_tabela_quando_stream_cai(self, tmp_path):
        cam = BT.extrair_banco(_backup_em_arquivo(tmp_path), str(tmp_path))
        nuvem = sqlite3.connect(":memory:")
        estado = {"quedas": 1, "conexoes": 0}

        def conectar():
            estado["conexoes"] += 1
            return _Flaky(nuvem, estado)

        res = BT.restaurar_banco(cam, conectar=conectar)
        assert res["divergentes"] == []
        assert estado["conexoes"] == 2  # reconectou uma vez
        assert nuvem.execute("SELECT COUNT(*) FROM funcionarios").fetchone()[0] == 2

    def test_copia_multilinha_em_varios_lotes(self, tmp_path):
        """Tabela maior que um lote: todas as linhas chegam, em poucos comandos."""
        orig = sqlite3.connect(":memory:")
        orig.execute("CREATE TABLE registros (id INTEGER PRIMARY KEY, nome TEXT, h REAL)")
        orig.executemany("INSERT INTO registros (nome, h) VALUES (?, ?)",
                         [(f"F{i}", i * 0.5) for i in range(1234)])
        dest = sqlite3.connect(":memory:")
        dest.execute("CREATE TABLE registros (id INTEGER PRIMARY KEY, nome TEXT, h REAL)")
        comandos = []
        dest.set_trace_callback(lambda s: comandos.append(s) if s.startswith("INSERT") else None)
        assert BT._copiar_multilinha(orig, dest, "registros") == (1234, 1234)
        assert dest.execute("SELECT COUNT(*), SUM(h) FROM registros").fetchone() == (1234, sum(i * 0.5 for i in range(1234)))
        assert len(comandos) == 7  # 200 linhas por comando
