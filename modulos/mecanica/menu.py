"""Cabeçalho do sistema: barra superior + seções em pílulas + abas das telas (sem menu lateral)."""
import base64
import functools
import os

import streamlit as st

from . import database as db
from .utils import CAMINHO_LOGO
from .configuracoes import CHAVE_ALMOX_RENOMEADO, CORES_DESTAQUE
from .navegacao import ir_para, link_pagina
from .permissoes import usuario_atual

COR_PADRAO_STREAMLIT = "#ff4b4b"

CSS_MENU = """
<style>
/* ---------- Barra superior ---------- */
.st-key-kit_barra { border-bottom: 1px solid rgba(128,128,128,.22); padding-bottom: .45rem; margin-bottom: .2rem; }
.st-key-kit_barra [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; align-items: center; gap: .6rem !important; }
.st-key-kit_barra [data-testid="stColumn"] { min-width: 0 !important; }
.kit-marca { display: flex; align-items: center; gap: .65rem; white-space: nowrap; overflow: hidden; }
.kit-marca img { width: 40px; height: 40px; object-fit: contain; border-radius: 10px; flex: 0 0 auto; }
.kit-marca .kit-nome { font-weight: 800; font-size: 1.08rem; line-height: 1.15; }
.kit-marca .kit-empresa { display: block; opacity: .65; font-size: .78rem; overflow: hidden; text-overflow: ellipsis; }
.st-key-kit_barra .stButton button {
    justify-content: center; border-radius: 999px; padding: .25rem .8rem; font-weight: 600; font-size: .86rem;
    background: __FUNDO_ALERTA__; white-space: nowrap;
}
.st-key-kit_barra [data-testid="stPopover"] button { border-radius: 999px !important; min-height: 2.3rem !important; }

/* ---------- Seções (pílulas) ---------- */
.st-key-kit_secoes { margin-top: .55rem; }
/* Seções e abas: itens lado a lado, cada um com a largura do próprio texto (sem colunas = sem sobreposição).
   No celular a linha rola para o lado. */
.st-key-kit_secoes, .st-key-kit_abas {
    display: flex !important; flex-direction: row !important; flex-wrap: nowrap !important; align-items: center;
    gap: .35rem !important; overflow-x: auto; overflow-y: hidden; scrollbar-width: none;
}
.st-key-kit_secoes::-webkit-scrollbar, .st-key-kit_abas::-webkit-scrollbar { display: none; }
.st-key-kit_secoes > div, .st-key-kit_abas > div {
    width: auto !important; flex: 0 0 auto !important; min-width: 0 !important;
}
/* O Streamlit fixa a largura dos elementos internos; aqui cada um fica do tamanho do texto */
.st-key-kit_secoes > div > div, .st-key-kit_abas > div > div,
.st-key-kit_secoes > div > div > *, .st-key-kit_abas > div > div > *,
.st-key-kit_abas [data-testid="stMarkdownContainer"] { width: auto !important; min-width: 0 !important; }
.st-key-kit_secoes button {
    border-radius: 999px !important; min-height: 2.25rem !important; padding: .15rem 1.1rem !important;
    font-weight: 600 !important; width: auto !important; white-space: nowrap;
}

/* ---------- Abas das telas ---------- */
.st-key-kit_abas { border-bottom: 1px solid rgba(128,128,128,.22); margin: .35rem 0 1.1rem 0; gap: .1rem !important; }
.st-key-kit_abas .stButton button, .kit-aba-ativa {
    display: inline-flex !important; align-items: center; gap: .4rem; box-sizing: border-box;
    height: 2.6rem; padding: 0 .85rem !important; margin: 0 !important; line-height: 1.2;
    border-radius: 8px 8px 0 0 !important; border-bottom: 3px solid transparent !important;
    white-space: nowrap; background: transparent !important; width: auto !important;
}
.st-key-kit_abas .stButton button p { margin: 0 !important; font-size: 1rem; }
.st-key-kit_abas .stButton button { border: none !important; min-height: 2.6rem !important; }
.st-key-kit_abas .stButton, .st-key-kit_abas [data-testid="stMarkdown"],
.st-key-kit_abas [data-testid="stMarkdownContainer"] { margin: 0 !important; padding: 0 !important; }
.st-key-kit_abas .stButton button:hover { background: rgba(128,128,128,.12) !important; }
.kit-aba-ativa { font-weight: 700; color: __COR__; border-bottom-color: __COR__ !important; }
.st-key-kit_abas [data-testid="stMarkdownContainer"] p, .st-key-kit_abas [data-testid="stMarkdown"] { margin: 0; }

.st-key-kit_barra [data-testid="stPopoverButton"] p, .st-key-kit_barra label p { white-space: nowrap; }

@media (max-width: 640px) {
    /* Celular: 2 linhas fixas -> [marca | usuário] e [alertas] */
    .st-key-kit_barra [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: .45rem .5rem !important; }
    .st-key-kit_barra [data-testid="stColumn"] { width: auto !important; min-width: 0 !important; }
    .st-key-kit_barra [data-testid="stColumn"]:nth-child(1) { order: 1; flex: 0 0 calc(100% - 10rem) !important; }
    .st-key-kit_barra [data-testid="stColumn"]:nth-child(4) { order: 2; flex: 0 0 9.5rem !important; }
    .st-key-kit_barra [data-testid="stColumn"]:nth-child(2) { order: 3; flex: 0 0 100% !important; }
    .st-key-kit_barra [data-testid="stColumn"]:nth-child(3) { order: 5; flex: 0 0 100% !important; }
    .st-key-kit_barra [data-testid="stPopoverButton"] { width: 100% !important; overflow: hidden; }
    .st-key-kit_barra [data-testid="stPopoverButton"] p { overflow: hidden; text-overflow: ellipsis; }
    .kit-marca .kit-empresa { display: none; }
    .kit-marca .kit-nome { font-size: .98rem; }
    .st-key-kit_barra .stButton button { padding: .2rem .55rem; font-size: .8rem; }
}
</style>
"""


def cor_destaque(cfg):
    if cfg.get("tema") not in ("claro", "escuro"):
        return COR_PADRAO_STREAMLIT
    claro, escuro = CORES_DESTAQUE.get(cfg.get("cor_destaque"), CORES_DESTAQUE["Verde Kitagawa"])
    return escuro if cfg["tema"] == "escuro" else claro


@functools.lru_cache(maxsize=4)
def _logo_base64(caminho, _modificado):
    with open(caminho, "rb") as arquivo:
        return base64.b64encode(arquivo.read()).decode("ascii")


def _marca_html(cfg):
    if os.path.exists(CAMINHO_LOGO):
        logo = f'<img src="data:image/png;base64,{_logo_base64(CAMINHO_LOGO, os.path.getmtime(CAMINHO_LOGO))}" alt="">'
    else:
        logo = '<span style="font-size:1.8rem">📦</span>'
    return (
        f'<div class="kit-marca">{logo}<div><span class="kit-nome">Estoque de Peças</span>'
        f'<span class="kit-empresa">{cfg["nome_empresa"]}</span></div></div>'
    )


def _contagem_alertas():
    try:
        pecas = db.obter_pecas()
    except Exception:
        return 0, 0
    em_falta = int((pecas["Quantidade_Atual"] <= 0).sum())
    repor = int(((pecas["Quantidade_Atual"] > 0) & (pecas["Quantidade_Atual"] <= pecas["Quantidade_Minima"])).sum())
    return em_falta, repor


def _alerta(paginas):
    em_falta, repor = _contagem_alertas()
    if em_falta or repor:
        partes = ([f"🔴 {em_falta} em falta"] if em_falta else []) + ([f"🟡 {repor} repor"] if repor else [])
        rotulo, fundo = " · ".join(partes), "rgba(220,38,38,.12)" if em_falta else "rgba(217,119,6,.14)"
    else:
        rotulo, fundo = "✅ Estoque em dia", "rgba(22,163,74,.13)"
    if "reposicao" in paginas:
        link_pagina(paginas["reposicao"], label=rotulo, icon="🛒", use_container_width=True, help="Abrir a lista de compras")
    else:
        st.markdown(f"<div style='text-align:center;font-weight:600;font-size:.86rem'>{rotulo}</div>", unsafe_allow_html=True)
    return fundo


def rotulo_almoxarifado(nome):
    return "📍 Todos os almoxarifados" if nome == db.ALMOX_TODOS else f"📍 {nome}"


def seletor_almoxarifado():
    """Escolhe qual almoxarifado as telas mostram e onde os lançamentos acontecem."""
    locais = db.obter_almoxarifados()
    if not locais:
        st.session_state.pop(db.CHAVE_SESSAO_ALMOX, None)
        return
    opcoes = [db.ALMOX_TODOS] + locais
    renomeado = st.session_state.pop(CHAVE_ALMOX_RENOMEADO, None)
    if renomeado and st.session_state.get(db.CHAVE_SESSAO_ALMOX) == renomeado[0]:
        st.session_state[db.CHAVE_SESSAO_ALMOX] = renomeado[1]
    if st.session_state.get(db.CHAVE_SESSAO_ALMOX) not in opcoes:
        st.session_state[db.CHAVE_SESSAO_ALMOX] = db.ALMOX_TODOS
    st.selectbox(
        "Almoxarifado", opcoes, key=db.CHAVE_SESSAO_ALMOX, format_func=rotulo_almoxarifado, label_visibility="collapsed",
        help="Escolha a cidade/almoxarifado para ver o saldo de lá e lançar nele. 'Todos' soma tudo.",
    )


def renderizar_cabecalho(secoes, pagina_atual, paginas, cfg, versao):
    """`secoes`: lista de (nome, [chaves]) já filtrada pelo perfil; `paginas`: chave -> st.Page."""
    usuario = usuario_atual() or {}

    secao_atual = secoes[0][0] if secoes else None
    for nome, chaves in secoes:
        if any(paginas[c].url_path == pagina_atual.url_path for c in chaves):
            secao_atual = nome
            break

    # ---------- Barra superior: marca · alertas · modo escuro · usuário ----------
    with st.container(key="kit_barra"):
        tem_almox = bool(db.obter_almoxarifados())
        larguras = [3.0, 2.2, 2.0, 1.6] if tem_almox else [3.2, 2.4, 0.01, 1.7]
        c_marca, c_alerta, c_almox, c_usuario = st.columns(larguras, vertical_alignment="center")
        c_marca.markdown(_marca_html(cfg), unsafe_allow_html=True)
        with c_almox:
            seletor_almoxarifado()
        with c_alerta:
            fundo_alerta = _alerta(paginas)
        primeiro_nome = (usuario.get("Nome") or "").split(" ")[0] or "Conta"
        with c_usuario.popover(f"👤 {primeiro_nome}", use_container_width=True):
            st.markdown(f"**{usuario.get('Nome', '')}**  \n`{usuario.get('Usuario', '')}` · {db.PERFIS.get(usuario.get('Perfil'), '')}")
            modo, _ = db.configuracao_banco()
            st.caption(("☁️ Banco na nuvem (Turso)" if modo == "turso" else "💾 Banco local") + f" · versão {versao}")
            st.caption("Usuários e senhas: no sistema RH (Usuários & Permissões).")
            if "configuracoes" in paginas:
                link_pagina(paginas["configuracoes"], label="Configurações", icon="⚙️")

    cor = cor_destaque(cfg)
    st.markdown(CSS_MENU.replace("__COR__", cor).replace("__FUNDO_ALERTA__", fundo_alerta), unsafe_allow_html=True)

    # ---------- Seções ----------
    with st.container(key="kit_secoes"):
        for nome, chaves in secoes:
            if st.button(nome, key=f"menu_secao_{nome}", type="primary" if nome == secao_atual else "secondary"):
                if nome != secao_atual:
                    ir_para(chaves[0])

    # ---------- Abas das telas da seção ----------
    chaves_atuais = next((c for n, c in secoes if n == secao_atual), [])
    with st.container(key="kit_abas"):
        for chave in chaves_atuais:
            pagina = paginas[chave]
            if pagina.url_path == pagina_atual.url_path:
                st.markdown(f'<div class="kit-aba-ativa">{pagina.icon} {pagina.title}</div>', unsafe_allow_html=True)
            else:
                link_pagina(pagina)
