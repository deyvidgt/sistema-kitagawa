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
    assert all(p in kw["Insumos Agrícolas"] for p in ("chuva", "colheita", "drone", "granel"))  # 🌾 Lavoura
