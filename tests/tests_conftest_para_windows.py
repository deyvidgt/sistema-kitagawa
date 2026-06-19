# -*- coding: utf-8 -*-
"""
tests/conftest.py  —  Conftest para Windows (testes em subpasta tests/)
========================================================================

INSTRUÇÃO DE USO:
    Copie (ou renomeie) este arquivo para:
        <projeto>\\tests\\conftest.py

    Mantenha o conftest.py original na raiz do projeto também.

Por que este arquivo é necessário no Windows?
    No Linux (container de CI), os arquivos de teste ficam na raiz do
    projeto junto com os módulos. No Windows, a organização típica coloca
    testes em tests/ — o que exige:
      1. Adicionar a raiz do projeto ao sys.path (para encontrar os módulos).
      2. Instalar o _FlatAliasFinder (para resolver "utils.X" → "X" flat).
      3. Registrar as fixtures de proteção do banco real com o pytest.

    Carregar o conftest.py raiz via importlib.util NÃO registra fixtures —
    por isso este arquivo replica toda a lógica de forma autossuficiente.
"""

import sys
import os
import types
import importlib
import importlib.abc
import importlib.machinery
import sqlite3 as _sqlite3

import pytest

# ── 1. Adiciona a raiz do projeto ao sys.path ────────────────────────────────
# A raiz é o diretório PAI da pasta tests/ onde este conftest está.
_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_TESTS_DIR)

for _p in (_PROJECT_ROOT, _TESTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Ajusta o diretório de trabalho para a raiz do projeto,
# para que open("funcionarios.py") e semelhantes funcionem corretamente.
os.chdir(_PROJECT_ROOT)


# ── 2. _FlatAliasFinder — mapeia utils.X e abas.X → módulo flat X ───────────

_ALIAS_PREFIXES = ("utils", "abas")


def _set_attr(prefix, name, mod):
    parent = sys.modules.get(prefix)
    if parent is not None:
        try:
            setattr(parent, name, mod)
        except Exception:
            pass


def _make_getattr(prefix):
    def __getattr__(name):
        full_name = f"{prefix}.{name}"
        real = sys.modules.get(full_name)
        if real is not None:
            return real
        real_flat = sys.modules.get(name)
        if real_flat is not None:
            sys.modules[full_name] = real_flat
            _set_attr(prefix, name, real_flat)
            return real_flat
        try:
            mod = importlib.import_module(full_name)
            _set_attr(prefix, name, mod)
            return mod
        except ImportError:
            raise AttributeError(
                f"module {prefix!r} has no attribute {name!r}"
            )
    return __getattr__


class _VirtualPkgLoader(importlib.abc.Loader):
    def __init__(self, name):
        self._name = name

    def create_module(self, spec):
        m = types.ModuleType(self._name)
        m.__path__ = [_PROJECT_ROOT]
        m.__package__ = self._name
        m.__getattr__ = _make_getattr(self._name)
        return m

    def exec_module(self, module):
        pass


class _CachedLoader(importlib.abc.Loader):
    def __init__(self, real_mod, real_name, prefix):
        self._real = real_mod
        self._real_name = real_name
        self._prefix = prefix

    def create_module(self, spec):
        sys.modules[spec.name] = self._real
        sys.modules[self._real_name] = self._real
        _set_attr(self._prefix, self._real_name, self._real)
        return self._real

    def exec_module(self, module):
        pass


class _SharedLoader(importlib.abc.Loader):
    def __init__(self, real_name, real_spec, prefix):
        self.real_name = real_name
        self.real_spec = real_spec
        self.prefix = prefix
        self._already_loaded = False

    def create_module(self, spec):
        if self.real_name in sys.modules:
            real_mod = sys.modules[self.real_name]
            sys.modules[spec.name] = real_mod
            _set_attr(self.prefix, self.real_name, real_mod)
            self._already_loaded = True
            return real_mod

        loader = self.real_spec.loader
        real_mod = (
            loader.create_module(self.real_spec)
            if hasattr(loader, "create_module")
            else None
        )
        if real_mod is None:
            real_mod = types.ModuleType(self.real_name)
        real_mod.__name__ = self.real_name
        real_mod.__spec__ = self.real_spec
        real_mod.__loader__ = loader
        real_mod.__package__ = self.real_name.rpartition(".")[0] or self.real_name
        if self.real_spec.origin:
            real_mod.__file__ = self.real_spec.origin
        sys.modules[self.real_name] = real_mod
        sys.modules[spec.name] = real_mod
        _set_attr(self.prefix, self.real_name, real_mod)
        return real_mod

    def exec_module(self, module):
        if self._already_loaded:
            return
        self.real_spec.loader.exec_module(module)
        _set_attr(self.prefix, self.real_name, module)


class _FlatAliasFinder(importlib.abc.MetaPathFinder):
    """Resolve 'utils.X' e 'abas.X' para o módulo flat 'X' no sys.path."""

    def find_spec(self, fullname, path, target=None):
        if fullname in _ALIAS_PREFIXES:
            return importlib.machinery.ModuleSpec(
                fullname, _VirtualPkgLoader(fullname), is_package=True
            )
        for prefix in _ALIAS_PREFIXES:
            if fullname.startswith(prefix + "."):
                submod = fullname[len(prefix) + 1:]
                if submod in sys.modules:
                    real = sys.modules[submod]
                    sys.modules[fullname] = real
                    _set_attr(prefix, submod, real)
                    return importlib.machinery.ModuleSpec(
                        fullname,
                        _CachedLoader(real, submod, prefix),
                    )
                for finder in sys.meta_path:
                    if finder is self:
                        continue
                    try:
                        spec = finder.find_spec(submod, None, None)
                    except Exception:
                        continue
                    if spec is not None:
                        return importlib.machinery.ModuleSpec(
                            fullname,
                            _SharedLoader(submod, spec, prefix),
                            origin=spec.origin,
                        )
                break
        return None


def _install_alias_finder():
    for f in sys.meta_path:
        if isinstance(f, _FlatAliasFinder):
            return
    sys.meta_path.insert(0, _FlatAliasFinder())


_install_alias_finder()


# ── 3. Proteção do banco real ─────────────────────────────────────────────────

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
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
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
