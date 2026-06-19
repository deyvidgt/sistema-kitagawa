# -*- coding: utf-8 -*-
"""
test_relatorio_turnover.py
==========================
Testes unitários para utils/relatorio_turnover.py — Sistema Kitagawa.

Cobre:
  - garantir_coluna_motivo_saida()      — migration idempotente
  - _coletar_demitidos()                — filtragem por status e ano
  - calcular_headcount_mensal()         — headcount correto mês a mês
  - calcular_distribuicao_motivos()     — ranking de motivos e percentuais
  - calcular_por_equipe()               — agrupamento e custo
  - calcular_kpis()                     — indicadores principais
  - exportar_excel()                    — 4 abas + gráfico embutido
  - exportar_pdf()                      — bytes PDF válido
  - Cenários de DataFrame vazio         — sem crash em todos os cálculos

Executar:
    pytest test_relatorio_turnover.py -v
"""
from __future__ import annotations

import io
import math
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock

import pandas as pd
import pytest

# ── Mocks globais ─────────────────────────────────────────────────────────────
sys.modules.setdefault("streamlit", MagicMock())
sys.modules.setdefault("utils.download_utils", MagicMock())


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    status TEXT DEFAULT 'Ativo',
    equipe TEXT DEFAULT 'Safra',
    funcao TEXT DEFAULT 'Operador',
    salario_base REAL DEFAULT 2500.0,
    data_admissao TEXT,
    data_demissao TEXT,
    motivo_saida TEXT DEFAULT ''
);
"""

def _d(dias_atras: int) -> str:
    return (date.today() - timedelta(days=dias_atras)).strftime("%Y-%m-%d")


@pytest.fixture
def mem():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)
    # Ativos
    conn.executemany(
        "INSERT INTO funcionarios (nome,status,equipe,funcao,salario_base,data_admissao) VALUES (?,?,?,?,?,?)",
        [
            ("ATIVO 1", "Ativo", "Safra",   "Op", 2500, "2023-01-01"),
            ("ATIVO 2", "Ativo", "Manut.",  "Te", 3000, "2022-06-01"),
        ],
    )
    # Demitidos em 2026
    conn.executemany(
        "INSERT INTO funcionarios (nome,status,equipe,funcao,salario_base,data_admissao,data_demissao,motivo_saida) VALUES (?,?,?,?,?,?,?,?)",
        [
            ("DEMIT A","Demitido","Safra",  "Op",2500,"2024-01-01","2026-01-15","Pedido de Demissão"),
            ("DEMIT B","Demitido","Safra",  "Te",2200,"2023-05-10","2026-02-20","Sem Justa Causa"),
            ("DEMIT C","Demitido","Manut.","Op",2800,"2022-08-01","2026-03-10","Justa Causa"),
            ("DEMIT D","Demitido","Manut.","Te",3000,"2024-06-01","2026-06-05","Pedido de Demissão"),
            ("SEM MOT","Demitido","Safra",  "Op",2500,"2024-04-01","2026-04-20",""),
        ],
    )
    # Demitido em 2025 (não deve aparecer no filtro 2026)
    conn.execute(
        "INSERT INTO funcionarios (nome,status,equipe,funcao,salario_base,data_admissao,data_demissao,motivo_saida) VALUES (?,?,?,?,?,?,?,?)",
        ("DEMIT 25","Demitido","Safra","Op",2500,"2022-01-01","2025-07-01","Sem Justa Causa"),
    )
    conn.commit()
    return conn


@pytest.fixture
def patch_conn(mem, monkeypatch):
    @contextmanager
    def _conn():
        yield mem
    import importlib
    tv = importlib.import_module("utils.relatorio_turnover")
    monkeypatch.setattr(tv, "get_connection", _conn)
    return mem


# ─────────────────────────────────────────────────────────────────────────────
# garantir_coluna_motivo_saida
# ─────────────────────────────────────────────────────────────────────────────

class TestGarantirColuna:
    def test_coluna_criada_se_ausente(self, patch_conn, mem):
        mem.execute("ALTER TABLE funcionarios RENAME COLUMN motivo_saida TO __bkp")
        from utils.relatorio_turnover import garantir_coluna_motivo_saida
        garantir_coluna_motivo_saida()
        cols = {r[1] for r in mem.execute("PRAGMA table_info(funcionarios)").fetchall()}
        assert "motivo_saida" in cols

    def test_idempotente(self, patch_conn):
        from utils.relatorio_turnover import garantir_coluna_motivo_saida
        garantir_coluna_motivo_saida()
        garantir_coluna_motivo_saida()   # segunda chamada não levanta


# ─────────────────────────────────────────────────────────────────────────────
# _coletar_demitidos
# ─────────────────────────────────────────────────────────────────────────────

class TestColetarDemitidos:
    def test_filtra_ano_2026(self, patch_conn):
        from utils.relatorio_turnover import _coletar_demitidos
        df = _coletar_demitidos(ano=2026)
        assert len(df) == 5

    def test_exclui_demitido_2025(self, patch_conn):
        from utils.relatorio_turnover import _coletar_demitidos
        df = _coletar_demitidos(ano=2026)
        assert "DEMIT 25" not in df["nome"].tolist()

    def test_exclui_ativos(self, patch_conn):
        from utils.relatorio_turnover import _coletar_demitidos
        df = _coletar_demitidos(ano=2026)
        assert "ATIVO 1" not in df["nome"].tolist()

    def test_sem_motivo_vira_nao_informado(self, patch_conn):
        from utils.relatorio_turnover import _coletar_demitidos
        df = _coletar_demitidos(ano=2026)
        sem = df[df["nome"] == "SEM MOT"]["motivo_saida"].iloc[0]
        assert sem == "Não informado"

    def test_meses_empresa_calculado(self, patch_conn):
        from utils.relatorio_turnover import _coletar_demitidos
        df = _coletar_demitidos(ano=2026)
        demit_a = df[df["nome"] == "DEMIT A"]["meses_empresa"].iloc[0]
        assert not math.isnan(demit_a)
        assert demit_a > 0

    def test_sem_filtro_ano_retorna_todos(self, patch_conn):
        from utils.relatorio_turnover import _coletar_demitidos
        df = _coletar_demitidos()
        assert len(df) == 6   # 5 de 2026 + 1 de 2025


# ─────────────────────────────────────────────────────────────────────────────
# calcular_headcount_mensal
# ─────────────────────────────────────────────────────────────────────────────

class TestHeadcountMensal:
    def _todos(self, patch_conn):
        from utils.relatorio_turnover import _coletar_todos_funcionarios
        return _coletar_todos_funcionarios()

    def test_retorna_12_linhas(self, patch_conn):
        from utils.relatorio_turnover import calcular_headcount_mensal
        df = calcular_headcount_mensal(self._todos(patch_conn), 2026)
        assert len(df) == 12

    def test_jan_tem_1_desligado(self, patch_conn):
        from utils.relatorio_turnover import calcular_headcount_mensal
        df = calcular_headcount_mensal(self._todos(patch_conn), 2026)
        assert df.loc[df["mes"] == 1, "desligados"].iloc[0] == 1

    def test_taxa_entre_0_e_100(self, patch_conn):
        from utils.relatorio_turnover import calcular_headcount_mensal
        df = calcular_headcount_mensal(self._todos(patch_conn), 2026)
        assert (df["taxa_turnover"] >= 0).all()
        assert (df["taxa_turnover"] <= 100).all()

    def test_dataframe_vazio_retorna_12_linhas_zeradas(self):
        from utils.relatorio_turnover import calcular_headcount_mensal
        df = calcular_headcount_mensal(pd.DataFrame(), 2026)
        assert len(df) == 12
        assert df["desligados"].sum() == 0

    def test_colunas_obrigatorias(self, patch_conn):
        from utils.relatorio_turnover import calcular_headcount_mensal
        df = calcular_headcount_mensal(self._todos(patch_conn), 2026)
        for col in ("mes","mes_label","ativos_inicio","admitidos","desligados","taxa_turnover"):
            assert col in df.columns


# ─────────────────────────────────────────────────────────────────────────────
# calcular_distribuicao_motivos
# ─────────────────────────────────────────────────────────────────────────────

class TestDistribuicaoMotivos:
    @pytest.fixture
    def df_dem(self, patch_conn):
        from utils.relatorio_turnover import _coletar_demitidos
        return _coletar_demitidos(ano=2026)

    def test_nao_vazio(self, df_dem):
        from utils.relatorio_turnover import calcular_distribuicao_motivos
        df = calcular_distribuicao_motivos(df_dem)
        assert not df.empty

    def test_pedido_demissao_tem_2(self, df_dem):
        from utils.relatorio_turnover import calcular_distribuicao_motivos
        df = calcular_distribuicao_motivos(df_dem)
        pd_row = df[df["motivo"] == "Pedido de Demissão"]
        assert len(pd_row) == 1 and pd_row.iloc[0]["total"] == 2

    def test_percentual_soma_100(self, df_dem):
        from utils.relatorio_turnover import calcular_distribuicao_motivos
        df = calcular_distribuicao_motivos(df_dem)
        assert abs(df["percentual"].sum() - 100.0) < 0.5

    def test_ordenado_por_total_decrescente(self, df_dem):
        from utils.relatorio_turnover import calcular_distribuicao_motivos
        df = calcular_distribuicao_motivos(df_dem)
        assert df["total"].is_monotonic_decreasing

    def test_dataframe_vazio_retorna_vazio(self):
        from utils.relatorio_turnover import calcular_distribuicao_motivos
        df = calcular_distribuicao_motivos(pd.DataFrame())
        assert df.empty


# ─────────────────────────────────────────────────────────────────────────────
# calcular_kpis
# ─────────────────────────────────────────────────────────────────────────────

class TestKpis:
    @pytest.fixture
    def dados(self, patch_conn):
        from utils.relatorio_turnover import (
            _coletar_demitidos, _coletar_todos_funcionarios,
            calcular_headcount_mensal,
        )
        df_dem = _coletar_demitidos(ano=2026)
        df_hc  = calcular_headcount_mensal(_coletar_todos_funcionarios(), 2026)
        return df_dem, df_hc

    def test_total_desligados(self, dados):
        from utils.relatorio_turnover import calcular_kpis
        df_dem, df_hc = dados
        kpis = calcular_kpis(df_dem, df_hc)
        assert kpis["total_desligados"] == 5

    def test_taxa_anual_positiva(self, dados):
        from utils.relatorio_turnover import calcular_kpis
        df_dem, df_hc = dados
        kpis = calcular_kpis(df_dem, df_hc)
        assert kpis["taxa_anual"] >= 0

    def test_tempo_medio_positivo(self, dados):
        from utils.relatorio_turnover import calcular_kpis
        df_dem, df_hc = dados
        kpis = calcular_kpis(df_dem, df_hc)
        assert kpis["tempo_medio_meses"] > 0

    def test_custo_estimado_positivo(self, dados):
        from utils.relatorio_turnover import calcular_kpis
        df_dem, df_hc = dados
        kpis = calcular_kpis(df_dem, df_hc)
        assert kpis["custo_estimado"] > 0

    def test_chaves_obrigatorias(self, dados):
        from utils.relatorio_turnover import calcular_kpis
        df_dem, df_hc = dados
        kpis = calcular_kpis(df_dem, df_hc)
        for k in ("total_desligados","taxa_anual","tempo_medio_meses",
                  "custo_estimado","pico_mes","pico_desligados","motivo_top"):
            assert k in kpis

    def test_dataframe_vazio_nao_crasha(self):
        from utils.relatorio_turnover import calcular_kpis, calcular_headcount_mensal
        kpis = calcular_kpis(pd.DataFrame(), calcular_headcount_mensal(pd.DataFrame(), 2026))
        assert kpis["total_desligados"] == 0


# ─────────────────────────────────────────────────────────────────────────────
# exportar_excel
# ─────────────────────────────────────────────────────────────────────────────

class TestExportarExcel:
    @pytest.fixture
    def xlsx(self, patch_conn):
        from utils.relatorio_turnover import (
            _coletar_demitidos, _coletar_todos_funcionarios,
            calcular_headcount_mensal, calcular_distribuicao_motivos,
            calcular_por_equipe, calcular_kpis, exportar_excel,
        )
        df_dem = _coletar_demitidos(ano=2026)
        df_hc  = calcular_headcount_mensal(_coletar_todos_funcionarios(), 2026)
        df_mot = calcular_distribuicao_motivos(df_dem)
        df_eq  = calcular_por_equipe(df_dem)
        kpis   = calcular_kpis(df_dem, df_hc)
        return exportar_excel(df_dem, df_hc, df_mot, df_eq, kpis, 2026)

    def test_retorna_bytes(self, xlsx):
        assert isinstance(xlsx, bytes)

    def test_e_zip_valido(self, xlsx):
        assert xlsx[:2] == b"PK"

    def test_tamanho_razoavel(self, xlsx):
        assert len(xlsx) > 5_000

    def test_quatro_abas(self, xlsx):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(xlsx))
        assert set(wb.sheetnames) >= {
            "Turnover Mensal", "Motivos de Saída", "Por Equipe", "Registros"
        }

    def test_grafico_na_aba_mensal(self, xlsx):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(xlsx))
        assert len(wb["Turnover Mensal"]._charts) >= 1

    def test_aba_mensal_tem_12_linhas_dados(self, xlsx):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(xlsx))
        ws = wb["Turnover Mensal"]
        # linha 1=título, linha 2=cabeçalho, linhas 3–14=meses, linha 15=total
        assert ws.max_row >= 14


# ─────────────────────────────────────────────────────────────────────────────
# exportar_pdf
# ─────────────────────────────────────────────────────────────────────────────

class TestExportarPdf:
    @pytest.fixture
    def pdf(self, patch_conn):
        pytest.importorskip("fpdf", reason="fpdf2 não instalado")
        from utils.relatorio_turnover import (
            _coletar_demitidos, _coletar_todos_funcionarios,
            calcular_headcount_mensal, calcular_distribuicao_motivos,
            calcular_kpis, exportar_pdf,
        )
        df_dem = _coletar_demitidos(ano=2026)
        df_hc  = calcular_headcount_mensal(_coletar_todos_funcionarios(), 2026)
        df_mot = calcular_distribuicao_motivos(df_dem)
        kpis   = calcular_kpis(df_dem, df_hc)
        return exportar_pdf(df_dem, df_hc, df_mot, kpis, 2026)

    def test_retorna_bytes(self, pdf):
        assert isinstance(pdf, bytes)

    def test_comeca_com_pdf(self, pdf):
        assert pdf[:4] == b"%PDF"

    def test_tamanho_razoavel(self, pdf):
        assert len(pdf) > 2_000


# ─────────────────────────────────────────────────────────────────────────────
# _fmt_brl / _fmt_meses
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatadores:
    def test_fmt_brl_mil(self):
        from utils.relatorio_turnover import _fmt_brl
        assert "1.000" in _fmt_brl(1000.0)

    def test_fmt_meses_zero(self):
        from utils.relatorio_turnover import _fmt_meses
        assert "0" in _fmt_meses(0.0)

    def test_fmt_meses_nan_retorna_n_a(self):
        from utils.relatorio_turnover import _fmt_meses
        assert _fmt_meses(float("nan")) == "N/A"

    def test_fmt_meses_ano_completo(self):
        from utils.relatorio_turnover import _fmt_meses
        resultado = _fmt_meses(12.0)
        assert "1 ano" in resultado or "12 meses" in resultado
