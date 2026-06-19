# -*- coding: utf-8 -*-
"""
test_smoke_abas.py — Smoke tests para módulos com aba_ sem cobertura.
Garante que cada módulo importa corretamente e exporta a função esperada.
"""
from __future__ import annotations
import sys
import importlib
import pytest
from unittest.mock import MagicMock, patch

# Mockar streamlit e dependências pesadas antes de qualquer import
st_mock = MagicMock()
st_mock.session_state = {}
st_mock.sidebar = MagicMock()

MOCKS = {
    'streamlit': st_mock,
    'streamlit.components.v1': MagicMock(),
    'pandas': MagicMock(),
    'plotly': MagicMock(),
    'plotly.graph_objects': MagicMock(),
    'plotly.express': MagicMock(),
    'fpdf': MagicMock(),
    'fpdf2': MagicMock(),
    'openpyxl': MagicMock(),
    'sklearn': MagicMock(),
    'sklearn.ensemble': MagicMock(),
    'sklearn.preprocessing': MagicMock(),
    'anthropic': MagicMock(),
    'easyocr': MagicMock(),
    'cv2': MagicMock(),
    'PIL': MagicMock(),
    'PIL.Image': MagicMock(),
}


def _import(modulo: str):
    """Importa módulo com mocks de dependências pesadas."""
    with patch.dict('sys.modules', MOCKS):
        if modulo in sys.modules:
            del sys.modules[modulo]
        return importlib.import_module(modulo)


# ── escala ─────────────────────────────────────────────────────────────────

class TestSmokeEscala:
    def test_importa(self):
        mod = _import('escala')
        assert mod is not None

    def test_tem_aba_escala(self):
        mod = _import('escala')
        assert hasattr(mod, 'aba_escala'), "escala.py não exporta aba_escala()"

    def test_aba_e_callable(self):
        mod = _import('escala')
        assert callable(mod.aba_escala)


# ── pcmso ──────────────────────────────────────────────────────────────────

class TestSmokePcmso:
    def test_importa(self):
        mod = _import('pcmso')
        assert mod is not None

    def test_tem_aba_pcmso(self):
        mod = _import('pcmso')
        assert hasattr(mod, 'aba_pcmso')

    def test_callable(self):
        mod = _import('pcmso')
        assert callable(mod.aba_pcmso)


# ── convocacao_urgencia ────────────────────────────────────────────────────

class TestSmokeConvocacaoUrgencia:
    def test_importa(self):
        mod = _import('convocacao_urgencia')
        assert mod is not None

    def test_tem_aba(self):
        mod = _import('convocacao_urgencia')
        assert hasattr(mod, 'aba_convocacao_urgencia')

    def test_callable(self):
        mod = _import('convocacao_urgencia')
        assert callable(mod.aba_convocacao_urgencia)


# ── config_secoes ──────────────────────────────────────────────────────────

class TestSmokeConfigSecoes:
    def test_importa(self):
        mod = _import('config_secoes')
        assert mod is not None

    def test_tem_funcao_publica(self):
        mod = _import('config_secoes')
        fns = [x for x in dir(mod) if not x.startswith('_') and callable(getattr(mod, x))]
        assert len(fns) > 0, "config_secoes.py não exporta nenhuma função pública"

    def test_tem_aba_logs(self):
        mod = _import('config_secoes')
        assert hasattr(mod, 'aba_visualizar_logs')


# ── recuperacao_emergencia ─────────────────────────────────────────────────

class TestSmokeRecuperacaoEmergencia:
    def test_importa(self):
        mod = _import('recuperacao_emergencia')
        assert mod is not None

    def test_funcoes_publicas(self):
        mod = _import('recuperacao_emergencia')
        for fn in ('verificar_integridade', 'listar_backups_validos'):
            assert hasattr(mod, fn), f"Falta {fn}()"

    def test_callables(self):
        mod = _import('recuperacao_emergencia')
        assert callable(mod.verificar_integridade)
        assert callable(mod.listar_backups_validos)


# ── sincronizar_funcionarios_ponto ─────────────────────────────────────────

class TestSmokeSincronizarPonto:
    def test_importa(self):
        mod = _import('sincronizar_funcionarios_ponto')
        assert mod is not None

    def test_funcoes_publicas(self):
        mod = _import('sincronizar_funcionarios_ponto')
        for fn in ('sincronizar', 'listar_funcionarios_ativos'):
            assert hasattr(mod, fn), f"Falta {fn}()"

    def test_callables(self):
        mod = _import('sincronizar_funcionarios_ponto')
        assert callable(mod.sincronizar)


# ── analytics_modelos ──────────────────────────────────────────────────────

class TestSmokeAnalyticsModelos:
    def test_importa(self):
        mod = _import('analytics_modelos')
        assert mod is not None

    def test_tem_abas(self):
        mod = _import('analytics_modelos')
        assert hasattr(mod, 'aba_previsao_turnover')
        assert hasattr(mod, 'aba_sazonalidade_ia')

    def test_callables(self):
        mod = _import('analytics_modelos')
        assert callable(mod.aba_previsao_turnover)
        assert callable(mod.aba_sazonalidade_ia)


# ── caged ──────────────────────────────────────────────────────────────────

class TestSmokeCaged:
    def test_importa(self):
        mod = _import('caged')
        assert mod is not None

    def test_tem_funcoes(self):
        mod = _import('caged')
        assert hasattr(mod, 'aba_caged')
        assert hasattr(mod, 'gerar_txt_caged')

    def test_callables(self):
        mod = _import('caged')
        assert callable(mod.aba_caged)
        assert callable(mod.gerar_txt_caged)


# ── uploads_manager ────────────────────────────────────────────────────────

class TestSmokeUploadsManager:
    def test_importa(self):
        mod = _import('uploads_manager')
        assert mod is not None

    def test_funcoes_paths(self):
        mod = _import('uploads_manager')
        for fn in ('garantir_pastas_globais', 'pasta_uploads_ambiental',
                   'listar_pasta_funcionario'):
            assert hasattr(mod, fn), f"uploads_manager: falta {fn}()"

    def test_widget_painel_360(self):
        mod = _import('uploads_manager')
        assert hasattr(mod, 'widget_painel_360')
        assert callable(mod.widget_painel_360)


# ── relatorios_espelho ─────────────────────────────────────────────────────

class TestSmokeRelatoriosEspelho:
    def test_importa(self):
        mod = _import('relatorios_espelho')
        assert mod is not None

    def test_tem_secao(self):
        mod = _import('relatorios_espelho')
        assert hasattr(mod, '_secao_espelho_ponto')

    def test_tem_gerador_pdf(self):
        mod = _import('relatorios_espelho')
        assert hasattr(mod, '_gerar_pdf_espelho')
