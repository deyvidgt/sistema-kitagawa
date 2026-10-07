# -*- coding: utf-8 -*-
"""
utils/backup_turso.py — Backup do banco na nuvem (Turso) de dentro do app.

Em produção os dados vivem no Turso; o backup.py só copia o arquivo local
(inútil na nuvem). Este módulo baixa o Turso inteiro para um SQLite, compacta
em .zip e:
  • entrega para download (aba Gerenciar Backups), e/ou
  • envia ao Google Drive na pasta `backups_turso/` (1×/dia, automático),
    mantendo os MANTER_NO_DRIVE mais recentes.

Restaurar: descompactar o .zip e rodar
    python migrar_para_turso.py --force --db backup_turso_AAAAMMDD_HHMMSS.db
"""
from __future__ import annotations

import io
import logging
import os
import tempfile
import threading
import zipfile
from datetime import datetime

logger = logging.getLogger(__name__)

PASTA_DRIVE = "backups_turso"
MANTER_NO_DRIVE = 14

# Impede dois backups simultâneos (thread automática + botão manual)
_lock = threading.Lock()


def _credenciais() -> tuple:
    try:
        from utils.db_core import _obter_credenciais_turso
    except ImportError:
        from db_core import _obter_credenciais_turso
    return _obter_credenciais_turso()


def turso_ativo() -> bool:
    """True quando o app está usando o Turso (há URL + token)."""
    url, token = _credenciais()
    return bool(url and token)


def _storage():
    try:
        from utils import storage_drive
    except ImportError:
        import storage_drive
    return storage_drive


def drive_disponivel() -> bool:
    """True se o Google Drive está configurado E acessível.

    storage_drive.salvar() cai silenciosamente para o disco local quando o
    serviço falha — no Streamlit Cloud isso é disco efêmero, então o backup
    só conta como feito se o Drive estiver realmente de pé.
    """
    sd = _storage()
    return sd._modo_drive() and sd._get_service() is not None


def gerar_backup_zip(conn_turso=None) -> tuple[bytes, str, dict]:
    """Copia o banco inteiro para um SQLite e devolve (zip_bytes, nome_zip, info).

    `conn_turso`: conexão de origem (testes passam um sqlite3); por padrão abre
    uma conexão libsql com as credenciais do app.
    """
    import baixar_do_turso as _bai

    if conn_turso is None:
        url, token = _credenciais()
        conn_turso = _bai.conectar_turso(url, token)

    carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
    nome_db = f"backup_turso_{carimbo}.db"
    with tempfile.TemporaryDirectory() as tmp:
        caminho = os.path.join(tmp, nome_db)
        total, divergentes, dur = _bai.copiar_para_arquivo(
            conn_turso, caminho, log=lambda m="": logger.debug("backup_turso: %s", m)
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(caminho, nome_db)
    info = {"linhas": total, "divergentes": divergentes, "segundos": round(dur, 1)}
    return buf.getvalue(), nome_db.replace(".db", ".zip"), info


def listar_backups_drive() -> list[dict]:
    """Backups em backups_turso/ no Drive, mais recente primeiro."""
    itens = [b for b in _storage().listar(PASTA_DRIVE) if b["nome"].startswith("backup_turso_")]
    return sorted(itens, key=lambda b: b["nome"], reverse=True)


def enviar_para_drive(dados: bytes, nome: str) -> bool:
    """Envia o zip ao Drive e apaga os excedentes além de MANTER_NO_DRIVE."""
    sd = _storage()
    if not sd.salvar(f"{PASTA_DRIVE}/{nome}", dados):
        return False
    for antigo in listar_backups_drive()[MANTER_NO_DRIVE:]:
        sd.remover(antigo["caminho_logico"])
    return True


def _registrar_historico(nome: str, tipo: str, tamanho: int) -> None:
    try:
        from utils.db_core import get_connection
    except ImportError:
        from db_core import get_connection
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO backup_history (arquivo, tipo, tamanho_bytes, status) "
                "VALUES (?,?,?,'ok')",
                (nome, tipo, tamanho),
            )
    except Exception as e:
        logger.debug("backup_turso: histórico não registrado (%s)", e)


def backup_do_dia_feito() -> bool:
    hoje = datetime.now().strftime("%Y%m%d")
    return any(f"backup_turso_{hoje}_" in b["nome"] for b in listar_backups_drive())


def executar_backup_automatico() -> str:
    """Faz o backup diário Turso → Drive se ainda não houver um de hoje.

    Retorna um status curto para log: 'sem_turso' | 'sem_drive' | 'ja_feito' |
    'ocupado' | 'ok' | 'falha_envio'.
    """
    if not turso_ativo():
        return "sem_turso"
    if not drive_disponivel():
        return "sem_drive"
    if not _lock.acquire(blocking=False):
        return "ocupado"
    try:
        if backup_do_dia_feito():
            return "ja_feito"
        dados, nome, info = gerar_backup_zip()
        if not enviar_para_drive(dados, nome):
            logger.error("backup_turso: falha ao enviar %s ao Drive", nome)
            return "falha_envio"
        _registrar_historico(nome, "turso_auto", len(dados))
        logger.info("backup_turso: %s enviado ao Drive (%s)", nome, info)
        return "ok"
    finally:
        _lock.release()


def gerar_backup_manual(enviar_drive: bool) -> tuple[bytes, str, dict, bool]:
    """Backup sob demanda (botão). Retorna (zip, nome, info, enviado_ao_drive)."""
    with _lock:
        dados, nome, info = gerar_backup_zip()
        enviado = bool(enviar_drive) and enviar_para_drive(dados, nome)
        _registrar_historico(nome, "turso_manual", len(dados))
        return dados, nome, info, enviado
