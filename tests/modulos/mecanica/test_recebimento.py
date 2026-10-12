"""Planilha de recebimento: modelo, leitura do arquivo preenchido e entrada em lote."""
import io

import pandas as pd
import pytest
from openpyxl import load_workbook

from estoque_logica import preparar_recebimento


def test_preparar_recebimento_situacoes():
    bruto = pd.DataFrame({
        "Código": ["axe24510", "PAR-90", "ROL-6205", "XYZ", "", "AH229090", None],
        "Peça": ["Filtro", "Parafuso", "Rolamento", "Inexistente", "Sem código", "Faca", None],
        "Qtd recebida (preencha)": ["4", "", "0", "2", "1", "2,5", None],
        "Custo unitário": ["80,50", "4.5", "", "1", "1", "1", None],
        "Nota fiscal": ["NF 1", "", "", "", "", "", None],
    })
    prep = preparar_recebimento(bruto, ["AXE24510", "PAR-90", "ROL-6205", "AH229090"])
    assert len(prep) == 6  # a linha totalmente vazia é descartada
    sit = dict(zip(prep.index, prep["Situacao"]))
    assert sit[0] == "Entrar" and prep.loc[0, "Codigo"] == "AXE24510" and prep.loc[0, "Qtd_Recebida"] == 4
    assert prep.loc[0, "Custo_Unitario"] == pytest.approx(80.5) and prep.loc[0, "Nota_Fiscal"] == "NF 1"
    assert sit[1] == "Não chegou" and sit[2] == "Não chegou"
    assert sit[3] == "Erro: código não cadastrado"
    assert sit[4] == "Erro: sem código"
    assert sit[5] == "Erro: quantidade recebida inválida"  # 2,5 não é inteiro


def test_custo_em_branco_mantem_custo_e_colunas_alternativas():
    bruto = pd.DataFrame({"cod": ["PAR-90"], "recebido": [10], "preco": [None], "NF": ["NF 9"]})
    prep = preparar_recebimento(bruto, ["PAR-90"])
    assert prep.loc[0, "Situacao"] == "Entrar" and prep.loc[0, "Custo_Unitario"] is None
    assert prep.loc[0, "Nota_Fiscal"] == "NF 9"
    erro = preparar_recebimento(pd.DataFrame({"Código": ["PAR-90"], "Qtd recebida": ["1"], "Custo": ["-3"]}), ["PAR-90"])
    assert erro.loc[0, "Situacao"] == "Erro: custo inválido"


def test_ciclo_completo_modelo_preencher_dar_entrada(banco):
    import estoque

    pecas = banco.obter_pecas()
    itens = estoque.itens_para_recebimento(pecas, codigos=["AXE24510", "PAR-90"], quantidades={"AXE24510": 8, "PAR-90": 100})
    conteudo = estoque.modelo_recebimento_xlsx(itens)

    # Planilha tem as colunas, a quantidade pedida e as instruções
    livro = load_workbook(io.BytesIO(conteudo))
    assert livro.sheetnames == ["Recebimento", "Como usar"]
    folha = livro["Recebimento"]
    cabecalho = [c.value for c in folha[1]]
    assert cabecalho[:6] == ["Código", "Peça", "Fornecedor", "Unidade", "Qtd pedida", "Qtd recebida (preencha)"]
    assert [folha.cell(row=r, column=1).value for r in (2, 3)] == ["AXE24510", "PAR-90"]
    assert folha.cell(row=2, column=5).value == 8

    # Quem recebe preenche: chegaram 6 filtros com preço novo; parafusos não chegaram
    folha.cell(row=2, column=6).value = 6
    folha.cell(row=2, column=7).value = 90.0
    folha.cell(row=2, column=8).value = "NF 777"
    preenchido = io.BytesIO()
    livro.save(preenchido)
    preenchido.seek(0)

    prep = preparar_recebimento(pd.read_excel(preenchido, dtype=str), pecas["Codigo"].tolist())
    assert prep["Situacao"].tolist() == ["Entrar", "Não chegou"]

    antes = banco.obter_peca("AXE24510")
    entrar = prep[prep["Situacao"] == "Entrar"]
    banco.movimentar_lote([
        {"codigo": l["Codigo"], "tipo": banco.ENTRADA, "quantidade": int(l["Qtd_Recebida"]),
         "custo_unitario": l["Custo_Unitario"], "documento": l["Nota_Fiscal"], "motivo": "Recebimento por planilha"}
        for _, l in entrar.iterrows()
    ])
    depois = banco.obter_peca("AXE24510")
    assert depois["Quantidade_Atual"] == antes["Quantidade_Atual"] + 6
    mov = banco.obter_movimentacoes(codigo="AXE24510", limite=1).iloc[0]
    assert mov["Documento"] == "NF 777" and mov["Custo_Unitario"] == pytest.approx(90.0)


def test_secao_recebimento_aparece_na_entrada_e_na_reposicao(banco):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_string("import estoque\nestoque.pagina_movimentar()\n", default_timeout=60)
    at.session_state["mov_tipo"] = banco.ENTRADA
    at.run()
    assert not at.exception
    assert any("Receba tudo de uma vez" in e.label for e in at.expander)

    at = AppTest.from_string("import estoque\nestoque.pagina_reposicao()\n", default_timeout=60).run()
    assert not at.exception
    assert any("Planilha de recebimento" in e.label for e in at.expander)
