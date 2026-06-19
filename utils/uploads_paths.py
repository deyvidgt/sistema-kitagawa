# -*- coding: utf-8 -*-
"""
uploads_paths.py — Helpers de caminho para uploads e exports do Sistema Kitagawa.
Extraído de uploads_manager.py para manter responsabilidades separadas.
"""
from __future__ import annotations
import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

def _raiz_projeto() -> Path:
    """
    Retorna o diretório raiz do projeto (onde ficam app.py, exports/, uploads/).

    Funciona corretamente quando o módulo está em utils/ (estrutura real)
    ou na raiz (ambiente de testes flat).
    """
    if getattr(sys, "frozen", False):
        # Executável PyInstaller — usa o diretório do .exe
        return Path(sys.executable).parent

    caminho = Path(os.path.dirname(os.path.abspath(__file__)))

    # Se estamos dentro de utils/ ou abas/, subir um nível para a raiz do projeto
    if caminho.name in ("utils", "abas"):
        caminho = caminho.parent

    # Validar: a raiz deve ter app.py ou ponto_funcionarios.db
    for candidato in (caminho, caminho.parent):
        if (candidato / "app.py").exists() or (candidato / "ponto_funcionarios.db").exists():
            return candidato

    return caminho  # fallback


def pasta_uploads() -> Path:
    """Retorna o Path completo da pasta uploads/."""
    return _raiz_projeto() / "uploads"


def pasta_para_tipo(tipo_doc: str) -> Path:
    """
    Retorna o Path da subpasta correta para o tipo de documento informado.
    Se o tipo não tiver mapeamento ou o mapeamento for vazio, retorna uploads/.
    """
    sub = _TIPO_PARA_PASTA.get(tipo_doc, "")
    if sub:
        return pasta_uploads() / sub
    return pasta_uploads()


# ─────────────────────────────────────────────────────────────────────────────
# GARANTIR ESTRUTURA
# ─────────────────────────────────────────────────────────────────────────────


def garantir_pastas() -> None:
    """Cria toda a estrutura de subpastas se não existir. Idempotente."""
    base = pasta_uploads()
    base.mkdir(parents=True, exist_ok=True)
    for sub in SUBPASTAS:
        (base / sub).mkdir(exist_ok=True)
        # Subpastas internas (nível 2)
        for interno in SUBPASTAS_INTERNAS.get(sub, []):
            (base / sub / interno).mkdir(exist_ok=True)
    logger.debug("uploads_manager: estrutura de pastas verificada")


# ─────────────────────────────────────────────────────────────────────────────
# OPERAÇÕES DE ARQUIVO
# ─────────────────────────────────────────────────────────────────────────────


def garantir_pastas_globais() -> None:
    """
    Cria todas as pastas globais em exports/ se não existirem.
    Chamada no startup e antes de salvar em pasta global.

    Estrutura criada:
        exports/
        ├── CNH/
        ├── Folha de Ponto/
        ├── Guia do FGTS/
        ├── Ordem de Serviço/
        ├── Periódicos/
        └── funcionarios/      ← já existia
    """
    raiz = pasta_exports()
    raiz.mkdir(parents=True, exist_ok=True)
    for pasta in PASTAS_GLOBAIS:
        (raiz / pasta).mkdir(exist_ok=True)
        # Criar subpastas de nível 2 se existirem
        for subpasta in SUBPASTAS_GLOBAIS.get(pasta, []):
            (raiz / pasta / subpasta).mkdir(exist_ok=True)
    logger.debug("uploads_manager: pastas globais verificadas em %s", raiz)


def pasta_global(nome_pasta: str) -> Path:
    """
    Retorna o Path de uma pasta global em exports/.

    Args:
        nome_pasta: Um dos valores de PASTAS_GLOBAIS.
                    Ex.: "folha de ponto", "CNH", "GUIA DO FGTS".

    Returns:
        Path absoluto para exports/{nome_pasta}/.
    """
    return pasta_exports() / nome_pasta


def pasta_exports() -> Path:
    """Retorna o Path da pasta exports/."""
    return _raiz_projeto() / "exports"


def pasta_uploads_ambiental(subpasta: str = "") -> Path:
    """
    Retorna o Path da pasta uploads/AMBIENTAL/{subpasta}/.

    AMBIENTAL fica em uploads/ (não em exports/) porque são arquivos
    enviados manualmente pelo usuário (fotos, comprovantes).
    Cria a pasta se não existir.

    Args:
        subpasta: "DEVOLUÇÃO DE EMBALAGENS" ou "KIT - MITIGAÇÃO AMBIENTAL (FOTOS)"
                  Se vazio, retorna uploads/AMBIENTAL/
    """
    raiz = pasta_uploads() / "AMBIENTAL"
    if subpasta:
        raiz = raiz / subpasta
    raiz.mkdir(parents=True, exist_ok=True)
    return raiz


def pasta_funcionarios() -> Path:
    """Retorna o Path de exports/funcionarios/."""
    return pasta_exports() / "funcionarios"


def pasta_funcionario(nome: str) -> Path:
    """Retorna o Path da pasta individual do funcionário."""
    return pasta_funcionarios() / _sanitizar_nome(nome)


def garantir_pastas_todos_funcionarios(nomes: list[str]) -> int:
    """
    Garante que cada funcionário da lista tenha sua pasta criada.
    Retorna a quantidade de pastas criadas/verificadas.
    """
    for nome in nomes:
        garantir_pasta_funcionario(nome)
    return len(nomes)


