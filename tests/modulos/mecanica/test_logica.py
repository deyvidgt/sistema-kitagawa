import math

import pandas as pd

from estoque_logica import (
    brl,
    calcular_reposicao,
    curva_abc,
    filtrar_pecas,
    link_whatsapp,
    nivel_percentual,
    normalizar,
    preparar_importacao,
    separar_maquinas,
    situacao,
    texto_pedido,
)


def _pecas():
    return pd.DataFrame(
        [
            # Codigo, Nome, Marca, Modelo, Categoria, Local, Fornecedor, Atual, Min, Max, Custo, Un
            ("A1", "Filtro de Óleo", "Donaldson", "P55", "Filtros", "B-01", "F1", 0, 2, 10, 10.0, "un"),
            ("A2", "Correia B85", "Gates", "", "Correias e Correntes", "F-01", "F1", 2, 2, 0, 50.0, "pç"),
            ("A3", "Graxa EP2", "Shell", "", "Lubrificantes e Fluidos", "C-02", "F2", 10, 2, 20, 5.0, "un"),
            ("A4", "Rolamento 6205", "SKF", "", "Rolamentos", "E-01", "F2", 50, 5, 60, 30.0, "pç"),
        ],
        columns=["Codigo", "Nome", "Marca", "Modelo_Medidas", "Categoria", "Localizacao", "Fornecedor",
                 "Quantidade_Atual", "Quantidade_Minima", "Estoque_Maximo", "Custo_Unitario", "Unidade"],
    )


def test_normalizar_e_brl():
    assert normalizar("  ÓLEO Hidráulico ") == "oleo hidraulico"
    assert brl(1234.5) == "R$ 1.234,50"
    assert brl(None) == "R$ 0,00"


def test_situacao_e_nivel():
    assert situacao(0, 3) == "🔴 Em falta"
    assert situacao(-1, 0) == "🔴 Em falta"
    assert situacao(3, 3) == "🟡 Repor"
    assert situacao(4, 3) == "🟢 OK"
    assert nivel_percentual(5, 2, 10) == 50
    assert nivel_percentual(8, 2, 0) == 100  # sem máximo usa 2x o mínimo
    assert nivel_percentual(3, 0, 0) == 100
    assert nivel_percentual(0, 0, 0) == 0


def test_filtrar_pecas_busca_sem_acento_e_por_maquina():
    df = _pecas()
    assert filtrar_pecas(df, "oleo")["Codigo"].tolist() == ["A1"]
    assert filtrar_pecas(df, "skf 6205")["Codigo"].tolist() == ["A4"]
    assert filtrar_pecas(df, situacao_filtro="🟡 Repor")["Codigo"].tolist() == ["A2"]
    assert filtrar_pecas(df, categoria="Filtros")["Codigo"].tolist() == ["A1"]
    mapa = {"A3": ["Colhedora CH 1"]}
    assert filtrar_pecas(df, maquina="Colhedora CH 1", maquinas_por_peca=mapa)["Codigo"].tolist() == ["A3"]
    assert filtrar_pecas(df, "colhedora", maquinas_por_peca=mapa)["Codigo"].tolist() == ["A3"]
    assert filtrar_pecas(df.iloc[0:0], "x").empty


def test_calcular_reposicao():
    df = _pecas()
    consumo = pd.DataFrame({"Codigo": ["A3", "A4"], "Consumo": [90, 9]})  # A3: 1/dia -> dura 10 dias
    fornecedores = pd.DataFrame({"Nome": ["F1", "F2"], "Prazo_Entrega_Dias": [3, 10]})
    lista = calcular_reposicao(df, consumo, fornecedores).set_index("Codigo")

    assert set(lista.index) == {"A1", "A2", "A3"}
    assert lista.loc["A1", "Motivo"] == "🔴 Em falta" and lista.loc["A1", "Sugestao"] == 10
    assert lista.loc["A2", "Motivo"] == "🟡 Abaixo do mínimo" and lista.loc["A2", "Sugestao"] == 2  # sem máx: 2x mín
    assert lista.loc["A3", "Motivo"] == "🟠 Acaba antes da entrega" and lista.loc["A3", "Sugestao"] == 10
    assert math.isinf(lista.loc["A1", "Cobertura_Dias"])
    assert calcular_reposicao(df.iloc[0:0], consumo, fornecedores).empty


def test_curva_abc():
    saidas = pd.DataFrame(
        {
            "Codigo": ["X", "Y", "Z", "X"],
            "Nome_Peca": ["Cara", "Média", "Barata", "Cara"],
            "Quantidade": [-1, -2, -10, -1],
            "Valor_Total": [400.0, 150.0, 50.0, 400.0],
        }
    )
    abc = curva_abc(saidas)
    assert abc["Codigo"].tolist() == ["X", "Y", "Z"]
    assert abc["Classe"].tolist() == ["A", "B", "C"]
    assert abc.iloc[0]["Quantidade"] == 2
    assert abs(abc["Acumulado"].iloc[-1] - 100) < 0.05
    assert curva_abc(pd.DataFrame()).empty


def test_preparar_importacao_reconhece_colunas_e_valida():
    bruto = pd.DataFrame(
        {
            "Código": ["n-1", "AXE", "", "n-1", "N-3"],
            "Descrição": ["Nova", "", "Sem código", "Repetida", "Ruim"],
            "Qtd": ["5", "2", "1", "1", "abc"],
            "Preço": ["R$ 1.234,50", "10", "0", "0", "0"],
            "Mínimo": [1, 1, 1, 1, 1],
        }
    )
    prep = preparar_importacao(bruto, ["AXE"])
    assert prep["Acao"].tolist()[:2] == ["Nova", "Atualizar"]
    assert prep["Acao"][2] == "Nova" and prep.loc[2, "Codigo"] == ""  # sem código: o sistema gera um ao gravar
    assert "repetido" in prep["Acao"][3]
    assert "inválido" in prep["Acao"][4]
    assert prep.loc[0, "Codigo"] == "N-1"
    assert prep.loc[0, "Custo_Unitario"] == 1234.5
    assert prep.loc[0, "Quantidade_Atual"] == 5
    assert set(prep.attrs["colunas_presentes"]) == {"Codigo", "Nome", "Quantidade_Atual", "Custo_Unitario", "Quantidade_Minima"}


def test_textos_de_pedido():
    itens = pd.DataFrame({"Codigo": ["A1"], "Nome": ["Filtro"], "Qtd": [3], "Unidade": ["un"]})
    texto = texto_pedido("Fornecedor X", itens)
    assert "3 un — Filtro (cód. A1)" in texto
    link = link_whatsapp("(16) 3600-1020", "olá mundo")
    assert link.startswith("https://wa.me/551636001020?text=ol%C3%A1%20mundo")
    assert link_whatsapp("", "x") is None
    assert separar_maquinas("CH 1; CH 2 |T1\n") == ["CH 1", "CH 2", "T1"]


def test_importacao_so_o_nome_e_obrigatorio():
    bruto = pd.DataFrame({
        "Código": ["", "", "", "AXE", ""],
        "Descrição": ["Correia nova", "Filtro velho", "Correia nova", "", ""],
        "Qtd": ["", "3", "1", "", "2"],
        "Mínimo": ["", "", "", "", ""],
    })
    prep = preparar_importacao(bruto, ["AXE", "F-1"], {"FILTRO VELHO": "F-1"})
    # sem código e nome novo: peça nova; mesmo nome de uma cadastrada: atualiza aquela
    assert prep.loc[0, "Acao"] == "Nova" and prep.loc[0, "Codigo"] == ""
    assert prep.loc[1, ["Acao", "Codigo"]].tolist() == ["Atualizar", "F-1"]
    assert "nome repetido" in prep.loc[2, "Acao"]
    # quantidade e mínimo em branco não são erro: ficam vazios
    assert prep.loc[3, "Acao"] == "Atualizar" and pd.isna(prep.loc[3, "Quantidade_Atual"])
    assert pd.isna(prep.loc[0, "Quantidade_Minima"])
    assert prep.loc[4, "Acao"].startswith("Erro") and "sem nome" in prep.loc[4, "Acao"]
