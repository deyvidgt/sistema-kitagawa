# -*- coding: utf-8 -*-
"""
utils/pwa.py
============
Inicialização PWA — copia manifest.json e ícones para o diretório
static do Streamlit e injeta <link rel="manifest"> no index.html.

Cópia/patch em disco 1× por processo; injeção na página em toda sessão.
Funciona em modo dev (venv) e frozen (PyInstaller --onedir).
"""
from __future__ import annotations

import logging
import os
import pathlib
import filecmp
import shutil
import sys

logger = logging.getLogger(__name__)

_pwa_inicializado = False
# False quando os arquivos não chegaram ao static/ do Streamlit (no Streamlit Cloud
# o site-packages é só leitura): aí os ícones vão embutidos no manifesto e não há
# service worker (ele precisaria estar na raiz do site).
_static_ok = True

# O static/ do Streamlit 1.65 já tem um manifest.json (manifesto do build): o nosso
# vai com outro nome para não sobrescrevê-lo nem ser confundido com ele.
_MANIFEST_DESTINO = "kitagawa-manifest.json"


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

        manifest_bytes = manifest_path.read_bytes()
        if not _static_ok:
            man = json.loads(manifest_bytes.decode("utf-8"))
            for icone in man.get("icons", []):
                icone["src"] = _icone_data_uri(icone.get("src", "")) or icone.get("src", "")
            manifest_bytes = json.dumps(man, ensure_ascii=False).encode("utf-8")
        manifest_b64 = base64.b64encode(manifest_bytes).decode()
        registrar_sw = "true" if _static_ok else "false"
        st.iframe(
            f"""<script>
(function(){{
  try {{
    if (window.parent && window.parent.document) {{
      var d = window.parent.document;
      var abs = function(u) {{ return new URL(u, d.baseURI).href; }};
      if (!d.querySelector('link[rel="manifest"][href*="kitagawa-manifest"]')) {{
        // remove o link para o manifest.json do próprio Streamlit (não é um manifesto de app)
        d.querySelectorAll('link[rel="manifest"]').forEach(function(l) {{ l.remove(); }});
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
      if ({registrar_sw} && 'serviceWorker' in navigator) {{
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


_cache_icones: dict[str, str] = {}


def _icone_data_uri(src: str) -> str:
    """Ícone de pwa/ como data URI PNG com paleta (≈5× menor), 1× por processo."""
    nome = pathlib.Path(src).name
    if nome in _cache_icones:
        return _cache_icones[nome]
    caminho = _app_root() / "pwa" / nome
    uri = ""
    if caminho.is_file():
        try:
            import io
            from PIL import Image
            img = Image.open(caminho).convert("RGBA").quantize(256, method=Image.Quantize.FASTOCTREE)
            buf = io.BytesIO()
            img.save(buf, "PNG", optimize=True)
            dados = buf.getvalue()
        except Exception:
            dados = caminho.read_bytes()
        import base64
        uri = "data:image/png;base64," + base64.b64encode(dados).decode()
    _cache_icones[nome] = uri
    return uri


def inicializar_pwa() -> None:
    """
    Garante que manifest, ícones e service worker estão no static do Streamlit
    e que index.html contém <link rel="manifest">.

    A parte em disco roda 1× por processo; a injeção na página (manifest em Blob
    URL + registro do service worker) roda em toda sessão — cada navegador precisa dela.
    """
    global _pwa_inicializado
    if not _pwa_inicializado:
        _pwa_inicializado = True
        _instalar_no_static()
    _injetar_manifest_web()


def _instalar_no_static() -> None:
    pwa_dir = _app_root() / "pwa"
    if not pwa_dir.is_dir():
        logger.warning("pwa: pasta pwa/ não encontrada em %s", _app_root())
        return

    global _static_ok
    st_static = _st_static()
    if not st_static:
        _static_ok = False
        logger.warning("pwa: pasta static do Streamlit não encontrada — sem service worker.")
        return
    if not os.access(st_static, os.W_OK):
        _static_ok = False
        logger.info("pwa: static do Streamlit é só leitura (nuvem) — ícones embutidos no "
                    "manifesto, sem service worker.")
        return

    # Copia quando o conteúdo difere (a data não serve: a reinstalação do Streamlit
    # deixa os arquivos dele mais novos que os nossos).
    for src in pwa_dir.iterdir():
        if not src.is_file():
            continue
        dest = st_static / (_MANIFEST_DESTINO if src.name == "manifest.json" else src.name)
        if dest.exists() and filecmp.cmp(src, dest, shallow=False):
            continue
        try:
            shutil.copyfile(src, dest)
            logger.info("pwa: copiado %s → %s", src.name, dest)
        except Exception as e:
            _static_ok = False
            logger.warning("pwa: não foi possível copiar %s para %s: %s", src.name, st_static, e)

    # ── Patcha index.html ─────────────────────────────────────────────────────
    index_html = st_static / "index.html"
    if index_html.exists():
        try:
            html = index_html.read_text(encoding="utf-8")
            original = html
            html = html.replace('<link rel="manifest" href="./manifest.json"/>', "")  # versão antiga
            for tag in (f'<link rel="manifest" href="./{_MANIFEST_DESTINO}"/>',
                        '<meta name="theme-color" content="#1e5099"/>',
                        '<link rel="apple-touch-icon" href="./icon-192.png"/>'):
                if tag not in html:
                    html = html.replace("<title>", f"{tag}<title>", 1)
            if html != original:
                index_html.write_text(html, encoding="utf-8")
                logger.info("pwa: index.html patchado com manifest + theme-color + apple-touch-icon")
        except Exception as e:
            logger.warning("pwa: não foi possível patchar %s: %s", index_html, e)
