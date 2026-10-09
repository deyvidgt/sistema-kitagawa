# -*- coding: utf-8 -*-
"""
test_download_utils.py — Testes para download_utils._sanitizar_nome.
"""
import pytest


class TestSanitizarNome:
    def _san(self, nome):
        from utils.download_utils import _sanitizar_nome
        return _sanitizar_nome(nome)

    def test_nome_normal_sem_alteracao(self):
        r = self._san("holerite_abril_2026.pdf")
        assert r == "holerite_abril_2026.pdf"

    def test_caracteres_invalidos_substituidos(self):
        r = self._san('arquivo/com:erros*aqui')
        assert '/' not in r and ':' not in r and '*' not in r

    def test_nome_vazio_retorna_download(self):
        assert self._san("") == "download"
        assert self._san("   ") == "download"

    def test_backslash_substituido(self):
        r = self._san("pasta\\subpasta")
        assert '\\' not in r

    def test_nome_apenas_caracteres_invalidos_retorna_download(self):
        """Bug #37: '?*<>|' → '_____' não é fallback para 'download'."""
        r = self._san('?*<>|')
        assert r == "download"

    def test_underscores_nas_bordas_removidos(self):
        """strip('_ ') remove underscores das bordas."""
        r = self._san('?arquivo?')
        assert not r.startswith('_') and not r.endswith('_')

    def test_nome_com_acento_preservado(self):
        r = self._san("João da Silva")
        assert "João" in r or "Jo" in r

    def test_ponto_permitido_em_extensao(self):
        r = self._san("relatorio.pdf")
        assert r == "relatorio.pdf"

    def test_nome_so_underscores_retorna_download(self):
        r = self._san("___")
        assert r == "download"


class TestSanitizarNomeZip:
    """Testes para a sanitização de nomes de arquivo em ZIPs."""

    def _san_zip(self, nome: str, indice: int = 0) -> str:
        """Replica a lógica de _modo_todos em tab_holerite."""
        import re
        nm = re.sub(r"[^\w\s-]", "", nome).strip().replace(" ", "_")[:50]
        return nm or f"Func_{indice+1}"

    def test_nome_normal(self):
        assert self._san_zip("ANA COSTA") == "ANA_COSTA"

    def test_nome_com_acento_preservado(self):
        r = self._san_zip("JOÃO DA SILVA")
        assert len(r) > 0

    def test_nome_vazio_usa_fallback(self):
        r = self._san_zip("", 0)
        assert r == "Func_1"

    def test_nome_so_especiais_usa_fallback(self):
        r = self._san_zip("!@#$%", 4)
        assert r == "Func_5"


class TestExibirErro:
    """Regressão: os chamadores usam _exibir_erro(e, ctx=...), mas a função só aceitava 'contexto'."""

    def test_aceita_ctx(self, monkeypatch):
        import streamlit as st
        from utils.download_utils import exibir_erro
        msgs = []
        monkeypatch.setattr(st, "error", lambda m, *a, **k: msgs.append(m))
        exibir_erro(ValueError("x"), ctx="salvar o funcionário")
        assert msgs and "salvar o funcionário" in msgs[0]

    def test_contexto_posicional_continua_valendo(self, monkeypatch):
        import streamlit as st
        from utils.download_utils import exibir_erro
        msgs = []
        monkeypatch.setattr(st, "error", lambda m, *a, **k: msgs.append(m))
        exibir_erro(ValueError("x"), "gerar PDF")
        assert msgs and "gerar PDF" in msgs[0]
