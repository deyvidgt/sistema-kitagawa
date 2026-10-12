"""Quantidades com vírgula (L, kg, m) e embalagens de compra (cx c/ 100, balde de 20 L)."""
import io

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from estoque_logica import (
    calcular_reposicao,
    descrever_embalagem,
    embalagens_para_quantidade,
    fmt_qtd,
    nivel_percentual,
    numero_qtd,
    preparar_importacao,
    preparar_recebimento,
    qtd_permitida,
    situacao,
    sugerir_embalagem,
    sugerir_unidade,
    texto_pedido,
)

# ---------------------------------------------------------------------------
# Regras puras
# ---------------------------------------------------------------------------


def test_numero_e_formato_brasileiro():
    assert numero_qtd("2,5") == 2.5 and numero_qtd("1.250,75") == 1250.75 and numero_qtd(3.0) == 3
    assert isinstance(numero_qtd(3.0), int)
    assert fmt_qtd(2.5) == "2,5" and fmt_qtd(1250) == "1.250" and fmt_qtd(0.125, "kg") == "0,125 kg"
    assert fmt_qtd(-2.5) == "-2,5"


def test_so_unidades_a_granel_aceitam_virgula():
    assert qtd_permitida(2.5, "L") and qtd_permitida(0.5, "kg") and qtd_permitida(3, "pç")
    assert not qtd_permitida(2.5, "un") and not qtd_permitida(1.5, "cx")


def test_situacao_e_nivel_com_saldo_fracionado():
    # 0,5 L não é "em falta" (antes o int() arredondava para 0)
    assert situacao(0.5, 0) == "🟢 OK"
    assert situacao(0.5, 2) == "🟡 Repor"
    assert situacao(0, 2) == "🔴 Em falta"
    assert nivel_percentual(2.5, 0, 10) == 25


def test_sugestoes_pelo_nome():
    assert sugerir_unidade("Óleo Motor 15W40") == "L"
    assert sugerir_unidade("Filtro de óleo do motor") == "un"  # filtro é contado, mesmo tendo 'óleo' no nome
    assert sugerir_unidade("Graxa EP2") == "kg"
    assert sugerir_unidade("Parafuso M12") == "pç"
    assert sugerir_unidade("Coisa qualquer") is None
    assert sugerir_embalagem("Óleo 15W40 (balde 20 L)") == ("balde", 20)
    assert sugerir_embalagem("Parafuso M8 cx c/ 100") == ("cx", 100)
    assert sugerir_embalagem("Parafuso M8") is None


def test_embalagens_arredondam_para_cima():
    assert embalagens_para_quantidade(250, 100, "pç") == 3
    assert embalagens_para_quantidade(2.5, 1, "L") == 2.5  # avulso a granel: compra o que precisa
    assert embalagens_para_quantidade(2.5, 1, "un") == 3
    assert descrever_embalagem("cx", 100, "pç") == "cx c/ 100 pç"
    assert descrever_embalagem("balde", 20, "L") == "balde de 20 L"
    assert descrever_embalagem("", 1, "un") == ""


def test_reposicao_sugere_em_embalagens_fechadas():
    pecas = pd.DataFrame([{
        "Codigo": "PAR", "Nome": "Parafuso", "Fornecedor": "", "Unidade": "pç", "Quantidade_Atual": 10,
        "Quantidade_Minima": 50, "Estoque_Maximo": 260, "Custo_Unitario": 0.5,
        "Embalagem_Compra": "cx", "Qtd_Por_Embalagem": 100,
    }])
    lista = calcular_reposicao(pecas, pd.DataFrame(columns=["Codigo", "Consumo"]), pd.DataFrame(columns=["Nome", "Prazo_Entrega_Dias"]))
    item = lista.iloc[0]
    assert item["Sugestao_Compra"] == 3 and item["Sugestao"] == 300  # faltam 250 -> 3 caixas
    assert item["Unidade_Compra"] == "cx c/ 100 pç"


def test_texto_do_pedido_sai_na_embalagem():
    itens = pd.DataFrame([{"Codigo": "PAR", "Nome": "Parafuso", "Qtd": 300, "Unidade": "pç",
                           "Qtd_Compra": 3, "Unidade_Compra": "cx c/ 100 pç"}])
    assert "• 3 cx c/ 100 pç — Parafuso" in texto_pedido("Fulano", itens)


def test_importacao_descobre_unidade_e_embalagem_pelo_nome():
    planilha = pd.DataFrame({"Código": ["OL-1", "PAR-1"], "Descrição": ["Óleo hidráulico balde 20 L", "Parafuso M8"],
                             "Qtd": ["37,5", "2,5"]})
    prep = preparar_importacao(planilha, []).set_index("Codigo")
    assert prep.loc["OL-1", "Unidade"] == "L" and prep.loc["OL-1", "Acao"] == "Nova"
    assert prep.loc["OL-1", "Embalagem_Compra"] == "balde" and prep.loc["OL-1", "Qtd_Por_Embalagem"] == 20
    assert prep.loc["OL-1", "Quantidade_Atual"] == 37.5
    assert prep.loc["PAR-1", "Unidade"] == "pç" and prep.loc["PAR-1", "Acao"].startswith("Erro")  # 2,5 parafusos


def test_recebimento_por_planilha_converte_embalagem():
    bruto = pd.DataFrame({"Código": ["PAR-90", "OL-15W40"], "Qtd recebida": ["2", "1,5"], "Custo unitário": ["450", ""]})
    prep = preparar_recebimento(bruto, ["PAR-90", "OL-15W40"], unidades={"PAR-90": "pç", "OL-15W40": "L"},
                                fatores={"PAR-90": 100, "OL-15W40": 20}).set_index("Codigo")
    assert prep.loc["PAR-90", "Qtd_Recebida"] == 200 and prep.loc["PAR-90", "Custo_Unitario"] == pytest.approx(4.5)
    assert prep.loc["OL-15W40", "Qtd_Recebida"] == 30  # 1,5 balde de 20 L
    meia = preparar_recebimento(pd.DataFrame({"Código": ["PAR-90"], "Qtd recebida": ["0,5"]}), ["PAR-90"],
                                unidades={"PAR-90": "pç"}, fatores={"PAR-90": 100})
    assert meia.loc[0, "Qtd_Recebida"] == 50  # meia caixa de 100 = 50 peças inteiras: vale


# ---------------------------------------------------------------------------
# Banco
# ---------------------------------------------------------------------------


def _oleo(banco, saldo=10):
    banco.cadastrar_peca({"Codigo": "OL-T", "Nome": "Óleo teste", "Unidade": "L", "Quantidade_Atual": saldo,
                          "Quantidade_Minima": 2.5, "Custo_Unitario": 20, "Embalagem_Compra": "balde", "Qtd_Por_Embalagem": 20})


def test_saida_e_estorno_fracionados(banco):
    _oleo(banco)
    mov = banco.movimentar_estoque("OL-T", banco.SAIDA, -2.5, responsavel="João")
    assert banco.obter_peca("OL-T")["Quantidade_Atual"] == pytest.approx(7.5)
    banco.estornar_movimentacao(mov["ID"])  # antes: int(-2.5) estornava só 2
    assert banco.obter_peca("OL-T")["Quantidade_Atual"] == pytest.approx(10)
    meio = banco.movimentar_estoque("OL-T", banco.SAIDA, -0.5)
    banco.estornar_movimentacao(meio["ID"])  # antes: int(-0.5) == 0 -> "nada a estornar"
    assert banco.obter_peca("OL-T")["Quantidade_Atual"] == pytest.approx(10)


def test_peca_contada_recusa_virgula(banco):
    with pytest.raises(ValueError, match="inteiro"):
        banco.movimentar_estoque("AXE24510", banco.SAIDA, -1.5)
    with pytest.raises(ValueError, match="vírgula"):
        banco.cadastrar_peca({"Codigo": "X-1", "Nome": "Peça", "Unidade": "un", "Quantidade_Atual": 2.5})


def test_pedido_guarda_embalagem_e_recebe_fracao(banco):
    _oleo(banco)
    novo = banco.criar_pedido("Lubrificantes Mogiana", [{"codigo": "OL-T", "quantidade": 40, "custo": 20}])
    item = banco.obter_itens_pedido(novo["ID"]).iloc[0]
    assert item["Qtd_Compra"] == 2 and item["Unidade_Compra"] == "balde de 20 L" and item["Custo_Compra"] == pytest.approx(400)
    banco.receber_pedido(novo["ID"], [{"codigo": "OL-T", "quantidade": 39.5}])
    pendente = banco.obter_itens_pedido(novo["ID"]).iloc[0]["Pendente"]
    assert pendente == pytest.approx(0.5)
    assert banco.em_pedido_por_peca()["OL-T"] == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# Telas
# ---------------------------------------------------------------------------


def _rodar(codigo, estado=None):
    at = AppTest.from_string(codigo, default_timeout=60)
    for chave, valor in (estado or {}).items():
        at.session_state[chave] = valor
    return at.run()


def _sem_erros(at):
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("modulo,funcao", [
    ("estoque", "pagina_inicio"), ("estoque", "pagina_consultar"), ("estoque", "pagina_reposicao"),
    ("estoque", "pagina_historico"), ("estoque", "pagina_relatorios"), ("pedidos", "pagina_pedidos"),
    ("oficina", "pagina_ordens_servico"), ("oficina", "pagina_dashboard_manutencao"),
])
def test_telas_abrem_com_saldos_fracionados(banco, modulo, funcao):
    _oleo(banco, saldo=0.5)
    banco.movimentar_estoque("OL-T", banco.ENTRADA, 2.25, custo_unitario=21)
    _sem_erros(_rodar(f"import {modulo}\n{modulo}.{funcao}()\n"))


def test_saida_de_oleo_com_virgula_pela_tela(banco):
    _oleo(banco)
    at = _rodar("import estoque\nestoque.pagina_movimentar()\n", {"mov_tipo": banco.SAIDA, "mov_codigo": "OL-T"})
    _sem_erros(at)
    at.selectbox(key="mov_resp_0").set_value("João (Oficina)")
    at.number_input(key="mov_qtd_0_OL-T").set_value(2.5)
    at.run()
    at.button(key="mov_ok_0").click()
    at.run()
    _sem_erros(at)
    assert banco.obter_peca("OL-T")["Quantidade_Atual"] == pytest.approx(7.5)


def test_entrada_em_caixas_pela_tela(banco):
    antes = banco.obter_peca("PAR-90")
    at = _rodar("import estoque\nestoque.pagina_movimentar()\n", {"mov_tipo": banco.ENTRADA, "mov_codigo": "PAR-90"})
    _sem_erros(at)
    at.number_input(key="mov_qtd_emb_0_PAR-90").set_value(2)
    at.number_input(key="mov_custo_emb_0_PAR-90").set_value(500.0)
    at.run()
    at.button(key="mov_ok_0").click()
    at.run()
    _sem_erros(at)
    assert banco.obter_peca("PAR-90")["Quantidade_Atual"] == antes["Quantidade_Atual"] + 200
    mov = banco.obter_movimentacoes(codigo="PAR-90", limite=1).iloc[0]
    assert mov["Custo_Unitario"] == pytest.approx(5.0)  # R$ 500 a caixa de 100


def test_cadastro_automatico_pelo_nome(banco):
    at = _rodar("import estoque\nestoque.pagina_cadastro()\n")
    at.text_input(key="cad_codigo_0").input("ol-novo")
    at.text_input(key="cad_nome_0").input("Óleo de transmissão (balde 20 L)")
    at.number_input(key="cad_saldo_0").set_value(12.5)
    [b for b in at.button if "Cadastrar peça" in str(b.label)][0].click()
    at.run()
    _sem_erros(at)
    peca = banco.obter_peca("OL-NOVO")
    assert peca["Unidade"] == "L" and peca["Quantidade_Atual"] == pytest.approx(12.5)
    assert peca["Embalagem_Compra"] == "balde" and float(peca["Qtd_Por_Embalagem"]) == 20


def test_planilha_de_recebimento_sai_em_embalagens(banco):
    import estoque

    itens = estoque.itens_para_recebimento(banco.obter_pecas(), codigos=["PAR-90"], quantidades={"PAR-90": 300})
    assert itens.iloc[0]["Unidade"] == "cx c/ 100 pç" and itens.iloc[0]["Qtd_Pedida"] == 3
    assert itens.iloc[0]["Custo_Unitario"] == pytest.approx(banco.obter_peca("PAR-90")["Custo_Unitario"] * 100)
    pd.read_excel(io.BytesIO(estoque.modelo_recebimento_xlsx(itens)))  # gera sem erro


def test_pdfs_com_embalagem_e_fracao(banco):
    import estoque
    from relatorio_pdf import gerar_pdf_pedido

    _oleo(banco, saldo=0.5)
    pdf = estoque.gerar_pdf_estoque(banco.obter_pecas(), ["resumo", "posicao", "reposicao", "movimentacoes", "abc", "inventario"])
    assert pdf.startswith(b"%PDF")
    novo = banco.criar_pedido("Lubrificantes Mogiana", [{"codigo": "OL-T", "quantidade": 40}])
    assert gerar_pdf_pedido(banco.obter_pedido(novo["ID"]), banco.obter_itens_pedido(novo["ID"]), logo="").startswith(b"%PDF")
