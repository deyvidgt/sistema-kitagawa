"""Gestão de Abastecimento dentro do sistema RH (aba "Abastecimento").

Substitui o app.py e o pages/_nav.py do app separado: o login é o do RH e o banco continua o
mesmo de antes (Supabase em st.secrets["abastecimento"] ou ["supabase"], url/key). Nada é gravado na tabela de
usuários do abastecimento: o perfil vem do RBAC do RH e o histórico registra o login do RH.
Com KITAGAWA_DEMO=1 usa os dados de exemplo de modo_demo.py, sem tocar no Supabase.
"""
import importlib
import os

import streamlit as st

from . import db
from .theme_web import css_modulo

CHAVE_PAGINA = "_abs_pagina"

# Chave -> (rótulo, módulo em paginas/). Mesma ordem do menu do app separado.
PAGINAS = {
    "dashboard":     ("📊 Dashboard",          "pg_dashboard"),
    "frota":         ("🚛 Frota",              "pg_frota"),
    "custos":        ("💰 Custos",             "pg_custos"),
    "novo_registro": ("➕ Novo Registro",      "pg_novo_registro"),
    "registros":     ("🧾 Registros",          "pg_registros"),
    "importacao":    ("📥 Importar / Backup",  "pg_importacao"),
    "veiculos":      ("🚗 Veículos",           "pg_veiculos"),
    "condutores":    ("👷 Condutores",         "pg_condutores"),
    "historico":     ("🕘 Histórico",          "pg_historico"),
}
SO_ADMIN = {"historico"}


def _perfil_rh():
    try:
        from utils.auth_core import nivel_acesso, pode_acessar_aba
    except ImportError:
        from auth_core import nivel_acesso, pode_acessar_aba
    pode_acessar_aba("Início")  # garante o perfil RBAC em cache na sessão
    cache = st.session_state.get("_rbac_perfil_cache") or {}
    return cache.get("perfil") or nivel_acesso()


def _sem_banco():
    st.title("🔌 Banco de abastecimento não configurado")
    st.error("Faltam o endereço e a chave do Supabase do abastecimento.", icon="🚫")
    st.info("**Como resolver:** nos Secrets do sistema (Streamlit Cloud → Settings → Secrets, ou "
            "`.streamlit/secrets.toml` no computador), adicione a seção abaixo com os mesmos valores "
            "da seção `[supabase]` do app de abastecimento antigo (o nome `[supabase]` também "
            "serve):", icon="🛠️")
    st.code('[abastecimento]\nurl = "https://....supabase.co"\nkey = "..."', language="toml")


def _mostrar(chave):
    """Mostra a tela escolhida. Banco fora do ar ou erro viram mensagem, não tela de erro do Python."""
    try:
        importlib.import_module(f".paginas.{PAGINAS[chave][1]}", __package__).render()
    except Exception as e:
        texto = str(e).lower()
        if any(p in texto for p in ("connect", "timeout", "network", "getaddrinfo",
                                     "name or service", "ssl", "socket")):
            st.error("Sem conexão com o banco de abastecimento. Verifique a internet "
                     "e tente novamente.", icon=":material/cloud_off:")
        else:
            st.error("Algo deu errado ao abrir esta tela. Tente recarregar (F5); "
                     "se continuar, avise o suporte.", icon=":material/warning:")
        with st.expander("Detalhes técnicos"):
            st.exception(e)
        if st.button("Tentar novamente", icon=":material/refresh:", key="abs_tentar"):
            st.rerun()


def _ligar_rh():
    """Funcionários e CNH vêm do cadastro do RH (só leitura do RH)."""
    from . import sincronia_rh
    try:
        from utils.pessoas_rh import pessoas_rh, situacao_cnh
    except ImportError:
        from pessoas_rh import pessoas_rh, situacao_cnh
    sincronia_rh.fonte_pessoas = pessoas_rh
    sincronia_rh.fonte_cnh = situacao_cnh


def aba_abastecimento():
    demo = os.environ.get("KITAGAWA_DEMO") == "1"
    if demo:
        from . import modo_demo  # noqa: F401 — troca as funções de db pelos dados de exemplo
    elif not db.credenciais():
        _sem_banco()
        return

    _ligar_rh()
    perfil = "admin" if _perfil_rh() in ("admin", "gestor") else "operador"
    login = str(st.session_state.get("usuario_logado") or "sistema")
    st.session_state["usuario"] = {"usuario": login, "perfil": perfil}  # as telas leem daqui
    css_modulo()

    paginas = [c for c in PAGINAS if perfil == "admin" or c not in SO_ADMIN]
    if st.session_state.get(CHAVE_PAGINA) not in paginas:
        st.session_state[CHAVE_PAGINA] = "dashboard"
    # Abas sem as bolinhas do st.radio. Não é st.tabs: ele desenharia (e consultaria o Supabase de)
    # todas as telas a cada clique.
    chave = st.segmented_control("Tela", paginas, key=CHAVE_PAGINA, required=True,
                                 label_visibility="collapsed", format_func=lambda c: PAGINAS[c][0])
    st.caption(f"👤 {login} · {'Administrador' if perfil == 'admin' else 'Operador'}"
               + (" · 🧪 dados de exemplo (modo demonstração)" if demo else ""))
    _mostrar(chave)


def sobre() -> dict:
    """Versão e onde ficam os dados — para o Sobre o Sistema do RH (sem acessar o banco)."""
    from .versao import DATA_VERSAO, VERSAO
    if os.environ.get("KITAGAWA_DEMO") == "1":
        banco = "dados de exemplo (modo demonstração)"
    else:
        banco = "Supabase (nuvem, banco próprio)" if db.credenciais() else "não configurado"
    return {"modulo": "⛽ Abastecimento", "versao": VERSAO, "data": DATA_VERSAO, "banco": banco}


@st.cache_data(ttl=300, show_spinner=False)
def frota() -> list:
    """Veículos do Abastecimento (menos os Inativos): [{"placa", "modelo", "tipo"}].
    É a frota de referência do Estoque de Peças e do Transporte Rural. [] sem banco ou fora do ar."""
    if os.environ.get("KITAGAWA_DEMO") == "1":
        from . import modo_demo  # noqa: F401 — troca as funções de db pelos dados de exemplo
    elif not db.credenciais():
        return []
    try:
        df = db.get_veiculos()
    except Exception:  # Supabase fora do ar: as outras telas seguem com as listas delas
        return []
    if df.empty or "placa" not in df.columns:
        return []
    return [{"placa": str(r["placa"]).strip(), "modelo": str(r.get("modelo") or "").strip(),
             "tipo": str(r.get("tipo") or "").strip()}
            for r in df.to_dict("records")
            if str(r["placa"]).strip() and str(r.get("status") or "").strip().upper() != "INATIVO"]


@st.cache_data(ttl=300, show_spinner=False)
def _registros_periodo(data_ini: str, data_fim: str):
    """Lançamentos do período (cache de 5 min). None sem banco ou fora do ar."""
    if os.environ.get("KITAGAWA_DEMO") == "1":
        from . import modo_demo  # noqa: F401
    elif not db.credenciais():
        return None
    try:
        return db.get_registros(data_ini=data_ini, data_fim=data_fim, limit=db.LIMITE_RELATORIOS)
    except Exception:
        return None


@st.cache_data(ttl=300, show_spinner=False)
def ultimos_horimetros(dias: int = 180) -> dict:
    """{PLACA: {"horimetro": float, "data": "dd/mm/aaaa"}} — a leitura mais recente de cada veículo
    (horímetro ou km, como foi lançado). Para a Mecânica não depender de digitação."""
    from datetime import date, timedelta
    hoje = date.today()
    df = _registros_periodo(str(hoje - timedelta(days=dias)), str(hoje))
    if df is None or df.empty or "horimetro" not in df.columns:
        return {}
    df = df[df["horimetro"] > 0].sort_values(["data", "horimetro"], ascending=False)
    ult = df.drop_duplicates("placa")
    return {str(r["placa"]).strip().upper(): {"horimetro": float(r["horimetro"]),
                                              "data": r["data"].strftime("%d/%m/%Y")}
            for r in ult.to_dict("records") if str(r["placa"]).strip()}


def gastos_por_placa(data_ini: str, data_fim: str) -> dict:
    """{PLACA: {"litros": float, "valor": float}} — tudo o que foi lançado no período
    (combustível, arla, filtros etc.). Para o custo por máquina."""
    df = _registros_periodo(data_ini, data_fim)
    if df is None or df.empty:
        return {}
    g = df.assign(placa=df["placa"].astype(str).str.strip().str.upper()).groupby("placa")
    return {p: {"litros": float(x["quantidade"].sum()), "valor": float(x["valor"].sum())}
            for p, x in g if p}


def rotulo_veiculo(v: dict) -> str:
    """"PLACA — MODELO" (como o Novo lançamento mostra)."""
    return f"{v['placa']} — {v['modelo']}" if v.get("modelo") else v["placa"]


def log_importacoes():
    """Planilhas importadas (arquivo, inseridos, duplicados, erros) — mostrado na Auditoria do RH.
    None se o módulo não tem banco configurado."""
    if os.environ.get("KITAGAWA_DEMO") == "1":
        from . import modo_demo  # noqa: F401 — troca as funções de db pelos dados de exemplo
    elif not db.credenciais():
        return None
    return db.get_import_log()


def pendencias_funcionario(nome) -> list:
    """O que liga o funcionário ao Abastecimento (para o Desligamento do RH): condutor e
    abastecimentos dos últimos 30 dias. Ao ser desligado ele sai sozinho do Novo lançamento."""
    from datetime import date, timedelta
    from .sincronia_rh import chave
    if os.environ.get("KITAGAWA_DEMO") == "1":
        from . import modo_demo  # noqa: F401
    elif not db.credenciais():
        return []
    k, itens = chave(nome), []
    try:
        cond = db.get_condutores()
    except Exception:
        cond = None
    if cond is not None and not cond.empty and k in {chave(n) for n in cond["nome"]}:
        itens.append("É condutor: ao ser desligado sai sozinho da lista do Novo lançamento")
    hoje = date.today()
    df = _registros_periodo(str(hoje - timedelta(days=30)), str(hoje))
    if df is not None and not df.empty:
        dele = df[df["responsavel"].map(chave) == k]
        if not dele.empty:
            itens.append(f"{len(dele)} abastecimento(s) nos últimos 30 dias "
                         f"({dele['quantidade'].sum():,.0f} L) — confira se estão corretos".replace(",", "."))
    return itens


def gerar_backup() -> bytes | None:
    """O mesmo .zip do botão Backup (restaura em 📥 Importar / Backup). None sem banco/no demo."""
    if os.environ.get("KITAGAWA_DEMO") == "1" or not db.credenciais():
        return None
    from . import backup
    return backup.gerar_zip({nome: db.exportar_tabela(nome) for nome in db.TABELAS_BACKUP})
