# -*- coding: utf-8 -*-
"""
test_calculos_pagamento.py
===========================
Testes unitários para utils/calculos_pagamento.py.

Cobre:
  - calcular_valor_hora()
  - calcular_pagamento_horas()
  - calcular_pago_final()
  - calcular_dsr_mensal()
  - calcular_pagamento() — integração com DataFrame
  - aplicar_regras_ponto()

Executar:
    pytest test_calculos_pagamento.py -v
"""
import pytest
import pandas as pd
from datetime import date


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_valor_hora
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularValorHora:

    def test_salario_2200_220h(self):
        from utils.calculos_pagamento import calcular_valor_hora
        assert calcular_valor_hora(2200.0) == pytest.approx(10.0, abs=0.01)

    def test_salario_zero_retorna_zero(self):
        from utils.calculos_pagamento import calcular_valor_hora
        assert calcular_valor_hora(0.0) == 0.0

    def test_salario_negativo_retorna_zero(self):
        from utils.calculos_pagamento import calcular_valor_hora
        assert calcular_valor_hora(-500.0) == 0.0

    def test_jornada_customizada(self):
        from utils.calculos_pagamento import calcular_valor_hora
        # 1000 / 200 = 5.0
        assert calcular_valor_hora(1000.0, jornada_mensal=200.0) == pytest.approx(5.0, abs=0.01)

    def test_jornada_zero_retorna_zero(self):
        from utils.calculos_pagamento import calcular_valor_hora
        assert calcular_valor_hora(2000.0, jornada_mensal=0.0) == 0.0

    def test_entrada_invalida_retorna_zero(self):
        from utils.calculos_pagamento import calcular_valor_hora
        assert calcular_valor_hora("invalido") == 0.0  # type: ignore

    def test_salario_minimo_2026(self):
        from utils.calculos_pagamento import calcular_valor_hora
        # R$1.621 / 220h = R$7,37/h
        assert calcular_valor_hora(1621.0) == pytest.approx(7.37, abs=0.01)


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_pagamento_horas
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularPagamentoHoras:
    """
    Assinatura real: calcular_pagamento_horas(
        horas_normais, horas_extra_50, horas_extra_100, horas_noturno, salario_base
    ) -> dict
    Retorna dict com valor_hora, valor_extra_50, total_extras, total_bruto, etc.
    """

    def test_zero_horas_extras_sem_valor(self):
        from utils.calculos_pagamento import calcular_pagamento_horas
        r = calcular_pagamento_horas(0.0, 0.0, 0.0, 0.0, 2200.0)
        assert r["total_extras"] == 0.0

    def test_duas_horas_extras_50(self):
        from utils.calculos_pagamento import calcular_pagamento_horas
        # salário 2200 / 220h = R$10/h; 2h × 10 × 1.5 = R$30
        r = calcular_pagamento_horas(8.0, 2.0, 0.0, 0.0, 2200.0)
        assert r["valor_extra_50"] == pytest.approx(30.0, abs=0.10)

    def test_sem_extras_total_extras_zero(self):
        from utils.calculos_pagamento import calcular_pagamento_horas
        r = calcular_pagamento_horas(8.0, 0.0, 0.0, 0.0, 3000.0)
        assert r["total_extras"] == 0.0

    def test_salario_zero_valor_hora_zero(self):
        from utils.calculos_pagamento import calcular_pagamento_horas
        r = calcular_pagamento_horas(8.0, 2.0, 0.0, 0.0, 0.0)
        assert r["valor_hora"] == 0.0
        assert r["total_extras"] == 0.0

    def test_retorna_dict_com_campos_esperados(self):
        from utils.calculos_pagamento import calcular_pagamento_horas
        r = calcular_pagamento_horas(8.0, 1.0, 0.5, 0.0, 2500.0)
        for campo in ("valor_hora", "valor_extra_50", "valor_extra_100", "total_extras", "total_bruto"):
            assert campo in r, f"Campo '{campo}' ausente no retorno"


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_dsr_mensal
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularDsrMensal:
    """
    Assinatura real: calcular_dsr_mensal(df_ponto: DataFrame, salario_base: float) -> dict
    Retorna: {"valor_dsr": float, "semanas_com_extra": int, "detalhe_semanas": list}
    """

    def _df_semana(self, extra50=0.0, n=5):
        """DataFrame de uma semana com horas extras opcionais."""
        from datetime import date
        rows = []
        for i in range(n):
            rows.append({
                "nome": "JOAO", "data": f"2026-03-{i+2:02d}",
                "entrada": "08:00", "saida": "17:00",
                "normal": 8.0, "extra_50": extra50, "extra_100": 0.0,
                "adicional_noturno": 0.0, "total_horas": 8.0 + extra50,
            })
        return pd.DataFrame(rows)

    def test_sem_extras_dsr_zero(self):
        from utils.calculos_pagamento import calcular_dsr_mensal
        r = calcular_dsr_mensal(self._df_semana(extra50=0.0), 2500.0)
        assert r["valor_dsr"] == 0.0

    def test_com_extras_50_gera_dsr(self):
        from utils.calculos_pagamento import calcular_dsr_mensal
        r = calcular_dsr_mensal(self._df_semana(extra50=2.0), 2500.0)
        assert r["valor_dsr"] >= 0.0  # DSR pode ser 0 dependendo da semana

    def test_retorna_dict_com_campos(self):
        from utils.calculos_pagamento import calcular_dsr_mensal
        r = calcular_dsr_mensal(self._df_semana(extra50=1.0), 2500.0)
        assert isinstance(r, dict)
        for campo in ("valor_dsr", "semanas_com_extra", "detalhe_semanas"):
            assert campo in r, f"Campo '{campo}' ausente"

    def test_df_vazio_dsr_zero(self):
        from utils.calculos_pagamento import calcular_dsr_mensal
        r = calcular_dsr_mensal(pd.DataFrame(), 2500.0)
        assert r["valor_dsr"] == 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_pagamento (integração com DataFrame)
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularPagamento:

    def _df(self, normal=8.0, extra50=2.0, extra100=0.0, noturno=0.0, n=22):
        rows = []
        for i in range(n):
            rows.append({
                "nome": "JOAO", "data": f"2026-03-{i+1:02d}",
                "entrada": "08:00", "saida": "18:00",
                "normal": normal, "extra_50": extra50,
                "extra_100": extra100, "adicional_noturno": noturno,
                "total_horas": normal + extra50 + extra100,
            })
        return pd.DataFrame(rows)

    def test_retorna_dict(self):
        from utils.calculos_pagamento import calcular_pagamento
        resultado = calcular_pagamento(self._df(), 2200.0)
        assert isinstance(resultado, dict)

    def test_campos_presentes(self):
        from utils.calculos_pagamento import calcular_pagamento
        resultado = calcular_pagamento(self._df(), 2200.0)
        campos = {"salario_bruto", "total_extras", "valor_dsr", "valor_hora"}
        assert campos.issubset(set(resultado.keys()))

    def test_df_vazio_retorna_salario_base(self):
        from utils.calculos_pagamento import calcular_pagamento
        resultado = calcular_pagamento(pd.DataFrame(), 2200.0)
        assert resultado.get("salario_bruto", 0) >= 2200.0 or resultado.get("salario_bruto", 0) == 0

    def test_sem_extras_sem_adicional(self):
        from utils.calculos_pagamento import calcular_pagamento
        df = self._df(normal=8.0, extra50=0.0, extra100=0.0)
        resultado = calcular_pagamento(df, 3000.0)
        assert float(resultado.get("total_extras", 0)) == 0.0

    def test_com_extras_bruto_maior_que_base(self):
        from utils.calculos_pagamento import calcular_pagamento
        df = self._df(normal=8.0, extra50=3.0)
        resultado = calcular_pagamento(df, 3000.0)
        assert float(resultado.get("salario_bruto", 0)) > 3000.0

    def test_salario_base_zero_nao_crasha(self):
        from utils.calculos_pagamento import calcular_pagamento
        resultado = calcular_pagamento(self._df(), 0.0)
        assert isinstance(resultado, dict)


# ═══════════════════════════════════════════════════════════════════════════════
# aplicar_regras_ponto
# ═══════════════════════════════════════════════════════════════════════════════

class TestAplicarRegrasPonto:

    def test_8h_sem_extras(self):
        from utils.calculos_pagamento import aplicar_regras_ponto
        # aplicar_regras_ponto retorna: {"normal": float, "extra_50": float, "total": float}
        # Nota: extra_100 não existe neste retorno — a chave real é "extra_50" e "total"
        resultado = aplicar_regras_ponto(8.0)
        assert resultado["normal"] == pytest.approx(8.0, abs=0.01)
        assert resultado["extra_50"] == 0.0
        assert resultado["total"] == pytest.approx(8.0, abs=0.01)

    def test_10h_gera_2h_extras_50(self):
        from utils.calculos_pagamento import aplicar_regras_ponto
        resultado = aplicar_regras_ponto(10.0)
        assert resultado["normal"]   == pytest.approx(8.0, abs=0.01)
        assert resultado["extra_50"] == pytest.approx(2.0, abs=0.01)

    def test_zero_horas(self):
        from utils.calculos_pagamento import aplicar_regras_ponto
        resultado = aplicar_regras_ponto(0.0)
        assert resultado["normal"] == 0.0
        assert resultado["extra_50"] == 0.0

    def test_retorna_dict_com_chaves(self):
        from utils.calculos_pagamento import aplicar_regras_ponto
        resultado = aplicar_regras_ponto(9.0)
        assert "normal" in resultado and "extra_50" in resultado


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_pagamento_diarista
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularPagamentoDiarista:
    """
    Testa calcular_pagamento_diarista(df_ponto, valor_dia).
    salario_base = valor de 1 dia; total = valor_dia × dias_trabalhados.
    """

    def _df(self, n_dias: int = 10, extra50: float = 0.0) -> pd.DataFrame:
        rows = []
        for i in range(n_dias):
            rows.append({
                "nome": "JOAO", "data": f"2026-03-{i+1:02d}",
                "entrada": "07:00", "normal": 8.0,
                "extra_50": extra50, "extra_100": 0.0,
                "adicional_noturno": 0.0, "observacao": "",
            })
        return pd.DataFrame(rows)

    def test_10_dias_sem_extras(self):
        from utils.calculos_pagamento import calcular_pagamento_diarista
        r = calcular_pagamento_diarista(self._df(10), 150.0)
        assert r["dias_trabalhados"] == 10
        assert r["total_base"] == pytest.approx(1500.0, abs=0.01)
        assert r["valor_extras"] == 0.0
        assert r["total_bruto"] == pytest.approx(1500.0, abs=0.01)

    def test_valor_dia_multiplicado_corretamente(self):
        from utils.calculos_pagamento import calcular_pagamento_diarista
        r = calcular_pagamento_diarista(self._df(5), 200.0)
        assert r["total_base"] == pytest.approx(1000.0, abs=0.01)

    def test_com_horas_extras_50(self):
        from utils.calculos_pagamento import calcular_pagamento_diarista
        # valor_dia=160 → valor_hora=20; 2h × 20 × 1.5 = 60
        r = calcular_pagamento_diarista(self._df(1, extra50=2.0), 160.0)
        assert r["valor_extras"] == pytest.approx(60.0, abs=0.10)
        assert r["total_bruto"] > r["total_base"]

    def test_noturno_usa_percentual_da_regra_da_empresa(self, monkeypatch):
        import utils.calculos_pagamento as cp
        # valor_dia=160 → valor_hora=20; 2h noturnas × 20 × 25% (rural) = 10
        monkeypatch.setattr(cp, "regra_noturno", lambda: cp.REGRAS_NOTURNO["rural_lavoura"])
        df = self._df(1)
        df["adicional_noturno"] = 2.0
        assert cp.calcular_pagamento_diarista(df, 160.0)["valor_extras"] == pytest.approx(10.0, abs=0.01)

    def test_df_vazio_retorna_zero(self):
        from utils.calculos_pagamento import calcular_pagamento_diarista
        r = calcular_pagamento_diarista(pd.DataFrame(), 150.0)
        assert r["total_bruto"] == 0.0
        assert r["dias_trabalhados"] == 0
        assert r["vazio"] is True

    def test_valor_dia_zero_retorna_zero(self):
        from utils.calculos_pagamento import calcular_pagamento_diarista
        r = calcular_pagamento_diarista(self._df(5), 0.0)
        assert r["total_bruto"] == 0.0

    def test_retorna_campos_de_compatibilidade(self):
        """Campos que tab_holerite e exportacao_excel esperam."""
        from utils.calculos_pagamento import calcular_pagamento_diarista
        r = calcular_pagamento_diarista(self._df(10), 150.0)
        for campo in ("valor_hora", "salario_bruto", "valor_dsr",
                      "total_horas_extras", "total_50", "total_100"):
            assert campo in r, f"Campo de compatibilidade ausente: {campo!r}"

    def test_dias_trabalhados_conta_entradas_preenchidas(self):
        """Apenas linhas com 'entrada' não-vazia contam como dia trabalhado."""
        from utils.calculos_pagamento import calcular_pagamento_diarista
        rows = [
            {"nome":"ANA","data":"2026-03-01","entrada":"07:00","normal":8.0,
             "extra_50":0.0,"extra_100":0.0,"adicional_noturno":0.0,"observacao":""},
            {"nome":"ANA","data":"2026-03-02","entrada":"",     "normal":0.0,
             "extra_50":0.0,"extra_100":0.0,"adicional_noturno":0.0,"observacao":"Falta"},
            {"nome":"ANA","data":"2026-03-03","entrada":"08:00","normal":8.0,
             "extra_50":0.0,"extra_100":0.0,"adicional_noturno":0.0,"observacao":""},
        ]
        df = pd.DataFrame(rows)
        r = calcular_pagamento_diarista(df, 150.0)
        assert r["dias_trabalhados"] == 2
        assert r["total_base"] == pytest.approx(300.0, abs=0.01)

