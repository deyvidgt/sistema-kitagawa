# -*- coding: utf-8 -*-
"""
escala_ia.py — Sugestão de escala via IA (API Anthropic)
=========================================================
Sistema Kitagawa v2026.5
Extraído de escala.py para separar a camada de IA da UI.
"""
from __future__ import annotations
import logging
from datetime import date

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

def _sugerir_escala_ia(df_funcs: "pd.DataFrame", df_escala: "pd.DataFrame",
                       ano: int, mes: int) -> str:
    """
    Chama a API da Anthropic para sugerir uma escala otimizada do mês.
    Retorna o texto de sugestão ou mensagem de erro.
    """
    import calendar
    try:
        import requests as _req
    except ImportError:
        return "❌ Módulo 'requests' não instalado."

    try:
        import streamlit as _st
        api_key = _st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        api_key = ""

    if not api_key:
        import os
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    if not api_key:
        return (
            "⚠️ Chave de API da Anthropic não configurada.\n"
            "Adicione `ANTHROPIC_API_KEY` em `.streamlit/secrets.toml` ou "
            "como variável de ambiente."
        )

    try:
        from utils.formatadores import MESES_DICT
        nome_mes = MESES_DICT.get(mes, str(mes))
    except Exception:
        nome_mes = str(mes)

    num_dias = calendar.monthrange(ano, mes)[1]

    # Monta contexto dos funcionários
    linhas_func = []
    for _, row in df_funcs.iterrows():
        linhas_func.append(
            f"- {row['nome']} | Escala: {row.get('tipo_escala','?')} | "
            f"Turno: {row.get('turno','?')} | Equipe: {row.get('equipe','?')}"
        )

    # Férias no mês
    ferias_mes = []
    try:
        for _, row in df_escala[df_escala["status"].str.upper().str.contains("FÉRIAS|FERIAS", na=False)].iterrows():
            ferias_mes.append(f"  {row['nome']} em {row['data']}")
    except Exception as _e_fer:
        logger.debug("escala: listar férias do mês: %s", _e_fer)

    prompt = f"""Você é um especialista em gestão de RH e escalas de trabalho brasileiras (CLT).
Analise os dados abaixo e sugira uma escala otimizada para {nome_mes}/{ano} ({num_dias} dias).

FUNCIONÁRIOS:
{chr(10).join(linhas_func) if linhas_func else "Nenhum cadastrado."}

FÉRIAS PROGRAMADAS NO MÊS:
{chr(10).join(ferias_mes) if ferias_mes else "Nenhuma."}

REGRAS A CONSIDERAR:
- CLT: máximo 44h semanais e folga obrigatória de 1 dia por semana (preferencialmente domingo)
- Escala 5x2: folga sábado e domingo
- Escala 6x1: folga rotativa (1 dia a cada 7)
- Escala 12x36: 12h de trabalho seguidas de 36h de descanso
- Não escalar funcionários em período de férias
- Garantir cobertura mínima em cada turno
- Distribuir extras e folgas de forma justa

Forneça:
1. Resumo de pontos críticos do mês (feriados, cobertura mínima necessária)
2. Sugestão de distribuição de folgas por equipe/turno
3. Alertas de riscos (possilidade de violação de CLT, sub-cobertura)
4. Recomendações práticas para o gestor

Responda em português, de forma direta e prática."""

    try:
        resp = _req.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 1500,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=30,
        )
        if resp.status_code == 200:
            data = resp.json()
            return data["content"][0]["text"]
        else:
            return f"❌ Erro da API ({resp.status_code}): {resp.text[:300]}"
    except Exception as e:
        return f"❌ Falha na chamada da API: {e}"
