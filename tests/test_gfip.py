# -*- coding: utf-8 -*-
"""Testes para utils/gfip.py — cálculos FGTS, INSS patronal e RAT."""
import sys
import sqlite3
import pytest
from contextlib import contextmanager
from unittest.mock import MagicMock

import pandas as pd


# ── mock streamlit e formatadores ──────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_deps(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)

    fmt = MagicMock()
    fmt.formatar_moeda = lambda v: f"R$ {v:.2f}"
    monkeypatch.setitem(sys.modules, "formatadores", fmt)
    monkeypatch.setitem(sys.modules, "utils.formatadores", fmt)


# ── banco em memória ───────────────────────────────────────────────────────────
@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.execute("""
        CREATE TABLE funcionarios (
            nome              TEXT,
            cpf               TEXT,
            pis_pasep         TEXT,
            salario_base      REAL DEFAULT 0,
            categoria_esocial TEXT DEFAULT '01',
            data_admissao     TEXT,
            status            TEXT DEFAULT 'Ativo'
        )
    """)
    conn.commit()
    return conn


@pytest.fixture
def mem_conn_com_dados(mem_conn):
    mem_conn.executemany(
        "INSERT INTO funcionarios VALUES (?,?,?,?,?,?,?)",
        [
            ("Ana Lima",    "111.111.111-11", "111.11111.11-1", 4000.0, "01", "2022-01-10", "Ativo"),
            ("Bruno Souza", "222.222.222-22", "222.22222.22-2", 6000.0, "01", "2021-06-15", "Ativo"),
            ("Carla Melo",  "333.333.333-33", "333.33333.33-3", 2500.0, "01", "2023-03-01", "Ativo"),
        ],
    )
    mem_conn.commit()
    return mem_conn


@pytest.fixture
def _patch_conn(monkeypatch, mem_conn_com_dados):
    @contextmanager
    def _fake():
        yield mem_conn_com_dados
    import gfip as _m
    monkeypatch.setattr(_m, "get_connection", _fake)


@pytest.fixture
def _patch_conn_vazio(monkeypatch, mem_conn):
    @contextmanager
    def _fake():
        yield mem_conn
    import gfip as _m
    monkeypatch.setattr(_m, "get_connection", _fake)


# ══════════════════════════════════════════════════════════════════════════════
# Constantes
# ══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_fgts_aliq_oito_pct(self):
        from gfip import _FGTS_ALIQ
        assert _FGTS_ALIQ == 0.08

    def test_inss_patronal_vinte_pct(self):
        from constantes_trabalhistas import REGIMES_PREVIDENCIARIOS, REGIME_PREVIDENCIARIO_PADRAO
        assert REGIMES_PREVIDENCIARIOS[REGIME_PREVIDENCIARIO_PADRAO]["patronal"] == 0.20

    def test_rat_padrao_tres_pct(self):
        from constantes_trabalhistas import REGIMES_PREVIDENCIARIOS, REGIME_PREVIDENCIARIO_PADRAO
        assert REGIMES_PREVIDENCIARIOS[REGIME_PREVIDENCIARIO_PADRAO]["rat"] == 0.03


# ══════════════════════════════════════════════════════════════════════════════
# calcular_gfip_mes — resultado com dados
# ══════════════════════════════════════════════════════════════════════════════

class TestCalcularGfipMes:
    def test_retorna_dataframe(self, _patch_conn):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        assert isinstance(df, pd.DataFrame)

    def test_numero_de_funcionarios(self, _patch_conn):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        assert len(df) == 3

    def test_colunas_presentes(self, _patch_conn):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        for col in ("fgts", "inss_patronal", "rat", "total_guia", "competencia"):
            assert col in df.columns, f"Coluna '{col}' ausente"

    def test_fgts_oito_pct_do_salario(self, _patch_conn):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        for _, row in df.iterrows():
            esperado = round(row["salario_base"] * 0.08, 2)
            assert abs(row["fgts"] - esperado) < 0.01, (
                f"FGTS incorreto para {row['nome']}: {row['fgts']} != {esperado}"
            )

    def test_inss_patronal_vinte_pct(self, _patch_conn):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        for _, row in df.iterrows():
            esperado = round(row["salario_base"] * 0.20, 2)
            assert abs(row["inss_patronal"] - esperado) < 0.01

    def test_rat_tres_pct(self, _patch_conn):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        for _, row in df.iterrows():
            esperado = round(row["salario_base"] * 0.03, 2)
            assert abs(row["rat"] - esperado) < 0.01

    def test_total_guia_soma_fgts_inss_rat(self, _patch_conn):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        for _, row in df.iterrows():
            esperado = round(row["fgts"] + row["inss_patronal"] + row["rat"], 2)
            assert abs(row["total_guia"] - esperado) < 0.01

    def test_competencia_formatada(self, _patch_conn):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        assert (df["competencia"] == "06/2025").all()

    def test_salario_zero_gera_zeros(self, monkeypatch, mem_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios VALUES (?,?,?,?,?,?,?)",
            ("Estagiario", "000.000.000-00", "000", 0.0, "01", "2024-01-01", "Ativo"),
        )
        mem_conn.commit()

        @contextmanager
        def _fake():
            yield mem_conn
        import gfip as _m
        monkeypatch.setattr(_m, "get_connection", _fake)

        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(1, 2025)
        row = df[df["nome"] == "Estagiario"].iloc[0]
        assert row["fgts"] == 0.0
        assert row["inss_patronal"] == 0.0
        assert row["total_guia"] == 0.0

    def test_retorna_vazio_sem_funcionarios(self, _patch_conn_vazio):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        assert df.empty

    def test_valores_numericos_corretos_ana(self, _patch_conn):
        from gfip import calcular_gfip_mes
        df = calcular_gfip_mes(6, 2025)
        ana = df[df["nome"] == "Ana Lima"].iloc[0]
        # salario_base = 4000
        assert abs(ana["fgts"] - 320.0) < 0.01
        assert abs(ana["inss_patronal"] - 800.0) < 0.01
        assert abs(ana["rat"] - 120.0) < 0.01
        assert abs(ana["total_guia"] - 1240.0) < 0.01


# ══════════════════════════════════════════════════════════════════════════════
# gerar_arquivo_sefip
# ══════════════════════════════════════════════════════════════════════════════

class TestGerarArquivoSefip:
    def _df(self):
        return pd.DataFrame([
            {
                "nome": "Ana Lima",
                "pis_pasep": "111.11111.11-1",
                "salario_base": 4000.0,
                "fgts": 320.0,
            }
        ])

    def test_retorna_string(self):
        from gfip import gerar_arquivo_sefip
        df = self._df()
        resultado = gerar_arquivo_sefip(df, 6, 2025, "12.345.678/0001-99")
        assert isinstance(resultado, str)

    def test_header_comeca_com_10(self):
        from gfip import gerar_arquivo_sefip
        df = self._df()
        resultado = gerar_arquivo_sefip(df, 6, 2025, "12.345.678/0001-99")
        assert resultado.startswith("10|")

    def test_trailer_termina_com_99(self):
        from gfip import gerar_arquivo_sefip
        df = self._df()
        resultado = gerar_arquivo_sefip(df, 6, 2025, "12.345.678/0001-99")
        assert resultado.strip().endswith("99|")

    def test_linha_funcionario_comeca_com_30(self):
        from gfip import gerar_arquivo_sefip
        df = self._df()
        resultado = gerar_arquivo_sefip(df, 6, 2025, "12.345.678/0001-99")
        linhas = resultado.split("\n")
        linhas_det = [l for l in linhas if l.startswith("30|")]
        assert len(linhas_det) == 1

    def test_cnpj_no_header(self):
        from gfip import gerar_arquivo_sefip
        df = self._df()
        resultado = gerar_arquivo_sefip(df, 6, 2025, "12.345.678/0001-99")
        # CNPJ limpo deve estar no header
        assert "12345678000199" in resultado

    def test_competencia_no_header(self):
        from gfip import gerar_arquivo_sefip
        df = self._df()
        resultado = gerar_arquivo_sefip(df, 3, 2024, "00.000.000/0001-00")
        assert "032024" in resultado
