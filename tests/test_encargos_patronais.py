"""Encargos patronais configuráveis — fonte única para provisões, GFIP e DCTFWeb."""
import sys

import pytest

from utils import constantes_trabalhistas as ct


@pytest.fixture
def salvo(monkeypatch):
    """Simula o valor gravado na configuração 'encargos_patronais'."""
    valor = {}

    def _fake(chave, default=None):
        return valor.get("v", default) if chave == "encargos_patronais" else default

    import utils.db_config as _dbc
    monkeypatch.setattr(_dbc, "get_json_config", _fake)
    if "db_config" in sys.modules:
        monkeypatch.setattr(sys.modules["db_config"], "get_json_config", _fake)
    return valor


def test_padrao_e_contribuicao_sobre_folha(salvo):
    enc = ct.encargos_patronais()
    assert enc["regime"] == "folha"
    assert (enc["patronal"], enc["rat"], enc["terceiros"]) == (0.20, 0.03, 0.058)


def test_produtor_rural_sem_patronal_na_folha(salvo):
    salvo["v"] = {"regime": "produtor_rural_pf"}
    enc = ct.encargos_patronais()
    assert enc["patronal"] == 0.0 and enc["rat"] == 0.0
    assert enc["terceiros"] == pytest.approx(0.027)


def test_percentual_editado_prevalece(salvo):
    salvo["v"] = {"regime": "folha", "patronal": 0.20, "rat": 0.012, "terceiros": 0.045}
    enc = ct.encargos_patronais()
    assert enc["rat"] == 0.012 and enc["terceiros"] == 0.045


def test_regime_desconhecido_ou_valor_invalido_volta_ao_padrao(salvo):
    salvo["v"] = {"regime": "xyz", "rat": "abc"}
    enc = ct.encargos_patronais()
    assert enc["regime"] == "folha" and enc["rat"] == 0.03


def test_provisoes_seguem_o_regime(salvo):
    from utils.calculos_trabalhistas import calcular_provisoes_mensais
    r = calcular_provisoes_mensais(2000.0)
    assert r["provisao_inss_patronal"] == pytest.approx(400.0)
    assert r["provisao_rat_terceiros"] == pytest.approx(2000.0 * (0.03 + 0.058))

    salvo["v"] = {"regime": "produtor_rural_pf"}
    r = calcular_provisoes_mensais(2000.0)
    assert r["provisao_inss_patronal"] == 0.0
    assert r["provisao_rat_terceiros"] == pytest.approx(54.0)
