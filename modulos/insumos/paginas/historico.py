from datetime import date, timedelta

import streamlit as st

from .. import db
from .. import lancamentos
from .. import ui

# rótulos curtos para caber no cartão (os longos ficam em db.TIPOS)
_ROTULO_CARTAO = {"ENTRADA": "entradas", "SAIDA": "saídas", "TRANSFERENCIA": "transferências",
                  "DEVOLUCAO": "devoluções", "AJUSTE": "ajustes", "INVENTARIO": "saldos iniciais"}
_COR_TIPO = {"ENTRADA": ui.VERDE, "SAIDA": ui.AZUL, "TRANSFERENCIA": "#5e35b1", "DEVOLUCAO": "#00897b",
             "AJUSTE": ui.LARANJA, "INVENTARIO": ui.CINZA}


def pagina():
    st.title("📜 Histórico de movimentações")
    ui.mensagem_pendente()

    c1, c2, c3 = st.columns([2, 2, 3])
    tudo = c1.toggle("Todo o período", value=False)
    periodo = c1.date_input("Período", (date.today() - timedelta(days=90), date.today()), format="DD/MM/YYYY",
                            disabled=tudo)
    tipos = c2.multiselect("Tipo", list(db.TIPOS), format_func=db.TIPOS.get, placeholder="Todos")
    busca = c3.text_input("Buscar (produto, fazenda, funcionário, observação, NF)")
    if tudo:
        inicio = fim = None
    elif isinstance(periodo, tuple):
        inicio, fim = (periodo + (None,))[:2]
    else:
        inicio, fim = periodo, None

    df = db.movimentos(inicio, fim, tipos or None)
    c1, c2, c3, c4 = st.columns(4)
    fz = c1.multiselect("Fazenda", sorted(df["fazenda"].dropna().unique()), placeholder="Todas")
    fu = c2.multiselect("Funcionário", sorted(df["funcionario"].dropna().unique()), placeholder="Todos")
    lo = c3.multiselect("Local", sorted(set(df["local"].dropna()) | set(df["local_destino"].dropna())),
                        placeholder="Todos")
    origem = c4.multiselect("Origem", ["sistema", "planilha"], placeholder="Todas",
                            format_func={"sistema": "Lançado no sistema", "planilha": "Importado da planilha"}.get)
    if fz:
        df = df[df["fazenda"].isin(fz)]
    if fu:
        df = df[df["funcionario"].isin(fu)]
    if lo:
        df = df[df["local"].isin(lo) | df["local_destino"].isin(lo)]
    if origem:
        df = df[df["origem"].isin(origem)]
    if busca:
        b = busca.upper()
        texto = df[["produto", "fazenda", "funcionario", "observacao", "nota_fiscal", "fornecedor"]].fillna("")
        df = df[texto.apply(lambda col: col.str.upper().str.contains(b, regex=False)).any(axis=1)]

    por_tipo = df["tipo"].value_counts()
    ui.cartoes([(len(df), "lançamentos", ui.CINZA)] + [
        (int(por_tipo[t]), rotulo, _COR_TIPO.get(t)) for t, rotulo in _ROTULO_CARTAO.items() if t in por_tipo])
    exibido = lancamentos.lista(df, "hist", altura=500)
    ui.botao_excel({"Movimentações": exibido[lancamentos.COLUNAS]}, "movimentacoes_kitagawa")
