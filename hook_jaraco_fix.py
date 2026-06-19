# hook_jaraco_fix.py — Runtime hook PyInstaller
# Corrige: setuptools/_vendor/jaraco/text/Lorem ipsum.txt não encontrado
# Executado ANTES de qualquer import pelo PyInstaller.
#
# Estratégia: faz monkey-patch em pathlib.Path.read_text para retornar
# string vazia quando o arquivo "Lorem ipsum.txt" não existe no bundle,
# em vez de lançar FileNotFoundError que trava todo o app.

import sys
import os

def _patch_jaraco_text():
    """Previne crash do jaraco.text quando Lorem ipsum.txt está ausente."""
    try:
        import pathlib
        _orig_read_text = pathlib.Path.read_text

        def _safe_read_text(self, *args, **kwargs):
            # Intercept only the missing Lorem ipsum.txt
            if 'Lorem ipsum' in str(self) and not self.exists():
                return (
                    "Lorem ipsum dolor sit amet, consectetur adipiscing elit. "
                    "Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua."
                )
            return _orig_read_text(self, *args, **kwargs)

        pathlib.Path.read_text = _safe_read_text
    except Exception:
        pass  # nunca deve impedir o boot

_patch_jaraco_text()
