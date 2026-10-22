# -*- coding: utf-8 -*-
"""
BackupManager - Sistema Unificado de Backup
============================================

Gerencia todos os backups do sistema de forma centralizada e eficiente.
Resolve problemas de duplicação e inconsistência encontrados no código original.

Funcionalidades:
- Backup automático diário (executado apenas uma vez por dia)
- Backup manual sob demanda
- Limpeza automática de backups antigos
- Verificação de integridade
- Sistema de locks para evitar backups simultâneos
- Logging detalhado de todas as operações

Autor: Sistema Kitagawa
Data: 2026-02-12
"""

import logging
import shutil
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, List

from config import Config

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================

logger = logging.getLogger(__name__)

# ============================================================================
# CLASSE BACKUPMANAGER
# ============================================================================

class BackupManager:
    """
    Gerenciador centralizado de backups do sistema.
    
    Garante que backups sejam feitos de forma segura e eficiente,
    evitando duplicações e conflitos.
    
    Attributes:
        db_path: Caminho do banco de dados principal
        backup_dir: Diretório onde os backups são armazenados
        _lock: Lock para garantir thread-safety
    
    Example:
        >>> manager = BackupManager()
        >>> caminho = manager.realizar_backup()
        >>> if caminho:
        ...     print(f"Backup criado em: {caminho}")
    """
    
    # Lock de classe (compartilhado entre todas as instâncias)
    _lock = threading.Lock()
    
    def __init__(self):
        """Inicializa o gerenciador de backups"""
        # ✅ FIX BUG 11: usar path absoluto — Path(DB_NAME) é relativo ao CWD
        self.db_path = Config.db.get_db_path()
        self.backup_dir = Config.paths.BACKUP_DIR
        
        # Garante que o diretório de backup existe
        self.backup_dir.mkdir(parents=True, exist_ok=True)
    
    def realizar_backup(self,
                       nome_customizado: Optional[str] = None,
                       incluir_arquivos: bool = True) -> Optional[Path]:
        """
        Cria um backup completo: banco de dados + pastas uploads/ e exports/.

        Args:
            nome_customizado: Nome customizado (opcional; usa timestamp automático).
            incluir_arquivos: Se True (padrão), gera um ZIP com banco + uploads/ +
                              exports/funcionarios/. Se False, copia apenas o .db (legado).

        Returns:
            Path do arquivo de backup criado (.zip ou .db), ou None se houver erro.
        """
        with self._lock:
            try:
                if not self.db_path.exists():
                    logger.error("Banco de dados não encontrado: %s", self.db_path)
                    return None

                if nome_customizado:
                    nome_base = f"backup_{nome_customizado}_{self._get_timestamp()}"
                else:
                    nome_base = Config.backup.gerar_nome_backup().replace(".db", "")

                logger.info("Iniciando backup: %s", nome_base)
                self._checkpoint_wal()

                raiz = self.db_path.parent

                if incluir_arquivos:
                    # ── Backup completo: banco + pastas em ZIP ────────────
                    caminho_backup = self.backup_dir / f"{nome_base}.zip"
                    try:
                        import zipfile
                        with zipfile.ZipFile(caminho_backup, "w",
                                             compression=zipfile.ZIP_DEFLATED,
                                             compresslevel=6) as zf:
                            # 1) Banco SQLite
                            zf.write(self.db_path, arcname=self.db_path.name)
                            # 2) uploads/ (documentos SST por categoria)
                            uploads_dir = raiz / "uploads"
                            if uploads_dir.exists():
                                for arq in uploads_dir.rglob("*"):
                                    if arq.is_file() and arq.name not in (".gitkeep",):
                                        zf.write(arq, arcname=arq.relative_to(raiz))
                            # 3) exports/funcionarios/ (pasta digital)
                            exports_dir = raiz / "exports"
                            # Incluir todas as pastas de exports/ no backup
                            if exports_dir.exists():
                                for arq in exports_dir.rglob("*"):
                                    if arq.is_file() and arq.name not in (".gitkeep",):
                                        zf.write(arq, arcname=arq.relative_to(raiz))
                        # Verifica integridade do ZIP criado
                        if self._verificar_integridade(caminho_backup):
                            logger.info("✅ Backup ZIP criado: %s", caminho_backup.name)
                            self._registrar_historico(caminho_backup, nome_customizado or "manual")
                            return caminho_backup
                        logger.error("❌ Backup ZIP corrompido: %s", caminho_backup.name)
                        caminho_backup.unlink(missing_ok=True)
                        return None
                    except Exception as e_zip:
                        logger.warning("Backup ZIP falhou (%s); fallback para .db", e_zip)
                        caminho_backup = self.backup_dir / f"{nome_base}.db"
                        shutil.copy2(self.db_path, caminho_backup)
                        if self._verificar_integridade(caminho_backup):
                            self._registrar_historico(caminho_backup, nome_customizado or "manual")
                            return caminho_backup
                        caminho_backup.unlink(missing_ok=True)
                        return None
                else:
                    # ── Backup legado: só o .db ───────────────────────────
                    caminho_backup = self.backup_dir / f"{nome_base}.db"
                    shutil.copy2(self.db_path, caminho_backup)
                    if self._verificar_integridade(caminho_backup):
                        logger.info("✅ Backup .db criado: %s", caminho_backup.name)
                        self._registrar_historico(caminho_backup, nome_customizado or "manual")
                        return caminho_backup
                    logger.error("❌ Backup corrompido: %s", caminho_backup.name)
                    caminho_backup.unlink(missing_ok=True)
                    return None

            except Exception as e:
                logger.error("Erro ao criar backup: %s", e)
                return None
    
    def backup_automatico_diario(self) -> bool:
        """
        Realiza backup automático diário.
        
        Verifica se já existe um backup de hoje. Se não existir, cria um novo.
        Também executa a limpeza de backups antigos.
        Exibe notificação via st.toast se executado em contexto Streamlit.
        
        Returns:
            True se backup foi criado ou já existia, False se houve erro
        """
        try:
            hoje_str = datetime.now().strftime("%Y%m%d")
            
            # Verifica se já existe backup de hoje (.zip é o formato atual; .db o legado)
            backups_hoje = (list(self.backup_dir.glob(f"*{hoje_str}*.db"))
                            + list(self.backup_dir.glob(f"*{hoje_str}*.zip")))
            
            if backups_hoje:
                logger.info("Backup diário já existe: %s", backups_hoje[0].name)
                return True
            
            # Cria novo backup
            logger.info("Criando backup diário automático...")
            caminho_backup = self.realizar_backup()
            
            if caminho_backup:
                self.limpar_backups_antigos()
                # Sincroniza para Google Drive quando credenciais disponíveis
                try:
                    from utils.storage_drive import salvar as _drive_salvar, _modo_drive
                    if _modo_drive():
                        _drive_salvar(
                            f"backups/{caminho_backup.name}",
                            caminho_backup.read_bytes(),
                        )
                        logger.info("backup: sincronizado para Google Drive: %s", caminho_backup.name)
                except Exception as _e_drive:
                    logger.warning("backup: falha ao sincronizar Drive: %s", _e_drive)
                # ✅ Notificação visual no Streamlit (não quebra fora do contexto)
                try:
                    import streamlit as _st
                    _st.toast(f"💾 Backup diário criado: {caminho_backup.name}", icon="✅")
                except Exception:
                    pass  # normal: st.* falha fora do contexto Streamlit (ex: agendador background)
                return True
            else:
                logger.warning("Falha ao criar backup diário")
                # ✅ Aviso visual de falha no Streamlit
                try:
                    import streamlit as _st
                    _st.warning(
                        "⚠️ Falha no backup automático diário. Verifique os logs e o diretório de backups.",
                        icon="⚠️",
                    )
                except Exception:
                    pass  # normal: st.* falha fora do contexto Streamlit
                return False
                
        except Exception as e:
            logger.error("Erro no backup automático diário: %s", e)
            return False
    
    def limpar_backups_antigos(self, 
                              dias_retencao: Optional[int] = None) -> int:
        """
        Remove backups mais antigos que o período de retenção.
        
        Args:
            dias_retencao: Número de dias para manter backups
                          Se None, usa Config.backup.DIAS_RETENCAO_BACKUP
        
        Returns:
            Número de backups removidos
        
        Example:
            >>> manager = BackupManager()
            >>> removidos = manager.limpar_backups_antigos(dias_retencao=7)
            >>> print(f"Removidos {removidos} backups antigos")
        """
        if dias_retencao is None:
            dias_retencao = Config.backup.DIAS_RETENCAO_BACKUP

        try:
            from datetime import timedelta
            data_limite = datetime.now() - timedelta(days=dias_retencao)

            todos_backups = sorted(
                list(self.backup_dir.glob("*.db")) + list(self.backup_dir.glob("*.zip")),
                key=lambda p: p.stat().st_mtime,
                reverse=True  # Mais recente primeiro
            )

            # Remove backups cuja data de modificação é anterior ao limite
            removidos = 0
            mantidos = 0
            for backup in todos_backups:
                data_mod = datetime.fromtimestamp(backup.stat().st_mtime)
                if data_mod < data_limite:
                    try:
                        backup.unlink()
                        logger.info("🗑️ Backup antigo removido: %s", backup.name)
                        removidos += 1
                    except Exception as e:
                        logger.warning("Erro ao remover %s: %s", backup.name, e)
                else:
                    mantidos += 1

            if removidos > 0:
                logger.info(
                    f"Limpeza concluída: {removidos} backup(s) removido(s), "
                    f"{mantidos} mantido(s) (retenção: {dias_retencao} dias)"
                )

            return removidos

        except Exception as e:
            logger.error("Erro ao limpar backups antigos: %s", e)
            return 0
    
    def restaurar_backup(self, caminho_backup: Path) -> bool:
        """
        Restaura um backup.
        
        ATENÇÃO: Esta operação substitui o banco de dados atual!
        Cria um backup de segurança antes de restaurar.
        
        Args:
            caminho_backup: Caminho do arquivo de backup a restaurar
        
        Returns:
            True se restaurado com sucesso, False caso contrário
        
        Example:
            >>> manager = BackupManager()
            >>> backup_path = Path("backups/backup_20260212_120000.db")
            >>> if manager.restaurar_backup(backup_path):
            ...     print("Banco restaurado com sucesso")
        """
        with self._lock:
            try:
                # Valida que o backup existe
                if not caminho_backup.exists():
                    logger.error("Backup não encontrado: %s", caminho_backup)
                    return False
                
                # Verifica integridade do backup
                if not self._verificar_integridade(caminho_backup):
                    logger.error("Backup corrompido: %s", caminho_backup)
                    return False
                
                # Cria backup de segurança do banco atual
                logger.info("Criando backup de segurança antes de restaurar...")
                backup_seguranca = self.realizar_backup("pre_restauracao")
                
                if not backup_seguranca:
                    logger.error("Não foi possível criar backup de segurança")
                    return False
                
                # Força checkpoint do WAL
                self._checkpoint_wal()
                
                # Restaura o backup — extrai .db do ZIP se necessário
                logger.info("Restaurando backup: %s", caminho_backup.name)
                import zipfile as _zf, tempfile as _tf, os as _os
                if caminho_backup.suffix == ".zip":
                    with _zf.ZipFile(str(caminho_backup)) as zf:
                        db_names = [n for n in zf.namelist() if n.endswith(".db")]
                        if not db_names:
                            logger.error("ZIP não contém .db: %s", caminho_backup.name)
                            return False
                        with _tf.TemporaryDirectory() as td:
                            zf.extract(db_names[0], td)
                            src = _os.path.join(td, db_names[0])
                            shutil.copy2(src, self.db_path)
                else:
                    shutil.copy2(caminho_backup, self.db_path)

                logger.info("✅ Banco de dados restaurado com sucesso")
                logger.info("   Backup de segurança criado: %s", backup_seguranca.name)

                return True
                
            except Exception as e:
                logger.error("Erro ao restaurar backup: %s", e)
                return False
    
    def _registrar_historico(self, caminho: Path, tipo: str, usuario: str = "") -> None:
        """Insere registro em backup_history. Falha silenciosa — não deve interromper backup."""
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=5)
            try:
                conn.execute(
                    "INSERT INTO backup_history (arquivo, tipo, tamanho_bytes, status, usuario) "
                    "VALUES (?, ?, ?, 'ok', ?)",
                    (caminho.name, tipo, caminho.stat().st_size, usuario),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception as e:
            logger.debug("backup_history: não registrado (%s)", e)

    # ========================================================================
    # MÉTODOS PRIVADOS
    # ========================================================================

    def _checkpoint_wal(self):
        """
        Força checkpoint do WAL (Write-Ahead Log) antes do backup.
        
        Garante que todas as mudanças pendentes sejam escritas no arquivo
        principal do banco de dados.
        """
        try:
            if self.db_path.exists():
                # ✅ FIX: try/finally garante que a conexão seja fechada mesmo em erro
                _conn_wal = None
                try:
                    _conn_wal = sqlite3.connect(str(self.db_path), timeout=10)
                    _conn_wal.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    logger.debug("WAL checkpoint executado")
                finally:
                    if _conn_wal:
                        _conn_wal.close()
        except Exception as e:
            logger.warning("Erro ao executar WAL checkpoint: %s", e)
    
    def _verificar_integridade(self, caminho_db: Path) -> bool:
        """
        Verifica a integridade de um backup — suporta .db e .zip.

        Para .zip: valida que o arquivo é um ZIP válido e que o .db interno
                   passa no PRAGMA integrity_check.
        Para .db:  abre diretamente e executa integrity_check.
        """
        import zipfile, tempfile, os as _os
        try:
            if caminho_db.suffix == ".zip":
                if not zipfile.is_zipfile(str(caminho_db)):
                    logger.warning("Backup .zip corrompido: %s", caminho_db.name)
                    return False
                with zipfile.ZipFile(str(caminho_db)) as zf:
                    db_names = [n for n in zf.namelist() if n.endswith(".db")]
                    if not db_names:
                        logger.warning("ZIP sem .db interno: %s", caminho_db.name)
                        return False
                    with tempfile.TemporaryDirectory() as td:
                        zf.extract(db_names[0], td)
                        db_path = _os.path.join(td, db_names[0])
                        _conn = sqlite3.connect(db_path, timeout=10)
                        try:
                            resultado = _conn.execute("PRAGMA integrity_check").fetchone()
                            return resultado is not None and resultado[0] == "ok"
                        finally:
                            _conn.close()
            else:
                _conn_integ = None
                try:
                    _conn_integ = sqlite3.connect(str(caminho_db), timeout=10)
                    resultado = _conn_integ.execute("PRAGMA integrity_check").fetchone()
                    return resultado is not None and resultado[0] == "ok"
                finally:
                    if _conn_integ:
                        _conn_integ.close()
        except Exception as e:
            logger.warning("Erro ao verificar integridade de %s: %s", caminho_db.name, e)
            return False
    
    def copiar_para_drive(self, caminho_backup: Path, pasta_drive: Path) -> bool:
        """Copia backup para <pasta_drive>/backups/<hostname>/.

        Deve ser chamado somente na máquina com maquina_fonte_db=True.

        Args:
            caminho_backup: Arquivo .zip ou .db já criado em backups/.
            pasta_drive:    Raiz da pasta sincronizada pelo Drive for Desktop.

        Returns:
            True se copiado com sucesso, False se falhou.
        """
        import socket as _socket, re as _re
        hostname = _re.sub(r"[^\w\-]", "_", _socket.gethostname())[:64]
        destino_dir = pasta_drive / "backups" / hostname
        try:
            destino_dir.mkdir(parents=True, exist_ok=True)
            destino = destino_dir / caminho_backup.name
            shutil.copy2(caminho_backup, destino)
            logger.info("drive: backup copiado → %s", destino)
            # Mantém apenas os 10 mais recentes no Drive
            antigos = sorted(destino_dir.glob("*.zip")) + sorted(destino_dir.glob("*.db"))
            antigos_sorted = sorted(antigos, key=lambda p: p.stat().st_mtime)
            for velho in antigos_sorted[:-7]:
                try:
                    velho.unlink()
                    logger.debug("drive: removido backup antigo %s", velho.name)
                except Exception:
                    logger.debug("drive: não removeu backup antigo %s", velho.name, exc_info=True)
            return True
        except Exception as e:
            logger.warning("drive: falha ao copiar backup para Drive: %s", e)
            return False

    def _get_timestamp(self) -> str:
        """Retorna timestamp formatado para nome de arquivo"""
        return datetime.now().strftime(Config.backup.TIMESTAMP_FORMAT)
    
    # ========================================================================
    # MÉTODOS UTILITÁRIOS
    # ========================================================================
    
    def listar_backups(self, limite: Optional[int] = None) -> List[dict]:
        """
        Lista todos os backups disponíveis, do mais recente ao mais antigo.

        Args:
            limite: Número máximo de backups a retornar (None = todos)

        Returns:
            Lista de dicts com nome, tamanho_bytes, tamanho_mb, data_criacao, valido
        """
        # ✅ FIX MEL 1: método estava ausente — get_estatisticas() e __main__ crashavam
        try:
            # Inclui tanto .db (legado) quanto .zip (formato atual)
            arquivos = sorted(
                list(self.backup_dir.glob("*.db")) + list(self.backup_dir.glob("*.zip")),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if limite:
                arquivos = arquivos[:limite]

            resultado = []
            for arq in arquivos:
                try:
                    stat = arq.stat()
                    tamanho = stat.st_size  # ✅ FIX: st_msize não existe — era typo de st_size; hasattr sempre retornava False
                    resultado.append({
                        "nome":          arq.name,
                        "caminho":       arq,
                        "tamanho_bytes": tamanho,
                        "tamanho_mb":    tamanho / (1024 * 1024),
                        "data_criacao":  datetime.fromtimestamp(stat.st_mtime).strftime("%d/%m/%Y %H:%M"),
                        "valido":        self._verificar_integridade(arq),
                    })
                except Exception as e:
                    logger.warning("Erro ao listar backup %s: %s", arq.name, e)
            return resultado
        except Exception as e:
            logger.error("listar_backups: %s", e)
            return []

    def get_estatisticas(self) -> dict:
        """
        Retorna estatísticas sobre os backups.
        
        Returns:
            Dicionário com estatísticas (total, tamanho, mais antigo, etc)
        
        Example:
            >>> manager = BackupManager()
            >>> stats = manager.get_estatisticas()
            >>> print(f"Total de backups: {stats['total']}")
            >>> print(f"Espaço usado: {stats['tamanho_total_mb']:.2f} MB")
        """
        backups = self.listar_backups()
        
        if not backups:
            return {
                "total": 0,
                "tamanho_total_bytes": 0,
                "tamanho_total_mb": 0,
                "mais_recente": None,
                "mais_antigo": None,
                "validos": 0,
                "corrompidos": 0
            }
        
        tamanho_total = sum(b["tamanho_bytes"] for b in backups)
        validos = sum(1 for b in backups if b["valido"])
        
        return {
            "total": len(backups),
            "tamanho_total_bytes": tamanho_total,
            "tamanho_total_mb": tamanho_total / (1024 * 1024),
            "mais_recente": backups[0],
            "mais_antigo": backups[-1],
            "validos": validos,
            "corrompidos": len(backups) - validos
        }


# ============================================================================
# STATUS DO BACKUP — usado pelo dashboard de alertas
# ============================================================================

def status_backup(limite_horas: float = 48.0) -> dict:
    """
    Inspeciona o diretório de backups e devolve um dict de status, sem
    nenhuma dependência de Streamlit — pode ser chamado em qualquer contexto.

    Retorna dict com as chaves::

        ok            bool   — True se há backup válido dentro do limite
        horas         float  — horas desde o backup mais recente (inf se nenhum)
        limite_horas  float  — limiar usado na verificação
        arquivo       str    — nome do arquivo mais recente ('' se nenhum)
        data_str      str    — data/hora formatada ('--' se nenhum)
        motivo        str    — texto legível explicando o status
        nivel         str    — 'OK' | 'AVISO' | 'CRITICO'

    Cenários cobertos:

    * Diretório ausente / sem arquivos → CRÍTICO
    * Arquivo mais recente com mtime > limite_horas → CRÍTICO  (padrão 48 h)
    * Arquivo mais recente entre 24 h e limite_horas → AVISO
    * Arquivo mais recente < 24 h → OK
    """
    resultado: dict = {
        "ok":           False,
        "horas":        float("inf"),
        "limite_horas": limite_horas,
        "arquivo":      "",
        "data_str":     "--",
        "motivo":       "",
        "nivel":        "CRITICO",
    }

    try:
        backup_dir = Config.paths.BACKUP_DIR

        if not backup_dir.exists():
            resultado["motivo"] = "Diretório de backups não encontrado."
            return resultado

        arquivos = sorted(
            list(backup_dir.glob("*.db")) + list(backup_dir.glob("*.zip")),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )

        if not arquivos:
            resultado["motivo"] = "Nenhum backup encontrado no diretório."
            return resultado

        mais_recente = arquivos[0]
        stat = mais_recente.stat()
        dt_backup = datetime.fromtimestamp(stat.st_mtime)
        horas = (datetime.now() - dt_backup).total_seconds() / 3600.0

        resultado["horas"]    = round(horas, 1)
        resultado["arquivo"]  = mais_recente.name
        resultado["data_str"] = dt_backup.strftime("%d/%m/%Y %H:%M")

        if horas > limite_horas:
            resultado["nivel"]  = "CRITICO"
            resultado["motivo"] = (
                f"Último backup há {horas:.0f} h "
                f"(limite: {limite_horas:.0f} h). "
                "Verifique o agendamento automático."
            )
        elif horas > 24.0:
            resultado["ok"]     = True
            resultado["nivel"]  = "AVISO"
            resultado["motivo"] = (
                f"Último backup há {horas:.0f} h — dentro do limite, "
                "mas considere um backup manual."
            )
        else:
            resultado["ok"]     = True
            resultado["nivel"]  = "OK"
            resultado["motivo"] = (
                f"Backup atualizado (há {horas:.1f} h): {mais_recente.name}"
            )

    except Exception as e:
        logger.error("status_backup: %s", e)
        resultado["motivo"] = f"Erro ao verificar backups: {e}"

    return resultado


# ============================================================================
# FUNÇÕES DE CONVENIÊNCIA
# ============================================================================

def realizar_backup() -> Optional[Path]:
    """
    Função de conveniência para criar um backup.
    
    Returns:
        Caminho do backup criado, ou None se houver erro
    
    Example:
        >>> caminho = realizar_backup()
        >>> if caminho:
        ...     print(f"Backup criado: {caminho}")
    """
    manager = BackupManager()
    return manager.realizar_backup()


def backup_automatico() -> bool:
    """
    Função de conveniência para backup automático diário.
    
    Returns:
        True se backup foi criado/já existe, False se houver erro
    
    Example:
        >>> if backup_automatico():
        ...     print("Sistema de backup OK")
    """
    manager = BackupManager()
    return manager.backup_automatico_diario()


# ============================================================================
# EXEMPLO DE USO
# ============================================================================

if __name__ == "__main__":
    """Exemplo de uso do BackupManager"""
    
    # Cria instância
    manager = BackupManager()
    
    # Estatísticas
    print("📊 Estatísticas de Backup:")
    stats = manager.get_estatisticas()
    print(f"  Total de backups: {stats['total']}")
    print(f"  Espaço usado: {stats['tamanho_total_mb']:.2f} MB")
    print(f"  Backups válidos: {stats['validos']}")
    
    # Lista backups recentes
    print("\n📦 Backups Recentes:")
    for backup in manager.listar_backups(limite=5):
        status = "✅" if backup["valido"] else "❌"
        print(f"  {status} {backup['nome']}")
        print(f"     Tamanho: {backup['tamanho_mb']:.2f} MB")
        print(f"     Data: {backup['data_criacao']}")
    
    # Cria novo backup
    print("\n💾 Criando novo backup...")
    caminho = manager.realizar_backup()
    if caminho:
        print(f"  ✅ Backup criado: {caminho.name}")
    else:
        print("  ❌ Erro ao criar backup")
    
    # Limpa backups antigos
    print("\n🗑️ Limpando backups antigos...")
    removidos = manager.limpar_backups_antigos()
    print(f"  Removidos: {removidos} backups")
