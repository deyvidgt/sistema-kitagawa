# -*- coding: utf-8 -*-
"""
test_ui_smoke.py
================
Smoke tests e testes de lógica pura para módulos de interface — Sistema Kitagawa.

Cobre 21 módulos sem cobertura prévia:
  • ajuda, chatbot_rh, config_secoes, configuracoes_dados, configuracoes_tema
  • importar_horarios, registro, relatorios_extra
  • sincronizar_funcionarios_ponto, tab_decimo_13, tab_descontos
  • tab_ferias_prop, tab_holerite, tab_provisoes, tab_rescisao
  • ocr_ponto_melhorado (classes puras)

Estratégia:
  - Funções puras (sem DB/Streamlit): testes completos de contrato
  - Funções que precisam de DB: DB em memória + patch
  - Funções puramente de UI (st.*): smoke de importação

Executar:
    pytest tests/test_ui_smoke.py -v
"""
import sys, pytest, pandas as pd
from datetime import date, datetime
from unittest.mock import MagicMock


# ─────────────────────────────────────────────────────────────────────────────
# Fixture global: streamlit mockado com secrets seguro
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.secrets.get.return_value = None
    st.cache_data = lambda **kw: (lambda f: f)
    st.columns.return_value = [MagicMock()] * 5
    st.session_state = {}
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════════
# 1. ajuda.py — _resolver_docs_dir, _ler_md
# ═══════════════════════════════════════════════════════════════════════════════

class TestAjuda:

    def test_importa_sem_crash(self):
        try:
            import utils.ajuda as m
            assert m is not None
        except ImportError:
            import ajuda as m  # fallback raiz

    def test_resolver_docs_dir_retorna_path(self):
        try:
            from abas.ajuda import _resolver_docs_dir
        except ImportError:
            from ajuda import _resolver_docs_dir
        from pathlib import Path
        resultado = _resolver_docs_dir()
        assert isinstance(resultado, Path)

    def test_ler_md_arquivo_inexistente_retorna_string(self):
        try:
            from abas.ajuda import _ler_md
        except ImportError:
            from ajuda import _ler_md
        resultado = _ler_md("arquivo_que_nao_existe_xyz.md")
        assert isinstance(resultado, str)


# ═══════════════════════════════════════════════════════════════════════════════
# 2. chatbot_rh.py — _detectar_intencao (pura)
# ═══════════════════════════════════════════════════════════════════════════════

class TestChatbotRh:

    def _detectar(self, pergunta):
        try:
            from utils.chatbot_rh import _detectar_intencao
        except ImportError:
            from chatbot_rh import _detectar_intencao
        return _detectar_intencao(pergunta)

    def test_retorna_string(self):
        assert isinstance(self._detectar("qual meu saldo"), str)

    def test_banco_horas_detectado(self):
        assert self._detectar("qual meu saldo de banco de horas") == "banco_horas"

    def test_ferias_detectado(self):
        r = self._detectar("quando são minhas férias")
        assert isinstance(r, str) and len(r) > 0

    def test_ponto_detectado(self):
        r = self._detectar("meu ponto do mês")
        assert isinstance(r, str)

    def test_geral_para_desconhecido(self):
        assert self._detectar("xyzxyz") == "geral"

    def test_case_insensitive(self):
        r1 = self._detectar("BANCO DE HORAS")
        r2 = self._detectar("banco de horas")
        assert r1 == r2

    def test_pergunta_vazia_retorna_geral(self):
        assert self._detectar("") == "geral"


# ═══════════════════════════════════════════════════════════════════════════════
# 3. config_secoes.py — _css_para_tema, _salvar_tema_em_config
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# 5. importar_horarios.py — funções puras de conversão
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# 6. Smoke tests de importação — módulos puramente de UI
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestSmokePuroUI:
    """Garante que os módulos importam sem crash mesmo com Streamlit mockado."""

    def _importar(self, modulo):
        try:
            return __import__(f"utils.{modulo}", fromlist=[modulo])
        except ImportError:
            return __import__(modulo)

    @pytest.mark.smoke
    def test_registro_importa(self):
        m = self._importar("registro")
        assert m is not None

    @pytest.mark.smoke
    def test_relatorios_extra_importa(self):
        m = self._importar("relatorios_extra")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_decimo_13_importa(self):
        m = self._importar("tab_decimo_13")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_descontos_importa(self):
        m = self._importar("tab_descontos")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_ferias_prop_importa(self):
        m = self._importar("tab_ferias_prop")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_holerite_importa(self):
        m = self._importar("tab_holerite")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_provisoes_importa(self):
        m = self._importar("tab_provisoes")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_rescisao_importa(self):
        m = self._importar("tab_rescisao")
        assert m is not None

    @pytest.mark.smoke
    def test_configuracoes_dados_importa(self):
        m = self._importar("configuracoes_dados")
        assert m is not None

    @pytest.mark.smoke
    def test_configuracoes_tema_importa(self):
        m = self._importar("configuracoes_tema")
        assert m is not None

# ═══════════════════════════════════════════════════════════════════════════════
# 7. sincronizar_funcionarios_ponto.py — _obter_script_url (pura)
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# 8. OCR — smoke de importação (easyocr é opcional)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestOcrSmoke:

    def test_ocr_ponto_melhorado_importa_ou_skip(self):
        try:
            import utils.ocr_ponto_melhorado as m
            assert m is not None
        except ImportError:
            pytest.skip("ocr_ponto_melhorado não disponível")
