"""Controle de Insumos dentro do sistema RH (aba "Insumos Agrícolas").

Substitui o app.py do app separado: o login é o do RH e o banco continua o mesmo de antes
(Supabase em st.secrets["banco"]["url"] / DATABASE_URL, ou o SQLite local do módulo). Quem entra
pelo RH é ligado ao usuário de mesmo login no banco de insumos (criado na primeira entrada), para o
"lançado por", a auditoria e o aviso diário continuarem funcionando.
"""
import secrets

import streamlit as st

from . import auth, avisos, conexao, db, importar, popup_avisos, sincronia_rh
from .paginas import (auditoria, avisos as pg_avisos, cadastros, dados, estoque,
                      historico, lavoura, movimentar, painel, relatorios, validades)

CHAVE_PAGINA = "_ins_pagina"

CSS = """
<style>
  .block-container [data-testid="stMetricValue"] { font-size: 1.6rem; }
</style>
"""


def _perfil_rh():
    try:
        from utils.auth_core import nivel_acesso, pode_acessar_aba
    except ImportError:
        from auth_core import nivel_acesso, pode_acessar_aba
    pode_acessar_aba("Início")  # garante o perfil RBAC em cache na sessão
    cache = st.session_state.get("_rbac_perfil_cache") or {}
    return cache.get("perfil") or nivel_acesso()


def _usuario_vinculado(login_rh, perfil):
    """Usuário de insumos com o mesmo login do RH (cria na primeira vez). None se estiver desativado."""
    cache = st.session_state.get("_ins_vinculo")
    if not cache or cache.get("login_rh") != login_rh:
        login = auth.normalizar_usuario(login_rh)
        with db.conectado() as con:
            linha = con.execute("SELECT * FROM usuarios WHERE usuario = ?", (login,)).fetchone()
        if not linha:
            # Senha aleatória: o acesso é sempre pelo login do RH
            auth.criar(login, str(login_rh), secrets.token_urlsafe(24), perfil)
            with db.conectado() as con:
                linha = con.execute("SELECT * FROM usuarios WHERE usuario = ?", (login,)).fetchone()
        dados = auth._dados_usuario(linha) if int(linha["ativo"]) else None
        if dados:
            db.registrar_evento("LOGIN", "acesso", f"{dados['nome']} entrou pelo sistema RH")
            st.session_state["_boas_vindas_ins"] = True
        cache = {"login_rh": login_rh, "dados": dados}
        st.session_state["_ins_vinculo"] = cache
    if not cache["dados"]:
        return None
    # O perfil vem do RH (Usuários & Permissões)
    return {**cache["dados"], "perfil": perfil}


def _erro_conexao(e):
    st.title("🔌 Sem conexão com o banco de insumos")
    st.error(f"**{e.motivo}**", icon="🚫")
    st.info(f"**Como resolver:** {e.dica}", icon="🛠️")
    st.markdown(f"URL configurada nos Secrets (senha oculta):  \n`{conexao._esconder_senha(conexao.url_postgres())}`")
    if e.tecnico:
        with st.expander("Detalhe técnico"):
            st.code(e.tecnico)
    if st.button("🔄 Tentar de novo", key="ins_tentar_conexao"):
        st.rerun()


def _ligar_rh():
    """Funcionários e NR-31 vêm do cadastro do RH (só leitura do RH)."""
    try:
        from utils.pessoas_rh import pessoas_rh, situacao_nr31
    except ImportError:
        from pessoas_rh import pessoas_rh, situacao_nr31
    sincronia_rh.fonte_pessoas = pessoas_rh
    sincronia_rh.fonte_nr31 = situacao_nr31


@st.cache_data(ttl=300, show_spinner=False)
def resumo_alertas() -> dict:
    """Contagens para o Início do RH. Só lê o banco do Insumos."""
    db.iniciar()
    r = avisos.resumo()
    return {"estoque": r["total"], "acabou": r["acabou"], "validade": r["validade"], "aplicacao": r["aplicacao"]}


def _bloco_avisos(resumo: dict, aviso_rh: bool) -> None:
    """Um só bloco retrátil no topo: estoque/validade/aplicações e o aviso de ligar ao RH.
    Abre sozinho na 1ª entrada do dia (ou pelo botão); fechado, mostra só o resumo (sem consultar o banco)."""
    n_criticos = resumo["acabou"] + resumo["critico"] + resumo["validade"] + resumo["aplicacao"]
    aberto = bool(st.session_state.get("_ins_popup_aberto"))
    if not (resumo["total"] or n_criticos or aviso_rh or aberto):
        return
    partes = []
    if resumo["total"]:
        partes.append(f"{resumo['total']} produto(s) acabando ou abaixo do mínimo")
    if resumo["validade"]:
        partes.append(f"{resumo['validade']} vencidos/vencendo")
    if resumo["aplicacao"]:
        partes.append(f"{resumo['aplicacao']} aplicação(ões) com restrição")
    titulo = "🔔 Avisos" + (" — " + " · ".join(partes) if partes else "")
    with st.expander(titulo, expanded=aberto):
        if aviso_rh:
            st.info("👥 Ligue os funcionários do Insumos ao cadastro do RH: **🗂️ Cadastros › 👷 Funcionários**.")
        if aberto:
            popup_avisos.mostrar.__wrapped__(popup_avisos.coletar())
        elif resumo["total"] or n_criticos:
            if st.button("🔔 Ver alertas importantes", key="abrir_popup"):
                st.session_state["_abrir_popup"] = True
                st.rerun()


def _entrar() -> dict | None:
    """Banco, ligação ao RH e usuário do módulo — comum ao Insumos e à Lavoura (mesmo banco).
    Devolve o usuário ou None (já mostrou o motivo na tela)."""
    try:
        db.iniciar()
    except conexao.ErroConexao as e:
        _erro_conexao(e)
        return None
    _ligar_rh()
    st.markdown(CSS, unsafe_allow_html=True)

    perfil = "admin" if _perfil_rh() in ("admin", "gestor") else "operador"
    usuario = _usuario_vinculado(st.session_state.get("usuario_logado", ""), perfil)
    if not usuario:
        st.error("🔒 Seu acesso ao Controle de Insumos está desativado. Fale com o administrador.")
        return None
    st.session_state["usuario"] = usuario  # as telas do módulo leem o usuário daqui
    try:
        sincronia_rh.sincronizar_automatico()
    except Exception as e:  # a lista de pessoas não pode impedir o uso do módulo
        st.toast(f"Não foi possível atualizar os funcionários do RH: {e}", icon="⚠️")
    return usuario


def aba_lavoura():
    """Aba "Lavoura" do RH (Operacional): chuvas, colheita, aplicações aéreas e chegadas a granel.
    Usa o banco do Insumos (as fazendas são as mesmas)."""
    usuario = _entrar()
    if usuario:
        lavoura.pagina()
        st.caption(f"👤 {usuario['nome']} · {auth.PERFIS.get(usuario['perfil'], usuario['perfil'])} · "
                   f"{conexao.descricao_banco()}")


def aba_insumos():
    usuario = _entrar()
    if not usuario:
        return
    perfil = usuario["perfil"]
    aviso_rh = perfil == "admin" and db.config(sincronia_rh.CHAVE_CONFIRMADO) != "1"

    # Primeira vez: carrega a planilha da pasta do sistema automaticamente.
    if db.banco_vazio() and importar.PLANILHA_PADRAO.exists() and not st.session_state.get("_import_auto"):
        st.session_state["_import_auto"] = True
        with st.spinner("Primeiro uso: importando a planilha 'Estoque Kitagawa 2026.xlsx'..."):
            r = importar.importar(importar.PLANILHA_PADRAO)
        st.toast(f"Planilha importada: {r['produtos']} produtos, {r['saldos']} saldos, "
                 f"{r['saidas']} saídas históricas.", icon="✅")

    resumo = avisos.resumo_cache()

    # Popup de avisos importantes: ao entrar (uma vez por dia por usuário) ou pelo botão 🔔
    abrir_popup = st.session_state.pop("_abrir_popup", False)
    if st.session_state.pop("_boas_vindas_ins", False):
        abrir_popup = abrir_popup or not popup_avisos.ja_viu_hoje(usuario["id"])
    if abrir_popup:
        dados_popup = popup_avisos.coletar()
        if popup_avisos.tem_algo(dados_popup):
            popup_avisos.marcar_visto(usuario["id"])
            st.session_state["_ins_popup_aberto"] = True
    # Quadro na própria página, não st.dialog: no Streamlit 1.40 a janela aberta sozinha ao carregar perdia o
    # fragment ("Could not find fragment with id") e os botões dela davam erro. O quadro fica aberto até
    # "Fechar" ou "Ver todos os avisos" (os botões são tratados aqui, antes de o quadro ser desenhado).
    if st.session_state.get("_ins_popup_aberto") and (
            st.session_state.get("popup_fechar") or st.session_state.get("popup_ver")):
        st.session_state["_ins_popup_aberto"] = False
        if st.session_state.get("popup_ver"):
            st.session_state["_ir_para_avisos"] = True

    n_avisos = resumo["total"] + resumo["aplicacao"] + resumo["validade"]
    paginas = {
        "painel": ("📊 Painel", painel.pagina),
        "avisos": (f"🔔 Avisos ({n_avisos})" if n_avisos else "🔔 Avisos", pg_avisos.pagina),
        "estoque": ("📦 Estoque", estoque.pagina),
        "validades": ("⏰ Validades", validades.pagina),
        "movimentar": ("🔄 Movimentar", movimentar.pagina),
        "historico": ("📜 Histórico", historico.pagina),
        "relatorios": ("📈 Relatórios", relatorios.pagina),
        "cadastros": ("🗂️ Cadastros", cadastros.pagina),
    }
    if auth.eh_admin():
        paginas["auditoria"] = ("🛡️ Auditoria", auditoria.pagina)
        paginas["dados"] = ("💾 Importar / Backup", dados.pagina)

    if st.session_state.pop("_ir_para_avisos", False):
        st.session_state[CHAVE_PAGINA] = "avisos"
    if st.session_state.get(CHAVE_PAGINA) not in paginas:
        st.session_state[CHAVE_PAGINA] = "painel"

    _bloco_avisos(resumo, aviso_rh)

    # Abas sem as bolinhas do st.radio. Não é st.tabs: ele desenharia (e consultaria o banco de)
    # todas as páginas a cada clique, e não deixa trocar de página por código (Ver todos os avisos).
    chave = st.segmented_control("Tela", list(paginas), key=CHAVE_PAGINA, required=True,
                                 label_visibility="collapsed", format_func=lambda c: paginas[c][0])
    st.caption(f"👤 {usuario['nome']} · {auth.PERFIS.get(usuario['perfil'], usuario['perfil'])} · "
               f"{conexao.descricao_banco()}")
    paginas[chave][1]()


def sobre() -> dict:
    """Versão e onde ficam os dados — para o Sobre o Sistema do RH (sem acessar o banco)."""
    from .versao import DATA, VERSAO
    try:
        banco = str(conexao.descricao_banco())
    except Exception:  # Secrets ilegíveis: o Sobre do RH não pode quebrar por isso
        banco = "não identificado"
    return {"modulo": "🌱 Insumos Agrícolas", "versao": VERSAO, "data": DATA, "banco": banco}


def gerar_backup() -> bytes:
    """O mesmo .zip do botão de backup do módulo (restaura pela tela de dados do Insumos)."""
    from .paginas import dados
    db.iniciar()
    return dados.gerar_backup()
