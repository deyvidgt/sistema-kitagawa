"""Almoxarifados (estoque por cidade), destino/lote nas saídas e importação da planilha do almoxarifado."""
from datetime import datetime

import pytest
from openpyxl import Workbook
from streamlit.testing.v1 import AppTest

import importacao_planilha as ip

SF, BRT = ip.SAO_FRANCISCO, ip.BARRETOS


# ---------------------------------------------------------------------------
# Leitura da planilha (regras puras)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto,esperado", [
    (3, (3, None, "", 1)),
    ("100 L", (100, "L", "", 1)),
    ("60L", (60, "L", "", 1)),
    ("500 ML", (0.5, "L", "", 1)),
    ("700 G ", (0.7, "kg", "", 1)),
    ("2,8 KG ", (2.8, "kg", "", 1)),
    ("1,500 KG", (1.5, "kg", "", 1)),
    ("20 LTS", (20, "L", "", 1)),
    ("2 [40L]", (40, "L", "balde", 20)),
    ("[18KG] 1 ", (18, "kg", "balde", 18)),
    ("[20KG] 5", (100, "kg", "balde", 20)),
    ("[900ML] 1", (0.9, "L", "frasco", 0.9)),
    ("1 PACOTE DE 100 PEÇAS", (100, "pç", "pct", 100)),
    (" 11 PACOTES DE 50 PEÇAS", (550, "pç", "pct", 50)),
    ("6 PACOTES DE 50 PEÇAS E 2 DE 100 PEÇAS", (500, "pç", "pct", 50)),
    ("2 CAIXAS [40 UN]", (40, "un", "cx", 20)),
    ("13 CAIXAS", (13, "cx", "", 1)),
    ("1 [CAIXA]", (1, "cx", "", 1)),
    ("5 UN", (5, "un", "", 1)),
    ("15 PCS", (15, "pç", "", 1)),
    ("140 LTS, 6 BALDE", (140, "L", "", 1)),
    ("1 ' '", (1, None, "", 1)),
])
def test_interpreta_quantidades_da_planilha(texto, esperado):
    q = ip.interpretar_quantidade(texto)
    assert (q.qtd, q.unidade, q.embalagem, q.fator) == esperado


def test_quantidade_sem_numero_e_ilegivel():
    assert ip.interpretar_quantidade("------") is None
    assert ip.interpretar_quantidade(None) is None


@pytest.mark.parametrize("valor,codigo,outros", [
    ("PSD 460/1", "PSD460/1", []),
    ("CXT33665/0901100008", "CXT33665", ["0901100008"]),
    ("3506200/55.962.369/0009-24", "3506200", []),
    ("CNPJ:01.675.386/0001-02", "", []),
    ("------------------", "", []),
    (7898324372230, "7898324372230", []),
    (25, "", []),  # número curto = lote, não código
    ("PSH 520 /H1291/1", "PSH520", ["H1291/1"]),
])
def test_limpa_codigos(valor, codigo, outros):
    assert ip.limpar_codigo(valor)[:2] == (codigo, outros)


def test_marca_padronizada():
    assert ip.limpar_marca("JHONN DEERE")[0] == ip.limpar_marca("JHONDEERE")[0] == "JOHN DEERE"
    assert ip.limpar_marca("BARDALL/ LITRO") == ("BARDALL", "L")
    assert ip.limpar_marca("------------------")[0] == ""


def _planilha():
    """Planilha no formato da Kitagawa (versão pequena)."""
    return {
        "SFS ALMOXARIFADO": [
            (None, None, None, None),
            ("PRODUTO", "MARCA", "VENDEDOR/CODIGO", "QUANTIDADE"),
            ("FILTRO DE OLEO", "JHONN DEERE", "AL232896", 2),
            ("OLEO RIMULA 15W40", "SHELL", 22, "3 [60L]"),
            ("ARRUELA", "GEOMAQ", 303500003, "1 PACOTE DE 100 PEÇAS"),
            ("CABO CAMBIO", "TUBA", 87663600, 1),
            ("CORREIA FLEXONIC", "AGCO PARTS", 87663600, 1),
            ("COMPRESSOR", "------", "--------", 1),
            ("SPIRAX S4TXM 20L", "SHELL", 5012987194625, 10),
        ],
        "FILTROS BARRETOS": [
            ("CODIGO", "MARCA", "QUANTIDADE", "MAQUINA", "ESTOQUE MINIMO"),
            ("AL232896", "JHONDEERE", 4, 190, 1),
            ("SELO MECANICO 5/8", "XXXXXXX", 3, "XXXXX", 1),
        ],
        "LUBRIFICANTES BARRETOS": [
            (None, "LUBRIFICANTES 08/05/23", None, None, None),
            ("PRODUTO", "MARCA", "QUANTIDADE", "VENDEDOR", "estoque minimo"),
            ("15W40", "LUBRAX/LITRO", 15, "DCA", 5),
            ("ARRUELA PA DO EXTRATOR", 303500003, 200, "GEMOAQ", 5),
            (None, None, None, "GEMOAQ", 5),
        ],
        "CONTROLE DE SAIDA DE PEÇAS SFS": [
            ("DATA ", "PRODUTO ", "QUANTIDADE ", "FROTA ", "FAZENDA ", "RESPONSAVEL PELA RETIRADA "),
            (datetime(2026, 9, 1), "OLEO 15W40", "100 L", 44, "COLHEITA", "ITALO"),
            (datetime(2026, 9, 2), "FILTRO AL232896", 1, "50 E 51", "MECANICA", "JOÃO CARLOS"),
            (datetime(2026, 9, 3), "ROLETE CH570", 2, 50, "COLHEITA", "ITALO"),
            (datetime(2026, 9, 4), "OLEO 15W40", "2 UN", 44, "COLHEITA", "ITALO"),
            (datetime(2026, 9, 5), "OLEO 15W40", "20 L", "--", "DEVOLUÇÃO", "ITALO"),
        ],
    }


def _abas():
    return ip.ler_abas(_planilha())


def test_reconhece_abas_e_cidades():
    abas = {a.nome: a for a in _abas()}
    assert abas["SFS ALMOXARIFADO"].tipo == ip.ESTOQUE and abas["SFS ALMOXARIFADO"].almoxarifado == SF
    assert abas["FILTROS BARRETOS"].almoxarifado == BRT
    assert abas["CONTROLE DE SAIDA DE PEÇAS SFS"].tipo == ip.SAIDAS
    assert len(abas["LUBRIFICANTES BARRETOS"].linhas) == 2  # linha só com fornecedor/mínimo é descartada


def test_catalogo_junta_cidades_e_separa_codigos_repetidos():
    cat = ip.montar_catalogo(_abas()).set_index("Codigo")
    assert cat.loc["AL232896", "Saldos"] == {SF: 2, BRT: 4} and cat.loc["AL232896", "Marca"] == "JOHN DEERE"
    assert cat.loc["AL232896", "Minimos"] == {SF: 0, BRT: 1} and cat.loc["AL232896", "Maquinas"] == "190"
    # mesmo código, marca diferente: vira outra peça
    assert cat.loc["87663600", "Nome"] == "CABO CAMBIO" and cat.loc["87663600-2", "Nome"] == "CORREIA FLEXONIC"
    # código digitado na coluna MARCA soma com a outra cidade
    assert cat.loc["303500003", "Saldos"] == {SF: 100, BRT: 200} and cat.loc["303500003", "Embalagem_Compra"] == "pct"
    # óleo: 3 baldes = 60 L; lote fica nas observações; sem código gera código estável
    oleo = cat[cat["Nome"] == "OLEO RIMULA 15W40"].iloc[0]
    assert oleo["Unidade"] == "L" and oleo["Quantidade_Atual"] == 60 and "Lote/ref. na planilha: 22" in oleo["Observacoes"]
    assert oleo.name == ip.codigo_gerado("OLEO RIMULA 15W40", "SHELL")
    # tamanho no nome: 10 baldes de 20 L
    assert cat.loc["5012987194625", "Quantidade_Atual"] == 200
    # nome na coluna de código (aba de filtros) e marca "/LITRO"
    assert (cat["Nome"] == "SELO MECANICO 5/8").any()
    lubrax = cat[cat["Marca"] == "LUBRAX"].iloc[0]
    assert lubrax["Unidade"] == "L" and lubrax["Fornecedor"] == "DCA" and lubrax["Quantidade_Minima"] == 5
    assert set(cat["Acao"]) == {"Nova"}
    assert ip.montar_catalogo(_abas(), ["al232896"]).set_index("Codigo").loc["AL232896", "Acao"] == "Já cadastrada"


def test_saidas_ligam_peca_por_codigo_nome_e_cidade():
    abas = _abas()
    cat = ip.montar_catalogo(abas)
    saidas, novas = ip.montar_saidas(abas, cat)
    por_produto = {(r.Produto, r.Qtd_Planilha): r for r in saidas.itertuples()}
    oleo = por_produto[("OLEO 15W40", "100 L")]
    # 'OLEO 15W40' em São Francisco: o Rimula de SF ganha do 15W40 Lubrax de Barretos
    assert oleo.Situacao == ip.OK and oleo.Peca == "OLEO RIMULA 15W40" and oleo.Quantidade == 100
    assert oleo.Maquina == "Frota 44" and oleo.Destino == "COLHEITA" and oleo.Responsavel == "Italo"
    filtro = por_produto[("FILTRO AL232896", "1")]
    assert filtro.Codigo == "AL232896" and filtro.Maquina == "Frota 50 e 51"
    assert por_produto[("ROLETE CH570", "2")].Situacao == ip.SEM_PECA
    assert por_produto[("OLEO 15W40", "2 UN")].Situacao.startswith(ip.UNIDADE_DIFERENTE)
    devolucao = por_produto[("OLEO 15W40", "20 L")]
    assert devolucao.Tipo == "Devolução" and devolucao.Destino == ""
    assert novas.empty
    assert list(ip.produtos_pendentes(saidas)["Produto"]) == ["ROLETE CH570"]

    # cadastrar faltantes e ligar à mão
    saidas, novas = ip.montar_saidas(abas, cat, criar_faltantes=True)
    assert list(novas["Nome"]) == ["ROLETE CH570"] and novas.iloc[0]["Unidade"] == "un"
    rolete = saidas[saidas["Produto"] == "ROLETE CH570"].iloc[0]
    assert rolete["Situacao"] == ip.OK and rolete["Codigo"] == novas.iloc[0]["Codigo"]
    saidas, _ = ip.montar_saidas(abas, cat, vinculos={"ROLETE CH570": ""})
    assert saidas[saidas["Produto"] == "ROLETE CH570"].iloc[0]["Situacao"] == ip.IGNORADA


def test_saida_de_peca_ja_cadastrada_nao_duplica():
    abas = _abas()
    cat = ip.montar_catalogo(abas, ["AL232896"])
    saidas, _ = ip.montar_saidas(abas, cat)
    assert saidas[saidas["Produto"] == "FILTRO AL232896"].iloc[0]["Situacao"] == ip.JA_CADASTRADA


def test_le_arquivo_xlsx(tmp_path):
    livro = Workbook()
    livro.remove(livro.active)
    for nome, linhas in _planilha().items():
        aba = livro.create_sheet(nome[:31])
        for linha in linhas:
            aba.append(list(linha))
    caminho = tmp_path / "estoque.xlsx"
    livro.save(caminho)
    abas = ip.ler_planilha(caminho)
    assert [a.tipo for a in abas].count(ip.ESTOQUE) == 3


# ---------------------------------------------------------------------------
# Banco: almoxarifados
# ---------------------------------------------------------------------------

def _saldo(db, codigo, local):
    df = db.saldos_por_almoxarifado(codigo)
    linha = df[df["Almoxarifado"] == local]
    return float(linha.iloc[0]["Quantidade"]) if not linha.empty else None


def test_sem_almoxarifado_tudo_continua_igual(banco):
    assert banco.obter_almoxarifados() == []
    assert "Por_Almoxarifado" not in banco.obter_pecas().columns


def test_primeiro_almoxarifado_recebe_o_estoque_existente(banco):
    antes = banco.obter_pecas().set_index("Codigo")["Quantidade_Atual"]
    banco.criar_almoxarifado("São Francisco")
    banco.criar_almoxarifado("Barretos")
    assert banco.obter_almoxarifados() == ["São Francisco", "Barretos"]
    sf = banco.obter_pecas(almoxarifado="São Francisco").set_index("Codigo")["Quantidade_Atual"]
    assert sf.to_dict() == antes.to_dict()
    assert banco.obter_pecas(almoxarifado="Barretos").empty
    assert (banco.obter_movimentacoes()["Almoxarifado"] == "São Francisco").all()
    with pytest.raises(ValueError):
        banco.criar_almoxarifado("são francisco")


def test_lancamentos_por_almoxarifado_e_transferencia(banco):
    banco.criar_almoxarifado("São Francisco")
    banco.criar_almoxarifado("Barretos")
    total = float(banco.obter_peca("AXE24510")["Quantidade_Atual"])
    banco.movimentar_estoque("AXE24510", banco.ENTRADA, 5, almoxarifado="Barretos", custo_unitario=78)
    assert _saldo(banco, "AXE24510", "Barretos") == 5
    assert float(banco.obter_peca("AXE24510")["Quantidade_Atual"]) == total + 5
    with pytest.raises(banco.EstoqueInsuficiente, match="em Barretos"):
        banco.movimentar_estoque("AXE24510", banco.SAIDA, -6, almoxarifado="Barretos")
    mov = banco.movimentar_estoque("AXE24510", banco.SAIDA, -2, almoxarifado="Barretos", maquina="Frota 44",
                                   destino="COLHEITA", lote="L-1")
    assert mov["Almoxarifado"] == "Barretos" and mov["Saldo_Local"] == 3 and mov["Destino"] == "COLHEITA"
    # ajuste de inventário vale para o local
    banco.movimentar_estoque("AXE24510", banco.AJUSTE, 10, modo="saldo", almoxarifado="Barretos")
    assert _saldo(banco, "AXE24510", "Barretos") == 10
    # transferência: total não muda
    total = float(banco.obter_peca("AXE24510")["Quantidade_Atual"])
    banco.transferir_entre_almoxarifados("AXE24510", "Barretos", "São Francisco", 4)
    assert _saldo(banco, "AXE24510", "Barretos") == 6
    assert float(banco.obter_peca("AXE24510")["Quantidade_Atual"]) == total
    with pytest.raises(banco.EstoqueInsuficiente):
        banco.transferir_entre_almoxarifados("AXE24510", "Barretos", "São Francisco", 99)
    assert _saldo(banco, "AXE24510", "Barretos") == 6  # nada mudou (tudo ou nada)
    # estorno volta no mesmo almoxarifado
    banco.estornar_movimentacao(mov["ID"])
    assert _saldo(banco, "AXE24510", "Barretos") == 8
    # histórico e consumo filtrados pelo local
    movs = banco.obter_movimentacoes(almoxarifado="Barretos")
    assert set(movs["Almoxarifado"]) == {"Barretos"}
    assert "AXE24510" not in banco.consumo_por_peca(almoxarifado="Barretos")["Codigo"].tolist()  # saída estornada
    banco.movimentar_estoque("AXE24510", banco.SAIDA, -3, almoxarifado="Barretos")
    assert banco.consumo_por_peca(almoxarifado="Barretos").set_index("Codigo").loc["AXE24510", "Consumo"] == 3
    banco.movimentar_estoque("AXE24510", banco.ENTRADA, 3, almoxarifado="Barretos")
    # total = soma dos locais em todas as peças
    sal = banco.saldos_por_almoxarifado().groupby("Codigo")["Quantidade"].sum()
    pecas = banco.obter_pecas(almoxarifado="Todos").set_index("Codigo")["Quantidade_Atual"]
    assert all(abs(pecas[c] - sal.get(c, 0)) < 1e-9 for c in pecas.index)
    assert "Barretos: 8" in banco.obter_pecas(almoxarifado="Todos").set_index("Codigo").loc["AXE24510", "Por_Almoxarifado"]


def test_minimo_por_almoxarifado_e_exclusao(banco, monkeypatch):
    banco.criar_almoxarifado("São Francisco")
    banco.criar_almoxarifado("Barretos")
    banco.atualizar_peca("AXE24510", {"Quantidade_Minima": 3}, almoxarifado="Barretos")
    sal = banco.saldos_por_almoxarifado("AXE24510").set_index("Almoxarifado")
    assert sal.loc["Barretos", "Minimo"] == 3
    assert float(banco.obter_peca("AXE24510")["Quantidade_Minima"]) == sal["Minimo"].sum()
    with pytest.raises(ValueError, match="ainda tem"):
        banco.excluir_almoxarifado("São Francisco")
    banco.renomear_almoxarifado("Barretos", "Barretos SP")
    assert banco.obter_almoxarifados() == ["São Francisco", "Barretos SP"]
    banco.excluir_almoxarifado("Barretos SP")
    assert banco.obter_almoxarifados() == ["São Francisco"]


def test_cadastro_entra_no_almoxarifado_escolhido(banco):
    banco.criar_almoxarifado("São Francisco")
    banco.criar_almoxarifado("Barretos")
    banco.cadastrar_peca({"Codigo": "NOVA-1", "Nome": "Peça nova", "Quantidade_Atual": 3, "Quantidade_Minima": 1},
                         almoxarifado="Barretos")
    assert _saldo(banco, "NOVA-1", "Barretos") == 3 and _saldo(banco, "NOVA-1", "São Francisco") is None


def test_importacao_refaz_historico_e_bate_com_a_planilha(banco):
    abas = _abas()
    cat = ip.montar_catalogo(abas, banco.obter_pecas(incluir_inativas=True)["Codigo"])
    saidas, novas = ip.montar_saidas(abas, cat, criar_faltantes=True)
    prontas = ip.saidas_prontas(saidas)
    pecas = cat.to_dict("records") + novas.to_dict("records")
    resultado = banco.importar_planilha_almoxarifado(pecas, prontas.to_dict("records"))
    assert resultado["almoxarifados"] == 2 and resultado["novas"] == len(pecas)
    # saldos finais = abas de estoque
    for _, linha in cat.iterrows():
        for local, qtd in linha["Saldos"].items():
            assert _saldo(banco, linha["Codigo"], local) == qtd
    # histórico do óleo: saldo inicial antes da 1ª saída, saída de 100 L, devolução de 20 L
    codigo_oleo = cat[cat["Nome"] == "OLEO RIMULA 15W40"].iloc[0]["Codigo"]
    movs = banco.obter_movimentacoes(codigo=codigo_oleo, almoxarifado="Todos").sort_values("Data_Hora")
    assert list(movs["Tipo"]) == [banco.ENTRADA, banco.SAIDA, banco.ENTRADA]
    assert list(movs["Quantidade"]) == [140, -100, 20] and movs.iloc[-1]["Saldo_Novo"] == 60
    assert movs.iloc[0]["Data_Hora"] == "2026-08-31 08:00:00"
    saida = movs.iloc[1]
    assert (saida["Maquina"], saida["Destino"], saida["Responsavel"]) == ("Frota 44", "COLHEITA", "Italo")
    # produto só das saídas: entra e sai, termina zerado
    rolete = novas.iloc[0]["Codigo"]
    assert float(banco.obter_peca(rolete)["Quantidade_Atual"]) == 0
    # listas preenchidas
    assert "Frota 44" in banco.obter_lista("maquinas") and "Italo" in banco.obter_lista("mecanicos")
    assert "COLHEITA" in banco.obter_lista("destinos")
    assert "DCA" in banco.obter_fornecedores()["Nome"].tolist()
    # importar de novo não duplica: tudo "Já cadastrada"
    cat2 = ip.montar_catalogo(abas, banco.obter_pecas(incluir_inativas=True)["Codigo"])
    assert set(cat2["Acao"]) == {"Já cadastrada"}
    banco.movimentar_estoque("AL232896", banco.SAIDA, -1, almoxarifado=BRT)
    r = banco.importar_planilha_almoxarifado(cat2.to_dict("records"), [], ajustar_existentes=True)
    assert r["novas"] == 0 and r["ajustes"] == 1 and _saldo(banco, "AL232896", BRT) == 4


# ---------------------------------------------------------------------------
# Telas
# ---------------------------------------------------------------------------

def _rodar(funcao, estado=None, modulo="estoque"):
    at = AppTest.from_string(f"import {modulo}\n{modulo}.{funcao}()\n", default_timeout=60)
    for chave, valor in (estado or {}).items():
        at.session_state[chave] = valor
    return at.run()


@pytest.mark.parametrize("local", ["Todos", "Barretos"])
@pytest.mark.parametrize("funcao", ["pagina_inicio", "pagina_consultar", "pagina_reposicao", "pagina_historico",
                                    "pagina_relatorios", "pagina_movimentar", "pagina_cadastro"])
def test_telas_com_almoxarifados(banco, funcao, local):
    banco.criar_almoxarifado("São Francisco")
    banco.criar_almoxarifado("Barretos")
    banco.movimentar_estoque("AXE24510", banco.ENTRADA, 5, almoxarifado="Barretos")
    banco.movimentar_estoque("AXE24510", banco.SAIDA, -1, almoxarifado="Barretos", destino="COLHEITA", maquina="Frota 44")
    at = _rodar(funcao, {"usuario": {"Usuario": "admin", "Nome": "Admin", "Perfil": "admin"},
                         banco.CHAVE_SESSAO_ALMOX: local, "consulta_codigo": "AXE24510"})
    assert not at.exception, [e.value for e in at.exception]


def test_configuracoes_e_cadastros_com_almoxarifados(banco):
    banco.criar_almoxarifado("São Francisco")
    banco.adicionar_destino("colheita")
    estado = {"usuario": {"Usuario": "admin", "Nome": "Admin", "Perfil": "admin"}}
    for modulo, funcao in (("telas_cadastro", "pagina_cadastro"), ("telas_compras", "pagina_reposicao"),
                           ("pedidos", "pagina_pedidos"), ("oficina", "pagina_exportar"), ("oficina", "pagina_cadastros")):
        at = _rodar(funcao, estado, modulo=modulo)
        assert not at.exception, [e.value for e in at.exception]
    assert banco.obter_lista("destinos") == ["COLHEITA"]


def test_saida_com_destino_e_transferencia_pela_tela(banco):
    banco.criar_almoxarifado("São Francisco")
    banco.criar_almoxarifado("Barretos")
    estado = {"usuario": {"Usuario": "admin", "Nome": "Admin", "Perfil": "admin"},
              banco.CHAVE_SESSAO_ALMOX: "São Francisco", "mov_tipo": banco.SAIDA, "mov_codigo": "AXE24510"}
    at = _rodar("pagina_movimentar", estado)
    saldo_sf = _saldo(banco, "AXE24510", "São Francisco")
    at.selectbox(key="mov_resp_0").set_value(at.selectbox(key="mov_resp_0").options[1]).run()
    at.text_input(key="mov_destino_0").input("colheita").run()
    [b for b in at.button if b.label.startswith("✅ Confirmar")][0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    mov = banco.obter_movimentacoes(codigo="AXE24510", almoxarifado="Todos").iloc[0]
    assert mov["Destino"] == "COLHEITA" and mov["Almoxarifado"] == "São Francisco"
    assert _saldo(banco, "AXE24510", "São Francisco") == saldo_sf - 1
    assert banco.obter_lista("destinos") == ["COLHEITA"]

    estado.update({"mov_tipo": banco.TRANSFERENCIA, banco.CHAVE_SESSAO_ALMOX: "Todos"})
    at = _rodar("pagina_movimentar", estado)
    assert not at.exception, [e.value for e in at.exception]
    n = at.session_state["mov_form_n"]
    at.number_input(key=f"mov_qtd_{n}_AXE24510").set_value(2).run()
    [b for b in at.button if b.label.startswith("✅ Confirmar")][0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert _saldo(banco, "AXE24510", "Barretos") == 2


def test_tela_de_importacao_da_planilha(banco, tmp_path):
    livro = Workbook()
    livro.remove(livro.active)
    for nome, linhas in _planilha().items():
        aba = livro.create_sheet(nome[:31])
        for linha in linhas:
            aba.append(list(linha))
    caminho = tmp_path / "estoque.xlsx"
    livro.save(caminho)
    script = f"""
import streamlit as st
import estoque

class Arquivo:
    file_id = "teste"
    name = "estoque.xlsx"
    def getvalue(self):
        return open(r"{caminho}", "rb").read()

_original = st.file_uploader
st.file_uploader = lambda rotulo, *a, **k: Arquivo() if k.get("key") == "impalm_arquivo" else _original(rotulo, *a, **k)
estoque._importar_planilha_almoxarifado()
"""
    at = AppTest.from_string(script, default_timeout=60)
    at.session_state["usuario"] = {"Usuario": "admin", "Nome": "Admin", "Perfil": "admin"}
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    at.toggle(key="impalm_teste_criar").set_value(True).run()
    botao = [b for b in at.button if b.label.startswith("📥 Importar")][0]
    assert "saída" in botao.label
    botao.click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert banco.obter_almoxarifados() == [SF, BRT]
    assert _saldo(banco, "AL232896", BRT) == 4 and _saldo(banco, "AL232896", SF) == 2
    assert not banco.obter_movimentacoes(almoxarifado="Todos").query("Maquina == 'Frota 44'").empty


# ---------------------------------------------------------------------------
# Revisão: linhas repetidas, categorias e lançamentos no almoxarifado certo
# ---------------------------------------------------------------------------

def _abas_repetidas():
    return ip.ler_abas({
        "FILTROS BARRETOS": [
            ("CODIGO", "MARCA", "QUANTIDADE", "MAQUINA", "ESTOQUE MINIMO"),
            ("RE195491", "JHONDEERE", 6, 5080, 1),   # linha 2
            ("RE195491", "JHONDEERE", 6, None, 1),   # linha 3: vizinha e igual = digitada duas vezes
            ("PSL123", "TECFIL", 1, None, 1),        # linha 4
            ("RE62418", "JHONDEERE", 3, None, 1),    # linha 5
            ("PSL123", "TECFIL", 1, None, 1),        # linha 6: igual, mas longe = pode ser estoque de verdade
            ("AL232896", "JHONDEERE", 3, None, 1),   # linha 7
            ("AL232896", "JHONDEERE", 1, None, 1),   # linha 8: vizinha, quantidade diferente = soma
        ],
    })


def test_linhas_repetidas_na_mesma_aba():
    cat = ip.montar_catalogo(_abas_repetidas()).set_index("Codigo")
    assert cat.loc["RE195491", "Saldos"] == {BRT: 6} and cat.loc["RE195491", "Uma_Linha"]
    assert cat.loc["PSL123", "Saldos"] == {BRT: 2} and not cat.loc["PSL123", "Uma_Linha"]
    assert cat.loc["AL232896", "Saldos"] == {BRT: 4}
    assert set(cat.index[cat["Repetida_Na_Aba"]]) == {"RE195491", "PSL123", "AL232896"}
    assert "linha 2: 6; FILTROS BARRETOS linha 3: 6" in cat.loc["RE195491", "Detalhe_Linhas"]
    # escolha manual: PSL123 conta uma só; RE195491 passa a somar
    cat = ip.montar_catalogo(_abas_repetidas(), uma_linha={"PSL123"}).set_index("Codigo")
    assert cat.loc["PSL123", "Saldos"] == {BRT: 1} and cat.loc["RE195491", "Saldos"] == {BRT: 12}
    # em abas/cidades diferentes sempre soma por cidade
    cat = ip.montar_catalogo(_abas()).set_index("Codigo")
    assert cat.loc["AL232896", "Saldos"] == {SF: 2, BRT: 4} and not cat.loc["AL232896", "Repetida_Na_Aba"]


@pytest.mark.parametrize("nome,categoria", [
    ("MANGUEIRA TUBO ENCHIMENTO OLEO MOTOR", "Hidráulica e Mangueiras"),
    ("TAMPA ABASTECIMENTO OLEO MOTOR VW", "Outros"),
    ("BOMBA HIDRAULICA", "Hidráulica e Mangueiras"),
    ("ABRAC FILTRO AR COMPLETO PLASTICO", "Fixação"),
    ("FILTRO DE OLEO", "Filtros"),
    ("OLEO RIMULA 15W40", "Lubrificantes e Fluidos"),
    ("SPIRAX S4TXM 20L", "Lubrificantes e Fluidos"),
    ("CILINDRO MESTRE DO FREIO", "Freios"),
    ("BOMBA D´AGUA AUTOMOTIVA 20079", "Motor"),
])
def test_categoria_pela_primeira_palavra(nome, categoria):
    assert ip.sugerir_categoria(nome) == categoria


def test_aviso_de_embalagem_so_para_oleo_e_graxa():
    abas = ip.ler_abas({"SFS ALMOXARIFADO": [
        ("PRODUTO", "MARCA", "VENDEDOR/CODIGO", "QUANTIDADE"),
        ("MANGUEIRA TUBO ENCHIMENTO OLEO MOTOR", "ROCHESTER", 3473651000000, 1),
        ("OLEO 68 1° LINHA", "BARDALL", None, 7),
    ]})
    cat = ip.montar_catalogo(abas).set_index("Nome")
    assert "embalagens" not in cat.loc["MANGUEIRA TUBO ENCHIMENTO OLEO MOTOR", "Observacoes"]
    assert "embalagens" in cat.loc["OLEO 68 1° LINHA", "Observacoes"]
    assert (cat["Unidade"] == "un").all()


def test_recebimento_de_pedido_e_os_no_almoxarifado_escolhido(banco):
    banco.criar_almoxarifado("São Francisco")
    banco.criar_almoxarifado("Barretos")
    pedido = banco.criar_pedido("Agropeças Ribeirão", [{"codigo": "AXE24510", "quantidade": 4, "custo": 78}])["ID"]
    banco.receber_pedido(pedido, [{"codigo": "AXE24510", "quantidade": 4}], almoxarifado="Barretos")
    assert _saldo(banco, "AXE24510", "Barretos") == 4
    conn = banco.get_db_connection()
    try:
        banco.atualizar_estoque("AXE24510", 1, conn, id_os="OS-1", maquina="Frota 44", almoxarifado="Barretos")
        conn.commit()
    finally:
        conn.close()
    assert _saldo(banco, "AXE24510", "Barretos") == 3
    movs = banco.obter_movimentacoes(codigo="AXE24510", almoxarifado="Barretos")
    assert list(movs["Tipo"])[:2] == [banco.SAIDA_OS, banco.ENTRADA]


@pytest.mark.parametrize("local", ["Todos", "Barretos"])
@pytest.mark.parametrize("modulo,funcao", [("pedidos", "pagina_pedidos"), ("oficina", "pagina_ordens_servico")])
def test_pedidos_e_os_com_almoxarifados(banco, modulo, funcao, local):
    banco.criar_almoxarifado("São Francisco")
    banco.criar_almoxarifado("Barretos")
    pedido = banco.criar_pedido("Agropeças Ribeirão", [{"codigo": "AXE24510", "quantidade": 4, "custo": 78}])["ID"]
    banco.marcar_pedido_enviado(pedido)
    at = _rodar(funcao, {"usuario": {"Usuario": "admin", "Nome": "Admin", "Perfil": "admin"},
                         banco.CHAVE_SESSAO_ALMOX: local}, modulo=modulo)
    assert not at.exception, [e.value for e in at.exception]


def test_historico_mostra_saldo_do_almoxarifado(banco):
    import estoque

    banco.criar_almoxarifado("São Francisco")
    banco.criar_almoxarifado("Barretos")
    banco.movimentar_estoque("AXE24510", banco.ENTRADA, 5, almoxarifado="Barretos")
    banco.movimentar_estoque("AXE24510", banco.SAIDA, -2, almoxarifado="Barretos", destino="COLHEITA", lote="L9")
    tabela = estoque.tabela_movimentacoes(banco.obter_movimentacoes(codigo="AXE24510", almoxarifado="Barretos"))
    assert list(tabela["Saldo no almoxarifado"])[:2] == ["5 → 3", "0 → 5"]
    assert "Saldo total" in tabela.columns and tabela.iloc[0]["Fazenda / setor"] == "COLHEITA"
    assert tabela.iloc[0]["Lote"] == "L9" and tabela.iloc[0]["Almoxarifado"] == "Barretos"


def test_secoes_na_mesma_aba_rolamentos_e_pecas_variadas():
    """Aba 'ALMOXARIFADO SFS': seção ROLAMENTOS (marca | código) e depois PEÇAS VARIADAS (nome | código)."""
    abas = ip.ler_abas({"ALMOXARIFADO SFS ": [
        ("ROLAMENTOS ", "CODIGO", "QUANTIDADE "),
        ("TIMKEM ", "6204-2RS", 3),
        ("GTOP-GBR", "6204-2RS", 3),
        ("UCR207-20", "ROLMAX", 2),        # marca e código trocados
        ("LBR", "CZ'120", 1),
        (None, None, None),
        ("PEÇAS VARIADAS", "CODIGO", "QUANTIDADE "),
        ("BOMBA HIDRAULICA SCHULZ", None, 1),
        ("CILINDRO MESTRE DE FREIO", "AGCO", 1),
        ("CRUZETA ", "R10020 DELA ROSA ", 1),
        ("CATRACA DO FREIO ", "KN44071", 1),
    ]})
    cat = ip.montar_catalogo(abas)
    assert not cat["Acao"].str.startswith("Erro").any()
    cat = cat.set_index("Codigo")
    # mesma medida de marcas diferentes: duas peças, sem "contar uma linha só"
    assert cat.loc["6204-2RS", ["Nome", "Marca", "Quantidade_Atual"]].tolist() == ["ROLAMENTO 6204-2RS", "TIMKEM", 3]
    assert cat.loc["6204-2RS-2", "Marca"] == "GTOP-GBR" and cat.loc["6204-2RS", "Categoria"] == "Rolamentos"
    assert cat.loc["UCR207-20", "Marca"] == "ROLMAX" and "CZ120" in cat.index
    bomba = cat[cat["Nome"] == "BOMBA HIDRAULICA SCHULZ"].iloc[0]
    assert bomba["Quantidade_Atual"] == 1 and bomba.name.startswith("SC-")
    cilindro = cat[cat["Nome"] == "CILINDRO MESTRE DE FREIO"].iloc[0]
    assert cilindro["Marca"] == "AGCO" and cilindro.name.startswith("SC-")
    assert cat.loc["R10020", ["Nome", "Marca"]].tolist() == ["CRUZETA", "DELA ROSA"]
    assert cat.loc["KN44071", "Nome"] == "CATRACA DO FREIO"


def test_nomes_de_oleo_na_aba_de_lubrificantes():
    abas = ip.ler_abas({"LUBRIFICANTES BARRETOS": [
        ("PRODUTO", "MARCA", "QUANTIDADE", "VENDEDOR", "estoque minimo"),
        ("15 W 40", "SHELL", 15, "DCA", 5),
        (433, "IPIRANGA", 3, "DCA", 5),
        ("DOT 3", "WARGA", 16, "DCA", 5),
        ("PARAFUSO TALISCA", 404500277, 200, "GEMOAQ", 5),
    ]})
    cat = ip.montar_catalogo(abas)
    assert set(cat["Nome"]) == {"OLEO 15W40", "OLEO 433", "DOT 3", "PARAFUSO TALISCA"}
    # o código gerado continua o mesmo de antes (pelo nome da planilha), para não duplicar numa nova importação
    assert ip.codigo_gerado("15 W 40", "SHELL") in set(cat["Codigo"])


def test_aba_de_retirada_sem_datas_nao_importa_nada():
    """'LUBRIFICANTE SÃO FRANCISCO': cabeçalho de retirada, mas só a lista dos óleos (já contados no estoque)."""
    abas = ip.ler_abas({"LUBRIFICANTE  SÃO FRANCISCO ": [
        ("PRODUTO ", "DATA DA RETIRADA ", "QUANTIDADE ", "RESPONSAVEL ", "LOTE "),
        ("OLEO SHELL SPIRAX S2 A 90", None, "2 [40L]", None, 25),
    ]})
    assert abas[0].tipo == ip.SAIDAS and ip.contar_sem_data(abas) == 1
    saidas, _ = ip.montar_saidas(abas, ip.montar_catalogo(abas))
    assert saidas.empty


def test_cadastrar_faltantes_nao_cria_peca_para_produto_ambiguo():
    abas = ip.ler_abas({
        "SFS ALMOXARIFADO": [
            ("PRODUTO", "MARCA", "VENDEDOR/CODIGO", "QUANTIDADE"),
            ("OLEO MULTIGEAR 85W-140", "MULTIGEAR", 27, "2 [40L]"),
            ("OLEO MOBIL 85W-140", "MOBIL", 29, "1 [20L]"),
        ],
        "CONTROLE DE SAIDA DE PEÇAS SFS": [
            ("DATA ", "PRODUTO ", "QUANTIDADE ", "FROTA ", "FAZENDA ", "RESPONSAVEL PELA RETIRADA "),
            (datetime(2026, 9, 1), "OLEO 85W140", "20 L", 44, "COLHEITA", "ITALO"),
            (datetime(2026, 9, 2), "ROLETE CH570", 2, 50, "COLHEITA", "ITALO"),
        ],
    })
    saidas, novas = ip.montar_saidas(abas, ip.montar_catalogo(abas), criar_faltantes=True)
    assert list(novas["Nome"]) == ["ROLETE CH570"]
    assert saidas.set_index("Produto").loc["OLEO 85W140", "Situacao"].startswith(ip.AMBIGUA)
    assert list(ip.produtos_pendentes(saidas)["Produto"]) == ["OLEO 85W140"]


def test_planilha_do_almoxarifado_enviada_na_importacao_simples(banco, tmp_path):
    """Enviada em 'Importar planilha', a planilha de várias abas abre no modo do almoxarifado (não 192 erros)."""
    livro = Workbook()
    livro.remove(livro.active)
    for nome, linhas in reversed(list(_planilha().items())):  # aba de saídas primeiro, como no arquivo real
        aba = livro.create_sheet(nome[:31])
        for linha in linhas:
            aba.append(list(linha))
    caminho = tmp_path / "Estoque Kitagawa.xlsx"
    livro.save(caminho)
    script = f"""
import streamlit as st
import telas_cadastro

class Arquivo:
    file_id = "simples"
    name = "Estoque Kitagawa.xlsx"
    def getvalue(self):
        return open(r"{caminho}", "rb").read()

_original = st.file_uploader
st.file_uploader = lambda rotulo, *a, **k: Arquivo() if k.get("key") == "import_arquivo" else _original(rotulo, *a, **k)
telas_cadastro._importar_planilha()
"""
    at = AppTest.from_string(script, default_timeout=60)
    at.session_state["usuario"] = {"Usuario": "admin", "Nome": "Admin", "Perfil": "admin"}
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("planilha de controle do almoxarifado" in i.value for i in at.info)
    botao = [b for b in at.button if b.label.startswith("📥 Importar")][0]
    assert "saída" in botao.label
    botao.click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert set(banco.obter_almoxarifados()) == {SF, BRT} and _saldo(banco, "AL232896", SF) == 2
