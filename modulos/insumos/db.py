"""Banco de dados SQLite do sistema de insumos.

O saldo de estoque NÃO é guardado: é sempre a soma das movimentações que afetam o estoque.
Cada tipo de movimentação mexe no saldo assim:

    ENTRADA, DEVOLUCAO, INVENTARIO  ->  + quantidade no local
    SAIDA                           ->  - quantidade no local
    TRANSFERENCIA                   ->  - no local de origem, + no local de destino
    AJUSTE                          ->  quantidade com sinal (+ sobra / - perda)

Saídas importadas do histórico da planilha entram com afeta_estoque = 0: servem para
relatórios de consumo, mas não alteram o saldo (o saldo inicial já veio contado da planilha).
"""
from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
import zlib
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import pandas as pd

from . import conexao
from .conexao import DB_PATH, PASTA  # noqa: F401  (usados por outras telas)
from .utils import chave, limpar_nome

TIPOS = {
    "ENTRADA": "Entrada (compra/recebimento)",
    "SAIDA": "Saída para fazenda",
    "TRANSFERENCIA": "Transferência entre locais",
    "DEVOLUCAO": "Devolução de fazenda",
    "AJUSTE": "Ajuste de inventário",
    "INVENTARIO": "Saldo inicial (inventário)",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS locais (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE,
    descricao TEXT,
    ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS produtos (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL,
    chave TEXT NOT NULL UNIQUE,
    principio_ativo TEXT,
    classe TEXT,
    concentracao TEXT,
    unidade TEXT NOT NULL DEFAULT 'L',
    estoque_minimo REAL NOT NULL DEFAULT 0,
    observacao TEXT,
    ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS produto_apelidos (
    chave TEXT PRIMARY KEY,
    produto_id INTEGER NOT NULL REFERENCES produtos(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS fazendas (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL,
    chave TEXT NOT NULL UNIQUE,
    ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS funcionarios (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL,
    chave TEXT NOT NULL UNIQUE,
    ativo INTEGER NOT NULL DEFAULT 1
);
-- nomes antigos (de cadastros mesclados) reconhecidos na importação
CREATE TABLE IF NOT EXISTS fazenda_apelidos (
    chave TEXT PRIMARY KEY,
    fazenda_id INTEGER NOT NULL REFERENCES fazendas(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS funcionario_apelidos (
    chave TEXT PRIMARY KEY,
    funcionario_id INTEGER NOT NULL REFERENCES funcionarios(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS movimentos (
    id INTEGER PRIMARY KEY,
    data TEXT NOT NULL,
    tipo TEXT NOT NULL,
    produto_id INTEGER NOT NULL REFERENCES produtos(id),
    local_id INTEGER REFERENCES locais(id),
    local_destino_id INTEGER REFERENCES locais(id),
    quantidade REAL NOT NULL,
    fazenda_id INTEGER REFERENCES fazendas(id),
    funcionario_id INTEGER REFERENCES funcionarios(id),
    validade TEXT,
    validade_obs TEXT,
    lote TEXT,
    nota_fiscal TEXT,
    fornecedor TEXT,
    valor_unitario REAL,
    observacao TEXT,
    afeta_estoque INTEGER NOT NULL DEFAULT 1,
    origem TEXT NOT NULL DEFAULT 'sistema',
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS ix_mov_produto ON movimentos(produto_id);
CREATE INDEX IF NOT EXISTS ix_mov_data ON movimentos(data);
CREATE INDEX IF NOT EXISTS ix_mov_local ON movimentos(local_id);
-- lavoura: chuvas por fazenda (1 leitura por dia), colheita e aplicações aéreas
CREATE TABLE IF NOT EXISTS chuvas (
    id INTEGER PRIMARY KEY,
    data TEXT NOT NULL,
    fazenda_id INTEGER NOT NULL REFERENCES fazendas(id),
    milimetros REAL NOT NULL,
    observacao TEXT,
    origem TEXT NOT NULL DEFAULT 'sistema',
    usuario TEXT,
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (fazenda_id, data)
);
CREATE INDEX IF NOT EXISTS ix_chuvas_data ON chuvas(data);
CREATE TABLE IF NOT EXISTS colheitas (
    id INTEGER PRIMARY KEY,
    data TEXT NOT NULL,
    fazenda_id INTEGER NOT NULL REFERENCES fazendas(id),
    frente TEXT,
    toneladas REAL NOT NULL,
    atr REAL,
    ar REAL,
    observacao TEXT,
    origem TEXT NOT NULL DEFAULT 'sistema',
    usuario TEXT,
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS ix_colheitas_data ON colheitas(data);
CREATE TABLE IF NOT EXISTS aplicacoes_aereas (
    id INTEGER PRIMARY KEY,
    data TEXT NOT NULL,
    fazenda_id INTEGER NOT NULL REFERENCES fazendas(id),
    meio TEXT NOT NULL DEFAULT 'Não informado',
    finalidade TEXT,
    area_ha REAL,
    produtos TEXT,
    prestador TEXT,
    observacao TEXT,
    origem TEXT NOT NULL DEFAULT 'sistema',
    usuario TEXT,
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS ix_aplicacoes_aereas_data ON aplicacoes_aereas(data);
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY,
    usuario TEXT NOT NULL UNIQUE,
    nome TEXT NOT NULL,
    senha_hash TEXT NOT NULL,
    perfil TEXT NOT NULL DEFAULT 'operador',
    ativo INTEGER NOT NULL DEFAULT 1,
    tentativas INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate TEXT,
    ultimo_acesso TEXT,
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS sessoes (
    id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    criado_em TEXT NOT NULL,
    expira_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS configuracoes (
    chave TEXT PRIMARY KEY,
    valor TEXT
);
-- cópias automáticas guardadas antes de operações que apagam dados (substituir tudo, restaurar backup)
CREATE TABLE IF NOT EXISTS copias_seguranca (
    id INTEGER PRIMARY KEY,
    criado_em TEXT NOT NULL,
    usuario TEXT,
    motivo TEXT NOT NULL,
    resumo TEXT,
    dados TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auditoria (
    id INTEGER PRIMARY KEY,
    data_hora TEXT NOT NULL,
    usuario TEXT,
    acao TEXT NOT NULL,
    entidade TEXT NOT NULL,
    registro_id INTEGER,
    descricao TEXT,
    antes TEXT,
    depois TEXT,
    hash_anterior TEXT,
    hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_aud_data ON auditoria(data_hora);
-- registro inalterável: o banco recusa qualquer alteração ou exclusão na auditoria
CREATE TRIGGER IF NOT EXISTS auditoria_bloqueia_update BEFORE UPDATE ON auditoria
BEGIN SELECT RAISE(ABORT, 'A auditoria não pode ser alterada'); END;
CREATE TRIGGER IF NOT EXISTS auditoria_bloqueia_delete BEFORE DELETE ON auditoria
BEGIN SELECT RAISE(ABORT, 'A auditoria não pode ser apagada'); END;
"""

# Colunas acrescentadas depois da primeira versão (bancos antigos ganham com ALTER TABLE).
COLUNAS_NOVAS = {
    "produtos": {
        "classe_toxicologica": "TEXT", "grupo_quimico": "TEXT", "modo_acao": "TEXT",
        "dose_ha": "REAL", "dose_unidade": "TEXT", "carencia_dias": "INTEGER", "reentrada_horas": "INTEGER",
        "embalagem": "TEXT", "conteudo_embalagem": "REAL",
        "bula_url": "TEXT", "bula_origem": "TEXT",  # bulas.py: link da bula (sugerido pela internet ou confirmado)
    },
    "usuarios": {"tema": "TEXT"},
    "movimentos": {
        "usuario": "TEXT", "motivo": "TEXT", "cultura": "TEXT", "talhao": "TEXT", "area_ha": "REAL",
        "data_colheita": "TEXT", "hora_aplicacao": "TEXT",
    },
}

CAMPOS_PRODUTO = ["nome", "principio_ativo", "classe", "concentracao", "unidade", "estoque_minimo", "observacao",
                  "ativo", "classe_toxicologica", "grupo_quimico", "modo_acao", "dose_ha", "dose_unidade",
                  "carencia_dias", "reentrada_horas", "embalagem", "conteudo_embalagem"]

CONFIG_PADRAO = {
    "dias_consumo": "90",      # janela usada para calcular o consumo médio
    "dias_alerta": "30",       # avisa quando o estoque cobre menos que isso
    "minimo_percentual": "5",  # mínimo automático: % do total que chegou (inventário + entradas)
    "critico_percentual": "50",  # crítico: saldo abaixo deste % do estoque mínimo
    "foliar_intervalo": "60",  # dias entre uma aplicação de foliar e a próxima
    "foliar_aviso": "15",      # "vence em breve" quando faltam até estes dias
}

# Efeito de cada movimentação no saldo de um local (uma linha por local afetado).
SQL_EFEITOS = """
SELECT produto_id, local_id,
       CASE tipo WHEN 'SAIDA' THEN -quantidade
                 WHEN 'TRANSFERENCIA' THEN -quantidade
                 ELSE quantidade END AS delta
  FROM movimentos WHERE afeta_estoque = 1 AND local_id IS NOT NULL
UNION ALL
SELECT produto_id, local_destino_id, quantidade
  FROM movimentos WHERE afeta_estoque = 1 AND tipo = 'TRANSFERENCIA' AND local_destino_id IS NOT NULL
"""


@contextmanager
def conectado():
    """Conexão para leitura (devolvida ao pool / fechada no fim)."""
    con = conexao.abrir(leitura=True)
    try:
        yield con
    finally:
        conexao.fechar(con)


# Cada gravação (transacao) muda a geração: as leituras guardadas por _lembrar deixam de valer na hora.
# O prazo cobre o que outro computador gravou no mesmo banco.
_geracao = 0
_guardado: dict = {}
_PRAZO_LEITURA = 60


def geracao() -> int:
    return _geracao


def _lembrar(nome: str, ler):
    """Leitura pequena e muito repetida (listas de cadastro, configurações): no banco remoto cada consulta
    é uma ida à rede, e as telas pedem as mesmas listas várias vezes a cada clique."""
    chave_ = (conexao.url_postgres() or str(DB_PATH), nome)
    agora = time.monotonic()
    g = _guardado.get(chave_)
    if g is None or g[0] != _geracao or agora - g[1] > _PRAZO_LEITURA:
        g = (_geracao, agora, ler())
        _guardado[chave_] = g
    valor = g[2]
    return valor.copy() if isinstance(valor, pd.DataFrame) else valor


@contextmanager
def transacao():
    global _geracao
    con = conexao.abrir()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        _geracao += 1
        conexao.fechar(con)


# tabela de cadastro -> (tabela de apelidos, coluna)
APELIDOS = {"produtos": ("produto_apelidos", "produto_id"), "fazendas": ("fazenda_apelidos", "fazenda_id"),
            "funcionarios": ("funcionario_apelidos", "funcionario_id")}

_iniciado = set()
_trava_inicio = threading.Lock()

# Aumente quando mudar a estrutura (SCHEMA / SCHEMA_PG / COLUNAS_NOVAS): só então o PostgreSQL é alterado.
VERSAO_ESTRUTURA = "9"
_TRAVA_PG = 728_001  # número da trava (pg_advisory_xact_lock) que enfileira quem for atualizar a estrutura


def _versao_estrutura_pg() -> str | None:
    try:
        return escalar("SELECT valor FROM configuracoes WHERE chave = 'versao_estrutura'")
    except Exception:  # tabela ainda não existe
        return None


def _criar_estrutura(con):
    if con.pg:
        # vários acessos abrindo ao mesmo tempo (Streamlit Cloud + computador) esperam a vez aqui,
        # em vez de travarem um ao outro (DeadlockDetected)
        con.execute("SELECT pg_advisory_xact_lock(?)", (_TRAVA_PG,))
        if con.execute("SELECT to_regclass('public.configuracoes') IS NOT NULL AS existe").fetchone()[0]:
            atual = con.execute("SELECT valor FROM configuracoes WHERE chave = 'versao_estrutura'").fetchone()
            if atual and atual[0] == VERSAO_ESTRUTURA:
                return  # outro acesso acabou de atualizar
        con.executescript(conexao.SCHEMA_PG)
        for tabela, novas in COLUNAS_NOVAS.items():
            for coluna, tipo in novas.items():
                tipo_pg = {"REAL": "DOUBLE PRECISION"}.get(tipo, tipo)
                con.execute(f"ALTER TABLE {tabela} ADD COLUMN IF NOT EXISTS {coluna} {tipo_pg}")
    else:
        con.executescript(SCHEMA)
        for tabela, novas in COLUNAS_NOVAS.items():
            existentes = {r["name"] for r in con.execute(f"PRAGMA table_info({tabela})")}
            for coluna, tipo in novas.items():
                if coluna not in existentes:
                    con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
    # EPIs não fazem parte do controle de insumos
    con.execute("""DELETE FROM produto_apelidos WHERE produto_id IN
                   (SELECT id FROM produtos WHERE classe = 'EPI'
                     AND id NOT IN (SELECT produto_id FROM movimentos))""")
    con.execute("DELETE FROM produtos WHERE classe = 'EPI' AND id NOT IN (SELECT produto_id FROM movimentos)")
    _apelidos_de_mesclagens_antigas(con)
    con.execute("INSERT INTO configuracoes (chave, valor) VALUES ('versao_estrutura', ?) "
                "ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor", (VERSAO_ESTRUTURA,))


def _apelidos_de_mesclagens_antigas(con):
    """Fazendas/funcionários mesclados antes de existirem apelidos: o nome removido vira apelido do que ficou."""
    for entidade, tabela in (("fazenda", "fazendas"), ("funcionário", "funcionarios")):
        linhas = con.execute("SELECT antes, depois FROM auditoria WHERE acao = 'MESCLAR' AND entidade = ? ORDER BY id",
                             (entidade,)).fetchall()
        for r in linhas:
            try:
                nome, manter = json.loads(r["antes"])["nome"], int(json.loads(r["depois"])["id"])
            except (TypeError, ValueError, KeyError):
                continue
            _gravar_apelido(con, tabela, chave(nome), manter)
    _apelidos_de_renomeacoes_antigas(con)


def _apelidos_de_renomeacoes_antigas(con):
    """Cadastros renomeados antes da 1.10.1 (quando o nome antigo se perdia): recupera o nome antigo pela
    auditoria. Se o cadastro foi mesclado depois, o apelido vai para o que ficou."""
    for entidade, tabela in (("produto", "produtos"), ("fazenda", "fazendas"), ("funcionário", "funcionarios")):
        juntado_em = {}  # id removido na mesclagem -> id que ficou
        for r in con.execute("SELECT antes, registro_id FROM auditoria WHERE acao = 'MESCLAR' AND entidade = ? "
                             "ORDER BY id", (entidade,)).fetchall():
            try:
                juntado_em[int(json.loads(r["antes"])["id"])] = int(r["registro_id"])
            except (TypeError, ValueError, KeyError):
                continue
        for r in con.execute("SELECT antes, depois, registro_id FROM auditoria WHERE acao = 'ALTERAR' "
                             "AND entidade = ? ORDER BY id", (entidade,)).fetchall():
            try:
                antigo, novo = json.loads(r["antes"])["nome"], json.loads(r["depois"])["nome"]
                rid = int(r["registro_id"])
            except (TypeError, ValueError, KeyError):
                continue  # alteração que não mexeu no nome
            if chave(antigo) == chave(novo):
                continue
            apelidos, _ = APELIDOS[tabela]
            if con.execute(f"SELECT 1 FROM {apelidos} WHERE chave = ?", (chave(antigo),)).fetchone():
                continue  # o nome já é apelido de algum cadastro: não troca o dono
            vistos = set()
            while rid in juntado_em and rid not in vistos:  # segue a cadeia de mesclagens
                vistos.add(rid)
                rid = juntado_em[rid]
            _gravar_apelido(con, tabela, chave(antigo), rid)


def _gravar_apelido(con, tabela: str, k: str, registro_id: int):
    """Liga o nome (chave) ao cadastro. Ignora se o cadastro não existe ou se o nome é de outro cadastro."""
    if not k:
        return
    if not con.execute(f"SELECT 1 FROM {tabela} WHERE id = ?", (registro_id,)).fetchone():
        return
    if con.execute(f"SELECT 1 FROM {tabela} WHERE chave = ?", (k,)).fetchone():
        return  # existe um cadastro com esse nome: ele tem prioridade
    apelidos, coluna = APELIDOS[tabela]
    con.execute(f"INSERT INTO {apelidos} (chave, {coluna}) VALUES (?, ?) "
                f"ON CONFLICT (chave) DO UPDATE SET {coluna} = excluded.{coluna}", (k, registro_id))


def iniciar():
    """Cria/atualiza as tabelas — uma vez por processo, e no PostgreSQL só quando a versão mudou."""
    alvo = conexao.url_postgres() or str(DB_PATH)
    with _trava_inicio:
        if alvo in _iniciado and (conexao.usa_postgres() or DB_PATH.exists()):
            return
        if conexao.usa_postgres() and _versao_estrutura_pg() == VERSAO_ESTRUTURA:
            _iniciado.add(alvo)
            return
        for tentativa in range(3):
            try:
                with transacao() as con:
                    _criar_estrutura(con)
                break
            except Exception as e:  # noqa: BLE001
                if "deadlock" not in type(e).__name__.lower() or tentativa == 2:
                    raise
                time.sleep(1 + tentativa)
        _iniciado.add(alvo)


def config(chave_: str) -> str:
    # todas de uma vez: as telas leem várias configurações a cada clique
    valores = _lembrar("configuracoes", lambda: dict(
        consulta("SELECT chave, valor FROM configuracoes").itertuples(index=False, name=None)))
    valor = valores.get(chave_)
    return valor if valor is not None else CONFIG_PADRAO.get(chave_)


def salvar_config(chave_: str, valor):
    with transacao() as con:
        antes = con.execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave_,)).fetchone()
        antes = antes[0] if antes else CONFIG_PADRAO.get(chave_)
        con.execute("INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
                    "ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor", (chave_, str(valor)))
        if str(antes) != str(valor):
            auditar(con, "ALTERAR", "configuração", None, f"{chave_}: {antes} → {valor}",
                    {chave_: antes}, {chave_: str(valor)})


def _usuario_sessao() -> str | None:
    """Nome de quem está logado (para registrar quem fez o lançamento)."""
    try:
        import streamlit as st
        u = st.session_state.get("usuario") or {}
        return u.get("nome")
    except Exception:
        return None


# ---------------------------------------------------------------- auditoria

def _hash_auditoria(anterior: str, campos: tuple) -> str:
    texto = (anterior or "") + "|" + json.dumps(campos, ensure_ascii=False, default=str)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _json(dados) -> str | None:
    if dados is None:
        return None
    if not isinstance(dados, dict):
        dados = dict(dados)
    dados = {k: conexao._adaptar(v) for k, v in dados.items()}
    return json.dumps(dados, ensure_ascii=False, default=str)


def auditar(con, acao: str, entidade: str, registro_id=None, descricao: str | None = None,
            antes=None, depois=None, usuario: str | None = None):
    """Grava uma linha na auditoria, encadeada à anterior por hash (qualquer adulteração quebra a corrente)."""
    auditar_varios(con, [(acao, entidade, registro_id, descricao, antes, depois)], usuario)


def auditar_varios(con, itens: list[tuple], usuario: str | None = None):
    """Várias linhas de auditoria de uma vez: (acao, entidade, registro_id, descricao, antes, depois).
    Mesma corrente de hashes de auditar(), mas com 3 idas ao banco no total em vez de 3 por linha."""
    if not itens:
        return
    if con.pg:  # enfileira quem grava na auditoria ao mesmo tempo (senão a corrente de hashes se bifurca)
        con.execute("SELECT pg_advisory_xact_lock(?)", (_TRAVA_PG + 1,))
    anterior = con.execute("SELECT hash FROM auditoria ORDER BY id DESC LIMIT 1").fetchone()
    anterior = anterior[0] if anterior else ""
    quando = datetime.now().isoformat(timespec="seconds")
    quem = usuario or _usuario_sessao() or "sistema"
    linhas = []
    for acao, entidade, registro_id, descricao, antes, depois in itens:
        registro_id = int(registro_id) if registro_id is not None and not pd.isna(registro_id) else None
        campos = (quando, quem, acao, entidade, registro_id, descricao, _json(antes), _json(depois))
        h = _hash_auditoria(anterior, campos)
        linhas.append(campos + (anterior, h))
        anterior = h
    for i in range(0, len(linhas), 50):  # a ordem dos ids segue a da lista (é a ordem da corrente)
        lote = linhas[i:i + 50]
        con.execute("INSERT INTO auditoria (data_hora, usuario, acao, entidade, registro_id, descricao, antes, "
                    "depois, hash_anterior, hash) VALUES " + ", ".join(["(?,?,?,?,?,?,?,?,?,?)"] * len(lote)),
                    [v for linha in lote for v in linha])


def registrar_evento(acao: str, entidade: str, descricao: str, registro_id=None, usuario=None):
    with transacao() as con:
        auditar(con, acao, entidade, registro_id, descricao, usuario=usuario)


def auditoria(inicio=None, fim=None) -> pd.DataFrame:
    filtros, params = [], []
    if inicio:
        filtros.append("data_hora >= ?")
        params.append(_iso(inicio))
    if fim:
        filtros.append("data_hora < ?")
        params.append((pd.Timestamp(fim) + timedelta(days=1)).date().isoformat())
    where = ("WHERE " + " AND ".join(filtros)) if filtros else ""
    return consulta(f"SELECT * FROM auditoria {where} ORDER BY id DESC", params)


def verificar_auditoria() -> tuple[bool, int | None]:
    """Refaz a corrente de hashes. Retorna (íntegra?, id da primeira linha adulterada)."""
    with conectado() as con:
        anterior = ""
        for r in con.execute("SELECT * FROM auditoria ORDER BY id"):
            campos = (r["data_hora"], r["usuario"], r["acao"], r["entidade"], r["registro_id"], r["descricao"],
                      r["antes"], r["depois"])
            if r["hash_anterior"] != anterior or r["hash"] != _hash_auditoria(anterior, campos):
                return False, r["id"]
            anterior = r["hash"]
        return True, None


def consulta(sql: str, params=()) -> pd.DataFrame:
    with conectado() as con:
        r = con.execute(sql, params)
        colunas = [c[0] for c in r.description]
        linhas = [tuple(l[i] for i in range(len(colunas))) for l in r.fetchall()]
    return pd.DataFrame(linhas, columns=colunas)


def escalar(sql: str, params=()):
    with conectado() as con:
        linha = con.execute(sql, params).fetchone()
        return linha[0] if linha else None


def banco_vazio() -> bool:
    return not _lembrar("tem_produtos", lambda: escalar("SELECT COUNT(*) FROM produtos"))


def _iso(d) -> str | None:
    if d is None or (isinstance(d, float) and pd.isna(d)):
        return None
    if isinstance(d, (datetime, pd.Timestamp)):
        return d.date().isoformat()
    if isinstance(d, date):
        return d.isoformat()
    return str(d)


# ---------------------------------------------------------------- cadastros

def obter_ou_criar_local(con, nome: str, descricao: str | None = None) -> int:
    nome = limpar_nome(nome)
    linha = con.execute("SELECT id FROM locais WHERE nome = ?", (nome,)).fetchone()
    if linha:
        return linha[0]
    return con.execute("INSERT INTO locais (nome, descricao) VALUES (?, ?)", (nome, descricao)).lastrowid


def achar_produto(con, nome: str) -> int | None:
    k = chave(nome)
    if not k:
        return None
    linha = con.execute("SELECT id FROM produtos WHERE chave = ?", (k,)).fetchone()
    if linha:
        return linha[0]
    linha = con.execute("SELECT produto_id FROM produto_apelidos WHERE chave = ?", (k,)).fetchone()
    return linha[0] if linha else None


def obter_ou_criar_produto(con, nome: str, **campos) -> int | None:
    k = chave(nome)
    if not k:
        return None
    pid = achar_produto(con, nome)
    if pid is None:
        pid = con.execute(
            "INSERT INTO produtos (nome, chave, unidade) VALUES (?, ?, ?)",
            (limpar_nome(nome), k, campos.get("unidade") or "L"),
        ).lastrowid
    # completa só os campos que ainda estão vazios
    for campo in ("principio_ativo", "classe", "concentracao", "observacao"):
        valor = campos.get(campo)
        if valor not in (None, ""):
            con.execute(
                f"UPDATE produtos SET {campo} = ? WHERE id = ? AND ({campo} IS NULL OR {campo} = '')",
                (str(valor), pid),
            )
    return pid


def _obter_ou_criar_simples(con, tabela: str, nome) -> int | None:
    k = chave(nome)
    if not k:
        return None
    linha = con.execute(f"SELECT id FROM {tabela} WHERE chave = ?", (k,)).fetchone()
    if linha:
        return linha[0]
    apelidos, coluna = APELIDOS[tabela]
    linha = con.execute(f"SELECT {coluna} FROM {apelidos} WHERE chave = ?", (k,)).fetchone()
    if linha:  # nome antigo de um cadastro mesclado
        return linha[0]
    return con.execute(f"INSERT INTO {tabela} (nome, chave) VALUES (?, ?)", (limpar_nome(nome), k)).lastrowid


def obter_ou_criar_fazenda(con, nome) -> int | None:
    return _obter_ou_criar_simples(con, "fazendas", nome)


def obter_ou_criar_funcionario(con, nome) -> int | None:
    return _obter_ou_criar_simples(con, "funcionarios", nome)


def produtos(apenas_ativos: bool = False) -> pd.DataFrame:
    df = _lembrar("produtos", lambda: consulta("SELECT * FROM produtos ORDER BY nome"))
    return df[df["ativo"] == 1].reset_index(drop=True) if apenas_ativos else df


def locais(apenas_ativos: bool = True) -> pd.DataFrame:
    df = _lembrar("locais", lambda: consulta("SELECT * FROM locais ORDER BY id"))
    return df[df["ativo"] == 1].reset_index(drop=True) if apenas_ativos else df


def fazendas(apenas_ativos: bool = True) -> pd.DataFrame:
    df = _lembrar("fazendas", lambda: consulta("SELECT * FROM fazendas ORDER BY nome"))
    return df[df["ativo"] == 1].reset_index(drop=True) if apenas_ativos else df


def funcionarios(apenas_ativos: bool = True) -> pd.DataFrame:
    df = _lembrar("funcionarios", lambda: consulta("SELECT * FROM funcionarios ORDER BY nome"))
    return df[df["ativo"] == 1].reset_index(drop=True) if apenas_ativos else df


def _num(v, inteiro=False):
    if v is None or (isinstance(v, float) and pd.isna(v)) or v == "":
        return None
    return int(v) if inteiro else float(v)


def salvar_produto(dados: dict, produto_id: int | None = None) -> int:
    nome = limpar_nome(dados["nome"])
    k = chave(nome)
    if not k:
        raise ValueError("Informe o nome do produto.")
    valores = {
        "nome": nome, "principio_ativo": dados.get("principio_ativo"), "classe": dados.get("classe"),
        "concentracao": dados.get("concentracao"), "unidade": dados.get("unidade") or "L",
        "estoque_minimo": float(dados.get("estoque_minimo") or 0), "observacao": dados.get("observacao"),
        "ativo": 1 if dados.get("ativo", True) else 0,
        "classe_toxicologica": dados.get("classe_toxicologica"), "grupo_quimico": dados.get("grupo_quimico"),
        "modo_acao": dados.get("modo_acao"), "dose_ha": _num(dados.get("dose_ha")),
        "dose_unidade": dados.get("dose_unidade"), "carencia_dias": _num(dados.get("carencia_dias"), True),
        "reentrada_horas": _num(dados.get("reentrada_horas"), True), "embalagem": dados.get("embalagem"),
        "conteudo_embalagem": _num(dados.get("conteudo_embalagem")),
    }
    with transacao() as con:
        outro = con.execute("SELECT id FROM produtos WHERE chave = ? AND id IS DISTINCT FROM ?", (k, produto_id)).fetchone()
        if outro:
            raise ValueError(f"Já existe um produto com o nome '{nome}'.")
        _conferir_apelido(con, "produtos", k, nome, produto_id)
        if produto_id is None:
            cols = ["chave"] + list(valores)
            produto_id = con.execute(
                f"INSERT INTO produtos ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                [k] + list(valores.values()),
            ).lastrowid
            auditar(con, "CRIAR", "produto", produto_id, f"Produto {nome}", None, valores)
            return produto_id
        antes = dict(con.execute("SELECT * FROM produtos WHERE id = ?", (produto_id,)).fetchone())
        con.execute(f"UPDATE produtos SET chave = ?, {', '.join(f'{c} = ?' for c in valores)} WHERE id = ?",
                    [k] + list(valores.values()) + [produto_id])
        if antes["chave"] != k:  # renomeado: o nome antigo continua reconhecido na importação
            _gravar_apelido(con, "produtos", antes["chave"], produto_id)
        mudou = {c: v for c, v in valores.items() if antes.get(c) != v}
        if mudou:
            auditar(con, "ALTERAR", "produto", produto_id, f"Produto {nome}",
                    {c: antes.get(c) for c in mudou}, mudou)
        return produto_id


def _conferir_apelido(con, tabela: str, k: str, nome: str, registro_id: int | None):
    """Recusa um nome que já é nome antigo de OUTRO cadastro; se for nome antigo deste, deixa de ser apelido."""
    apelidos, coluna = APELIDOS[tabela]
    dono = con.execute(f"SELECT t.nome FROM {apelidos} a JOIN {tabela} t ON t.id = a.{coluna} "
                       f"WHERE a.chave = ? AND a.{coluna} IS DISTINCT FROM ?", (k, registro_id)).fetchone()
    if dono:
        raise ValueError(f"'{nome}' é um nome antigo de '{dono[0]}' (cadastro mesclado ou renomeado). "
                         f"Use '{dono[0]}'.")
    con.execute(f"DELETE FROM {apelidos} WHERE chave = ?", (k,))


def salvar_simples(tabela: str, nome: str, registro_id: int | None = None, ativo: bool = True, descricao=None):
    """Cria/edita local, fazenda ou funcionário."""
    assert tabela in ("locais", "fazendas", "funcionarios")
    nome = limpar_nome(nome)
    if not nome:
        raise ValueError("Informe o nome.")
    entidade = {"locais": "local", "fazendas": "fazenda", "funcionarios": "funcionário"}[tabela]
    with transacao() as con:
        antes = (dict(con.execute(f"SELECT * FROM {tabela} WHERE id = ?", (registro_id,)).fetchone() or {})
                 if registro_id else None)
        if tabela == "locais":
            outro = con.execute("SELECT id FROM locais WHERE nome = ? AND id IS DISTINCT FROM ?", (nome, registro_id)).fetchone()
            if outro:
                raise ValueError(f"Já existe '{nome}'.")
            depois = {"nome": nome, "descricao": descricao, "ativo": int(ativo)}
            if registro_id is None:
                registro_id = con.execute("INSERT INTO locais (nome, descricao, ativo) VALUES (?,?,?)",
                                          (nome, descricao, int(ativo))).lastrowid
            else:
                con.execute("UPDATE locais SET nome=?, descricao=?, ativo=? WHERE id=?",
                            (nome, descricao, int(ativo), registro_id))
        else:
            k = chave(nome)
            outro = con.execute(f"SELECT id FROM {tabela} WHERE chave = ? AND id IS DISTINCT FROM ?",
                                (k, registro_id)).fetchone()
            if outro:
                raise ValueError(f"Já existe '{nome}'. Use 'Mesclar duplicados' para juntar os dois.")
            _conferir_apelido(con, tabela, k, nome, registro_id)
            depois = {"nome": nome, "ativo": int(ativo)}
            if registro_id is None:
                registro_id = con.execute(f"INSERT INTO {tabela} (nome, chave, ativo) VALUES (?,?,?)",
                                          (nome, k, int(ativo))).lastrowid
            else:
                con.execute(f"UPDATE {tabela} SET nome=?, chave=?, ativo=? WHERE id=?",
                            (nome, k, int(ativo), registro_id))
                if antes and antes.get("chave") and antes["chave"] != k:
                    _gravar_apelido(con, tabela, antes["chave"], registro_id)  # o nome antigo continua valendo
        if antes is None:
            auditar(con, "CRIAR", entidade, registro_id, nome, None, depois)
        else:
            mudou = {c: v for c, v in depois.items() if antes.get(c) != v}
            if mudou:
                auditar(con, "ALTERAR", entidade, registro_id, nome, {c: antes.get(c) for c in mudou}, mudou)


def mesclar(tabela: str, manter_id: int, remover_ids: list[int]):
    """Junta cadastros duplicados: as movimentações dos removidos passam para o que fica."""
    coluna = {"produtos": "produto_id", "fazendas": "fazenda_id", "funcionarios": "funcionario_id"}[tabela]
    manter_id = int(manter_id)
    remover_ids = list(dict.fromkeys(int(i) for i in remover_ids if int(i) != manter_id))
    if not remover_ids:
        return
    with transacao() as con:
        mantido = con.execute(f"SELECT * FROM {tabela} WHERE id = ?", (manter_id,)).fetchone()
        if not mantido:
            raise ValueError("O cadastro escolhido para ficar não existe mais (talvez já tenha sido mesclado). "
                             "Atualize a página.")
        # tudo de uma vez (poucas idas ao banco, não importa quantos são juntados)
        apelidos, col_apelido = APELIDOS[tabela]
        marcas = _marcas(remover_ids)
        linhas = {int(r["id"]): dict(r) for r in
                  con.execute(f"SELECT * FROM {tabela} WHERE id IN ({marcas})", remover_ids).fetchall()}
        remover_ids = [i for i in remover_ids if i in linhas]  # os outros já foram mesclados/excluídos
        if not remover_ids:
            return
        marcas = _marcas(remover_ids)
        mantido = dict(mantido)
        # o nome removido (e os apelidos dele) passam a apontar para o que fica
        con.execute(f"UPDATE {apelidos} SET {col_apelido} = ? WHERE {col_apelido} IN ({marcas})",
                    [manter_id] + remover_ids)
        for i in range(0, len(remover_ids), 100):
            lote = remover_ids[i:i + 100]
            con.execute(f"INSERT INTO {apelidos} (chave, {col_apelido}) VALUES "
                        + ", ".join(["(?, ?)"] * len(lote))
                        + f" ON CONFLICT (chave) DO UPDATE SET {col_apelido} = excluded.{col_apelido}",
                        [v for rid in lote for v in (linhas[rid]["chave"], manter_id)])
        if tabela == "produtos":
            # aproveita dados que o produto mantido não tem (do primeiro removido que tiver)
            completar = {}
            for campo in ("principio_ativo", "classe", "concentracao", "observacao"):
                if not mantido.get(campo):
                    valor = next((linhas[rid][campo] for rid in remover_ids if linhas[rid][campo]), None)
                    if valor:
                        completar[campo] = valor
            if completar:
                con.execute(f"UPDATE produtos SET {', '.join(f'{c} = ?' for c in completar)} WHERE id = ?",
                            [*completar.values(), manter_id])
        n_por_id = {int(r[0]): int(r[1]) for r in con.execute(
            f"SELECT {coluna}, COUNT(*) FROM movimentos WHERE {coluna} IN ({marcas}) GROUP BY {coluna}",
            remover_ids).fetchall()}
        con.execute(f"UPDATE movimentos SET {coluna} = ? WHERE {coluna} IN ({marcas})", [manter_id] + remover_ids)
        if tabela == "fazendas":
            # chuva: 1 leitura por fazenda e dia — no mesmo dia vale a da fazenda que fica (e, entre as
            # removidas, a da primeira da lista)
            ordem = {fid: i for i, fid in enumerate([manter_id] + remover_ids)}
            chuvas = con.execute(f"SELECT id, fazenda_id, data FROM chuvas WHERE fazenda_id IN "
                                 f"({_marcas(ordem)})", list(ordem)).fetchall()
            dias, apagar = set(), []
            for cid, fid, dia in sorted(((int(r[0]), int(r[1]), r[2]) for r in chuvas),
                                        key=lambda c: (ordem[c[1]], c[0])):
                if dia in dias:
                    apagar.append(cid)
                dias.add(dia)
            if apagar:
                con.execute(f"DELETE FROM chuvas WHERE id IN ({_marcas(apagar)})", apagar)
            for t in TABELAS_LAVOURA:
                con.execute(f"UPDATE {t} SET fazenda_id = ? WHERE fazenda_id IN ({marcas})",
                            [manter_id] + remover_ids)
        con.execute(f"DELETE FROM {tabela} WHERE id IN ({marcas})", remover_ids)
        entidade = tabela[:-1].replace("funcionario", "funcionário")
        auditar_varios(con, [
            ("MESCLAR", entidade, manter_id,
             f"'{linhas[rid]['nome']}' juntado em '{mantido['nome']}' ({n_por_id.get(rid, 0)} lançamento(s) "
             "transferidos)", {"id": rid, "nome": linhas[rid]["nome"]}, {"id": manter_id, "nome": mantido["nome"]})
            for rid in remover_ids])


def _marcas(ids) -> str:
    return ", ".join("?" * len(ids))


_COLUNA_CADASTRO = {"produtos": "produto_id", "fazendas": "fazenda_id", "funcionarios": "funcionario_id",
                    "locais": "local_id"}
_ENTIDADE_CADASTRO = {"produtos": "produto", "locais": "local", "fazendas": "fazenda",
                      "funcionarios": "funcionário"}


def usos(tabela: str) -> pd.Series:
    """Quantos lançamentos cada cadastro tem (id -> n). Locais contam também como destino de transferência."""
    col = _COLUNA_CADASTRO[tabela]
    extra = (" UNION ALL SELECT local_destino_id FROM movimentos WHERE local_destino_id IS NOT NULL"
             if tabela == "locais" else "")

    def ler():
        df = consulta(f"SELECT id, COUNT(*) AS n FROM (SELECT {col} AS id FROM movimentos WHERE {col} IS NOT NULL"
                      f"{extra}) x GROUP BY id")
        return df.set_index("id")["n"]
    return _lembrar(f"usos_{tabela}", ler).copy()


def excluir_cadastros(tabela: str, ids: list[int]) -> tuple[list[int], dict[int, str]]:
    """Exclui vários cadastros numa transação só. Devolve (ids excluídos, {id: motivo de não ter excluído})."""
    coluna = _COLUNA_CADASTRO[tabela]
    ids = list(dict.fromkeys(int(i) for i in ids))
    if not ids:
        return [], {}
    marcas = _marcas(ids)
    erros = {}
    with transacao() as con:
        sql, params = f"SELECT {coluna} AS id FROM movimentos WHERE {coluna} IN ({marcas})", list(ids)
        if tabela == "locais":
            sql += f" UNION ALL SELECT local_destino_id FROM movimentos WHERE local_destino_id IN ({marcas})"
            params += ids
        for r in con.execute(f"SELECT id, COUNT(*) FROM ({sql}) x GROUP BY id", params).fetchall():
            erros[int(r[0])] = (f"Não é possível excluir: há {int(r[1])} movimentação(ões) ligadas. "
                                "Desative ou mescle.")
        if tabela == "fazendas":
            uniao = " UNION ALL ".join(f"SELECT fazenda_id FROM {t} WHERE fazenda_id IN ({marcas})"
                                       for t in TABELAS_LAVOURA)
            for r in con.execute(f"SELECT fazenda_id, COUNT(*) FROM ({uniao}) x GROUP BY fazenda_id",
                                 ids * len(TABELAS_LAVOURA)).fetchall():
                erros.setdefault(int(r[0]), f"Não é possível excluir: há {int(r[1])} registro(s) de chuva, "
                                            "colheita ou aplicação aérea nesta fazenda. Desative ou mescle.")
        livres = [i for i in ids if i not in erros]
        if livres:
            antes = con.execute(f"SELECT * FROM {tabela} WHERE id IN ({_marcas(livres)})", livres).fetchall()
            con.execute(f"DELETE FROM {tabela} WHERE id IN ({_marcas(livres)})", livres)
            auditar_varios(con, [("EXCLUIR", _ENTIDADE_CADASTRO[tabela], a["id"], a["nome"], a, None)
                                 for a in antes])
    return livres, erros


def excluir_cadastro(tabela: str, registro_id: int):
    _, erros = excluir_cadastros(tabela, [registro_id])
    if erros:
        raise ValueError(next(iter(erros.values())))


def desativar_cadastros(tabela: str, ids: list[int]) -> int:
    """Desativa vários cadastros de uma vez (somem das listas; o histórico fica). Devolve quantos."""
    ids = list(dict.fromkeys(int(i) for i in ids))
    if not ids:
        return 0
    with transacao() as con:
        ativos = con.execute(f"SELECT id, nome FROM {tabela} WHERE ativo = 1 AND id IN ({_marcas(ids)})",
                             ids).fetchall()
        alvo = [int(a["id"]) for a in ativos]
        if alvo:
            con.execute(f"UPDATE {tabela} SET ativo = 0 WHERE id IN ({_marcas(alvo)})", alvo)
            auditar_varios(con, [("ALTERAR", _ENTIDADE_CADASTRO[tabela], a["id"], a["nome"], {"ativo": 1},
                                  {"ativo": 0}) for a in ativos])
    return len(alvo)


# ---------------------------------------------------------------- movimentações

# Adubo/calcário entregue direto na área da fazenda: saída que não passa por depósito (afeta_estoque = 0)
MOTIVO_GRANEL = "Chegada a granel"

# Tabelas da lavoura ligadas a fazendas (chuvas, colheita, aplicações aéreas)
TABELAS_LAVOURA = ("chuvas", "colheitas", "aplicacoes_aereas")

MOTIVOS_AJUSTE = ["Contagem de inventário", "Perda", "Avaria", "Vazamento", "Vencido / descarte",
                  "Amostra grátis", "Furto / extravio", "Outro"]

def registrar(con, *, data, tipo, produto_id, quantidade, local_id=None, local_destino_id=None,
              fazenda_id=None, funcionario_id=None, validade=None, validade_obs=None, lote=None,
              nota_fiscal=None, fornecedor=None, valor_unitario=None, observacao=None,
              afeta_estoque=True, origem="sistema", usuario=None, motivo=None, cultura=None, talhao=None,
              area_ha=None, data_colheita=None, hora_aplicacao=None, auditar_registro=True) -> int:
    assert tipo in TIPOS, tipo
    usuario = usuario or _usuario_sessao()
    valores = {
        "data": _iso(data), "tipo": tipo, "produto_id": produto_id, "local_id": local_id,
        "local_destino_id": local_destino_id, "quantidade": float(quantidade), "fazenda_id": fazenda_id,
        "funcionario_id": funcionario_id, "validade": _iso(validade), "validade_obs": validade_obs, "lote": lote,
        "nota_fiscal": nota_fiscal, "fornecedor": fornecedor, "valor_unitario": valor_unitario,
        "observacao": observacao, "afeta_estoque": 1 if afeta_estoque else 0, "origem": origem, "usuario": usuario,
        "motivo": motivo, "cultura": cultura, "talhao": talhao, "area_ha": _num(area_ha),
        "data_colheita": _iso(data_colheita), "hora_aplicacao": hora_aplicacao,
    }
    mid = con.execute(
        f"INSERT INTO movimentos ({', '.join(valores)}) VALUES ({', '.join('?' * len(valores))})",
        list(valores.values()),
    ).lastrowid
    if auditar_registro:
        nome = con.execute("SELECT nome FROM produtos WHERE id = ?", (produto_id,)).fetchone()
        auditar(con, "CRIAR", "movimentação", mid,
                f"{TIPOS[tipo]}: {nome[0] if nome else produto_id} · {float(quantidade):g}", None,
                {k: v for k, v in valores.items() if v is not None}, usuario)
    return mid


def _mov_resumo(con, mov_id):
    return con.execute("""SELECT m.*, p.nome AS produto FROM movimentos m JOIN produtos p ON p.id = m.produto_id
                          WHERE m.id = ?""", (mov_id,)).fetchone()


def excluir_movimento(mov_id: int):
    with transacao() as con:
        antes = _mov_resumo(con, mov_id)
        con.execute("DELETE FROM movimentos WHERE id = ?", (mov_id,))
        if antes:
            auditar(con, "EXCLUIR", "movimentação", mov_id,
                    f"{TIPOS.get(antes['tipo'], antes['tipo'])}: {antes['produto']} · {antes['quantidade']:g}",
                    antes, None)


def atualizar_movimento(mov_id: int, campos: dict):
    permitidos = {"data", "quantidade", "local_id", "local_destino_id", "fazenda_id", "funcionario_id",
                  "validade", "lote", "nota_fiscal", "fornecedor", "valor_unitario", "observacao", "produto_id",
                  "motivo", "cultura", "talhao", "area_ha", "data_colheita", "hora_aplicacao"}
    campos = {k: v for k, v in campos.items() if k in permitidos}
    if not campos:
        return
    for k in ("data", "validade", "data_colheita"):
        if k in campos:
            campos[k] = _iso(campos[k])
    sets = ", ".join(f"{k} = ?" for k in campos)
    with transacao() as con:
        antes = dict(_mov_resumo(con, mov_id))
        con.execute(f"UPDATE movimentos SET {sets} WHERE id = ?", (*campos.values(), mov_id))
        mudou = {k: v for k, v in campos.items() if antes.get(k) != v}
        if mudou:
            auditar(con, "ALTERAR", "movimentação", mov_id,
                    f"{TIPOS.get(antes['tipo'], antes['tipo'])}: {antes['produto']}",
                    {k: antes.get(k) for k in mudou}, mudou)


# ---------------------------------------------------------------- consultas de estoque

def saldos() -> pd.DataFrame:
    """Saldo por produto e local (somente combinações com movimentação)."""
    return consulta(f"""
        SELECT e.produto_id, e.local_id, p.nome AS produto, l.nome AS local, p.classe, p.unidade,
               p.principio_ativo, p.estoque_minimo, SUM(e.delta) AS saldo
          FROM ({SQL_EFEITOS}) e
          JOIN produtos p ON p.id = e.produto_id
          JOIN locais l ON l.id = e.local_id
         GROUP BY e.produto_id, e.local_id, p.nome, l.nome, p.classe, p.unidade, p.principio_ativo,
                  p.estoque_minimo
    """).assign(saldo=lambda d: d["saldo"].astype(float).round(4))


def saldo(produto_id: int, local_id: int) -> float:
    valor = escalar(f"SELECT SUM(delta) FROM ({SQL_EFEITOS}) x WHERE produto_id = ? AND local_id = ?",
                    (produto_id, local_id))
    return round(valor or 0.0, 4)


def saldo_total_por_produto() -> pd.DataFrame:
    """Saldo total de cada produto e o estoque mínimo que vale para ele.

    estoque_minimo = o digitado no cadastro; se não houver, minimo_percentual (padrão 5%) do total que já
    chegou (saldo inicial importado + entradas). minimo_manual guarda o valor do cadastro.
    """
    df = consulta(f"""
        SELECT p.id AS produto_id, p.nome AS produto, p.classe, p.unidade, p.principio_ativo, p.concentracao,
               p.estoque_minimo AS minimo_manual, p.ativo,
               COALESCE((SELECT SUM(delta) FROM ({SQL_EFEITOS}) e WHERE e.produto_id = p.id), 0) AS saldo,
               COALESCE((SELECT SUM(quantidade) FROM movimentos m
                          WHERE m.produto_id = p.id AND m.tipo IN ('ENTRADA', 'INVENTARIO')), 0) AS recebido
          FROM produtos p
         ORDER BY p.nome
    """)
    df["saldo"] = df["saldo"].astype(float).round(4)
    df["recebido"] = df["recebido"].astype(float)
    pct = float(config("minimo_percentual")) / 100
    auto = (df["recebido"] * pct).round(2)
    df["estoque_minimo"] = df["minimo_manual"].where(df["minimo_manual"] > 0, auto)
    df["minimo_origem"] = ["Cadastro" if m > 0 else f"Auto {pct:.0%}".replace(".", ",") for m in df["minimo_manual"]]
    return df


SQL_MOVIMENTOS = """
    SELECT m.id, m.data, m.tipo, p.nome AS produto, p.classe, m.quantidade, p.unidade,
           l.nome AS local, ld.nome AS local_destino, f.nome AS fazenda, fu.nome AS funcionario,
           m.validade, m.validade_obs, m.lote, m.nota_fiscal, m.fornecedor, m.valor_unitario, m.observacao,
           m.afeta_estoque, m.origem, m.usuario, m.motivo, m.cultura, m.talhao, m.area_ha, m.data_colheita,
           m.hora_aplicacao, p.carencia_dias, p.reentrada_horas, p.dose_ha, p.dose_unidade, m.produto_id, m.local_id, m.local_destino_id, m.fazenda_id,
           m.funcionario_id, m.criado_em
      FROM movimentos m
      JOIN produtos p ON p.id = m.produto_id
      LEFT JOIN locais l ON l.id = m.local_id
      LEFT JOIN locais ld ON ld.id = m.local_destino_id
      LEFT JOIN fazendas f ON f.id = m.fazenda_id
      LEFT JOIN funcionarios fu ON fu.id = m.funcionario_id
"""


def movimentos(inicio=None, fim=None, tipos=None, produto_ids=None) -> pd.DataFrame:
    filtros, params = [], []
    if inicio:
        filtros.append("m.data >= ?")
        params.append(_iso(inicio))
    if fim:
        filtros.append("m.data <= ?")
        params.append(_iso(fim))
    if tipos:
        filtros.append(f"m.tipo IN ({','.join('?' * len(tipos))})")
        params += list(tipos)
    if produto_ids:
        filtros.append(f"m.produto_id IN ({','.join('?' * len(produto_ids))})")
        params += [int(i) for i in produto_ids]
    where = ("WHERE " + " AND ".join(filtros)) if filtros else ""
    df = consulta(f"{SQL_MOVIMENTOS} {where} ORDER BY m.data DESC, m.id DESC", params)
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    df["validade"] = pd.to_datetime(df["validade"], errors="coerce")
    df["data_colheita"] = pd.to_datetime(df["data_colheita"], errors="coerce")
    return df


def consumo(inicio=None, fim=None) -> pd.DataFrame:
    """Saídas menos devoluções (consumo líquido das fazendas), inclusive histórico da planilha."""
    df = movimentos(inicio, fim, tipos=["SAIDA", "DEVOLUCAO"])
    df["consumo"] = df["quantidade"].where(df["tipo"] == "SAIDA", -df["quantidade"])
    return df


def validades() -> pd.DataFrame:
    """Lotes com validade informada (entradas, inventários, devoluções, ajustes e o que chegou por
    transferência, no local de destino), com quanto resta de cada um e o saldo total do produto no local."""
    df = consulta(f"""
        SELECT m.id, p.nome AS produto, p.classe, l.nome AS local, m.validade, m.validade_obs, m.lote,
               m.quantidade AS qtd_lancada, p.unidade, m.produto_id, l.id AS local_id, m.data
          FROM movimentos m
          JOIN produtos p ON p.id = m.produto_id
          JOIN locais l ON l.id = COALESCE(m.local_destino_id, m.local_id)
         WHERE (m.validade IS NOT NULL OR m.validade_obs IS NOT NULL)
           AND m.tipo IN ('ENTRADA', 'INVENTARIO', 'DEVOLUCAO', 'AJUSTE', 'TRANSFERENCIA')
    """)
    s = saldos()[["produto_id", "local_id", "saldo"]].rename(columns={"saldo": "saldo_local"})
    df = df.merge(s, on=["produto_id", "local_id"], how="left")
    df["saldo_local"] = df["saldo_local"].fillna(0)
    df["saldo"] = _restante_do_lote(df)
    df["validade"] = pd.to_datetime(df["validade"], errors="coerce")
    return df


def _restante_do_lote(df: pd.DataFrame) -> pd.Series:
    """Quanto ainda resta de cada lote, supondo que sai primeiro o que chegou antes: tudo o que entrou no
    local DEPOIS deste lançamento ainda está lá antes dele. Assim um lote antigo (vencido) já usado não
    aparece mais como 'vencido com saldo' só porque chegou um lote novo do mesmo produto."""
    if df.empty:
        return pd.Series(dtype=float)
    chegadas = consulta("""
        SELECT id, data, produto_id, local_id, quantidade FROM movimentos
         WHERE afeta_estoque = 1 AND quantidade > 0
           AND tipo IN ('ENTRADA', 'INVENTARIO', 'DEVOLUCAO', 'AJUSTE')
        UNION ALL
        SELECT id, data, produto_id, local_destino_id, quantidade FROM movimentos
         WHERE afeta_estoque = 1 AND tipo = 'TRANSFERENCIA' AND local_destino_id IS NOT NULL
    """)
    lotes = df[["id", "data", "produto_id", "local_id"]].rename(columns={"id": "lote_id", "data": "lote_data"})
    x = lotes.merge(chegadas, on=["produto_id", "local_id"])
    depois = (x["data"] > x["lote_data"]) | ((x["data"] == x["lote_data"]) & (x["id"] > x["lote_id"]))
    posteriores = x[depois].groupby("lote_id")["quantidade"].sum()
    resta = df["saldo_local"] - df["id"].map(posteriores).fillna(0).to_numpy()
    resta = resta.where(df["qtd_lancada"] <= 0, resta.clip(upper=df["qtd_lancada"]))  # nunca mais que chegou
    return resta.clip(lower=0).round(4)


# ---------------------------------------------------------------- backup (vale para SQLite e Supabase)

TABELAS_DADOS = ["locais", "produtos", "produto_apelidos", "fazendas", "funcionarios", "fazenda_apelidos",
                 "funcionario_apelidos", "usuarios", "configuracoes",
                 "movimentos", "chuvas", "colheitas", "aplicacoes_aereas"]


def _exportar(con, tabelas) -> dict[str, list[dict]]:
    return {t: [{k: conexao._adaptar(v) for k, v in dict(r).items()}
                for r in con.execute(f"SELECT * FROM {t} ORDER BY 1")] for t in tabelas}


def exportar_tudo(com_auditoria: bool = True) -> dict[str, list[dict]]:
    with conectado() as con:
        return _exportar(con, TABELAS_DADOS + (["auditoria"] if com_auditoria else []))


# ---------------------------------------------------------------- cópias automáticas (dentro do próprio banco)

COPIAS_GUARDADAS = 10  # as mais antigas são apagadas


def guardar_copia(con, motivo: str) -> int | None:
    """Guarda tudo (menos a auditoria, que nunca é apagada) antes de uma operação que apaga dados.
    Fica no próprio banco, então vale também no Supabase. Não guarda nada se o banco estiver vazio."""
    dados = _exportar(con, TABELAS_DADOS)
    if not dados["produtos"] and not dados["movimentos"]:
        return None
    texto = json.dumps(dados, ensure_ascii=False, default=str)
    compactado = base64.b64encode(zlib.compress(texto.encode("utf-8"), 9)).decode("ascii")
    resumo = (f"{len(dados['produtos'])} produtos, {len(dados['movimentos'])} lançamentos, "
              f"{len(dados['usuarios'])} usuários")
    cid = con.execute("INSERT INTO copias_seguranca (criado_em, usuario, motivo, resumo, dados) VALUES (?,?,?,?,?)",
                      (datetime.now().isoformat(timespec="seconds"), _usuario_sessao() or "sistema", motivo, resumo,
                       compactado)).lastrowid
    con.execute("DELETE FROM copias_seguranca WHERE id NOT IN "
                f"(SELECT id FROM (SELECT id FROM copias_seguranca ORDER BY id DESC LIMIT {COPIAS_GUARDADAS}) x)")
    auditar(con, "CRIAR", "cópia de segurança", cid, f"Cópia automática antes de: {motivo} ({resumo})")
    return cid


def copias() -> pd.DataFrame:
    return consulta("SELECT id, criado_em, usuario, motivo, resumo, LENGTH(dados) AS tamanho "
                    "FROM copias_seguranca ORDER BY id DESC")


def ler_copia(copia_id: int) -> dict:
    texto = escalar("SELECT dados FROM copias_seguranca WHERE id = ?", (int(copia_id),))
    if texto is None:
        raise ValueError("Esta cópia não existe mais.")
    return json.loads(zlib.decompress(base64.b64decode(texto)).decode("utf-8"))


def importar_tudo(dados: dict[str, list[dict]], com_auditoria: bool = False,
                  motivo: str = "restaurar backup"):
    """Substitui os dados pelos do backup, mantendo os ids. A auditoria atual nunca é apagada;
    com_auditoria=True copia a auditoria do backup (só se a do destino estiver vazia — usado na migração).
    Antes, guarda uma cópia automática do que existia (dá para voltar em Importar / Backup)."""
    faltando = {"produtos", "movimentos", "locais"} - set(dados)
    if faltando:
        raise ValueError("Arquivo de backup inválido.")
    with transacao() as con:
        guardar_copia(con, motivo)
        for t in reversed(TABELAS_DADOS):
            con.execute(f"DELETE FROM {t}")
        tabelas = list(TABELAS_DADOS)
        if com_auditoria and dados.get("auditoria"):
            if con.execute("SELECT COUNT(*) FROM auditoria").fetchone()[0]:
                raise ValueError("O destino já tem auditoria; não é possível copiar a do backup.")
            tabelas.append("auditoria")
        for t in tabelas:
            linhas = dados.get(t) or []
            if not linhas:
                continue
            if con.pg:
                existentes = {r["column_name"] for r in con.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = ?", (t,))}
            else:
                existentes = {r["name"] for r in con.execute(f"PRAGMA table_info({t})")}
            colunas = [c for c in linhas[0] if c in existentes]
            con.executemany(f"INSERT INTO {t} ({', '.join(colunas)}) VALUES ({', '.join('?' * len(colunas))})",
                            [[l.get(c) for c in colunas] for l in linhas])
            if con.pg and t not in conexao._SEM_ID:
                con.execute(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM {t}), 0) + 1, false)")


def apagar_tudo():
    """Apaga cadastros e movimentações (a auditoria é mantida)."""
    with transacao() as con:
        guardar_copia(con, "substituir tudo pela planilha")
        n = con.execute("SELECT COUNT(*) FROM movimentos").fetchone()[0]
        for t in ("movimentos", "produto_apelidos", "fazenda_apelidos", "funcionario_apelidos", "produtos",
                  "funcionarios", "locais"):
            con.execute(f"DELETE FROM {t}")
        # a reimportação é do estoque: chuvas, colheita e aplicações ficam, com as fazendas delas
        usadas = " UNION ".join(f"SELECT fazenda_id FROM {t}" for t in TABELAS_LAVOURA)
        con.execute(f"DELETE FROM fazendas WHERE id NOT IN ({usadas})")
        auditar(con, "EXCLUIR", "base de dados", None, f"Dados apagados para reimportação ({n} lançamentos)")


def validade_para_transferir(produto_id: int, local_id: int) -> dict | None:
    """Validade e lote do que sai primeiro da origem (o lote mais antigo que ainda tem saldo lá)."""
    v = validades()
    v = v[(v["produto_id"] == produto_id) & (v["local_id"] == local_id) & (v["saldo"] > 0)]
    if v.empty:
        return None
    r = v.sort_values(["data", "id"]).iloc[0]
    return {"validade": None if pd.isna(r["validade"]) else r["validade"].date(),
            "validade_obs": r["validade_obs"], "lote": r["lote"], "resta": float(r["saldo"])}
