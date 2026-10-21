# -*- coding: utf-8 -*-
"""Insumos → 📦 Estoque: link da bula (modulos/insumos/bulas.py) — busca simulada, banco temporário."""
import time

import pandas as pd
import pytest


@pytest.fixture
def ins(monkeypatch, tmp_path):
    monkeypatch.setenv("KITAGAWA_SEM_BUSCA_WEB", "1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    from modulos.insumos import bulas, conexao
    from modulos.insumos import db
    monkeypatch.setattr(conexao, "DB_PATH", tmp_path / "insumos.db")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "insumos.db")
    monkeypatch.setattr(conexao, "url_postgres", lambda: None)
    if conexao.usa_postgres():
        pytest.fail("Segurança: o teste não está num banco temporário")
    db.iniciar()
    monkeypatch.setattr(bulas, "_ultima_falha", 0.0)
    return bulas, db


# resultados reais vistos na busca (2026-10-21), em outra ordem
_ENGEO = [
    {"href": "https://pt.scribd.com/document/890069177/Bula-ENGEO-PLENO-S", "title": "Bula do Inseticida Engéo"},
    {"href": "https://www.agrolink.com.br/agrolinkfito/produto/engeo-pleno-s_5993.html", "title": "Bula Engeo Pleno S"},
    {"href": "https://maisagro.syngenta.com.br/media/uploads/2024/08/BULA_ENGEO_PLENO_AGOSTO_2022.pdf", "title": "ENGEO"},
    {"href": "https://www.adapar.pr.gov.br/sites/adapar/arquivos_restritos/files/documento/2023-05/engeo.pdf", "title": "ENGEO®"},
    {"href": "https://www.syngenta.com.ar/sites/g/files/nimbus.pdf", "title": "NIMBUS - Syngenta"},
]


def test_ordem_das_fontes(ins):
    bulas, _ = ins
    p = {r["href"]: bulas.pontuar(r["href"], r["title"]) for r in _ENGEO}
    assert p[_ENGEO[0]["href"]] is None                       # scribd fora
    assert p[_ENGEO[4]["href"]] is None                       # site de outro país fora
    assert p[_ENGEO[3]["href"]] == 100                        # Adapar (oficial) primeiro
    assert p[_ENGEO[2]["href"]] == 80                         # PDF do fabricante
    assert p[_ENGEO[1]["href"]] == 60                         # Agrolink Fito
    assert bulas.pontuar("https://loja.com.br/produto/xpto") is None


class _DDGS:
    respostas: list = []
    erro: Exception | None = None
    termos: list = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def text(self, termo, **kw):
        _DDGS.termos.append(termo)
        if _DDGS.erro:
            raise _DDGS.erro
        return _DDGS.respostas.pop(0) if _DDGS.respostas else []


@pytest.fixture
def busca(ins, monkeypatch):
    bulas, db = ins
    monkeypatch.delenv("KITAGAWA_SEM_BUSCA_WEB")
    monkeypatch.setattr(bulas, "DDGS", _DDGS)
    _DDGS.respostas, _DDGS.erro, _DDGS.termos = [], None, []
    return bulas, db


def _produto(db, nome="ENGEO PLENO S", classe="Inseticida"):
    return db.salvar_produto({"nome": nome, "classe": classe})


def test_sugere_a_melhor_e_tenta_termo_mais_simples(busca):
    bulas, db = busca
    _DDGS.respostas = [[], list(_ENGEO)]          # 1ª busca vazia, 2ª com resultados
    pid = _produto(db)
    assert bulas.buscar_automatica({"id": pid, "nome": "ENGEO PLENO S", "classe": "Inseticida"}) is True
    assert _DDGS.termos == ["ENGEO PLENO S Inseticida bula", "ENGEO PLENO S bula"]
    p = db.produtos().set_index("id").loc[pid]
    assert p["bula_url"].endswith("2023-05/engeo.pdf") and p["bula_origem"] == bulas.SUGERIDA


def test_nada_achado_marca_e_nao_repete(busca):
    bulas, db = busca
    pid = _produto(db)
    assert bulas.buscar_automatica({"id": pid, "nome": "ENGEO PLENO S", "classe": "Inseticida"}) is False
    assert db.produtos().set_index("id").loc[pid, "bula_origem"] == bulas.NAO_ENCONTRADA
    n = len(_DDGS.termos)
    bulas.buscar_automatica({"id": pid, "nome": "ENGEO PLENO S", "classe": "Inseticida"})
    assert len(_DDGS.termos) == n                 # já tem registro: não busca de novo


def test_falha_da_busca_nao_marca_e_pausa(busca):
    bulas, db = busca
    _DDGS.erro = RuntimeError("202 Ratelimit")
    pid = _produto(db)
    assert bulas.buscar_automatica({"id": pid, "nome": "ENGEO PLENO S", "classe": "Inseticida"}) is False
    assert pd.isna(db.produtos().set_index("id").loc[pid, "bula_origem"])   # será tentado de novo
    _DDGS.erro = None
    _DDGS.respostas = [list(_ENGEO)]
    assert bulas.buscar_automatica({"id": pid, "nome": "ENGEO PLENO S", "classe": "Inseticida"}) is False
    assert len(_DDGS.termos) == 1                 # pausado: nem consultou


def test_confirmar_vai_para_a_auditoria(ins):
    bulas, db = ins
    pid = _produto(db)
    bulas.salvar(pid, "https://www.adapar.pr.gov.br/x.pdf", bulas.CONFIRMADA, registrar=True)
    p = db.produtos().set_index("id").loc[pid]
    assert p["bula_origem"] == bulas.CONFIRMADA
    aud = db.auditoria()
    assert aud["descricao"].str.contains("Bula do produto ENGEO PLENO S").any()


def test_segundo_plano_so_para_classes_com_bula(busca):
    bulas, db = busca
    _DDGS.respostas = [list(_ENGEO)]
    _produto(db, "ENGEO PLENO S", "Inseticida")
    _produto(db, "UREIA", "Fertilizante / Foliar")
    bulas.buscar_em_segundo_plano(db.produtos())
    for _ in range(50):
        if not bulas._em_busca:
            break
        time.sleep(0.1)
    df = db.produtos().set_index("nome")
    assert df.loc["ENGEO PLENO S", "bula_origem"] == bulas.SUGERIDA
    assert pd.isna(df.loc["UREIA", "bula_origem"])    # adubo: não buscou
    assert _DDGS.termos == ["ENGEO PLENO S Inseticida bula"]


def test_sem_internet_nos_testes(ins):
    bulas, _ = ins
    assert bulas.busca_permitida() is False and bulas.candidatas("ENGEO") == []
