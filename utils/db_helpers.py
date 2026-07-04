# -*- coding: utf-8 -*-
"""
utils/db_helpers.py
Funções auxiliares centralizadas para operações de banco de dados
Elimina código repetitivo e padroniza operações
"""

import logging
from typing import Optional, Tuple, Any
from datetime import date
import pandas as pd

# ✅ FIX circular import: db_helpers.py importava de utils.db, que por sua vez
# importa de utils.db_helpers no bloco de re-exportações (linhas ~710+).
# Esse ciclo causava "partially initialized module" em imports diretos de db_helpers.
# Solução: importar apenas o que precisamos diretamente do arquivo de conexão,
# usando import lazy dentro das funções que precisam de get_connection,
# evitando o import no nível de módulo.

logger = logging.getLogger(__name__)


def _get_conn():
    """
    Retorna get_connection de forma patchável pelos testes.
    Primeiro tenta o atributo do próprio módulo (injetado por patch.object),
    depois faz import lazy de utils.db para evitar circular import.
    """
    import sys as _sys
    # Verificar se o módulo atual tem get_connection injetado (via patch.object)
    _self = _sys.modules.get(__name__)
    if _self is not None and hasattr(_self, 'get_connection'):
        return getattr(_self, 'get_connection')
    from utils.db import get_connection
    return get_connection


def _col_existe(conn, tabela: str, coluna: str) -> bool:
    """Import lazy de verificar_coluna_existe — evita circular import."""
    from utils.db import verificar_coluna_existe
    return verificar_coluna_existe(conn, tabela, coluna)

# Re-exporta para patch.object() nos testes e compatibilidade retroativa
try:
    from utils.db import get_connection, verificar_coluna_existe  # noqa: F401
except Exception:
    pass


def obter_nome_coluna_funcionario(tabela: str) -> str:
    """
    Retorna o nome correto da coluna de funcionário.
    Compatibilidade com 'nome' ou 'nome_funcionario'.

    Args:
        tabela: Nome da tabela

    Returns:
        'nome_funcionario' se existir, senão 'nome'
    """
    # ✅ FIX BUG 1: verificar_coluna_existe(conn, tabela, coluna) exige conn como 1º argumento.
    # Antes a chamada omitia conn → TypeError silencioso → sempre retornava 'nome'.
    try:
        with _get_conn()() as conn:
            if _col_existe(conn, tabela, "nome_funcionario"):
                return "nome_funcionario"
    except Exception as e:
        logger.warning("obter_nome_coluna_funcionario(%s): %s", tabela, e)
    return "nome"


def tabela_existe(nome_tabela: str) -> bool:
    """
    Verifica se uma tabela existe no banco
    
    Args:
        nome_tabela: Nome da tabela
        
    Returns:
        True se existe, False caso contrário
    """
    try:
        with _get_conn()() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                (nome_tabela,)
            )
            return cursor.fetchone() is not None
    except Exception as e:
        logger.error("Erro ao verificar existência da tabela %s: %s", nome_tabela, e)
        return False


def converter_data_segura(valor: Any, valor_padrao: Optional[date] = None) -> date:
    """
    Converte valor para date com tratamento robusto de erros
    
    Args:
        valor: Valor a ser convertido
        valor_padrao: Valor padrão se conversão falhar
        
    Returns:
        Objeto date ou valor_padrao
    """
    try:
        # pd.isna() lança TypeError em tipos não-escalares (listas, dicts, etc.)
        try:
            is_na = pd.isna(valor)
        except (TypeError, ValueError):
            is_na = False

        if is_na or valor is None:
            return valor_padrao or date.today()
        
        # Se já é date
        if isinstance(valor, date):
            return valor
        
        # Se é string ou timestamp
        # ✅ FIX: especifica dayfirst=True e formato explícito para datas BR (dd/mm/aaaa)
        # evitando UserWarning "Parsing dates in %d/%m/%Y format when dayfirst=False".
        s = str(valor).strip()
        resultado = None
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                import datetime as _dt
                resultado = pd.Timestamp(_dt.datetime.strptime(s, fmt))
                break
            except (ValueError, TypeError):
                continue
        if resultado is None:
            resultado = pd.to_datetime(valor, dayfirst=True, errors='coerce')
        if pd.isna(resultado):
            return valor_padrao or date.today()
        
        return resultado.date()
    except Exception as e:
        logger.warning("Erro ao converter data '%s': %s", valor, e)
        return valor_padrao or date.today()


def validar_registro_permitido(nome: str, data_registro: date) -> Tuple[bool, str]:
    """
    Valida se um registro de ponto pode ser feito para um funcionário em uma data
    
    Verifica:
    - Se funcionário está em férias
    - Se funcionário está demitido
    - Se já existe registro para o dia
    
    Args:
        nome: Nome do funcionário
        data_registro: Data do registro
        
    Returns:
        Tupla (pode_registrar, mensagem_erro)
    """
    data_str = str(data_registro)
    
    try:
        with _get_conn()() as conn:
            cursor = conn.cursor()
            
            # 1. Verificar se funcionário está demitido
            cursor.execute(
                "SELECT status FROM funcionarios WHERE nome = ?",
                (nome,)
            )
            resultado_status = cursor.fetchone()
            
            if resultado_status:
                status = str(resultado_status[0]).strip().upper()
                if status == 'DEMITIDO':
                    return False, f"{nome} está demitido e não pode ter registros."
            else:
                # ✅ FIX: funcionário não cadastrado no sistema — bloqueia registro.
                # Registrar ponto para func desconhecido cria registros órfãos.
                return False, f"Funcionário '{nome}' não encontrado no cadastro."
            
            # 2. Verificar férias (se tabela existir)
            if tabela_existe('ferias'):
                col_nome_ferias = obter_nome_coluna_funcionario('ferias')
                # Allowlist: rejeita qualquer valor fora das colunas conhecidas
                if col_nome_ferias not in ('nome', 'funcionario', 'nome_funcionario'):
                    logger.error("db_helpers: coluna inesperada em ferias: %s", col_nome_ferias)
                    return False, "Erro interno: schema inesperado na tabela ferias."

                cursor.execute(f"""
                    SELECT COUNT(*) FROM ferias
                    WHERE {col_nome_ferias} = ?
                    AND ? BETWEEN data_inicio AND data_fim
                """, (nome, data_str))

                em_ferias = cursor.fetchone()[0]

                if em_ferias > 0:
                    data_fmt = data_registro.strftime('%d/%m/%Y')
                    return False, f"{nome} está em férias em {data_fmt}."

            # 3. Verificar se já existe registro
            if tabela_existe('registros'):
                col_nome_reg = obter_nome_coluna_funcionario('registros')
                if col_nome_reg not in ('nome', 'funcionario', 'nome_funcionario'):
                    logger.error("db_helpers: coluna inesperada em registros: %s", col_nome_reg)
                    return False, "Erro interno: schema inesperado na tabela registros."

                cursor.execute(f"""
                    SELECT COUNT(*) FROM registros
                    WHERE {col_nome_reg} = ? AND data = ?
                """, (nome, data_str))
                
                ja_existe = cursor.fetchone()[0]
                
                if ja_existe > 0:
                    data_fmt = data_registro.strftime('%d/%m/%Y')
                    return False, f"Já existe registro para {nome} em {data_fmt}."
            
            return True, ""
            
    except Exception as e:
        logger.exception("Erro ao validar registro: %s", e)
        return False, f"Erro ao validar: {str(e)}"


def obter_status_escala(nome: str, data_alvo: date) -> str:
    """
    Busca status de um funcionário na escala para uma data específica
    
    Args:
        nome: Nome do funcionário
        data_alvo: Data a verificar
        
    Returns:
        Status encontrado ou 'FOLGA' como padrão
    """
    try:
        with _get_conn()() as conn:
            cursor = conn.cursor()
            query = "SELECT status FROM escala WHERE nome = ? AND data = ?"
            resultado = cursor.execute(query, (nome, str(data_alvo))).fetchone()
            
            if resultado and resultado[0]:
                return str(resultado[0]).strip()
            
            return "FOLGA"
            
    except Exception as e:
        logger.error("Erro ao obter status da escala: %s", e)
        return "FOLGA"


def executar_query_segura(query: str, params: tuple = (), 
                          retornar_df: bool = True) -> Optional[pd.DataFrame]:
    """
    Executa query SQL com tratamento de erros
    
    Args:
        query: Query SQL
        params: Parâmetros da query
        retornar_df: Se True retorna DataFrame, senão retorna lista
        
    Returns:
        DataFrame ou None em caso de erro
    """
    try:
        with _get_conn()() as conn:
            if retornar_df:
                return pd.read_sql(query, conn, params=params)
            else:
                cursor = conn.cursor()
                return cursor.execute(query, params).fetchall()
    except Exception as e:
        logger.exception("Erro ao executar query: %s", e)
        return None if retornar_df else []


def criar_indices_otimizacao():
    """
    Cria índices no banco de dados para otimizar performance
    
    Deve ser executado uma vez após setup do banco
    """
    indices = [
        "CREATE INDEX IF NOT EXISTS idx_registros_nome_data ON registros(nome, data)",
        "CREATE INDEX IF NOT EXISTS idx_registros_data ON registros(data)",
        "CREATE INDEX IF NOT EXISTS idx_escala_nome_data ON escala(nome, data)",
        "CREATE INDEX IF NOT EXISTS idx_escala_data ON escala(data)",
        "CREATE INDEX IF NOT EXISTS idx_ferias_nome ON ferias(nome_funcionario)",
        "CREATE INDEX IF NOT EXISTS idx_ferias_datas ON ferias(data_inicio, data_fim)",
        "CREATE INDEX IF NOT EXISTS idx_funcionarios_nome ON funcionarios(nome)",
        "CREATE INDEX IF NOT EXISTS idx_funcionarios_status ON funcionarios(status)",
    ]
    
    try:
        with _get_conn()() as conn:
            for idx in indices:
                try:
                    conn.execute(idx)
                except Exception as e:
                    logger.warning("Erro ao criar índice: %s", e)
            # ✅ FIX BUG 2: conn.commit() removido — get_connection() já faz commit ao sair
        logger.info("Índices de otimização criados com sucesso")
        return True
    except Exception as e:
        logger.error("Erro ao criar índices: %s", e)
        return False


def limpar_dados_antigos(dias_manter: int = 365, dry_run: bool = True):
    """
    Remove registros muito antigos para manter banco leve.

    Args:
        dias_manter: Número de dias de histórico a manter
        dry_run: Se True (padrão), apenas conta os registros sem deletar.
                 Passe dry_run=False para executar a exclusão de fato.

    Returns:
        Número de registros que seriam/foram removidos, ou -1 em caso de erro.
    """
    from datetime import timedelta

    data_limite = (date.today() - timedelta(days=dias_manter)).strftime('%Y-%m-%d')

    try:
        with _get_conn()() as conn:
            cursor = conn.cursor()

            count = cursor.execute(
                "SELECT COUNT(*) FROM registros WHERE data < ?",
                (data_limite,)
            ).fetchone()[0]

            if count > 0:
                if dry_run:
                    logger.info(
                        f"limpar_dados_antigos [dry_run]: {count} registros seriam removidos "
                        f"(anteriores a {data_limite}). Passe dry_run=False para confirmar."
                    )
                else:
                    logger.info("Removendo %s registros antigos (antes de %s)", count, data_limite)
                    cursor.execute("DELETE FROM registros WHERE data < ?", (data_limite,))
                    # ✅ FIX: remove também de registros_ponto para evitar órfãos.
                    # A versão anterior deixava registros na tabela legada após limpeza,
                    # causando reapareção de dados antigos após uma sincronização.
                    try:
                        cursor.execute("DELETE FROM registros_ponto WHERE data < ?", (data_limite,))
                    except Exception as _e_rp:
                        logger.debug("limpar_dados_antigos: registros_ponto ausente — %s", _e_rp)
                    logger.info("%s registros removidos com sucesso", count)
            else:
                logger.info("Nenhum registro antigo encontrado")

            return count

    except Exception as e:
        logger.error("Erro ao limpar dados antigos: %s", e)
        return -1


def obter_estatisticas_banco() -> dict:
    """
    Retorna estatísticas gerais do banco de dados
    
    Returns:
        Dicionário com estatísticas
    """
    stats = {
        'funcionarios_ativos': 0,
        'funcionarios_total': 0,
        'registros_total': 0,
        'registros_mes_atual': 0,
        'ferias_ativas': 0,
        'escalas_mes_atual': 0
    }
    
    try:
        with _get_conn()() as conn:
            cursor = conn.cursor()
            
            # Funcionários
            if tabela_existe('funcionarios'):
                stats['funcionarios_total'] = cursor.execute(
                    "SELECT COUNT(*) FROM funcionarios"
                ).fetchone()[0]
                
                stats['funcionarios_ativos'] = cursor.execute(
                    "SELECT COUNT(*) FROM funcionarios WHERE status IS NULL OR UPPER(status) = 'ATIVO'"
                ).fetchone()[0]
            
            # Registros
            if tabela_existe('registros'):
                stats['registros_total'] = cursor.execute(
                    "SELECT COUNT(*) FROM registros"
                ).fetchone()[0]
                
                mes_atual = date.today().strftime('%Y-%m')
                stats['registros_mes_atual'] = cursor.execute(
                    "SELECT COUNT(*) FROM registros WHERE strftime('%Y-%m', data) = ?",
                    (mes_atual,)
                ).fetchone()[0]
            
            # Férias
            if tabela_existe('ferias'):
                hoje_str = str(date.today())
                stats['ferias_ativas'] = cursor.execute(
                    "SELECT COUNT(*) FROM ferias WHERE ? BETWEEN data_inicio AND data_fim",
                    (hoje_str,)
                ).fetchone()[0]
            
            # Escalas
            if tabela_existe('escala'):
                mes_atual = date.today().strftime('%Y-%m')
                stats['escalas_mes_atual'] = cursor.execute(
                    "SELECT COUNT(*) FROM escala WHERE strftime('%Y-%m', data) = ?",
                    (mes_atual,)
                ).fetchone()[0]
                
    except Exception as e:
        logger.error("Erro ao obter estatísticas: %s", e)
    
    return stats


# Função para ser chamada no startup do app
def inicializar_banco():
    """
    Função de inicialização do banco de dados
    Cria índices e valida estrutura
    """
    logger.info("Inicializando banco de dados...")
    
    # Criar índices
    criar_indices_otimizacao()
    
    # Validar tabelas essenciais
    tabelas_essenciais = ['funcionarios', 'registros', 'escala']
    for tabela in tabelas_essenciais:
        if not tabela_existe(tabela):
            logger.warning("Tabela '%s' não encontrada no banco", tabela)
    
    # Mostrar estatísticas
    stats = obter_estatisticas_banco()
    logger.info("Banco inicializado. Stats: %s", stats)
    
    return True


# ─────────────────────────────────────────────────────────────────────────────
# FERIADOS
# ─────────────────────────────────────────────────────────────────────────────

def init_tabela_feriados() -> None:
    """Cria a tabela feriados e migra bancos antigos sem a coluna `tipo`."""
    with _get_conn()() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS feriados (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                data      TEXT UNIQUE NOT NULL,
                descricao TEXT NOT NULL,
                tipo      TEXT NOT NULL DEFAULT 'Nacional'
            )
        """)
        colunas = [r[1] for r in conn.execute("PRAGMA table_info(feriados)").fetchall()]
        if "tipo" not in colunas:
            conn.execute("ALTER TABLE feriados ADD COLUMN tipo TEXT NOT NULL DEFAULT 'Nacional'")


def salvar_feriado(data: str, descricao: str, tipo: str = "Local") -> bool:
    """Salva ou atualiza um feriado no banco."""
    try:
        with _get_conn()() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO feriados (data, descricao, tipo) VALUES (?, ?, ?)",
                (str(data), descricao, tipo),
            )
        return True
    except Exception as e:
        logger.error("Erro ao salvar feriado: %s", e)
        return False


def listar_feriados() -> pd.DataFrame:
    """Retorna todos os feriados ordenados por data."""
    with _get_conn()() as conn:
        return pd.read_sql("SELECT * FROM feriados ORDER BY data ASC", conn)


def excluir_feriado(data_feriado: str) -> bool:
    """Remove um feriado pela data (coluna UNIQUE)."""
    try:
        with _get_conn()() as conn:
            conn.execute("DELETE FROM feriados WHERE data=?", (data_feriado,))
        return True
    except Exception as e:
        logger.error("Erro ao excluir feriado: %s", e)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# TROCAS DE TURNO
# ─────────────────────────────────────────────────────────────────────────────

def criar_tabela_trocas() -> None:
    """Garante que a tabela trocas_turno existe (idempotente)."""
    with _get_conn()() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trocas_turno (
                id                     INTEGER PRIMARY KEY AUTOINCREMENT,
                data_troca             TEXT NOT NULL,
                funcionario_ausente    TEXT NOT NULL,
                funcionario_substituto TEXT NOT NULL,
                motivo                 TEXT,
                data_registro          DATETIME DEFAULT (datetime('now','localtime'))
            )
        """)


def salvar_troca_no_db(
    data_troca: str,
    funcionario_ausente: str,
    funcionario_substituto: str,
    motivo: str,
) -> bool:
    """Grava um registro de permuta no banco."""
    try:
        with _get_conn()() as conn:
            conn.execute(
                """INSERT INTO trocas_turno
                   (data_troca, funcionario_ausente, funcionario_substituto, motivo)
                   VALUES (?, ?, ?, ?)""",
                (str(data_troca), funcionario_ausente, funcionario_substituto, motivo),
            )
        logger.info("TROCA: %s substituído por %s em %s",
                    funcionario_ausente, funcionario_substituto, data_troca)
        return True
    except Exception as e:
        logger.error("Erro ao salvar troca: %s", e)
        return False


def listar_trocas_recentes(nome_funcionario: Optional[str] = None) -> pd.DataFrame:
    """Trocas em que o funcionário participou (como ausente ou substituto)."""
    if not nome_funcionario:
        return pd.DataFrame(
            columns=["data_troca", "funcionario_ausente", "funcionario_substituto", "motivo"]
        )
    try:
        with _get_conn()() as conn:
            return pd.read_sql(
                """SELECT data_troca, funcionario_ausente, funcionario_substituto, motivo
                   FROM trocas_turno
                   WHERE funcionario_ausente=? OR funcionario_substituto=?
                   ORDER BY data_troca DESC""",
                conn, params=[nome_funcionario, nome_funcionario],
            )
    except Exception:
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# FOLGAS PLANEJADAS
# ─────────────────────────────────────────────────────────────────────────────

def contar_folgas_planejadas(nome_funcionario: str, mes_referencia: Any) -> int:
    """Conta folgas da escala para um funcionário no mês de referência."""
    try:
        with _get_conn()() as conn:
            filtro = mes_referencia.strftime("%Y-%m-%%")
            resultado = conn.execute(
                """SELECT COUNT(*) FROM escala
                   WHERE nome=? AND data LIKE ?
                   AND (UPPER(status)='FOLGA' OR UPPER(status)='F')""",
                (nome_funcionario, filtro),
            ).fetchone()
            return resultado[0] if resultado else 0
    except Exception as e:
        logger.error("Erro ao contar folgas: %s", e)
        return 0


# ─────────────────────────────────────────────────────────────────────────────
# DOCUMENTOS / JUSTIFICATIVOS
# ─────────────────────────────────────────────────────────────────────────────

def criar_tabela_documentos() -> None:
    """Garante que a tabela de justificativos existe."""
    with _get_conn()() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS documentos_justificativos (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                data_referencia  DATE NOT NULL,
                funcionario_nome TEXT NOT NULL,
                tipo_documento   TEXT,
                caminho_arquivo  TEXT NOT NULL,
                data_upload      DATETIME DEFAULT (datetime('now','localtime'))
            )
        """)


def salvar_referencia_doc(
    data_doc: str,
    nome_funcionario: str,
    tipo_doc: str,
    caminho_arquivo: str,
) -> bool:
    """Grava referência de um documento/justificativo no banco."""
    try:
        with _get_conn()() as conn:
            conn.execute(
                """INSERT INTO documentos
                   (data_doc, nome_funcionario, tipo_doc, caminho_arquivo)
                   VALUES (?, ?, ?, ?)""",
                (str(data_doc), nome_funcionario, tipo_doc, caminho_arquivo),
            )
        return True
    except Exception as e:
        logger.error("Erro ao salvar referência de documento: %s", e)
        return False


if __name__ == "__main__":
    # Testes
    logging.basicConfig(level=logging.INFO)
    print("Testando db_helpers...")
    
    print("\n1. Verificando tabelas:")
    print(f"  - funcionarios existe: {tabela_existe('funcionarios')}")
    print(f"  - registros existe: {tabela_existe('registros')}")
    
    print("\n2. Estatísticas:")
    stats = obter_estatisticas_banco()
    for chave, valor in stats.items():
        print(f"  - {chave}: {valor}")
    
    print("\n3. Criando índices:")
    criar_indices_otimizacao()
    
    print("\nTestes concluídos!")
