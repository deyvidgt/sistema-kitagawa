import streamlit as st

from .. import db
from .. import ui


def pagina():
    st.title("⏰ Controle de validades")
    st.caption("Validades informadas nas entradas e no saldo importado da planilha. "
               "Para registrar a validade de um produto, lance uma Entrada informando a data.")

    df = db.validades()
    if df.empty:
        st.info("Nenhuma validade cadastrada ainda.")
        return
    df["Situação"] = [ui.status_validade(v, o) for v, o in zip(df["validade"], df["validade_obs"])]

    c1, c2, c3 = st.columns([2, 2, 1.5])
    sit = c1.multiselect("Situação", sorted(df["Situação"].unique()), placeholder="Todas")
    loc = c2.multiselect("Local", sorted(df["local"].unique()), placeholder="Todos")
    so_saldo = c3.toggle("Só com saldo", value=True)
    if sit:
        df = df[df["Situação"].isin(sit)]
    if loc:
        df = df[df["local"].isin(loc)]
    if so_saldo:
        df = df[df["saldo"] > 0]

    ordem = {"🔴 Vencido": 0, "🟠 Vence em até 30 dias": 1, "🟡 Vence em até 60 dias": 2,
             "🔵 Vence em até 90 dias": 3, "🟢 No prazo": 4, "⚪ Sem data": 5}
    df = df.assign(_o=df["Situação"].map(ordem)).sort_values(["_o", "validade"])

    resumo = df["Situação"].value_counts()
    cores = [ui.VERMELHO, ui.LARANJA, ui.AMARELO, ui.AZUL, ui.VERDE, ui.CINZA]  # na ordem de `ordem`
    ui.cartoes([(int(resumo.get(s, 0)), s.split(" ", 1)[1], cor) for s, cor in zip(ordem, cores)])

    exibir = ["Situação", "produto", "classe", "local", "validade", "validade_obs", "lote", "saldo", "saldo_local", "unidade"]
    df = df.assign(**{c: df[c].fillna("") for c in ("classe", "validade_obs", "lote")})  # vazio, não "None"
    st.dataframe(df[exibir], hide_index=True, width="stretch", height=520, column_config={
        "produto": "Produto", "classe": "Classe", "local": "Local",
        "validade": st.column_config.DateColumn("Validade", format="DD/MM/YYYY"),
        "validade_obs": "Anotação", "lote": "Lote",
        "saldo": st.column_config.NumberColumn("Resta deste lote",
                                               help="Estimativa: as saídas consomem primeiro o que chegou antes"),
        "saldo_local": st.column_config.NumberColumn("Total no local"), "unidade": "Un.",
    })
    ui.botao_excel({"Validades": df[exibir]}, "validades_kitagawa")
    st.caption("“Resta deste lote” é uma estimativa: o sistema considera que sai primeiro o produto que chegou "
               "antes. Um lote antigo some da lista (com “Só com saldo”) quando as entradas mais novas já cobrem "
               "todo o saldo do local.")
