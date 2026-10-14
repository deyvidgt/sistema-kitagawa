# Condutores x funcionários do RH: ativo, desligado ou terceiro (sem acento/maiúscula).
import pytest

from modulos.abastecimento import sincronia_rh


@pytest.fixture
def rh(monkeypatch):
    monkeypatch.setattr(sincronia_rh, "fonte_pessoas",
                        lambda: {"ativos": ["José da Silva"], "demitidos": ["Maria Souza"]})


def test_situacao_compara_sem_acento(rh):
    assert sincronia_rh.situacao_rh("JOSE DA SILVA") == "ativo"
    assert sincronia_rh.situacao_rh("maria  souza") == "desligado"
    assert sincronia_rh.situacao_rh("PEDRO TERCEIRO") == "fora"
    assert "desligado" in sincronia_rh.texto_rh("MARIA SOUZA")


def test_sem_rh_nao_classifica(monkeypatch):
    monkeypatch.setattr(sincronia_rh, "fonte_pessoas", None)
    assert sincronia_rh.situacao_rh("JOSE") is None and sincronia_rh.texto_rh("JOSE") == ""


def test_rh_fora_do_ar_nao_quebra(monkeypatch):
    def _falha():
        raise ConnectionError("sem rede")
    monkeypatch.setattr(sincronia_rh, "fonte_pessoas", _falha)
    assert sincronia_rh.situacao_rh("JOSE") is None
