# -*- coding: utf-8 -*-
"""Entradas fora do esperado nos cálculos e validações (achados da bateria de testes de 2026-10-15)."""
from datetime import date

import pytest


class TestRescisaoTipoInvalido:
    """Tipo desconhecido calculava em silêncio como pedido de demissão (sem aviso indenizado)."""

    @pytest.mark.parametrize("tipo", ["inexistente", "", "demitido"])
    def test_tipo_desconhecido_levanta_erro(self, tipo):
        from utils.calculos_trabalhistas import calcular_rescisao
        with pytest.raises(ValueError, match="Tipo de demissão"):
            calcular_rescisao(3000.0, date(2020, 1, 10), date(2026, 10, 15), tipo)

    @pytest.mark.parametrize("tipo", [" SEM_JUSTA_CAUSA ", "Sem Justa Causa"])
    def test_maiusculas_e_espacos_sao_aceitos(self, tipo):
        from utils.calculos_trabalhistas import calcular_rescisao
        r1 = calcular_rescisao(3000.0, date(2020, 1, 10), date(2026, 10, 15), tipo)
        r2 = calcular_rescisao(3000.0, date(2020, 1, 10), date(2026, 10, 15), "sem_justa_causa")
        assert r1["total_liquido"] == r2["total_liquido"]


class TestFolhaEntradas:
    def test_insalubridade_em_maiusculas(self):
        from utils.folha_mensal import calcular_folha_funcionario
        a = calcular_folha_funcionario(2000.0, adicional_insalubridade="MAXIMO")
        b = calcular_folha_funcionario(2000.0, adicional_insalubridade="maximo")
        assert a["adicional_insalubridade"] == b["adicional_insalubridade"] > 0

    def test_horas_negativas_nao_reduzem_proventos(self):
        from utils.folha_mensal import calcular_folha_funcionario
        r = calcular_folha_funcionario(2000.0, horas_extras_50=-10, horas_extras_100=-5,
                                       adicional_noturno_h=-3)
        assert r["horas_extras_50"] == r["horas_extras_100"] == r["adicional_noturno"] == 0
        assert r["total_proventos"] == pytest.approx(2000.0)

    def test_desconto_de_faltas_nao_passa_do_salario(self):
        from utils.folha_mensal import calcular_folha_funcionario
        r = calcular_folha_funcionario(2000.0, faltas=40)
        assert r["desconto_falta"] == pytest.approx(2000.0)


class TestCpfDigitosNaoAscii:
    def test_digitos_arabes_recusados(self):
        from utils.cpf_cripto import validar_cpf_formato
        assert validar_cpf_formato("529.982.247-25") is True
        assert validar_cpf_formato("٥٢٩٩٨٢٢٤٧٢٥") is False

    def test_pis_e_cnpj_com_digitos_arabes_recusados(self):
        from utils.cpf_cripto import validar_cnpj, validar_pis
        assert validar_cnpj("11.222.333/0001-81") is True
        assert validar_cnpj("١١٢٢٢٣٣٣٠٠٠١٨١") is False
        assert validar_pis("١٢٠١١٢٢٣٣٤٤") is False


class TestBancoHorasReferenciaRepetida:
    """referencia_id repetido devia ser ignorado (INSERT OR IGNORE), não virar erro."""

    def test_segunda_vez_retorna_true_sem_duplicar(self, tmp_path, monkeypatch):
        import sqlite3
        from contextlib import contextmanager
        import utils.banco_horas as bh

        db = tmp_path / "bh.db"

        @contextmanager
        def _conn():
            c = sqlite3.connect(db)
            try:
                yield c
                c.commit()
            finally:
                c.close()

        monkeypatch.setattr(bh, "get_connection", _conn)
        bh.criar_tabela_banco_horas()
        kw = dict(nome="ANA", tipo="CREDITO", horas=2.0, data=date(2026, 10, 1),
                  origem="PONTO", referencia_id=7)
        assert bh.registrar_lancamento(**kw) is True
        assert bh.registrar_lancamento(**kw) is True
        with _conn() as c:
            assert c.execute("SELECT COUNT(*) FROM banco_horas").fetchone()[0] == 1
