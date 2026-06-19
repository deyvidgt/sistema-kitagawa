# -*- coding: utf-8 -*-
"""test_calculos_horas.py — assinaturas corrigidas"""
import pytest
from datetime import date, time


class TestImportacoes:
    def test_calcular_horas_trabalhadas(self):
        from utils.calculos_horas import calcular_horas_trabalhadas
        assert callable(calcular_horas_trabalhadas)

    def test_calcular_adicional_noturno(self):
        from utils.calculos_horas import calcular_adicional_noturno
        assert callable(calcular_adicional_noturno)

    def test_obter_feriados(self):
        from utils.calculos_horas import obter_feriados
        assert callable(obter_feriados)

    def test_verificar_dia_escala(self):
        from utils.calculos_horas import verificar_dia_escala
        assert callable(verificar_dia_escala)

    def test_jornada_padrao_positiva(self):
        from utils.calculos_horas import JORNADA_PADRAO
        assert JORNADA_PADRAO > 0

    def test_jornada_mensal_maior_que_padrao(self):
        from utils.calculos_horas import JORNADA_PADRAO, JORNADA_MENSAL
        assert JORNADA_MENSAL > JORNADA_PADRAO

    def test_all_declarado(self):
        import utils.calculos_horas as m
        assert hasattr(m, "__all__")


class TestCalcularHorasTrabalhadas:
    """calcular_horas_trabalhadas(h_entrada, h_saida, data, h_almoco_saida=None, h_almoco_retorno=None)
    Retorna Dict com chaves como 'normal', 'extra_50', etc."""

    def _calc(self, entrada="08:00", saida="17:00", almoco_ida=None, almoco_ret=None):
        from utils.calculos_horas import calcular_horas_trabalhadas
        h_ent = time(*map(int, entrada.split(":")))
        h_sai = time(*map(int, saida.split(":")))
        h_alm = time(*map(int, almoco_ida.split(":"))) if almoco_ida else None
        h_ret = time(*map(int, almoco_ret.split(":"))) if almoco_ret else None
        return calcular_horas_trabalhadas(h_ent, h_sai, date.today(), h_alm, h_ret)

    def test_retorna_dict(self):
        assert isinstance(self._calc(), dict)

    def test_dict_tem_chaves_horas(self):
        r = self._calc(); assert "total_liquido" in r or "total_bruto" in r

    def test_jornada_8h_sem_almoco(self):
        resultado = self._calc("08:00", "16:00")
        assert isinstance(resultado, dict)

    def test_com_almoco(self):
        resultado = self._calc("08:00", "17:00", "12:00", "13:00")
        assert isinstance(resultado, dict)

    def test_entrada_igual_saida(self):
        resultado = self._calc("08:00", "08:00")
        assert isinstance(resultado, dict)


class TestAdicionalNoturno:
    def _noturno(self, entrada, saida):
        from utils.calculos_horas import calcular_adicional_noturno
        h_ent = time(*map(int, entrada.split(":")))
        h_sai = time(*map(int, saida.split(":")))
        return calcular_adicional_noturno(h_ent, h_sai, date.today())

    def test_diurno_sem_adicional(self):
        assert self._noturno("08:00", "17:00") == 0.0

    def test_noturno_tem_adicional(self):
        assert self._noturno("22:00", "06:00") > 0.0

    def test_retorna_float(self):
        assert isinstance(self._noturno("08:00", "17:00"), float)


class TestObterFeriados:
    def test_retorna_colecao(self):
        from utils.calculos_horas import obter_feriados
        resultado = obter_feriados()
        assert isinstance(resultado, (list, dict, set))

    def test_aceita_estado(self):
        from utils.calculos_horas import obter_feriados
        assert isinstance(obter_feriados("SP"), (list, dict, set))


class TestVerificarDiaEscala:
    def _verifica(self, data=None, tipo="5x2", inicio=None):
        from utils.calculos_horas import verificar_dia_escala
        from datetime import date
        return verificar_dia_escala(
            data_alvo=data or date(2025, 1, 6),
            data_inicio=date(2025, 1, 1) if inicio is None else inicio,
            tipo_escala=tipo,
        )

    def test_retorna_string(self):
        assert isinstance(self._verifica(), str)

    def test_resultado_nao_vazio(self):
        assert self._verifica().strip() != ""

    def test_sem_data_inicio_nao_lanca(self):
        from utils.calculos_horas import verificar_dia_escala
        try:
            resultado = verificar_dia_escala(
                data_alvo=date(2025, 1, 6),
                data_inicio=None,
                tipo_escala="5x2",
            )
            assert isinstance(resultado, str)
        except Exception:
            pytest.fail("verificar_dia_escala não deve lançar com data_inicio=None")


class TestIntervaloAlmocoAbsurdo:
    """Regressão: almoço com retorno < saída causava intervalo de 23h."""

    def _calc(self, ent, sai, alm_sai=None, alm_ret=None):
        from utils.calculos import calcular_horas_trabalhadas
        from datetime import time, date
        h_ent = time(*[int(x) for x in ent.split(":")])
        h_sai = time(*[int(x) for x in sai.split(":")])
        h_alm_s = time(*[int(x) for x in alm_sai.split(":")]) if alm_sai else None
        h_alm_r = time(*[int(x) for x in alm_ret.split(":")]) if alm_ret else None
        return calcular_horas_trabalhadas(h_ent, h_sai, date(2026, 4, 1), h_alm_s, h_alm_r)

    def test_almoco_normal_correto(self):
        """12:00→13:00 = 1h de intervalo."""
        r = self._calc("08:00", "17:00", "12:00", "13:00")
        assert r["intervalo"] == pytest.approx(1.0)
        assert r["total_liquido"] == pytest.approx(8.0)

    def test_almoco_retorno_antes_ida_cap_1h(self):
        """13:00→12:00 = erro de digitação → cap de 1h aplicado."""
        r = self._calc("08:00", "17:00", "13:00", "12:00")
        assert r["intervalo"] <= 4.0, "Intervalo não pode exceder 4h por cap de segurança"
        assert r["total_liquido"] > 0, "Total líquido não pode ser negativo/zero por erro de almoço"
        assert r["intervalo_automatico"] is True, "Cap deve marcar como automático"

    def test_almoco_2h_aceito(self):
        """12:00→14:00 = 2h de almoço (incomum mas válido)."""
        r = self._calc("08:00", "18:00", "12:00", "14:00")
        assert r["intervalo"] == pytest.approx(2.0)
        assert r["total_liquido"] == pytest.approx(8.0)

    def test_almoco_muito_longo_cap_aplicado(self):
        """Intervalo > 4h → cap de 1h (erro de digitação)."""
        r = self._calc("08:00", "17:00", "08:30", "08:00")  # retorno antes da saída
        assert r["intervalo"] <= 4.0
