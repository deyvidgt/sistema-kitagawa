# -*- coding: utf-8 -*-
"""
analytics_modelos.py — Facade + helper compartilhado _chamar_claude.
====================================================================
Módulo original dividido em 3 sub-módulos (sessão 10, 2026-06-17):
  analytics_modelos_turnover.py    — risco de turnover
  analytics_modelos_sazonalidade.py — sazonalidade safra/entressafra
  analytics_modelos_cid.py         — análise CID (dados; aba em avancado.py)

Este arquivo mantém compatibilidade total com analytics_ia_avancado.py
que importa todos os símbolos públicos daqui.
"""
from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# HELPER COMPARTILHADO — chamada à API Anthropic (com fallback Groq)
# ─────────────────────────────────────────────────────────────────────────────

def _chamar_claude(prompt: str, max_tokens: int = 2000) -> str:
    """Envia prompt para Claude e retorna o texto. Fallback automático para Groq."""
    try:
        import requests as _req
    except ImportError:
        return "❌ Módulo 'requests' não instalado."

    api_key = ""
    try:
        api_key = st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        pass
    if not api_key:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    if not api_key:
        # fallback Groq
        try:
            from utils.llm_local import chamar_groq
        except ImportError:
            try:
                from llm_local import chamar_groq
            except ImportError:
                return (
                    "⚠️ Chave `ANTHROPIC_API_KEY` não configurada. "
                    "Configure em ⚙️ Configurações → 🤖 IA ou defina `GROQ_API_KEY` para fallback gratuito."
                )
        try:
            from utils.llm_local import verificar_groq
        except ImportError:
            from llm_local import verificar_groq
        if not verificar_groq():
            return (
                "⚠️ Chave `ANTHROPIC_API_KEY` não configurada. "
                "Configure em ⚙️ Configurações → 🤖 IA ou defina `GROQ_API_KEY` para fallback gratuito."
            )
        try:
            return chamar_groq(system="Você é um especialista em RH e gestão de pessoas.",
                               prompt=prompt, max_tokens=min(max_tokens, 8000))
        except Exception as e:
            return f"⚠️ Sem chave de API configurada. Erro Groq: {e}"

    try:
        resp = _req.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-6",
                "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=60,
        )
        if resp.status_code == 200:
            return resp.json()["content"][0]["text"]
        return f"❌ Erro API ({resp.status_code}): {resp.text[:300]}"
    except Exception as e:
        return f"❌ Falha na chamada: {e}"


# ─────────────────────────────────────────────────────────────────────────────
# RE-EXPORTS dos sub-módulos (backward compat para analytics_ia_avancado.py)
# ─────────────────────────────────────────────────────────────────────────────

try:
    from utils.analytics_modelos_turnover import (
        _coletar_dados_turnover,
        _ia_turnover,
        aba_previsao_turnover,
    )
    from utils.analytics_modelos_sazonalidade import (
        _coletar_dados_sazonalidade,
        _ia_sazonalidade,
        aba_sazonalidade_ia,
    )
    from utils.analytics_modelos_cid import (
        _GRUPOS_CID,
        _coletar_dados_cid,
        _ia_cid,
    )
except ImportError:
    from analytics_modelos_turnover import (
        _coletar_dados_turnover,
        _ia_turnover,
        aba_previsao_turnover,
    )
    from analytics_modelos_sazonalidade import (
        _coletar_dados_sazonalidade,
        _ia_sazonalidade,
        aba_sazonalidade_ia,
    )
    from analytics_modelos_cid import (
        _GRUPOS_CID,
        _coletar_dados_cid,
        _ia_cid,
    )

__all__ = [
    "_chamar_claude",
    "_coletar_dados_turnover", "_ia_turnover", "aba_previsao_turnover",
    "_coletar_dados_sazonalidade", "_ia_sazonalidade", "aba_sazonalidade_ia",
    "_GRUPOS_CID", "_coletar_dados_cid", "_ia_cid",
]
