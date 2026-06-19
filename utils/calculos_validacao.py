# -*- coding: utf-8 -*-
"""
utils/calculos_validacao.py
============================
Validações de jornada, horários e compliance trabalhista — extraído de calculos.py.

Nenhuma dependência de Streamlit.
"""

from __future__ import annotations

import logging
import re
from datetime import time
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

logger = logging.getLogger(__name__)

# Limite CLT de extras diárias (Art. 59)
_LIMITE_EXTRA_DIARIA = 2.0
# Limite padrão de jornada diária (turnos 12x36 permitidos por acordo)
_LIMITE_JORNADA_PADRAO = 12.0


def _parse_hhmm(valor: Union[str, time, None]) -> Optional[time]:
    """Converte string 'HH:MM' ou objeto time em time. Retorna None se inválido."""
    if valor is None:
        return None
    if isinstance(valor, time):
        return valor
    s = str(valor).strip()
    if not s:
        return None
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", s)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    return time(h, mi)


def validar_horarios(
    h_entrada: Union[str, time, None],
    h_saida: Union[str, time, None],
    permite_virada: bool = False,
) -> Tuple[bool, str]:
    """Valida se os horários de entrada e saída são consistentes.

    Aceita strings no formato 'HH:MM' ou objetos :class:`datetime.time`.

    Args:
        h_entrada: Horário de entrada.
        h_saida:   Horário de saída.
        permite_virada: Se True, saída < entrada é tratada como virada de dia (válido).

    Returns:
        ``(é_válido, mensagem_de_erro)`` — mensagem vazia quando válido.
    """
    t_entrada = _parse_hhmm(h_entrada)
    t_saida   = _parse_hhmm(h_saida)

    if t_entrada is None or t_saida is None:
        return False, "Horário inválido ou em formato incorreto (esperado HH:MM)."

    if t_entrada == t_saida:
        return False, "O horário de entrada e de saída não podem ser iguais."

    if t_saida < t_entrada and not permite_virada:
        return False, (
            "O horário de saída deve ser posterior à entrada. "
            "Use permite_virada=True para turnos que cruzam a meia-noite."
        )

    return True, ""


def validar_jornada_diaria(
    horas_trabalhadas: float,
    limite_diario: Optional[float] = None,
) -> Tuple[bool, str]:
    """Valida se a jornada diária está dentro dos limites legais e lógicos.

    Args:
        horas_trabalhadas: Total de horas trabalhadas no dia.
        limite_diario:     Limite máximo permitido (padrão: 12 h).

    Returns:
        ``(é_válido, mensagem)`` — mensagem vazia quando válido.
    """
    if limite_diario is None:
        try:
            from config import Config as _C
            limite_diario = float(_C.validation.MAX_HORAS_DIA)
        except Exception:
            limite_diario = _LIMITE_JORNADA_PADRAO

    if horas_trabalhadas < 0:
        return False, f"Jornada não pode ser negativa ({horas_trabalhadas:.2f}h)."

    if horas_trabalhadas == 0:
        return False, "Jornada de 0h não é válida para registro de trabalho."

    if horas_trabalhadas > limite_diario:
        return (
            False,
            f"⚠️ Jornada de {horas_trabalhadas:.2f}h excede o limite de {limite_diario:.0f}h diárias.",
        )

    return True, ""


def validar_compliance(
    nome_func: str,
    df_escala_func: pd.DataFrame,
    limite_dias_consecutivos: int = 7,
) -> List[str]:
    """Verifica se o funcionário trabalhou dias consecutivos acima do limite.

    Implementação vetorizada via diff() + cumsum() — O(N) sem iterrows().

    Returns:
        Lista de mensagens de alerta (vazia se nenhum problema).
    """
    if df_escala_func is None or df_escala_func.empty:
        return []

    df = df_escala_func.sort_values("data").copy()
    df["_trabalho"] = df["status"].isin(["Trabalho", "trabalho", "T"]).astype(int)
    df["_grupo"]    = (df["_trabalho"] != df["_trabalho"].shift()).cumsum()

    alertas = []
    for _, grupo in df[df["_trabalho"] == 1].groupby("_grupo"):
        if len(grupo) >= limite_dias_consecutivos:
            alertas.append(
                f"⚠️ {nome_func} trabalhou {len(grupo)} dias consecutivos "
                f"(de {grupo['data'].iloc[0]} até {grupo['data'].iloc[-1]})"
            )
    return alertas


def validar_horas_extras_excessivas(
    extra_50_ou_df: Union[float, pd.DataFrame],
    extra_100: float = 0.0,
    limite_diario: float = _LIMITE_EXTRA_DIARIA,
) -> Tuple[bool, str]:
    """Valida se as horas extras diárias ultrapassam o limite CLT (padrão: 2h/dia).

    Suporta dois modos de chamada:

    * **Simples** — passa os totais diários como floats:
      ``validar_horas_extras_excessivas(extra_50, extra_100)``

    * **DataFrame** — passa um DataFrame de ponto com colunas ``extra_50``/``extra_100``
      (retorna lista de alertas por funcionário em vez de tupla — compatibilidade legada):
      ``validar_horas_extras_excessivas(df_ponto, limite_mensal=40.0)``

    Returns:
        ``(é_válido, mensagem)`` no modo simples.
    """
    # ── Modo DataFrame (legado) ───────────────────────────────────────────────
    if isinstance(extra_50_ou_df, pd.DataFrame):
        df_ponto     = extra_50_ou_df
        limite_mensal = extra_100  # segundo arg é limite_mensal nesse modo
        alertas: List[str] = []
        if df_ponto.empty:
            return alertas  # type: ignore[return-value]

        if "nome" in df_ponto.columns:
            por_func = (
                df_ponto.groupby("nome")
                .agg({"extra_50": "sum", "extra_100": "sum"})
                .reset_index()
            )
            for _, row in por_func.iterrows():
                total = row["extra_50"] + row["extra_100"]
                if total > limite_mensal:
                    alertas.append(
                        f"⚠️ {row['nome']} ultrapassou o limite de {limite_mensal}h extras "
                        f"com {total:.2f}h no período"
                    )
        else:
            total = df_ponto["extra_50"].sum() + df_ponto["extra_100"].sum()
            if total > limite_mensal:
                alertas.append(
                    f"⚠️ Total de {total:.2f}h extras ultrapassa o limite de {limite_mensal}h"
                )
        return alertas  # type: ignore[return-value]

    # ── Modo simples (float, float) ───────────────────────────────────────────
    extra_50 = float(extra_50_ou_df)
    ext_100  = float(extra_100)
    total    = extra_50 + ext_100

    if total > limite_diario:
        return (
            False,
            f"⚠️ Total de {total:.2f}h extras ultrapassa o limite diário de {limite_diario:.0f}h (CLT Art. 59).",
        )
    return True, ""
