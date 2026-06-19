# -*- coding: utf-8 -*-
"""
test_gerenciar_backups.py
==========================
Testes unitários para utils/gerenciar_backups.py — Sistema Kitagawa.

Cobre:
  • criar_pasta_backup()           — criação da pasta
  • realizar_backup()              — cópia do banco (DB patcheado)
  • limpar_backups_antigos()       — remoção de arquivos excedentes
  • listar_backups()               — listagem de arquivos
  • verificar_integridade_backup() — validação de SQLite
  • estatisticas_backups()         — logs de estatísticas (sem crash)

Estratégia:
  - tmp_path isola todos os arquivos em diretório temporário
  - DB_NAME e BACKUP_DIR são patcheados para evitar toque em produção

Executar:
    pytest tests/test_gerenciar_backups.py -v
"""
import glob
import os
import sqlite3
import time
import pytest
from pathlib import Path
from unittest.mock import patch


# ═══════════════════════════════════════════════════════════════════════════════
# criar_pasta_backup
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarPastaBackup:

    def test_cria_pasta_se_nao_existe(self, tmp_path):
        pasta = str(tmp_path / "backups_test")
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import criar_pasta_backup
            resultado = criar_pasta_backup()
        assert resultado is True
        assert os.path.isdir(pasta)

    def test_retorna_false_se_ja_existe(self, tmp_path):
        pasta = str(tmp_path / "backups_test")
        os.makedirs(pasta)
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import criar_pasta_backup
            resultado = criar_pasta_backup()
        assert resultado is False

    def test_pasta_criada_existe_apos_chamada(self, tmp_path):
        pasta = str(tmp_path / "nova_pasta")
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import criar_pasta_backup
            criar_pasta_backup()
        assert os.path.exists(pasta)


# ═══════════════════════════════════════════════════════════════════════════════
# realizar_backup
# ═══════════════════════════════════════════════════════════════════════════════

class TestRealizarBackup:

    def _criar_db_fake(self, tmp_path, nome="ponto.db") -> str:
        """Cria um SQLite mínimo para servir como DB fonte."""
        db_path = str(tmp_path / nome)
        conn = sqlite3.connect(db_path)
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.commit()
        conn.close()
        return db_path

    def test_cria_arquivo_backup(self, tmp_path):
        db = self._criar_db_fake(tmp_path)
        pasta = str(tmp_path / "backups")
        with patch("utils.gerenciar_backups.DB_NAME", db), \
             patch("utils.gerenciar_backups.BACKUP_DIR", pasta), \
             patch("utils.gerenciar_backups.limpar_backups_antigos"):
            from utils.gerenciar_backups import realizar_backup
            resultado = realizar_backup()
        assert resultado is not None
        assert os.path.exists(resultado)

    def test_retorna_caminho_do_backup(self, tmp_path):
        db = self._criar_db_fake(tmp_path)
        pasta = str(tmp_path / "backups")
        with patch("utils.gerenciar_backups.DB_NAME", db), \
             patch("utils.gerenciar_backups.BACKUP_DIR", pasta), \
             patch("utils.gerenciar_backups.limpar_backups_antigos"):
            from utils.gerenciar_backups import realizar_backup
            resultado = realizar_backup()
        assert resultado.endswith(".db")

    def test_com_descricao_inclui_no_nome(self, tmp_path):
        db = self._criar_db_fake(tmp_path)
        pasta = str(tmp_path / "backups")
        with patch("utils.gerenciar_backups.DB_NAME", db), \
             patch("utils.gerenciar_backups.BACKUP_DIR", pasta), \
             patch("utils.gerenciar_backups.limpar_backups_antigos"):
            from utils.gerenciar_backups import realizar_backup
            resultado = realizar_backup(descricao="teste_especial")
        assert "teste_especial" in resultado

    def test_db_inexistente_retorna_none(self, tmp_path):
        with patch("utils.gerenciar_backups.DB_NAME", str(tmp_path / "nao_existe.db")):
            from utils.gerenciar_backups import realizar_backup
            resultado = realizar_backup()
        assert resultado is None


# ═══════════════════════════════════════════════════════════════════════════════
# verificar_integridade_backup
# ═══════════════════════════════════════════════════════════════════════════════

class TestVerificarIntegridadeBackup:

    def _criar_backup_valido(self, tmp_path) -> str:
        path = str(tmp_path / "backup_valido.db")
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE funcionarios (id INTEGER, nome TEXT)")
        conn.execute("CREATE TABLE registros (id INTEGER)")
        conn.commit()
        conn.close()
        return path

    def test_backup_valido_retorna_true(self, tmp_path):
        path = self._criar_backup_valido(tmp_path)
        from utils.gerenciar_backups import verificar_integridade_backup
        assert verificar_integridade_backup(path) is True

    def test_arquivo_inexistente_retorna_false(self, tmp_path):
        from utils.gerenciar_backups import verificar_integridade_backup
        assert verificar_integridade_backup(str(tmp_path / "ghost.db")) is False

    def test_arquivo_corrompido_retorna_false(self, tmp_path):
        path = str(tmp_path / "corrompido.db")
        with open(path, "wb") as f:
            f.write(b"isto nao e um sqlite")
        from utils.gerenciar_backups import verificar_integridade_backup
        assert verificar_integridade_backup(path) is False


# ═══════════════════════════════════════════════════════════════════════════════
# listar_backups
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarBackups:

    def _criar_backup_arquivo(self, pasta, nome):
        path = os.path.join(pasta, nome)
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.commit()
        conn.close()
        return path

    def test_pasta_vazia_retorna_lista_vazia_ou_sem_crash(self, tmp_path):
        pasta = str(tmp_path / "backups_vazios")
        os.makedirs(pasta)
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import listar_backups
            resultado = listar_backups()
        assert isinstance(resultado, list)

    def test_encontra_arquivos_backup(self, tmp_path):
        pasta = str(tmp_path / "backups")
        os.makedirs(pasta)
        self._criar_backup_arquivo(pasta, "backup_ponto_20250101_120000.db")
        self._criar_backup_arquivo(pasta, "backup_ponto_20250201_120000.db")
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import listar_backups
            resultado = listar_backups()
        assert len(resultado) >= 2

    def test_retorna_lista(self, tmp_path):
        pasta = str(tmp_path / "backups")
        os.makedirs(pasta)
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import listar_backups
            resultado = listar_backups()
        assert isinstance(resultado, list)


# ═══════════════════════════════════════════════════════════════════════════════
# limpar_backups_antigos
# ═══════════════════════════════════════════════════════════════════════════════

class TestLimparBackupsAntigos:

    def _criar_n_backups(self, pasta, n):
        for i in range(n):
            path = os.path.join(pasta, f"backup_ponto_202501{i+1:02d}_120000.db")
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE t (id INTEGER)")
            conn.commit()
            conn.close()
            # Garante timestamps distintos
            time.sleep(0.01)

    def test_nao_lanca_com_pasta_vazia(self, tmp_path):
        pasta = str(tmp_path / "backups_vazios")
        os.makedirs(pasta)
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import limpar_backups_antigos
            try:
                limpar_backups_antigos()
            except Exception:
                pytest.fail("limpar_backups_antigos não deve lançar com pasta vazia")

    def test_nao_remove_quando_poucos_arquivos(self, tmp_path):
        pasta = str(tmp_path / "backups")
        os.makedirs(pasta)
        self._criar_n_backups(pasta, 3)
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import limpar_backups_antigos
            limpar_backups_antigos()
        arquivos = glob.glob(os.path.join(pasta, "backup_ponto_*.db"))
        assert len(arquivos) >= 1  # não apagou tudo


# ═══════════════════════════════════════════════════════════════════════════════
# estatisticas_backups — apenas smoke (não deve lançar)
# ═══════════════════════════════════════════════════════════════════════════════

class TestEstatisticasBackups:

    def test_sem_backups_nao_lanca(self, tmp_path):
        pasta = str(tmp_path / "backups_stat")
        os.makedirs(pasta)
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import estatisticas_backups
            try:
                estatisticas_backups()
            except Exception:
                pytest.fail("estatisticas_backups não deve lançar sem arquivos")

    def test_com_backups_nao_lanca(self, tmp_path):
        pasta = str(tmp_path / "backups_stat2")
        os.makedirs(pasta)
        p = os.path.join(pasta, "backup_ponto_20250101_120000.db")
        conn = sqlite3.connect(p)
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.commit()
        conn.close()
        with patch("utils.gerenciar_backups.BACKUP_DIR", pasta):
            from utils.gerenciar_backups import estatisticas_backups
            try:
                estatisticas_backups()
            except Exception:
                pytest.fail("estatisticas_backups não deve lançar com arquivos válidos")
