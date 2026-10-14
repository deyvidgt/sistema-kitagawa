# -*- coding: utf-8 -*-
"""
utils/pwa.py
============
Inicialização PWA — copia manifest.json e ícones para o diretório
static do Streamlit e injeta <link rel="manifest"> no index.html.

Executado uma única vez por sessão de processo via flag de módulo.
Funciona em modo dev (venv) e frozen (PyInstaller --onedir).
"""
from __future__ import annotations

import logging
import os
import pathlib
import shutil
import sys

logger = logging.getLogger(__name__)

_pwa_inicializado = False


def _st_static() -> pathlib.Path | None:
    """Retorna o diretório static do Streamlit instalado."""
    try:
        import streamlit as _st
        p = pathlib.Path(_st.__file__).parent / "static"
        return p if p.is_dir() else None
    except Exception:
        return None


def _app_root() -> pathlib.Path:
    """Raiz do projeto — funciona em dev e PyInstaller."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return pathlib.Path(meipass)
        return pathlib.Path(sys.executable).parent
    return pathlib.Path(__file__).parent.parent


def _injetar_manifest_web() -> None:
    """Injeta manifest PWA via Blob URL no ambiente web (sem escrita em disco).

    Cria um Blob URL do manifest.json e anexa <link rel="manifest"> no
    document.head da página pai via st.iframe (mesma origem). Um manifest em blob:
    não resolve caminhos relativos, então ícones e start_url viram endereços absolutos.
    No-op silencioso se manifest.json não existir ou fora do contexto Streamlit.
    """
    try:
        import base64
        import json
        import streamlit as st

        manifest_path = _app_root() / "pwa" / "manifest.json"
        if not manifest_path.exists():
            return

        manifest_b64 = base64.b64encode(manifest_path.read_bytes()).decode()
        st.iframe(
            f"""<script>
(function(){{
  try {{
    if (window.parent && window.parent.document) {{
      var d = window.parent.document;
      var abs = function(u) {{ return new URL(u, d.baseURI).href; }};
      if (!d.querySelector('link[rel="manifest"]')) {{
        // atob devolve bytes: decodifica o UTF-8 (acentos do nome) antes do JSON
        var man = JSON.parse(decodeURIComponent(escape(atob('{manifest_b64}'))));
        (man.icons || []).forEach(function(i) {{ i.src = abs(i.src); }});
        man.start_url = abs(man.start_url || './');
        man.scope = abs(man.scope || './');
        var blob = new Blob([JSON.stringify(man)], {{type:'application/manifest+json'}});
        var url  = URL.createObjectURL(blob);
        var link = d.createElement('link');
        link.rel  = 'manifest';
        link.href = url;
        d.head.appendChild(link);
        var meta = d.createElement('meta');
        meta.name = 'theme-color';
        meta.content = '#1e5099';
        d.head.appendChild(meta);
      }}
      if ('serviceWorker' in navigator) {{
        // O Streamlit serve a pasta static/ dele na raiz: o sw.js copiado fica em ./sw.js
        navigator.serviceWorker.register(abs('./sw.js'), {{scope: abs('./')}}).catch(function(){{}});
      }}
    }}
  }} catch(e) {{ /* cross-origin ou sem contexto — ignorado */ }}
}})();
</script>""",
            height=1, alt="kit-script",
        )
    except Exception:
        pass


def inicializar_pwa() -> None:
    """
    Garante que manifest.json e ícones estão no static do Streamlit
    e que index.html contém <link rel="manifest">.

    Sempre tenta copiar para static/ (funciona em dev e EXE).
    Em ambientes read-only (cloud), injeta via Blob URL como fallback.
    Idempotente — opera apenas se os arquivos mudaram ou estiverem ausentes.
    """
    global _pwa_inicializado
    if _pwa_inicializado:
        return
    _pwa_inicializado = True

    pwa_dir = _app_root() / "pwa"
    if not pwa_dir.is_dir():
        logger.warning("pwa: pasta pwa/ não encontrada em %s", _app_root())
        _injetar_manifest_web()
        return

    st_static = _st_static()

    # ── Tenta copiar arquivos PWA para static/ (dev, EXE, qualquer modo) ─────
    if st_static:
        for src in pwa_dir.iterdir():
            if not src.is_file():
                continue
            dest = st_static / src.name
            if not dest.exists() or src.stat().st_mtime > dest.stat().st_mtime:
                try:
                    shutil.copy2(src, dest)
                    logger.info("pwa: copiado %s → %s", src.name, dest)
                except Exception as e:
                    logger.debug("pwa: não foi possível copiar %s: %s", src.name, e)

        # ── Patcha index.html ─────────────────────────────────────────────────
        index_html = st_static / "index.html"
        if index_html.exists():
            try:
                html = index_html.read_text(encoding="utf-8")
                manifest_tag = '<link rel="manifest" href="./manifest.json"/>'
                theme_tag    = '<meta name="theme-color" content="#1e5099"/>'
                apple_tag    = '<link rel="apple-touch-icon" href="./icon-192.png"/>'
                changed = False
                for tag in (manifest_tag, theme_tag, apple_tag):
                    if tag not in html:
                        html = html.replace("<title>", f"{tag}<title>", 1)
                        changed = True
                if changed:
                    index_html.write_text(html, encoding="utf-8")
                    logger.info("pwa: index.html patchado com manifest + theme-color + apple-touch-icon")
            except Exception as e:
                logger.debug("pwa: erro ao patchar index.html: %s", e)

    # ── Fallback Blob URL — funciona quando static é read-only (cloud) ────────
    _injetar_manifest_web()
