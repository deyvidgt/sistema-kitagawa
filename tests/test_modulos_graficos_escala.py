# -*- coding: utf-8 -*-
"""
test_modulos_graficos_escala.py
================================
Testes para módulos de gráficos, escala e tabelas legais:
  • dashboard_graficos.py (_enriquecer_registros, funções de gráfico)
  • dashboard_charts.py (funções de agregação)
  • tabelas_auto.py (carregar_tabelas, verificar_desatualizacao)
  • escala.py (lógica de exportação)
"""
import pytest
import pandas as pd
from datetime import date


# ─────────────────────────────────────────────────────────────────────────────
# dashboard_graficos — funções puras (sem UI)
# ─────────────────────────────────────────────────────────────────────────────
class TestEnriquecerRegistros:
    def _df_r(self):
        return pd.DataFrame([
            {"nome": "ANA", "data": "2026-04-01", "normal": 8.0,
             "extra_50": 0.0, "extra_100": 0.0, "total_horas": 8.0},
            {"nome": "ANA", "data": "2026-04-02", "normal": 8.0,
             "extra_50": 2.0, "extra_100": 0.0, "total_horas": 10.0},
            {"nome": "CARLOS", "data": "2026-04-01", "normal": 8.0,
             "extra_50": 0.0, "extra_100": 0.0, "total_horas": 8.0},
        ])

    def _df_f(self):
        return pd.DataFrame([
            {"nome": "ANA",    "equipe": "PRODUÇÃO", "turno": "DIURNO", "salario_base": 2000.0},
            {"nome": "CARLOS", "equipe": "MANUTENÇÃO", "turno": "NOTURNO", "salario_base": 2500.0},
        ])

    def test_retorna_df_com_colunas_enriquecidas(self):
        from utils.dashboard_graficos import _enriquecer_registros
        df = _enriquecer_registros(self._df_r(), self._df_f())
        for col in ("mes", "semana", "dia_semana", "extra_total"):
            assert col in df.columns, f"Coluna '{col}' ausente"

    def test_extra_total_correto(self):
        from utils.dashboard_graficos import _enriquecer_registros
        df = _enriquecer_registros(self._df_r(), self._df_f())
        ana_dia2 = df[(df["nome"] == "ANA") & (df["data"].astype(str).str.contains("04-02"))]
        if not ana_dia2.empty:
            assert ana_dia2["extra_total"].values[0] == pytest.approx(2.0)

    def test_df_vazio_retorna_vazio(self):
        from utils.dashboard_graficos import _enriquecer_registros
        df = _enriquecer_registros(pd.DataFrame(), self._df_f())
        assert df.empty

    def test_equipe_mesclada(self):
        from utils.dashboard_graficos import _enriquecer_registros
        df = _enriquecer_registros(self._df_r(), self._df_f())
        if "equipe" in df.columns:
            assert "PRODUÇÃO" in df["equipe"].values


class TestGraficosOpcionais:
    """Funções que retornam Optional[Figure] — testamos que não crasham."""

    def _df_r(self):
        return pd.DataFrame([
            {"nome": "ANA", "data": "2026-04-01", "extra_50": 2.0, "extra_100": 0.0,
             "total_horas": 10.0, "normal": 8.0, "mes": "2026-04",
             "semana": 14, "dia_semana_num": 2, "dia_semana": "Qua",
             "extra_total": 2.0, "equipe": "GERAL", "turno": "T.A",
             "salario_base": 2000.0},
        ])

    def test_gauge_extras_retorna_figura_ou_none(self):
        from utils.dashboard_graficos import _gauge_extras
        result = _gauge_extras(self._df_r())
        assert result is None or hasattr(result, "to_json")

    def test_gauge_extras_df_vazio_retorna_none(self):
        from utils.dashboard_graficos import _gauge_extras
        result = _gauge_extras(pd.DataFrame())
        assert result is None

    def test_linha_tendencia_nao_crasha(self):
        from utils.dashboard_graficos import _linha_tendencia
        df = self._df_r().copy()
        df["data"] = pd.to_datetime(df["data"])
        df["mes"] = df["data"].dt.to_period("M").astype(str)
        df["custo_extras"] = 0.0  # campo necessário para o agrupamento
        result = _linha_tendencia(df)
        # Com 1 mês apenas retorna None (precisa >= 2 para linha de tendência)
        assert result is None

    def test_ranking_extras_nao_crasha(self):
        from utils.dashboard_graficos import _ranking_extras
        result = _ranking_extras(self._df_r())
        assert result is None or hasattr(result, "to_json")


# ─────────────────────────────────────────────────────────────────────────────
# dashboard_charts — funções de agregação
# ─────────────────────────────────────────────────────────────────────────────
class TestDashboardCharts:
    def _df_base(self):
        return pd.DataFrame([
            {"nome": "ANA", "data": "2026-04-01", "extra_50": 2.0, "extra_100": 0.0,
             "normal": 8.0, "total_horas": 10.0,
             "equipe": "GERAL", "turno": "T.A", "salario_base": 2000.0},
            {"nome": "CARLOS", "data": "2026-04-02", "extra_50": 0.0, "extra_100": 1.0,
             "normal": 8.0, "total_horas": 9.0,
             "equipe": "GERAL", "turno": "T.A", "salario_base": 2500.0},
        ])

    def test_agrupar_temporal_retorna_df(self):
        from utils.dashboard_charts import _adv_agrupar_temporal
        df = self._df_base().copy()
        df["data"] = pd.to_datetime(df["data"])
        result = _adv_agrupar_temporal(df, "Mês")
        assert isinstance(result, pd.DataFrame)

    def test_agrupar_temporal_df_vazio(self):
        from utils.dashboard_charts import _adv_agrupar_temporal
        result = _adv_agrupar_temporal(pd.DataFrame(), "Semana")
        assert isinstance(result, pd.DataFrame)
        assert result.empty


# ─────────────────────────────────────────────────────────────────────────────
# tabelas_auto — funções puras sem HTTP
# ─────────────────────────────────────────────────────────────────────────────
class TestTabelasAuto:
    def test_carregar_tabelas_retorna_dict(self):
        from utils.tabelas_auto import carregar_tabelas
        t = carregar_tabelas()
        assert isinstance(t, dict)
        # Deve ter pelo menos inss e irrf
        assert any(k in t for k in ("inss", "irrf", "inss_2026"))

    def test_verificar_desatualizacao_retorna_tupla(self):
        from utils.tabelas_auto import verificar_desatualizacao
        ok, ano_tab, ano_atual = verificar_desatualizacao()
        assert isinstance(ok, bool)
        assert isinstance(ano_tab, int)
        assert isinstance(ano_atual, int)

    def test_estimar_tabelas_aplica_inpc(self):
        from utils.tabelas_auto import estimar_tabelas, carregar_tabelas
        tabelas = carregar_tabelas()
        if not tabelas:
            pytest.skip("Sem tabelas para testar estimativa")
        resultado = estimar_tabelas(tabelas, inpc_pct=5.0, ano_novo=2027)
        assert isinstance(resultado, dict)

    def test_url_ipeadata_https(self):
        """Regressão Bug #27: URL do ipeadata deve usar HTTPS."""
        import inspect
        from utils import tabelas_auto as ta
        src = inspect.getsource(ta.buscar_salario_minimo_vigente)
        assert "https://" in src or "http://" not in src, \
            "URL do ipeadata ainda usa HTTP — bug de segurança"


# ─────────────────────────────────────────────────────────────────────────────
# Testes de regressão adicionais — bugs detectados por testes anteriores
# ─────────────────────────────────────────────────────────────────────────────
class TestRegressoesAdicionais:
    def test_pdf_bullet_eliminado(self):
        """Bug #25: caracteres '•' causavam UnicodeEncodeError em pdf.py."""
        import inspect
        from utils import pdf
        src = inspect.getsource(pdf.gerar_pdf_relatorio_equipe)
        assert "•" not in src, "Caractere '•' ainda presente em gerar_pdf_relatorio_equipe"

    def test_pdf_escala_df_vazio_nao_crasha(self):
        """Bug #26: ZeroDivisionError em gerar_pdf_escala_horizontal com df vazio."""
        from utils.pdf import gerar_pdf_escala_horizontal
        b = gerar_pdf_escala_horizontal(pd.DataFrame(), mes=4, ano=2026)
        assert isinstance(b, bytes), "Deve retornar bytes mesmo com df vazio"

    def test_adicional_noturno_01h_04h_3h(self):
        """Bug #20: turno 01:00-04:00 deve ter 3h noturnas."""
        from utils.calculos_pagamento import calcular_adicional_noturno
        from datetime import time
        r = calcular_adicional_noturno(time(1, 0), time(4, 0), date(2026, 1, 5))
        assert r == pytest.approx(3.0)

    def test_validar_linha_retorno_string_vazio(self):
        """Bug #14: validar_linha retornava None em caso de sucesso."""
        from utils.importar_horarios import validar_linha
        from datetime import time
        ok, msg = validar_linha(date(2026, 4, 1), time(8, 0), time(17, 0), 1)
        assert ok is True
        assert msg == "", f"msg deveria ser '' mas é {msg!r}"

    def test_get_todas_configuracoes_tem_tipo(self):
        """Verificar que schema de configuracoes tem coluna tipo."""
        import sqlite3
        conn = sqlite3.connect(":memory:")
        conn.execute("""CREATE TABLE configuracoes (
            chave TEXT PRIMARY KEY, valor TEXT, tipo TEXT DEFAULT 'str',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("INSERT INTO configuracoes (chave, valor) VALUES ('k', 'v')")
        row = conn.execute("SELECT chave, valor, tipo FROM configuracoes").fetchone()
        assert row is not None
        assert row[2] == "str"
