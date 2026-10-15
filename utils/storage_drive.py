# -*- coding: utf-8 -*-
"""
utils/storage_drive.py — Armazenamento durável para Streamlit Cloud
====================================================================

Em produção (Streamlit Cloud), usa Google Drive via OAuth2.
Em dev (sem credenciais), cai para filesystem local — suíte de testes
continua funcionando sem alterações.

Credenciais via st.secrets (ou variáveis de ambiente como fallback):
    GOOGLE_DRIVE_CLIENT_ID      — OAuth2 client_id
    GOOGLE_DRIVE_CLIENT_SECRET  — OAuth2 client_secret
    GOOGLE_DRIVE_REFRESH_TOKEN  — refresh token permanente (não expira)
    GDRIVE_FOLDER_ID            — ID da pasta raiz no Drive

Caminho lógico (sempre com "/" como separador):
    "uploads/ASO (admissional)/joao.pdf"
    "exports/Folha de Ponto/jan2026.pdf"
    "uploads/ASO/2026/JOAO SILVA - aso_admissional.pdf"
"""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ── cache de serviço e pastas ────────────────────────────────────────────────
_local = threading.local()   # serviço Drive por thread (ver _get_service)
_HTTP_TIMEOUT = 120          # s por requisição (padrão da biblioteca: 60)
_TENTATIVAS = 3              # repetições em falha de rede / 5xx
_PARTE_UPLOAD = 5 * 1024 * 1024
_DRIVE_PASTA_URL = "https://drive.google.com/drive/folders/"
_pasta_cache: dict[str, str] = {}   # "parent_id/nome" → drive_folder_id
_lista_cache: dict[str, tuple[float, list[dict]]] = {}  # pasta → (quando, itens)
_LISTA_TTL = 120  # s — limpo ao salvar/remover


# ─────────────────────────────────────────────────────────────────────────────
# CREDENCIAIS
# ─────────────────────────────────────────────────────────────────────────────

def _obter_secrets() -> Optional[dict]:
    """Retorna dict com credenciais Drive ou None se não configuradas."""
    # 1. st.secrets (Streamlit Cloud)
    try:
        import streamlit as st
        s = st.secrets
        client_id = s.get("GOOGLE_DRIVE_CLIENT_ID")
        client_secret = s.get("GOOGLE_DRIVE_CLIENT_SECRET")
        refresh_token = s.get("GOOGLE_DRIVE_REFRESH_TOKEN")
        folder_id = s.get("GDRIVE_FOLDER_ID")
        if (isinstance(client_id, str) and client_id
                and isinstance(refresh_token, str) and refresh_token
                and isinstance(folder_id, str) and folder_id):
            return {
                "client_id": client_id,
                "client_secret": client_secret or "",
                "refresh_token": refresh_token,
                "folder_id": folder_id,
            }
    except Exception:
        pass
    # 2. variáveis de ambiente (dev / CI)
    client_id = os.environ.get("GOOGLE_DRIVE_CLIENT_ID")
    refresh_token = os.environ.get("GOOGLE_DRIVE_REFRESH_TOKEN")
    folder_id = os.environ.get("GDRIVE_FOLDER_ID")
    if client_id and refresh_token and folder_id:
        return {
            "client_id": client_id,
            "client_secret": os.environ.get("GOOGLE_DRIVE_CLIENT_SECRET", ""),
            "refresh_token": refresh_token,
            "folder_id": folder_id,
        }
    return None


def _modo_drive() -> bool:
    """True se credenciais Google Drive estão disponíveis."""
    return _obter_secrets() is not None


def _raiz_local() -> Path:
    """Raiz local do projeto (mesma lógica de uploads_paths.py)."""
    try:
        from utils.uploads_paths import _raiz_projeto
    except ImportError:
        try:
            from uploads_paths import _raiz_projeto
        except ImportError:
            return Path(os.getcwd())
    return _raiz_projeto()


# ─────────────────────────────────────────────────────────────────────────────
# SERVIÇO GOOGLE DRIVE
# ─────────────────────────────────────────────────────────────────────────────

def _obter_creds():
    """Retorna Credentials OAuth2 refreadas ou None."""
    secrets = _obter_secrets()
    if secrets is None:
        return None
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        creds = Credentials(
            token=None,
            refresh_token=secrets["refresh_token"],
            token_uri="https://oauth2.googleapis.com/token",
            client_id=secrets["client_id"],
            client_secret=secrets["client_secret"],
            scopes=["https://www.googleapis.com/auth/drive"],
        )
        creds.refresh(Request())
        return creds
    except Exception as exc:
        logger.error("storage_drive: credenciais inválidas: %s", exc)
        return None


def _get_service():
    """Serviço Drive da thread atual (lazy) ou None.

    Um por thread: a conexão httplib2 não aguenta duas threads ao mesmo tempo
    (sessões do Streamlit, backup automático) — as requisições se atropelam e
    estouram o tempo ("The read operation timed out").
    """
    servico = getattr(_local, "servico", None)
    if servico is not None:
        return servico
    creds = _obter_creds()
    if creds is None:
        return None
    try:
        import httplib2
        from google_auth_httplib2 import AuthorizedHttp
        from googleapiclient.discovery import build
        http = httplib2.Http(timeout=_HTTP_TIMEOUT)
        http.redirect_codes = http.redirect_codes - {308}  # 308 = upload em partes (como build_http)
        _local.servico = build("drive", "v3", http=AuthorizedHttp(creds, http=http),
                               cache_discovery=False)
        return _local.servico
    except Exception as exc:
        logger.error("storage_drive: falha ao criar serviço Drive: %s", exc)
        return None


# ─────────────────────────────────────────────────────────────────────────────
# NAVEGAÇÃO DE PASTAS NO DRIVE
# ─────────────────────────────────────────────────────────────────────────────

def _obter_ou_criar_pasta(service, nome: str, parent_id: str) -> str:
    """ID da subpasta `nome` dentro de `parent_id`, criando se necessário."""
    cache_key = f"{parent_id}/{nome}"
    if cache_key in _pasta_cache:
        return _pasta_cache[cache_key]
    nome_esc = nome.replace("'", "\\'")
    q = (
        f"name='{nome_esc}' and '{parent_id}' in parents "
        "and mimeType='application/vnd.google-apps.folder' and trashed=false"
    )
    resp = service.files().list(q=q, fields="files(id)", pageSize=1).execute(num_retries=_TENTATIVAS)
    files = resp.get("files", [])
    if files:
        fid = files[0]["id"]
    else:
        meta = {
            "name": nome,
            "mimeType": "application/vnd.google-apps.folder",
            "parents": [parent_id],
        }
        fid = service.files().create(body=meta, fields="id").execute(num_retries=_TENTATIVAS)["id"]
    _pasta_cache[cache_key] = fid
    return fid


def _navegar_pastas(service, partes_pasta: list[str], root_id: str) -> str:
    """Navega a hierarquia de pastas (criando se necessário) e retorna ID final."""
    parent_id = root_id
    for parte in partes_pasta:
        parent_id = _obter_ou_criar_pasta(service, parte, parent_id)
    return parent_id


def _buscar_arquivo(service, nome: str, parent_id: str) -> Optional[str]:
    """Drive fileId de `nome` em `parent_id`, ou None se não encontrado."""
    nome_esc = nome.replace("'", "\\'")
    q = f"name='{nome_esc}' and '{parent_id}' in parents and trashed=false"
    resp = service.files().list(q=q, fields="files(id)", pageSize=1).execute(num_retries=_TENTATIVAS)
    files = resp.get("files", [])
    return files[0]["id"] if files else None


def _parsear_caminho(caminho_logico: str) -> tuple[list[str], str]:
    """Retorna (lista_de_pastas, nome_arquivo) a partir do caminho lógico."""
    partes = caminho_logico.replace("\\", "/").strip("/").split("/")
    return partes[:-1], partes[-1]


# ─────────────────────────────────────────────────────────────────────────────
# API PÚBLICA
# ─────────────────────────────────────────────────────────────────────────────

def salvar(caminho_logico: str, dados: bytes) -> bool:
    """
    Salva `dados` no caminho lógico (Drive em produção, local em dev).

    Args:
        caminho_logico: e.g. "uploads/ASO (admissional)/joao.pdf"
        dados: bytes do arquivo

    Returns:
        True se salvo com sucesso.
    """
    if _modo_drive():
        return _salvar_drive(caminho_logico, dados)
    return _salvar_local(caminho_logico, dados)


def ler(caminho_logico: str) -> Optional[bytes]:
    """
    Lê arquivo do caminho lógico (Drive em produção, local em dev).

    Returns:
        Bytes do arquivo ou None se não encontrado.
    """
    if _modo_drive():
        return _ler_drive(caminho_logico)
    return _ler_local(caminho_logico)


def listar(prefixo: str = "") -> list[dict]:
    """
    Lista arquivos com o prefixo dado.

    Returns:
        Lista de dicts: {nome, caminho_logico, tamanho, fonte ('drive'|'local')}
    """
    if _modo_drive():
        return _listar_drive(prefixo)
    return _listar_local(prefixo)


def existe(caminho_logico: str) -> bool:
    """True se o arquivo existe."""
    if _modo_drive():
        return _existe_drive(caminho_logico)
    return _existe_local(caminho_logico)


def remover(caminho_logico: str) -> bool:
    """Remove o arquivo. Retorna True se bem-sucedido (incluindo inexistente)."""
    if _modo_drive():
        return _remover_drive(caminho_logico)
    return _remover_local(caminho_logico)


def garantir_pasta_funcionario_drive(nome_sanitizado: str) -> Optional[str]:
    """Compatibilidade: não há pasta por funcionário — devolve o id de uploads/
    no Drive (criando se faltar). None se o Drive estiver indisponível."""
    service = _get_service()
    if service is None:
        return None
    try:
        return _navegar_pastas(service, ["uploads"], _obter_secrets()["folder_id"])
    except Exception as exc:
        logger.error("storage_drive: garantir uploads/: %s", exc)
        return None


def url_pasta(caminho_logico: str = "") -> Optional[str]:
    """Link da pasta `caminho_logico` (ex.: "uploads/AMBIENTAL") dentro da pasta
    configurada em GDRIVE_FOLDER_ID; vazio = a própria pasta configurada.
    Cria as subpastas que faltarem. None se o Drive não estiver configurado."""
    secrets = _obter_secrets()
    if secrets is None:
        return None
    partes = [p for p in caminho_logico.replace("\\", "/").split("/") if p]
    if not partes:
        return _DRIVE_PASTA_URL + secrets["folder_id"]
    service = _get_service()
    if service is None:
        return None
    try:
        return _DRIVE_PASTA_URL + _navegar_pastas(service, partes, secrets["folder_id"])
    except Exception as exc:
        logger.error("storage_drive: url_pasta %s: %s", caminho_logico, exc)
        return None


def url_pasta_local(caminho_local: Path) -> Optional[str]:
    """Link no Drive da pasta local equivalente (mesmo caminho relativo do sync)."""
    try:
        rel = str(Path(caminho_local).relative_to(_raiz_local())).replace(os.sep, "/")
    except ValueError:
        rel = ""
    return url_pasta(rel)


def url_pasta_funcionario_drive(nome_sanitizado: str) -> Optional[str]:
    """Busca do Drive pelos arquivos do funcionário ('<NOME> - …' nas pastas de tipo).
    None se o Drive não estiver configurado."""
    if not _modo_drive():
        return None
    from urllib.parse import quote
    return "https://drive.google.com/drive/search?q=" + quote(f'"{nome_sanitizado} - "')


def upload_documento_funcionario(
    nome_sanitizado: str,
    tipo_doc: str,
    nome_arquivo: str,
    dados: bytes,
    mime: str = "application/octet-stream",
) -> bool:
    """Envia ao Drive em uploads/<TIPO>/<ANO>/<NOME> - <arquivo> (mesmo caminho
    que o salvamento em disco usa: o arquivo não duplica).
    No-op (True) se o Drive não estiver configurado."""
    if not _modo_drive():
        return True
    try:
        try:
            from utils import uploads_manager as _um
        except ImportError:
            import uploads_manager as _um
        destino = _um.caminho_documento(_um._categoria(tipo_doc), nome_arquivo, nome_sanitizado)
        rel = str(destino.relative_to(_um._raiz_projeto())).replace(os.sep, "/")
        return _salvar_drive(rel, dados)
    except Exception as exc:
        logger.error("storage_drive: upload_documento_funcionario: %s", exc)
        return False


_PASTA_MIME = "application/vnd.google-apps.folder"


def _pastas_de_uploads(service, root_id: str) -> dict[str, str]:
    """{folder_id: 'uploads/<TIPO>/…'} de todas as pastas dentro de uploads/."""
    uploads_id = _navegar_pastas(service, ["uploads"], root_id)
    mapa, fila = {uploads_id: "uploads"}, [uploads_id]
    while fila:
        pai = fila.pop()
        token = None
        while True:
            resp = service.files().list(
                q=f"'{pai}' in parents and mimeType='{_PASTA_MIME}' and trashed=false",
                fields="nextPageToken, files(id, name)", pageSize=1000, pageToken=token,
            ).execute(num_retries=_TENTATIVAS)
            for f in resp.get("files", []):
                mapa[f["id"]] = f"{mapa[pai]}/{f['name']}"
                fila.append(f["id"])
            token = resp.get("nextPageToken")
            if not token:
                break
    return mapa


def listar_documentos_funcionario(prefixo: str) -> list[dict]:
    """Arquivos '<NOME> - …' em uploads/ no Drive. [] sem Drive configurado.

    Cada item: nome, pasta (tipo), ano, caminho_logico, caminho=None, tamanho_kb,
    extensao, modificado (timestamp), data_mod, funcionario.
    """
    if not _modo_drive():
        return []
    service = _get_service()
    if service is None:
        return []
    pastas = _pastas_de_uploads(service, _obter_secrets()["folder_id"])
    termo = prefixo.split(" - ")[0].replace("\\", "\\\\").replace("'", "\\'")
    itens, token = [], None
    while True:
        resp = service.files().list(
            q=f"name contains '{termo}' and mimeType!='{_PASTA_MIME}' and trashed=false",
            fields="nextPageToken, files(id, name, parents, size, modifiedTime)",
            pageSize=1000, pageToken=token,
        ).execute(num_retries=_TENTATIVAS)
        for f in resp.get("files", []):
            pai = (f.get("parents") or [None])[0]
            if pai not in pastas or not f["name"].startswith(prefixo):
                continue
            itens.append(_item_drive(f, pastas[pai]))
        token = resp.get("nextPageToken")
        if not token:
            break
    return itens


def _item_drive(f: dict, pasta_rel: str) -> dict:
    """Item no formato de uploads_manager._item_arquivo para um arquivo do Drive
    (caminho=None: baixar por caminho_logico com ler())."""
    from datetime import datetime
    partes = pasta_rel.split("/")
    mod = datetime.fromisoformat(f["modifiedTime"].replace("Z", "+00:00")).astimezone()
    return {
        "nome":           f["name"],
        "pasta":          partes[1] if len(partes) > 1 else "",
        "ano":            partes[-1] if partes[-1].isdigit() else "",
        "funcionario":    f["name"].split(" - ", 1)[0] if " - " in f["name"] else "",
        "caminho":        None,
        "caminho_logico": f"{pasta_rel}/{f['name']}",
        "tamanho_kb":     round(int(f.get("size") or 0) / 1024, 1),
        "extensao":       Path(f["name"]).suffix.lower(),
        "modificado":     mod.timestamp(),
        "data_mod":       mod.strftime("%d/%m/%Y %H:%M"),
    }


def listar_documentos_pasta(pasta: str) -> list[dict]:
    """Arquivos da pasta `pasta` do Drive (ex.: "uploads/ASO") e das subpastas (anos),
    no formato de listar_documentos_funcionario. [] sem Drive configurado.
    Guarda o resultado por 2 min (cada listagem são várias idas à rede)."""
    if not _modo_drive():
        return []
    import time
    pasta = pasta.replace("\\", "/").strip("/")
    guardado = _lista_cache.get(pasta)
    if guardado and time.monotonic() - guardado[0] < _LISTA_TTL:
        return guardado[1]
    service = _get_service()
    if service is None:
        return []
    raiz_id = _navegar_pastas(service, pasta.split("/"), _obter_secrets()["folder_id"])
    itens, fila = [], [(raiz_id, pasta)]
    while fila:
        pai, rel = fila.pop()
        token = None
        while True:
            resp = service.files().list(
                q=f"'{pai}' in parents and trashed=false",
                fields="nextPageToken, files(id, name, mimeType, size, modifiedTime)",
                pageSize=1000, pageToken=token,
            ).execute(num_retries=_TENTATIVAS)
            for f in resp.get("files", []):
                if f["mimeType"] == _PASTA_MIME:
                    fila.append((f["id"], f"{rel}/{f['name']}"))
                else:
                    itens.append(_item_drive(f, rel))
            token = resp.get("nextPageToken")
            if not token:
                break
    _lista_cache[pasta] = (time.monotonic(), itens)
    return itens


def sync_se_disponivel(caminho_local: Path, conteudo: bytes, raiz: Optional[Path] = None) -> None:
    """
    Sincroniza um arquivo já escrito localmente para o Drive.

    Usado pelos save helpers de uploads_manager e ambiental para garantir
    durabilidade imediata no Streamlit Cloud. No-op se Drive não configurado.
    Falha silenciosa — nunca interrompe o fluxo de upload.
    """
    if not _modo_drive():
        return
    try:
        _raiz = raiz if raiz is not None else _raiz_local()
        rel = str(caminho_local.relative_to(_raiz)).replace(os.sep, "/")
        _salvar_drive(rel, conteudo)
    except Exception as exc:
        logger.warning("storage_drive: sync: %s", exc)


# ─────────────────────────────────────────────────────────────────────────────
# IMPLEMENTAÇÃO LOCAL (fallback dev / testes)
# ─────────────────────────────────────────────────────────────────────────────

def _salvar_local(caminho_logico: str, dados: bytes) -> bool:
    dest = _raiz_local() / Path(caminho_logico)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(dados)
        return True
    except Exception as exc:
        logger.error("storage_drive: escrita local: %s", exc)
        return False


def _ler_local(caminho_logico: str) -> Optional[bytes]:
    dest = _raiz_local() / Path(caminho_logico)
    if not dest.exists():
        return None
    try:
        return dest.read_bytes()
    except Exception as exc:
        logger.error("storage_drive: leitura local: %s", exc)
        return None


def _listar_local(prefixo: str = "") -> list[dict]:
    raiz = _raiz_local()
    base = raiz / prefixo if prefixo else raiz
    resultado: list[dict] = []
    if not base.exists():
        return resultado
    for p in sorted(base.rglob("*")):
        if p.is_file() and not p.name.startswith("."):
            try:
                rel = str(p.relative_to(raiz)).replace(os.sep, "/")
                resultado.append({
                    "nome": p.name,
                    "caminho_logico": rel,
                    "tamanho": p.stat().st_size,
                    "fonte": "local",
                })
            except Exception:
                pass
    return resultado


def _existe_local(caminho_logico: str) -> bool:
    return (_raiz_local() / Path(caminho_logico)).is_file()


def _remover_local(caminho_logico: str) -> bool:
    dest = _raiz_local() / Path(caminho_logico)
    try:
        if dest.exists():
            dest.unlink()
        return True
    except Exception as exc:
        logger.error("storage_drive: remoção local: %s", exc)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# IMPLEMENTAÇÃO GOOGLE DRIVE
# ─────────────────────────────────────────────────────────────────────────────

def _salvar_drive(caminho_logico: str, dados: bytes) -> bool:
    service = _get_service()
    if service is None:
        logger.warning("storage_drive: Drive indisponível; salvando localmente")
        return _salvar_local(caminho_logico, dados)
    try:
        secrets = _obter_secrets()
        root_id = secrets["folder_id"]
        pastas, nome_arquivo = _parsear_caminho(caminho_logico)
        parent_id = _navegar_pastas(service, pastas, root_id)

        from googleapiclient.http import MediaInMemoryUpload
        # Upload simples aceita até 5 MB; acima disso precisa ser resumable
        media = MediaInMemoryUpload(dados, chunksize=_PARTE_UPLOAD,
                                    resumable=len(dados) > _PARTE_UPLOAD)

        fid = _buscar_arquivo(service, nome_arquivo, parent_id)
        if fid:
            service.files().update(fileId=fid, media_body=media).execute(num_retries=_TENTATIVAS)
        else:
            meta = {"name": nome_arquivo, "parents": [parent_id]}
            service.files().create(body=meta, media_body=media).execute(num_retries=_TENTATIVAS)
        _lista_cache.clear()
        return True
    except Exception as exc:
        logger.error("storage_drive: upload Drive falhou: %s", exc)
        return False


def _ler_drive(caminho_logico: str) -> Optional[bytes]:
    service = _get_service()
    if service is None:
        return _ler_local(caminho_logico)
    try:
        import io
        from googleapiclient.http import MediaIoBaseDownload
        secrets = _obter_secrets()
        root_id = secrets["folder_id"]
        pastas, nome_arquivo = _parsear_caminho(caminho_logico)
        parent_id = _navegar_pastas(service, pastas, root_id)
        fid = _buscar_arquivo(service, nome_arquivo, parent_id)
        if fid is None:
            return None
        buf = io.BytesIO()
        req = service.files().get_media(fileId=fid)
        dl = MediaIoBaseDownload(buf, req)
        done = False
        while not done:
            _, done = dl.next_chunk(num_retries=_TENTATIVAS)
        return buf.getvalue()
    except Exception as exc:
        logger.error("storage_drive: download Drive: %s", exc)
        return None


def _listar_drive(prefixo: str = "") -> list[dict]:
    service = _get_service()
    if service is None:
        return _listar_local(prefixo)
    try:
        secrets = _obter_secrets()
        root_id = secrets["folder_id"]
        if prefixo:
            partes = prefixo.replace("\\", "/").strip("/").split("/")
            parent_id = _navegar_pastas(service, partes, root_id)
        else:
            parent_id = root_id
        return _listar_drive_recursivo(service, parent_id, prefixo.strip("/"))
    except Exception as exc:
        logger.error("storage_drive: listar Drive: %s", exc)
        return []


def _listar_drive_recursivo(service, folder_id: str, caminho_base: str) -> list[dict]:
    resultado: list[dict] = []
    page_token = None
    while True:
        params: dict = {
            "q": f"'{folder_id}' in parents and trashed=false",
            "fields": "nextPageToken, files(id, name, size, mimeType)",
            "pageSize": 100,
        }
        if page_token:
            params["pageToken"] = page_token
        resp = service.files().list(**params).execute(num_retries=_TENTATIVAS)
        for f in resp.get("files", []):
            path = f"{caminho_base}/{f['name']}".lstrip("/")
            if f["mimeType"] == "application/vnd.google-apps.folder":
                resultado.extend(_listar_drive_recursivo(service, f["id"], path))
            else:
                resultado.append({
                    "nome": f["name"],
                    "caminho_logico": path,
                    "tamanho": int(f.get("size", 0)),
                    "fonte": "drive",
                })
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return resultado


def _existe_drive(caminho_logico: str) -> bool:
    service = _get_service()
    if service is None:
        return _existe_local(caminho_logico)
    try:
        secrets = _obter_secrets()
        root_id = secrets["folder_id"]
        pastas, nome_arquivo = _parsear_caminho(caminho_logico)
        parent_id = _navegar_pastas(service, pastas, root_id)
        return _buscar_arquivo(service, nome_arquivo, parent_id) is not None
    except Exception:
        return False


def _remover_drive(caminho_logico: str) -> bool:
    service = _get_service()
    if service is None:
        return _remover_local(caminho_logico)
    try:
        secrets = _obter_secrets()
        root_id = secrets["folder_id"]
        pastas, nome_arquivo = _parsear_caminho(caminho_logico)
        parent_id = _navegar_pastas(service, pastas, root_id)
        fid = _buscar_arquivo(service, nome_arquivo, parent_id)
        if fid:
            service.files().delete(fileId=fid).execute()
            _lista_cache.clear()
        return True
    except Exception as exc:
        logger.error("storage_drive: remover Drive: %s", exc)
        return False
