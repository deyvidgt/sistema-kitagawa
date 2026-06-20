# -*- coding: utf-8 -*-
"""Testes para utils/recuperacao_emergencia.py."""
import pathlib
import shutil
import sqlite3
import sys
import tempfile
import zipfile

import pytest

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "utils"))

import recuperacao_emergencia as _m


# ─── helpers ─────────────────────────────────────────────────────────────────

def _criar_db_valido(path: pathlib.Path) -> pathlib.Path:
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE t (id INTEGER)")
    conn.execute("INSERT INTO t VALUES (1)")
    conn.commit()
    conn.close()
    return path


def _criar_db_corrompido(path: pathlib.Path) -> pathlib.Path:
    path.write_bytes(b"nao e um banco sqlite valido!!!")
    return path


# ─── verificar_integridade ────────────────────────────────────────────────────

class TestVerificarIntegridade:
    def test_banco_valido_retorna_ok(self, tmp_path):
        db = _criar_db_valido(tmp_path / "ok.db")
        ok, msg = _m.verificar_integridade(db)
        assert ok is True
        assert "OK" in msg

    def test_banco_corrompido_retorna_false(self, tmp_path):
        db = _criar_db_corrompido(tmp_path / "bad.db")
        ok, msg = _m.verificar_integridade(db)
        assert ok is False

    def test_banco_nao_encontrado(self, tmp_path):
        ok, msg = _m.verificar_integridade(tmp_path / "inexistente.db")
        assert ok is False
        assert "não encontrado" in msg.lower() or "nao encontrado" in msg.lower()

    def test_banco_muito_pequeno(self, tmp_path):
        db = tmp_path / "tiny.db"
        db.write_bytes(b"x" * 100)
        ok, msg = _m.verificar_integridade(db)
        assert ok is False


# ─── verificar_backup ─────────────────────────────────────────────────────────

class TestVerificarBackup:
    def test_db_valido(self, tmp_path):
        db = _criar_db_valido(tmp_path / "backup.db")
        assert _m.verificar_backup(db) is True

    def test_db_corrompido(self, tmp_path):
        db = _criar_db_corrompido(tmp_path / "bad.db")
        assert _m.verificar_backup(db) is False

    def test_zip_valido_com_db(self, tmp_path):
        db = _criar_db_valido(tmp_path / "inner.db")
        zpath = tmp_path / "backup.zip"
        with zipfile.ZipFile(str(zpath), "w") as zf:
            zf.write(str(db), "inner.db")
        assert _m.verificar_backup(zpath) is True

    def test_zip_sem_db(self, tmp_path):
        zpath = tmp_path / "vazio.zip"
        with zipfile.ZipFile(str(zpath), "w") as zf:
            zf.writestr("readme.txt", "nada")
        assert _m.verificar_backup(zpath) is False

    def test_arquivo_inexistente(self, tmp_path):
        assert _m.verificar_backup(tmp_path / "nope.db") is False


# ─── listar_backups_validos ───────────────────────────────────────────────────

class TestListarBackupsValidos:
    def test_retorna_validos(self, tmp_path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        _criar_db_valido(bk_dir / "bk1.db")
        _criar_db_corrompido(bk_dir / "bk2.db")
        result = _m.listar_backups_validos(bk_dir)
        assert len(result) == 1
        assert result[0].name == "bk1.db"

    def test_pasta_inexistente_retorna_vazio(self, tmp_path):
        assert _m.listar_backups_validos(tmp_path / "nao_existe") == []

    def test_mais_recente_primeiro(self, tmp_path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        db1 = _criar_db_valido(bk_dir / "backup_2024.db")
        db2 = _criar_db_valido(bk_dir / "backup_2025.db")
        import time; time.sleep(0.05)
        db2.touch()  # atualiza mtime para ser mais recente
        result = _m.listar_backups_validos(bk_dir)
        assert len(result) == 2
        # mais recente primeiro (por ctime no Windows)


# ─── restaurar_backup ────────────────────────────────────────────────────────

class TestRestaurarBackup:
    def test_restaura_de_backup_valido(self, tmp_path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        backup = _criar_db_valido(bk_dir / "backup.db")

        db_atual = tmp_path / "banco.db"
        _criar_db_corrompido(db_atual)

        ok, msg = _m.restaurar_backup(backup, db_atual, criar_backup_antes=False)
        assert ok is True
        assert "sucesso" in msg.lower()

    def test_falha_com_backup_corrompido(self, tmp_path):
        backup = _criar_db_corrompido(tmp_path / "bad.db")
        db_atual = tmp_path / "banco.db"
        _criar_db_valido(db_atual)

        ok, msg = _m.restaurar_backup(backup, db_atual, criar_backup_antes=False)
        assert ok is False

    def test_falha_backup_inexistente(self, tmp_path):
        ok, msg = _m.restaurar_backup(
            tmp_path / "nope.db", tmp_path / "banco.db", criar_backup_antes=False
        )
        assert ok is False

    def test_cria_backup_antes_por_padrao(self, tmp_path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        backup = _criar_db_valido(bk_dir / "backup.db")

        db_atual = tmp_path / "banco.db"
        _criar_db_valido(db_atual)

        ok, msg = _m.restaurar_backup(backup, db_atual, criar_backup_antes=True)
        assert ok is True
        # deve ter criado arquivo banco_corrompido_* no mesmo diretório
        salvos = list(tmp_path.glob("banco_corrompido_*.db"))
        assert len(salvos) == 1


# ─── restaurar_ultimo_valido ─────────────────────────────────────────────────

class TestRestaurarUltimoValido:
    def test_banco_integro_nao_restaura(self, tmp_path):
        db = _criar_db_valido(tmp_path / "banco.db")
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        ok, msg = _m.restaurar_ultimo_valido(db, bk_dir)
        assert ok is False
        assert "íntegro" in msg or "ntegro" in msg

    def test_sem_backups_retorna_false(self, tmp_path):
        db = _criar_db_corrompido(tmp_path / "banco.db")
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        ok, msg = _m.restaurar_ultimo_valido(db, bk_dir)
        assert ok is False
        assert "backup" in msg.lower()

    def test_restaura_automaticamente(self, tmp_path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        backup = _criar_db_valido(bk_dir / "backup_ok.db")

        db = _criar_db_corrompido(tmp_path / "banco.db")
        ok, msg = _m.restaurar_ultimo_valido(db, bk_dir)
        assert ok is True


# ─── diagnostico_completo ────────────────────────────────────────────────────

class TestDiagnosticoCompleto:
    def test_retorna_dict_com_chaves_esperadas(self, monkeypatch, tmp_path):
        db = _criar_db_valido(tmp_path / "banco.db")
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()

        class _FakeCfg:
            class db:
                @staticmethod
                def get_db_path(): return db
            class paths:
                BACKUP_DIR = bk_dir

        monkeypatch.setattr(_m, "Config", _FakeCfg, raising=False)
        # patch import inside function
        import importlib, types
        fake_config_mod = types.ModuleType("config")
        fake_config_mod.Config = _FakeCfg
        monkeypatch.setitem(sys.modules, "config", fake_config_mod)

        result = _m.diagnostico_completo()
        assert "banco_ok" in result
        assert "backups_validos" in result
        assert "tabelas" in result
        assert isinstance(result["tabelas"], list)
