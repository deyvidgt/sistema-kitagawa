# -*- coding: utf-8 -*-
"""
test_calculos_validacao_extra.py
================================
Testes para as funções de utils/calculos_validacao.py ainda sem cobertura:
  - validar_horarios()             — strings e objects time
  - validar_jornada_diaria()       — limites CLT
  - validar_compliance()           — dias consecutivos
  - validar_horas_extras_excessivas() — modo simples e modo DataFrame

Executar:
    pytest test_calculos_validacao_extra.py -v
"""
import pytest
from datetime import time
import pandas as pd


# ═══════════════════════════════════════════════════════════════════════════════
# validar_horarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarHorarios:

    def _val(self, ent, sai, virada=False):
        from utils.calculos_validacao import validar_horarios
        return validar_horarios(ent, sai, permite_virada=virada)

    def test_horario_valido_retorna_true(self):
        ok, msg = self._val("08:00", "17:00")
        assert ok is True
        assert msg == ""

    def test_aceita_objeto_time(self):
        ok, _ = self._val(time(8, 0), time(17, 0))
        assert ok is True

    def test_entrada_none_invalido(self):
        ok, msg = self._val(None, "17:00")
        assert ok is False
        assert len(msg) > 0

    def test_saida_none_invalido(self):
        ok, msg = self._val("08:00", None)
        assert ok is False

    def test_formato_invalido_retorna_false(self):
        ok, _ = self._val("abc", "17:00")
        assert ok is False

    def test_entrada_igual_saida_invalido(self):
        ok, msg = self._val("08:00", "08:00")
        assert ok is False
        assert len(msg) > 0

    def test_saida_antes_entrada_invalido_sem_virada(self):
        ok, _ = self._val("17:00", "08:00", virada=False)
        assert ok is False

    def test_saida_antes_entrada_valido_com_virada(self):
        ok, _ = self._val("22:00", "06:00", virada=True)
        assert ok is True

    def test_turno_normal_8h(self):
        ok, _ = self._val("08:00", "17:00")
        assert ok is True

    def test_string_com_segundos_invalido(self):
        """_parse_hhmm só aceita HH:MM — HH:MM:SS retorna False (formato não suportado)."""
        ok, _ = self._val("08:00:00", "17:00:00")
        assert ok is False  # formato HH:MM:SS não é suportado por _parse_hhmm


# ═══════════════════════════════════════════════════════════════════════════════
# validar_jornada_diaria (calculos_validacao — retorna tupla)
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarJornadaDiariaValidacao:

    def _val(self, horas, limite=None):
        from utils.calculos_validacao import validar_jornada_diaria
        return validar_jornada_diaria(horas) if limite is None else validar_jornada_diaria(horas, limite)

    def test_8h_valido(self):
        ok, msg = self._val(8.0)
        assert ok is True and msg == ""

    def test_zero_invalido(self):
        ok, msg = self._val(0.0)
        assert ok is False and len(msg) > 0

    def test_negativo_invalido(self):
        ok, msg = self._val(-1.0)
        assert ok is False

    def test_acima_limite_invalido(self):
        ok, msg = self._val(13.0, 12.0)
        assert ok is False and len(msg) > 0

    def test_exatamente_no_limite_valido(self):
        ok, _ = self._val(12.0, 12.0)
        assert ok is True

    def test_retorna_tupla_bool_str(self):
        resultado = self._val(8.0)
        assert isinstance(resultado, tuple)
        assert isinstance(resultado[0], bool)
        assert isinstance(resultado[1], str)


# ═══════════════════════════════════════════════════════════════════════════════
# validar_compliance — dias consecutivos
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarCompliance:

    def _df_escala(self, pares):
        """Cria DataFrame de escala a partir de lista de (data_str, status)."""
        return pd.DataFrame(pares, columns=["data", "status"])

    def _val(self, nome, df, limite=7):
        from utils.calculos_validacao import validar_compliance
        return validar_compliance(nome, df, limite_dias_consecutivos=limite)

    def test_sem_dias_consecutivos_retorna_vazio(self):
        df = self._df_escala([
            ("2026-03-02", "Trabalho"),
            ("2026-03-03", "Folga"),
            ("2026-03-04", "Trabalho"),
        ])
        alertas = self._val("João", df, limite=2)
        assert alertas == []

    def test_acima_do_limite_gera_alerta(self):
        pares = [(f"2026-03-{d:02d}", "Trabalho") for d in range(2, 11)]
        df = self._df_escala(pares)
        alertas = self._val("Ana", df, limite=7)
        assert len(alertas) > 0

    def test_mensagem_contem_nome(self):
        pares = [(f"2026-03-{d:02d}", "Trabalho") for d in range(2, 11)]
        df = self._df_escala(pares)
        alertas = self._val("Maria Silva", df, limite=7)
        assert any("Maria Silva" in a for a in alertas)

    def test_df_vazio_retorna_vazio(self):
        alertas = self._val("Pedro", pd.DataFrame(), limite=7)
        assert alertas == []

    def test_df_none_retorna_vazio(self):
        from utils.calculos_validacao import validar_compliance
        alertas = validar_compliance("Func", None, 7)
        assert alertas == []

    def test_retorna_lista(self):
        df = self._df_escala([("2026-03-02", "Folga")])
        resultado = self._val("Func", df)
        assert isinstance(resultado, list)

    def test_status_folga_nao_conta(self):
        pares = [(f"2026-03-{d:02d}", "Folga") for d in range(2, 12)]
        df = self._df_escala(pares)
        alertas = self._val("Func", df, limite=3)
        assert alertas == []


# ═══════════════════════════════════════════════════════════════════════════════
# validar_horas_extras_excessivas
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarHorasExtrasExcessivas:

    def _val(self, e50, e100=0.0, limite=2.0):
        from utils.calculos_validacao import validar_horas_extras_excessivas
        return validar_horas_extras_excessivas(e50, e100, limite)

    def test_dentro_limite_valido(self):
        ok, msg = self._val(1.0, 0.5, limite=2.0)
        assert ok is True and msg == ""

    def test_acima_limite_invalido(self):
        ok, msg = self._val(2.0, 1.0, limite=2.0)
        assert ok is False and len(msg) > 0

    def test_zero_extras_valido(self):
        ok, _ = self._val(0.0, 0.0, limite=2.0)
        assert ok is True

    def test_exatamente_no_limite_valido(self):
        ok, _ = self._val(2.0, 0.0, limite=2.0)
        assert ok is True

    def test_retorna_tupla(self):
        resultado = self._val(1.0)
        assert isinstance(resultado, tuple) and len(resultado) == 2

    def test_modo_dataframe_sem_excesso(self):
        from utils.calculos_validacao import validar_horas_extras_excessivas
        df = pd.DataFrame({
            "nome":      ["Ana", "Ana", "Bob"],
            "extra_50":  [2.0,   2.0,   1.0],
            "extra_100": [0.0,   0.0,   0.0],
        })
        alertas = validar_horas_extras_excessivas(df, 40.0)
        assert isinstance(alertas, list)
        assert alertas == []  # 4h total < 40h limite

    def test_modo_dataframe_com_excesso(self):
        from utils.calculos_validacao import validar_horas_extras_excessivas
        df = pd.DataFrame({
            "nome":      ["Ana"] * 5,
            "extra_50":  [10.0] * 5,
            "extra_100": [0.0]  * 5,
        })
        alertas = validar_horas_extras_excessivas(df, 40.0)  # 50h > 40h
        assert len(alertas) > 0

    def test_modo_dataframe_vazio_retorna_lista_vazia(self):
        from utils.calculos_validacao import validar_horas_extras_excessivas
        alertas = validar_horas_extras_excessivas(pd.DataFrame(), 40.0)
        assert alertas == []
