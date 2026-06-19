# -*- coding: utf-8 -*-
"""
publicar_update.py — Publicador de atualizações para o Google Drive — Kitagawa
==============================================================================

RODA NA MÁQUINA DE DESENVOLVIMENTO. Depois de editar os arquivos do programa,
este script:

  1. Coleta arquivos permitidos (.py / .md / .json) sob a raiz do projeto,
     excluindo banco, chaves, segredos, pastas voláteis e si mesmo.
  2. Compara SHA-256 com o manifesto anterior no Drive — copia apenas o que mudou.
  3. Grava manifest.json POR ÚLTIMO (cliente nunca lê manifesto apontando para
     arquivos ainda não enviados; valida por hash antes de aplicar).

Uso:
    python publicar_update.py                 # usa pasta_drive do launcher.cfg
    python publicar_update.py --drive "G:/Meu Drive/Kitagawa"
    python publicar_update.py --bump          # incrementa VERSION antes de publicar
    python publicar_update.py --versao 2026.7
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

try:
    from utils.atualizador import (
        SUBPASTA_PROGRAMA, ARQUIVO_MANIFEST, _resolver_pasta_drive,
        pasta_raiz as _pasta_raiz, _ler_versao_local, _escrever_versao_local,
    )
except ImportError:
    from atualizador import (  # type: ignore
        SUBPASTA_PROGRAMA, ARQUIVO_MANIFEST, _resolver_pasta_drive,
        pasta_raiz as _pasta_raiz, _ler_versao_local, _escrever_versao_local,
    )

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES PÚBLICAS
# ─────────────────────────────────────────────────────────────────────────────

BLOCKLIST_ARQUIVOS: frozenset[str] = frozenset({
    "ponto_funcionarios.db",
    "kitagawa.key", "kitagawa.secret", "kitagawa_secrets.env",
    "secrets.toml", "config.toml", "config_dark.toml",
    "launcher.cfg", "kitagawa.lock",
    "sync_config.json", "credentials.json", "token.json",
    "publicar_update.py", "manifest.json",
})

BLOCKLIST_DIRS: frozenset[str] = frozenset({
    "backups", "logs", "exports", "uploads", "temp",
    ".git", "__pycache__", "venv", ".venv", ".streamlit",
    ".claude", "_internal", "node_modules",
})

_ALLOWLIST_SUFIXOS: tuple[str, ...] = (".py", ".md", ".json")
_DENYLIST_SUFIXOS: tuple[str, ...] = (
    ".db", ".db-wal", ".db-shm", ".key", ".env", ".lock", ".secret",
    ".exe", ".dll", ".so", ".dylib", ".pyc",
)


# ─────────────────────────────────────────────────────────────────────────────
# SHA-256
# ─────────────────────────────────────────────────────────────────────────────

def _sha256(caminho: Path) -> Optional[str]:
    """SHA-256 hex de um arquivo, ou None se não conseguir ler."""
    try:
        h = hashlib.sha256()
        with open(caminho, "rb") as f:
            for bloco in iter(lambda: f.read(65536), b""):
                h.update(bloco)
        return h.hexdigest()
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# FILTROS
# ─────────────────────────────────────────────────────────────────────────────

def _esta_na_allowlist(path: Path) -> bool:
    """True se a extensão é permitida para publicação (.py / .md / .json)."""
    return path.suffix.lower() in _ALLOWLIST_SUFIXOS


def _excluido(path: Path) -> bool:
    """True se o arquivo deve ser excluído: nome na blocklist, dir bloqueado ou extensão proibida."""
    parts = Path(path).parts
    for parte in parts[:-1]:
        if parte in BLOCKLIST_DIRS:
            return True
    if path.name in BLOCKLIST_ARQUIVOS:
        return True
    if path.suffix.lower() in _DENYLIST_SUFIXOS:
        return True
    return False


def _coletar_arquivos(raiz: Path) -> list[Path]:
    """Lista todos os arquivos publicáveis sob raiz (permitidos e não excluídos)."""
    raiz = Path(raiz)
    resultado: list[Path] = []
    for p in raiz.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(raiz)
        if _excluido(rel) or not _esta_na_allowlist(rel):
            continue
        resultado.append(p)
    return resultado


# ─────────────────────────────────────────────────────────────────────────────
# PUBLICAR
# ─────────────────────────────────────────────────────────────────────────────

def publicar(raiz: Path, drive: Path, verbose: bool = True) -> dict:
    """Publica arquivos alterados em <drive>/programa/ e grava manifest.json.

    Raises:
        FileNotFoundError: se o arquivo VERSION não existir na raiz.

    Returns:
        dict com chaves: versao, publicados, sem_alteracao, total
    """
    raiz = Path(raiz)
    drive = Path(drive)

    version_path = raiz / "VERSION"
    if not version_path.exists():
        raise FileNotFoundError(f"Arquivo VERSION não encontrado em {raiz}")
    versao = version_path.read_text(encoding="utf-8").strip()

    pasta_prog = drive / SUBPASTA_PROGRAMA
    pasta_prog.mkdir(parents=True, exist_ok=True)

    arquivos = _coletar_arquivos(raiz)

    manifest_antigo: dict[str, str] = {}
    mpath = pasta_prog / ARQUIVO_MANIFEST
    if mpath.is_file():
        try:
            manifest_antigo = json.loads(mpath.read_text(encoding="utf-8")).get("arquivos", {})
        except Exception:
            pass

    publicados = 0
    sem_alteracao = 0
    manifest_arquivos: dict[str, str] = {}

    for arq in arquivos:
        rel = arq.relative_to(raiz).as_posix()
        sha = _sha256(arq)
        if not sha:
            continue
        manifest_arquivos[rel] = sha
        if manifest_antigo.get(rel) == sha:
            sem_alteracao += 1
        else:
            destino = pasta_prog / rel
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(arq, destino)
            publicados += 1
            if verbose:
                print(f"  + {rel}")

    manifest = {
        "versao": versao,
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "arquivos": manifest_arquivos,
    }
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    total = len(arquivos)
    if verbose:
        print(f"v{versao}: {publicados} publicado(s), {sem_alteracao} sem alteração, {total} total")

    return {"versao": versao, "publicados": publicados, "sem_alteracao": sem_alteracao, "total": total}


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

def _bump_versao(versao: str) -> str:
    partes = versao.strip().split(".")
    try:
        partes[-1] = str(int(partes[-1]) + 1)
        return ".".join(partes)
    except (ValueError, IndexError):
        return versao + ".1"


def main() -> None:
    parser = argparse.ArgumentParser(description="Publica atualização do Kitagawa no Google Drive.")
    parser.add_argument("--drive", help="pasta sincronizada do Google Drive")
    parser.add_argument("--versao", help="versão a publicar (padrão: lê do VERSION)")
    parser.add_argument("--bump", action="store_true", help="incrementa o VERSION antes de publicar")
    args = parser.parse_args()

    raiz = _pasta_raiz()
    pasta_drive = Path(args.drive) if args.drive else _resolver_pasta_drive(raiz)
    if not pasta_drive:
        raise SystemExit("ERRO: pasta do Drive não encontrada. Use --drive ou configure "
                         "'pasta_drive' no launcher.cfg.")

    if args.versao:
        _escrever_versao_local(raiz, args.versao)
    elif args.bump:
        nova = _bump_versao(_ler_versao_local(raiz))
        _escrever_versao_local(raiz, nova)

    res = publicar(raiz, pasta_drive, verbose=True)
    print(f"Publicado v{res['versao']} em {pasta_drive}/{SUBPASTA_PROGRAMA}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
