# -*- coding: utf-8 -*-
"""
utils/qrponto.py — Registro de Ponto via QR Code
==================================================
Permite que funcionários registrem entrada/saída/almoço pelo celular,
escaneando um QR Code gerado pelo gestor — sem precisar acessar o PC.

COMO FUNCIONA
-------------
1. Gestor abre aba "QR Ponto" → seleciona funcionário e tipo de batida
2. Sistema gera um token HMAC-SHA256 com validade de 30 min e monta a URL:
       http://<ip>:8501/?qr=<token>&tipo=entrada
3. QR Code é exibido em tela — funcionário escaneia com qualquer celular
4. Link abre página de confirmação → sistema valida, registra e recalcula horas

SEGURANÇA
---------
  - Token = HMAC-SHA256(chave_secreta, funcionario|tipo|timestamp)
  - Validade: 30 minutos (configurável em VALIDADE_SEGUNDOS)
  - Uso único: token marcado como usado após primeira leitura (anti-replay)
  - Verificação de férias antes de registrar
  - Recalculo automático de horas ao registrar saída
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import sqlite3
import time
import socket
from datetime import datetime, date, timezone, timedelta
from typing import Optional

import streamlit as st
import streamlit.components.v1 as _stcv1

logger = logging.getLogger(__name__)

# Brasília = UTC-3 (sem DST desde 2019)
_TZ_BR = timezone(timedelta(hours=-3))


def _agora_br() -> datetime:
    """datetime atual no fuso de Brasília."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Sao_Paulo"))
    except Exception:
        return datetime.now(_TZ_BR)


def _hoje_br() -> date:
    return _agora_br().date()


MESES_PT = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURAÇÃO
# ─────────────────────────────────────────────────────────────────────────────

VALIDADE_SEGUNDOS = 30 * 60   # 30 minutos
PORTA_STREAMLIT   = 8501
PORTA_API         = 8001

# ✅ SUG 3: Rate limiting — proteção contra força bruta de tokens QR
LIMITE_FALHAS_QR   = 10    # tentativas inválidas antes de bloquear
JANELA_BLOQUEIO_QR = 60    # segundos de bloqueio após atingir o limite
JANELA_CONTAGEM_QR = 300   # janela de 5 min para contar as tentativas

TIPOS_BATIDA = ["entrada", "almoco_ida", "almoco_retorno", "saida"]
LABELS_BATIDA = {
    "entrada":        "☀️ Entrada",
    "almoco_ida":     "🍽️ Saída Almoço",
    "almoco_retorno": "🔁 Retorno Almoço",
    "saida":          "🌙 Saída",
}
ICONES_BATIDA = {
    "entrada":        "☀️",
    "almoco_ida":     "🍽️",
    "almoco_retorno": "🔁",
    "saida":          "🌙",
}
CORES_BATIDA = {
    "entrada":        "#27ae60",
    "almoco_ida":     "#e67e22",
    "almoco_retorno": "#2980b9",
    "saida":          "#8e44ad",
}


# ─────────────────────────────────────────────────────────────────────────────
# BANCO — tabela de tokens QR
# ─────────────────────────────────────────────────────────────────────────────

def _db_path() -> str:
    try:
        from config import Config
        return str(Config.db.get_db_path())
    except Exception:
        return "ponto_funcionarios.db"


def _conn() -> sqlite3.Connection:
    """
    Conexão SQLite local com WAL — **não** usa get_connection() do módulo db.py.

    ✅ SUG 10 — Razão intencional do padrão local:
    qrponto.py é processado por processar_qr_se_presente() ANTES da autenticação
    e antes de qualquer renderização do app (ver app.py). Nesse momento o contexto
    Streamlit pode estar em estado parcial e get_connection() (que chama Config e
    verifica WAL) pode falhar em edge cases de inicialização. _conn() é a versão
    mínima e autocontida que garante que o registro de batida QR nunca falhe por
    dependência de inicialização. WAL é habilitado explicitamente para consistência.
    """
    conn = sqlite3.connect(_db_path(), timeout=10, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def _criar_tabela() -> None:
    with _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS qr_tokens (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                token      TEXT    NOT NULL UNIQUE,
                nome       TEXT    NOT NULL,
                tipo       TEXT    NOT NULL,
                expira_em  INTEGER NOT NULL,
                usado      INTEGER NOT NULL DEFAULT 0,
                criado_em  TEXT    DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_qr_expira
            ON qr_tokens (expira_em, usado)
        """)
        # ✅ SUG 3: tabela de rate limiting — protege contra força bruta de tokens.
        # Registra tentativas inválidas por IP; bloqueia após LIMITE_FALHAS_QR tentativas
        # numa janela de JANELA_BLOQUEIO_QR segundos.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS qr_rate_limit (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                ip         TEXT    NOT NULL,
                tentativa  INTEGER NOT NULL DEFAULT CURRENT_TIMESTAMP,
                bloqueado_ate INTEGER DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_qr_rl_ip
            ON qr_rate_limit (ip, tentativa)
        """)


def _limpar_tokens_expirados() -> None:
    """Remove tokens expirados há mais de 1 hora do banco."""
    try:
        limite = int(time.time()) - 3600
        with _conn() as conn:
            conn.execute(
                "DELETE FROM qr_tokens WHERE expira_em < ? OR usado = 1",
                (limite,)
            )
    except Exception as _e_clean:
        logger.debug("qrponto._limpar_tokens_expirados: %s", _e_clean)


# ✅ SUG 3 — Funções de rate limiting ─────────────────────────────────────────

def _obter_ip_cliente() -> str:
    """Obtém IP do cliente via st.context ou fallback para hostname."""
    try:
        # Streamlit >= 1.30 expõe st.context.headers
        headers = st.context.headers  # type: ignore[attr-defined]
        ip = (
            headers.get("X-Forwarded-For", "").split(",")[0].strip()
            or headers.get("X-Real-IP", "")
            or "local"
        )
        return ip or "local"
    except Exception:
        return socket.gethostname()


def _verificar_rate_limit(ip: str) -> bool:
    """
    Retorna True se o IP está bloqueado.
    Registra a tentativa e aplica bloqueio se atingir o limite.
    """
    agora = int(time.time())
    try:
        with _conn() as conn:
            # Verifica bloqueio ativo
            row = conn.execute(
                "SELECT bloqueado_ate FROM qr_rate_limit WHERE ip=? ORDER BY id DESC LIMIT 1",
                (ip,)
            ).fetchone()
            if row and row[0] and agora < row[0]:
                restante = row[0] - agora
                logger.warning("qrponto: IP %s bloqueado por mais %ds", ip, restante)
                return True  # bloqueado

            # Conta tentativas recentes (dentro da janela)
            janela_inicio = agora - JANELA_CONTAGEM_QR
            contagem = conn.execute(
                "SELECT COUNT(*) FROM qr_rate_limit WHERE ip=? AND tentativa >= ?",
                (ip, janela_inicio)
            ).fetchone()[0]

            # Registra esta tentativa
            conn.execute(
                "INSERT INTO qr_rate_limit (ip, tentativa) VALUES (?, ?)",
                (ip, agora)
            )

            if contagem >= LIMITE_FALHAS_QR:
                # Aplica bloqueio
                bloqueado_ate = agora + JANELA_BLOQUEIO_QR
                conn.execute(
                    "UPDATE qr_rate_limit SET bloqueado_ate=? WHERE ip=?",
                    (bloqueado_ate, ip)
                )
                logger.warning(
                    "qrponto: IP %s bloqueado por %ds após %d tentativas",
                    ip, JANELA_BLOQUEIO_QR, contagem
                )
                return True

    except Exception as e:
        logger.error("qrponto: erro no rate limit: %s", e)
    return False


def _registrar_falha_rate_limit(ip: str) -> None:
    """Registra falha de validação para o rate limiter."""
    _verificar_rate_limit(ip)  # já registra a tentativa internamente


# ─────────────────────────────────────────────────────────────────────────────
# TOKENS — geração e validação
# ─────────────────────────────────────────────────────────────────────────────

def _chave_secreta() -> bytes:
    """Obtém a chave secreta do sistema. Fallback derivado do hostname."""
    try:
        chave = st.secrets.get("KITAGAWA_FERNET_KEY", "")
        if chave:
            return chave.encode()[:32].ljust(32, b"0")
    except Exception as _e_key:
        logger.debug("qrponto._obter_chave_qr: %s", _e_key)
    host = socket.gethostname().encode()
    return hashlib.sha256(b"kitagawa-qr-" + host).digest()[:32]


def gerar_token(nome: str, tipo: str) -> str:
    """Gera token HMAC-SHA256 único, persiste no banco e limpa expirados."""
    _criar_tabela()
    _limpar_tokens_expirados()

    agora     = int(time.time())
    expira_em = agora + VALIDADE_SEGUNDOS
    payload   = f"{nome}|{tipo}|{agora}".encode()
    token     = hmac.new(_chave_secreta(), payload, hashlib.sha256).hexdigest()

    with _conn() as conn:
        conn.execute(
            "DELETE FROM qr_tokens WHERE nome=? AND tipo=? AND usado=0",
            (nome, tipo)
        )
        conn.execute(
            "INSERT INTO qr_tokens (token, nome, tipo, expira_em) VALUES (?,?,?,?)",
            (token, nome, tipo, expira_em)
        )

    logger.info("qrponto: token gerado — %s / %s (%d min)", nome, tipo, VALIDADE_SEGUNDOS // 60)
    return token


def validar_e_consumir(token: str) -> Optional[dict]:
    """Valida o token e marca como usado. Retorna {'nome', 'tipo'} ou None.

    ✅ SUG 3: verificação de rate limiting por IP antes de qualquer acesso ao banco.
    Bloqueia IPs que tentam força bruta de tokens inválidos.
    """
    _criar_tabela()
    agora = int(time.time())

    # Rate limiting por IP
    ip_cliente = _obter_ip_cliente()
    if _verificar_rate_limit(ip_cliente):
        logger.warning("qrponto: requisição bloqueada por rate limit — IP %s", ip_cliente)
        return None

    try:
        with _conn() as conn:
            row = conn.execute(
                "SELECT id, nome, tipo, expira_em, usado FROM qr_tokens WHERE token=?",
                (token,)
            ).fetchone()

            if not row:
                logger.warning("qrponto: token não encontrado — IP %s", ip_cliente)
                _registrar_falha_rate_limit(ip_cliente)
                return None
            tid, nome, tipo, expira_em, usado = row

            if usado:
                logger.warning("qrponto: token já usado — %s / %s", nome, tipo)
                _registrar_falha_rate_limit(ip_cliente)
                return None
            if agora > expira_em:
                logger.warning("qrponto: token expirado — %s / %s", nome, tipo)
                _registrar_falha_rate_limit(ip_cliente)
                return None

            conn.execute("UPDATE qr_tokens SET usado=1 WHERE id=?", (tid,))
            logger.info("qrponto: token consumido — %s / %s (IP %s)", nome, tipo, ip_cliente)
            return {"nome": nome, "tipo": tipo}
    except Exception as e:
        logger.error("qrponto: erro ao validar token: %s", e)
        return None


# ─────────────────────────────────────────────────────────────────────────────
# REGISTRO DA BATIDA
# ─────────────────────────────────────────────────────────────────────────────

def registrar_batida(nome: str, tipo: str) -> tuple[bool, str]:
    """
    Registra batida de ponto. Verifica férias, cria/atualiza registro
    e recalcula horas automaticamente ao registrar saída.
    """
    hora_agora = _agora_br().strftime("%H:%M")
    data_hoje  = _hoje_br().isoformat()

    if tipo not in TIPOS_BATIDA:
        return False, f"Tipo de batida inválido: {tipo}"

    # Verificar férias
    try:
        from utils.db import verificar_se_e_ferias
        if verificar_se_e_ferias(nome, data_hoje):
            return False, f"{nome} está em férias hoje — batida não registrada."
    except Exception as _e_fer:
        logger.debug("qrponto._verificar_ferias: %s — prosseguindo sem verificação", _e_fer)

    try:
        from utils.db import get_connection
        registro_id = None

        with get_connection() as conn:
            row = conn.execute(
                "SELECT id FROM registros WHERE nome=? AND data=?",
                (nome, data_hoje)
            ).fetchone()

            agora_iso = _agora_br().isoformat()

            if row:
                registro_id = row[0]
                # ✅ FIX: atualiza ambas as tabelas para manter consistência.
                # A versão anterior só atualizava `registros`, deixando
                # `registros_ponto` com o horário anterior — o que causava
                # divergência nos relatórios e no recálculo em lote.
                for tabela in ("registros", "registros_ponto"):
                    conn.execute(
                        f"UPDATE {tabela} SET {tipo}=?, updated_at=? WHERE nome=? AND data=?",
                        (hora_agora, agora_iso, nome, data_hoje)
                    )
            else:
                campos = {
                    "nome":           nome,
                    "data":           data_hoje,
                    "entrada":        hora_agora if tipo == "entrada"        else None,
                    "almoco_ida":     hora_agora if tipo == "almoco_ida"     else None,
                    "almoco_retorno": hora_agora if tipo == "almoco_retorno" else None,
                    "saida":          hora_agora if tipo == "saida"          else None,
                    "normal":         0.0,
                    "extra_50":       0.0,
                    "extra_100":      0.0,
                    "total_horas":    0.0,
                    "observacao":     "via QR Ponto",
                    "created_at":     agora_iso,
                    "updated_at":     agora_iso,
                }
                cols   = ", ".join(k for k, v in campos.items() if v is not None)
                vals   = [v for v in campos.values() if v is not None]
                placeh = ", ".join("?" for _ in vals)
                # ✅ FIX: grava em ambas as tabelas na inserção inicial
                cursor = conn.execute(
                    f"INSERT OR IGNORE INTO registros ({cols}) VALUES ({placeh})", vals
                )
                registro_id = cursor.lastrowid
                conn.execute(
                    f"INSERT OR IGNORE INTO registros_ponto ({cols}) VALUES ({placeh})", vals
                )

        # Recalcular horas ao registrar saída
        if tipo == "saida" and registro_id:
            try:
                from utils.calculos import recalcular_horas_dia
                recalcular_horas_dia(registro_id)
            except Exception as e:
                logger.warning("qrponto: recálculo falhou: %s", e)

        # Invalida cache
        try:
            from utils.cache import invalidar
            invalidar("registros")
        except Exception as _e_inv:
            logger.debug("qrponto: falha ao invalidar cache de registros — %s", _e_inv)

        logger.info("qrponto: %s / %s / %s registrado", nome, tipo, hora_agora)
        return True, f"{LABELS_BATIDA.get(tipo, tipo)} de **{nome}** às **{hora_agora}**"

    except Exception as e:
        logger.error("qrponto: erro ao registrar batida: %s", e)
        return False, f"Erro interno: {e}"


# ─────────────────────────────────────────────────────────────────────────────
# URL E QR HTML
# ─────────────────────────────────────────────────────────────────────────────

def _ip_local() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "localhost"


def _api_disponivel(ip: str) -> bool:
    """Confirma que nosso FastAPI está servindo /ping (não apenas porta aberta)."""
    try:
        import urllib.request as _req
        url = f"http://{ip}:{PORTA_API}/ping"
        with _req.urlopen(url, timeout=1) as r:
            return r.status == 200
    except Exception:
        return False


def _base_url_publica() -> str:
    """Retorna base URL acessível externamente.

    No Streamlit Cloud, Host header é o domínio público (ex:
    sistemarhkitagawa.streamlit.app) — usamos HTTPS. Em LAN, usamos
    o IP local com porta 8501.
    """
    try:
        import streamlit as _st
        host = _st.context.headers.get("Host", "")
        if host and not any(h in host for h in ("localhost", "127.0.0.1", "0.0.0.0")):
            # Remove porta se presente — em cloud o Host não tem porta
            hostname = host.split(":")[0]
            porta_hdr = host.split(":")[1] if ":" in host else None
            # Se parece cloud (sem porta explícita ou porta 443) → HTTPS
            if porta_hdr is None or porta_hdr == "443":
                return f"https://{hostname}"
            # LAN com porta explícita → HTTP
            return f"http://{host}"
    except Exception:
        pass
    return f"http://{_ip_local()}:{PORTA_STREAMLIT}"


def url_batida(token: str, tipo: str) -> str:
    ip = _ip_local()
    if _api_disponivel(ip):
        return f"http://{ip}:{PORTA_API}/qr?token={token}&tipo={tipo}"
    base = _base_url_publica()
    return f"{base}/?qr={token}&tipo={tipo}"


def _token_consumido(token: str) -> bool:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT usado FROM qr_tokens WHERE token=?", (token,)
            ).fetchone()
            return row is not None and bool(row[0])
    except Exception:
        return False


@st.fragment(run_every=2)
def _painel_qr_ativo(token: str, nome_exib: str, tipo_exib: str,
                     gerado_em: float, ip_atual: str) -> None:
    """Exibe QR e verifica a cada 2s se foi consumido (scan do celular)."""
    if _token_consumido(token):
        st.session_state.pop("qr_token_atual", None)
        cor = CORES_BATIDA.get(tipo_exib, "#27ae60")
        st.markdown(
            f"<div style='text-align:center;padding:2rem 0'>"
            f"<div style='font-size:4rem'>✅</div>"
            f"<h3 style='color:{cor};margin:.5rem 0'>"
            f"{LABELS_BATIDA.get(tipo_exib, tipo_exib)} registrada</h3>"
            f"<p style='font-size:1.1rem;font-weight:600'>{nome_exib.title()}</p>"
            f"<p style='color:#aaa;font-size:.85rem'>QR consumido — pode gerar um novo</p>"
            f"</div>",
            unsafe_allow_html=True,
        )
        st.balloons()
        time.sleep(3)
        st.rerun(scope="app")
        return

    cor_exib = CORES_BATIDA[tipo_exib]
    url      = url_batida(token, tipo_exib)
    restam   = max(0, int(VALIDADE_SEGUNDOS - (time.time() - gerado_em)))

    st.divider()
    col_qr, col_info = st.columns([1, 1])

    with col_qr:
        _stcv1.html(_qr_html(url, cor=cor_exib, tamanho=260), height=360)

    with col_info:
        st.markdown(f"""
        <div style='padding:1rem;border-radius:10px;border:1.5px solid {cor_exib}44;
                    background:{cor_exib}08;margin-bottom:1rem'>
          <p style='margin:0 0 .25rem;font-size:.8rem;color:#888'>Funcionário</p>
          <p style='margin:0 0 .75rem;font-weight:700;font-size:1.1rem'>{nome_exib.title()}</p>
          <p style='margin:0 0 .25rem;font-size:.8rem;color:#888'>Batida</p>
          <p style='margin:0;font-size:1rem;color:{cor_exib};font-weight:600'>
            {LABELS_BATIDA[tipo_exib]}
          </p>
        </div>
        """, unsafe_allow_html=True)

        expira_em_ts = int(gerado_em + VALIDADE_SEGUNDOS)
        _stcv1.html(f"""
        <div id="qr_timer" style="text-align:center;padding:.5rem 0">
          <p id="qr_t_val" style="font-size:1.5rem;font-weight:700;margin:0;color:#27ae60">⏱️ --:--</p>
          <p style="color:#aaa;font-size:.8rem;margin:.25rem 0 0">Validade restante</p>
          <p id="qr_t_exp" style="color:#c0392b;font-size:.85rem;display:none;margin:.5rem 0 0">
            ⌛ Expirado — gere um novo.
          </p>
        </div>
        <script>
        (function(){{
          var expira = {expira_em_ts};
          var el = document.getElementById("qr_t_val");
          var exp = document.getElementById("qr_t_exp");
          function tick(){{
            var restam = Math.max(0, expira - Math.floor(Date.now()/1000));
            var m = Math.floor(restam/60), s = restam%60;
            var mm = String(m).padStart(2,"0"), ss = String(s).padStart(2,"0");
            if(restam > 60){{
              var pct = restam/{VALIDADE_SEGUNDOS};
              el.style.color = pct>0.5?"#27ae60":(pct>0.25?"#e67e22":"#c0392b");
              el.textContent = "⏱️ "+mm+":"+ss;
            }} else if(restam > 0){{
              el.style.color = "#e67e22";
              el.textContent = "⚠️ Expira em "+restam+"s";
            }} else {{
              el.style.display = "none";
              exp.style.display = "block";
            }}
          }}
          tick();
          setInterval(tick, 1000);
        }})();
        </script>
        """, height=90, scrolling=False)

        if restam <= 0:
            st.error("⌛ Expirado — gere um novo.")
            st.session_state.pop("qr_token_atual", None)

        st.caption(f"🌐 `{ip_atual}:{PORTA_API}`")


def _qr_html(url: str, cor: str = "#1a3a5c", tamanho: int = 240) -> str:
    """
    Gera HTML do QR Code.
    - QR sempre preto (#1a1a1a) para máxima legibilidade e compatibilidade
      com leitores de celular (QRs coloridos têm menor contraste).
    - A cor da batida (entrada=verde, almoço=laranja, etc.) aparece
      apenas na borda do card e no texto URL, sem afetar o QR.
    """
    uid = abs(hash(url)) % 999999
    return f"""
<div style="display:flex;flex-direction:column;align-items:center;gap:.75rem;
     padding:1.25rem;background:white;border-radius:14px;
     border:2px solid {cor}55;width:fit-content;margin:auto;
     box-shadow:0 2px 8px rgba(0,0,0,0.10)">
  <div style="border:3px solid {cor}22;border-radius:8px;padding:6px;background:white">
    <div id="qr{uid}"></div>
  </div>
  <p style="font-family:monospace;font-size:10px;color:#bbb;
     word-break:break-all;max-width:{tamanho}px;text-align:center;margin:0">{url}</p>
</div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
<script>
  new QRCode(document.getElementById("qr{uid}"), {{
    text: "{url}", width: {tamanho}, height: {tamanho},
    colorDark: "#1a1a1a",
    colorLight: "#ffffff",
    correctLevel: QRCode.CorrectLevel.H
  }});
</script>"""


# ─────────────────────────────────────────────────────────────────────────────
# PÁGINA DE CONFIRMAÇÃO NO CELULAR
# ─────────────────────────────────────────────────────────────────────────────

def processar_qr_se_presente() -> bool:
    """
    Intercepta ?qr=<token>&tipo=<tipo> na URL.
    Feature 6: também atende ?historico=<nome_base64> para página pública do funcionário.
    Chamado ANTES de exigir_login() — funciona sem login no celular.
    """
    params = st.query_params

    # ── FEATURE 6: Página pública de histórico do funcionário ───────────
    if params.get("historico"):
        import base64
        try:
            nome_func = base64.urlsafe_b64decode(
                params["historico"] + "=="
            ).decode("utf-8")
        except Exception:
            nome_func = ""
        st.query_params.clear()
        _pagina_historico_publico(nome_func)
        st.stop()

    # ── QR de batida ─────────────────────────────────────────────────────
    token = params.get("qr")
    tipo  = params.get("tipo")

    if not token or not tipo:
        return False

    st.query_params.clear()
    st.markdown(
        "<meta name='viewport' content='width=device-width,initial-scale=1,maximum-scale=1'>",
        unsafe_allow_html=True,
    )

    dados      = validar_e_consumir(token)
    hora_atual = _agora_br().strftime("%H:%M")
    data_atual = _hoje_br().strftime("%d/%m/%Y")

    if not dados:
        st.markdown(f"""
        <div style='text-align:center;padding:3rem 1rem;font-family:sans-serif'>
          <div style='font-size:5rem'>❌</div>
          <h2 style='color:#c0392b'>QR Code inválido ou expirado</h2>
          <p style='color:#888'>Peça ao gestor gerar um novo QR Code.</p>
          <p style='color:#bbb;font-size:.8rem'>{hora_atual} — {data_atual}</p>
        </div>
        """, unsafe_allow_html=True)
        st.stop()

    sucesso, _ = registrar_batida(dados["nome"], dados["tipo"])
    icone = ICONES_BATIDA.get(dados["tipo"], "✅")
    label = LABELS_BATIDA.get(dados["tipo"], dados["tipo"])
    cor   = CORES_BATIDA.get(dados["tipo"], "#27ae60")

    if sucesso:
        import base64 as _b64
        nome_b64 = _b64.urlsafe_b64encode(dados["nome"].encode()).decode().rstrip("=")
        ip_local = _ip_local()
        url_hist = f"http://{ip_local}:{PORTA_STREAMLIT}/?historico={nome_b64}"

        _stcv1.html(f"""
        <!DOCTYPE html>
        <html>
        <head>
          <meta charset="utf-8">
          <meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
          <style>
            body{{margin:0;font-family:sans-serif;background:linear-gradient(160deg,{cor}12,{cor}04);
                  min-height:100vh;display:flex;flex-direction:column;align-items:center;
                  justify-content:center;padding:2rem 1.5rem;box-sizing:border-box;text-align:center}}
            .icone{{font-size:5rem;margin-bottom:.5rem}}
            .badge{{display:inline-block;background:{cor};color:white;border-radius:50px;
                    padding:.35rem 1.4rem;font-size:.9rem;font-weight:600;margin:.75rem 0}}
            h2{{color:#2c3e50;margin:.5rem 0;font-size:1.6rem}}
            .hora{{font-size:3rem;font-weight:700;color:{cor};margin:.25rem 0;letter-spacing:2px}}
            .data{{color:#95a5a6;font-size:.9rem}}
            .card{{margin-top:1.5rem;padding:1rem;background:white;border-radius:12px;
                   border:1px solid {cor}33;min-width:200px}}
            .ok{{color:#27ae60;font-size:.85rem;margin:0}}
            .hist{{display:block;margin-top:1.5rem;color:#3498db;font-size:.85rem;text-decoration:none}}
            .footer{{margin-top:1rem;color:#ccc;font-size:.75rem}}
          </style>
        </head>
        <body>
          <div class="icone">{icone}</div>
          <div class="badge">{label}</div>
          <h2>{dados["nome"].title()}</h2>
          <p class="hora">{hora_atual}</p>
          <p class="data">{data_atual}</p>
          <div class="card"><p class="ok">✅ Ponto registrado com sucesso</p></div>
          <a class="hist" href="{url_hist}">Ver meu histórico de ponto deste mês</a>
          <p class="footer">Sistema Kitagawa — pode fechar esta página</p>
        </body>
        </html>
        """, height=520, scrolling=False)
    else:
        st.markdown(f"""
        <div style='text-align:center;padding:3rem 1rem;font-family:sans-serif'>
          <div style='font-size:5rem'>⚠️</div>
          <h2 style='color:#e67e22'>Não foi possível registrar</h2>
          <p style='color:#888'>{hora_atual} — {data_atual}</p>
        </div>
        """, unsafe_allow_html=True)

    st.stop()


def _pagina_historico_publico(nome_func: str) -> None:
    """
    FEATURE 6 — Página pública de histórico do funcionário.
    Acessível pelo celular via link na confirmação QR — sem login.
    """
    st.markdown(
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        unsafe_allow_html=True,
    )
    if not nome_func:
        st.error("Funcionário não identificado.")
        return

    mes_atual = date.today().month
    ano_atual = date.today().year

    st.markdown(f"""
    <div style='background:#1F4E79;color:white;padding:1rem;text-align:center;
                font-family:sans-serif;border-radius:0 0 12px 12px;margin-bottom:1rem'>
      <h3 style='margin:0;font-size:1.1rem'>📋 Meu Ponto — {nome_func.title()}</h3>
      <p style='margin:.25rem 0 0;font-size:.8rem;opacity:.8'>
        {MESES_PT[date.today().month - 1]} {date.today().year}
      </p>
    </div>
    """, unsafe_allow_html=True)

    try:
        import pandas as pd
        from utils.db import get_connection
        mes_str = f"{ano_atual}-{mes_atual:02d}"
        with get_connection() as conn:
            df = pd.read_sql("""
                SELECT data, entrada, almoco_ida, almoco_retorno, saida,
                       total_horas, extra_50, extra_100, observacao
                FROM registros
                WHERE nome=? AND strftime('%Y-%m', data)=?
                ORDER BY data ASC
            """, conn, params=[nome_func, mes_str])

        if df.empty:
            st.info("Nenhum registro encontrado neste mês.")
            return

        # Totais
        total_h  = df["total_horas"].sum()
        extra_50 = df["extra_50"].sum()
        extra_100 = df["extra_100"].sum()
        dias_reg = len(df)

        c1, c2, c3 = st.columns(3)
        c1.metric("Dias registrados", dias_reg)
        c2.metric("Total de horas", f"{total_h:.1f}h")
        c3.metric("Extras", f"{extra_50 + extra_100:.1f}h")

        # Tabela simplificada
        df_exib = df.rename(columns={
            "data": "Data", "entrada": "Entrada", "almoco_ida": "Almoço",
            "almoco_retorno": "Retorno", "saida": "Saída",
            "total_horas": "Total (h)", "observacao": "Obs."
        })[["Data", "Entrada", "Almoço", "Retorno", "Saída", "Total (h)"]]
        df_exib["Data"] = pd.to_datetime(df_exib["Data"]).dt.strftime("%d/%m")

        st.dataframe(df_exib, use_container_width=True, hide_index=True)
        st.caption("Dados de leitura exclusiva — gerado automaticamente pelo Sistema Kitagawa.")

    except Exception as e:
        st.error(f"Não foi possível carregar o histórico: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT — painel do gestor
# ─────────────────────────────────────────────────────────────────────────────

def aba_qr_ponto() -> None:
    """Painel QR Ponto — individual, equipe completa e histórico do dia."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao

    cabecalho_pagina(
        "QR Ponto",
        subtitulo=(
            "Gere QR Codes para os funcionários registrarem entrada, almoço e saída "
            "pelo celular — sem precisar acessar o computador. "
            "Funciona em qualquer celular com câmera e navegador na mesma rede Wi-Fi."
        ),
        icone="📲",
    )

    try:
        from utils.cache import get_funcionarios_cached
        df_func = get_funcionarios_cached("ativo")
        if df_func.empty:
            st.warning("⚠️ Nenhum funcionário ativo cadastrado.")
            return
        nomes = sorted(df_func["nome"].tolist())
    except Exception as e:
        st.error(f"Erro ao carregar funcionários: {e}")
        return

    ip_atual = _ip_local()

    tab_ind, tab_lote, tab_hist, tab_quiosque = st.tabs([
        "🔑 Individual", "👥 Toda a Equipe", "📜 Histórico do Dia", "📺 Quiosque"
    ])

    # ── TAB 1: Individual ────────────────────────────────────────────────────
    with tab_ind:
        st.subheader("Gerar QR para um funcionário")

        c1, c2 = st.columns([3, 2])
        with c1:
            nome_sel = st.selectbox("👤 Funcionário", nomes, key="qr_nome")
        with c2:
            tipo_sel = st.selectbox(
                "Tipo de batida", TIPOS_BATIDA,
                format_func=lambda t: LABELS_BATIDA[t], key="qr_tipo",
            )

        if st.button(f"🔄 Gerar QR — {LABELS_BATIDA[tipo_sel]}",
                     key="qr_gerar", type="primary", use_container_width=True):
            token = gerar_token(nome_sel, tipo_sel)
            st.session_state.update({
                "qr_token_atual": token,
                "qr_nome_atual":  nome_sel,
                "qr_tipo_atual":  tipo_sel,
                "qr_gerado_em":   time.time(),
            })

        if st.session_state.get("qr_token_atual"):
            token     = st.session_state["qr_token_atual"]
            nome_exib = st.session_state.get("qr_nome_atual", nome_sel)
            tipo_exib = st.session_state.get("qr_tipo_atual", tipo_sel)

            if nome_exib != nome_sel or tipo_exib != tipo_sel:
                st.session_state.pop("qr_token_atual", None)
                st.rerun()

            gerado_em = st.session_state.get("qr_gerado_em", time.time())
            _painel_qr_ativo(token, nome_exib, tipo_exib, gerado_em, ip_atual)

    # ── TAB 2: Toda a Equipe ─────────────────────────────────────────────────
    with tab_lote:
        st.subheader("Gerar QR Code para todos os funcionários")

        c_t, c_btn = st.columns([2, 1])
        with c_t:
            tipo_lote = st.selectbox(
                "Tipo de batida", TIPOS_BATIDA,
                format_func=lambda t: LABELS_BATIDA[t], key="qr_tipo_lote",
            )
        with c_btn:
            st.write("")
            if st.button("📋 Gerar para todos", key="qr_gerar_lote",
                         type="primary", use_container_width=True):
                with st.spinner("Gerando QR Codes..."):
                    tokens = {n: gerar_token(n, tipo_lote) for n in nomes}
                st.session_state["qr_lote"] = {
                    "tokens": tokens, "tipo": tipo_lote, "gerado_em": time.time()
                }

        lote = st.session_state.get("qr_lote")
        if lote and lote["tipo"] == tipo_lote:
            restam_l = max(0, int(VALIDADE_SEGUNDOS - (time.time() - lote["gerado_em"])))
            ml, sl   = restam_l // 60, restam_l % 60
            cor_l    = CORES_BATIDA[tipo_lote]

            st.divider()
            c1, c2, c3 = st.columns(3)
            c1.metric("QR Codes", len(lote["tokens"]))
            c2.metric("Validade", f"{ml:02d}:{sl:02d}")
            c3.metric("Tipo", LABELS_BATIDA[tipo_lote])

            if restam_l <= 0:
                st.error("⌛ Lote expirado — gere novamente.")
                st.session_state.pop("qr_lote", None)
            else:
                # Filtro por equipe
                equipes = ["Todas"]
                if "equipe" in df_func.columns:
                    equipes += sorted(df_func["equipe"].dropna().unique().tolist())
                filtro_eq = st.selectbox("🏭 Filtrar por equipe", equipes, key="qr_eq")

                nomes_ex = list(lote["tokens"].keys())
                if filtro_eq != "Todas" and "equipe" in df_func.columns:
                    nomes_eq = df_func[df_func["equipe"] == filtro_eq]["nome"].tolist()
                    nomes_ex = [n for n in nomes_ex if n in nomes_eq]

                cols = st.columns(3)
                for i, nome in enumerate(nomes_ex):
                    url = url_batida(lote["tokens"][nome], tipo_lote)
                    with cols[i % 3]:
                        st.markdown(
                            f"<p style='text-align:center;font-weight:600;"
                            f"color:{cor_l};margin-bottom:.25rem'>{nome.title()}</p>",
                            unsafe_allow_html=True
                        )
                        _stcv1.html(_qr_html(url, cor=cor_l, tamanho=200), height=270)

    # ── TAB 3: Histórico ─────────────────────────────────────────────────────
    with tab_hist:
        st.subheader(f"Batidas via QR hoje — {date.today().strftime('%d/%m/%Y')}")

        if st.button("🔄 Atualizar", key="qr_hist_reload"):
            st.rerun()

        try:
            import pandas as pd
            from utils.db import get_connection
            with get_connection() as conn:
                df_hoje = pd.read_sql(
                    """SELECT nome, entrada, almoco_ida, almoco_retorno,
                              saida, total_horas, observacao
                       FROM registros
                       WHERE data=? AND observacao LIKE '%QR%'
                       ORDER BY nome ASC""",
                    conn, params=[date.today().isoformat()]
                )

            if df_hoje.empty:
                st.info("ℹ️ Nenhuma batida via QR registrada hoje.")
            else:
                c1, c2, c3 = st.columns(3)
                c1.metric("Com QR hoje",      len(df_hoje))
                c2.metric("Com saída",         int(df_hoje["saida"].notna().sum()))
                c3.metric("Aguardando saída",  int(df_hoje["saida"].isna().sum()))

                st.dataframe(
                    df_hoje.rename(columns={
                        "nome": "Funcionário", "entrada": "Entrada",
                        "almoco_ida": "Saída Almoço", "almoco_retorno": "Retorno Almoço",
                        "saida": "Saída", "total_horas": "Total (h)", "observacao": "Via",
                    }),
                    use_container_width=True, hide_index=True,
                    column_config={"Total (h)": st.column_config.NumberColumn(format="%.2f h")},
                )
        except Exception as e:
            st.warning(f"Não foi possível carregar o histórico: {e}")

        st.divider()
        st.caption(
            f"🌐 Acesso na rede: **http://{ip_atual}:{PORTA_STREAMLIT}**"
        )

    # ── TAB 4: Modo Quiosque ─────────────────────────────────────────────
    with tab_quiosque:
        st.subheader("📺 Modo Quiosque — Tela de Entrada")
        st.caption(
            "Deixe esta aba aberta num tablet ou TV na entrada da empresa. "
            "O QR de Entrada é gerado automaticamente para todos os funcionários "
            "e renovado a cada 25 minutos."
        )

        # Seletor de funcionário
        nome_quiosque = st.selectbox(
            "👤 Funcionário fixo no quiosque (ou 'Rotativo'):",
            ["— Selecione —"] + nomes,
            key="qr_quiosque_nome",
        )

        tipo_quiosque = st.selectbox(
            "Tipo de batida padrão:",
            TIPOS_BATIDA,
            format_func=lambda t: LABELS_BATIDA[t],
            key="qr_quiosque_tipo",
        )

        ativar = st.toggle("🟢 Ativar modo quiosque", key="qr_quiosque_ativo")

        if ativar and nome_quiosque != "— Selecione —":
            cor_q = CORES_BATIDA[tipo_quiosque]

            # Gera token se ainda não existir ou se expirou
            agora_ts = time.time()
            ultimo_token_ts = st.session_state.get("qr_quiosque_gerado_em", 0)
            tempo_decorrido  = agora_ts - ultimo_token_ts
            RENOVAR_A_CADA   = 25 * 60  # 25 minutos

            if tempo_decorrido >= RENOVAR_A_CADA or "qr_quiosque_token" not in st.session_state:
                novo_token = gerar_token(nome_quiosque, tipo_quiosque)
                st.session_state["qr_quiosque_token"]     = novo_token
                st.session_state["qr_quiosque_gerado_em"] = agora_ts

            token_q   = st.session_state["qr_quiosque_token"]
            url_q     = url_batida(token_q, tipo_quiosque)
            restam_q  = max(0, int(RENOVAR_A_CADA - (agora_ts - st.session_state["qr_quiosque_gerado_em"])))
            min_q, seg_q = restam_q // 60, restam_q % 60

            # Visual fullscreen-friendly
            st.markdown(f"""
            <div style='text-align:center;padding:1.5rem;background:white;border-radius:16px;
                        border:3px solid {cor_q}55;margin:1rem 0'>
              <p style='font-size:1rem;color:#888;margin:0 0 .5rem'>
                {LABELS_BATIDA[tipo_quiosque]}
              </p>
              <h2 style='color:{cor_q};margin:0 0 1rem;font-size:1.8rem'>
                {nome_quiosque.title()}
              </h2>
            </div>
            """, unsafe_allow_html=True)

            _stcv1.html(_qr_html(url_q, cor=cor_q, tamanho=300), height=430)

            # Contador de renovação
            pct_q = restam_q / RENOVAR_A_CADA
            cor_timer_q = "#27ae60" if pct_q > 0.4 else "#e67e22"
            st.markdown(
                f"<p style='text-align:center;color:{cor_timer_q};"
                f"font-size:1.1rem;font-weight:600'>🔄 Renova em {min_q:02d}:{seg_q:02d}</p>",
                unsafe_allow_html=True,
            )
            st.caption(f"🌐 `http://{ip_atual}:{PORTA_STREAMLIT}` — escaneie com qualquer celular")

            # Auto-renovação via rerun quando expirar
            if restam_q <= 5:
                with st.spinner("🔄 Renovando QR Code..."):
                    time.sleep(2)  # breve pausa visual antes do rerun
                st.rerun()

        elif ativar and nome_quiosque == "— Selecione —":
            st.warning("⚠️ Selecione um funcionário para ativar o quiosque.")
        else:
            st.info(
                "Ative o modo quiosque e deixe esta aba aberta no tablet da entrada. "
                "O QR é renovado automaticamente — não precisa de intervenção manual."
            )
