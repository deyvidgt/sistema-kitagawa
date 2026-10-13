# -*- coding: utf-8 -*-
"""
tests/test_publicar_update.py
==============================
Testes para publicar_update.py

Cobre:
  • _sha256 produz hash correto
  • _esta_na_allowlist: .py/.md/.json incluídos, outros excluídos
  • _excluido: arquivo bloqueado por nome exato
  • _excluido: arquivo bloqueado por diretório pai
  • _coletar_arquivos: exclui .db, secrets, dirs voláteis
  • publicar(): manifest com versão, gerado_em, arquivos
  • publicar(): SHA-256 no manifest confere com arquivo
  • publicar(): copia apenas arquivos alterados
  • publicar(): manifest.json copiado para pasta Drive
  • publicar(): arquivo sem alteração não é copiado de novo
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Importação com fallback
# ─────────────────────────────────────────────────────────────────────────────

try:
    from publicar_update import (
        _sha256,
        _esta_na_allowlist,
        _excluido,
        _coletar_arquivos,
        publicar,
        BLOCKLIST_ARQUIVOS,
        BLOCKLIST_DIRS,
    )
except ImportError:
    from utils.publicar_update import (  # type: ignore
        _sha256,
        _esta_na_allowlist,
        _excluido,
        _coletar_arquivos,
        publicar,
        BLOCKLIST_ARQUIVOS,
        BLOCKLIST_DIRS,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def projeto(tmp_path: Path) -> Path:
    """Estrutura mínima de projeto para testes de publicar."""
    (tmp_path / "VERSION").write_text("2026.7\n", encoding="utf-8")
    (tmp_path / "app.py").write_bytes(b"# app principal")
    (tmp_path / "config.py").write_bytes(b"# config")
    (tmp_path / "README.md").write_bytes(b"# readme")
    (tmp_path / "tabelas_legais.json").write_bytes(b'{"test": 1}')
    # Arquivos que NÃO devem ir
    (tmp_path / "ponto_funcionarios.db").write_bytes(b"SQLite data")
    (tmp_path / "kitagawa.key").write_bytes(b"secret key")
    (tmp_path / "kitagawa_secrets.env").write_bytes(b"SECRET=x")
    (tmp_path / "launcher.cfg").write_bytes(b'{"pasta_drive": ""}')
    # Diretórios bloqueados
    (tmp_path / "backups").mkdir()
    (tmp_path / "backups" / "backup.zip").write_bytes(b"zipdata")
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "kitagawa.log").write_bytes(b"log line")
    # Subdir legítimo
    (tmp_path / "utils").mkdir()
    (tmp_path / "utils" / "db.py").write_bytes(b"# db util")
    return tmp_path


@pytest.fixture
def drive(tmp_path_factory) -> Path:
    # Usa diretório separado para evitar que _coletar_arquivos
    # encontre os arquivos copiados pelo publicar() dentro do raiz do projeto.
    d = tmp_path_factory.mktemp("drive") / "kitagawa"
    d.mkdir()
    return d


# ─────────────────────────────────────────────────────────────────────────────
# _sha256
# ─────────────────────────────────────────────────────────────────────────────

def test_sha256_correto(tmp_path: Path):
    arq = tmp_path / "f.py"
    conteudo = b"print('kitagawa')"
    arq.write_bytes(conteudo)
    esperado = hashlib.sha256(conteudo).hexdigest()
    assert _sha256(arq) == esperado


def test_sha256_vazio(tmp_path: Path):
    arq = tmp_path / "vazio.py"
    arq.write_bytes(b"")
    assert len(_sha256(arq)) == 64  # hexdigest SHA-256 tem sempre 64 chars


# ─────────────────────────────────────────────────────────────────────────────
# _esta_na_allowlist
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nome,esperado", [
    ("app.py",              True),
    ("config.py",           True),
    ("README.md",           True),
    ("CHANGELOG.md",        True),
    ("tabelas_legais.json", True),
    ("config.json",         True),
    ("ponto_funcionarios.db", False),
    ("logo.png",            False),
    ("KITAGAWA.exe",        False),
    ("logo.ico",            False),
    ("requirements.txt",    False),
])
def test_allowlist(nome: str, esperado: bool):
    assert _esta_na_allowlist(Path(nome)) is esperado


# ─────────────────────────────────────────────────────────────────────────────
# _excluido
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("rel", [
    "kitagawa.key",
    "kitagawa_secrets.env",
    "secrets.toml",
    "launcher.cfg",
    "sync_config.json",
    "credentials.json",
    "token.json",
    "ponto_funcionarios.db",
    "publicar_update.py",
    "manifest.json",
])
def test_excluido_blocklist_arquivos(rel: str):
    assert _excluido(Path(rel)) is True


@pytest.mark.parametrize("rel", [
    "backups/backup.zip",
    "logs/kitagawa.log",
    "uploads/doc.pdf",
    "exports/relatorio.pdf",
    "temp/work.py",
    "__pycache__/mod.cpython-312.pyc",
    ".git/config",
    ".claude/settings.json",
    "venv/Lib/site.py",
    "_internal/python.exe",
])
def test_excluido_por_dir(rel: str):
    assert _excluido(Path(rel)) is True


@pytest.mark.parametrize("rel", [
    "app.py",
    "config.py",
    "utils/db.py",
    "abas/home_v2.py",
    "README.md",
    "tabelas_legais.json",
])
def test_nao_excluido(rel: str):
    assert _excluido(Path(rel)) is False


# ─────────────────────────────────────────────────────────────────────────────
# _coletar_arquivos
# ─────────────────────────────────────────────────────────────────────────────

def test_coletar_inclui_py_md_json(projeto: Path):
    arquivos = _coletar_arquivos(projeto)
    nomes = {a.name for a in arquivos}
    assert "app.py" in nomes
    assert "config.py" in nomes
    assert "README.md" in nomes
    assert "tabelas_legais.json" in nomes
    assert "db.py" in nomes  # em utils/


def test_coletar_exclui_db(projeto: Path):
    arquivos = _coletar_arquivos(projeto)
    nomes = {a.name for a in arquivos}
    assert "ponto_funcionarios.db" not in nomes


def test_coletar_exclui_secrets(projeto: Path):
    arquivos = _coletar_arquivos(projeto)
    nomes = {a.name for a in arquivos}
    assert "kitagawa.key" not in nomes
    assert "kitagawa_secrets.env" not in nomes
    assert "launcher.cfg" not in nomes


def test_coletar_exclui_backups_e_logs(projeto: Path):
    arquivos = _coletar_arquivos(projeto)
    for arq in arquivos:
        partes = arq.relative_to(projeto).parts
        assert "backups" not in partes
        assert "logs" not in partes


# ─────────────────────────────────────────────────────────────────────────────
# publicar()
# ─────────────────────────────────────────────────────────────────────────────

def test_publicar_gera_manifest(projeto: Path, drive: Path):
    publicar(projeto, drive, verbose=False)
    manifest_path = drive / "programa" / "manifest.json"
    assert manifest_path.exists()
    with open(manifest_path, encoding="utf-8") as f:
        mf = json.load(f)
    assert "versao" in mf
    assert "gerado_em" in mf
    assert "arquivos" in mf
    assert mf["versao"] == "2026.7"


def test_publicar_sha_confere(projeto: Path, drive: Path):
    publicar(projeto, drive, verbose=False)
    with open(drive / "programa" / "manifest.json", encoding="utf-8") as f:
        mf = json.load(f)
    # Verifica SHA para app.py
    sha_no_manifest = mf["arquivos"]["app.py"]
    sha_real = _sha256(projeto / "app.py")
    assert sha_no_manifest == sha_real


def test_publicar_copia_arquivos_para_drive(projeto: Path, drive: Path):
    publicar(projeto, drive, verbose=False)
    assert (drive / "programa" / "app.py").exists()
    assert (drive / "programa" / "README.md").exists()
    assert (drive / "programa" / "utils" / "db.py").exists()


def test_publicar_nao_copia_excluidos(projeto: Path, drive: Path):
    publicar(projeto, drive, verbose=False)
    assert not (drive / "programa" / "ponto_funcionarios.db").exists()
    assert not (drive / "programa" / "kitagawa.key").exists()
    assert not (drive / "programa" / "launcher.cfg").exists()


def test_publicar_retorno(projeto: Path, drive: Path):
    res = publicar(projeto, drive, verbose=False)
    assert "versao" in res
    assert "publicados" in res
    assert "sem_alteracao" in res
    assert "total" in res
    assert res["versao"] == "2026.7"
    assert res["total"] > 0


def test_publicar_segunda_vez_sem_alteracao(projeto: Path, drive: Path):
    publicar(projeto, drive, verbose=False)
    res2 = publicar(projeto, drive, verbose=False)
    # Na segunda publicação, nada mudou → publicados = 0
    assert res2["publicados"] == 0
    assert res2["sem_alteracao"] == res2["total"]


def test_publicar_detecta_arquivo_modificado(projeto: Path, drive: Path):
    publicar(projeto, drive, verbose=False)
    # Modifica app.py
    (projeto / "app.py").write_bytes(b"# versao modificada")
    res2 = publicar(projeto, drive, verbose=False)
    assert res2["publicados"] == 1
    # Conteúdo atualizado no Drive
    assert (drive / "programa" / "app.py").read_bytes() == b"# versao modificada"


def test_publicar_sem_version_levanta_erro(tmp_path: Path, drive: Path):
    # Projeto sem arquivo VERSION
    (tmp_path / "app.py").write_bytes(b"# app")
    with pytest.raises(FileNotFoundError):
        publicar(tmp_path, drive, verbose=False)
