# -*- coding: utf-8 -*-
"""
utils/auth_core.py
===================
Lógica de autenticação sem UI — Sistema Kitagawa.

Extraído de auth.py (2026.4) para separar lógica de negócio da interface:
  • Constantes: _STORAGE_KEY, _TOKEN_TTL_HORAS, NIVEIS, ABAS_OPERADOR
  • Token HMAC: _secret_key, _gerar_token, _validar_token
  • Cookie/sessão: _injetar_leitor_cookie, _injetar_gravador_cookie, _apagar_cookie,
                   _restaurar_sessao_do_token
  • Hash de senha: _hash_senha, _verificar_senha
  • Banco de usuários: _get_users_db_path, _get_db_path, _conn,
                       _criar_tabela_usuarios, _migrar_usuarios_do_banco_principal,
                       _contar_usuarios, _registrar_acesso, _buscar_usuario, _listar_usuarios
  • Gestão de usuários: criar_usuario, alterar_senha, alterar_senha_gestor,
                        desativar_usuario, reativar_usuario, excluir_usuario
  • Estado de sessão: esta_autenticado, nivel_acesso, usuario_logado,
                      pode_acessar_aba, logout, obter_log_acessos

Importado por auth_ui.py e auth.py.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Optional

import streamlit as st

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# SESSÃO PERSISTENTE — cookie via localStorage (sobrevive ao F5)
# ─────────────────────────────────────────────────────────────────────────────
# Implementação sem dependência externa:
#   1. No login, gera um token HMAC-SHA256 com usuario+nivel+timestamp
#   2. Injeta JS que grava o token em localStorage do navegador
#   3. No próximo carregamento, JS lê o token e passa via st.query_params
#   4. exigir_login() valida o token e restaura a sessão automaticamente
#
# O token expira em _TOKEN_TTL_HORAS. Logout apaga o localStorage.
# ─────────────────────────────────────────────────────────────────────────────

# Lê TTL de Config para ser configurável sem alterar código.
# Prioridade: banco de dados (configurável via UI) → Config → 8 h (fallback)
try:
    from config import Config as _AuthCfg
    _TTL_CONFIG: int = _AuthCfg.auth.SESSION_TTL_HORAS
except Exception:
    _TTL_CONFIG = 8

try:
    from utils.db_config import get_configuracao as _get_cfg
    _TOKEN_TTL_HORAS: int = int(_get_cfg("session_ttl_horas", default=_TTL_CONFIG))
except Exception:
    _TOKEN_TTL_HORAS = _TTL_CONFIG   # DB indisponível (primeiro boot / testes)

_STORAGE_KEY     = "kit_sess" # chave no localStorage
LEMBRAR_DIAS     = 30         # "Lembrar por 30 dias" na tela de login

def _secret_key() -> bytes:
    """Chave HMAC para assinatura de tokens de sessão.

    Ordem de leitura (a primeira encontrada é usada):
      1. st.secrets["KITAGAWA_SECRET"]   — secrets.toml (recomendado)
      2. Variável de ambiente KITAGAWA_SECRET
      3. Arquivo kitagawa.secret na raiz  — gerado automaticamente se ausente

    A chave do arquivo é gerada uma única vez com secrets.token_hex(32) e
    persiste entre reinicializações — tokens existentes permanecem válidos.
    Se o arquivo for apagado, todos os usuários precisarão fazer login novamente.
    """
    # 1. st.secrets (secrets.toml ou Streamlit Cloud)
    try:
        import streamlit as _st
        val = _st.secrets.get("KITAGAWA_SECRET", None)
        if val and isinstance(val, str) and len(val) >= 32:
            return hashlib.sha256(val.encode()).digest()
        if val and isinstance(val, str) and 0 < len(val) < 32:
            logger.warning(
                "auth: KITAGAWA_SECRET tem apenas %d chars; recomendado >= 32 para segurança adequada.",
                len(val),
            )
    except Exception:
        pass

    # 2. Variável de ambiente
    val = os.environ.get("KITAGAWA_SECRET", "").strip()
    if val and len(val) >= 32:
        return hashlib.sha256(val.encode()).digest()
    if val and 0 < len(val) < 32:
        logger.warning(
            "auth: KITAGAWA_SECRET env tem apenas %d chars; recomendado >= 32.",
            len(val),
        )

    # 3. Arquivo local — gera automaticamente se não existir
    import secrets as _sec
    from pathlib import Path as _Path
    # ✅ FIX BUG: em layout flat, __file__ está na raiz do projeto.
    # parent.parent subia um nível acima do projeto — kitagawa.secret era criado
    # fora da pasta, inacessível em reruns. Corrigido para usar apenas .parent.
    _key_file = _Path(__file__).parent / "kitagawa.secret"
    try:
        if _key_file.exists():
            val = _key_file.read_text(encoding="utf-8").strip()
            if len(val) >= 32:
                return hashlib.sha256(val.encode()).digest()
        # Gera chave nova e salva
        nova = _sec.token_hex(32)
        _key_file.write_text(nova, encoding="utf-8")
        _key_file.chmod(0o600)  # somente leitura pelo dono (Linux/Mac)
        logger.info(
            "auth: chave de sessão gerada em '%s'. "
            "Para maior segurança, copie o valor para KITAGAWA_SECRET no secrets.toml "
            "e apague o arquivo .secret.", _key_file
        )
        return hashlib.sha256(nova.encode()).digest()
    except Exception as _e_key:
        # Último recurso: chave aleatória por processo (sessões não persistem entre
        # reinicializações, mas ao menos são imprevisíveis — hostname é público e
        # permitiria forjar tokens). Configura KITAGAWA_SECRET no secrets.toml.
        _fallback = _sec.token_hex(32)
        logger.warning(
            "auth: não foi possível ler/criar kitagawa.secret (%s). "
            "Usando chave efêmera por processo — todos os usuários precisarão "
            "fazer login novamente a cada reinicialização. "
            "Configure KITAGAWA_SECRET no secrets.toml para evitar isso.",
            _e_key,
        )
        return hashlib.sha256(_fallback.encode()).digest()


def _gerar_token(usuario: str, nivel: str, lembrar: bool = False) -> str:
    """Gera token assinado: base64url(payload) + '.' + hmac.

    lembrar=True ("Lembrar por 30 dias"): vale LEMBRAR_DIAS desde o login e não
    cai por inatividade.
    """
    agora = int(time.time())
    exp = agora + (LEMBRAR_DIAS * 86400 if lembrar else _TOKEN_TTL_HORAS * 3600)
    # "at" = última atividade: o token é renovado durante o uso (_renovar_token_se_antigo)
    dados = {"u": usuario, "n": nivel, "exp": exp, "at": agora}
    if lembrar:
        dados["l"] = 1
    payload = json.dumps(dados, separators=(",", ":"))
    payload_b64 = payload.encode().hex()
    sig = hmac.new(_secret_key(), payload_b64.encode(), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def _validar_token(token: str) -> Optional[dict]:
    """Valida token e retorna {'u': usuario, 'n': nivel} ou None se inválido/expirado."""
    try:
        partes = token.split(".")
        if len(partes) != 2:
            return None
        payload_b64, sig = partes
        sig_esperada = hmac.new(_secret_key(), payload_b64.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, sig_esperada):
            return None
        payload = json.loads(bytes.fromhex(payload_b64).decode())
        if time.time() >= payload.get("exp", 0):
            return None
        # Inatividade: fechar a aba e voltar depois do timeout não restaura a sessão
        # (exceto "Lembrar por 30 dias")
        if SESSION_TIMEOUT_MINUTES > 0 and not payload.get("l"):
            ultima = payload.get("at") or (payload.get("exp", 0) - _TOKEN_TTL_HORAS * 3600)
            if time.time() - ultima > SESSION_TIMEOUT_MINUTES * 60:
                return None
        return payload
    except Exception:
        return None


def _injetar_leitor_cookie() -> None:
    """
    Injeta JS que lê o token do localStorage e redireciona com ?_kit_tok=<token>
    se ainda não estiver na URL. Executado ANTES de renderizar o formulário de login.

    Nota: st.html() corre no contexto da página principal (não dentro de iframe),
    portanto usa window.location em vez de window.parent.location.
    """
    st.iframe(f"""
    <script>
    (function() {{
        var tok = localStorage.getItem('{_STORAGE_KEY}');
        var url = new URL(window.parent.location.href);
        if (tok && !url.searchParams.get('_kit_tok')) {{
            url.searchParams.set('_kit_tok', tok);
            window.parent.history.replaceState(null, '', url.toString());
            // setTimeout evita "SessionInfo not initialized" — popstate chega após
            // o handshake WebSocket do Streamlit estar concluído.
            setTimeout(function() {{
                window.parent.dispatchEvent(new PopStateEvent('popstate', {{state: null}}));
            }}, 150);
        }}
    }})();
    </script>
    """, height=1, alt="kit-script")


def _injetar_gravador_cookie(token: str) -> None:
    """Injeta JS que grava o token no localStorage e limpa a query string.

    ✅ FIX BUG #9: token e chave passados via json.dumps() em vez de f-string
    direta. json.dumps() escapa aspas simples/duplas e caracteres especiais,
    eliminando qualquer risco de injeção de código JS mesmo que o token
    contenha caracteres inesperados.
    """
    _key_js   = json.dumps(_STORAGE_KEY)
    _token_js = json.dumps(token)
    try:  # o cookie dura o mesmo que o token (8 h ou 30 dias)
        _exp = json.loads(bytes.fromhex(token.split(".")[0]).decode())["exp"]
        _max_age = max(0, int(_exp - time.time()))
    except Exception:
        _max_age = _TOKEN_TTL_HORAS * 3600
    st.iframe(f"""
    <script>
    (function() {{
        localStorage.setItem({_key_js}, {_token_js});
        // Cookie lido no servidor via st.context.cookies — é o que faz o F5
        // manter o login (o redirect do localStorage não dispara rerun no 1.40).
        var sec = window.parent.location.protocol === 'https:' ? '; Secure' : '';
        window.parent.document.cookie = {_key_js} + '=' + {_token_js} +
            '; path=/; max-age={_max_age}; SameSite=Lax' + sec;
        var url = new URL(window.parent.location.href);
        url.searchParams.delete('_kit_tok');
        window.parent.history.replaceState(null, '', url.toString());
    }})();
    </script>
    """, height=1, alt="kit-script")


def _apagar_cookie() -> None:
    """Remove o token do localStorage (chamado no logout)."""
    _key_js = json.dumps(_STORAGE_KEY)
    st.iframe(f"""
    <script>
    localStorage.removeItem({_key_js});
    window.parent.document.cookie = {_key_js} + '=; path=/; max-age=0; SameSite=Lax';
    </script>
    """, height=1, alt="kit-script")


def _restaurar_sessao_do_token() -> bool:
    """
    Tenta restaurar a sessão a partir do token em st.query_params.
    Retorna True se a sessão foi restaurada com sucesso.
    """
    tok = st.query_params.get("_kit_tok", "")
    if not tok and not st.session_state.get("_kit_cookie_off"):
        # Cookie enviado no handshake desta sessão (sobrevive ao F5).
        # Ignorado após logout: st.context.cookies não muda até a próxima conexão.
        try:
            tok = st.context.cookies.get(_STORAGE_KEY, "") or ""
        except Exception:
            tok = ""
    if not tok:
        return False
    dados = _validar_token(tok)
    if not dados:
        st.session_state["_kit_cookie_off"] = True
        # Token inválido ou expirado — limpa da URL e do localStorage.
        # ✅ FIX BUG #12: sem apagar do localStorage, _injetar_leitor_cookie() lê
        # o token expirado e redireciona novamente a cada rerun → loop infinito de
        # page.replace() que fecha o WebSocket em cada iteração → flood de
        # WebSocketClosedError no log do Tornado a cada ~5-10 segundos.
        try:
            st.query_params.pop("_kit_tok", None)
        except Exception:
            pass
        _apagar_cookie()   # remove o token expirado/inválido do localStorage
        return False
    # Restaura sessão
    from datetime import datetime as _dt
    st.session_state["autenticado"]      = True
    st.session_state["nivel_acesso"]     = dados["n"]
    st.session_state["usuario_logado"]   = dados["u"]
    st.session_state["_kit_last_active"] = _dt.now().timestamp()
    st.session_state["_kit_lembrar"]     = bool(dados.get("l"))
    # Grava token renovado (reseta o TTL) — injetado por exigir_login() a cada render.
    # "Lembrar por 30 dias" mantém o token original: os 30 dias contam do login.
    st.session_state["_kit_tok_gravar"] = tok if dados.get("l") else _gerar_token(dados["u"], dados["n"])
    logger.info("auth: sessão restaurada via token para '%s'.", dados["u"])
    return True



# Timeout de sessão por inatividade — 0 = sem expiração
# Altere via Config ou variável de ambiente KITAGAWA_SESSION_TIMEOUT_MINUTES
try:
    _timeout_env = int(__import__("os").environ.get("KITAGAWA_SESSION_TIMEOUT_MINUTES", "0"))
except Exception:
    _timeout_env = 0
SESSION_TIMEOUT_MINUTES: int = _timeout_env or 120  # 2 horas padrão

NIVEIS = ("admin", "gestor", "operador")

# Abas visíveis por nível — Operador vê apenas leitura; Gestor vê tudo.
ABAS_OPERADOR = {
    "Início",          # ✅ página inicial — visível para todos os níveis
    "Alertas",         # ✅ central de alertas — operador pode visualizar
    "Registrar Ponto",
    "QR Ponto",        # ✅ FIX: operador precisa registrar ponto via QR
    "Dashboard",
    "Relatórios de Ponto",
    "Absenteísmo",     # ✅ relatório de absenteísmo — leitura
    "Funcionários",
    "Escala",
    "Banco de Horas",
    "Férias",
    "Atestados",
    "Ocorrências",     # ✅ FIX: operador pode visualizar suas próprias ocorrências
    "Feriados",
    "Ajuda",
}

# ─────────────────────────────────────────────────────────────────────────────
# HASH DE SENHA — PBKDF2-HMAC-SHA256 + salt (NIST SP 800-132, 2023)
# ✅ FIX: SHA-256 simples (1 round) substituído por PBKDF2 com 260.000 iterações.
# O hash SHA-256 direto tornava ataques de força bruta offline trivialmente rápidos
# (~10⁹ hashes/s em GPU moderna). PBKDF2 com 260 000 iterações eleva esse custo
# em ~5 ordens de magnitude, tornando inviável quebrar senhas vazadas do banco.
# Compatibilidade retroativa: senhas antigas (hash de 64 hex = SHA-256) continuam
# funcionando via _verificar_senha, que detecta o formato pelo comprimento do hash.
# Novas senhas salvas passam a usar o formato PBKDF2 (hash de 128 hex).
# ─────────────────────────────────────────────────────────────────────────────

_PBKDF2_ITERACOES = 260_000   # NIST SP 800-132 recomenda ≥ 210 000 para SHA-256 em 2023
_PBKDF2_PREFIX    = "pbkdf2:"  # prefixo que distingue do hash legado SHA-256

def _hash_senha(senha: str, salt: Optional[str] = None) -> tuple[str, str]:
    """
    Gera hash PBKDF2-HMAC-SHA256 com salt aleatório.
    Retorna (hash_hex, salt_hex) onde hash_hex começa com 'pbkdf2:'.
    O prefixo distingue do hash legado SHA-256 (que não tem prefixo).
    """
    if salt is None:
        salt = os.urandom(32).hex()
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        senha.encode("utf-8"),
        bytes.fromhex(salt),
        _PBKDF2_ITERACOES,
    ).hex()
    return _PBKDF2_PREFIX + digest, salt


def _verificar_senha(senha: str, hash_armazenado: str, salt: str) -> bool:
    """
    Retorna True se a senha corresponde ao hash+salt.

    Detecta o algoritmo pelo prefixo:
      • começa com 'pbkdf2:' → PBKDF2-HMAC-SHA256 (260 000 iterações) — formato atual
      • sem prefixo (64 hex) → SHA-256 legado (hash direto, 1 round) — compatibilidade
    """
    if hash_armazenado.startswith(_PBKDF2_PREFIX):
        # ── Hash PBKDF2 atual ──
        digest, _ = _hash_senha(senha, salt)
        # ✅ FIX SEGURANÇA: hmac.compare_digest evita timing attack.
        # Comparação com == vaza informação via tempo de resposta (cada byte
        # igual adiciona microssegundos). compare_digest é tempo-constante.
        return hmac.compare_digest(digest, hash_armazenado)
    # ── Hash legado SHA-256 simples (sem prefixo) ──
    digest_legado = hashlib.sha256(f"{salt}{senha}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(digest_legado, hash_armazenado)


# ─────────────────────────────────────────────────────────────────────────────
# BANCO — tabela de usuários
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# BANCO DEDICADO DE USUÁRIOS — kitagawa_usuarios.db
# Separado do banco principal (ponto_funcionarios.db) por segurança:
#   • Credenciais isoladas dos dados operacionais
#   • Pode ter permissões de arquivo diferentes do banco principal
#   • Backup independente
#   • Não é afetado por limpeza/restauração do banco de ponto
# ─────────────────────────────────────────────────────────────────────────────

_USERS_DB_NAME = "kitagawa_usuarios.db"


def _get_users_db_path() -> str:
    """Retorna o caminho do banco dedicado de usuários."""
    try:
        from config import Config
        raiz = Config.paths.ROOT_DIR
        return str(raiz / _USERS_DB_NAME)
    except Exception:
        # Fallback: mesma pasta do executável / script
        import sys
        if getattr(sys, "frozen", False):
            base = os.path.dirname(sys.executable)
        else:
            base = os.path.dirname(os.path.abspath(__file__))
            # Se estiver em utils/, sobe um nível para a raiz
            if os.path.basename(base) == "utils":
                base = os.path.dirname(base)
        return os.path.join(base, _USERS_DB_NAME)


def _get_db_path() -> str:
    """Caminho do banco principal (usado apenas para migração legada)."""
    try:
        from config import Config
        return str(Config.db.get_db_path())
    except Exception:
        return "ponto_funcionarios.db"


@contextmanager
def _conn():
    """
    Conexão com o banco de usuários (context manager).

    • Na NUVEM (Turso configurado): os usuários vivem no MESMO banco remoto
      (tabela usuarios_sistema), tornando criar-usuário / trocar-senha
      PERSISTENTES — não se perdem no reboot do container efêmero.
    • Sem Turso (desktop/dev/testes): usa o arquivo dedicado
      kitagawa_usuarios.db, isolado do banco de ponto (comportamento original).

    Usado sempre como ``with _conn() as conn:``.
    """
    # Detecta credenciais Turso sem quebrar quando streamlit está mockado (testes).
    url = token = None
    try:
        try:
            from utils.db_core import _obter_credenciais_turso
        except ImportError:
            from db_core import _obter_credenciais_turso
        url, token = _obter_credenciais_turso()
    except Exception:
        url = token = None

    if url and token:
        # Turso: reutiliza o context manager canônico do projeto (commit/rollback/close).
        try:
            from utils.db_core import get_connection
        except ImportError:
            from db_core import get_connection
        with get_connection() as conn:
            yield conn
        return

    # Local: arquivo dedicado de usuários.
    conn = sqlite3.connect(_get_users_db_path(), timeout=10, check_same_thread=False)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()


def _migrar_usuarios_do_banco_principal() -> None:
    """
    Migração única: copia usuários do banco principal para o banco dedicado.
    Executado automaticamente na primeira vez que o sistema é iniciado
    com o novo banco de usuários vazio.
    Idempotente — não duplica usuários já migrados.
    """
    try:
        principal = _get_db_path()
        if not os.path.exists(principal):
            return

        conn_principal = sqlite3.connect(principal, timeout=10)
        try:
            rows = conn_principal.execute(
                "SELECT usuario, hash_senha, salt, nivel, ativo, created_at, updated_at "
                "FROM usuarios_sistema ORDER BY id ASC"
            ).fetchall()
        except sqlite3.OperationalError:
            # Tabela não existe no banco principal — nada a migrar
            return
        finally:
            conn_principal.close()

        if not rows:
            return

        with _conn() as conn_users:
            migrados = 0
            for row in rows:
                try:
                    conn_users.execute(
                        "INSERT OR IGNORE INTO usuarios_sistema "
                        "(usuario, hash_senha, salt, nivel, ativo, created_at, updated_at) "
                        "VALUES (?,?,?,?,?,?,?)",
                        row
                    )
                    migrados += 1
                except Exception:
                    continue

        if migrados:
            logger.info(
                "auth: %d usuário(s) migrado(s) do banco principal → %s",
                migrados, _USERS_DB_NAME,
            )

    except Exception as e:
        logger.warning("auth: falha na migração de usuários — %s", e)


def _criar_tabela_usuarios() -> None:
    """
    Cria tabelas no banco DEDICADO de usuários. Idempotente.
    Na primeira execução, migra usuários do banco principal automaticamente.
    """
    with _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS usuarios_sistema (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario    TEXT    NOT NULL UNIQUE COLLATE NOCASE,
                hash_senha TEXT    NOT NULL,
                salt       TEXT    NOT NULL,
                nivel      TEXT    NOT NULL DEFAULT 'operador'
                               CHECK(nivel IN ('gestor','operador')),
                ativo      INTEGER NOT NULL DEFAULT 1,
                created_at TEXT    DEFAULT (datetime('now','localtime')),
                updated_at TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS log_acessos (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario    TEXT    NOT NULL,
                acao       TEXT    NOT NULL,
                nivel      TEXT    DEFAULT '',
                ip         TEXT    DEFAULT '',
                host       TEXT    DEFAULT '',
                detalhes   TEXT    DEFAULT '',
                timestamp  TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_log_acessos_user_ts
            ON log_acessos (usuario, timestamp)
        """)

    # Adiciona coluna perfil se ainda não existe (RBAC)
    try:
        with _conn() as conn:
            _cols = {r[1] for r in conn.execute("PRAGMA table_info(usuarios_sistema)").fetchall()}
            if "perfil" not in _cols:
                conn.execute("ALTER TABLE usuarios_sistema ADD COLUMN perfil TEXT")
                logger.info("auth: coluna 'perfil' adicionada a usuarios_sistema (RBAC).")
    except Exception as _ep:
        logger.warning("auth: _criar_tabela_usuarios perfil: %s", _ep)

    # Migração automática na primeira vez (banco dedicado recém-criado)
    try:
        with _conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM usuarios_sistema"
            ).fetchone()
            total = row[0] if row else 0
        if total == 0:
            _migrar_usuarios_do_banco_principal()
    except Exception as _e_mig:
        logger.warning("auth: migrar_usuarios_banco_principal falhou: %s", _e_mig)


def _contar_usuarios() -> int:
    try:
        with _conn() as conn:
            row = conn.execute("SELECT COUNT(*) FROM usuarios_sistema WHERE ativo=1").fetchone()
            return row[0] if row else 0
    except sqlite3.OperationalError:
        return 0


def _registrar_acesso(usuario: str, acao: str, nivel: str = "", detalhes: str = "") -> None:
    """FEATURE 9 — grava login/logout/falha na tabela log_acessos."""
    import socket as _socket
    try:
        host = _socket.gethostname()
        try:
            ip = _socket.gethostbyname(host)
        except Exception:
            ip = "0.0.0.0"
        with _conn() as conn:
            conn.execute(
                "INSERT INTO log_acessos (usuario, acao, nivel, ip, host, detalhes) "
                "VALUES (?,?,?,?,?,?)",
                (usuario, acao, nivel, ip, host, detalhes)
            )
        logger.debug("auth: %s — %s (%s)", acao, usuario, ip)
    except Exception as e:
        logger.warning("auth: falha ao registrar acesso: %s", e)


def _existe_algum_usuario() -> bool:
    """True se há QUALQUER usuário cadastrado, ativo ou não.

    Decide se a tela de primeiro acesso (que deixa criar um gestor sem login)
    pode aparecer: só com a tabela realmente vazia. Com `_contar_usuarios`
    (só ativos), desativar todos reabria a tela para qualquer visitante.
    """
    try:
        with _conn() as conn:
            row = conn.execute("SELECT 1 FROM usuarios_sistema LIMIT 1").fetchone()
        return row is not None
    except sqlite3.OperationalError:
        return False


def _buscar_usuario(usuario: str) -> Optional[dict]:
    try:
        with _conn() as conn:
            row = conn.execute(
                "SELECT usuario, hash_senha, salt, nivel FROM usuarios_sistema "
                "WHERE LOWER(usuario)=LOWER(?) AND ativo=1",
                (usuario,)
            ).fetchone()
        if row:
            return {"usuario": row[0], "hash": row[1], "salt": row[2], "nivel": row[3]}
        return None
    except Exception:
        return None


def _listar_usuarios() -> list[dict]:
    try:
        with _conn() as conn:
            rows = conn.execute(
                "SELECT id, usuario, nivel, ativo, created_at FROM usuarios_sistema ORDER BY nivel, usuario"
            ).fetchall()
        return [{"id": r[0], "usuario": r[1], "nivel": r[2], "ativo": r[3], "criado": r[4]} for r in rows]
    except Exception:
        return []


def criar_usuario(usuario: str, senha: str, nivel: str = "operador") -> tuple[bool, str]:
    """
    Cria um novo usuário. Retorna (sucesso, mensagem).

    Args:
        usuario: nome de login (único, case-insensitive)
        senha:   senha em texto claro (mínimo 6 caracteres)
        nivel:   'gestor' ou 'operador'
    """
    if len(usuario.strip()) < 3:
        return False, "Nome de usuário precisa ter ao menos 3 caracteres."
    if len(senha) < 6:
        return False, "Senha precisa ter ao menos 6 caracteres."
    if nivel not in NIVEIS:
        return False, f"Nível inválido: {nivel}. Use: {', '.join(NIVEIS)}."

    hash_s, salt = _hash_senha(senha)
    try:
        with _conn() as conn:
            # Checa antes do INSERT: no Turso a violação de UNIQUE sai como ERROR no
            # log do db_core mesmo tratada aqui (inclui usuários desativados).
            if conn.execute(
                "SELECT 1 FROM usuarios_sistema WHERE LOWER(usuario)=LOWER(?)",
                (usuario.strip(),),
            ).fetchone():
                return False, f"Usuário '{usuario}' já existe."
            conn.execute(
                "INSERT INTO usuarios_sistema (usuario, hash_senha, salt, nivel) VALUES (?, ?, ?, ?)",
                (usuario.strip(), hash_s, salt, nivel),
            )
        logger.info("auth: usuário '%s' (%s) criado.", usuario, nivel)
        return True, f"Usuário '{usuario}' criado com sucesso."
    except sqlite3.IntegrityError as e:
        if "unique" in str(e).lower():
            return False, f"Usuário '{usuario}' já existe."
        logger.error("auth: erro ao criar usuário: %s", e)
        return False, f"Não foi possível criar o usuário: {e}"
    except Exception as e:
        # O libsql/Turso não levanta sqlite3.IntegrityError na violação de UNIQUE;
        # detecta a duplicata pela mensagem para manter o retorno amigável.
        msg = str(e).lower()
        if "unique" in msg or "already exists" in msg or "constraint failed" in msg:
            return False, f"Usuário '{usuario}' já existe."
        logger.error("auth: erro ao criar usuário: %s", e)
        return False, f"Erro inesperado: {e}"


def alterar_senha(usuario: str, senha_atual: str, nova_senha: str) -> tuple[bool, str]:
    """Altera a senha de um usuário após verificar a senha atual."""
    u = _buscar_usuario(usuario)
    if not u:
        return False, "Usuário não encontrado."
    if not _verificar_senha(senha_atual, u["hash"], u["salt"]):
        return False, "Senha atual incorreta."
    if len(nova_senha) < 6:
        return False, "Nova senha precisa ter ao menos 6 caracteres."

    novo_hash, novo_salt = _hash_senha(nova_senha)
    try:
        with _conn() as conn:
            conn.execute(
                "UPDATE usuarios_sistema SET hash_senha=?, salt=?, updated_at=? WHERE LOWER(usuario)=LOWER(?)",
                (novo_hash, novo_salt, datetime.now().isoformat(), usuario),
            )
        logger.info("auth: senha de '%s' alterada.", usuario)
        return True, "Senha alterada com sucesso."
    except Exception as e:
        return False, f"Erro: {e}"


def desativar_usuario(usuario_id: int) -> tuple[bool, str]:
    """Desativa um usuário pelo ID (soft delete)."""
    try:
        with _conn() as conn:
            conn.execute(
                "UPDATE usuarios_sistema SET ativo=0, updated_at=? WHERE id=?",
                (datetime.now().isoformat(), usuario_id),
            )
        return True, "Usuário desativado."
    except Exception as e:
        return False, f"Erro: {e}"


def reativar_usuario(usuario_id: int) -> tuple[bool, str]:
    """Reativa um usuário previamente desativado."""
    try:
        with _conn() as conn:
            conn.execute(
                "UPDATE usuarios_sistema SET ativo=1, updated_at=? WHERE id=?",
                (datetime.now().isoformat(), usuario_id),
            )
        return True, "Usuário reativado."
    except Exception as e:
        return False, f"Erro: {e}"


def excluir_usuario(usuario_id: int) -> tuple[bool, str]:
    """Exclui permanentemente um usuário pelo ID. Operação irreversível."""
    try:
        with _conn() as conn:
            conn.execute("DELETE FROM usuarios_sistema WHERE id=?", (usuario_id,))
        return True, "Usuário excluído permanentemente."
    except Exception as e:
        return False, f"Erro: {e}"


def alterar_senha_gestor(usuario: str, nova_senha: str) -> tuple[bool, str]:
    """
    Redefine a senha de qualquer usuário sem exigir a senha atual.
    Uso exclusivo de gestores — nunca expor a operadores.
    """
    if len(nova_senha) < 6:
        return False, "Nova senha precisa ter ao menos 6 caracteres."
    novo_hash, novo_salt = _hash_senha(nova_senha)
    try:
        with _conn() as conn:
            rows = conn.execute(
                "UPDATE usuarios_sistema SET hash_senha=?, salt=?, updated_at=? "
                "WHERE LOWER(usuario)=LOWER(?)",
                (novo_hash, novo_salt, datetime.now().isoformat(), usuario),
            ).rowcount
        if rows == 0:
            return False, "Usuário não encontrado."
        logger.info("auth: senha de '%s' redefinida por gestor.", usuario)
        return True, f"Senha de '{usuario}' redefinida com sucesso."
    except Exception as e:
        return False, f"Erro: {e}"


# ─────────────────────────────────────────────────────────────────────────────
# API PÚBLICA — estado de sessão
# ─────────────────────────────────────────────────────────────────────────────

def _atualizar_atividade() -> None:
    """Atualiza timestamp de última atividade do usuário."""
    from datetime import datetime as _dt
    st.session_state["_kit_last_active"] = _dt.now().timestamp()


_RENOVAR_TOKEN_SEG = 300


def _renovar_token_se_antigo() -> None:
    """Regera o token do navegador a cada 5 min de uso, para o "at" refletir a
    última atividade (exigir_login grava o novo token no cookie)."""
    if not st.session_state.get("_kit_tok_gravar") or st.session_state.get("_kit_lembrar"):
        return
    agora = time.time()
    if agora - st.session_state.get("_kit_tok_ts", 0) < _RENOVAR_TOKEN_SEG:
        return
    usuario = st.session_state.get("usuario_logado")
    nivel = st.session_state.get("nivel_acesso")
    if usuario and nivel:
        st.session_state["_kit_tok_gravar"] = _gerar_token(usuario, nivel)
        st.session_state["_kit_tok_ts"] = agora


def esta_autenticado() -> bool:
    """
    Retorna True se há sessão autenticada ativa e dentro do prazo de inatividade.
    Se SESSION_TIMEOUT_MINUTES > 0, realiza logout automático após o período.
    """
    if not st.session_state.get("autenticado"):
        return False

    if SESSION_TIMEOUT_MINUTES > 0 and not st.session_state.get("_kit_lembrar"):
        from datetime import datetime as _dt
        ultimo = st.session_state.get("_kit_last_active", 0)
        inativo_seg = _dt.now().timestamp() - ultimo
        if inativo_seg > SESSION_TIMEOUT_MINUTES * 60:
            _usuario = st.session_state.get("usuario_logado", "desconhecido")
            logger.info(
                "auth: sessão de '%s' expirada por inatividade (%.0f min).",
                _usuario, inativo_seg / 60,
            )
            logout()
            return False

    _atualizar_atividade()
    _renovar_token_se_antigo()
    return True


def nivel_acesso() -> str:
    """Retorna 'gestor', 'operador' ou '' se não autenticado."""
    return st.session_state.get("nivel_acesso", "")


def usuario_logado() -> str:
    """Retorna o nome do usuário logado ou ''."""
    return st.session_state.get("usuario_logado", "")


_RBAC_RETENTAR_S = 60  # segundos até tentar de novo o perfil após uma falha


def pode_acessar_aba(aba: str) -> bool:
    """Retorna True se o nível de acesso atual permite ver a aba.

    Ordem de verificação:
      1. RBAC: lê o perfil do usuário em usuarios_sistema.perfil
      2. Fallback legado: nivel gestor/operador
    """
    _nivel  = nivel_acesso()
    _usuario = usuario_logado()

    # RBAC — perfil granular por usuário.
    # O menu chama esta função ~90x por render; com o Turso remoto isso seria
    # ~90 idas à rede. Cacheia o perfil na sessão (não muda durante o uso) —
    # 1 consulta por sessão em vez de 90 por render. Invalidado no logout e
    # quando o perfil é alterado (rbac_config_ui / criar_usuario).
    # Se a consulta falha (rede do Turso caiu), a falha também fica no cache por
    # _RBAC_RETENTAR_S: sem isso cada uma das ~90 chamadas do render tentaria a rede.
    _cache = st.session_state.get("_rbac_perfil_cache")
    _falha_recente = (
        isinstance(_cache, dict) and _cache.get("usuario") == _usuario
        and time.monotonic() - _cache.get("falhou_em", float("-inf")) < _RBAC_RETENTAR_S
    )
    if not _falha_recente:
        try:
            from utils.rbac import pode_acessar as _rbac_pode, perfil_efetivo as _perfil_ef
            if not isinstance(_cache, dict) or _cache.get("usuario") != _usuario or "falhou_em" in _cache:
                _perfil = None
                with _conn() as _c:
                    _row = _c.execute(
                        "SELECT nivel, perfil FROM usuarios_sistema WHERE LOWER(usuario)=LOWER(?)",
                        (_usuario,)
                    ).fetchone()
                if _row:
                    _perfil = _perfil_ef(_row[0], _row[1])
                _cache = {"usuario": _usuario, "perfil": _perfil}
                st.session_state["_rbac_perfil_cache"] = _cache
            if _cache.get("perfil") is not None:
                return _rbac_pode(aba, _cache["perfil"])
        except Exception as e:
            logger.warning("auth: perfil RBAC de '%s' indisponível (%s); usando nível '%s' "
                           "por %ds.", _usuario, e, _nivel, _RBAC_RETENTAR_S)
            st.session_state["_rbac_perfil_cache"] = {
                "usuario": _usuario, "perfil": None, "falhou_em": time.monotonic(),
            }

    # Fallback legado
    if _nivel in ("admin", "gestor"):
        return True
    return aba in ABAS_OPERADOR


def logout() -> None:
    """Encerra a sessão, apaga o token do navegador e força rerun."""
    _usuario = st.session_state.get("usuario_logado", "desconhecido")
    _nivel   = st.session_state.get("nivel_acesso", "")
    # Flag síncrono: impede que _restaurar_sessao_do_token() refaça login
    # durante o rerun imediatamente após o logout (race condition com JS async).
    st.session_state["_kit_logout"] = True
    st.session_state["_kit_cookie_off"] = True
    for chave in ("autenticado", "nivel_acesso", "usuario_logado", "_rbac_perfil_cache",
                  "_kit_tok_gravar", "_kit_lembrar"):
        st.session_state.pop(chave, None)
    # Remove token da URL se presente
    try:
        st.query_params.pop("_kit_tok", None)
    except Exception:
        pass
    _apagar_cookie()  # JS async — limpa localStorage (best effort)
    logger.info("auth: logout de '%s'.", _usuario)
    _registrar_acesso(_usuario, "LOGOUT", _nivel)
    st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# UI — telas de login e setup
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# LOG DE ACESSOS
# ─────────────────────────────────────────────────────────────────────────────

def obter_log_acessos(limit: int = 200) -> "pd.DataFrame":  # noqa: F821 — pandas importado dentro
    """Retorna os últimos  registros de acesso ao sistema."""
    try:
        import pandas as pd
        with _conn() as conn:
            return pd.read_sql(
                """SELECT timestamp, usuario, acao, nivel, ip, host, detalhes
                   FROM log_acessos
                   ORDER BY id DESC
                   LIMIT ?""",
                conn, params=[limit]
            )
    except Exception as e:
        logger.warning("auth.obter_log_acessos: %s", e)
        import pandas as pd
        return pd.DataFrame()
