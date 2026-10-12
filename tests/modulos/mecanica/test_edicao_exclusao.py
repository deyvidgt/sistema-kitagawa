"""Simulações de editar, excluir, renomear e estornar (bugs encontrados testando esses fluxos)."""
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest


def _sem_erros(at):
    assert not at.exception, [e.value for e in at.exception]


def _tela(corpo, estado=None):
    at = AppTest.from_string(corpo, default_timeout=60)
    for chave, valor in (estado or {}).items():
        at.session_state[chave] = valor
    return at.run()


# ---------------------------------------------------------------------------
# Banco
# ---------------------------------------------------------------------------

def test_peca_em_pedido_pendente_nao_pode_ser_excluida(banco):
    banco.cadastrar_peca({"Codigo": "X1", "Nome": "Peça X1"})
    pedido = banco.criar_pedido("Agropeças Ribeirão", [{"codigo": "X1", "quantidade": 5}], usuario="t")
    with pytest.raises(ValueError, match="pedido de compra"):
        banco.excluir_peca_definitivo("X1")
    banco.receber_pedido(pedido["ID"], [{"codigo": "X1", "quantidade": 5}], usuario="t")  # continua recebível


def test_peca_de_pedido_cancelado_pode_ser_excluida(banco):
    banco.cadastrar_peca({"Codigo": "X2", "Nome": "Peça X2"})
    pedido = banco.criar_pedido("Agropeças Ribeirão", [{"codigo": "X2", "quantidade": 1}], usuario="t")
    banco.cancelar_pedido(pedido["ID"], "teste", usuario="t")
    banco.excluir_peca_definitivo("X2")
    assert banco.obter_peca("X2") is None


def test_estorno_de_entrada_desfaz_o_custo_medio(banco):
    antes = banco.obter_peca("ROL-6310")["Custo_Unitario"]
    entrada = banco.movimentar_estoque("ROL-6310", banco.ENTRADA, 10, custo_unitario=500)
    assert banco.obter_peca("ROL-6310")["Custo_Unitario"] > antes
    banco.estornar_movimentacao(entrada["ID"])
    assert banco.obter_peca("ROL-6310")["Custo_Unitario"] == pytest.approx(antes, abs=0.01)


def test_renomear_almoxarifado_so_mudando_maiusculas(banco):
    banco.criar_almoxarifado("centro")
    assert banco.renomear_almoxarifado("centro", "Centro") == "Centro"
    assert banco.obter_almoxarifados() == ["Centro"]


def test_excluir_almoxarifado_recalcula_minimo_geral(banco):
    banco.criar_almoxarifado("A")
    banco.criar_almoxarifado("B")
    minimo_a = float(banco.saldos_por_almoxarifado("AXE24510").query("Almoxarifado == 'A'")["Minimo"].iloc[0])
    banco.atualizar_peca("AXE24510", {"Quantidade_Minima": 3}, almoxarifado="B")
    assert banco.obter_peca("AXE24510")["Quantidade_Minima"] == minimo_a + 3
    banco.excluir_almoxarifado("B")
    assert banco.obter_peca("AXE24510")["Quantidade_Minima"] == minimo_a


def test_renomear_fornecedor_leva_os_pedidos(banco):
    forn = banco.obter_fornecedores()
    id_forn = forn.loc[forn["Nome"] == "Hidráulica Paulista", "ID"].iloc[0]
    banco.criar_pedido("Hidráulica Paulista", [{"codigo": "FLT-HID", "quantidade": 2}], usuario="t")
    banco.salvar_fornecedor({"Nome": "Hidráulica SP"}, id_fornecedor=id_forn)
    assert len(banco.obter_pedidos(fornecedor="Hidráulica SP")) == 1


def test_custo_em_branco_no_pedido_usa_o_custo_da_peca(banco):
    custo = banco.obter_peca("FLT-HID")["Custo_Unitario"]
    pedido = banco.criar_pedido("Hidráulica Paulista", [{"codigo": "FLT-HID", "quantidade": 2, "custo": float("nan")}],
                                usuario="t")
    assert banco.obter_itens_pedido(pedido["ID"])["Custo_Unitario"].iloc[0] == custo


@pytest.mark.parametrize("campo", ["Custo_Unitario", "Quantidade_Minima", "Quantidade_Atual"])
def test_valores_negativos_recusados_no_cadastro(banco, campo):
    with pytest.raises(ValueError, match="negativo"):
        banco.cadastrar_peca({"Codigo": "NEG", "Nome": "Negativa", campo: -5})


def test_editar_peca_inexistente_avisa(banco):
    with pytest.raises(ValueError, match="não encontrada"):
        banco.atualizar_peca("NAOEXISTE", {"Nome": "x"})


# ---------------------------------------------------------------------------
# Importação de planilha simples
# ---------------------------------------------------------------------------

def test_importacao_com_celula_em_branco_nao_apaga_unidade_nem_categoria(banco):
    import telas_cadastro
    from estoque_logica import preparar_importacao

    antes = banco.obter_peca("OL-15W40")
    planilha = pd.DataFrame({"Codigo": ["OL-15W40", "NOVA1"], "Nome": ["", "Parafuso sextavado"],
                             "Categoria": ["", "Fixação"], "Unidade": ["", ""], "Custo_Unitario": ["", "1"]}, dtype=str)
    existentes = banco.obter_pecas(incluir_inativas=True)
    resultado = telas_cadastro.importar_pecas(preparar_importacao(planilha, existentes["Codigo"].tolist()), existentes)
    assert resultado["erros"] == []
    depois = banco.obter_peca("OL-15W40")
    assert (depois["Unidade"], depois["Categoria"]) == (antes["Unidade"], antes["Categoria"])
    assert banco.obter_peca("NOVA1")["Unidade"] == "pç"  # a peça nova continua ganhando a unidade sugerida


def test_importacao_com_linha_invalida_segue_com_as_outras(banco):
    import telas_cadastro
    from estoque_logica import preparar_importacao

    banco.movimentar_estoque("OL-15W40", banco.SAIDA, -0.5)  # saldo com vírgula: não pode virar 'un'
    planilha = pd.DataFrame({"Codigo": ["OL-15W40", "NOVA2"], "Nome": ["", "Outra"], "Unidade": ["un", "un"]}, dtype=str)
    existentes = banco.obter_pecas(incluir_inativas=True)
    resultado = telas_cadastro.importar_pecas(preparar_importacao(planilha, existentes["Codigo"].tolist()), existentes)
    assert len(resultado["erros"]) == 1 and resultado["novas"] == 1


# ---------------------------------------------------------------------------
# Telas
# ---------------------------------------------------------------------------

def test_renomear_almoxarifado_escolhido_no_topo_nao_quebra(banco):
    for nome in ("Alfa", "Beta"):
        banco.criar_almoxarifado(nome)
    script = "import menu, configuracoes\nmenu.seletor_almoxarifado()\nconfiguracoes._secao_almoxarifados()\n"
    at = _tela(script, {banco.CHAVE_SESSAO_ALMOX: "Beta"})
    at.text_input(key="almox_nome_1").input("Beta Nova")
    at.run()
    at.button(key="almox_ren_1").click()
    at.run()
    _sem_erros(at)
    assert banco.obter_almoxarifados() == ["Alfa", "Beta Nova"]
    assert at.session_state[banco.CHAVE_SESSAO_ALMOX] == "Beta Nova"


def test_editar_minimo_em_almoxarifado_sem_a_peca_comeca_em_zero(banco):
    banco.criar_almoxarifado("A")
    banco.criar_almoxarifado("Vazio")
    at = _tela("import telas_consulta\ntelas_consulta.dialogo_editar_peca('ROL-22216')\n",
               {banco.CHAVE_SESSAO_ALMOX: "Vazio"})
    _sem_erros(at)
    minimo = [n for n in at.number_input if "mínimo" in n.label.lower()][0]
    assert minimo.value == 0


def test_excluir_de_vez_some_quando_ha_historico_em_outro_almoxarifado(banco):
    banco.criar_almoxarifado("A")
    banco.criar_almoxarifado("B")
    banco.cadastrar_peca({"Codigo": "HX", "Nome": "Histórico em A"}, almoxarifado="A")
    banco.movimentar_estoque("HX", banco.ENTRADA, 1, almoxarifado="A")
    at = _tela("import telas_consulta\ntelas_consulta.dialogo_arquivar_peca('HX')\n", {banco.CHAVE_SESSAO_ALMOX: "B"})
    _sem_erros(at)
    assert not [b for b in at.button if "Excluir" in b.label]


def test_renomear_maquina_vale_em_todo_o_historico(banco):
    banco.executar_sql_escrita(
        "INSERT INTO controle_pneus (ID, Maquina, Posicao, Marca, Modelo, Horimetro_Instalacao, Data_Instalacao) "
        "VALUES ('p1', 'Trator Transbordo T1', 'X', 'm', 'm', 10, '01/01/2026')")
    banco.executar_sql_escrita(
        "INSERT INTO registro_manutencao (ID_OS, Data_Hora, Maquina, Mecanico, Horimetro, Tipo, Status, Diagnostico) "
        "VALUES ('os1', '01/01/2026 08:00:00', 'Trator Transbordo T1', 'João (Oficina)', 90, 'Corretiva', 'ok', 'x')")
    banco.atualizar_ultimo_horimetro("Trator Transbordo T1", 100)
    antigos = int((banco.obter_movimentacoes(almoxarifado=banco.ALMOX_TODOS)["Maquina"] == "Trator Transbordo T1").sum())
    assert antigos > 0
    at = _tela("import oficina\noficina.pagina_cadastros()\n")
    i = banco.obter_lista("maquinas").index("Trator Transbordo T1")
    at.button(key=f"maq_edit_{i}").click()
    at.run()
    at.text_input(key=f"maq_nome_{i}").input("Trator T1 Novo")
    at.run()
    at.button(key=f"maq_save_{i}").click()
    at.run()
    _sem_erros(at)
    assert banco.ler_df("SELECT Maquina FROM controle_pneus")["Maquina"].tolist() == ["Trator T1 Novo"]
    assert banco.ler_df("SELECT Maquina FROM historico_horimetros")["Maquina"].tolist() == ["Trator T1 Novo"]
    assert banco.ler_df("SELECT Maquina FROM registro_manutencao")["Maquina"].tolist() == ["Trator T1 Novo"]
    movs = banco.obter_movimentacoes(almoxarifado=banco.ALMOX_TODOS)
    assert (movs["Maquina"] == "Trator Transbordo T1").sum() == 0
    assert (movs["Maquina"] == "Trator T1 Novo").sum() == antigos
    assert "Trator T1 Novo" in banco.obter_compatibilidade()["Maquina"].tolist()


def test_renomear_pessoa_vale_nas_os_e_lancamentos_antigos(banco):
    banco.executar_sql_escrita(
        "INSERT INTO registro_manutencao (ID_OS, Data_Hora, Maquina, Mecanico, Horimetro, Tipo, Status, Diagnostico) "
        "VALUES ('os1', '01/01/2026 08:00:00', 'Trator Transbordo T1', 'João (Oficina)', 90, 'Corretiva', 'ok', 'x')")
    movs = banco.obter_movimentacoes(almoxarifado=banco.ALMOX_TODOS)
    antigos = int((movs["Responsavel"] == "João (Oficina)").sum())
    assert antigos > 0
    banco.renomear_item_lista("lista_mecanicos", "João (Oficina)", "João Silva")
    movs = banco.obter_movimentacoes(almoxarifado=banco.ALMOX_TODOS)
    assert (movs["Responsavel"] == "João Silva").sum() == antigos
    assert banco.ler_df("SELECT Mecanico FROM registro_manutencao")["Mecanico"].tolist() == ["João Silva"]
    assert "João (Oficina)" not in banco.obter_lista("mecanicos")
    with pytest.raises(ValueError, match="Já existe"):
        banco.renomear_item_lista("lista_mecanicos", "João Silva", "Carlos (Campo)")


def test_renomear_fazenda_vale_nas_saidas_antigas(banco):
    banco.adicionar_destino("colheita")
    banco.movimentar_estoque("AXE24510", banco.SAIDA, -1, destino="COLHEITA")
    assert banco.renomear_item_lista("lista_destinos", "COLHEITA", "frente  colheita") == "FRENTE COLHEITA"
    movs = banco.obter_movimentacoes(almoxarifado=banco.ALMOX_TODOS)
    assert (movs["Destino"] == "FRENTE COLHEITA").sum() == 1 and (movs["Destino"] == "COLHEITA").sum() == 0


def test_renomear_fornecedor_vale_nos_lancamentos_antigos(banco):
    forn = banco.obter_fornecedores()
    id_forn = forn.loc[forn["Nome"] == "Agropeças Ribeirão", "ID"].iloc[0]
    antigos = int((banco.obter_movimentacoes(almoxarifado=banco.ALMOX_TODOS)["Fornecedor"] == "Agropeças Ribeirão").sum())
    assert antigos > 0
    banco.salvar_fornecedor({"Nome": "Agropeças RP"}, id_fornecedor=id_forn)
    movs = banco.obter_movimentacoes(almoxarifado=banco.ALMOX_TODOS)
    assert (movs["Fornecedor"] == "Agropeças RP").sum() == antigos


# ---------------------------------------------------------------------------
# Outras telas
# ---------------------------------------------------------------------------

def _limpar_listas(banco):
    banco.executar_sql_escrita("DELETE FROM lista_maquinas")
    banco.executar_sql_escrita("DELETE FROM lista_mecanicos")


def test_os_sem_maquina_nem_mecanico_nao_grava(banco):
    _limpar_listas(banco)
    at = _tela("import oficina\noficina.pagina_ordens_servico()\n")
    at.number_input[0].set_value(100)
    at.text_area[0].input("troca de óleo")
    at.run()
    [b for b in at.button if "Gravar" in b.label][0].click()
    at.run()
    _sem_erros(at)
    assert banco.ler_df("SELECT COUNT(1) AS n FROM registro_manutencao")["n"].iloc[0] == 0
    assert any("máquina" in e.value for e in at.error)


def test_pneu_sem_maquina_nao_grava(banco):
    _limpar_listas(banco)
    at = _tela("import oficina\noficina.pagina_pneus()\n")
    [b for b in at.button if "Registrar" in b.label][0].click()
    at.run()
    _sem_erros(at)
    assert banco.ler_df("SELECT COUNT(1) AS n FROM controle_pneus")["n"].iloc[0] == 0


def test_saida_estornada_nao_conta_como_ultima_saida(banco):
    antes = banco.ultima_saida_por_peca().set_index("Codigo")["Ultima_Saida"].get("ORG-KIT")  # peça sem saídas
    saida = banco.movimentar_estoque("ORG-KIT", banco.SAIDA, -1)
    banco.estornar_movimentacao(saida["ID"])
    assert banco.ultima_saida_por_peca().set_index("Codigo")["Ultima_Saida"].get("ORG-KIT") == antes
