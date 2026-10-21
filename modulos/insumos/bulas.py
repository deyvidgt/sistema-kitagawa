"""Link da bula de cada produto: buscado na internet (sugestão) ou confirmado/colado por alguém.

- Busca automática em segundo plano quando a tela de Estoque abre, só para as classes que têm bula
  (defensivos, biológicos, adjuvantes, reguladores) e produtos sem classe.
- Resultados ordenados pela fonte: PDF da Adapar (registro oficial do Paraná) > AGROFIT (MAPA) >
  PDF do fabricante > outro PDF de bula > Agrolink Fito > páginas com "bula" no título. Fora: Scribd,
  lojas, redes sociais e sites de outros países.
- Produto sem bula encontrada fica marcado ('nao_encontrada') para a busca automática não repetir.
  Se a BUSCA falha (rede, limite do site), nada é marcado: a busca automática pausa e tenta depois.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from urllib.parse import urlparse

from . import db

try:
    from ddgs import DDGS
except ImportError:  # nome antigo da biblioteca
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None

logger = logging.getLogger(__name__)

SUGERIDA, CONFIRMADA, NAO_ENCONTRADA = "internet", "confirmada", "nao_encontrada"
CLASSES_COM_BULA = {"Herbicida", "Inseticida", "Fungicida", "Acaricida", "Nematicida", "Biológico",
                    "Adjuvante", "Regulador / Hormônio", "Atendimento Especial"}
PAUSA_APOS_FALHA_S = 600

_FABRICANTES = ("syngenta", "bayer", "basf", "corteva", "fmc", "adama", "upl", "nufarm", "sumitomo",
                "ihara", "albaugh", "rotam", "ourofino", "helmagro", "tradecorp", "koppert", "vittia",
                "biotrop", "stoller", "agrivalle", "sipcam", "nortox", "cropchem", "tecnomyl")
_FORA = ("scribd.", "mercadolivre.", "amazon.", "shopee.", "magazineluiza.", "youtube.", "facebook.",
         "instagram.", "linkedin.", "tiktok.", "olx.")
_PAISES_FORA = (".ar", ".cl", ".py", ".uy", ".bo", ".pe", ".co", ".mx", ".es", ".pt")

_em_busca: set[int] = set()
_trava = threading.Lock()
_ultima_falha = 0.0


def busca_permitida() -> bool:
    """Modo demonstração e testes nunca acessam a internet."""
    if os.environ.get("KITAGAWA_DEMO") == "1" or os.environ.get("KITAGAWA_SEM_BUSCA_WEB") == "1":
        return False
    return DDGS is not None


def tem_bula(classe) -> bool:
    return not classe or classe in CLASSES_COM_BULA


def pontuar(url: str, titulo: str = "") -> int | None:
    """Quanto o resultado parece ser a bula certa (maior = melhor); None = descartar."""
    u = (url or "").lower()
    host = urlparse(u).netloc
    if not host or any(f in host for f in _FORA) or host.endswith(_PAISES_FORA):
        return None
    t = (titulo or "").lower()
    pdf = u.split("?")[0].endswith(".pdf") or "pdf" in u.rsplit("/", 1)[-1]
    fala_bula = "bula" in u or "rotulo" in u or "bula" in t or "rótulo" in t
    if "adapar.pr.gov.br" in host and pdf:
        return 100
    if "agrofit" in u and "agricultura.gov.br" in host:
        return 90
    if pdf and any(f in host for f in _FABRICANTES):
        return 80 if fala_bula else 75
    if pdf and fala_bula:
        return 70
    if "agrolink.com.br" in host and "agrolinkfito" in u:
        return 60
    if fala_bula:
        return 30
    return None


def candidatas(nome: str, classe: str | None = None, quantidade: int = 6) -> list[dict]:
    """[{url, titulo, pontos}] da melhor para a pior. Vazia se nada servir. Erro de busca → _ultima_falha."""
    global _ultima_falha
    if not busca_permitida() or not (nome or "").strip():
        return []
    termos = [f"{nome} {classe} bula" if classe else f"{nome} bula", f"{nome} bula", f"bula {nome} pdf"]
    vistos, achados = set(), []
    for termo in dict.fromkeys(termos):
        try:
            with DDGS() as d:
                resultados = list(d.text(termo, region="br-pt", max_results=10))
        except Exception as e:
            if "no results" not in str(e).lower():  # "No results found." é só busca vazia
                _ultima_falha = time.time()
                logger.warning("bulas: busca de '%s' falhou: %s", termo, e)
                return []
            resultados = []
        for r in resultados:
            url = r.get("href") or ""
            pontos = pontuar(url, r.get("title", ""))
            if pontos is not None and url not in vistos:
                vistos.add(url)
                achados.append({"url": url, "titulo": r.get("title", ""), "pontos": pontos})
        if any(a["pontos"] >= 60 for a in achados):
            break
    return sorted(achados, key=lambda a: -a["pontos"])[:quantidade]


def salvar(produto_id: int, url: str | None, origem: str, registrar: bool = False) -> None:
    """Grava o link. registrar=True (ação de alguém na tela) entra na auditoria."""
    with db.transacao() as con:
        antes = con.execute("SELECT nome, bula_url, bula_origem FROM produtos WHERE id = ?",
                            (produto_id,)).fetchone()
        if not antes:
            return
        con.execute("UPDATE produtos SET bula_url = ?, bula_origem = ? WHERE id = ?", (url, origem, produto_id))
        if registrar:
            db.auditar(con, "ALTERAR", "produto", produto_id, f"Bula do produto {antes[0]}",
                       {"bula_url": antes[1], "bula_origem": antes[2]}, {"bula_url": url, "bula_origem": origem})


def buscar_automatica(produto: dict) -> bool:
    """Busca e grava a sugestão de um produto ainda sem bula. True se achou."""
    pid = int(produto["id"])
    if not busca_permitida() or time.time() < _ultima_falha + PAUSA_APOS_FALHA_S:
        return False
    if db.escalar("SELECT bula_origem FROM produtos WHERE id = ?", (pid,)):
        return False  # alguém já gravou
    inicio = time.time()
    achados = candidatas(produto.get("nome", ""), produto.get("classe"))
    if achados:
        salvar(pid, achados[0]["url"], SUGERIDA)
        return True
    if _ultima_falha < inicio:  # a busca funcionou e não achou nada
        salvar(pid, None, NAO_ENCONTRADA)
    return False


def buscar_em_segundo_plano(produtos) -> None:
    """Produtos ativos, com classe que tem bula e ainda sem registro: busca sem travar a tela."""
    if not busca_permitida() or produtos is None or produtos.empty:
        return
    faltam = produtos[(produtos["ativo"] == 1) & produtos["bula_origem"].isna()
                      & produtos["classe"].map(tem_bula)] if "bula_origem" in produtos else produtos.iloc[0:0]
    with _trava:
        fila = [p for p in faltam[["id", "nome", "classe"]].to_dict("records") if int(p["id"]) not in _em_busca]
        _em_busca.update(int(p["id"]) for p in fila)
    if not fila:
        return

    def _rodar():
        for i, p in enumerate(fila):
            try:
                if i:
                    time.sleep(1.5)  # não estourar o limite de buscas
                buscar_automatica(p)
            except Exception as e:
                logger.warning("bulas: falha em %s: %s", p.get("nome"), e)
            finally:
                with _trava:
                    _em_busca.discard(int(p["id"]))

    threading.Thread(target=_rodar, name="bulas_insumos", daemon=True).start()
