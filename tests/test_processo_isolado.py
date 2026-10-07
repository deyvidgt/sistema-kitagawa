# -*- coding: utf-8 -*-
"""utils/processo_isolado.py — tarefas de banco num processo separado (GIL do libsql)."""
from utils import processo_isolado as PI


def test_env_leva_credenciais_turso_e_drive(monkeypatch):
    import utils.db_core as dbc
    import utils.storage_drive as sd
    monkeypatch.setattr(dbc, "_obter_credenciais_turso", lambda: ("libsql://x.turso.io", "tok"))
    monkeypatch.setattr(sd, "_obter_secrets", lambda: {
        "client_id": "cid", "client_secret": "cs", "refresh_token": "rt", "folder_id": "fid"})
    env = PI._env_com_credenciais()
    assert env["TURSO_DATABASE_URL"] == "libsql://x.turso.io"
    assert env["TURSO_AUTH_TOKEN"] == "tok"
    assert env["GDRIVE_FOLDER_ID"] == "fid" and env["GOOGLE_DRIVE_REFRESH_TOKEN"] == "rt"


def test_env_sem_credenciais_nao_inventa(monkeypatch):
    import utils.db_core as dbc
    import utils.storage_drive as sd
    monkeypatch.delenv("TURSO_DATABASE_URL", raising=False)
    monkeypatch.setattr(dbc, "_obter_credenciais_turso", lambda: (None, None))
    monkeypatch.setattr(sd, "_obter_secrets", lambda: None)
    assert "TURSO_DATABASE_URL" not in PI._env_com_credenciais()


def test_roda_funcao_em_outro_processo():
    assert PI.rodar_isolado("utils.backup_turso", "turso_ativo", timeout=120) == 0
    assert PI.rodar_isolado("utils.backup_turso", "nao_existe", timeout=120) != 0
