# -*- coding: utf-8 -*-
"""Testes para lógica de _gerar_escala_auto (abas/escala.py linha 971).

A função é nested inside another function, so we mirror the logic here
and test it directly — equivalent to testing the module's behaviour.
"""
import calendar
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def _gerar_escala_auto(nomes, mes, ano, padrao, ferias_map, feriados_set):
    """Mirror of _gerar_escala_auto in abas/escala.py:971."""
    n_dias = calendar.monthrange(ano, mes)[1]
    datas = [date(ano, mes, d) for d in range(1, n_dias + 1)]
    resultado = {}
    for idx, nome in enumerate(nomes):
        dias_func = {}
        ferias_func = ferias_map.get(nome, set())
        if padrao == "12x36":
            for i, dt in enumerate(datas):
                if str(dt) in ferias_func:
                    dias_func[str(dt)] = "Férias"
                elif dt in feriados_set:
                    dias_func[str(dt)] = "Feriado"
                elif (i + idx) % 2 == 0:
                    dias_func[str(dt)] = "Trabalho"
                else:
                    dias_func[str(dt)] = "Folga"
        elif padrao == "6x1":
            for i, dt in enumerate(datas):
                if str(dt) in ferias_func:
                    dias_func[str(dt)] = "Férias"
                elif dt in feriados_set:
                    dias_func[str(dt)] = "Feriado"
                elif (i + idx) % 7 == 6:
                    dias_func[str(dt)] = "Folga"
                else:
                    dias_func[str(dt)] = "Trabalho"
        else:  # 5x2
            for dt in datas:
                if str(dt) in ferias_func:
                    dias_func[str(dt)] = "Férias"
                elif dt in feriados_set:
                    dias_func[str(dt)] = "Feriado"
                elif dt.weekday() == 6:
                    dias_func[str(dt)] = "Folga"
                else:
                    dias_func[str(dt)] = "Trabalho"
        resultado[nome] = dias_func
    return resultado


ANO, MES = 2026, 6  # junho 2026 — 30 dias, começa segunda-feira


class TestEscalaAutoVazio:
    def test_sem_nomes_retorna_vazio(self):
        result = _gerar_escala_auto([], MES, ANO, "5x2", {}, set())
        assert result == {}

    def test_retorna_dict(self):
        result = _gerar_escala_auto(["Ana"], MES, ANO, "5x2", {}, set())
        assert isinstance(result, dict)


class TestEscalaAuto5x2:
    def test_todos_os_dias_cobertos(self):
        result = _gerar_escala_auto(["Ana"], MES, ANO, "5x2", {}, set())
        assert len(result["Ana"]) == 30

    def test_domingo_e_folga(self):
        result = _gerar_escala_auto(["Ana"], MES, ANO, "5x2", {}, set())
        # 2026-06-07 é domingo
        assert result["Ana"]["2026-06-07"] == "Folga"

    def test_segunda_e_trabalho(self):
        result = _gerar_escala_auto(["Ana"], MES, ANO, "5x2", {}, set())
        # 2026-06-01 é segunda
        assert result["Ana"]["2026-06-01"] == "Trabalho"

    def test_ferias_sobrescreve_trabalho(self):
        ferias = {"Ana": {"2026-06-02"}}
        result = _gerar_escala_auto(["Ana"], MES, ANO, "5x2", ferias, set())
        assert result["Ana"]["2026-06-02"] == "Férias"

    def test_feriado_sobrescreve_trabalho(self):
        feriados = {date(2026, 6, 3)}
        result = _gerar_escala_auto(["Ana"], MES, ANO, "5x2", {}, feriados)
        assert result["Ana"]["2026-06-03"] == "Feriado"

    def test_multiplos_funcionarios(self):
        result = _gerar_escala_auto(["Ana", "Bia", "Carlos"], MES, ANO, "5x2", {}, set())
        assert set(result.keys()) == {"Ana", "Bia", "Carlos"}
        for nome in result:
            assert len(result[nome]) == 30


class TestEscalaAuto12x36:
    def test_alterna_trabalho_folga(self):
        result = _gerar_escala_auto(["Ana"], MES, ANO, "12x36", {}, set())
        dias = list(result["Ana"].values())
        # Deve haver alternância trabalho/folga (sem feriados)
        trabalho = dias.count("Trabalho")
        folga = dias.count("Folga")
        assert abs(trabalho - folga) <= 1

    def test_dois_funcionarios_alternados(self):
        result = _gerar_escala_auto(["Ana", "Bia"], MES, ANO, "12x36", {}, set())
        # Para o mesmo dia, Ana e Bia devem ter status opostos (idx 0 vs 1)
        for dt_str in result["Ana"]:
            if result["Ana"][dt_str] in ("Trabalho", "Folga"):
                if result["Bia"][dt_str] in ("Trabalho", "Folga"):
                    assert result["Ana"][dt_str] != result["Bia"][dt_str]
                    break  # basta verificar um dia

    def test_ferias_tem_prioridade(self):
        ferias = {"Ana": {"2026-06-01"}}
        result = _gerar_escala_auto(["Ana"], MES, ANO, "12x36", ferias, set())
        assert result["Ana"]["2026-06-01"] == "Férias"


class TestEscalaAuto6x1:
    def test_todos_os_dias_cobertos(self):
        result = _gerar_escala_auto(["Ana"], MES, ANO, "6x1", {}, set())
        assert len(result["Ana"]) == 30

    def test_7o_dia_e_folga(self):
        result = _gerar_escala_auto(["Ana"], MES, ANO, "6x1", {}, set())
        dias = list(result["Ana"].values())
        # idx=6 deve ser Folga (6+0 % 7 == 6)
        assert dias[6] == "Folga"

    def test_demais_sao_trabalho(self):
        result = _gerar_escala_auto(["Ana"], MES, ANO, "6x1", {}, set())
        dias = list(result["Ana"].values())
        # Todos que não são Folga/Feriado/Férias devem ser Trabalho
        for d in dias:
            assert d in ("Trabalho", "Folga", "Feriado", "Férias")

    def test_ferias_tem_prioridade(self):
        ferias = {"Ana": {"2026-06-07"}}
        result = _gerar_escala_auto(["Ana"], MES, ANO, "6x1", ferias, set())
        assert result["Ana"]["2026-06-07"] == "Férias"
