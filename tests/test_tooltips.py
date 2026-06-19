# -*- coding: utf-8 -*-
"""test_tooltips.py — Testes para utils/tooltips.py"""
import pytest
from unittest.mock import patch, MagicMock
import sys

@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.markdown = MagicMock()
    monkeypatch.setitem(sys.modules, "streamlit", st)


class TestTip:
    def test_tip_retorna_string(self):
        from tooltips import tip
        result = tip("NOME_FUNCIONARIO")
        assert isinstance(result, str)

    def test_tip_chave_desconhecida_retorna_string(self):
        from tooltips import tip
        result = tip("CHAVE_INEXISTENTE_XYZ")
        assert isinstance(result, str)

    def test_tip_obrigatorio_retorna_string(self):
        from tooltips import tip_obrigatorio
        result = tip_obrigatorio("NOME_FUNCIONARIO")
        assert isinstance(result, str)

    def test_listar_chaves_retorna_lista(self):
        from tooltips import listar_chaves
        chaves = listar_chaves()
        assert isinstance(chaves, list)
        assert len(chaves) > 0

    def test_todas_chaves_tem_tip(self):
        from tooltips import listar_chaves, tip
        for chave in listar_chaves()[:10]:
            r = tip(chave)
            assert isinstance(r, str)

    def test_tip_nao_crasha_sem_st(self):
        from tooltips import tip
        # Deve funcionar mesmo com st mockado
        tip("QUALQUER_CAMPO")


class TestImportacao:
    def test_modulo_importa(self):
        import tooltips
        assert hasattr(tooltips, "tip")
        assert hasattr(tooltips, "tip_obrigatorio")
        assert hasattr(tooltips, "listar_chaves")
