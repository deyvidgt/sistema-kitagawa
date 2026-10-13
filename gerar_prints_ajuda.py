# -*- coding: utf-8 -*-
"""
gerar_prints_ajuda.py — tira o print de cada tela para a Central de Ajuda.

Só roda contra o MODO DEMONSTRAÇÃO (dados de exemplo — nenhum dado real vai para as imagens):
  1. abra a demonstração:   python modo_demo.py --sem-navegador
  2. em outro terminal:      python gerar_prints_ajuda.py
Grava docs/ajuda/img/<nome do .md>.jpg (a aba Ajuda mostra a imagem junto do texto).
Precisa do Playwright:  pip install playwright && python -m playwright install chromium
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import quote, quote_plus

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

URL_DEMO = "http://localhost:8502"  # porta do modo_demo.py — o sistema de verdade usa a 8501


def _alvos() -> dict[str, tuple[str, str | None]]:
    """{arquivo .md: (aba do menu, sub-aba ou None)} a partir dos mapas da própria Ajuda."""
    from abas.ajuda import _SECAO_HINT, _SECAO_PARA_ARQUIVO, SECAO_PARA_ABA
    alvos = {}
    for secao, arquivo in _SECAO_PARA_ARQUIVO.items():
        aba = SECAO_PARA_ABA.get(secao)
        if not aba or arquivo in alvos:
            continue
        dica = _SECAO_HINT.get(secao, "")
        m = re.search(r"→ aba (.+)$", dica) if dica.startswith(aba) else None  # sub-aba da própria tela
        alvos[arquivo] = (aba, m.group(1).split("→")[0].strip() if m else None)
    return alvos


def _esperar_tela(page) -> None:
    page.wait_for_timeout(1500)
    try:  # espera o Streamlit terminar de rodar o script
        page.wait_for_selector("[data-testid='stStatusWidget']", state="detached", timeout=60000)
    except Exception:
        pass
    page.wait_for_timeout(1500)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # console do Windows (cp1252) não imprime "←"
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--url", default=URL_DEMO)
    ap.add_argument("--so", nargs="*", help="só estes arquivos .md (ex.: Atestados.md)")
    args = ap.parse_args()
    if ":8501" in args.url:
        sys.exit("Recusado: a 8501 é o sistema de verdade. Use o modo demonstração (porta 8502).")

    from playwright.sync_api import sync_playwright

    destino = RAIZ / "docs" / "ajuda" / "img"
    destino.mkdir(parents=True, exist_ok=True)
    alvos = _alvos()
    if args.so:
        alvos = {k: v for k, v in alvos.items() if k in args.so}

    with sync_playwright() as p:
        nav = p.chromium.launch()
        page = nav.new_page(viewport={"width": 1440, "height": 1000}, locale="pt-BR")
        # tour de boas-vindas já "visto": senão o quadro dele cobre a tela em todos os prints
        page.add_init_script("try { localStorage.setItem('kit_tour_v1_concluido', '1'); } catch (e) {}")
        page.goto(args.url)
        page.get_by_label("Usuário").fill("admin")
        page.get_by_label("Senha").fill("demo123")
        page.get_by_role("button", name="🔑 Entrar").click()
        _esperar_tela(page)

        falhas = []
        for arquivo, (aba, sub) in sorted(alvos.items()):
            try:
                page.goto(f"{args.url}/?aba={quote(aba)}")
                _esperar_tela(page)
                # o Streamlit pode regravar a URL com "+" no lugar de "%20"
                if not any(f"aba={q}" in page.url for q in (quote(aba), quote_plus(aba))):  # fora do menu: volta ao Início
                    raise RuntimeError(f"a aba '{aba}' não abre pelo endereço (não está no menu) — print não gerado")
                if sub:
                    page.locator("[role='tab']", has_text=sub).first.click(force=True)  # abas que transbordam ficam "fora da tela"
                    _esperar_tela(page)
                # avisos flutuantes (toasts) cobririam a tela — fora do print
                page.add_style_tag(content="[data-testid='stToastContainer']{display:none !important}")
                page.screenshot(path=str(destino / f"{Path(arquivo).stem}.jpg"), type="jpeg", quality=70)
                erros = page.locator("[data-testid='stException'], [data-testid='stAlertContentError']").count()
                aviso = f"   ⚠️ {erros} erro(s) na tela — confira a imagem" if erros else ""
                print(f"ok   {arquivo}  ←  {aba}{' › ' + sub if sub else ''}{aviso}", flush=True)
            except Exception as e:
                falhas.append(arquivo)
                print(f"ERRO {arquivo}: {e}")
        nav.close()
    print(f"\n{len(alvos) - len(falhas)} print(s) em {destino}" + (f" — falharam: {falhas}" if falhas else ""))


if __name__ == "__main__":
    main()
