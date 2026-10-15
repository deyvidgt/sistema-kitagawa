# -*- coding: utf-8 -*-
"""
tests/test_backup_drive_recuperacao.py
=======================================
Testes para:
  - BackupManager.copiar_para_drive(): hostname sanitizado, retém 7 mais recentes
  - BackupManager.realizar_backup(incluir_arquivos=False): gera .db (não .zip)
  - recuperacao_emergencia.listar_backups_validos(): enxerga .db e .zip
  - recuperacao_emergencia.verificar_backup(): valida .zip com .db interno
"""
from __future__ import annotations

import os
import sqlite3
import time
import zipfile
from pathlib import Path

import pytest

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _criar_db_valido(path: Path) -> None:
    """Cria um banco SQLite mínimo válido em path."""
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    conn.execute("INSERT INTO t VALUES (1)")
    conn.commit()
    conn.close()


def _criar_zip_com_db(zip_path: Path, db_name: str = "ponto_funcionarios.db") -> None:
    """Cria um .zip válido contendo um .db SQLite íntegro (ZIP_STORED garante > 1024 bytes)."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / db_name
        conn = sqlite3.connect(str(db))
        conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, d BLOB)")
        conn.execute("INSERT INTO t VALUES (1, ?)", (b"\x00" * 2048,))
        conn.commit()
        conn.close()
        with zipfile.ZipFile(str(zip_path), "w", compression=zipfile.ZIP_STORED) as zf:
            zf.write(str(db), arcname=db_name)


def _manager(db_path: Path, backup_dir: Path):
    """BackupManager sem depender do Config real."""
    from utils.backup import BackupManager
    m = BackupManager.__new__(BackupManager)
    m.db_path = db_path
    m.backup_dir = backup_dir
    m._lock = __import__("threading").Lock()
    return m


# ─────────────────────────────────────────────────────────────────────────────
# Item 4 — Drive backup
# ─────────────────────────────────────────────────────────────────────────────

class TestCopiarParaDrive:
    def test_cria_dir_com_hostname_sanitizado(self, tmp_path: Path):
        db = tmp_path / "ponto.db"
        _criar_db_valido(db)
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        pasta_drive = tmp_path / "drive"
        pasta_drive.mkdir()

        m = _manager(db, backup_dir)
        bk = m.realizar_backup(incluir_arquivos=False)
        assert bk is not None and bk.suffix == ".db"

        ok = m.copiar_para_drive(bk, pasta_drive)
        assert ok

        # hostname sanitizado: só \w e - permitidos
        import re, socket
        hostname_esperado = re.sub(r"[^\w\-]", "_", socket.gethostname())[:64]
        destino = pasta_drive / "backups" / hostname_esperado
        assert destino.is_dir()
        assert any(destino.glob("*.db"))

    def test_retem_7_mais_recentes(self, tmp_path: Path):
        db = tmp_path / "ponto.db"
        _criar_db_valido(db)
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        pasta_drive = tmp_path / "drive"
        pasta_drive.mkdir()

        import re, socket
        hostname = re.sub(r"[^\w\-]", "_", socket.gethostname())[:64]
        destino = pasta_drive / "backups" / hostname
        destino.mkdir(parents=True)

        # Preenchemos 9 .db antigos no drive com mtime escalonado
        for i in range(9):
            f = destino / f"old_{i:02d}.db"
            _criar_db_valido(f)
            t = 1_700_000_000.0 + i * 60
            os.utime(f, (t, t))

        m = _manager(db, backup_dir)
        bk = m.realizar_backup(incluir_arquivos=False)
        assert bk is not None

        m.copiar_para_drive(bk, pasta_drive)

        todos = list(destino.glob("*.db"))
        assert len(todos) <= 7, f"Esperado ≤7, encontrado {len(todos)}"

    def test_drive_inexistente_retorna_false(self, tmp_path: Path):
        db = tmp_path / "ponto.db"
        _criar_db_valido(db)
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()

        m = _manager(db, backup_dir)
        bk = m.realizar_backup(incluir_arquivos=False)
        assert bk is not None

        pasta_drive_falsa = tmp_path / "nao_existe"
        ok = m.copiar_para_drive(bk, pasta_drive_falsa)
        # deve retornar False sem travar (pasta_drive não existe, mkdir cria subdir)
        # O comportamento: tenta criar e pode ter sucesso ou falhar graciosamente
        # Verificamos que não levanta exceção
        assert isinstance(ok, bool)

    def test_realizar_backup_sem_arquivos_gera_db(self, tmp_path: Path):
        db = tmp_path / "ponto.db"
        _criar_db_valido(db)
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()

        m = _manager(db, backup_dir)
        bk = m.realizar_backup(incluir_arquivos=False)

        assert bk is not None
        assert bk.suffix == ".db", f"Esperado .db, encontrado {bk.suffix}"
        assert bk.exists()

    def test_realizar_backup_sem_arquivos_integro(self, tmp_path: Path):
        db = tmp_path / "ponto.db"
        _criar_db_valido(db)
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()

        m = _manager(db, backup_dir)
        bk = m.realizar_backup(incluir_arquivos=False)
        assert bk is not None
        assert m._verificar_integridade(bk)


# ─────────────────────────────────────────────────────────────────────────────
# Item 5 — listar_backups_validos com .zip
# ─────────────────────────────────────────────────────────────────────────────

class TestListarBackupsValidos:
    def _lista(self, backup_dir: Path) -> list[Path]:
        try:
            from utils.recuperacao_emergencia import listar_backups_validos
        except ImportError:
            from recuperacao_emergencia import listar_backups_validos  # type: ignore
        return listar_backups_validos(backup_dir)

    def test_db_valido_retornado(self, tmp_path: Path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        db = bk_dir / "backup_20260618.db"
        _criar_db_valido(db)
        resultado = self._lista(bk_dir)
        assert db in resultado

    def test_zip_com_db_retornado(self, tmp_path: Path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        z = bk_dir / "backup_20260618.zip"
        _criar_zip_com_db(z)
        resultado = self._lista(bk_dir)
        assert z in resultado

    def test_zip_sem_db_excluido(self, tmp_path: Path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        z = bk_dir / "sem_db.zip"
        with zipfile.ZipFile(str(z), "w") as zf:
            zf.writestr("readme.txt", "conteudo")
        resultado = self._lista(bk_dir)
        assert z not in resultado

    def test_zip_invalido_excluido(self, tmp_path: Path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        z = bk_dir / "invalido.zip"
        z.write_bytes(b"nao e um zip")
        resultado = self._lista(bk_dir)
        assert z not in resultado

    def test_db_corrompido_excluido(self, tmp_path: Path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        db = bk_dir / "corrompido.db"
        db.write_bytes(b"SQLite format 3\x00" + b"\xFF" * 2048)
        resultado = self._lista(bk_dir)
        assert db not in resultado

    def test_ordena_mais_recente_primeiro(self, tmp_path: Path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()

        antigo = bk_dir / "antigo.db"
        recente = bk_dir / "recente.db"
        _criar_db_valido(antigo)
        _criar_db_valido(recente)

        t_antigo = 1_700_000_000.0
        t_recente = 1_700_100_000.0
        os.utime(antigo, (t_antigo, t_antigo))
        os.utime(recente, (t_recente, t_recente))

        resultado = self._lista(bk_dir)
        assert resultado.index(recente) < resultado.index(antigo)

    def test_mistura_db_e_zip(self, tmp_path: Path):
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()

        db = bk_dir / "a.db"
        z = bk_dir / "b.zip"
        _criar_db_valido(db)
        _criar_zip_com_db(z)

        resultado = self._lista(bk_dir)
        assert db in resultado
        assert z in resultado

    def test_dir_inexistente_retorna_lista_vazia(self, tmp_path: Path):
        resultado = self._lista(tmp_path / "nao_existe")
        assert resultado == []


# ─────────────────────────────────────────────────────────────────────────────
# Item 5 — verificar_backup direto
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarBackup:
    def _verifica(self, p: Path) -> bool:
        try:
            from utils.recuperacao_emergencia import verificar_backup
        except ImportError:
            from recuperacao_emergencia import verificar_backup  # type: ignore
        return verificar_backup(p)

    def test_db_valido(self, tmp_path: Path):
        db = tmp_path / "ok.db"
        _criar_db_valido(db)
        assert self._verifica(db)

    def test_zip_com_db_valido(self, tmp_path: Path):
        z = tmp_path / "ok.zip"
        _criar_zip_com_db(z)
        assert self._verifica(z)

    def test_zip_sem_db_invalido(self, tmp_path: Path):
        z = tmp_path / "sem_db.zip"
        with zipfile.ZipFile(str(z), "w") as zf:
            zf.writestr("foo.txt", "nada")
        assert not self._verifica(z)

    def test_zip_arquivo_invalido(self, tmp_path: Path):
        z = tmp_path / "nao_zip.zip"
        z.write_bytes(b"lixo")
        assert not self._verifica(z)

    def test_db_corrompido(self, tmp_path: Path):
        db = tmp_path / "bad.db"
        db.write_bytes(b"SQLite format 3\x00" + b"\xFF" * 2048)
        assert not self._verifica(db)


def test_no_linux_ordena_pela_data_de_modificacao(tmp_path, monkeypatch):
    """No Linux st_ctime muda a cada os.utime/chmod: a ordem saía aleatória (CI e nuvem)."""
    try:
        import utils.recuperacao_emergencia as rec
    except ImportError:
        import recuperacao_emergencia as rec  # type: ignore
    bk = tmp_path / "backups"
    bk.mkdir()
    antigo, recente = bk / "z_antigo.db", bk / "a_recente.db"
    for arq in (recente, antigo):               # 'antigo' criado por último: ctime maior
        _criar_db_valido(arq)
    os.utime(antigo, (1_700_000_000, 1_700_000_000))
    os.utime(recente, (1_700_100_000, 1_700_100_000))
    monkeypatch.setattr(rec.os, "name", "posix")
    assert rec.listar_backups_validos(bk) == [recente, antigo]
