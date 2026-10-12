# -*- coding: utf-8 -*-
"""
utils/portal_acesso.py — Segurança do Portal do Colaborador
============================================================
O link pessoal (token HMAC) sozinho não basta: quem pegasse o celular abria holerite e salário.

  • Versão do link: o RH pode "Gerar link novo" — a versão sobe e o link antigo para de funcionar
    (versão 1 = assinatura antiga, então os links já distribuídos seguem válidos até isso).
  • PIN: criado pelo próprio funcionário no 1º acesso, confirmando os 4 últimos dígitos do CPF.
    Guardado como PBKDF2 (nunca em texto). 5 erros bloqueiam por 15 minutos. O RH pode resetar.
  • Lembrar o aparelho por 30 dias: cookie assinado que deixa de valer se a versão do link
    mudar ou o PIN for trocado/resetado.

  • Ciência: "Li e estou ciente" de comunicados e holerites, com data e hora (o RH consulta).

Tabelas portal_acesso e portal_ciencias (migração 4.13).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

PIN_MIN, PIN_MAX = 4, 6
TENTATIVAS_MAX = 5
BLOQUEIO_MIN = 15
LEMBRAR_DIAS = 30
COOKIE_LEMBRAR = "kit_portal_lembrar"
_ITERACOES = 120_000


def _chave() -> bytes:
    try:
        from utils.portal_colaborador import _chave as _k
    except ImportError:
        from portal_colaborador import _chave as _k
    return _k()


def _norm(nome: str) -> str:
    return str(nome or "").strip()


def _linha(nome: str) -> tuple | None:
    """(versao, pin_hash, pin_salt, tentativas, bloqueado_ate) ou None."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT versao, pin_hash, pin_salt, tentativas, bloqueado_ate "
            "FROM portal_acesso WHERE funcionario = ?", (_norm(nome),),
        ).fetchone()


def _garantir_linha(conn, nome: str) -> None:
    conn.execute("INSERT OR IGNORE INTO portal_acesso (funcionario) VALUES (?)", (_norm(nome),))


# ─── Versão do link ──────────────────────────────────────────────────────────

def versao(nome: str) -> int:
    """Versão atual do link (1 se nunca foi trocado ou a tabela ainda não existe)."""
    try:
        row = _linha(nome)
    except Exception as e:
        logger.debug("portal_acesso.versao: %s", e)
        return 1
    return int(row[0] or 1) if row else 1


def gerar_link_novo(nome: str) -> int:
    """Sobe a versão: o link antigo e os aparelhos lembrados param de funcionar. Devolve a nova versão."""
    with get_connection() as conn:
        _garantir_linha(conn, nome)
        conn.execute(
            "UPDATE portal_acesso SET versao = COALESCE(versao, 1) + 1, tentativas = 0, bloqueado_ate = NULL, "
            "atualizado_em = datetime('now','localtime') WHERE funcionario = ?", (_norm(nome),),
        )
        return int(conn.execute("SELECT versao FROM portal_acesso WHERE funcionario = ?",
                                (_norm(nome),)).fetchone()[0])


# ─── PIN ─────────────────────────────────────────────────────────────────────

def _hash_pin(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), _ITERACOES).hex()


def tem_pin(nome: str) -> bool:
    try:
        row = _linha(nome)
    except Exception:
        return False
    return bool(row and row[1])


def bloqueado_ate(nome: str) -> datetime | None:
    """Até quando o acesso está bloqueado por erros de PIN (None se liberado)."""
    try:
        row = _linha(nome)
    except Exception:
        return None
    if not row or not row[4]:
        return None
    try:
        ate = datetime.fromisoformat(str(row[4]))
    except ValueError:
        return None
    return ate if ate > datetime.now() else None


def _registrar_erro(nome: str) -> None:
    with get_connection() as conn:
        _garantir_linha(conn, nome)
        conn.execute("UPDATE portal_acesso SET tentativas = COALESCE(tentativas, 0) + 1 WHERE funcionario = ?",
                     (_norm(nome),))
        n = conn.execute("SELECT tentativas FROM portal_acesso WHERE funcionario = ?",
                         (_norm(nome),)).fetchone()[0]
        if int(n or 0) >= TENTATIVAS_MAX:
            ate = (datetime.now() + timedelta(minutes=BLOQUEIO_MIN)).isoformat(timespec="seconds")
            conn.execute("UPDATE portal_acesso SET tentativas = 0, bloqueado_ate = ? WHERE funcionario = ?",
                         (ate, _norm(nome)))


def _cpf_final(nome: str) -> str:
    """4 últimos dígitos do CPF do cadastro ('' se não houver)."""
    try:
        from utils.cpf_cripto import decifrar_cpf
    except ImportError:
        from cpf_cripto import decifrar_cpf
    with get_connection() as conn:
        row = conn.execute("SELECT cpf FROM funcionarios WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?)) LIMIT 1",
                           (_norm(nome),)).fetchone()
    digitos = "".join(ch for ch in str(decifrar_cpf(row[0]) if row and row[0] else "") if ch.isdigit())
    return digitos[-4:] if len(digitos) >= 4 else ""


def criar_pin(nome: str, cpf_final: str, pin: str, confirmacao: str) -> tuple[bool, str]:
    """1º acesso: confere os 4 últimos do CPF e grava o PIN. Devolve (ok, mensagem)."""
    if bloqueado_ate(nome):
        return False, "Acesso bloqueado por tentativas erradas. Tente mais tarde."
    if tem_pin(nome):
        return False, "Você já tem um PIN. Use-o para entrar (ou peça ao RH para resetar)."
    pin = str(pin or "").strip()
    if not (pin.isdigit() and PIN_MIN <= len(pin) <= PIN_MAX):
        return False, f"O PIN deve ter de {PIN_MIN} a {PIN_MAX} números."
    if pin != str(confirmacao or "").strip():
        return False, "Os dois PINs digitados são diferentes."
    esperado = _cpf_final(nome)
    if not esperado:
        return False, "Seu CPF não está no cadastro. Procure o RH para liberar o acesso."
    if not hmac.compare_digest(str(cpf_final or "").strip(), esperado):
        _registrar_erro(nome)
        return False, "Os 4 últimos dígitos do CPF não conferem."
    salt = secrets.token_hex(16)
    with get_connection() as conn:
        _garantir_linha(conn, nome)
        conn.execute(
            "UPDATE portal_acesso SET pin_hash = ?, pin_salt = ?, tentativas = 0, bloqueado_ate = NULL, "
            "atualizado_em = datetime('now','localtime') WHERE funcionario = ?",
            (_hash_pin(pin, salt), salt, _norm(nome)),
        )
    return True, "PIN criado."


def conferir_pin(nome: str, pin: str) -> tuple[bool, str]:
    """Entrada com PIN. Devolve (ok, mensagem)."""
    ate = bloqueado_ate(nome)
    if ate:
        return False, f"Acesso bloqueado por tentativas erradas até {ate.strftime('%H:%M')}."
    try:
        row = _linha(nome)
    except Exception as e:
        logger.error("conferir_pin: %s", e)
        return False, "Não foi possível conferir o PIN agora. Tente de novo."
    if not row or not row[1]:
        return False, "Você ainda não criou seu PIN."
    if hmac.compare_digest(_hash_pin(str(pin or "").strip(), row[2]), row[1]):
        with get_connection() as conn:
            conn.execute("UPDATE portal_acesso SET tentativas = 0 WHERE funcionario = ?", (_norm(nome),))
        return True, "ok"
    _registrar_erro(nome)
    return False, "PIN incorreto."


def resetar_pin(nome: str) -> None:
    """RH: apaga o PIN (o funcionário cria outro no próximo acesso) e derruba aparelhos lembrados."""
    with get_connection() as conn:
        _garantir_linha(conn, nome)
        conn.execute(
            "UPDATE portal_acesso SET pin_hash = NULL, pin_salt = NULL, tentativas = 0, bloqueado_ate = NULL, "
            "atualizado_em = datetime('now','localtime') WHERE funcionario = ?", (_norm(nome),),
        )


def situacao(nome: str) -> dict:
    """Para a tela do RH: versão do link, se tem PIN e se está bloqueado."""
    ate = bloqueado_ate(nome)
    return {"versao": versao(nome), "tem_pin": tem_pin(nome),
            "bloqueado_ate": ate.strftime("%d/%m %H:%M") if ate else ""}


# ─── Ciência ─────────────────────────────────────────────────────────────────

def registrar_ciencia(nome: str, tipo: str, referencia: str) -> None:
    """Grava o "Li e estou ciente" (a primeira data vale; repetir não muda)."""
    with get_connection() as conn:
        conn.execute("INSERT OR IGNORE INTO portal_ciencias (funcionario, tipo, referencia) VALUES (?, ?, ?)",
                     (_norm(nome), tipo, str(referencia)))


def ciencia_em(nome: str, tipo: str, referencia: str) -> str:
    """Data/hora da ciência ('' se ainda não deu ciência ou a tabela não existe)."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT registrado_em FROM portal_ciencias WHERE funcionario = ? AND tipo = ? AND referencia = ?",
                (_norm(nome), tipo, str(referencia)),
            ).fetchone()
    except Exception as e:
        logger.debug("ciencia_em: %s", e)
        return ""
    return str(row[0]) if row else ""


def listar_ciencias(tipo: str, referencia: str) -> dict[str, str]:
    """RH: {funcionário: data/hora} de quem deu ciência naquele comunicado/holerite."""
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT funcionario, registrado_em FROM portal_ciencias WHERE tipo = ? AND referencia = ?",
                (tipo, str(referencia)),
            ).fetchall()
    except Exception as e:
        logger.error("listar_ciencias: %s", e)
        return {}
    return {r[0]: str(r[1]) for r in rows}


# ─── Lembrar o aparelho ──────────────────────────────────────────────────────

def _assinar_lembrar(nome: str, validade: int) -> str:
    row = _linha(nome)
    pin_hash = (row[1] if row else "") or ""
    msg = f"{_norm(nome)}|{versao(nome)}|{validade}|{pin_hash}".encode()
    return hmac.new(_chave(), msg, hashlib.sha256).hexdigest()[:40]


def token_lembrar(nome: str, agora: datetime | None = None) -> str:
    validade = int(((agora or datetime.now()) + timedelta(days=LEMBRAR_DIAS)).timestamp())
    corpo = base64.urlsafe_b64encode(_norm(nome).encode()).decode().rstrip("=")
    return f"{corpo}.{validade}.{_assinar_lembrar(nome, validade)}"


def aparelho_lembrado(nome: str, token: str, agora: datetime | None = None) -> bool:
    """True se o cookie é deste funcionário, não venceu e a versão do link / PIN não mudaram."""
    try:
        corpo, validade, sig = str(token or "").split(".")
        dono = base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)).decode()
        if dono != _norm(nome) or int(validade) < (agora or datetime.now()).timestamp():
            return False
        return hmac.compare_digest(sig, _assinar_lembrar(nome, int(validade)))
    except Exception:
        return False
