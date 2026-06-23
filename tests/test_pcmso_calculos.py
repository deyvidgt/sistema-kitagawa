# -*- coding: utf-8 -*-
"""Testes para funções puras de pcmso.py."""
import io
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def _resolve():
    try:
        from utils.pcmso import _calcular_status_vigencia, _badge_vigencia, _exportar_periodicidade_excel
        return _calcular_status_vigencia, _badge_vigencia, _exportar_periodicidade_excel
    except ImportError:
        from pcmso import _calcular_status_vigencia, _badge_vigencia, _exportar_periodicidade_excel
        return _calcular_status_vigencia, _badge_vigencia, _exportar_periodicidade_excel


_fn, _badge, _excel = _resolve()

TODAY = date.today()


class TestCalcularStatusVigencia:
    def test_none_retorna_sem_data(self):
        status, dias, cor = _fn(None)
        assert status == "sem_data"
        assert dias == 0
        assert cor == "#9e9e9e"

    def test_string_vazia_retorna_sem_data(self):
        status, dias, cor = _fn("")
        assert status == "sem_data"

    def test_data_invalida_retorna_sem_data(self):
        status, dias, cor = _fn("nao-e-data")
        assert status == "sem_data"

    def test_vencido(self):
        ontem = str(TODAY - timedelta(days=1))
        status, dias, cor = _fn(ontem)
        assert status == "vencido"
        assert dias < 0
        assert cor == "#c62828"

    def test_critico_30_dias(self):
        daqui_15 = str(TODAY + timedelta(days=15))
        status, dias, cor = _fn(daqui_15)
        assert status == "critico"
        assert dias == 15
        assert cor == "#e53935"

    def test_critico_exatamente_30(self):
        daqui_30 = str(TODAY + timedelta(days=30))
        status, dias, cor = _fn(daqui_30)
        assert status == "critico"

    def test_atencao_31_a_90_dias(self):
        daqui_60 = str(TODAY + timedelta(days=60))
        status, dias, cor = _fn(daqui_60)
        assert status == "atencao"
        assert cor == "#f57c00"

    def test_atencao_exatamente_90(self):
        daqui_90 = str(TODAY + timedelta(days=90))
        status, dias, cor = _fn(daqui_90)
        assert status == "atencao"

    def test_ok_mais_de_90_dias(self):
        daqui_180 = str(TODAY + timedelta(days=180))
        status, dias, cor = _fn(daqui_180)
        assert status == "ok"
        assert dias == 180
        assert cor == "#2e7d32"

    def test_retorna_tuple_3_elementos(self):
        result = _fn(str(TODAY + timedelta(days=200)))
        assert len(result) == 3


class TestBadgeVigencia:
    def test_sem_data(self):
        badge = _badge(None)
        assert "Sem data" in badge or "sem" in badge.lower()

    def test_vencido_contem_dias(self):
        ontem = str(TODAY - timedelta(days=5))
        badge = _badge(ontem)
        assert "5" in badge
        assert "❌" in badge or "Vencido" in badge

    def test_critico_contem_emoji(self):
        daqui_10 = str(TODAY + timedelta(days=10))
        badge = _badge(daqui_10)
        assert "🔴" in badge

    def test_atencao_contem_emoji(self):
        daqui_60 = str(TODAY + timedelta(days=60))
        badge = _badge(daqui_60)
        assert "⚠️" in badge

    def test_ok_contem_emoji(self):
        daqui_200 = str(TODAY + timedelta(days=200))
        badge = _badge(daqui_200)
        assert "✅" in badge

    def test_retorna_string(self):
        assert isinstance(_badge(None), str)
        assert isinstance(_badge(str(TODAY + timedelta(days=100))), str)


class TestExportarPeriodicidadeExcel:
    def _funcao_sample(self):
        return {
            "funcao": "Operador",
            "setor": "Agrícola",
            "total_masc": 5,
            "total_fem": 2,
            "exames": ["Audiometria", "Espirometria"],
            "frequencia_meses": 12,
            "tipos_exame": ["AD", "PR"],
            "aposentadoria_especial": False,
        }

    def test_retorna_bytes(self):
        result = _excel([self._funcao_sample()])
        assert isinstance(result, bytes)
        assert len(result) > 0

    def test_lista_vazia_retorna_bytes(self):
        result = _excel([])
        assert isinstance(result, bytes)

    def test_excel_magic_bytes_ou_csv(self):
        result = _excel([self._funcao_sample()])
        # Excel (PK magic) ou CSV (começa com BOM ou texto)
        is_xlsx = result[:2] == b"PK"
        is_csv = result[:3] == b"\xef\xbb\xbf" or result[0:1].isalpha() or result[0:1] == b"F"
        assert is_xlsx or is_csv

    def test_multiplas_funcoes(self):
        funcoes = [self._funcao_sample(), {**self._funcao_sample(), "funcao": "Motorista"}]
        result = _excel(funcoes)
        assert isinstance(result, bytes)
        assert len(result) > 0
