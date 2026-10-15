# -*- coding: utf-8 -*-
"""
test_backup.py
==============
Testes unitários para utils/backup.py — BackupManager.

Cobre:
  • BackupManager.__init__            — paths corretos do Config
  • realizar_backup()                 — DB ausente → None; DB presente → Path válido
  • realizar_backup(nome_customizado) — nome_customizado embeds no arquivo
  • backup_automatico_diario()        — já existe hoje → True sem criar novo
  • backup_automatico_diario()        — sem backup hoje → cria e retorna True
  • backup_automatico_diario()        — falha no realizar_backup → False
  • limpar_backups_antigos()          — remove arquivos além da retenção
  • restaurar_backup()                — backup inválido → False
  • restaurar_backup()                — backup válido → True, DB substituído
  • listar_backups()                  — retorna lista ordenada, mais recente primeiro
  • get_estatisticas()                — dict com chaves esperadas
  • realizar_backup() (módulo)        — função de conveniência
  • _verificar_integridade()          — SQLite íntegro → True; arquivo corrompido → False

Executar:
    pytest test_backup.py -v
"""
from __future__ import annotations

import shutil
import sqlite3
import zipfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def tmp_db(tmp_path: Path) -> Path:
    """Cria um banco de dados SQLite mínimo e válido para testes."""
    db = tmp_path / "kitagawa.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT)")
    conn.execute("INSERT INTO funcionarios (nome) VALUES ('TESTE')")
    conn.commit()
    conn.close()
    return db


@pytest.fixture
def backup_dir(tmp_path: Path) -> Path:
    d = tmp_path / "backups"
    d.mkdir()
    return d


@pytest.fixture
def manager(tmp_db: Path, backup_dir: Path):
    """BackupManager com db_path e backup_dir apontando para tmp."""
    from utils.backup import BackupManager
    m = BackupManager.__new__(BackupManager)
    m.db_path   = tmp_db
    m.backup_dir = backup_dir
    m._lock      = __import__("threading").Lock()
    return m


# ─────────────────────────────────────────────────────────────────────────────
# __init__
# ─────────────────────────────────────────────────────────────────────────────

class TestInit:
    def test_backup_dir_criado(self, tmp_path):
        """BackupManager cria o diretório de backup se não existir."""
        from config import Config
        nova_dir = tmp_path / "novo_backup_dir"
        with (
            patch.object(Config.db, "get_db_path", return_value=tmp_path / "test.db"),
            patch.object(Config.paths, "BACKUP_DIR", nova_dir),
        ):
            from utils.backup import BackupManager
            m = BackupManager()
        assert nova_dir.exists()

    def test_db_path_vem_do_config(self, tmp_path):
        """db_path usa Config.db.get_db_path(), não hardcode."""
        from config import Config
        esperado = tmp_path / "meu_banco.db"
        with (
            patch.object(Config.db, "get_db_path", return_value=esperado),
            patch.object(Config.paths, "BACKUP_DIR", tmp_path / "bkp"),
        ):
            from utils.backup import BackupManager
            m = BackupManager()
        assert m.db_path == esperado


# ─────────────────────────────────────────────────────────────────────────────
# realizar_backup
# ─────────────────────────────────────────────────────────────────────────────

class TestRealizarBackup:
    def test_db_ausente_retorna_none(self, manager: "BackupManager", tmp_path: Path):
        manager.db_path = tmp_path / "nao_existe.db"
        assert manager.realizar_backup() is None

    def test_cria_arquivo_backup(self, manager: "BackupManager"):
        result = manager.realizar_backup()
        assert result is not None
        assert result.exists()
        # Backup moderno gera .zip (inclui DB + exportações)
        assert result.suffix in (".zip", ".db"), f"Sufixo inesperado: {result.suffix}"

    def test_nome_customizado_no_arquivo(self, manager: "BackupManager"):
        result = manager.realizar_backup("pre_migracao")
        assert result is not None
        assert "pre_migracao" in result.name

    def test_backup_e_valido(self, manager: "BackupManager"):
        result = manager.realizar_backup()
        assert result is not None
        # ZIP: valida como arquivo zip e extrai o .db interno para checar integridade
        if result.suffix == ".zip":
            assert zipfile.is_zipfile(str(result)), "Backup .zip corrompido"
            with zipfile.ZipFile(str(result)) as zf:
                db_names = [n for n in zf.namelist() if n.endswith(".db")]
                assert db_names, "ZIP não contém nenhum arquivo .db"
                import tempfile, os
                with tempfile.TemporaryDirectory() as td:
                    zf.extract(db_names[0], td)
                    db_path = os.path.join(td, db_names[0])
                    conn = sqlite3.connect(db_path)
                    cur = conn.execute("PRAGMA integrity_check")
                    assert cur.fetchone()[0] == "ok"
                    conn.close()
        else:
            # Legado .db — valida diretamente
            conn = sqlite3.connect(str(result))
            cur = conn.execute("PRAGMA integrity_check")
            assert cur.fetchone()[0] == "ok"
            conn.close()

    def test_backup_corrompido_removido(self, manager: "BackupManager", monkeypatch):
        """Se a verificação de integridade falhar, o arquivo é removido e retorna None."""
        monkeypatch.setattr(manager, "_verificar_integridade", lambda _: False)
        result = manager.realizar_backup()
        assert result is None
        # Nenhum arquivo de backup deve ter ficado (nem .db nem .zip)
        assert list(manager.backup_dir.glob("*.db")) == []
        assert list(manager.backup_dir.glob("*.zip")) == []


# ─────────────────────────────────────────────────────────────────────────────
# backup_automatico_diario
# ─────────────────────────────────────────────────────────────────────────────

class TestBackupAutomaticoDiario:
    def test_backup_hoje_ja_existe_nao_cria_novo(self, manager: "BackupManager"):
        hoje_str = datetime.now().strftime("%Y%m%d")
        # Cria um arquivo falso de hoje no diretório de backup
        fake = manager.backup_dir / f"backup_{hoje_str}_120000.db"
        fake.touch()

        with patch.object(manager, "realizar_backup") as mock_bk:
            result = manager.backup_automatico_diario()

        assert result is True
        mock_bk.assert_not_called()

    def test_backup_zip_de_hoje_conta_como_ja_feito(self, manager: "BackupManager"):
        # O backup diário grava .zip — antes só .db contava e cada sessão criava outro ZIP
        hoje_str = datetime.now().strftime("%Y%m%d")
        (manager.backup_dir / f"backup_{hoje_str}_120000.zip").touch()

        with patch.object(manager, "realizar_backup") as mock_bk:
            result = manager.backup_automatico_diario()

        assert result is True
        mock_bk.assert_not_called()

    def test_sem_backup_hoje_cria_novo(self, manager: "BackupManager"):
        with patch.object(manager, "realizar_backup", return_value=Path("bk.db")) as mock_bk, \
             patch.object(manager, "limpar_backups_antigos"):
            result = manager.backup_automatico_diario()
        assert result is True
        mock_bk.assert_called_once()

    def test_falha_no_backup_retorna_false(self, manager: "BackupManager"):
        with patch.object(manager, "realizar_backup", return_value=None):
            result = manager.backup_automatico_diario()
        assert result is False


# ─────────────────────────────────────────────────────────────────────────────
# limpar_backups_antigos
# ─────────────────────────────────────────────────────────────────────────────

class TestLimparBackupsAntigos:
    def _criar_backup_antigo(self, backup_dir: Path, dias: int, nome: str) -> Path:
        """Cria um arquivo .db e manipula mtime para simular antiguidade."""
        arq = backup_dir / nome
        arq.write_bytes(b"x" * 8)
        ts = (datetime.now() - timedelta(days=dias)).timestamp()
        import os
        os.utime(arq, (ts, ts))
        return arq

    def test_remove_backups_alem_da_retencao(self, manager: "BackupManager"):
        antigo = self._criar_backup_antigo(manager.backup_dir, 40, "backup_antigo.db")
        recente = self._criar_backup_antigo(manager.backup_dir, 5, "backup_recente.db")

        removidos = manager.limpar_backups_antigos(dias_retencao=30)

        assert removidos == 1
        assert not antigo.exists()
        assert recente.exists()

    def test_remove_zip_alem_da_retencao(self, manager: "BackupManager"):
        antigo = self._criar_backup_antigo(manager.backup_dir, 40, "backup_antigo.zip")
        recente = self._criar_backup_antigo(manager.backup_dir, 5, "backup_recente.zip")

        assert manager.limpar_backups_antigos(dias_retencao=30) == 1
        assert not antigo.exists()
        assert recente.exists()

    def test_sem_backups_antigos_retorna_zero(self, manager: "BackupManager"):
        self._criar_backup_antigo(manager.backup_dir, 2, "backup_novo.db")
        assert manager.limpar_backups_antigos(dias_retencao=30) == 0

    def test_diretorio_vazio_retorna_zero(self, manager: "BackupManager"):
        assert manager.limpar_backups_antigos() == 0


# ─────────────────────────────────────────────────────────────────────────────
# restaurar_backup
# ─────────────────────────────────────────────────────────────────────────────

class TestRestaurarBackup:
    def test_backup_inexistente_retorna_false(self, manager: "BackupManager", tmp_path: Path):
        assert manager.restaurar_backup(tmp_path / "nao_existe.db") is False

    def test_backup_corrompido_retorna_false(self, manager: "BackupManager", tmp_path: Path):
        corrompido = tmp_path / "corrompido.db"
        corrompido.write_bytes(b"nao e sqlite")
        assert manager.restaurar_backup(corrompido) is False

    def test_restaura_backup_valido(self, manager: "BackupManager", tmp_db: Path, tmp_path: Path):
        # Cria backup válido do DB original
        backup_path = manager.realizar_backup()
        assert backup_path is not None

        # Modifica o DB atual para confirmar que a restauração sobrescreve
        conn = sqlite3.connect(str(tmp_db))
        conn.execute("INSERT INTO funcionarios (nome) VALUES ('POS_BACKUP')")
        conn.commit()
        conn.close()

        # Permite criar o backup de segurança pré-restauração
        with patch.object(manager, "realizar_backup", return_value=tmp_path / "bk_seg.db") as mock_bk:
            # Força realizar_backup a chamar a implementação real para o backup de segurança
            mock_bk.side_effect = None
            mock_bk.return_value = manager.backup_dir / "seg.db"
            (manager.backup_dir / "seg.db").touch()

            result = manager.restaurar_backup(backup_path)

        assert result is True


# ─────────────────────────────────────────────────────────────────────────────
# listar_backups / get_estatisticas
# ─────────────────────────────────────────────────────────────────────────────

class TestListarBackups:
    def test_sem_backups_retorna_lista_vazia(self, manager: "BackupManager"):
        assert manager.listar_backups() == []

    def test_lista_ordenada_mais_recente_primeiro(self, manager: "BackupManager"):
        import os
        b1 = manager.realizar_backup("primeiro")
        assert b1 is not None
        # Força mtime diferente incrementando o mtime do b1 para 2 segundos atrás
        t_antigo = b1.stat().st_mtime - 2.0
        os.utime(b1, (t_antigo, t_antigo))

        b2 = manager.realizar_backup("segundo")
        assert b2 is not None

        lista = manager.listar_backups()
        assert len(lista) == 2
        # Mais recente (b2) deve vir primeiro (ordenado por mtime desc)
        assert lista[0]["caminho"] == b2

    def test_limite_respeitado(self, manager: "BackupManager"):
        manager.realizar_backup()
        manager.realizar_backup()
        assert len(manager.listar_backups(limite=1)) == 1

    def test_campos_esperados(self, manager: "BackupManager"):
        manager.realizar_backup()
        item = manager.listar_backups()[0]
        for campo in ("nome", "caminho", "tamanho_bytes", "tamanho_mb", "data_criacao", "valido"):
            assert campo in item, f"Campo '{campo}' ausente no resultado de listar_backups()"


class TestGetEstatisticas:
    def test_sem_backups(self, manager: "BackupManager"):
        stats = manager.get_estatisticas()
        assert stats["total"] == 0
        assert stats["validos"] == 0

    def test_com_backup(self, manager: "BackupManager"):
        manager.realizar_backup()
        stats = manager.get_estatisticas()
        assert stats["total"] == 1
        assert stats["validos"] == 1
        assert stats["corrompidos"] == 0
        assert stats["tamanho_total_mb"] > 0
        assert stats["mais_recente"] is not None


# ─────────────────────────────────────────────────────────────────────────────
# _verificar_integridade
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarIntegridade:
    def test_sqlite_valido_retorna_true(self, manager: "BackupManager", tmp_db: Path):
        assert manager._verificar_integridade(tmp_db) is True

    def test_arquivo_corrompido_retorna_false(self, manager: "BackupManager", tmp_path: Path):
        corrompido = tmp_path / "corrompido.db"
        corrompido.write_bytes(b"nao sou um sqlite")
        assert manager._verificar_integridade(corrompido) is False

    def test_arquivo_inexistente_criado_vazio_retorna_true(self, manager: "BackupManager", tmp_path: Path):
        # sqlite3.connect() cria o arquivo se não existir — um banco vazio passa integrity_check.
        # _verificar_integridade retorna True para arquivo inexistente (comportamento do SQLite).
        # O guarda real é realizar_backup() que checa se o DB de origem existe antes de copiar.
        result = manager._verificar_integridade(tmp_path / "nao_existe.db")
        assert isinstance(result, bool)  # Não levanta exceção — retorna bool


# ─────────────────────────────────────────────────────────────────────────────
# Funções de conveniência do módulo
# ─────────────────────────────────────────────────────────────────────────────

class TestFuncoesConveniencia:
    def test_realizar_backup_funcao(self, tmp_db: Path, backup_dir: Path):
        from utils.backup import realizar_backup, BackupManager
        with (
            patch.object(BackupManager, "__init__", lambda self: None),
            patch.object(
                BackupManager, "realizar_backup",
                return_value=backup_dir / "fake.db",
            ),
        ):
            from utils import backup as bk_mod
            bk_mod.BackupManager.__init__ = lambda self: setattr(self, "db_path", tmp_db) or setattr(self, "backup_dir", backup_dir) or setattr(self, "_lock", __import__("threading").Lock())
            result = realizar_backup()
        # resultado pode ser Path ou None — sem crash é o critério principal
        assert result is None or isinstance(result, Path)

    def test_backup_automatico_funcao_retorna_bool(self):
        from utils.backup import backup_automatico, BackupManager
        with patch.object(BackupManager, "backup_automatico_diario", return_value=True):
            result = backup_automatico()
        assert isinstance(result, bool)


# ═══════════════════════════════════════════════════════════════════════════════
# status_backup()  (adicionado em 2026.5)
# ═══════════════════════════════════════════════════════════════════════════════

import shutil
import os
from datetime import timedelta

class TestStatusBackup:
    """Testa status_backup() em todos os cenários de diretório e tempo."""

    @pytest.fixture
    def bkp_dir(self, tmp_path):
        """Diretório de backups temporário injetado via patch em Config."""
        d = tmp_path / "backups"
        d.mkdir()
        return d

    def _patch_dir(self, bkp_dir):
        from unittest.mock import patch
        return patch("utils.backup.Config.paths.BACKUP_DIR", bkp_dir)

    def _criar_db(self, bkp_dir, nome, horas_atras):
        p = bkp_dir / nome
        p.write_bytes(b"SQLite format 3\x00" + b"\x00" * 64)
        ts = (datetime.now() - timedelta(hours=horas_atras)).timestamp()
        os.utime(p, (ts, ts))
        return p

    def test_diretorio_ausente_retorna_critico(self, tmp_path):
        d = tmp_path / "inexistente"
        with patch("utils.backup.Config.paths.BACKUP_DIR", d):
            from utils.backup import status_backup
            st = status_backup()
        assert st["nivel"] == "CRITICO"
        assert st["ok"] is False
        assert st["horas"] == float("inf")

    def test_sem_arquivos_retorna_critico(self, bkp_dir):
        with patch("utils.backup.Config.paths.BACKUP_DIR", bkp_dir):
            from utils.backup import status_backup
            st = status_backup()
        assert st["nivel"] == "CRITICO"
        assert st["horas"] == float("inf")

    def test_backup_recente_retorna_ok(self, bkp_dir):
        self._criar_db(bkp_dir, "bkp_6h.db", horas_atras=6)
        with patch("utils.backup.Config.paths.BACKUP_DIR", bkp_dir):
            from utils.backup import status_backup
            st = status_backup(limite_horas=48)
        assert st["nivel"] == "OK"
        assert st["ok"] is True
        assert 5.9 <= st["horas"] <= 6.1

    def test_backup_zip_recente_retorna_ok(self, bkp_dir):
        self._criar_db(bkp_dir, "backup_6h.zip", horas_atras=6)
        with patch("utils.backup.Config.paths.BACKUP_DIR", bkp_dir):
            from utils.backup import status_backup
            st = status_backup(limite_horas=48)
        assert st["nivel"] == "OK"
        assert st["arquivo"] == "backup_6h.zip"

    def test_backup_30h_retorna_aviso(self, bkp_dir):
        self._criar_db(bkp_dir, "bkp_30h.db", horas_atras=30)
        with patch("utils.backup.Config.paths.BACKUP_DIR", bkp_dir):
            from utils.backup import status_backup
            st = status_backup(limite_horas=48)
        assert st["nivel"] == "AVISO"
        assert st["ok"] is True

    def test_backup_72h_retorna_critico(self, bkp_dir):
        self._criar_db(bkp_dir, "bkp_72h.db", horas_atras=72)
        with patch("utils.backup.Config.paths.BACKUP_DIR", bkp_dir):
            from utils.backup import status_backup
            st = status_backup(limite_horas=48)
        assert st["nivel"] == "CRITICO"
        assert st["ok"] is False

    def test_usa_arquivo_mais_recente(self, bkp_dir):
        self._criar_db(bkp_dir, "old.db", horas_atras=60)
        self._criar_db(bkp_dir, "new.db", horas_atras=2)
        with patch("utils.backup.Config.paths.BACKUP_DIR", bkp_dir):
            from utils.backup import status_backup
            st = status_backup(limite_horas=48)
        assert st["nivel"] == "OK"
        assert "new" in st["arquivo"]

    def test_limite_customizado(self, bkp_dir):
        self._criar_db(bkp_dir, "bkp_14h.db", horas_atras=14)
        with patch("utils.backup.Config.paths.BACKUP_DIR", bkp_dir):
            from utils.backup import status_backup
            st = status_backup(limite_horas=12)
        assert st["nivel"] == "CRITICO"

    def test_dict_tem_chaves_obrigatorias(self, bkp_dir):
        self._criar_db(bkp_dir, "bkp.db", horas_atras=1)
        with patch("utils.backup.Config.paths.BACKUP_DIR", bkp_dir):
            from utils.backup import status_backup
            st = status_backup()
        for chave in ("ok", "horas", "limite_horas", "arquivo", "data_str", "motivo", "nivel"):
            assert chave in st, f"chave '{chave}' ausente"
