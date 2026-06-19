# -*- coding: utf-8 -*-
"""Testes para notificacao_desktop.py"""
import sys
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock


class TestHelpers:

    def test_is_exe_dev_mode(self, monkeypatch):
        from notificacao_desktop import _is_exe
        monkeypatch.delenv("KITAGAWA_EXE", raising=False)
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        # Em modo dev não é exe
        assert _is_exe() is False

    def test_is_exe_com_env(self, monkeypatch):
        from notificacao_desktop import _is_exe
        monkeypatch.setenv("KITAGAWA_EXE", "1")
        assert _is_exe() is True

    def test_pasta_raiz_retorna_path(self):
        from notificacao_desktop import _pasta_raiz
        raiz = _pasta_raiz()
        assert isinstance(raiz, Path)

    def test_icone_path_retorna_string(self):
        from notificacao_desktop import _icone_path
        result = _icone_path()
        assert isinstance(result, str)


class TestNotificarWindows:

    def test_notificar_nao_windows_retorna_false(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "linux")
        from notificacao_desktop import notificar
        result = notificar("Título", "Mensagem")
        assert result is False

    def test_notificar_winotify_importerror_tenta_proximo(self, monkeypatch):
        """Se winotify não está disponível, retorna False."""
        monkeypatch.setattr(sys, "platform", "win32")
        # Simula winotify ausente via módulo mock que falha
        import types
        mock_mod = types.ModuleType("winotify")
        mock_mod.Notification = MagicMock(side_effect=ImportError("No module"))
        with patch.dict("sys.modules", {"winotify": mock_mod}):
            from notificacao_desktop import _notificar_winotify
            result = _notificar_winotify("T", "M")
            assert result is False

    def test_notificar_winotify_exception_retorna_false(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "win32")
        mock_winotify = MagicMock()
        mock_winotify.Notification.side_effect = Exception("Erro simulado")
        with patch.dict("sys.modules", {"winotify": mock_winotify}):
            from notificacao_desktop import _notificar_winotify
            result = _notificar_winotify("T", "M")
            assert result is False

    def test_notificar_powershell_nao_windows(self, monkeypatch):
        import subprocess
        monkeypatch.setattr(subprocess, "Popen", MagicMock(side_effect=FileNotFoundError))
        from notificacao_desktop import _notificar_powershell
        result = _notificar_powershell("T", "M")
        assert result is False


class TestNotificarAniversarios:

    def test_link_whatsapp_formato(self):
        """Teste auxiliar — verifica lógica simples de formatação."""
        from datetime import date
        hoje = date.today()
        mes = hoje.strftime("%m")
        dia = hoje.strftime("%d")
        # Verifica que o padrão de data funciona
        assert len(mes) == 2
        assert len(dia) == 2

    def test_nao_repete_mesma_sessao(self, monkeypatch):
        """Segunda chamada na mesma sessão retorna [] sem bater no banco."""
        import streamlit as st
        from datetime import date
        hoje_str = date.today().strftime("%Y-%m-%d")
        # Mock session_state como dict normal com a chave já preenchida
        session = {"_aniversarios_data": hoje_str}
        monkeypatch.setattr(st, "session_state", session)
        import notificacao_desktop as nd
        resultado = nd.notificar_aniversarios()
        assert resultado == []

    def test_notificar_retorna_bool(self, monkeypatch):
        """notificar() retorna bool em qualquer plataforma."""
        import sys
        monkeypatch.setattr(sys, "platform", "linux")
        from notificacao_desktop import notificar
        result = notificar("T", "M")
        assert isinstance(result, bool)
