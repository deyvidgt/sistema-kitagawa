"""Pedidos de compra: ciclo completo, regras e telas."""
import pytest
from streamlit.testing.v1 import AppTest


def _pedido_simples(banco, qtd_axe=10, qtd_par=50):
    itens = [{"codigo": "axe24510", "quantidade": qtd_axe, "custo": 80}]
    if qtd_par:
        itens.append({"codigo": "PAR-90", "quantidade": qtd_par})
    return banco.criar_pedido("Agropeças Ribeirão", itens, observacao="teste", usuario="ana")


def test_criar_pedido_numera_e_junta_itens(banco):
    p1 = _pedido_simples(banco)
    p2 = banco.criar_pedido("Hidráulica Paulista", [
        {"codigo": "EAT-3210", "quantidade": 2}, {"codigo": "eat-3210", "quantidade": 3},
        {"codigo": "FLT-HID", "quantidade": 0},  # quantidade zero é ignorada
    ])
    assert (p1["Numero"], p2["Numero"]) == (1, 2)
    assert banco.numero_pedido(p2["Numero"]) == "PC-0002"
    itens = banco.obter_itens_pedido(p2["ID"])
    assert itens["Codigo"].tolist() == ["EAT-3210"] and itens.iloc[0]["Qtd_Pedida"] == 5
    assert itens.iloc[0]["Custo_Unitario"] == pytest.approx(banco.obter_peca("EAT-3210")["Custo_Unitario"])
    pedido = banco.obter_pedido(p1["ID"])
    assert pedido["Status"] == banco.PED_ABERTO and pedido["Criado_Por"] == "ana"
    assert pedido["Valor_Total"] == pytest.approx(10 * 80 + 50 * 4.5)


def test_validacoes_ao_criar(banco):
    with pytest.raises(ValueError, match="fornecedor"):
        banco.criar_pedido("", [{"codigo": "PAR-90", "quantidade": 1}])
    with pytest.raises(ValueError, match="pelo menos uma"):
        banco.criar_pedido("X", [{"codigo": "PAR-90", "quantidade": 0}])
    with pytest.raises(banco.PecaNaoEncontrada):
        banco.criar_pedido("X", [{"codigo": "NAO-EXISTE", "quantidade": 1}])
    assert banco.obter_pedidos().empty


def test_ciclo_enviar_receber_parcial_e_completo(banco):
    novo = _pedido_simples(banco)
    saldo_axe = banco.obter_peca("AXE24510")["Quantidade_Atual"]
    banco.marcar_pedido_enviado(novo["ID"], "2026-10-10")
    assert banco.obter_pedido(novo["ID"])["Status"] == banco.PED_ENVIADO
    with pytest.raises(ValueError):
        banco.marcar_pedido_enviado(novo["ID"], "2026-10-10")  # já enviado

    r1 = banco.receber_pedido(novo["ID"], [{"codigo": "AXE24510", "quantidade": 4, "custo": 90}], nota_fiscal="NF 1",
                              responsavel="Ana (Almoxarifado)")
    assert r1["status"] == banco.PED_PARCIAL and r1["unidades"] == 4
    assert banco.obter_peca("AXE24510")["Quantidade_Atual"] == saldo_axe + 4
    mov = banco.obter_movimentacoes(codigo="AXE24510", limite=1).iloc[0]
    assert mov["Documento"] == "NF 1" and mov["Fornecedor"] == "Agropeças Ribeirão" and "PC-0001" in mov["Motivo"]
    assert banco.em_pedido_por_peca() == {"AXE24510": 6, "PAR-90": 50}

    with pytest.raises(ValueError, match="só faltam 6"):
        banco.receber_pedido(novo["ID"], [{"codigo": "AXE24510", "quantidade": 7}])
    with pytest.raises(ValueError, match="não faz parte"):
        banco.receber_pedido(novo["ID"], [{"codigo": "ROL-6205", "quantidade": 1}])
    assert banco.obter_peca("AXE24510")["Quantidade_Atual"] == saldo_axe + 4  # recusas não mexem no estoque

    r2 = banco.receber_pedido(novo["ID"], [{"codigo": "AXE24510", "quantidade": 6}, {"codigo": "PAR-90", "quantidade": 50}])
    assert r2["status"] == banco.PED_RECEBIDO
    pedido = banco.obter_pedido(novo["ID"])
    assert pedido["Percentual_Recebido"] == 100 and pedido["Valor_Pendente"] == 0 and pedido["Concluido_Em"]
    assert banco.em_pedido_por_peca() == {}
    eventos = banco.obter_eventos_pedido(novo["ID"])["Evento"].tolist()
    assert eventos.count("Mercadoria recebida") == 2 and "Enviado ao fornecedor" in eventos and "Pedido criado" in eventos
    with pytest.raises(ValueError):
        banco.receber_pedido(novo["ID"], [{"codigo": "PAR-90", "quantidade": 1}])


def test_recebimento_e_tudo_ou_nada(banco):
    novo = _pedido_simples(banco)
    antes = banco.obter_peca("AXE24510")["Quantidade_Atual"]
    with pytest.raises(ValueError):
        banco.receber_pedido(novo["ID"], [{"codigo": "AXE24510", "quantidade": 2}, {"codigo": "PAR-90", "quantidade": 999}])
    assert banco.obter_peca("AXE24510")["Quantidade_Atual"] == antes
    assert banco.obter_itens_pedido(novo["ID"])["Qtd_Recebida"].sum() == 0


def test_cancelar_e_editar(banco):
    novo = _pedido_simples(banco)
    banco.substituir_itens_pedido(novo["ID"], [{"codigo": "ROL-6205", "quantidade": 3}])
    assert banco.obter_itens_pedido(novo["ID"])["Codigo"].tolist() == ["ROL-6205"]
    banco.marcar_pedido_enviado(novo["ID"])
    with pytest.raises(ValueError, match="editar"):
        banco.substituir_itens_pedido(novo["ID"], [{"codigo": "PAR-90", "quantidade": 1}])
    banco.cancelar_pedido(novo["ID"], "fornecedor sem estoque")
    pedido = banco.obter_pedido(novo["ID"])
    assert pedido["Status"] == banco.PED_CANCELADO and pedido["Valor_Pendente"] == 0
    assert banco.em_pedido_por_peca() == {}
    with pytest.raises(ValueError):
        banco.cancelar_pedido(novo["ID"])


def test_atraso_e_desempenho(banco):
    novo = _pedido_simples(banco)
    banco.marcar_pedido_enviado(novo["ID"], "2000-01-01")
    assert bool(banco.obter_pedido(novo["ID"])["Atrasado"])
    banco.receber_pedido(novo["ID"], [{"codigo": "AXE24510", "quantidade": 10}, {"codigo": "PAR-90", "quantidade": 50}])
    assert not banco.obter_pedido(novo["ID"])["Atrasado"]
    desempenho = banco.desempenho_fornecedores()
    linha = desempenho[desempenho["Fornecedor"] == "Agropeças Ribeirão"].iloc[0]
    assert linha["Pedidos"] == 1 and linha["No_Prazo_Percentual"] == 0


def test_reposicao_desconta_o_que_ja_foi_pedido(banco):
    import estoque

    cfg = banco.obter_configuracoes()
    antes = estoque.calcular_reposicao_configurada(banco.obter_pecas(), banco.obter_fornecedores(), cfg).set_index("Codigo")
    codigo = antes.index[0]
    sugestao = int(antes.loc[codigo, "Sugestao"])
    fornecedor = antes.loc[codigo, "Fornecedor"] or "Agropeças Ribeirão"
    banco.criar_pedido(fornecedor, [{"codigo": codigo, "quantidade": sugestao}])
    depois = estoque.calcular_reposicao_configurada(banco.obter_pecas(), banco.obter_fornecedores(), cfg).set_index("Codigo")
    assert depois.loc[codigo, "Em_Pedido"] == sugestao and depois.loc[codigo, "Sugestao"] == 0


def test_historico_de_precos(banco):
    banco.movimentar_estoque("PAR-90", banco.ENTRADA, 10, custo_unitario=5.0, fornecedor="X")
    hist = banco.historico_precos("par-90")
    assert not hist.empty and hist.iloc[-1]["Custo_Unitario"] == pytest.approx(5.0) and hist.iloc[-1]["Fornecedor"] == "X"


def test_pdf_do_pedido(banco):
    pymupdf = pytest.importorskip("pymupdf")
    from relatorio_pdf import gerar_pdf_pedido

    novo = _pedido_simples(banco)
    banco.marcar_pedido_enviado(novo["ID"], "2026-10-20")
    forn = banco.obter_fornecedores().set_index("Nome").loc["Agropeças Ribeirão"].to_dict()
    forn["Nome"] = "Agropeças Ribeirão"
    dados = gerar_pdf_pedido(banco.obter_pedido(novo["ID"]), banco.obter_itens_pedido(novo["ID"]), forn, empresa="Oficina Kitagawa")
    texto = "\n".join(p.get_text() for p in pymupdf.open(stream=dados, filetype="pdf"))
    for trecho in ("Pedido de Compra PC-0001", "Agropeças Ribeirão", "12.345.678/0001-90", "20/10/2026", "AXE24510",
                   "Autorizado por", "R$ 1.025,00"):
        assert trecho in texto, trecho


def test_tela_pedidos_abre_e_cria(banco):
    at = AppTest.from_string("import pedidos\npedidos.pagina_pedidos()\n", default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    criar = [b for b in at.button if "Criar pedido" in b.label]
    assert criar, "botão de criar pedido deveria aparecer com peças a repor sugeridas"
    criar[0].click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(banco.obter_pedidos()) == 1
    assert at.session_state["ped_aberto"] == banco.obter_pedidos().iloc[0]["ID"]


def test_criar_pedido_com_lista_ja_aberta_nao_da_erro(banco):
    """Com pedidos na lista o filtro (ped_filtro) já foi desenhado quando o "Novo pedido" salva:
    mudar o filtro ali levantava StreamlitAPIException depois de o pedido já ter sido gravado."""
    _pedido_simples(banco, qtd_axe=3, qtd_par=0)
    at = AppTest.from_string("import pedidos\npedidos.pagina_pedidos()\n", default_timeout=60).run()
    criar = [b for b in at.button if "Criar pedido" in b.label]
    assert criar
    criar[0].click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(banco.obter_pedidos()) == 2
    assert at.session_state["ped_filtro"] == "pendentes"


def test_tela_detalhe_enviar_e_receber(banco):
    novo = _pedido_simples(banco, qtd_axe=3, qtd_par=0)
    at = AppTest.from_string("import pedidos\npedidos.pagina_pedidos()\n", default_timeout=60)
    at.session_state["ped_aberto"] = novo["ID"]
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    at.button(key=f"ped_enviar_{novo['ID']}").click()
    at.run()
    assert banco.obter_pedido(novo["ID"])["Status"] == banco.PED_ENVIADO
    # sessão nova (o simulador do Streamlit se perde com widgets após st.rerun dentro do clique)
    at = AppTest.from_string("import pedidos\npedidos.pagina_pedidos()\n", default_timeout=60)
    at.session_state["ped_aberto"] = novo["ID"]
    at.run()
    antes = banco.obter_peca("AXE24510")["Quantidade_Atual"]
    at.text_input(key=f"ped_nf_{novo['ID']}_0").input("NF 42")
    at.run()
    at.button(key=f"ped_receber_{novo['ID']}_0").click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert banco.obter_pedido(novo["ID"])["Status"] == banco.PED_RECEBIDO
    assert banco.obter_peca("AXE24510")["Quantidade_Atual"] == antes + 3
    assert banco.obter_movimentacoes(codigo="AXE24510", limite=1).iloc[0]["Documento"] == "NF 42"


def test_reposicao_gera_pedidos_por_fornecedor(banco):
    at = AppTest.from_string("import estoque\nestoque.pagina_reposicao()\n", default_timeout=60).run()
    assert not at.exception
    at.button(key="repo_gerar_pedidos").click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    pedidos = banco.obter_pedidos()
    assert len(pedidos) >= 2 and pedidos["Fornecedor"].is_unique
