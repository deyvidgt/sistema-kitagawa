# -*- coding: utf-8 -*-
"""
utils/db.py — CORE do banco de dados — Sistema Kitagawa
========================================================

Este módulo é a camada de infraestrutura do banco. Contém apenas:
  • get_connection()              — context manager com WAL + commit/rollback
  • verificar_coluna_existe()     — inspeção de schema
  • adicionar_coluna_se_nao_existe() — migração suave de colunas
  • migrar_banco()                — migrações básicas (colunas novas)
  • init_db()                     — criação do schema completo
  • backup_database()             — cópia física do .db
  • otimizar_banco()              — VACUUM + ANALYZE
  • limpar_historico_antigo()     — limpeza de histórico
  • diagnosticar_banco()          — diagnóstico de tabelas/colunas
  • DatabaseManager + db_manager  — versionamento

As funções de domínio foram extraídas para módulos dedicados.
Re-exportadas aqui para compatibilidade retroativa com qualquer
`from utils.db import ...` existente no projeto:

  utils/db_funcionarios.py — get_funcionarios, inserir_funcionario, ...
  utils/db_registros.py    — inserir_registro, deletar_registro, ...
  utils/db_config.py       — get_configuracao, set_configuracao, ...
  utils/db_helpers.py      — feriados, trocas, documentos, folgas
"""

import re
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from contextlib import contextmanager
import logging
import shutil
from typing import Iterator, Optional, Dict, Any, Tuple
from config import Config

# Importação lazy de JORNADA_PADRAO para evitar circular import
# (calculos depende de db e db depende de calculos)
# ✅ FIX: a função não é mais chamada no nível do módulo — o valor é resolvido
# sob demanda via _get_jornada_padrao(), eliminando o risco de circular import
# no momento do carregamento de db.py.
_JORNADA_PADRAO_FALLBACK: float = 8.0  # fallback estático — não depende de imports

def _get_jornada_padrao() -> float:
    """Retorna JORNADA_PADRAO de calculos.py ou o fallback estático."""
    try:
        from utils.calculos import JORNADA_PADRAO
        return JORNADA_PADRAO
    except Exception:
        return _JORNADA_PADRAO_FALLBACK

# Import lazy para evitar circular import (audit depende de db)
def _get_audit():
    """
    Import lazy do singleton de auditoria.

    Fonte única de verdade — importada por db_funcionarios e db_registros.
    O import é lazy para evitar importação circular (audit depende de db).
    """
    from utils.audit import audit
    return audit


# import socket também removido — era o único uso em db.py.


# =====================================================
# CONFIGURAÇÃO DE LOGGING E CONSTANTES
# =====================================================

# Usar basicConfig duplicaria handlers e criaria dois arquivos de log separados.
# Cada módulo usa apenas getLogger(__name__) para propagar ao logger raiz.
logger = logging.getLogger(__name__)

DB_NAME = "ponto_funcionarios.db"
DB_VERSION = Config.db.SCHEMA_VERSION  # ✅ fonte única: config.py → DatabaseConfig.SCHEMA_VERSION

# Regex de validação de hora — derivado de Config para manter fonte única de verdade.
# Aceita HH:MM com ou sem zero à esquerda (ex: "8:05" e "08:05" são válidos).
_REGEX_HORA: re.Pattern = re.compile(Config.validation.REGEX_HORA)


def _hora_valida(valor: Any) -> bool:
    """Retorna True se `valor` é uma string no formato HH:MM válido.

    Usado como guarda em inserir_registro() para rejeitar dados malformados
    antes que cheguem ao banco — evita erros de parse em relatórios e cálculos.
    Aceita None/string vazia sem erro (campos opcionais como almoço).
    """
    if not valor:
        return True   # campo opcional — None e "" são permitidos
    return bool(_REGEX_HORA.match(str(valor).strip()))

# =====================================================
# GERENCIADOR DE CONEXÃO (SEGURO PARA STREAMLIT)
# =====================================================


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Context manager para conexões seguras com o banco.

    Usa caminho absoluto via Config.db.get_db_path() para garantir que o banco
    seja encontrado independentemente do diretório de trabalho atual (CWD).

    Yields:
        sqlite3.Connection: conexão aberta com o banco de dados.
    """
    _db_path = str(Config.db.get_db_path())
    conn = sqlite3.connect(_db_path, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")

    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        logging.error("Erro na transação: %s", e)
        raise
    finally:
        # Alternar WAL→DELETE a cada fechamento causava checkpoint forçado,
        # queda de performance e risco de "database is locked" em múltiplas conexões.
        # O SQLite gerencia arquivos -wal e -shm automaticamente quando necessário.
        conn.close()


# =====================================================
# VERIFICAÇÃO E MIGRAÇÃO DE COLUNAS
# =====================================================


_TIPOS_SQL_VALIDOS = frozenset({
    "TEXT", "INTEGER", "REAL", "BLOB", "NUMERIC", "BOOLEAN",
    "DATE", "DATETIME", "TIMESTAMP",
})
_IDENT_RE = __import__("re").compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _validar_identificador(valor: str, contexto: str) -> None:
    """Levanta ValueError se `valor` não for um identificador SQL seguro."""
    if not _IDENT_RE.match(valor):
        raise ValueError(f"Identificador SQL inválido em {contexto}: {valor!r}")


def verificar_coluna_existe(conn: sqlite3.Connection, tabela: str, coluna: str) -> bool:
    """Verifica se uma coluna existe em uma tabela.

    Args:
        conn: conexão sqlite3 aberta
        tabela: nome da tabela
        coluna: nome da coluna

    Returns:
        True se existir, False caso contrário.
    """
    try:
        _validar_identificador(tabela, "verificar_coluna_existe/tabela")
        cursor = conn.execute(f"PRAGMA table_info({tabela})")
        colunas = [row[1] for row in cursor.fetchall()]
        return coluna in colunas
    except Exception:
        return False


def adicionar_coluna_se_nao_existe(
    conn: sqlite3.Connection, tabela: str, coluna: str, tipo: str, default: Optional[Any] = None
) -> bool:
    """Adiciona a coluna `coluna` à `tabela` caso não exista.

    Args:
        conn: conexão SQLite aberta
        tabela: nome da tabela
        coluna: nome da coluna a adicionar
        tipo: tipo SQL da coluna (e.g. 'TEXT', 'REAL')
        default: valor default opcional

    Returns:
        True se a coluna foi adicionada, False caso contrário
    """
    try:
        _validar_identificador(tabela, "adicionar_coluna/tabela")
        _validar_identificador(coluna, "adicionar_coluna/coluna")
        tipo_upper = tipo.strip().upper().split()[0]
        if tipo_upper not in _TIPOS_SQL_VALIDOS:
            raise ValueError(f"Tipo SQL não permitido: {tipo!r}")
        if not verificar_coluna_existe(conn, tabela, coluna):
            sql = f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}"
            if default is not None:
                if isinstance(default, str):
                    sql += f" DEFAULT '{default}'"
                else:
                    sql += f" DEFAULT {default}"
            conn.execute(sql)
            logging.info("Coluna %s adicionada à tabela %s", coluna, tabela)
            return True
        return False
    except Exception as e:
        logging.error("Erro ao adicionar coluna %s em %s: %s", coluna, tabela, e)
        return False


def migrar_banco() -> None:
    """
    Aplica migrações incrementais de colunas no banco existente.

    Adiciona colunas ausentes nas tabelas escala, funcionarios e outros
    sem recriar dados. Executada pelo app na inicialização.
    Falha silenciosamente com log — nunca interrompe o boot.
    """
    try:
        with get_connection() as conn:
            logging.info("Iniciando migração do banco de dados...")

            # --- TABELA: escala ---
            adicionar_coluna_se_nao_existe(conn, "escala", "observacao", "TEXT", "")
            adicionar_coluna_se_nao_existe(conn, "escala", "funcionario", "TEXT", None)

            # --- TABELA: funcionarios ---
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "escala", "TEXT", "5x2")
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "matricula", "TEXT", "")
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "salario_base", "REAL", 0.0)
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "funcao", "TEXT", "")
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "turno", "TEXT", "diurno")
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "equipe", "TEXT", "A")
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "tipo_escala", "TEXT", "5x2")
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "data_admissao", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "data_inicio_escala", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "cargo", "TEXT", "")
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "carga_horaria", "TEXT", "44h")
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "status", "TEXT", "ativo")
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "created_at", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "updated_at", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "cpf", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "contratado_proprietario", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "data_demissao", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "telefone", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "funcionarios", "data_nascimento", "TEXT", None)

            # --- TABELA: registros ---
            adicionar_coluna_se_nao_existe(conn, "registros", "intervalo", "REAL", 0.0)
            adicionar_coluna_se_nao_existe(conn, "registros", "observacao", "TEXT", "")
            adicionar_coluna_se_nao_existe(conn, "registros", "funcionario", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "registros", "created_at", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "registros", "updated_at", "TEXT", None)

            # --- TABELA: ponto_registros ---
            adicionar_coluna_se_nao_existe(conn, "ponto_registros", "funcionario", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "ponto_registros", "created_at", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "ponto_registros", "updated_at", "TEXT", None)
            # ✅ FIX: migração das colunas legadas alm_ida/alm_ret → almoco_ida/almoco_retorno.
            # Bancos criados antes desta correção terão os nomes antigos; o SQLite não tem
            # ALTER TABLE RENAME COLUMN antes da versão 3.25 (2018), então usa-se um
            # workaround: adiciona as novas colunas e copia os dados das antigas.
            adicionar_coluna_se_nao_existe(conn, "ponto_registros", "almoco_ida", "TEXT", None)
            adicionar_coluna_se_nao_existe(conn, "ponto_registros", "almoco_retorno", "TEXT", None)
            try:
                conn.execute(
                    "UPDATE ponto_registros SET almoco_ida = alm_ida "
                    "WHERE almoco_ida IS NULL AND alm_ida IS NOT NULL"
                )
                conn.execute(
                    "UPDATE ponto_registros SET almoco_retorno = alm_ret "
                    "WHERE almoco_retorno IS NULL AND alm_ret IS NOT NULL"
                )
            except Exception:
                pass  # alm_ida/alm_ret podem não existir em bancos já corrigidos

            # --- BACKFILL (Sincronização de dados antigos) ---
            try:
                conn.execute("SAVEPOINT _backfill")
                conn.execute("UPDATE escala SET funcionario = nome WHERE funcionario IS NULL OR funcionario = ''")
                conn.execute("UPDATE registros SET funcionario = nome WHERE funcionario IS NULL OR funcionario = ''")
                conn.execute("UPDATE ponto_registros SET funcionario = nome WHERE funcionario IS NULL OR funcionario = ''")
                conn.execute("RELEASE _backfill")
                logging.info("Backfill realizado com sucesso.")
            except Exception as e:
                conn.execute("ROLLBACK TO _backfill")
                conn.execute("RELEASE _backfill")
                logging.warning("Aviso: Não foi possível realizar o backfill: %s", e)

            logging.info("Migração concluída com sucesso!")

    except Exception as e:
        logging.error("Erro fatal durante migração: %s", e)
        raise


# =====================================================
# INICIALIZAÇÃO DO BANCO (ÚNICA E DEFINITIVA)
# =====================================================


def init_db() -> None:
    """Inicializa o banco de dados criando todas as tabelas necessárias.

    Esta função apenas garante que o schema existe. Para operar com dados
    use sempre `get_connection()` (context manager seguro).
    """
    # ✅ FIX: timeout=30 adicionado — sem timeout, connect() bloqueia indefinidamente
    # se outro processo tiver o banco com lock exclusivo (ex: backup em andamento).
    conn = sqlite3.connect(
        str(Config.db.get_db_path()),
        timeout=Config.db.TIMEOUT,
        check_same_thread=False,
    )
    conn.execute("PRAGMA journal_mode=WAL;")  # ✅ FIX: Habilita WAL para consistência
    c = conn.cursor()

    try:
        # ---------------- CONFIGURAÇÕES ----------------
        c.execute("""
        CREATE TABLE IF NOT EXISTS configuracoes (
            chave TEXT PRIMARY KEY,
            valor TEXT,
            descricao TEXT,
            tipo TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # ---------------- FUNCIONÁRIOS ----------------
        c.execute("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            cargo TEXT DEFAULT '',
            funcao TEXT DEFAULT '',
            salario_base REAL DEFAULT 0.0,
            carga_horaria TEXT DEFAULT '44h',
            turno TEXT DEFAULT 'diurno',
            equipe TEXT DEFAULT 'A',
            tipo_escala TEXT DEFAULT '5x2',
            data_admissao TEXT,
            data_inicio_escala TEXT,
            status TEXT DEFAULT 'ativo',
            cpf TEXT,
            matricula TEXT,
            contratado_proprietario TEXT DEFAULT '',
            data_demissao TEXT,
            telefone TEXT,
            data_nascimento TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # ---------------- ESCALA ----------------
        c.execute("""
            CREATE TABLE IF NOT EXISTS escala (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                data TEXT NOT NULL,
                status TEXT NOT NULL,
                observacao TEXT,
                UNIQUE(nome, data)
            )
        """)

        # ---------------- PONTO REGISTROS (OCR/Dashboard) ----------------
        # Tabela unificada com todos os campos necessários
        # ✅ FIX: colunas renomeadas de alm_ida/alm_ret → almoco_ida/almoco_retorno
        # para corresponder ao padrão usado em db_registros.py, inserir_registro()
        # e atualizar_horarios_ponto(). Os nomes anteriores causavam os dados de
        # almoço nunca serem gravados (INSERT ignorava silenciosamente colunas ausentes).
        c.execute("""
        CREATE TABLE IF NOT EXISTS ponto_registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT,
            almoco_ida TEXT,
            almoco_retorno TEXT,
            saida TEXT,
            total_horas REAL DEFAULT 0.0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(nome, data)
        )
        """)

        # ---------------- REGISTROS_PONTO (compatibilidade legado) ----------------
        # ✅ FIX: tabela adicionada ao init_db — antes era recriada dentro de
        # inserir_registro() e listar_registros_ponto() a cada chamada.
        c.execute("""
        CREATE TABLE IF NOT EXISTS registros_ponto (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT,
            data TEXT,
            entrada TEXT,
            saida TEXT,
            almoco_ida TEXT,
            almoco_retorno TEXT,
            intervalo REAL DEFAULT 0,
            normal REAL DEFAULT 0,
            extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0,
            adicional_noturno REAL DEFAULT 0,
            total_horas REAL DEFAULT 0,
            observacao TEXT DEFAULT '',
            created_at TEXT,
            updated_at TEXT,
            UNIQUE(nome, data)
        )
        """)

        # ---------------- REGISTROS (cálculos Avançados) ----------------
        c.execute("""
        CREATE TABLE IF NOT EXISTS registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT,
            saida TEXT,
            almoco_ida TEXT,
            almoco_retorno TEXT,
            normal REAL DEFAULT 0,
            extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0,
            adicional_noturno REAL DEFAULT 0,
            total_horas REAL DEFAULT 0,
            intervalo REAL DEFAULT 0,
            observacao TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(nome, data)
        )
        """)

        # ---------------- HISTÓRICO ----------------
        c.execute("""
        CREATE TABLE IF NOT EXISTS historico_alteracoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tabela TEXT,
            registro_id INTEGER,
            acao TEXT,
            usuario TEXT,
            dados_antigos TEXT,
            dados_novos TEXT,
            timestamp TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # ---------------- TROCA DE TURNO ----------------
        # Coluna padronizada como 'data_troca' (usada em salvar_troca_no_db)
        c.execute("""
        CREATE TABLE IF NOT EXISTS trocas_turno (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_troca TEXT NOT NULL,
            funcionario_ausente TEXT NOT NULL,
            funcionario_substituto TEXT NOT NULL,
            motivo TEXT,
            data_registro DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # ---------------- FÉRIAS ----------------
        # Criação aqui garante existência independente das migrações.
        c.execute("""
        CREATE TABLE IF NOT EXISTS ferias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data_inicio TEXT NOT NULL,
            data_fim TEXT NOT NULL,
            observacao TEXT DEFAULT '',
            aprovado_por TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(nome_funcionario, data_inicio)
        )
        """)

        # ---------------- FECHAMENTO MENSAL ----------------
        c.execute("""
        CREATE TABLE IF NOT EXISTS fechamento_mensal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT,
            mes TEXT,
            ano INTEGER,
            horas_extras_50 REAL,
            horas_extras_100 REAL DEFAULT 0,
            observacoes TEXT
        )
        """)

        # ---------------- DOCUMENTOS ----------------
        # ✅ FIX: tabela movida para init_db — salvar_referencia_doc() não precisa
        # recriar o schema a cada chamada (era CREATE TABLE IF NOT EXISTS dentro da função de dados).
        c.execute("""
        CREATE TABLE IF NOT EXISTS documentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_doc TEXT,
            nome_funcionario TEXT,
            tipo_doc TEXT,
            caminho_arquivo TEXT,
            data_upload TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # ✅ ÍNDICES DE PERFORMANCE — aceleram as queries mais frequentes do sistema
        c.execute("CREATE INDEX IF NOT EXISTS idx_registros_nome_data ON registros (nome, data)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_registros_nome ON registros (nome)")
        # ✅ Índice isolado em data — cobre queries de range por período sem filtro por nome
        c.execute("CREATE INDEX IF NOT EXISTS idx_registros_data ON registros (data)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_escala_nome_data ON escala (nome, data)")
        # ✅ Índice em status da escala — cobre filtros de folgas/plantões por status
        c.execute("CREATE INDEX IF NOT EXISTS idx_escala_status ON escala (status)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_funcionarios_status ON funcionarios (status)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_ferias_func ON ferias (nome_funcionario)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_historico_tabela ON historico_alteracoes (tabela, timestamp)")
        # ✅ Índices para tabelas de ponto legado/OCR — alinhados com registros e escala
        c.execute("CREATE INDEX IF NOT EXISTS idx_ponto_registros_nome_data ON ponto_registros (nome, data)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_registros_ponto_nome_data ON registros_ponto (nome, data)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_registros_ponto_nome ON registros_ponto (nome)")
        # ✅ Índice em data isolado para registros_ponto — cobre relatórios mensais sem filtro por nome
        c.execute("CREATE INDEX IF NOT EXISTS idx_registros_ponto_data ON registros_ponto (data)")
        # ✅ CPF único por funcionário (índice parcial: ignora NULLs e vazios)
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_funcionarios_cpf_unico ON funcionarios (cpf) WHERE cpf IS NOT NULL AND cpf != ''")

        # ---------------- CONFIGURAÇÕES PADRÃO ----------------
        configs_padrao = [
            ("jornada_padrao", "8", "Horas padrão por dia", "float"),
            ("limite_extra_diaria", "2", "Limite de horas extras", "float"),
            ("inicio_noturno", "22:00", "Início adicional noturno", "time"),
            ("fim_noturno", "05:00", "Fim adicional noturno", "time"),
            ("db_version", str(DB_VERSION), "Versão do banco", "int"),
        ]

        for chave, valor, descricao, tipo in configs_padrao:
            c.execute(
                """
            INSERT OR IGNORE INTO configuracoes (chave, valor, descricao, tipo)
            VALUES (?, ?, ?, ?)
            """,
                (chave, valor, descricao, tipo),
            )

        conn.commit()
        logging.info("Estrutura base do banco criada!")

    except Exception as e:
        logging.error("Erro ao inicializar banco: %s", e)
        raise
    finally:
        conn.close()

    # ✅ FIX: migrar_banco() removida daqui — chamada duplicada.
    # A sequência canônica está em app.py: init_db() → migrar_banco() → inicializar_banco_otimizado().
    # Manter aqui causava dupla execução a cada startup, adicionando latência desnecessária.
    # (migrar_banco é idempotente, logo sem risco de corrupção — mas é desperdício evitável.)



def backup_database() -> Optional[str]:
    """Cria backup do banco de dados e retorna o nome do arquivo criado.

    Usa ``Config.db.get_db_path()`` (caminho absoluto) para garantir que
    o arquivo seja encontrado independente do CWD no momento da chamada.
    O backup é salvo em ``Config.paths.BACKUP_DIR`` para ficar junto
    dos demais backups gerenciados pelo sistema.

    Retorna `None` em caso de falha.
    """
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = Config.paths.BACKUP_DIR
        backup_dir.mkdir(parents=True, exist_ok=True)
        nome_backup = str(backup_dir / f"backup_{timestamp}.db")
        shutil.copy2(str(Config.db.get_db_path()), nome_backup)
        logging.info("Backup criado: %s", nome_backup)
        return nome_backup
    except Exception as e:
        logging.error("Erro ao criar backup: %s", e)
        return None


def otimizar_banco() -> bool:
    """Otimiza o banco de dados.

    ✅ FIX: VACUUM não pode ser executado dentro de uma transação ativa (WAL).
    get_connection() mantém a transação aberta até sair do bloco with — VACUUM
    falhava silenciosamente com "cannot VACUUM from within a transaction".
    Corrigido usando conexão separada com isolation_level=None (autocommit).

    Returns True em caso de sucesso.
    """
    try:
        import sqlite3 as _sqlite3
        _db = str(Config.db.get_db_path())
        # ✅ FIX: timeout adicionado — VACUUM pode bloquear se outro processo tiver lock
        conn_vac = _sqlite3.connect(_db, isolation_level=None, timeout=Config.db.TIMEOUT)
        try:
            conn_vac.execute("VACUUM")
            conn_vac.execute("ANALYZE")
        finally:
            conn_vac.close()
        logging.info("Banco otimizado com sucesso (VACUUM + ANALYZE)")
        return True
    except Exception as e:
        logging.error("Erro ao otimizar banco: %s", e)
        return False


def limpar_historico_antigo(dias: int = 365) -> bool:
    """Remove registros de auditoria mais antigos que X dias.

    IMUTABILIDADE: logs de auditoria são registros legais de conformidade.
        - Mínimo absoluto: 365 dias (1 ano), independente do argumento.
        - A própria purga é registrada no histórico como evento PURGE.
        - Tentativas abaixo de 365 dias são ignoradas e logadas.

    Args:
        dias: dias mínimos a manter (nunca inferior a 365).
    """
    _MIN_DIAS = 365
    if dias < _MIN_DIAS:
        logging.warning(
            "limpar_historico_antigo: tentativa de purgar com dias=%d "
            "(mínimo=%d). Usando %d dias por segurança de auditoria.",
            dias, _MIN_DIAS, _MIN_DIAS,
        )
        dias = _MIN_DIAS

    try:
        from datetime import timedelta as _td
        with get_connection() as conn:
            data_limite = datetime.now() - _td(days=dias)

            cur = conn.execute(
                "SELECT COUNT(*) FROM historico_alteracoes WHERE timestamp < ?",
                (data_limite.isoformat(),),
            )
            n_registros = cur.fetchone()[0]

            if n_registros == 0:
                logging.info("Histórico: nenhum registro anterior a %d dias.", dias)
                return True

            conn.execute(
                "DELETE FROM historico_alteracoes WHERE timestamp < ?",
                (data_limite.isoformat(),),
            )

            # Registra a própria purga como evento de auditoria (auto-rastreável)
            try:
                conn.execute(
                    """INSERT OR IGNORE INTO historico_alteracoes
                           (tabela, registro_id, acao, usuario, dados_novos, timestamp)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        "historico_alteracoes", 0, "PURGE", "sistema",
                        f'{{"registros_removidos": {n_registros}, "data_limite": "{data_limite.date()}"}}',
                        datetime.now().isoformat(timespec="seconds"),
                    ),
                )
            except Exception:
                pass  # tabela pode não ter todas as colunas ainda — não bloqueia a purga

            logging.info(
                "Auditoria: %d registros anteriores a %s removidos (retenção: %d dias).",
                n_registros, data_limite.date(), dias,
            )
            return True
    except Exception as e:
        logging.error("Erro ao limpar histórico: %s", e)
        return False


# =====================================================
# DIAGNÓSTICO DO BANCO
# =====================================================


def diagnosticar_banco() -> bool:
    """Verifica estrutura do banco e reporta problemas.

    Retorna True se a verificação foi executada sem exceções.
    """
    try:
        with get_connection() as conn:
            cursor = conn.cursor()

            logger.info("=== DIAGNÓSTICO DO BANCO DE DADOS ===")

            # Lista todas as tabelas
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tabelas = cursor.fetchall()
            logger.info("Tabelas encontradas: %s", [t[0] for t in tabelas])

            # Para cada tabela, lista as colunas
            for tabela in tabelas:
                nome_tabela = tabela[0]
                cursor.execute(f"PRAGMA table_info({nome_tabela})")  # noqa: S608 — nome interno
                colunas = cursor.fetchall()
                logger.info("Tabela: %s | Colunas: %s", nome_tabela, [c[1] for c in colunas])

            return True
    except Exception as e:
        logger.error("Erro no diagnóstico do banco: %s", e, exc_info=True)
        return False


# =====================================================
# ESTATíSTICAS E RELATÓRIOS
# =====================================================


class DatabaseManager:
    """Gerenciador centralizado de operações de versão do banco.

    get_connection() delega para a função modular canônica — sem duplicar
    a lógica de WAL/commit/rollback. DatabaseManager existe apenas para
    encapsular get_versao() e set_versao().
    """

    def __init__(self):
        self.db_path = str(Config.db.get_db_path())  # ✅ FIX: path absoluto via get_db_path() — DB_NAME é apenas o nome do arquivo
        self._versao_atual = None

    @contextmanager
    def get_connection(self):
        """Delega para a função canônica get_connection() do módulo."""
        with get_connection() as conn:
            yield conn

    def get_versao(self) -> int:
        """Retorna versão atual do banco via tabela 'configuracoes'."""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    "SELECT valor FROM configuracoes WHERE chave = 'db_version'"
                )
                resultado = cursor.fetchone()
                return int(resultado[0]) if resultado else 0
        except Exception:
            return 0

    def set_versao(self, versao: int):
        """Persiste versão do banco via tabela 'configuracoes'."""
        with self.get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO configuracoes (chave, valor, descricao, tipo) "
                "VALUES ('db_version', ?, 'Versão do banco', 'int')",
                (str(versao),)
            )

# Singleton global para operações de versão do banco
db_manager = DatabaseManager()
# NOTA: get_connection() NÃO é sobrescrita aqui.
# A função modular get_connection() (context manager seguro com WAL)
# permanece como a implementação canônica usada em todo o sistema.
# DatabaseManager é usado apenas para get_versao() e set_versao().


# =============================================================================
# RE-EXPORTAÇÕES — compatibilidade retroativa
# =============================================================================
# Qualquer `from utils.db import X` continua funcionando sem alterações.
# As implementações foram movidas para módulos temáticos (ver docstring acima).

from utils.db_funcionarios import (  # noqa: F401, E402
    get_funcionarios,
    inserir_funcionario,
    atualizar_funcionario,
    desativar_funcionario,
    buscar_funcionarios,
)

from utils.db_registros import (  # noqa: F401, E402
    get_ponto_registros,
    inserir_ponto_registro,
    get_registros,
    inserir_registro,
    atualizar_registro_ponto,
    atualizar_horarios_ponto,
    listar_registros_ponto,
    listar_registros_por_filtro,
    deletar_registro,
    sincronizar_ponto_para_registros,
    calcular_jornada,
    get_estatisticas_funcionario,
    get_resumo_mensal,
    verificar_se_e_ferias,
)

from utils.db_config import (  # noqa: F401, E402
    get_configuracao,
    set_configuracao,
    get_todas_configuracoes,
    registrar_historico,
    get_historico,
)

from utils.db_helpers import (  # noqa: F401, E402
    init_tabela_feriados,
    salvar_feriado,
    listar_feriados,
    excluir_feriado,
    criar_tabela_trocas,
    salvar_troca_no_db,
    listar_trocas_recentes,
    contar_folgas_planejadas,
    criar_tabela_documentos,
    salvar_referencia_doc,
)
