"""Testes do helper de fuso horário (Brasília)."""

import os

from utils import tz


def test_aplicar_fuso_define_env():
    tz.aplicar_fuso_brasil()
    assert os.environ.get("TZ") == "America/Sao_Paulo"


def test_constante_fuso():
    assert tz.FUSO_BRASIL == "America/Sao_Paulo"


def test_aplicar_fuso_nao_levanta():
    # Idempotente e seguro em qualquer plataforma (Windows não tem tzset).
    tz.aplicar_fuso_brasil()
    tz.aplicar_fuso_brasil()
