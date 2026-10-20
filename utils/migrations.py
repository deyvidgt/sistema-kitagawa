# -*- coding: utf-8 -*-
"""
Sistema de Migrações do Banco de Dados - KITAGAWA
Substitui as operações ALTER TABLE repetidas no app.py
Executa migrações apenas UMA VEZ
"""

import sqlite3
from typing import Optional
import logging
from utils.db import get_connection
from config import Config as _Cfg

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Flag de módulo: garante que as migrações rodem apenas UMA VEZ por processo,
# sem depender do Streamlit. Isso torna migrations.py reutilizável fora da UI.
# ─────────────────────────────────────────────────────────────────────────────
_migracoes_executadas: bool = False

# Versão semântica atual do schema — fonte única de verdade: config.py
SCHEMA_VERSION: str = _Cfg.db.MIGRATION_VERSION


def _versao_tuple(v: str):
    """Converte string de versão em tuple para comparação correta (ex: '2.10' > '2.9')"""
    try:
        return tuple(int(x) for x in v.split("."))
    except Exception:
        return (0,)


def _salvar_versao(conn: sqlite3.Connection, versao: str) -> None:
    """Grava a versão de migração na tabela schema_version.

    Usada internamente e nos testes para marcar que uma migração foi aplicada.
    Criamos a tabela se não existir (útil para bancos em memória nos testes).
    """
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_version (
            versao TEXT PRIMARY KEY,
            data_aplicacao TIMESTAMP DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute(
        "INSERT OR REPLACE INTO schema_version VALUES (?, datetime('now','localtime'))",
        (versao,)
    )


def migrar_para_2_3(conn: sqlite3.Connection):
    """Migração 2.3 — Contrato de Experiência + Banco de Horas"""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("2.3"):
        return

    logger.info("Aplicando migrações 2.3 (contrato de experiência e banco de horas)...")

    # ── Novas colunas em funcionarios ──────────────────────────────────────
    colunas_func = obter_colunas(conn, "funcionarios")
    novas_func = [
        ("data_fim_experiencia", "TEXT", None),
        ("tipo_contrato",        "TEXT", "'CLT'"),
    ]
    for col, tipo, default in novas_func:
        if col not in colunas_func:
            ddl = f"ALTER TABLE funcionarios ADD COLUMN {col} {tipo}"
            # ✅ FIX BUG 16: usar 'is not None' — 'if default' suprimiria
            # valores falsy válidos como 0, False ou "" como DEFAULT
            if default is not None:
                ddl += f" DEFAULT {default}"
            try:
                conn.execute(ddl)
                logger.info("✓ Coluna '%s' adicionada em 'funcionarios'", col)
            except Exception as e:
                logger.debug("  '%s': %s", col, e)

    # ── Tabela banco_horas ─────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS banco_horas (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT    NOT NULL,
            data             TEXT    NOT NULL,
            tipo             TEXT    NOT NULL CHECK(tipo IN ('CREDITO','DEBITO')),
            horas            REAL    NOT NULL CHECK(horas > 0),
            origem           TEXT    NOT NULL DEFAULT 'MANUAL',
            descricao        TEXT    DEFAULT '',
            aprovado_por     TEXT    DEFAULT '',
            referencia_id    INTEGER DEFAULT NULL,
            created_at       TEXT    DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_bh_func_data
        ON banco_horas (nome_funcionario, data)
    """)
    # ✅ FIX: índice UNIQUE alinhado com banco_horas.criar_tabela_banco_horas()
    # Garante que novas instalações criadas via migração também tenham proteção
    # contra créditos duplicados por referencia_id.
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_bh_ref_unico
        ON banco_horas (nome_funcionario, referencia_id)
        WHERE referencia_id IS NOT NULL
    """)

    # ── Tabela atestados ───────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS atestados (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT    NOT NULL,
            data_inicio      TEXT    NOT NULL,
            data_fim         TEXT    NOT NULL,
            dias             INTEGER NOT NULL DEFAULT 1,
            cid              TEXT    DEFAULT '',
            descricao_cid    TEXT    DEFAULT '',
            medico           TEXT    DEFAULT '',
            crm              TEXT    DEFAULT '',
            tipo             TEXT    DEFAULT 'Médico',
            observacao       TEXT    DEFAULT '',
            arquivo_bytes    BLOB,
            arquivo_nome     TEXT    DEFAULT '',
            arquivo_tipo     TEXT    DEFAULT '',
            created_at       TEXT    DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_atestados_func_data
        ON atestados (nome_funcionario, data_inicio)
    """)

    # ── Tabela descontos_holerite ──────────────────────────────────────────
    # ✅ FIX: tabela ausente das migrações — era criada por criar_tabela_descontos()
    # dentro da aba de Pagamentos a cada render. Queries feitas antes do primeiro
    # render dessa aba (ex: fechamento_mes, exportacao_consolidada) causavam
    # OperationalError: no such table: descontos_holerite.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS descontos_holerite (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT    NOT NULL,
            mes              INTEGER NOT NULL,
            ano              INTEGER NOT NULL,
            descricao        TEXT    NOT NULL,
            valor            REAL    NOT NULL CHECK(valor >= 0),
            created_at       TEXT    DEFAULT (datetime('now','localtime')),
            UNIQUE(nome_funcionario, mes, ano, descricao)
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_desc_func_mes_ano
        ON descontos_holerite (nome_funcionario, mes, ano)
    """)

    # ── Tabela ocorrencias ─────────────────────────────────────────────────
    # ✅ FIX: schema alinhado com ocorrencias.py._criar_tabela() — fonte de verdade.
    # Criada aqui para garantir existência antes do primeiro render da aba.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ocorrencias (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT    NOT NULL,
            data_ocorrencia  TEXT    NOT NULL,
            tipo             TEXT    NOT NULL,
            gravidade        TEXT    NOT NULL DEFAULT 'Média',
            descricao        TEXT    NOT NULL DEFAULT '',
            providencia      TEXT    DEFAULT '',
            responsavel      TEXT    DEFAULT '',
            testemunhas      TEXT    DEFAULT '',
            dias_suspensao   INTEGER DEFAULT 0,
            artigo_violado   TEXT    DEFAULT '',
            ciencia_func     INTEGER DEFAULT 0,
            arquivo_bytes    BLOB,
            arquivo_nome     TEXT    DEFAULT '',
            arquivo_tipo     TEXT    DEFAULT '',
            observacao       TEXT    DEFAULT '',
            status           TEXT    DEFAULT 'Ativo',
            created_at       TEXT    DEFAULT (datetime('now','localtime')),
            updated_at       TEXT    DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_oco_func_data
        ON ocorrencias (nome_funcionario, data_ocorrencia)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_oco_tipo
        ON ocorrencias (tipo)
    """)

    # ✅ FIX INC 3: conn.commit() removido — get_connection() já faz commit ao sair do bloco with
    logger.info("✓ Migração 2.3 aplicada")


def migrar_para_2_4(conn: sqlite3.Connection):
    """
    ✅ SUG 1 — Migração 2.4: Consolidação das tabelas de ponto.

    O sistema acumulou 3 tabelas paralelas fazendo a mesma coisa:
      • registros        — tabela principal (relatórios, cálculos, dashboard)
      • registros_ponto  — tabela legado (inserir_registro gravava nas duas)
      • ponto_registros  — tabela OCR/QR (schema ligeiramente diferente)

    Esta migração:
      1. Copia para 'registros' todos os dados de 'registros_ponto' que ainda
         não existem lá (INSERT OR IGNORE por (nome, data) UNIQUE).
      2. Repete o mesmo para 'ponto_registros', normalizando a coluna alm_ida/alm_ret
         para os nomes canônicos almoco_ida/almoco_retorno.
      3. As tabelas legado NÃO são removidas nesta migração para preservar
         compatibilidade com código externo que ainda possa referenciá-las.
         Elas ficam como espelhos somente-leitura e podem ser removidas manualmente
         após validar que nenhuma query as acessa diretamente.

    Resultado: 'registros' passa a ser a ÚNICA fonte de verdade de ponto.
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("2.4"):
        return

    logger.info("Aplicando migração 2.4 (consolidação de tabelas de ponto)...")

    tabelas = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}

    # ── 1. registros_ponto → registros ────────────────────────────────────────
    if "registros_ponto" in tabelas:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO registros
                    (nome, data, entrada, saida, almoco_ida, almoco_retorno,
                     normal, extra_50, extra_100, adicional_noturno,
                     total_horas, intervalo, observacao, created_at)
                SELECT
                    nome, data, entrada, saida,
                    COALESCE(almoco_ida,  '') AS almoco_ida,
                    COALESCE(almoco_retorno, '') AS almoco_retorno,
                    COALESCE(normal, 0),
                    COALESCE(extra_50, 0),
                    COALESCE(extra_100, 0),
                    COALESCE(adicional_noturno, 0),
                    COALESCE(total_horas, 0),
                    COALESCE(intervalo, 0),
                    COALESCE(observacao, ''),
                    COALESCE(created_at, datetime('now','localtime'))
                FROM registros_ponto
                WHERE nome IS NOT NULL AND data IS NOT NULL
            """)
            n = conn.execute("SELECT changes()").fetchone()[0]
            logger.info("✓ registros_ponto → registros: %d linhas migradas", n)
        except Exception as e:
            logger.warning("migrar_para_2_4: registros_ponto → registros: %s", e)

    # ── 2. ponto_registros → registros (normaliza nomes de colunas) ──────────
    if "ponto_registros" in tabelas:
        try:
            # ponto_registros usa alm_ida / alm_ret em vez de almoco_ida / almoco_retorno
            cols_pr = {r[1] for r in conn.execute("PRAGMA table_info(ponto_registros)").fetchall()}
            alm_ida_col = "alm_ida" if "alm_ida" in cols_pr else "almoco_ida"
            alm_ret_col = "alm_ret" if "alm_ret" in cols_pr else "almoco_retorno"

            conn.execute(f"""
                INSERT OR IGNORE INTO registros
                    (nome, data, entrada, saida, almoco_ida, almoco_retorno,
                     total_horas, created_at)
                SELECT
                    nome, data, entrada, saida,
                    COALESCE({alm_ida_col}, ''),
                    COALESCE({alm_ret_col}, ''),
                    COALESCE(total_horas, 0),
                    COALESCE(created_at, datetime('now','localtime'))
                FROM ponto_registros
                WHERE nome IS NOT NULL AND data IS NOT NULL
            """)
            n = conn.execute("SELECT changes()").fetchone()[0]
            logger.info("✓ ponto_registros → registros: %d linhas migradas", n)
        except Exception as e:
            logger.warning("migrar_para_2_4: ponto_registros → registros: %s", e)

    _salvar_versao(conn, "2.4")  # ✅ FIX: grava versão para que migrações subsequentes saibam o estado
    logger.info("✓ Migração 2.4 aplicada — 'registros' é agora a fonte única de verdade de ponto.")


def migrar_para_2_5(conn: sqlite3.Connection):
    """
    Migração 2.5 — Índice de performance em registros(nome, data).

    As consultas mais frequentes do sistema filtram:
        WHERE nome = ? AND data LIKE '2026-03-%'
    Sem índice composto, cada consulta faz full-scan da tabela de registros,
    que cresce linearmente com o tempo e o número de funcionários.

    Este índice reduz o custo de:
      • Geração de relatórios mensais por funcionário
      • Cálculo de horas no fechamento de mês
      • Recálculo em lote (recalcular_mes_lote)
      • Busca de ponto para banco de horas
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("2.5"):
        return

    logger.info("Aplicando migração 2.5 (índice de performance em registros)...")

    try:
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_registros_nome_data
            ON registros (nome, data)
        """)
        logger.info("✓ Índice idx_registros_nome_data criado em registros(nome, data)")
    except Exception as e:
        logger.warning("migrar_para_2_5: não foi possível criar índice: %s", e)

    _salvar_versao(conn, "2.5")
    logger.info("✓ Migração 2.5 aplicada.")


def migrar_para_2_6(conn: sqlite3.Connection):
    """
    Migração 2.6 — Normalização de schema: 'nome_funcionario' → 'nome' em registros.

    Algumas instalações antigas criaram a tabela 'registros' com a coluna chamada
    'nome_funcionario' em vez de 'nome' (nome canônico usado em todo o sistema).
    Isso forçava um workaround em _carregar_registros_funcionario() (relatorios.py)
    que inspecionava PRAGMA table_info() a cada consulta para descobrir qual nome usar.

    Esta migração:
      1. Detecta se a coluna 'nome_funcionario' existe em 'registros'.
      2. Se existir E 'nome' NÃO existir → usa RENAME COLUMN (SQLite ≥ 3.25).
      3. Se ambas existirem → copia dados de 'nome_funcionario' para 'nome' onde 'nome' é NULL,
         garantindo que nenhum dado seja perdido antes da coluna legada ser descartada.
         (SQLite não suporta DROP COLUMN em versões antigas — a coluna fica inativa.)

    Após esta migração, relatorios.py pode usar 'nome' diretamente sem PRAGMA.
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("2.6"):
        return

    logger.info("Aplicando migração 2.6 (normalização nome_funcionario → nome em registros)...")

    cols = obter_colunas(conn, "registros")
    tem_nome_func = "nome_funcionario" in cols
    tem_nome      = "nome" in cols

    if not tem_nome_func:
        # Nenhuma ação necessária — schema já está no formato canônico
        logger.info("✓ Migração 2.6: coluna 'nome_funcionario' não existe — nada a fazer.")
        _salvar_versao(conn, "2.6")
        return

    if tem_nome_func and not tem_nome:
        # Caminho feliz: renomear via RENAME COLUMN (SQLite ≥ 3.25)
        try:
            conn.execute("ALTER TABLE registros RENAME COLUMN nome_funcionario TO nome")
            logger.info("✓ Coluna 'nome_funcionario' renomeada para 'nome' em registros.")
        except Exception as e:
            # SQLite antigo (< 3.25) não suporta RENAME COLUMN
            # Fallback: adicionar 'nome' e copiar os dados
            logger.warning("RENAME COLUMN não suportado (%s) — usando fallback de cópia.", e)
            try:
                conn.execute("ALTER TABLE registros ADD COLUMN nome TEXT")
                conn.execute("UPDATE registros SET nome = nome_funcionario WHERE nome IS NULL")
                logger.info("✓ Dados copiados de 'nome_funcionario' → 'nome' em registros (%d linhas).",
                            conn.execute("SELECT changes()").fetchone()[0])
            except Exception as e2:
                logger.error("Falha no fallback de migração 2.6: %s", e2)

    elif tem_nome_func and tem_nome:
        # Ambas existem: preenche 'nome' onde está NULL e deixa 'nome_funcionario' inativa
        try:
            conn.execute("UPDATE registros SET nome = nome_funcionario WHERE nome IS NULL OR nome = ''")
            n = conn.execute("SELECT changes()").fetchone()[0]
            if n > 0:
                logger.info("✓ %d linhas sincronizadas de 'nome_funcionario' → 'nome'.", n)
            else:
                logger.info("✓ Coluna 'nome' já estava completa — nenhuma cópia necessária.")
        except Exception as e:
            logger.error("Falha ao sincronizar nome_funcionario → nome: %s", e)

    _salvar_versao(conn, "2.6")
    logger.info("✓ Migração 2.6 aplicada.")


def obter_versao_atual(conn: sqlite3.Connection) -> str:
    """
    Retorna a versão mais alta do schema ou '0.0' se não existir.

    Ordena por semântica de versão (não por timestamp), evitando o problema
    de empate quando múltiplas migrações acontecem no mesmo segundo e
    ORDER BY data_aplicacao DESC retorna resultado indefinido entre elas.
    """
    try:
        cursor = conn.execute("SELECT versao FROM schema_version")
        rows = cursor.fetchall()
        if not rows:
            return "0.0"
        # Ordena semanticamente (ex: "2.10" > "2.9") e retorna a mais alta
        return max((r[0] for r in rows), key=_versao_tuple)
    except sqlite3.OperationalError:
        # Tabela não existe ainda
        return "0.0"


def migrar_para_2_0(conn: sqlite3.Connection):
    """Migrações para versão 2.0 - Colunas básicas"""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("2.0"):
        return

    logger.info("Aplicando migrações 2.0...")

    # Verificar colunas existentes
    colunas_escala = obter_colunas(conn, "escala")
    colunas_funcionarios = obter_colunas(conn, "funcionarios")
    colunas_registros = obter_colunas(conn, "registros")

    # Adicionar coluna 'observacao' na tabela escala
    if "observacao" not in colunas_escala:
        try:
            conn.execute("ALTER TABLE escala ADD COLUMN observacao TEXT")
            logger.info("✓ Coluna 'observacao' adicionada em 'escala'")
        except Exception as e:
            logger.debug("Erro ao adicionar 'observacao': %s", e)

    # Adicionar coluna 'escala' na tabela funcionarios
    if "escala" not in colunas_funcionarios:
        try:
            conn.execute("ALTER TABLE funcionarios ADD COLUMN escala TEXT DEFAULT '5x2'")
            logger.info("✓ Coluna 'escala' adicionada em 'funcionarios'")
        except Exception as e:
            logger.debug("Erro ao adicionar 'escala': %s", e)

    # Adicionar coluna 'matricula' na tabela funcionarios
    if "matricula" not in colunas_funcionarios:
        try:
            conn.execute("ALTER TABLE funcionarios ADD COLUMN matricula TEXT")
            logger.info("✓ Coluna 'matricula' adicionada em 'funcionarios'")
        except Exception as e:
            logger.debug("Erro ao adicionar 'matricula': %s", e)

    # Adicionar coluna 'salario_base' (nome canônico do sistema) na tabela funcionarios
    # ATENÇÃO: coluna correta é 'salario_base', não 'salario'
    if "salario_base" not in colunas_funcionarios:
        try:
            conn.execute("ALTER TABLE funcionarios ADD COLUMN salario_base REAL DEFAULT 0.0")
            logger.info("✓ Coluna 'salario_base' adicionada em 'funcionarios'")
        except Exception as e:
            logger.debug("Erro ao adicionar 'salario_base': %s", e)

    # Adicionar colunas de almoço
    for col in ["almoco_ida", "almoco_retorno"]:
        if col not in colunas_registros:
            try:
                conn.execute(f"ALTER TABLE registros ADD COLUMN {col} TEXT")
                logger.info("✓ Coluna '%s' adicionada em 'registros'", col)
            except Exception as e:
                logger.debug("Erro ao adicionar '%s': %s", col, e)

    # Criar tabela de feriados se não existir (com coluna 'tipo' canônica)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS feriados (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT UNIQUE,
            descricao TEXT,
            tipo TEXT NOT NULL DEFAULT 'Nacional'
        )
    """)
    logger.info("✓ Tabela 'feriados' verificada/criada")
    # ✅ FIX INC 3: conn.commit() removido — get_connection() já faz commit ao sair do bloco with


def migrar_para_2_1(conn: sqlite3.Connection):
    """Migrações para versão 2.1 - Índices de performance"""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("2.1"):
        return

    logger.info("Aplicando migrações 2.1 (índices)...")

    # Índices para melhor performance
    # NOTA: escala usa coluna 'nome', não 'funcionario'
    indices = [
        "CREATE INDEX IF NOT EXISTS idx_funcionarios_nome ON funcionarios(nome)",
        "CREATE INDEX IF NOT EXISTS idx_funcionarios_status ON funcionarios(status)",
        # ✅ FIX: Removido idx_funcionarios_status_text — era idêntico a idx_funcionarios_status
        # (mesmo CREATE INDEX diferente nome, mesma coluna). Índice duplicado desperdiça espaço.
        "CREATE INDEX IF NOT EXISTS idx_registros_data ON registros(data)",
        "CREATE INDEX IF NOT EXISTS idx_registros_funcionario ON registros(nome)",
        "CREATE INDEX IF NOT EXISTS idx_registros_data_func ON registros(data, nome)",
        "CREATE INDEX IF NOT EXISTS idx_registros_func_data ON registros(nome, data)",
        "CREATE INDEX IF NOT EXISTS idx_escala_data ON escala(data)",
        "CREATE INDEX IF NOT EXISTS idx_escala_func_data ON escala(nome, data)",  # 'nome', não 'funcionario'
    ]

    for sql in indices:
        try:
            conn.execute(sql)
        except Exception as e:
            logger.debug("Erro ao criar índice: %s", e)

    logger.info("✓ Índices de performance criados")
    # ✅ FIX INC 3: conn.commit() removido — get_connection() já faz commit ao sair do bloco with


def migrar_para_2_2(conn: sqlite3.Connection):
    """Migrações para versão 2.2 - Telefone e colunas extras de funcionários"""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("2.2"):
        return

    logger.info("Aplicando migrações 2.2 (telefone e extras em funcionários)...")

    colunas_funcionarios = obter_colunas(conn, "funcionarios")

    novas_colunas = [
        ("telefone",                "TEXT",  None),
        ("cpf",                     "TEXT",  None),
        ("contratado_proprietario", "TEXT",  "''"),
        ("data_demissao",           "TEXT",  None),
        ("matricula",               "TEXT",  None),
    ]
    for col, tipo, default in novas_colunas:
        if col not in colunas_funcionarios:
            try:
                ddl = f"ALTER TABLE funcionarios ADD COLUMN {col} {tipo}"
                if default is not None:
                    ddl += f" DEFAULT {default}"
                conn.execute(ddl)
                logger.info("✓ Coluna '%s' adicionada em 'funcionarios'", col)
            except Exception as e:
                logger.debug("Erro ao adicionar '%s': %s", col, e)

    # Normaliza valores legados de contratado_proprietario
    try:
        conn.execute(
            "UPDATE funcionarios SET contratado_proprietario = 'SIM' "
            "WHERE contratado_proprietario = '1'"
        )
        conn.execute(
            "UPDATE funcionarios SET contratado_proprietario = '' "
            "WHERE contratado_proprietario = '0'"
        )
    except Exception as e:
        logger.debug("Erro ao normalizar contratado_proprietario: %s", e)

    # Cria tabelas de WhatsApp se não existirem
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS whatsapp_mensagens (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                destinatario TEXT NOT NULL,
                telefone    TEXT NOT NULL,
                mensagem    TEXT NOT NULL,
                metodo      TEXT NOT NULL DEFAULT 'web',
                status      TEXT NOT NULL DEFAULT 'pendente',
                erro        TEXT,
                data_envio  TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS whatsapp_templates (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                nome    TEXT UNIQUE NOT NULL,
                corpo   TEXT NOT NULL,
                criado_em TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        logger.info("✓ Tabelas WhatsApp criadas/verificadas")
    except Exception as e:
        logger.debug("Erro ao criar tabelas WhatsApp: %s", e)

    logger.info("✓ Migrações 2.2 aplicadas")
    # ✅ FIX INC 3: conn.commit() removido — get_connection() já faz commit ao sair do bloco with


def obter_colunas(conn: sqlite3.Connection, tabela: str) -> list:
    """Retorna lista de nomes das colunas de uma tabela"""
    try:
        cursor = conn.execute(f"PRAGMA table_info({tabela})")
        return [col[1] for col in cursor.fetchall()]
    except Exception:
        return []


def verificar_integridade():
    """Verifica a integridade do banco de dados"""
    try:
        with get_connection() as conn:
            resultado = conn.execute("PRAGMA integrity_check").fetchone()

            if resultado[0] == "ok":
                logger.info("✓ Banco de dados íntegro")
                return True
            else:
                logger.error("✗ Problema de integridade: %s", resultado[0])
                return False

    except Exception as e:
        logger.error("Erro ao verificar integridade: %s", e)
        return False


def otimizar_banco():
    """Otimiza o banco de dados (executar periodicamente).

    ✅ FIX: VACUUM não pode ser executado dentro de uma transação ativa no SQLite.
    get_connection() abre a conexão com journal_mode=WAL e mantém a transação aberta
    até o `with` sair — VACUUM emitia "cannot VACUUM from within a transaction" silenciado
    pelo except. Agora usa conexão direta com isolation_level=None (autocommit).
    ANALYZE continua sendo executado pelo mesmo caminho simples.
    """
    try:
        from config import Config as _Cfg
        _db_path = str(_Cfg.db.get_db_path())
    except Exception:
        _db_path = "ponto_funcionarios.db"

    try:
        import sqlite3 as _sqlite3
        # isolation_level=None → autocommit — único modo que permite VACUUM
        # ✅ FIX: timeout=30 adicionado — VACUUM pode bloquear se outro processo tiver lock
        conn_vac = _sqlite3.connect(_db_path, isolation_level=None, timeout=30)
        try:
            conn_vac.execute("VACUUM")
            conn_vac.execute("ANALYZE")
        finally:
            conn_vac.close()
        logger.info("✓ Banco de dados otimizado (VACUUM + ANALYZE)")
    except Exception as e:
        logger.error("Erro ao otimizar banco: %s", e)


def executar_migracoes() -> None:
    """
    Executa todas as migrações pendentes em ordem crescente de versão.
    Usa flag de módulo (_migracoes_executadas) para rodar apenas UMA VEZ
    por processo, mesmo que inicializar_banco_otimizado() seja chamada
    múltiplas vezes (comportamento normal do Streamlit).
    Também adiciona a coluna data_nascimento introduzida na v2.7.
    """
    global _migracoes_executadas
    if _migracoes_executadas:
        return

    try:
        with get_connection() as conn:
            # Garante tabela de versões
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    versao TEXT PRIMARY KEY,
                    data_aplicacao TIMESTAMP DEFAULT (datetime('now','localtime'))
                )
            """)

            # Executa migrações em ordem
            migrar_para_2_0(conn)
            migrar_para_2_1(conn)
            migrar_para_2_2(conn)
            migrar_para_2_3(conn)
            migrar_para_2_4(conn)
            migrar_para_2_5(conn)
            migrar_para_2_6(conn)

            # ── Migração 2.7: data_nascimento + melhorias ─────────────────
            versao_atual = obter_versao_atual(conn)
            if _versao_tuple(versao_atual) < _versao_tuple("2.7"):
                logger.info("Aplicando migração 2.7 (data_nascimento)...")
                cols = obter_colunas(conn, "funcionarios")
                if "data_nascimento" not in cols:
                    try:
                        conn.execute(
                            "ALTER TABLE funcionarios ADD COLUMN data_nascimento TEXT"
                        )
                        logger.info("✓ Coluna 'data_nascimento' adicionada.")
                    except Exception as e:
                        logger.debug("data_nascimento: %s", e)
                _salvar_versao(conn, "2.7")

            # ── Migração 2.8: campos do Roteiro de Admissão ──────────────
            # Colunas usadas pelo formulário de edição de funcionários
            # (rg, pis, ctps, titulo_eleitor, etc.) mas ausentes no schema.
            versao_atual = obter_versao_atual(conn)
            if _versao_tuple(versao_atual) < _versao_tuple("2.8"):
                logger.info("Aplicando migração 2.8 (campos admissão)...")
                _colunas_adm = [
                    ("rg",                        "TEXT"),
                    ("rg_uf",                     "TEXT"),
                    ("pis",                       "TEXT"),
                    ("titulo_eleitor",             "TEXT"),
                    ("zona_eleitoral",             "TEXT"),
                    ("secao_eleitoral",            "TEXT"),
                    ("grau_instrucao",             "TEXT"),
                    ("estado_civil",               "TEXT"),
                    ("ctps",                      "TEXT"),
                    ("ctps_serie",                "TEXT"),
                    ("ctps_uf",                   "TEXT"),
                    ("endereco",                  "TEXT"),
                    ("horario_trabalho",           "TEXT"),
                    ("sindicato",                 "TEXT"),
                    ("agente_nocivo",              "TEXT DEFAULT 'Não'"),
                    ("agente_nocivo_qual",         "TEXT"),
                    ("dependentes_salario_familia","INTEGER DEFAULT 0"),
                    ("reside_propriedade",         "TEXT DEFAULT 'Não'"),
                    ("tipo_salario",               "TEXT DEFAULT 'Mensal'"),
                ]
                _cols_atuais = obter_colunas(conn, "funcionarios")
                for _col, _tipo in _colunas_adm:
                    if _col not in _cols_atuais:
                        try:
                            conn.execute(
                                f"ALTER TABLE funcionarios ADD COLUMN {_col} {_tipo}"
                            )
                            logger.info("✓ Migração 2.8: coluna '%s' adicionada.", _col)
                        except Exception as _e28:
                            logger.debug("Migração 2.8 '%s': %s", _col, _e28)
                _salvar_versao(conn, "2.8")
                logger.info("✓ Migração 2.8 aplicada.")

            # ── Migração 2.9: férias fracionadas (CLT art. 134 §1º) ──────
            # Adiciona periodo_numero (1, 2 ou 3) e ciclo_inicio (data de
            # início do período aquisitivo) à tabela ferias para suportar
            # até 3 períodos por ciclo com validação de 14 dias mínimos.
            versao_atual = obter_versao_atual(conn)
            if _versao_tuple(versao_atual) < _versao_tuple("2.9"):
                logger.info("Aplicando migração 2.9 (férias fracionadas)...")
                _cols_fer = obter_colunas(conn, "ferias")
                _colunas_29 = [
                    ("periodo_numero",  "INTEGER DEFAULT 1"),
                    ("ciclo_inicio",    "TEXT DEFAULT ''"),
                ]
                for _col29, _tipo29 in _colunas_29:
                    if _col29 not in _cols_fer:
                        try:
                            conn.execute(
                                f"ALTER TABLE ferias ADD COLUMN {_col29} {_tipo29}"
                            )
                            logger.info("✓ Migração 2.9: coluna '%s' adicionada.", _col29)
                        except Exception as _e29:
                            logger.debug("Migração 2.9 '%s': %s", _col29, _e29)
                _salvar_versao(conn, "2.9")
                logger.info("✓ Migração 2.9 aplicada.")

            # ── Migração 3.0: foto do funcionário (BLOB opcional) ──────────
            if _versao_tuple(versao_atual) < _versao_tuple("3.0"):
                logger.info("Aplicando migração 3.0 (foto do funcionário)...")
                for _col30, _def30 in [
                    ("foto_bytes", "BLOB"),
                    ("foto_mime",  "TEXT DEFAULT 'image/jpeg'"),
                ]:
                    try:
                        conn.execute(
                            f"ALTER TABLE funcionarios ADD COLUMN {_col30} {_def30}"
                        )
                        logger.info("✓ Migração 3.0: coluna '%s' adicionada.", _col30)
                    except Exception as _e30:
                        logger.debug("Migração 3.0 '%s': %s", _col30, _e30)
                _salvar_versao(conn, "3.0")
                logger.info("✓ Migração 3.0 aplicada.")

            # ── Migração 3.1: índices de performance ───────────────────────
            if _versao_tuple(versao_atual) < _versao_tuple("3.1"):
                logger.info("Aplicando migração 3.1 (índices de performance)...")
                indices_31 = [
                    # Tabela mais consultada do sistema
                    ("idx_ponto_nome",        "registros_ponto(nome)"),
                    ("idx_ponto_data",        "registros_ponto(data)"),
                    ("idx_ponto_nome_data",   "registros_ponto(nome, data)"),
                    # Funcionários — filtragem por status e equipe
                    ("idx_func_nome",         "funcionarios(nome)"),
                    ("idx_func_status",       "funcionarios(status)"),
                    ("idx_func_equipe",       "funcionarios(equipe)"),
                    # Atestados
                    ("idx_atest_func",        "atestados(nome_funcionario)"),
                    ("idx_atest_data",        "atestados(data_inicio)"),
                    # Férias
                    ("idx_ferias_func",       "ferias(nome_funcionario)"),
                    ("idx_ferias_status",     "ferias(status)"),
                    # Banco de horas
                    ("idx_bh_func",           "banco_horas(nome_funcionario)"),
                    # Auditoria
                    ("idx_audit_usuario",     "audit_log(usuario)"),
                    ("idx_audit_data",        "audit_log(data_hora)"),
                ]
                for nome_idx, definicao in indices_31:
                    try:
                        conn.execute(
                            f"CREATE INDEX IF NOT EXISTS {nome_idx} ON {definicao}"
                        )
                        logger.debug("✓ Índice criado: %s", nome_idx)
                    except Exception as e:
                        logger.debug("Índice %s: %s", nome_idx, e)
                _salvar_versao(conn, "3.1")
                logger.info("✓ Migração 3.1 aplicada (%d índices).", len(indices_31))

            # ── Migração 3.2: 8 tabelas órfãs + view v_entrega_epi ─────────
            versao_atual = obter_versao_atual(conn)
            if _versao_tuple(versao_atual) < _versao_tuple("3.2"):
                logger.info("Aplicando migração 3.2 (tabelas órfãs + unificação de campos)…")

                _ddls_32 = [
                    # 1) sst_documentos (PCMSO/PGRTR/LTCAT)
                    """CREATE TABLE IF NOT EXISTS sst_documentos (
                        id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                        tipo                 TEXT    NOT NULL,
                        ano_base             INTEGER NOT NULL,
                        data_inicio          TEXT    NOT NULL,
                        data_fim             TEXT    NOT NULL,
                        responsavel_nome     TEXT    DEFAULT '',
                        responsavel_registro TEXT    DEFAULT '',
                        empresa              TEXT    DEFAULT 'IRMÃOS KITAGAWA LTDA',
                        arquivo_nome         TEXT    NOT NULL,
                        arquivo_bytes        BLOB,
                        arquivo_mime         TEXT    DEFAULT 'application/pdf',
                        tamanho_kb           REAL    DEFAULT 0,
                        data_upload          TEXT    DEFAULT (date('now')),
                        usuario_upload       TEXT    DEFAULT '',
                        observacoes          TEXT    DEFAULT ''
                    )""",
                    "CREATE INDEX IF NOT EXISTS idx_sst_tipo_ano ON sst_documentos(tipo, ano_base)",
                    # 2) pcmso_medico
                    """CREATE TABLE IF NOT EXISTS pcmso_medico (
                        id              INTEGER PRIMARY KEY AUTOINCREMENT,
                        doc_id          INTEGER REFERENCES sst_documentos(id) ON DELETE CASCADE,
                        nome_medico     TEXT,
                        crm             TEXT,
                        especialidade   TEXT DEFAULT 'Medicina do Trabalho',
                        telefone        TEXT,
                        email           TEXT,
                        vigencia_inicio TEXT,
                        vigencia_fim    TEXT
                    )""",
                    # 3) pcmso_funcoes
                    """CREATE TABLE IF NOT EXISTS pcmso_funcoes (
                        id                    INTEGER PRIMARY KEY AUTOINCREMENT,
                        doc_id                INTEGER NOT NULL,
                        funcao                TEXT    NOT NULL,
                        cbo                   TEXT    DEFAULT '',
                        setor                 TEXT    DEFAULT '',
                        total_masc            INTEGER DEFAULT 0,
                        total_fem             INTEGER DEFAULT 0,
                        riscos                TEXT    DEFAULT '[]',
                        exames                TEXT    DEFAULT '[]',
                        frequencia_meses      INTEGER DEFAULT 12,
                        tipos_exame           TEXT    DEFAULT '',
                        aposentadoria_especial TEXT   DEFAULT '',
                        FOREIGN KEY (doc_id) REFERENCES sst_documentos(id)
                    )""",
                    # 4) documentos_funcionario (arquivo digital)
                    """CREATE TABLE IF NOT EXISTS documentos_funcionario (
                        id            INTEGER PRIMARY KEY AUTOINCREMENT,
                        nome_func     TEXT    NOT NULL,
                        tipo_doc      TEXT    NOT NULL,
                        descricao     TEXT    DEFAULT '',
                        arquivo_nome  TEXT    NOT NULL,
                        arquivo_bytes BLOB    NOT NULL,
                        arquivo_mime  TEXT    DEFAULT 'application/pdf',
                        data_upload   TEXT    DEFAULT (date('now')),
                        validade      TEXT,
                        usuario_upload TEXT   DEFAULT '',
                        tamanho_kb    INTEGER DEFAULT 0
                    )""",
                    "CREATE INDEX IF NOT EXISTS idx_doc_func ON documentos_funcionario(nome_func)",
                    "CREATE INDEX IF NOT EXISTS idx_doc_func_tipo ON documentos_funcionario(nome_func, tipo_doc)",
                    # 5) cursos_nr
                    """CREATE TABLE IF NOT EXISTS cursos_nr (
                        id               INTEGER PRIMARY KEY AUTOINCREMENT,
                        nome_funcionario TEXT    NOT NULL,
                        nr_codigo        TEXT    NOT NULL,
                        nr_nome          TEXT    NOT NULL,
                        tipo_treinamento TEXT    DEFAULT 'Presencial',
                        data_realizacao  TEXT    NOT NULL,
                        data_vencimento  TEXT,
                        validade_meses   INTEGER DEFAULT 0,
                        instrutor        TEXT    DEFAULT '',
                        carga_horaria    INTEGER DEFAULT 0,
                        certificado_num  TEXT    DEFAULT '',
                        instituicao      TEXT    DEFAULT '',
                        observacao       TEXT    DEFAULT '',
                        certificado_blob BLOB,
                        certificado_mime TEXT    DEFAULT 'application/pdf',
                        certificado_nome TEXT    DEFAULT '',
                        usuario_registro TEXT    DEFAULT '',
                        data_registro    TEXT    DEFAULT (date('now')),
                        ativo            INTEGER DEFAULT 1
                    )""",
                    "CREATE INDEX IF NOT EXISTS idx_cursos_func ON cursos_nr(nome_funcionario)",
                    "CREATE INDEX IF NOT EXISTS idx_cursos_venc ON cursos_nr(data_vencimento)",
                    # 6) historico_salarial
                    """CREATE TABLE IF NOT EXISTS historico_salarial (
                        id               INTEGER PRIMARY KEY AUTOINCREMENT,
                        nome_funcionario TEXT    NOT NULL,
                        data_reajuste    TEXT    NOT NULL DEFAULT (date('now')),
                        salario_anterior REAL    NOT NULL DEFAULT 0.0,
                        salario_novo     REAL    NOT NULL DEFAULT 0.0,
                        percentual       REAL    GENERATED ALWAYS AS (
                            CASE WHEN salario_anterior > 0
                                 THEN ROUND((salario_novo - salario_anterior) / salario_anterior * 100, 2)
                                 ELSE 0.0
                            END
                        ) VIRTUAL,
                        motivo           TEXT    NOT NULL DEFAULT '',
                        observacao       TEXT    DEFAULT '',
                        responsavel      TEXT    DEFAULT '',
                        created_at       TEXT    DEFAULT (datetime('now','localtime'))
                    )""",
                    "CREATE INDEX IF NOT EXISTS idx_hist_sal_func ON historico_salarial(nome_funcionario)",
                    "CREATE INDEX IF NOT EXISTS idx_hist_sal_data ON historico_salarial(data_reajuste)",
                    # 7) historico_alteracoes (auditoria de edições em funcionários)
                    """CREATE TABLE IF NOT EXISTS historico_alteracoes (
                        id               INTEGER PRIMARY KEY AUTOINCREMENT,
                        nome_funcionario TEXT    NOT NULL,
                        campo_alterado   TEXT    NOT NULL,
                        valor_anterior   TEXT    DEFAULT '',
                        valor_novo       TEXT    DEFAULT '',
                        usuario          TEXT    DEFAULT '',
                        data_alteracao   TEXT    DEFAULT (datetime('now','localtime'))
                    )""",
                    # 8) convocacoes_urgencia
                    """CREATE TABLE IF NOT EXISTS convocacoes_urgencia (
                        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                        data_hora           TEXT,
                        equipe              TEXT,
                        mensagem            TEXT,
                        total_destinatarios INTEGER,
                        destinatarios       TEXT,
                        usuario             TEXT
                    )""",
                    "CREATE INDEX IF NOT EXISTS idx_convoc_data ON convocacoes_urgencia(data_hora)",
                    # View de compatibilidade: normaliza campo 'funcionario' → 'nome_funcionario'
                    # (entrega_epi usa 'funcionario'; todos os outros módulos usam 'nome_funcionario')
                    """CREATE VIEW IF NOT EXISTS v_entrega_epi AS
                       SELECT *, funcionario AS nome_funcionario FROM entrega_epi""",
                ]

                ok_32 = 0
                for ddl in _ddls_32:
                    try:
                        conn.execute(ddl)
                        ok_32 += 1
                    except Exception as _e32:
                        logger.debug("Migração 3.2 DDL ignorado: %s — %s",
                                     ddl.strip().split()[2] if len(ddl.split()) > 2 else "?", _e32)

                _salvar_versao(conn, "3.2")
                logger.info("✓ Migração 3.2 aplicada (%d DDLs: 8 tabelas + view + índices).", ok_32)


            # ── Migração 3.3: views de unificação das 3 tabelas de ponto ─────
            versao_atual = obter_versao_atual(conn)
            if _versao_tuple(versao_atual) < _versao_tuple("3.3"):
                logger.info("Aplicando migração 3.3 (views de unificação de ponto)…")
                _views_33 = [
                    """CREATE VIEW IF NOT EXISTS v_ponto_unificado AS
                       SELECT id, nome, data, entrada, saida,
                              COALESCE(almoco_ida, almoco_saida) AS almoco_saida,
                              almoco_retorno,
                              COALESCE(normal, h_normal, 0.0)    AS h_normal,
                              COALESCE(extra_50, h_extra_50, 0.0) AS h_extra_50,
                              COALESCE(extra_100, h_extra_100, 0.0) AS h_extra_100,
                              COALESCE(adicional_noturno, 0.0)   AS adicional_noturno,
                              total_horas,
                              COALESCE(observacao, '')             AS observacao,
                              'registros' AS origem, created_at, updated_at
                       FROM registros
                       UNION ALL
                       SELECT id, nome, data, entrada, saida,
                              almoco_ida AS almoco_saida, almoco_retorno,
                              0.0, 0.0, 0.0, 0.0, total_horas, '',
                              'ponto_registros' AS origem, created_at, updated_at
                       FROM ponto_registros
                       WHERE (nome || data) NOT IN
                             (SELECT nome || data FROM registros)
                       UNION ALL
                       SELECT id, nome, data, entrada, saida,
                              almoco_ida AS almoco_saida, almoco_retorno,
                              COALESCE(normal,0.0), COALESCE(extra_50,0.0),
                              COALESCE(extra_100,0.0), COALESCE(adicional_noturno,0.0),
                              total_horas, COALESCE(observacao,''),
                              'registros_ponto' AS origem, created_at, updated_at
                       FROM registros_ponto
                       WHERE (nome || data) NOT IN
                             (SELECT nome || data FROM registros)""",
                    """CREATE VIEW IF NOT EXISTS v_registros_ponto AS
                       SELECT id, nome, data, entrada, saida,
                              almoco_ida, almoco_retorno,
                              COALESCE(normal, 0.0)           AS normal,
                              COALESCE(extra_50, 0.0)         AS extra_50,
                              COALESCE(extra_100, 0.0)        AS extra_100,
                              COALESCE(adicional_noturno,0.0) AS adicional_noturno,
                              total_horas, COALESCE(observacao,'') AS observacao,
                              created_at, updated_at
                       FROM registros""",
                    """CREATE VIEW IF NOT EXISTS v_ponto_registros AS
                       SELECT id, nome, data, entrada,
                              almoco_ida, almoco_retorno, saida,
                              total_horas, created_at, updated_at
                       FROM registros
                       UNION ALL
                       SELECT id, nome, data, entrada,
                              almoco_ida, almoco_retorno, saida,
                              total_horas, created_at, updated_at
                       FROM ponto_registros
                       WHERE (nome || data) NOT IN
                             (SELECT nome || data FROM registros)""",
                ]
                ok_33 = 0
                for ddl in _views_33:
                    try:
                        conn.execute(ddl)
                        ok_33 += 1
                    except Exception as _e33:
                        logger.debug("Migração 3.3 view: %s", _e33)
                _salvar_versao(conn, "3.3")
                logger.info("✓ Migração 3.3 aplicada (%d views de unificação de ponto).", ok_33)

            # ── Migração 3.4: garantir nome_funcionario em tabelas legadas ────
            versao_atual = obter_versao_atual(conn)
            if _versao_tuple(versao_atual) < _versao_tuple("3.4"):
                logger.info("Aplicando migração 3.4 (garantir nome_funcionario)…")

                def _garantir_nome_func(tabela: str) -> None:
                    try:
                        cols = {r[1] for r in conn.execute(
                            f"PRAGMA table_info({tabela})"
                        ).fetchall()}
                        if not cols:
                            return
                        if "nome_funcionario" not in cols and "nome" in cols:
                            conn.execute(
                                f"ALTER TABLE {tabela} ADD COLUMN nome_funcionario TEXT"
                            )
                            conn.execute(
                                f"UPDATE {tabela} SET nome_funcionario = nome "
                                f"WHERE nome_funcionario IS NULL"
                            )
                            logger.info("✓ %s: nome → nome_funcionario copiado", tabela)
                        elif "nome_funcionario" not in cols:
                            conn.execute(
                                f"ALTER TABLE {tabela} ADD COLUMN "
                                f"nome_funcionario TEXT DEFAULT \'\'"
                            )
                    except Exception as _e34:
                        logger.debug("Migração 3.4 %s: %s", tabela, _e34)

                for _t34 in ("banco_horas", "atestados", "ferias", "ocorrencias",
                             "descontos_holerite", "fechamento_mensal"):
                    _garantir_nome_func(_t34)

                _salvar_versao(conn, "3.4")
                logger.info("✓ Migração 3.4 aplicada (nome_funcionario garantido).")

            # ── Migração 3.5 — tabelas de novos módulos ─────────────────────
            if _versao_tuple(versao_atual) < _versao_tuple("3.5"):
                conn.executescript("""
                    CREATE TABLE IF NOT EXISTS ordens_servico (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        nome_funcionario TEXT NOT NULL,
                        funcao TEXT DEFAULT '',
                        obra TEXT DEFAULT '',
                        data_emissao TEXT DEFAULT '',
                        data_assinatura TEXT DEFAULT '',
                        assinado INTEGER DEFAULT 0,
                        numero_os TEXT DEFAULT '',
                        responsavel TEXT DEFAULT '',
                        observacao TEXT DEFAULT '',
                        arquivo_nome TEXT DEFAULT '',
                        arquivo_bytes BLOB,
                        arquivo_tipo TEXT DEFAULT 'application/pdf',
                        created_at TIMESTAMP DEFAULT (datetime('now','localtime'))
                    );
                    CREATE TABLE IF NOT EXISTS guias_fgts (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        competencia TEXT NOT NULL UNIQUE,
                        identificador TEXT DEFAULT '',
                        num_trabalhadores INTEGER DEFAULT 0,
                        valor_mensal REAL DEFAULT 0.0,
                        valor_rescisorio REAL DEFAULT 0.0,
                        valor_total REAL DEFAULT 0.0,
                        vencimento TEXT DEFAULT '',
                        data_pagamento TEXT DEFAULT '',
                        pago INTEGER DEFAULT 0,
                        arquivo_nome TEXT DEFAULT '',
                        arquivo_bytes BLOB,
                        observacao TEXT DEFAULT '',
                        created_at TIMESTAMP DEFAULT (datetime('now','localtime'))
                    );
                """)
                _salvar_versao(conn, "3.5")
                logger.info("✓ Migração 3.5 aplicada (ordens_servico, guias_fgts).")

            # ── Migração 3.6: normalizar status 'ativo' → 'Ativo' ────────
            versao_atual = obter_versao_atual(conn)
            if _versao_tuple(versao_atual) < _versao_tuple("3.6"):
                logger.info("Aplicando migração 3.6 (normalização de status)...")
                try:
                    conn.execute("""
                        UPDATE funcionarios
                        SET status = 'Ativo'
                        WHERE LOWER(TRIM(status)) = 'ativo'
                          AND status != 'Ativo'
                    """)
                    logger.info("✓ Migração 3.6 aplicada (status normalizado).")
                except Exception as _e36:
                    logger.warning("Migração 3.6: %s", _e36)
                _salvar_versao(conn, "3.6")

            # ── Migração 3.7: índices de performance complementares ───────
            migrar_para_3_7(conn)

            # ── Migração 3.8: tabelas de uniformes ────────────────────────
            migrar_para_3_8(conn)

            # ── Migração 3.9: fluxo de aprovação + campo gestor_direto ───
            migrar_para_3_9(conn)

            # ── Migração 3.10: CAT (Comunicação de Acidente de Trabalho) ──
            migrar_para_3_10(conn)

            # ── Migração 3.11: Advertências e Suspensões ──────────────────
            migrar_para_3_11(conn)

            # ── Migração 3.12: Onboarding (checklist de integração) ───────
            migrar_para_3_12(conn)

            # ── Migração 3.13: Afastamentos INSS/Maternidade/Paternidade ──
            migrar_para_3_13(conn)

            # ── Migração 3.14: Folha de Pagamento Mensal ──────────────────
            migrar_para_3_14(conn)

            # ── Migração 4.0: módulos estratégicos (HR + Compliance) ──────
            migrar_para_4_0(conn)

            # ── Migração 4.1: coluna setor em funcionarios (backfill equipe) ─
            migrar_para_4_1(conn)

            # ── Migração 4.2: plano_retencao (retenção proativa) ──────────
            migrar_para_4_2(conn)

            # ── Migração 4.3: NR-31, ferramentas rastreáveis, WBGT ────────
            migrar_para_4_3(conn)

            # ── Migração 4.4: DDS — Diálogo Diário de Segurança ──────────
            migrar_para_4_4(conn)

            # ── Migração 4.5: Transporte de trabalhadores rurais NR-31 ────
            migrar_para_4_5(conn)

            # ── Migração 4.6: Pesquisa de Clima Organizacional + NPS ─────
            migrar_para_4_6(conn)

            # ── Migração 4.7: Registros app móvel + horímetro ────────────
            migrar_para_4_7(conn)

            # ── Migração 4.8: garantir entrega_epi + solicitacoes_aprovacao ──
            migrar_para_4_8(conn)

            # ── Migração 4.9: histórico de backups ───────────────────────────
            migrar_para_4_9(conn)

            # ── Migração 4.10: índice de performance em historico_alteracoes ─
            migrar_para_4_10(conn)

            # ── Migração 4.11: comunicados do RH (Portal do Colaborador) ─────
            migrar_para_4_11(conn)

            # ── Migração 4.12: documento anexado às solicitações aprovadas ───
            migrar_para_4_12(conn)

            # ── Migração 4.13: PIN e versão do link do Portal do Colaborador ─
            migrar_para_4_13(conn)

            # ── Migração 4.14: refaz visto_portal / idx_hist_usuario (pulados no Turso) ─
            migrar_para_4_14(conn)

            # ── Migração 4.15: recrutamento, vales e e-mail do funcionário ───
            migrar_para_4_15(conn)

            # ── Migração 4.16: pensão alimentícia descontada em folha ─────────
            migrar_para_4_16(conn)

            # ── Migração 4.17: documentos enviados para assinatura gov.br ─────
            migrar_para_4_17(conn)

            # ── Migração 4.18: venda de 1/3 das férias e férias coletivas ─────
            migrar_para_4_18(conn)

            # ── Migração 4.19: histórico de rescisões ─────────────────────────
            migrar_para_4_19(conn)

            # ── Migração 4.20: "Reside na Propriedade" sem o padrão 'Própria' ──
            migrar_para_4_20(conn)

        _migracoes_executadas = True
        logger.info("✓ Todas as migrações concluídas.")

    except Exception as e:
        logger.error("Erro ao executar migrações: %s", e)


# Contador de módulo para otimização periódica do banco
_contador_otimizacao: int = 0

# Função de conveniência para ser chamada no app.py
def inicializar_banco_otimizado():
    """
    Substitui todas as operações de ALTER TABLE do app.py.
    Chame esta função UMA VEZ no início do app.py.
    Usa contadores de módulo — sem dependência do Streamlit.
    """
    global _contador_otimizacao

    executar_migracoes()

    # A cada 100 execuções, otimiza o banco
    _contador_otimizacao += 1
    if _contador_otimizacao >= 100:
        otimizar_banco()
        _contador_otimizacao = 0


if __name__ == "__main__":
    # ✅ FIX: Teste sem mockar st.session_state (que não pode ser substituído)
    # Use um banco temporário e teste as funções isoladamente
    print("Testando sistema de migrações...")
    import sqlite3

    _conn_test = sqlite3.connect(":memory:")
    _conn_test.execute("""
        CREATE TABLE IF NOT EXISTS schema_version (
            versao TEXT PRIMARY KEY,
            data_aplicacao TIMESTAMP DEFAULT (datetime('now','localtime'))
        )
    """)
    versao = obter_versao_atual(_conn_test)
    print(f"Versão inicial (banco vazio): {versao}")
    if versao != "0.0":
        raise RuntimeError(f"Esperado '0.0', obtido '{versao}'")

    # Testa migração 2.0 isolada
    _conn_test.execute("CREATE TABLE IF NOT EXISTS escala (id INTEGER PRIMARY KEY, nome TEXT, data TEXT, status TEXT)")
    _conn_test.execute("CREATE TABLE IF NOT EXISTS funcionarios (id INTEGER PRIMARY KEY, nome TEXT)")
    _conn_test.execute("CREATE TABLE IF NOT EXISTS registros (id INTEGER PRIMARY KEY, nome TEXT, data TEXT)")
    migrar_para_2_0(_conn_test)
    print("Migrações 2.0 testadas com sucesso!")

    _conn_test.close()
    print("Todos os testes de migração passaram.")


def migrar_para_3_7(conn: sqlite3.Connection) -> None:
    """
    Migração 3.7 — Índices de performance complementares.

    Adiciona índices ausentes identificados na auditoria de profissionalismo
    de jun/2026. Todos os CREATE INDEX usam IF NOT EXISTS — idempotentes.

    Índices criados:
        funcionarios(data_admissao)   → cálculos CLT (aviso prévio, FGTS)
        funcionarios(data_nascimento) → dashboard de aniversariantes do mês
        ferias(data_fim)              → alertas de férias a vencer
        ferias(status)                → filtros de aprovação
        ocorrencias(tipo)             → filtros por tipo de ocorrência
        ocorrencias(status)           → filtros por status ativo/cancelado

    Nota sobre NOT NULL e CHECK em SQLite:
        SQLite não suporta ALTER COLUMN para adicionar NOT NULL ou CHECK em
        colunas já existentes sem recriar a tabela. As proteções equivalentes
        já existem em código (COALESCE em salario_base; validação de enum em UI).
        Uma migração futura que justifique o risco pode recriar as tabelas.
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("3.7"):
        return

    logger.info("Aplicando migração 3.7 (índices de performance complementares)...")

    _indices = [
        # Funcionários: datas usadas em cálculos trabalhistas e dashboard
        ("idx_func_data_admissao",   "funcionarios(data_admissao)"),
        ("idx_func_data_nascimento", "funcionarios(data_nascimento)"),
        # Férias: filtros por período e status
        ("idx_ferias_data_fim",      "ferias(data_fim)"),
        ("idx_ferias_status",        "ferias(status)"),
        # Ocorrências: filtros por tipo e status (consultas frequentes)
        ("idx_oco_tipo",             "ocorrencias(tipo)"),
        ("idx_oco_status",           "ocorrencias(status)"),
    ]

    ok = 0
    for nome_idx, definicao in _indices:
        try:
            conn.execute(f"CREATE INDEX IF NOT EXISTS {nome_idx} ON {definicao}")
            logger.debug("✓ Índice criado: %s", nome_idx)
            ok += 1
        except Exception as _e:
            logger.debug("Índice %s (pode já existir ou tabela ausente): %s", nome_idx, _e)

    _salvar_versao(conn, "3.7")
    logger.info("✓ Migração 3.7 concluída (%d/%d índices aplicados).", ok, len(_indices))


def migrar_para_3_8(conn: sqlite3.Connection) -> None:
    """
    Migração 3.8 — Tabelas de gestão de uniformes.

    Cria:
        catalogo_uniformes  — catálogo de peças (tipo, estoque, vida útil)
        entrega_uniforme    — histórico de entrega por funcionário

    Índices:
        idx_entrega_unif_func (entrega_uniforme.funcionario)
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("3.8"):
        return

    logger.info("Aplicando migração 3.8 (tabelas de uniformes)...")

    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS catalogo_uniformes (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                nome            TEXT    NOT NULL,
                tipo            TEXT    NOT NULL DEFAULT 'Outros',
                descricao       TEXT    DEFAULT '',
                estoque         INTEGER DEFAULT 0,
                estoque_minimo  INTEGER DEFAULT 2,
                vida_util_meses INTEGER DEFAULT 6,
                ativo           INTEGER DEFAULT 1,
                created_at      TEXT    DEFAULT (datetime('now','localtime')),
                updated_at      TEXT    DEFAULT (datetime('now','localtime'))
            );

            CREATE TABLE IF NOT EXISTS entrega_uniforme (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario     TEXT    NOT NULL,
                uniforme_id     INTEGER NOT NULL,
                tamanho         TEXT    DEFAULT '',
                quantidade      INTEGER DEFAULT 1,
                data_entrega    TEXT    NOT NULL,
                data_renovacao  TEXT    DEFAULT '',
                responsavel     TEXT    DEFAULT '',
                observacao      TEXT    DEFAULT '',
                devolvido       INTEGER DEFAULT 0,
                data_devolucao  TEXT    DEFAULT '',
                created_at      TEXT    DEFAULT (datetime('now','localtime'))
            );

            CREATE INDEX IF NOT EXISTS idx_entrega_unif_func
                ON entrega_uniforme (funcionario);
        """)
        _salvar_versao(conn, "3.8")
        logger.info("✓ Migração 3.8 concluída (tabelas de uniformes).")
    except Exception as e:
        logger.warning("Migração 3.8: %s", e)


def migrar_para_3_9(conn: sqlite3.Connection) -> None:
    """
    Migração 3.9 — Fluxo de aprovação de solicitações RH + campo organograma.

    Cria:
        solicitacoes_aprovacao — Solicitações de férias / hora extra / abono / troca de escala
            Índices: status, funcionario, gestor

    Altera:
        funcionarios — Adiciona coluna gestor_direto TEXT DEFAULT ''
                       (usado pelo organograma para hierarquia real)
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("3.9"):
        return

    logger.info("Aplicando migração 3.9 (fluxo de aprovação + organograma)...")

    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS solicitacoes_aprovacao (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo          TEXT NOT NULL,
                funcionario   TEXT NOT NULL,
                gestor        TEXT,
                status        TEXT NOT NULL DEFAULT 'pendente',
                dados_json    TEXT NOT NULL DEFAULT '{}',
                observacao    TEXT DEFAULT '',
                criado_em     TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                resolvido_em  TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_aprov_status
                ON solicitacoes_aprovacao (status);
            CREATE INDEX IF NOT EXISTS idx_aprov_funcionario
                ON solicitacoes_aprovacao (funcionario);
            CREATE INDEX IF NOT EXISTS idx_aprov_gestor
                ON solicitacoes_aprovacao (gestor);
        """)
        # ALTER TABLE não é transacional em SQLite — executado separadamente
        try:
            conn.execute("ALTER TABLE funcionarios ADD COLUMN gestor_direto TEXT DEFAULT ''")
        except Exception:
            pass  # coluna já existe
        _salvar_versao(conn, "3.9")
        logger.info("✓ Migração 3.9 concluída (aprovações + gestor_direto).")
    except Exception as e:
        logger.warning("Migração 3.9: %s", e)


def migrar_para_3_10(conn: sqlite3.Connection) -> None:
    """
    Migração 3.10 — CAT (Comunicação de Acidente de Trabalho).

    Cria:
        cat_registros — Registro de acidentes do trabalho (Lei 8.213/91, Art. 22)
            Índices: funcionario, data_acidente, status
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("3.10"):
        return

    logger.info("Aplicando migração 3.10 (CAT — Comunicação de Acidente de Trabalho)...")

    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS cat_registros (
                id                      INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo_cat                TEXT    NOT NULL DEFAULT 'Inicial',
                funcionario             TEXT    NOT NULL,
                cargo                   TEXT    DEFAULT '',
                setor                   TEXT    DEFAULT '',
                data_admissao           TEXT    DEFAULT '',
                salario_base            REAL    DEFAULT 0,
                pis_nis                 TEXT    DEFAULT '',
                tipo_acidente           TEXT    NOT NULL DEFAULT 'Típico — ocorrido no trabalho',
                data_acidente           TEXT    NOT NULL,
                hora_acidente           TEXT    DEFAULT '',
                local_acidente          TEXT    DEFAULT '',
                descricao               TEXT    NOT NULL DEFAULT '',
                parte_corpo             TEXT    DEFAULT '',
                agente_causador         TEXT    DEFAULT '',
                houve_afastamento       INTEGER NOT NULL DEFAULT 0,
                data_inicio_afastamento TEXT    DEFAULT '',
                dias_afastamento        INTEGER DEFAULT 0,
                obito                   INTEGER NOT NULL DEFAULT 0,
                cid                     TEXT    DEFAULT '',
                diagnostico             TEXT    DEFAULT '',
                local_atendimento       TEXT    DEFAULT '',
                medico_nome             TEXT    DEFAULT '',
                crm_medico              TEXT    DEFAULT '',
                status                  TEXT    NOT NULL DEFAULT 'registrada',
                numero_cat              TEXT    DEFAULT '',
                registrado_por          TEXT    DEFAULT '',
                criado_em               TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
                observacoes             TEXT    DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_cat_funcionario
                ON cat_registros (funcionario);
            CREATE INDEX IF NOT EXISTS idx_cat_data
                ON cat_registros (data_acidente);
            CREATE INDEX IF NOT EXISTS idx_cat_status
                ON cat_registros (status);
        """)
        _salvar_versao(conn, "3.10")
        logger.info("✓ Migração 3.10 concluída (cat_registros).")
    except Exception as e:
        logger.warning("Migração 3.10: %s", e)


def migrar_para_3_11(conn: sqlite3.Connection) -> None:
    """Migração 3.11 — Advertências e Suspensões disciplinares."""
    if _versao_tuple(obter_versao_atual(conn)) >= _versao_tuple("3.11"):
        return
    logger.info("Aplicando migração 3.11 (advertencias)...")
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS advertencias (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo                TEXT    NOT NULL DEFAULT 'Advertência Escrita',
                funcionario         TEXT    NOT NULL,
                cargo               TEXT    DEFAULT '',
                setor               TEXT    DEFAULT '',
                data_ocorrencia     TEXT    NOT NULL,
                motivo              TEXT    NOT NULL DEFAULT '',
                descricao           TEXT    NOT NULL DEFAULT '',
                dias_suspensao      INTEGER DEFAULT 0,
                testemunha_1        TEXT    DEFAULT '',
                testemunha_2        TEXT    DEFAULT '',
                status              TEXT    NOT NULL DEFAULT 'ativa',
                registrado_por      TEXT    DEFAULT '',
                observacoes         TEXT    DEFAULT '',
                criado_em           TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE INDEX IF NOT EXISTS idx_adv_funcionario ON advertencias (funcionario);
            CREATE INDEX IF NOT EXISTS idx_adv_status ON advertencias (status);
            CREATE INDEX IF NOT EXISTS idx_adv_data ON advertencias (data_ocorrencia);
        """)
        _salvar_versao(conn, "3.11")
        logger.info("✓ Migração 3.11 concluída (advertencias).")
    except Exception as e:
        logger.warning("Migração 3.11: %s", e)


def migrar_para_3_12(conn: sqlite3.Connection) -> None:
    """Migração 3.12 — Onboarding: checklist de integração de novos funcionários."""
    if _versao_tuple(obter_versao_atual(conn)) >= _versao_tuple("3.12"):
        return
    logger.info("Aplicando migração 3.12 (onboarding_tarefas)...")
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS onboarding_tarefas (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario TEXT    NOT NULL,
                tarefa      TEXT    NOT NULL,
                categoria   TEXT    NOT NULL DEFAULT 'Geral',
                responsavel TEXT    DEFAULT 'RH',
                prazo       TEXT    DEFAULT '',
                concluido   INTEGER NOT NULL DEFAULT 0,
                observacoes TEXT    DEFAULT '',
                criado_em   TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE INDEX IF NOT EXISTS idx_ob_funcionario ON onboarding_tarefas (funcionario);
            CREATE INDEX IF NOT EXISTS idx_ob_concluido ON onboarding_tarefas (concluido);
        """)
        _salvar_versao(conn, "3.12")
        logger.info("✓ Migração 3.12 concluída (onboarding_tarefas).")
    except Exception as e:
        logger.warning("Migração 3.12: %s", e)


def migrar_para_3_13(conn: sqlite3.Connection) -> None:
    """Migração 3.13 — Afastamentos INSS, Maternidade e Paternidade."""
    if _versao_tuple(obter_versao_atual(conn)) >= _versao_tuple("3.13"):
        return
    logger.info("Aplicando migração 3.13 (afastamentos_inss)...")
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS afastamentos_inss (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario         TEXT    NOT NULL,
                cargo               TEXT    DEFAULT '',
                setor               TEXT    DEFAULT '',
                tipo                TEXT    NOT NULL,
                cid                 TEXT    DEFAULT '',
                data_inicio         TEXT    NOT NULL,
                data_fim            TEXT    DEFAULT '',
                dias_afastamento    INTEGER DEFAULT 0,
                protocolo_inss      TEXT    DEFAULT '',
                status              TEXT    NOT NULL DEFAULT 'em_andamento',
                motivo              TEXT    DEFAULT '',
                salario_base        REAL    DEFAULT 0,
                registrado_por      TEXT    DEFAULT '',
                observacoes         TEXT    DEFAULT '',
                criado_em           TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE INDEX IF NOT EXISTS idx_af_funcionario ON afastamentos_inss (funcionario);
            CREATE INDEX IF NOT EXISTS idx_af_status ON afastamentos_inss (status);
            CREATE INDEX IF NOT EXISTS idx_af_data ON afastamentos_inss (data_inicio);
        """)
        _salvar_versao(conn, "3.13")
        logger.info("✓ Migração 3.13 concluída (afastamentos_inss).")
    except Exception as e:
        logger.warning("Migração 3.13: %s", e)


def migrar_para_3_14(conn: sqlite3.Connection) -> None:
    """Migração 3.14 — Folha de Pagamento Mensal automatizada."""
    if _versao_tuple(obter_versao_atual(conn)) >= _versao_tuple("3.14"):
        return
    logger.info("Aplicando migração 3.14 (folha_mensal)...")
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS folha_mensal (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario     TEXT    NOT NULL,
                mes             INTEGER NOT NULL,
                ano             INTEGER NOT NULL,
                salario_base    REAL    NOT NULL DEFAULT 0,
                proventos_json  TEXT    DEFAULT '{}',
                descontos_json  TEXT    DEFAULT '{}',
                fgts            REAL    DEFAULT 0,
                liquido         REAL    NOT NULL DEFAULT 0,
                status          TEXT    NOT NULL DEFAULT 'rascunho',
                registrado_por  TEXT    DEFAULT '',
                observacoes     TEXT    DEFAULT '',
                criado_em       TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
                UNIQUE(funcionario, mes, ano)
            );
            CREATE INDEX IF NOT EXISTS idx_fm_funcionario ON folha_mensal (funcionario);
            CREATE INDEX IF NOT EXISTS idx_fm_periodo ON folha_mensal (ano, mes);
            CREATE INDEX IF NOT EXISTS idx_fm_status ON folha_mensal (status);
        """)
        _salvar_versao(conn, "3.14")
        logger.info("✓ Migração 3.14 concluída (folha_mensal).")
    except Exception as e:
        logger.warning("Migração 3.14: %s", e)


def migrar_para_2_7(conn: sqlite3.Connection) -> None:
    """
    Migração 2.7 — Rastreamento de CNH dos funcionários.

    Cria a tabela `cnh_funcionarios` para armazenar dados da Carteira Nacional
    de Habilitação, incluindo validade, categoria e alertas automáticos.

    Tabela criada:
        cnh_funcionarios(
            id, nome_funcionario, numero_registro, categoria,
            validade, data_emissao, primeira_habilitacao,
            arquivo_nome, arquivo_bytes, arquivo_tipo,
            observacao, created_at, updated_at
        )

    Índices:
        • idx_cnh_nome (nome_funcionario)
        • idx_cnh_validade (validade)  ← usado pelo dashboard de alertas
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("2.7"):
        return

    logger.info("Aplicando migração 2.7 (tabela cnh_funcionarios)...")

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS cnh_funcionarios (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario    TEXT    NOT NULL,
            numero_registro     TEXT    DEFAULT '',
            categoria           TEXT    DEFAULT '',
            validade            TEXT    DEFAULT '',
            data_emissao        TEXT    DEFAULT '',
            primeira_habilitacao TEXT   DEFAULT '',
            arquivo_nome        TEXT    DEFAULT '',
            arquivo_bytes       BLOB,
            arquivo_tipo        TEXT    DEFAULT 'application/pdf',
            observacao          TEXT    DEFAULT '',
            created_at          TIMESTAMP DEFAULT (datetime('now','localtime')),
            updated_at          TIMESTAMP DEFAULT (datetime('now','localtime')),
            UNIQUE(nome_funcionario)
        );

        CREATE INDEX IF NOT EXISTS idx_cnh_nome
            ON cnh_funcionarios (nome_funcionario);

        CREATE INDEX IF NOT EXISTS idx_cnh_validade
            ON cnh_funcionarios (validade);
    """)

    _salvar_versao(conn, "2.7")
    logger.info("Migração 2.7 concluída.")


def migrar_para_4_0(conn: sqlite3.Connection) -> None:
    """Migração 4.0 — Módulos estratégicos de RH e Compliance.

    Tabelas adicionadas:
        plano_sucessao, plano_cargos, avaliacao_ciclos, avaliacao_respostas,
        pdi, pdi_acoes, nine_box_potencial, contratos_rh, agenda_exames,
        webhooks_config, webhooks_log.
    Colunas adicionadas em funcionarios:
        pcd (INTEGER DEFAULT 0), tipo_cota (TEXT DEFAULT ''),
        pis_pasep (TEXT DEFAULT ''), agencia_banco (TEXT DEFAULT ''),
        conta_banco (TEXT DEFAULT ''), banco_codigo (TEXT DEFAULT ''),
        categoria_esocial (TEXT DEFAULT '01'), cbo (TEXT DEFAULT ''),
        matricula (TEXT DEFAULT '').
    """
    if _versao_tuple(obter_versao_atual(conn)) >= _versao_tuple("4.0"):
        return
    logger.info("Aplicando migração 4.0 (módulos estratégicos RH+Compliance)...")
    try:
        conn.executescript("""
            -- Plano de Sucessão
            CREATE TABLE IF NOT EXISTS plano_sucessao (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                cargo_critico   TEXT NOT NULL,
                titular         TEXT NOT NULL,
                substituto      TEXT NOT NULL,
                prontidao       TEXT NOT NULL DEFAULT 'pronto_12m',
                observacoes     TEXT DEFAULT '',
                registrado_por  TEXT DEFAULT '',
                criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                UNIQUE(cargo_critico, titular, substituto)
            );

            -- Plano de Cargos e Salários
            CREATE TABLE IF NOT EXISTS plano_cargos (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                cargo       TEXT NOT NULL UNIQUE,
                nivel       TEXT NOT NULL DEFAULT 'operacional',
                faixa_min   REAL NOT NULL DEFAULT 0,
                faixa_mid   REAL NOT NULL DEFAULT 0,
                faixa_max   REAL NOT NULL DEFAULT 0,
                cbo         TEXT DEFAULT '',
                descricao   TEXT DEFAULT '',
                criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );

            -- Avaliação de Desempenho 360°
            CREATE TABLE IF NOT EXISTS avaliacao_ciclos (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                nome            TEXT NOT NULL,
                periodo         TEXT NOT NULL,
                status          TEXT NOT NULL DEFAULT 'aberto',
                perguntas_json  TEXT DEFAULT '[]',
                criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS avaliacao_respostas (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                ciclo_id        INTEGER NOT NULL REFERENCES avaliacao_ciclos(id),
                avaliado        TEXT NOT NULL,
                avaliador       TEXT NOT NULL,
                tipo            TEXT NOT NULL DEFAULT 'gestor',
                respostas_json  TEXT DEFAULT '{}',
                nota_geral      REAL DEFAULT 0,
                comentarios     TEXT DEFAULT '',
                criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                UNIQUE(ciclo_id, avaliado, avaliador)
            );

            -- PDI
            CREATE TABLE IF NOT EXISTS pdi (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario     TEXT NOT NULL,
                ciclo           TEXT NOT NULL DEFAULT '',
                objetivo_geral  TEXT NOT NULL,
                prazo           TEXT NOT NULL,
                status          TEXT NOT NULL DEFAULT 'em_andamento',
                gestor          TEXT DEFAULT '',
                criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS pdi_acoes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                pdi_id      INTEGER NOT NULL REFERENCES pdi(id),
                descricao   TEXT NOT NULL,
                responsavel TEXT DEFAULT '',
                prazo       TEXT DEFAULT '',
                status      TEXT NOT NULL DEFAULT 'pendente',
                criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );

            -- 9-Box
            CREATE TABLE IF NOT EXISTS nine_box_potencial (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario TEXT NOT NULL UNIQUE,
                potencial   REAL NOT NULL DEFAULT 3,
                observacoes TEXT DEFAULT '',
                avaliado_em TEXT DEFAULT ''
            );

            -- Gestão de Contratos
            CREATE TABLE IF NOT EXISTS contratos_rh (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario     TEXT NOT NULL,
                tipo            TEXT NOT NULL DEFAULT 'clt_experiencia',
                data_inicio     TEXT NOT NULL,
                data_fim        TEXT,
                valor_mensal    REAL DEFAULT 0,
                objeto          TEXT DEFAULT '',
                renovacao_auto  INTEGER DEFAULT 0,
                status          TEXT NOT NULL DEFAULT 'ativo',
                registrado_por  TEXT DEFAULT '',
                observacoes     TEXT DEFAULT '',
                criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE INDEX IF NOT EXISTS idx_contratos_func ON contratos_rh (funcionario);
            CREATE INDEX IF NOT EXISTS idx_contratos_venc ON contratos_rh (data_fim);

            -- Agenda de Exames Ocupacionais
            CREATE TABLE IF NOT EXISTS agenda_exames (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario     TEXT NOT NULL,
                tipo_exame      TEXT NOT NULL DEFAULT 'periodico',
                data_ultimo     TEXT,
                data_prevista   TEXT,
                data_realizado  TEXT,
                status          TEXT NOT NULL DEFAULT 'pendente',
                medico          TEXT DEFAULT '',
                resultado       TEXT DEFAULT '',
                arquivo_nome    TEXT DEFAULT '',
                arquivo_bytes   BLOB,
                observacoes     TEXT DEFAULT '',
                registrado_por  TEXT DEFAULT '',
                criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE INDEX IF NOT EXISTS idx_agenda_func ON agenda_exames (funcionario);
            CREATE INDEX IF NOT EXISTS idx_agenda_prev ON agenda_exames (data_prevista);

            -- Benefícios VT/VA/VR
            CREATE TABLE IF NOT EXISTS beneficios_tipos (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                nome        TEXT NOT NULL UNIQUE,
                tipo        TEXT NOT NULL DEFAULT 'va',
                valor_dia   REAL NOT NULL DEFAULT 0,
                operadora   TEXT DEFAULT '',
                ativo       INTEGER DEFAULT 1,
                criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS beneficio_funcionario (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario     TEXT NOT NULL,
                tipo_id         INTEGER NOT NULL REFERENCES beneficios_tipos(id),
                dias_uteis_mes  INTEGER DEFAULT 22,
                percentual_desc REAL DEFAULT 0,
                ativo           INTEGER DEFAULT 1,
                data_inicio     TEXT DEFAULT '',
                observacoes     TEXT DEFAULT '',
                criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                UNIQUE(funcionario, tipo_id)
            );

            -- Webhooks
            CREATE TABLE IF NOT EXISTS webhooks_config (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                nome        TEXT NOT NULL UNIQUE,
                url         TEXT NOT NULL,
                evento      TEXT NOT NULL,
                ativo       INTEGER DEFAULT 1,
                secret      TEXT DEFAULT '',
                criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS webhooks_log (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                webhook_id      INTEGER,
                evento          TEXT NOT NULL,
                payload_json    TEXT DEFAULT '{}',
                status_code     INTEGER,
                resposta        TEXT DEFAULT '',
                criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );
        """)

        # Colunas novas em funcionarios (ADD COLUMN IF NOT EXISTS simulado)
        _cols_f = obter_colunas(conn, "funcionarios")
        _novas_func = [
            ("pcd",               "INTEGER DEFAULT 0"),
            ("tipo_cota",         "TEXT DEFAULT ''"),
            ("pis_pasep",         "TEXT DEFAULT ''"),
            ("agencia_banco",     "TEXT DEFAULT ''"),
            ("conta_banco",       "TEXT DEFAULT ''"),
            ("banco_codigo",      "TEXT DEFAULT ''"),
            ("categoria_esocial", "TEXT DEFAULT '01'"),
            ("cbo",               "TEXT DEFAULT ''"),
            ("matricula",         "TEXT DEFAULT ''"),
            ("telefone",          "TEXT DEFAULT ''"),
        ]
        for _col, _def in _novas_func:
            if _col not in _cols_f:
                try:
                    conn.execute(f"ALTER TABLE funcionarios ADD COLUMN {_col} {_def}")
                    logger.info("✓ Migração 4.0: coluna 'funcionarios.%s' adicionada.", _col)
                except Exception as _ec:
                    logger.debug("Migração 4.0 col %s: %s", _col, _ec)

        _salvar_versao(conn, "4.0")
        logger.info("✓ Migração 4.0 concluída (módulos estratégicos RH+Compliance).")
    except Exception as e:
        logger.warning("Migração 4.0: %s", e)


def migrar_para_4_1(conn) -> None:
    """Adiciona coluna `setor` a funcionarios; backfill de `equipe`."""
    _cols_f = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
    if "setor" not in _cols_f:
        conn.execute("ALTER TABLE funcionarios ADD COLUMN setor TEXT DEFAULT ''")
        if "equipe" in _cols_f:
            conn.execute(
                "UPDATE funcionarios SET setor = COALESCE(equipe, '') WHERE setor IS NULL OR setor = ''"
            )
        logger.info("✓ Migração 4.1: coluna 'funcionarios.setor' adicionada.")
    _salvar_versao(conn, "4.1")
    logger.info("✓ Migração 4.1 concluída.")


def migrar_para_4_2(conn) -> None:
    """Cria tabela plano_retencao para retenção proativa de talentos."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS plano_retencao (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario  TEXT NOT NULL,
            acao         TEXT NOT NULL,
            tipo         TEXT NOT NULL DEFAULT 'conversa',
            prazo        TEXT DEFAULT '',
            responsavel  TEXT DEFAULT '',
            status       TEXT NOT NULL DEFAULT 'pendente'
                             CHECK(status IN ('pendente','em_andamento','concluido','cancelado')),
            score_antes  REAL DEFAULT 0,
            score_depois REAL,
            observacoes  TEXT DEFAULT '',
            criado_em    TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            resolvido_em TEXT
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_plano_ret_func   ON plano_retencao(funcionario)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_plano_ret_status ON plano_retencao(status)"
    )
    _salvar_versao(conn, "4.2")
    logger.info("✓ Migração 4.2 concluída (plano_retencao).")


def migrar_para_4_3(conn: sqlite3.Connection) -> None:
    """Cria tabelas para NR-31 checklist, ferramentas rastreáveis e monitoramento WBGT."""
    # ── NR-31 checklist ──────────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS nr31_checklist (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            data        TEXT NOT NULL,
            turno       TEXT NOT NULL DEFAULT 'Manhã',
            frente      TEXT DEFAULT '',
            responsavel TEXT NOT NULL,
            item_codigo TEXT NOT NULL,
            conforme    TEXT NOT NULL DEFAULT 'N/A'
                        CHECK(conforme IN ('Conforme','Não Conforme','N/A')),
            observacao  TEXT DEFAULT '',
            criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_nr31_data ON nr31_checklist(data)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_nr31_resp ON nr31_checklist(responsavel)")

    # ── Ferramentas rastreáveis (facões numerados NR-31) ─────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ferramentas (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            numero            TEXT NOT NULL UNIQUE,
            tipo              TEXT NOT NULL DEFAULT 'Facão de Corte',
            marca             TEXT DEFAULT '',
            data_compra       TEXT DEFAULT '',
            status            TEXT NOT NULL DEFAULT 'Disponível',
            condicao          TEXT DEFAULT 'Boa',
            funcionario_atual TEXT DEFAULT NULL,
            observacoes       TEXT DEFAULT '',
            criado_em         TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ferramentas_historico (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            ferramenta_id     INTEGER NOT NULL REFERENCES ferramentas(id),
            ferramenta_numero TEXT NOT NULL,
            funcionario       TEXT NOT NULL,
            data_entrega      TEXT NOT NULL,
            data_devolucao    TEXT DEFAULT NULL,
            condicao_saida    TEXT DEFAULT 'Boa',
            condicao_retorno  TEXT DEFAULT NULL,
            registrado_por    TEXT DEFAULT '',
            observacoes       TEXT DEFAULT '',
            criado_em         TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ferr_numero ON ferramentas(numero)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ferr_status ON ferramentas(status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ferrhist_func ON ferramentas_historico(funcionario)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ferrhist_id ON ferramentas_historico(ferramenta_id)")

    # ── Monitoramento de calor WBGT (NR-15 Anexo 3) ─────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS monitoramento_calor (
            id                      INTEGER PRIMARY KEY AUTOINCREMENT,
            data                    TEXT NOT NULL,
            hora                    TEXT NOT NULL,
            local                   TEXT NOT NULL DEFAULT 'Campo',
            regime_trabalho         TEXT NOT NULL DEFAULT 'Pesado',
            temperatura_bulbo_seco  REAL NOT NULL DEFAULT 0,
            temperatura_bulbo_umido REAL NOT NULL,
            temperatura_globo       REAL NOT NULL,
            com_radiacao_solar      INTEGER NOT NULL DEFAULT 1,
            wbgt                    REAL NOT NULL,
            limite_nr15             REAL NOT NULL,
            status                  TEXT NOT NULL,
            regime_recomendado      TEXT DEFAULT '',
            operador                TEXT DEFAULT '',
            criado_em               TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_wbgt_data ON monitoramento_calor(data)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_wbgt_status ON monitoramento_calor(status)")

    _salvar_versao(conn, "4.3")
    logger.info("✓ Migração 4.3 concluída (nr31_checklist, ferramentas, monitoramento_calor).")


def migrar_para_4_5(conn: sqlite3.Connection) -> None:
    """Cria tabelas transporte_veiculos e transporte_viagens — NR-31 art. 28."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transporte_veiculos (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            placa            TEXT NOT NULL UNIQUE,
            tipo             TEXT NOT NULL DEFAULT 'Ônibus rural',
            marca_modelo     TEXT DEFAULT '',
            capacidade       INTEGER NOT NULL DEFAULT 1,
            motorista        TEXT DEFAULT '',
            data_vistoria    TEXT DEFAULT '',
            validade_vistoria TEXT DEFAULT '',
            ativo            INTEGER DEFAULT 1,
            observacoes      TEXT DEFAULT '',
            criado_em        TEXT DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transporte_viagens (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            data             TEXT NOT NULL,
            veiculo_id       INTEGER NOT NULL,
            origem           TEXT DEFAULT '',
            destino          TEXT DEFAULT '',
            horario_saida    TEXT DEFAULT '',
            horario_retorno  TEXT DEFAULT '',
            passageiros      TEXT NOT NULL DEFAULT '[]',
            motorista        TEXT DEFAULT '',
            km_inicial       REAL DEFAULT 0,
            km_final         REAL DEFAULT 0,
            observacoes      TEXT DEFAULT '',
            criado_por       TEXT DEFAULT '',
            criado_em        TEXT DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (veiculo_id) REFERENCES transporte_veiculos(id)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_transp_viagem_data ON transporte_viagens(data)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_transp_viagem_veiculo ON transporte_viagens(veiculo_id)")
    _salvar_versao(conn, "4.5")
    logger.info("✓ Migração 4.5 concluída (transporte NR-31).")


def migrar_para_4_6(conn: sqlite3.Connection) -> None:
    """Cria tabelas para Pesquisa de Clima Organizacional + NPS."""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.6"):
        return

    conn.execute("""
        CREATE TABLE IF NOT EXISTS pesquisa_clima (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo       TEXT NOT NULL,
            descricao    TEXT DEFAULT '',
            tipo         TEXT NOT NULL DEFAULT 'nps_clima',
            data_inicio  TEXT NOT NULL,
            data_fim     TEXT NOT NULL,
            status       TEXT NOT NULL DEFAULT 'rascunho',
            criado_em    TEXT DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pesquisa_questoes (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            pesquisa_id INTEGER NOT NULL,
            texto       TEXT NOT NULL,
            tipo        TEXT NOT NULL DEFAULT 'escala5',
            opcoes_json TEXT DEFAULT '[]',
            obrigatoria INTEGER DEFAULT 1,
            ordem       INTEGER DEFAULT 1,
            FOREIGN KEY (pesquisa_id) REFERENCES pesquisa_clima(id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pesquisa_respostas (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            pesquisa_id INTEGER NOT NULL,
            questao_id  INTEGER NOT NULL,
            respondente TEXT NOT NULL,
            resposta    TEXT NOT NULL DEFAULT '',
            criado_em   TEXT DEFAULT (datetime('now','localtime')),
            UNIQUE (questao_id, respondente),
            FOREIGN KEY (pesquisa_id) REFERENCES pesquisa_clima(id),
            FOREIGN KEY (questao_id) REFERENCES pesquisa_questoes(id)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pesq_resp_pesquisa ON pesquisa_respostas(pesquisa_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pesq_resp_questao  ON pesquisa_respostas(questao_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pesq_questao_pid   ON pesquisa_questoes(pesquisa_id)")
    _salvar_versao(conn, "4.6")
    logger.info("✓ Migração 4.6 concluída (pesquisa_clima, pesquisa_questoes, pesquisa_respostas).")


def migrar_para_4_7(conn: sqlite3.Connection) -> None:
    """Cria tabela registros_app — ponto + leituras de máquina/horímetro enviados pelo app móvel."""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.7"):
        return

    conn.execute("""
        CREATE TABLE IF NOT EXISTS registros_app (
            id          TEXT PRIMARY KEY,
            nome        TEXT NOT NULL,
            tipo        TEXT NOT NULL,
            timestamp   TEXT NOT NULL,
            propriedade TEXT DEFAULT '',
            servico     TEXT DEFAULT '',
            maquina     TEXT DEFAULT '',
            frente      TEXT DEFAULT '',
            horimetro   TEXT DEFAULT '',
            origem      TEXT DEFAULT 'app',
            recebido_em TEXT DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_regapp_nome      ON registros_app(nome)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_regapp_timestamp ON registros_app(timestamp)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_regapp_maquina   ON registros_app(maquina)")
    _salvar_versao(conn, "4.7")
    logger.info("✓ Migração 4.7 concluída (registros_app — ponto móvel + horímetro).")


def migrar_para_4_8(conn: sqlite3.Connection) -> None:
    """Garante tabelas ausentes no cloud: entrega_epi, solicitacoes_aprovacao, transporte_veiculos/viagens.

    Tabelas criadas em migrações 3.x/4.x que ficaram ausentes em bancos
    cloud onde schema_version já estava >= à versão que as criou,
    fazendo o bloco de migrações ser pulado.

    NÃO pode ter guard por versão: seu propósito é justamente consertar
    bancos cujo schema_version já está adiantado (>= 4.8) mas com tabelas
    ausentes. Todos os DDLs abaixo são CREATE ... IF NOT EXISTS (idempotentes).
    """
    # ── entrega_epi (criada originalmente por epi_db._criar_tabelas) ──────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS entrega_epi (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario    TEXT    NOT NULL,
            epi_id         INTEGER NOT NULL,
            tamanho        TEXT    DEFAULT '',
            quantidade     INTEGER DEFAULT 1,
            data_entrega   TEXT    NOT NULL,
            data_validade  TEXT    DEFAULT '',
            devolvido      INTEGER DEFAULT 0,
            data_devolucao TEXT    DEFAULT '',
            motivo_troca   TEXT    DEFAULT '',
            responsavel    TEXT    DEFAULT '',
            observacao     TEXT    DEFAULT '',
            created_at     TEXT    DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (epi_id) REFERENCES epis(id)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_entrega_func ON entrega_epi (funcionario)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_entrega_epi  ON entrega_epi (epi_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_entrega_data ON entrega_epi (data_entrega)")

    # ── solicitacoes_aprovacao (criada originalmente em migrar_para_3_9) ──
    conn.execute("""
        CREATE TABLE IF NOT EXISTS solicitacoes_aprovacao (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo         TEXT    NOT NULL,
            funcionario  TEXT    NOT NULL,
            gestor       TEXT    DEFAULT '',
            dados_json   TEXT    DEFAULT '{}',
            status       TEXT    NOT NULL DEFAULT 'pendente',
            criado_em    TEXT    DEFAULT (datetime('now','localtime')),
            resolvido_em TEXT
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_aprov_status     ON solicitacoes_aprovacao (status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_aprov_funcionario ON solicitacoes_aprovacao (funcionario)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_aprov_gestor      ON solicitacoes_aprovacao (gestor)")

    # ── transporte_veiculos / transporte_viagens (migrar_para_4_5) ────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transporte_veiculos (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            placa             TEXT    NOT NULL UNIQUE,
            tipo              TEXT    NOT NULL DEFAULT 'Ônibus rural',
            marca_modelo      TEXT    DEFAULT '',
            capacidade        INTEGER NOT NULL DEFAULT 1,
            motorista         TEXT    DEFAULT '',
            data_vistoria     TEXT    DEFAULT '',
            validade_vistoria TEXT    DEFAULT '',
            ativo             INTEGER DEFAULT 1,
            observacoes       TEXT    DEFAULT '',
            criado_em         TEXT    DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transporte_viagens (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            data            TEXT    NOT NULL,
            veiculo_id      INTEGER NOT NULL,
            origem          TEXT    DEFAULT '',
            destino         TEXT    DEFAULT '',
            horario_saida   TEXT    DEFAULT '',
            horario_retorno TEXT    DEFAULT '',
            passageiros     TEXT    NOT NULL DEFAULT '[]',
            motorista       TEXT    DEFAULT '',
            km_inicial      REAL    DEFAULT 0,
            km_final        REAL    DEFAULT 0,
            observacoes     TEXT    DEFAULT '',
            criado_por      TEXT    DEFAULT '',
            criado_em       TEXT    DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (veiculo_id) REFERENCES transporte_veiculos(id)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_transp_viagem_data    ON transporte_viagens(data)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_transp_viagem_veiculo ON transporte_viagens(veiculo_id)")

    _salvar_versao(conn, "4.8")
    logger.info("✓ Migração 4.8 concluída (entrega_epi + solicitacoes_aprovacao + transporte garantidas).")


def migrar_para_4_4(conn: sqlite3.Connection) -> None:
    """Cria tabela dds (Diálogo Diário de Segurança) — NR-31 obrigação diária."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS dds (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            data          TEXT NOT NULL,
            turno         TEXT NOT NULL DEFAULT 'Manhã',
            frente        TEXT DEFAULT '',
            condutor      TEXT NOT NULL,
            tema          TEXT NOT NULL,
            participantes TEXT NOT NULL DEFAULT '[]',
            observacoes   TEXT DEFAULT '',
            criado_em     TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_dds_data ON dds(data)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_dds_condutor ON dds(condutor)")
    _salvar_versao(conn, "4.4")
    logger.info("✓ Migração 4.4 concluída (dds).")


def migrar_para_4_9(conn: sqlite3.Connection) -> None:
    """Cria tabela backup_history para rastreio de todos os backups realizados."""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.9"):
        return

    conn.execute("""
        CREATE TABLE IF NOT EXISTS backup_history (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            arquivo       TEXT    NOT NULL,
            tipo          TEXT    NOT NULL DEFAULT 'manual',
            tamanho_bytes INTEGER DEFAULT 0,
            status        TEXT    NOT NULL DEFAULT 'ok',
            usuario       TEXT    DEFAULT '',
            criado_em     TEXT    DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bkh_criado ON backup_history (criado_em)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bkh_tipo   ON backup_history (tipo)")
    _salvar_versao(conn, "4.9")
    logger.info("✓ Migração 4.9 concluída (backup_history).")


def migrar_para_4_10(conn: sqlite3.Connection) -> None:
    """Adiciona índice de performance em historico_alteracoes(usuario, <col_data>).

    A coluna de data pode ser 'timestamp' (schema atual) ou 'data_alteracao'
    (schema legado de instalações antigas). Detecta qual existe antes de criar.
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.10"):
        return

    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(historico_alteracoes)").fetchall()}
        if "usuario" in cols:
            col_data = "timestamp" if "timestamp" in cols else "data_alteracao" if "data_alteracao" in cols else None
            if col_data:
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_hist_usuario "
                    f"ON historico_alteracoes (usuario, {col_data})"
                )
    except Exception as e:
        logger.warning("migrar_para_4_10: não foi possível criar índice: %s", e)

    _salvar_versao(conn, "4.10")
    logger.info("✓ Migração 4.10 concluída (idx_hist_usuario).")


def migrar_para_4_11(conn: sqlite3.Connection) -> None:
    """Cria a tabela comunicados_rh — avisos do RH exibidos no Portal do Colaborador."""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.11"):
        return

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS comunicados_rh (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo     TEXT NOT NULL,
                mensagem   TEXT NOT NULL,
                destaque   INTEGER NOT NULL DEFAULT 0,
                ativo      INTEGER NOT NULL DEFAULT 1,
                criado_em  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_comunicados_ativo ON comunicados_rh (ativo)"
        )
    except Exception as e:
        logger.warning("migrar_para_4_11: não foi possível criar comunicados_rh: %s", e)

    _salvar_versao(conn, "4.11")
    logger.info("✓ Migração 4.11 concluída (comunicados_rh).")


def migrar_para_4_12(conn: sqlite3.Connection) -> None:
    """Pedidos do Portal do Colaborador: documento entregue e aviso de resposta.

    • solicitacoes_anexos — documento entregue ao aprovar um pedido. Fica no banco (BLOB) e não em
      arquivo: no Streamlit Cloud o disco volta ao original a cada reinício.
    • solicitacoes_aprovacao.visto_portal — 0 enquanto o funcionário não viu a resposta (aviso no Portal).
      As respostas que já existiam entram como vistas, para não virarem um monte de avisos de uma vez.
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.12"):
        return

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS solicitacoes_anexos (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                solicitacao_id  INTEGER NOT NULL UNIQUE
                                REFERENCES solicitacoes_aprovacao (id) ON DELETE CASCADE,
                nome_arquivo    TEXT    NOT NULL,
                mime            TEXT    NOT NULL DEFAULT 'application/pdf',
                conteudo        BLOB    NOT NULL,
                origem          TEXT    NOT NULL DEFAULT 'gerado',
                criado_por      TEXT,
                criado_em       TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
    except Exception as e:
        logger.warning("migrar_para_4_12: não foi possível criar solicitacoes_anexos: %s", e)

    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(solicitacoes_aprovacao)").fetchall()}
        if cols and "visto_portal" not in cols:
            conn.execute(
                "ALTER TABLE solicitacoes_aprovacao ADD COLUMN visto_portal INTEGER NOT NULL DEFAULT 0"
            )
            conn.execute("UPDATE solicitacoes_aprovacao SET visto_portal = 1 WHERE status != 'pendente'")
    except Exception as e:
        logger.warning("migrar_para_4_12: não foi possível criar visto_portal: %s", e)

    _salvar_versao(conn, "4.12")
    logger.info("✓ Migração 4.12 concluída (solicitacoes_anexos, visto_portal).")


def migrar_para_4_13(conn: sqlite3.Connection) -> None:
    """Portal do Colaborador (utils/portal_acesso.py):
    • portal_acesso   — PIN do funcionário e versão do link pessoal
    • portal_ciencias — "Li e estou ciente" de comunicados e holerites, com data e hora
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.13"):
        return

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS portal_acesso (
                funcionario    TEXT    PRIMARY KEY,
                versao         INTEGER NOT NULL DEFAULT 1,
                pin_hash       TEXT,
                pin_salt       TEXT,
                tentativas     INTEGER NOT NULL DEFAULT 0,
                bloqueado_ate  TEXT,
                atualizado_em  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
    except Exception as e:
        logger.warning("migrar_para_4_13: não foi possível criar portal_acesso: %s", e)

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS portal_ciencias (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario    TEXT    NOT NULL,
                tipo           TEXT    NOT NULL,
                referencia     TEXT    NOT NULL,
                registrado_em  TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
                UNIQUE (funcionario, tipo, referencia)
            )
        """)
    except Exception as e:
        logger.warning("migrar_para_4_13: não foi possível criar portal_ciencias: %s", e)

    _salvar_versao(conn, "4.13")
    logger.info("✓ Migração 4.13 concluída (portal_acesso, portal_ciencias).")


def migrar_para_4_14(conn: sqlite3.Connection) -> None:
    """Refaz o que as migrações 4.10 e 4.12 pularam no Turso.

    Elas percorriam o cursor com `for` (o cursor do libsql não é iterável): o TypeError caía no
    except e a versão era gravada assim mesmo, sem a coluna visto_portal nem o idx_hist_usuario.
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.14"):
        return

    try:
        cols = set(obter_colunas(conn, "solicitacoes_aprovacao"))
        if cols and "visto_portal" not in cols:
            conn.execute(
                "ALTER TABLE solicitacoes_aprovacao ADD COLUMN visto_portal INTEGER NOT NULL DEFAULT 0"
            )
            # respostas antigas entram como vistas (mesmo critério da 4.12)
            conn.execute("UPDATE solicitacoes_aprovacao SET visto_portal = 1 WHERE status != 'pendente'")
    except Exception as e:
        logger.warning("migrar_para_4_14: não foi possível criar visto_portal: %s", e)
        return  # sem gravar a versão: tenta de novo no próximo boot

    try:
        cols = set(obter_colunas(conn, "historico_alteracoes"))
        if "usuario" in cols:
            col_data = "timestamp" if "timestamp" in cols else "data_alteracao" if "data_alteracao" in cols else None
            if col_data:
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_hist_usuario "
                    f"ON historico_alteracoes (usuario, {col_data})"
                )
    except Exception as e:
        logger.warning("migrar_para_4_14: não foi possível criar índice: %s", e)

    _salvar_versao(conn, "4.14")
    logger.info("✓ Migração 4.14 concluída (visto_portal e idx_hist_usuario garantidos).")


def migrar_para_4_15(conn: sqlite3.Connection) -> None:
    """Módulos novos de 2026-10:
    • recrutamento_vagas / recrutamento_candidatos — vagas, safristas e contratação (utils/recrutamento.py)
    • vales — adiantamentos e vales descontados na folha do mês (utils/vales.py)
    • funcionarios.email — envio de documentos por e-mail (utils/email_envio.py)
    """
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.15"):
        return

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS recrutamento_vagas (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo         TEXT    NOT NULL,
                funcao         TEXT    NOT NULL DEFAULT '',
                equipe         TEXT    NOT NULL DEFAULT '',
                quantidade     INTEGER NOT NULL DEFAULT 1,
                tipo_contrato  TEXT    NOT NULL DEFAULT 'clt_indeterminado',
                safra          TEXT    NOT NULL DEFAULT '',
                salario        REAL    NOT NULL DEFAULT 0,
                status         TEXT    NOT NULL DEFAULT 'aberta',
                observacao     TEXT    NOT NULL DEFAULT '',
                criado_em      TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS recrutamento_candidatos (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                vaga_id        INTEGER NOT NULL,
                nome           TEXT    NOT NULL,
                cpf            TEXT,
                telefone       TEXT    NOT NULL DEFAULT '',
                cidade         TEXT    NOT NULL DEFAULT '',
                etapa          TEXT    NOT NULL DEFAULT 'inscrito',
                observacao     TEXT    NOT NULL DEFAULT '',
                contratado_em  TEXT,
                criado_em      TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cand_vaga ON recrutamento_candidatos (vaga_id)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vales (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario    TEXT    NOT NULL,
                data           TEXT    NOT NULL,
                competencia    TEXT    NOT NULL,
                tipo           TEXT    NOT NULL DEFAULT 'vale',
                valor          REAL    NOT NULL,
                descricao      TEXT    NOT NULL DEFAULT '',
                registrado_por TEXT    NOT NULL DEFAULT '',
                criado_em      TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vales_comp ON vales (competencia, funcionario)")
        if "email" not in set(obter_colunas(conn, "funcionarios")):
            conn.execute("ALTER TABLE funcionarios ADD COLUMN email TEXT")
    except Exception as e:
        logger.warning("migrar_para_4_15: %s", e)
        return  # sem gravar a versão: tenta de novo no próximo boot

    _salvar_versao(conn, "4.15")
    logger.info("✓ Migração 4.15 concluída (recrutamento, vales, funcionarios.email).")


def migrar_para_4_16(conn: sqlite3.Connection) -> None:
    """pensoes_alimenticias — pensão descontada em folha (utils/pensao.py)."""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.16"):
        return
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pensoes_alimenticias (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario       TEXT    NOT NULL,
                beneficiario      TEXT    NOT NULL,
                cpf_beneficiario  TEXT,
                tipo_calculo      TEXT    NOT NULL,
                percentual        REAL    NOT NULL DEFAULT 0,
                valor_fixo        REAL    NOT NULL DEFAULT 0,
                processo          TEXT    NOT NULL DEFAULT '',
                pagamento         TEXT    NOT NULL DEFAULT '',
                inicio            TEXT    NOT NULL,
                fim               TEXT,
                ativo             INTEGER NOT NULL DEFAULT 1,
                observacao        TEXT    NOT NULL DEFAULT '',
                criado_em         TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pensao_func ON pensoes_alimenticias (funcionario)")
    except Exception as e:
        logger.warning("migrar_para_4_16: %s", e)
        return  # sem gravar a versão: tenta de novo no próximo boot

    _salvar_versao(conn, "4.16")
    logger.info("✓ Migração 4.16 concluída (pensoes_alimenticias).")

def migrar_para_4_17(conn: sqlite3.Connection) -> None:
    """assinaturas_documentos — contrato, OS NR-01, advertência e recibo de EPI
    enviados para o funcionário assinar no gov.br (utils/assinaturas.py)."""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.17"):
        return
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS assinaturas_documentos (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo                TEXT    NOT NULL,
                funcionario         TEXT    NOT NULL,
                titulo              TEXT    NOT NULL DEFAULT '',
                arquivo_nome        TEXT    NOT NULL,
                pdf_original        BLOB    NOT NULL,
                hash_original       TEXT    NOT NULL,
                status              TEXT    NOT NULL DEFAULT 'pendente',
                criado_por          TEXT    NOT NULL DEFAULT '',
                criado_em           TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
                pdf_assinado        BLOB,
                hash_assinado       TEXT,
                signatario_nome     TEXT,
                signatario_cpf      TEXT,
                certificado_emissor TEXT,
                cpf_confere         INTEGER,
                mesmo_documento     INTEGER,
                integridade         INTEGER,
                conferido_por       TEXT,
                assinado_em         TEXT,
                observacao          TEXT    NOT NULL DEFAULT ''
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_assin_status ON assinaturas_documentos (status, funcionario)")
    except Exception as e:
        logger.warning("migrar_para_4_17: %s", e)
        return  # sem gravar a versão: tenta de novo no próximo boot

    _salvar_versao(conn, "4.17")
    logger.info("✓ Migração 4.17 concluída (assinaturas_documentos).")


def migrar_para_4_18(conn: sqlite3.Connection) -> None:
    """ferias.abono_dias (dias vendidos — abono pecuniário, CLT art. 143) e
    ferias.coletiva (1 = lançada como férias coletivas, CLT art. 139)."""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.18"):
        return
    try:
        cols = set(obter_colunas(conn, "ferias"))
        if "abono_dias" not in cols:
            conn.execute("ALTER TABLE ferias ADD COLUMN abono_dias INTEGER NOT NULL DEFAULT 0")
        if "coletiva" not in cols:
            conn.execute("ALTER TABLE ferias ADD COLUMN coletiva INTEGER NOT NULL DEFAULT 0")
    except Exception as e:
        logger.warning("migrar_para_4_18: %s", e)
        return  # sem gravar a versão: tenta de novo no próximo boot

    _salvar_versao(conn, "4.18")
    logger.info("✓ Migração 4.18 concluída (ferias.abono_dias / ferias.coletiva).")


def migrar_para_4_19(conn: sqlite3.Connection) -> None:
    """Tabela rescisoes: rescisões registradas na Calculadora, com o prazo de pagamento
    (CLT art. 477, §6º), a data em que foram pagas e o cálculo inteiro (para reemitir o TRCT)."""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.19"):
        return
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rescisoes (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario     TEXT    NOT NULL,
                tipo            TEXT    NOT NULL,
                data_demissao   TEXT    NOT NULL,
                aviso           TEXT    NOT NULL DEFAULT '',
                total_bruto     REAL    NOT NULL DEFAULT 0,
                total_liquido   REAL    NOT NULL DEFAULT 0,
                prazo_pagamento TEXT    NOT NULL,
                pago_em         TEXT,
                observacao      TEXT    NOT NULL DEFAULT '',
                dados_json      TEXT    NOT NULL DEFAULT '{}',
                registrado_por  TEXT    NOT NULL DEFAULT '',
                criado_em       TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rescisoes_func ON rescisoes (funcionario)")
    except Exception as e:
        logger.warning("migrar_para_4_19: %s", e)
        return  # sem gravar a versão: tenta de novo no próximo boot

    _salvar_versao(conn, "4.19")
    logger.info("✓ Migração 4.19 concluída (tabela rescisoes).")


def migrar_para_4_20(conn: sqlite3.Connection) -> None:
    """funcionarios.reside_propriedade é Sim/Não, mas a migração 2.8 criou a coluna com
    DEFAULT 'Própria' — valor que nenhuma tela oferece e que saía assim na ficha em PDF.
    Troca 'Própria' (e o legado 'Nao') por 'Não' e cria um trigger que faz o mesmo nas
    inserções novas que não informam o campo (importação, recrutamento...): o SQLite não
    muda o DEFAULT de uma coluna sem refazer a tabela."""
    versao_atual = obter_versao_atual(conn)
    if _versao_tuple(versao_atual) >= _versao_tuple("4.20"):
        return
    try:
        if "reside_propriedade" in obter_colunas(conn, "funcionarios"):
            conn.execute(
                "UPDATE funcionarios SET reside_propriedade = 'Não' "
                "WHERE reside_propriedade IN ('Própria', 'Nao')"
            )
            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS trg_funcionarios_reside_padrao
                AFTER INSERT ON funcionarios
                WHEN NEW.reside_propriedade = 'Própria'
                BEGIN
                    UPDATE funcionarios SET reside_propriedade = 'Não' WHERE rowid = NEW.rowid;
                END
            """)
    except Exception as e:
        logger.warning("migrar_para_4_20: %s", e)
        return  # sem gravar a versão: tenta de novo no próximo boot

    _salvar_versao(conn, "4.20")
    logger.info("✓ Migração 4.20 concluída (reside_propriedade 'Própria' → 'Não').")
