# -*- coding: utf-8 -*-
"""
test_pastas_globais.py
=======================
Testes para as novas pastas globais de exports/:
  CNH, Folha de Ponto, Guia do FGTS, Ordem de Serviço, Periódicos.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **k: (lambda f: f)
    st.session_state = {}
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes e categorias
# ═══════════════════════════════════════════════════════════════════════════════
class TestCategoriasAtualizadas:

    def test_novas_categorias_em_funcionario(self):
        from uploads_manager import CATEGORIAS_FUNCIONARIO
        novas = ["CNH", "folha de ponto", "GUIA DO FGTS", "ORDEM DE SERVIÇO", "PERIODICOS"]
        for cat in novas:
            assert cat in CATEGORIAS_FUNCIONARIO, f"'{cat}' deveria estar em CATEGORIAS_FUNCIONARIO"

    def test_icones_para_novas_categorias(self):
        from uploads_manager import ICONES_CATEGORIA
        assert "CNH" in ICONES_CATEGORIA
        assert "folha de ponto" in ICONES_CATEGORIA
        assert "GUIA DO FGTS" in ICONES_CATEGORIA
        assert "ORDEM DE SERVIÇO" in ICONES_CATEGORIA
        assert "PERIODICOS" in ICONES_CATEGORIA

    def test_pastas_globais_definidas(self):
        from uploads_manager import PASTAS_GLOBAIS
        assert "CNH" in PASTAS_GLOBAIS
        assert "folha de ponto" in PASTAS_GLOBAIS
        assert "GUIA DO FGTS" in PASTAS_GLOBAIS
        assert "ORDEM DE SERVIÇO" in PASTAS_GLOBAIS
        assert "PERIODICOS" in PASTAS_GLOBAIS

    def test_icones_pasta_global_definidos(self):
        from uploads_manager import ICONES_PASTA_GLOBAL, PASTAS_GLOBAIS
        for pasta in PASTAS_GLOBAIS:
            if pasta != "funcionarios":
                assert pasta in ICONES_PASTA_GLOBAL

    def test_tipo_para_categoria_cnh(self):
        from uploads_manager import _TIPO_PARA_CATEGORIA
        assert _TIPO_PARA_CATEGORIA.get("CNH") == "CNH"
        assert _TIPO_PARA_CATEGORIA.get("Carteira de Motorista") == "CNH"

    def test_tipo_para_categoria_folha_ponto(self):
        from uploads_manager import _TIPO_PARA_CATEGORIA
        assert _TIPO_PARA_CATEGORIA.get("folha de ponto") == "folha de ponto"
        assert _TIPO_PARA_CATEGORIA.get("Espelho de Ponto") == "folha de ponto"

    def test_tipo_para_categoria_fgts(self):
        from uploads_manager import _TIPO_PARA_CATEGORIA
        assert _TIPO_PARA_CATEGORIA.get("GUIA DO FGTS") == "GUIA DO FGTS"
        assert _TIPO_PARA_CATEGORIA.get("FGTS") == "GUIA DO FGTS"
        assert _TIPO_PARA_CATEGORIA.get("GRRF") == "GUIA DO FGTS"

    def test_tipo_para_categoria_ordem_servico(self):
        from uploads_manager import _TIPO_PARA_CATEGORIA
        assert _TIPO_PARA_CATEGORIA.get("ORDEM DE SERVIÇO") == "ORDEM DE SERVIÇO"

    def test_tipo_para_categoria_periodico(self):
        from uploads_manager import _TIPO_PARA_CATEGORIA
        assert _TIPO_PARA_CATEGORIA.get("Periódico") == "PERIODICOS"
        assert _TIPO_PARA_CATEGORIA.get("PCMSO") == "PERIODICOS"


# ═══════════════════════════════════════════════════════════════════════════════
# Funções de nomenclatura
# ═══════════════════════════════════════════════════════════════════════════════
class TestNomesArquivos:

    def test_gerar_nome_folha_ponto(self):
        from uploads_manager import gerar_nome_folha_ponto
        r = gerar_nome_folha_ponto("João Silva", 9, 2025)
        assert r == "João_FolhaPonto_2025_09.pdf"

    def test_gerar_nome_folha_ponto_mes_dois_digitos(self):
        from uploads_manager import gerar_nome_folha_ponto
        r = gerar_nome_folha_ponto("Maria Costa", 1, 2025)
        assert r == "Maria_FolhaPonto_2025_01.pdf"

    def test_gerar_nome_guia_fgts(self):
        from uploads_manager import gerar_nome_guia_fgts
        r = gerar_nome_guia_fgts("Pedro Santos", 12, 2025)
        assert r == "Pedro_FGTS_2025_12.pdf"

    def test_gerar_nome_ordem_servico_com_numero(self):
        from uploads_manager import gerar_nome_ordem_servico
        r = gerar_nome_ordem_servico("Ana Lima", "0042")
        assert r == "Ana_OS_0042.pdf"

    def test_gerar_nome_ordem_servico_sem_numero(self):
        from uploads_manager import gerar_nome_ordem_servico
        r = gerar_nome_ordem_servico("Carlos Souza")
        assert r.startswith("Carlos_OS_")
        assert r.endswith(".pdf")

    def test_gerar_nome_periodico(self):
        from uploads_manager import gerar_nome_periodico
        r = gerar_nome_periodico("Vitor Barbosa", "Exame Periódico", 2025)
        assert "Vitor" in r
        assert "Periodico" in r
        assert "2025" in r
        assert r.endswith(".pdf")

    def test_gerar_nome_cnh(self):
        from uploads_manager import gerar_nome_cnh
        r = gerar_nome_cnh("Fernando Oliveira")
        assert r == "Fernando_CNH.pdf"

    def test_gerar_nome_primeiro_nome_apenas(self):
        """Usa apenas o primeiro nome para não criar nomes de arquivo longos."""
        from uploads_manager import gerar_nome_cnh, gerar_nome_folha_ponto
        cnh = gerar_nome_cnh("José da Silva Pereira Neto")
        assert cnh == "José_CNH.pdf"
        fp = gerar_nome_folha_ponto("Maria das Graças Santos", 6, 2025)
        assert fp == "Maria_FolhaPonto_2025_06.pdf"


# ═══════════════════════════════════════════════════════════════════════════════
# Funções de pasta (com tmp_path)
# ═══════════════════════════════════════════════════════════════════════════════
class TestOperacoesPastaGlobal:

    @pytest.fixture
    def exports_fake(self, tmp_path):
        """Cria estrutura fake de exports/ em tmp_path."""
        exp = tmp_path / "exports"
        exp.mkdir()
        return exp

    def test_garantir_pastas_globais_cria_dirs(self, tmp_path):
        from uploads_manager import PASTAS_GLOBAIS

        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import garantir_pastas_globais
            garantir_pastas_globais()

        for pasta in ["CNH", "FOLHA DE PONTO", "FGTS", "ORDEM DE SERVIÇO", "PERIÓDICOS"]:
            assert (tmp_path / "uploads" / pasta).exists(), f"Pasta '{pasta}' não criada"
        assert not (tmp_path / "exports").exists()

    def test_salvar_em_pasta_global_sem_funcionario(self, tmp_path):
        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import salvar_em_pasta_global, garantir_pastas_globais
            garantir_pastas_globais()
            caminho = salvar_em_pasta_global("CNH", "teste_CNH.pdf", b"PDF content")

        assert caminho.exists()
        assert caminho.name == "teste_CNH.pdf"
        assert caminho.read_bytes() == b"PDF content"

    def test_salvar_em_pasta_global_com_funcionario(self, tmp_path):
        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import salvar_em_pasta_global, garantir_pastas_globais
            garantir_pastas_globais()
            caminho = salvar_em_pasta_global(
                "folha de ponto", "João_FolhaPonto_2025_09.pdf",
                b"content", subfuncionario="João Silva"
            )

        assert caminho.exists()
        assert caminho.name == "João Silva - João_FolhaPonto_2025_09.pdf"
        assert caminho.parent.parent.name == "FOLHA DE PONTO"

    def test_salvar_nao_sobrescreve(self, tmp_path):
        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import salvar_em_pasta_global, garantir_pastas_globais
            garantir_pastas_globais()
            c1 = salvar_em_pasta_global("CNH", "dup.pdf", b"v1")
            c2 = salvar_em_pasta_global("CNH", "dup.pdf", b"v2")

        assert c1 != c2  # nomes diferentes
        assert c1.read_bytes() == b"v1"
        assert c2.read_bytes() == b"v2"

    def test_listar_pasta_global_vazia(self, tmp_path):
        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import listar_pasta_global, garantir_pastas_globais
            garantir_pastas_globais()
            r = listar_pasta_global("CNH")
        assert r == []

    def test_listar_pasta_global_com_arquivo(self, tmp_path):
        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import (
                listar_pasta_global, salvar_em_pasta_global, garantir_pastas_globais
            )
            garantir_pastas_globais()
            salvar_em_pasta_global("FGTS" if False else "GUIA DO FGTS", "arq.pdf", b"x")
            r = listar_pasta_global("GUIA DO FGTS")

        assert len(r) == 1
        assert r[0]["nome"] == "arq.pdf"
        assert "tamanho_kb" in r[0]
        assert "data_mod" in r[0]

    def test_listar_inclui_subfuncionarios(self, tmp_path):
        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import (
                listar_pasta_global, salvar_em_pasta_global, garantir_pastas_globais
            )
            garantir_pastas_globais()
            salvar_em_pasta_global("PERIODICOS", "geral.pdf", b"g")
            salvar_em_pasta_global("PERIODICOS", "func.pdf", b"f", subfuncionario="Maria")
            r = listar_pasta_global("PERIODICOS")

        assert len(r) == 2
        nomes = {x["nome"] for x in r}
        assert "geral.pdf" in nomes
        assert "Maria - func.pdf" in nomes
        func_arqs = [x for x in r if x["funcionario"]]
        assert [x["funcionario"] for x in func_arqs] == ["Maria"]


# ═══════════════════════════════════════════════════════════════════════════════
# Pasta por funcionário com novas categorias
# ═══════════════════════════════════════════════════════════════════════════════
class TestCategoriasFuncionario:

    def test_garantir_pasta_cria_cnh(self, tmp_path):
        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import garantir_pasta_funcionario, CATEGORIAS_FUNCIONARIO
            garantir_pasta_funcionario("Teste Func")

        # Sem pasta por pessoa: as pastas de tipo em uploads/ atendem todos
        assert not (tmp_path / "uploads" / "Teste Func").exists()
        for pasta in ("CNH", "FOLHA DE PONTO", "FGTS", "ORDEM DE SERVIÇO", "PERIÓDICOS"):
            assert (tmp_path / "uploads" / pasta).exists()

    def test_salvar_cnh_no_funcionario(self, tmp_path):
        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import salvar_no_funcionario, garantir_pasta_funcionario
            garantir_pasta_funcionario("Ana CNH")
            caminho = salvar_no_funcionario("Ana CNH", "CNH", "Ana_CNH.pdf", b"CNH content")

        assert caminho is not None
        assert caminho.exists()
        assert caminho.read_bytes() == b"CNH content"

    def test_salvar_folha_ponto_no_funcionario(self, tmp_path):
        with patch("uploads_manager._raiz_projeto", return_value=tmp_path):
            from uploads_manager import salvar_no_funcionario, garantir_pasta_funcionario
            garantir_pasta_funcionario("João Ponto")
            caminho = salvar_no_funcionario(
                "João Ponto", "folha de ponto", "João_FolhaPonto_2025_09.pdf", b"data"
            )

        from datetime import date
        assert caminho.parent.name == str(date.today().year)
        assert caminho.parent.parent.name == "FOLHA DE PONTO"
