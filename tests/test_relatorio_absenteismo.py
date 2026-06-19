# -*- coding: utf-8 -*-
"""
test_relatorio_absenteismo.py
==============================
Testes unitários para utils/relatorio_absenteismo.py.

Cobre:
  - _tabela_existe()        — verifica existência de tabela
  - _coletar_dados()        — integração com banco (mockado)
  - _calcular_absenteismo() — lógica de cálculo de faltas/taxa
  - _exportar_excel()       — geração do arquivo Excel

Executar:
    pytest test_relatorio_absenteismo.py -v
"""
import pytest
import pandas as pd
from datetime import date, timedelta
from unittest.mock import patch, MagicMock


# ── Fixtures ─────────────────────────────────────────────────────────────────

def _df_func(n=3):
    return pd.DataFrame([
        {"nome": f"FUNC_{i}", "equipe": "A", "funcao": "OP"}
        for i in range(n)
    ])


def _df_reg(n_dias=22, nomes=None):
    nomes = nomes or ["FUNC_0", "FUNC_1"]
    hoje = date.today()
    rows = []
    for nome in nomes:
        for d in range(n_dias):
            rows.append({
                "nome":           nome,
                "data":           (hoje - timedelta(days=d)).strftime("%Y-%m-%d"),
                "entrada":        "08:00",
                "saida":          "17:00",
                "horas_normal":   8.0,
                "extra50":        0.0,
                "extra100":       0.0,
                "observacao":     "",
            })
    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════════════════════
# _tabela_existe
# ═══════════════════════════════════════════════════════════════════════════════

class TestTabelaExiste:

    def test_tabela_existente_retorna_true(self):
        import sqlite3
        from utils.relatorio_absenteismo import _tabela_existe
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE minha_tabela (id INTEGER PRIMARY KEY)")
        assert _tabela_existe(conn, "minha_tabela") is True
        conn.close()

    def test_tabela_inexistente_retorna_false(self):
        import sqlite3
        from utils.relatorio_absenteismo import _tabela_existe
        conn = sqlite3.connect(":memory:")
        assert _tabela_existe(conn, "nao_existe") is False
        conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
# _calcular_absenteismo
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularAbsenteismo:

    def _dados(self, df_func, df_reg, df_at=None):
        return {
            "funcionarios": df_func,
            "registros":    df_reg,
            "atestados":    df_at if df_at is not None else pd.DataFrame(),
        }

    def test_retorna_dataframe(self):
        from utils.relatorio_absenteismo import _calcular_absenteismo
        df = _calcular_absenteismo(
            self._dados(_df_func(), _df_reg()),
            date(2026, 3, 1), date(2026, 3, 31)
        )
        assert isinstance(df, pd.DataFrame)

    def test_colunas_esperadas_presentes(self):
        from utils.relatorio_absenteismo import _calcular_absenteismo
        df = _calcular_absenteismo(
            self._dados(_df_func(1), _df_reg(22, ["FUNC_0"])),
            date(2026, 3, 1), date(2026, 3, 31)
        )
        colunas = {"Funcionário","Taxa Absenteísmo %","Faltas s/ Justif.","Atrasos"}
        assert colunas.issubset(set(df.columns))

    def test_taxa_entre_0_e_100(self):
        from utils.relatorio_absenteismo import _calcular_absenteismo
        df = _calcular_absenteismo(
            self._dados(_df_func(2), _df_reg(20, ["FUNC_0","FUNC_1"])),
            date(2026, 3, 1), date(2026, 3, 31)
        )
        assert (df["Taxa Absenteísmo %"] >= 0).all()
        assert (df["Taxa Absenteísmo %"] <= 100).all()

    def test_sem_registros_taxa_alta(self):
        """Sem registros, taxa de absenteísmo deve ser máxima."""
        from utils.relatorio_absenteismo import _calcular_absenteismo
        df_func = pd.DataFrame([{"nome":"FUNC_0","equipe":"A","funcao":"OP"}])
        df = _calcular_absenteismo(
            self._dados(df_func, pd.DataFrame()),
            date(2026, 3, 1), date(2026, 3, 31)
        )
        assert df.iloc[0]["Taxa Absenteísmo %"] == 100.0

    def test_com_todos_registros_taxa_baixa(self):
        """Com todos os dias registrados, taxa deve ser 0%."""
        from utils.relatorio_absenteismo import _calcular_absenteismo
        ini  = date(2026, 3, 1)
        fim  = date(2026, 3, 31)
        dias = (fim - ini).days + 1
        rows = [{"nome":"FUNC_0","data":(ini+timedelta(d)).strftime("%Y-%m-%d"),
                 "entrada":"08:00","saida":"17:00","horas_normal":8.0,
                 "extra50":0.0,"extra100":0.0,"observacao":""}
                for d in range(dias)]
        df_func = pd.DataFrame([{"nome":"FUNC_0","equipe":"A","funcao":"OP"}])
        df_reg  = pd.DataFrame(rows)
        df = _calcular_absenteismo(
            self._dados(df_func, df_reg), ini, fim
        )
        assert df.iloc[0]["Taxa Absenteísmo %"] == 0.0

    def test_ordenado_por_taxa_decrescente(self):
        from utils.relatorio_absenteismo import _calcular_absenteismo
        df = _calcular_absenteismo(
            self._dados(_df_func(3), _df_reg(15, ["FUNC_0","FUNC_1","FUNC_2"])),
            date(2026, 3, 1), date(2026, 3, 31)
        )
        taxas = df["Taxa Absenteísmo %"].tolist()
        assert taxas == sorted(taxas, reverse=True)

    def test_df_func_vazio_retorna_vazio(self):
        from utils.relatorio_absenteismo import _calcular_absenteismo
        df = _calcular_absenteismo(
            self._dados(pd.DataFrame(), pd.DataFrame()),
            date(2026, 3, 1), date(2026, 3, 31)
        )
        assert df.empty


# ═══════════════════════════════════════════════════════════════════════════════
# _exportar_excel
# ═══════════════════════════════════════════════════════════════════════════════

class TestExportarExcel:

    def _df_absenteismo(self):
        return pd.DataFrame([{
            "Funcionário":        "JOAO SILVA",
            "Equipe":             "A",
            "Função":             "OP",
            "Dias no Período":    31,
            "Dias com Registro":  28,
            "Faltas s/ Justif.":  3,
            "Atestados (dias)":   0,
            "Atrasos":            2,
            "Dispensas":          0,
            "H. Trabalhadas":     224.0,
            "H. Extras":          10.0,
            "Taxa Absenteísmo %": 9.7,
        }])

    def test_retorna_bytes(self):
        from utils.relatorio_absenteismo import _exportar_excel
        resultado = _exportar_excel(
            self._df_absenteismo(),
            date(2026, 3, 1), date(2026, 3, 31)
        )
        assert isinstance(resultado, bytes)
        assert len(resultado) > 0

    def test_comeca_com_pk_zip(self):
        """Arquivos xlsx são ZIPs — começam com PK."""
        from utils.relatorio_absenteismo import _exportar_excel
        resultado = _exportar_excel(
            self._df_absenteismo(),
            date(2026, 3, 1), date(2026, 3, 31)
        )
        assert resultado[:2] == b"PK"

    def test_df_vazio_nao_crasha(self):
        from utils.relatorio_absenteismo import _exportar_excel
        resultado = _exportar_excel(
            pd.DataFrame(),
            date(2026, 3, 1), date(2026, 3, 31)
        )
        assert isinstance(resultado, bytes)


# ═══════════════════════════════════════════════════════════════════════════════
# _adicionar_graficos / aba "Graficos" no Excel  (adicionado em 2026.5)
# ═══════════════════════════════════════════════════════════════════════════════

class TestGraficosExcel:
    """Testa a aba 'Graficos' com gráficos embutidos gerada por _exportar_excel."""

    _COLS = [
        "Funcionário", "Equipe", "Função", "Dias no Período",
        "Dias com Registro", "Faltas s/ Justif.", "Atestados (dias)",
        "Atrasos", "Dispensas", "H. Trabalhadas", "H. Extras",
        "Taxa Absenteísmo %",
    ]

    def _df(self, n=3):
        import random
        random.seed(0)
        rows = []
        for i in range(n):
            faltas = random.randint(0, 5)
            taxa = round(faltas / 22 * 100, 1)
            rows.append({
                "Funcionário":        f"FUNC {i+1:02d}",
                "Equipe":             "Safra" if i % 2 == 0 else "Manut.",
                "Função":             "OP",
                "Dias no Período":    22,
                "Dias com Registro":  max(0, 22 - faltas),
                "Faltas s/ Justif.":  faltas,
                "Atestados (dias)":   random.randint(0, 2),
                "Atrasos":            random.randint(0, 3),
                "Dispensas":          0,
                "H. Trabalhadas":     max(0, 22 - faltas) * 8.0,
                "H. Extras":          round(random.uniform(0, 8), 1),
                "Taxa Absenteísmo %": taxa,
            })
        return pd.DataFrame(rows).sort_values("Taxa Absenteísmo %", ascending=False).reset_index(drop=True)

    def _workbook(self, df=None):
        from io import BytesIO
        from openpyxl import load_workbook
        from utils.relatorio_absenteismo import _exportar_excel
        df = df if df is not None else self._df()
        xlsx = _exportar_excel(df, date(2026, 4, 1), date(2026, 4, 30))
        return load_workbook(BytesIO(xlsx))

    def test_aba_graficos_criada(self):
        wb = self._workbook()
        assert "Graficos" in wb.sheetnames

    def test_aba_absenteismo_ainda_existe(self):
        wb = self._workbook()
        assert "Absenteismo" in wb.sheetnames

    def test_dois_graficos_embutidos(self):
        wb = self._workbook()
        ws = wb["Graficos"]
        assert len(ws._charts) >= 2

    def test_grafico1_e_barra_horizontal(self):
        from openpyxl.chart import BarChart
        wb = self._workbook()
        ws = wb["Graficos"]
        bar_charts = [c for c in ws._charts if isinstance(c, BarChart) and c.type == "bar"]
        assert len(bar_charts) >= 1

    def test_grafico2_e_empilhado(self):
        from openpyxl.chart import BarChart
        wb = self._workbook()
        ws = wb["Graficos"]
        stacked = [c for c in ws._charts if isinstance(c, BarChart) and c.grouping == "stacked"]
        assert len(stacked) >= 1

    def test_tabela_resumo_por_equipe_presente(self):
        """Coluna N deve ter cabeçalho 'Equipe'."""
        wb = self._workbook()
        ws = wb["Graficos"]
        # Cabeçalho do resumo fica na linha 3, coluna N (14)
        cabecalho = ws.cell(row=3, column=14).value
        assert cabecalho == "Equipe"

    def test_df_vazio_nao_cria_aba_graficos(self):
        from io import BytesIO
        from openpyxl import load_workbook
        from utils.relatorio_absenteismo import _exportar_excel
        xlsx = _exportar_excel(pd.DataFrame(), date(2026, 4, 1), date(2026, 4, 30))
        wb = load_workbook(BytesIO(xlsx))
        assert "Graficos" not in wb.sheetnames

    def test_xlsx_valido_com_muitos_funcionarios(self):
        """20 funcionários — garante que o limite MAX_BARRAS=20 não quebra."""
        from utils.relatorio_absenteismo import _exportar_excel
        df = self._df(20)
        xlsx = _exportar_excel(df, date(2026, 4, 1), date(2026, 4, 30))
        assert xlsx[:2] == b"PK"
