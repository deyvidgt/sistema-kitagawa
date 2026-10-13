# Abre a aba Abastecimento do RH no modo demonstração (sem banco) e passa por
# todas as telas, como um usuário faria. Falha se alguma tela der erro.
# Rode na pasta do RH:  pytest tests/modulos/abastecimento
import pytest
from streamlit.testing.v1 import AppTest

SCRIPT = ("from modulos.abastecimento.integracao import aba_abastecimento\n"
          "aba_abastecimento()\n")
PAGINAS = ["dashboard", "frota", "custos", "novo_registro", "registros", "importacao",
           "veiculos", "condutores", "import_log", "historico"]


@pytest.fixture(autouse=True)
def _modo_demo(monkeypatch):
    monkeypatch.setenv("KITAGAWA_DEMO", "1")


def _entrar(perfil_rh="gestor", pagina=None):
    at = AppTest.from_string(SCRIPT, default_timeout=60)
    at.session_state["usuario_logado"] = "teste.rh"
    at.session_state["_rbac_perfil_cache"] = {"usuario": "teste.rh", "perfil": perfil_rh}
    if pagina:
        at.session_state["_abs_pagina"] = pagina
    return at.run()


def _sem_erros(at):
    assert not at.exception, [e.value for e in at.exception]
    erros = [e.value for e in at.error]
    assert not erros, erros


@pytest.mark.parametrize("pagina", PAGINAS)
def test_todas_as_telas_abrem(pagina):
    at = _entrar(pagina=pagina)
    _sem_erros(at)
    assert at.session_state["_abs_pagina"] == pagina
    assert at.session_state["usuario"] == {"usuario": "teste.rh", "perfil": "admin"}


def test_operador_nao_ve_historico():
    at = _entrar("abastecimento", pagina="historico")
    _sem_erros(at)
    assert at.session_state["usuario"]["perfil"] == "operador"
    assert not any("Histórico" in o for o in at.button_group(key="_abs_pagina").options)
    assert at.session_state["_abs_pagina"] == "dashboard"


def test_backup_fica_em_importar_sem_telas_de_senha_e_usuarios():
    at = _entrar(pagina="importacao")
    _sem_erros(at)
    assert any("Backup" in t.label for t in at.tabs)
    assert not any("Configura" in o for o in at.button_group(key="_abs_pagina").options)
    rotulos = [b.label for b in at.button] + [t.label for t in at.text_input]
    assert not any("senha" in r.lower() or "usuário" in r.lower() for r in rotulos)


def test_editar_veiculo_mostra_dados_do_veiculo_escolhido():
    at = _entrar(pagina="veiculos")
    at.selectbox(key="sel_edit").select("XYZ9876").run()
    _sem_erros(at)
    assert at.text_input(key="np_XYZ9876").value == "XYZ9876"
    assert at.text_input(key="nm_XYZ9876").value == "HILUX SRV"


def test_lancar_manutencao_sem_litros():
    at = _entrar(pagina="novo_registro")
    [s for s in at.selectbox if "Produto" in s.label][0].select("FILTRO")
    [n for n in at.number_input if "Valor" in n.label][0].set_value(350.0)  # litros fica 0
    at.run()
    [b for b in at.button if "FINALIZAR" in b.label][0].click()
    at.run()
    _sem_erros(at)
    assert any("Registro salvo" in s.value for s in at.success)


def test_sem_secrets_mostra_como_configurar(monkeypatch):
    monkeypatch.delenv("KITAGAWA_DEMO")
    from modulos.abastecimento import db
    monkeypatch.setattr(db, "credenciais", lambda: None)
    at = _entrar()
    assert not at.exception
    assert any("não configurado" in t.value for t in at.title)
    assert any("[abastecimento]" in c.value for c in at.code)
