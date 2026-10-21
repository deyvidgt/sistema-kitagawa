# -*- coding: utf-8 -*-
"""
api/main.py — REST API para o Sistema Kitagawa
================================================
Expõe dados do banco SQLite via HTTP/JSON.

Iniciar:
    cd programa
    uvicorn api.main:app --host 0.0.0.0 --port 8001

Autenticação:
    Header: X-API-Key <chave> — a variável de ambiente KITAGAWA_API_KEY.
    Sem ela (ou com a antiga chave pública "kitagawa-dev-key") a API recusa tudo (503):
    o launcher a abre em 0.0.0.0, então qualquer PC da rede chegaria aos dados.
    Sem chave: só /ping e /qr (o QR traz um token de uso único).

Endpoints:
    GET  /health
    GET  /funcionarios?page=&limit=       (com paginação)
    GET  /funcionarios/{nome}/ponto?mes=YYYY-MM
    GET  /funcionarios/{nome}/banco_horas
    GET  /funcionarios/{nome}/ferias
    POST /ponto/entrada                   (integração relógio físico)
    POST /ponto/saida                     (integração relógio físico)
    GET  /relatorios/fechamento?mes=YYYY-MM
    GET  /alertas/compliance
"""
from __future__ import annotations

import os
import sys
import logging
import time
import uuid
from datetime import date, datetime
from typing import Optional, List, Dict, Any

# Garante que utils/ esteja acessível a partir de api/
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

try:
    from fastapi import FastAPI, HTTPException, Depends, Query, Request, Response
    from fastapi.security import APIKeyHeader
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
except ImportError:
    raise ImportError(
        "FastAPI não instalado. Execute: pip install fastapi uvicorn"
    )

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

# Horário de Brasília também quando subida direto pelo uvicorn (sem api/run.py nem launcher)
try:
    from utils.tz import aplicar_fuso_brasil
    aplicar_fuso_brasil()
except ImportError:
    pass

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# APLICAÇÃO
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Sistema Kitagawa API",
    description="API REST para integração com o Sistema Kitagawa de RH/SST",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

_CORS_ORIGINS = [o.strip() for o in os.environ.get("KITAGAWA_CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS or ["*"],
    allow_credentials=bool(_CORS_ORIGINS),
    allow_methods=["GET", "POST"],
    allow_headers=["X-API-Key", "Content-Type"],
)

# ─────────────────────────────────────────────────────────────────────────────
# REQUEST LOGGING MIDDLEWARE
# ─────────────────────────────────────────────────────────────────────────────

@app.middleware("http")
async def _log_requests(request: Request, call_next):
    req_id = str(uuid.uuid4())[:8]
    t0 = time.perf_counter()
    response = await call_next(request)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    logger.info(
        "api %s %s %s %dms id=%s",
        request.method, request.url.path,
        response.status_code, ms, req_id,
    )
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Response-Time"] = f"{ms}ms"
    return response

# ─────────────────────────────────────────────────────────────────────────────
# STARTUP
# ─────────────────────────────────────────────────────────────────────────────

@app.on_event("startup")
def _startup() -> None:
    if not _chave_configurada():
        logger.warning(
            "⚠️  KITAGAWA_API_KEY não configurada (ou é a antiga chave pública): a API vai "
            "recusar as requisições (503). Defina a variável de ambiente KITAGAWA_API_KEY."
        )

# ─────────────────────────────────────────────────────────────────────────────
# RATE LIMITER — janela deslizante em memória por chave de API
# ─────────────────────────────────────────────────────────────────────────────

import threading as _threading
import collections as _collections

_RATE_WINDOW_S  = int(os.environ.get("KITAGAWA_RATE_WINDOW",  "60"))   # segundos
_RATE_MAX_REQS  = int(os.environ.get("KITAGAWA_RATE_LIMIT",   "120"))  # req/janela

class _RateLimiter:
    """Sliding-window rate limiter — thread-safe, sem dependências externas."""
    def __init__(self) -> None:
        self._lock    = _threading.Lock()
        self._windows: dict[str, _collections.deque] = {}

    def check(self, key: str) -> bool:
        """Retorna True se a requisição está dentro do limite."""
        now = time.time()
        cutoff = now - _RATE_WINDOW_S
        with self._lock:
            if key not in self._windows:
                self._windows[key] = _collections.deque()
            dq = self._windows[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= _RATE_MAX_REQS:
                return False
            dq.append(now)
            return True

_rate_limiter = _RateLimiter()


# ─────────────────────────────────────────────────────────────────────────────
# AUTENTICAÇÃO
# ─────────────────────────────────────────────────────────────────────────────

_API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)

_NOME_RE = __import__("re").compile(r"^[A-ZÀ-Ú][A-ZÀ-Ú\s]{1,118}[A-ZÀ-Ú]$")


_CHAVE_PUBLICA_ANTIGA = "kitagawa-dev-key"  # estava no código e no terminal: nunca vale


def _chave_configurada() -> str:
    chave = os.environ.get("KITAGAWA_API_KEY", "").strip()
    return "" if chave == _CHAVE_PUBLICA_ANTIGA else chave


def _verify_api_key(api_key: Optional[str] = Depends(_API_KEY_HEADER)) -> str:
    expected = _chave_configurada()
    if not expected:
        raise HTTPException(status_code=503,
                            detail="API desativada: defina a variável de ambiente KITAGAWA_API_KEY no servidor.")
    if not api_key or not __import__("hmac").compare_digest(api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Chave de API inválida ou ausente.")
    if not _rate_limiter.check(api_key):
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit: máximo {_RATE_MAX_REQS} requisições por {_RATE_WINDOW_S}s.",
            headers={"Retry-After": str(_RATE_WINDOW_S)},
        )
    return api_key


def _validar_nome(nome: str) -> str:
    """Valida e normaliza o parâmetro de nome de funcionário."""
    nome = nome.strip()
    if not nome or len(nome) < 3 or len(nome) > 120:
        raise HTTPException(status_code=422, detail="Nome inválido: deve ter entre 3 e 120 caracteres.")
    return nome


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _row_to_dict(cursor, row) -> dict:
    if not cursor.description:
        return {}
    return {col[0]: row[i] for i, col in enumerate(cursor.description)}


def _fmt_date(d: Optional[str]) -> Optional[str]:
    if not d:
        return None
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return d


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/ping", tags=["Sistema"])
def ping():
    """Verifica se a API está no ar — sem autenticação."""
    return {"ok": True}


@app.get("/health", tags=["Sistema"])
def health(_: str = Depends(_verify_api_key)):
    """Verifica status da API e versão do schema."""
    try:
        with get_connection() as conn:
            versao = conn.execute(
                "SELECT MAX(versao) FROM schema_version"
            ).fetchone()[0] or "desconhecida"
    except Exception:
        versao = "desconhecida"
    return {"status": "ok", "version": "1.0.0", "schema": versao}


@app.get("/funcionarios/ativos", tags=["Funcionários"])
def funcionarios_ativos(_: str = Depends(_verify_api_key)) -> dict:
    """Lista nomes dos funcionários ativos (para o app de ponto)."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT nome FROM funcionarios
            WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')
            ORDER BY nome
            """
        ).fetchall()
    return {"ok": True, "funcionarios": [r[0] for r in rows if r[0]]}


@app.post("/ponto", tags=["Ponto"])
async def registrar_ponto_app(request: Request, _: str = Depends(_verify_api_key)) -> dict:
    """Recebe registro de ponto do app móvel."""
    try:
        dados = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="JSON inválido.")

    uid   = str(dados.get("id", "")).strip()
    nome  = str(dados.get("nome", "")).strip()
    tipo  = str(dados.get("tipo", "")).strip()
    ts    = str(dados.get("timestamp", "")).strip()

    if not uid or not nome or not tipo or not ts:
        raise HTTPException(status_code=422, detail="Campos obrigatórios: id, nome, tipo, timestamp.")

    prop      = str(dados.get("propriedade", "")).strip()
    servico   = str(dados.get("servico", "")).strip()
    maquina   = str(dados.get("maquina", "")).strip()
    frente    = str(dados.get("frente", "")).strip()
    horimetro = str(dados.get("horimetro", "")).strip()

    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO registros_app
                (id, nome, tipo, timestamp, propriedade, servico, maquina, frente, horimetro)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (uid, nome, tipo, ts, prop, servico, maquina, frente, horimetro),
        )

    return {"ok": True, "id": uid}


class _PontoBatidaPayload(BaseModel):
    nome: str
    data: Optional[str] = None   # YYYY-MM-DD; padrão = hoje
    hora: Optional[str] = None   # HH:MM; padrão = agora
    observacao: str = ""


@app.post("/ponto/entrada", tags=["Ponto"])
async def registrar_entrada_hardware(
    payload: _PontoBatidaPayload,
    _: str = Depends(_verify_api_key),
) -> dict:
    """Registra entrada na tabela `registros` — integração com relógios físicos."""
    nome = _validar_nome(payload.nome)
    data = payload.data or str(date.today())
    hora = payload.hora or datetime.now().strftime("%H:%M")
    try:
        datetime.strptime(data, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=422, detail="'data' deve ser YYYY-MM-DD.")

    with get_connection() as conn:
        existe = conn.execute(
            "SELECT id FROM registros WHERE nome=? AND data=?", (nome, data)
        ).fetchone()
        if existe:
            conn.execute(
                "UPDATE registros SET entrada=?, observacao=? WHERE nome=? AND data=?",
                (hora, payload.observacao, nome, data),
            )
            acao = "atualizado"
        else:
            conn.execute(
                "INSERT INTO registros (nome, data, entrada, observacao) VALUES (?,?,?,?)",
                (nome, data, hora, payload.observacao),
            )
            acao = "registrado"

    await _disparar_webhooks("ponto.entrada", {"nome": nome, "data": data, "hora": hora})
    return {"ok": True, "acao": acao, "nome": nome, "data": data, "entrada": hora}


@app.post("/ponto/saida", tags=["Ponto"])
async def registrar_saida_hardware(
    payload: _PontoBatidaPayload,
    _: str = Depends(_verify_api_key),
) -> dict:
    """Registra saída e recalcula total de horas na tabela `registros`."""
    nome = _validar_nome(payload.nome)
    data = payload.data or str(date.today())
    hora = payload.hora or datetime.now().strftime("%H:%M")
    try:
        datetime.strptime(data, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=422, detail="'data' deve ser YYYY-MM-DD.")

    with get_connection() as conn:
        row = conn.execute(
            "SELECT entrada, almoco_ida, almoco_retorno FROM registros WHERE nome=? AND data=?",
            (nome, data),
        ).fetchone()
        if not row:
            raise HTTPException(
                status_code=404,
                detail=f"Nenhum registro de entrada para '{nome}' em {data}.",
            )
        entrada_str, almoco_ida, alm_ret = row

        def _hm(s: str) -> int:
            h, m = s.split(":")
            return int(h) * 60 + int(m)

        total_h = 0.0
        try:
            if entrada_str:
                mins = _hm(hora) - _hm(entrada_str)
                if almoco_ida and alm_ret:
                    mins -= max(0, _hm(alm_ret) - _hm(almoco_ida))
                total_h = round(max(0, mins) / 60, 2)
        except Exception:
            pass

        conn.execute(
            "UPDATE registros SET saida=?, total_horas=? WHERE nome=? AND data=?",
            (hora, total_h, nome, data),
        )

    await _disparar_webhooks(
        "ponto.saida", {"nome": nome, "data": data, "hora": hora, "total_horas": total_h}
    )
    return {"ok": True, "nome": nome, "data": data, "saida": hora, "total_horas": total_h}


@app.get("/funcionarios", tags=["Funcionários"])
def listar_funcionarios(
    page: int = Query(1, ge=1, description="Página (começa em 1)"),
    limit: int = Query(50, ge=1, le=200, description="Itens por página"),
    _: str = Depends(_verify_api_key),
) -> dict:
    """Lista funcionários ativos com paginação. Retorna total, página atual e itens."""
    offset = (page - 1) * limit
    with get_connection() as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM funcionarios "
            "WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')"
        ).fetchone()[0]
        rows = conn.execute(
            """
            SELECT nome, COALESCE(cargo, funcao, '') as cargo,
                   COALESCE(equipe, '') as equipe,
                   COALESCE(status, 'ativo') as status,
                   COALESCE(data_admissao, '') as data_admissao,
                   COALESCE(CAST(salario_base AS TEXT), '0') as salario_base
            FROM funcionarios
            WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')
            ORDER BY nome
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    items = [
        {
            "nome": r[0], "cargo": r[1], "equipe": r[2],
            "status": r[3], "data_admissao": _fmt_date(r[4]),
            "salario_base": float(r[5] or 0),
        }
        for r in rows
    ]
    return {
        "total": total,
        "page": page,
        "limit": limit,
        "pages": max(1, (total + limit - 1) // limit),
        "items": items,
    }


@app.get("/funcionarios/{nome}/ponto", tags=["Ponto"])
def ponto_funcionario(
    nome: str,
    mes: str = Query(..., description="Mês no formato YYYY-MM"),
    _: str = Depends(_verify_api_key),
) -> List[dict]:
    """Registros de ponto de um funcionário em determinado mês."""
    nome = _validar_nome(nome)
    try:
        datetime.strptime(mes, "%Y-%m")
    except ValueError:
        raise HTTPException(status_code=422, detail="Parâmetro 'mes' deve estar no formato YYYY-MM.")

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT data, entrada, saida,
                   COALESCE(normal, 0) as normal,
                   COALESCE(extra_50, 0) as extra_50,
                   COALESCE(extra_100, 0) as extra_100,
                   COALESCE(total_horas, 0) as total_horas
            FROM registros
            WHERE nome = ? AND strftime('%Y-%m', data) = ?
            ORDER BY data
            """,
            (nome, mes),
        ).fetchall()

    return [
        {
            "data": r[0], "data_br": _fmt_date(r[0]),
            "entrada": r[1], "saida": r[2],
            "normal": r[3], "extra_50": r[4],
            "extra_100": r[5], "total_horas": r[6],
        }
        for r in rows
    ]


@app.get("/funcionarios/{nome}/banco_horas", tags=["Banco de Horas"])
def banco_horas_funcionario(
    nome: str,
    _: str = Depends(_verify_api_key),
) -> dict:
    """Saldo atual de banco de horas de um funcionário."""
    nome = _validar_nome(nome)
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
              COALESCE(SUM(CASE WHEN tipo='CREDITO' THEN horas ELSE 0 END), 0)
            - COALESCE(SUM(CASE WHEN tipo='DEBITO'  THEN horas ELSE 0 END), 0)
            FROM banco_horas WHERE nome_funcionario = ?
            """,
            (nome,),
        ).fetchone()
    saldo = round(float(row[0]) if row else 0.0, 2)
    return {
        "funcionario": nome,
        "saldo_horas": saldo,
        "saldo_label": f"{'crédito' if saldo >= 0 else 'débito'} de {abs(saldo):.2f}h",
    }


@app.get("/funcionarios/{nome}/ferias", tags=["Férias"])
def ferias_funcionario(
    nome: str,
    _: str = Depends(_verify_api_key),
) -> List[dict]:
    """Férias agendadas de um funcionário."""
    nome = _validar_nome(nome)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT data_inicio, data_fim, observacao, aprovado_por
            FROM ferias WHERE nome_funcionario = ?
            ORDER BY data_inicio
            """,
            (nome,),
        ).fetchall()
    return [
        {
            "data_inicio": r[0], "data_inicio_br": _fmt_date(r[0]),
            "data_fim": r[1], "data_fim_br": _fmt_date(r[1]),
            "observacao": r[2] or "", "aprovado_por": r[3] or "",
        }
        for r in rows
    ]


@app.get("/relatorios/fechamento", tags=["Relatórios"])
def fechamento_mensal(
    mes: str = Query(..., description="Mês no formato YYYY-MM"),
    _: str = Depends(_verify_api_key),
) -> List[dict]:
    """Resumo de horas mensais por funcionário."""
    try:
        datetime.strptime(mes, "%Y-%m")
    except ValueError:
        raise HTTPException(status_code=422, detail="Parâmetro 'mes' deve estar no formato YYYY-MM.")

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT nome,
                   ROUND(SUM(COALESCE(normal, 0)), 2)    as normal,
                   ROUND(SUM(COALESCE(extra_50, 0)), 2)  as extra_50,
                   ROUND(SUM(COALESCE(extra_100, 0)), 2) as extra_100,
                   ROUND(SUM(COALESCE(total_horas, 0)), 2) as total
            FROM registros
            WHERE strftime('%Y-%m', data) = ?
            GROUP BY nome
            ORDER BY nome
            """,
            (mes,),
        ).fetchall()
    return [
        {
            "funcionario": r[0],
            "mes": mes,
            "horas_normais": r[1],
            "horas_extra_50": r[2],
            "horas_extra_100": r[3],
            "total_horas": r[4],
        }
        for r in rows
    ]


@app.get("/alertas/compliance", tags=["Compliance"])
def alertas_compliance(_: str = Depends(_verify_api_key)) -> dict:
    """Resumo de pendências de compliance: CNH, NR, EPI."""
    hoje = str(date.today())
    resultado: dict = {}

    with get_connection() as conn:
        # CNH vencidas
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM cnh_funcionarios WHERE validade < ? AND validade != ''",
                (hoje,),
            ).fetchone()[0]
            resultado["cnh_vencidas"] = n
        except Exception:
            resultado["cnh_vencidas"] = None

        # NR vencidos
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM cursos_nr WHERE data_vencimento < ? AND ativo=1",
                (hoje,),
            ).fetchone()[0]
            resultado["nr_vencidos"] = n
        except Exception:
            resultado["nr_vencidos"] = None

        # EPI CA vencidos
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM epis WHERE ca_validade < ? AND ativo=1 AND ca_validade != ''",
                (hoje,),
            ).fetchone()[0]
            resultado["epi_ca_vencidos"] = n
        except Exception:
            resultado["epi_ca_vencidos"] = None

    total = sum(v for v in resultado.values() if v is not None)
    resultado["total_pendencias"] = total
    resultado["status"] = "ok" if total == 0 else "pendencias"
    resultado["data_verificacao"] = hoje
    return resultado


# ─────────────────────────────────────────────────────────────────────────────
# WEBHOOKS — configuração e disparo
# ─────────────────────────────────────────────────────────────────────────────

_DDL_WEBHOOKS = """
CREATE TABLE IF NOT EXISTS webhooks_config (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL UNIQUE,
    url         TEXT NOT NULL,
    evento      TEXT NOT NULL,
    ativo       INTEGER DEFAULT 1,
    secret      TEXT DEFAULT '',
    criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS webhooks_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    webhook_id      INTEGER,
    evento          TEXT NOT NULL,
    payload_json    TEXT DEFAULT '{}',
    status_code     INTEGER,
    resposta        TEXT DEFAULT '',
    criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
"""


def _garantir_webhooks() -> None:
    try:
        with get_connection() as conn:
            conn.executescript(_DDL_WEBHOOKS)
    except Exception:
        pass


class WebhookConfig(BaseModel):
    nome:   str
    url:    str
    evento: str
    secret: str = ""


@app.post("/webhooks", tags=["Webhooks"])
async def cadastrar_webhook(cfg: WebhookConfig, _key: str = Depends(_verify_api_key)):
    """Cadastra um novo endpoint de webhook."""
    _garantir_webhooks()
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO webhooks_config (nome, url, evento, secret) VALUES (?,?,?,?)",
                (cfg.nome, cfg.url, cfg.evento, cfg.secret),
            )
        return {"status": "ok", "mensagem": f"Webhook '{cfg.nome}' cadastrado."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/webhooks", tags=["Webhooks"])
async def listar_webhooks(_key: str = Depends(_verify_api_key)):
    """Lista todos os webhooks configurados."""
    _garantir_webhooks()
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT id, nome, url, evento, ativo, criado_em FROM webhooks_config"
            ).fetchall()
        return [{"id": r[0], "nome": r[1], "url": r[2],
                 "evento": r[3], "ativo": bool(r[4]), "criado_em": r[5]}
                for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/webhooks/{webhook_id}", tags=["Webhooks"])
async def remover_webhook(webhook_id: int, _key: str = Depends(_verify_api_key)):
    """Remove um webhook pelo ID."""
    try:
        with get_connection() as conn:
            conn.execute("DELETE FROM webhooks_config WHERE id=?", (webhook_id,))
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


async def _disparar_webhooks(evento: str, payload: dict) -> None:
    """Dispara webhooks assíncronos para o evento dado."""
    import httpx, json
    _garantir_webhooks()
    try:
        with get_connection() as conn:
            whs = conn.execute(
                "SELECT id, url, secret FROM webhooks_config WHERE evento=? AND ativo=1",
                (evento,),
            ).fetchall()
    except Exception:
        return

    for wh_id, url, secret in whs:
        import hmac, hashlib
        payload_str = json.dumps(payload, ensure_ascii=False, default=str)
        headers = {"Content-Type": "application/json", "X-Kitagawa-Event": evento}
        if secret:
            sig = hmac.new(secret.encode(), payload_str.encode(), hashlib.sha256).hexdigest()
            headers["X-Kitagawa-Signature"] = f"sha256={sig}"
        status_code = 0
        resposta    = ""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.post(url, content=payload_str, headers=headers)
                status_code = r.status_code
                resposta    = r.text[:500]
        except Exception as ex:
            resposta = str(ex)
        try:
            with get_connection() as conn:
                conn.execute(
                    "INSERT INTO webhooks_log (webhook_id, evento, payload_json, status_code, resposta) VALUES (?,?,?,?,?)",
                    (wh_id, evento, payload_str, status_code, resposta),
                )
        except Exception as e:
            logger.warning("webhook %s: envio não registrado em webhooks_log: %s", wh_id, e)


@app.post("/webhooks/disparar/{evento}", tags=["Webhooks"])
async def disparar_evento(evento: str, payload: dict, _key: str = Depends(_verify_api_key)):
    """Dispara manualmente um evento para todos os webhooks registrados."""
    await _disparar_webhooks(evento, payload)
    return {"status": "ok", "evento": evento}


@app.get("/webhooks/log", tags=["Webhooks"])
async def log_webhooks(_key: str = Depends(_verify_api_key)):
    """Retorna os últimos 100 registros de disparo de webhooks."""
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT evento, status_code, resposta, criado_em FROM webhooks_log ORDER BY id DESC LIMIT 100"
            ).fetchall()
        return [{"evento": r[0], "status": r[1], "resposta": r[2], "em": r[3]} for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────────────────────────────────────────────────────────────────
# QR PONTO — confirmação via FastAPI (HTML puro, sem Streamlit JS)
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/qr", tags=["QR Ponto"])
async def confirmar_qr(token: str = Query(...), tipo: str = Query(...)):
    """
    Página de confirmação QR para celular — sem autenticação, sem Streamlit.
    Retorna HTML puro → carrega instantaneamente no celular.
    """
    import html as _html
    from fastapi.responses import HTMLResponse
    from datetime import datetime, date

    try:
        from utils.qrponto import validar_e_consumir, registrar_batida, LABELS_BATIDA, ICONES_BATIDA, CORES_BATIDA
    except ImportError:
        from qrponto import validar_e_consumir, registrar_batida, LABELS_BATIDA, ICONES_BATIDA, CORES_BATIDA

    hora_atual = datetime.now().strftime("%H:%M")
    data_atual = date.today().strftime("%d/%m/%Y")

    dados = validar_e_consumir(token)

    if not dados:
        html = f"""<!DOCTYPE html><html><head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
        <title>QR Ponto</title>
        <style>body{{margin:0;font-family:sans-serif;display:flex;align-items:center;
          justify-content:center;min-height:100vh;background:#fff8f8;text-align:center;padding:2rem}}
        </style></head><body>
        <div>
          <div style="font-size:5rem">❌</div>
          <h2 style="color:#c0392b">QR Code inválido ou expirado</h2>
          <p style="color:#888">Peça ao gestor gerar um novo QR Code.</p>
          <p style="color:#bbb;font-size:.8rem">{hora_atual} — {data_atual}</p>
        </div>
        </body></html>"""
        return HTMLResponse(content=html, status_code=400)

    sucesso, _ = registrar_batida(dados["nome"], dados["tipo"])
    icone = ICONES_BATIDA.get(dados["tipo"], "✅")
    label = LABELS_BATIDA.get(dados["tipo"], dados["tipo"])
    cor   = CORES_BATIDA.get(dados["tipo"], "#27ae60")

    if sucesso:
        html = f"""<!DOCTYPE html><html><head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
        <title>Ponto Registrado</title>
        <style>
          body{{margin:0;font-family:sans-serif;background:linear-gradient(160deg,{cor}12,{cor}04);
               min-height:100vh;display:flex;flex-direction:column;align-items:center;
               justify-content:center;padding:2rem;box-sizing:border-box;text-align:center}}
          .badge{{display:inline-block;background:{cor};color:white;border-radius:50px;
                  padding:.35rem 1.4rem;font-size:.9rem;font-weight:600;margin:.75rem 0}}
          .hora{{font-size:3rem;font-weight:700;color:{cor};letter-spacing:2px;margin:.25rem 0}}
          .card{{margin-top:1.5rem;padding:1rem;background:white;border-radius:12px;
                 border:1px solid {cor}33;min-width:200px}}
          .footer{{margin-top:1.5rem;color:#ccc;font-size:.75rem}}
        </style></head><body>
        <div style="font-size:5rem">{icone}</div>
        <div class="badge">{label}</div>
        <h2 style="color:#2c3e50;margin:.5rem 0;font-size:1.6rem">{_html.escape(str(dados["nome"]).title())}</h2>
        <p class="hora">{hora_atual}</p>
        <p style="color:#95a5a6;font-size:.9rem">{data_atual}</p>
        <div class="card"><p style="color:#27ae60;font-size:.85rem;margin:0">✅ Ponto registrado com sucesso</p></div>
        <p class="footer">Sistema Kitagawa — pode fechar esta página</p>
        </body></html>"""
    else:
        html = f"""<!DOCTYPE html><html><head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
        <title>Erro</title>
        <style>body{{margin:0;font-family:sans-serif;display:flex;align-items:center;
          justify-content:center;min-height:100vh;background:#fffdf8;text-align:center;padding:2rem}}
        </style></head><body>
        <div>
          <div style="font-size:5rem">⚠️</div>
          <h2 style="color:#e67e22">Não foi possível registrar</h2>
          <p style="color:#888">{hora_atual} — {data_atual}</p>
        </div>
        </body></html>"""

    return HTMLResponse(content=html)
