# -*- coding: utf-8 -*-
"""Os "Sobre" dos módulos de estoque no Sobre o Sistema do RH e o log de importações na Auditoria."""
import sys
import types

import pytest

from tests.test_modulos_estoque import _streamlit_real


@pytest.fixture(autouse=True)
def streamlit_de_verdade(monkeypatch):
    """Alguns testes do RH trocam o streamlit por um mock: os módulos importados nessa hora
    ficam presos a ele. Usa o real e o devolve a quem ficou preso (o monkeypatch desfaz no fim)."""
    if not isinstance(sys.modules.get("streamlit"), types.ModuleType):
        # MagicMock responde a qualquer hasattr (até __path__): o _streamlit_real o tomaria pelo real
        monkeypatch.delitem(sys.modules, "streamlit", raising=False)
    _streamlit_real(monkeypatch)
    real = sys.modules["streamlit"]
    for nome, mod in list(sys.modules.items()):
        if (nome.startswith("modulos.") or nome == "abas.configuracoes") \
                and getattr(mod, "st", real) is not real:
            monkeypatch.setattr(mod, "st", real)


@pytest.mark.parametrize("pacote", ["insumos", "mecanica", "abastecimento"])
def test_sobre_de_cada_modulo(pacote):
    mod = __import__(f"modulos.{pacote}.integracao", fromlist=["sobre"])
    info = mod.sobre()
    assert set(info) == {"modulo", "versao", "data", "banco"}
    assert info["versao"] and info["banco"]


@pytest.fixture
def db_abastecimento_intacto():
    """O modo_demo troca as funções de db (para o processo todo): devolve as originais no fim."""
    import sys
    from modulos.abastecimento import db
    antes = dict(vars(db))
    tinha_demo = "modulos.abastecimento.modo_demo" in sys.modules
    yield
    for nome, valor in antes.items():
        setattr(db, nome, valor)
    if not tinha_demo:  # a próxima importação precisa rodar o modo_demo de novo (e trocar as funções)
        sys.modules.pop("modulos.abastecimento.modo_demo", None)
        import modulos.abastecimento as pacote
        if hasattr(pacote, "modo_demo"):
            delattr(pacote, "modo_demo")


def test_abastecimento_sem_banco_e_no_demo(monkeypatch, db_abastecimento_intacto):
    from modulos.abastecimento import integracao, db
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    monkeypatch.setattr(db, "credenciais", lambda: None)
    assert integracao.sobre()["banco"] == "não configurado"
    assert integracao.log_importacoes() is None

    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    assert "demonstração" in integracao.sobre()["banco"]
    df = integracao.log_importacoes()
    assert list(df["arquivo"]) == ["planilha_exemplo.xlsx"]


def test_sobre_o_sistema_mostra_os_modulos(monkeypatch):
    import abas.configuracoes as cfg
    monkeypatch.setattr(cfg, "st", sys.modules["streamlit"])  # a tela pode ter sido importada com um st falso
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string("from abas.configuracoes import _tab_sobre_sistema\n_tab_sobre_sistema()\n",
                             default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    tabela = at.dataframe[0].value
    assert list(tabela["Módulo"]) == ["🌱 Insumos Agrícolas", "🔧 Estoque de Peças", "⛽ Abastecimento"]
