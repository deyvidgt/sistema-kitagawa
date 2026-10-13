# -*- coding: utf-8 -*-
"""
utils/ocorrencias_nlp.py
========================
Classificação automática de ocorrências via LLM (Claude / Groq / regras).
Sugere tipo, gravidade e ação recomendada a partir do texto livre.

Tiers:
  1. Claude API (ANTHROPIC_API_KEY)
  2. Groq (GROQ_API_KEY)
  3. Regras + palavras-chave (offline)
"""
from __future__ import annotations

import json
import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

_TIPOS_VALIDOS = [
    "acidente_trabalho",
    "quase_acidente",
    "comportamental",
    "desempenho",
    "faltas_atrasos",
    "conflito_interpessoal",
    "dano_patrimonio",
    "epi_seguranca",
    "saude_higiene",
    "outros",
]

_GRAVIDADES_VALIDAS = ["baixa", "media", "alta", "critica"]

_PROMPT_SISTEMA = """Você é o assistente de RH do Sistema Kitagawa.
Analise a descrição de uma ocorrência e retorne JSON com:
  - tipo: um de {tipos}
  - gravidade: baixa | media | alta | critica
  - acao_recomendada: texto curto em português (máx 120 chars)
  - justificativa: frase curta explicando a classificação

Responda APENAS JSON válido, sem markdown, sem explicações extras.""".format(
    tipos=" | ".join(_TIPOS_VALIDOS)
)

# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Regras offline
# ─────────────────────────────────────────────────────────────────────────────

_REGRAS: list[tuple[re.Pattern, str, str, str]] = [
    # (pattern, tipo, gravidade, ação)
    (re.compile(r"acidente|lesão|ferimento|fratura|amputação|morte|óbito", re.I),
     "acidente_trabalho", "critica", "Abrir CAT imediatamente e acionar SESMT."),
    (re.compile(r"quase.acidente|incidente|near.miss|quase.ocorreu", re.I),
     "quase_acidente", "alta", "Registrar quase-acidente e revisar procedimento."),
    (re.compile(r"agressão|briga|ofensa|assédio|intimidação|ameaça", re.I),
     "conflito_interpessoal", "alta", "Convocar partes para mediação com RH."),
    (re.compile(r"falta|ausência|atraso|não compareceu", re.I),
     "faltas_atrasos", "media", "Verificar justificativa e registrar advertência se reincidente."),
    (re.compile(r"EPI|capacete|bota|luva|óculos|proteção|segurança", re.I),
     "epi_seguranca", "alta", "Fornecer EPI e registrar entrega. Treinar uso correto."),
    (re.compile(r"desempenho|meta|produtividade|rendimento|qualidade", re.I),
     "desempenho", "media", "Agendar feedback e criar PDI de melhoria."),
    (re.compile(r"dano|quebra|furto|roubo|patrimônio|equipamento|estrago", re.I),
     "dano_patrimonio", "alta", "Apurar responsabilidade e lavrar BO se necessário."),
    (re.compile(r"higiene|limpeza|organização|saúde|exame|atestado", re.I),
     "saude_higiene", "baixa", "Orientar sobre normas de higiene e saúde."),
    (re.compile(r"insulto|grosseria|desrespeito|atitude|comportamento", re.I),
     "comportamental", "media", "Aplicar advertência verbal e registrar ocorrência."),
]


def _classificar_regras(descricao: str) -> dict:
    for pat, tipo, grav, acao in _REGRAS:
        if pat.search(descricao):
            return {
                "tipo": tipo,
                "gravidade": grav,
                "acao_recomendada": acao,
                "justificativa": f"Classificado por palavra-chave offline.",
                "fonte": "regras",
            }
    return {
        "tipo": "outros",
        "gravidade": "baixa",
        "acao_recomendada": "Analisar manualmente com gestor imediato.",
        "justificativa": "Nenhum padrão identificado.",
        "fonte": "regras",
    }


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Groq
# ─────────────────────────────────────────────────────────────────────────────

def _classificar_groq(descricao: str) -> Optional[dict]:
    try:
        from utils.llm_local import chamar_groq
    except ImportError:
        try:
            from llm_local import chamar_groq
        except ImportError:
            return None
    try:
        resp = chamar_groq(
            sistema=_PROMPT_SISTEMA,
            mensagem=f"Ocorrência:\n{descricao}",
            max_tokens=300,
        )
        data = json.loads(resp)
        data["fonte"] = "groq"
        return data
    except Exception as e:
        logger.warning("ocorrencias_nlp._classificar_groq: %s", e)
        return None


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Claude API
# ─────────────────────────────────────────────────────────────────────────────

def _classificar_claude(descricao: str) -> Optional[dict]:
    import os
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        try:
            import streamlit as st
            api_key = st.secrets.get("ANTHROPIC_API_KEY", "")
        except Exception:
            pass
    if not api_key:
        return None
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=300,
            system=_PROMPT_SISTEMA,
            messages=[{"role": "user", "content": f"Ocorrência:\n{descricao}"}],
        )
        text = msg.content[0].text if msg.content else "{}"
        data = json.loads(text)
        data["fonte"] = "claude"
        return data
    except Exception as e:
        logger.warning("ocorrencias_nlp._classificar_claude: %s", e)
        return None


# ─────────────────────────────────────────────────────────────────────────────
# INTERFACE PÚBLICA
# ─────────────────────────────────────────────────────────────────────────────

def classificar_ocorrencia(descricao: str) -> dict:
    """Classifica a ocorrência. Tenta Claude → Groq → regras.

    Retorna dict com:
      tipo, gravidade, acao_recomendada, justificativa, fonte
    """
    if not descricao or not descricao.strip():
        return {"tipo": "outros", "gravidade": "baixa",
                "acao_recomendada": "", "justificativa": "", "fonte": "vazio"}

    resultado = _classificar_claude(descricao)
    if not resultado:
        resultado = _classificar_groq(descricao)
    if not resultado:
        resultado = _classificar_regras(descricao)

    # Valida campos
    if resultado.get("tipo") not in _TIPOS_VALIDOS:
        resultado["tipo"] = "outros"
    if resultado.get("gravidade") not in _GRAVIDADES_VALIDAS:
        resultado["gravidade"] = "media"

    return resultado


# ─────────────────────────────────────────────────────────────────────────────
# WIDGET STREAMLIT (embed em ocorrencias_ui.py)
# ─────────────────────────────────────────────────────────────────────────────

_ICONES_GRAV = {"baixa": "🟢", "media": "🟡", "alta": "🟠", "critica": "🔴"}
_LABELS_TIPO = {
    "acidente_trabalho":   "Acidente de Trabalho",
    "quase_acidente":      "Quase-Acidente",
    "comportamental":      "Comportamental",
    "desempenho":          "Desempenho",
    "faltas_atrasos":      "Faltas / Atrasos",
    "conflito_interpessoal": "Conflito Interpessoal",
    "dano_patrimonio":     "Dano ao Patrimônio",
    "epi_seguranca":       "EPI / Segurança",
    "saude_higiene":       "Saúde / Higiene",
    "outros":              "Outros",
}


def widget_classificar_ocorrencia(descricao_key: str = "oc_desc") -> Optional[dict]:
    """Widget standalone: mostra botão 'Classificar por IA' e exibe resultado.

    Parâmetro descricao_key: chave do st.session_state que contém o texto da ocorrência.
    Retorna o dict de classificação se disponível, None caso contrário.
    """
    import streamlit as st
    descricao = st.session_state.get(descricao_key, "")
    resultado = st.session_state.get(f"_nlp_{descricao_key}")

    if st.button("🤖 Classificar por IA", key=f"nlp_btn_{descricao_key}",
                 help="Usa LLM para sugerir tipo, gravidade e ação recomendada"):
        if not descricao.strip():
            st.warning("Preencha a descrição da ocorrência antes de classificar.")
            return None
        with st.spinner("Analisando..."):
            resultado = classificar_ocorrencia(descricao)
            st.session_state[f"_nlp_{descricao_key}"] = resultado

    if resultado:
        grav = resultado.get("gravidade", "baixa")
        tipo = resultado.get("tipo", "outros")
        ic = _ICONES_GRAV.get(grav, "⚪")
        fonte = resultado.get("fonte", "")
        badge = "🤖 Claude" if fonte == "claude" else "🚀 Groq" if fonte == "groq" else "📋 Regras"
        st.info(
            f"{ic} **Gravidade:** {grav.upper()}  \n"
            f"**Tipo:** {_LABELS_TIPO.get(tipo, tipo)}  \n"
            f"**Ação:** {resultado.get('acao_recomendada', '')}  \n"
            f"*{resultado.get('justificativa', '')}*  `{badge}`"
        )
        return resultado
    return None


# Tipo do classificador → tipo da tela de Ocorrências (ocorrencias_db.TIPOS_OCORRENCIA).
# Advertência/Suspensão/Elogio são decisões do gestor: o classificador não sugere.
_TIPO_PARA_TELA = {
    "acidente_trabalho":     "Acidente de Trabalho",
    "conflito_interpessoal": "Conflito Interpessoal",
    "dano_patrimonio":       "Dano ao Patrimônio",
    "comportamental":        "Descumprimento de Norma",
    "epi_seguranca":         "Descumprimento de Norma",
}


def tipo_para_tela(resultado: dict, descricao: str = "") -> str:
    """Tipo da tela de Ocorrências equivalente à classificação."""
    tipo = (resultado or {}).get("tipo", "outros")
    if tipo == "faltas_atrasos":
        return "Atraso Recorrente" if re.search(r"atras", descricao or "", re.I) else "Falta Injustificada"
    return _TIPO_PARA_TELA.get(tipo, "Ocorrência Geral")
