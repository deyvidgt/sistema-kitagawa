# -*- coding: utf-8 -*-
"""
utils/email_envio.py — envio de documentos por e-mail (SMTP)
============================================================
Configuração (a primeira que existir):
  1. st.secrets["email"] = {host, porta, usuario, senha, remetente}
  2. banco (Configurações → 🔗 Integrações): email_smtp_* — senha cifrada com a chave do sistema
Gmail: host smtp.gmail.com, porta 587 e uma "senha de app" (não a senha da conta).
KITAGAWA_DEMO=1 nunca envia.
"""
from __future__ import annotations

import logging
import os
import re
import smtplib
from email.message import EmailMessage

try:
    from utils.db_config import get_configuracao, set_configuracao
except ImportError:
    from db_config import get_configuracao, set_configuracao

logger = logging.getLogger(__name__)

_CAMPOS = ("host", "porta", "usuario", "senha", "remetente")
_RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def email_valido(endereco: str) -> bool:
    return bool(_RE_EMAIL.match((endereco or "").strip()))


def _cifrar(valor: str) -> str:
    try:
        from utils.cpf_cripto import cifrar_cpf
    except ImportError:
        from cpf_cripto import cifrar_cpf
    return cifrar_cpf(valor) or ""


def _decifrar(valor: str) -> str:
    try:
        from utils.cpf_cripto import decifrar_cpf
    except ImportError:
        from cpf_cripto import decifrar_cpf
    return decifrar_cpf(valor) or ""


def configuracao() -> dict:
    """{host, porta, usuario, senha, remetente, origem} — origem: 'secrets' | 'banco' | ''."""
    try:
        import streamlit as st
        sec = dict(st.secrets.get("email", {}) or {})
    except Exception:
        sec = {}
    if sec.get("host"):
        cfg = {k: str(sec.get(k, "") or "") for k in _CAMPOS}
        cfg["origem"] = "secrets"
    else:
        cfg = {k: str(get_configuracao(f"email_smtp_{k}", "") or "") for k in _CAMPOS}
        cfg["senha"] = _decifrar(cfg["senha"]) if cfg["senha"] else ""
        cfg["origem"] = "banco" if cfg["host"] else ""
    cfg["porta"] = cfg["porta"] or "587"
    cfg["remetente"] = cfg["remetente"] or cfg["usuario"]
    return cfg


def configurado() -> bool:
    c = configuracao()
    return bool(c["host"] and c["usuario"] and c["senha"])


def salvar_configuracao(host: str, porta: int, usuario: str, senha: str, remetente: str = "") -> None:
    """Grava no banco. Senha vazia mantém a que já estava salva."""
    if not host.strip() or not usuario.strip():
        raise ValueError("Informe o servidor e o usuário.")
    if remetente.strip() and not email_valido(remetente):
        raise ValueError("Remetente inválido.")
    set_configuracao("email_smtp_host", host.strip())
    set_configuracao("email_smtp_porta", str(int(porta)))
    set_configuracao("email_smtp_usuario", usuario.strip())
    set_configuracao("email_smtp_remetente", remetente.strip())
    if senha:
        set_configuracao("email_smtp_senha", _cifrar(senha))


def enviar(para: str, assunto: str, corpo: str, anexos: list[tuple[str, bytes, str]] | None = None) -> None:
    """Envia o e-mail. anexos = [(nome_arquivo, bytes, mime)]. Levanta erro com motivo legível."""
    if os.environ.get("KITAGAWA_DEMO") == "1":
        raise RuntimeError("Modo demonstração: envio de e-mail desligado.")
    if not email_valido(para):
        raise ValueError(f"E-mail inválido: {para or '(vazio)'}")
    c = configuracao()
    if not (c["host"] and c["usuario"] and c["senha"]):
        raise RuntimeError("E-mail não configurado (Configurações → 🔗 Integrações).")
    msg = EmailMessage()
    msg["From"] = c["remetente"]
    msg["To"] = para.strip()
    msg["Subject"] = assunto
    msg.set_content(corpo)
    for nome, dados, mime in anexos or []:
        principal, _, sub = (mime or "application/octet-stream").partition("/")
        msg.add_attachment(dados, maintype=principal, subtype=sub or "octet-stream", filename=nome)
    porta = int(c["porta"])
    try:
        if porta == 465:
            with smtplib.SMTP_SSL(c["host"], porta, timeout=20) as s:
                s.login(c["usuario"], c["senha"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(c["host"], porta, timeout=20) as s:
                s.starttls()
                s.login(c["usuario"], c["senha"])
                s.send_message(msg)
    except smtplib.SMTPAuthenticationError as e:
        raise RuntimeError("Usuário ou senha do e-mail recusados pelo servidor "
                           "(no Gmail, use uma senha de app).") from e
    logger.info("email_envio: '%s' enviado para %s", assunto, para)


def email_do_funcionario(nome: str) -> str:
    try:
        from utils.db import get_connection
    except ImportError:
        from db import get_connection
    try:
        with get_connection() as conn:
            row = conn.execute("SELECT COALESCE(email, '') FROM funcionarios WHERE nome = ?", (nome,)).fetchone()
    except Exception:
        return ""
    return (row[0] if row else "") or ""


def botao_enviar(nome_funcionario: str, assunto: str, corpo: str, anexos: list[tuple[str, bytes, str]],
                 chave: str) -> None:
    """Campo de e-mail (preenchido com o do cadastro) + botão Enviar. Só aparece se o e-mail
    estiver configurado."""
    import streamlit as st
    if not configurado():
        st.caption("✉️ Para enviar por e-mail, configure em Configurações → 🔗 Integrações.")
        return
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    para = c1.text_input("Enviar para", value=email_do_funcionario(nome_funcionario), key=f"{chave}_para",
                         placeholder="email@exemplo.com")
    if c2.button("✉️ Enviar", key=f"{chave}_btn", width="stretch"):
        try:
            enviar(para, assunto, corpo, anexos)
            st.success(f"✅ Enviado para {para}.")
        except Exception as e:
            st.error(f"❌ Não foi possível enviar. Motivo: {e}")
