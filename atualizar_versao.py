# -*- coding: utf-8 -*-
"""
atualizar_versao.py — sobe a versão do Sistema Kitagawa (ano.mês.contador).

Chamado pelo GERAR_EXE.bat antes de compilar. Regra:
  • mesmo mês da versão atual → contador + 1   (2026.10.1 → 2026.10.2)
  • mês diferente             → contador = 1   (2026.10.5 → 2026.11.1)

Grava em VERSION (fonte única: launcher, Config.VERSAO, instalador NSIS) e
atualiza a versão citada nos guias exibidos ao usuário. Imprime a versão nova.

Uso:  python atualizar_versao.py
"""
import re
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).parent
ARQ_VERSION = RAIZ / "VERSION"

# Guias com a versão no texto: (arquivo, regex com o número no grupo 1)
_GUIAS = [
    (RAIZ / "GUIA_RAPIDO.md", r"(?:Versão |Kitagawa v)(\d{4}\.\d+(?:\.\d+)?)"),
    (RAIZ / "docs" / "ajuda" / "Primeiros_Passos.md", r"Kitagawa v(\d{4}\.\d+(?:\.\d+)?)"),
]


def proxima_versao(atual: str, hoje: date) -> str:
    prefixo = f"{hoje.year}.{hoje.month}"
    partes = atual.strip().split(".")
    if len(partes) == 3 and f"{partes[0]}.{partes[1]}" == prefixo and partes[2].isdigit():
        return f"{prefixo}.{int(partes[2]) + 1}"
    return f"{prefixo}.1"


def _atualizar_guias(versao: str) -> None:
    for arq, padrao in _GUIAS:
        if not arq.exists():
            continue
        texto = arq.read_bytes().decode("utf-8")   # preserva CRLF/LF
        novo = re.sub(padrao, lambda m: m.group(0).replace(m.group(1), versao), texto)
        if novo != texto:
            arq.write_bytes(novo.encode("utf-8"))


def main() -> str:
    atual = ARQ_VERSION.read_text(encoding="utf-8") if ARQ_VERSION.exists() else ""
    versao = proxima_versao(atual, date.today())
    ARQ_VERSION.write_text(versao + "\n", encoding="utf-8", newline="\n")
    _atualizar_guias(versao)
    print(versao)
    return versao


if __name__ == "__main__":
    main()
