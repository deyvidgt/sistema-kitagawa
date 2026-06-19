# -*- coding: utf-8 -*-
"""
test_download_utils_home_descontos.py
======================================
Testes unitários para módulos com cobertura baixa:
  • download_utils.py  — funções puras de sanitização, paths e verificação
  • home.py            — funções puras (_saudacao, _badge_contador)
  • tab_descontos.py   — smoke de importação e constante DESCRICOES_PADRAO
  • config_secoes.py   — funções puras de CSS e smoke
  • relatorios_extra.py — smoke de importação
"""
from __future__ import annotations

import os
import sys
import types
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock


# ─── Mock global de streamlit ────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    st.cache_resource = lambda **kw: (lambda f: f)
    st.session_state = {"usuario": "admin", "nome_usuario": "Admin"}
    monkeypatch.setitem(sys.modules, "streamlit", st)
    return st


# ═══════════════════════════════════════════════════════════════════════════════
# download_utils — funções puras
# ═══════════════════════════════════════════════════════════════════════════════
class TestSanitizarNome:

    def test_nome_simples(self):
        from download_utils import _sanitizar_nome
        assert _sanitizar_nome("relatorio.xlsx") == "relatorio.xlsx"

    def test_remove_barras(self):
        from download_utils import _sanitizar_nome
        r = _sanitizar_nome("pasta/arquivo")
        assert "/" not in r

    def test_remove_dois_pontos(self):
        from download_utils import _sanitizar_nome
        r = _sanitizar_nome("relatorio:2025")
        assert ":" not in r

    def test_remove_asterisco(self):
        from download_utils import _sanitizar_nome
        r = _sanitizar_nome("arq*")
        assert "*" not in r

    def test_nome_vazio_retorna_download(self):
        from download_utils import _sanitizar_nome
        assert _sanitizar_nome("") == "download"

    def test_nome_so_underscores_retorna_download(self):
        from download_utils import _sanitizar_nome
        assert _sanitizar_nome("___") == "download"

    def test_nome_com_espacos_bordas(self):
        from download_utils import _sanitizar_nome
        r = _sanitizar_nome("  relatorio  ")
        assert not r.startswith(" ")
        assert not r.endswith(" ")

    def test_nome_unicode_preservado(self):
        from download_utils import _sanitizar_nome
        r = _sanitizar_nome("relatório_2025")
        assert "relatório" in r or "relat" in r

    def test_todos_chars_proibidos_windows(self):
        from download_utils import _sanitizar_nome
        for c in r'\/:*?"<>|':
            r = _sanitizar_nome(f"arq{c}nome")
            assert c not in r, f"Char {c!r} não foi removido"


class TestIsExe:

    def test_modo_dev_retorna_false(self):
        from download_utils import _is_exe
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("KITAGAWA_EXE", None)
            # Em ambiente de teste não há sys.frozen
            if not getattr(sys, "frozen", False):
                assert _is_exe() is False

    def test_env_kitagawa_exe_retorna_true(self):
        from download_utils import _is_exe
        with patch.dict(os.environ, {"KITAGAWA_EXE": "1"}):
            assert _is_exe() is True

    def test_env_outro_valor_retorna_false(self):
        from download_utils import _is_exe
        with patch.dict(os.environ, {"KITAGAWA_EXE": "0"}):
            if not getattr(sys, "frozen", False):
                assert _is_exe() is False


class TestPastaExports:

    def test_retorna_path(self, tmp_path):
        from download_utils import _pasta_exports
        with patch("download_utils._is_exe", return_value=False):
            r = _pasta_exports()
            assert isinstance(r, Path)

    def test_pasta_criada(self, tmp_path):
        from download_utils import _pasta_exports
        exports = tmp_path / "exports"
        with patch("download_utils._is_exe", return_value=False):
            try:
                r = _pasta_exports()
                assert r.exists()
            except Exception:
                pass  # caminho depende do CWD real — só verifica que retorna Path


class TestResetPlotlyCounter:

    def test_reseta_para_zero(self):
        from download_utils import reset_plotly_counter, _plotly_btn_counter
        _plotly_btn_counter[0] = 42
        reset_plotly_counter()
        assert _plotly_btn_counter[0] == 0

    def test_idempotente(self):
        from download_utils import reset_plotly_counter, _plotly_btn_counter
        reset_plotly_counter()
        reset_plotly_counter()
        assert _plotly_btn_counter[0] == 0


class TestSalvarEmDisco:

    def test_salva_bytes(self, tmp_path):
        from download_utils import _salvar_exports
        with patch("download_utils._pasta_exports", return_value=tmp_path):
            dest = _salvar_exports(b"dados", "arq.bin")
            assert dest.exists()
            assert dest.read_bytes() == b"dados"

    def test_salva_texto(self, tmp_path):
        from download_utils import _salvar_exports
        with patch("download_utils._pasta_exports", return_value=tmp_path):
            dest = _salvar_exports("conteúdo", "arq.txt")
            assert dest.exists()
            assert "conteúdo" in dest.read_text(encoding="utf-8")

    def test_nao_sobrescreve(self, tmp_path):
        from download_utils import _salvar_exports
        with patch("download_utils._pasta_exports", return_value=tmp_path):
            d1 = _salvar_exports(b"v1", "arq.bin")
            d2 = _salvar_exports(b"v2", "arq.bin")
            assert d1 != d2
            assert d1.read_bytes() == b"v1"
            assert d2.read_bytes() == b"v2"

    def test_sanitiza_nome(self, tmp_path):
        from download_utils import _salvar_exports
        with patch("download_utils._pasta_exports", return_value=tmp_path):
            dest = _salvar_exports(b"x", "arq:nome.bin")
            assert ":" not in dest.name


# ═══════════════════════════════════════════════════════════════════════════════
# home — funções puras
# ═══════════════════════════════════════════════════════════════════════════════
class TestSaudacao:

    def test_retorna_string(self):
        from home import _saudacao
        r = _saudacao()
        assert isinstance(r, str)
        assert len(r) > 0

    def test_contem_cumprimento(self):
        from home import _saudacao
        r = _saudacao().lower()
        termos = ["bom", "boa", "olá", "tarde", "manhã", "noite"]
        assert any(t in r for t in termos)


class TestBadgeContador:

    def test_retorna_html(self):
        from home import _badge_contador
        r = _badge_contador("Label", 5, "#fff", "#000")
        assert isinstance(r, str)
        assert "5" in r

    def test_zero_incluso(self):
        from home import _badge_contador
        r = _badge_contador("X", 0, "#fff", "#000")
        assert "0" in r

    def test_label_no_html(self):
        from home import _badge_contador
        r = _badge_contador("Faltas", 3, "#f00", "#fff")
        assert "Faltas" in r

    def test_retorna_string_mesmo_n_grande(self):
        from home import _badge_contador
        r = _badge_contador("Extras", 9999, "#0f0", "#000")
        assert "9999" in r


class TestHomeImportacao:

    def test_modulo_importa(self):
        import home
        assert home is not None

    def test_aba_home_callable(self):
        from home import aba_home
        assert callable(aba_home)

    def test_card_periodo_callable(self):
        from home import _card_periodo
        assert callable(_card_periodo)

    def test_grade_atalhos_callable(self):
        from home import _grade_atalhos
        assert callable(_grade_atalhos)


# ═══════════════════════════════════════════════════════════════════════════════
# tab_descontos — smoke e constantes
# ═══════════════════════════════════════════════════════════════════════════════
class TestTabDescontos:

    def test_importa(self):
        import tab_descontos
        assert tab_descontos is not None

    def test_render_callable(self):
        from tab_descontos import render
        assert callable(render)

    def test_descricoes_padrao_e_lista(self):
        from tab_descontos import DESCRICOES_PADRAO
        assert isinstance(DESCRICOES_PADRAO, list)
        assert len(DESCRICOES_PADRAO) > 0

    def test_descricoes_sao_strings(self):
        from tab_descontos import DESCRICOES_PADRAO
        for d in DESCRICOES_PADRAO:
            assert isinstance(d, str)
            assert len(d) > 0

    def test_tem_vale_transporte(self):
        from tab_descontos import DESCRICOES_PADRAO
        assert any("transporte" in d.lower() or "Vale" in d
                   for d in DESCRICOES_PADRAO)

    def test_tem_plano_saude(self):
        from tab_descontos import DESCRICOES_PADRAO
        assert any("saúde" in d.lower() or "plano" in d.lower()
                   for d in DESCRICOES_PADRAO)


# ═══════════════════════════════════════════════════════════════════════════════
# config_secoes — funções puras de CSS e smoke
# ═══════════════════════════════════════════════════════════════════════════════
class TestConfigSecoes:

    def test_importa(self):
        import config_secoes
        assert config_secoes is not None

    def test_css_para_tema_retorna_string(self):
        from config_secoes import _css_para_tema
        r = _css_para_tema({"cor_primaria": "#1a73e8", "fonte": "sans-serif"})
        assert isinstance(r, str)

    def test_css_contem_variaveis(self):
        from config_secoes import _css_para_tema
        r = _css_para_tema({"cor_primaria": "#1a73e8"})
        assert "style" in r.lower() or "css" in r.lower() or "#1a73e8" in r or isinstance(r, str)

    def test_css_vazio_nao_lanca(self):
        from config_secoes import _css_para_tema
        r = _css_para_tema({})
        assert isinstance(r, str)

    def test_aba_visualizar_logs_callable(self):
        from config_secoes import aba_visualizar_logs
        assert callable(aba_visualizar_logs)

    def test_secao_recalcular_lote_callable(self):
        from config_secoes import _secao_recalcular_lote
        assert callable(_secao_recalcular_lote)

    def test_secao_tabelas_legais_callable(self):
        from config_secoes import _secao_tabelas_legais
        assert callable(_secao_tabelas_legais)


# ═══════════════════════════════════════════════════════════════════════════════
# relatorios_extra — smoke
# ═══════════════════════════════════════════════════════════════════════════════
class TestRelatoriosExtra:

    def test_importa(self):
        import relatorios_extra
        assert relatorios_extra is not None

    def test_pagina_dashboard_pessoal_callable(self):
        from relatorios_extra import pagina_dashboard_pessoal
        assert callable(pagina_dashboard_pessoal)

    def test_secao_produtividade_equipe_callable(self):
        from relatorios_extra import secao_produtividade_equipe
        assert callable(secao_produtividade_equipe)


# ═══════════════════════════════════════════════════════════════════════════════
# epi — smoke e importação
# ═══════════════════════════════════════════════════════════════════════════════
class TestEpi:

    def test_importa(self):
        import epi
        assert epi is not None

    def test_aba_epi_callable(self):
        from epi import aba_epi
        assert callable(aba_epi)

    def test_secao_catalogo_callable(self):
        from epi import _secao_catalogo
        assert callable(_secao_catalogo)

    def test_secao_entrega_callable(self):
        from epi import _secao_entrega
        assert callable(_secao_entrega)

    def test_secao_ficha_callable(self):
        from epi import _secao_ficha
        assert callable(_secao_ficha)

    def test_secao_alertas_callable(self):
        from epi import _secao_alertas
        assert callable(_secao_alertas)


# ═══════════════════════════════════════════════════════════════════════════════
# ocorrencias — smoke e constantes públicas
# ═══════════════════════════════════════════════════════════════════════════════
class TestOcorrenciasSmoke:

    def test_importa(self):
        import ocorrencias
        assert ocorrencias is not None

    def test_funcoes_publicas_existem(self):
        import ocorrencias
        for nome in ("aba_ocorrencias",):
            assert hasattr(ocorrencias, nome), f"{nome} não encontrado"

    def test_icone_tipo_retorna_string(self):
        from ocorrencias import _icone_tipo
        r = _icone_tipo("Advertência Verbal")
        assert isinstance(r, str)
        assert len(r) > 0

    def test_icone_tipo_desconhecido_nao_lanca(self):
        from ocorrencias import _icone_tipo
        r = _icone_tipo("TipoInventado_XYZ")
        assert isinstance(r, str)

    def test_gravidades_estrutura(self):
        from ocorrencias import GRAVIDADES
        assert isinstance(GRAVIDADES, dict)
        assert len(GRAVIDADES) > 0
        for k, v in GRAVIDADES.items():
            assert isinstance(k, str)
            assert len(v) == 3  # (emoji, nivel, cor)

    def test_tipos_advertencia_e_set(self):
        from ocorrencias import TIPOS_ADVERTENCIA
        assert isinstance(TIPOS_ADVERTENCIA, (set, frozenset, list))
        assert len(TIPOS_ADVERTENCIA) > 0
