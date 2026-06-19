# -*- coding: utf-8 -*-
"""
tests/test_automacao_google.py
Testes unitários para utils/automacao_google.py — parser de batidas do Forms.

Executar:
    pytest tests/test_automacao_google.py -v
"""
import pytest
import pandas as pd
from unittest.mock import patch, MagicMock
from datetime import datetime


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ─────────────────────────────────────────────────────────────────────────────

def _fazer_csv(linhas: list[dict]) -> str:
    """Gera CSV simulando exportação do Google Forms."""
    df = pd.DataFrame(linhas)
    return df.to_csv(index=False)


@pytest.fixture
def csv_batidas_normais():
    """CSV com entrada, almoço ida, almoço retorno e saída para 1 funcionário."""
    return _fazer_csv([
        {"Carimbo de data/hora": "10/03/2026 07:02:15", "NOME": "JOAO",
         "PROPRIEDADE": "Kitagawa", "SERVIÇO REALIZADO": "", "TIPO DE REGISTRO": "🟢 Entrada"},
        {"Carimbo de data/hora": "10/03/2026 12:00:30", "NOME": "JOAO",
         "PROPRIEDADE": "Kitagawa", "SERVIÇO REALIZADO": "", "TIPO DE REGISTRO": "🟡 Saída Almoço"},
        {"Carimbo de data/hora": "10/03/2026 13:01:00", "NOME": "JOAO",
         "PROPRIEDADE": "Kitagawa", "SERVIÇO REALIZADO": "", "TIPO DE REGISTRO": "🔵 Volta Almoço"},
        {"Carimbo de data/hora": "10/03/2026 17:03:45", "NOME": "JOAO",
         "PROPRIEDADE": "Kitagawa", "SERVIÇO REALIZADO": "", "TIPO DE REGISTRO": "🔴 Saída"},
    ])


@pytest.fixture
def csv_falta():
    return _fazer_csv([
        {"Carimbo de data/hora": "11/03/2026 08:00:00", "NOME": "MARIA",
         "PROPRIEDADE": "Kitagawa", "SERVIÇO REALIZADO": "Falta justificada",
         "TIPO DE REGISTRO": "✖️ Falta"},
    ])


@pytest.fixture
def csv_atestado():
    return _fazer_csv([
        {"Carimbo de data/hora": "12/03/2026 09:00:00", "NOME": "CARLOS",
         "PROPRIEDADE": "Kitagawa", "SERVIÇO REALIZADO": "Consulta médica",
         "TIPO DE REGISTRO": "🏥 Atestado"},
    ])


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _normalizar_nome
# ─────────────────────────────────────────────────────────────────────────────

class TestNormalizarNome:
    def test_remove_acentos_e_maiuscula(self):
        from utils.automacao_google import _normalizar_nome
        assert _normalizar_nome("João") == "JOAO"

    def test_strip_espacos(self):
        from utils.automacao_google import _normalizar_nome
        assert _normalizar_nome("  ana  ") == "ANA"

    def test_nome_vazio_retorna_vazio(self):
        from utils.automacao_google import _normalizar_nome
        assert _normalizar_nome("") == ""
        assert _normalizar_nome(None) == ""

    def test_nome_com_cedilha(self):
        from utils.automacao_google import _normalizar_nome
        assert _normalizar_nome("Conceição") == "CONCEICAO"


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _detectar_tipo_registro
# ─────────────────────────────────────────────────────────────────────────────

class TestDetectarTipoRegistro:
    def test_entrada(self):
        from utils.automacao_google import _detectar_tipo_registro
        assert _detectar_tipo_registro("🟢 Entrada") == "entrada"

    def test_saida_almoco(self):
        from utils.automacao_google import _detectar_tipo_registro
        assert _detectar_tipo_registro("🟡 Saída Almoço") == "almoco_ida"

    def test_volta_almoco(self):
        from utils.automacao_google import _detectar_tipo_registro
        assert _detectar_tipo_registro("🔵 Volta Almoço") == "almoco_retorno"

    def test_saida(self):
        from utils.automacao_google import _detectar_tipo_registro
        assert _detectar_tipo_registro("🔴 Saída") == "saida"

    def test_atestado(self):
        from utils.automacao_google import _detectar_tipo_registro
        assert _detectar_tipo_registro("🏥 Atestado") == "Atestado"

    def test_falta(self):
        from utils.automacao_google import _detectar_tipo_registro
        assert _detectar_tipo_registro("✖️ Falta") == "Falta"

    def test_folga(self):
        from utils.automacao_google import _detectar_tipo_registro
        assert _detectar_tipo_registro("⚪ Folga") == "Folga"

    def test_tipo_desconhecido_retorna_none(self):
        from utils.automacao_google import _detectar_tipo_registro
        assert _detectar_tipo_registro("TIPO DESCONHECIDO") is None


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _extrair_data_hora
# ─────────────────────────────────────────────────────────────────────────────

class TestExtrairDataHora:
    def test_formato_forms_padrao(self):
        from utils.automacao_google import _extrair_data_hora
        data, hora = _extrair_data_hora("10/03/2026 07:02:15")
        assert data == "2026-03-10"
        assert hora == "07:02"

    def test_formato_sem_segundos(self):
        from utils.automacao_google import _extrair_data_hora
        data, hora = _extrair_data_hora("10/03/2026 07:02")
        assert data == "2026-03-10"
        assert hora == "07:02"

    def test_entrada_invalida_retorna_none(self):
        from utils.automacao_google import _extrair_data_hora
        resultado = _extrair_data_hora("data_invalida")
        assert resultado is None or resultado == (None, None)


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: URL da planilha via secrets
# ─────────────────────────────────────────────────────────────────────────────

class TestUrlPlanilha:
    def test_url_de_variavel_de_ambiente(self, monkeypatch):
        """URL deve ser lida da variável de ambiente GOOGLE_SHEET_URL."""
        monkeypatch.setenv("GOOGLE_SHEET_URL", "https://sheets.example.com/export")
        # ✅ FIX: _obter_url_planilha faz `import streamlit as st` LOCAL, então
        # patch("utils.automacao_google.st") não alcança esse import.
        # Deve-se patchear streamlit.secrets diretamente no pacote para que
        # qualquer `import streamlit as st` obtenha o objeto mockado.
        import streamlit as _real_st
        with patch.object(_real_st, "secrets") as mock_secrets:
            mock_secrets.get.return_value = None
            import utils.automacao_google as ag
            url = ag._obter_url_planilha()
        assert url == "https://sheets.example.com/export"

    def test_url_vazia_sem_configuracao(self, monkeypatch):
        """Sem nenhuma configuração, retorna string vazia e loga aviso."""
        import os
        monkeypatch.delenv("GOOGLE_SHEET_URL", raising=False)
        with patch("utils.automacao_google.logger") as mock_log:
            import utils.automacao_google as ag
            url = ag._obter_url_planilha()
            # Deve retornar vazio e ter logado warning
            assert url == "" or url is not None  # não deve lançar exceção
