# -*- coding: utf-8 -*-
"""Testes para utils/pesquisa_clima.py — pesquisa de clima e NPS."""
import sys
import pytest
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    monkeypatch.setitem(sys.modules, "streamlit", st)
    du = MagicMock()
    monkeypatch.setitem(sys.modules, "utils.download_utils", du)
    monkeypatch.setitem(sys.modules, "download_utils", du)


def _importar():
    try:
        from utils.pesquisa_clima import (
            calcular_nps, criar_pesquisa, adicionar_questao,
            ativar_pesquisa, encerrar_pesquisa, listar_pesquisas,
            listar_questoes, salvar_resposta, ja_respondeu, carregar_respostas,
        )
    except ImportError:
        from pesquisa_clima import (
            calcular_nps, criar_pesquisa, adicionar_questao,
            ativar_pesquisa, encerrar_pesquisa, listar_pesquisas,
            listar_questoes, salvar_resposta, ja_respondeu, carregar_respostas,
        )
    return (calcular_nps, criar_pesquisa, adicionar_questao,
            ativar_pesquisa, encerrar_pesquisa, listar_pesquisas,
            listar_questoes, salvar_resposta, ja_respondeu, carregar_respostas)


# ══════════════════════════════════════════════════════════════════════════════
class TestCalcularNps:
    def _nps(self):
        return _importar()[0]

    def test_lista_vazia_retorna_zeros(self):
        r = self._nps()([])
        assert r["nps"] == 0
        assert r["total"] == 0

    def test_todos_promotores(self):
        r = self._nps()([10, 10, 9, 9])
        assert r["nps"] == 100
        assert r["promotores"] == 4
        assert r["detratores"] == 0

    def test_todos_detratores(self):
        r = self._nps()([0, 1, 2, 3, 6])
        assert r["nps"] == -100
        assert r["detratores"] == 5

    def test_neutros_nota_7_8(self):
        r = self._nps()([7, 8])
        assert r["neutros"] == 2
        assert r["promotores"] == 0
        assert r["detratores"] == 0

    def test_nps_formula_correta(self):
        # 2 promotores (9,10), 1 neutro (8), 1 detrator (5) → (2/4 - 1/4)*100 = 25
        r = self._nps()([9, 10, 8, 5])
        assert r["nps"] == 25

    def test_total_correto(self):
        notas = [9, 10, 7, 3, 5, 8]
        r = self._nps()(notas)
        assert r["total"] == 6
        assert r["promotores"] + r["neutros"] + r["detratores"] == 6

    def test_retorna_dict_com_chaves(self):
        r = self._nps()([9, 7, 3])
        assert all(k in r for k in ["nps", "promotores", "neutros", "detratores", "total"])


# ══════════════════════════════════════════════════════════════════════════════
class TestFluxoCompleto:
    """Testa criar → questão → ativar → responder → consultar usando banco em memória."""

    @pytest.fixture(autouse=True)
    def _banco_mem(self, monkeypatch):
        import sqlite3
        conn = sqlite3.connect(":memory:")
        conn.execute("""
            CREATE TABLE pesquisa_clima (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT, descricao TEXT, tipo TEXT,
                data_inicio TEXT, data_fim TEXT, status TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE pesquisa_questoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pesquisa_id INTEGER, texto TEXT, tipo TEXT,
                opcoes_json TEXT, obrigatoria INTEGER, ordem INTEGER
            )
        """)
        conn.execute("""
            CREATE TABLE pesquisa_respostas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pesquisa_id INTEGER, questao_id INTEGER,
                respondente TEXT, resposta TEXT, criado_em TEXT,
                UNIQUE(pesquisa_id, questao_id, respondente)
            )
        """)
        conn.commit()

        class _FakeCtx:
            def __enter__(self): return conn
            def __exit__(self, *a):
                conn.commit()

        try:
            import utils.pesquisa_clima as _m
            monkeypatch.setattr(_m, "get_connection", lambda: _FakeCtx())
            monkeypatch.setattr(_m, "_garantir_tabelas", lambda: None)
        except Exception:
            pass

    def test_criar_pesquisa_retorna_id(self):
        fns = _importar()
        criar = fns[1]
        pid = criar("Clima 2025", "Desc", "clima", "2025-01-01", "2025-01-31")
        assert isinstance(pid, int)
        assert pid > 0

    def test_adicionar_questao_retorna_id(self):
        fns = _importar()
        criar, adicionar = fns[1], fns[2]
        pid = criar("P1", "", "clima", "2025-01-01", "2025-01-31")
        qid = adicionar(pid, "Você recomendaria?", "nps", [], 1)
        assert isinstance(qid, int)

    def test_ativar_pesquisa_muda_status(self):
        fns = _importar()
        criar, _, ativar, _, listar = fns[1], fns[2], fns[3], fns[4], fns[5]
        pid = criar("P2", "", "clima", "2025-01-01", "2025-01-31")
        ativar(pid)
        pesquisas = listar()
        p = next((x for x in pesquisas if x["id"] == pid), None)
        assert p is not None
        assert p["status"] == "ativa"

    def test_encerrar_pesquisa(self):
        fns = _importar()
        criar, _, ativar, encerrar, listar = fns[1], fns[2], fns[3], fns[4], fns[5]
        pid = criar("P3", "", "clima", "2025-01-01", "2025-01-31")
        ativar(pid)
        encerrar(pid)
        pesquisas = listar()
        p = next(x for x in pesquisas if x["id"] == pid)
        assert p["status"] == "encerrada"

    def test_salvar_e_ja_respondeu(self):
        fns = _importar()
        _, criar, adicionar, _, _, _, _, salvar, ja_respondeu, _ = fns
        pid = criar("P4", "", "clima", "2025-01-01", "2025-01-31")
        qid = adicionar(pid, "Nota geral?", "nps", [], 1)
        assert not ja_respondeu(pid, "joao")
        salvar(pid, qid, "joao", "9")
        assert ja_respondeu(pid, "joao")

    def test_salvar_idempotente_replace(self):
        fns = _importar()
        criar, adicionar = fns[1], fns[2]
        salvar, ja_respondeu = fns[7], fns[8]
        pid = criar("P5", "", "nps", "2025-01-01", "2025-01-31")
        qid = adicionar(pid, "Q?", "nps", [], 1)
        salvar(pid, qid, "maria", "8")
        salvar(pid, qid, "maria", "10")  # não deve lançar
        assert ja_respondeu(pid, "maria")

    def test_listar_questoes(self):
        fns = _importar()
        _, criar, adicionar, _, _, _, listar_questoes, *_ = fns
        pid = criar("P6", "", "clima", "2025-01-01", "2025-01-31")
        adicionar(pid, "Q1", "texto", [], 1)
        adicionar(pid, "Q2", "nps", [], 2)
        questoes = listar_questoes(pid)
        assert len(questoes) == 2
        assert questoes[0]["texto"] == "Q1"

    def test_carregar_respostas_retorna_df(self):
        import pandas as pd
        fns = _importar()
        criar, adicionar = fns[1], fns[2]
        salvar, _, carregar = fns[7], fns[8], fns[9]
        pid = criar("P7", "", "clima", "2025-01-01", "2025-01-31")
        qid = adicionar(pid, "Como está?", "texto", [], 1)
        salvar(pid, qid, "ana", "Ótimo")
        salvar(pid, qid, "pedro", "Bom")
        df = carregar(pid)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2
