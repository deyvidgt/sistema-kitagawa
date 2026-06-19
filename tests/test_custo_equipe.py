# -*- coding: utf-8 -*-
"""
test_custo_equipe.py
=====================
Testes para utils/custo_equipe.py — relatório de custo por equipe.
"""
import sqlite3
import pytest
from datetime import date as _dt, timedelta as _td
import pandas as pd
from contextlib import contextmanager
from unittest.mock import patch, MagicMock
import sys, types

# ── Mock de streamlit ──────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    st.cache_resource = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ── Banco em memória ───────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT UNIQUE,
            equipe TEXT DEFAULT 'A', salario_base REAL DEFAULT 2000.0,
            funcao TEXT DEFAULT 'OPERADOR',
            status TEXT DEFAULT 'ativo'
        );
        CREATE TABLE registros_ponto (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            entrada TEXT DEFAULT '08:00', saida TEXT DEFAULT '17:00',
            normal REAL DEFAULT 8.0, extra_50 REAL DEFAULT 0.0,
            extra_100 REAL DEFAULT 0.0, adicional_noturno REAL DEFAULT 0.0,
            total_horas REAL DEFAULT 8.0
        );
        CREATE TABLE atestados (
            id INTEGER PRIMARY KEY, nome_funcionario TEXT,
            data_inicio TEXT, data_fim TEXT, dias INTEGER DEFAULT 1,
            cid TEXT DEFAULT ''
        );
        CREATE TABLE escala (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            status TEXT DEFAULT 'Trabalho', observacao TEXT DEFAULT ''
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


@pytest.fixture
def patch_conn(conn_ctx):
    with patch("custo_equipe.get_connection", side_effect=conn_ctx):
        yield


# ── Helpers ────────────────────────────────────────────────────────────────

def _data_recente(dias_atras: int = 1) -> str:
    """Retorna data recente no formato YYYY-MM-DD para evitar filtro de janela."""
    from datetime import date as _d, timedelta as _t
    return str(_d.today() - _t(days=dias_atras))


def _inserir_func(conn, nome, equipe="A", salario=2000.0):
    conn.execute(
        "INSERT OR IGNORE INTO funcionarios (nome, equipe, salario_base) VALUES (?,?,?)",
        (nome, equipe, salario),
    )
    conn.commit()


def _inserir_ponto(conn, nome, data, normal=8.0, extra50=0.0, extra100=0.0):
    conn.execute(
        "INSERT INTO registros_ponto (nome,data,normal,extra_50,extra_100,total_horas,entrada) "
        "VALUES (?,?,?,?,?,?,?)",
        (nome, data, normal, extra50, extra100, normal+extra50+extra100, "08:00"),
    )
    conn.commit()


# ═══════════════════════════════════════════════════════════════════════════
# _coletar_dados_equipe — lógica principal
# ═══════════════════════════════════════════════════════════════════════════

class TestColetarDadosEquipe:

    def test_retorna_dataframe(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "ANA", "ALPHA", 3000.0)
        _inserir_ponto(mem_conn, "ANA", _data_recente(1))
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        assert isinstance(df, pd.DataFrame)

    def test_sem_funcionarios_retorna_vazio(self, patch_conn):
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        assert df.empty

    def test_colunas_obrigatorias(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "JOAO", "BETA", 2500.0)
        _inserir_ponto(mem_conn, "JOAO", _data_recente(2))
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        for col in ("equipe", "headcount", "salario_base_total", "custo_extras",
                    "custo_total", "custo_por_colaborador", "taxa_absenteismo"):
            assert col in df.columns, f"Coluna ausente: {col}"

    def test_agrupamento_por_equipe(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "ANA",  "ALPHA", 2000.0)
        _inserir_func(mem_conn, "JOAO", "ALPHA", 2000.0)
        _inserir_func(mem_conn, "MARIA","BETA",  3000.0)
        _inserir_ponto(mem_conn, "ANA",  _data_recente(1))
        _inserir_ponto(mem_conn, "JOAO", _data_recente(1))
        _inserir_ponto(mem_conn, "MARIA",_data_recente(2))
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        assert len(df) == 2
        alpha = df[df["equipe"] == "ALPHA"]
        assert not alpha.empty
        assert int(alpha.iloc[0]["headcount"]) == 2

    def test_headcount_correto(self, mem_conn, patch_conn):
        for i in range(5):
            _inserir_func(mem_conn, f"FUNC{i}", "GAMA", 1800.0)
            _inserir_ponto(mem_conn, f"FUNC{i}", _data_recente(1))
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        gama = df[df["equipe"] == "GAMA"]
        assert not gama.empty
        assert int(gama.iloc[0]["headcount"]) == 5

    def test_custo_extra_calculado(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "EXTRA", "DELTA", 2200.0)
        _inserir_ponto(mem_conn, "EXTRA", _data_recente(1), normal=8.0, extra50=2.0)
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        delta = df[df["equipe"] == "DELTA"]
        assert not delta.empty
        assert float(delta.iloc[0]["custo_extras"]) > 0

    def test_custo_por_colaborador_maior_que_zero(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "CC", "EPSILON", 3500.0)
        _inserir_ponto(mem_conn, "CC", _data_recente(1))
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        ep = df[df["equipe"] == "EPSILON"]
        assert float(ep.iloc[0]["custo_por_colaborador"]) > 0

    def test_taxa_absenteismo_nao_negativa(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "PRES", "ZETA", 2000.0)
        _inserir_ponto(mem_conn, "PRES", _data_recente(1))
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        assert all(df["taxa_absenteismo"] >= 0)

    def test_dias_atestado_somados(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "DOENTE", "ETA", 2000.0)
        _inserir_ponto(mem_conn, "DOENTE", _data_recente(1))
        mem_conn.execute(
            "INSERT INTO atestados (nome_funcionario, data_inicio, data_fim, dias) VALUES (?,?,?,?)",
            ("DOENTE", _data_recente(3), _data_recente(1), 3),
        )
        mem_conn.commit()
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        eta = df[df["equipe"] == "ETA"]
        assert float(eta.iloc[0]["dias_atestado"]) == 3.0

    def test_ordenado_por_custo_decrescente(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "R1", "BARATO",  1000.0)
        _inserir_func(mem_conn, "R2", "CARO",    5000.0)
        _inserir_func(mem_conn, "R3", "MEDIO",   3000.0)
        for nm in ("R1","R2","R3"):
            _inserir_ponto(mem_conn, nm, _data_recente(1))
        from custo_equipe import _coletar_dados_equipe
        df = _coletar_dados_equipe(meses=1)
        custos = df["custo_total"].tolist()
        assert custos == sorted(custos, reverse=True)


# ═══════════════════════════════════════════════════════════════════════════
# _coletar_evolucao_equipe
# ═══════════════════════════════════════════════════════════════════════════

class TestColetarEvolucao:

    def test_retorna_dataframe(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "EV1", "THETA", 2000.0)
        _inserir_ponto(mem_conn, "EV1", "2026-04-10")
        _inserir_ponto(mem_conn, "EV1", "2026-05-01")
        from custo_equipe import _coletar_evolucao_equipe
        df = _coletar_evolucao_equipe(["THETA"], meses=3)
        assert isinstance(df, pd.DataFrame)

    def test_colunas_presentes(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "EV2", "IOTA", 2000.0)
        _inserir_ponto(mem_conn, "EV2", "2026-05-01")
        from custo_equipe import _coletar_evolucao_equipe
        df = _coletar_evolucao_equipe(["IOTA"], meses=2)
        if not df.empty:
            for col in ("equipe", "ano_mes", "mes_label", "custo_extras", "headcount"):
                assert col in df.columns

    def test_filtra_por_equipe(self, mem_conn, patch_conn):
        _inserir_func(mem_conn, "A1", "KAPPA", 2000.0)
        _inserir_func(mem_conn, "B1", "LAMBDA", 2000.0)
        _inserir_ponto(mem_conn, "A1", "2026-05-01")
        _inserir_ponto(mem_conn, "B1", "2026-05-01")
        from custo_equipe import _coletar_evolucao_equipe
        df = _coletar_evolucao_equipe(["KAPPA"], meses=2)
        if not df.empty:
            assert all(df["equipe"] == "KAPPA")

    def test_lista_vazia_sem_crash(self, patch_conn):
        from custo_equipe import _coletar_evolucao_equipe
        df = _coletar_evolucao_equipe([], meses=3)
        assert isinstance(df, pd.DataFrame)


# ═══════════════════════════════════════════════════════════════════════════
# _exportar_excel
# ═══════════════════════════════════════════════════════════════════════════

class TestExportarExcel:

    def _df_resumo(self):
        return pd.DataFrame([{
            "equipe": "ALPHA", "headcount": 3,
            "salario_base_total": 6000.0, "salario_medio": 2000.0,
            "h_normal": 240.0, "h_extra_50": 10.0, "h_extra_100": 2.0,
            "h_noturno": 0.0, "custo_extras": 350.0,
            "custo_total": 6350.0, "custo_por_colaborador": 2116.67,
            "pct_extras_folha": 5.5, "dias_atestado": 2,
            "dias_falta": 1, "total_ausencias": 3,
            "taxa_absenteismo": 1.5, "h_extras_total": 12.0,
        }])

    def test_retorna_bytes(self):
        from custo_equipe import _exportar_excel
        data = _exportar_excel(self._df_resumo(), pd.DataFrame())
        assert isinstance(data, bytes)
        assert len(data) > 0

    def test_bytes_sao_xlsx_valido(self):
        from custo_equipe import _exportar_excel
        import io
        data = _exportar_excel(self._df_resumo(), pd.DataFrame())
        buf = io.BytesIO(data)
        df = pd.read_excel(buf, sheet_name=0)
        assert not df.empty

    def test_df_vazio_nao_crasha(self):
        from custo_equipe import _exportar_excel
        data = _exportar_excel(pd.DataFrame(), pd.DataFrame())
        assert isinstance(data, bytes)

    def test_com_evolucao(self):
        from custo_equipe import _exportar_excel
        df_ev = pd.DataFrame([{
            "equipe": "ALPHA", "mes_label": "Mai/26",
            "custo_extras": 350.0, "dias_ausencia": 2, "headcount": 3,
        }])
        data = _exportar_excel(self._df_resumo(), df_ev)
        assert len(data) > 100


# ═══════════════════════════════════════════════════════════════════════════
# Importação e smoke
# ═══════════════════════════════════════════════════════════════════════════

class TestImportacao:

    def test_modulo_importa(self):
        import custo_equipe
        assert hasattr(custo_equipe, "aba_custo_por_equipe")
        assert hasattr(custo_equipe, "_coletar_dados_equipe")
        assert hasattr(custo_equipe, "_coletar_evolucao_equipe")
        assert hasattr(custo_equipe, "_exportar_excel")

    def test_funcoes_sao_callable(self):
        from custo_equipe import (
            aba_custo_por_equipe, _coletar_dados_equipe,
            _coletar_evolucao_equipe, _exportar_excel,
        )
        assert callable(aba_custo_por_equipe)
        assert callable(_coletar_dados_equipe)
        assert callable(_coletar_evolucao_equipe)
        assert callable(_exportar_excel)
