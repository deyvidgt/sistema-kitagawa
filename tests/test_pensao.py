# -*- coding: utf-8 -*-
"""Pensão alimentícia: formas de cálculo, dedução no IRRF, vigência, folha e comprovante."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import date

import pytest

from utils.calculos_trabalhistas import calcular_inss, calcular_irrf
from utils.pensao import calcular_descontos


def _irrf(bruto, inss, ded):
    r = calcular_irrf(bruto, 0, deducao_inss=inss, outras_deducoes=ded)
    return round(float(r["irrf"] if isinstance(r, dict) else r), 2)


class TestCalculo:
    BRUTO = 9000.0  # acima do redutor da Lei 15.270: IRRF cheio, a dedução faz diferença

    def test_pct_bruto_deduz_do_irrf(self):
        inss = calcular_inss(self.BRUTO)
        val, irrf = calcular_descontos([{"id": 1, "tipo_calculo": "pct_bruto", "percentual": 30}],
                                       self.BRUTO, inss, 0, 1621)
        assert val == {1: 2700.0}
        assert irrf == _irrf(self.BRUTO, inss, 2700.0)
        assert irrf < _irrf(self.BRUTO, inss, 0)

    def test_pct_liquido_fecha_o_ponto_fixo(self):
        inss = calcular_inss(self.BRUTO)
        val, irrf = calcular_descontos([{"id": 7, "tipo_calculo": "pct_liquido", "percentual": 25}],
                                       self.BRUTO, inss, 0, 1621)
        p = val[7]
        assert irrf == _irrf(self.BRUTO, inss, p)
        assert abs(p - 0.25 * (self.BRUTO - inss - irrf)) < 0.02

    def test_salario_minimo_fixo_e_varias(self):
        val, _ = calcular_descontos([
            {"id": 1, "tipo_calculo": "pct_salario_minimo", "percentual": 30},
            {"id": 2, "tipo_calculo": "valor_fixo", "valor_fixo": 350},
        ], 3000, calcular_inss(3000), 0, 1621)
        assert val == {1: 486.3, 2: 350.0}

    def test_folha_desconta_e_guarda_detalhe(self):
        from utils.folha_mensal import calcular_folha_funcionario
        sem = calcular_folha_funcionario(salario_base=self.BRUTO)
        com = calcular_folha_funcionario(salario_base=self.BRUTO,
                                         pensoes=[{"id": 3, "tipo_calculo": "pct_bruto", "percentual": 20}])
        assert com["pensao_alimenticia"] == 1800.0 and com["pensao_detalhe"] == {"3": 1800.0}
        assert com["irrf"] < sem["irrf"]
        assert round(com["liquido"], 2) == round(sem["liquido"] - 1800.0 + (sem["irrf"] - com["irrf"]), 2)
        assert com["inss"] == sem["inss"]


@pytest.fixture
def banco(monkeypatch):
    from utils.migrations import migrar_para_4_16
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE schema_version (versao TEXT PRIMARY KEY, data_aplicacao TIMESTAMP);
        INSERT INTO schema_version (versao) VALUES ('4.15');
        CREATE TABLE folha_mensal (id INTEGER PRIMARY KEY, funcionario TEXT, mes INTEGER, ano INTEGER,
            descontos_json TEXT, status TEXT);
    """)
    migrar_para_4_16(c)

    @contextmanager
    def _fake():
        yield c

    import utils.pensao as m
    monkeypatch.setattr(m, "get_connection", _fake)
    monkeypatch.setattr(m, "_audit", None)
    yield c
    c.close()


def test_migracao_e_vigencia(banco):
    from utils import pensao
    assert banco.execute("SELECT 1 FROM schema_version WHERE versao='4.16'").fetchone()
    a = pensao.cadastrar("ANA", "joão", "pct_bruto", 30, inicio=date(2026, 3, 1))
    pensao.cadastrar("ANA", "maria", "valor_fixo", valor_fixo=200, inicio=date(2026, 6, 15))
    assert [p["beneficiario"] for p in pensao.regras_da_competencia(5, 2026)["ANA"]] == ["JOÃO"]
    assert len(pensao.regras_da_competencia(6, 2026)["ANA"]) == 2  # começa no meio do mês: já vale
    pensao.encerrar(a, date(2026, 8, 31))
    assert len(pensao.regras_da_competencia(8, 2026)["ANA"]) == 2  # vale no mês do fim
    assert [p["beneficiario"] for p in pensao.regras_da_competencia(9, 2026)["ANA"]] == ["MARIA"]
    assert pensao.regras_da_competencia(2, 2026) == {}
    assert [p["id"] for p in pensao.listar()] != [a]


def test_validacoes(banco):
    from utils import pensao
    with pytest.raises(ValueError):
        pensao.cadastrar("ANA", "", "pct_bruto", 30)
    with pytest.raises(ValueError):
        pensao.cadastrar("ANA", "X", "pct_bruto", 0)
    with pytest.raises(ValueError):
        pensao.cadastrar("ANA", "X", "valor_fixo", valor_fixo=0)
    with pytest.raises(ValueError):
        pensao.cadastrar("ANA", "X", "pct_bruto", 30, inicio=date(2026, 5, 1), fim=date(2026, 4, 1))


def test_comprovante_anual(banco, monkeypatch):
    from utils import pensao
    import utils.documentos_rh as drh
    monkeypatch.setattr(drh, "_dados_empresa", lambda: {"nome": "KITAGAWA", "cnpj": "", "endereco": ""})
    pid = pensao.cadastrar("ANA", "JOÃO", "pct_bruto", 30, inicio=date(2026, 1, 1))
    for mes, valor in ((1, 900.0), (2, 950.5)):
        banco.execute("INSERT INTO folha_mensal (funcionario, mes, ano, descontos_json, status) VALUES (?,?,?,?,?)",
                      ("ANA", mes, 2026, json.dumps({"pensao_detalhe": {str(pid): valor}}), "fechada"))
    banco.execute("INSERT INTO folha_mensal (funcionario, mes, ano, descontos_json, status) VALUES "
                  "('ANA', 3, 2026, '{}', 'rascunho')")
    assert pensao.descontos_do_ano(pid, 2026) == [(1, 900.0, "fechada"), (2, 950.5, "fechada")]
    assert pensao.comprovante_anual(pid, 2026)[:4] == b"%PDF"
    assert pensao.comprovante_anual(999, 2026) is None
