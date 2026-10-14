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


# ── Frota do Abastecimento nos outros módulos ────────────────────────────────

def test_frota_no_demo_e_sem_banco(monkeypatch, db_abastecimento_intacto):
    from modulos.abastecimento import db, integracao
    integracao.frota.clear()
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    placas = [v["placa"] for v in integracao.frota()]
    assert "ABC1234" in placas and "DRONE-001" in placas
    assert integracao.rotulo_veiculo({"placa": "ABC1234", "modelo": "VOLVO"}) == "ABC1234 — VOLVO"

    integracao.frota.clear()
    monkeypatch.delenv("KITAGAWA_DEMO")
    monkeypatch.setattr(db, "credenciais", lambda: None)
    assert integracao.frota() == []
    integracao.frota.clear()


def test_frota_tira_inativos(monkeypatch):
    import pandas as pd
    from modulos.abastecimento import db, integracao
    integracao.frota.clear()
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    monkeypatch.setattr(db, "credenciais", lambda: {"url": "x", "key": "y"})
    monkeypatch.setattr(db, "get_veiculos", lambda: pd.DataFrame([
        dict(placa="AAA1111", modelo="HILUX", tipo="Caminhonete", status="Ativo"),
        dict(placa="BBB2222", modelo="VELHO", tipo="Caminhão", status="Inativo"),
        dict(placa="CCC3333", modelo="", tipo="Trator", status="Manutenção")]))
    assert [v["placa"] for v in integracao.frota()] == ["AAA1111", "CCC3333"]
    integracao.frota.clear()


def test_mecanica_maquinas_juntam_a_frota():
    from modulos.mecanica.banco_pedidos import mesclar_frota
    lista = mesclar_frota(["ABC1234 — VOLVO", "TRT0001 — JOHN DEERE"],
                          ["Trator Transbordo T1", "abc1234 - volvo"])
    assert "TRT0001 — JOHN DEERE" in lista and "Trator Transbordo T1" in lista
    assert "ABC1234 — VOLVO" not in lista  # mesma máquina com outra grafia: fica a do módulo


def test_transporte_puxa_veiculo_da_frota(monkeypatch):
    import pandas as pd
    import modulos.abastecimento.integracao as abs_int
    import utils.transporte_nr31 as t
    monkeypatch.setattr(t, "st", sys.modules["streamlit"])  # pode ter sido importado com um st falso
    monkeypatch.setattr(t, "listar_veiculos", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(abs_int, "frota", lambda: [{"placa": "ABC1234", "modelo": "VOLVO FH", "tipo": "Caminhão"}])
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string("import utils.transporte_nr31 as t\nt._tab_veiculos()\n", default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    at.selectbox(key="trp_frota_abs").select("ABC1234").run()
    assert at.text_input(key="trp_placa").value == "ABC1234"
    assert at.text_input(key="trp_marca").value == "VOLVO FH"
