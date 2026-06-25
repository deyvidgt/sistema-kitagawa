# -*- coding: utf-8 -*-
"""Testes para utils/escala_ia.py — sugestão de escala via IA."""
import sys
import pytest
import pandas as pd
from unittest.mock import MagicMock, patch


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.secrets = {}
    monkeypatch.setitem(sys.modules, "streamlit", st)
    fmt = MagicMock()
    fmt.MESES_DICT = {1: "Janeiro", 6: "Junho", 12: "Dezembro"}
    monkeypatch.setitem(sys.modules, "utils.formatadores", fmt)
    monkeypatch.setitem(sys.modules, "formatadores", fmt)


def _importar():
    try:
        from utils.escala_ia import _sugerir_escala_ia
    except ImportError:
        from escala_ia import _sugerir_escala_ia
    return _sugerir_escala_ia


def _df_funcs(n=3):
    return pd.DataFrame([
        {"nome": f"Func {i}", "tipo_escala": "5x2", "turno": "Dia", "equipe": "A"}
        for i in range(1, n + 1)
    ])


def _df_escala():
    return pd.DataFrame(columns=["nome", "data", "status"])


# ══════════════════════════════════════════════════════════════════════════════
class TestSugerirEscalaIA:
    def test_sem_api_key_retorna_aviso(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        _sugerir = _importar()
        result = _sugerir(_df_funcs(), _df_escala(), 2025, 6)
        assert isinstance(result, str)
        assert len(result) > 0
        # Sem chave deve retornar mensagem de aviso, não lançar exceção
        assert "⚠️" in result or "❌" in result or "API" in result

    def test_sem_requests_retorna_erro(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
        monkeypatch.setitem(sys.modules, "requests", None)
        _sugerir = _importar()
        result = _sugerir(_df_funcs(), _df_escala(), 2025, 6)
        assert isinstance(result, str)

    def test_api_sucesso_retorna_texto(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
        resp_mock = MagicMock()
        resp_mock.status_code = 200
        resp_mock.json.return_value = {
            "content": [{"text": "Sugestão de escala: distribua folgas uniformemente."}]
        }
        req_mock = MagicMock()
        req_mock.post.return_value = resp_mock
        monkeypatch.setitem(sys.modules, "requests", req_mock)
        _sugerir = _importar()
        result = _sugerir(_df_funcs(), _df_escala(), 2025, 6)
        assert "Sugestão" in result

    def test_api_erro_http_retorna_mensagem(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
        resp_mock = MagicMock()
        resp_mock.status_code = 401
        resp_mock.text = "Unauthorized"
        req_mock = MagicMock()
        req_mock.post.return_value = resp_mock
        monkeypatch.setitem(sys.modules, "requests", req_mock)
        _sugerir = _importar()
        result = _sugerir(_df_funcs(), _df_escala(), 2025, 6)
        assert "401" in result or "❌" in result

    def test_api_timeout_retorna_erro(self, monkeypatch):
        import requests as real_req
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
        req_mock = MagicMock()
        req_mock.post.side_effect = Exception("Connection timeout")
        monkeypatch.setitem(sys.modules, "requests", req_mock)
        _sugerir = _importar()
        result = _sugerir(_df_funcs(), _df_escala(), 2025, 6)
        assert "❌" in result or "Falha" in result

    def test_df_funcs_vazio_nao_lanca(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        _sugerir = _importar()
        result = _sugerir(pd.DataFrame(), _df_escala(), 2025, 1)
        assert isinstance(result, str)

    def test_ferias_no_mes_incluidas_no_prompt(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
        prompt_capturado = []
        resp_mock = MagicMock()
        resp_mock.status_code = 200
        resp_mock.json.return_value = {"content": [{"text": "ok"}]}
        req_mock = MagicMock()
        req_mock.post.return_value = resp_mock

        def capturar_post(url, **kw):
            prompt_capturado.append(kw["json"]["messages"][0]["content"])
            return resp_mock

        req_mock.post.side_effect = capturar_post
        monkeypatch.setitem(sys.modules, "requests", req_mock)

        df_escala_ferias = pd.DataFrame([
            {"nome": "Func 1", "data": "2025-06-10", "status": "FÉRIAS"}
        ])
        _sugerir = _importar()
        _sugerir(_df_funcs(), df_escala_ferias, 2025, 6)
        assert len(prompt_capturado) == 1
        assert "Func 1" in prompt_capturado[0]
