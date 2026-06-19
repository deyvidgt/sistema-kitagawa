# -*- coding: utf-8 -*-
"""
test_launcher.py
================
Testes unitarios para launcher.py — Sistema Kitagawa.

Cobre as funcoes puras (sem GUI, sem subprocess real):
  - pasta_raiz       — retorna string de caminho valido
  - python_venv      — retorna executavel valido
  - servidor_no_ar   — detecta porta aberta/fechada
  - criar_pastas     — cria diretorios esperados
  - carregar_cfg     — retorna dict (vazio se arquivo ausente)
  - salvar_cfg       — persiste JSON e releitura bate
  - html_loading     — retorna HTML nao vazio
  - js_zoom          — retorna JS com o valor de zoom

Executar:
    pytest test_launcher.py -v
"""
import json
import os
import socket
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

# ─────────────────────────────────────────────────────────────────────────────
# Stub de dependencias de GUI (tkinter, webview) para importar sem display
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _stub_gui(monkeypatch):
    tk_mock = MagicMock()
    webview_mock = MagicMock()
    monkeypatch.setitem(sys.modules, "tkinter", tk_mock)
    monkeypatch.setitem(sys.modules, "tkinter.messagebox", tk_mock)
    monkeypatch.setitem(sys.modules, "webview", webview_mock)


# ═══════════════════════════════════════════════════════════════════════════════
# pasta_raiz
# ═══════════════════════════════════════════════════════════════════════════════

class TestPastaRaiz:

    def test_retorna_string(self):
        from launcher import pasta_raiz
        assert isinstance(pasta_raiz(), str)

    def test_diretorio_existe(self):
        from launcher import pasta_raiz
        assert os.path.isdir(pasta_raiz())

    def test_frozen_usa_executable(self, monkeypatch):
        from launcher import pasta_raiz
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", "/fake/app.exe")
        resultado = pasta_raiz()
        assert resultado == "/fake"


# ═══════════════════════════════════════════════════════════════════════════════
# python_venv
# ═══════════════════════════════════════════════════════════════════════════════

class TestPythonVenv:

    def test_sem_venv_retorna_sys_executable(self, tmp_path):
        from launcher import python_venv
        resultado = python_venv(str(tmp_path))
        assert resultado == sys.executable

    def test_com_venv_linux_retorna_venv(self, tmp_path):
        from launcher import python_venv
        venv_bin = tmp_path / "venv" / "bin"
        venv_bin.mkdir(parents=True)
        python = venv_bin / "python"
        python.touch()
        resultado = python_venv(str(tmp_path))
        assert str(python) == resultado

    def test_retorna_string(self, tmp_path):
        from launcher import python_venv
        assert isinstance(python_venv(str(tmp_path)), str)


# ═══════════════════════════════════════════════════════════════════════════════
# servidor_no_ar
# ═══════════════════════════════════════════════════════════════════════════════

class TestServidorNoAr:

    def test_porta_fechada_retorna_false(self):
        from launcher import servidor_no_ar
        # Porta improvavel de estar aberta
        assert servidor_no_ar(19999) is False

    def test_porta_aberta_retorna_true(self):
        from launcher import servidor_no_ar
        # Abre um servidor temporario real para testar
        with socket.socket() as srv:
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            porta = srv.getsockname()[1]
            assert servidor_no_ar(porta) is True

    def test_retorna_bool(self):
        from launcher import servidor_no_ar
        resultado = servidor_no_ar(19998)
        assert isinstance(resultado, bool)


# ═══════════════════════════════════════════════════════════════════════════════
# criar_pastas
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarPastas:

    def test_cria_todas_as_pastas(self, tmp_path):
        from launcher import criar_pastas
        criar_pastas(str(tmp_path))
        for nome in ("backups", "logs", "exports", "uploads", "temp"):
            assert (tmp_path / nome).is_dir(), f"Pasta '{nome}' nao foi criada"

    def test_idempotente(self, tmp_path):
        from launcher import criar_pastas
        criar_pastas(str(tmp_path))
        criar_pastas(str(tmp_path))  # nao deve levantar excecao


# ═══════════════════════════════════════════════════════════════════════════════
# carregar_cfg / salvar_cfg
# ═══════════════════════════════════════════════════════════════════════════════

class TestCarregarSalvarCfg:

    def test_arquivo_inexistente_retorna_dict_vazio(self, tmp_path, monkeypatch):
        from launcher import carregar_cfg
        monkeypatch.setattr("launcher.pasta_raiz", lambda: str(tmp_path))
        resultado = carregar_cfg()
        assert isinstance(resultado, dict)
        assert resultado == {}

    def test_salvar_e_recarregar(self, tmp_path, monkeypatch):
        from launcher import carregar_cfg, salvar_cfg
        monkeypatch.setattr("launcher.pasta_raiz", lambda: str(tmp_path))
        dados = {"porta": 8501, "tema": "dark"}
        salvar_cfg(dados)
        relido = carregar_cfg()
        assert relido == dados

    def test_salvar_nao_crasha_em_dir_invalido(self, monkeypatch):
        from launcher import salvar_cfg
        monkeypatch.setattr("launcher.pasta_raiz", lambda: "/raiz/inexistente/xyz")
        salvar_cfg({"x": 1})  # deve silenciar o erro


# ═══════════════════════════════════════════════════════════════════════════════
# html_loading
# ═══════════════════════════════════════════════════════════════════════════════

class TestHtmlLoading:

    def test_retorna_string_nao_vazia(self):
        from launcher import html_loading
        html = html_loading()
        assert isinstance(html, str)
        assert len(html) > 50

    def test_contem_tag_html(self):
        from launcher import html_loading
        html = html_loading().lower()
        assert "<html" in html or "<!doctype" in html or "<body" in html


# ═══════════════════════════════════════════════════════════════════════════════
# js_zoom
# ═══════════════════════════════════════════════════════════════════════════════

class TestJsZoom:

    def test_retorna_string(self):
        from launcher import js_zoom
        assert isinstance(js_zoom(100), str)

    def test_valor_zoom_no_script(self):
        from launcher import js_zoom
        script = js_zoom(80)
        assert "80" in script

    def test_zoom_diferente_reflete(self):
        from launcher import js_zoom
        s90 = js_zoom(90)
        s75 = js_zoom(75)
        assert "90" in s90
        assert "75" in s75


# ═══════════════════════════════════════════════════════════════════════════════
# aguardar_servidor — timeout rapido
# ═══════════════════════════════════════════════════════════════════════════════

class TestAguardarServidor:

    def test_porta_fechada_retorna_false_rapido(self):
        from launcher import aguardar_servidor
        resultado = aguardar_servidor(19997, timeout=1)
        assert resultado is False

    def test_porta_aberta_retorna_true(self):
        from launcher import aguardar_servidor
        with socket.socket() as srv:
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            porta = srv.getsockname()[1]
            resultado = aguardar_servidor(porta, timeout=3)
        assert resultado is True
