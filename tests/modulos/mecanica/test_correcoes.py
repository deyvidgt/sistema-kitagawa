"""Correções de concorrência e de bordas: estorno, pedidos, usuários, O.S. e datas da planilha."""
import os
import sqlite3

import pytest
from streamlit.testing.v1 import AppTest


def _sem_erros(at):
    assert not at.exception, [e.value for e in at.exception]


def _id(banco, login):
    usuarios = banco.obter_usuarios()
    return usuarios.loc[usuarios["Usuario"] == login, "ID"].iloc[0]


def _saldo(banco, codigo):
    return float(banco.obter_peca(codigo)["Quantidade_Atual"])


# ---------------------------------------------------------------------------
# Estorno
# ---------------------------------------------------------------------------

def test_estorno_que_falha_nao_fica_marcado(banco):
    entrada = banco.movimentar_estoque("AXE24510", banco.ENTRADA, 5, custo_unitario=80)
    saldo = _saldo(banco, "AXE24510")
    banco.movimentar_estoque("AXE24510", banco.SAIDA, -saldo)  # zera: estornar a entrada deixaria negativo
    with pytest.raises(banco.EstoqueInsuficiente):
        banco.estornar_movimentacao(entrada["ID"])
    movs = banco.obter_movimentacoes(codigo="AXE24510")
    assert int(movs.loc[movs["ID"] == entrada["ID"], "Estornado"].iloc[0]) == 0, "falhou: não pode ficar marcado"


def test_estorno_simultaneo_nao_desfaz_duas_vezes(banco, monkeypatch):
    import banco_estoque

    saida = banco.movimentar_estoque("AXE24510", banco.SAIDA, -2)
    antes = _saldo(banco, "AXE24510")
    original = banco_estoque.get_db_connection

    class ConexaoComOutraPessoa:
        """Logo depois de ler o lançamento, outra pessoa termina o estorno dela (por fora desta transação)."""
        def __init__(self):
            self.c = original()

        def execute(self, sql, params=()):
            resultado = self.c.execute(sql, params)
            if sql.startswith("SELECT Codigo, Tipo, Quantidade"):
                linhas = resultado.fetchall()
                _outra_conexao(banco, "UPDATE movimentacoes_estoque SET Estornado = 1 WHERE ID = ?", (saida["ID"],))

                class Lido:
                    def fetchone(self_):
                        return linhas[0] if linhas else None
                return Lido()
            return resultado

        def __getattr__(self, nome):
            return getattr(self.c, nome)

    monkeypatch.setattr(banco_estoque, "get_db_connection", ConexaoComOutraPessoa)
    with pytest.raises(ValueError, match="já foi estornado"):
        banco.estornar_movimentacao(saida["ID"])
    assert _saldo(banco, "AXE24510") == antes, "não pode devolver a peça uma segunda vez"


# ---------------------------------------------------------------------------
# Pedidos de compra
# ---------------------------------------------------------------------------

def _pedido(banco):
    return banco.criar_pedido("Agropeças Ribeirão", [{"codigo": "AXE24510", "quantidade": 10, "custo": 80}], usuario="ana")


def _outra_conexao(banco, sql, params):
    """Escreve por fora da transação em andamento, como faria outra pessoa no mesmo instante."""
    conn = sqlite3.connect(os.environ["KITAGAWA_DB_LOCAL"])
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def test_recebimento_simultaneo_nao_entra_em_dobro(banco, monkeypatch):
    import banco_pedidos

    pedido = _pedido(banco)
    antes = _saldo(banco, "AXE24510")
    original = banco_pedidos.registrar_movimentacao

    def outra_pessoa_recebe_antes(conn, *args, **kwargs):
        _outra_conexao(banco, "UPDATE itens_pedido SET Qtd_Recebida = 10 WHERE ID_Pedido = ?", (pedido["ID"],))
        return original(conn, *args, **kwargs)

    monkeypatch.setattr(banco_pedidos, "registrar_movimentacao", outra_pessoa_recebe_antes)
    with pytest.raises(ValueError, match="ao mesmo tempo"):
        banco.receber_pedido(pedido["ID"], [{"codigo": "AXE24510", "quantidade": 10}])
    assert _saldo(banco, "AXE24510") == antes, "a entrada desta tentativa foi desfeita"


def test_receber_pedido_cancelado_ao_mesmo_tempo_e_recusado(banco, monkeypatch):
    import banco_pedidos

    pedido = _pedido(banco)
    antes = _saldo(banco, "AXE24510")
    original = banco_pedidos.registrar_movimentacao

    def outra_pessoa_cancela(conn, *args, **kwargs):
        _outra_conexao(banco, "UPDATE pedidos_compra SET Status = ? WHERE ID = ?", (banco.PED_CANCELADO, pedido["ID"]))
        return original(conn, *args, **kwargs)

    monkeypatch.setattr(banco_pedidos, "registrar_movimentacao", outra_pessoa_cancela)
    with pytest.raises(ValueError, match="outra pessoa"):
        banco.receber_pedido(pedido["ID"], [{"codigo": "AXE24510", "quantidade": 4}])
    assert _saldo(banco, "AXE24510") == antes
    assert banco.obter_pedido(pedido["ID"])["Status"] == banco.PED_CANCELADO


def test_recebimento_normal_continua_funcionando(banco):
    pedido = _pedido(banco)
    antes = _saldo(banco, "AXE24510")
    assert banco.receber_pedido(pedido["ID"], [{"codigo": "AXE24510", "quantidade": 4}])["status"] == banco.PED_PARCIAL
    assert banco.receber_pedido(pedido["ID"], [{"codigo": "AXE24510", "quantidade": 6}])["status"] == banco.PED_RECEBIDO
    assert _saldo(banco, "AXE24510") == antes + 10
    assert banco.obter_pedido(pedido["ID"])["Enviado_Em"] != ""


# ---------------------------------------------------------------------------
# Usuários
# ---------------------------------------------------------------------------

def test_senha_errada_soma_no_banco(banco):
    banco.criar_usuario("bia", "Bia", "SenhaForte9", "consulta", trocar_senha=False)
    banco.executar_sql_escrita("UPDATE usuarios SET Tentativas_Falhas = 2 WHERE Usuario = 'bia'")  # outra aba errou 2x
    _, erro = banco.autenticar("bia", "errada")
    assert banco.obter_usuario(_id(banco, "bia"))["Tentativas_Falhas"] == 3
    assert "Restam" in erro


# ---------------------------------------------------------------------------
# Oficina
# ---------------------------------------------------------------------------

def test_datas_da_oficina_ordenam_por_data_e_nao_por_texto():
    from oficina import _ordem_data_br

    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (d TEXT)")
    conn.executemany("INSERT INTO t VALUES (?)", [("31/01/2026 10:00:00",), ("01/02/2026 09:00:00",),
                                                   ("2025-12-31 08:00:00",), ("15/01/2026",)])
    ordem = [r[0] for r in conn.execute(f"SELECT d FROM t ORDER BY {_ordem_data_br('d')} DESC")]
    assert ordem == ["01/02/2026 09:00:00", "31/01/2026 10:00:00", "15/01/2026", "2025-12-31 08:00:00"]


def test_os_com_numero_ja_usado_grava_com_outro(banco):
    banco.executar_sql_escrita(
        "INSERT INTO registro_manutencao (ID_OS, Data_Hora, Maquina, Mecanico, Horimetro, Tipo, Status, Diagnostico) "
        "VALUES ('20260101120000', '01/01/2026 12:00:00', 'X', 'Y', 1, 'Corretiva', 'ok', 'outra pessoa')"
    )
    at = AppTest.from_string("import oficina\noficina.pagina_ordens_servico()\n", default_timeout=60)
    at.session_state["os_id_atual"] = "20260101120000"  # mesmo número da O.S. que outra pessoa já gravou
    at.run()
    at.number_input[0].set_value(1500)
    at.text_area[0].input("Troca de filtro")
    [b for b in at.button if "Gravar Ordem" in b.label][0].click()
    at.run()
    _sem_erros(at)
    assert not at.error, [e.value for e in at.error]
    total = int(banco.ler_df("SELECT COUNT(1) AS n FROM registro_manutencao WHERE ID_OS LIKE '2026%'").loc[0, "n"])
    assert total == 2


# ---------------------------------------------------------------------------
# Importação: datas
# ---------------------------------------------------------------------------

def test_datas_da_planilha_em_numero_do_excel_ou_com_hora():
    import datetime as dt

    import numpy as np

    from importacao_planilha import _data

    assert _data(45570) == _data(np.int64(45570)) == _data(45570.0) == dt.date(2024, 10, 5)
    assert _data("05/10/2026 08:30") == dt.date(2026, 10, 5)
    assert _data("2026-10-05T08:00") == dt.date(2026, 10, 5)
    assert _data("texto") is None and _data(12) is None and _data(True) is None
