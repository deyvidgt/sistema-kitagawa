"""Tela 📑 Tabelas Legais: lê e grava no formato do tabelas_legais.json.

A tela lia "de"/"ate" (o arquivo guarda "teto") e mostrava a alíquota em fração
como se fosse %: aparecia "0,00 até 0,00 — 0,1%" e o Salvar gravava faixas sem
"teto", fazendo os cálculos caírem em silêncio na tabela embutida.
"""
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent


def _tela(raiz: str) -> None:
    import json as _json
    import sys
    from pathlib import Path as _P

    import streamlit as st
    for p in (raiz, str(_P(raiz) / "utils")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import tabelas_legais_ui as t

    t._ler_tabelas = lambda: _json.loads((_P(raiz) / "tabelas_legais.json").read_text(encoding="utf-8"))
    t._salvar_tabelas = lambda d: st.session_state.__setitem__("_salvo", d) or True
    t.aba_tabelas_legais()


def _abrir() -> AppTest:
    at = AppTest.from_function(_tela, args=(str(RAIZ),), default_timeout=60)
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _num(at, key):
    return next(w for w in at.number_input if w.key == key)


def test_mostra_faixas_do_arquivo_em_percentual():
    at = _abrir()
    original = json.loads((RAIZ / "tabelas_legais.json").read_text(encoding="utf-8"))
    f0 = original["inss"]["faixas"][0]
    assert _num(at, "tl_f_ate_0").value == f0["teto"]
    assert abs(_num(at, "tl_f_al_0").value - f0["aliquota"] * 100) < 1e-9   # 7,5 — não 0,075
    assert _num(at, "tl_teto").value == original["inss"]["teto_contribuicao"]
    assert _num(at, "tl_sal_geral").value == original["outros"]["salario_minimo"]


def test_salvar_sem_mexer_mantem_a_tabela():
    at = _abrir()
    next(b for b in at.button if b.key == "tl_salvar").click().run()
    salvo = at.session_state["_salvo"]
    original = json.loads((RAIZ / "tabelas_legais.json").read_text(encoding="utf-8"))
    for tabela in ("inss", "irrf"):
        for novo, velho in zip(salvo[tabela]["faixas"], original[tabela]["faixas"]):
            assert novo["teto"] == velho["teto"]
            assert abs(novo["aliquota"] - velho["aliquota"]) < 1e-9
            assert novo.get("deducao") == velho.get("deducao")
    assert salvo["inss"]["teto_contribuicao"] == original["inss"]["teto_contribuicao"]
    assert salvo["irrf"]["deducao_por_dependente"] == original["irrf"]["deducao_por_dependente"]
    assert salvo["outros"]["salario_minimo"] == original["outros"]["salario_minimo"]


def test_salvo_e_lido_pelos_calculos():
    """O que a tela grava tem que servir para faixas_inss_vigentes / faixas_irrf_vigentes."""
    at = _abrir()
    _num(at, "tl_f_al_0").set_value(8.0).run()
    next(b for b in at.button if b.key == "tl_salvar").click().run()
    salvo = at.session_state["_salvo"]
    inss = [(f["teto"], f["aliquota"]) for f in salvo["inss"]["faixas"]]
    irrf = [(f.get("teto", f.get("limite")), f["aliquota"], f["deducao"]) for f in salvo["irrf"]["faixas"]]
    assert inss[0] == (1621.0, 0.08)
    original = json.loads((RAIZ / "tabelas_legais.json").read_text(encoding="utf-8"))
    assert len(irrf) == len(original["irrf"]["faixas"]) and irrf[0][1] == 0.0
