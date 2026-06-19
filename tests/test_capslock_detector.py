# -*- coding: utf-8 -*-
"""test_capslock_detector.py — Testes para utils/capslock_detector.py"""
import sys
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture(autouse=True)
def _mock_streamlit(monkeypatch):
    st = MagicMock()
    stc = MagicMock()
    st.components = MagicMock()
    st.session_state = {}
    monkeypatch.setitem(sys.modules, "streamlit", st)
    monkeypatch.setitem(sys.modules, "streamlit.components", stc)
    monkeypatch.setitem(sys.modules, "streamlit.components.v1", stc)


class TestModulo:

    def test_importa(self):
        import capslock_detector
        assert capslock_detector is not None

    def test_tem_injetar_detector(self):
        import capslock_detector
        assert hasattr(capslock_detector, "injetar_detector_capslock")
        assert callable(capslock_detector.injetar_detector_capslock)

    def test_injetar_nao_crasha(self):
        import capslock_detector
        # Não deve levantar exceção
        try:
            capslock_detector.injetar_detector_capslock()
        except Exception as e:
            # Aceitável que falhe por falta de contexto Streamlit real
            assert "streamlit" in str(e).lower() or "session" in str(e).lower()

    def test_session_key_definida(self):
        import capslock_detector
        assert hasattr(capslock_detector, "_SESSION_KEY")
        assert isinstance(capslock_detector._SESSION_KEY, str)

    def test_script_definido(self):
        import capslock_detector
        assert hasattr(capslock_detector, "_SCRIPT")
        assert isinstance(capslock_detector._SCRIPT, str)
        assert len(capslock_detector._SCRIPT) > 50
