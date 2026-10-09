"""Login: usuários com senha (hash PBKDF2), bloqueio após erros e aviso de Caps Lock."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

import streamlit as st

from . import db
from . import navegador
from .versao import DATA, VERSAO
from .utils import sem_acento

MAX_TENTATIVAS = 5
HORAS_SESSAO = 12          # login comum
DIAS_LEMBRAR = 30          # "manter conectado neste aparelho"
MINUTOS_BLOQUEIO = 5
ITERACOES = 200_000
PERFIS = {"admin": "Administrador", "operador": "Operador"}


class ErroLogin(Exception):
    pass


# ---------------------------------------------------------------- senhas
def gerar_hash(senha: str) -> str:
    sal = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), ITERACOES).hex()
    return f"pbkdf2_sha256${ITERACOES}${sal}${h}"


def conferir(senha: str, guardado: str) -> bool:
    try:
        _, it, sal, h = guardado.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), int(it)).hex()
        return hmac.compare_digest(calc, h)
    except (ValueError, TypeError):
        return False


def normalizar_usuario(usuario: str) -> str:
    return sem_acento(usuario or "").strip().lower().replace(" ", ".")


def validar_senha(senha: str, confirmar: str):
    if len(senha) < 4:
        raise ValueError("A senha precisa ter pelo menos 4 caracteres.")
    if senha != confirmar:
        raise ValueError("A confirmação não confere com a senha.")


# ---------------------------------------------------------------- usuários
def existe_usuario() -> bool:
    return bool(db.escalar("SELECT COUNT(*) FROM usuarios"))


def listar():
    return db.consulta("SELECT id, usuario, nome, perfil, ativo, ultimo_acesso, bloqueado_ate FROM usuarios ORDER BY nome")


def criar(usuario: str, nome: str, senha: str, perfil: str = "operador") -> int:
    login = normalizar_usuario(usuario)
    if not login or not nome.strip():
        raise ValueError("Informe usuário e nome.")
    if db.escalar("SELECT id FROM usuarios WHERE usuario = ?", (login,)):
        raise ValueError(f"O usuário '{login}' já existe.")
    with db.transacao() as con:
        uid = con.execute("INSERT INTO usuarios (usuario, nome, senha_hash, perfil) VALUES (?,?,?,?)",
                          (login, nome.strip(), gerar_hash(senha), perfil)).lastrowid
        db.auditar(con, "CRIAR", "usuário", uid, f"{nome.strip()} ({login}) · {PERFIS[perfil]}", None,
                   {"usuario": login, "nome": nome.strip(), "perfil": perfil}, usuario=db._usuario_sessao() or nome.strip())
        return uid


def atualizar(uid: int, nome: str, perfil: str, ativo: bool):
    if not (nome or "").strip():
        raise ValueError("Informe o nome.")
    if not ativo or perfil != "admin":
        outros_admins = db.escalar(
            "SELECT COUNT(*) FROM usuarios WHERE perfil = 'admin' AND ativo = 1 AND id <> ?", (uid,))
        eh_admin = db.escalar("SELECT perfil = 'admin' AND ativo = 1 FROM usuarios WHERE id = ?", (uid,))
        if eh_admin and not outros_admins:
            raise ValueError("É preciso manter pelo menos um administrador ativo.")
    with db.transacao() as con:
        antes = dict(con.execute("SELECT nome, perfil, ativo FROM usuarios WHERE id = ?", (uid,)).fetchone())
        depois = {"nome": nome.strip(), "perfil": perfil, "ativo": int(ativo)}
        con.execute("UPDATE usuarios SET nome = ?, perfil = ?, ativo = ? WHERE id = ?",
                    (nome.strip(), perfil, int(ativo), uid))
        mudou = {k: v for k, v in depois.items() if antes[k] != v}
        if mudou:
            db.auditar(con, "ALTERAR", "usuário", uid, nome.strip(), {k: antes[k] for k in mudou}, mudou)


def trocar_senha(uid: int, nova: str):
    with db.transacao() as con:
        con.execute("UPDATE usuarios SET senha_hash = ?, tentativas = 0, bloqueado_ate = NULL WHERE id = ?",
                    (gerar_hash(nova), uid))
        con.execute("DELETE FROM sessoes WHERE usuario_id = ?", (uid,))  # desconecta os outros aparelhos
        nome = con.execute("SELECT nome FROM usuarios WHERE id = ?", (uid,)).fetchone()[0]
        db.auditar(con, "SENHA", "usuário", uid, f"Senha de {nome} alterada")


def excluir(uid: int):
    if st.session_state.get("usuario", {}).get("id") == uid:
        raise ValueError("Você não pode excluir o próprio usuário.")
    eh_admin = db.escalar("SELECT perfil = 'admin' AND ativo = 1 FROM usuarios WHERE id = ?", (uid,))
    outros = db.escalar("SELECT COUNT(*) FROM usuarios WHERE perfil = 'admin' AND ativo = 1 AND id <> ?", (uid,))
    if eh_admin and not outros:
        raise ValueError("É preciso manter pelo menos um administrador ativo.")
    with db.transacao() as con:
        antes = con.execute("SELECT usuario, nome, perfil, ativo FROM usuarios WHERE id = ?", (uid,)).fetchone()
        con.execute("DELETE FROM usuarios WHERE id = ?", (uid,))
        db.auditar(con, "EXCLUIR", "usuário", uid, f"{antes['nome']} ({antes['usuario']})", antes, None)


def desbloquear(uid: int):
    with db.transacao() as con:
        con.execute("UPDATE usuarios SET tentativas = 0, bloqueado_ate = NULL WHERE id = ?", (uid,))
        nome = con.execute("SELECT nome FROM usuarios WHERE id = ?", (uid,)).fetchone()[0]
        db.auditar(con, "DESBLOQUEAR", "usuário", uid, f"{nome} desbloqueado")


def autenticar(usuario: str, senha: str) -> dict:
    login = normalizar_usuario(usuario)
    if not login or not senha:
        raise ErroLogin("Preencha usuário e senha.")
    with db.conectado() as con:
        u = con.execute("SELECT * FROM usuarios WHERE usuario = ?", (login,)).fetchone()
    if u is None:
        db.registrar_evento("LOGIN FALHOU", "acesso", f"Usuário inexistente: {login}", usuario=login)
        raise ErroLogin("Usuário ou senha incorretos.")
    agora = datetime.now()
    if u["bloqueado_ate"] and datetime.fromisoformat(u["bloqueado_ate"]) > agora:
        faltam = datetime.fromisoformat(u["bloqueado_ate"]) - agora
        minutos = max(1, round(faltam.total_seconds() / 60))
        raise ErroLogin(f"Usuário bloqueado por excesso de tentativas. Tente de novo em {minutos} minuto(s) "
                        "ou peça a um administrador para desbloquear.")
    if not u["ativo"]:
        raise ErroLogin("Este usuário está desativado. Fale com o administrador.")

    if not conferir(senha, u["senha_hash"]):
        tent = u["tentativas"] + 1
        # grava a tentativa ANTES de levantar o erro (senão a transação seria desfeita)
        with db.transacao() as con:
            if tent >= MAX_TENTATIVAS:
                ate = (agora + timedelta(minutes=MINUTOS_BLOQUEIO)).isoformat(timespec="seconds")
                con.execute("UPDATE usuarios SET tentativas = 0, bloqueado_ate = ? WHERE id = ?", (ate, u["id"]))
                db.auditar(con, "BLOQUEIO", "acesso", u["id"], f"{u['nome']} bloqueado após {tent} senhas erradas",
                           usuario=u["nome"])
            else:
                con.execute("UPDATE usuarios SET tentativas = ? WHERE id = ?", (tent, u["id"]))
                db.auditar(con, "LOGIN FALHOU", "acesso", u["id"], f"Senha incorreta ({tent}ª tentativa)",
                           usuario=u["nome"])
        if tent >= MAX_TENTATIVAS:
            raise ErroLogin(f"Senha incorreta. Usuário bloqueado por {MINUTOS_BLOQUEIO} minutos.")
        raise ErroLogin(f"Usuário ou senha incorretos. Restam {MAX_TENTATIVAS - tent} tentativa(s) antes do bloqueio.")

    with db.transacao() as con:
        con.execute("UPDATE usuarios SET tentativas = 0, bloqueado_ate = NULL, ultimo_acesso = ? WHERE id = ?",
                    (agora.isoformat(timespec="seconds"), u["id"]))
        db.auditar(con, "LOGIN", "acesso", u["id"], f"{u['nome']} entrou no sistema", usuario=u["nome"])
    return _dados_usuario(u)


def _dados_usuario(u) -> dict:
    return {"id": u["id"], "usuario": u["usuario"], "nome": u["nome"], "perfil": u["perfil"],
            "ultimo_acesso": u["ultimo_acesso"], "tema": dict(u).get("tema") or "auto"}


# ---------------------------------------------------------------- sessão (login continua ao recarregar a página)
def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def criar_sessao(uid: int, lembrar: bool) -> tuple[str, float]:
    """Cria a sessão no banco; no navegador fica só o token (o banco guarda o hash dele)."""
    token = secrets.token_urlsafe(32)
    agora = datetime.now()
    dias = DIAS_LEMBRAR if lembrar else HORAS_SESSAO / 24
    with db.transacao() as con:
        con.execute("DELETE FROM sessoes WHERE expira_em < ?", (agora.isoformat(timespec="seconds"),))
        con.execute("INSERT INTO sessoes (token_hash, usuario_id, criado_em, expira_em) VALUES (?,?,?,?)",
                    (_hash_token(token), uid, agora.isoformat(timespec="seconds"),
                     (agora + timedelta(days=dias)).isoformat(timespec="seconds")))
    return token, dias


def usuario_da_sessao(token: str | None) -> dict | None:
    if not token:
        return None
    with db.conectado() as con:
        u = con.execute("""SELECT u.* FROM sessoes s JOIN usuarios u ON u.id = s.usuario_id
                           WHERE s.token_hash = ? AND s.expira_em > ? AND u.ativo = 1""",
                        (_hash_token(token), datetime.now().isoformat(timespec="seconds"))).fetchone()
    return _dados_usuario(u) if u else None


def encerrar_sessao(token: str | None):
    if token:
        with db.transacao() as con:
            con.execute("DELETE FROM sessoes WHERE token_hash = ?", (_hash_token(token),))


def encerrar_todas_sessoes(uid: int):
    with db.transacao() as con:
        con.execute("DELETE FROM sessoes WHERE usuario_id = ?", (uid,))


def salvar_tema(uid: int, tema: str):
    with db.transacao() as con:
        con.execute("UPDATE usuarios SET tema = ? WHERE id = ?", (tema, uid))


# ---------------------------------------------------------------- tela
def aviso_capslock():
    """Mostra '⚠️ Caps Lock ativado' embaixo de todo campo de senha da página."""
    st.html("""
<script>
(function () {
  const doc = (window.parent || window).document;
  function preparar() {
    doc.querySelectorAll('input[type="password"]').forEach(function (inp) {
      if (inp.dataset.capsAviso) return;
      inp.dataset.capsAviso = "1";
      const aviso = doc.createElement("div");
      aviso.textContent = "⚠️ Caps Lock está ativado";
      aviso.style.cssText = "display:none;margin-top:6px;padding:4px 10px;border-radius:6px;" +
        "background:#fff3cd;color:#7a5200;border:1px solid #f0c36d;font-size:0.85rem;font-weight:600;";
      const caixa = inp.closest('[data-testid="stTextInput"]') || inp.parentElement;
      caixa.appendChild(aviso);
      function checar(e) {
        if (e && e.getModifierState) aviso.style.display = e.getModifierState("CapsLock") ? "block" : "none";
      }
      ["keydown", "keyup", "mousedown", "click"].forEach(function (ev) { inp.addEventListener(ev, checar); });
      inp.addEventListener("blur", function () { aviso.style.display = "none"; });
    });
  }
  preparar();
  new MutationObserver(preparar).observe(doc.body, {childList: true, subtree: true});
})();
</script>
""", unsafe_allow_javascript=True)


def _logo_animada(logo):
    """Logo da tela de login: entra girando, depois flutua com um brilho verde pulsando."""
    import base64
    from pathlib import Path

    dados = base64.b64encode(Path(logo).read_bytes()).decode()
    st.html(f"""
<style>
  .kg-logo-caixa {{ display:flex; justify-content:center; padding:30px 0 16px; overflow:visible; }}
  .kg-logo-anel {{ position:relative; width:150px; height:150px; border-radius:50%;
                  animation: kg-flutuar 4s ease-in-out 1.3s infinite; }}
  .kg-logo-anel::before {{ content:""; position:absolute; inset:-10px; border-radius:50%;
                  background: radial-gradient(circle, rgba(76,175,80,.45) 0%, rgba(76,175,80,0) 70%);
                  animation: kg-brilho 2.6s ease-in-out 1.3s infinite; }}
  .kg-logo {{ position:relative; width:150px; height:150px; object-fit:cover; border-radius:50%;
             animation: kg-entrada 1.2s cubic-bezier(.2,.9,.25,1.15) both;
             filter: drop-shadow(0 8px 16px rgba(0,0,0,.25)); }}
  @keyframes kg-entrada {{ 0% {{ opacity:0; transform: scale(.3) rotate(-270deg); }}
                          70% {{ opacity:1; transform: scale(1.08) rotate(8deg); }}
                          100% {{ opacity:1; transform: scale(1) rotate(0); }} }}
  @keyframes kg-flutuar {{ 0%,100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-9px); }} }}
  @keyframes kg-brilho {{ 0%,100% {{ opacity:.35; transform: scale(.92); }} 50% {{ opacity:1; transform: scale(1.08); }} }}
  @media (prefers-reduced-motion: reduce) {{
    .kg-logo, .kg-logo-anel, .kg-logo-anel::before {{ animation: none !important; }}
  }}
</style>
<div class="kg-logo-caixa"><div class="kg-logo-anel">
  <img class="kg-logo" src="data:image/png;base64,{dados}" alt="Logo Kitagawa">
</div></div>
""")


def _cabecalho(logo):
    if logo:
        _logo_animada(logo)
    st.markdown("<h2 style='text-align:center;margin-bottom:0'>Sistema Kitagawa</h2>"
                "<p style='text-align:center;opacity:.75;margin-top:4px'>Controle de Insumos · "
                "herbicidas, inseticidas, fungicidas e fertilizantes</p>", unsafe_allow_html=True)


def tela_login(logo=None):
    _, meio, _ = st.columns([1, 1.3, 1])
    with meio:
        _cabecalho(logo)
        if not existe_usuario():
            primeiro_acesso()
            aviso_capslock()
            st.stop()

        aviso = st.session_state.pop("_aviso_login", None)
        if aviso:
            st.info(aviso, icon="ℹ️")
        with st.form("login", border=True):
            st.markdown("#### 🔐 Entrar")
            usuario = st.text_input("Usuário", placeholder="seu.usuario", autocomplete="username")
            senha = st.text_input("Senha", type="password", autocomplete="current-password")
            lembrar = st.checkbox(f"Manter conectado neste aparelho ({DIAS_LEMBRAR} dias)", value=True,
                                  help="Desmarque em computador compartilhado: a sessão dura "
                                       f"{HORAS_SESSAO} horas.")
            entrar = st.form_submit_button("Entrar", type="primary", use_container_width=True)
        if entrar:
            try:
                u = autenticar(usuario, senha)
                token, dias = criar_sessao(u["id"], lembrar)
                st.session_state["usuario"] = u
                st.session_state["_cookie_pendente"] = (token, dias)
                st.session_state["_boas_vindas"] = True
                st.rerun()
            except ErroLogin as e:
                st.error(str(e), icon="🚫")
        st.caption("Esqueceu a senha? Peça a um administrador para redefinir em 🗂️ Cadastros › Usuários.")
        st.caption(f"<div style='text-align:center;opacity:.7'>Versão {VERSAO} · {DATA}</div>",
                   unsafe_allow_html=True)
        aviso_capslock()
    st.stop()


def primeiro_acesso():
    st.info("**Primeiro acesso.** Crie o usuário administrador do sistema.", icon="👋")
    with st.form("primeiro"):
        nome = st.text_input("Seu nome")
        usuario = st.text_input("Usuário (para entrar)", placeholder="ex.: deyvid")
        senha = st.text_input("Senha", type="password")
        confirmar = st.text_input("Confirme a senha", type="password")
        if st.form_submit_button("Criar administrador", type="primary", use_container_width=True):
            try:
                validar_senha(senha, confirmar)
                criar(usuario, nome, senha, "admin")
                st.session_state["_aviso_login"] = "Administrador criado. Entre com seu usuário e senha."
                st.rerun()
            except ValueError as e:
                st.error(str(e))


def exigir_login(logo=None) -> dict:
    u = st.session_state.get("usuario")
    # token devolvido pelo navegador depois do F5 (ver navegador.recuperar_sessao); sai do endereço na hora
    token_url = st.query_params.get(navegador.PARAM_SESSAO)
    if token_url is not None:
        del st.query_params[navegador.PARAM_SESSAO]
    if not u and not st.session_state.get("_saiu"):
        token = st.context.cookies.get(navegador.COOKIE)
        u = usuario_da_sessao(token)
        if not u and token_url:
            token = token_url
            u = usuario_da_sessao(token)
            if not u:
                st.session_state["_apagar_cookie"] = True  # sessão vencida/encerrada: não tenta de novo
        if u:
            st.session_state["usuario"] = u
            st.session_state["_token"] = token
        elif token_url is None and not st.session_state.get("_apagar_cookie"):
            navegador.recuperar_sessao()
    if u:
        # usuário pode ter sido desativado enquanto estava logado
        with db.conectado() as con:
            atual = con.execute("SELECT * FROM usuarios WHERE id = ? AND ativo = 1", (u["id"],)).fetchone()
        if atual:
            # perfil e nome podem ter sido alterados por um administrador enquanto estava logado
            u = {**u, "perfil": atual["perfil"], "nome": atual["nome"]}
            st.session_state["usuario"] = u
            return u
        st.session_state.pop("usuario", None)
        st.session_state["_aviso_login"] = "Sua sessão foi encerrada (usuário desativado ou removido)."
    if st.session_state.pop("_apagar_cookie", False):
        navegador.apagar_cookie()
    tela_login(logo)


def acoes_pos_login():
    """Roda a cada página depois do login: grava o cookie recém-criado e aplica o tema do usuário."""
    pendente = st.session_state.pop("_cookie_pendente", None)
    if pendente:
        token, dias = pendente
        st.session_state["_token"] = token
        navegador.gravar_cookie(token, dias)
    if not st.session_state.get("_tema_aplicado"):
        st.session_state["_tema_aplicado"] = True
        tema = st.session_state["usuario"].get("tema") or "auto"
        if tema != "auto":
            navegador.aplicar_tema(tema)  # só recarrega se o navegador estiver em outro tema


def sair():
    u = st.session_state.get("usuario") or {}
    encerrar_sessao(st.session_state.get("_token") or st.context.cookies.get(navegador.COOKIE))
    db.registrar_evento("LOGOUT", "acesso", f"{u.get('nome')} saiu do sistema")
    st.session_state.clear()
    st.session_state["_aviso_login"] = "Você saiu do sistema."
    st.session_state["_apagar_cookie"] = True
    st.session_state["_saiu"] = True
    st.rerun()


def trocar_tema(tema: str):
    u = st.session_state["usuario"]
    salvar_tema(u["id"], tema)
    u["tema"] = tema
    navegador.aplicar_tema(tema)


def eh_admin() -> bool:
    return st.session_state.get("usuario", {}).get("perfil") == "admin"


def barra_lateral():
    u = st.session_state["usuario"]
    with st.sidebar:
        st.markdown(f"👤 **{u['nome']}**  \n<span style='opacity:.7;font-size:0.85rem'>"
                    f"{PERFIS.get(u['perfil'], u['perfil'])} · {u['usuario']}</span>", unsafe_allow_html=True)
        if st.button("🚪 Sair", use_container_width=True, key="sair"):
            sair()
        escuro = st.context.theme.type == "dark"
        if st.button("☀️ Modo claro" if escuro else "🌙 Modo escuro", use_container_width=True, key="tema_rapido",
                     help="Troca o tema e lembra a escolha para o seu usuário. Mais opções em ⚙️ Configurações."):
            trocar_tema("claro" if escuro else "escuro")
        st.caption(f"Versão {VERSAO} · {DATA}")


def minha_senha(u, key: str = "minha_senha"):
    with st.form(key, clear_on_submit=True):
        atual = st.text_input("Senha atual", type="password")
        nova = st.text_input("Nova senha", type="password")
        conf = st.text_input("Confirme a nova senha", type="password")
        if st.form_submit_button("Trocar senha", type="primary"):
            guardado = db.escalar("SELECT senha_hash FROM usuarios WHERE id = ?", (u["id"],))
            if not conferir(atual, guardado):
                st.error("Senha atual incorreta.")
                return
            try:
                validar_senha(nova, conf)
            except ValueError as e:
                st.error(str(e))
                return
            trocar_senha(u["id"], nova)
            encerrar_todas_sessoes(u["id"])
            token, dias = criar_sessao(u["id"], True)
            st.session_state["_cookie_pendente"] = (token, dias)  # gravado no navegador logo na próxima tela
            from . import ui
            ui.ok_e_recarregar("Senha alterada. Outros aparelhos conectados com a senha antiga foram desconectados.")
    aviso_capslock()
