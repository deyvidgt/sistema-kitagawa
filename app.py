# -*- coding: utf-8 -*-
import sys
import os

# Garante que o diretório do projeto esteja no path antes de qualquer import local.
# No Streamlit Cloud a CWD pode não estar em sys.path quando o módulo começa a carregar.
_caminho_projeto = os.path.dirname(os.path.abspath(__file__))
if _caminho_projeto not in sys.path:
    sys.path.insert(0, _caminho_projeto)

# Pré-carrega o pacote utils de forma resiliente. Na Streamlit Cloud o cold
# start às vezes remove 'utils' do sys.modules a meio de um import de submódulo
# (reentrância do importlib), levantando KeyError('utils') que escapa até dos
# try/except dos 'from utils.X import' seguintes. Carregar o pacote aqui, com
# retry, garante que ele esteja pronto e estável antes de qualquer submódulo.
# __init__.py é vazio, então isto é barato e sem efeitos colaterais.
import importlib as _importlib
for _ in range(3):
    try:
        _importlib.import_module("utils")
        break
    except (ImportError, KeyError):
        sys.modules.pop("utils", None)

# Fuso horário de Brasília — o servidor de deploy roda em UTC. Setado inline
# (sem importar o pacote utils) para não arriscar o KeyError de reentrância do
# cold-start na Streamlit Cloud neste ponto crítico do boot. Deve rodar antes
# de qualquer uso de datetime/SQLite para valer em todo o processo.
os.environ["TZ"] = "America/Sao_Paulo"
try:
    import time as _time
    _time.tzset()  # inexistente no Windows — cai no except
except (AttributeError, OSError):
    pass

import streamlit as st
try:
    from utils.download_utils import exibir_erro as _exibir_erro
except (ImportError, KeyError):
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
import pandas as pd
# Turso (libSQL) expõe uma conexão DBAPI2 que o pandas não reconhece como
# SQLAlchemy/sqlite3 puro → UserWarning ruidoso em todo read_sql. A leitura
# funciona; silenciar só este aviso (setado no boot, vale pro processo todo).
import warnings as _warnings
_warnings.filterwarnings(
    "ignore",
    message="pandas only supports SQLAlchemy",
    category=UserWarning,
)
import socket
from pathlib import Path
from typing import Union, Optional  # ✅ FIX: Substituído 'str | Path' e 'str | None' (Python 3.10+) por Union / Optional (3.7+)
from PIL import Image

def aba_home_v2():
    from abas.home_v2 import aba_home_v2 as _fn
    return _fn()

# --- Carrega logo antes do set_page_config para usá-la como favicon ---
# Em modo frozen (PyInstaller), logo.png fica em _MEIPASS ou ao lado do exe.
if getattr(sys, "frozen", False):
    _logo_path_early = Path(sys.executable).parent / "logo.png"
    if not _logo_path_early.exists():
        _mp = getattr(sys, "_MEIPASS", None)
        if _mp:
            _logo_path_early = Path(_mp) / "logo.png"
else:
    _logo_path_early = Path(os.path.abspath(__file__)).parent / "logo.png"
_page_icon: Union[str, Image.Image] = "🎯"
if _logo_path_early.exists():
    try:
        _page_icon = Image.open(_logo_path_early)
    except Exception:
        pass  # fallback silencioso para o emoji

# --- DEVE SER O PRIMEIRO COMANDO STREAMLIT ---
st.set_page_config(
    page_title="Sistema Kitagawa",
    page_icon=_page_icon,
    layout="wide"
)

import random
import logging
import warnings

warnings.filterwarnings(
    "ignore",
    message=r"`sklearn\.utils\.parallel\.delayed` should be used with",
    category=UserWarning,
    module=r"sklearn\.utils\.parallel",
)


class _SuppressWinError10054(logging.Filter):
    """Suprime ConnectionResetError WinError 10054 — ruído do asyncio no Windows."""
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        return not (
            "WinError 10054" in msg
            or "ConnectionResetError" in msg
            or "_call_connection_lost" in msg
            or "SHUT_RDWR" in msg
        )


# Aplicar filtro no logger asyncio (gerado pelo Windows Proactor)
logging.getLogger("asyncio").addFilter(_SuppressWinError10054())


class _SuppressMissingScriptRunCtx(logging.Filter):
    """Silencia o warning benigno 'missing ScriptRunContext'.

    Emitido quando nossas threads daemon de background (auto-sync do ponto e
    warm de alertas em app.py/home_v2) tocam funções cacheadas do Streamlit
    fora de um script run. O próprio Streamlit diz que pode ser ignorado — só
    polui o log; a operação (limpeza de cache global, etc.) funciona normalmente.
    """
    def filter(self, record: logging.LogRecord) -> bool:
        return "missing ScriptRunContext" not in record.getMessage()


# O warning é emitido por um sub-logger do Streamlit cujo nome mudou entre versões.
# Filtrar nos handlers da raiz pega o record via propagação, independente do nome.
_supp_ctx = _SuppressMissingScriptRunCtx()
for _nome_lg in (
    "streamlit.runtime.scriptrunner_utils.script_run_context",  # 1.40+
    "streamlit.runtime.scriptrunner.script_run_context",         # versões antigas
):
    logging.getLogger(_nome_lg).addFilter(_supp_ctx)
for _h in logging.getLogger().handlers:
    _h.addFilter(_supp_ctx)

# Logger do módulo
logger = logging.getLogger(__name__)

# ── Monkey-patch: st.download_button → wrapper exe-compatível ─────────────────
# Corrige 31 chamadas diretas de st.download_button espalhadas pelo código.
# Quando rodando como executável (KITAGAWA_EXE=1 ou sys.frozen), o pywebview
# bloqueia st.download_button nativo; o wrapper usa os.startfile() em vez disso.
# Em modo navegador, download_button() delega de volta ao st.download_button original.
try:
    from utils.download_utils import download_button as _kit_dl_btn, _is_exe as _kit_is_exe
    if _kit_is_exe():
        st.download_button = _kit_dl_btn
        logger.info("app.py: st.download_button → wrapper exe-compatível ativo")
except Exception as _e_dl:
    logger.warning("app.py: falha ao aplicar monkey-patch de download: %s", _e_dl)

try:
    from streamlit_option_menu import option_menu
except ImportError:
    st.error("Dependência ausente: streamlit-option-menu. Execute: pip install streamlit-option-menu")
    st.stop()

# ── Lazy loaders das abas — importados apenas quando a aba é acessada ──────────
# Caminhos diretos baseados na estrutura real do projeto (sem fallback).
# abas/ → registro, dashboard, relatorios, configuracoes, ajuda,
#          escala, ferias, whatsapp, feriados
# utils/ → dashboard_alertas, funcionarios, importar

def aba_registro():
    from abas.registro import aba_registro as _fn
    return _fn()

def aba_dashboard():
    from abas.dashboard import aba_dashboard as _fn
    return _fn()

def aba_alertas():
    from utils.dashboard_alertas import aba_alertas as _fn
    return _fn()

def aba_relatorios():
    from abas.relatorios import aba_relatorios as _fn
    return _fn()

def aba_funcionarios():
    from utils.funcionarios import aba_funcionarios as _fn
    return _fn()

def aba_configuracoes():
    from abas.configuracoes import aba_configuracoes as _fn
    return _fn()

def aba_ajuda():
    from abas.ajuda import aba_ajuda as _fn
    return _fn()

def aba_escala():
    from abas.escala import aba_escala as _fn
    return _fn()

def aba_ferias():
    from abas.ferias import aba_ferias as _fn
    return _fn()

def aba_whatsapp():
    from abas.whatsapp import aba_whatsapp as _fn
    return _fn()

def aba_feriados():
    from abas.feriados import aba_feriados as _fn
    return _fn()

def aba_rescisao():
    from abas.rescisao import aba_rescisao as _fn
    return _fn()

def aba_compliance():
    from abas.compliance import aba_compliance as _fn
    return _fn()

def importar_da_planilha(*a, **kw):
    from utils.importar import importar_da_planilha as _fn
    return _fn(*a, **kw)
def _importar_resiliente(nome: str, limpar: tuple = ()):  # noqa: E402
    """Import resiliente a módulos removidos do sys.modules a meio do import.

    Na Streamlit Cloud, a cada push o file watcher do Streamlit descarrega TODOS
    os módulos do projeto (sys.modules.pop). Se outra sessão (ou a thread de
    sync/backup) estiver importando nesse instante, o importlib levanta
    KeyError('utils.xxx') em _load_unlocked. Descartar o estado parcial e
    re-tentar resolve — na 2ª passada o import roda sem a corrida.
    import importlib
    import sys as _sys
    """
    ultimo = None
    for _ in range(3):
        try:
            return _importlib.import_module(nome)
        except (ImportError, KeyError) as _e:
            ultimo = _e
            for _m in (nome, *limpar):
                sys.modules.pop(_m, None)
    raise ultimo

_auth = _importar_resiliente("utils.auth", ("utils.auth_ui", "utils.auth_core"))
exigir_login    = _auth.exigir_login
logout          = _auth.logout
nivel_acesso    = _auth.nivel_acesso
usuario_logado  = _auth.usuario_logado
pode_acessar_aba = _auth.pode_acessar_aba

# Backup automático diário às 02:00 — thread daemon, 1× por processo
try:
    from utils.backup_scheduler import iniciar_scheduler_backup as _iniciar_bk_auto
    _iniciar_bk_auto()
except Exception:
    pass

# ── QR Ponto ──────────────────────────────────────────────────────────────────

# ── Feature 1: Fechamento de mês ──────────────────────────────────────────────

# ── Períodos operacionais (Safra / Entressafra / Manutenção) ──────────────────

# ── Feature 6: Produtividade por equipe (import lazy dentro de _aba_produtividade) ──

audit = _importar_resiliente("utils.audit").audit
# necessários no boot (antes do login): batida QR e portal do colaborador por token
processar_qr_se_presente = _importar_resiliente("utils.qrponto").processar_qr_se_presente
processar_portal_se_presente = _importar_resiliente("utils.portal_colaborador").processar_portal_se_presente
processar_privacidade_se_presente = _importar_resiliente("utils.politica_privacidade").processar_privacidade_se_presente

from datetime import datetime, date  # ✅ restaurado — necessário em toda a lógica de app.py




import threading as _threading_sync

# Estado do throttle do auto-sync — process-wide (compartilhado entre sessões),
# não per-sessão. Evita disparar a sincronização mais de 1×/hora no processo.
# Precisa viver no cache_resource: o app.py é reexecutado a cada rerun, então
# um dict no topo do script zerava a cada clique e o sync (download do Sheets +
# push GAS + 90 dias de ponto + extras) disparava em TODO clique.
@st.cache_resource(show_spinner=False)
def _auto_sync_estado() -> dict:
    return {"lock": _threading_sync.Lock(), "ts": 0.0, "running": False}


_auto_sync_state = _auto_sync_estado()
_auto_sync_lock = _auto_sync_state["lock"]


def _auto_sync_ponto_app() -> None:
    """Dispara a sincronização do ponto (Sheets → oficial) em BACKGROUND.

    Antes rodava síncrono (via @st.cache_data 1h) e travava o 1º login da hora
    por vários segundos (push GAS + download CSV + gravação de 90 dias no Turso).
    Agora roda numa thread daemon, no máx. 1×/hora por processo — não bloqueia o
    render. Batidas novas aparecem no próximo refresh."""
    import time as _t
    _agora = _t.time()
    with _auto_sync_lock:
        if _auto_sync_state["running"] or (_agora - _auto_sync_state["ts"] < 3600):
            return
        _auto_sync_state["running"] = True

    def _run() -> None:
        try:
            from utils.backup_turso import turso_ativo as _turso_ativo
            _isolar = _turso_ativo()
        except Exception:
            _isolar = False
        try:
            if _isolar:
                # Processo separado: o libsql segura o GIL em cada consulta e as
                # centenas de consultas do sync congelavam o app inteiro.
                from utils.processo_isolado import rodar_isolado
                rodar_isolado("utils.registros_app", "auto_sincronizar_sheets")
                try:
                    invalidar("registros")
                    _ultima_sync_ponto_cached.clear()
                except Exception:
                    pass
                return
            try:
                from utils.registros_app import auto_sincronizar_sheets
            except ImportError:
                try:
                    from registros_app import auto_sincronizar_sheets
                except ImportError:
                    auto_sincronizar_sheets = None
            if auto_sincronizar_sheets:
                auto_sincronizar_sheets()
        except Exception as _e_sync:
            logger.warning("auto-sync ponto (background): %s", _e_sync)
        finally:
            with _auto_sync_lock:
                _auto_sync_state["ts"] = _t.time()
                _auto_sync_state["running"] = False

    _threading_sync.Thread(target=_run, daemon=True).start()



def _contar_alertas_criticos() -> tuple:
    """Conta alertas críticos/altos para o badge da sidebar.

    Lê o store aquecido em background por home_v2 (`_alertas_estado`) — fonte
    única e não-bloqueante. Sem cache próprio: o store já faz TTL/aquecimento;
    cachear aqui congelaria "0" durante o carregamento. Enquanto não estiver
    pronto, retorna 0 (a home faz polling e força rerun quando os dados chegam).
    """
    try:
        from abas.home_v2 import _alertas_estado
        pronto, alertas = _alertas_estado()
    except Exception:
        return 0, []
    if not pronto:
        return 0, []
    criticos = [a for a in alertas if a.severidade in ("CRÍTICA", "ALTA")]
    return len(criticos), [(a.funcionario, a.mensagem) for a in criticos[:5]]


@st.cache_data(ttl=60, show_spinner=False)
def _aprovacoes_pendentes_cached() -> int:
    """Conta aprovações pendentes. Cacheado 60s — roda na sidebar a cada render
    (troca de aba); sem cache seria 1 ida ao Turso por rerun."""
    try:
        from utils.aprovacao import _contar_pendentes
        return _contar_pendentes()
    except Exception:
        return 0


@st.cache_data(ttl=60, show_spinner=False)
def _ultima_sync_ponto_cached() -> Optional[str]:
    """Última sync automática do ponto. Cacheado 60s — a query rodava a cada
    render (corpo do expander executa mesmo colapsado) = 1 ida ao Turso por rerun."""
    try:
        with get_connection() as _conn:
            _row = _conn.execute(
                "SELECT valor FROM configuracoes WHERE chave='ultima_sync_ponto'"
            ).fetchone()
        return _row[0] if _row else None
    except Exception:
        return None


def _aba_produtividade():
    """Feature 6 — Relatório de produtividade por equipe."""
    from abas.relatorios_extra import secao_produtividade_equipe
    # ✅ FIX: st.header removido — secao_produtividade_equipe já exibe o título,
    # causando duplicação visível na aba Produtividade.
    secao_produtividade_equipe()

# Imports de utilitários KITAGAWA (padronizados)
_db = _importar_resiliente("utils.db")
init_db, migrar_banco, get_connection = _db.init_db, _db.migrar_banco, _db.get_connection
inicializar_banco_otimizado = _importar_resiliente("utils.migrations").inicializar_banco_otimizado
_cache = _importar_resiliente("utils.cache")
get_funcionarios_cached, invalidar = _cache.get_funcionarios_cached, _cache.invalidar

JORNADA_PADRAO = _importar_resiliente("utils.calculos").JORNADA_PADRAO
from config import Config

# Inicializa diretórios e logging uma única vez por processo
Config.initialize()

# --- INICIALIZAÇÃO DO BANCO (único guard por sessão) ---
# Ordem obrigatória: init_db → migrar_banco → inicializar_banco_otimizado → cache.
# init_db cria as tabelas base; migrar_banco adiciona colunas novas;
# inicializar_banco_otimizado executa migrações versionadas (schema_version).
@st.cache_resource(show_spinner=False)
def _boot_banco_uma_vez(versao_schema: str) -> bool:
    """Executa init/migração do banco UMA vez por processo (não por sessão) e por versão do schema.

    `versao_schema` (MIGRATION_VERSION) entra na chave do cache: no Streamlit Cloud, publicar
    código novo nem sempre reinicia o processo, e o cache_resource sobrevive enquanto o corpo
    desta função não muda — a migração nova (ex.: 4.12) nunca rodava até um Reboot manual.

    O schema é global no Turso; refazer a cada login custava ~80 idas à rede
    (migrar_banco faz ~40 PRAGMA table_info + init_db dezenas de CREATE TABLE),
    somando vários segundos ao "login até o início". @st.cache_resource é
    process-wide: roda no 1º boot e as demais sessões recebem o resultado
    cacheado na hora. Cada etapa é isolada (uma queda de stream não impede as
    outras); todas as funções de init são idempotentes.
    """
    _falhas_init = []
    for _etapa, _fn in (("init_db", init_db), ("migrar_banco", migrar_banco),
                        ("inicializar_banco_otimizado", inicializar_banco_otimizado)):
        try:
            _fn()
        except Exception as _e_init:
            _falhas_init.append(_etapa)
            logger.error("Erro ao inicializar banco na etapa %s: %s", _etapa, _e_init)
    if _falhas_init:
        logger.warning("Boot do banco concluído com falhas em: %s", ", ".join(_falhas_init))
    else:
        logger.info("Banco de dados inicializado com sucesso.")
    return not _falhas_init


_boot_ok = _boot_banco_uma_vez(Config.db.MIGRATION_VERSION)
if not _boot_ok:
    # Boot falhou (ex.: queda de stream no 1º acesso) — limpa o cache para que
    # o próximo login retente, em vez de servir a falha para sempre.
    _boot_banco_uma_vez.clear()
st.session_state.db_inicializado = _boot_ok

# Carrega funcionários do cache (st.cache_data — retorna pd.DataFrame)
try:
    df_funcionarios = get_funcionarios_cached("ativo")
    st.session_state.funcionarios_cache = df_funcionarios
except Exception as e:
    _exibir_erro(e, "App")
    df_funcionarios = pd.DataFrame()
    st.session_state.funcionarios_cache = df_funcionarios

# Inicialização de outros estados
if "excel_pronto" not in st.session_state:
    st.session_state.excel_pronto = False

if "final_buffer" not in st.session_state:
    st.session_state.final_buffer = None

hoje = date.today()

# --- SISTEMA DE BACKUP UNIFICADO ---
if "backup_realizado" not in st.session_state:
    try:
        from utils.backup import BackupManager
        manager = BackupManager()
        if manager.backup_automatico_diario():
            st.session_state.backup_realizado = True
            logger.info("Rotina de backup automático verificada/executada com sucesso.")
        else:
            st.session_state.backup_realizado = False  # ✅ FIX: Define estado mesmo em falha
            logger.warning("O sistema de backup automático reportou uma falha.")
    except Exception as e:
        st.session_state.backup_realizado = False  # ✅ FIX: Define estado no except
        logger.error("Erro crítico ao inicializar sistema de backup: %s", e)


# --- INICIALIZAÇÃO DE ESTADOS ---
if "conf_limpar_f" not in st.session_state:
    st.session_state.conf_limpar_f = False
if "conf_limpar_p" not in st.session_state:
    st.session_state.conf_limpar_p = False


def preparar_download_db():
    try:
        db_path = Config.db.get_db_path()
        if db_path.exists():
            with open(db_path, "rb") as f:
                return f.read()
    except Exception as e:
        _exibir_erro(e, "App")
    return None


def processar_escala_excel(df_excel, mes, ano) -> tuple[int, int]:
    """Insere registros de ponto gerados pela escala Excel.

    Returns:
        (inseridos, ignorados) — ignorados são dias que já existiam no banco
        (UNIQUE nome+data) e foram pulados pelo OR IGNORE.
    """
    from calendar import monthrange as _monthrange
    inseridos = 0
    ignorados = 0
    # ✅ FIX Bug 5: usa horários definidos no Config em vez de hardcode "07:00"/"17:00"
    _entrada_str = Config.schedule.ENTRADA_STR   # "08:00"
    _saida_str   = Config.schedule.SAIDA_STR     # "17:00"
    _horas_dia   = Config.schedule.HORAS_DIA_PADRAO  # 8.0
    try:
        _, max_dias_mes = _monthrange(ano, mes)  # ✅ FIX: limita ao nº real de dias do mês
        with get_connection() as temp_conn:
            for _, row in df_excel.iterrows():
                nome = row["Funcionário"]
                dias_trabalhados = row.get("Dias Trabalhados", 0)
                if pd.notna(dias_trabalhados) and dias_trabalhados > 0:
                    dias_validos = min(int(dias_trabalhados), max_dias_mes)
                    for dia in range(1, dias_validos + 1):
                        data_ponto = f"{ano}-{mes:02d}-{dia:02d}"
                        cursor = temp_conn.execute(
                            """
                            INSERT OR IGNORE INTO registros (nome, data, entrada, saida, normal)
                            VALUES (?, ?, ?, ?, ?)
                        """,  # ✅ FIX Bug: OR IGNORE evita duplicatas se a planilha for reimportada
                            (nome, data_ponto, _entrada_str, _saida_str, _horas_dia),
                        )
                        # rowcount == 0 → linha ignorada (já existia)
                        if cursor.rowcount > 0:
                            inseridos += 1
                        else:
                            ignorados += 1
            # commit omitido — get_connection() já faz commit ao sair do bloco with
    except Exception as e:
        logger.error("Erro ao processar escala Excel: %s", e)
    finally:
        # ✅ FIX: invalidar cache de registros para que relatórios/dashboard
        # exibam os dados recém-inseridos sem aguardar o TTL de 5 min.
        try:
            invalidar("registros")
        except Exception:
            pass
    logger.info(
        "processar_escala_excel %02d/%d — inseridos=%d ignorados=%d",
        mes, ano, inseridos, ignorados,
    )
    return inseridos, ignorados


def carregar_funcionarios():
    try:
        with get_connection() as conn:
            query = "SELECT nome FROM funcionarios ORDER BY nome"
            df = pd.read_sql(query, conn)
            return df["nome"].tolist()
    except Exception as e:
        _exibir_erro(e, "App")
        return []


# --- CONFIGURAÇÃO DA PÁGINA ---
try:
    import ctypes
    myappid = "Kitagawa"
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
except Exception:
    pass  # API exclusiva do Windows — falha silenciosa esperada em outros SOs

# Tenta carregar a logo com segurança — frozen-aware (PyInstaller onedir)
if getattr(sys, "frozen", False):
    _logo_path = Path(sys.executable).parent / "logo.png"
    if not _logo_path.exists():
        _mp = getattr(sys, "_MEIPASS", None)
        _logo_path = Path(_mp) / "logo.png" if _mp else _logo_path
else:
    _logo_path = Path(__file__).parent / "logo.png"
if _logo_path.exists():
    try:
        img_logo = Image.open(_logo_path)
    except Exception:
        img_logo = None  # ✅ FIX: proteção contra arquivo corrompido
else:
    img_logo = None


@st.cache_data(ttl=300, show_spinner=False)
def get_ip() -> str:
    """Retorna IP local da máquina. Resultado é cacheado por 5 minutos."""
    # ✅ FIX: context manager garante fechamento mesmo se socket() lançar exceção
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('8.8.8.8', 1))
            return s.getsockname()[0]
    except Exception:
        return '127.0.0.1'


# --- MENSAGEM ALEATÓRIA DE BOAS-VINDAS ---
# Sorteada aqui (nível de módulo) para ser estável entre reruns.
# O st.toast() é disparado dentro de main(), após a autenticação,
# para não exibir a mensagem na tela de login/setup.
if "boas_vindas" not in st.session_state:
    st.session_state.boas_vindas = random.choice(Config.ui.MENSAGENS_BOAS_VINDAS)

if "_tema_kitagawa" not in st.session_state:
    try:
        from utils.db_config import get_configuracao as _get_cfg_tema
        st.session_state["_tema_kitagawa"] = _get_cfg_tema("tema_padrao", "🌞 Claro") or "🌞 Claro"
    except Exception:
        st.session_state["_tema_kitagawa"] = "🌞 Claro"

# --- SISTEMA DE NOTIFICAÇÕES AUTOMÁTICAS ---
# ✅ FIX: movido para dentro de main() — antes ficava no nível de módulo,
# disparando os toasts na tela de login antes do usuário autenticar.

# --- HEALTH CHECK AUTOMÁTICO DE STARTUP ---
if "saude_sistema" not in st.session_state:
    try:
        from utils.health import verificar_saude_sistema
        st.session_state.saude_sistema = verificar_saude_sistema()
        _status = st.session_state.saude_sistema.get("status", "ok")
        if _status == "error":
            logger.error("Health check: sistema com erros críticos.")
        elif _status == "warning":
            logger.warning("Health check: sistema com avisos.")
        else:
            logger.info("Health check: sistema saudável.")
    except Exception as _e_health:
        logger.warning("Health check não disponível: %s", _e_health)
        st.session_state.saude_sistema = {"status": "unknown", "checks": []}


def main():
    # ── Auto-sync: ponto (1h TTL) ─────────────────────────────────────────
    _auto_sync_ponto_app()

    # ── Aviso de férias por WhatsApp: 1×/sessão e 1×/dia, só se ligado no painel da aba Férias ──
    try:
        from utils.alertas_whatsapp import verificar_e_notificar_ferias
        verificar_e_notificar_ferias()
    except Exception as _e_af:
        logging.getLogger(__name__).warning("aviso de férias por WhatsApp: %s", _e_af)

    # ── Resumo semanal de vencimentos no WhatsApp: 1×/sessão, em segundo plano (vencimentos.py) ──
    if not st.session_state.get("_venc_semanal_verificado"):
        st.session_state["_venc_semanal_verificado"] = True
        try:
            import threading as _th_venc
            from utils.vencimentos import verificar_e_enviar_semanal
            _th_venc.Thread(target=verificar_e_enviar_semanal, daemon=True).start()
        except Exception as _e_venc:
            logging.getLogger(__name__).warning("aviso semanal de vencimentos: %s", _e_venc)

    # ── PWA: manifest + ícones instaláveis ───────────────────────────────
    try:
        from utils.pwa import inicializar_pwa as _pwa
    except ImportError:
        try:
            from pwa import inicializar_pwa as _pwa
        except ImportError:
            _pwa = None
    if _pwa:
        _pwa()

    # ── CSS global de layout ──────────────────────────────────────────────
    st.markdown("""
    <style>
    /* ── Sidebar: largura inicial configurável via CSS var ── */
    :root { --sidebar-w: 260px; }

    /* Sidebar aberta */
    section[data-testid="stSidebar"][aria-expanded="true"],
    section[data-testid="stSidebar"]:not([aria-expanded="false"]) {
        min-width: var(--sidebar-w) !important;
        max-width: var(--sidebar-w) !important;
        width:     var(--sidebar-w) !important;
        position: relative !important;
        overflow: visible !important;
        transition: width .18s, min-width .18s, max-width .18s;
    }

    /* ── SIDEBAR COLAPSADA — remove do fluxo e main preenche a tela ── */
    section[data-testid="stSidebar"][aria-expanded="false"] {
        min-width: 0 !important;
        max-width: 0 !important;
        width:     0 !important;
        overflow:  hidden !important;
        transition: width .18s, min-width .18s, max-width .18s;
    }

    /* CSS :has() — Chrome 105+, Edge 105+, Firefox 121+, Safari 15.4+ */
    .stApp:has(section[data-testid="stSidebar"][aria-expanded="false"])
        section[data-testid="stMain"] {
        margin-left: 0 !important;
        width: 100vw !important;
        max-width: 100vw !important;
        flex: 1 1 100vw !important;
    }

    /* ── Alça de resize (borda direita da sidebar) ── */
    #kit-resize-handle {
        position: fixed;
        top: 0;
        width: 6px;
        height: 100vh;
        cursor: col-resize;
        z-index: 9999;
        background: transparent;
        transition: background .2s;
    }
    #kit-resize-handle:hover,
    #kit-resize-handle.dragging {
        background: rgba(77,166,255,.4);
    }

    /* ── Header e decorações nativas do Streamlit — ocultos ──
       O header fica transparente e sem altura, mas NÃO display:none: na 1.65 o botão que
       reabre o menu lateral (stExpandSidebarButton) mora dentro dele — escondido, o
       celular (menu começa fechado) não tinha como navegar. */
    header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0 !important;
        min-height: 0 !important;
        overflow: visible !important;
        pointer-events: none !important;
    }
    header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"] {
        pointer-events: auto !important;
        position: fixed !important;
        top: 10px; left: 10px; z-index: 999991;
        background: var(--secondary-background-color, #f0f2f6) !important;
        border-radius: 8px !important;
        box-shadow: 0 1px 4px rgba(0,0,0,.18) !important;
    }
    [data-testid="stDecoration"] {
        display: none !important;
    }
    /* Barra de ferramentas: some tudo (Deploy, menu ⋮...) menos o caminho até o botão do menu */
    [data-testid="stToolbar"] {
        background: transparent !important;
        pointer-events: none !important;
    }
    [data-testid="stToolbar"] *:not([data-testid="stExpandSidebarButton"]):not(:has([data-testid="stExpandSidebarButton"])):not([data-testid="stExpandSidebarButton"] *) {
        display: none !important;
    }

    /* ── Celular: menu lateral mais curto (sem a logo grande) para chegar logo às telas ── */
    @media (max-width: 767px) {
        section[data-testid="stSidebar"] [data-testid="stImage"] { display: none !important; }
    }

    /* ── Colapsa iframes invisíveis de script: st.iframe(..., alt="kit-script") ── */
    .stApp [data-testid="stElementContainer"]:has(iframe[title="kit-script"]) {
        position: absolute !important;
        height: 0 !important;
        width: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
        overflow: hidden !important;
        pointer-events: none !important;
    }
    .stApp iframe[title="kit-script"] {
        height: 0 !important;
        min-height: 0 !important;
        border: 0 !important;
    }

    /* ── Botão de colapso do Streamlit — sempre visível ── */
    [data-testid="collapsedControl"] {
        display: flex !important;
        visibility: visible !important;
        opacity: 1 !important;
        z-index: 9998 !important;
    }

    /* ── Container principal ── */
    .block-container,
    [data-testid="stMainBlockContainer"] {
        max-width: 100% !important;
        width: 100% !important;
        padding-left: 1.2rem !important;
        padding-right: 1.2rem !important;
        padding-top: 0.8rem !important;
        padding-bottom: 1rem !important;
    }
    section[data-testid="stMain"] {
        flex: 1 1 0% !important;
        min-width: 0 !important;
        overflow-x: hidden !important;
        transition: width .18s, margin-left .18s;
    }
    .stApp > div:first-child {
        display: flex !important;
        flex-direction: row !important;
        min-height: 100vh !important;
        width: 100vw !important;
    }
    </style>
    """, unsafe_allow_html=True)

    # ── JS: resize handle + preenche tela quando sidebar colapsa ──────────
    st.iframe("""
    <script>
    (function() {
        var MIN_W = 180, MAX_W = 480, STORE_KEY = 'kit_sidebar_w';

        /* ── Aplica largura via CSS var no documento pai ── */
        function setWidth(w) {
            w = Math.max(MIN_W, Math.min(MAX_W, w));
            window.parent.document.documentElement.style.setProperty('--sidebar-w', w + 'px');
            try { localStorage.setItem(STORE_KEY, w); } catch(e) {}
        }

        /* ── Restaura largura salva ── */
        function restoreWidth() {
            try {
                var saved = parseInt(localStorage.getItem(STORE_KEY));
                if (saved >= MIN_W && saved <= MAX_W) setWidth(saved);
            } catch(e) {}
        }

        /* ── Cria / posiciona a alça de resize ── */
        function setupHandle() {
            var doc = window.parent.document;
            var sidebar = doc.querySelector('[data-testid="stSidebar"]');
            if (!sidebar) return;

            var handle = doc.getElementById('kit-resize-handle');
            if (!handle) {
                handle = doc.createElement('div');
                handle.id = 'kit-resize-handle';
                doc.body.appendChild(handle);
            }

            /* Posiciona a alça na borda direita da sidebar */
            function reposHandle() {
                var rect = sidebar.getBoundingClientRect();
                handle.style.left = (rect.right - 3) + 'px';
                /* Esconde quando sidebar está colapsada */
                handle.style.display = rect.width < 60 ? 'none' : 'block';
            }
            reposHandle();

            /* ── Arrastar para redimensionar ── */
            var dragging = false, startX = 0, startW = 0;

            handle.addEventListener('mousedown', function(e) {
                e.preventDefault();
                dragging = true;
                handle.classList.add('dragging');
                startX = e.clientX;
                startW = sidebar.getBoundingClientRect().width;
                doc.body.style.userSelect = 'none';
                doc.body.style.cursor = 'col-resize';
            });

            doc.addEventListener('mousemove', function(e) {
                if (!dragging) return;
                var newW = startW + (e.clientX - startX);
                setWidth(newW);
                reposHandle();
            });

            doc.addEventListener('mouseup', function() {
                if (!dragging) return;
                dragging = false;
                handle.classList.remove('dragging');
                doc.body.style.userSelect = '';
                doc.body.style.cursor = '';
                reposHandle();
            });

            /* Reposiciona no resize da janela */
            window.parent.addEventListener('resize', reposHandle);

            /* Observa mudanças na sidebar (colapso/expansão do Streamlit) */
            var obs = new MutationObserver(reposHandle);
            obs.observe(sidebar, { attributes: true, attributeFilter: ['style','class'] });
        }

        /* ── Quando sidebar colapsa / expande: main preenche / volta ── */
        function watchCollapse() {
            var doc = window.parent.document;
            var sidebar = doc.querySelector('[data-testid="stSidebar"]');
            if (!sidebar) return;

            /* ÚNICA fonte de verdade: aria-expanded
               NÃO verificar transform (está em animação ao expandir)
               O CSS cuida da sidebar; este JS só ajusta o stMain (fallback p/ :has()) */
            function collapsed() {
                return sidebar.getAttribute('aria-expanded') === 'false';
            }

            function applyFill() {
                var main = doc.querySelector('section[data-testid="stMain"]');
                if (!main) return;
                if (collapsed()) {
                    main.style.setProperty('margin-left', '0',     'important');
                    main.style.setProperty('width',       '100vw', 'important');
                    main.style.setProperty('max-width',   '100vw', 'important');
                    main.style.setProperty('flex',        '1 1 100vw', 'important');
                } else {
                    /* Remove todos os overrides — volta ao CSS padrão */
                    main.style.removeProperty('margin-left');
                    main.style.removeProperty('width');
                    main.style.removeProperty('max-width');
                    main.style.removeProperty('flex');
                }
                /* Reposiciona a alça de resize */
                var handle = doc.getElementById('kit-resize-handle');
                if (handle) {
                    var rect = sidebar.getBoundingClientRect();
                    handle.style.display = collapsed() ? 'none' : 'block';
                    handle.style.left    = (rect.right - 3) + 'px';
                }
            }

            applyFill(); // checagem inicial

            /* Observer apenas em aria-expanded — não style/class (evita loop) */
            var obs2 = new MutationObserver(applyFill);
            obs2.observe(sidebar, {
                attributes: true,
                attributeFilter: ['aria-expanded'],
            });
        }

        function init() {
            restoreWidth();
            setupHandle();
            watchCollapse();
        }

        /* Aguarda Streamlit renderizar a sidebar */
        var tries = 0;
        var timer = setInterval(function() {
            if (window.parent.document.querySelector('[data-testid="stSidebar"]')) {
                clearInterval(timer);
                init();
            } else if (++tries > 30) {
                clearInterval(timer);
            }
        }, 200);
    })();
    </script>
    """, height=1, alt="kit-script")

    # ── Estilos CSS globais — aplicados em TODAS as abas ─────────────────
    try:
        from utils.ui_estilo import aplicar_estilos
        aplicar_estilos()
    except Exception:
        pass  # tema indisponível (primeiro carregamento ou import faltando)

    # ── Busca rápida — sidebar ────────────────────────────────────────────
    # CSS para estilizar o campo e os resultados da busca
    st.sidebar.markdown("""
    <style>
    /* ── campo de busca ── */
    div[data-testid="stSidebar"] div[data-testid="stTextInput"] input {
        border-radius: 20px !important;
        border: 1.5px solid rgba(100,130,180,0.30) !important;
        padding-left: 14px !important;
        font-size: 13px !important;
        transition: border-color .2s, box-shadow .2s !important;
    }
    div[data-testid="stSidebar"] div[data-testid="stTextInput"] input:focus {
        border-color: #1d74e7 !important;
        box-shadow: 0 0 0 3px rgba(29,116,231,.15) !important;
    }
    /* ── cabeçalho de seção dos resultados ── */
    .bs-sec {
        font-size: 10px;
        font-weight: 700;
        letter-spacing: .2px;
        color: #6b8aaa;
        margin: 8px 0 4px;
        padding: 0 2px;
    }
    /* ── card de resultado ── */
    .bs-card {
        display: flex;
        align-items: center;
        gap: 9px;
        padding: 7px 10px;
        border-radius: 9px;
        border: 0.5px solid rgba(100,130,180,0.18);
        background: var(--background-color, #fff);
        margin-bottom: 4px;
        cursor: pointer;
    }
    .bs-card:hover { border-color: #1d74e7; background: rgba(29,116,231,.05); }
    .bs-ico { font-size: 14px; flex-shrink: 0; }
    .bs-txt { flex: 1; min-width: 0; }
    .bs-nome { font-size: 12px; font-weight: 600;
                color: var(--text-color,#1a2a3a);
                white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .bs-sub  { font-size: 10px; color: #7a90a8; margin-top: 1px; }
    .bs-arr  { font-size: 11px; color: #1d74e7; flex-shrink: 0; }
    /* ── sem resultado ── */
    .bs-empty {
        text-align: center; font-size: 12px; color: #94a3b8;
        padding: 10px 0 6px;
    }
    /* ── esconde o label do input ── */
    div[data-testid="stSidebar"] div[data-testid="stTextInput"] label { display: none !important; }
    </style>
    """, unsafe_allow_html=True)

    # Campo de busca
    st.sidebar.markdown(
        "<div style='font-size:11px;font-weight:600;color:#6b8aaa;"
        "letter-spacing:.2px;margin-bottom:4px;"
        "display:flex;justify-content:space-between;align-items:center;'>"
        "<span>Busca rápida</span>"
        "<span style='font-size:10px;background:rgba(100,130,180,.12);"
        "border:1px solid rgba(100,130,180,.25);border-radius:4px;"
        "padding:1px 5px;letter-spacing:0;color:#8aa;font-weight:500;'>"
        "Ctrl+B</span>&nbsp;<span title='Esc limpa o campo' "
        "style='font-size:.7em;opacity:.6'>· Esc</span></div>",
        unsafe_allow_html=True,
    )
    _termo_busca = st.sidebar.text_input(
        "busca",
        placeholder="Aba, funcionário, matrícula...",
        key="busca_rapida_sidebar",
        label_visibility="collapsed",
    )
    # ── Ctrl+B: foca o campo de busca da sidebar ─────────────────────────
    st.iframe("""
    <script>
    (function() {
        function _focarBusca(e) {
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
                e.preventDefault();
                e.stopPropagation();
                var sidebar = window.parent.document.querySelector(
                    '[data-testid="stSidebar"]'
                );
                if (!sidebar) return;
                var input = sidebar.querySelector('input[type="text"]');
                if (input) {
                    input.focus();
                    input.select();
                }
            }
        }
        // Garante que não duplica o listener a cada rerun do Streamlit
        window.parent.document.removeEventListener('keydown', _focarBusca, true);
        window.parent.document.addEventListener('keydown', _focarBusca, true);
        // Esc: limpa e desfoca o campo de busca
        function _limparBusca(e) {
            if (e.key === 'Escape') {
                var sidebar = window.parent.document.querySelector('[data-testid="stSidebar"]');
                if (!sidebar) return;
                var input = sidebar.querySelector('input[type="text"]');
                if (input && input === window.parent.document.activeElement) {
                    input.value = '';
                    input.blur();
                    input.dispatchEvent(new Event('input', {bubbles: true}));
                }
            }
        }
        window.parent.document.removeEventListener('keydown', _limparBusca, true);
        window.parent.document.addEventListener('keydown', _limparBusca, true);
    })();
    """, height=1, alt="kit-script")

    # ── Tour guiado (primeira vez) + atalhos Alt+H/F/D/R ─────────────────
    st.iframe("""
    <script>
    (function() {
        var _doc = window.parent.document;

        // ── Alt+H → Início | Alt+F → Funcionários | Alt+D → Dashboard | Alt+R → Registrar Ponto ──
        function _altNav(e) {
            if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
            var _map = { h: 'Início', f: 'Funcionários', d: 'Dashboard', r: 'Registrar Ponto' };
            var dest = _map[e.key.toLowerCase()];
            if (!dest) return;
            e.preventDefault();
            // Preenche o campo de busca com o destino para acionar navegação
            var sidebar = _doc.querySelector('[data-testid="stSidebar"]');
            if (!sidebar) return;
            var input = sidebar.querySelector('input[type="text"]');
            if (!input) return;
            var setter = Object.getOwnPropertyDescriptor(
                window.parent.HTMLInputElement.prototype, 'value'
            ).set;
            setter.call(input, dest);
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.focus();
        }
        _doc.removeEventListener('keydown', _altNav, true);
        _doc.addEventListener('keydown', _altNav, true);

        // ── Tour guiado — exibido uma vez por navegador ───────────────────
        var TOUR_KEY = 'kit_tour_v1_concluido';
        function _tourDone() {
            try { return localStorage.getItem(TOUR_KEY) === '1'; } catch(e) { return true; }
        }
        function _fecharTour() {
            try { localStorage.setItem(TOUR_KEY, '1'); } catch(e) {}
            var o = _doc.getElementById('kit-tour-overlay');
            if (o) o.remove();
        }

        if (_tourDone()) return;

        var _passos = [
            { t: '👋 Bem-vindo ao Sistema Kitagawa!',
              d: 'Este tour rápido mostrará as principais funcionalidades. Clique em Próximo para continuar ou Pular Tour para fechar.' },
            { t: '🔍 Busca Rápida (Ctrl+B)',
              d: 'Pressione <b>Ctrl+B</b> para abrir a busca rápida e encontrar qualquer módulo ou funcionário pelo nome.' },
            { t: '⭐ Favoritos',
              d: 'Fixe até 5 módulos favoritos em <b>Configurações → Favoritos</b> para acesso rápido no topo do menu lateral.' },
            { t: '🏠 Página Inicial',
              d: 'A página Início mostra alertas críticos, aniversários do dia e atalhos para todos os módulos. Use <b>🎛️ Personalizar Início</b> na barra lateral para escolher quais seções exibir.' },
            { t: '⌨️ Atalhos de Teclado',
              d: '<b>Ctrl+B</b>: busca rápida · <b>Esc</b>: limpar busca<br><b>Alt+H</b>: Início · <b>Alt+F</b>: Funcionários<br><b>Alt+D</b>: Dashboard · <b>Alt+R</b>: Registrar Ponto' },
        ];
        var _passo = 0;

        function _renderTour() {
            var o = _doc.getElementById('kit-tour-overlay');
            if (!o) {
                o = _doc.createElement('div');
                o.id = 'kit-tour-overlay';
                o.style.cssText = 'position:fixed;top:0;left:0;right:0;bottom:0;'
                    + 'background:rgba(0,0,0,.55);z-index:99999;display:flex;'
                    + 'align-items:center;justify-content:center;'
                    + 'font-family:-apple-system,BlinkMacSystemFont,sans-serif';
                _doc.body.appendChild(o);
            }
            var p = _passos[_passo];
            o.innerHTML = '<div style="background:#fff;border-radius:16px;padding:32px;'
                + 'max-width:440px;width:90%;box-shadow:0 20px 60px rgba(0,0,0,.3);text-align:center">'
                + '<div style="font-size:1.25rem;font-weight:700;color:#1a3a5c;margin-bottom:12px">' + p.t + '</div>'
                + '<div style="font-size:.92rem;color:#444;margin-bottom:24px;line-height:1.65">' + p.d + '</div>'
                + '<div style="display:flex;gap:10px;justify-content:center">'
                + '<button id="kt-pular" style="padding:9px 18px;border:1px solid #ccc;background:#f5f5f5;'
                +     'border-radius:8px;cursor:pointer;font-size:.85rem">Pular Tour</button>'
                + (_passo > 0 ? '<button id="kt-ant" style="padding:9px 18px;border:1px solid #ccc;'
                +     'background:#fff;border-radius:8px;cursor:pointer;font-size:.85rem">← Anterior</button>' : '')
                + '<button id="kt-prox" style="padding:9px 18px;background:#1d74e7;color:#fff;border:none;'
                +     'border-radius:8px;cursor:pointer;font-size:.9rem;font-weight:600">'
                + (_passo < _passos.length - 1 ? 'Próximo →' : '✓ Concluir') + '</button>'
                + '</div>'
                + '<div style="margin-top:14px;font-size:.72rem;color:#aaa">'
                + (_passo + 1) + ' / ' + _passos.length + '</div></div>';
            _doc.getElementById('kt-pular').onclick = _fecharTour;
            var antBtn = _doc.getElementById('kt-ant');
            if (antBtn) antBtn.onclick = function() { _passo--; _renderTour(); };
            _doc.getElementById('kt-prox').onclick = function() {
                if (_passo < _passos.length - 1) { _passo++; _renderTour(); }
                else { _fecharTour(); }
            };
        }

        var _tries = 0;
        var _ti = setInterval(function() {
            if (_doc.querySelector('[data-testid="stSidebar"]') || ++_tries > 20) {
                clearInterval(_ti);
                if (!_tourDone()) _renderTour();
            }
        }, 600);
    })();
    </script>
    """, height=1, alt="kit-script")

    # ── Balão chatbot flutuante ───────────────────────────────────────────────
    st.iframe("""
    <style>
    #kit-chat-fab {
        position: fixed; bottom: 24px; right: 24px;
        width: 54px; height: 54px;
        background: linear-gradient(135deg, #1a3a5c, #2d6a9f);
        color: #fff; border-radius: 50%; font-size: 26px;
        display: flex; align-items: center; justify-content: center;
        cursor: pointer; z-index: 8888;
        box-shadow: 0 4px 14px rgba(0,0,0,.35);
        transition: transform .15s, box-shadow .15s;
        user-select: none;
    }
    #kit-chat-fab:hover { transform: scale(1.1); box-shadow: 0 6px 18px rgba(0,0,0,.45); }
    #kit-chat-tooltip {
        position: fixed; bottom: 84px; right: 18px;
        background: #1a3a5c; color: #fff; padding: 6px 12px;
        border-radius: 8px; font-size: 13px; white-space: nowrap;
        z-index: 8888; display: none; pointer-events: none;
    }
    </style>
    <div id="kit-chat-tooltip">💬 Assistente IA</div>
    <div id="kit-chat-fab" title="Assistente IA"
         onmouseenter="document.getElementById('kit-chat-tooltip').style.display='block'"
         onmouseleave="document.getElementById('kit-chat-tooltip').style.display='none'"
         onclick="(function(){
            var doc = window.parent.document;
            var btns = doc.querySelectorAll('[data-testid=stSidebar] button');
            for(var b of btns){
                if(b.textContent.trim().includes('Chatbot RH') ||
                   b.textContent.trim().includes('Assistente')){
                    b.click(); return;
                }
            }
            window.parent.location.search = '?chatbot=1';
         })()">💬</div>
    """, height=1, alt="kit-script")

    if _termo_busca and len(_termo_busca.strip()) >= 2:
        import unicodedata as _ud

        def _norm(s: str) -> str:
            return (
                _ud.normalize("NFD", str(s or "").lower())
                .encode("ascii", errors="ignore")
                .decode()
            )

        _q = _norm(_termo_busca)

        # ── ícones por aba ─────────────────────────────────────────────────
        _ABA_ICO = {
            "Início": "🏠", "Registrar Ponto": "✏️", "QR Ponto": "📱",
            "Escala": "📋", "Funcionários": "👥", "Dashboard": "📊",
            "Alertas": "🔔", "Relatórios de Ponto": "📄", "Absenteísmo": "📉",
            "Pagamentos e Trabalhistas": "💰", "Fechamento de Mês": "📅",
            "Produtividade": "📈", "Banco de Horas": "🏦", "Férias": "☀️",
            "Atestados": "❤️", "Ocorrências": "⚠️", "Período Operacional": "🗓️",
            "WhatsApp": "💬", "Feriados": "🎉", "Configurações": "⚙️",
            "Auditoria": "🛡️", "Ajuda": "📖",
            "Cursos NR": "🎓",
            "PGRTR / PCMSO / LTCAT": "🩺",
            "Calculadora de Rescisão": "🧮",
            "CAT": "🚨",
            "Compliance SST": "✅",
            "Vencimentos": "📅",
            "Advertências": "📋",
            "Assinaturas gov.br": "✍️",
            "Onboarding": "🧭",
            "Afastamentos": "🏥",
            "Folha Mensal": "💼",
            "Assistente de Folha": "✨",
            "Adiantamentos e Vales": "💵",
            "Pensão Alimentícia": "⚖️",
            "Recrutamento": "🧲",
            "Desligamento": "🚪",
            "PPP": "📜",
            "Tabelas Legais": "📑",
        }

        # ── Mapa de abas com palavras-chave ───────────────────────────────
        _ABAS_KW = {
            "Início":                   "inicio home principal painel bem vindo",
            "Registrar Ponto":          "ponto registrar batida entrada saida horario",
            "QR Ponto":                 "qr qrcode celular mobile scanner",
            "Escala":                   "escala turno folga calendario plantao revezamento",
            "Funcionários":             "funcionario colaborador cadastro admissao cpf matricula ficha demitido",
            "Dashboard":                "dashboard grafico kpi indicador estatistica resumo metricas",
            "Alertas":                  "alerta notificacao critico aviso pendente alarme urgente",
            "Relatórios de Ponto":      "relatorio espelho horas historico exportar",
            "Absenteísmo":              "absenteismo falta ausencia atraso taxa",
            "IA Avançada":              "ia inteligencia artificial previsao faltas atrasos padrao turnover rotatividade sazonalidade cid ocupacional risco desligamento analytics",
            "Arquivo Digital":           "arquivo digital documento funcionario pdf rg cpf ctps aso atestado contrato epi certidao",
            "Ficha do Funcionário":      "ficha funcionario pasta digital documentos aso epi cursos ocorrencias historico arquivo disco",
            "Burnout":                   "burnout esgotamento fadiga risco saude mental stress sobrecarga indicador alerta score",
            "Pagamentos e Trabalhistas":"holerite pagamento salario decimo 13 ferias rescisao inss irrf fgts trabalhista",
            "Fechamento de Mês":        "fechamento mes exportar excel contabil dre consolidado",
            "Produtividade":            "produtividade desempenho performance equipe ranking eficiencia",
            "Banco de Horas":           "banco horas saldo extras compensacao debito credito",
            "Férias":                   "ferias licenca descanso periodo aquisitivo gozo agendar",
            "Atestados":                "atestado medico afastamento cid doenca laudo licenca",
            "EPI":                      "epi equipamento protecao individual nr6 ca capacete luva oculos bota uniforme roupa vestimenta camisa calca bone macacao colete",
            "Ocorrências":              "ocorrencia advertencia disciplinar suspensao falta termo boletinho acidente",
            "Período Operacional":      "periodo safra entressafra manutencao operacional ciclo",
            "WhatsApp":                 "whatsapp mensagem notificacao zap wpp enviar",
            "Feriados":                 "feriado data comemorativa nacional municipal estadual calendario",
            "Configurações":            "configuracao sistema backup usuario senha tema aparencia menu settings",
            "Auditoria":                "auditoria log historico alteracao rastreio acesso trilha",
            "Ajuda":                    "ajuda manual tutorial documentacao suporte como usar help duvida",
            "Cursos NR":                "curso treinamento nr norma regulamentadora nr1 nr6 nr7 nr11 nr12 nr17 nr23 nr26 nr31 nr35 certificado carga horaria vencimento validade reciclagem seguranca trabalho",
            "PGRTR / PCMSO / LTCAT":   "pcmso pgrtr ltcat programa controle medico saude ocupacional gerenciamento riscos laudo tecnico ambiental aso exame periodico admissional demissional medico crm nr7 nr9 sst vigencia vencimento funcao cargo periodicidade",
            "CNH":                      "cnh carteira habilitacao motorista categoria validade vencimento renovacao habilitado dirigir veiculo caminhao onibus tratorista driver",
            "Guia do FGTS":             "fgts guia gfd deposito recolhimento mensal competencia vencimento trabalhadores empregador caixa economica federal boleto pix digital relatorio detalhe",
            "Ordem de Serviço":         "ordem servico os nr1 seguranca medicina trabalho epi proibicao risco funcao obra assinatura admissao mudanca funcao mte portaria",
            "Ambiental":                "ambiental embalagem agrotóxico devoluçao logistica reversa kit mitigacao foto comprovante ibama mapa lei agrotóxicos",
            "Calculadora de Rescisão":  "rescisao calcular verba trabalhista aviso previo ferias 13 salario demissao pedido justa causa acordo fgts multa inss irrf",
            "Compliance SST":           "compliance sst vencimento cnh nr epi ca certificado ferias pendente auditoria semaforo",
            "Vencimentos":              "vencimento validade vencer vencido aso exame nr curso cnh experiencia contrato epi ca documento whatsapp semanal",
            "CAT":                      "cat acidente trabalho comunicacao inss lesao obito afastamento tipico trajeto doenca ocupacional",
            "Assinaturas gov.br":       "assinatura assinar gov.br govbr iti assinador digital eletronica contrato ordem servico os nr01 advertencia epi recibo pdf",
            "Advertências":             "advertencia suspensao disciplinar formal termo escrito verbal clt 474 482 falta comportamento reincidencia",
            "Onboarding":               "onboarding integracao novo funcionario checklist admissao documentos epi treinamento crachá acesso boas vindas",
            "Afastamentos":             "afastamento inss auxilio doenca b31 b91 maternidade paternidade licenca cid protocolo beneficio previdencia",
            "Folha Mensal":             "folha mensal pagamento processamento automatizado proventos descontos liquido inss irrf fgts holerite competencia",
            "Assistente de Folha":      "assistente folha ponto apuracao previa lancar horas extras faltas noturno",
            "Adiantamentos e Vales":    "adiantamento vale quinzena desconto folha recibo mercado emprestimo",
            "Pensão Alimentícia":       "pensao alimenticia judicial desconto folha beneficiario processo irrf comprovante",
            "Recrutamento":             "recrutamento selecao vaga candidato entrevista contratar safra safrista admissao",
            "Desligamento":             "desligamento demissao rescisao saida devolucao epi uniforme ferramenta exame demissional",
            "PPP":                      "ppp perfil profissiografico previdenciario in inss 128 riscos epi aso historico ocupacional demissao aposentadoria especial",
            "Tabelas Legais":           "tabelas legais inss irrf aliquota faixa salario minimo teto competencia vigencia legislacao 2026",
            "Estoque de Peças":         "pecas peca estoque oficina mecanica maquina os ordem servico pneu filtro almoxarifado compra fornecedor",
            "Insumos Agrícolas":        "insumos insumo adubo fertilizante defensivo agrotoxico semente estoque aplicacao talhao fazenda validade",
            "Lavoura":                  "lavoura chuva chuvas pluviometro milimetro colheita atr tonelada frente drone aviao aerea maturador pre seca calcario gesso granel",
            "Abastecimento":            "abastecimento combustivel diesel gasolina etanol arla litros frota veiculo placa condutor motorista consumo km horimetro",
            "Transporte Rural":         "transporte rural onibus van viagem passageiros vistoria nr31 veiculo placa motorista",
            "Aprovações":               "aprovacao aprovar pedido solicitacao pendente portal ferias hora extra abono",
            "Portal do Colaborador":    "portal colaborador funcionario link pin holerite comunicado ciencia pedido",
            "Saúde do Sistema":         "saude sistema health check diagnostico banco latencia backup disco lento erro",
            "Gerenciar Backups":        "backup copia seguranca restaurar drive nuvem turso",
            "Usuários & Permissões":    "usuario usuarios permissao perfil acesso login senha rbac",
            "Benefícios VT/VA":         "beneficio vale transporte alimentacao refeicao vt va vr cesta",
        }

        # Pontua abas — todas as do menu (as sem palavras-chave acima são achadas pelo nome)
        try:
            from utils.menu_config import ABAS_MENU as _ABAS_MENU_BUSCA
            _todas_abas = dict.fromkeys([_n for _n, _ in _ABAS_MENU_BUSCA] + list(_ABAS_KW))
        except Exception:
            _todas_abas = dict.fromkeys(_ABAS_KW)
        _res_abas = []
        for _aba in _todas_abas:
            _kw = _ABAS_KW.get(_aba, "")
            _score = 0
            _aba_n = _norm(_aba)
            if _q == _aba_n:
                _score = 100
            elif _aba_n.startswith(_q):
                _score = 80
            elif _q in _aba_n:
                _score = 70
            else:
                for _w in _kw.split():
                    if _q in _norm(_w):
                        _score = max(_score, 50)
                        break
            if _score > 0 and pode_acessar_aba(_aba):
                _res_abas.append((_score, _aba))
        _res_abas.sort(reverse=True)

        # Pontua funcionários
        _res_funcs = []
        try:
            # Perfis sem a aba Funcionários (ex.: mecânico) não veem dados dos funcionários na busca
            _df_s = get_funcionarios_cached("ativo") if pode_acessar_aba("Funcionários") else pd.DataFrame()
            if not _df_s.empty:
                for _, _fr in _df_s.iterrows():
                    _nn = _norm(str(_fr.get("nome", "")))
                    _nm = _norm(str(_fr.get("matricula", "") or ""))
                    _nf = _norm(str(_fr.get("funcao", "") or ""))
                    _score = 0
                    if _q in _nn:
                        _score = 90 if _nn.startswith(_q) else 70
                    elif _q in _nm or _q in _nf:
                        _score = 50
                    if _score > 0:
                        _res_funcs.append((_score, str(_fr["nome"]),
                                           str(_fr.get("funcao", "") or ""),
                                           str(_fr.get("equipe", "") or "")))
        except Exception:
            pass
        _res_funcs.sort(reverse=True)

        total = len(_res_abas) + len(_res_funcs)

        def _ir_da_busca(**destino):
            # Callback (roda antes do próximo render): só aqui dá para limpar o campo da busca
            st.session_state.update(destino)
            st.session_state["busca_rapida_sidebar"] = ""

        with st.sidebar:
            if total == 0:
                st.markdown(
                    f"<div class='bs-empty'>Nenhum resultado para<br>"
                    # ✅ FIX XSS: html.escape() previne injeção de HTML via campo de busca
                    f"<b>{__import__('html').escape(str(_termo_busca))}</b></div>",
                    unsafe_allow_html=True,
                )
            else:
                # ── Abas ──────────────────────────────────────────────────
                if _res_abas:
                    st.markdown("<div class='bs-sec'>📂 Abas</div>",
                                unsafe_allow_html=True)
                    for _, _aba in _res_abas[:5]:
                        _ico = _ABA_ICO.get(_aba, "▪️")
                        # Card visual + botão invisível por cima
                        st.markdown(
                            f"<div class='bs-card'>"
                            f"<span class='bs-ico'>{_ico}</span>"
                            f"<span class='bs-txt'>"
                            f"<div class='bs-nome'>{_aba}</div>"
                            f"</span>"
                            f"<span class='bs-arr'>›</span>"
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                        st.button(
                            _aba, key=f"_bs_aba_{_aba}",
                            width="stretch",
                            help=f"Ir para {_aba}",
                            on_click=_ir_da_busca, kwargs={"_navegar_para_aba": _aba},
                        )

                # ── Funcionários ──────────────────────────────────────────
                if _res_funcs:
                    st.markdown("<div class='bs-sec'>👤 Funcionários</div>",
                                unsafe_allow_html=True)
                    for _, _fn, _ff, _fe in _res_funcs[:4]:
                        _sub_parts = [p for p in [_ff[:20] if _ff else "", _fe[:12] if _fe else ""] if p]
                        _sub = " · ".join(_sub_parts) if _sub_parts else "Ativo"
                        st.markdown(
                            f"<div class='bs-card'>"
                            f"<span class='bs-ico'>👤</span>"
                            f"<span class='bs-txt'>"
                            f"<div class='bs-nome'>{_fn}</div>"
                            f"<div class='bs-sub'>{_sub}</div>"
                            f"</span>"
                            f"<span class='bs-arr'>›</span>"
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                        st.button(
                            _fn, key=f"_bs_func_{_fn}",
                            width="stretch",
                            help=f"Ver ficha de {_fn}",
                            on_click=_ir_da_busca,
                            kwargs={"func_selecionado_busca": _fn, "navegar_para_funcionarios": True},
                        )

        st.sidebar.markdown("<hr style='margin:6px 0;opacity:.15'>",
                            unsafe_allow_html=True)


    # ── Navegacao: aba direta (via session_state) — tratada em _navegar_para abaixo

    # ── Boas-vindas (apenas após autenticação bem-sucedida) ───────────────
    # ✅ FIX: movido do nível de módulo para cá — não aparece mais na tela de login.
    # A flag garante que o toast seja exibido somente no primeiro rerun pós-login.
    if not st.session_state.get("_boas_vindas_exibido"):
        st.toast(st.session_state.get("boas_vindas", ""), icon="👋")
        st.session_state["_boas_vindas_exibido"] = True

    # ── Notificações automáticas (só após login) ──────────────────────────
    # ✅ FIX: movido do nível de módulo — antes disparava toasts na tela de login.
    if not st.session_state.get("notificacoes_verificadas"):
        try:
            from utils.notificacoes import NotificacaoManager
            _notif_manager = NotificacaoManager()
            _notif_manager.verificar_todos()
            st.session_state.notificacoes_verificadas = True
        except Exception as _e_notif:
            logger.warning("Sistema de notificações não disponível: %s", _e_notif)

    # ── Notificações push desktop ─────────────────────────────────────────
    if not st.session_state.get("_push_notif_done"):
        st.session_state["_push_notif_done"] = True
        try:
            from utils.notificacao_desktop import (
                notificar_aniversarios,
                notificar_alertas_criticos,
            )
            import threading as _th
            # Roda em background para não atrasar o carregamento
            _th.Thread(target=notificar_aniversarios, daemon=True).start()
            _th.Thread(target=notificar_alertas_criticos, daemon=True).start()
        except Exception as _e_push:
            logger.debug("Push notifications: %s", _e_push)

    # ── Balão chatbot: query param ?chatbot=1 redireciona para Chatbot RH ────
    try:
        if st.query_params.get("chatbot") == "1":
            st.query_params.clear()
            st.session_state["_menu_escolha"] = "Chatbot RH"
    except Exception:
        pass

    # ── Menu de navegação lateral ─────────────────────────────────────────
    _navegar_para = None
    if st.session_state.get("navegar_para_funcionarios"):
        _navegar_para = "Funcionários"
        st.session_state.pop("navegar_para_funcionarios", None)
    if st.session_state.get("_navegar_para_aba"):
        _navegar_para = st.session_state.pop("_navegar_para_aba")
    # Telas que viraram aba de outra: favorito, link ou sessão com o nome antigo abrem a nova
    try:
        from utils.menu_config import ABAS_JUNTADAS as _JUNTADAS
    except ImportError:
        _JUNTADAS = {}
    _navegar_para = _JUNTADAS.get(_navegar_para, _navegar_para)
    if st.session_state.get("_menu_escolha") in _JUNTADAS:
        st.session_state["_menu_escolha"] = _JUNTADAS[st.session_state["_menu_escolha"]]
    _navegar_para_final = _navegar_para

    # ── Carrega configuração e grupos ────────────────────────────────────
    try:
        from utils.menu_config import (
            carregar_ordem_menu,
            construir_menu_agrupado,
            construir_opcoes_e_icones,
            _icone_de,
        )
        _ordem_salva   = carregar_ordem_menu()
        _menu_agrupado = construir_menu_agrupado(_ordem_salva, pode_acessar_fn=pode_acessar_aba)
        _OPCOES, _ICONS = construir_opcoes_e_icones(_ordem_salva, pode_acessar_fn=pode_acessar_aba)
    except Exception as _e_menu:
        logger.warning("menu_config indisponível: %s", _e_menu)
        _menu_agrupado = []
        _OPCOES = ["Início"]
        _ICONS  = ["house"]
        def _icone_de(n: str) -> str: return "circle"  # noqa: E731

    # ── Fonte de verdade: aba selecionada ────────────────────────────────
    # Sessão nova (F5): retoma a aba gravada na URL, se o usuário tiver acesso.
    if "_menu_escolha" not in st.session_state:
        _aba_url = st.query_params.get("aba", "")
        _aba_url = _JUNTADAS.get(_aba_url, _aba_url)
        if _aba_url in _OPCOES:
            st.session_state["_menu_escolha"] = _aba_url
        elif _aba_url and not _navegar_para_final:
            # telas fora do menu (Arquivo Digital, Configuração Inicial): o override
            # abaixo só aceita o que está em _ROTAS e confere o perfil
            _navegar_para_final = _aba_url
    _menu_escolha = st.session_state.get("_menu_escolha", "Início")

    # _MENU_STYLES mantido para o fallback option_menu plano
    _MENU_STYLES = {
        "container": {"padding": "0", "background-color": "transparent"},
        "icon": {"font-size": "15px", "margin-right": "8px"},
        "nav-link": {
            "font-size": "13.5px",
            "text-align": "left",
            "padding": "5px 12px",
            "border-radius": "7px",
            "--hover-color": "rgba(0,0,0,0.05)",
        },
        "nav-link-selected": {
            "background-color": "#ff4b4b",
            "color": "white",
            "font-weight": "500",
        },
        "separator": {"margin": "4px 0", "border-color": "rgba(128,128,128,0.2)"},
    }

    with st.sidebar:
        # CSS: navegação do menu lateral — Title Case, ícones Material, respiro
        st.markdown(
            """<style>
            /* ── Títulos de seção (Pessoas & RH, Gestão & Estratégia...) ── */
            /* altura própria: sem isso o texto vaza para cima do botão seguinte */
            section[data-testid="stSidebar"] [class*="st-key-_sec_"] {
                margin-top: 10px; min-height: 20px; flex-shrink: 0;
            }
            section[data-testid="stSidebar"] [class*="st-key-_sec_"] [data-testid="stCaptionContainer"],
            section[data-testid="stSidebar"] [class*="st-key-_sec_"] p {
                font-size: 11.5px !important; font-weight: 600 !important; line-height: 20px !important;
                opacity: .62; letter-spacing: .2px; margin: 0 0 0 4px !important;
            }
            /* ── Itens: telas (_nav_*), recentes (_rec_*) e favoritos (_fav_*) ── */
            section[data-testid="stSidebar"] [class*="st-key-_nav_"] button,
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button {
                height: auto !important; min-height: 0 !important;
                justify-content: flex-start !important; text-align: left !important;
                padding: 5px 10px 5px 38px !important; line-height: 1.35 !important;
                font-size: 13.5px !important; font-weight: 400 !important;
                border-radius: 8px !important;
            }
            /* Início, Alertas, recentes e favoritos têm ícone próprio: sem recuo extra */
            section[data-testid="stSidebar"] .st-key-_nav_inicio button,
            section[data-testid="stSidebar"] .st-key-_nav_alertas button,
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button {
                padding-left: 10px !important;
            }
            /* Streamlit 1.65 envolve o rótulo num div centralizado */
            section[data-testid="stSidebar"] [class*="st-key-_nav_"] button > div,
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button > div,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button > div,
            section[data-testid="stSidebar"] [class*="st-key-_cat_"] button > div {
                justify-content: flex-start !important;
            }
            section[data-testid="stSidebar"] [class*="st-key-_nav_"] button[data-testid="stBaseButton-secondary"],
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button {
                background: transparent !important; border: none !important;
                box-shadow: none !important; color: var(--text-primary, inherit) !important;
            }
            /* cinza translúcido: escurece fundo claro e clareia fundo escuro */
            section[data-testid="stSidebar"] [class*="st-key-_nav_"] button[data-testid="stBaseButton-secondary"]:hover,
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button:hover,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button:hover {
                background: rgba(128,128,128,0.14) !important; border: none !important;
            }
            /* ── Categoria (cabeçalho do acordeão): Title Case, ícone + seta ── */
            section[data-testid="stSidebar"] [class*="st-key-_cat_"] button {
                height: auto !important; min-height: 0 !important;
                background: transparent !important; border: none !important;
                box-shadow: none !important; justify-content: flex-start !important;
                padding: 6px 10px !important; border-radius: 8px !important;
                font-size: 14px !important; font-weight: 600 !important;
                color: var(--text-primary, inherit) !important;
            }
            section[data-testid="stSidebar"] [class*="st-key-_cat_"] button:hover {
                background: rgba(128,128,128,0.14) !important;
            }
            /* Itens do menu mais próximos entre si (o gap padrão é 1rem) */
            section[data-testid="stSidebar"] .st-key-_menu_lateral {
                gap: 2px !important;
            }
            /* Sub-itens entram em cascata ao abrir a categoria (só existem quando aberta) */
            @keyframes kit-menu-entra {
                from { opacity: 0; transform: translateX(-10px); }
                to   { opacity: 1; transform: none; }
            }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] { gap: 2px !important; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > * {
                animation: kit-menu-entra .28s ease-out backwards;
            }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(2) { animation-delay: .04s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(3) { animation-delay: .08s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(4) { animation-delay: .12s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(5) { animation-delay: .16s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(6) { animation-delay: .20s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(7) { animation-delay: .24s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(n+8) { animation-delay: .28s; }
            @media (prefers-reduced-motion: reduce) {
                section[data-testid="stSidebar"] [class*="st-key-_sub_"] > * { animation: none; }
            }
            </style>""",
            unsafe_allow_html=True,
        )
        # ── Cabeçalho ─────────────────────────────────────────────────────
        if img_logo is not None:
            st.image(img_logo, width=290)
        else:
            st.markdown("# 🎯")
        st.markdown("### Kitagawa")
        st.caption(f":material/calendar_today: {hoje.strftime('%d/%m/%Y')}")

        # ── Usuário logado + logout ────────────────────────────────────────
        # perfil do RBAC (Administrador, RH Operacional, Mecânico...) — já cacheado
        # na sessão pelo pode_acessar_aba() do menu; nível legado só se não houver
        _perfil = (st.session_state.get("_rbac_perfil_cache") or {}).get("perfil")
        if _perfil:
            from utils.rbac import label_perfil
            _nivel_label = label_perfil(_perfil).split(" — ")[0]
        else:
            _nivel_label = (":material/shield_person: Gestor" if nivel_acesso() == "gestor"
                            else ":material/person: Operador")
        st.caption(f"{_nivel_label} · **{usuario_logado()}**")
        if os.environ.get("KITAGAWA_DEMO") == "1":
            st.info("**Modo demonstração** — dados de exemplo; somem ao fechar.",
                    icon=":material/science:")
        try:
            from utils.ui_estilo import alternador_modo_facil
            alternador_modo_facil("tgl_modo_facil_menu")
        except ImportError:
            pass
        if st.button("Sair", key="btn_logout_sidebar", width="stretch",
                     icon=":material/logout:", help="Encerrar sessão"):
            logout()

        st.divider()

        # ── Contadores discretos (pílula cinza) ao lado de Alertas e Aprovações ──
        _contadores: dict[str, int] = {}
        try:
            _contadores["Alertas"] = int(_contar_alertas_criticos()[0] or 0)
        except Exception:
            pass
        try:
            _contadores["Aprovações"] = int(_aprovacoes_pendentes_cached() or 0)
        except Exception:
            pass

        def _pilula(n: int) -> str:
            return f" :gray-badge[{n}]" if n > 0 else ""

        # ── Funcionários recentes ──────────────────────────────────────────
        try:
            _recentes = st.session_state.get("_func_recentes", [])
            if _recentes:
                with st.container(key="_sec_recentes"):
                    st.caption(":material/history: Recentes")
                for _r_nome in _recentes[:5]:
                    if st.button(
                        _r_nome, key=f"_rec_{_r_nome}", icon=":material/person:",
                        width="stretch",
                        help=f"Abrir ficha: {_r_nome}",
                    ):
                        st.session_state["busca_funcionario"] = _r_nome
                        st.session_state["_navegar_para_aba"] = "Funcionários"
                        st.rerun()
        except Exception:
            pass

        # ── Favoritos ─────────────────────────────────────────────────────
        try:
            from utils.menu_config import carregar_favoritos as _carregar_favs
            _favs = _carregar_favs(usuario_logado() or "default")
            if _favs:
                with st.container(key="_sec_favoritos"):
                    st.caption(":material/star: Favoritos")
                for _fav_nome in _favs:
                    if st.button(
                        _fav_nome, key=f"_fav_{_fav_nome}", icon=":material/star:",
                        width="stretch", help=f"Favorito: {_fav_nome}",
                    ):
                        st.session_state["_navegar_para_aba"] = _fav_nome
                        st.rerun()
                st.markdown("<hr style='margin:8px 0;opacity:.15'>", unsafe_allow_html=True)
        except Exception:
            pass

        # ── Menu em seções: Pessoas & RH · Gestão & Estratégia · Operacional · Configurações ──
        try:
            from utils.menu_config import SECOES_MENU as _SECOES, ICONES_CATEGORIA as _ICO_CAT
        except ImportError:
            from menu_config import SECOES_MENU as _SECOES, ICONES_CATEGORIA as _ICO_CAT
        _inicio_ativo = (_menu_escolha == "Início" and not _navegar_para_final)

        if _menu_agrupado:
            _active_cat_now = next(
                (c for c, _, its in _menu_agrupado if _menu_escolha in its), None,
            )
            # Auto-recolhe ao trocar de categoria
            if st.session_state.get("_last_nav_cat") != _active_cat_now:
                st.session_state["_cats_open"] = {_active_cat_now: True}
                st.session_state["_last_nav_cat"] = _active_cat_now
            if "_cats_open" not in st.session_state:
                st.session_state["_cats_open"] = {_active_cat_now: True}

            _por_cat = {c: its for c, _, its in _menu_agrupado}
            _secoes = [(t, [c for c in cats if c in _por_cat]) for t, cats in _SECOES]
            _ja = {c for _, cats in _secoes for c in cats}
            _sobra = [c for c in _por_cat if c not in _ja]  # categoria nova sem seção
            if _sobra:
                _secoes.append(("Outros", _sobra))

            with st.container(key="_menu_lateral"):
                for _i_sec, (_sec_titulo, _sec_cats) in enumerate(_secoes):
                    if not _sec_cats and _i_sec > 0:
                        continue
                    if _i_sec > 0:
                        st.markdown("<hr style='margin:8px 0 2px;opacity:.15'>",
                                    unsafe_allow_html=True)
                    with st.container(key=f"_sec_{_i_sec}"):
                        st.caption(_sec_titulo)

                    # Início (item fixo no topo da primeira seção)
                    if _i_sec == 0 and st.button(
                        "Início",
                        key="_nav_inicio",
                        icon=":material/home:",
                        width="stretch",
                        type="primary" if _inicio_ativo else "secondary",
                    ):
                        st.session_state["_menu_escolha"] = "Início"
                        st.rerun()

                    # Alertas: item fixo logo abaixo do Início, com o contador
                    if _i_sec == 0 and pode_acessar_aba("Alertas"):
                        _alertas_ativo = (_navegar_para_final == "Alertas"
                                          or (_menu_escolha == "Alertas" and not _navegar_para_final))
                        if st.button(
                            f"Alertas{_pilula(_contadores.get('Alertas', 0))}",
                            key="_nav_alertas",
                            icon=":material/notifications:",
                            width="stretch",
                            type="primary" if _alertas_ativo else "secondary",
                        ):
                            st.session_state["_menu_escolha"] = "Alertas"
                            st.rerun()

                    for _cat_nome in _sec_cats:
                        _cat_itens = _por_cat[_cat_nome]
                        _destino_cat = _navegar_para_final or None
                        _is_active_cat = (
                            _menu_escolha in _cat_itens
                            or (bool(_destino_cat) and _destino_cat in _cat_itens)
                        )
                        _is_open = st.session_state["_cats_open"].get(_cat_nome, _is_active_cat)

                        _seta = ":material/expand_less:" if _is_open else ":material/expand_more:"
                        _n_cat = 0 if _is_open else sum(_contadores.get(i, 0) for i in _cat_itens)
                        if st.button(
                            f"{_cat_nome}{_pilula(_n_cat)} {_seta}",
                            key=f"_cat_{_cat_nome}",
                            icon=_ICO_CAT.get(_cat_nome, ":material/folder:"),
                            width="stretch",
                        ):
                            # Acordeão: abre esta, fecha todas as outras
                            _novo = not _is_open
                            st.session_state["_cats_open"] = {c: False for c, _, _ in _menu_agrupado}
                            if _novo:
                                st.session_state["_cats_open"][_cat_nome] = True
                            st.rerun()

                        if _is_open:
                            # contêiner próprio: a animação em cascata conta só estes itens
                            with st.container(key=f"_sub_{_cat_nome}"):
                                for _item in _cat_itens:
                                    _ativo = (
                                        (_menu_escolha == _item and not _destino_cat)
                                        or (_destino_cat == _item)
                                    )
                                    if st.button(
                                        f"{_item}{_pilula(_contadores.get(_item, 0))}",
                                        key=f"_nav_{_item}",
                                        width="stretch",
                                        type="primary" if _ativo else "secondary",
                                    ):
                                        st.session_state["_menu_escolha"] = _item
                                        st.rerun()
        else:
            # Fallback: menu plano único (quando construir_menu_agrupado falha)
            if st.button("Início", key="_nav_inicio", icon=":material/home:", width="stretch",
                         type="primary" if _inicio_ativo else "secondary"):
                st.session_state["_menu_escolha"] = "Início"
                st.rerun()
            _fb_idx = _OPCOES.index(_navegar_para) if (
                _navegar_para and _navegar_para in _OPCOES
            ) else 0
            _fb_escolha = option_menu(
                menu_title=None,
                options=_OPCOES,
                icons=_ICONS,
                default_index=_fb_idx,
                orientation="vertical",
                styles=_MENU_STYLES,
            )
            st.session_state["_menu_escolha"] = _fb_escolha

        st.divider()

        # ── Ações do sistema ─────────────────────────────────────────────
        with st.expander("Ações do sistema", expanded=False, icon=":material/build:"):
            # Horário da última sync automática (cacheado — evita ida ao Turso por render)
            _ultima = _ultima_sync_ponto_cached()
            if _ultima:
                st.caption(f":material/schedule: Última sync automática: {_ultima}")
            else:
                st.caption(":material/schedule: Sync automática: a cada 1 hora")

            if st.button("Sincronizar App de Ponto", width="stretch", icon=":material/sync:",
                         key="btn_sync_app_ponto",
                         help="Importa planilha do app e sincroniza ponto oficial"):
                with st.spinner("Sincronizando app de ponto..."):
                    try:
                        from utils.registros_app import auto_sincronizar_sheets
                        auto_sincronizar_sheets()
                        # Sync manual já feito — marca o throttle p/ não redisparar
                        # em background no próximo render.
                        with _auto_sync_lock:
                            import time as _t_sync
                            _auto_sync_state["ts"] = _t_sync.time()
                        _ultima_sync_ponto_cached.clear()
                        st.success("✅ Ponto do app sincronizado com o sistema.")
                        invalidar("registros")
                    except Exception as _e_sync_ponto:
                        _exibir_erro(_e_sync_ponto, "App")

        # ── Rodapé ────────────────────────────────────────────────────────
        st.divider()
        st.caption("Sistema Kitagawa · DGT 2026")

    # ── Lê escolha após sidebar (on_change já atualizou _menu_escolha) ──────
    escolha = st.session_state.get("_menu_escolha", "Início")

    # ── Celular: trocou de tela → fecha o menu lateral (senão ele fica por cima da tela) ──
    if st.session_state.get("_aba_renderizada") not in (None, escolha):
        st.iframe(f"""<script>/* {escolha} */
        (function() {{
          var w = window.parent, d = w.document;
          if (w.innerWidth >= 768) return;
          var sb = d.querySelector('[data-testid="stSidebar"]');
          if (!sb || sb.getAttribute('aria-expanded') !== 'true') return;
          var b = d.querySelector('[data-testid="stSidebarCollapseButton"] button');
          if (b) b.click();
        }})();
        </script>""", height=1, alt="kit-script")
    st.session_state["_aba_renderizada"] = escolha

    # ── Roteamento ────────────────────────────────────────────────────────
    def _lazy(modulo: str, funcao: str):
        """Carrega o módulo só quando a aba for acessada — reduz tempo de boot."""
        def _fn():
            mod = _importar_resiliente(f"utils.{modulo}")
            return getattr(mod, funcao)()
        return _fn

    _ROTAS = {
        # ── Abas sempre necessárias (carregadas no boot) ──────────────────
        "Início":                  aba_home_v2,
        "Registrar Ponto":         aba_registro,
        "Ponto App Móvel":         _lazy("registros_app", "aba_registros_app"),
        "Dashboard":               aba_dashboard,
        "Alertas":                 aba_alertas,
        "Relatórios de Ponto":     aba_relatorios,
        "Funcionários":            aba_funcionarios,
        "Configurações":           aba_configuracoes,
        "Auditoria":               audit.renderizar_aba_auditoria,
        "Ajuda":                   aba_ajuda,
        # ── Abas com lazy import (carregadas só quando acessadas) ─────────
        "Absenteísmo":             _lazy("relatorio_absenteismo",  "aba_absenteismo"),
        "IA Avançada":             _lazy("analytics_ia_avancado",  "aba_ia_avancada"),
        "Arquivo Digital":         _lazy("arquivo_digital",        "aba_arquivo_digital"),
        "Ficha do Funcionário":    _lazy("arquivo_digital",        "aba_arquivo_digital"),
        "Burnout":                 _lazy("burnout_detector",       "aba_burnout"),
        "Pagamentos e Trabalhistas": _lazy("decimo_terceiro",      "aba_decimo_terceiro"),
        "Fechamento de Mês":       _lazy("fechamento_mes",         "aba_fechamento_mes"),
        "Produtividade":           _aba_produtividade,
        "Escala":                  aba_escala,
        "Banco de Horas":          _lazy("banco_horas",            "aba_banco_horas"),
        "Férias":                  aba_ferias,
        "Atestados":               _lazy("atestados",              "aba_atestados"),
        "EPI":                     _lazy("epi",                    "aba_epi"),
        "Cursos NR":               _lazy("cursos_nr",              "aba_cursos_nr"),
        "PGRTR / PCMSO / LTCAT":   _lazy("pcmso",                  "aba_pcmso"),
        "Ocorrências":             _lazy("ocorrencias",            "aba_ocorrencias"),
        "CNH":                     _lazy("cnh",                    "aba_cnh"),
        "Ordem de Serviço":        _lazy("ordem_servico",          "aba_ordem_servico"),
        "Guia do FGTS":            _lazy("guia_fgts",              "aba_guia_fgts"),
        "Ambiental":               _lazy("ambiental",              "aba_ambiental"),
        "CAGED":                    _lazy("caged",                  "aba_caged"),
        "Período Operacional":     _lazy("periodo_empresa",        "aba_periodo_operacional"),
        "WhatsApp":                aba_whatsapp,
        "Feriados":                aba_feriados,
        "Calculadora de Rescisão": aba_rescisao,
        "CAT":                     _lazy("cat",                "aba_cat"),
        "Compliance SST":          aba_compliance,
        "Vencimentos":             _lazy("vencimentos",        "aba_vencimentos"),
        "NR-31 Rural":             _lazy("nr31",          "aba_nr31"),
        "Ferramentas Rastreáveis": _lazy("ferramentas",   "aba_ferramentas"),
        "Monitoramento de Calor":  _lazy("wbgt",          "aba_wbgt"),
        "DDS":                     _lazy("dds",           "aba_dds"),
        "Transporte Rural":        _lazy("transporte_nr31", "aba_transporte_nr31"),
        "RAIS":                    _lazy("rais",           "aba_rais"),
        "AFD / AEJ (671/2021)":    _lazy("afd",            "aba_afd_aej"),
        "EFD-Reinf":               _lazy("efd_reinf",      "aba_efd_reinf"),
        "DCTFWeb":                 _lazy("dctfweb",        "aba_dctfweb"),
        "Pesquisa de Clima":       _lazy("pesquisa_clima", "aba_pesquisa_clima"),
        "Chatbot RH":              _lazy("chatbot_rh",         "aba_chatbot_rh"),
        "Aprovações":              _lazy("aprovacao",          "aba_aprovacoes"),
        "Organograma":             _lazy("organograma",        "aba_organograma"),
        "Portal do Colaborador":   _lazy("portal_colaborador", "aba_portal_colaborador"),
        "Advertências":            _lazy("advertencia",        "aba_advertencias"),
        "Onboarding":              _lazy("onboarding",         "aba_onboarding"),
        "Afastamentos":            _lazy("afastamentos",       "aba_afastamentos"),
        "Folha Mensal":            _lazy("folha_mensal",       "aba_folha_mensal"),
        "Adiantamentos e Vales":   _lazy("vales",              "aba_vales"),
        "Pensão Alimentícia":      _lazy("pensao",             "aba_pensao"),
        "Recrutamento":            _lazy("recrutamento",       "aba_recrutamento"),
        "Desligamento":            _lazy("desligamento",       "aba_desligamento"),
        "PPP":                     _lazy("ppp",                "aba_ppp"),
        "Tabelas Legais":          _lazy("tabelas_legais_ui",  "aba_tabelas_legais"),
        # ── RH Estratégico ────────────────────────────────────────────────────
        "Simulador de Reajuste":   _lazy("simulador_reajuste",    "aba_simulador_reajuste"),
        "Provisões Automáticas":   _lazy("provisoes",             "aba_provisoes"),
        "Risco de Turnover":       _lazy("turnover_risco",        "aba_turnover_risco_expandida"),
        "Planejamento de Sucessão":_lazy("sucessao",              "aba_sucessao"),
        "Jornada 12x36":           _lazy("jornada_12x36",         "aba_jornada_12x36"),
        "Cargos e Salários":       _lazy("cargos_salarios",       "aba_cargos_salarios"),
        "Avaliação 360°":          _lazy("avaliacao_desempenho",  "aba_avaliacao_desempenho"),
        "PDI":                     _lazy("pdi",                   "aba_pdi"),
        "9-Box Matrix":            _lazy("nine_box",              "aba_nine_box"),
        "Gestão de Contratos":     _lazy("gestao_contratos",      "aba_gestao_contratos"),
        "Agenda de Exames":        _lazy("agenda_exames",         "aba_agenda_exames"),
        # ── Obrigações Legais ─────────────────────────────────────────────────
        "Contrato PDF":            _lazy("contrato_pdf",          "aba_contrato_pdf"),
        "Assinaturas gov.br":      _lazy("assinaturas",           "aba_assinaturas"),
        "Validação de Cadastro":   _lazy("validacao_cadastro",     "aba_validacao_cadastro"),
        "e-Social XML":            _lazy("esocial",               "aba_esocial"),
        "DIRF":                    _lazy("dirf",                  "aba_dirf"),
        "GFIP/SEFIP":              _lazy("gfip",                  "aba_gfip"),
        "CNAB":                    _lazy("cnab",                  "aba_cnab"),
        "Cotas Sociais":           _lazy("quota_social",          "aba_quota_social"),
        # ── Financeiro Estratégico ─────────────────────────────────────────────
        "Benefícios VT/VA":        _lazy("beneficios",            "aba_beneficios"),
        "Relatório Executivo":     _lazy("relatorio_executivo",   "aba_relatorio_executivo"),
        "Previsão de Folha":       _lazy("previsao_folha",        "aba_previsao_folha"),
        "Comparativo de Folha":    _lazy("comparativo_folha",     "aba_comparativo_folha"),
        "Usuários & Permissões":   _lazy("rbac_config_ui",        "aba_usuarios_permissoes"),
        "Configuração Inicial":    _lazy("setup_wizard",           "aba_setup_wizard"),
        "Assistente de Folha":     _lazy("assistente_folha",       "aba_assistente_folha"),
        # ── Módulos previamente órfãos — agora com rota ──────────────────────
        "QR Ponto":                _lazy("qrponto",               "aba_qr_ponto"),
        "Retenção Proativa":       _lazy("retencao_proativa",     "aba_retencao_proativa"),
        "Custo por Equipe":        _lazy("custo_equipe",          "aba_custo_por_equipe"),
        "KPIs de RH":              _lazy("dashboard_kpis_rh",     "aba_dashboard_kpis_rh"),
        "Crachá":                  _lazy("cracha",                "aba_cracha"),
        "Importar Funcionários":   _lazy("importar",              "aba_importar"),
        "Gerenciar Backups":       _lazy("gerenciar_backups",     "aba_gerenciar_backups"),
        "Histórico Salarial":      _lazy("historico_salarial",    "aba_historico_salarial"),
        "Saúde do Sistema":        lambda: __import__("utils.health", fromlist=["renderizar_painel_saude"]).renderizar_painel_saude(),
        "Changelog":               lambda: __import__("utils.changelog_ui", fromlist=["aba_changelog"]).aba_changelog(),
        # ── Estoque (apps de peças, insumos e abastecimento, cada um no seu banco) ──────────
        "Estoque de Peças":        lambda: __import__("modulos.mecanica.integracao", fromlist=["aba_estoque_pecas"]).aba_estoque_pecas(),
        "Insumos Agrícolas":       lambda: __import__("modulos.insumos.integracao", fromlist=["aba_insumos"]).aba_insumos(),
        "Lavoura":                 lambda: __import__("modulos.insumos.integracao", fromlist=["aba_lavoura"]).aba_lavoura(),
        "Abastecimento":           lambda: __import__("modulos.abastecimento.integracao", fromlist=["aba_abastecimento"]).aba_abastecimento(),
    }

    # Navegação programática override (favoritos, busca global, atalhos)
    if _navegar_para_final and _navegar_para_final in _ROTAS:
        escolha = _navegar_para_final
        st.session_state["_menu_escolha"] = _navegar_para_final

    # Tratamento especial: busca global deve preencher o campo antes de renderizar
    if escolha == "Funcionários" and "func_selecionado_busca" in st.session_state:
        st.session_state["busca_funcionario"] = st.session_state.pop("func_selecionado_busca")

    # Atalhos, busca e links internos navegam por _navegar_para_aba: confere o perfil aqui também,
    # não só no menu (que já esconde as abas sem acesso).
    if escolha != "Início" and escolha in _ROTAS and not pode_acessar_aba(escolha):
        st.warning(f"🔒 Seu perfil não tem acesso a '{escolha}'.")
        escolha = "Início"
        st.session_state["_menu_escolha"] = escolha

    fn = _ROTAS.get(escolha)
    if fn:
        # Grava a aba na URL para o F5 reabrir nela
        if st.query_params.get("aba") != escolha:
            st.query_params["aba"] = escolha
        try:
            from utils.dashboard_alertas_ui import faixa_alerta_em_resolucao
            faixa_alerta_em_resolucao(escolha)  # veio pelo "Resolver" da Central de Alertas
        except ImportError:
            pass
        try:
            fn()
        except KeyError as _e:
            # Corrida do file watcher após um push (ver _importar_resiliente):
            # o módulo da aba sumiu do sys.modules a meio do import. Recarrega a
            # página uma vez em vez de mostrar o traceback.
            _nome = str(_e.args[0]) if _e.args else ""
            if (_nome.startswith(("utils.", "abas.", "modulos."))
                    and _nome not in sys.modules
                    and not st.session_state.get("_rerun_import_corrida")):
                st.session_state["_rerun_import_corrida"] = True
                st.rerun()
            raise
        st.session_state.pop("_rerun_import_corrida", None)
    elif escolha and escolha != "---":
        st.warning(f"Aba '{escolha}' não encontrada.")




# Política de Privacidade pública (link exigido pelo Google para o app do Drive)
processar_privacidade_se_presente()

# Processa batida QR antes de qualquer auth/render (funciona sem login no celular)
processar_qr_se_presente()

# Portal do Colaborador por link pessoal (token) — também antes do login de admin
processar_portal_se_presente()

# ─────────────────────────────────────────────────────────────────────────────
# AUTENTICAÇÃO — deve ser chamado ANTES de qualquer renderização do app.
# Para desativar o login, comente a linha abaixo e reinicie.
# ─────────────────────────────────────────────────────────────────────────────
exigir_login()

# O Streamlit executa o script diretamente
main()
