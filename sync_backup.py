#!/usr/bin/env python3
"""
sync_backup.py — Backup local + sincronização Google Drive para Kitagawa.

Primeira vez (qualquer PC):
  python sync_backup.py --setup

PC principal (sobe mudanças automático):
  python sync_backup.py --watch

Outros PCs (baixa mudanças automático):
  python sync_backup.py --pull

Backup local imediato:
  python sync_backup.py --backup
"""

import argparse
import fnmatch
import io
import json
import os
import sys
import threading
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from queue import Empty, Queue


ROOT = Path(__file__).parent
CONFIG_FILE = ROOT / "sync_config.json"
STATE_FILE = ROOT / ".sync_state.json"
CREDS_FILE = ROOT / "credentials.json"
TOKEN_FILE = ROOT / "token.json"

SCOPES = ["https://www.googleapis.com/auth/drive"]

DEFAULT_CONFIG = {
    "drive_folder_id": "1x2FrYDkQfpkioZiBdWDA9h706RaSIfKz",
    "backup_path": "D:\\backup\\kitagawa",
    "backup_interval_horas": 4,
    "pull_interval_segundos": 60,
    "debounce_segundos": 3,
    "manter_backups": 10,
    "exclude": [
        ".sync_state.json",
        "sync_config.json",
        "credentials.json",
        "token.json",
        "__pycache__",
        ".git",
        ".claude",
        "*.pyc",
        "*.pyo",
        "*.exe",
        "*.db",
        "*.db-wal",
        "*.db-shm",
        "kitagawa.key",
        "kitagawa_secrets.env",
        "python-3.12.10-amd64.exe",
        "KITAGAWA_INSTALLER*.exe",
        "KITAGAWA.lnk",
        "KITAGAWA.spec",
    ],
}


# ── Config e estado ───────────────────────────────────────────────────────────

def _carregar_config() -> dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg = json.load(f)
        for k, v in DEFAULT_CONFIG.items():
            cfg.setdefault(k, v)
        return cfg
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
    print(f"[sync] Config criada em {CONFIG_FILE} — edite se necessário.")
    return dict(DEFAULT_CONFIG)


def _carregar_estado() -> dict:
    if STATE_FILE.exists():
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _salvar_estado(estado: dict) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(estado, f, indent=2)


def _excluido(path: Path, cfg: dict) -> bool:
    for pattern in cfg["exclude"]:
        if fnmatch.fnmatch(path.name, pattern):
            return True
        for part in path.parts:
            if fnmatch.fnmatch(part, pattern):
                return True
    return False


def _arquivos_locais(cfg: dict) -> list[Path]:
    return [p for p in ROOT.rglob("*") if p.is_file() and not _excluido(p, cfg)]


def _rel(path: Path) -> str:
    return str(path.relative_to(ROOT)).replace("\\", "/")


# ── Google Drive ──────────────────────────────────────────────────────────────

def _servico_drive():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(TOKEN_FILE, "w") as f:
                f.write(creds.to_json())
        else:
            sys.exit(
                "Token inválido ou ausente.\n"
                "Execute primeiro: python sync_backup.py --setup"
            )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _get_ou_criar_pasta(service, nome: str, parent_id: str) -> str:
    nome_esc = nome.replace("'", "\\'")
    q = (
        f"name='{nome_esc}' and '{parent_id}' in parents "
        f"and mimeType='application/vnd.google-apps.folder' and trashed=false"
    )
    res = service.files().list(q=q, fields="files(id)").execute()
    if res.get("files"):
        return res["files"][0]["id"]
    meta = {
        "name": nome,
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [parent_id],
    }
    f = service.files().create(body=meta, fields="id").execute()
    return f["id"]


def _encontrar_arquivo_drive(service, nome: str, pasta_id: str) -> str | None:
    nome_esc = nome.replace("'", "\\'")
    q = (
        f"name='{nome_esc}' and '{pasta_id}' in parents "
        f"and mimeType!='application/vnd.google-apps.folder' and trashed=false"
    )
    res = service.files().list(q=q, fields="files(id)").execute()
    files = res.get("files", [])
    return files[0]["id"] if files else None


def _resolver_pasta_drive(service, rel_path: str, root_folder_id: str, cache: dict) -> str:
    """Garante subpastas no Drive para um caminho relativo. Usa cache para evitar requests repetidos."""
    if rel_path in ("", "."):
        return root_folder_id
    partes = rel_path.replace("\\", "/").split("/")
    atual_id = root_folder_id
    built = ""
    for parte in partes:
        built = f"{built}/{parte}" if built else parte
        if built not in cache:
            cache[built] = _get_ou_criar_pasta(service, parte, atual_id)
        atual_id = cache[built]
    return atual_id


def _upload_arquivo(service, local_path: Path, pasta_id: str, file_id: str | None = None) -> str:
    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(str(local_path), resumable=True)
    if file_id:
        service.files().update(fileId=file_id, media_body=media).execute()
        return file_id
    # Busca se já existe no Drive antes de criar
    existente = _encontrar_arquivo_drive(service, local_path.name, pasta_id)
    if existente:
        service.files().update(fileId=existente, media_body=media).execute()
        return existente
    meta = {"name": local_path.name, "parents": [pasta_id]}
    f = service.files().create(body=meta, media_body=media, fields="id").execute()
    return f["id"]


def _listar_drive_recursivo(service, folder_id: str, prefix: str = "") -> list[tuple[str, str, str]]:
    """Retorna [(rel_path, file_id, modifiedTime)] para todos os arquivos."""
    result = []
    page_token = None
    while True:
        resp = service.files().list(
            q=f"'{folder_id}' in parents and trashed=false",
            fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
            pageToken=page_token,
        ).execute()
        for f in resp.get("files", []):
            rel = f"{prefix}/{f['name']}" if prefix else f["name"]
            if f["mimeType"] == "application/vnd.google-apps.folder":
                result.extend(_listar_drive_recursivo(service, f["id"], rel))
            else:
                result.append((rel, f["id"], f["modifiedTime"]))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return result


# ── Comandos ──────────────────────────────────────────────────────────────────

def cmd_setup():
    if not CREDS_FILE.exists():
        print(f"""
ERRO: credentials.json não encontrado em {CREDS_FILE}

Passos para criar:
  1. Acesse https://console.cloud.google.com/
  2. Crie ou selecione um projeto
  3. APIs e Serviços → Biblioteca → "Google Drive API" → Ativar
  4. APIs e Serviços → Credenciais → Criar credenciais → ID do cliente OAuth 2.0
  5. Tipo: App para computador (Desktop app) → Criar
  6. Baixe o JSON → salve como: {CREDS_FILE}
  7. Execute novamente: python sync_backup.py --setup

Obs: credentials.json é gerado UMA vez e pode ser copiado para outros PCs.
     token.json é gerado por PC (não compartilhe — contém seu token pessoal).
""")
        sys.exit(1)

    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(str(CREDS_FILE), SCOPES)
    creds = flow.run_local_server(port=0)
    with open(TOKEN_FILE, "w") as f:
        f.write(creds.to_json())
    print(f"\n[setup] OK — token salvo em {TOKEN_FILE}")
    print("[setup] Este PC está pronto para --watch ou --pull.")


def cmd_watch(cfg: dict):
    """PC principal: monitora mudanças locais → sobe Drive + backup local periódico."""
    try:
        from watchdog.observers import Observer
        from watchdog.events import FileSystemEventHandler
    except ImportError:
        sys.exit("Instale: pip install watchdog")

    service = _servico_drive()
    estado = _carregar_estado()
    pasta_cache: dict[str, str] = {}
    upload_q: Queue[Path] = Queue()

    print(f"[watch] Raiz: {ROOT}")
    print(f"[watch] Drive folder ID: {cfg['drive_folder_id']}")
    print(f"[watch] Backup local: {cfg['backup_path']} (a cada {cfg['backup_interval_horas']}h)")
    print("[watch] Sincronização inicial...")

    _upload_todos_novos(service, cfg, estado, pasta_cache)

    class _Handler(FileSystemEventHandler):
        def _enfileirar(self, path: str):
            p = Path(path)
            if p.is_file() and not _excluido(p, cfg):
                upload_q.put(p)

        def on_modified(self, event):
            if not event.is_directory:
                self._enfileirar(event.src_path)

        def on_created(self, event):
            if not event.is_directory:
                self._enfileirar(event.src_path)

    obs = Observer()
    obs.schedule(_Handler(), str(ROOT), recursive=True)
    obs.start()
    print("[watch] Monitorando... (Ctrl+C para parar)\n")

    pending: dict[Path, float] = {}
    debounce = cfg["debounce_segundos"]
    last_backup = time.time()

    try:
        while True:
            # Drena fila
            while True:
                try:
                    p = upload_q.get_nowait()
                    pending[p] = time.time()
                except Empty:
                    break

            # Processa arquivos estáveis
            agora = time.time()
            for p in [p for p, t in pending.items() if agora - t >= debounce]:
                _upload_um(service, cfg, estado, pasta_cache, p)
                del pending[p]

            # Backup periódico
            if agora - last_backup >= cfg["backup_interval_horas"] * 3600:
                _fazer_backup_local(cfg)
                last_backup = agora

            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[watch] Parando...")
    finally:
        obs.stop()
        obs.join()


def _upload_um(service, cfg: dict, estado: dict, pasta_cache: dict, p: Path):
    r = _rel(p)
    pasta_rel = str(p.parent.relative_to(ROOT)).replace("\\", "/")
    pasta_rel = "" if pasta_rel == "." else pasta_rel
    pasta_id = _resolver_pasta_drive(service, pasta_rel, cfg["drive_folder_id"], pasta_cache)
    file_id = estado.get(r, {}).get("drive_id")
    try:
        novo_id = _upload_arquivo(service, p, pasta_id, file_id)
        estado[r] = {"drive_id": novo_id, "mtime": p.stat().st_mtime}
        _salvar_estado(estado)
        print(f"[watch] ↑ {r}")
    except Exception as e:
        print(f"[watch] ERRO {r}: {e}")


def _upload_todos_novos(service, cfg: dict, estado: dict, pasta_cache: dict):
    """Sobe arquivos inexistentes ou modificados desde último sync."""
    arquivos = _arquivos_locais(cfg)
    total = len(arquivos)
    subidos = 0
    for i, p in enumerate(arquivos, 1):
        r = _rel(p)
        mtime = p.stat().st_mtime
        info = estado.get(r, {})
        if not info.get("drive_id") or mtime > info.get("mtime", 0):
            pasta_rel = str(p.parent.relative_to(ROOT)).replace("\\", "/")
            pasta_rel = "" if pasta_rel == "." else pasta_rel
            pasta_id = _resolver_pasta_drive(service, pasta_rel, cfg["drive_folder_id"], pasta_cache)
            file_id = info.get("drive_id")
            try:
                novo_id = _upload_arquivo(service, p, pasta_id, file_id)
                estado[r] = {"drive_id": novo_id, "mtime": mtime}
                print(f"[sync] ↑ ({i}/{total}) {r}")
                subidos += 1
            except Exception as e:
                print(f"[sync] ERRO {r}: {e}")
    _salvar_estado(estado)
    if subidos == 0:
        print("[sync] Drive já atualizado.")
    else:
        print(f"[sync] {subidos} arquivo(s) subido(s).")


def cmd_pull(cfg: dict):
    """Outros PCs: baixa mudanças do Drive em loop."""
    service = _servico_drive()
    estado = _carregar_estado()
    intervalo = cfg["pull_interval_segundos"]
    print(f"[pull] Verificando Drive a cada {intervalo}s ... (Ctrl+C para parar)\n")
    while True:
        try:
            _pull_once(service, cfg, estado)
        except Exception as e:
            print(f"[pull] ERRO: {e}")
        time.sleep(intervalo)


def _pull_once(service, cfg: dict, estado: dict):
    from googleapiclient.http import MediaIoBaseDownload

    remotos = _listar_drive_recursivo(service, cfg["drive_folder_id"])
    baixados = 0

    for rel, file_id, modified_time in remotos:
        local_path = ROOT / rel.replace("/", os.sep)
        info = estado.get(rel, {})

        baixar = False
        if not local_path.exists():
            baixar = True
        else:
            drive_dt = datetime.fromisoformat(modified_time.replace("Z", "+00:00"))
            local_mtime = datetime.fromtimestamp(local_path.stat().st_mtime, tz=timezone.utc)
            if drive_dt > local_mtime:
                baixar = True

        if baixar:
            local_path.parent.mkdir(parents=True, exist_ok=True)
            req = service.files().get_media(fileId=file_id)
            buf = io.BytesIO()
            dl = MediaIoBaseDownload(buf, req)
            done = False
            while not done:
                _, done = dl.next_chunk()
            local_path.write_bytes(buf.getvalue())
            estado[rel] = {"drive_id": file_id, "mtime": local_path.stat().st_mtime}
            print(f"[pull] ↓ {rel}")
            baixados += 1

    if baixados:
        _salvar_estado(estado)
    else:
        print(f"[pull] Tudo atualizado. {datetime.now():%H:%M:%S}")


def cmd_backup(cfg: dict):
    _fazer_backup_local(cfg)


def _fazer_backup_local(cfg: dict):
    backup_dir = Path(cfg["backup_path"])
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_path = backup_dir / f"kitagawa_{ts}.zip"

    count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in _arquivos_locais(cfg):
            zf.write(p, p.relative_to(ROOT))
            count += 1

    size_mb = zip_path.stat().st_size / 1_048_576
    print(f"[backup] {zip_path.name} — {count} arquivos, {size_mb:.1f} MB")

    # Mantém apenas os N mais recentes
    zips = sorted(backup_dir.glob("kitagawa_*.zip"))
    manter = cfg.get("manter_backups", 10)
    for old in zips[:-manter]:
        old.unlink()
        print(f"[backup] Removido: {old.name}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Backup local + sync Google Drive — Kitagawa",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python sync_backup.py --setup    # Primeira vez — autoriza Google (abre browser)
  python sync_backup.py --watch    # PC principal: sobe mudanças automaticamente
  python sync_backup.py --pull     # Outros PCs: baixa atualizações automaticamente
  python sync_backup.py --backup   # Backup local imediato (zip timestampado)
""",
    )
    parser.add_argument("--setup", action="store_true", help="Configura OAuth Google (primeira vez)")
    parser.add_argument("--watch", action="store_true", help="Monitora e sobe mudanças para Drive")
    parser.add_argument("--pull", action="store_true", help="Baixa mudanças do Drive (outros PCs)")
    parser.add_argument("--backup", action="store_true", help="Backup local imediato")
    args = parser.parse_args()

    if args.setup:
        cmd_setup()
        return

    cfg = _carregar_config()

    if args.backup:
        cmd_backup(cfg)
    elif args.watch:
        cmd_watch(cfg)
    elif args.pull:
        cmd_pull(cfg)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
