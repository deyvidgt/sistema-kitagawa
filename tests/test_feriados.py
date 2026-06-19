# -*- coding: utf-8 -*-
"""
tests/test_feriados.py
=======================
Testes unitários para abas/feriados.py — Sistema Kitagawa.
Foca nas funções puras (validação, busca API, preview) sem dependência de UI.
"""
import pytest
from unittest.mock import patch, MagicMock
import sqlite3


# ─────────────────────────────────────────────────────────────────────────────
# VALIDAR_DESCRICAO
# ─────────────────────────────────────────────────────────────────────────────

class TestValidarDescricao:

    def setup_method(self):
        from abas.feriados import validar_descricao
        self.v = validar_descricao

    def test_descricao_valida(self):
        ok, msg = self.v("Natal")
        assert ok is True
        assert msg == ""

    def test_descricao_none_invalida(self):
        ok, msg = self.v(None)
        assert ok is False
        assert len(msg) > 0

    def test_descricao_vazia_invalida(self):
        ok, msg = self.v("")
        assert ok is False

    def test_descricao_espacos_invalida(self):
        ok, msg = self.v("   ")
        assert ok is False

    def test_descricao_muito_curta_invalida(self):
        ok, msg = self.v("ab")
        assert ok is False

    def test_descricao_longa_valida(self):
        ok, msg = self.v("Feriado Nacional de Independência do Brasil")
        assert ok is True

    def test_retorna_tupla(self):
        resultado = self.v("Carnaval")
        assert isinstance(resultado, tuple)
        assert len(resultado) == 2


# ─────────────────────────────────────────────────────────────────────────────
# VERIFICAR_FERIADOS_EXISTENTES
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarFeriadosExistentes:

    def test_sem_feriados_retorna_false_zero(self):
        # ✅ FIX: patch no namespace correto (feriados importa get_connection
        # diretamente) + mock de pd.read_sql que é o que a função usa internamente.
        import pandas as pd
        df_vazio = pd.DataFrame({"total": [0]})
        with patch("abas.feriados.get_connection"),              patch("abas.feriados.pd.read_sql", return_value=df_vazio):
            from abas.feriados import verificar_feriados_existentes
            existe, total = verificar_feriados_existentes(2026)

        assert existe is False
        assert total == 0

    def test_com_feriados_retorna_true_e_total(self):
        # ✅ FIX: mesma estratégia — mock pd.read_sql no namespace correto.
        import pandas as pd
        df_com = pd.DataFrame({"total": [12]})
        with patch("abas.feriados.get_connection"),              patch("abas.feriados.pd.read_sql", return_value=df_com):
            from abas.feriados import verificar_feriados_existentes
            existe, total = verificar_feriados_existentes(2026)

        assert existe is True
        assert total == 12


# ─────────────────────────────────────────────────────────────────────────────
# GERAR_PREVIEW_FERIADOS
# ─────────────────────────────────────────────────────────────────────────────

class TestGerarPreviewFeriados:

    def test_retorna_lista(self):
        with patch("abas.feriados.buscar_feriados_api",
                   return_value=(True, [
                       {"date": "2026-01-01", "localName": "Confraternização Universal", "name": "New Year"},
                       {"date": "2026-04-21", "localName": "Tiradentes", "name": "Tiradentes"},
                   ], "")):
            from abas.feriados import gerar_preview_feriados
            resultado = gerar_preview_feriados(2026)

        assert isinstance(resultado, list)

    def test_preview_tem_campos_esperados(self):
        feriados_mock = [
            {"date": "2026-01-01", "localName": "Confraternização Universal", "name": "New Year"},
        ]
        with patch("abas.feriados.buscar_feriados_api",
                   return_value=(True, feriados_mock, "")):
            from abas.feriados import gerar_preview_feriados
            resultado = gerar_preview_feriados(2026)

        if resultado:
            item = resultado[0]
            assert "data" in item or "date" in item or "descricao" in item

    def test_api_falha_retorna_lista_vazia(self):
        with patch("abas.feriados.buscar_feriados_api",
                   return_value=(False, [], "Erro de conexão")):
            from abas.feriados import gerar_preview_feriados
            resultado = gerar_preview_feriados(2026)

        assert isinstance(resultado, list)
        assert len(resultado) == 0


# ─────────────────────────────────────────────────────────────────────────────
# BUSCAR_FERIADOS_API — mock de requisição HTTP
# ─────────────────────────────────────────────────────────────────────────────

class TestBuscarFeriadosApi:

    def test_sucesso_retorna_true_e_lista(self):
        feriados_json = [
            {"date": "2026-01-01", "localName": "Confraternização Universal"},
            {"date": "2026-04-21", "localName": "Tiradentes"},
        ]
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = feriados_json

        with patch("requests.get", return_value=mock_resp):
            from abas.feriados import buscar_feriados_api
            ok, dados, msg = buscar_feriados_api(2026)

        assert ok is True
        assert isinstance(dados, list)
        assert len(dados) == 2

    def test_erro_http_retorna_false(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 500

        with patch("requests.get", return_value=mock_resp):
            from abas.feriados import buscar_feriados_api
            ok, dados, msg = buscar_feriados_api(2026)

        assert ok is False

    def test_excecao_retorna_false(self):
        with patch("requests.get", side_effect=Exception("timeout")):
            from abas.feriados import buscar_feriados_api
            ok, dados, msg = buscar_feriados_api(2026)

        assert ok is False
        assert isinstance(msg, str)


# ─────────────────────────────────────────────────────────────────────────────
# IMPORTAR_FERIADOS_API — integração com banco
# ─────────────────────────────────────────────────────────────────────────────

class TestImportarFeriadosApi:

    def test_sem_feriados_da_api_retorna_zero(self):
        with patch("abas.feriados.buscar_feriados_api",
                   return_value=(False, [], "offline")):
            from abas.feriados import importar_feriados_api
            ok, msg, total = importar_feriados_api(2026)

        assert ok is False
        assert total == 0

    def test_retorna_tupla_tres_elementos(self):
        with patch("abas.feriados.buscar_feriados_api",
                   return_value=(False, [], "offline")):
            from abas.feriados import importar_feriados_api
            resultado = importar_feriados_api(2026)

        assert isinstance(resultado, tuple)
        assert len(resultado) == 3
