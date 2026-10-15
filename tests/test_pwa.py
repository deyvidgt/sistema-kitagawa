# -*- coding: utf-8 -*-
"""
test_pwa.py — cópia dos arquivos do app instalável para o static/ do Streamlit.

O static/ do Streamlit 1.65 tem um manifest.json PRÓPRIO (manifesto do build);
o nosso vai com outro nome para não colidir com ele.
"""
import os
import time

import pytest


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    import utils.pwa as pwa
    raiz = tmp_path / "app"
    (raiz / "pwa").mkdir(parents=True)
    (raiz / "pwa" / "manifest.json").write_text('{"name": "Kitagawa"}', encoding="utf-8")
    (raiz / "pwa" / "sw.js").write_text("// sw v2", encoding="utf-8")
    (raiz / "pwa" / "icon-192.png").write_bytes(b"png")
    static = tmp_path / "static"
    static.mkdir()
    (static / "manifest.json").write_text('{"vite": "build"}', encoding="utf-8")
    (static / "index.html").write_text("<html><head><title>x</title></head></html>", encoding="utf-8")
    monkeypatch.setattr(pwa, "_app_root", lambda: raiz)
    monkeypatch.setattr(pwa, "_st_static", lambda: static)
    monkeypatch.setattr(pwa, "_pwa_inicializado", False)
    monkeypatch.setattr(pwa, "_injetar_manifest_web", lambda: None)
    return pwa, raiz, static


def test_nao_sobrescreve_manifest_do_streamlit(ambiente):
    pwa, _raiz, static = ambiente
    pwa.inicializar_pwa()
    assert (static / "manifest.json").read_text(encoding="utf-8") == '{"vite": "build"}'
    assert (static / "kitagawa-manifest.json").read_text(encoding="utf-8") == '{"name": "Kitagawa"}'


def test_index_aponta_para_o_manifest_do_kitagawa(ambiente):
    pwa, _raiz, static = ambiente
    (static / "index.html").write_text(
        '<html><head><link rel="manifest" href="./manifest.json"/><title>x</title></head></html>',
        encoding="utf-8",
    )
    pwa.inicializar_pwa()
    html = (static / "index.html").read_text(encoding="utf-8")
    assert 'href="./kitagawa-manifest.json"' in html
    assert 'href="./manifest.json"' not in html


def test_copia_quando_conteudo_difere_mesmo_com_destino_mais_novo(ambiente):
    pwa, raiz, static = ambiente
    (static / "sw.js").write_text("// sw v1", encoding="utf-8")
    futuro = time.time() + 3600
    os.utime(static / "sw.js", (futuro, futuro))
    pwa.inicializar_pwa()
    assert (static / "sw.js").read_text(encoding="utf-8") == "// sw v2"


def test_falha_de_copia_aparece_no_log(ambiente, monkeypatch, caplog):
    pwa, _raiz, _static = ambiente

    def _negado(*a, **kw):
        raise PermissionError("somente leitura")
    monkeypatch.setattr(pwa.shutil, "copyfile", _negado)
    with caplog.at_level("WARNING"):
        pwa.inicializar_pwa()
    assert any("somente leitura" in r.getMessage() for r in caplog.records)


def test_injecao_web_roda_em_toda_sessao(ambiente, monkeypatch):
    pwa, _raiz, _static = ambiente
    chamadas = []
    monkeypatch.setattr(pwa, "_injetar_manifest_web", lambda: chamadas.append(1))
    pwa.inicializar_pwa()
    pwa.inicializar_pwa()  # 2ª sessão no mesmo processo
    assert len(chamadas) == 2



def test_static_so_leitura_um_aviso_sem_copiar(ambiente, monkeypatch, caplog):
    """Streamlit Cloud: site-packages só leitura → uma linha de log, não 6 avisos."""
    pwa, _raiz, static = ambiente
    monkeypatch.setattr(pwa.os, "access", lambda p, modo: False)
    monkeypatch.setattr(pwa, "_static_ok", True)
    with caplog.at_level("INFO"):
        pwa._instalar_no_static()
    assert not [r for r in caplog.records if r.levelname == "WARNING"]
    assert not (static / "sw.js").exists()
    assert pwa._static_ok is False


def test_manifesto_na_nuvem_leva_icones_embutidos_e_sem_service_worker(tmp_path, monkeypatch):
    """Sem os arquivos no servidor, /icon-192.png daria 404: o ícone vai como data URI."""
    import base64
    import json
    import re
    import sys
    from PIL import Image
    import utils.pwa as pwa
    (tmp_path / "pwa").mkdir()
    Image.new("RGB", (192, 192), "#1e5099").save(tmp_path / "pwa" / "icon-192.png")
    (tmp_path / "pwa" / "manifest.json").write_text(json.dumps(
        {"name": "Kitagawa", "icons": [{"src": "./icon-192.png", "sizes": "192x192"}]}), encoding="utf-8")
    monkeypatch.setattr(pwa, "_app_root", lambda: tmp_path)
    monkeypatch.setattr(pwa, "_static_ok", False)
    monkeypatch.setattr(pwa, "_cache_icones", {})
    capturado = []
    monkeypatch.setattr(sys.modules["streamlit"], "iframe",
                        lambda html, **kw: capturado.append(html), raising=False)
    pwa._injetar_manifest_web()
    assert capturado, "o script do manifesto não foi injetado"
    b64 = re.search(r"atob\('([^']+)'\)", capturado[0]).group(1)
    man = json.loads(base64.b64decode(b64).decode("utf-8"))
    assert man["icons"][0]["src"].startswith("data:image/png;base64,")
    assert "if (false && 'serviceWorker'" in capturado[0]
