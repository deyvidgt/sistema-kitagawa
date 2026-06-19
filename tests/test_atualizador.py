# -*- coding: utf-8 -*-
"""Testes do atualizador de código via Drive — Sistema Kitagawa."""
from __future__ import annotations

import json
from pathlib import Path

try:
    from utils import atualizador as A
except ImportError:
    import atualizador as A  # type: ignore


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def _montar_raiz(tmp: Path, versao: str = "2026.6") -> Path:
    raiz = tmp / "programa"
    raiz.mkdir()
    (raiz / "VERSION").write_text(versao + "\n", encoding="utf-8")
    (raiz / "app.py").write_text("print('v1')\n", encoding="utf-8")
    (raiz / "utils").mkdir()
    (raiz / "utils" / "calc.py").write_text("X = 1\n", encoding="utf-8")
    return raiz


def _publicar_no_drive(tmp: Path, arquivos: dict[str, str], versao: str) -> Path:
    """Cria <drive>/programa/<arquivos> + manifest.json com hashes reais."""
    drive = tmp / "drive"
    prog = drive / A.SUBPASTA_PROGRAMA
    prog.mkdir(parents=True)
    manifest_arqs: dict[str, str] = {}
    for rel, conteudo in arquivos.items():
        dest = prog / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(conteudo, encoding="utf-8")
        manifest_arqs[rel] = A._sha256(dest)
    (prog / A.ARQUIVO_MANIFEST).write_text(
        json.dumps({"versao": versao, "gerado_em": "now", "arquivos": manifest_arqs}),
        encoding="utf-8",
    )
    return drive


# ─────────────────────────────────────────────────────────────────────────────
# TESTES
# ─────────────────────────────────────────────────────────────────────────────
def test_sem_drive_nao_quebra(tmp_path):
    raiz = _montar_raiz(tmp_path)
    res = A.atualizar_se_necessario(raiz=raiz, pasta_drive=tmp_path / "inexistente")
    assert res["status"] in ("sem_drive", "sem_manifest")
    assert res["atualizados"] == []


def test_aplica_arquivo_alterado(tmp_path):
    raiz = _montar_raiz(tmp_path, "2026.6")
    drive = _publicar_no_drive(
        tmp_path,
        {"app.py": "print('v2')\n", "utils/calc.py": "X = 1\n"},  # só app.py mudou
        versao="2026.7",
    )
    res = A.atualizar_se_necessario(raiz=raiz, pasta_drive=drive)
    assert res["status"] == "atualizado"
    assert res["atualizados"] == ["app.py"]
    assert (raiz / "app.py").read_text(encoding="utf-8") == "print('v2')\n"
    # VERSION local atualizado
    assert (raiz / "VERSION").read_text(encoding="utf-8").strip() == "2026.7"
    # backup do antigo foi criado
    backups = list((raiz / "backups" / "pre_update").rglob("app.py"))
    assert backups and backups[0].read_text(encoding="utf-8") == "print('v1')\n"


def test_em_dia_nao_altera(tmp_path):
    raiz = _montar_raiz(tmp_path, "2026.6")
    drive = _publicar_no_drive(
        tmp_path,
        {"app.py": "print('v1')\n", "utils/calc.py": "X = 1\n"},  # iguais ao local
        versao="2026.6",
    )
    res = A.atualizar_se_necessario(raiz=raiz, pasta_drive=drive)
    assert res["status"] == "em_dia"
    assert res["atualizados"] == []


def test_hash_divergente_aborta(tmp_path):
    raiz = _montar_raiz(tmp_path, "2026.6")
    drive = _publicar_no_drive(tmp_path, {"app.py": "print('v2')\n"}, versao="2026.7")
    # Sabota: troca o conteúdo no Drive SEM regravar o manifesto → hash não bate
    (drive / A.SUBPASTA_PROGRAMA / "app.py").write_text("print('CORROMPIDO')\n", encoding="utf-8")
    res = A.atualizar_se_necessario(raiz=raiz, pasta_drive=drive)
    assert res["status"] == "erro"
    # nada foi alterado no local
    assert (raiz / "app.py").read_text(encoding="utf-8") == "print('v1')\n"
    assert (raiz / "VERSION").read_text(encoding="utf-8").strip() == "2026.6"


def test_denylist_ignora_banco(tmp_path):
    raiz = _montar_raiz(tmp_path)
    (raiz / "ponto_funcionarios.db").write_text("LOCAL", encoding="utf-8")
    drive = _publicar_no_drive(
        tmp_path,
        {"ponto_funcionarios.db": "REMOTO", "app.py": "print('v2')\n"},
        versao="2026.7",
    )
    res = A.atualizar_se_necessario(raiz=raiz, pasta_drive=drive)
    # app.py atualiza; o banco NUNCA é tocado
    assert "app.py" in res["atualizados"]
    assert "ponto_funcionarios.db" not in res["atualizados"]
    assert (raiz / "ponto_funcionarios.db").read_text(encoding="utf-8") == "LOCAL"


def test_path_traversal_ignorado(tmp_path):
    raiz = _montar_raiz(tmp_path)
    drive = _publicar_no_drive(tmp_path, {"app.py": "print('v2')\n"}, versao="2026.7")
    # injeta entrada maliciosa direto no manifesto
    mpath = drive / A.SUBPASTA_PROGRAMA / A.ARQUIVO_MANIFEST
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    manifest["arquivos"]["../evil.py"] = "deadbeef"
    mpath.write_text(json.dumps(manifest), encoding="utf-8")
    res = A.atualizar_se_necessario(raiz=raiz, pasta_drive=drive)
    assert "../evil.py" not in res.get("atualizados", [])
    assert not (raiz.parent / "evil.py").exists()


def test_permitido_regras():
    assert A._permitido("utils/db.py")
    assert A._permitido("Funcionários.md")
    assert not A._permitido("ponto_funcionarios.db")
    assert not A._permitido("kitagawa.key")
    assert not A._permitido("launcher.cfg")
    assert not A._permitido("backups/x.py")
    assert not A._permitido("../escapa.py")
    assert not A._permitido("C:/abs.py")
    assert not A._permitido("dados.csv")  # fora da allowlist
