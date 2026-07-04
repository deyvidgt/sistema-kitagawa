"""
╔══════════════════════════════════════════════════════════════╗
║           SISTEMA KITAGAWA — LAUNCHER v2026.6               ║
║                                                             ║
║  Gerar o .exe:  execute GERAR_EXE.bat                       ║
║  Dependências:  pip install pywebview pyinstaller           ║
╚══════════════════════════════════════════════════════════════╝

Funcionalidades:
  • Abre janela nativa (pywebview) — não usa o navegador
  • Tela de loading animada enquanto o Streamlit sobe
  • Zoom ajustável via Ctrl+Scroll, Ctrl++ e Ctrl+- (10% a 300%)
  • Botões de zoom flutuantes no canto inferior direito da janela
  • Tamanho e zoom persistidos entre sessões (arquivo launcher.cfg)
  • Ícone personalizado na barra de tarefas
  • Ao fechar a janela, encerra o Streamlit automaticamente
  • Backup automático do banco ao iniciar
"""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import ctypes
import logging
import traceback

# Fuso horário de Brasília — propaga para o processo Streamlit filho.
try:
    from utils.tz import aplicar_fuso_brasil
    aplicar_fuso_brasil()
except Exception:
    os.environ["TZ"] = "America/Sao_Paulo"

# ── Logging antecipado — antes de qualquer import que possa falhar ─────────────
# Escrevemos em dois destinos: arquivo (logs/kitagawa.log) e stderr.
# No modo exe (--windowed) não há terminal, então o arquivo é crítico.

def _configurar_logging() -> None:
    """Configura logging para arquivo + stderr. Seguro mesmo antes do Config."""
    try:
        if getattr(sys, "frozen", False):
            _raiz = os.path.dirname(sys.executable)
        else:
            _raiz = os.path.dirname(os.path.abspath(__file__))

        _pasta_logs = os.path.join(_raiz, "logs")
        os.makedirs(_pasta_logs, exist_ok=True)
        _log_file = os.path.join(_pasta_logs, "kitagawa.log")

        from logging.handlers import RotatingFileHandler
        root = logging.getLogger()
        if root.handlers:
            return  # já configurado

        root.setLevel(logging.DEBUG)
        fmt = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        # Arquivo rotativo (5 MB × 3 backups)
        fh = RotatingFileHandler(
            _log_file, maxBytes=5 * 1024 * 1024, backupCount=3,
            encoding="utf-8",
        )
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(fmt)
        root.addHandler(fh)

        # Console (visível só em modo dev)
        if not getattr(sys, "frozen", False):
            sh = logging.StreamHandler()
            sh.setLevel(logging.INFO)
            sh.setFormatter(fmt)
            root.addHandler(sh)

    except Exception:
        pass  # logging nunca deve impedir o app de abrir


_configurar_logging()
logger = logging.getLogger("launcher")


def _capturar_excecao_global(tipo, valor, tb) -> None:
    """Captura exceções não tratadas e grava no log antes de exibir ao usuário."""
    msg = "".join(traceback.format_exception(tipo, valor, tb))
    logger.critical("EXCECAO NAO TRATADA:\n%s", msg)
    # Exibe caixa de erro amigável (Windows)
    try:
        ctypes.windll.user32.MessageBoxW(
            0,
            f"O Sistema Kitagawa encontrou um erro inesperado:\n\n{valor}\n\n"
            f"Detalhes salvos em: logs\\kitagawa.log\n\n"
            "Encaminhe o arquivo de log ao suporte.",
            "Sistema Kitagawa — Erro",
            0x10,  # MB_ICONSTOP
        )
    except Exception:
        pass
    sys.__excepthook__(tipo, valor, tb)


sys.excepthook = _capturar_excecao_global

# ── Constantes ────────────────────────────────────────────────────────────────
PORTA       = 8501
NOME_APP    = "Sistema Kitagawa"
TIMEOUT_MAX = 60


def _ler_versao() -> str:
    """Lê versão do arquivo VERSION na raiz. Nunca lança exceção."""
    try:
        import pathlib as _pl
        v = (_pl.Path(__file__).parent / "VERSION").read_text(encoding="utf-8").strip()
        return v if v else "2026.6"
    except Exception:
        return "2026.6"


VERSAO = _ler_versao()
APP_PY       = "app.py"
LARGURA_PAD  = 1200
ALTURA_PAD   = 900
CFG_FILE     = "launcher.cfg"
# Constantes de zoom mantidas apenas para compatibilidade com js_zoom (não usada)
ZOOM_MIN   = 50
ZOOM_MAX   = 300
ZOOM_PASSO = 10

_processo_streamlit = None
_streamlit_thread: "threading.Thread | None" = None


# ── Guard de instância única ───────────────────────────────────────────────────
# Impede que cliques ou Enter acidental abram múltiplas janelas simultâneas.
# Usa Mutex do Windows como método primário (robusto, liberado automaticamente
# mesmo em crash) e lock file como fallback.

_MUTEX_NAME   = f"Global\\KitagawaAppMutex_{VERSAO.replace('.', '_')}"
_LOCK_FILE    = "kitagawa.lock"
_mutex_handle = None   # mantido vivo enquanto o processo roda


def _adquirir_instancia_unica(raiz: str) -> bool:
    """Tenta adquirir o lock de instância única.

    Retorna True se este processo é a PRIMEIRA instância.
    Retorna False se já existe outra instância rodando.

    Estratégia (Windows):
      1. CreateMutexW com nome global — o SO libera automaticamente ao encerrar.
      2. Lock file como fallback se a API do mutex não estiver disponível.
    """
    global _mutex_handle

    # ── 1. Mutex do Windows (método preferido) ─────────────────────────────────
    try:
        _mutex_handle = ctypes.windll.kernel32.CreateMutexW(
            None,   # atributos de segurança padrão
            True,   # solicita posse imediata
            _MUTEX_NAME,
        )
        ultimo_erro = ctypes.windll.kernel32.GetLastError()
        ERROR_ALREADY_EXISTS = 183
        if ultimo_erro == ERROR_ALREADY_EXISTS:
            # Mutex já existia → outra instância está rodando
            if _mutex_handle:
                ctypes.windll.kernel32.CloseHandle(_mutex_handle)
                _mutex_handle = None
            return False
        # Mutex criado com sucesso → somos a primeira instância
        return True
    except Exception:
        pass  # cai no fallback

    # ── 2. Fallback: lock file com PID ─────────────────────────────────────────
    lock_path = os.path.join(raiz, _LOCK_FILE)
    try:
        # Verifica se existe lock de processo ainda vivo
        if os.path.isfile(lock_path):
            with open(lock_path, encoding="utf-8") as f:
                pid_str = f.read().strip()
            if pid_str.isdigit():
                pid = int(pid_str)
                # Verifica se o processo com esse PID ainda existe
                try:
                    os.kill(pid, 0)   # signal 0 = apenas verifica existência
                    return False       # processo vivo → outra instância rodando
                except OSError:
                    pass  # processo morreu → lock inválido, pode sobrescrever
        # Escreve nosso PID no lock file
        with open(lock_path, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        return True
    except Exception:
        return True  # em caso de falha total, deixa passar


def _liberar_instancia_unica(raiz: str) -> None:
    """Libera o mutex e remove o lock file ao encerrar."""
    global _mutex_handle
    if _mutex_handle:
        try:
            ctypes.windll.kernel32.CloseHandle(_mutex_handle)
        except Exception:
            pass
        _mutex_handle = None
    lock_path = os.path.join(raiz, _LOCK_FILE)
    try:
        if os.path.isfile(lock_path):
            os.remove(lock_path)
    except Exception:
        pass


# ── Config persistida ─────────────────────────────────────────────────────────
def _cfg_path() -> str:
    return os.path.join(pasta_raiz(), CFG_FILE)


def carregar_cfg() -> dict:
    try:
        with open(_cfg_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_cfg(dados: dict) -> None:
    try:
        with open(_cfg_path(), "w", encoding="utf-8") as f:
            json.dump(dados, f, indent=2)
    except Exception:
        pass


# ── Utilitários ───────────────────────────────────────────────────────────────
def pasta_raiz() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def python_venv(raiz: str) -> str:
    """Retorna o python.exe correto para rodar o Streamlit.

    Modo --onedir (exe): python.exe está na MESMA pasta do KITAGAWA.exe.
    Modo dev: procura venv → sys.executable.
    """
    if getattr(sys, "frozen", False):
        # --onedir: python.exe fica ao lado do KITAGAWA.exe
        _py_onedir = os.path.join(raiz, "python.exe")
        if os.path.isfile(_py_onedir):
            return _py_onedir
        # Fallback: qualquer python.exe na raiz
        for _cand in ("python3.exe", "python3", "python"):
            _p = os.path.join(raiz, _cand)
            if os.path.isfile(_p):
                return _p
    # Modo dev: prefere venv local
    candidatos = [
        os.path.join(raiz, "venv", "Scripts", "python.exe"),
        os.path.join(raiz, "venv", "bin", "python"),
        sys.executable,
    ]
    for p in candidatos:
        if os.path.isfile(p):
            return p
    return sys.executable


def iniciar_streamlit_thread(raiz: str, porta: int, endereco: str = "127.0.0.1") -> threading.Thread:
    """Inicia Streamlit no-processo em thread daemon — sem subprocess externo.

    Funciona tanto em modo dev quanto em modo exe (PyInstaller --onedir).
    O Python embutido pelo PyInstaller já contém todos os pacotes; rodar
    via thread elimina a dependência de qualquer python.exe externo.
    """
    global _streamlit_thread
    app = os.path.join(raiz, APP_PY)

    # sys.path: garante que utils.* e abas.* sejam encontrados
    for _p in [raiz, getattr(sys, "_MEIPASS", None)]:
        if _p and _p not in sys.path:
            sys.path.insert(0, _p)

    os.environ["KITAGAWA_EXE"] = "1"

    def _run() -> None:
        # Streamlit bootstrap tenta registrar signal.signal(SIGTERM) que lança
        # ValueError fora da thread principal. Patch temporário → no-op seguro.
        import signal as _sig
        _orig_signal = _sig.signal
        def _safe_signal(signum, handler):
            try:
                return _orig_signal(signum, handler)
            except ValueError:
                pass
        _sig.signal = _safe_signal

        try:
            # Configura Streamlit via variáveis de ambiente antes do primeiro import
            os.environ["STREAMLIT_SERVER_PORT"]                 = str(porta)
            os.environ["STREAMLIT_SERVER_ADDRESS"]              = endereco
            os.environ["STREAMLIT_SERVER_HEADLESS"]             = "true"
            os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"]  = "false"
            os.environ["STREAMLIT_SERVER_MAX_UPLOAD_SIZE"]      = "50"
            os.environ["STREAMLIT_GLOBAL_DEVELOPMENT_MODE"]     = "false"

            # Workaround PyInstaller: developmentMode detecta frozen incorretamente
            try:
                import streamlit.config as _cfg
                _orig = _cfg._is_unset
                _cfg._is_unset = lambda k: True if k == "server.port" else _orig(k)
                with _cfg._on_config_parsed.muted():
                    _cfg.set_option("global.developmentMode", False)
                    _cfg.set_option("server.headless",         True)
                    _cfg.set_option("server.port",             porta)
                    _cfg.set_option("server.address",          endereco)
                    _cfg.set_option("browser.gatherUsageStats", False)
                    _cfg.set_option("server.maxUploadSize",    50)
            except Exception as _ce:
                logger.debug("streamlit config workaround ignorado: %s", _ce)

            from streamlit.web.bootstrap import run as _st_run
            logger.info("streamlit: run(%s, addr=%s, port=%d)", app, endereco, porta)
            _st_run(app, "", [], {
                "server.port":             porta,
                "server.address":          endereco,
                "server.headless":         True,
                "browser.gatherUsageStats": False,
                "server.maxUploadSize":    50,
                "global.developmentMode":  False,
            })
        except SystemExit:
            pass
        except Exception as _e:
            logger.exception("streamlit thread: %s", _e)

    t = threading.Thread(target=_run, daemon=True, name="streamlit-worker")
    t.start()
    _streamlit_thread = t
    return t


def iniciar_api_thread(raiz: str, porta: int = 8001, endereco: str = "127.0.0.1") -> None:
    """Inicia o servidor FastAPI (QR Ponto + REST) em thread daemon."""
    def _run_api() -> None:
        try:
            import uvicorn
            api_path = os.path.join(raiz, "api", "main.py")
            if not os.path.exists(api_path):
                logger.warning("api/main.py não encontrado — API REST não iniciada.")
                return
            for _p in [raiz]:
                if _p not in sys.path:
                    sys.path.insert(0, _p)
            logger.info("api: iniciando em %s:%d", endereco, porta)
            uvicorn.run(
                "api.main:app",
                host=endereco,
                port=porta,
                log_level="warning",
                access_log=False,
            )
        except ImportError:
            logger.warning("uvicorn não instalado — API REST não iniciada.")
        except Exception as _e:
            logger.error("api thread: %s", _e)

    t = threading.Thread(target=_run_api, daemon=True, name="api-worker")
    t.start()


def servidor_no_ar(porta: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        try:
            s.connect(("127.0.0.1", porta))
            return True
        except (ConnectionRefusedError, OSError):
            return False


def criar_pastas(raiz: str) -> None:
    from pathlib import Path as _Path
    raiz_p = _Path(raiz)
    # Pastas raiz do sistema
    for p in ("backups", "logs", "exports", "uploads", "temp"):
        (raiz_p / p).mkdir(parents=True, exist_ok=True)
    # Pastas globais dentro de exports/
    for p in ("AMBIENTAL", "CNH", "folha de ponto", "GUIA DO FGTS", "ORDEM DE SERVIÇO", "PERIODICOS", "funcionarios"):
        (raiz_p / "exports" / p).mkdir(parents=True, exist_ok=True)
    # Subpastas de nível 2 em AMBIENTAL
    for sub in ("DEVOLUÇÃO DE EMBALAGENS", "KIT - MITIGAÇÃO AMBIENTAL (FOTOS)"):
        (raiz_p / "exports" / "AMBIENTAL" / sub).mkdir(parents=True, exist_ok=True)


def backup_preventivo(raiz: str) -> None:
    db = os.path.join(raiz, "ponto_funcionarios.db")
    if not os.path.isfile(db):
        return
    pasta_bk = os.path.join(raiz, "backups")
    from datetime import datetime
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        shutil.copy2(db, os.path.join(pasta_bk, f"auto_init_{stamp}.db"))
        arquivos = sorted(
            [f for f in os.listdir(pasta_bk) if f.startswith("auto_init_")],
            reverse=True,
        )
        for antigo in arquivos[7:]:
            os.remove(os.path.join(pasta_bk, antigo))
    except Exception:
        pass


def _executar_atualizador(raiz: str, cfg: dict) -> None:
    """Aplica atualizações da pasta Drive ANTES de iniciar o Streamlit."""
    global VERSAO
    pasta_drive = cfg.get("pasta_drive", "").strip()
    if not pasta_drive:
        logger.debug("atualizador: pasta_drive não configurada — pulando")
        return
    try:
        try:
            from atualizador import aplicar_atualizacoes
        except ImportError:
            from utils.atualizador import aplicar_atualizacoes  # type: ignore
        from pathlib import Path as _Path
        resultado = aplicar_atualizacoes(raiz=_Path(raiz), pasta_drive=_Path(pasta_drive))
        n = resultado.get("atualizados", 0)
        f = resultado.get("falhas", 0)
        v = resultado.get("versao_nova")
        if n:
            logger.info("atualizador: %d arquivo(s) atualizado(s) %s", n, f"| {f} falha(s)" if f else "")
        if v:
            VERSAO = v
            logger.info("atualizador: VERSION → %s", v)
        if f:
            logger.warning("atualizador: %d falha(s) — VERSION não atualizado", f)
    except Exception as e:
        logger.warning("atualizador: erro inesperado (%s) — seguindo boot", e)


def _backup_e_drive(raiz: str, cfg: dict) -> None:
    """Backup local (BackupManager ZIP) + cópia para Drive se maquina_fonte_db=True."""
    backup_preventivo(raiz)
    pasta_drive = cfg.get("pasta_drive", "").strip()
    maquina_fonte = cfg.get("maquina_fonte_db", False)
    if not maquina_fonte or not pasta_drive:
        return
    try:
        try:
            from utils.backup import BackupManager
        except ImportError:
            from backup import BackupManager  # type: ignore
        from pathlib import Path as _Path
        manager = BackupManager()
        db_path_drive = manager.realizar_backup(incluir_arquivos=False)
        if db_path_drive:
            manager.copiar_para_drive(db_path_drive, _Path(pasta_drive))
    except Exception as e:
        logger.warning("backup_drive: %s", e)


def erro_caixa(msg: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(0, msg, f"❌ {NOME_APP} — Erro", 0x10)
    except Exception:
        print(msg)


def encerrar_streamlit() -> None:
    global _processo_streamlit
    # Subprocess (modo dev legado)
    if _processo_streamlit and _processo_streamlit.poll() is None:
        try:
            _processo_streamlit.terminate()
            _processo_streamlit.wait(timeout=5)
        except Exception:
            try:
                _processo_streamlit.kill()
            except Exception:
                pass
    # In-process (frozen / thread): solicita shutdown gracioso
    try:
        import streamlit.runtime as _srt
        _srt.get_instance().stop()
    except Exception:
        pass



# ── HTML de loading ───────────────────────────────────────────────────────────
def html_loading() -> str:
    """Tela de loading com a logo real animada (pulse + spin suave)."""
    import base64, os

    # Tenta carregar a logo do disco para embutir em base64
    logo_b64 = ""
    logo_tag  = ""
    for tentativa in [
        os.path.join(pasta_raiz(), "logo.png"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png"),
    ]:
        if os.path.isfile(tentativa):
            try:
                with open(tentativa, "rb") as _f:
                    logo_b64 = base64.b64encode(_f.read()).decode()
                logo_tag = f'<img src="data:image/png;base64,{logo_b64}" class="logo" alt="Kitagawa">'
                break
            except Exception:
                pass

    # Fallback: ícone K em CSS caso a logo não seja encontrada
    if not logo_tag:
        logo_tag = '<div class="logo-fallback">K</div>'

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
    display:flex; align-items:center; justify-content:center;
    height:100vh; font-family:'Segoe UI',Arial,sans-serif; color:white;
    overflow:hidden;
  }}
  .box {{ text-align:center; user-select:none; }}

  /* ── Logo animada ── */
  .logo {{
    width: 120px;
    height: 120px;
    border-radius: 50%;
    margin-bottom: 22px;
    animation: pulse 2s ease-in-out infinite, floatY 3s ease-in-out infinite;
    filter: drop-shadow(0 0 18px rgba(141,198,63,0.55));
  }}
  .logo-fallback {{
    width:120px; height:120px; border-radius:50%;
    background:linear-gradient(135deg,#8dc63f,#4a7c1e);
    display:flex; align-items:center; justify-content:center;
    font-size:64px; font-weight:900; color:white;
    margin:0 auto 22px;
    animation: pulse 2s ease-in-out infinite, floatY 3s ease-in-out infinite;
    box-shadow:0 0 24px rgba(141,198,63,0.5);
  }}

  @keyframes pulse {{
    0%,100% {{ transform: scale(1);    filter: drop-shadow(0 0 18px rgba(141,198,63,0.55)); }}
    50%      {{ transform: scale(1.06); filter: drop-shadow(0 0 32px rgba(141,198,63,0.85)); }}
  }}
  @keyframes floatY {{
    0%,100% {{ margin-top:0;    }}
    50%      {{ margin-top:-8px; }}
  }}

  h1 {{ font-size:1.9rem; font-weight:700; margin-bottom:5px;
        letter-spacing:.5px; }}
  .ver {{ font-size:.82rem; color:#8dc63f; margin-bottom:34px;
          letter-spacing:1px; text-transform:uppercase; }}

  /* ── Barra de progresso ── */
  .track {{
    width:300px; height:5px; background:rgba(255,255,255,.12);
    border-radius:3px; overflow:hidden; margin:0 auto 14px;
  }}
  .bar {{
    height:100%;
    background:linear-gradient(90deg,#8dc63f,#4a7c1e,#8dc63f);
    background-size:200% 100%;
    border-radius:3px;
    animation: slide 1.8s ease-in-out infinite,
               shimmer 2s linear infinite;
  }}
  @keyframes slide {{
    0%   {{ width:0%;  margin-left:0; }}
    50%  {{ width:65%; margin-left:0; }}
    100% {{ width:0%;  margin-left:100%; }}
  }}
  @keyframes shimmer {{
    0%   {{ background-position: 200% 0; }}
    100% {{ background-position: -200% 0; }}
  }}

  .status {{ font-size:.8rem; color:#94a3b8; letter-spacing:.3px; }}

  /* ── Pontos animados no texto ── */
  .dots::after {{
    content: '';
    animation: dots 1.5s steps(4, end) infinite;
  }}
  @keyframes dots {{
    0%   {{ content: '';    }}
    25%  {{ content: '.';   }}
    50%  {{ content: '..';  }}
    75%  {{ content: '...'; }}
    100% {{ content: '';    }}
  }}
</style>
</head>
<body>
<div class="box">
  {logo_tag}
  <h1>Sistema Kitagawa</h1>
  <p class="ver">v{VERSAO}</p>
  <div class="track"><div class="bar"></div></div>
  <p class="status">Iniciando o sistema<span class="dots"></span></p>
</div>
</body>
</html>"""


# ── JS de controle de zoom (injetado após carregar a página) ──────────────────
def js_zoom(zoom_inicial: int) -> str:
    """
    Retorna o JS que:
      1. Aplica zoom inicial via document.body.style.zoom
      2. Intercepta Ctrl+Scroll para ajustar zoom
      3. Intercepta Ctrl++ / Ctrl+- / Ctrl+0
      4. Mostra um indicador flutuante com slider e botões +/-
      5. Persiste o zoom via pywebview.api.salvar_zoom(valor)
    """
    return f"""
(function() {{
  var zoom = {zoom_inicial};
  var MIN  = {ZOOM_MIN};
  var MAX  = {ZOOM_MAX};
  var STEP = {ZOOM_PASSO};

  function aplicar() {{
    /* zoom no elemento html — igual ao zoom nativo do Chrome.
       Quando html tem zoom:0.9, o Streamlit enxerga viewport 11% maior
       e expande o layout para preencher, sem espaço morto. */
    document.documentElement.style.zoom = zoom + '%';

    /* Remove transform que estava causando espaço branco */
    document.body.style.transform  = '';
    document.body.style.width      = '';
    document.body.style.height     = '';

    /* Dispara resize para o Streamlit recalcular colunas */
    setTimeout(function() {{
      window.dispatchEvent(new Event('resize'));
    }}, 80);

    /* Atualiza indicadores da UI */
    var el = document.getElementById('_kit_zoom_val');
    var sl = document.getElementById('_kit_zoom_sl');
    if (el) el.textContent = zoom + '%';
    if (sl) sl.value = zoom;

    /* Persiste via API pywebview */
    try {{ window.pywebview.api.salvar_zoom(zoom); }} catch(e) {{}}
  }}

  /* ── Painel flutuante ─────────────────────────────────────────────── */
  var painel = document.createElement('div');
  painel.id  = '_kit_zoom_painel';
  painel.innerHTML = `
    <div id="_kit_zoom_inner" style="
      display:flex; align-items:center; gap:6px;
      background:rgba(20,30,50,.82); backdrop-filter:blur(6px);
      border:1px solid rgba(255,255,255,.15); border-radius:22px;
      padding:6px 12px; color:#fff; font-size:13px;
      font-family:'Segoe UI',Arial,sans-serif; user-select:none;
      box-shadow:0 4px 16px rgba(0,0,0,.35);
    ">
      <span style="opacity:.7; font-size:15px;">🔍</span>
      <button id="_kit_zoom_m" style="
        background:none; border:none; color:#fff; font-size:18px;
        cursor:pointer; padding:0 4px; line-height:1; opacity:.85;
      " title="Zoom - (Ctrl+-)">−</button>
      <input id="_kit_zoom_sl" type="range"
        min="{ZOOM_MIN}" max="{ZOOM_MAX}" step="{ZOOM_PASSO}" value="${{zoom}}"
        style="width:90px; accent-color:#ff4b4b; cursor:pointer;"
        title="Arraste para ajustar o zoom"
      />
      <button id="_kit_zoom_p" style="
        background:none; border:none; color:#fff; font-size:18px;
        cursor:pointer; padding:0 4px; line-height:1; opacity:.85;
      " title="Zoom + (Ctrl++)">+</button>
      <span id="_kit_zoom_val" style="
        min-width:38px; text-align:right; font-weight:500; opacity:.9;
      ">${{zoom}}%</span>
      <button id="_kit_zoom_r" style="
        background:none; border:none; color:#aaa; font-size:10px;
        cursor:pointer; padding:0 2px; opacity:.7;
      " title="Zoom padrão (Ctrl+0)">↺</button>
    </div>
  `;
  Object.assign(painel.style, {{
    position:'fixed', bottom:'14px', right:'14px', zIndex:'2147483647',
  }});
  document.body.appendChild(painel);

  /* Eventos dos botões */
  document.getElementById('_kit_zoom_m').onclick = function() {{
    zoom = Math.max(MIN, zoom - STEP); aplicar();
  }};
  document.getElementById('_kit_zoom_p').onclick = function() {{
    zoom = Math.min(MAX, zoom + STEP); aplicar();
  }};
  document.getElementById('_kit_zoom_r').onclick = function() {{
    zoom = 100; aplicar();
  }};
  document.getElementById('_kit_zoom_sl').oninput = function() {{
    zoom = parseInt(this.value); aplicar();
  }};

  /* Ctrl+Scroll */
  window.addEventListener('wheel', function(e) {{
    if (!e.ctrlKey) return;
    e.preventDefault();
    zoom = e.deltaY < 0
      ? Math.min(MAX, zoom + STEP)
      : Math.max(MIN, zoom - STEP);
    aplicar();
  }}, {{ passive: false }});

  /* Ctrl++ / Ctrl+- / Ctrl+0 */
  window.addEventListener('keydown', function(e) {{
    if (!e.ctrlKey) return;
    if (e.key === '+' || e.key === '=') {{
      e.preventDefault(); zoom = Math.min(MAX, zoom + STEP); aplicar();
    }} else if (e.key === '-') {{
      e.preventDefault(); zoom = Math.max(MIN, zoom - STEP); aplicar();
    }} else if (e.key === '0') {{
      e.preventDefault(); zoom = 100; aplicar();
    }}
  }});

  aplicar();
}})();
"""


# ── API exposta ao JS via pywebview ───────────────────────────────────────────
class ZoomAPI:
    """
    API exposta ao JavaScript via pywebview.
    baixar_arquivo() resolve o bloqueio de downloads no WebView2/Windows.
    redimensionar()  permite que a tela de configurações redimensione a janela
                     nativa e persista o novo tamanho em launcher.cfg.
    """
    def __init__(self):
        self._cfg   = carregar_cfg()
        self._raiz  = pasta_raiz()
        self._janela = None  # preenchido em main() após create_window()

    def salvar_zoom(self, valor: int) -> None:
        """Persiste o zoom em launcher.cfg para restaurar na próxima sessão."""
        try:
            cfg = carregar_cfg()
            cfg["zoom"] = max(ZOOM_MIN, min(ZOOM_MAX, int(valor)))
            salvar_cfg(cfg)
        except Exception as e:
            logger.warning("salvar_zoom: %s", e)

    def get_zoom(self) -> int:
        """Retorna o zoom salvo (padrão 75%)."""
        try:
            return int(carregar_cfg().get("zoom", 75))
        except Exception:
            return 75

    def redimensionar(self, largura: int, altura: int) -> str:
        """
        Redimensiona a janela nativa via pywebview e persiste em launcher.cfg.
        Chamado pelo JS da tela de configurações ao salvar a resolução.

        Retorna: "OK" | "ERRO:<mensagem>"
        """
        try:
            largura = int(largura)
            altura  = int(altura)
            if self._janela is not None:
                self._janela.resize(largura, altura)
            cfg_atual = carregar_cfg()
            cfg_atual["largura"] = largura
            cfg_atual["altura"]  = altura
            salvar_cfg(cfg_atual)
            return "OK"
        except Exception as e:
            return f"ERRO:{e}"

    def escolher_destino(self, nome_sugerido: str, extensao: str) -> str:
        """
        Abre o dialogo nativo "Salvar como..." via PowerShell (sempre em 1o plano).
        Chamado pelo JS da webview antes de baixar um arquivo.

        Retorna:
          "CAMINHO:<path>"   — usuario escolheu destino
          "CANCELADO:"       — usuario fechou o dialogo
          "ERRO:<msg>"       — falha total
        """
        try:
            _FILTROS = {
                "pdf":  "PDF (*.pdf)|*.pdf|Todos os arquivos (*.*)|*.*",
                "xlsx": "Excel (*.xlsx)|*.xlsx|Todos os arquivos (*.*)|*.*",
                "csv":  "CSV (*.csv)|*.csv|Todos os arquivos (*.*)|*.*",
                "zip":  "ZIP (*.zip)|*.zip|Todos os arquivos (*.*)|*.*",
                "docx": "Word (*.docx)|*.docx|Todos os arquivos (*.*)|*.*",
                "png":  "Imagem PNG (*.png)|*.png|Todos os arquivos (*.*)|*.*",
            }
            ext = extensao.lower().lstrip(".")
            filtro = _FILTROS.get(ext, "Todos os arquivos (*.*)|*.*")
            nome_ps = nome_sugerido.replace("'", "''")

            ps_script = f"""
[System.Reflection.Assembly]::LoadWithPartialName('System.Windows.Forms') | Out-Null
$dlg = New-Object System.Windows.Forms.SaveFileDialog
$dlg.Title = 'Salvar arquivo como...'
$dlg.FileName = '{nome_ps}'
$dlg.Filter = '{filtro}'
$dlg.DefaultExt = '{ext}'
$dlg.AddExtension = $true
$helper = New-Object System.Windows.Forms.Form
$helper.TopMost = $true
$helper.WindowState = 'Minimized'
$helper.ShowInTaskbar = $false
$helper.Show()
$helper.Hide()
if ($dlg.ShowDialog($helper) -eq [System.Windows.Forms.DialogResult]::OK) {{
    Write-Output $dlg.FileName
}} else {{
    Write-Output '__CANCELADO__'
}}
$helper.Dispose()
"""
            resultado = subprocess.run(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden",
                 "-NonInteractive", "-Command", ps_script],
                capture_output=True, text=True, timeout=300,
            )
            saida = resultado.stdout.strip()
            if saida == "__CANCELADO__":
                return "CANCELADO:"
            if saida:
                return f"CAMINHO:{saida}"
            return "CANCELADO:"
        except Exception as exc:
            return f"ERRO:{exc}"

    def baixar_arquivo(self, url: str, nome_arquivo: str) -> str:
        """
        Baixa um arquivo do servidor local e abre com o programa padrão do Windows.

        Fluxo:
          1. Baixa o arquivo via urllib da URL do Streamlit (localhost:8501)
          2. Salva na pasta exports/ ao lado do executável
          3. Abre automaticamente com os.startfile()

        Retorna: "OK:caminho" | "ERRO:mensagem"
        """
        import urllib.request
        import urllib.error
        import re as _re

        pasta_exp = os.path.join(self._raiz, "exports")
        os.makedirs(pasta_exp, exist_ok=True)

        # Sanitiza nome do arquivo (remove chars inválidos no Windows)
        nome = _re.sub(r'[\/:*?"<>|]', "_", nome_arquivo or "download").strip()
        if not nome or nome == "_":
            nome = "download"

        destino = os.path.join(pasta_exp, nome)

        # Evita sobrescrever: adiciona sufixo numérico
        base, ext = os.path.splitext(destino)
        contador = 1
        while os.path.exists(destino):
            destino = f"{base}_{contador}{ext}"
            contador += 1

        # Download
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "KitagawaApp/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                with open(destino, "wb") as fout:
                    fout.write(resp.read())
        except Exception as e:
            return f"ERRO:{e}"

        # Abre o arquivo
        try:
            os.startfile(destino)
            return f"OK:{destino}"
        except Exception:
            try:
                os.startfile(pasta_exp)
                return f"OK_PASTA:{pasta_exp}"
            except Exception as e2:
                return f"SALVO:{destino}"

    def abrir_pasta_exports(self) -> str:
        """Abre a pasta exports/ no Explorer — botão de fallback."""
        pasta_exp = os.path.join(self._raiz, "exports")
        os.makedirs(pasta_exp, exist_ok=True)
        try:
            os.startfile(pasta_exp)
            return "OK"
        except Exception as e:
            return f"ERRO:{e}"


# ── Helpers de modo servidor ──────────────────────────────────────────────────

def _obter_ip_local() -> str:
    """Retorna o IPv4 da interface de rede principal."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as _s:
            _s.settimeout(1)
            _s.connect(("8.8.8.8", 80))
            return _s.getsockname()[0]
    except Exception:
        return "seu-ip"


def _registrar_startup_windows(exe_path: str) -> None:
    """Adiciona KITAGAWA.exe --servidor ao startup do Windows (HKCU\\Run)."""
    try:
        import winreg
        chave = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_SET_VALUE,
        )
        winreg.SetValueEx(
            chave, "KitagawaServidor", 0, winreg.REG_SZ,
            f'"{exe_path}" --servidor',
        )
        winreg.CloseKey(chave)
        logger.info("startup: KitagawaServidor registrado no boot")
    except Exception as _e:
        logger.warning("startup: falhou ao registrar: %s", _e)


def main_servidor() -> None:
    """Modo servidor: Streamlit acessível por toda a rede local (0.0.0.0).

    Uso: KITAGAWA.exe --servidor [--startup]
         --startup  registra no boot do Windows (login automático)
    """
    raiz = pasta_raiz()
    cfg_srv = carregar_cfg()
    criar_pastas(raiz)
    _executar_atualizador(raiz, cfg_srv)
    _backup_e_drive(raiz, cfg_srv)

    ip_local  = _obter_ip_local()
    url_local = f"http://localhost:{PORTA}"
    url_rede  = f"http://{ip_local}:{PORTA}"

    if "--startup" in sys.argv:
        exe = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
        _registrar_startup_windows(exe)

    logger.info("servidor: iniciando em 0.0.0.0:%d", PORTA)
    iniciar_streamlit_thread(raiz, PORTA, "0.0.0.0")
    iniciar_api_thread(raiz, 8001, "0.0.0.0")

    ok = aguardar_servidor(PORTA, TIMEOUT_MAX)
    if not ok:
        msg = f"Streamlit não respondeu após {TIMEOUT_MAX}s.\nVerifique: logs\\kitagawa.log"
        logger.error("servidor: %s", msg)
        ctypes.windll.user32.MessageBoxW(0, msg, f"❌ {NOME_APP} — Servidor", 0x10)
        return

    logger.info("servidor: online — %s", url_rede)

    aviso_boot = (
        "\n✅ Registrado no boot do Windows.\n"
        "   O servidor iniciará automaticamente a cada login.\n"
        if "--startup" in sys.argv else ""
    )
    msg = (
        f"Sistema Kitagawa — Modo Servidor\n\n"
        f"✅ Servidor online!\n\n"
        f"Acesse pelo navegador:\n"
        f"  Este PC    :  {url_local}\n"
        f"  Rede local :  {url_rede}\n"
        f"{aviso_boot}\n"
        f"Feche esta janela para encerrar o servidor."
    )
    ctypes.windll.user32.MessageBoxW(0, msg, f"{NOME_APP} — Servidor", 0x40)
    encerrar_streamlit()


# ── MAIN ──────────────────────────────────────────────────────────────────────
def main() -> None:
    global _processo_streamlit

    raiz = pasta_raiz()
    cfg  = carregar_cfg()

    # 0. Guard de instância única — bloqueia duplo clique / Enter acidental
    if not _adquirir_instancia_unica(raiz):
        ctypes.windll.user32.MessageBoxW(
            0,
            "O Sistema Kitagawa já está aberto.\n\n"
            "Verifique a barra de tarefas ou o ícone na bandeja do sistema.",
            f"⚠️ {NOME_APP} — Já em execução",
            0x30,  # MB_ICONWARNING | MB_OK
        )
        return

    # 1. Verifica app.py
    if not os.path.isfile(os.path.join(raiz, APP_PY)):
        erro_caixa(
            f"Arquivo '{APP_PY}' não encontrado em:\n{raiz}\n\n"
            "Verifique se o executável está na pasta correta."
        )
        return

    # 2. Importa pywebview
    try:
        import webview
    except ImportError:
        erro_caixa(
            "Biblioteca 'pywebview' não encontrada.\n\n"
            "Instale com:\n  pip install pywebview\n\n"
            "Depois execute GERAR_EXE.bat novamente."
        )
        return

    # 3. Prepara ambiente
    criar_pastas(raiz)
    _executar_atualizador(raiz, cfg)
    _backup_e_drive(raiz, cfg)

    # 4. Recupera configurações salvas
    largura = int(cfg.get("largura", LARGURA_PAD))
    altura  = int(cfg.get("altura",  ALTURA_PAD))
    api     = ZoomAPI()

    # 5. Cria a janela
    janela = webview.create_window(
        title    = f"{NOME_APP} v{VERSAO}",
        html     = html_loading(),
        width    = largura,
        height   = altura,
        min_size = (800, 600),
        resizable= True,
        js_api   = api,
    )

    # ✅ FIX: conecta a janela à API para que redimensionar() funcione
    api._janela = janela

    def iniciar_em_background():
        if not servidor_no_ar(PORTA):
            iniciar_streamlit_thread(raiz, PORTA, "127.0.0.1")
            iniciar_api_thread(raiz, 8001, "0.0.0.0")
            ok = aguardar_servidor(PORTA, TIMEOUT_MAX)
            if not ok:
                encerrar_streamlit()
                janela.load_html("""
                    <body style="background:#1a1a2e;color:white;font-family:Arial;
                        display:flex;align-items:center;justify-content:center;
                        height:100vh;text-align:center">
                    <div>
                      <div style="font-size:64px">❌</div>
                      <h2>Falha ao iniciar</h2>
                      <p style="color:#aaa;margin-top:12px">
                        Verifique logs/kitagawa.log
                      </p>
                    </div></body>
                """)
                return

        # Navega para o app — espera o Streamlit responder qualquer coisa
        # (mesmo 404 significa que o Tornado já está recebendo conexões)
        import urllib.request as _ur
        _url = f"http://127.0.0.1:{PORTA}"
        for _ in range(30):
            try:
                _ur.urlopen(_url, timeout=2)
                break
            except Exception as _ex:
                # HTTPError (404, 500...) = servidor respondendo = OK
                if hasattr(_ex, "code"):
                    break
            time.sleep(1)

        # Dá mais 3s para o Streamlit terminar de registrar as rotas
        time.sleep(3)
        janela.load_url(f"http://localhost:{PORTA}")

        # Aguarda renderização completa antes de injetar o JS de zoom
        time.sleep(4)

        # Carrega zoom salvo (padrão 75%) e injeta painel de controle
        zoom_salvo = api.get_zoom()
        try:
            janela.evaluate_js(js_zoom(zoom_salvo))
        except Exception:
            pass

    def ao_fechar():
        # Salva tamanho da janela antes de fechar
        try:
            w = janela.width
            h = janela.height
            cfg_atual = carregar_cfg()
            cfg_atual["largura"] = w
            cfg_atual["altura"]  = h
            salvar_cfg(cfg_atual)
        except Exception:
            pass
        encerrar_streamlit()

    janela.events.closed += ao_fechar

    t = threading.Thread(target=iniciar_em_background, daemon=True)
    t.start()

    def _ao_iniciar(janela_ref):
        """Callback chamado pelo pywebview após a janela estar pronta.
        Só maximiza na primeira execução (sem tamanho salvo no cfg).
        """
        cfg_check = carregar_cfg()
        if "largura" not in cfg_check:
            try:
                janela_ref.maximize()
            except Exception:
                pass
            try:
                import ctypes as _ct, time as _t
                _t.sleep(0.3)
                _ct.windll.user32.ShowWindow(
                    _ct.windll.user32.GetForegroundWindow(), 3  # SW_MAXIMIZE = 3
                )
            except Exception:
                pass

    webview.start(_ao_iniciar, janela, debug=False)
    encerrar_streamlit()
    _liberar_instancia_unica(raiz)


def aguardar_servidor(porta: int, timeout: int) -> bool:
    for _ in range(timeout):
        if servidor_no_ar(porta):
            return True
        time.sleep(1)
    return False


if __name__ == "__main__":
    # freeze_support() DEVE ser a primeira chamada — PyInstaller + multiprocessing.
    import multiprocessing
    multiprocessing.freeze_support()

    if "--servidor" in sys.argv:
        logger.info("__main__: modo servidor")
        main_servidor()
    else:
        logger.info("__main__: modo desktop")
        main()
