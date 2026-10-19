"""Banco do Sistema Kitagawa: constantes, conexão (Turso ou SQLite local) e configurações.

Funciona em dois modos:
- **Turso** (nuvem): quando st.secrets['turso'] tem URL e token e a lib libsql está instalada.
- **Local** (SQLite): quando o Turso não está configurado, ou quando a variável de ambiente
  KITAGAWA_DB_LOCAL aponta para um arquivo .db (usado nos testes). Assim o sistema
  funciona até sem internet.
"""
import os
import sqlite3
import warnings

import pandas as pd
import streamlit as st

try:
    import libsql
except ImportError:
    libsql = None

from .utils import agora_brasilia


# Relativo à pasta do módulo: o app integrado roda com a pasta do RH como diretório de trabalho
CAMINHO_BANCO_LOCAL_PADRAO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados", "estoque_local.db")

# Aumente sempre que a estrutura do banco mudar: força rodar a migração de novo,
# mesmo num servidor que já estava aberto (a preparação fica em cache).
VERSAO_ESQUEMA = 11

# Marca gravada em `configuracoes` depois da primeira preparação (os exemplos não voltam mais).
CHAVE_BANCO_PREPARADO = "_banco_preparado_em"

# Tipos de movimentação de estoque
ENTRADA = "Entrada"
SAIDA = "Saída"
SAIDA_OS = "Saída O.S."
AJUSTE = "Ajuste"
ESTORNO = "Estorno"
TRANSFERENCIA = "Transferência"
TIPOS_MOVIMENTACAO = [ENTRADA, SAIDA, SAIDA_OS, AJUSTE, ESTORNO, TRANSFERENCIA]

# Almoxarifados (ex.: duas cidades). Sem nenhum cadastrado, o estoque é único como sempre foi.
ALMOX_TODOS = "Todos"
CHAVE_SESSAO_ALMOX = "almoxarifado_atual"

CATEGORIAS_PADRAO = [
    "Filtros",
    "Lubrificantes e Fluidos",
    "Facas e Corte",
    "Rolamentos",
    "Correias e Correntes",
    "Hidráulica e Mangueiras",
    "Elétrica",
    "Motor",
    "Transmissão",
    "Rodagem e Esteiras",
    "Fixação",
    "Vedação",
    "Outros",
]
UNIDADES_PADRAO = ["un", "pç", "jg", "kit", "L", "kg", "m", "cx"]

COLUNAS_ESTOQUE_EXTRAS = {
    "Categoria": "TEXT DEFAULT 'Outros'",
    "Localizacao": "TEXT DEFAULT ''",
    "Unidade": "TEXT DEFAULT 'un'",
    "Custo_Unitario": "REAL DEFAULT 0",
    "Estoque_Maximo": "INTEGER DEFAULT 0",
    "Fornecedor": "TEXT DEFAULT ''",
    "Observacoes": "TEXT DEFAULT ''",
    "Ativo": "INTEGER DEFAULT 1",
    "Criado_Em": "TEXT DEFAULT ''",
    "Atualizado_Em": "TEXT DEFAULT ''",
    "Embalagem_Compra": "TEXT DEFAULT ''",
    "Qtd_Por_Embalagem": "REAL DEFAULT 1",
}


class EstoqueInsuficiente(Exception):
    """Lançada quando uma saída deixaria o saldo negativo."""


class PecaNaoEncontrada(Exception):
    """Lançada quando o código informado não existe no cadastro."""


class EstoqueConcorrente(Exception):
    """Lançada quando o saldo mudou várias vezes seguidas enquanto se tentava gravar."""


TENTATIVAS_CONCORRENCIA = 25


def agora_iso():
    return agora_brasilia().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------------------
# Conexão
# ---------------------------------------------------------------------------

def _ler_secrets_turso():
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return "", ""  # modo demonstração: nunca o banco da nuvem
    try:
        turso = st.secrets.get("turso", {}) or {}
    except Exception:
        return "", ""
    url = str(turso.get("TURSO_DATABASE_URL", "") or "").strip()
    token = str(turso.get("TURSO_AUTH_TOKEN", "") or "").strip()
    return url, token


def configuracao_banco():
    """Retorna (modo, destino): ('local', caminho) ou ('turso', url)."""
    caminho_env = os.environ.get("KITAGAWA_DB_LOCAL", "").strip()
    if caminho_env:
        return "local", caminho_env
    url, token = _ler_secrets_turso()
    if url and token and libsql is not None:
        return "turso", url
    return "local", CAMINHO_BANCO_LOCAL_PADRAO


def modo_banco():
    return configuracao_banco()[0]


# Muda a cada conexão aberta para gravar: as leituras guardadas por ler_df na execução da tela deixam de valer.
_geracao = 0
_CHAVE_MEMO = "_mec_leituras_da_execucao"


def nova_execucao():
    """Começo de cada execução da tela: a mesma consulta pedida várias vezes nela (menu, cabeçalho, página)
    vai ao banco uma vez só. No Turso cada consulta é uma ida à rede."""
    try:
        st.session_state[_CHAVE_MEMO] = {}
    except Exception:  # fora do Streamlit
        pass


def get_db_connection():
    global _geracao
    _geracao += 1
    modo, destino = configuracao_banco()
    if modo == "turso":
        _, token = _ler_secrets_turso()
        return libsql.connect(destino, auth_token=token, _uri=True)

    pasta = os.path.dirname(destino)
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    conn = sqlite3.connect(destino, check_same_thread=False, timeout=15)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@st.cache_resource
def _conexao_compartilhada(chave_banco):
    return get_db_connection()


def get_cached_connection():
    """Conexão reaproveitada entre execuções, usada para leituras."""
    return _conexao_compartilhada(configuracao_banco())


def ler_df(query, params=()):
    try:
        memo = st.session_state.get(_CHAVE_MEMO)
    except Exception:  # fora do Streamlit / em outra thread
        memo = None
    if memo is None:
        return _ler_df(query, params)
    chave = (query, tuple(params), _geracao)
    if chave not in memo:
        memo[chave] = _ler_df(query, params)
    return memo[chave].copy()


def _ler_df(query, params=()):
    with warnings.catch_warnings():
        # O pandas avisa que só testa conexões SQLAlchemy/sqlite3; a libsql funciona normalmente.
        warnings.filterwarnings("ignore", message="pandas only supports SQLAlchemy", category=UserWarning)
        try:
            return pd.read_sql(query, get_cached_connection(), params=tuple(params))
        except Exception:
            if modo_banco() != "turso":
                raise
            # A conexão do Turso fica em cache; parada muito tempo, o stream HTTP expira
            # (ValueError da libsql). Descarta e tenta uma vez com conexão nova.
            _conexao_compartilhada.clear()
            return pd.read_sql(query, get_cached_connection(), params=tuple(params))


def validar_configuracao_banco():
    """Mantida por compatibilidade: sem Turso o sistema usa o banco local."""
    modo, destino = configuracao_banco()
    if modo == "local":
        pasta = os.path.dirname(destino)
        if pasta:
            os.makedirs(pasta, exist_ok=True)
    return modo


def executar_sql_escrita(query, params=()):
    conn = get_db_connection()
    try:
        conn.execute(query, params)
        conn.commit()
    finally:
        conn.close()


def executar_sql_escrita_many(query, params_list):
    conn = get_db_connection()
    try:
        conn.executemany(query, params_list)
        conn.commit()
    finally:
        conn.close()
