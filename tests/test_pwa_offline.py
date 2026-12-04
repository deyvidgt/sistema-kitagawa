# -*- coding: utf-8 -*-
"""
tests/test_pwa_offline.py
=========================
Testes para o módulo PWA Offline (geração de script e fila).
"""
import pytest
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

def test_gerar_script_pwa_offline():
    from utils.pwa_offline import gerar_script_pwa_offline
    script = gerar_script_pwa_offline()
    assert isinstance(script, str)
    assert "serviceWorker" in script
    assert "kitagawa_fila_offline" in script
    assert "sincronizarFilaLocal" in script
