import sqlite3

import pytest
import streamlit as st


def test_banco_novo_recebe_dados_de_demonstracao(banco):
    pecas = banco.obter_pecas()
    assert len(pecas) == len(banco.PECAS_DEMO)
    assert (pecas["Quantidade_Atual"] >= 0).all()
    assert len(banco.obter_fornecedores()) == len(banco.FORNECEDORES_DEMO)
    assert not banco.obter_compatibilidade().empty
    # Pelo menos uma peça zerada para o painel de alertas
    assert (pecas["Quantidade_Atual"] == 0).any()


def test_saldo_bate_com_o_historico(banco):
    """O saldo de cada peça deve ser a soma de todas as suas movimentações."""
    pecas = banco.obter_pecas().set_index("Codigo")
    movs = banco.obter_movimentacoes()
    soma = movs.groupby("Codigo")["Quantidade"].sum()
    for codigo, saldo in pecas["Quantidade_Atual"].items():
        assert soma.get(codigo, 0) == saldo, codigo
    # E cada movimento encadeia saldo anterior -> novo
    assert (movs["Saldo_Anterior"] + movs["Quantidade"] == movs["Saldo_Novo"]).all()


def test_inicializar_duas_vezes_nao_duplica(banco):
    antes = len(banco.obter_movimentacoes())
    banco.inicializar_banco_dados()
    st.cache_resource.clear()
    assert len(banco.obter_movimentacoes()) == antes
    assert len(banco.obter_pecas()) == len(banco.PECAS_DEMO)


def test_entrada_atualiza_saldo_e_custo_medio(banco):
    banco.cadastrar_peca({"Codigo": "tst-1", "Nome": "Peça Teste", "Quantidade_Atual": 10, "Custo_Unitario": 10.0})
    peca = banco.obter_peca("TST-1")
    assert peca["Quantidade_Atual"] == 10
    banco.movimentar_estoque("tst-1", banco.ENTRADA, 10, custo_unitario=20.0, documento="NF 1")
    peca = banco.obter_peca("TST-1")
    assert peca["Quantidade_Atual"] == 20
    assert peca["Custo_Unitario"] == pytest.approx(15.0)
    ultima = banco.obter_movimentacoes(codigo="TST-1", limite=1).iloc[0]
    assert ultima["Tipo"] == banco.ENTRADA
    assert ultima["Valor_Total"] == pytest.approx(200.0)


def test_saida_maior_que_saldo_e_bloqueada(banco):
    banco.cadastrar_peca({"Codigo": "TST-2", "Nome": "Peça Teste 2", "Quantidade_Atual": 3})
    with pytest.raises(banco.EstoqueInsuficiente):
        banco.movimentar_estoque("TST-2", banco.SAIDA, -5)
    assert banco.obter_peca("TST-2")["Quantidade_Atual"] == 3
    banco.movimentar_estoque("TST-2", banco.SAIDA, -3, maquina="Trator Transbordo T1", responsavel="João (Oficina)")
    assert banco.obter_peca("TST-2")["Quantidade_Atual"] == 0


def test_ajuste_de_inventario_define_saldo(banco):
    banco.cadastrar_peca({"Codigo": "TST-3", "Nome": "Peça Teste 3", "Quantidade_Atual": 7})
    reg = banco.movimentar_estoque("TST-3", banco.AJUSTE, 4, modo="saldo", motivo="Contagem física")
    assert reg["Quantidade"] == -3
    assert banco.obter_peca("TST-3")["Quantidade_Atual"] == 4
    with pytest.raises(ValueError):
        banco.movimentar_estoque("TST-3", banco.AJUSTE, -1, modo="saldo")


def test_estorno_desfaz_e_nao_pode_repetir(banco):
    banco.cadastrar_peca({"Codigo": "TST-4", "Nome": "Peça Teste 4", "Quantidade_Atual": 5})
    reg = banco.movimentar_estoque("TST-4", banco.SAIDA, -2)
    banco.estornar_movimentacao(reg["ID"], responsavel="Ana (Almoxarifado)")
    assert banco.obter_peca("TST-4")["Quantidade_Atual"] == 5
    with pytest.raises(ValueError):
        banco.estornar_movimentacao(reg["ID"])
    estorno = banco.obter_movimentacoes(codigo="TST-4", limite=1).iloc[0]
    assert estorno["Tipo"] == banco.ESTORNO
    with pytest.raises(ValueError):
        banco.estornar_movimentacao(estorno["ID"])


def test_estorno_de_entrada_sem_saldo_falha_sem_alterar(banco):
    banco.cadastrar_peca({"Codigo": "TST-5", "Nome": "Peça Teste 5"})
    entrada = banco.movimentar_estoque("TST-5", banco.ENTRADA, 4)
    banco.movimentar_estoque("TST-5", banco.SAIDA, -3)
    with pytest.raises(banco.EstoqueInsuficiente):
        banco.estornar_movimentacao(entrada["ID"])
    assert banco.obter_peca("TST-5")["Quantidade_Atual"] == 1
    assert banco.obter_movimentacoes(codigo="TST-5").query("Estornado == 1").empty


def test_lote_e_tudo_ou_nada(banco):
    banco.cadastrar_peca({"Codigo": "TST-6", "Nome": "Peça Teste 6", "Quantidade_Atual": 1})
    with pytest.raises(banco.PecaNaoEncontrada):
        banco.movimentar_lote([
            {"codigo": "TST-6", "tipo": banco.ENTRADA, "quantidade": 5},
            {"codigo": "NAO-EXISTE", "tipo": banco.ENTRADA, "quantidade": 1},
        ])
    assert banco.obter_peca("TST-6")["Quantidade_Atual"] == 1


def test_cadastro_duplicado_e_campos_obrigatorios(banco):
    with pytest.raises(ValueError):
        banco.cadastrar_peca({"Codigo": "AXE24510", "Nome": "Duplicada"})
    assert banco.cadastrar_peca({"Codigo": "", "Nome": "Sem código"}).startswith("SC-")  # código automático
    with pytest.raises(ValueError):
        banco.cadastrar_peca({"Codigo": "X1", "Nome": "  "})


def test_baixa_de_os_registra_movimento_e_limita_em_zero(banco):
    banco.cadastrar_peca({"Codigo": "TST-7", "Nome": "Peça Teste 7", "Quantidade_Atual": 2})
    banco.atualizar_estoque("tst-7", 5, id_os="123", maquina="Trator Transbordo T1", responsavel="João (Oficina)")
    assert banco.obter_peca("TST-7")["Quantidade_Atual"] == 0
    mov = banco.obter_movimentacoes(codigo="TST-7", limite=1).iloc[0]
    assert mov["Tipo"] == banco.SAIDA_OS and mov["ID_OS"] == "123" and mov["Quantidade"] == -2
    # Peça fora do cadastro não quebra a O.S.
    banco.atualizar_estoque("NAO-CADASTRADA", 1)


def test_arquivar_restaurar_e_excluir(banco):
    banco.cadastrar_peca({"Codigo": "TST-8", "Nome": "Peça sem histórico"})
    banco.definir_ativo("TST-8", False)
    assert "TST-8" not in banco.obter_pecas()["Codigo"].tolist()
    assert "TST-8" in banco.obter_pecas(incluir_inativas=True)["Codigo"].tolist()
    banco.definir_ativo("TST-8", True)
    banco.excluir_peca_definitivo("TST-8")
    assert banco.obter_peca("TST-8") is None
    with pytest.raises(ValueError):
        banco.excluir_peca_definitivo("AXE24510")  # tem histórico


def test_editar_peca_e_compatibilidade(banco):
    banco.atualizar_peca("AXE24510", {"Nome": "Filtro Óleo", "Localizacao": "z-9", "Quantidade_Minima": 9}, maquinas=["Trator Transbordo T1"])
    peca = banco.obter_peca("AXE24510")
    assert peca["Nome"] == "Filtro Óleo" and peca["Localizacao"] == "Z-9" and peca["Quantidade_Minima"] == 9
    assert banco.obter_compatibilidade("AXE24510")["Maquina"].tolist() == ["Trator Transbordo T1"]
    with pytest.raises(ValueError):
        banco.atualizar_peca("AXE24510", {"Nome": ""})


def test_fornecedores_crud_e_renomear_propaga(banco):
    banco.salvar_fornecedor({"Nome": "Novo Fornecedor", "Telefone": "16 99999-0000", "Prazo_Entrega_Dias": 4})
    forn = banco.obter_fornecedores()
    assert "Novo Fornecedor" in forn["Nome"].tolist()
    with pytest.raises(ValueError):
        banco.salvar_fornecedor({"Nome": "novo fornecedor"})
    id_agro = forn.loc[forn["Nome"] == "Agropeças Ribeirão", "ID"].iloc[0]
    banco.salvar_fornecedor({"Nome": "Agropeças Ribeirão Preto", "Prazo_Entrega_Dias": 3}, id_fornecedor=id_agro)
    assert banco.obter_peca("AXE24510")["Fornecedor"] == "Agropeças Ribeirão Preto"
    banco.excluir_fornecedor(id_agro)
    assert banco.obter_peca("AXE24510")["Fornecedor"] == ""


def test_migracao_de_banco_antigo(tmp_path, monkeypatch):
    """Um banco no formato antigo (sem as colunas novas) deve ser migrado sem perder dados."""
    caminho = tmp_path / "antigo.db"
    conn = sqlite3.connect(caminho)
    conn.execute(
        "CREATE TABLE estoque_pecas (Codigo TEXT PRIMARY KEY, Nome TEXT, Marca TEXT, Modelo_Medidas TEXT, "
        "Quantidade_Atual INTEGER, Quantidade_Minima INTEGER)"
    )
    conn.execute("INSERT INTO estoque_pecas VALUES ('OLD-1', 'Peça Antiga', 'X', '', 7, 2)")
    conn.commit()
    conn.close()

    monkeypatch.setenv("KITAGAWA_DB_LOCAL", str(caminho))
    monkeypatch.chdir(tmp_path)
    st.cache_resource.clear()
    import database

    database.inicializar_banco_dados()
    pecas = database.obter_pecas()
    assert pecas["Codigo"].tolist() == ["OLD-1"]  # não injeta dados de demonstração
    linha = pecas.iloc[0]
    assert linha["Quantidade_Atual"] == 7 and linha["Categoria"] == "Outros" and linha["Ativo"] == 1
    assert database.obter_movimentacoes().empty
    assert database.obter_usuarios()["Usuario"].tolist() == ["admin"]
    assert database.obter_configuracoes()["tema"] == "auto"
    database.movimentar_estoque("OLD-1", database.SAIDA, -2)
    assert database.obter_peca("OLD-1")["Quantidade_Atual"] == 5
    st.cache_resource.clear()


def test_dados_de_exemplo_apagados_nao_voltam(banco):
    """Apagar todas as máquinas, pessoas e peças de exemplo e reiniciar não pode recriá-las."""
    banco.executar_sql_escrita("DELETE FROM lista_mecanicos")
    banco.executar_sql_escrita("DELETE FROM lista_maquinas")
    banco.executar_sql_escrita("DELETE FROM movimentacoes_estoque")
    banco.executar_sql_escrita("DELETE FROM compatibilidade_pecas")
    banco.executar_sql_escrita("DELETE FROM estoque_pecas")
    banco.restaurar_configuracoes_padrao()  # "voltar ao padrão" também não pode trazê-los de volta
    st.cache_resource.clear()
    banco.inicializar_banco_dados()  # o mesmo que acontece quando o servidor reinicia
    st.cache_resource.clear()
    assert banco.obter_lista("mecanicos") == []
    assert banco.obter_lista("maquinas") == []
    assert banco.obter_pecas(incluir_inativas=True).empty
    assert banco.obter_movimentacoes().empty


def test_banco_existente_sem_marca_nao_ganha_exemplos(tmp_path, monkeypatch):
    """Banco já em uso (como o do Turso), criado antes da marca existir: não recebe exemplos."""
    caminho = tmp_path / "em_uso.db"
    conn = sqlite3.connect(caminho)
    conn.execute("CREATE TABLE lista_mecanicos (Nome TEXT PRIMARY KEY)")
    conn.execute("INSERT INTO lista_mecanicos VALUES ('Pedro')")
    conn.execute("CREATE TABLE lista_maquinas (Maquina TEXT PRIMARY KEY)")
    conn.execute("CREATE TABLE estoque_pecas (Codigo TEXT PRIMARY KEY, Nome TEXT, Marca TEXT, Modelo_Medidas TEXT, "
                 "Quantidade_Atual INTEGER, Quantidade_Minima INTEGER)")
    conn.execute("INSERT INTO estoque_pecas VALUES ('REAL-1', 'Peça real', '', '', 3, 1)")
    conn.commit()
    conn.close()
    monkeypatch.setenv("KITAGAWA_DB_LOCAL", str(caminho))
    st.cache_resource.clear()
    import database

    database.inicializar_banco_dados()
    assert database.obter_lista("mecanicos") == ["Pedro"]
    assert database.obter_lista("maquinas") == []  # lista vazia num banco em uso não recebe exemplos
    assert database.obter_pecas()["Codigo"].tolist() == ["REAL-1"]
    # Máquinas estavam vazias, mas o banco já estava em uso: depois da marca, nada é criado
    database.executar_sql_escrita("DELETE FROM lista_mecanicos")
    st.cache_resource.clear()
    database.inicializar_banco_dados()
    assert database.obter_lista("mecanicos") == []
    st.cache_resource.clear()
