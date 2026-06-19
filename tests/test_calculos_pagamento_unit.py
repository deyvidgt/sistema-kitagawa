# -*- coding: utf-8 -*-
"""
test_calculos_pagamento_unit.py
================================
Testes unitários para calculos_pagamento.py — API real verificada.
"""
import pytest
import pandas as pd
from datetime import date, time


class TestCalcularValorHora:
    def _calc(self, sal):
        from utils.calculos_pagamento import calcular_valor_hora
        return calcular_valor_hora(sal)

    def test_salario_minimo_2026(self):
        vh = self._calc(1621.0)
        assert vh == pytest.approx(1621.0 / 220, rel=0.01)

    def test_salario_zero_retorna_zero(self):
        assert self._calc(0.0) == 0.0

    def test_salario_negativo_retorna_zero(self):
        assert self._calc(-500.0) == 0.0

    def test_valor_positivo_para_salario_valido(self):
        assert self._calc(3000.0) > 0


class TestCalcularPagamento:
    def _calc(self, df, sal):
        from utils.calculos_pagamento import calcular_pagamento
        return calcular_pagamento(df, sal)

    def test_df_vazio_retorna_zeros(self):
        r = self._calc(pd.DataFrame(), 2000.0)
        assert r["total_horas_normais"] == 0.0
        assert r["total_horas_extras"] == 0.0
        assert r.get("vazio") is True

    def test_sem_extras_horas_extra_zero(self):
        df = pd.DataFrame([
            {"normal": 8.0, "extra_50": 0.0, "extra_100": 0.0,
             "adicional_noturno": 0.0, "data": "2026-01-02"},
        ] * 22)
        r = self._calc(df, 2000.0)
        assert r["total_horas_normais"] == pytest.approx(176.0, rel=0.01)
        assert r["total_horas_extra_50"] == 0.0

    def test_extras_50_somadas(self):
        df = pd.DataFrame([
            {"normal": 8.0, "extra_50": 2.0, "extra_100": 0.0,
             "adicional_noturno": 0.0, "data": "2026-01-02"},
        ] * 5)
        r = self._calc(df, 3000.0)
        assert r["total_horas_extra_50"] == pytest.approx(10.0)
        assert r["total_50"] > 0

    def test_chaves_obrigatorias_presentes(self):
        r = self._calc(pd.DataFrame(), 1500.0)
        for chave in ("valor_hora", "total_horas_normais",
                      "total_horas_extras", "salario_bruto"):
            assert chave in r, f"Chave ausente: {chave}"

    def test_extras_100_dobram_valor_por_hora(self):
        df = pd.DataFrame([
            {"normal": 0.0, "extra_50": 0.0, "extra_100": 1.0,
             "adicional_noturno": 0.0, "data": "2026-01-05"},
        ])
        r = self._calc(df, 2200.0)
        vh = r["valor_hora"]
        assert r["total_100"] == pytest.approx(vh * 2.0, rel=0.01)


class TestCalcularDsrMensal:
    def _calc(self, df, sal):
        from utils.calculos_pagamento import calcular_dsr_mensal
        return calcular_dsr_mensal(df, sal)

    def test_sem_extras_dsr_zero(self):
        df = pd.DataFrame([
            {"data": "2026-01-05", "extra_50": 0.0, "extra_100": 0.0}
        ] * 5)
        r = self._calc(df, 2000.0)
        assert r["valor_dsr"] == 0.0
        assert r["semanas_com_extra"] == 0

    def test_com_extras_dsr_positivo(self):
        df = pd.DataFrame([
            {"data": "2026-01-05", "extra_50": 2.0, "extra_100": 0.0},
            {"data": "2026-01-06", "extra_50": 1.0, "extra_100": 0.0},
        ])
        r = self._calc(df, 3000.0)
        assert r["valor_dsr"] > 0
        assert r["semanas_com_extra"] >= 1

    def test_df_vazio_retorna_zeros(self):
        r = self._calc(pd.DataFrame(), 2000.0)
        assert r["valor_dsr"] == 0.0

    def test_df_none_retorna_zeros(self):
        r = self._calc(None, 2000.0)
        assert r["valor_dsr"] == 0.0


class TestCalcularAdicionalNoturno:
    """calcular_adicional_noturno(h_entrada: time, h_saida: time, data: date) -> float"""
    def _calc(self, h_ent, h_sai, data=None):
        from utils.calculos_pagamento import calcular_adicional_noturno
        return calcular_adicional_noturno(h_ent, h_sai, data or date(2026, 1, 5))

    def test_turno_diurno_sem_adicional(self):
        val = self._calc(time(8, 0), time(17, 0))
        assert val == 0.0

    def test_turno_noturno_retorna_positivo(self):
        val = self._calc(time(22, 0), time(6, 0))
        assert val > 0.0

    def test_inicio_meia_noite_positivo(self):
        val = self._calc(time(0, 0), time(5, 0))
        assert val > 0.0


class TestDataLayerComMock:
    def test_funcionario_existe_falso_sem_banco(self, monkeypatch):
        import contextlib, sqlite3
        conn_mem = sqlite3.connect(":memory:")
        conn_mem.execute(
            "CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, status TEXT)"
        )
        conn_mem.commit()

        @contextlib.contextmanager
        def _mock():
            yield conn_mem

        import data_layer as dl
        monkeypatch.setattr(dl, "get_connection", _mock)
        assert dl.funcionario_existe("João") is False

    def test_funcionario_existe_verdadeiro(self, monkeypatch):
        import contextlib, sqlite3
        conn_mem = sqlite3.connect(":memory:")
        conn_mem.execute(
            "CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, status TEXT)"
        )
        conn_mem.execute("INSERT INTO funcionarios (nome, status) VALUES ('Maria', 'ativo')")
        conn_mem.commit()

        @contextlib.contextmanager
        def _mock():
            yield conn_mem

        import data_layer as dl
        monkeypatch.setattr(dl, "get_connection", _mock)
        assert dl.funcionario_existe("Maria") is True

    def test_get_configuracao_sistema_default(self, monkeypatch):
        import contextlib, sqlite3
        conn_mem = sqlite3.connect(":memory:")
        conn_mem.execute(
            "CREATE TABLE configuracoes (chave TEXT PRIMARY KEY, valor TEXT)"
        )
        conn_mem.commit()

        @contextlib.contextmanager
        def _mock():
            yield conn_mem

        import data_layer as dl
        monkeypatch.setattr(dl, "get_connection", _mock)
        val = dl.get_configuracao_sistema("chave_inexistente", default="fallback")
        assert val == "fallback"


class TestCalcularAdicionalNoturnoCompleto:
    """Cobertura completa do bug de turnos pós-meia-noite."""
    def _calc(self, h_ent, h_sai, data=None):
        from utils.calculos_pagamento import calcular_adicional_noturno
        return calcular_adicional_noturno(h_ent, h_sai, data or date(2026, 1, 5))

    def test_22h_06h_classico_7h(self):
        assert self._calc(time(22, 0), time(6, 0)) == 7.0

    def test_00h_05h_pos_meia_noite_5h(self):
        """Bug corrigido: 00:00–05:00 deve retornar 5h noturnas."""
        assert self._calc(time(0, 0), time(5, 0)) == 5.0

    def test_23h_03h_4h(self):
        assert self._calc(time(23, 0), time(3, 0)) == 4.0

    def test_diurno_zero(self):
        assert self._calc(time(8, 0), time(17, 0)) == 0.0

    def test_20h_02h_4h(self):
        assert self._calc(time(20, 0), time(2, 0)) == 4.0

    def test_05h_14h_zero(self):
        assert self._calc(time(5, 0), time(14, 0)) == 0.0

    def test_entrada_none_retorna_zero(self):
        assert self._calc(None, time(6, 0)) == 0.0

    def test_saida_none_retorna_zero(self):
        assert self._calc(time(22, 0), None) == 0.0

    def test_01h_04h_3h(self):
        """Turno curto inteiramente dentro de 00h–05h."""
        assert self._calc(time(1, 0), time(4, 0)) == 3.0

    def test_21h_22h_zero_antes_inicio(self):
        """Antes das 22h não há adicional."""
        assert self._calc(time(21, 0), time(22, 0)) == 0.0
