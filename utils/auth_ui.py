# -*- coding: utf-8 -*-
"""
utils/auth_ui.py
=================
Interface Streamlit de autenticação — Sistema Kitagawa.

Extraído de auth.py (2026.4):
  • _logo_base64()                 — carrega logo.png em base64
  • _injetar_fundo_login()         — CSS fullscreen da tela de login
  • _cabecalho_login()             — título e subtítulo do card de login
  • _tela_setup_inicial()          — setup do primeiro gestor
  • _tela_login()                  — formulário de login + anti-brute-force
  • exigir_login()                 — ponto de entrada chamado por app.py
  • _renderizar_form_alterar_senha_proprio() — form de troca de senha
  • renderizar_alterar_senha_operador()      — aba de troca para operadores
  • renderizar_painel_usuarios()             — painel de gestão de usuários

Importado por auth.py.
"""
from __future__ import annotations
import html as _html_mod

import logging
import os
from datetime import datetime
from typing import Optional

import streamlit as st

try:
    from utils.capslock_detector import injetar_detector_capslock as _injetar_capslock
except (ImportError, KeyError):
    from capslock_detector import injetar_detector_capslock as _injetar_capslock
try:
    from utils.auth_core import (
        # Constantes
        _STORAGE_KEY, _TOKEN_TTL_HORAS, NIVEIS, ABAS_OPERADOR, _PBKDF2_PREFIX, LEMBRAR_DIAS,
        # Token / cookie
        _injetar_leitor_cookie, _injetar_gravador_cookie, _apagar_cookie,
        _restaurar_sessao_do_token, _gerar_token,
        # Hash
        _verificar_senha, _hash_senha,
        # DB
        _conn, _criar_tabela_usuarios, _contar_usuarios, _existe_algum_usuario, _registrar_acesso,
        _buscar_usuario, _listar_usuarios,
        # Gestão pública
        criar_usuario, alterar_senha, alterar_senha_gestor,
        desativar_usuario, reativar_usuario, excluir_usuario,
        # Estado de sessão
        esta_autenticado, nivel_acesso, usuario_logado, logout,
    )
except (ImportError, KeyError):
    from auth_core import (
        _STORAGE_KEY, _TOKEN_TTL_HORAS, NIVEIS, ABAS_OPERADOR, _PBKDF2_PREFIX, LEMBRAR_DIAS,
        _injetar_leitor_cookie, _injetar_gravador_cookie, _apagar_cookie,
        _restaurar_sessao_do_token, _gerar_token,
        _verificar_senha, _hash_senha,
        _conn, _criar_tabela_usuarios, _contar_usuarios, _existe_algum_usuario, _registrar_acesso,
        _buscar_usuario, _listar_usuarios,
        criar_usuario, alterar_senha, alterar_senha_gestor,
        desativar_usuario, reativar_usuario, excluir_usuario,
        esta_autenticado, nivel_acesso, usuario_logado, logout,
    )

logger = logging.getLogger(__name__)



def _logo_base64() -> str:
    """Lê logo.png e retorna string base64, ou '' se não encontrar.
    
    Tenta dois caminhos:
      1. Mesmo diretório de auth.py   (deploy flat / dev)
      2. Diretório pai (utils/auth.py → raiz do projeto)
    """
    import base64 as _b64
    _dir = os.path.dirname(os.path.abspath(__file__))
    _candidatos = [
        os.path.join(_dir, "logo.png"),            # auth.py na raiz
        os.path.join(os.path.dirname(_dir), "logo.png"),  # auth.py em utils/
    ]
    for _p in _candidatos:
        try:
            if os.path.isfile(_p):
                with open(_p, "rb") as _f:
                    return _b64.b64encode(_f.read()).decode()
        except Exception:
            continue
    return ""


def _injetar_fundo_login() -> None:
    """
    Tela de login full-screen com logo Kitagawa grande transparente ao fundo.
    Compatível com Streamlit ≥ 1.28 (usa seletores data-baseweb para inputs).
    """
    _b64 = _logo_base64()

    # ── Logo de fundo: injetado via CSS background-image no .stApp ────────
    # Evitamos divs com position:fixed pois o Streamlit pode reposicioná-los.
    # Em vez disso, usamos background-image diretamente via CSS — garantido.
    _logo_css_bg = ""
    if _b64:
        _logo_css_bg = f"""
      .stApp {{
          background-image:
            url('data:image/png;base64,{_b64}');
          background-repeat: no-repeat;
          background-position: center center;
          background-size: min(82vw, 82vh);
          background-attachment: fixed;
      }}
        """

    _url_bg_extra = (",\n            url('data:image/png;base64," + _b64 + "')") if _b64 else ""
    _size_extra = ", min(82vw, 82vh)" if _b64 else ""

    st.markdown(f"""
    <style>
      /* ── esconde chrome do Streamlit ── */
      header[data-testid="stHeader"],
      [data-testid="stSidebar"],
      [data-testid="stToolbar"],
      [data-testid="stDecoration"],
      footer {{ display: none !important; }}

      /* ── fundo gradiente azul escuro + logo ── */
      .stApp {{
          background-color: #0a1628 !important;
          background-image:
            linear-gradient(145deg,
              rgba(10,22,40,0.92) 0%,
              rgba(15,36,68,0.88) 45%,
              rgba(22,46,82,0.85) 75%,
              rgba(10,22,40,0.92) 100%){_url_bg_extra} !important;
          background-repeat: no-repeat !important;
          background-position: center center !important;
          background-size:
            100% 100%{_size_extra} !important;
          background-attachment: fixed !important;
          min-height: 100vh;
      }}

      /* ── overlay sobre o logo para não "poluir" ── */
      .stApp::before {{
          content: "";
          position: fixed;
          inset: 0;
          background: rgba(10, 22, 40, 0.42);
          pointer-events: none;
          z-index: 0;
      }}

      /* ── container principal: centraliza o card ── */
      .main .block-container {{
          min-height: 100vh;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          padding: 0 1rem 2rem !important;
          max-width: 440px !important;
          position: relative;
          z-index: 1;
          /* Centraliza o card horizontalmente na janela toda */
          margin-left: auto !important;
          margin-right: auto !important;
      }}

      /* Garante que .main ocupe toda a largura e centralize o block-container */
      .main {{
          display: flex !important;
          justify-content: center !important;
          align-items: stretch !important;
          width: 100% !important;
          min-height: 100vh !important;
          padding: 0 !important;
      }}

      /* ── card de login (glass-morphism) ── */
      .login-card {{
          background: rgba(255,255,255,0.05);
          backdrop-filter: blur(28px) saturate(1.6);
          -webkit-backdrop-filter: blur(28px) saturate(1.6);
          border: 1px solid rgba(255,255,255,0.12);
          border-bottom: none;
          border-radius: 20px 20px 0 0;
          padding: 2.4rem 2.2rem 1.8rem;
          width: 100%;
          box-shadow:
            0 2px 0 rgba(255,255,255,0.06) inset,
            0 28px 72px rgba(0,0,0,0.60);
      }}

      /* ── área do formulário Streamlit — "fundo" contínuo com o card ── */
      [data-testid="stForm"] {{
          background: rgba(255,255,255,0.05) !important;
          backdrop-filter: blur(28px) !important;
          -webkit-backdrop-filter: blur(28px) !important;
          border: 1px solid rgba(255,255,255,0.12) !important;
          border-top: none !important;
          border-radius: 0 0 20px 20px !important;
          padding: 1.4rem 2.2rem 1.8rem !important;
          width: 100%;
          box-shadow: 0 28px 72px rgba(0,0,0,0.60) !important;
      }}

      /* ── logo no card ── */
      .login-logo {{
          display: flex;
          justify-content: center;
          margin-bottom: 0.7rem;
      }}
      .login-logo img {{
          width: 100px;
          height: 100px;
          object-fit: contain;
          filter: drop-shadow(0 6px 20px rgba(0,0,0,0.55));
          border-radius: 50%;
      }}

      /* ── textos ── */
      .login-title {{
          text-align: center;
          font-size: 1.55rem;
          font-weight: 800;
          color: #ffffff !important;
          letter-spacing: .4px;
          margin-bottom: .25rem;
          text-shadow: 0 2px 14px rgba(0,0,0,0.5);
      }}
      .login-divider {{
          width: 36px; height: 3px;
          background: linear-gradient(90deg,#2e7de9,#5ba4f5);
          border-radius: 4px;
          margin: 0 auto .85rem;
      }}
      .login-sub {{
          text-align: center;
          color: rgba(255,255,255,0.46);
          font-size: .81rem;
          letter-spacing: .3px;
      }}

      /* ── labels dos inputs ── */
      .stTextInput label,
      [data-testid="stTextInput"] label,
      [data-baseweb="form-control"] label,
      div[data-testid="stForm"] label {{
          color: rgba(255,255,255,0.75) !important;
          font-size: .84rem !important;
          font-weight: 500 !important;
      }}

      /* ── campos de texto ── */
      .stTextInput input,
      [data-baseweb="input"] input,
      [data-testid="stTextInput"] input,
      div[data-testid="stForm"] input {{
          background: rgba(255,255,255,0.08) !important;
          border: 1px solid rgba(255,255,255,0.18) !important;
          border-radius: 10px !important;
          color: #ffffff !important;
          caret-color: #ffffff !important;
          padding: .58rem .85rem !important;
          font-size: .92rem !important;
      }}
      [data-baseweb="input"],
      [data-baseweb="base-input"],
      [data-testid="stTextInputRootElement"] {{  /* 1.65: o fundo claro do tema fica aqui */
          background: rgba(255,255,255,0.08) !important;
          border-radius: 10px !important;
      }}
      .stTextInput input:focus,
      [data-baseweb="input"] input:focus {{
          border-color: #3d8ef0 !important;
          box-shadow: 0 0 0 3px rgba(61,142,240,0.28) !important;
          background: rgba(255,255,255,0.12) !important;
          outline: none !important;
      }}
      .stTextInput input::placeholder,
      [data-baseweb="input"] input::placeholder {{
          color: rgba(255,255,255,0.28) !important;
      }}

      /* ── ícone do olho no campo de senha ── */
      [data-baseweb="input"] button svg,
      [data-testid="stTextInput"] button svg {{
          fill: rgba(255,255,255,0.55) !important;
          stroke: rgba(255,255,255,0.55) !important;
      }}

      /* ── botão primário ── */
      .stFormSubmitButton button,
      .stFormSubmitButton > button,
      div[data-testid="stForm"] .stFormSubmitButton button {{
          background: linear-gradient(135deg,#1d74e7 0%,#0c52b8 100%) !important;
          border: none !important;
          border-radius: 10px !important;
          color: #ffffff !important;
          font-weight: 700 !important;
          font-size: .95rem !important;
          padding: .65rem 1rem !important;
          margin-top: .3rem;
          width: 100% !important;
          box-shadow: 0 6px 20px rgba(29,116,231,0.48) !important;
          transition: opacity .15s, transform .12s !important;
          letter-spacing: .3px;
          cursor: pointer;
      }}
      .stFormSubmitButton button:hover {{
          opacity: .88 !important;
          transform: translateY(-1px) !important;
      }}
      .stFormSubmitButton button:active {{
          transform: translateY(0) !important;
      }}

      /* ── alertas ── */
      .stAlert {{ border-radius: 10px !important; }}

      /* ── aviso "esqueceu a senha" abaixo do Entrar ── */
      .login-esqueceu {{
          text-align: center;
          color: rgba(255,255,255,0.62) !important;
          font-size: .82rem;
          margin-top: .2rem;
      }}

      /* ── remove fundo branco do bloco padrão do Streamlit ── */
      .main, [data-testid="stAppViewContainer"] {{
          background: transparent !important;
      }}
    </style>
    """, unsafe_allow_html=True)


_CSS_LOGIN_CLARO = """
<style>
  .stApp::before { background: rgba(238,243,250,0.90) !important; }  /* cobre o fundo escuro; o logo fica leve */
  .login-card, [data-testid="stForm"] {
      background: rgba(255,255,255,0.82) !important;
      border-color: rgba(15,36,68,0.12) !important;
      box-shadow: 0 24px 60px rgba(15,36,68,0.16) !important;
  }
  .login-title { color: #0f2444 !important; text-shadow: none !important; }
  .login-sub { color: rgba(15,36,68,0.62) !important; }
  .stTextInput label, [data-testid="stTextInput"] label, div[data-testid="stForm"] label {
      color: rgba(15,36,68,0.82) !important;
  }
  .stTextInput input, [data-testid="stTextInput"] input, div[data-testid="stForm"] input {
      background: #ffffff !important; border-color: rgba(15,36,68,0.22) !important;
      color: #0f2444 !important; caret-color: #0f2444 !important;
  }
  [data-testid="stTextInputRootElement"] { background: #ffffff !important; }
  .stTextInput input::placeholder { color: rgba(15,36,68,0.40) !important; }
  [data-testid="stTextInput"] button svg { fill: rgba(15,36,68,0.55) !important; stroke: rgba(15,36,68,0.55) !important; }
  .st-key-login_btn_tema button { background: rgba(255,255,255,0.85) !important; color: #0f2444 !important;
                                  border-color: rgba(15,36,68,0.20) !important; }
  .st-key-login_btn_tema button p { color: #0f2444 !important; }
  .login-esqueceu { color: rgba(15,36,68,0.65) !important; }
</style>
"""


def _alternar_tema_login() -> None:
    """Botão da tela de login: troca o login entre escuro e claro e o sistema abre no mesmo tema
    (só nesta sessão; o tema padrão de todos continua o de ⚙️ Configurações)."""
    claro = not st.session_state.get("_login_claro", True)
    st.session_state["_login_claro"] = claro
    st.session_state["_tema_kitagawa"] = "🌞 Claro" if claro else "🌙 Escuro"


def _botao_tema_login() -> None:
    """Botão claro/escuro no canto da tela de login (a tela é clara até a pessoa trocar)."""
    claro = st.session_state.get("_login_claro", True)
    st.markdown("""<style>
      .st-key-login_btn_tema { margin-left: auto !important; width: fit-content !important; }
      .st-key-login_btn_tema button { background: rgba(255,255,255,0.08) !important; color: #ffffff !important;
          border: 1px solid rgba(255,255,255,0.22) !important; border-radius: 999px !important; }
      .st-key-login_btn_tema button p { color: #ffffff !important; font-size: .85rem !important; }
    </style>""" + (_CSS_LOGIN_CLARO if claro else ""), unsafe_allow_html=True)
    st.button("🌙 Tema escuro" if claro else "☀️ Tema claro", key="login_btn_tema",
              on_click=_alternar_tema_login, help="O sistema abre neste tema depois de entrar")


def _cabecalho_login(subtitulo: str = "Acesso ao Sistema") -> None:
    """Renderiza logo + título no topo do card."""
    _b64 = _logo_base64()
    if _b64:
        _img_html = (
            f"<div class='login-logo'>"
            f"<img src='data:image/png;base64,{_b64}' alt='Kitagawa'>"
            f"</div>"
        )
    else:
        _img_html = (
            "<div class='login-logo'>"
            "<span style='font-size:3rem;line-height:1'>🎯</span>"
            "</div>"
        )

    st.markdown(f"""
    <div class='login-card'>
      {_img_html}
      <div class='login-title'>Sistema Kitagawa</div>
      <div class='login-divider'></div>
      <div class='login-sub'>{subtitulo}</div>
    </div>
    """, unsafe_allow_html=True)


def _tela_setup_inicial() -> None:
    """Tela mostrada apenas na primeira execução — cadastra o Gestor principal."""
    _injetar_fundo_login()
    _botao_tema_login()
    _cabecalho_login("Primeiro acesso — configure o administrador")

    with st.form("form_setup"):
        st.info("Este usuário terá acesso total. Você pode criar operadores depois em ⚙️ Configurações.")
        usuario = st.text_input("Usuário", placeholder="Ex: admin")
        senha   = st.text_input("Senha", type="password", placeholder="Mínimo 6 caracteres")
        senha2  = st.text_input("Confirmar senha", type="password")

        if st.form_submit_button("✅ Criar e Entrar", type="primary", width="stretch"):
            if not usuario.strip():
                st.error("Informe um nome de usuário.")
            elif senha != senha2:
                st.error("As senhas não coincidem.")
            elif _existe_algum_usuario():
                # Outro navegador concluiu o primeiro acesso enquanto este estava aberto
                st.error("O administrador já foi configurado. Recarregue a página e faça login.")
            else:
                ok, msg = criar_usuario(usuario.strip(), senha, "gestor")
                if ok:
                    from datetime import datetime as _dt
                    st.session_state["autenticado"]      = True
                    st.session_state["nivel_acesso"]     = "gestor"
                    st.session_state["usuario_logado"]   = usuario.strip()
                    st.session_state["_kit_last_active"] = _dt.now().timestamp()  # ← timestamp inicial
                    st.session_state["_kit_tok_gravar"] = _gerar_token(usuario.strip(), "gestor")
                    st.success(f"✅ Bem-vindo, {usuario}!")
                    st.rerun()
                else:
                    st.error(msg)


_TENTATIVAS_MAX = 5
_BLOQUEIO_IP_SEG = 10 * 60


@st.cache_resource(show_spinner=False)
def _tentativas_por_ip() -> dict:
    """{ip: {"falhas": n, "ate": timestamp}} compartilhado por todas as sessões do servidor
    (recarregar a página não zera; reiniciar o servidor, sim)."""
    return {}


def _ip_cliente() -> str:
    """IP de quem está acessando: o do proxy (X-Forwarded-For) na nuvem, o da conexão na rede local."""
    try:
        h = st.context.headers
        ip = (h.get("X-Forwarded-For", "").split(",")[0].strip() or h.get("X-Real-IP", "")
              or st.context.ip_address or "")
    except Exception:
        ip = ""
    return ip or "local"


def _tela_login() -> None:
    """Tela de login padrão com proteção anti brute-force (bloqueio do IP por 10 min)."""
    _injetar_fundo_login()
    _botao_tema_login()
    _cabecalho_login("Acesso ao Sistema")

    # ── Proteção anti brute-force: 5 senhas erradas bloqueiam o IP por 10 min ──
    import time as _time

    _ip = _ip_cliente()
    _tentativas = _tentativas_por_ip()
    _bloqueio_ate = _tentativas.get(_ip, {}).get("ate", 0)
    if _time.time() < _bloqueio_ate:
        _restante = int(_bloqueio_ate - _time.time())
        st.error(f"🔒 Muitas tentativas erradas. O acesso deste endereço está bloqueado por "
                 f"mais {_restante // 60} min {_restante % 60:02d} s.")
        st.markdown("<div class='login-esqueceu'>Esqueceu a senha? Procure um administrador do sistema.</div>",
                    unsafe_allow_html=True)
        st.stop()

    # ── Aviso de CapsLock (módulo isolado — injetado 1× por sessão) ────────────
    _injetar_capslock()
    if os.environ.get("KITAGAWA_DEMO") == "1":
        st.info("🧪 **Modo demonstração** — dados de exemplo, nada é gravado no banco de verdade.  \n"
                "Entre com **admin** / **demo123** (administrador) ou **operador** / **demo123**.")
    with st.form("form_login", clear_on_submit=True):  # senha errada: usuário e senha voltam vazios
        usuario = st.text_input("Usuário", placeholder="Digite seu usuário")
        senha   = st.text_input("Senha", type="password", placeholder="Digite sua senha")
        lembrar = st.checkbox(f"Lembrar por {LEMBRAR_DIAS} dias",
                              help="Não pede a senha neste navegador por 30 dias. "
                                   "Não marque em computador compartilhado.")

        if st.form_submit_button("🔑 Entrar", type="primary", width="stretch"):
            u = _buscar_usuario(usuario.strip())
            # Bloqueio também por usuário: o IP vem do X-Forwarded-For, que quem
            # acessa pode trocar a cada tentativa.
            _chave_u = "usuario:" + usuario.strip().lower()
            if _time.time() < _tentativas.get(_chave_u, {}).get("ate", 0):
                st.error("🔒 Muitas tentativas erradas para este usuário. Tente de novo em alguns minutos.")
            elif u and _verificar_senha(senha, u["hash"], u["salt"]):
                # Migração silenciosa SHA-256 → PBKDF2 no primeiro login bem-sucedido
                if not u["hash"].startswith(_PBKDF2_PREFIX):
                    try:
                        novo_hash, novo_salt = _hash_senha(senha)
                        with _conn() as _mc:
                            _mc.execute(
                                "UPDATE usuarios_sistema SET hash_senha=?, salt=?, updated_at=? "
                                "WHERE LOWER(usuario)=LOWER(?)",
                                (novo_hash, novo_salt, datetime.now().isoformat(), u["usuario"]),
                            )
                        logger.info("auth: senha de '%s' migrada SHA-256 → PBKDF2.", u["usuario"])
                    except Exception as _e_mig:
                        logger.warning("auth: falha ao migrar senha de '%s': %s", u["usuario"], _e_mig)
                _tentativas.pop(_ip, None)
                _tentativas.pop(_chave_u, None)
                from datetime import datetime as _dt
                st.session_state["autenticado"]      = True
                st.session_state["nivel_acesso"]     = u["nivel"]
                st.session_state["usuario_logado"]   = u["usuario"]
                st.session_state["_kit_last_active"] = _dt.now().timestamp()  # ← timestamp inicial
                st.session_state["_kit_lembrar"]     = lembrar
                st.session_state["_kit_tok_gravar"] = _gerar_token(u["usuario"], u["nivel"], lembrar)
                logger.info("auth: login de '%s' (%s).", u["usuario"], u["nivel"])
                _registrar_acesso(u["usuario"], "LOGIN_OK", u["nivel"])
                st.rerun()
            else:
                registro = _tentativas.setdefault(_ip, {"falhas": 0, "ate": 0})
                registro["falhas"] += 1
                falhas = registro["falhas"]
                logger.warning("auth: tentativa %d/%d falhou para '%s' (IP %s).",
                               falhas, _TENTATIVAS_MAX, usuario, _ip)
                _registrar_acesso(usuario.strip(), "LOGIN_FALHA", "",
                                  f"tentativa {falhas}/{_TENTATIVAS_MAX} · IP {_ip}")
                reg_u = _tentativas.setdefault(_chave_u, {"falhas": 0, "ate": 0})
                reg_u["falhas"] += 1
                if reg_u["falhas"] >= _TENTATIVAS_MAX:
                    reg_u.update(falhas=0, ate=_time.time() + _BLOQUEIO_IP_SEG)
                if falhas >= _TENTATIVAS_MAX:
                    registro.update(falhas=0, ate=_time.time() + _BLOQUEIO_IP_SEG)
                    _registrar_acesso(usuario.strip(), "LOGIN_BLOQUEIO_IP", "",
                                      f"IP {_ip} bloqueado por {_BLOQUEIO_IP_SEG // 60} min")
                    st.rerun()  # mostra a tela de bloqueio
                st.error(f"❌ Usuário ou senha incorretos. ({falhas}/{_TENTATIVAS_MAX} tentativas)")

        st.markdown("<div class='login-esqueceu'>Esqueceu a senha? Procure um administrador do sistema.</div>",
                    unsafe_allow_html=True)


def exigir_login() -> None:
    """
    Ponto de entrada principal. Chame antes de renderizar qualquer conteúdo.

    Se não autenticado, tenta restaurar sessão via token do localStorage.
    Se ainda não autenticado, renderiza setup/login e para com st.stop().
    Se autenticado, retorna normalmente e o app prossegue.
    """
    # 1× por sessão: são 3 conexões (CREATE IF NOT EXISTS + PRAGMA + COUNT) —
    # no Turso, 3 idas à rede em TODO clique de qualquer aba.
    if not st.session_state.get("_kit_tab_usuarios_ok"):
        _criar_tabela_usuarios()
        st.session_state["_kit_tab_usuarios_ok"] = True

    if esta_autenticado():
        # Grava o token no navegador (cookie → F5 mantém o login). Injetado em todo
        # render: o login chama st.rerun() logo após autenticar, o que descartaria
        # um componente injetado só naquele run. HTML idêntico não remonta o iframe.
        _tok = st.session_state.get("_kit_tok_gravar")
        if _tok:
            _injetar_gravador_cookie(_tok)
        return  # já autenticado na sessão atual

    # Se houve logout explícito nesta sessão, bloqueia auto-restore via token.
    # O flag é consumido (pop) para não bloquear um login posterior legítimo.
    if st.session_state.pop("_kit_logout", False):
        # Injeta limpeza do localStorage (reforço ao JS assíncrono do logout)
        _apagar_cookie()
        if not _existe_algum_usuario():
            _tela_setup_inicial()
        else:
            _tela_login()
        st.stop()
        return

    # Tenta restaurar sessão do token gravado no navegador (sobrevive ao F5)
    if _restaurar_sessao_do_token():
        _injetar_gravador_cookie(st.session_state["_kit_tok_gravar"])
        # F5 não é um login novo: o 👋 de boas-vindas só aparece ao entrar com a senha
        st.session_state["_boas_vindas_exibido"] = True
        return  # sessão restaurada com sucesso

    # Sessão não encontrada — injeta leitor de cookie e mostra login
    _injetar_leitor_cookie()

    if not _existe_algum_usuario():
        _tela_setup_inicial()
    else:
        _tela_login()

    st.stop()  # impede qualquer renderização do app enquanto não logado


# ─────────────────────────────────────────────────────────────────────────────
# UI — formulário de alteração de senha (reutilizável)
# ─────────────────────────────────────────────────────────────────────────────

def _renderizar_form_alterar_senha_proprio(form_key: str = "cfg_alt_senha_proprio") -> None:
    """Formulário para o usuário logado alterar a própria senha (exige senha atual)."""
    _eu = usuario_logado()
    st.caption(f"Usuário: **{_eu}**")
    with st.form(form_key):
        senha_atual = st.text_input("Senha atual", type="password")
        senha_nova  = st.text_input("Nova senha", type="password")
        senha_nova2 = st.text_input("Confirmar nova senha", type="password")
        if st.form_submit_button("💾 Alterar Senha", type="primary", width="stretch"):
            if senha_nova != senha_nova2:
                st.error("As senhas não coincidem.")
            elif len(senha_nova) < 6:
                st.error("Nova senha precisa ter ao menos 6 caracteres.")
            else:
                ok, msg = alterar_senha(_eu, senha_atual, senha_nova)
                if ok:
                    st.success(f"✅ {msg}")
                else:
                    st.error(msg)


def renderizar_alterar_senha_operador() -> None:
    """
    Painel público para operadores alterarem a própria senha.
    Chame em home.py ou em qualquer aba visível a operadores.
    """
    st.subheader("🔑 Alterar Minha Senha")
    _renderizar_form_alterar_senha_proprio("op_alt_senha_form")


# ─────────────────────────────────────────────────────────────────────────────
# UI — painel de gerenciamento (para aba Configurações)
# ─────────────────────────────────────────────────────────────────────────────

def renderizar_painel_usuarios() -> None:
    """
    Renderiza o painel de gerenciamento de usuários.

    • Gestor  → acesso total: listar, buscar, criar, desativar/reativar,
                excluir permanentemente, redefinir senha de qualquer usuário.
    • Operador → apenas altera a própria senha (exige senha atual).
    """
    _nivel = nivel_acesso()
    if not _nivel:
        st.warning("🔒 Acesso restrito.")
        return

    # ── Operador: somente alterar própria senha ────────────────────────────
    if _nivel != "gestor":
        st.subheader("🔑 Alterar Minha Senha")
        _renderizar_form_alterar_senha_proprio("op_painel_senha")
        return

    # ── Gestor: painel completo ────────────────────────────────────────────
    st.subheader("🔑 Gerenciamento de Usuários")
    st.caption("Crie operadores e gestores. Operadores acessam apenas leitura.")

    tab_lista, tab_novo, tab_senha = st.tabs(
        ["👥 Usuários", "➕ Novo Usuário", "🔑 Alterar Senha"]
    )

    # ── Aba: Lista ─────────────────────────────────────────────────────────
    with tab_lista:
        usuarios = _listar_usuarios()
        if not usuarios:
            st.info("Nenhum usuário cadastrado.")
        else:
            import pandas as pd

            # ── Filtros ──────────────────────────────────────────────────
            col_busca, col_filtro = st.columns([3, 1])
            with col_busca:
                busca = st.text_input(
                    "🔍 Buscar usuário",
                    placeholder="Digite parte do nome...",
                    key="usr_mgmt_busca",
                )
            with col_filtro:
                filtro_st = st.selectbox(
                    "Status", ["Todos", "Ativo", "Inativo"], key="usr_mgmt_filtro"
                )

            lista = usuarios
            if busca.strip():
                lista = [u for u in lista if busca.strip().lower() in u["usuario"].lower()]
            if filtro_st == "Ativo":
                lista = [u for u in lista if u["ativo"]]
            elif filtro_st == "Inativo":
                lista = [u for u in lista if not u["ativo"]]

            if not lista:
                st.info("Nenhum usuário encontrado com os filtros aplicados.")
            else:
                st.caption(f"{len(lista)} usuário(s) encontrado(s)")
                st.markdown("")

                for u in lista:
                    _eh_eu  = u["usuario"] == usuario_logado()
                    _ativo  = bool(u["ativo"])
                    _s_ico  = "✅" if _ativo else "❌"
                    _n_ico  = "🔐" if u["nivel"] == "gestor" else "👤"
                    _nivel_label = "Gestor" if u["nivel"] == "gestor" else "Operador"

                    # Formata data de criação
                    try:
                        _criado = datetime.fromisoformat(u["criado"]).strftime("%d/%m/%Y")
                    except Exception:
                        _criado = str(u["criado"] or "—")

                    col_info, col_senha, col_toggle, col_excl = st.columns([4, 0.9, 0.9, 0.9])

                    with col_info:
                        _voce = " _(você)_" if _eh_eu else ""
                        st.markdown(
                            f"{_s_ico} {_n_ico} **{_html_mod.escape(str(u['usuario']))}**{_voce}  \n"
                            f"<span style='font-size:.8em;color:gray'>"
                            f"{_nivel_label} · criado em {_criado}</span>",
                            unsafe_allow_html=True,
                        )

                    # ── Botão: redefinir senha ───────────────────────────
                    with col_senha:
                        with st.popover("🔑", help=f"Redefinir senha de {u['usuario']}"):
                            st.markdown(f"**🔑 Senha de {u['usuario']}**")
                            _np  = st.text_input("Nova senha", type="password",
                                                  key=f"mgmt_np_{u['id']}")
                            _np2 = st.text_input("Confirmar", type="password",
                                                  key=f"mgmt_np2_{u['id']}")
                            if st.button("💾 Salvar", key=f"mgmt_sv_s_{u['id']}",
                                         type="primary", width="stretch"):
                                if _np != _np2:
                                    st.error("As senhas não coincidem.")
                                else:
                                    ok, msg = alterar_senha_gestor(u["usuario"], _np)
                                    if ok:
                                        st.success(f"✅ {msg}")
                                    else:
                                        st.error(msg)

                    # ── Botão: ativar / desativar ────────────────────────
                    with col_toggle:
                        if _eh_eu:
                            st.markdown(
                                "<span title='Não é possível desativar a si mesmo'>"
                                "🔒</span>",
                                unsafe_allow_html=True,
                            )
                        elif _ativo:
                            with st.popover("🔕", help="Desativar usuário"):
                                st.warning(f"Desativar **{u['usuario']}**?")
                                st.caption("O usuário perderá acesso ao sistema.")
                                if st.button("Confirmar", key=f"mgmt_desat_{u['id']}",
                                             type="secondary", width="stretch"):
                                    ok, msg = desativar_usuario(u["id"])
                                    if ok:
                                        st.success("✅ Desativado.")
                                        st.rerun()
                                    else:
                                        st.error(msg)
                        else:
                            with st.popover("🔔", help="Reativar usuário"):
                                st.info(f"Reativar **{u['usuario']}**?")
                                if st.button("Confirmar", key=f"mgmt_reat_{u['id']}",
                                             type="primary", width="stretch"):
                                    ok, msg = reativar_usuario(u["id"])
                                    if ok:
                                        st.success("✅ Reativado.")
                                        st.rerun()
                                    else:
                                        st.error(msg)

                    # ── Botão: excluir permanentemente ───────────────────
                    with col_excl:
                        if _eh_eu:
                            st.markdown(
                                "<span title='Não é possível excluir a si mesmo'>"
                                "🔒</span>",
                                unsafe_allow_html=True,
                            )
                        else:
                            with st.popover("🗑️", help="Excluir permanentemente"):
                                st.error(f"⚠️ Excluir **{u['usuario']}** permanentemente?")
                                st.caption("Esta ação **não pode ser desfeita**.")
                                if st.button("Confirmar exclusão",
                                             key=f"mgmt_del_{u['id']}",
                                             type="primary",
                                             width="stretch"):
                                    ok, msg = excluir_usuario(u["id"])
                                    if ok:
                                        st.success("✅ Excluído.")
                                        st.rerun()
                                    else:
                                        st.error(msg)

                    st.divider()

    # ── Aba: Novo usuário ──────────────────────────────────────────────────
    with tab_novo:
        with st.form("cfg_novo_user"):
            novo_user  = st.text_input("Nome de usuário")
            novo_nivel = st.selectbox(
                "Nível",
                ["operador", "gestor"],
                format_func=lambda n: (
                    "👤 Operador (leitura)" if n == "operador" else "🔐 Gestor (acesso total)"
                ),
            )
            nova_senha  = st.text_input("Senha", type="password")
            nova_senha2 = st.text_input("Confirmar senha", type="password")

            if st.form_submit_button("➕ Criar Usuário", type="primary",
                                      width="stretch"):
                if nova_senha != nova_senha2:
                    st.error("As senhas não coincidem.")
                else:
                    ok, msg = criar_usuario(novo_user.strip(), nova_senha, novo_nivel)
                    if ok:
                        st.success(f"✅ {msg}")
                        st.rerun()
                    else:
                        st.error(msg)

    # ── Aba: Alterar senha ─────────────────────────────────────────────────
    with tab_senha:
        st.markdown("##### 🔐 Redefinir senha como Gestor")
        st.caption(
            "Gestores podem redefinir a senha de qualquer usuário "
            "**sem** precisar informar a senha atual."
        )
        _todos = _listar_usuarios()
        _nomes = [u["usuario"] for u in _todos if u["ativo"]]
        if not _nomes:
            st.info("Nenhum usuário ativo.")
        else:
            with st.form("cfg_alt_senha_gest"):
                sel_user  = st.selectbox("Usuário", _nomes, key="cfg_sel_usr_senha")
                senha_nova  = st.text_input("Nova senha", type="password")
                senha_nova2 = st.text_input("Confirmar nova senha", type="password")

                if st.form_submit_button("💾 Redefinir Senha", type="primary",
                                          width="stretch"):
                    if senha_nova != senha_nova2:
                        st.error("As senhas não coincidem.")
                    elif len(senha_nova) < 6:
                        st.error("Nova senha precisa ter ao menos 6 caracteres.")
                    else:
                        ok, msg = alterar_senha_gestor(sel_user, senha_nova)
                        if ok:
                            st.success(f"✅ {msg}")
                        else:
                            st.error(msg)

        st.divider()
        st.markdown("##### 🔑 Alterar minha própria senha")
        st.caption("Para alterar sua própria senha, informe a senha atual como confirmação.")
        _renderizar_form_alterar_senha_proprio("cfg_alt_minha_senha")


# ─────────────────────────────────────────────────────────────────────────────
# FEATURE 9 — Consulta do log de acessos (usada pela aba Auditoria)
# ─────────────────────────────────────────────────────────────────────────────
