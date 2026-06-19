# -*- coding: utf-8 -*-
"""
test_ajuda_secoes.py
=====================
Testes para as seções da Central de Ajuda — verifica que os .md
estão registrados, carregáveis e têm conteúdo mínimo.
"""
import os
import pytest
import sys
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    if "streamlit" not in sys.modules:
        st = MagicMock()
        st.cache_data = lambda **kw: (lambda f: f)
        monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════
# Estrutura de grupos e seções
# ═══════════════════════════════════════════════════════════════════════════

class TestGruposSecoes:

    def test_grupos_e_dict(self):
        from ajuda import GRUPOS
        assert isinstance(GRUPOS, dict)
        assert len(GRUPOS) > 0

    def test_todas_secoes_nao_vazio(self):
        from ajuda import TODAS_SECOES
        assert len(TODAS_SECOES) > 0

    def test_sem_secao_duplicada(self):
        from ajuda import TODAS_SECOES
        assert len(TODAS_SECOES) == len(set(TODAS_SECOES))

    def test_secao_custo_equipe_registrada(self):
        from ajuda import TODAS_SECOES
        assert "🏭 Custo por Equipe" in TODAS_SECOES

    def test_secao_aniversariantes_registrada(self):
        from ajuda import TODAS_SECOES
        assert "🎂 Aniversariantes" in TODAS_SECOES

    def test_secao_alertas_ferias_registrada(self):
        from ajuda import TODAS_SECOES
        assert "💬 Alertas de Férias (WhatsApp)" in TODAS_SECOES

    def test_secao_comparativo_folha_registrada(self):
        from ajuda import TODAS_SECOES
        assert "📊 Comparativo de Folha" in TODAS_SECOES


# ═══════════════════════════════════════════════════════════════════════════
# Mapeamento para arquivos .md
# ═══════════════════════════════════════════════════════════════════════════

class TestMapeamentoArquivos:

    def test_custo_equipe_tem_arquivo(self):
        from ajuda import _SECAO_PARA_ARQUIVO
        assert "🏭 Custo por Equipe" in _SECAO_PARA_ARQUIVO
        assert _SECAO_PARA_ARQUIVO["🏭 Custo por Equipe"].endswith(".md")

    def test_aniversariantes_tem_arquivo(self):
        from ajuda import _SECAO_PARA_ARQUIVO
        assert "🎂 Aniversariantes" in _SECAO_PARA_ARQUIVO

    def test_alertas_ferias_tem_arquivo(self):
        from ajuda import _SECAO_PARA_ARQUIVO
        assert "💬 Alertas de Férias (WhatsApp)" in _SECAO_PARA_ARQUIVO

    def test_todo_mapeamento_aponta_para_md(self):
        from ajuda import _SECAO_PARA_ARQUIVO
        for secao, arquivo in _SECAO_PARA_ARQUIVO.items():
            assert arquivo.endswith(".md"), f"'{secao}' não aponta para .md"


# ═══════════════════════════════════════════════════════════════════════════
# Arquivos .md existem no disco
# ═══════════════════════════════════════════════════════════════════════════

class TestArquivosMdExistem:
    _TESTS = os.path.dirname(os.path.abspath(__file__))
    _ROOT  = os.path.dirname(_TESTS)           # programa/
    _DOCS  = os.path.join(_ROOT, "docs", "ajuda")

    def _existe(self, nome: str) -> bool:
        for base in (self._TESTS, self._ROOT, self._DOCS):
            if os.path.isfile(os.path.join(base, nome)):
                return True
        return False

    def test_custo_por_equipe_md_existe(self):
        assert self._existe("Custo_por_Equipe.md")

    def test_aniversariantes_md_existe(self):
        assert self._existe("Aniversariantes.md")

    def test_alertas_whatsapp_md_existe(self):
        assert self._existe("Alertas_WhatsApp.md")

    def test_pagamentos_trabalhistas_md_existe(self):
        assert self._existe("Pagamentos_e_Trabalhistas.md")


# ═══════════════════════════════════════════════════════════════════════════
# Conteúdo mínimo dos novos .md
# ═══════════════════════════════════════════════════════════════════════════

class TestConteudoMd:
    _TESTS = os.path.dirname(os.path.abspath(__file__))
    _ROOT  = os.path.dirname(_TESTS)
    _DOCS  = os.path.join(_ROOT, "docs", "ajuda")

    def _ler(self, nome: str) -> str:
        for base in (self._TESTS, self._ROOT, self._DOCS):
            path = os.path.join(base, nome)
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    return f.read()
        return ""

    def test_custo_equipe_tem_conteudo(self):
        src = self._ler("Custo_por_Equipe.md")
        assert len(src) > 200
        assert "equipe" in src.lower()

    def test_custo_equipe_tem_secoes(self):
        src = self._ler("Custo_por_Equipe.md")
        assert "##" in src  # pelo menos um cabeçalho

    def test_aniversariantes_tem_conteudo(self):
        src = self._ler("Aniversariantes.md")
        assert len(src) > 200
        assert "aniversar" in src.lower()

    def test_alertas_whatsapp_tem_conteudo(self):
        src = self._ler("Alertas_WhatsApp.md")
        assert len(src) > 200
        assert "férias" in src.lower() or "ferias" in src.lower()

    def test_alertas_whatsapp_menciona_clt(self):
        src = self._ler("Alertas_WhatsApp.md")
        assert "CLT" in src or "137" in src

    def test_pagamentos_menciona_comparativo(self):
        src = self._ler("Pagamentos_e_Trabalhistas.md")
        assert "comparativo" in src.lower() or "custo por equipe" in src.lower()


# ═══════════════════════════════════════════════════════════════════════════
# Mapeamento para abas do sistema
# ═══════════════════════════════════════════════════════════════════════════

class TestSecaoParaAba:

    def test_custo_equipe_mapeado(self):
        from ajuda import SECAO_PARA_ABA
        assert "🏭 Custo por Equipe" in SECAO_PARA_ABA

    def test_aniversariantes_mapeado(self):
        from ajuda import SECAO_PARA_ABA
        assert "🎂 Aniversariantes" in SECAO_PARA_ABA

    def test_alertas_ferias_mapeado(self):
        from ajuda import SECAO_PARA_ABA
        assert "💬 Alertas de Férias (WhatsApp)" in SECAO_PARA_ABA

    def test_custo_equipe_hint_registrado(self):
        from ajuda import _SECAO_HINT
        assert "🏭 Custo por Equipe" in _SECAO_HINT

    def test_aniversariantes_hint_registrado(self):
        from ajuda import _SECAO_HINT
        assert "🎂 Aniversariantes" in _SECAO_HINT

    def test_alertas_ferias_hint_registrado(self):
        from ajuda import _SECAO_HINT
        assert "💬 Alertas de Férias (WhatsApp)" in _SECAO_HINT


# ═══════════════════════════════════════════════════════════════════════════
# SECOES dict carrega corretamente
# ═══════════════════════════════════════════════════════════════════════════

class TestSecoesDict:

    def test_secoes_e_dict(self):
        from ajuda import SECOES
        assert isinstance(SECOES, dict)

    def test_secoes_nao_vazio(self):
        from ajuda import SECOES
        assert len(SECOES) > 0

    def test_secao_custo_equipe_tem_conteudo(self):
        from ajuda import SECOES
        if "🏭 Custo por Equipe" in SECOES:
            assert len(SECOES["🏭 Custo por Equipe"]) > 10

    def test_todas_secoes_tem_conteudo_ou_placeholder(self):
        from ajuda import SECOES
        for titulo, conteudo in SECOES.items():
            assert isinstance(conteudo, str), f"'{titulo}' não é string"
