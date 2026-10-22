# -*- coding: utf-8 -*-
"""Busca rápida da barra lateral (app.py): acha todas as abas do menu, não só as da lista fixa.
Teste estático — rodar o app.py dispara a sincronização com a planilha real do ponto."""
import ast
from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")


def _abas_kw() -> dict:
    i = SRC.index("_ABAS_KW = {")
    j = SRC.index("\n        }\n", i)
    return ast.literal_eval(SRC[i + len("_ABAS_KW = "):j + len("\n        }")])


def test_busca_percorre_o_menu_inteiro():
    trecho = SRC[SRC.index("_ABAS_KW = {"):SRC.index("_res_abas.sort(")]
    assert "ABAS_MENU" in trecho and "for _aba in _todas_abas" in trecho


def test_palavras_chave_so_de_abas_que_existem():
    from utils.menu_config import ABAS_MENU
    menu = {n for n, _ in ABAS_MENU}
    rotas = SRC[SRC.index("_ROTAS = {"):]
    for aba in _abas_kw():
        assert aba in menu or f'"{aba}"' in rotas, aba


def test_modulos_de_estoque_tem_palavras_chave():
    kw = _abas_kw()
    assert "diesel" in kw["Abastecimento"] and "placa" in kw["Abastecimento"]
    assert "pneu" in kw["Estoque de Peças"] and "adubo" in kw["Insumos Agrícolas"]
    assert all(p in kw["Lavoura"] for p in ("chuva", "colheita", "drone", "granel"))


def _bloco(nome: str) -> dict:
    i = SRC.index(f"{nome} = {{")
    j = SRC.index("\n        }\n", i)
    return ast.literal_eval(SRC[i + len(f"{nome} = "):j + len("\n        }")])


def test_toda_aba_do_menu_tem_palavras_chave_e_icone():
    from utils.menu_config import ABAS_MENU
    kw, ico = _abas_kw(), _bloco("_ABA_ICO")
    assert [n for n, _ in ABAS_MENU if n not in kw] == []
    assert [n for n, _ in ABAS_MENU if n not in ico] == []


def test_busca_com_varias_palavras():
    trecho = SRC[SRC.index("_q = "):SRC.index("_res_abas.sort(")]
    assert "_tokens" in trecho and "all(any(_t in _w" in trecho
    kw = _abas_kw()
    assert "hora" in kw["Banco de Horas"] and "extras" in kw["Banco de Horas"]
    assert "vale" in kw["Benefícios VT/VA"] and "transporte" in kw["Benefícios VT/VA"]


def test_nome_do_funcionario_escapado_no_resultado():
    trecho = SRC[SRC.index("# ── Funcionários ──"):SRC.index("_bs_func_")]
    assert "_esc(_fn)" in trecho and "_esc(_sub)" in trecho
