# -*- coding: utf-8 -*-
"""
utils/backup_turso.py — Backup do banco na nuvem (Turso) de dentro do app.

Em produção os dados vivem no Turso; o backup.py só copia o arquivo local
(inútil na nuvem). Este módulo baixa o Turso inteiro para um SQLite, compacta
em .zip e:
  • entrega para download (aba Gerenciar Backups), e/ou
  • envia ao Google Drive na pasta `backups_turso/` (1×/dia, automático),
    mantendo os MANTER_NO_DRIVE mais recentes.

Restaurar: descompactar o .zip e rodar
    python migrar_para_turso.py --force --db backup_turso_AAAAMMDD_HHMMSS.db
"""
from __future__ import annotations

import io
import logging
import os
import tempfile
import threading
import zipfile
from datetime import datetime

logger = logging.getLogger(__name__)

PASTA_DRIVE = "backups_turso"
MANTER_NO_DRIVE = 14

# Impede dois backups simultâneos (thread automática + botão manual)
_lock = threading.Lock()


def _credenciais() -> tuple:
    try:
        from utils.db_core import _obter_credenciais_turso
    except ImportError:
        from db_core import _obter_credenciais_turso
    return _obter_credenciais_turso()


def turso_ativo() -> bool:
    """True quando o app está usando o Turso (há URL + token)."""
    url, token = _credenciais()
    return bool(url and token)


def _storage():
    try:
        from utils import storage_drive
    except ImportError:
        import storage_drive
    return storage_drive


def drive_disponivel() -> bool:
    """True se o Google Drive está configurado E acessível.

    storage_drive.salvar() cai silenciosamente para o disco local quando o
    serviço falha — no Streamlit Cloud isso é disco efêmero, então o backup
    só conta como feito se o Drive estiver realmente de pé.
    """
    sd = _storage()
    return sd._modo_drive() and sd._get_service() is not None


def gerar_backup_zip(conn_turso=None) -> tuple[bytes, str, dict]:
    """Copia o banco inteiro para um SQLite e devolve (zip_bytes, nome_zip, info).

    `conn_turso`: conexão de origem (testes passam um sqlite3); por padrão abre
    uma conexão libsql com as credenciais do app.
    """
    import baixar_do_turso as _bai

    if conn_turso is None:
        url, token = _credenciais()
        conn_turso = _bai.conectar_turso(url, token)

    carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
    nome_db = f"backup_turso_{carimbo}.db"
    with tempfile.TemporaryDirectory() as tmp:
        caminho = os.path.join(tmp, nome_db)
        total, divergentes, dur = _bai.copiar_para_arquivo(
            conn_turso, caminho, log=lambda m="": logger.debug("backup_turso: %s", m)
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(caminho, nome_db)
    info = {"linhas": total, "divergentes": divergentes, "segundos": round(dur, 1)}
    return buf.getvalue(), nome_db.replace(".db", ".zip"), info


def listar_backups_drive() -> list[dict]:
    """Backups em backups_turso/ no Drive, mais recente primeiro."""
    itens = [b for b in _storage().listar(PASTA_DRIVE) if b["nome"].startswith("backup_turso_")]
    return sorted(itens, key=lambda b: b["nome"], reverse=True)


def enviar_para_drive(dados: bytes, nome: str) -> bool:
    """Envia o zip ao Drive e apaga os excedentes além de MANTER_NO_DRIVE."""
    sd = _storage()
    if not sd.salvar(f"{PASTA_DRIVE}/{nome}", dados):
        return False
    for antigo in listar_backups_drive()[MANTER_NO_DRIVE:]:
        sd.remover(antigo["caminho_logico"])
    return True


def _registrar_historico(nome: str, tipo: str, tamanho: int) -> None:
    try:
        from utils.db_core import get_connection
    except ImportError:
        from db_core import get_connection
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO backup_history (arquivo, tipo, tamanho_bytes, status) "
                "VALUES (?,?,?,'ok')",
                (nome, tipo, tamanho),
            )
    except Exception as e:
        logger.debug("backup_turso: histórico não registrado (%s)", e)


def backup_do_dia_feito() -> bool:
    hoje = datetime.now().strftime("%Y%m%d")
    return any(f"backup_turso_{hoje}_" in b["nome"] for b in listar_backups_drive())


def executar_backup_automatico() -> str:
    """Faz o backup diário Turso → Drive se ainda não houver um de hoje.

    Retorna um status curto para log: 'sem_turso' | 'sem_drive' | 'ja_feito' |
    'ocupado' | 'ok' | 'falha_envio'.
    """
    if not turso_ativo():
        return "sem_turso"
    if not drive_disponivel():
        return "sem_drive"
    if not _lock.acquire(blocking=False):
        return "ocupado"
    try:
        if backup_do_dia_feito():
            return "ja_feito"
        dados, nome, info = gerar_backup_zip()
        if not enviar_para_drive(dados, nome):
            logger.error("backup_turso: falha ao enviar %s ao Drive", nome)
            return "falha_envio"
        _registrar_historico(nome, "turso_auto", len(dados))
        logger.info("backup_turso: %s enviado ao Drive (%s)", nome, info)
        return "ok"
    finally:
        _lock.release()


def gerar_backup_manual(enviar_drive: bool, tipo: str = "turso_manual") -> tuple[bytes, str, dict, bool]:
    """Backup sob demanda (botão). Retorna (zip, nome, info, enviado_ao_drive)."""
    with _lock:
        dados, nome, info = gerar_backup_zip()
        enviado = bool(enviar_drive) and enviar_para_drive(dados, nome)
        _registrar_historico(nome, tipo, len(dados))
        return dados, nome, info, enviado


# ─────────────────────────────────────────────────────────────────────────────
# RESTAURAÇÃO (backup → Turso)
# ─────────────────────────────────────────────────────────────────────────────

TENTATIVAS_POR_TABELA = 3


def extrair_banco(dados: bytes, destino_dir: str) -> str:
    """Grava o .db de um backup (.zip com um .db dentro, ou o .db puro) e
    devolve o caminho. Levanta ValueError se não for um banco válido do sistema."""
    caminho = os.path.join(destino_dir, "restaurar.db")
    if dados[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(dados)) as zf:
            dbs = [n for n in zf.namelist() if n.endswith(".db")]
            if len(dbs) != 1:
                raise ValueError("o .zip deve conter exatamente um arquivo .db")
            dados = zf.read(dbs[0])
    if not dados.startswith(b"SQLite format 3\x00"):
        raise ValueError("o arquivo não é um banco SQLite")
    with open(caminho, "wb") as f:
        f.write(dados)
    resumo = resumo_banco(caminho)
    if "funcionarios" not in resumo["tabelas"]:
        raise ValueError("o banco não tem a tabela 'funcionarios' — não é um backup do sistema")
    return caminho


def resumo_banco(caminho: str) -> dict:
    """{tabelas: {nome: linhas}, funcionarios: n, linhas: total} de um .db local."""
    import migrar_para_turso as _mig
    local = _mig._abrir_local_ro(caminho)
    try:
        tabelas = {n: _mig._contar(local, n) for n, _ in _mig._objetos_schema(local)["table"]}
    finally:
        local.close()
    return {
        "tabelas": tabelas,
        "funcionarios": tabelas.get("funcionarios", 0),
        "linhas": sum(tabelas.values()),
    }


def _copiar_multilinha(local, destino, tabela: str) -> tuple[int, int]:
    """Copia `tabela` com INSERT de várias linhas por comando. Retorna (origem, copiadas).

    No Turso o executemany vira uma ida à rede por linha e trava em tabelas
    grandes (registros, ~13k linhas) — aqui são ~poucas dezenas de comandos.
    """
    cols = [r[1] for r in local.execute(f'PRAGMA table_info("{tabela}")').fetchall()]
    if not cols:
        return 0, 0
    col_list = ",".join(f'"{c}"' for c in cols)
    por_cmd = max(1, min(200, 30000 // len(cols)))  # limite de variáveis do SQLite
    linhas = local.execute(f'SELECT {col_list} FROM "{tabela}"').fetchall()
    grupo = "(" + ",".join("?" for _ in cols) + ")"
    for i in range(0, len(linhas), por_cmd):
        lote = linhas[i:i + por_cmd]
        sql = f'INSERT INTO "{tabela}" ({col_list}) VALUES ' + ",".join([grupo] * len(lote))
        destino.execute(sql, [v for ln in lote for v in ln])
    return len(linhas), len(linhas)


def _conectar_padrao():
    import baixar_do_turso as _bai
    url, token = _credenciais()
    return _bai.conectar_turso(url, token)


def restaurar_banco(caminho_db: str, conectar=None, log=None) -> dict:
    """Substitui as tabelas do Turso pelas do backup em `caminho_db`.

    Tabela por tabela: DROP + CREATE + cópia + conferência da contagem. Se o
    stream do Turso cair, reconecta e refaz só aquela tabela (até
    TENTATIVAS_POR_TABELA vezes) — cada tabela é idempotente.

    `conectar`: fábrica de conexão de destino (testes passam um sqlite3).
    Retorna {tabelas, linhas, divergentes: [nomes]}.
    """
    import migrar_para_turso as _mig
    conectar = conectar or _conectar_padrao
    log = log or (lambda m: logger.info("backup_turso restaurar: %s", m))

    with _lock:
        local = _mig._abrir_local_ro(caminho_db)
        try:
            schema = _mig._objetos_schema(local)
            destino = conectar()
            total = 0
            divergentes: list[str] = []
            for nome, sql in schema["table"]:
                for tentativa in range(1, TENTATIVAS_POR_TABELA + 1):
                    try:
                        destino.execute(f'DROP TABLE IF EXISTS "{nome}"')
                        destino.execute(sql)
                        origem, copiadas = _copiar_multilinha(local, destino, nome)
                        destino.commit()
                        if _mig._contar(destino, nome) != origem:
                            raise RuntimeError(f"contagem divergente em {nome}")
                        total += copiadas
                        break
                    except Exception as e:
                        log(f"{nome}: tentativa {tentativa} falhou ({e})")
                        if tentativa == TENTATIVAS_POR_TABELA:
                            divergentes.append(nome)
                        else:
                            try:
                                destino = conectar()
                            except Exception:
                                pass
            for tipo in ("index", "trigger", "view"):
                for _nome, sql in schema[tipo]:
                    try:
                        destino.execute(sql)
                    except Exception:
                        pass  # já existir / dependência ausente é tolerável
            destino.commit()
        finally:
            local.close()

    try:
        try:
            from utils.cache import invalidar
        except ImportError:
            from cache import invalidar
        invalidar("todos")
    except Exception:
        pass
    try:
        try:
            from utils.db_config import invalidar_cache_configuracoes
        except ImportError:
            from db_config import invalidar_cache_configuracoes
        invalidar_cache_configuracoes()
    except Exception:
        pass
    return {"tabelas": len(schema["table"]), "linhas": total, "divergentes": divergentes}
