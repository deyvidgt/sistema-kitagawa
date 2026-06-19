# -*- coding: utf-8 -*-
"""Testes para utils/previsao_ml.py"""
import sqlite3
import pytest
import numpy as np
import pandas as pd
from contextlib import contextmanager
from unittest.mock import patch


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def df_treino():
    """DataFrame sintético com dados suficientes para treinar."""
    from datetime import date, timedelta
    np.random.seed(42)
    n = 300
    return pd.DataFrame({
        "nome":          ["FUNC A"] * 150 + ["FUNC B"] * 150,
        "data":          [(date.today() - timedelta(days=i % 180)).strftime("%Y-%m-%d") for i in range(n)],
        "dia_semana":    np.random.randint(0, 7, n),
        "mes":           np.random.randint(1, 13, n),
        "semana_mes":    np.random.randint(0, 5, n),
        "escala_num":    np.random.choice([0, 1, 2], n),
        "media_faltas_30d": np.random.uniform(0, 0.3, n),
        "media_faltas_dia": np.random.uniform(0, 0.2, n),
        "saldo_horas":   np.random.uniform(-20, 40, n),
        "atestados_90d": np.random.randint(0, 4, n),
        "total_ocorrencias": np.random.randint(0, 5, n),
        "faltou":        np.random.choice([0, 1], n, p=[0.85, 0.15]),
    })


# ─────────────────────────────────────────────────────────────────────────────
# Testes de _treinar_modelo
# ─────────────────────────────────────────────────────────────────────────────

class TestTreinarModelo:

    def test_retorna_modelo_e_importancias(self, df_treino):
        from utils.previsao_ml import _treinar_modelo
        model, imp = _treinar_modelo(df_treino)
        assert model is not None
        assert isinstance(imp, dict)

    def test_importancias_somam_1(self, df_treino):
        from utils.previsao_ml import _treinar_modelo
        _, imp = _treinar_modelo(df_treino)
        assert abs(sum(imp.values()) - 1.0) < 0.01

    def test_importancias_tem_todas_features(self, df_treino):
        from utils.previsao_ml import _treinar_modelo, _FEATURES
        _, imp = _treinar_modelo(df_treino)
        for feat in _FEATURES:
            assert feat in imp

    def test_dados_insuficientes_retorna_none(self):
        from utils.previsao_ml import _treinar_modelo
        from utils.previsao_ml import _FEATURES
        df_pequeno = pd.DataFrame({f: [float(i % 3) for i in range(30)] for f in _FEATURES})
        df_pequeno["faltou"] = [0,1]*15
        model, imp = _treinar_modelo(df_pequeno)
        assert model is None
        assert imp is None

    def test_apenas_uma_classe_retorna_none(self, df_treino):
        from utils.previsao_ml import _treinar_modelo
        df_treino["faltou"] = 0   # só uma classe
        model, imp = _treinar_modelo(df_treino)
        assert model is None

    def test_modelo_faz_predict_proba(self, df_treino):
        from utils.previsao_ml import _treinar_modelo, _FEATURES
        model, _ = _treinar_modelo(df_treino)
        X = df_treino[_FEATURES].iloc[:5]
        probs = model.predict_proba(X)
        assert probs.shape == (5, 2)
        assert np.allclose(probs.sum(axis=1), 1.0)

    def test_acuracia_aceitavel(self, df_treino):
        from utils.previsao_ml import _treinar_modelo, _FEATURES
        from sklearn.model_selection import train_test_split
        model, _ = _treinar_modelo(df_treino)
        df_clean = df_treino[_FEATURES + ["faltou"]].dropna()
        _, X_test, _, y_test = train_test_split(
            df_clean[_FEATURES], df_clean["faltou"],
            test_size=0.2, random_state=42, stratify=df_clean["faltou"]
        )
        acc = model.score(X_test, y_test)
        assert acc > 0.5   # melhor que aleatório


# ─────────────────────────────────────────────────────────────────────────────
# Testes de previsao_faltas_ml (integração com mock do banco)
# ─────────────────────────────────────────────────────────────────────────────

class TestPrevisaoFaltasMl:

    def test_retorna_dict_com_funcionarios(self, df_treino, monkeypatch):
        from utils import previsao_ml as pm
        monkeypatch.setattr(pm, "_coletar_dataset", lambda meses=6: df_treino)
        resultado = pm.previsao_faltas_ml(proximo_dias=3)
        assert isinstance(resultado, dict)

    def test_cada_funcionario_tem_previsoes_corretas(self, df_treino, monkeypatch):
        from utils import previsao_ml as pm
        monkeypatch.setattr(pm, "_coletar_dataset", lambda meses=6: df_treino)
        resultado = pm.previsao_faltas_ml(proximo_dias=5)
        for nome, previsoes in resultado.items():
            assert len(previsoes) == 5
            for p in previsoes:
                assert "data" in p
                assert "prob" in p
                assert "risco" in p
                assert 0 <= p["prob"] <= 100
                assert p["risco"] in ("alto", "médio", "baixo")

    def test_dataset_vazio_retorna_dict_vazio(self, monkeypatch):
        from utils import previsao_ml as pm
        monkeypatch.setattr(pm, "_coletar_dataset", lambda meses=6: pd.DataFrame())
        resultado = pm.previsao_faltas_ml()
        assert resultado == {}

    def test_risco_classifica_corretamente(self, df_treino, monkeypatch):
        from utils import previsao_ml as pm
        monkeypatch.setattr(pm, "_coletar_dataset", lambda meses=6: df_treino)
        resultado = pm.previsao_faltas_ml(proximo_dias=7)
        for nome, previsoes in resultado.items():
            for p in previsoes:
                if p["prob"] > 50:
                    assert p["risco"] == "alto"
                elif p["prob"] > 25:
                    assert p["risco"] == "médio"
                else:
                    assert p["risco"] == "baixo"


# ─────────────────────────────────────────────────────────────────────────────
# Testes de _coletar_dataset
# ─────────────────────────────────────────────────────────────────────────────

class TestColetarDataset:

    @pytest.fixture
    def mem_conn(self):
        import sqlite3
        from datetime import date, timedelta
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE registros_ponto (
                nome TEXT, data TEXT, entrada TEXT, saida TEXT,
                total_horas REAL DEFAULT 0,
                extra_50 REAL DEFAULT 0, extra_100 REAL DEFAULT 0
            );
            CREATE TABLE funcionarios (nome TEXT, tipo_escala TEXT, equipe TEXT, turno TEXT);
        """)
        # Insere 100 registros com faltas
        hoje = date.today()
        for i in range(100):
            d = (hoje - timedelta(days=i)).strftime("%Y-%m-%d")
            entrada = "08:00" if i % 5 != 0 else ""
            saida   = "17:00" if i % 5 != 0 else ""
            conn.execute(
                "INSERT INTO registros_ponto(nome,data,entrada,saida,total_horas) VALUES(?,?,?,?,?)",
                ("FUNC TESTE", d, entrada, saida, 8.0 if entrada else 0.0)
            )
        conn.execute("INSERT INTO funcionarios VALUES('FUNC TESTE','5x2','A','T.A')")
        conn.commit()
        yield conn
        conn.close()

    def test_retorna_dataframe(self, mem_conn, monkeypatch):
        from utils import previsao_ml as pm
        from contextlib import contextmanager
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr(pm, "get_connection", _fake)
        df = pm._coletar_dataset(meses=6)
        assert isinstance(df, pd.DataFrame)

    def test_coluna_faltou_existe(self, mem_conn, monkeypatch):
        from utils import previsao_ml as pm
        from contextlib import contextmanager
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr(pm, "get_connection", _fake)
        df = pm._coletar_dataset(meses=6)
        if not df.empty:
            assert "faltou" in df.columns

    def test_faltou_e_binario(self, mem_conn, monkeypatch):
        from utils import previsao_ml as pm
        from contextlib import contextmanager
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr(pm, "get_connection", _fake)
        df = pm._coletar_dataset(meses=6)
        if not df.empty:
            assert set(df["faltou"].unique()).issubset({0, 1})


# ─────────────────────────────────────────────────────────────────────────────
# Testes de sazonalidade (analytics_ia_avancado)
# ─────────────────────────────────────────────────────────────────────────────

class TestSazonalidade:

    def test_coletar_dados_retorna_df(self, monkeypatch):
        from utils import analytics_ia_avancado as av
        import sqlite3
        from contextlib import contextmanager
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE registros (
                nome TEXT, data TEXT, total_horas REAL DEFAULT 0,
                extra_50 REAL DEFAULT 0, extra_100 REAL DEFAULT 0,
                entrada TEXT DEFAULT '', normal REAL DEFAULT 0
            );
            CREATE TABLE funcionarios (nome TEXT, equipe TEXT, turno TEXT);
            CREATE TABLE periodos_empresa (
                id INTEGER PRIMARY KEY, periodo TEXT, data_inicio TEXT, data_fim TEXT
            );
        """)
        conn.commit()
        @contextmanager
        def _fake(): yield conn
        monkeypatch.setattr(av, "get_connection", _fake)
        # Retorna tupla (df_mensal, df_per)
        resultado = av._coletar_dados_sazonalidade(anos=1)
        assert isinstance(resultado, tuple)
        assert len(resultado) == 2
        assert isinstance(resultado[0], pd.DataFrame)
        conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# Testes de análise de CID (analytics_ia_avancado)
# ─────────────────────────────────────────────────────────────────────────────

class TestAnaliseCID:

    @pytest.fixture
    def conn_com_atestados(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE atestados (
                id INTEGER PRIMARY KEY, nome_funcionario TEXT,
                data_inicio TEXT, data_fim TEXT, dias INTEGER,
                tipo TEXT, cid TEXT, medico TEXT
            );
            CREATE TABLE funcionarios (
                nome TEXT, funcao TEXT, equipe TEXT, turno TEXT
            );
        """)
        cids = ["J00", "J00", "M54", "M54", "M54", "Z00", "J11", "J11", "J11", "K21"]
        for i, cid in enumerate(cids):
            conn.execute(
                "INSERT INTO atestados(nome_funcionario,data_inicio,data_fim,dias,cid) VALUES(?,?,?,?,?)",
                (f"FUNC {i % 3}", f"2024-{(i%12+1):02d}-01", f"2024-{(i%12+1):02d}-03", 3, cid)
            )
            if i < 3:
                conn.execute(
                    "INSERT OR IGNORE INTO funcionarios VALUES(?,?,?,?)",
                    (f"FUNC {i}", "Operador", "Equipe A", "T.A")
                )
        conn.commit()
        yield conn
        conn.close()

    def test_coletar_dados_cid_retorna_df(self, conn_com_atestados, monkeypatch):
        from utils import analytics_ia_avancado as av
        from contextlib import contextmanager
        @contextmanager
        def _fake(): yield conn_com_atestados
        monkeypatch.setattr(av, "get_connection", _fake)
        df = av._coletar_dados_cid()
        assert isinstance(df, pd.DataFrame)

    def test_coluna_grupo_cid_existe(self, conn_com_atestados, monkeypatch):
        from utils import analytics_ia_avancado as av
        from contextlib import contextmanager
        @contextmanager
        def _fake(): yield conn_com_atestados
        monkeypatch.setattr(av, "get_connection", _fake)
        df = av._coletar_dados_cid()
        if not df.empty:
            assert "grupo_cid" in df.columns

    def test_grupos_cid_classificados(self, conn_com_atestados, monkeypatch):
        from utils import analytics_ia_avancado as av
        from contextlib import contextmanager
        @contextmanager
        def _fake(): yield conn_com_atestados
        monkeypatch.setattr(av, "get_connection", _fake)
        df = av._coletar_dados_cid()
        if not df.empty and "grupo_cid" in df.columns:
            grupos = df["grupo_cid"].unique()
            # Pelo menos um grupo deve ser reconhecido
            assert len(grupos) >= 1
