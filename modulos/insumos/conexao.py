"""Conexão com o banco: Supabase (PostgreSQL) quando configurado, senão SQLite local.

Onde o sistema procura a conexão do Supabase (a primeira que existir):
  1. variável de ambiente DATABASE_URL
  2. streamlit/.streamlit/secrets.toml  ->  [banco]  url = "postgresql://..."

O resto do sistema escreve SQL com '?' (estilo SQLite); aqui ele é traduzido para '%s' no PostgreSQL,
e os INSERTs ganham 'RETURNING id' para que .lastrowid funcione igual nos dois bancos.
"""
from __future__ import annotations

import math
import os
import re
import sqlite3
import threading
from urllib.parse import quote, unquote
from datetime import date, datetime
from pathlib import Path

PASTA = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("KITAGAWA_DB", PASTA / "kitagawa_insumos.db"))

# tabelas sem coluna id (não recebem RETURNING id)
_SEM_ID = {"produto_apelidos", "fazenda_apelidos", "funcionario_apelidos", "configuracoes"}
_RE_INSERT = re.compile(r"^\s*INSERT\s+INTO\s+(\w+)", re.IGNORECASE)


def normalizar_url(url: str | None) -> str | None:
    """Aceita senha com caracteres especiais (@ # / ? : %): codifica a senha para não quebrar a URL."""
    if not url:
        return url
    url = url.strip()
    m = re.match(r"^(postgres(?:ql)?://)([^:/@]+):(.*)@([^@]+)$", url)
    if not m:
        return url
    inicio, usuario, senha, resto = m.groups()
    return f"{inicio}{usuario}:{quote(unquote(senha), safe='')}@{resto}"


def url_postgres() -> str | None:
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return None  # modo demonstração: nunca o Supabase
    url = os.environ.get("DATABASE_URL")
    if not url:
        try:
            import streamlit as st
            banco = st.secrets.get("banco", {})
            url = banco.get("url") or st.secrets.get("DATABASE_URL")
        except Exception:
            url = None
    return normalizar_url(url)


def usa_postgres() -> bool:
    return bool(url_postgres())


def descricao_banco() -> str:
    url = url_postgres()
    if not url:
        return f"SQLite local ({DB_PATH.name})"
    host = re.search(r"@([^:/?]+)", url)
    return f"PostgreSQL / Supabase ({host.group(1) if host else 'servidor'})"


def _adaptar(v):
    """numpy/pandas -> tipos simples do Python (os drivers não entendem numpy.int64, NaN, Timestamp)."""
    if v is None:
        return None
    if hasattr(v, "item") and type(v).__module__ == "numpy":
        v = v.item()
    if isinstance(v, float) and math.isnan(v):
        return None
    if type(v).__name__ == "Timestamp":
        return v.isoformat()
    if type(v).__name__ in ("NaTType", "NAType"):
        return None
    if isinstance(v, datetime):
        return v.isoformat(timespec="seconds")
    if isinstance(v, date):
        return v.isoformat()
    return v


class Linha(dict):
    """Linha que aceita linha['coluna'] e linha[0], como o sqlite3.Row."""

    def __getitem__(self, chave):
        if isinstance(chave, int):
            return list(self.values())[chave]
        return super().__getitem__(chave)

    def keys(self):  # noqa: D401 - igual ao sqlite3.Row
        return list(super().keys())


def _fabrica_linhas(cursor):
    nomes = [c.name for c in cursor.description] if cursor.description else []
    return lambda valores: Linha(zip(nomes, valores))


class Resultado:
    """Embrulha o cursor para ter a mesma cara nos dois bancos."""

    def __init__(self, cursor, lastrowid=None):
        self._cur = cursor
        self.lastrowid = lastrowid if lastrowid is not None else getattr(cursor, "lastrowid", None)
        self.rowcount = cursor.rowcount
        self.description = cursor.description

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def __iter__(self):
        return iter(self._cur.fetchall() if self.description else [])


class Conexao:
    def __init__(self, bruta, postgres: bool):
        self.bruta = bruta
        self.pg = postgres

    def execute(self, sql: str, params=()) -> Resultado:
        params = tuple(_adaptar(p) for p in params)
        if not self.pg:
            return Resultado(self.bruta.execute(sql, params))
        sql = sql.replace("?", "%s")
        m = _RE_INSERT.match(sql)
        devolve_id = m and m.group(1).lower() not in _SEM_ID and "RETURNING" not in sql.upper()
        if devolve_id:
            sql += " RETURNING id"
        cur = self.bruta.cursor()
        cur.execute(sql, params)
        if devolve_id:
            return Resultado(cur, cur.fetchone()[0])
        return Resultado(cur)

    def executemany(self, sql: str, linhas):
        linhas = [tuple(_adaptar(p) for p in l) for l in linhas]
        if self.pg:
            with self.bruta.cursor() as cur:
                cur.executemany(sql.replace("?", "%s"), linhas)
        else:
            self.bruta.executemany(sql, linhas)

    def executescript(self, script: str):
        if self.pg:
            with self.bruta.cursor() as cur:
                cur.execute(script)
        else:
            self.bruta.executescript(script)

    def commit(self):
        self.bruta.commit()

    def rollback(self):
        self.bruta.rollback()


# ---------------------------------------------------------------- pool do PostgreSQL
_pool = None
_trava = threading.Lock()


class ErroConexao(Exception):
    """Falha ao conectar no PostgreSQL, com explicação do que corrigir (sem mostrar a senha)."""

    def __init__(self, motivo: str, dica: str, tecnico: str = ""):
        super().__init__(motivo)
        self.motivo, self.dica, self.tecnico = motivo, dica, tecnico


def _esconder_senha(texto: str) -> str:
    # vai até o ÚLTIMO @ antes do servidor, para não sobrar pedaço de senha que tenha @
    return re.sub(r"(postgres(?:ql)?://[^:/@\s]+:)\S*@([^@\s/:]+[:/])", r"\1****@\2", texto)


def _diagnosticar(url: str, erro: Exception | None) -> ErroConexao:
    msg = _esconder_senha(str(erro or ""))
    baixo = msg.lower()
    host = re.search(r"@([^:/?\s]+)", url)
    host = host.group(1) if host else ""
    usuario = re.search(r"://([^:@/]+)", url)
    usuario = usuario.group(1) if usuario else ""
    if url.count("@") > 1:
        return ErroConexao("A senha tem caracteres especiais (como @ # / ? %) que quebram a URL.",
                           "No Supabase, em Project Settings › Database › Reset database password, crie uma senha "
                           "só com letras e números e atualize a URL nos Secrets.", msg)
    if "[" in url or "your-password" in url.lower():
        return ErroConexao("A URL ainda tem o texto [YOUR-PASSWORD].",
                           "Troque [YOUR-PASSWORD] (incluindo os colchetes) pela senha do banco.", msg)
    if host.startswith("db.") and host.endswith(".supabase.co"):
        return ErroConexao("Você está usando a “Direct connection” do Supabase.",
                           "Ela só funciona por IPv6, que o Streamlit Cloud não tem. No Supabase, clique em "
                           "**Connect › Session pooler** e copie aquela URI (o endereço termina em "
                           "pooler.supabase.com).", msg)
    if "pooler.supabase.com" in host and "." not in usuario:
        return ErroConexao("No pooler, o usuário precisa ser “postgres.<id do projeto>”.",
                           "Copie a URI inteira da opção Session pooler (o usuário fica parecido com "
                           "postgres.xkolueezobzsrpywpfai).", msg)
    if "password authentication failed" in baixo:
        return ErroConexao("Senha do banco incorreta.",
                           "Confira a senha em Project Settings › Database (ou redefina com “Reset database "
                           "password”, usando só letras e números) e atualize os Secrets.", msg)
    if "tenant or user not found" in baixo or ("tenant/user" in baixo and "not found" in baixo):
        return ErroConexao(f"O projeto não existe neste servidor do Supabase ({host}).",
                           "A região da URL está errada. No Supabase, clique em **Connect › Session pooler** e copie "
                           "a URI de lá — o endereço (aws-0-REGIÃO.pooler.supabase.com) é o do seu projeto.", msg)
    if any(t in baixo for t in ("translate host name", "name or service not known", "nodename",
                                "failed to resolve host", "getaddrinfo")):
        return ErroConexao(f"Endereço do servidor não encontrado ({host}).",
                           "A URL está incompleta ou com erro de digitação. Copie de novo a URI do Session pooler. "
                           "Se a senha tiver @ # / ? %, troque por uma só com letras e números.", msg)
    if "unreachable" in baixo or "cannot assign requested address" in baixo:
        return ErroConexao("Sem rota até o servidor (provável IPv6).",
                           "Use a URI do Session pooler (Connect › Session pooler).", msg)
    if "timeout" in baixo or "timed out" in baixo:
        return ErroConexao("O servidor não respondeu a tempo.",
                           "Verifique se o projeto do Supabase não está pausado (painel › Restore project) e se "
                           "a porta é 5432 (Session pooler).", msg)
    if "invalid dsn" in baixo or "invalid connection option" in baixo or "missing" in baixo:
        return ErroConexao("A URL de conexão está mal formada.",
                           "Se a senha tiver caracteres especiais (@ # / ? %), redefina para uma só com letras e "
                           "números. Nos Secrets, a URL deve estar entre aspas.", msg)
    return ErroConexao("Não foi possível conectar no banco de dados.",
                       "Confira a URL do Session pooler e a senha nos Secrets.", msg)


def testar_conexao(url: str | None = None):
    """Abre uma conexão direta (sem pool) só para validar; levanta ErroConexao com o motivo real."""
    import psycopg

    url = normalizar_url(url) or url_postgres()
    if "[" in url or "your-password" in url.lower():
        raise _diagnosticar(url, None)
    try:
        psycopg.connect(url, connect_timeout=15, prepare_threshold=None).close()
    except Exception as e:  # noqa: BLE001 - qualquer falha vira uma explicação para o usuário
        raise _diagnosticar(url, e) from None


def _obter_pool():
    global _pool
    with _trava:
        if _pool is None:
            from psycopg_pool import ConnectionPool

            testar_conexao()  # mostra o erro real (senha, endereço...) em vez de só "PoolTimeout"

            def configurar(c):
                c.row_factory = _fabrica_linhas

            # prepare_threshold=None: compatível com o pooler do Supabase
            _pool = ConnectionPool(url_postgres(), min_size=1, max_size=4, open=True, timeout=30,
                                   kwargs={"prepare_threshold": None, "connect_timeout": 15},
                                   configure=configurar)
        return _pool


def abrir(leitura: bool = False) -> Conexao:
    """leitura=True (só consultas): no PostgreSQL usa autocommit, e assim devolver a conexão ao pool não
    precisa de um ROLLBACK — uma ida à rede a menos em cada consulta."""
    if usa_postgres():
        bruta = _obter_pool().getconn()
        if leitura:
            bruta.autocommit = True
        return Conexao(bruta, True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return Conexao(con, False)


def fechar(con: Conexao):
    if con.pg:
        try:
            con.bruta.rollback()  # garante que nada fique pendurado (sem transação aberta não vai à rede)
            if con.bruta.autocommit:
                con.bruta.autocommit = False  # a próxima pode ser uma transação de gravação
        finally:
            _obter_pool().putconn(con.bruta)
    else:
        con.bruta.close()


# ---------------------------------------------------------------- estrutura no PostgreSQL
SCHEMA_PG = """
CREATE TABLE IF NOT EXISTS locais (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE,
    descricao TEXT,
    ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS produtos (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    nome TEXT NOT NULL,
    chave TEXT NOT NULL UNIQUE,
    principio_ativo TEXT,
    classe TEXT,
    concentracao TEXT,
    unidade TEXT NOT NULL DEFAULT 'L',
    estoque_minimo DOUBLE PRECISION NOT NULL DEFAULT 0,
    observacao TEXT,
    ativo INTEGER NOT NULL DEFAULT 1,
    classe_toxicologica TEXT,
    grupo_quimico TEXT,
    modo_acao TEXT,
    dose_ha DOUBLE PRECISION,
    dose_unidade TEXT,
    carencia_dias INTEGER,
    reentrada_horas INTEGER,
    embalagem TEXT,
    conteudo_embalagem DOUBLE PRECISION
);
CREATE TABLE IF NOT EXISTS produto_apelidos (
    chave TEXT PRIMARY KEY,
    produto_id BIGINT NOT NULL REFERENCES produtos(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS fazendas (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    nome TEXT NOT NULL,
    chave TEXT NOT NULL UNIQUE,
    ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS funcionarios (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    nome TEXT NOT NULL,
    chave TEXT NOT NULL UNIQUE,
    ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS fazenda_apelidos (
    chave TEXT PRIMARY KEY,
    fazenda_id BIGINT NOT NULL REFERENCES fazendas(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS funcionario_apelidos (
    chave TEXT PRIMARY KEY,
    funcionario_id BIGINT NOT NULL REFERENCES funcionarios(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS movimentos (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    data TEXT NOT NULL,
    tipo TEXT NOT NULL,
    produto_id BIGINT NOT NULL REFERENCES produtos(id),
    local_id BIGINT REFERENCES locais(id),
    local_destino_id BIGINT REFERENCES locais(id),
    quantidade DOUBLE PRECISION NOT NULL,
    fazenda_id BIGINT REFERENCES fazendas(id),
    funcionario_id BIGINT REFERENCES funcionarios(id),
    validade TEXT,
    validade_obs TEXT,
    lote TEXT,
    nota_fiscal TEXT,
    fornecedor TEXT,
    valor_unitario DOUBLE PRECISION,
    observacao TEXT,
    afeta_estoque INTEGER NOT NULL DEFAULT 1,
    origem TEXT NOT NULL DEFAULT 'sistema',
    criado_em TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC' - INTERVAL '3 hours', 'YYYY-MM-DD HH24:MI:SS'),
    usuario TEXT,
    motivo TEXT,
    cultura TEXT,
    talhao TEXT,
    area_ha DOUBLE PRECISION,
    data_colheita TEXT,
    hora_aplicacao TEXT
);
CREATE INDEX IF NOT EXISTS ix_mov_produto ON movimentos(produto_id);
CREATE INDEX IF NOT EXISTS ix_mov_data ON movimentos(data);
CREATE INDEX IF NOT EXISTS ix_mov_local ON movimentos(local_id);
-- lavoura: chuvas por fazenda (1 leitura por dia), colheita e aplicações aéreas
CREATE TABLE IF NOT EXISTS chuvas (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    data TEXT NOT NULL,
    fazenda_id BIGINT NOT NULL REFERENCES fazendas(id),
    milimetros DOUBLE PRECISION NOT NULL,
    observacao TEXT,
    origem TEXT NOT NULL DEFAULT 'sistema',
    usuario TEXT,
    criado_em TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC' - INTERVAL '3 hours', 'YYYY-MM-DD HH24:MI:SS'),
    UNIQUE (fazenda_id, data)
);
CREATE INDEX IF NOT EXISTS ix_chuvas_data ON chuvas(data);
CREATE TABLE IF NOT EXISTS colheitas (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    data TEXT NOT NULL,
    fazenda_id BIGINT NOT NULL REFERENCES fazendas(id),
    frente TEXT,
    toneladas DOUBLE PRECISION NOT NULL,
    atr DOUBLE PRECISION,
    ar DOUBLE PRECISION,
    observacao TEXT,
    origem TEXT NOT NULL DEFAULT 'sistema',
    usuario TEXT,
    criado_em TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC' - INTERVAL '3 hours', 'YYYY-MM-DD HH24:MI:SS')
);
CREATE INDEX IF NOT EXISTS ix_colheitas_data ON colheitas(data);
CREATE TABLE IF NOT EXISTS aplicacoes_aereas (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    data TEXT NOT NULL,
    fazenda_id BIGINT NOT NULL REFERENCES fazendas(id),
    meio TEXT NOT NULL DEFAULT 'Não informado',
    finalidade TEXT,
    area_ha DOUBLE PRECISION,
    produtos TEXT,
    prestador TEXT,
    observacao TEXT,
    origem TEXT NOT NULL DEFAULT 'sistema',
    usuario TEXT,
    criado_em TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC' - INTERVAL '3 hours', 'YYYY-MM-DD HH24:MI:SS')
);
CREATE INDEX IF NOT EXISTS ix_aplicacoes_aereas_data ON aplicacoes_aereas(data);
CREATE TABLE IF NOT EXISTS usuarios (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    usuario TEXT NOT NULL UNIQUE,
    nome TEXT NOT NULL,
    senha_hash TEXT NOT NULL,
    perfil TEXT NOT NULL DEFAULT 'operador',
    ativo INTEGER NOT NULL DEFAULT 1,
    tentativas INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate TEXT,
    ultimo_acesso TEXT,
    criado_em TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC' - INTERVAL '3 hours', 'YYYY-MM-DD HH24:MI:SS')
);
CREATE TABLE IF NOT EXISTS sessoes (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    usuario_id BIGINT NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    criado_em TEXT NOT NULL,
    expira_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS configuracoes (
    chave TEXT PRIMARY KEY,
    valor TEXT
);
CREATE TABLE IF NOT EXISTS copias_seguranca (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    criado_em TEXT NOT NULL,
    usuario TEXT,
    motivo TEXT NOT NULL,
    resumo TEXT,
    dados TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auditoria (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    data_hora TEXT NOT NULL,
    usuario TEXT,
    acao TEXT NOT NULL,
    entidade TEXT NOT NULL,
    registro_id BIGINT,
    descricao TEXT,
    antes TEXT,
    depois TEXT,
    hash_anterior TEXT,
    hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_aud_data ON auditoria(data_hora);

-- registro inalterável: o banco recusa alterar, apagar ou truncar a auditoria
CREATE OR REPLACE FUNCTION auditoria_bloqueia() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'A auditoria não pode ser alterada nem apagada';
END $$;
CREATE OR REPLACE TRIGGER auditoria_bloqueia_update BEFORE UPDATE OR DELETE ON auditoria
    FOR EACH ROW EXECUTE FUNCTION auditoria_bloqueia();
CREATE OR REPLACE TRIGGER auditoria_bloqueia_truncate BEFORE TRUNCATE ON auditoria
    FOR EACH STATEMENT EXECUTE FUNCTION auditoria_bloqueia();

-- Supabase: as tabelas ficam fechadas para a API pública (anon/authenticated). O sistema conecta direto
-- no banco com o usuário dono das tabelas, que não é afetado pelo RLS.
ALTER TABLE locais ENABLE ROW LEVEL SECURITY;
ALTER TABLE produtos ENABLE ROW LEVEL SECURITY;
ALTER TABLE produto_apelidos ENABLE ROW LEVEL SECURITY;
ALTER TABLE fazendas ENABLE ROW LEVEL SECURITY;
ALTER TABLE funcionarios ENABLE ROW LEVEL SECURITY;
ALTER TABLE fazenda_apelidos ENABLE ROW LEVEL SECURITY;
ALTER TABLE funcionario_apelidos ENABLE ROW LEVEL SECURITY;
ALTER TABLE movimentos ENABLE ROW LEVEL SECURITY;
ALTER TABLE usuarios ENABLE ROW LEVEL SECURITY;
ALTER TABLE configuracoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE auditoria ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE copias_seguranca ENABLE ROW LEVEL SECURITY;
"""

TABELAS = ["locais", "produtos", "produto_apelidos", "fazendas", "funcionarios", "fazenda_apelidos",
           "funcionario_apelidos", "usuarios", "configuracoes",
           "movimentos", "auditoria"]
