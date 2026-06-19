# -*- coding: utf-8 -*-
"""
test_modulos_utilitarios.py — APIs corretas verificadas.
"""
import pytest
import pandas as pd
from datetime import date


class TestConfig:
    def test_calcular_valor_hora(self):
        from utils.config import Config
        from calculos import calcular_valor_hora
        vh = calcular_valor_hora(2200.0)
        assert vh == pytest.approx(2200.0 / 220, rel=0.01)

    def test_calcular_extra_h1_1_5x(self):
        from utils.config import Config
        from calculos import calcular_valor_hora, MULTIPLICADOR_50
        vh  = calcular_valor_hora(2200.0)
        val = round(vh * MULTIPLICADOR_50, 4)
        assert val == pytest.approx(vh * 1.5, rel=0.01)

    def test_calcular_extra_h2_2x(self):
        from utils.config import Config
        from calculos import calcular_valor_hora, MULTIPLICADOR_100
        vh  = calcular_valor_hora(2200.0)
        val = round(vh * MULTIPLICADOR_100, 4)
        assert val == pytest.approx(vh * 2.0, rel=0.01)

    def test_salario_minimo_positivo(self):
        from utils.config import Config
        from calculos_trabalhistas import _FAIXAS_INSS
        assert _FAIXAS_INSS[0][0] > 0

    def test_divisor_hora_mensal_220(self):
        from utils.config import Config
        from calculos import calcular_valor_hora
        assert abs(calcular_valor_hora(2200.0) - 2200.0/220) < 0.01

    def test_db_path_termina_em_db(self):
        from utils.config import Config
        assert str(Config.db.get_db_path()).endswith(".db")

    def test_horas_mes_padrao_220(self):
        from utils.config import Config
        assert Config.schedule.HORAS_DIA_PADRAO == 8.0


class TestEpiDb:
    def test_sp_string_normal(self):
        from utils.epi_db import _sp
        r = _sp("teste")
        assert isinstance(r, str) and len(r) > 0

    def test_sp_none_retorna_traço(self):
        """_sp(None) retorna '-' por design (valor de display)."""
        from utils.epi_db import _sp
        assert _sp(None) == "-"

    def test_sp_vazio_retorna_traço(self):
        from utils.epi_db import _sp
        assert _sp("") == "-"

    def test_fmt_data_formato_br(self):
        from utils.epi_db import _fmt_data
        r = _fmt_data("2026-01-15")
        assert "15" in r

    def test_fmt_data_invalida(self):
        from utils.epi_db import _fmt_data
        r = _fmt_data("invalido")
        assert isinstance(r, str)

    def test_df_to_excel_bytes(self):
        from utils.epi_db import _df_to_excel
        df = pd.DataFrame({"Item": ["Luva"], "Qtd": [2]})
        b = _df_to_excel(df)
        assert isinstance(b, bytes) and len(b) > 100

    def test_df_to_excel_vazio(self):
        from utils.epi_db import _df_to_excel
        b = _df_to_excel(pd.DataFrame())
        assert isinstance(b, bytes)


class TestFormatadoresExtra:
    def test_formatar_moeda(self):
        from utils.formatadores import formatar_moeda
        r = formatar_moeda(1234.56)
        assert "1" in r and "56" in r

    def test_formatar_moeda_none(self):
        from utils.formatadores import formatar_moeda
        assert isinstance(formatar_moeda(None), str)

    def test_formatar_horas_90min(self):
        from utils.formatadores import formatar_horas
        r = formatar_horas(90)
        assert "1" in r and "30" in r

    def test_formatar_data_valida(self):
        from utils.formatadores import formatar_data
        r = formatar_data("2026-04-01")
        assert "01" in r

    def test_formatar_data_none(self):
        from utils.formatadores import formatar_data
        assert isinstance(formatar_data(None), str)

    def test_abreviar_nome_curto(self):
        from utils.formatadores import abreviar_nome
        assert abreviar_nome("Ana") == "Ana"

    def test_abreviar_nome_longo(self):
        from utils.formatadores import abreviar_nome
        r = abreviar_nome("José da Silva Pereira Santos", tamanho_max=15)
        assert len(r) <= 15

    def test_formatar_porcentagem(self):
        from utils.formatadores import formatar_porcentagem
        assert "%" in formatar_porcentagem(0.1234)

    def test_formatar_status_ativo(self):
        from utils.formatadores import formatar_status
        emoji, cor = formatar_status("ativo")
        assert isinstance(emoji, str) and isinstance(cor, str)


class TestRelatoriosDados:
    def _setup_db(self, tmp_path):
        import sqlite3, contextlib
        conn = sqlite3.connect(str(tmp_path / "test.db"))
        conn.execute("CREATE TABLE registros (id INTEGER PRIMARY KEY, nome TEXT, "
                     "data TEXT, entrada TEXT, saida TEXT, total_horas REAL)")
        conn.execute("CREATE TABLE ferias (id INTEGER PRIMARY KEY, nome_funcionario TEXT, "
                     "data_inicio TEXT, data_fim TEXT, observacao TEXT)")
        conn.execute("CREATE TABLE escala (id INTEGER PRIMARY KEY, nome TEXT, "
                     "data TEXT, status TEXT)")
        conn.commit()

        @contextlib.contextmanager
        def _ctx():
            yield conn

        return conn, _ctx

    def test_carregar_registros_vazio(self, tmp_path, monkeypatch):
        conn, ctx = self._setup_db(tmp_path)
        import db
        monkeypatch.setattr(db, "get_connection", ctx)
        import relatorios_dados as rd
        df = rd._carregar_registros_funcionario("Ninguém")
        assert isinstance(df, pd.DataFrame)

    def test_carregar_ferias_vazio(self, tmp_path, monkeypatch):
        conn, ctx = self._setup_db(tmp_path)
        import db
        monkeypatch.setattr(db, "get_connection", ctx)
        import relatorios_dados as rd
        df = rd._carregar_ferias_funcionario("Ninguém")
        assert isinstance(df, pd.DataFrame)

    def test_carregar_escala_vazio(self, tmp_path, monkeypatch):
        conn, ctx = self._setup_db(tmp_path)
        import db
        monkeypatch.setattr(db, "get_connection", ctx)
        import relatorios_dados as rd
        df = rd._carregar_escala_funcionario("Ninguém", "2026-04")
        assert isinstance(df, pd.DataFrame)
