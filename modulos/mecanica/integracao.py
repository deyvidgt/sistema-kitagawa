"""Estoque de Peças / Oficina dentro do sistema RH (aba "Estoque de Peças").

Substitui o app.py do app separado: o login é o do RH e o banco continua o mesmo de antes
(Turso da mecânica em st.secrets["turso"], ou o SQLite local do módulo). Quem entra pelo RH é
ligado ao usuário de mesmo login no banco da mecânica (criado na primeira entrada), para o
"lançado por" e o registro de acessos continuarem funcionando.
"""
import re
import secrets
import uuid

import streamlit as st

from . import banco_pedidos, configuracoes, estoque, oficina, pedidos, revisoes
from . import database as db
from .menu import _contagem_alertas, renderizar_cabecalho
from .navegacao import CHAVE_PAGINA, PAGINAS, Pagina
from .permissoes import pode_abrir

# Perfil do RH -> perfil da mecânica (admin/gestor do RH = administrador aqui)
PERFIL_POR_PERFIL_RH = {"admin": "admin", "gestor": "admin", "almoxarifado": "almoxarife", "mecanico": "mecanico"}
PERFIL_PADRAO = "consulta"

CSS = """
<style>
.block-container .stButton > button, .block-container .stFormSubmitButton > button,
.block-container .stDownloadButton > button, .block-container .stLinkButton > a {
    min-height: 2.8rem; font-size: 0.98rem; border-radius: 10px;
}
.block-container .stButton > button p { white-space: pre-line; line-height: 1.25; }
.block-container [data-testid="stMetric"] {
    background-color: rgba(128, 128, 128, 0.07); border-radius: 12px; padding: 0.6rem 0.75rem;
}
.block-container .stTabs [role="tablist"] { overflow-x: auto; overflow-y: hidden; flex-wrap: nowrap; gap: 2px; }
.block-container .stTabs [role="tab"] { white-space: nowrap; padding: 0.55rem 0.9rem; }
</style>
"""

SECOES = [
    ("📦 Estoque", ["inicio", "movimentar", "consultar", "reposicao", "historico", "cadastro"]),
    ("📑 Gestão", ["pedidos", "fornecedores", "relatorios"]),
    ("🔧 Oficina", ["os", "pneus", "revisoes", "indicadores", "cadastros", "exportar"]),
]


@st.cache_resource
def _preparar_banco(chave_banco, versao_esquema):
    db.inicializar_banco_dados()
    return True


def _perfil_rh():
    try:
        from utils.auth_core import nivel_acesso, pode_acessar_aba
    except ImportError:
        from auth_core import nivel_acesso, pode_acessar_aba
    pode_acessar_aba("Início")  # garante o perfil RBAC em cache na sessão
    cache = st.session_state.get("_rbac_perfil_cache") or {}
    return cache.get("perfil") or nivel_acesso()


def _login_mecanica(login_rh):
    login = re.sub(r"[^a-z0-9._-]", "_", str(login_rh or "").strip().lower())[:30]
    return login.ljust(3, "_")


def _usuario_vinculado(login_rh, perfil):
    """Usuário da mecânica com o mesmo login do RH (cria na primeira vez). None se estiver desativado."""
    cache = st.session_state.get("_mec_vinculo")
    if not cache or cache.get("login_rh") != login_rh:
        login = _login_mecanica(login_rh)
        conn = db.get_db_connection()
        try:
            linha = conn.execute("SELECT ID FROM usuarios WHERE Usuario = ?", (login,)).fetchone()
            if linha:
                id_usuario = linha[0]
            else:
                # Senha aleatória: o acesso é sempre pelo login do RH
                senha_hash, salt = db._hash_senha(secrets.token_urlsafe(24))
                id_usuario = uuid.uuid4().hex
                conn.execute(
                    "INSERT INTO usuarios (ID, Usuario, Nome, Perfil, Senha_Hash, Salt, Ativo, Trocar_Senha, Criado_Em) "
                    "VALUES (?, ?, ?, ?, ?, ?, 1, 0, ?)",
                    (id_usuario, login, str(login_rh), perfil, senha_hash, salt, db.agora_iso()),
                )
                conn.commit()
        finally:
            conn.close()
        cache = {"login_rh": login_rh, "dados": db.obter_usuario(id_usuario)}
        st.session_state["_mec_vinculo"] = cache
        db.registrar_log("Login", "Entrada pelo sistema RH", usuario=login)
    dados = cache["dados"]
    if not dados or not int(dados.get("Ativo", 1)):
        return None
    # O perfil vem do RH (Usuários & Permissões); senha provisória não se aplica aqui.
    return {**dados, "Perfil": perfil, "Trocar_Senha": 0}


def _ligar_pessoas_rh():
    """As listas de pessoas (quem retirou/recebeu, mecânico da O.S.) passam a vir do cadastro do RH."""
    try:
        from utils.pessoas_rh import pessoas_rh
    except ImportError:
        from pessoas_rh import pessoas_rh
    banco_pedidos.fonte_pessoas_rh = pessoas_rh
    # As máquinas também mostram a frota do Abastecimento (banco próprio dele)
    from modulos.abastecimento.integracao import (frota, gastos_por_placa, rotulo_veiculo,
                                                   ultimos_horimetros)
    banco_pedidos.fonte_frota = lambda: [rotulo_veiculo(v) for v in frota()]
    banco_pedidos.fonte_horimetros = ultimos_horimetros
    banco_pedidos.fonte_gastos_frota = gastos_por_placa


@st.cache_data(ttl=300, show_spinner=False)
def resumo_alertas() -> dict:
    """Contagens para o Início do RH: peças em falta/a repor e revisões vencidas/perto.
    Lê o banco da mecânica (e o horímetro do Abastecimento, para as revisões)."""
    _preparar_banco(db.configuracao_banco(), db.VERSAO_ESQUEMA)
    _ligar_pessoas_rh()  # o horímetro das máquinas da frota vem do Abastecimento
    em_falta, repor = _contagem_alertas()
    vencidas, perto = revisoes.contagem()
    return {"em_falta": em_falta, "repor": repor, "revisoes_vencidas": vencidas, "revisoes_perto": perto}


def aba_estoque_pecas():
    db.nova_execucao()
    _preparar_banco(db.configuracao_banco(), db.VERSAO_ESQUEMA)
    _ligar_pessoas_rh()
    cfg = db.obter_configuracoes()
    st.markdown(CSS, unsafe_allow_html=True)

    login_rh = st.session_state.get("usuario_logado", "")
    perfil = PERFIL_POR_PERFIL_RH.get(_perfil_rh(), PERFIL_PADRAO)
    usuario = _usuario_vinculado(login_rh, perfil)
    if not usuario:
        st.error("🔒 Seu acesso ao Estoque de Peças está desativado. Fale com o administrador.")
        return
    st.session_state["usuario"] = usuario  # as telas do módulo leem o usuário daqui

    todas = {
        "inicio": Pagina("inicio", estoque.pagina_inicio, "Início", "🏠"),
        "movimentar": Pagina("movimentar", estoque.pagina_movimentar, "Entrada e Saída", "🔄"),
        "consultar": Pagina("consultar", estoque.pagina_consultar, "Consultar", "🔎"),
        "reposicao": Pagina("reposicao", estoque.pagina_reposicao, "Reposição", "🛒"),
        "historico": Pagina("historico", estoque.pagina_historico, "Histórico", "🧾"),
        "cadastro": Pagina("cadastro", estoque.pagina_cadastro, "Cadastrar Peça", "➕"),
        "fornecedores": Pagina("fornecedores", estoque.pagina_fornecedores, "Fornecedores", "🏭"),
        "pedidos": Pagina("pedidos", pedidos.pagina_pedidos, "Pedidos de Compra", "📋"),
        "relatorios": Pagina("relatorios", estoque.pagina_relatorios, "Relatórios", "📊"),
        "os": Pagina("os", oficina.pagina_ordens_servico, "Ordem de Serviço", "🔧"),
        "pneus": Pagina("pneus", oficina.pagina_pneus, "Pneus", "⚙️"),
        "revisoes": Pagina("revisoes", oficina.pagina_revisoes, "Revisões", "🗓️"),
        "indicadores": Pagina("indicadores", oficina.pagina_dashboard_manutencao, "Indicadores", "📈"),
        "cadastros": Pagina("cadastros", oficina.pagina_cadastros, "Máquinas e Pessoas", "📋"),
        "exportar": Pagina("exportar", oficina.pagina_exportar, "Exportar", "📥"),
    }
    PAGINAS.clear()
    PAGINAS.update({chave: pagina for chave, pagina in todas.items() if pode_abrir(chave)})

    secoes = [(nome, [c for c in chaves if c in PAGINAS]) for nome, chaves in SECOES]
    secoes = [(nome, chaves) for nome, chaves in secoes if chaves]

    if st.session_state.get(CHAVE_PAGINA) not in PAGINAS:
        st.session_state[CHAVE_PAGINA] = "inicio"
    pagina_atual = PAGINAS[st.session_state[CHAVE_PAGINA]]
    renderizar_cabecalho(secoes, pagina_atual, PAGINAS, cfg, configuracoes.VERSAO)
    pagina_atual.run()


def sobre() -> dict:
    """Versão e onde ficam os dados — para o Sobre o Sistema do RH (sem acessar o banco)."""
    modo, _ = db.configuracao_banco()
    return {"modulo": "🔧 Estoque de Peças", "versao": configuracoes.VERSAO, "data": "",
            "banco": "Turso (nuvem, banco próprio)" if modo == "turso" else "SQLite local (arquivo)"}


def pendencias_funcionario(nome) -> list:
    """O que o funcionário deixa em aberto no Estoque de Peças (para o Desligamento do RH)."""
    _preparar_banco(db.configuracao_banco(), db.VERSAO_ESQUEMA)
    k = banco_pedidos._chave_pessoa(nome)
    df = banco_pedidos.ler_df("SELECT ID_OS, Data_Hora, Maquina, Mecanico, Status FROM registro_manutencao "
                              "WHERE COALESCE(Status, '') NOT LIKE '%Liberado%'")
    if df.empty:
        return []
    df = df[df["Mecanico"].map(banco_pedidos._chave_pessoa) == k]
    return [f"O.S. {r.ID_OS} ({str(r.Data_Hora or '')[:10]}) — {r.Maquina}: {r.Status}" for r in df.itertuples()]


def gerar_backup() -> bytes:
    """Zip com o banco inteiro do Estoque de Peças num SQLite (para o backup diário no Drive)."""
    import io
    import os
    import tempfile
    import zipfile

    from baixar_do_turso import copiar_para_arquivo
    _preparar_banco(db.configuracao_banco(), db.VERSAO_ESQUEMA)
    buf = io.BytesIO()
    with tempfile.TemporaryDirectory() as tmp:
        caminho = os.path.join(tmp, "estoque_pecas.db")
        conn = db.get_db_connection()
        try:
            copiar_para_arquivo(conn, caminho, log=lambda *a, **k: None)
        finally:
            conn.close()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(caminho, "estoque_pecas.db")
    return buf.getvalue()
