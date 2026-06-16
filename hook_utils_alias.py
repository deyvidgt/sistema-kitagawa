# hook_utils_alias.py — Runtime hook PyInstaller
# Instala o mesmo MetaPathFinder do conftest.py que faz:
#   utils.X  →  X   (módulo flat no bundle)
#   abas.X   →  X   (idem)
#
# SEM isso, qualquer "from utils.db import get_connection" no app.py
# falha com ModuleNotFoundError: No module named 'utils'
# porque no bundle _MEIPASS não existe pasta utils/ — tudo é flat.

import os
import sys
import types
import importlib
import importlib.abc
import importlib.machinery

_ALIAS_PREFIXES = ("utils", "abas")


def _ha_pacote_utils_real() -> bool:
    """True se existe a estrutura de PASTAS real (utils/auth.py) alcançável.

    Nesse caso o "from utils.auth import ..." é NATIVO e o alias flat NÃO deve
    ser instalado — instalá-lo sequestraria o pacote utils real e causaria
    ModuleNotFoundError: No module named 'utils.auth'.

    No bundle PyInstaller tudo é flat (não há pasta utils/), então retorna False
    e o alias é instalado normalmente.
    """
    candidatos = [os.getcwd()]
    candidatos += [p for p in sys.path if p]
    for c in candidatos:
        try:
            if os.path.isfile(os.path.join(c, "utils", "auth.py")):
                return True
        except Exception:
            pass
    return False


class _FlatAliasFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname in _ALIAS_PREFIXES:
            return importlib.machinery.ModuleSpec(
                fullname, _VirtualPkgLoader(fullname), is_package=True
            )
        for prefix in _ALIAS_PREFIXES:
            if fullname.startswith(prefix + "."):
                submod = fullname[len(prefix) + 1:]
                if submod in sys.modules:
                    return importlib.machinery.ModuleSpec(
                        fullname, _CachedLoader(sys.modules[submod], submod, prefix)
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


class _VirtualPkgLoader(importlib.abc.Loader):
    def __init__(self, name):
        self._name = name
    def create_module(self, spec):
        m = types.ModuleType(self._name)
        m.__path__ = ["."]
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
    def create_module(self, spec):
        loader = self.real_spec.loader
        real_mod = loader.create_module(self.real_spec) if hasattr(loader, "create_module") else None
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
        self.real_spec.loader.exec_module(module)
        _set_attr(self.prefix, self.real_name, module)


def _set_attr(prefix, name, mod):
    parent = sys.modules.get(prefix)
    if parent is not None:
        try:
            setattr(parent, name, mod)
        except Exception:
            pass


def _make_getattr(prefix):
    def __getattr__(name):
        real = sys.modules.get(name)
        if real is not None:
            _set_attr(prefix, name, real)
            return real
        try:
            mod = importlib.import_module(name)
            _set_attr(prefix, name, mod)
            return mod
        except ImportError:
            raise AttributeError(f"module {prefix!r} has no attribute {name!r}")
    return __getattr__


def _install():
    # Estrutura de origem com pastas reais (utils/auth.py)? → import nativo,
    # NÃO instala o alias flat (ele só atrapalharia, sequestrando o utils real).
    if _ha_pacote_utils_real():
        try:
            import logging
            logging.getLogger("hook_utils_alias").info(
                "FlatAliasFinder NÃO instalado: pasta utils/ real detectada "
                "(import nativo). frozen=%s",
                getattr(sys, "frozen", False),
            )
        except Exception:
            pass
        return
    for f in sys.meta_path:
        if isinstance(f, _FlatAliasFinder):
            return
    sys.meta_path.insert(0, _FlatAliasFinder())
    # Log de diagnóstico para confirmar que o hook rodou
    try:
        import logging
        logging.getLogger("hook_utils_alias").info(
            "FlatAliasFinder instalado | frozen=%s | _MEIPASS=%s",
            getattr(sys, "frozen", False),
            getattr(sys, "_MEIPASS", "N/A"),
        )
    except Exception:
        pass


_install()
