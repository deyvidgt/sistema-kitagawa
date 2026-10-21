"""Preparação comum dos testes: banco temporário (nunca o banco real nem o Supabase) e registro de falhas."""
import os
import sys
import tempfile
from pathlib import Path

# O sistema é o pacote modulos.insumos dentro do sistema RH (pasta "programa"); este arquivo fica em
# programa/tests/modulos/insumos/
PROGRAMA = Path(__file__).resolve().parents[3]
PASTA_SISTEMA = PROGRAMA / "modulos" / "insumos"
falhas: list[str] = []


def preparar(postgres: bool = False):
    """Aponta o sistema para um banco vazio de teste. Chamar ANTES de importar db/conexao."""
    os.environ["KITAGAWA_DB"] = str(Path(tempfile.mkdtemp()) / "teste.db")
    os.environ["STREAMLIT_LOGGER_LEVEL"] = "error"  # vale também para as telas abertas pelo AppTest
    os.environ["KITAGAWA_SEM_BUSCA_WEB"] = "1"  # bula dos produtos: testes nunca vão à internet
    os.environ.pop("DATABASE_URL", None)
    if postgres:
        import pgserver  # PostgreSQL de teste na própria máquina (pip install pgserver)

        servidor = pgserver.get_server(tempfile.mkdtemp(), cleanup_mode="stop")
        os.environ["DATABASE_URL"] = servidor.get_uri()
    sys.path.insert(0, str(PROGRAMA))
    import streamlit.logger

    streamlit.logger.set_log_level("error")  # esconde os avisos de "bare mode" (rodando fora do navegador)
    import logging

    for nome in ("streamlit.runtime.scriptrunner_utils.script_run_context",
                 "streamlit.runtime.state.session_state_proxy"):
        logging.getLogger(nome).disabled = True  # o AppTest muda o nível a cada tela; desligar vale sempre
    import importlib
    import pkgutil

    import modulos.insumos as pacote

    # Os testes escrevem "import db", "import auth"...: os nomes antigos viram apelidos do pacote.
    for info in pkgutil.iter_modules(pacote.__path__):
        if not info.ispkg:
            sys.modules[info.name] = importlib.import_module(f"modulos.insumos.{info.name}")
    import modulos.insumos.paginas as paginas

    sys.modules["paginas"] = paginas
    for info in pkgutil.iter_modules(paginas.__path__):
        sys.modules[f"paginas.{info.name}"] = importlib.import_module(f"modulos.insumos.paginas.{info.name}")
    import conexao

    if postgres:
        url = conexao.url_postgres() or ""
        if "127.0.0.1" not in url and "localhost" not in url:
            raise SystemExit("Segurança: o teste só roda num PostgreSQL local.")
    else:
        conexao.url_postgres = lambda: None  # ignora o secrets.toml: nunca grava no Supabase
    print("Banco de teste:", conexao.descricao_banco())


def checa(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def espera_erro(msg, f, *a, **k):
    """A operação deve ser recusada com ValueError (mensagem para o usuário)."""
    try:
        f(*a, **k)
    except ValueError as e:
        checa(True, f"{msg} → recusado: {e}")
        return
    checa(False, f"{msg} → deveria ter sido recusado")


def secao(titulo):
    print(f"\n== {titulo}")


def terminar():
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHA(S)'}")
    for f in falhas:
        print("  -", f)
    sys.exit(1 if falhas else 0)
