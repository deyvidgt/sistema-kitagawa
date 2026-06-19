# -*- coding: utf-8 -*-
"""
test_smoke_modulos_restantes.py
================================
Smoke tests para os 10 módulos com aba_ ainda sem cobertura.
Verifica import, exportação de funções e que callables existem.
"""
from __future__ import annotations
import sys
import importlib
import pytest
from unittest.mock import MagicMock, patch

# ── Mock global ─────────────────────────────────────────────────────────────
_st = MagicMock()
_st.session_state = {}
_st.sidebar = MagicMock()

_MOCKS = {
    'streamlit': _st,
    'streamlit.components.v1': MagicMock(),
    'pandas': MagicMock(),
    'plotly': MagicMock(),
    'plotly.graph_objects': MagicMock(),
    'plotly.express': MagicMock(),
    'fpdf': MagicMock(),
    'openpyxl': MagicMock(),
    'sklearn': MagicMock(),
    'sklearn.ensemble': MagicMock(),
    'sklearn.preprocessing': MagicMock(),
    'anthropic': MagicMock(),
    'easyocr': MagicMock(),
    'cv2': MagicMock(),
    'PIL': MagicMock(),
    'PIL.Image': MagicMock(),
    'numpy': MagicMock(),
}


def _imp(modulo: str):
    with patch.dict('sys.modules', _MOCKS):
        sys.modules.pop(modulo, None)
        return importlib.import_module(modulo)


# ── config_secoes ────────────────────────────────────────────────────────────

class TestSmokeConfigSecoes:
    def test_importa(self):       assert _imp('config_secoes') is not None
    def test_tem_aba_logs(self):  assert hasattr(_imp('config_secoes'), 'aba_visualizar_logs')
    def test_callable(self):      assert callable(_imp('config_secoes').aba_visualizar_logs)


# ── sincronizar_funcionarios_ponto ───────────────────────────────────────────

class TestSmokeSincronizarFuncPonto:
    def test_importa(self):
        assert _imp('sincronizar_funcionarios_ponto') is not None

    def test_funcoes_principais(self):
        m = _imp('sincronizar_funcionarios_ponto')
        for fn in ('sincronizar', 'listar_funcionarios_ativos', 'buscar_registros_pendentes'):
            assert hasattr(m, fn), f"Falta {fn}"

    def test_callables(self):
        m = _imp('sincronizar_funcionarios_ponto')
        assert callable(m.sincronizar)
        assert callable(m.listar_funcionarios_ativos)


# ── vencimentos ──────────────────────────────────────────────────────────────

class TestSmokeVencimentos:
    def test_importa(self):         assert _imp('vencimentos') is not None
    def test_tem_aba(self):         assert hasattr(_imp('vencimentos'), 'aba_vencimentos')
    def test_callable(self):        assert callable(_imp('vencimentos').aba_vencimentos)
    def test_tem_coletar_todos(self):
        assert hasattr(_imp('vencimentos'), '_coletar_todos')
    def test_limite_dias(self):
        m = _imp('vencimentos')
        assert hasattr(m, '_LIMITE_DIAS')
        assert isinstance(m._LIMITE_DIAS, int) and m._LIMITE_DIAS > 0


# ── recuperacao_emergencia ───────────────────────────────────────────────────

class TestSmokeRecuperacaoEmergencia:
    def test_importa(self):
        assert _imp('recuperacao_emergencia') is not None

    def test_funcoes_publicas(self):
        m = _imp('recuperacao_emergencia')
        for fn in ('verificar_integridade', 'listar_backups_validos',
                   'verificar_backup', 'restaurar_ultimo_valido'):
            assert hasattr(m, fn), f"Falta {fn}"

    def test_callables(self):
        m = _imp('recuperacao_emergencia')
        assert callable(m.verificar_integridade)
        assert callable(m.listar_backups_validos)


# ── escala ───────────────────────────────────────────────────────────────────

class TestSmokeEscala:
    def test_importa(self):    assert _imp('escala') is not None
    def test_tem_aba(self):    assert hasattr(_imp('escala'), 'aba_escala')
    def test_callable(self):   assert callable(_imp('escala').aba_escala)

    def test_tem_modulo_completo(self):
        m = _imp('escala')
        assert m is not None


# ── convocacao_urgencia ──────────────────────────────────────────────────────

class TestSmokeConvocacaoUrgencia:
    def test_importa(self):  assert _imp('convocacao_urgencia') is not None
    def test_tem_aba(self):  assert hasattr(_imp('convocacao_urgencia'), 'aba_convocacao_urgencia')
    def test_callable(self): assert callable(_imp('convocacao_urgencia').aba_convocacao_urgencia)


# ── caged ─────────────────────────────────────────────────────────────────────

class TestSmokeCaged:
    def test_importa(self): assert _imp('caged') is not None

    def test_funcoes(self):
        m = _imp('caged')
        assert hasattr(m, 'aba_caged')
        assert hasattr(m, 'gerar_txt_caged')
        assert hasattr(m, 'gerar_excel_conferencia')

    def test_callables(self):
        m = _imp('caged')
        assert callable(m.aba_caged)
        assert callable(m.gerar_txt_caged)


# ── pcmso ─────────────────────────────────────────────────────────────────────

class TestSmokePcmso:
    def test_importa(self):  assert _imp('pcmso') is not None
    def test_tem_aba(self):  assert hasattr(_imp('pcmso'), 'aba_pcmso')
    def test_callable(self): assert callable(_imp('pcmso').aba_pcmso)


# ── analytics_modelos ─────────────────────────────────────────────────────────

class TestSmokeAnalyticsModelos:
    def test_importa(self): assert _imp('analytics_modelos') is not None

    def test_tem_abas(self):
        m = _imp('analytics_modelos')
        assert hasattr(m, 'aba_previsao_turnover')
        assert hasattr(m, 'aba_sazonalidade_ia')

    def test_callables(self):
        m = _imp('analytics_modelos')
        assert callable(m.aba_previsao_turnover)
        assert callable(m.aba_sazonalidade_ia)


# ── app ───────────────────────────────────────────────────────────────────────
# app.py é o entry-point — testar só que importa sem crash

class TestSmokeApp:
    import pathlib as _pl
    _APP = str(_pl.Path(__file__).resolve().parent.parent / "app.py")

    def test_modulo_e_arquivo_python_valido(self):
        import ast
        codigo = open(self._APP, encoding='utf-8').read()
        tree = ast.parse(codigo)
        assert tree is not None

    def test_tem_funcao_main(self):
        import ast
        codigo = open(self._APP, encoding='utf-8').read()
        fns = [n.name for n in ast.walk(ast.parse(codigo))
               if isinstance(n, ast.FunctionDef)]
        assert 'main' in fns, "app.py não tem função main()"

    def test_define_rotas(self):
        codigo = open(self._APP, encoding='utf-8').read()
        assert '_ROTAS' in codigo or '_lazy' in codigo
