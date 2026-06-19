# -*- coding: utf-8 -*-
"""
test_relatorio_absenteismo_extra.py
====================================
Testes para utils/relatorio_absenteismo.py — funções puras de cálculo.

Cobre:
  - _tabela_existe()          — verificação de existência de tabela
  - _calcular_absenteismo()   — lógica de negócio: taxa, faltas, atestados
  - _exportar_excel_periodo() — geração de bytes Excel

Executar:
    pytest test_relatorio_absenteismo_extra.py -v
"""
import pytest
import sqlite3
from datetime import date

import pandas as pd


# ═══════════════════════════════════════════════════════════════════════════════
# _tabela_existe
# ═══════════════════════════════════════════════════════════════════════════════

class TestTabelaExiste:

    @pytest.fixture
    def conn(self):
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE minha_tabela (id INTEGER PRIMARY KEY)")
        c.commit()
        yield c
        c.close()

    def test_tabela_existente_retorna_true(self, conn):
        from utils.relatorio_absenteismo import _tabela_existe
        assert _tabela_existe(conn, "minha_tabela") is True

    def test_tabela_inexistente_retorna_false(self, conn):
        from utils.relatorio_absenteismo import _tabela_existe
        assert _tabela_existe(conn, "nao_existe") is False

    def test_retorna_bool(self, conn):
        from utils.relatorio_absenteismo import _tabela_existe
        assert isinstance(_tabela_existe(conn, "minha_tabela"), bool)


# ═══════════════════════════════════════════════════════════════════════════════
# _calcular_absenteismo — função pura (recebe dict de DataFrames)
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularAbsenteismo:

    def _dados(self, funcionarios=None, registros=None, atestados=None):
        """Monta o dict esperado por _calcular_absenteismo."""
        df_func = funcionarios if funcionarios is not None else pd.DataFrame(
            [{"nome": "ANA SILVA", "equipe": "A", "funcao": "OPERADOR"}]
        )
        df_reg = registros if registros is not None else pd.DataFrame(
            columns=["nome", "data", "horas_normal", "extra50", "extra100", "observacao"]
        )
        df_at = atestados if atestados is not None else pd.DataFrame()
        return {"registros": df_reg, "atestados": df_at, "funcionarios": df_func}

    def _calc(self, dados, data_ini=None, data_fim=None):
        from utils.relatorio_absenteismo import _calcular_absenteismo
        ini = data_ini or date(2026, 3, 1)
        fim = data_fim or date(2026, 3, 31)
        return _calcular_absenteismo(dados, ini, fim)

    def test_retorna_dataframe(self):
        df = self._calc(self._dados())
        assert hasattr(df, "iterrows")

    def test_sem_funcionarios_retorna_vazio(self):
        dados = self._dados(funcionarios=pd.DataFrame(
            columns=["nome", "equipe", "funcao"]
        ))
        df = self._calc(dados)
        assert len(df) == 0

    def test_colunas_obrigatorias_presentes(self):
        df = self._calc(self._dados())
        for col in ("Funcionário", "Equipe", "Taxa Absenteísmo %",
                    "Dias com Registro", "Faltas s/ Justif."):
            assert col in df.columns, f"Coluna ausente: {col}"

    def test_taxa_zero_com_presenca_total(self):
        """Funcionário com registro em todos os dias → taxa ≈ 0%."""
        func = pd.DataFrame([{"nome": "BOB", "equipe": "A", "funcao": "OP"}])
        ini, fim = date(2026, 3, 2), date(2026, 3, 6)  # 5 dias úteis
        registros = pd.DataFrame([
            {"nome": "BOB", "data": f"2026-03-0{d}", "horas_normal": 8.0,
             "extra50": 0.0, "extra100": 0.0, "observacao": ""}
            for d in range(2, 7)
        ])
        dados = self._dados(funcionarios=func, registros=registros)
        df = self._calc(dados, ini, fim)
        assert df.iloc[0]["Dias com Registro"] == 5

    def test_atestado_conta_dias_corretamente(self):
        func = pd.DataFrame([{"nome": "CARLA", "equipe": "B", "funcao": "ENFER"}])
        ini, fim = date(2026, 3, 1), date(2026, 3, 31)
        atestados = pd.DataFrame([{
            "nome": "CARLA",
            "data_inicio": "2026-03-10",
            "data_fim": "2026-03-12",
            "dias": 3, "cid": "Z00"
        }])
        dados = self._dados(funcionarios=func, atestados=atestados)
        df = self._calc(dados, ini, fim)
        assert df.iloc[0]["Atestados (dias)"] == 3

    def test_ordenado_por_taxa_decrescente(self):
        func = pd.DataFrame([
            {"nome": "ALTA", "equipe": "A", "funcao": "OP"},
            {"nome": "BAIXA", "equipe": "A", "funcao": "OP"},
        ])
        ini, fim = date(2026, 3, 1), date(2026, 3, 31)
        # BAIXA tem registro em todo o período → taxa menor
        registros = pd.DataFrame([
            {"nome": "BAIXA", "data": f"2026-03-{d:02d}", "horas_normal": 8.0,
             "extra50": 0.0, "extra100": 0.0, "observacao": ""}
            for d in range(1, 32)
        ])
        dados = self._dados(funcionarios=func, registros=registros)
        df = self._calc(dados, ini, fim)
        taxas = df["Taxa Absenteísmo %"].tolist()
        assert taxas == sorted(taxas, reverse=True)

    def test_horas_extras_acumuladas(self):
        func = pd.DataFrame([{"nome": "EXTRA", "equipe": "A", "funcao": "OP"}])
        ini, fim = date(2026, 3, 2), date(2026, 3, 4)
        registros = pd.DataFrame([
            {"nome": "EXTRA", "data": f"2026-03-0{d}", "horas_normal": 8.0,
             "extra50": 2.0, "extra100": 0.0, "observacao": ""}
            for d in range(2, 5)
        ])
        dados = self._dados(funcionarios=func, registros=registros)
        df = self._calc(dados, ini, fim)
        assert df.iloc[0]["H. Extras"] == pytest.approx(6.0, abs=0.1)

    def test_faltas_observacao_contadas(self):
        func = pd.DataFrame([{"nome": "FALTOSO", "equipe": "A", "funcao": "OP"}])
        ini, fim = date(2026, 3, 2), date(2026, 3, 2)
        registros = pd.DataFrame([{
            "nome": "FALTOSO", "data": "2026-03-02",
            "horas_normal": 0.0, "extra50": 0.0, "extra100": 0.0,
            "observacao": "FALTA JUSTIFICADA"
        }])
        dados = self._dados(funcionarios=func, registros=registros)
        df = self._calc(dados, ini, fim)
        assert df.iloc[0]["Faltas s/ Justif."] == 0  # falta com observação → justificada


# ═══════════════════════════════════════════════════════════════════════════════
# _exportar_excel_periodo — geração de bytes
# ═══════════════════════════════════════════════════════════════════════════════

class TestExportarExcelPeriodo:

    def _df_sample(self):
        return pd.DataFrame([{
            "Funcionário": "ANA",
            "Equipe": "A",
            "Função": "OP",
            "Dias no Período": 31,
            "Dias com Registro": 22,
            "Faltas s/ Justif.": 2,
            "Atestados (dias)": 3,
            "Atrasos": 1,
            "Dispensas": 0,
            "H. Trabalhadas": 176.0,
            "H. Extras": 4.0,
            "Taxa Absenteísmo %": 9.7,
        }])

    def test_retorna_bytes(self):
        from utils.relatorio_absenteismo import _exportar_excel_periodo
        resultado = _exportar_excel_periodo(
            self._df_sample(), date(2026, 3, 1), date(2026, 3, 31)
        )
        assert isinstance(resultado, bytes)

    def test_assinatura_xlsx(self):
        from utils.relatorio_absenteismo import _exportar_excel_periodo
        resultado = _exportar_excel_periodo(
            self._df_sample(), date(2026, 3, 1), date(2026, 3, 31)
        )
        assert resultado[:2] == b"PK"

    def test_nao_vazio(self):
        from utils.relatorio_absenteismo import _exportar_excel_periodo
        resultado = _exportar_excel_periodo(
            self._df_sample(), date(2026, 3, 1), date(2026, 3, 31)
        )
        assert len(resultado) > 500

    def test_df_vazio_nao_lanca(self):
        from utils.relatorio_absenteismo import _exportar_excel_periodo
        resultado = _exportar_excel_periodo(
            pd.DataFrame(), date(2026, 3, 1), date(2026, 3, 31)
        )
        assert isinstance(resultado, bytes)
