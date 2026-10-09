"""Lançamentos simultâneos não podem perder unidades nem quebrar o histórico."""
import threading


def test_saidas_simultaneas_nao_perdem_saldo(banco):
    banco.cadastrar_peca({"Codigo": "CONC-1", "Nome": "Peça disputada", "Quantidade_Atual": 400, "Custo_Unitario": 10})
    erros = []

    def mecanico():
        for _ in range(25):
            try:
                banco.movimentar_estoque("CONC-1", banco.SAIDA, -2)
            except Exception as erro:  # registra qualquer falha para o teste mostrar
                erros.append(repr(erro))

    pessoas = [threading.Thread(target=mecanico) for _ in range(8)]
    for p in pessoas:
        p.start()
    for p in pessoas:
        p.join()

    assert not erros, erros[:3]
    assert banco.obter_peca("CONC-1")["Quantidade_Atual"] == 400 - 8 * 25 * 2
    movs = banco.obter_movimentacoes(codigo="CONC-1").sort_values("Data_Hora")
    assert int(movs["Quantidade"].sum()) == banco.obter_peca("CONC-1")["Quantidade_Atual"]
    # cada saldo "antes" é único: nenhuma gravação usou um saldo velho
    saidas = movs[movs["Tipo"] == banco.SAIDA]
    assert saidas["Saldo_Anterior"].is_unique
    assert (saidas["Saldo_Anterior"] - 2 == saidas["Saldo_Novo"]).all()


def test_entradas_e_saidas_simultaneas_respeitam_saldo_zero(banco):
    banco.cadastrar_peca({"Codigo": "CONC-2", "Nome": "Peça escassa", "Quantidade_Atual": 30})
    recusadas = []

    def retirar():
        for _ in range(10):
            try:
                banco.movimentar_estoque("CONC-2", banco.SAIDA, -1)
            except banco.EstoqueInsuficiente:
                recusadas.append(1)

    pessoas = [threading.Thread(target=retirar) for _ in range(5)]  # pedem 50, só existem 30
    for p in pessoas:
        p.start()
    for p in pessoas:
        p.join()
    assert banco.obter_peca("CONC-2")["Quantidade_Atual"] == 0
    assert len(recusadas) == 20
