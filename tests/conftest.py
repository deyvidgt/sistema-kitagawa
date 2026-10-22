# -*- coding: utf-8 -*-
"""
tests/conftest.py
==================
Garante que os testes em tests/ funcionem exatamente como os da raiz.

Problemas resolvidos:
  1. sys.path não inclui a raiz → ModuleNotFoundError: No module named 'ajuda'
  2. CWD aponta para tests/ → open("arquivo.py") falha
  3. FlatAliasFinder ausente → utils.X / abas.X não resolvem
  4. sys.modules["utils"] é pacote real → atributos dinâmicos não funcionam
"""

import sys
import os
import types
import importlib
import importlib.abc
import importlib.machinery

# ── 1. Localizar a raiz do projeto (sempre um nível acima de tests/) ─────────
_TESTS_DIR    = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_TESTS_DIR)

# ── 2. Garantir raiz e subpacotes no sys.path (prioridade máxima) ────────────
# utils/ e abas/ são pacotes reais — adicionamos ao path para que imports flat
# (from calculos_trabalhistas import ...) funcionem nos testes.
for _p in (
    _PROJECT_ROOT,
    os.path.join(_PROJECT_ROOT, "utils"),
    os.path.join(_PROJECT_ROOT, "abas"),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── 3. Corrigir CWD para a raiz (open("arquivo.py") funciona) ─────────────────
os.chdir(_PROJECT_ROOT)

# ── 3b. Nunca usar serviços reais (Drive, Turso, Supabase) ──────────────────
# O Streamlit copia as chaves de nível superior do .streamlit/secrets.toml para
# os.environ; com as do Drive no secrets.toml local, storage_drive caía no Drive
# real mesmo nos testes que mockam st.secrets. Os testes rodam como no CI:
# sem secrets.toml e sem as variáveis de credencial.
for _var in ("GOOGLE_DRIVE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_SECRET", "GOOGLE_DRIVE_REFRESH_TOKEN",
             "GDRIVE_FOLDER_ID", "TURSO_DATABASE_URL", "TURSO_AUTH_TOKEN", "DATABASE_URL"):
    os.environ.pop(_var, None)
from streamlit import config as _st_config
_st_config.set_option("secrets.files", [])

# ── 4. Instalar FlatAliasFinder se ainda não estiver ativo ──────────────────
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
            raise AttributeError(f"module {prefix!r} has no attribute {name!r}")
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
        self._real = real_mod; self._real_name = real_name; self._prefix = prefix
    def create_module(self, spec):
        sys.modules[spec.name] = self._real
        sys.modules[self._real_name] = self._real
        _set_attr(self._prefix, self._real_name, self._real)
        return self._real
    def exec_module(self, module):
        pass

class _SharedLoader(importlib.abc.Loader):
    def __init__(self, real_name, real_spec, prefix):
        self.real_name = real_name; self.real_spec = real_spec
        self.prefix = prefix; self._done = False
    def create_module(self, spec):
        if self.real_name in sys.modules:
            rm = sys.modules[self.real_name]
            sys.modules[spec.name] = rm
            _set_attr(self.prefix, self.real_name, rm)
            self._done = True; return rm
        ld = self.real_spec.loader
        rm = ld.create_module(self.real_spec) if hasattr(ld, "create_module") else None
        if rm is None:
            rm = types.ModuleType(self.real_name)
        rm.__name__ = self.real_name; rm.__spec__ = self.real_spec; rm.__loader__ = ld
        rm.__package__ = self.real_name.rpartition(".")[0] or self.real_name
        if self.real_spec.origin:
            rm.__file__ = self.real_spec.origin
        sys.modules[self.real_name] = rm; sys.modules[spec.name] = rm
        return rm
    def exec_module(self, module):
        if self._done: return
        self.real_spec.loader.exec_module(module)
        _set_attr(self.prefix, self.real_name, module)

class _FlatAliasFinder(importlib.abc.MetaPathFinder):
    """Resolve utils.X e abas.X para o módulo flat X na raiz do projeto.

    Se o pacote real existir (diretório com __init__.py), não intercepta —
    deixa o Python encontrar normalmente.
    """
    def find_spec(self, fullname, path, target=None):
        if fullname in _ALIAS_PREFIXES:
            _real = os.path.join(_PROJECT_ROOT, fullname)
            if os.path.isdir(_real) and os.path.exists(
                os.path.join(_real, "__init__.py")
            ):
                return None  # pacote real existe — não criar virtual
            return importlib.machinery.ModuleSpec(
                fullname, _VirtualPkgLoader(fullname), is_package=True)
        for prefix in _ALIAS_PREFIXES:
            if fullname.startswith(prefix + "."):
                submod = fullname[len(prefix) + 1:]
                if submod in sys.modules:
                    real = sys.modules[submod]
                    return importlib.machinery.ModuleSpec(
                        fullname, _CachedLoader(real, submod, prefix))
                for finder in sys.meta_path:
                    if finder is self: continue
                    try:
                        spec = finder.find_spec(submod, None, None)
                    except Exception:
                        continue
                    if spec is not None:
                        return importlib.machinery.ModuleSpec(
                            fullname, _SharedLoader(submod, spec, prefix),
                            origin=spec.origin)
                break
        return None

def _install():
    # Evita instalar um finder do mesmo tipo duas vezes
    for f in sys.meta_path:
        if type(f).__name__ == "_FlatAliasFinder":
            return
    sys.meta_path.insert(0, _FlatAliasFinder())

_install()

# O ui_estilo guarda o `st` do primeiro import. Testes que trocam sys.modules["streamlit"]
# por um MagicMock e importam uma tela que puxa o ui_estilo pela 1ª vez deixavam o CSS
# de todos os testes seguintes do mesmo processo indo para o mock (falha conforme a ordem).
import utils.ui_estilo  # noqa: E402,F401
