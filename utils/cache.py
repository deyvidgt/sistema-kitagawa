# -*- coding: utf-8 -*-
"""
utils/cache.py
==============
Cache centralizado do Sistema Kitagawa.

FILOSOFIA
---------
Cada tabela do banco tem um grupo de cache correspondente.
Quando uma escrita ocorre, chama-se ``invalidar(tabela)`` — uma única linha
que sabe quais caches dependem daquela tabela e limpa só eles.

Isso evita dois problemas opostos:
  • ``st.cache_data.clear()`` — derruba TUDO (incluindo o IP cacheado, o
    health check, etc.) desnecessariamente.
  • ``.clear()`` espalhado em 25 lugares — fácil de esquecer em novos módulos.

USO PARA LEITURA
----------------
    from utils.cache import get_funcionarios_cached
    df = get_funcionarios_cached("ativo")

USO PARA ESCRITA (novo padrão)
-------------------------------
    from utils.cache import invalidar
    # após qualquer INSERT/UPDATE/DELETE em 'registros':
    invalidar("registros")

MAPA DE DEPENDÊNCIAS
--------------------
  funcionarios      → get_funcionarios_cached, _dados_funcionarios (dashboard),
                       _carregar_registros_funcionario (relatorios), buscar_funcionarios (db)
  registros         → _dados_registros (dashboard), _carregar_registros_funcionario (relatorios)
  escala            → _dados_escala (dashboard), _carregar_escala_funcionario (relatorios)
  ferias            → _carregar_ferias_funcionario (relatorios), _dados_atestados_faltas (dashboard)
  banco_horas       → _dados_banco_horas (dashboard)
  atestados         → _dados_atestados_faltas (dashboard)
  ocorrencias       → _dados_atestados_faltas (dashboard de absenteísmo), _dados_funcionarios
  historico_salarial→ _dados_funcionarios (dashboard)
  todos             → st.cache_data.clear() — usado só em restaurações de backup
"""

import logging
import pandas as pd
import streamlit as st

from utils.db import get_connection

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES DE TTL (use sempre estas — nunca hardcode ttl=N nos módulos)
# ─────────────────────────────────────────────────────────────────────────────
#
# Critério de escolha:
#   TTL_CURTO   (2 min)  — dados que mudam a cada batida de ponto ou inserção
#                          frequente: registros, banco de horas, atestados
#   TTL_MEDIO   (5 min)  — dados semi-estáticos: funcionários, relatórios,
#                          dashboard KPIs, analytics operacional
#   TTL_LONGO   (10 min) — consultas pesadas que raramente mudam: analytics
#                          avançado, previsões ML, comparativos históricos
#   TTL_DIARIO  (24h)    — imutáveis na prática: feriados nacionais, tabelas
#                          legais (INSS/IRRF), configurações do sistema
#
# Uso:
#   from utils.cache import TTL_MEDIO
#   @st.cache_data(ttl=TTL_MEDIO, show_spinner=False)
#   def minha_consulta(): ...
#
TTL_CURTO  = 120     # 2 minutos
TTL_MEDIO  = 300     # 5 minutos
TTL_LONGO  = 600     # 10 minutos
TTL_DIARIO = 86_400  # 24 horas





# ─────────────────────────────────────────────────────────────────────────────
# FUNÇÕES CACHEADAS
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def listar_nomes_funcionarios_ativos() -> list[str]:
    """
    Retorna nomes de funcionários ativos, excluindo Demitidos e Inativos.

    Usa filtro robusto NOT IN para cobrir variações de capitalização no campo
    status. Resultado cacheado por 5 min; chamar invalidar('funcionarios')
    após escritas na tabela para garantir dados frescos.

    Returns:
        Lista de nomes ordenados alfabeticamente. Lista vazia em caso de erro.

    Example:
        >>> nomes = listar_nomes_funcionarios_ativos()
        >>> isinstance(nomes, list)
        True
    """
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome FROM funcionarios "
                "WHERE TRIM(UPPER(COALESCE(status, ''))) NOT IN ('DEMITIDO', 'INATIVO') "
                "ORDER BY nome"
            ).fetchall()
        return [r[0] for r in rows]
    except Exception as e:
        logger.error("listar_nomes_funcionarios_ativos: %s", e)
        return []


@st.cache_data(ttl=300, show_spinner=False)
def get_funcionarios_cached(status: str = "ativo") -> pd.DataFrame:
    """
    Retorna funcionários do banco em DataFrame cacheável (TTL = 5 min).

    Prefira chamar ``invalidar('funcionarios')`` após escritas em vez de
    chamar ``.clear()`` diretamente — isso mantém os outros caches intactos.

    Args:
        status: Filtro de status ('ativo', 'inativo', 'todos').

    Returns:
        pd.DataFrame com os registros dos funcionários.
    """
    query = "SELECT * FROM funcionarios ORDER BY nome"
    params: list = []

    if status != "todos":
        query = "SELECT * FROM funcionarios WHERE LOWER(TRIM(status)) = LOWER(?) ORDER BY nome"
        params = [status]

    try:
        with get_connection() as conn:
            return pd.read_sql(query, conn, params=params if params else None)
    except Exception as e:
        logger.error("Falha ao carregar funcionários (status=%s): %s", status, e)
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# INVALIDAÇÃO CENTRALIZADA POR TABELA/EVENTO
# ─────────────────────────────────────────────────────────────────────────────

# Mapa: tabela → lista de funções cacheadas que dependem dela.
# Cada entrada é um callable que executa o .clear() com tratamento de erro.
# "todos" chama st.cache_data.clear() — reservado para restaurações de backup.

def _limpar_funcionarios() -> None:
    """Limpa todos os caches que dependem da tabela funcionarios."""
    _safe_clear(get_funcionarios_cached, "get_funcionarios_cached")
    # seletores de funcionário de 18 telas (antes não era limpa: admitido/demitido
    # demorava até 5 min para aparecer/sumir)
    _safe_clear(listar_nomes_funcionarios_ativos, "listar_nomes_funcionarios_ativos")

    # funcionarios_listagem._carregar_lista_funcionarios (tela de listagem/edição)
    _clear_by_name("_carregar_lista_funcionarios")

    # ficha_funcionario._p360_query (painel 360° — queries do render)
    _clear_by_name("_p360_query")

    # dashboard._dados_funcionarios
    _clear_by_name("_dados_funcionarios")

    # relatorios._carregar_registros_funcionario (dados por nome → invalida todos)
    _clear_by_name("_carregar_registros_funcionario")

    # db.buscar_funcionarios
    _clear_by_name("buscar_funcionarios")

    # abas.escala._dados_mapa_escala (grid do mapa de escalas)
    _clear_by_name("_dados_mapa_escala")

    # funcionarios_export_tabs — Excel de ativos/demitidos dos botões de download
    _clear_by_name("_excel_ativos_cached")
    _clear_by_name("_excel_demitidos_cached")


def _limpar_registros() -> None:
    """Limpa todos os caches que dependem da tabela registros."""
    _clear_by_name("_dados_registros")
    _clear_by_name("_carregar_registros_funcionario")


def _limpar_escala() -> None:
    """Limpa todos os caches que dependem da tabela escala."""
    _clear_by_name("_dados_escala")
    _clear_by_name("_carregar_escala_funcionario")
    _clear_by_name("_dados_mapa_escala")


def _limpar_ferias() -> None:
    """Limpa todos os caches que dependem da tabela ferias."""
    _clear_by_name("_carregar_ferias_funcionario")
    _clear_by_name("_dados_atestados_faltas")
    _clear_by_name("_dados_mapa_escala")  # mapa de escala marca FÉRIAS


def _limpar_banco_horas() -> None:
    """Limpa todos os caches que dependem da tabela banco_horas."""
    _clear_by_name("_dados_banco_horas")
    # saldos e créditos da tela 🏦 Banco de Horas (antes o lançamento só aparecia após 2–5 min)
    _clear_by_name("obter_saldos_todos")
    _clear_by_name("creditos_vencendo")


def _limpar_atestados() -> None:
    """Limpa todos os caches que dependem da tabela atestados."""
    _clear_by_name("_dados_atestados_faltas")
    _clear_by_name("_dados_atestados_cache")  # lista da tela 🩺 Atestados


def _limpar_ocorrencias() -> None:
    """Limpa caches afetados por escritas na tabela ocorrencias.

    Ocorrências impactam o painel de absenteísmo (_dados_atestados_faltas)
    e o dashboard de alertas (_dados_funcionarios).
    """
    _clear_by_name("_dados_atestados_faltas")
    _clear_by_name("_dados_funcionarios")


def _limpar_historico_salarial() -> None:
    """Limpa caches afetados por escritas na tabela historico_salarial."""
    _clear_by_name("_dados_funcionarios")


# Tabela de despacho — mapeia nome de tabela → função de limpeza
_TABELA_PARA_LIMPEZA: dict = {
    "funcionarios":       _limpar_funcionarios,
    "registros":          _limpar_registros,
    "escala":             _limpar_escala,
    "ferias":             _limpar_ferias,
    "banco_horas":        _limpar_banco_horas,
    "atestados":          _limpar_atestados,
    "ocorrencias":        _limpar_ocorrencias,         # ✅ adicionado v2026.4
    "historico_salarial": _limpar_historico_salarial,  # ✅ adicionado v2026.4
}


def invalidar(*tabelas: str) -> None:
    """
    Invalida os caches associados às tabelas informadas.

    Chamar com ``"todos"`` limpa absolutamente tudo (restauração de backup).
    Para escritas normais, prefira nomear a tabela específica.

    Exemplos::

        invalidar("funcionarios")             # após salvar/editar funcionário
        invalidar("registros")                # após inserir/editar ponto
        invalidar("registros", "escala")      # quando ambas são afetadas
        invalidar("todos")                    # após restauração de backup
    """
    for tabela in tabelas:
        if tabela == "todos":
            try:
                st.cache_data.clear()
                logger.info("cache: limpeza total (todos os caches)")
            except Exception as e:
                logger.warning("cache: falha na limpeza total: %s", e)
            return  # limpeza total já cobre tudo

        fn = _TABELA_PARA_LIMPEZA.get(tabela)
        if fn:
            fn()
            logger.debug("cache: invalidado para tabela '%s'", tabela)
        else:
            # Tabela desconhecida — loga aviso, não explode
            logger.warning("cache: tabela '%s' não tem mapeamento de invalidação", tabela)


# ─────────────────────────────────────────────────────────────────────────────
# UTILITÁRIOS INTERNOS
# ─────────────────────────────────────────────────────────────────────────────

def _safe_clear(cached_fn, name: str) -> None:
    """Chama .clear() em uma função @st.cache_data com tratamento de erro."""
    try:
        cached_fn.clear()
        logger.debug("cache: limpou %s", name)
    except Exception as e:
        logger.warning("cache: falha ao limpar %s: %s", name, e)


def _clear_by_name(fn_name: str) -> None:
    """
    Localiza uma função cacheada pelo nome em módulos conhecidos e a limpa.

    Percorre os módulos registrados procurando pelo nome da função.
    Falha silenciosamente se o módulo não estiver importado ainda (lazy import).

    ✅ FIX: caminhos anteriores ("abas.dashboard", "abas.relatorios") não
    correspondiam à estrutura real do projeto, onde os módulos vivem como
    arquivos raiz: "dashboard", "relatorios", etc.
    _clear_by_name() nunca encontrava as funções cacheadas e a invalidação
    de cache de registros, escala e férias era silenciosamente ignorada,
    exibindo dados obsoletos na tela até o TTL (5 min) expirar.
    """
    _MODULOS_CACHE = [
        # Módulos raiz (estrutura real do projeto)
        "dashboard",
        "relatorios",
        "banco_horas",
        "ferias",
        "escala",
        "abas.escala",
        # Módulos de IA (incluídos após registro de aba_ia_avancada em _ROTAS)
        "analytics_ia_avancado",
        "analytics_ia",
        # Módulos utils
        "utils.db",
        "utils.db_funcionarios",
        "utils.db_registros",
        "utils.funcionarios_listagem",
        "utils.funcionarios_export_tabs",
        "funcionarios_listagem",
        "utils.ficha_funcionario",
        "ficha_funcionario",
        # Fallback legado (caso instalação use subpacote abas/)
        "abas.dashboard",
        "abas.relatorios",
    ]
    import sys
    # Os módulos carregam com o nome do pacote ("abas.dashboard_dados", "utils.dashboard_kpis_rh"...),
    # que a lista acima não tinha: invalidar() não limpava _dados_registros, _dados_atestados_faltas,
    # os caches dos relatórios etc. Agora procura em todo módulo utils.*/abas.* carregado.
    _nomes = list(dict.fromkeys(
        _MODULOS_CACHE + [n for n in list(sys.modules) if n.startswith(("utils.", "abas."))]))
    _encontrado = False
    _limpas: set = set()
    for mod_name in _nomes:
        mod = sys.modules.get(mod_name)
        if mod is None:
            continue
        fn = getattr(mod, fn_name, None)
        if fn is not None and hasattr(fn, "clear") and id(fn) not in _limpas:
            _limpas.add(id(fn))
            _safe_clear(fn, f"{mod_name}.{fn_name}")
            _encontrado = True
            # Continua limpando todos os módulos que têm a função (não interrompe no primeiro)
    if not _encontrado:
        logger.debug(
            "cache: '%s' não encontrada em módulos carregados %s — pode ser lazy-import normal",
            fn_name, _MODULOS_CACHE,
        )
