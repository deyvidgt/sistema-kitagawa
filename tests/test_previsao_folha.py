# -*- coding: utf-8 -*-
"""
tests/test_previsao_folha.py
============================
Testes para utils/previsao_folha.py.

Cobre:
  - _adicionar_features()         — features sinusoidais, lags, var_head
  - treinar_modelo()              — Ridge treinado, retorna (model, scaler, df)
  - calcular_variacao_cenarios()  — valores otimista/base/pessimista
  - prever_proximos_meses()       — estimativa estatica quando historico vazio
  - prever_proximos_meses()       — via ML quando ha historico
  - _coletar_historico()          — fallback com 6 meses zeros quando DB vazio
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date

import json

import numpy as np
import pandas as pd
import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _df_historico(n: int = 12, bruto_base: float = 50_000.0) -> pd.DataFrame:
    """DataFrame sintetico com n meses de historico de folha."""
    np.random.seed(0)
    hoje = date.today()
    rows = []
    for i in range(n):
        m = (hoje.month - n + i) % 12 + 1
        a = hoje.year - ((n - i - 1 + (12 - hoje.month)) // 12)
        rows.append({
            "ano":         a,
            "mes":         m,
            "total_bruto": round(bruto_base + np.random.uniform(-2000, 2000), 2),
            "headcount":   37,
        })
    return pd.DataFrame(rows)


@contextmanager
def _conn_vazio():
    """Banco em memoria sem dados — folha_mensal e funcionarios ambos vazios."""
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE folha_mensal (
            id INTEGER PRIMARY KEY, funcionario TEXT, mes INTEGER, ano INTEGER,
            salario_base REAL, proventos_json TEXT, descontos_json TEXT,
            fgts REAL, liquido REAL, status TEXT
        );
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT,
            salario_base REAL, status TEXT, data_admissao TEXT
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@contextmanager
def _conn_com_funcionarios(salario: float = 3_000.0, qtd: int = 5):
    conn = sqlite3.connect(":memory:")
    conn.executescript(f"""
        CREATE TABLE folha_mensal (
            id INTEGER PRIMARY KEY, funcionario TEXT, mes INTEGER, ano INTEGER,
            salario_base REAL, proventos_json TEXT, descontos_json TEXT,
            fgts REAL, liquido REAL, status TEXT
        );
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT,
            salario_base REAL, status TEXT, data_admissao TEXT
        );
    """)
    for i in range(qtd):
        conn.execute(
            "INSERT INTO funcionarios (nome, salario_base, status, data_admissao) "
            "VALUES (?, ?, 'Ativo', '2024-01-01')",
            (f"FUNC {i}", salario),
        )
    conn.commit()
    yield conn
    conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# _adicionar_features
# ─────────────────────────────────────────────────────────────────────────────

class TestAdicionarFeatures:

    def _fn(self, df):
        from utils.previsao_folha import _adicionar_features
        return _adicionar_features(df)

    def test_colunas_geradas(self):
        df = _df_historico(6)
        out = self._fn(df)
        for col in ("mes_seno", "mes_cos", "idx", "var_head", "folha_lag1", "folha_lag2"):
            assert col in out.columns, f"coluna '{col}' ausente"

    def test_mes_seno_cos_em_range_unitario(self):
        df = _df_historico(12)
        out = self._fn(df)
        assert out["mes_seno"].between(-1.0, 1.0).all()
        assert out["mes_cos"].between(-1.0, 1.0).all()

    def test_idx_e_sequencial(self):
        df = _df_historico(6)
        out = self._fn(df)
        assert list(out["idx"]) == list(range(6))

    def test_var_head_primeiro_zero(self):
        df = _df_historico(6)
        out = self._fn(df)
        assert out["var_head"].iloc[0] == 0.0

    def test_lags_nao_tem_nan(self):
        df = _df_historico(6)
        out = self._fn(df)
        assert not out["folha_lag1"].isna().any()
        assert not out["folha_lag2"].isna().any()

    def test_nao_modifica_original(self):
        df = _df_historico(6)
        original_cols = set(df.columns)
        self._fn(df)
        assert set(df.columns) == original_cols


# ─────────────────────────────────────────────────────────────────────────────
# treinar_modelo
# ─────────────────────────────────────────────────────────────────────────────

class TestTreinarModelo:

    def _fn(self, df):
        from utils.previsao_folha import treinar_modelo
        return treinar_modelo(df)

    def test_retorna_tres_elementos(self):
        model, scaler, df_feat = self._fn(_df_historico(12))
        assert model is not None
        assert scaler is not None
        assert isinstance(df_feat, pd.DataFrame)

    def test_modelo_tem_metodo_predict(self):
        model, scaler, _ = self._fn(_df_historico(12))
        assert hasattr(model, "predict")

    def test_scaler_tem_metodo_transform(self):
        _, scaler, _ = self._fn(_df_historico(12))
        assert hasattr(scaler, "transform")

    def test_previsao_positiva_com_dados_positivos(self):
        from utils.previsao_folha import _FEATURES
        model, scaler, df_feat = self._fn(_df_historico(12, bruto_base=50_000.0))
        X = df_feat[_FEATURES].values
        preds = model.predict(scaler.transform(X))
        assert (preds > 0).any()

    def test_seis_meses_minimo_suficiente(self):
        model, scaler, _ = self._fn(_df_historico(6))
        assert model is not None


# ─────────────────────────────────────────────────────────────────────────────
# calcular_variacao_cenarios
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularVariacaoCenarios:

    def _fn(self, base):
        from utils.previsao_folha import calcular_variacao_cenarios
        return calcular_variacao_cenarios(base)

    def test_chaves_presentes(self):
        c = self._fn(10_000.0)
        assert "otimista" in c and "base" in c and "pessimista" in c

    def test_otimista_menor_que_base(self):
        c = self._fn(10_000.0)
        assert c["otimista"] < c["base"]

    def test_pessimista_maior_que_base(self):
        c = self._fn(10_000.0)
        assert c["pessimista"] > c["base"]

    def test_base_igual_ao_argumento(self):
        c = self._fn(7_500.0)
        assert c["base"] == pytest.approx(7_500.0)

    def test_otimista_e_97_pct(self):
        c = self._fn(10_000.0)
        assert c["otimista"] == pytest.approx(9_700.0, abs=0.02)

    def test_pessimista_e_105_pct(self):
        c = self._fn(10_000.0)
        assert c["pessimista"] == pytest.approx(10_500.0, abs=0.02)

    def test_zero_retorna_zeros(self):
        c = self._fn(0.0)
        assert c["otimista"] == 0.0
        assert c["base"] == 0.0
        assert c["pessimista"] == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# prever_proximos_meses — estimativa estatica (sem historico)
# ─────────────────────────────────────────────────────────────────────────────

class TestPreverProximosMesesSemHistorico:

    def test_retorna_dataframe(self, monkeypatch):
        from utils import previsao_folha as pf
        monkeypatch.setattr(pf, "_coletar_historico",
                            lambda: pd.DataFrame({"ano": [], "mes": [], "total_bruto": [], "headcount": []}))
        with _conn_com_funcionarios(salario=3_000.0, qtd=5) as conn:
            @contextmanager
            def _fake(): yield conn
            monkeypatch.setattr(pf, "get_connection", _fake)
            df = pf.prever_proximos_meses(3)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 3

    def test_colunas_obrigatorias(self, monkeypatch):
        from utils import previsao_folha as pf
        monkeypatch.setattr(pf, "_coletar_historico",
                            lambda: pd.DataFrame({"ano": [], "mes": [], "total_bruto": [], "headcount": []}))
        with _conn_com_funcionarios() as conn:
            @contextmanager
            def _fake(): yield conn
            monkeypatch.setattr(pf, "get_connection", _fake)
            df = pf.prever_proximos_meses(2)
        for col in ("competencia", "previsao", "ic_baixo", "ic_alto", "fonte"):
            assert col in df.columns, f"coluna '{col}' ausente"

    def test_fonte_estimativa_estatica(self, monkeypatch):
        from utils import previsao_folha as pf
        monkeypatch.setattr(pf, "_coletar_historico",
                            lambda: pd.DataFrame({"ano": [], "mes": [], "total_bruto": [], "headcount": []}))
        with _conn_com_funcionarios() as conn:
            @contextmanager
            def _fake(): yield conn
            monkeypatch.setattr(pf, "get_connection", _fake)
            df = pf.prever_proximos_meses(1)
        assert df["fonte"].iloc[0] == "estimativa_estatica"

    def test_ic_baixo_menor_que_ic_alto(self, monkeypatch):
        from utils import previsao_folha as pf
        monkeypatch.setattr(pf, "_coletar_historico",
                            lambda: pd.DataFrame({"ano": [], "mes": [], "total_bruto": [], "headcount": []}))
        with _conn_com_funcionarios(salario=5_000.0, qtd=10) as conn:
            @contextmanager
            def _fake(): yield conn
            monkeypatch.setattr(pf, "get_connection", _fake)
            df = pf.prever_proximos_meses(3)
        assert (df["ic_baixo"] <= df["ic_alto"]).all()


# ─────────────────────────────────────────────────────────────────────────────
# prever_proximos_meses — via ML com historico real
# ─────────────────────────────────────────────────────────────────────────────

class TestPreverProximosMesesComHistorico:

    def test_retorna_n_meses(self, monkeypatch):
        from utils import previsao_folha as pf
        hist = _df_historico(12)
        monkeypatch.setattr(pf, "_coletar_historico", lambda: hist)
        df = pf.prever_proximos_meses(4)
        assert len(df) == 4

    def test_fonte_ml_ridge(self, monkeypatch):
        from utils import previsao_folha as pf
        monkeypatch.setattr(pf, "_coletar_historico", lambda: _df_historico(12))
        df = pf.prever_proximos_meses(3)
        assert df["fonte"].iloc[0] == "ml_ridge"

    def test_previsao_positiva(self, monkeypatch):
        from utils import previsao_folha as pf
        monkeypatch.setattr(pf, "_coletar_historico", lambda: _df_historico(12))
        df = pf.prever_proximos_meses(3)
        assert (df["previsao"] >= 0).all()

    def test_ic_baixo_menor_que_previsao(self, monkeypatch):
        from utils import previsao_folha as pf
        monkeypatch.setattr(pf, "_coletar_historico", lambda: _df_historico(12))
        df = pf.prever_proximos_meses(3)
        assert (df["ic_baixo"] <= df["previsao"]).all()

    def test_ic_alto_maior_que_previsao(self, monkeypatch):
        from utils import previsao_folha as pf
        monkeypatch.setattr(pf, "_coletar_historico", lambda: _df_historico(12))
        df = pf.prever_proximos_meses(3)
        assert (df["ic_alto"] >= df["previsao"]).all()

    def test_competencia_formato_yyyy_mm(self, monkeypatch):
        from utils import previsao_folha as pf
        import re
        monkeypatch.setattr(pf, "_coletar_historico", lambda: _df_historico(12))
        df = pf.prever_proximos_meses(3)
        for comp in df["competencia"]:
            assert re.match(r"^\d{4}-\d{2}$", comp), f"formato invalido: {comp}"

    def test_competencias_sao_consecutivas(self, monkeypatch):
        from utils import previsao_folha as pf
        monkeypatch.setattr(pf, "_coletar_historico", lambda: _df_historico(12))
        df = pf.prever_proximos_meses(3)
        competencias = df["competencia"].tolist()
        assert len(set(competencias)) == 3  # todas diferentes


# ─────────────────────────────────────────────────────────────────────────────
# _coletar_historico — fallback com zeros
# ─────────────────────────────────────────────────────────────────────────────

class TestColetarHistorico:

    def test_retorna_dataframe_com_colunas(self, monkeypatch):
        from utils import previsao_folha as pf
        with _conn_vazio() as conn:
            @contextmanager
            def _fake(): yield conn
            monkeypatch.setattr(pf, "get_connection", _fake)
            df = pf._coletar_historico()
        assert isinstance(df, pd.DataFrame)
        for col in ("ano", "mes", "total_bruto", "headcount"):
            assert col in df.columns

    def test_fallback_retorna_6_meses(self, monkeypatch):
        from utils import previsao_folha as pf
        with _conn_vazio() as conn:
            @contextmanager
            def _fake(): yield conn
            monkeypatch.setattr(pf, "get_connection", _fake)
            df = pf._coletar_historico()
        assert len(df) == 6

    def test_fallback_total_bruto_zero(self, monkeypatch):
        from utils import previsao_folha as pf
        with _conn_vazio() as conn:
            @contextmanager
            def _fake(): yield conn
            monkeypatch.setattr(pf, "get_connection", _fake)
            df = pf._coletar_historico()
        assert df["total_bruto"].sum() == 0.0


class TestColetarHistoricoFolhaMensal:
    """Fonte primária: a folha lançada em folha_mensal (schema real: mes/ano + JSON)."""

    @staticmethod
    def _coleta(monkeypatch, linhas):
        from utils import previsao_folha as pf
        with _conn_com_funcionarios() as conn:
            for func, mes, ano, sal, prov in linhas:
                conn.execute(
                    "INSERT INTO folha_mensal (funcionario, mes, ano, salario_base, proventos_json) "
                    "VALUES (?, ?, ?, ?, ?)", (func, mes, ano, sal, prov))
            @contextmanager
            def _fake(): yield conn
            monkeypatch.setattr(pf, "get_connection", _fake)
            return pf._coletar_historico()

    def test_soma_total_proventos_por_mes(self, monkeypatch):
        df = self._coleta(monkeypatch, [
            ("ANA", 1, 2026, 3000.0, json.dumps({"total_proventos": 3500.0})),
            ("BIA", 1, 2026, 2000.0, json.dumps({"total_proventos": 2100.0})),
            ("ANA", 2, 2026, 3000.0, json.dumps({"total_proventos": 3200.0})),
        ])
        assert list(zip(df["ano"], df["mes"])) == [(2026, 1), (2026, 2)]
        assert df["total_bruto"].tolist() == [5600.0, 3200.0]
        assert df["headcount"].tolist() == [2, 1]

    def test_sem_total_proventos_usa_salario_base(self, monkeypatch):
        df = self._coleta(monkeypatch, [
            ("ANA", 3, 2026, 3000.0, None),
            ("BIA", 3, 2026, 2000.0, "json quebrado"),
        ])
        assert df["total_bruto"].tolist() == [5000.0]

    def test_ordena_por_competencia(self, monkeypatch):
        df = self._coleta(monkeypatch, [
            ("ANA", 1, 2026, 1000.0, None),
            ("ANA", 12, 2025, 1000.0, None),
        ])
        assert list(zip(df["ano"], df["mes"])) == [(2025, 12), (2026, 1)]
