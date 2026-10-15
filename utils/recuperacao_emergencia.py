# -*- coding: utf-8 -*-
"""
utils/recuperacao_emergencia.py
================================
Modo de Recuperação de Emergência — Sistema Kitagawa.

Detecta banco corrompido, encontra o último backup válido e restaura
automaticamente — sem intervenção manual.

Funções:
    verificar_integridade()  → (ok: bool, detalhes: str)
    listar_backups_validos() → list[Path]
    restaurar_ultimo_valido() → (ok: bool, msg: str)
    diagnostico_completo()   → dict
    aba_recuperacao_emergencia() — Streamlit UI
"""
from __future__ import annotations

import logging
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

import streamlit as st

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# VERIFICAÇÃO DE INTEGRIDADE
# ─────────────────────────────────────────────────────────────────────────────

def verificar_integridade(db_path: Optional[Path] = None) -> tuple[bool, str]:
    """Verifica a integridade do banco SQLite.

    Args:
        db_path: Caminho do banco. Se None, usa o caminho padrão do Config.

    Returns:
        (True, "OK") se íntegro, ou (False, "mensagem de erro") se corrompido.
    """
    if db_path is None:
        try:
            from config import Config
            db_path = Config.db.get_db_path()
        except Exception as e:
            return False, f"Config indisponível: {e}"

    if not db_path.exists():
        return False, f"Banco não encontrado: {db_path}"

    # Verifica tamanho mínimo (banco vazio = corrompido)
    tamanho = db_path.stat().st_size
    if tamanho < 1024:
        return False, f"Banco muito pequeno ({tamanho} bytes) — possível corrupção."

    try:
        conn = sqlite3.connect(str(db_path), timeout=5)
        try:
            # PRAGMA integrity_check é o teste oficial do SQLite
            resultado = conn.execute("PRAGMA integrity_check").fetchone()
        finally:
            conn.close()

        if resultado and resultado[0] == "ok":
            return True, f"OK — {tamanho / 1024:.0f} KB"
        else:
            return False, f"Falha no integrity_check: {resultado}"

    except sqlite3.DatabaseError as e:
        return False, f"Banco corrompido: {e}"
    except Exception as e:
        return False, f"Erro inesperado: {e}"


def verificar_backup(backup_path: Path) -> bool:
    """Verifica se um arquivo de backup é válido (.db ou .zip com .db interno)."""
    try:
        if backup_path.suffix == ".zip":
            import zipfile
            if not zipfile.is_zipfile(str(backup_path)):
                return False
            with zipfile.ZipFile(str(backup_path)) as zf:
                db_names = [n for n in zf.namelist() if n.endswith(".db")]
                if not db_names:
                    return False
                import tempfile, os as _os
                with tempfile.TemporaryDirectory() as td:
                    zf.extract(db_names[0], td)
                    db_extraido = Path(td) / db_names[0]
                    ok, _ = verificar_integridade(db_extraido)
                    return ok
        ok, _ = verificar_integridade(backup_path)
        return ok
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────────────────────
# LISTAGEM E RESTAURAÇÃO
# ─────────────────────────────────────────────────────────────────────────────

def listar_backups_validos(backup_dir: Optional[Path] = None) -> list[Path]:
    """Lista backups válidos ordenados do mais recente ao mais antigo."""
    if backup_dir is None:
        try:
            from config import Config
            backup_dir = Config.paths.BACKUP_DIR
        except Exception:
            return []

    if not backup_dir.exists():
        return []

    candidatos = [
        p for p in list(backup_dir.glob("*.db")) + list(backup_dir.glob("*.zip"))
        if p.stat().st_size > 1024
    ]
    # st_ctime = data de criação no Windows (nunca preservada por shutil.copy2).
    # No Linux (nuvem) st_ctime é a última mudança de metadados — usar st_mtime.
    _data = (lambda p: p.stat().st_ctime) if os.name == "nt" else (lambda p: p.stat().st_mtime)
    backups = sorted(candidatos, key=_data, reverse=True)
    return [b for b in backups if verificar_backup(b)]


def restaurar_backup(
    backup_path: Path,
    db_path: Optional[Path] = None,
    criar_backup_antes: bool = True,
) -> tuple[bool, str]:
    """Restaura um backup específico.

    Args:
        backup_path:         Caminho do arquivo de backup a restaurar.
        db_path:             Caminho do banco principal. Default: Config.
        criar_backup_antes:  Se True, salva o banco atual antes de sobrescrever.

    Returns:
        (True, "mensagem de sucesso") ou (False, "mensagem de erro")
    """
    if db_path is None:
        try:
            from config import Config
            db_path = Config.db.get_db_path()
        except Exception as e:
            return False, f"Config indisponível: {e}"

    if not backup_path.exists():
        return False, f"Backup não encontrado: {backup_path}"

    if not verificar_backup(backup_path):
        return False, f"Backup corrompido ou inválido: {backup_path.name}"

    # Salva o banco atual corrompido antes de sobrescrever (para análise)
    if criar_backup_antes and db_path.exists():
        try:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            corrupto_path = db_path.parent / f"banco_corrompido_{ts}.db"
            shutil.copy2(db_path, corrupto_path)
            logger.info("recuperacao: banco corrompido salvo em %s", corrupto_path)
        except Exception as e:
            logger.warning("recuperacao: não foi possível salvar banco corrompido: %s", e)

    # Força checkpoint do WAL antes de restaurar
    try:
        if db_path.exists():
            conn = sqlite3.connect(str(db_path), timeout=2)
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                conn.close()
    except Exception:
        pass

    # Fecha qualquer conexão aberta
    try:
        import gc
        gc.collect()
    except Exception:
        pass

    # Copia o backup para substituir o banco
    try:
        shutil.copy2(backup_path, db_path)
        # Verifica integridade após restauração
        ok, msg = verificar_integridade(db_path)
        if ok:
            logger.info(
                "recuperacao: banco restaurado com sucesso de '%s'", backup_path.name
            )
            return True, (
                f"✅ Banco restaurado com sucesso!\n"
                f"Backup usado: {backup_path.name}\n"
                f"Tamanho: {db_path.stat().st_size / 1024:.0f} KB"
            )
        else:
            return False, f"Restauração falhou na verificação: {msg}"
    except Exception as e:
        return False, f"Erro ao copiar backup: {e}"


def restaurar_ultimo_valido(
    db_path: Optional[Path] = None,
    backup_dir: Optional[Path] = None,
) -> tuple[bool, str]:
    """Detecta corrupção e restaura automaticamente o último backup válido."""
    if db_path is None:
        try:
            from config import Config
            db_path = Config.db.get_db_path()
            backup_dir = backup_dir or Config.paths.BACKUP_DIR
        except Exception as e:
            return False, f"Config indisponível: {e}"

    # Verifica se realmente está corrompido
    ok, msg = verificar_integridade(db_path)
    if ok:
        return False, f"Banco está íntegro ({msg}) — restauração não necessária."

    logger.warning("recuperacao: banco corrompido detectado: %s", msg)

    # Busca backups válidos
    backups = listar_backups_validos(backup_dir)
    if not backups:
        return False, "❌ Nenhum backup válido encontrado. Restauração impossível."

    # Tenta restaurar do mais recente para o mais antigo
    for backup in backups:
        logger.info("recuperacao: tentando restaurar de '%s'", backup.name)
        ok_r, msg_r = restaurar_backup(backup, db_path)
        if ok_r:
            return True, msg_r + f"\n\n({len(backups)} backup(s) disponível(is))"

    return False, "❌ Todos os backups encontrados também estão corrompidos."


# ─────────────────────────────────────────────────────────────────────────────
# DIAGNÓSTICO COMPLETO
# ─────────────────────────────────────────────────────────────────────────────

def diagnostico_completo() -> dict:
    """Retorna um diagnóstico completo do banco e dos backups."""
    resultado: dict = {
        "banco_ok": False,
        "banco_msg": "",
        "banco_tamanho_kb": 0,
        "banco_path": "",
        "backups_validos": 0,
        "backups_total": 0,
        "ultimo_backup": None,
        "ultimo_backup_nome": "",
        "tabelas": [],
        "total_funcionarios": 0,
        "total_registros": 0,
    }

    try:
        from config import Config
        db_path  = Config.db.get_db_path()
        bk_dir   = Config.paths.BACKUP_DIR
        resultado["banco_path"] = str(db_path)
    except Exception as e:
        resultado["banco_msg"] = f"Config indisponível: {e}"
        return resultado

    # Integridade do banco
    ok, msg = verificar_integridade(db_path)
    resultado["banco_ok"] = ok
    resultado["banco_msg"] = msg
    if db_path.exists():
        resultado["banco_tamanho_kb"] = db_path.stat().st_size // 1024

    # Backups
    todos = sorted(bk_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True) if bk_dir.exists() else []
    validos = [b for b in todos if verificar_backup(b)]
    resultado["backups_total"]  = len(todos)
    resultado["backups_validos"] = len(validos)
    if validos:
        resultado["ultimo_backup"]      = datetime.fromtimestamp(validos[0].stat().st_mtime)
        resultado["ultimo_backup_nome"] = validos[0].name

    # Tabelas e contagens (só se o banco estiver OK)
    if ok:
        try:
            conn = sqlite3.connect(str(db_path))
            try:
                tabelas = [r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()]
                resultado["tabelas"] = tabelas

                for tabela, campo in [("funcionarios", "total_funcionarios"),
                                       ("registros_ponto", "total_registros")]:
                    try:
                        n = conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
                        resultado[campo] = n
                    except Exception:
                        pass
            finally:
                conn.close()
        except Exception:
            pass

    return resultado


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_recuperacao_emergencia() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Recuperação de Emergência",
        subtitulo=(
            "Diagnóstico do banco de dados, detecção de corrupção e restauração automática "
            "a partir do último backup válido — sem intervenção técnica."
        ),
        icone="🚑",
    )

    try:
        try:
            from utils import backup_turso as _bt
        except ImportError:
            import backup_turso as _bt
        if _bt.turso_ativo():
            st.info("☁️ Os dados reais estão no **banco na nuvem**. Esta tela verifica e "
                    "restaura só o **arquivo local** do servidor. Para voltar os dados da nuvem "
                    "a um backup, use **💾 Gerenciar Backups → ☁️ Nuvem (dados reais)**.")
    except Exception:
        pass

    tab_diag, tab_rest, tab_manual = st.tabs([
        "🔍 Diagnóstico",
        "⚡ Restauração Automática",
        "🗃️ Restaurar Backup Específico",
    ])

    with tab_diag:
        if st.button("🔍 Executar Diagnóstico Completo", type="primary",
                     width="stretch", key="rec_diag"):
            with st.spinner("Analisando banco de dados e backups..."):
                diag = diagnostico_completo()
            st.session_state["_rec_diag"] = diag

        if "_rec_diag" in st.session_state:
            diag = st.session_state["_rec_diag"]

            # Status geral
            if diag["banco_ok"]:
                st.success(f"✅ Banco de dados íntegro — {diag['banco_msg']}")
            else:
                st.error(f"❌ Banco de dados corrompido — {diag['banco_msg']}")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Tamanho do Banco", f"{diag['banco_tamanho_kb']} KB")
            c2.metric("Backups Válidos", f"{diag['backups_validos']}/{diag['backups_total']}")
            c3.metric("Funcionários", diag["total_funcionarios"])
            c4.metric("Registros de Ponto", diag["total_registros"])

            if diag["ultimo_backup"]:
                ub = diag["ultimo_backup"]
                delta = (datetime.now() - ub).total_seconds() / 3600
                emoji_bk = "🟢" if delta < 24 else "🟡" if delta < 72 else "🔴"
                st.info(
                    f"{emoji_bk} Último backup válido: **{diag['ultimo_backup_nome']}** "
                    f"({delta:.0f}h atrás)"
                )

            if diag["tabelas"]:
                with st.expander(f"📋 Tabelas no banco ({len(diag['tabelas'])})", expanded=False):
                    st.markdown(", ".join(f"`{t}`" for t in sorted(diag["tabelas"])))

            st.caption(f"📂 Banco: `{diag['banco_path']}`")

    with tab_rest:
        st.markdown("### ⚡ Restauração Automática")
        st.info(
            "O sistema verifica a integridade do banco, encontra o backup válido "
            "mais recente e restaura automaticamente. O banco atual é preservado "
            "como `banco_corrompido_TIMESTAMP.db` para análise."
        )
        st.warning(
            "⚠️ Esta operação **sobrescreve o banco atual**. "
            "Certifique-se de que ninguém mais está usando o sistema."
        )
        confirmar = st.checkbox(
            "Entendo que o banco atual será substituído pelo último backup válido.",
            key="rec_conf_auto",
        )
        if st.button("🚑 Restaurar Automaticamente", type="primary",
                     width="stretch", key="rec_auto"):
            if not confirmar:
                st.warning("Marque a caixa de confirmação acima.")
            else:
                with st.spinner("Restaurando banco de dados..."):
                    ok, msg = restaurar_ultimo_valido()
                if ok:
                    st.success(msg)
                    st.cache_resource.clear()
                    st.balloons()
                    st.rerun()
                else:
                    st.error(msg)

    with tab_manual:
        st.markdown("### 🗃️ Restaurar Backup Específico")
        try:
            from config import Config
            bk_dir = Config.paths.BACKUP_DIR
        except Exception:
            st.error("Config indisponível.")
            return

        backups = listar_backups_validos(bk_dir)
        if not backups:
            st.warning("Nenhum backup válido encontrado.")
        else:
            opcoes = {
                f"{b.name} ({b.stat().st_size // 1024} KB — "
                f"{datetime.fromtimestamp(b.stat().st_mtime).strftime('%d/%m/%Y %H:%M')})": b
                for b in backups
            }
            escolha_label = st.selectbox("Selecione o backup:", list(opcoes.keys()),
                                         key="rec_bk_sel")
            backup_sel = opcoes[escolha_label]

            conf2 = st.checkbox(
                "Confirmo que quero restaurar este backup específico.",
                key="rec_conf_manual",
            )
            if st.button("🗃️ Restaurar Este Backup", type="primary",
                         width="stretch", key="rec_manual"):
                if not conf2:
                    st.warning("Marque a caixa de confirmação.")
                else:
                    with st.spinner("Restaurando..."):
                        ok, msg = restaurar_backup(backup_sel)
                    if ok:
                        st.success(msg)
                        st.cache_resource.clear()
                        st.rerun()
                    else:
                        st.error(msg)
