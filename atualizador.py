# -*- coding: utf-8 -*-
"""
utils/atualizador.py — Atualizador de código via Google Drive — Sistema Kitagawa
================================================================================

Cada máquina, ANTES de subir o Streamlit, checa um manifesto na pasta
sincronizada do Google Drive para Desktop e baixa apenas os arquivos de
código que mudaram. Seguro por design:

  • SÓ código (allowlist *.py / *.md). NUNCA toca em banco, chaves, segredos,
    launcher.cfg, nem nas pastas backups/ logs/ uploads/ exports/ temp/.
  • Validação por SHA-256: um arquivo só substitui o local se o hash bater
    com o do manifesto — protege contra cópia incompleta do Drive.
  • Duas fases: primeiro baixa TUDO para um staging e valida; só então troca.
    Se qualquer arquivo falhar na validação, aborta sem alterar nada.
  • Troca atômica via os.replace() (staging fica sob a raiz = mesmo volume).
  • Backup do arquivo antigo em backups/pre_update/<timestamp>/ antes de trocar.
  • NUNCA derruba o boot: qualquer falha é logada e o app sobe assim mesmo.

Não auto-substitui o KITAGAWA.exe / runtime — apenas arquivos .py/.md, que
ficam soltos em disco e só entram em vigor no próximo start.

Uso típico (no launcher, logo após criar_pastas e antes do Streamlit):

    try:
        from utils.atualizador import atualizar_se_necessario
    except ImportError:
        from atualizador import atualizar_se_necessario
    atualizar_se_necessario(raiz)
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────────────────────────────────────
ARQUIVO_VERSION = "VERSION"
ARQUIVO_MANIFEST = "manifest.json"
SUBPASTA_PROGRAMA = "programa"          # <pasta_drive>/programa/<arquivos> + manifest.json
ARQUIVO_CFG = "launcher.cfg"

# O QUE PODE SER ATUALIZADO (edite com cuidado — vale para dev e cliente)
ALLOWLIST_SUFIXOS: tuple[str, ...] = (".py", ".md")

# O QUE NUNCA É TOCADO (guarda dura, mesmo que apareça no manifesto)
DENYLIST_NOMES: frozenset[str] = frozenset({
    "ponto_funcionarios.db", "kitagawa.key", "kitagawa.secret",
    "kitagawa_secrets.env", "secrets.toml", "config.toml",
    "config_dark.toml", "launcher.cfg", "kitagawa.lock",
})
DENYLIST_PREFIXOS: tuple[str, ...] = (
    "backups/", "logs/", "exports/", "uploads/", "temp/",
    ".git/", "__pycache__/", "venv/", ".venv/", ".streamlit/",
)
DENYLIST_SUFIXOS: tuple[str, ...] = (
    ".db", ".db-wal", ".db-shm", ".key", ".env", ".lock", ".secret",
)

# Tentativas de localização da pasta do Drive quando não há "pasta_drive" no cfg.
# O ideal é SEMPRE configurar pasta_drive em launcher.cfg.
_SUBPASTA_DRIVE_PADRAO = "Kitagawa"


# ─────────────────────────────────────────────────────────────────────────────
# UTILITÁRIOS DE BAIXO NÍVEL
# ─────────────────────────────────────────────────────────────────────────────
def pasta_raiz() -> Path:
    """Raiz do programa (pasta do .exe quando congelado, senão a deste arquivo)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _sha256(caminho: Path) -> Optional[str]:
    """SHA-256 hex de um arquivo, ou None se não der para ler."""
    try:
        h = hashlib.sha256()
        with open(caminho, "rb") as f:
            for bloco in iter(lambda: f.read(65536), b""):
                h.update(bloco)
        return h.hexdigest()
    except Exception:
        return None


def _ler_versao_local(raiz: Path) -> str:
    try:
        return (Path(raiz) / ARQUIVO_VERSION).read_text(encoding="utf-8").strip()
    except Exception:
        return "0.0"


def _escrever_versao_local(raiz: Path, versao: str) -> None:
    try:
        (Path(raiz) / ARQUIVO_VERSION).write_text(str(versao).strip() + "\n", encoding="utf-8")
    except Exception:
        logger.warning("atualizador: não foi possível gravar %s local.", ARQUIVO_VERSION)


def _carregar_cfg(raiz: Path) -> dict:
    """Lê launcher.cfg (JSON). Retorna {} se não existir/for inválido."""
    try:
        return json.loads((Path(raiz) / ARQUIVO_CFG).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _resolver_pasta_drive(raiz: Path) -> Optional[Path]:
    """Resolve a pasta sincronizada do Drive: cfg['pasta_drive'] tem prioridade."""
    cfg = _carregar_cfg(raiz)
    p = cfg.get("pasta_drive")
    if p:
        cam = Path(p)
        if cam.is_dir():
            return cam
        logger.warning("atualizador: pasta_drive configurada não existe: %s", p)

    # Fallbacks comuns do Google Drive para Desktop (Windows e perfil do usuário)
    candidatos: list[Path] = []
    home = Path.home()
    candidatos += [home / "Google Drive" / _SUBPASTA_DRIVE_PADRAO,
                   home / "GoogleDrive" / _SUBPASTA_DRIVE_PADRAO]
    for letra in "GHIJKL":
        candidatos.append(Path(f"{letra}:/Meu Drive/{_SUBPASTA_DRIVE_PADRAO}"))
        candidatos.append(Path(f"{letra}:/My Drive/{_SUBPASTA_DRIVE_PADRAO}"))
    for c in candidatos:
        try:
            if c.is_dir():
                return c
        except Exception:
            pass
    return None


# ─────────────────────────────────────────────────────────────────────────────
# SEGURANÇA DE CAMINHO / ALLOWLIST
# ─────────────────────────────────────────────────────────────────────────────
def _relpath_seguro(rel: str) -> bool:
    """True se rel é relativo, sem '..', sem raiz absoluta nem drive (C:)."""
    if not rel or rel.startswith(("/", "\\")) or ":" in rel:
        return False
    return ".." not in rel.split("/")


def _permitido(rel: str) -> bool:
    """Decide se um caminho relativo pode ser distribuído/atualizado."""
    rel = rel.replace("\\", "/")
    if not _relpath_seguro(rel):
        return False
    nome = rel.rsplit("/", 1)[-1]
    if nome in DENYLIST_NOMES:
        return False
    if any(rel.startswith(p) for p in DENYLIST_PREFIXOS):
        return False
    if any(rel.endswith(s) for s in DENYLIST_SUFIXOS):
        return False
    return any(rel.endswith(s) for s in ALLOWLIST_SUFIXOS)


# ─────────────────────────────────────────────────────────────────────────────
# MANIFESTO
# ─────────────────────────────────────────────────────────────────────────────
def _carregar_manifest(pasta_drive: Path) -> Optional[dict]:
    caminho = Path(pasta_drive) / SUBPASTA_PROGRAMA / ARQUIVO_MANIFEST
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# APLICAÇÃO DA ATUALIZAÇÃO
# ─────────────────────────────────────────────────────────────────────────────
def aplicar_atualizacoes(raiz: Path, pasta_drive: Path) -> dict:
    """Aplica os arquivos do manifesto que diferem do local. Duas fases.

    Returns:
        dict com 'status' em: em_dia | atualizado | sem_manifest | erro
    """
    raiz = Path(raiz)
    pasta_prog = Path(pasta_drive) / SUBPASTA_PROGRAMA
    versao_local = _ler_versao_local(raiz)

    manifest = _carregar_manifest(pasta_drive)
    if not manifest:
        return {"status": "sem_manifest", "atualizados": [],
                "versao_antiga": versao_local, "versao_nova": versao_local}

    versao_remota = str(manifest.get("versao", "")).strip() or versao_local
    arquivos = manifest.get("arquivos", {}) or {}

    # Determinar alvos (diferentes do local) — filtrados pela allowlist/denylist
    alvos: list[tuple[str, str]] = []
    for rel, sha_remoto in arquivos.items():
        rel = str(rel).replace("\\", "/")
        if not _permitido(rel):
            logger.warning("atualizador: ignorado (não permitido pelo cliente): %s", rel)
            continue
        origem = pasta_prog / rel
        if not origem.is_file():
            logger.warning("atualizador: ausente na origem do Drive: %s", rel)
            continue
        destino = raiz / rel
        sha_local = _sha256(destino) if destino.is_file() else None
        if sha_local != sha_remoto:
            alvos.append((rel, sha_remoto))

    if not alvos:
        if versao_remota != versao_local:
            _escrever_versao_local(raiz, versao_remota)
        return {"status": "em_dia", "atualizados": [],
                "versao_antiga": versao_local, "versao_nova": versao_remota}

    # ── Fase 1: staging + validação de hash ──────────────────────────────────
    stage_dir = raiz / "temp" / "_update_stage"
    shutil.rmtree(stage_dir, ignore_errors=True)
    stage_dir.mkdir(parents=True, exist_ok=True)

    preparados: list[tuple[str, Path]] = []
    for rel, sha_remoto in alvos:
        origem = pasta_prog / rel
        destino_stage = stage_dir / rel
        destino_stage.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(origem, destino_stage)
        except Exception as e:
            shutil.rmtree(stage_dir, ignore_errors=True)
            logger.error("atualizador: falha ao copiar %s do Drive (%s) — abortando.", rel, e)
            return {"status": "erro", "erro": f"copia: {rel}", "atualizados": [],
                    "versao_antiga": versao_local, "versao_nova": versao_local}
        if _sha256(destino_stage) != sha_remoto:
            shutil.rmtree(stage_dir, ignore_errors=True)
            logger.error("atualizador: hash divergente em %s (Drive ainda sincronizando?) — abortando.", rel)
            return {"status": "erro", "erro": f"hash: {rel}", "atualizados": [],
                    "versao_antiga": versao_local, "versao_nova": versao_local}
        preparados.append((rel, destino_stage))

    # ── Fase 2: backup do antigo + troca atômica ─────────────────────────────
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = raiz / "backups" / "pre_update" / stamp
    aplicados: list[str] = []
    for rel, src_stage in preparados:
        destino = raiz / rel
        try:
            if destino.is_file():
                bkp = backup_dir / rel
                bkp.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destino, bkp)
            else:
                destino.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src_stage, destino)   # atômico — mesmo volume (temp/ sob a raiz)
            aplicados.append(rel)
        except Exception as e:
            logger.error("atualizador: falha ao aplicar %s (%s). Já aplicados: %s",
                         rel, e, aplicados)
            # Não derruba: arquivos já trocados foram validados; segue com o resto.

    shutil.rmtree(stage_dir, ignore_errors=True)

    if aplicados:
        _escrever_versao_local(raiz, versao_remota)

    return {"status": "atualizado", "atualizados": aplicados,
            "versao_antiga": versao_local, "versao_nova": versao_remota,
            "backup": str(backup_dir)}


def atualizar_se_necessario(raiz: Optional[Path] = None,
                            pasta_drive: Optional[Path] = None) -> dict:
    """Ponto de entrada seguro chamado pelo launcher. NUNCA levanta exceção.

    Returns:
        dict com 'status' em: sem_drive | sem_manifest | em_dia | atualizado | erro
    """
    try:
        raiz = Path(raiz) if raiz else pasta_raiz()
        if pasta_drive is None:
            pasta_drive = _resolver_pasta_drive(raiz)
        if not pasta_drive:
            logger.info("atualizador: pasta do Drive não configurada/indisponível — pulando.")
            return {"status": "sem_drive", "atualizados": []}

        pasta_drive = Path(pasta_drive)
        if not (pasta_drive / SUBPASTA_PROGRAMA / ARQUIVO_MANIFEST).is_file():
            logger.info("atualizador: manifest.json ausente em %s — pulando.", pasta_drive)
            return {"status": "sem_manifest", "atualizados": []}

        res = aplicar_atualizacoes(raiz, pasta_drive)
        if res.get("status") == "atualizado":
            logger.info("atualizador: %d arquivo(s) atualizado(s) → v%s",
                        len(res.get("atualizados", [])), res.get("versao_nova"))
        elif res.get("status") == "em_dia":
            logger.info("atualizador: código já está em dia (v%s).", res.get("versao_nova"))
        return res
    except Exception as e:
        logger.exception("atualizador: falha não fatal — boot segue normalmente: %s", e)
        return {"status": "erro", "erro": str(e), "atualizados": []}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    resultado = atualizar_se_necessario()
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
