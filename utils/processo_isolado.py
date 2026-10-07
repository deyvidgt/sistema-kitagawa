# -*- coding: utf-8 -*-
"""
utils/processo_isolado.py — roda tarefas pesadas de banco num PROCESSO separado.

Por que existe
--------------
O driver do Turso (`libsql`) segura o GIL do Python durante cada consulta —
inclusive enquanto espera a resposta da rede. Com ele, uma tarefa de fundo que
faz centenas de consultas (sincronização do ponto, backup) congela TODAS as
threads do processo: as telas de todos os usuários e o próprio servidor web do
Streamlit. Num processo separado ela tem o próprio GIL e não trava nada.

Só usado com Turso ativo. Sem Turso (desktop/testes, sqlite3 — que libera o
GIL) as tarefas continuam rodando em thread, e sob o .exe do PyInstaller
`sys.executable` nem é um Python capaz de `-c`.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

_RAIZ = Path(__file__).resolve().parent.parent


def _env_com_credenciais() -> dict:
    """Ambiente do filho com as credenciais do pai (o filho não tem st.secrets
    garantido): Turso + Google Drive, lidos pelos fallbacks de env dos módulos."""
    env = dict(os.environ)
    try:
        try:
            from utils.db_core import _obter_credenciais_turso
        except ImportError:
            from db_core import _obter_credenciais_turso
        url, token = _obter_credenciais_turso()
        if url and token:
            env["TURSO_DATABASE_URL"] = url
            env["TURSO_AUTH_TOKEN"] = token
    except Exception:
        pass
    try:
        try:
            from utils.storage_drive import _obter_secrets
        except ImportError:
            from storage_drive import _obter_secrets
        s = _obter_secrets()
        if s:
            env["GOOGLE_DRIVE_CLIENT_ID"] = s["client_id"]
            env["GOOGLE_DRIVE_CLIENT_SECRET"] = s["client_secret"]
            env["GOOGLE_DRIVE_REFRESH_TOKEN"] = s["refresh_token"]
            env["GDRIVE_FOLDER_ID"] = s["folder_id"]
    except Exception:
        pass
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def rodar_isolado(modulo: str, funcao: str, timeout: int = 1800) -> int:
    """Executa `modulo.funcao()` num processo Python novo e espera terminar.

    Bloqueia só a thread chamadora (esperar o filho libera o GIL). A saída do
    filho vai para o mesmo log do app. Retorna o código de saída (≠0 = falhou).
    """
    codigo = (
        "import logging, sys\n"
        "logging.basicConfig(level=logging.INFO, "
        "format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')\n"
        f"from {modulo} import {funcao}\n"
        f"r = {funcao}()\n"
        "logging.getLogger('processo_isolado').info("
        f"'{modulo}.{funcao} terminou: %s', r)\n"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", codigo],
            cwd=str(_RAIZ), env=_env_com_credenciais(), timeout=timeout,
        )
        if proc.returncode != 0:
            logger.warning("processo_isolado: %s.%s saiu com código %s",
                           modulo, funcao, proc.returncode)
        return proc.returncode
    except subprocess.TimeoutExpired:
        logger.error("processo_isolado: %s.%s passou de %ss — abortado", modulo, funcao, timeout)
        return -1
    except Exception as e:
        logger.error("processo_isolado: falha ao iniciar %s.%s: %s", modulo, funcao, e)
        return -1
