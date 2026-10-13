# -*- coding: utf-8 -*-
"""
utils/webhooks.py — avisa sistemas externos quando algo acontece no RH.

Os endereços ficam em webhooks_config (cadastro em Configurações → Integrações ou pela API).
O envio roda numa thread: a tela não espera a resposta. Cada envio fica em webhooks_log.
Mesmo formato da API (api/main.py): POST JSON, cabeçalho X-Kitagawa-Event e, com segredo,
X-Kitagawa-Signature = "sha256=" + HMAC-SHA256 do corpo.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import threading

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

EVENTOS: dict[str, str] = {
    "funcionario.admitido": "Funcionário cadastrado",
    "funcionario.desligado": "Funcionário desligado",
    "solicitacao.aprovada": "Solicitação aprovada (férias, abono, troca de escala...)",
    "ponto.entrada": "Batida de entrada (pela API)",
    "ponto.saida": "Batida de saída (pela API)",
}


def _assinatura(secret: str, corpo: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), corpo.encode(), hashlib.sha256).hexdigest()


def _enviar(wh_id: int, url: str, secret: str, evento: str, corpo: str) -> None:
    import requests
    headers = {"Content-Type": "application/json", "X-Kitagawa-Event": evento}
    if secret:
        headers["X-Kitagawa-Signature"] = _assinatura(secret, corpo)
    status, resposta = 0, ""
    try:
        r = requests.post(url, data=corpo.encode("utf-8"), headers=headers, timeout=10)
        status, resposta = r.status_code, r.text[:500]
    except Exception as e:
        resposta = str(e)[:500]
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO webhooks_log (webhook_id, evento, payload_json, status_code, resposta) "
                "VALUES (?,?,?,?,?)",
                (wh_id, evento, corpo, status, resposta),
            )
    except Exception as e:
        logger.warning("webhooks: log não gravado: %s", e)


def disparar(evento: str, payload: dict) -> int:
    """Envia o evento a todos os webhooks ativos dele, em segundo plano.
    Devolve quantos envios foram iniciados. Nunca levanta erro (quem chama não pode quebrar)."""
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return 0
    try:
        with get_connection() as conn:
            whs = conn.execute(
                "SELECT id, url, COALESCE(secret, '') FROM webhooks_config WHERE evento = ? AND ativo = 1",
                (evento,),
            ).fetchall()
    except Exception as e:
        logger.warning("webhooks.disparar(%s): %s", evento, e)
        return 0
    if not whs:
        return 0
    corpo = json.dumps({"evento": evento, **payload}, ensure_ascii=False, default=str)

    def _todos():
        for wh_id, url, secret in whs:
            _enviar(wh_id, url, secret, evento, corpo)

    threading.Thread(target=_todos, daemon=True, name=f"webhook-{evento}").start()
    return len(whs)


def listar() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, nome, url, evento, ativo, criado_em FROM webhooks_config ORDER BY nome"
        ).fetchall()
    return [{"id": r[0], "nome": r[1], "url": r[2], "evento": r[3], "ativo": bool(r[4]),
             "criado_em": r[5]} for r in rows]


def cadastrar(nome: str, url: str, evento: str, secret: str = "") -> None:
    nome, url = nome.strip(), url.strip()
    if not nome:
        raise ValueError("Informe um nome.")
    if not url.startswith(("https://", "http://")):
        raise ValueError("O endereço precisa começar com https:// (ou http://).")
    if evento not in EVENTOS:
        raise ValueError("Evento desconhecido.")
    with get_connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO webhooks_config (nome, url, evento, secret) VALUES (?,?,?,?)",
            (nome, url, evento, secret.strip()),
        )


def remover(wh_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM webhooks_config WHERE id = ?", (int(wh_id),))


def ultimos_envios(limite: int = 30) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT l.criado_em, COALESCE(c.nome, '(removido)'), l.evento, l.status_code, l.resposta "
            "FROM webhooks_log l LEFT JOIN webhooks_config c ON c.id = l.webhook_id "
            "ORDER BY l.id DESC LIMIT ?",
            (int(limite),),
        ).fetchall()
    return [{"quando": r[0], "webhook": r[1], "evento": r[2], "status": r[3], "resposta": r[4]}
            for r in rows]
