# -*- coding: utf-8 -*-
"""
conftest.py (raiz) — Bootstrap da suíte de testes no layout FLAT.
==================================================================

Por que este arquivo precisa de conteúdo?
    O pytest.ini configura o layout FLAT (testpaths = ., test_*.py na raiz).
    Neste layout, ESTE é o único conftest que o pytest carrega antes da coleta.
    Estando VAZIO, dois problemas apareciam:

      1. ImportError em 93 arquivos de teste que usam "from utils.X import ...".
         A estrutura do projeto é flat (não há pastas utils/ ou abas/), então
         esses imports só resolvem com o _FlatAliasFinder instalado.

      2. SEM proteção do banco real — testes que escrevem por engano em
         ponto_funcionarios.db contaminariam dados de produção.

    No layout Windows (testes em tests/) isso vinha de tests/conftest.py,
    gerado a partir de tests_conftest_para_windows.py. Este conftest replica a
    mesma proteção para o layout flat, usando FONTE ÚNICA para o alias
    (hook_utils_alias.py — o mesmo importado por app.py, pelo launcher e
    registrado no KITAGAWA.spec).
"""
import os
import sqlite3 as _sqlite3
import sys

import pytest

# ── 1. sys.path + alias utils.X→X / abas.X→X ─────────────────────────────────
# Fonte única do _FlatAliasFinder: hook_utils_alias.py (auto-instala ao importar,
# de forma idempotente — não duplica o finder se já estiver instalado).
_RAIZ = os.path.dirname(os.path.abspath(__file__))
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

import hook_utils_alias  # noqa: E402,F401 — self-instala o _FlatAliasFinder


# ── 2. Proteção do banco real ────────────────────────────────────────────────
# Replicado de tests_conftest_para_windows.py (fonte canônica das fixtures).
def _db_path():
    try:
        from config import Config
        return str(Config.db.get_db_path())
    except Exception:
        return None


def _snapshot(db_path):
    snap = {}
    if not db_path or not os.path.exists(db_path):
        return snap
    try:
        conn = _sqlite3.connect(db_path, timeout=3)
        tables = [
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        ]
        for t in tables:
            snap[t] = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        conn.close()
    except Exception:
        pass
    return snap


def _restaurar(db_path, snap_antes):
    afetadas = []
    if not db_path or not os.path.exists(db_path):
        return afetadas
    try:
        conn = _sqlite3.connect(db_path, timeout=3)
        snap_depois = _snapshot(db_path)
        for tabela, count_antes in snap_antes.items():
            count_depois = snap_depois.get(tabela, count_antes)
            if count_depois > count_antes:
                try:
                    conn.execute(
                        f"""DELETE FROM "{tabela}" WHERE rowid IN (
                            SELECT rowid FROM "{tabela}"
                            ORDER BY rowid DESC
                            LIMIT ?
                        )""",
                        (count_depois - count_antes,),
                    )
                    afetadas.append(tabela)
                except _sqlite3.OperationalError:
                    pass
        conn.commit()
        conn.close()
    except Exception:
        pass
    return afetadas


@pytest.fixture(scope="session", autouse=True)
def _db_session_guard():
    """Snapshot do banco real no início; restaura ao final da sessão."""
    db = _db_path()
    snap_inicio = _snapshot(db)
    yield snap_inicio
    _restaurar(db, snap_inicio)


@pytest.fixture(autouse=True)
def _bloquear_audit_real(monkeypatch):
    """Redireciona get_connection nos módulos de auditoria para memória.

    audit.py e db_config.py importam get_connection no topo do módulo, então
    patches feitos em outros módulos não os alcançam. Força o import para
    garantir que o módulo esteja em sys.modules antes de patchear.
    """
    import contextlib
    import importlib as _il

    @contextlib.contextmanager
    def _mem_conn():
        conn = _sqlite3.connect(":memory:")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # Force-import para garantir presença em sys.modules, depois patcha
    for _fqname in ("utils.audit", "utils.db_config"):
        try:
            _mod = _il.import_module(_fqname)
            if hasattr(_mod, "get_connection"):
                monkeypatch.setattr(_mod, "get_connection", _mem_conn)
        except Exception:
            pass
    # Cobre variantes flat (alias sem prefixo)
    for _modname in ("audit", "db_config"):
        _mod = sys.modules.get(_modname)
        if _mod is not None and hasattr(_mod, "get_connection"):
            monkeypatch.setattr(_mod, "get_connection", _mem_conn)


@pytest.fixture(autouse=True)
def _db_test_guard(_db_session_guard):
    """
    Detecta escrita acidental no banco real e falha o teste com mensagem clara.
    Garante que o banco fique limpo para os testes seguintes.
    """
    db = _db_path()
    snap_antes = _snapshot(db)
    yield
    snap_depois = _snapshot(db)

    tabelas_afetadas = [
        t for t, n in snap_antes.items()
        if snap_depois.get(t, n) > n
    ]
    if tabelas_afetadas:
        _restaurar(db, snap_antes)
        pytest.fail(
            f"\n\n🚨  CONTAMINAÇÃO DO BANCO REAL detectada!\n"
            f"   Tabelas afetadas: {tabelas_afetadas}\n"
            f"   O teste escreveu em ponto_funcionarios.db em vez do banco em memória.\n"
            f"   Causa provável: patch de get_connection não alcançou o __globals__\n"
            f"   do módulo correto (identidade de objeto divergente).\n"
            f"   Verifique se a fixture usa 'import utils.X as _mod' e\n"
            f"   patch.object(_mod, 'get_connection', ...).\n",
            pytrace=False,
        )
