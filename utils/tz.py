# -*- coding: utf-8 -*-
"""Fuso horário — força o processo a operar em horário de Brasília.

O servidor de deploy (ex.: Streamlit Cloud) roda em UTC. Sem isto,
``datetime.now()`` (Python) e ``datetime('now','localtime')`` (SQLite)
retornam UTC. Chamar :func:`aplicar_fuso_brasil` no boot de cada ponto de
entrada corrige, de uma vez, todas as leituras de "agora" que dependem do
fuso do processo.

Não afeta ``CURRENT_TIMESTAMP`` do SQLite, que é sempre gravado em UTC.
"""
from __future__ import annotations

import os

FUSO_BRASIL = "America/Sao_Paulo"


def aplicar_fuso_brasil() -> None:
    """Define TZ=America/Sao_Paulo no processo. No-op seguro no Windows."""
    os.environ["TZ"] = FUSO_BRASIL
    try:
        import time
        time.tzset()  # inexistente no Windows — cai no except
    except (AttributeError, OSError):
        pass
