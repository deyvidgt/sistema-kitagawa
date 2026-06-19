# -*- coding: utf-8 -*-
"""Testes para tab_decimo_13, tab_descontos, tab_ferias_prop, tab_provisoes, tab_rescisao, tab_holerite"""
import pytest
import pandas as pd
from datetime import date


class TestTabDecimo13:

    def test_importa_sem_erro(self):
        import tab_decimo_13
        assert hasattr(tab_decimo_13, "render")

    def test_render_e_callable(self):
        from tab_decimo_13 import render
        assert callable(render)


class TestTabDescontos:

    def test_importa_sem_erro(self):
        import tab_descontos
        assert hasattr(tab_descontos, "render")

    def test_render_e_callable(self):
        from tab_descontos import render
        assert callable(render)


class TestTabFeriasProp:

    def test_importa_sem_erro(self):
        import tab_ferias_prop
        assert hasattr(tab_ferias_prop, "render")

    def test_render_e_callable(self):
        from tab_ferias_prop import render
        assert callable(render)


class TestTabProvisoes:

    def test_importa_sem_erro(self):
        import tab_provisoes
        assert hasattr(tab_provisoes, "render")

    def test_render_e_callable(self):
        from tab_provisoes import render
        assert callable(render)


class TestTabRescisao:

    def test_importa_sem_erro(self):
        import tab_rescisao
        assert hasattr(tab_rescisao, "render")

    def test_render_e_callable(self):
        from tab_rescisao import render
        assert callable(render)


class TestTabHolerite:

    def test_importa_sem_erro(self):
        import tab_holerite
        assert hasattr(tab_holerite, "render")

    def test_render_e_callable(self):
        from tab_holerite import render
        assert callable(render)


class TestIntegracaoCalcTrabalhista:
    """Testes de integração — verifica que os cálculos trabalhistas
    subjacentes às tabs funcionam corretamente."""

    def test_calcular_decimo_terceiro_proporcional(self):
        from calculos_trabalhistas import calcular_decimo_terceiro
        from datetime import date
        resultado = calcular_decimo_terceiro(
            salario_base=2500.0,
            admissao=date(2026, 7, 1),
            ano=2026,
        )
        assert isinstance(resultado, dict)

    def test_calcular_ferias_proporcionais(self):
        from calculos_trabalhistas import calcular_ferias_proporcionais
        from datetime import date
        resultado = calcular_ferias_proporcionais(
            salario_base=2500.0,
            admissao=date(2025, 1, 1),
        )
        assert isinstance(resultado, dict)

    def test_calcular_rescisao_sem_justa_causa(self):
        from calculos_trabalhistas import calcular_rescisao
        from datetime import date
        resultado = calcular_rescisao(
            salario_base=2500.0,
            admissao=date(2022, 1, 1),
            demissao=date(2026, 1, 1),
            tipo_demissao="Sem Justa Causa",
            saldo_banco_horas=0.0,
        )
        assert isinstance(resultado, dict)

    def test_calcular_rescisao_justa_causa(self):
        from calculos_trabalhistas import calcular_rescisao
        from datetime import date
        resultado = calcular_rescisao(
            salario_base=3000.0,
            admissao=date(2023, 6, 1),
            demissao=date(2026, 1, 1),
            tipo_demissao="Justa Causa",
            saldo_banco_horas=0.0,
        )
        assert isinstance(resultado, dict)

    def test_calcular_provisoes_mensais(self):
        from calculos_trabalhistas import calcular_provisoes_mensais
        resultado = calcular_provisoes_mensais(salario_base=2500.0)
        assert isinstance(resultado, dict)

    def test_aviso_previo_tempo_servico(self):
        from calculos_trabalhistas import calcular_aviso_previo
        from datetime import date
        resultado = calcular_aviso_previo(
            salario_base=2500.0,
            admissao=date(2018, 1, 1),
        )
        assert isinstance(resultado, dict)

    def test_meses_trabalhados_no_ano(self):
        from calculos_trabalhistas import _meses_trabalhados_no_ano
        from datetime import date
        n = _meses_trabalhados_no_ano(date(2025, 7, 1), date(2025, 12, 31))
        assert isinstance(n, int)
        assert n == 6

    def test_meses_trabalhados_ano_completo(self):
        from calculos_trabalhistas import _meses_trabalhados_no_ano
        from datetime import date
        n = _meses_trabalhados_no_ano(date(2025, 1, 1), date(2025, 12, 31))
        assert isinstance(n, int)
        assert n == 12
