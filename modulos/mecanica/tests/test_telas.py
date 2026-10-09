"""Executa as telas no simulador do Streamlit (AppTest) e confere que não há erros."""
import pytest
from streamlit.testing.v1 import AppTest

PAGINAS = [
    ("estoque", "pagina_inicio"),
    ("estoque", "pagina_movimentar"),
    ("estoque", "pagina_consultar"),
    ("estoque", "pagina_reposicao"),
    ("estoque", "pagina_historico"),
    ("estoque", "pagina_cadastro"),
    ("estoque", "pagina_fornecedores"),
    ("estoque", "pagina_relatorios"),
    ("oficina", "pagina_ordens_servico"),
    ("oficina", "pagina_pneus"),
    ("oficina", "pagina_dashboard_manutencao"),
    ("oficina", "pagina_cadastros"),
    ("oficina", "pagina_exportar"),
]


def _rodar(modulo, funcao, estado=None):
    at = AppTest.from_string(f"import {modulo}\n{modulo}.{funcao}()\n", default_timeout=60)
    for chave, valor in (estado or {}).items():
        at.session_state[chave] = valor
    return at.run()


def _sem_erros(at):
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("modulo,funcao", PAGINAS)
def test_paginas_abrem_sem_erro(banco, modulo, funcao):
    _sem_erros(_rodar(modulo, funcao))


def test_fluxo_entrada_pela_tela(banco):
    antes = banco.obter_peca("AXE24510")["Quantidade_Atual"]
    at = _rodar("estoque", "pagina_movimentar", {"mov_tipo": banco.ENTRADA, "mov_codigo": "AXE24510"})
    _sem_erros(at)
    at.number_input(key="mov_qtd_0_AXE24510").set_value(6)
    at.text_input(key="mov_doc_0").input("NF 999")
    at.run()
    at.button(key="mov_ok_0").click()
    at.run()
    _sem_erros(at)
    assert banco.obter_peca("AXE24510")["Quantidade_Atual"] == antes + 6
    mov = banco.obter_movimentacoes(codigo="AXE24510", limite=1).iloc[0]
    assert mov["Tipo"] == banco.ENTRADA and mov["Documento"] == "NF 999"
    assert at.session_state["mov_form_n"] == 1  # formulário foi limpo


def test_fluxo_saida_exige_responsavel_e_saldo(banco):
    banco.cadastrar_peca({"Codigo": "UI-1", "Nome": "Peça UI", "Quantidade_Atual": 2})
    at = _rodar("estoque", "pagina_movimentar", {"mov_tipo": banco.SAIDA, "mov_codigo": "UI-1"})
    _sem_erros(at)
    assert at.button(key="mov_ok_0").disabled  # sem responsável
    at.selectbox(key="mov_resp_0").set_value("João (Oficina)")
    at.number_input(key="mov_qtd_0_UI-1").set_value(5)
    at.run()
    assert at.button(key="mov_ok_0").disabled  # saldo insuficiente
    at.number_input(key="mov_qtd_0_UI-1").set_value(2)
    at.run()
    assert not at.button(key="mov_ok_0").disabled
    at.button(key="mov_ok_0").click()
    at.run()
    _sem_erros(at)
    assert banco.obter_peca("UI-1")["Quantidade_Atual"] == 0


def test_fluxo_ajuste_pela_tela(banco):
    banco.cadastrar_peca({"Codigo": "UI-2", "Nome": "Peça UI 2", "Quantidade_Atual": 9})
    at = _rodar("estoque", "pagina_movimentar", {"mov_tipo": banco.AJUSTE, "mov_codigo": "UI-2"})
    assert at.button(key="mov_ok_0").disabled  # contagem igual ao saldo
    at.number_input(key="mov_cont_0_UI-2").set_value(7)
    at.run()
    at.button(key="mov_ok_0").click()
    at.run()
    _sem_erros(at)
    assert banco.obter_peca("UI-2")["Quantidade_Atual"] == 7


def test_cadastro_pela_tela(banco):
    at = _rodar("estoque", "pagina_cadastro")
    _sem_erros(at)
    at.text_input(key="cad_codigo_0").input("ui-novo")
    at.text_input(key="cad_nome_0").input("Peça cadastrada pela tela")
    at.number_input(key="cad_saldo_0").set_value(4)
    submit = [b for b in at.button if "Cadastrar peça" in str(b.label)][0]
    submit.click()
    at.run()
    _sem_erros(at)
    peca = banco.obter_peca("UI-NOVO")
    assert peca is not None and peca["Quantidade_Atual"] == 4


def test_cadastro_duplicado_mostra_erro(banco):
    at = _rodar("estoque", "pagina_cadastro")
    at.text_input(key="cad_codigo_0").input("AXE24510")
    at.text_input(key="cad_nome_0").input("Duplicada")
    [b for b in at.button if "Cadastrar peça" in str(b.label)][0].click()
    at.run()
    _sem_erros(at)
    assert any("Já existe" in e.value for e in at.error)


def test_consulta_com_busca_abre_ficha(banco):
    at = _rodar("estoque", "pagina_consultar")
    at.text_input(key="consulta_busca").input("AXE24510")
    at.run()
    _sem_erros(at)
    assert any("Filtro de Óleo do Motor" in m.value for m in at.markdown)


def test_consulta_sem_resultado(banco):
    at = _rodar("estoque", "pagina_consultar")
    at.text_input(key="consulta_busca").input("zzzz-nao-existe")
    at.run()
    _sem_erros(at)
    assert at.warning


def test_historico_com_busca(banco):
    at = _rodar("estoque", "pagina_historico")
    at.text_input(key="hist_busca").input("colhedora")
    at.run()
    _sem_erros(at)


def test_relatorios_todos_os_periodos(banco):
    for periodo in ["30 dias", "180 dias", "365 dias"]:
        _sem_erros(_rodar("estoque", "pagina_relatorios", {"rel_periodo": periodo}))


def test_telas_com_banco_vazio(tmp_path, monkeypatch):
    """Banco migrado sem nenhuma peça: telas devem mostrar orientação, não erro."""
    import sqlite3

    import streamlit as st

    caminho = tmp_path / "vazio.db"
    conn = sqlite3.connect(caminho)
    conn.execute("CREATE TABLE estoque_pecas (Codigo TEXT PRIMARY KEY, Nome TEXT, Marca TEXT, Modelo_Medidas TEXT, Quantidade_Atual INTEGER, Quantidade_Minima INTEGER)")
    conn.execute("INSERT INTO estoque_pecas VALUES ('TMP', 'Temp', '', '', 0, 0)")
    conn.commit()
    conn.close()
    monkeypatch.setenv("KITAGAWA_DB_LOCAL", str(caminho))
    monkeypatch.chdir(tmp_path)
    st.cache_resource.clear()
    import database

    database.inicializar_banco_dados()
    database.excluir_peca_definitivo("TMP")
    for modulo, funcao in PAGINAS:
        _sem_erros(_rodar(modulo, funcao))
    st.cache_resource.clear()


def _rodar_dialogo(funcao, argumento):
    codigo = f"import estoque\nestoque.{funcao}.__wrapped__({argumento!r})\n"
    return AppTest.from_string(codigo, default_timeout=60).run()


def test_dialogo_editar_peca(banco):
    at = _rodar_dialogo("dialogo_editar_peca", "AXE24510")
    _sem_erros(at)
    [t for t in at.text_input if t.label.startswith("Nome da peça")][0].input("Filtro EDITADO")
    [b for b in at.button if "Salvar alterações" in b.label][0].click()
    at.run()
    _sem_erros(at)
    assert banco.obter_peca("AXE24510")["Nome"] == "Filtro EDITADO"


def test_dialogo_arquivar_peca(banco):
    at = _rodar_dialogo("dialogo_arquivar_peca", "ORG-KIT")
    [b for b in at.button if "Sim, arquivar" in b.label][0].click()
    at.run()
    _sem_erros(at)
    assert banco.obter_peca("ORG-KIT")["Ativo"] == 0


def test_dialogo_novo_fornecedor(banco):
    at = _rodar_dialogo("dialogo_fornecedor", None)
    [t for t in at.text_input if t.label == "Nome *"][0].input("Fornecedor Teste")
    [b for b in at.button if b.label == "💾 Salvar"][0].click()
    at.run()
    _sem_erros(at)
    assert "Fornecedor Teste" in banco.obter_fornecedores()["Nome"].tolist()


def test_recebimento_de_pedido_pela_reposicao(banco):
    at = _rodar("estoque", "pagina_reposicao")
    _sem_erros(at)
    seletor = [s for s in at.selectbox if s.key and s.key.startswith("receb_") and s.key.endswith("_resp")][0]
    fornecedor = seletor.key[len("receb_"):-len("_resp")]
    antes = len(banco.obter_movimentacoes())
    seletor.set_value("João (Oficina)")
    at.run()
    at.text_input(key=f"receb_{fornecedor}_nf").input("NF 555")
    at.run()
    at.button(key=f"receb_{fornecedor}_ok").click()
    at.run()
    _sem_erros(at)
    novos = banco.obter_movimentacoes().head(len(banco.obter_movimentacoes()) - antes)
    assert not novos.empty
    assert (novos["Tipo"] == banco.ENTRADA).all() and (novos["Documento"] == "NF 555").all()
    assert (novos["Fornecedor"] == fornecedor).all()


def test_importacao_de_planilha(banco):
    import pandas as pd

    import estoque
    from estoque_logica import preparar_importacao

    planilha = pd.DataFrame(
        {
            "Código": ["IMP-1", "AXE24510"],
            "Descrição": ["Peça importada", ""],
            "Qtd": ["3", "50"],
            "Máquinas": ["Trator Transbordo T1; Trator Transbordo T2", ""],
        }
    )
    existentes = banco.obter_pecas(incluir_inativas=True)
    nome_antes = banco.obter_peca("AXE24510")["Nome"]
    categoria_antes = banco.obter_peca("AXE24510")["Categoria"]
    resultado = estoque.importar_pecas(preparar_importacao(planilha, existentes["Codigo"].tolist()), existentes)
    assert resultado == {"novas": 1, "atualizadas": 1, "ajustes": 1, "erros": []}
    assert banco.obter_peca("IMP-1")["Quantidade_Atual"] == 3
    assert sorted(banco.obter_compatibilidade("IMP-1")["Maquina"]) == ["Trator Transbordo T1", "Trator Transbordo T2"]
    atualizada = banco.obter_peca("AXE24510")
    # Colunas ausentes na planilha não sobrescrevem o cadastro
    assert atualizada["Quantidade_Atual"] == 50
    assert atualizada["Nome"] == nome_antes and atualizada["Categoria"] == categoria_antes


def test_codigo_lido_nao_cadastrado_tem_atalho_para_cadastro(banco, monkeypatch):
    import navegacao

    monkeypatch.setattr(navegacao, "PAGINAS", {})
    at = _rodar("estoque", "pagina_movimentar", {"mov_tipo": banco.ENTRADA, "mov_peca_0_scan": "1256786789625"})
    _sem_erros(at)
    assert any("1256786789625" in w.value and "não está cadastrado" in w.value for w in at.warning)
    # o aviso continua depois de outra interação (antes sumia e o botão não funcionava)
    at.run()
    assert any("1256786789625" in w.value for w in at.warning)
    at.button(key="mov_peca_0_cadastrar").click()
    at.run()
    _sem_erros(at)
    assert at.session_state["cad_codigo_prefill"] == "1256786789625"
    assert at.session_state["cad_voltar"] == "movimentar"

    # Tela de cadastro abre com o código preenchido; ao cadastrar, volta para o lançamento com a peça
    cad = _rodar("estoque", "pagina_cadastro", {"cad_codigo_prefill": "1256786789625", "cad_voltar": "movimentar"})
    _sem_erros(cad)
    assert cad.text_input(key="cad_codigo_0").value == "1256786789625"
    cad.text_input(key="cad_nome_0").input("Peça nova lida pela câmera")
    [b for b in cad.button if "Cadastrar peça" in str(b.label)][0].click()
    cad.run()
    _sem_erros(cad)
    assert banco.obter_peca("1256786789625")["Nome"] == "Peça nova lida pela câmera"
    assert cad.session_state["mov_codigo"] == "1256786789625"


def test_consulta_por_codigo_inexistente_oferece_cadastro(banco):
    at = _rodar("estoque", "pagina_consultar")
    at.text_input(key="consulta_busca").input("7891234567895")
    at.run()
    _sem_erros(at)
    assert at.button(key="consulta_cadastrar") is not None
    at = _rodar("estoque", "pagina_consultar")
    at.text_input(key="consulta_busca").input("xyzxyz")  # palavra sem números: só o aviso comum
    at.run()
    assert any("Tente uma palavra mais curta" in w.value for w in at.warning)


def test_mecanico_nao_ve_botao_de_cadastro(banco):
    at = _rodar("estoque", "pagina_movimentar", {
        "usuario": {"ID": "x", "Usuario": "m", "Nome": "M", "Perfil": "mecanico"}, "mov_peca_0_scan": "999888777"})
    _sem_erros(at)
    assert not [b for b in at.button if b.key == "mov_peca_0_cadastrar"]
    assert any("Peça ao almoxarifado" in c.value for c in at.caption)


def test_importacao_sem_codigo_e_celula_vazia(banco):
    import pandas as pd

    import estoque
    from estoque_logica import preparar_importacao

    antes = banco.obter_peca("AXE24510")
    planilha = pd.DataFrame({
        "Código": ["", "AXE24510"],
        "Descrição": ["Peça sem código", ""],
        "Qtd": ["", ""],          # em branco: a peça nova fica com 0 e a existente não é zerada
        "Mínimo": ["2", ""],
    })
    existentes = banco.obter_pecas(incluir_inativas=True)
    resultado = estoque.importar_pecas(preparar_importacao(planilha, existentes["Codigo"].tolist()), existentes)
    assert resultado == {"novas": 1, "atualizadas": 1, "ajustes": 0, "erros": []}
    nova = banco.obter_pecas(incluir_inativas=True).set_index("Nome").loc["Peça sem código"]
    assert nova["Codigo"].startswith("SC-") and nova["Quantidade_Atual"] == 0 and nova["Quantidade_Minima"] == 2
    depois = banco.obter_peca("AXE24510")
    assert depois["Quantidade_Atual"] == antes["Quantidade_Atual"]
    assert depois["Quantidade_Minima"] == antes["Quantidade_Minima"]


def test_cadastro_sem_codigo_gera_codigo_automatico(banco):
    primeiro = banco.cadastrar_peca({"Nome": "Abraçadeira sem código"})
    segundo = banco.cadastrar_peca({"Codigo": "  ", "Nome": "Outra sem código", "Quantidade_Atual": 4})
    assert (primeiro, segundo) == ("SC-00001", "SC-00002")
    assert banco.obter_peca(segundo)["Quantidade_Atual"] == 4
    with pytest.raises(ValueError, match="nome"):
        banco.cadastrar_peca({"Codigo": "X-1", "Nome": ""})
