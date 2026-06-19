# -*- coding: utf-8 -*-
"""
tests/test_validacoes.py
Tests for CPF validation, date utilities, and business-rule helpers.

Run:
    pytest tests/test_validacoes.py -v
"""
import pytest
import re


# ─────────────────────────────────────────────────────────────────────────────
# HELPER: extract the validator so tests don't depend on Streamlit context
# ─────────────────────────────────────────────────────────────────────────────

def _validar_cpf(cpf: str) -> bool:
    """Algoritmo módulo-11 idêntico ao implementado em utils/funcionarios.py"""
    digits = re.sub(r"\D", "", cpf)
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    soma = sum(int(d) * (10 - i) for i, d in enumerate(digits[:9]))
    r1 = 0 if (soma * 10 % 11) >= 10 else (soma * 10 % 11)
    soma = sum(int(d) * (11 - i) for i, d in enumerate(digits[:10]))
    r2 = 0 if (soma * 10 % 11) >= 10 else (soma * 10 % 11)
    return r1 == int(digits[9]) and r2 == int(digits[10])


# ─────────────────────────────────────────────────────────────────────────────
# CPF — Casos de validade
# ─────────────────────────────────────────────────────────────────────────────

class TestCPFValidos:
    """CPFs com dígitos verificadores corretos devem retornar True."""

    VALIDOS = [
        "529.982.247-25",   # CPF canônico de testes
        "529982247-25",     # sem pontos
        "52998224725",      # só dígitos
        "123.456.789-09",
        "111.444.777-35",
        "987.654.321-00",   # CPF válido verificado (substitui 146.512.483-80)
        "220.174.680-02",   # CPF válido verificado (substitui 135.985.870-07)
    ]

    @pytest.mark.parametrize("cpf", VALIDOS)
    def test_cpf_valido(self, cpf):
        assert _validar_cpf(cpf) is True, f"Deveria ser válido: {cpf}"


class TestCPFInvalidos:
    """CPFs com dígito errado ou sequência inválida devem retornar False."""

    INVALIDOS = [
        "529.982.247-26",   # último dígito errado
        "529.982.247-35",   # ambos errados
        "111.111.111-11",   # sequência repetida
        "222.222.222-22",
        "333.333.333-33",
        "444.444.444-44",
        "555.555.555-55",
        "666.666.666-66",
        "777.777.777-77",
        "888.888.888-88",
        "999.999.999-99",
        "000.000.000-00",
        "123.456.789-10",   # dígito errado
        "000.000.001-00",   # dígito errado (substitui 000.000.001-91 que era válido)
    ]

    @pytest.mark.parametrize("cpf", INVALIDOS)
    def test_cpf_invalido(self, cpf):
        assert _validar_cpf(cpf) is False, f"Deveria ser inválido: {cpf}"


class TestCPFFormatos:
    """Formatos variados do mesmo CPF válido."""

    def test_com_pontos_e_traço(self):
        assert _validar_cpf("529.982.247-25") is True

    def test_sem_pontos_com_traco(self):
        assert _validar_cpf("529982247-25") is True

    def test_so_digitos(self):
        assert _validar_cpf("52998224725") is True

    def test_com_espacos_extras(self):
        # Strip é responsabilidade do chamador, mas o regex \D remove espaços
        assert _validar_cpf(" 529.982.247-25 ") is True

    def test_string_vazia_retorna_false(self):
        assert _validar_cpf("") is False

    def test_curto_demais_retorna_false(self):
        assert _validar_cpf("123.456") is False

    def test_longo_demais_retorna_false(self):
        assert _validar_cpf("123.456.789-001") is False

    def test_letras_retorna_false(self):
        assert _validar_cpf("abc.def.ghi-jk") is False


# ─────────────────────────────────────────────────────────────────────────────
# Validações de horário (calculos.py)
# ─────────────────────────────────────────────────────────────────────────────

class TestValidarHorarios:
    """Tests for validar_horarios() in calculos.py"""

    def test_horarios_validos_retorna_true(self):
        from utils.calculos import validar_horarios
        from datetime import time
        ok, msg = validar_horarios(time(8, 0), time(17, 0))
        assert ok is True
        assert msg == ""

    def test_entrada_igual_saida_invalida(self):
        from utils.calculos import validar_horarios
        from datetime import time
        ok, msg = validar_horarios(time(8, 0), time(8, 0))
        assert ok is False
        assert len(msg) > 0

    def test_nenhum_horario_invalido(self):
        from utils.calculos import validar_horarios
        ok, msg = validar_horarios(None, None)
        assert ok is False

    def test_virada_de_meia_noite_permitida(self):
        from utils.calculos import validar_horarios
        from datetime import time
        # Saída antes da entrada → virada de dia → válida com permite_virada=True
        ok, _ = validar_horarios(time(22, 0), time(6, 0), permite_virada=True)
        assert ok is True

    def test_virada_de_meia_noite_bloqueada(self):
        from utils.calculos import validar_horarios
        from datetime import time
        ok, msg = validar_horarios(time(22, 0), time(6, 0), permite_virada=False)
        assert ok is False


# ─────────────────────────────────────────────────────────────────────────────
# Validações de jornada diária
# ─────────────────────────────────────────────────────────────────────────────

class TestValidarJornadaDiaria:

    def test_jornada_normal_sem_alerta(self):
        from utils.calculos import validar_jornada_diaria
        msg = validar_jornada_diaria(8.0)
        assert msg is None

    def test_jornada_exatamente_no_limite_sem_alerta(self):
        from utils.calculos import validar_jornada_diaria
        msg = validar_jornada_diaria(10.0)
        assert msg is None

    def test_jornada_acima_do_limite_retorna_mensagem(self):
        from utils.calculos import validar_jornada_diaria
        msg = validar_jornada_diaria(12.0)
        assert msg is not None
        assert isinstance(msg, str)
        assert len(msg) > 0

    def test_jornada_zero_sem_alerta(self):
        from utils.calculos import validar_jornada_diaria
        msg = validar_jornada_diaria(0.0)
        assert msg is None


# ─────────────────────────────────────────────────────────────────────────────
# Formatadores
# ─────────────────────────────────────────────────────────────────────────────

class TestFormatadores:

    def test_formatar_cpf_com_mascara(self):
        """CPF sem formatação recebe máscara."""
        try:
            from utils.formatadores import formatar_cpf
            assert formatar_cpf("52998224725") == "529.982.247-25"
        except (ImportError, AttributeError):
            pytest.skip("formatar_cpf não disponível")

    def test_formatar_telefone(self):
        try:
            from utils.formatadores import formatar_telefone
            result = formatar_telefone("11987654321")
            assert "987" in result
        except (ImportError, AttributeError):
            pytest.skip("formatar_telefone não disponível")


# ─────────────────────────────────────────────────────────────────────────────
# Contrato de Experiência — datas e alertas
# ─────────────────────────────────────────────────────────────────────────────

class TestContratoExperiencia:
    """Verifica lógica de datas de contrato de experiência."""

    def test_45_dias_apos_admissao(self):
        from datetime import date, timedelta
        admissao = date(2026, 1, 1)
        fim_exp = admissao + timedelta(days=45)
        assert fim_exp == date(2026, 2, 15)

    def test_90_dias_apos_admissao(self):
        from datetime import date, timedelta
        admissao = date(2026, 1, 1)
        fim_exp = admissao + timedelta(days=90)
        assert fim_exp == date(2026, 4, 1)

    def test_vencido_quando_data_passada(self):
        from datetime import date, timedelta
        hoje = date.today()
        fim_exp_passado = hoje - timedelta(days=5)
        dias_restantes = (fim_exp_passado - hoje).days
        assert dias_restantes < 0  # vencido

    def test_vencendo_quando_dentro_15_dias(self):
        from datetime import date, timedelta
        hoje = date.today()
        fim_exp_proximo = hoje + timedelta(days=10)
        dias_restantes = (fim_exp_proximo - hoje).days
        assert 0 <= dias_restantes <= 15

    def test_ok_quando_mais_de_15_dias(self):
        from datetime import date, timedelta
        hoje = date.today()
        fim_exp_futuro = hoje + timedelta(days=30)
        dias_restantes = (fim_exp_futuro - hoje).days
        assert dias_restantes > 15


# ─────────────────────────────────────────────────────────────────────────────
# DSR (Descanso Semanal Remunerado)
# ─────────────────────────────────────────────────────────────────────────────

class TestDSR:
    """Smoke tests for calcular_dsr_mensal (full tests are in test_calculos.py)."""

    def _df_semana(self, extra_50=2.0, extra_100=0.0):
        import pandas as pd
        rows = []
        for dia in range(1, 6):  # Seg–Sex
            rows.append({
                "data": f"2026-03-0{dia}",
                "extra_50": extra_50 if dia == 3 else 0.0,
                "extra_100": extra_100 if dia == 4 else 0.0,
            })
        return pd.DataFrame(rows)

    def test_sem_extras_dsr_zero(self):
        from utils.calculos import calcular_dsr_mensal
        import pandas as pd
        df = pd.DataFrame([
            {"data": f"2026-03-0{d}", "extra_50": 0.0, "extra_100": 0.0}
            for d in range(1, 6)
        ])
        resultado = calcular_dsr_mensal(df, 2500.0)
        assert resultado["valor_dsr"] == 0.0

    def test_com_extras_dsr_positivo(self):
        from utils.calculos import calcular_dsr_mensal
        df = self._df_semana(extra_50=4.0)
        resultado = calcular_dsr_mensal(df, 2500.0)
        assert resultado["valor_dsr"] > 0.0
        assert resultado["semanas_com_extra"] >= 1

    def test_df_vazio_retorna_zeros(self):
        from utils.calculos import calcular_dsr_mensal
        import pandas as pd
        resultado = calcular_dsr_mensal(pd.DataFrame(), 2500.0)
        assert resultado["valor_dsr"] == 0.0

    def test_salario_zero_retorna_dsr_zero(self):
        from utils.calculos import calcular_dsr_mensal
        df = self._df_semana(extra_50=4.0)
        resultado = calcular_dsr_mensal(df, 0.0)
        assert resultado["valor_dsr"] == 0.0
