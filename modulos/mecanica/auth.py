"""Login, permissões por perfil e telas de usuários."""
import base64
import functools
import os
import time

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from . import database as db
from .utils import CAMINHO_LOGO
from .telas_comum import avisar, formatar_data, mostrar_aviso
from .permissoes import DESCRICAO_PERFIS, PAGINAS_POR_PERFIL, usuario_atual

COOKIE_SESSAO = "kitagawa_sessao"


def _cookie_do_navegador():
    """Token salvo no navegador, quando o servidor recebe os cookies da página (rodando no próprio PC).

    No Streamlit Cloud o servidor não recebe cookie nenhum: aí quem lê é o `_leitor_cookie`."""
    if os.environ.get("KITAGAWA_SIMULAR_NUVEM") == "1":  # testes: comporta-se como no Streamlit Cloud
        return None
    try:
        return st.context.cookies.get(COOKIE_SESSAO)
    except Exception:
        return None


_leitor_cookie = components.declare_component(
    "leitor_cookie", path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "componentes", "leitor_cookie")
)

# Enquanto o navegador não responde, a tela de login fica escondida por este tempo (não "pisca" antes de
# entrar sozinho). Se o leitor não responder, o login aparece mesmo assim.
_CSS_ESPERANDO_COOKIE = """
<style>
@keyframes kit-espera-cookie { from { visibility: hidden; } to { visibility: hidden; } }
[data-testid="stMainBlockContainer"], .block-container { animation: kit-espera-cookie 1.5s steps(1) 1; }
</style>
"""


def _cookie_lido_pelo_navegador():
    """Token lido pelo próprio navegador: None enquanto ele ainda não respondeu, "" se não há cookie."""
    try:
        valor = _leitor_cookie(nome=COOKIE_SESSAO, key="_leitor_cookie", default=None)
    except Exception:
        return ""
    # sempre um elemento aqui (vazio depois da resposta): as telas abaixo não mudam de posição e não são recriadas
    st.markdown(_CSS_ESPERANDO_COOKIE if valor is None else "", unsafe_allow_html=True)
    return valor


def _aparelho():
    try:
        return st.context.headers.get("User-Agent", "")
    except Exception:
        return ""


def descrever_aparelho(agente):
    return db.familia_aparelho(agente)


def _script_cookie(valor, segundos):
    """Grava o cookie no navegador. SameSite=Strict: não é enviado por outros sites.
    Secure quando a página está em HTTPS: só trafega por conexão criptografada."""
    return (
        "<script>(function(){try{var p=window.parent;"
        "var seguro=p.location.protocol==='https:'?'; Secure':'';"
        f"p.document.cookie='{COOKIE_SESSAO}={valor}; Max-Age={int(segundos)}; Path=/; SameSite=Strict'+seguro;"
        "}catch(e){}})();</script>"
    )


def processar_cookies():
    """Grava ou apaga o cookie de 'manter conectado' no navegador, quando pendente.

    A gravação é repetida a cada execução até o navegador mandar o código novo: se a página for
    interrompida (F5, troca de tela) antes do script rodar, a próxima execução grava de novo."""
    definir = st.session_state.get("_cookie_definir")
    if definir and _cookie_do_navegador() == definir[0]:
        st.session_state.pop("_cookie_definir", None)  # o navegador já tem este código
    elif definir:
        token, dias = definir
        components.html(_script_cookie(token, int(dias) * 86400), height=0)
    if st.session_state.pop("_cookie_apagar", False):
        components.html(_script_cookie("", 0), height=0)


def _dias_restantes(token):
    sessoes = db.ler_df("SELECT Expira_Em FROM sessoes WHERE Token_Hash = ?", (db._hash_token(token),))
    if sessoes.empty:
        return 1
    import datetime as _dt

    try:
        expira = _dt.datetime.strptime(str(sessoes.iloc[0]["Expira_Em"]), "%Y-%m-%d %H:%M:%S")
        agora = _dt.datetime.strptime(db.agora_iso(), "%Y-%m-%d %H:%M:%S")
        return max(1, (expira - agora).days + 1)
    except ValueError:
        return 1


def iniciar_sessao(dados, lembrar=False):
    """Coloca o usuário na sessão e, se pedido, cria o token lembrado."""
    st.session_state["usuario"] = dados
    st.session_state["_ultima_atividade"] = st.session_state["_usuario_conferido_em"] = time.time()
    dias = int(db.obter_configuracoes()["lembrar_dias"])
    if lembrar and dias > 0:
        token = db.criar_sessao(dados["ID"], dias, _aparelho())
        st.session_state["_token_sessao"] = token
        st.session_state["_cookie_definir"] = (token, dias)


def sair(motivo="Logout"):
    usuario = usuario_atual()
    if usuario:
        db.registrar_log(motivo, "", usuario=usuario["Usuario"])
    token = st.session_state.get("_token_sessao") or _cookie_do_navegador()
    try:
        db.encerrar_sessao(token)
    except Exception:
        pass
    for chave in list(st.session_state.keys()):
        del st.session_state[chave]
    st.session_state["_cookie_apagar"] = True
    st.session_state["_saiu"] = True  # não reentrar sozinho com o cookie antigo desta aba


CONFERIR_USUARIO_SEGUNDOS = 30


def _conferir_usuario(usuario):
    """Relê o usuário no banco de tempos em tempos: quem foi desativado ou excluído sai do sistema, e
    mudança de perfil ou senha provisória (feitas pelo administrador) valem sem precisar entrar de novo."""
    agora = time.time()
    if agora - st.session_state.get("_usuario_conferido_em", 0) < CONFERIR_USUARIO_SEGUNDOS:
        return usuario
    atual = db.obter_usuario(usuario["ID"])
    if not atual or not int(atual.get("Ativo", 1)):
        sair("Acesso encerrado (usuário desativado ou excluído)")
        st.session_state["_aviso_login"] = "Seu acesso foi desativado pelo administrador."
        return None
    st.session_state["usuario"] = atual
    st.session_state["_usuario_conferido_em"] = agora
    return atual


def verificar_sessao():
    """Usuário logado (ou None). Entra sozinho com o cookie lembrado e encerra
    a sessão depois de muito tempo parado."""
    usuario = usuario_atual()
    if not usuario and not st.session_state.get("_saiu"):
        token = _cookie_do_navegador() or _cookie_lido_pelo_navegador()
        if token:
            dados = db.validar_sessao(token, aparelho=_aparelho())
            if dados:
                # Troca o código a cada entrada automática: um cookie copiado deixa de valer logo.
                novo = db.renovar_sessao(token, _aparelho()) or token
                if novo != token:
                    restante = _dias_restantes(novo)
                    st.session_state["_cookie_definir"] = (novo, restante)
                st.session_state["usuario"] = dados
                st.session_state["_token_sessao"] = novo
                st.session_state["_ultima_atividade"] = st.session_state["_usuario_conferido_em"] = time.time()
                db.registrar_log("Login automático", descrever_aparelho(_aparelho()), usuario=dados["Usuario"])
                usuario = dados
            else:
                st.session_state["_cookie_apagar"] = True  # cookie vencido ou inválido
    if not usuario:
        return None
    usuario = _conferir_usuario(usuario)
    if not usuario:
        return None
    limite = int(db.obter_configuracoes()["sessao_minutos"])
    agora = time.time()
    ultimo = st.session_state.get("_ultima_atividade", agora)
    if limite and agora - ultimo > limite * 60:
        sair("Sessão expirada")
        st.session_state["_aviso_login"] = f"Sua sessão expirou depois de {limite} minutos sem uso. Entre de novo."
        return None
    st.session_state["_ultima_atividade"] = agora
    return usuario


# ---------------------------------------------------------------------------
# Aviso de Caps Lock
# ---------------------------------------------------------------------------

_SCRIPT_CAPSLOCK = """
<script>
(function () {
  const pai = window.parent;
  if (!pai || pai.__kitagawaCapsLock) { return; }
  pai.__kitagawaCapsLock = true;
  const doc = pai.document;
  const TEXTO = "⚠️ Caps Lock está ATIVADO — a senha diferencia letras maiúsculas e minúsculas.";
  function atualizar(evento) {
    if (!evento || typeof evento.getModifierState !== "function") { return; }
    const ligado = evento.getModifierState("CapsLock");
    doc.querySelectorAll('input[type="password"]').forEach(function (campo) {
      const caixa = campo.closest('[data-testid="stTextInput"]') || campo.parentElement;
      if (!caixa) { return; }
      let aviso = caixa.nextElementSibling && caixa.nextElementSibling.classList.contains("kitagawa-capslock")
        ? caixa.nextElementSibling : null;
      if (!aviso) {
        aviso = doc.createElement("div");
        aviso.className = "kitagawa-capslock";
        aviso.setAttribute("role", "alert");
        aviso.textContent = TEXTO;
        aviso.style.cssText = "display:none;margin-top:6px;padding:7px 10px;border-radius:8px;" +
          "background:#fef3c7;color:#92400e;border:1px solid #f59e0b;font-size:0.9rem;font-weight:600;";
        caixa.insertAdjacentElement("afterend", aviso);
      }
      aviso.style.display = ligado ? "block" : "none";
    });
  }
  ["keydown", "keyup", "mousedown"].forEach(function (tipo) { doc.addEventListener(tipo, atualizar, true); });
})();
</script>
"""


def ativar_aviso_capslock():
    """Mostra um aviso amarelo embaixo dos campos de senha quando o Caps Lock está ligado."""
    components.html(_SCRIPT_CAPSLOCK, height=0)


# ---------------------------------------------------------------------------
# Tela de login
# ---------------------------------------------------------------------------

_CSS_LOGIN = """
<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], header[data-testid="stHeader"] { display: none; }
.block-container { max-width: 460px; padding-top: 6vh; }
</style>
"""


@functools.lru_cache(maxsize=4)
def _logo_base64(caminho, _modificado):
    with open(caminho, "rb") as arquivo:
        return base64.b64encode(arquivo.read()).decode("ascii")


_CSS_LOGO = """
<style>
.kit-logo-wrap { display: flex; justify-content: center; margin: 0 0 0.6rem 0; perspective: 600px; }
.kit-logo {
    width: 132px; height: 132px; object-fit: contain; border-radius: 26px;
    animation: kitEntrada 0.9s cubic-bezier(.2,.9,.3,1.25) both, kitFlutuar 4s ease-in-out 0.9s infinite,
               kitBrilho 4s ease-in-out 0.9s infinite;
    transition: transform .35s ease;
}
.kit-logo:hover { transform: rotate(-4deg) scale(1.06); }
@keyframes kitEntrada {
    0%   { opacity: 0; transform: translateY(-18px) scale(.55) rotate(-12deg); }
    100% { opacity: 1; transform: translateY(0) scale(1) rotate(0); }
}
@keyframes kitFlutuar {
    0%, 100% { transform: translateY(0); }
    50%      { transform: translateY(-9px); }
}
@keyframes kitBrilho {
    0%, 100% { filter: drop-shadow(0 4px 6px rgba(22,163,74,.18)); }
    50%      { filter: drop-shadow(0 10px 18px rgba(22,163,74,.45)); }
}
@media (prefers-reduced-motion: reduce) { .kit-logo { animation: none; } }
</style>
"""


def logo_animado():
    """Logo da tela de login com entrada suave, flutuação e brilho pulsante."""
    caminho = CAMINHO_LOGO
    if os.path.exists(caminho):
        dados = _logo_base64(caminho, os.path.getmtime(caminho))
        imagem = f'<img class="kit-logo" src="data:image/png;base64,{dados}" alt="Logo">'
    else:
        imagem = '<div class="kit-logo" style="font-size:96px;line-height:132px;text-align:center">📦</div>'
    st.markdown(_CSS_LOGO + f'<div class="kit-logo-wrap">{imagem}</div>', unsafe_allow_html=True)


def pagina_login():
    st.markdown(_CSS_LOGIN, unsafe_allow_html=True)
    cfg = db.obter_configuracoes()
    logo_animado()
    st.markdown(f"<h2 style='text-align:center;margin-bottom:0'>📦 Estoque de Peças</h2>"
                f"<p style='text-align:center;opacity:.75'>{cfg['nome_empresa']}</p>", unsafe_allow_html=True)

    aviso = st.session_state.pop("_aviso_login", None)
    if aviso:
        st.info(aviso)

    with st.container(border=True):
        with st.form("form_login"):
            usuario = st.text_input("👤 Usuário", key="login_usuario", placeholder="seu usuário", autocomplete="username")
            senha = st.text_input("🔑 Senha", type="password", key="login_senha", placeholder="sua senha", autocomplete="current-password")
            dias = int(cfg["lembrar_dias"])
            lembrar = st.checkbox(f"Manter conectado neste aparelho por {dias} dias", value=True, key="login_lembrar",
                                  disabled=dias <= 0, help="Não marque em computador compartilhado.")
            entrar = st.form_submit_button("Entrar", type="primary", use_container_width=True)
        ativar_aviso_capslock()

    if entrar:
        dados, erro = db.autenticar(usuario, senha)
        if dados is None:
            st.error(erro)
        else:
            st.session_state.pop("_saiu", None)
            iniciar_sessao(dados, lembrar=lembrar and int(cfg["lembrar_dias"]) > 0)
            st.rerun()

    processar_cookies()
    if db.admin_padrao_pendente():
        st.caption("🔓 **Primeiro acesso:** usuário `admin` e senha `admin`. O sistema pedirá uma senha nova logo em seguida.")
    st.caption("Esqueceu a senha? Peça ao administrador para redefinir em **Usuários**.")


def pagina_trocar_senha_obrigatoria():
    """Mostrada logo depois do login quando o usuário precisa criar uma senha nova."""
    st.markdown(_CSS_LOGIN, unsafe_allow_html=True)
    usuario = usuario_atual()
    st.markdown("<h3 style='text-align:center'>🔑 Crie sua senha</h3>", unsafe_allow_html=True)
    st.info(f"Olá, **{usuario['Nome']}**! Por segurança, troque a senha provisória antes de continuar.")
    with st.form("form_troca_obrigatoria"):
        atual = st.text_input("Senha atual (provisória)", type="password", key="troca_atual")
        nova = st.text_input(f"Nova senha (mínimo {db.TAMANHO_MINIMO_SENHA} caracteres)", type="password", key="troca_nova")
        confirmar = st.text_input("Repita a nova senha", type="password", key="troca_confirmar")
        ok = st.form_submit_button("Salvar e entrar", type="primary", use_container_width=True)
    ativar_aviso_capslock()
    if ok:
        try:
            db.alterar_propria_senha(usuario["ID"], atual, nova, confirmar, token_atual=st.session_state.get("_token_sessao"))
        except ValueError as erro:
            st.error(str(erro))
        else:
            st.session_state["usuario"] = db.obter_usuario(usuario["ID"])
            avisar("success", "Senha criada! Bem-vindo(a) ao sistema.")
            st.rerun()
    if st.button("Sair", use_container_width=True):
        sair()
        st.rerun()


# ---------------------------------------------------------------------------
# 👤 Minha conta
# ---------------------------------------------------------------------------

def pagina_minha_conta():
    mostrar_aviso()
    usuario = usuario_atual()
    st.title("👤 Minha conta")
    if not usuario:
        st.info("Entre no sistema para ver sua conta.")
        return
    dados = db.obter_usuario(usuario["ID"]) or usuario
    c1, c2, c3 = st.columns(3)
    c1.metric("Nome", dados["Nome"])
    c2.metric("Usuário", dados["Usuario"])
    c3.metric("Perfil", db.PERFIS.get(dados["Perfil"], dados["Perfil"]))
    st.caption(f"{DESCRICAO_PERFIS.get(dados['Perfil'], '')} · Último acesso: {formatar_data(dados['Ultimo_Acesso'])}")

    st.subheader("Trocar minha senha")
    with st.form("form_minha_senha", clear_on_submit=False):
        atual = st.text_input("Senha atual", type="password", key="conta_atual")
        nova = st.text_input(f"Nova senha (mínimo {db.TAMANHO_MINIMO_SENHA} caracteres)", type="password", key="conta_nova")
        confirmar = st.text_input("Repita a nova senha", type="password", key="conta_confirmar")
        ok = st.form_submit_button("💾 Trocar senha", type="primary")
    ativar_aviso_capslock()
    if ok:
        try:
            db.alterar_propria_senha(usuario["ID"], atual, nova, confirmar, token_atual=st.session_state.get("_token_sessao"))
        except ValueError as erro:
            st.error(str(erro))
        else:
            avisar("success", "Senha trocada com sucesso. Os outros aparelhos conectados foram desconectados.")
            st.rerun()

    st.subheader("Aparelhos conectados")
    sessoes = db.obter_sessoes_usuario(usuario["ID"])
    meu_token = st.session_state.get("_token_sessao")
    meu_hash = db._hash_token(meu_token) if meu_token else None
    if sessoes.empty:
        st.caption("Nenhum aparelho com 'manter conectado' ativo.")
    else:
        st.dataframe(
            pd.DataFrame({
                "Aparelho": [descrever_aparelho(a) + (" (este)" if h == meu_hash else "") for a, h in zip(sessoes["Aparelho"], sessoes["Token_Hash"])],
                "Conectado em": [formatar_data(d) for d in sessoes["Criado_Em"]],
                "Último uso": [formatar_data(d) for d in sessoes["Ultimo_Uso"]],
                "Vale até": [formatar_data(d, com_hora=False) for d in sessoes["Expira_Em"]],
            }),
            hide_index=True, use_container_width=True,
        )
        outros = int((sessoes["Token_Hash"] != meu_hash).sum())
        if st.button(f"🚪 Desconectar os outros aparelhos ({outros})", disabled=outros == 0, key="conta_desconectar"):
            db.encerrar_sessoes_usuario(usuario["ID"], exceto_token=meu_token)
            db.registrar_log("Aparelhos desconectados", f"{outros} sessão(ões)")
            avisar("success", "Os outros aparelhos foram desconectados.")
            st.rerun()


# ---------------------------------------------------------------------------
# 👥 Usuários (administrador)
# ---------------------------------------------------------------------------

def _situacao_usuario(linha):
    if not int(linha["Ativo"]):
        return "⛔ Desativado"
    if linha["Bloqueado_Ate"] and linha["Bloqueado_Ate"] > db.agora_iso():
        return "🔒 Bloqueado"
    if int(linha["Trocar_Senha"]):
        return "🔑 Senha provisória"
    return "✅ Ativo"


def pagina_usuarios():
    mostrar_aviso()
    st.title("👥 Usuários")
    st.caption("Crie um usuário para cada pessoa. Assim o histórico mostra quem fez cada lançamento.")
    aba_lista, aba_perfis, aba_log = st.tabs(["👥 Usuários", "🛡️ O que cada perfil pode fazer", "📜 Registro de acessos"])

    with aba_lista:
        if st.button("➕ Novo usuário", type="primary"):
            dialogo_novo_usuario()
        usuarios = db.obter_usuarios()
        tabela = pd.DataFrame({
            "Situação": [_situacao_usuario(l) for _, l in usuarios.iterrows()],
            "Nome": usuarios["Nome"],
            "Usuário": usuarios["Usuario"],
            "Perfil": usuarios["Perfil"].map(lambda p: db.PERFIS.get(p, p)),
            "Último acesso": [formatar_data(d) for d in usuarios["Ultimo_Acesso"]],
            "Criado em": [formatar_data(d, com_hora=False) for d in usuarios["Criado_Em"]],
        })
        evento = st.dataframe(tabela, hide_index=True, use_container_width=True, on_select="rerun",
                              selection_mode="single-row", key="usuarios_tabela")
        linhas = evento.selection.rows if evento is not None else []
        if not linhas or linhas[0] >= len(usuarios):
            st.caption("👆 Selecione um usuário para editar, trocar a senha, desbloquear ou excluir.")
        else:
            _acoes_usuario(usuarios.iloc[linhas[0]])

    with aba_perfis:
        nomes_paginas = {
            "inicio": "Início", "movimentar": "Entrada e Saída", "consultar": "Consultar", "reposicao": "Reposição",
            "historico": "Histórico", "cadastro": "Cadastrar peça", "fornecedores": "Fornecedores", "pedidos": "Pedidos de compra", "relatorios": "Relatórios",
            "os": "Ordem de Serviço", "pneus": "Pneus", "indicadores": "Indicadores", "cadastros": "Máquinas e Pessoas",
            "exportar": "Exportar", "configuracoes": "Configurações", "usuarios": "Usuários",
        }
        matriz = {}
        for perfil, rotulo in db.PERFIS.items():
            permitidas = PAGINAS_POR_PERFIL[perfil]
            matriz[rotulo] = ["✅" if permitidas is None or chave in permitidas else "—" for chave in nomes_paginas]
        st.dataframe(pd.DataFrame(matriz, index=list(nomes_paginas.values())), use_container_width=True)
        for perfil, rotulo in db.PERFIS.items():
            st.markdown(f"**{rotulo}:** {DESCRICAO_PERFIS[perfil]}")
        st.caption("Mecânico registra apenas **saídas**; entradas, ajustes, estornos e edição de peças ficam com Almoxarifado e Administrador.")

    with aba_log:
        log = db.obter_log_acessos()
        if log.empty:
            st.info("Nenhum acesso registrado ainda.")
        else:
            st.dataframe(
                pd.DataFrame({"Data": [formatar_data(d) for d in log["Data_Hora"]], "Usuário": log["Usuario"],
                              "Evento": log["Evento"], "Detalhe": log["Detalhe"]}),
                hide_index=True, use_container_width=True,
            )


def _acoes_usuario(linha):
    eu = usuario_atual() or {}
    with st.container(border=True):
        st.markdown(f"**{linha['Nome']}** · `{linha['Usuario']}` · {db.PERFIS.get(linha['Perfil'], linha['Perfil'])} · {_situacao_usuario(linha)}")
        c1, c2, c3, c4 = st.columns(4)
        if c1.button("✏️ Editar", use_container_width=True, key=f"usr_edit_{linha['ID']}"):
            dialogo_editar_usuario(linha["ID"])
        if c2.button("🔑 Nova senha", use_container_width=True, key=f"usr_senha_{linha['ID']}"):
            dialogo_redefinir_senha(linha["ID"])
        bloqueado = linha["Bloqueado_Ate"] and linha["Bloqueado_Ate"] > db.agora_iso()
        if c3.button("🔓 Desbloquear", use_container_width=True, disabled=not bloqueado, key=f"usr_desb_{linha['ID']}"):
            db.desbloquear_usuario(linha["ID"])
            avisar("success", f"Usuário {linha['Usuario']} desbloqueado.")
            st.rerun()
        with c4.popover("🗑️ Excluir", use_container_width=True, disabled=linha["ID"] == eu.get("ID")):
            st.write(f"Excluir **{linha['Usuario']}**? O histórico continua mostrando o nome nos lançamentos antigos.")
            st.caption("Dica: para só impedir o acesso, use **Editar → desativar**.")
            if st.button("Sim, excluir", type="primary", key=f"usr_del_ok_{linha['ID']}"):
                try:
                    db.excluir_usuario(linha["ID"], id_quem_exclui=eu.get("ID"))
                except ValueError as erro:
                    st.error(str(erro))
                else:
                    st.session_state.pop("usuarios_tabela", None)  # a linha marcada passaria a ser outra pessoa
                    avisar("success", f"Usuário {linha['Usuario']} excluído.")
                    st.rerun()


def _seletor_perfil(valor_inicial="mecanico"):
    perfis = list(db.PERFIS)
    perfil = st.selectbox("Perfil de acesso", perfis, index=perfis.index(valor_inicial) if valor_inicial in perfis else 0,
                          format_func=db.PERFIS.get)
    st.caption(DESCRICAO_PERFIS[perfil])
    return perfil


@st.dialog("➕ Novo usuário")
def dialogo_novo_usuario():
    with st.form("form_novo_usuario"):
        nome = st.text_input("Nome da pessoa *", placeholder="Ex.: João da Silva")
        login = st.text_input("Usuário para entrar *", placeholder="Ex.: joao.silva", help="Minúsculas, sem espaços.")
        perfil = _seletor_perfil()
        senha = st.text_input(f"Senha provisória * (mín. {db.TAMANHO_MINIMO_SENHA})", type="password")
        confirmar = st.text_input("Repita a senha *", type="password")
        trocar = st.toggle("Pedir para a pessoa criar a própria senha no primeiro acesso", value=True)
        ok = st.form_submit_button("💾 Criar usuário", type="primary", use_container_width=True)
    ativar_aviso_capslock()
    if ok:
        try:
            db.criar_usuario(login, nome, senha, perfil, trocar_senha=trocar, confirmacao=confirmar)
        except ValueError as erro:
            st.error(str(erro))
            return
        st.session_state.pop("usuarios_tabela", None)
        avisar("success", f"Usuário {login.strip().lower()} criado.")
        st.rerun()


@st.dialog("✏️ Editar usuário")
def dialogo_editar_usuario(id_usuario):
    dados = db.obter_usuario(id_usuario)
    if dados is None:
        st.error("Usuário não encontrado.")
        return
    eu = usuario_atual() or {}
    st.caption(f"Usuário: `{dados['Usuario']}` (o login não pode ser alterado)")
    with st.form("form_editar_usuario"):
        nome = st.text_input("Nome da pessoa", value=dados["Nome"])
        perfil = _seletor_perfil(dados["Perfil"])
        ativo = st.toggle("Usuário ativo (pode entrar no sistema)", value=bool(dados["Ativo"]),
                          disabled=id_usuario == eu.get("ID"))
        ok = st.form_submit_button("💾 Salvar", type="primary", use_container_width=True)
    if ok:
        try:
            db.atualizar_usuario(id_usuario, nome, perfil, ativo if id_usuario != eu.get("ID") else True)
        except ValueError as erro:
            st.error(str(erro))
            return
        if id_usuario == eu.get("ID"):
            st.session_state["usuario"] = db.obter_usuario(id_usuario)
        st.session_state.pop("usuarios_tabela", None)
        avisar("success", f"Usuário {dados['Usuario']} atualizado.")
        st.rerun()


@st.dialog("🔑 Definir nova senha")
def dialogo_redefinir_senha(id_usuario):
    dados = db.obter_usuario(id_usuario)
    if dados is None:
        st.error("Usuário não encontrado.")
        return
    st.write(f"Nova senha para **{dados['Nome']}** (`{dados['Usuario']}`).")
    with st.form("form_redefinir_senha"):
        senha = st.text_input(f"Nova senha (mín. {db.TAMANHO_MINIMO_SENHA})", type="password")
        confirmar = st.text_input("Repita a senha", type="password")
        trocar = st.toggle("Pedir para a pessoa trocar no próximo acesso", value=True)
        ok = st.form_submit_button("💾 Salvar senha", type="primary", use_container_width=True)
    ativar_aviso_capslock()
    if ok:
        try:
            db.redefinir_senha(id_usuario, senha, trocar_no_proximo_login=trocar, confirmacao=confirmar)
        except ValueError as erro:
            st.error(str(erro))
            return
        avisar("success", f"Senha de {dados['Usuario']} redefinida (e usuário desbloqueado).")
        st.rerun()
