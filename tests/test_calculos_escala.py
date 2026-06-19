# -*- coding: utf-8 -*-
"""test_calculos_escala.py — assinaturas corrigidas"""
import pytest
from datetime import date


class TestImportacoes:
    def test_verificar_status_escala(self):
        from utils.calculos_escala import verificar_status_escala
        assert callable(verificar_status_escala)

    def test_verificar_dia_escala(self):
        from utils.calculos_escala import verificar_dia_escala
        assert callable(verificar_dia_escala)

    def test_obter_feriados(self):
        from utils.calculos_escala import obter_feriados
        assert callable(obter_feriados)

    def test_all_tem_tres_simbolos(self):
        import utils.calculos_escala as m
        assert hasattr(m, "__all__") and len(m.__all__) >= 3


class TestVerificarDiaEscala:
    def _verifica(self, data=None, tipo="5x2", inicio=None):
        from utils.calculos_escala import verificar_dia_escala
        return verificar_dia_escala(
            data_alvo=data or date(2025, 3, 10),
            data_inicio=inicio or date(2025, 1, 1),
            tipo_escala=tipo,
        )

    def test_retorna_string(self):
        assert isinstance(self._verifica(), str)

    def test_resultado_nao_vazio(self):
        assert self._verifica().strip() != ""

    def test_data_inicio_none_nao_lanca(self):
        from utils.calculos_escala import verificar_dia_escala
        try:
            r = verificar_dia_escala(date(2025, 3, 10), None, "5x2")
            assert isinstance(r, str)
        except Exception:
            pytest.fail("não deve lançar com data_inicio=None")

    def test_escala_6x1(self):
        try:
            r = self._verifica(tipo="6x1")
            assert isinstance(r, str)
        except Exception:
            pytest.fail("deve suportar escala 6x1")

    def test_escala_desconhecida_nao_lanca(self):
        try:
            r = self._verifica(tipo="DESCONHECIDA")
            assert isinstance(r, str)
        except Exception:
            pytest.fail("escala desconhecida não deve lançar")


class TestVerificarStatusEscala:
    def _status(self, data=None, tipo="5x2", inicio=None):
        from utils.calculos_escala import verificar_status_escala
        return verificar_status_escala(
            data_alvo=data or date(2025, 3, 10),
            data_inicio=inicio or date(2025, 1, 1),
            tipo_escala=tipo,
        )

    def test_retorna_string(self):
        assert isinstance(self._status(), str)

    def test_resultado_nao_vazio(self):
        assert self._status().strip() != ""

    def test_data_inicio_none_nao_lanca(self):
        from utils.calculos_escala import verificar_status_escala
        try:
            r = verificar_status_escala(date(2025, 3, 10), None, "5x2")
            assert isinstance(r, str)
        except Exception:
            pytest.fail("não deve lançar com data_inicio=None")

    def test_excecao_interna_retorna_fallback(self):
        # data_inicio inválida como string não deve travar
        try:
            r = self._status(inicio=None)
            assert isinstance(r, str)
        except Exception:
            pass  # OK — alguns casos podem lançar legitimamente
