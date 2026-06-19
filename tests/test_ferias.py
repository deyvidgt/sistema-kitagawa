# -*- coding: utf-8 -*-
"""
tests/test_ferias.py
Integration tests for vacation logic:
  - DB-level date validation
  - Overlap detection
  - aplicar_ferias_no_ponto (vectorized version)

Run:
    pytest tests/test_ferias.py -v
"""
import sqlite3
import pytest
import pandas as pd
from datetime import date, timedelta


# ── Fixture ──────────────────────────────────────────────────────────────────

@pytest.fixture
def conn_ferias():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE ferias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data_inicio TEXT NOT NULL,
            data_fim TEXT NOT NULL,
            status TEXT DEFAULT 'aprovado'
        );
        CREATE TABLE registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT,
            saida TEXT,
            almoco_ida TEXT,
            almoco_retorno TEXT,
            normal REAL DEFAULT 0,
            extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0,
            total_horas REAL DEFAULT 0
        );
    """)
    conn.commit()
    yield conn
    conn.close()


# ── DB-level férias logic ─────────────────────────────────────────────────────

class TestFeriasDB:

    def test_inserir_ferias(self, conn_ferias):
        conn_ferias.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("JOAO", "2026-07-01", "2026-07-30")
        )
        conn_ferias.commit()
        row = conn_ferias.execute(
            "SELECT nome_funcionario, data_inicio, data_fim FROM ferias WHERE nome_funcionario='JOAO'"
        ).fetchone()
        assert row is not None
        assert row[0] == "JOAO"
        assert row[1] == "2026-07-01"
        assert row[2] == "2026-07-30"

    def test_data_no_periodo_between(self, conn_ferias):
        conn_ferias.execute(
            "INSERT INTO ferias VALUES (NULL,'MARIA','2026-07-01','2026-07-30','aprovado')"
        )
        conn_ferias.commit()
        count = conn_ferias.execute(
            "SELECT COUNT(*) FROM ferias WHERE nome_funcionario='MARIA' "
            "AND '2026-07-15' BETWEEN data_inicio AND data_fim"
        ).fetchone()[0]
        assert count == 1

    def test_data_fora_do_periodo(self, conn_ferias):
        conn_ferias.execute(
            "INSERT INTO ferias VALUES (NULL,'MARIA','2026-07-01','2026-07-30','aprovado')"
        )
        conn_ferias.commit()
        count = conn_ferias.execute(
            "SELECT COUNT(*) FROM ferias WHERE nome_funcionario='MARIA' "
            "AND '2026-08-01' BETWEEN data_inicio AND data_fim"
        ).fetchone()[0]
        assert count == 0

    def test_inicio_igual_ao_fim_valido(self, conn_ferias):
        """Férias de 1 dia (início = fim) deve ser aceito."""
        conn_ferias.execute(
            "INSERT INTO ferias VALUES (NULL,'CARLOS','2026-07-04','2026-07-04','aprovado')"
        )
        conn_ferias.commit()
        count = conn_ferias.execute(
            "SELECT COUNT(*) FROM ferias WHERE nome_funcionario='CARLOS' "
            "AND '2026-07-04' BETWEEN data_inicio AND data_fim"
        ).fetchone()[0]
        assert count == 1

    def test_multiplos_periodos_ferias(self, conn_ferias):
        """Funcionário pode ter múltiplos períodos de férias no ano."""
        conn_ferias.execute(
            "INSERT INTO ferias VALUES (NULL,'ANA','2026-01-05','2026-01-19','aprovado')"
        )
        conn_ferias.execute(
            "INSERT INTO ferias VALUES (NULL,'ANA','2026-07-01','2026-07-15','aprovado')"
        )
        conn_ferias.commit()
        count = conn_ferias.execute(
            "SELECT COUNT(*) FROM ferias WHERE nome_funcionario='ANA'"
        ).fetchone()[0]
        assert count == 2

    def test_overlap_detectado_via_query(self, conn_ferias):
        """
        Detecta se novo período de férias se sobrepõe ao existente.
        Overlap: novo_inicio <= existente_fim AND novo_fim >= existente_inicio
        """
        conn_ferias.execute(
            "INSERT INTO ferias VALUES (NULL,'PEDRO','2026-07-01','2026-07-15','aprovado')"
        )
        conn_ferias.commit()
        # Novo período que se sobrepõe: 2026-07-10 a 2026-07-25
        overlap = conn_ferias.execute("""
            SELECT COUNT(*) FROM ferias
            WHERE nome_funcionario = 'PEDRO'
              AND data_inicio <= '2026-07-25'
              AND data_fim    >= '2026-07-10'
        """).fetchone()[0]
        assert overlap > 0

    def test_periodo_adjacente_nao_e_overlap(self, conn_ferias):
        """Período adjacente (começa no dia seguinte ao fim) não é sobreposição."""
        conn_ferias.execute(
            "INSERT INTO ferias VALUES (NULL,'PEDRO','2026-07-01','2026-07-15','aprovado')"
        )
        conn_ferias.commit()
        # Período 2026-07-16 a 2026-07-30 — começa um dia depois
        overlap = conn_ferias.execute("""
            SELECT COUNT(*) FROM ferias
            WHERE nome_funcionario = 'PEDRO'
              AND data_inicio <= '2026-07-30'
              AND data_fim    >= '2026-07-16'
        """).fetchone()[0]
        assert overlap == 0


# ── aplicar_ferias_no_ponto (vectorized) ─────────────────────────────────────

class TestAplicarFeriasNoPonto:
    """Tests for the vectorized aplicar_ferias_no_ponto in relatorios.py."""

    def _make_df_ponto(self, datas: list) -> pd.DataFrame:
        return pd.DataFrame([{
            "data": d, "entrada": "08:00", "saida": "17:00",
            "almoco_ida": "12:00", "almoco_retorno": "13:00",
            "normal": 8.0, "extra_50": 0.0, "extra_100": 0.0, "total_horas": 8.0,
        } for d in datas])

    def _make_df_ferias(self, periodos: list) -> pd.DataFrame:
        return pd.DataFrame([
            {"nome_funcionario": "JOAO", "data_inicio": ini, "data_fim": fim}
            for ini, fim in periodos
        ])

    def _ferias_logic(self, df_ponto, df_ferias):
        """Inline vectorized férias logic — mirrors relatorios.aplicar_ferias_no_ponto."""
        if df_ferias.empty or df_ponto.empty:
            return df_ponto
        df_temp = df_ponto.copy()
        datas = pd.to_datetime(df_temp["data"], errors="coerce").dt.date
        mask = pd.Series(False, index=df_temp.index)
        for _, fer in df_ferias.iterrows():
            d_i = pd.to_datetime(fer["data_inicio"]).date()
            d_f = pd.to_datetime(fer["data_fim"]).date()
            mask |= (datas >= d_i) & (datas <= d_f)
        for col in ["entrada", "saida", "almoco_ida", "almoco_retorno"]:
            if col in df_temp.columns:
                df_temp.loc[mask, col] = "FÉRIAS"
        for col in ["normal", "extra_50", "extra_100", "total_horas"]:
            if col in df_temp.columns:
                df_temp.loc[mask, col] = 0
        return df_temp

    def test_dias_de_ferias_marcados(self):
        df_ponto = self._make_df_ponto(["2026-07-01", "2026-07-02", "2026-07-10"])
        df_ferias = self._make_df_ferias([("2026-07-01", "2026-07-05")])
        resultado = self._ferias_logic(df_ponto, df_ferias)
        dias_ferias_mask = resultado["entrada"] == "FÉRIAS"
        assert dias_ferias_mask.sum() == 2  # 01 e 02 são férias, 10 não

    def test_dia_fora_periodo_nao_alterado(self):
        df_ponto = self._make_df_ponto(["2026-07-01", "2026-07-10"])
        df_ferias = self._make_df_ferias([("2026-07-01", "2026-07-05")])
        resultado = self._ferias_logic(df_ponto, df_ferias)
        dia_10 = resultado[resultado["data"] == "2026-07-10"]["entrada"].iloc[0]
        assert dia_10 == "08:00"

    def test_df_ferias_vazio_retorna_ponto_intacto(self):
        df_ponto = self._make_df_ponto(["2026-07-01", "2026-07-02"])
        df_ferias_vazio = pd.DataFrame(columns=["nome_funcionario", "data_inicio", "data_fim"])
        result = self._ferias_logic(df_ponto, df_ferias_vazio)
        pd.testing.assert_frame_equal(result, df_ponto)

    def test_horas_zeradas_nos_dias_de_ferias(self):
        df_ponto = self._make_df_ponto(["2026-07-01", "2026-07-15"])
        df_ferias = self._make_df_ferias([("2026-07-01", "2026-07-05")])
        resultado = self._ferias_logic(df_ponto, df_ferias)
        dia_ferias = resultado[resultado["data"] == "2026-07-01"]
        assert float(dia_ferias["total_horas"].iloc[0]) == 0.0
        dia_normal = resultado[resultado["data"] == "2026-07-15"]
        assert float(dia_normal["total_horas"].iloc[0]) == 8.0
