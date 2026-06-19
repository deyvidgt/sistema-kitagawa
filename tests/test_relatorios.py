# -*- coding: utf-8 -*-
"""
test_relatorios.py
==================
Testes unitários para as funções puras de abas/relatorios.py.

Como relatorios.py define funções auxiliares DENTRO de aba_relatorios()
(que depende de Streamlit), testamos aqui:
  - As funções de módulo cacheadas (_carregar_* via mock)
  - As lógicas puras extraídas e replicadas nos testes (aplicar_ferias_no_ponto,
    calcular_metricas_presenca, converter_str_para_time)
  - secao_produtividade_equipe via mock do banco

Executar:
    pytest test_relatorios.py -v
"""

import pytest
import pandas as pd
from datetime import date, time
from unittest.mock import patch, MagicMock
from contextlib import contextmanager
import sqlite3


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS — funções puras extraídas de relatorios.py para teste direto
# ─────────────────────────────────────────────────────────────────────────────

def _aplicar_ferias_no_ponto(df_ponto: pd.DataFrame, df_ferias: pd.DataFrame) -> pd.DataFrame:
    """Cópia fiel da função interna de aba_relatorios para poder testá-la isoladamente."""
    if df_ferias.empty or df_ponto.empty:
        return df_ponto
    df_temp = df_ponto.copy()
    datas = pd.to_datetime(df_temp["data"], errors="coerce").dt.date

    mask_total = pd.Series(False, index=df_temp.index)
    for _, fer in df_ferias.iterrows():
        try:
            d_ini = pd.to_datetime(fer["data_inicio"]).date()
            d_fim = pd.to_datetime(fer["data_fim"]).date()
            mask_total |= (datas >= d_ini) & (datas <= d_fim)
        except Exception:
            continue

    for col in ["entrada", "saida", "almoco_ida", "almoco_retorno"]:
        if col in df_temp.columns:
            df_temp.loc[mask_total, col] = "FÉRIAS"
    for col in ["normal", "extra_50", "extra_100", "total_horas"]:
        if col in df_temp.columns:
            df_temp.loc[mask_total, col] = 0
    return df_temp


def _calcular_metricas_presenca(df: pd.DataFrame) -> dict:
    """Cópia fiel da função interna de aba_relatorios."""
    if df.empty:
        return {"total": 0, "trabalhados": 0, "folgas": 0, "ferias": 0}
    total = len(df)
    folgas = df[df["entrada"].astype(str).str.contains("FOLGA", case=False, na=False)].shape[0]
    ferias = df[df["entrada"].astype(str).str.contains("FÉRIAS", case=False, na=False)].shape[0]
    trabalhados = total - folgas - ferias
    return {"total": total, "trabalhados": trabalhados, "folgas": folgas, "ferias": ferias}


def _converter_str_para_time(valor):
    """Cópia fiel da função interna de aba_relatorios."""
    try:
        if pd.isna(valor) or str(valor).strip() in ["FOLGA", "FÉRIAS", ""]:
            return None
        return __import__("datetime").datetime.strptime(str(valor), "%H:%M").time()
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURE — banco em memória
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            salario_base REAL DEFAULT 0,
            turno TEXT DEFAULT '',
            equipe TEXT DEFAULT 'A',
            tipo_escala TEXT DEFAULT '5x2',
            data_admissao TEXT,
            status TEXT DEFAULT 'ativo'
        );
        CREATE TABLE registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT, saida TEXT,
            normal REAL DEFAULT 0,
            extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0,
            adicional_noturno REAL DEFAULT 0,
            total_horas REAL DEFAULT 0,
            observacao TEXT DEFAULT '',
            UNIQUE(nome, data)
        );
        CREATE TABLE ferias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data_inicio TEXT NOT NULL,
            data_fim TEXT NOT NULL,
            observacao TEXT DEFAULT ''
        );
        CREATE TABLE escala (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            status TEXT NOT NULL,
            UNIQUE(nome, data)
        );
    """)
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    """Retorna um context manager que sempre devolve mem_conn."""
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: aplicar_ferias_no_ponto
# ─────────────────────────────────────────────────────────────────────────────

class TestAplicarFeriasNoPonto:

    def _df_ponto(self):
        return pd.DataFrame([
            {"data": "2026-01-05", "entrada": "08:00", "saida": "17:00",
             "almoco_ida": "12:00", "almoco_retorno": "13:00",
             "normal": 8.0, "extra_50": 0.0, "extra_100": 0.0, "total_horas": 8.0},
            {"data": "2026-01-12", "entrada": "08:00", "saida": "17:00",
             "almoco_ida": "12:00", "almoco_retorno": "13:00",
             "normal": 8.0, "extra_50": 0.0, "extra_100": 0.0, "total_horas": 8.0},
            {"data": "2026-01-20", "entrada": "08:00", "saida": "17:00",
             "almoco_ida": "12:00", "almoco_retorno": "13:00",
             "normal": 8.0, "extra_50": 0.0, "extra_100": 0.0, "total_horas": 8.0},
        ])

    def test_sem_ferias_nao_altera_ponto(self):
        df_p = self._df_ponto()
        df_f = pd.DataFrame(columns=["data_inicio", "data_fim"])
        resultado = _aplicar_ferias_no_ponto(df_p, df_f)
        assert resultado["entrada"].tolist() == ["08:00", "08:00", "08:00"]
        assert resultado["total_horas"].sum() == 24.0

    def test_ferias_marcam_dias_como_ferias(self):
        df_p = self._df_ponto()
        df_f = pd.DataFrame([{"data_inicio": "2026-01-10", "data_fim": "2026-01-15"}])
        resultado = _aplicar_ferias_no_ponto(df_p, df_f)
        # dia 12 está dentro do período de férias
        assert resultado.loc[resultado["data"] == "2026-01-12", "entrada"].iloc[0] == "FÉRIAS"
        # dia 05 e 20 não estão
        assert resultado.loc[resultado["data"] == "2026-01-05", "entrada"].iloc[0] == "08:00"
        assert resultado.loc[resultado["data"] == "2026-01-20", "entrada"].iloc[0] == "08:00"

    def test_ferias_zeram_horas(self):
        df_p = self._df_ponto()
        df_f = pd.DataFrame([{"data_inicio": "2026-01-10", "data_fim": "2026-01-15"}])
        resultado = _aplicar_ferias_no_ponto(df_p, df_f)
        assert resultado.loc[resultado["data"] == "2026-01-12", "total_horas"].iloc[0] == 0
        assert resultado.loc[resultado["data"] == "2026-01-12", "normal"].iloc[0] == 0

    def test_df_ponto_vazio_retorna_vazio(self):
        df_p = pd.DataFrame()
        df_f = pd.DataFrame([{"data_inicio": "2026-01-01", "data_fim": "2026-01-31"}])
        resultado = _aplicar_ferias_no_ponto(df_p, df_f)
        assert resultado.empty

    def test_df_ferias_com_data_invalida_nao_quebra(self):
        df_p = self._df_ponto()
        df_f = pd.DataFrame([{"data_inicio": "invalido", "data_fim": "invalido"}])
        resultado = _aplicar_ferias_no_ponto(df_p, df_f)
        # não deve quebrar — simplesmente não aplica a máscara inválida
        assert len(resultado) == 3

    def test_ferias_que_cobre_todo_mes(self):
        df_p = self._df_ponto()
        df_f = pd.DataFrame([{"data_inicio": "2026-01-01", "data_fim": "2026-01-31"}])
        resultado = _aplicar_ferias_no_ponto(df_p, df_f)
        assert (resultado["entrada"] == "FÉRIAS").all()
        assert resultado["total_horas"].sum() == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: calcular_metricas_presenca
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularMetricasPresenca:

    def test_df_vazio(self):
        m = _calcular_metricas_presenca(pd.DataFrame())
        assert m == {"total": 0, "trabalhados": 0, "folgas": 0, "ferias": 0}

    def test_apenas_dias_trabalhados(self):
        df = pd.DataFrame([{"entrada": "08:00"}, {"entrada": "07:30"}, {"entrada": "09:00"}])
        m = _calcular_metricas_presenca(df)
        assert m["total"] == 3
        assert m["trabalhados"] == 3
        assert m["folgas"] == 0
        assert m["ferias"] == 0

    def test_mistura_trabalho_folga_ferias(self):
        df = pd.DataFrame([
            {"entrada": "08:00"},
            {"entrada": "FOLGA"},
            {"entrada": "FÉRIAS"},
            {"entrada": "FOLGA"},
            {"entrada": "08:30"},
        ])
        m = _calcular_metricas_presenca(df)
        assert m["total"] == 5
        assert m["trabalhados"] == 2
        assert m["folgas"] == 2
        assert m["ferias"] == 1

    def test_todos_folgas(self):
        df = pd.DataFrame([{"entrada": "FOLGA"}] * 4)
        m = _calcular_metricas_presenca(df)
        assert m["trabalhados"] == 0
        assert m["folgas"] == 4

    def test_case_insensitive(self):
        df = pd.DataFrame([{"entrada": "folga"}, {"entrada": "férias"}])
        m = _calcular_metricas_presenca(df)
        assert m["folgas"] == 1
        assert m["ferias"] == 1


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: converter_str_para_time
# ─────────────────────────────────────────────────────────────────────────────

class TestConverterStrParaTime:

    def test_formato_valido_hhmm(self):
        t = _converter_str_para_time("08:30")
        assert t == time(8, 30)

    def test_folga_retorna_none(self):
        assert _converter_str_para_time("FOLGA") is None

    def test_ferias_retorna_none(self):
        assert _converter_str_para_time("FÉRIAS") is None

    def test_vazio_retorna_none(self):
        assert _converter_str_para_time("") is None

    def test_none_retorna_none(self):
        assert _converter_str_para_time(None) is None

    def test_formato_invalido_retorna_none(self):
        assert _converter_str_para_time("nao-e-hora") is None

    def test_meia_noite(self):
        t = _converter_str_para_time("00:00")
        assert t == time(0, 0)

    def test_fim_do_dia(self):
        t = _converter_str_para_time("23:59")
        assert t == time(23, 59)


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _carregar_registros_funcionario (via mock do banco)
# ─────────────────────────────────────────────────────────────────────────────

class TestCarregarRegistrosFuncionario:

    def test_retorna_dataframe_com_registros(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO registros (nome, data, entrada, saida, total_horas) "
            "VALUES (?, ?, ?, ?, ?)",
            ("JOAO", "2026-03-01", "08:00", "17:00", 8.0),
        )
        mem_conn.commit()

        with patch("utils.db.get_connection", conn_ctx):
            from abas.relatorios import _carregar_registros_funcionario
            _carregar_registros_funcionario.clear()  # limpa cache Streamlit
            df = _carregar_registros_funcionario("JOAO")

        assert not df.empty
        assert df.iloc[0]["nome"] == "JOAO"

    def test_funcionario_inexistente_retorna_vazio(self, mem_conn, conn_ctx):
        with patch("utils.db.get_connection", conn_ctx):
            from abas.relatorios import _carregar_registros_funcionario
            _carregar_registros_funcionario.clear()
            df = _carregar_registros_funcionario("NAOEXISTE")

        assert df.empty

    def test_banco_inacessivel_retorna_vazio(self):
        with patch("utils.db.get_connection", side_effect=Exception("banco offline")):
            from abas.relatorios import _carregar_registros_funcionario
            _carregar_registros_funcionario.clear()
            df = _carregar_registros_funcionario("QUALQUER")

        assert df.empty


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _carregar_ferias_funcionario
# ─────────────────────────────────────────────────────────────────────────────

class TestCarregarFeriasFuncionario:

    def test_retorna_ferias_do_funcionario(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("MARIA", "2026-02-01", "2026-02-28"),
        )
        mem_conn.commit()

        with patch("utils.db.get_connection", conn_ctx):
            from abas.relatorios import _carregar_ferias_funcionario
            _carregar_ferias_funcionario.clear()
            df = _carregar_ferias_funcionario("MARIA")

        assert len(df) == 1
        assert df.iloc[0]["data_inicio"] == "2026-02-01"

    def test_sem_ferias_retorna_vazio(self, mem_conn, conn_ctx):
        with patch("utils.db.get_connection", conn_ctx):
            from abas.relatorios import _carregar_ferias_funcionario
            _carregar_ferias_funcionario.clear()
            df = _carregar_ferias_funcionario("SEMFERIAS")

        assert df.empty
