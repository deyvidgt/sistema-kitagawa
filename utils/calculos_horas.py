# -*- coding: utf-8 -*-
"""
utils/calculos_horas.py
========================
Cálculo de horas trabalhadas — Sistema Kitagawa.

Extraído de calculos.py (fase 2 de refatoração) como submódulo temático.
Importa e re-exporta as funções de cálculo de horas para facilitar
imports explícitos por outros módulos.

Uso:
    from utils.calculos_horas import calcular_horas_trabalhadas, calcular_adicional_noturno
"""
from __future__ import annotations

# Re-exporta de calculos.py — fonte única de implementação
from utils.calculos import (  # noqa: F401
    calcular_horas_trabalhadas,
    calcular_detalhes_kitagawa,
    calcular_adicional_noturno,
    obter_feriados,
    verificar_dia_escala,
    JORNADA_PADRAO,
    JORNADA_MENSAL,
)

__all__ = [
    "calcular_horas_trabalhadas",
    "calcular_detalhes_kitagawa",
    "calcular_adicional_noturno",
    "obter_feriados",
    "verificar_dia_escala",
    "JORNADA_PADRAO",
    "JORNADA_MENSAL",
]
