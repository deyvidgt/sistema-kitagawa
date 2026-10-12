# =================================================================
# BACKUP.PY — Gera e lê arquivos de backup do banco (.zip com JSON)
# =================================================================
import io
import json
import zipfile
from datetime import datetime

import pandas as pd

from .versao import VERSAO

MANIFESTO = "backup_kitagawa.json"


def gerar_zip(tabelas: dict) -> bytes:
    """tabelas = {"registros": [linhas...], ...} → bytes de um .zip."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(MANIFESTO, json.dumps({
            "sistema":  "Kitagawa · Gestão de Abastecimento",
            "versao":   VERSAO,
            "gerado_em": datetime.now().isoformat(timespec="seconds"),
            "tabelas":  {nome: len(linhas) for nome, linhas in tabelas.items()},
        }, ensure_ascii=False, indent=2))
        for nome, linhas in tabelas.items():
            z.writestr(f"{nome}.json",
                       json.dumps(linhas, ensure_ascii=False, default=str, indent=1))
    return buf.getvalue()


def ler_zip(dados: bytes) -> tuple[dict, dict]:
    """Lê um backup. Devolve (manifesto, {tabela: linhas}).
    Lança ValueError com uma mensagem clara se o arquivo não for um backup."""
    try:
        z = zipfile.ZipFile(io.BytesIO(dados))
    except zipfile.BadZipFile:
        raise ValueError("O arquivo não é um .zip de backup válido.")
    with z:
        if MANIFESTO not in z.namelist():
            raise ValueError("Este .zip não foi gerado pelo backup do sistema Kitagawa.")
        manifesto = json.loads(z.read(MANIFESTO))
        tabelas = {}
        for nome in manifesto.get("tabelas", {}):
            arq = f"{nome}.json"
            if arq not in z.namelist():
                raise ValueError(f"Backup incompleto: falta a tabela '{nome}'.")
            linhas = json.loads(z.read(arq))
            if not isinstance(linhas, list):
                raise ValueError(f"Backup corrompido na tabela '{nome}'.")
            tabelas[nome] = linhas
    return manifesto, tabelas


def gerar_excel(tabelas: dict) -> bytes:
    """Uma aba por tabela, para consultar os dados no Excel (sem senhas)."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for nome, linhas in tabelas.items():
            df = pd.DataFrame(linhas)
            if "senha_hash" in df.columns:
                df = df.drop(columns="senha_hash")
            df.to_excel(w, sheet_name=nome[:31], index=False)
    return buf.getvalue()
