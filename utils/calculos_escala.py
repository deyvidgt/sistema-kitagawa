# -*- coding: utf-8 -*-
"""
utils/calculos_escala.py
=========================
Verificação de status de escala por dia — Sistema Kitagawa.

Extraído de calculos.py (fase 2 de refatoração) como submódulo temático.
Importa e re-exporta as funções de verificação de escala para facilitar
imports explícitos por outros módulos.

Uso:
    from utils.calculos_escala import verificar_status_escala, verificar_dia_escala
"""
from __future__ import annotations

# Re-exporta de calculos.py — fonte única de implementação
from utils.calculos import (  # noqa: F401
    verificar_status_escala,
    verificar_dia_escala,
    obter_feriados,
)

__all__ = [
    "verificar_status_escala",
    "verificar_dia_escala",
    "obter_feriados",
]
