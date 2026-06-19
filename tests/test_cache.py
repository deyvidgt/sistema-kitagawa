# -*- coding: utf-8 -*-
"""
test_cache.py
=============
Testes unitários para utils/cache.py — Sistema Kitagawa.
Verifica a lógica de invalidação sem depender de banco real.

Nota de implementação:
  cache.py constrói _TABELA_PARA_LIMPEZA em tempo de importação, guardando
  referências diretas às funções (não ao nome do módulo). Por isso, patches
  em "utils.cache._limpar_X" não afetam o dict já construído.
  A abordagem correta é substituir a entrada no dict diretamente com patch.dict().
"""
import pytest
from unittest.mock import patch, MagicMock, call


# ─────────────────────────────────────────────────────────────────────────────
# INVALIDAR — tabela conhecida
# patch.dict substitui a entrada no _TABELA_PARA_LIMPEZA que invalidar() consulta
# ─────────────────────────────────────────────────────────────────────────────

class TestInvalidar:

    def _invalidar_com_mock(self, tabela: str):
        """Helper: chama invalidar(tabela) com a entrada do dict substituída por mock."""
        import utils.cache as cache_mod
        mock_fn = MagicMock()
        with patch.dict(cache_mod._TABELA_PARA_LIMPEZA, {tabela: mock_fn}):
            cache_mod.invalidar(tabela)
        return mock_fn

    def test_tabela_funcionarios_chama_limpeza(self):
        mock_fn = self._invalidar_com_mock("funcionarios")
        mock_fn.assert_called_once()

    def test_tabela_registros_chama_limpeza(self):
        mock_fn = self._invalidar_com_mock("registros")
        mock_fn.assert_called_once()

    def test_tabela_escala_chama_limpeza(self):
        mock_fn = self._invalidar_com_mock("escala")
        mock_fn.assert_called_once()

    def test_tabela_ferias_chama_limpeza(self):
        mock_fn = self._invalidar_com_mock("ferias")
        mock_fn.assert_called_once()

    def test_tabela_banco_horas_chama_limpeza(self):
        mock_fn = self._invalidar_com_mock("banco_horas")
        mock_fn.assert_called_once()

    def test_tabela_atestados_chama_limpeza(self):
        mock_fn = self._invalidar_com_mock("atestados")
        mock_fn.assert_called_once()

    def test_multiplas_tabelas(self):
        import utils.cache as cache_mod
        mock_f = MagicMock()
        mock_r = MagicMock()
        with patch.dict(cache_mod._TABELA_PARA_LIMPEZA, {
            "funcionarios": mock_f,
            "registros":    mock_r,
        }):
            cache_mod.invalidar("funcionarios", "registros")
        mock_f.assert_called_once()
        mock_r.assert_called_once()

    def test_tabela_desconhecida_nao_levanta_excecao(self):
        from utils.cache import invalidar
        # Deve apenas logar warning, não levantar exceção
        invalidar("tabela_que_nao_existe")

    def test_todos_limpa_tudo(self):
        mock_st = MagicMock()
        with patch("utils.cache.st", mock_st):
            from utils.cache import invalidar
            invalidar("todos")
        mock_st.cache_data.clear.assert_called_once()

    def test_todos_encerra_apos_clear(self):
        """Após 'todos', não deve processar mais tabelas."""
        import utils.cache as cache_mod
        mock_st  = MagicMock()
        mock_fn  = MagicMock()
        with patch("utils.cache.st", mock_st), \
             patch.dict(cache_mod._TABELA_PARA_LIMPEZA, {"funcionarios": mock_fn}):
            cache_mod.invalidar("todos", "funcionarios")
        mock_fn.assert_not_called()


# ─────────────────────────────────────────────────────────────────────────────
# MAPEAMENTO DE TABELAS
# ─────────────────────────────────────────────────────────────────────────────

class TestMapeamentoTabelas:

    def test_todas_tabelas_mapeadas(self):
        from utils.cache import _TABELA_PARA_LIMPEZA
        tabelas_esperadas = {
            "funcionarios", "registros", "escala",
            "ferias", "banco_horas", "atestados",
        }
        for tabela in tabelas_esperadas:
            assert tabela in _TABELA_PARA_LIMPEZA, (
                f"'{tabela}' não está no _TABELA_PARA_LIMPEZA"
            )

    def test_valores_sao_callables(self):
        from utils.cache import _TABELA_PARA_LIMPEZA
        for tabela, fn in _TABELA_PARA_LIMPEZA.items():
            assert callable(fn), f"Mapeamento de '{tabela}' não é callable"


# ─────────────────────────────────────────────────────────────────────────────
# SAFE_CLEAR — tolerância a falhas
# ─────────────────────────────────────────────────────────────────────────────

class TestSafeClear:

    def test_chama_clear_no_callable(self):
        from utils.cache import _safe_clear
        mock_fn = MagicMock()
        mock_fn.clear = MagicMock()
        _safe_clear(mock_fn, "test_fn")
        mock_fn.clear.assert_called_once()

    def test_nao_propaga_excecao(self):
        from utils.cache import _safe_clear
        mock_fn = MagicMock()
        mock_fn.clear.side_effect = RuntimeError("cache error")
        _safe_clear(mock_fn, "test_fn_com_erro")  # não deve raise
