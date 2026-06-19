# -*- coding: utf-8 -*-
"""
uploads_nomes.py — Geração de nomes padronizados de arquivo para o Sistema Kitagawa.
Extraído de uploads_manager.py para manter responsabilidades separadas.
"""
from __future__ import annotations
import re
import logging
from datetime import date

logger = logging.getLogger(__name__)


_SUFIXO_ASO = {
    "ASO Admissional":  "ASO_adm",
    "ASO Demissional":  "ASO_dem",
    "ASO Periódico":    "ASO_per",
    "ASO Retorno":      "ASO_ret",
    "ASO Mudança":      "ASO_mud",
}

_PREPOSICOES = {"de","da","do","dos","das","di","del","e","em","a","o","os","as"}


def _sanitizar(texto: str) -> str:
    """Remove caracteres especiais para uso em nomes de arquivo."""
    return re.sub(r"[^a-zA-Z0-9_\-]", "_", str(texto)).strip("_")


def gerar_nome_aso(nome_funcionario: str, tipo_aso: str = "ASO Admissional") -> str:
    """
    Gera o nome padronizado do arquivo ASO no padrão do Sistema Kitagawa.

    Padrão: PrimeiroNome_SUFIXO.pdf

    Exemplos:
        "Vitor Manoel Maciel de Jesus Barbosa", "ASO Admissional" → "Vitor_ASO_adm.pdf"
        "Reginaldo dos Santos",                 "ASO Periódico"   → "Reginaldo_ASO_per.pdf"
        "Thalis Junior Faria dos Santos",       "ASO Admissional" → "Thalis_ASO_adm.pdf"

    Nota:
        Usa apenas o primeiro nome (primeiro token não-preposição).
        Conflitos de nome são resolvidos automaticamente pelo salvar_arquivo_disco
        com sufixo numérico (_1, _2…). Para nomes compostos como "João Batista",
        passe nome_funcionario="João Batista" (apenas os dois tokens desejados)
        ou use o parâmetro override no formulário da UI.
    """
    sufixo = _SUFIXO_ASO.get(tipo_aso, "ASO_adm")
    tokens = [t for t in nome_funcionario.strip().split() if t]

    # Pega o primeiro token que não seja preposição
    primeiro = next(
        (t for t in tokens if t.lower() not in _PREPOSICOES),
        tokens[0] if tokens else "funcionario"
    )

    return f"{primeiro}_{sufixo}.pdf"


# ─────────────────────────────────────────────────────────────────────────────


def gerar_nome_folha_ponto(nome_funcionario: str, mes: int, ano: int) -> str:
    """
    Gera nome padronizado para arquivos de Folha de Ponto.

    Padrão: Primeiro_FolhaPonto_AAAA_MM.pdf
    Ex.: Joao_FolhaPonto_2025_09.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    return f"{primeiro}_FolhaPonto_{ano}_{mes:02d}.pdf"


def gerar_nome_guia_fgts(nome_funcionario: str, mes: int, ano: int) -> str:
    """
    Gera nome padronizado para Guias do FGTS.

    Padrão: Primeiro_FGTS_AAAA_MM.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    return f"{primeiro}_FGTS_{ano}_{mes:02d}.pdf"


def gerar_nome_ordem_servico(nome_funcionario: str, numero: str = "") -> str:
    """
    Gera nome padronizado para Ordens de Serviço.

    Padrão: Primeiro_OS_NNNN.pdf ou Primeiro_OS.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    if numero:
        return f"{primeiro}_OS_{numero}.pdf"
    from datetime import date
    return f"{primeiro}_OS_{date.today().strftime('%Y%m%d')}.pdf"


def gerar_nome_periodico(nome_funcionario: str, tipo: str, ano: int) -> str:
    """
    Gera nome padronizado para exames periódicos.

    Padrão: Primeiro_Periodico_TipoExame_AAAA.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    tipo_slug = tipo.replace(" ", "_").replace("/", "-")
    return f"{primeiro}_Periodico_{tipo_slug}_{ano}.pdf"


def gerar_nome_cnh(nome_funcionario: str) -> str:
    """
    Gera nome padronizado para arquivo de CNH.

    Padrão: Primeiro_CNH.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    return f"{primeiro}_CNH.pdf"


