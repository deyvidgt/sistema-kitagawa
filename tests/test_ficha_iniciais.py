# -*- coding: utf-8 -*-
"""Testes para _p360_iniciais em utils/ficha_funcionario.py."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

try:
    from utils.ficha_funcionario import _p360_iniciais
except ImportError:
    from ficha_funcionario import _p360_iniciais


class TestP360Iniciais:
    def test_nome_completo(self):
        assert _p360_iniciais("Ana Silva") == "AS"

    def test_tres_palavras_usa_primeira_e_ultima(self):
        assert _p360_iniciais("João da Silva") == "JS"

    def test_nome_unico_retorna_dois_chars(self):
        result = _p360_iniciais("Ana")
        assert len(result) == 2

    def test_nome_unico_maiusculo(self):
        result = _p360_iniciais("Ana")
        assert result == result.upper()

    def test_nome_minusculo_ignorado(self):
        # "de" e "da" (minúsculos) são ignorados
        result = _p360_iniciais("Maria de Souza")
        assert result == "MS"

    def test_sobrenome_composto(self):
        result = _p360_iniciais("Carlos Alberto Santos")
        assert result == "CS"

    def test_retorna_string(self):
        assert isinstance(_p360_iniciais("Ana Silva"), str)

    def test_dois_chars_com_nome_completo(self):
        assert len(_p360_iniciais("Bia Costa")) == 2

    def test_string_vazia_nao_quebra(self):
        result = _p360_iniciais("")
        assert isinstance(result, str)
        assert len(result) == 0 or len(result) <= 2

    def test_apenas_maiusculas_sem_sobrenome(self):
        result = _p360_iniciais("CARLOS")
        assert isinstance(result, str)
        assert len(result) == 2
