# -*- coding: utf-8 -*-
"""
utils/llm_local.py
===================
Backend LLM gratuito para o Sistema Kitagawa.

Backends disponíveis:
  • Groq (groq.com) — gratuito, modelos Llama-3.3-70b / Gemma / Mixtral
  • Busca web DuckDuckGo — sem API key, para perguntas gerais

Configurar chave Groq em .streamlit/secrets.toml:
    GROQ_API_KEY = "gsk_..."
Ou via variável de ambiente: GROQ_API_KEY
"""
from __future__ import annotations

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

_GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
_GROQ_MODELO_PADRAO = "llama-3.3-70b-versatile"


# ─────────────────────────────────────────────────────────────────────────────
# GROQ
# ─────────────────────────────────────────────────────────────────────────────

def _obter_groq_key() -> str:
    """Lê GROQ_API_KEY de secrets.toml ou variável de ambiente."""
    try:
        import streamlit as st
        key = st.secrets.get("GROQ_API_KEY", "")
        if key:
            return key
    except Exception:
        pass
    return os.environ.get("GROQ_API_KEY", "")


def verificar_groq() -> bool:
    """True se a chave Groq estiver configurada."""
    return bool(_obter_groq_key())


def chamar_groq(
    prompt: str,
    system: str = "",
    historico: Optional[list[dict]] = None,
    max_tokens: int = 600,
    modelo: str = _GROQ_MODELO_PADRAO,
    timeout: int = 25,
) -> str:
    """
    Chama a API Groq (OpenAI-compatible).

    Args:
        prompt:    Conteúdo da mensagem do usuário.
        system:    System prompt opcional.
        historico: Lista de dicts {"role": ..., "content": ...} (últimas N msgs).
        max_tokens: Limite de tokens na resposta.
        modelo:    Modelo Groq (padrão: llama-3.3-70b-versatile).
        timeout:   Timeout HTTP em segundos.

    Returns:
        Texto da resposta ou string vazia em caso de falha.
    """
    try:
        import requests
    except ImportError:
        logger.warning("llm_local: pacote 'requests' não instalado.")
        return ""

    api_key = _obter_groq_key()
    if not api_key:
        return ""

    msgs: list[dict] = []
    if system:
        msgs.append({"role": "system", "content": system})
    for h in (historico or [])[-6:]:
        msgs.append({"role": h["role"], "content": h["content"]})
    msgs.append({"role": "user", "content": prompt})

    try:
        resp = requests.post(
            _GROQ_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": modelo,
                "messages": msgs,
                "max_tokens": max_tokens,
                "temperature": 0.3,
            },
            timeout=timeout,
        )
        if resp.status_code == 200:
            return resp.json()["choices"][0]["message"]["content"]
        logger.warning(
            "llm_local.chamar_groq: HTTP %s — %.200s", resp.status_code, resp.text
        )
    except Exception as e:
        logger.warning("llm_local.chamar_groq: %s", e)

    return ""


# ─────────────────────────────────────────────────────────────────────────────
# BUSCA WEB — DuckDuckGo (sem API key)
# ─────────────────────────────────────────────────────────────────────────────

def buscar_web(query: str, max_results: int = 4) -> list[dict]:
    """
    Busca na web via DuckDuckGo. Não requer API key.

    Retorna lista de dicts com 'title', 'href', 'body'.
    Retorna lista vazia se o pacote de busca não estiver instalado.

    Instalar: pip install ddgs
    """
    try:
        # ddgs é o novo nome do antigo duckduckgo-search; aceita ambos.
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            return list(ddgs.text(query, max_results=max_results))
    except ImportError:
        logger.debug("llm_local: ddgs/duckduckgo-search não instalado — busca web indisponível.")
    except Exception as e:
        logger.warning("llm_local.buscar_web: %s", e)
    return []
