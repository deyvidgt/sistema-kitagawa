# -*- coding: utf-8 -*-
"""
utils/notificacao_desktop.py
============================
Notificações push nativas do Windows (toast notifications).

Usa win10toast-reborn (sem dependências externas além do Windows).
No modo desenvolvimento (sem exe) usa st.toast como fallback.

Uso:
    from utils.notificacao_desktop import notificar, notificar_aniversario
    notificar("Título", "Mensagem", icone="logo.png")
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from datetime import date
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Flags de módulo — evitam st.session_state em threads (sem ScriptRunContext)
_aniversarios_data_notificada: str = ""
_alertas_criticos_notificados: bool = False


# ── Detecta se está rodando como executável ──────────────────────────────────

def _is_exe() -> bool:
    return getattr(sys, "frozen", False) or os.environ.get("KITAGAWA_EXE") == "1"


def _pasta_raiz() -> Path:
    if _is_exe():
        return Path(sys.executable).parent
    return Path(__file__).parent


def _icone_path() -> str:
    """Retorna o caminho do ícone do sistema."""
    for nome in ("logo.ico", "logo.png"):
        p = _pasta_raiz() / nome
        if p.exists():
            return str(p)
    return ""


# ── Backend de notificação ───────────────────────────────────────────────────

def _notificar_windows(titulo: str, mensagem: str, icone: str = "", duracao: int = 5) -> bool:
    """Envia notificação nativa do Windows via winotify (preferido) ou win10toast."""
    # Tenta winotify primeiro (mais moderno, suporte a Windows 10/11)
    if _notificar_winotify(titulo, mensagem, icone, duracao):
        return True
    # Fallback: win10toast
    try:
        from win10toast import ToastNotifier
        _ico = icone or _icone_path()
        t = ToastNotifier()
        threading.Thread(
            target=t.show_toast,
            kwargs=dict(
                title=titulo,
                msg=mensagem,
                icon_path=_ico if _ico and _ico.endswith(".ico") else None,
                duration=duracao,
                threaded=True,
            ),
            daemon=True,
        ).start()
        return True
    except ImportError:
        return False
    except Exception as e:
        logger.warning("notificacao_desktop win10toast: %s", e)
        return False


def _notificar_winotify(titulo: str, mensagem: str, icone: str = "", duracao: int = 5) -> bool:
    """Fallback: usa winotify (mais moderno, suporte a Windows 10/11)."""
    try:
        import winotify
        notif = winotify.Notification(
            app_id="Sistema Kitagawa",
            title=titulo,
            msg=mensagem,
            duration="short" if duracao <= 5 else "long",
            icon=icone or _icone_path(),
        )
        notif.show()
        return True
    except ImportError:
        return False
    except Exception as e:
        logger.warning("notificacao_desktop winotify: %s", e)
        return False


def _notificar_powershell(titulo: str, mensagem: str) -> bool:
    """Último recurso: notificação via PowerShell (sem dependências Python)."""
    try:
        import subprocess
        _msg = mensagem.replace("'", "''").replace('"', '`"')
        _tit = titulo.replace("'", "''")
        ps_script = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
            "ContentType=WindowsRuntime] > $null;"
            "$template = [Windows.UI.Notifications.ToastNotificationManager]"
            "::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
            f"$template.GetElementsByTagName('text')[0].AppendChild("
            f"$template.CreateTextNode('{_tit}')) > $null;"
            f"$template.GetElementsByTagName('text')[1].AppendChild("
            f"$template.CreateTextNode('{_msg}')) > $null;"
            "$toast = [Windows.UI.Notifications.ToastNotification]::new($template);"
            "[Windows.UI.Notifications.ToastNotificationManager]"
            "::CreateToastNotifier('Sistema Kitagawa').Show($toast);"
        )
        subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            creationflags=0x08000000,  # CREATE_NO_WINDOW
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return True
    except Exception as e:
        logger.warning("notificacao_desktop powershell: %s", e)
        return False


# ── API pública ──────────────────────────────────────────────────────────────

def notificar(
    titulo: str,
    mensagem: str,
    icone: str = "",
    duracao: int = 5,
) -> bool:
    """Envia notificação push nativa do Windows.

    Tenta win10toast → winotify → PowerShell como fallbacks.
    Em modo desenvolvimento (sem exe), loga apenas sem exibir nada.

    Args:
        titulo:   Título da notificação (ex: "🎂 Aniversário!")
        mensagem: Corpo da notificação
        icone:    Caminho para .ico ou .png (opcional)
        duracao:  Segundos visível (padrão 5)

    Returns:
        True se a notificação foi enviada com sucesso.
    """
    if sys.platform != "win32":
        logger.info("notificacao_desktop: plataforma não-Windows — ignorado")
        return False

    logger.info("notificacao_desktop: '%s' — '%s'", titulo, mensagem)

    if _notificar_windows(titulo, mensagem, icone, duracao):
        return True
    return _notificar_powershell(titulo, mensagem)


def notificar_aniversarios() -> list[str]:
    """Verifica aniversariantes de hoje e envia notificação push.

    Deve ser chamada uma vez por processo via thread daemon.
    Usa flag de módulo para não repetir no mesmo dia/processo.

    Returns:
        Lista de nomes dos aniversariantes notificados.
    """
    global _aniversarios_data_notificada
    if sys.platform != "win32":
        return []  # toast só existe no Windows — não consulta o banco à toa (nuvem)
    from utils.db import get_connection

    hoje = date.today()
    hoje_str = hoje.strftime("%Y-%m-%d")

    if _aniversarios_data_notificada == hoje_str:
        return []
    _aniversarios_data_notificada = hoje_str

    try:
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT nome, data_nascimento FROM funcionarios
                   WHERE status = 'Ativo' AND data_nascimento IS NOT NULL
                   AND SUBSTR(data_nascimento, 6, 5) = ?""",
                (hoje.strftime("%m-%d"),),
            ).fetchall()
    except Exception as e:
        logger.warning("notificar_aniversarios: %s", e)
        return []

    aniversariantes = [nome for nome, _ in rows]
    if not aniversariantes:
        return []

    if len(aniversariantes) == 1:
        titulo = "🎂 Aniversário hoje!"
        msg = f"{aniversariantes[0]} está fazendo aniversário hoje. Não esqueça de parabenizar!"
    else:
        nomes = ", ".join(aniversariantes[:3])
        resto = f" e mais {len(aniversariantes)-3}" if len(aniversariantes) > 3 else ""
        titulo = f"🎂 {len(aniversariantes)} aniversários hoje!"
        msg = f"{nomes}{resto} fazem aniversário hoje!"

    notificar(titulo, msg, duracao=8)
    return aniversariantes


def notificar_alertas_criticos() -> None:
    """Verifica alertas críticos e envia notificação push se houver.

    Deve ser chamada uma vez por processo via thread daemon.
    """
    global _alertas_criticos_notificados
    if _alertas_criticos_notificados or sys.platform != "win32":
        # Fora do Windows o toast não aparece: gerar os alertas aqui só
        # duplicava o trabalho pesado (todas as consultas + ML) no boot da nuvem.
        return
    _alertas_criticos_notificados = True

    try:
        from utils.dashboard_alertas import GeradorAlertasRH
        alertas = GeradorAlertasRH().gerar_todos_alertas()
        criticos = [a for a in alertas if a.severidade == "CRÍTICA"]

        if criticos:
            n = len(criticos)
            titulo = f"⚠️ {n} alerta{'s' if n > 1 else ''} crítico{'s' if n > 1 else ''}"
            exemplos = "; ".join(
                f"{a.funcionario}: {a.mensagem[:40]}" for a in criticos[:2]
            )
            msg = f"{exemplos}{'...' if n > 2 else ''}"
            notificar(titulo, msg, duracao=8)
    except Exception as e:
        logger.debug("notificar_alertas_criticos: %s", e)
