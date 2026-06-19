# -*- coding: utf-8 -*-
"""tests/test_configuracoes.py — Testes para abas/configuracoes.py e config_secoes.py"""
import pytest
from unittest.mock import patch, MagicMock


# ── _css_para_tema ────────────────────────────────────────────────────────

class TestCssParaTema:
    def test_retorna_string_com_style(self):
        from abas.config_secoes import _css_para_tema
        css = _css_para_tema({"--bg-primary": "#fff", "--text-primary": "#000"})
        assert "<style>" in css
        assert "--bg-primary" in css
        assert "#fff" in css

    def test_todas_vars_presentes(self):
        from abas.config_secoes import _css_para_tema
        vars_dict = {"--a": "red", "--b": "blue", "--c": "green"}
        css = _css_para_tema(vars_dict)
        for k, v in vars_dict.items():
            assert k in css
            assert v in css

    def test_dict_vazio_retorna_style_vazio(self):
        from abas.config_secoes import _css_para_tema
        css = _css_para_tema({})
        assert "<style>" in css


# ── _TEMAS ────────────────────────────────────────────────────────────────

class TestTemas:
    def test_tem_tema_claro(self):
        from abas.config_secoes import _TEMAS
        assert any("Claro" in k or "claro" in k.lower() for k in _TEMAS)

    def test_tem_tema_escuro(self):
        from abas.config_secoes import _TEMAS
        assert any("Escuro" in k or "escuro" in k.lower() for k in _TEMAS)

    def test_cada_tema_tem_bg_primary(self):
        from abas.config_secoes import _TEMAS
        for nome, vars_dict in _TEMAS.items():
            assert "--bg-primary" in vars_dict, f"{nome} deve ter --bg-primary"

    def test_cada_tema_tem_text_primary(self):
        from abas.config_secoes import _TEMAS
        for nome, vars_dict in _TEMAS.items():
            assert "--text-primary" in vars_dict, f"{nome} deve ter --text-primary"


# ── _TEMA_CONFIG_MAP ──────────────────────────────────────────────────────

class TestTemaConfigMap:
    def test_temas_consistentes_com_temas_dict(self):
        from abas.config_secoes import _TEMAS, _TEMA_CONFIG_MAP
        for tema in _TEMAS:
            assert tema in _TEMA_CONFIG_MAP, f"{tema} deve estar no _TEMA_CONFIG_MAP"

    def test_cada_entrada_tem_5_campos(self):
        from abas.config_secoes import _TEMA_CONFIG_MAP
        for nome, valores in _TEMA_CONFIG_MAP.items():
            assert len(valores) == 5, f"{nome} deve ter (base, primary, bg, bg2, text)"

    def test_base_e_light_ou_dark(self):
        from abas.config_secoes import _TEMA_CONFIG_MAP
        for nome, (base, *_) in _TEMA_CONFIG_MAP.items():
            assert base in ("light", "dark"), f"{nome}: base deve ser 'light' ou 'dark'"


# ── _aplicar_tema_css ─────────────────────────────────────────────────────

class TestAplicarTemaCss:
    def test_nao_lanca_com_tema_valido(self):
        mock_st = MagicMock()
        # ✅ FIX: atribuir um dict literal e depois sobrescrever .get levanta
        # AttributeError ("'dict' object attribute 'get' is read-only").
        # Solução: usar um MagicMock para session_state e configurar .get.
        _dados = {"_tema_kitagawa": "🌞 Claro"}
        mock_st.session_state = MagicMock()
        mock_st.session_state.get = lambda k, d=None: _dados.get(k, d)
        mock_st.session_state.__getitem__ = lambda self, k: _dados[k]
        mock_st.session_state.__contains__ = lambda self, k: k in _dados
        with patch("abas.config_secoes.st", mock_st):
            from abas.config_secoes import _aplicar_tema_css
            _aplicar_tema_css()  # não deve lançar

    def test_nao_lanca_com_tema_invalido(self):
        mock_st = MagicMock()
        mock_st.session_state.get = lambda k, d=None: "tema_que_nao_existe"
        with patch("abas.config_secoes.st", mock_st):
            from abas.config_secoes import _aplicar_tema_css
            _aplicar_tema_css()  # não deve lançar


# ── _CONFIG_TOML_TEMPLATE ─────────────────────────────────────────────────

class TestConfigTomlTemplate:
    def test_template_tem_secoes_obrigatorias(self):
        from abas.config_secoes import _CONFIG_TOML_TEMPLATE
        assert "[server]" in _CONFIG_TOML_TEMPLATE
        assert "[theme]" in _CONFIG_TOML_TEMPLATE
        assert "[browser]" in _CONFIG_TOML_TEMPLATE

    def test_template_tem_placeholders(self):
        from abas.config_secoes import _CONFIG_TOML_TEMPLATE
        assert "{base}" in _CONFIG_TOML_TEMPLATE
        assert "{primary}" in _CONFIG_TOML_TEMPLATE
        assert "{bg}" in _CONFIG_TOML_TEMPLATE

    def test_formatacao_funciona(self):
        from abas.config_secoes import _CONFIG_TOML_TEMPLATE
        resultado = _CONFIG_TOML_TEMPLATE.format(
            base="light", primary="#ff0000",
            bg="#ffffff", bg2="#f0f0f0", text="#000000"
        )
        assert "#ff0000" in resultado
        assert "#ffffff" in resultado


# ── _salvar_tema_em_config ────────────────────────────────────────────────

class TestSalvarTemaEmConfig:
    def test_tema_invalido_nao_lanca(self):
        mock_st = MagicMock()
        with patch("abas.config_secoes.st", mock_st):
            from abas.config_secoes import _salvar_tema_em_config
            _salvar_tema_em_config("tema_inexistente")
            mock_st.error.assert_called_once()

    def test_tema_valido_tenta_escrever(self):
        import tempfile, os
        mock_st = MagicMock()
        with tempfile.TemporaryDirectory() as tmpdir:
            config_dir = os.path.join(tmpdir, ".streamlit")
            with patch("abas.config_secoes.st", mock_st), \
                 patch("os.path.dirname", return_value=tmpdir), \
                 patch("os.path.abspath", return_value=tmpdir):
                from abas.config_secoes import _salvar_tema_em_config
                _salvar_tema_em_config("🌞 Claro")
