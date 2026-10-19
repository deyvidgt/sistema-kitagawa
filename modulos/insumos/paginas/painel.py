from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

from .. import db
from .. import lancamentos
from .. import ui
from ..utils import fmt_qtd


def pagina():
    st.title("📊 Painel")
    ui.mensagem_pendente()
    st.caption(f"Situação em {date.today():%d/%m/%Y}")

    if db.banco_vazio():
        st.info("Nenhum produto cadastrado ainda. Vá em **💾 Importar / Backup** para carregar a planilha.")
        return

    totais = db.saldo_total_por_produto()
    com_saldo = totais[totais["saldo"] > 0]
    abaixo = totais[(totais["ativo"] == 1) & (totais["estoque_minimo"] > 0)
                    & (totais["saldo"] < totais["estoque_minimo"])]
    negativos = db.saldos().query("saldo < 0")

    hoje = pd.Timestamp(date.today())
    val = db.validades()
    val = val[val["saldo"] > 0]
    vencidos = val[(val["validade"] < hoje) | (val["validade"].isna() & val["validade_obs"].str.contains("VENCID", na=False))]
    a_vencer = val[(val["validade"] >= hoje) & (val["validade"] <= hoje + pd.Timedelta(days=90))]

    cons = db.consumo(date.today() - timedelta(days=30), date.today())
    saidas_30 = cons[cons["tipo"] == "SAIDA"]

    # vermelho/laranja/amarelo só quando há algo a resolver; senão verde
    ui.cartoes([
        (len(com_saldo), "produtos com saldo", ui.VERDE, "Produtos com quantidade maior que zero em algum local"),
        (len(saidas_30), "saídas (30 dias)", ui.AZUL, "Lançamentos de saída para fazendas nos últimos 30 dias"),
        (len(abaixo), "abaixo do mínimo", ui.LARANJA if len(abaixo) else ui.VERDE,
         f"Mínimo = {db.config('minimo_percentual')}% do total que chegou, ou o valor digitado em Cadastros › Produtos"),
        (len(vencidos), "vencidos com saldo", ui.VERMELHO if len(vencidos) else ui.VERDE),
        (len(a_vencer), "vencem em 90 dias", ui.AMARELO if len(a_vencer) else ui.VERDE),
    ])
    st.caption("Passe o mouse num cartão para ver como é calculado.")

    if len(negativos):
        st.warning(f"⚠️ {len(negativos)} produto(s) estão com **saldo negativo** em algum local — "
                   "provavelmente faltou lançar uma entrada. Veja em 📦 Estoque.")

    st.divider()
    esq, dir_ = st.columns([3, 2])

    with esq:
        st.subheader("Consumo mensal (últimos 12 meses)")
        inicio = (date.today().replace(day=1) - pd.DateOffset(months=11)).date()
        c12 = db.consumo(inicio, date.today())
        if c12.empty:
            st.caption("Sem saídas no período.")
        else:
            c12["mes"] = c12["data"].dt.to_period("M").dt.to_timestamp()
            c12["classe"] = c12["classe"].fillna("Sem classe")
            from ..paginas.relatorios import unidades_de
            unidade = st.radio("Unidade", unidades_de(c12), horizontal=True, key="painel_un",
                               help="Cada unidade (litros, quilos, doses...) é somada separadamente.")
            g = c12[c12["unidade"] == unidade].groupby(["mes", "classe"], as_index=False)["consumo"].sum()
            g["mes"] = g["mes"].map(ui.rotulo_mes)  # já vem em ordem de data
            fig = px.bar(g, x="mes", y="consumo", color="classe", color_discrete_map=ui.COR_CLASSE,
                         labels={"mes": "", "consumo": unidade, "classe": "Classe"})
            fig.update_layout(separators=",.", height=380, margin=dict(t=10, b=10), legend=dict(orientation="h", y=-0.2))
            st.plotly_chart(fig, width="stretch")

    with dir_:
        st.subheader("Mais usados (90 dias)")
        c90 = db.consumo(date.today() - timedelta(days=90), date.today())
        if c90.empty:
            st.caption("Sem saídas nos últimos 90 dias.")
        else:
            top = (c90.groupby(["produto", "unidade"], as_index=False)["consumo"].sum()
                   .sort_values("consumo", ascending=False).head(10))
            top["Quantidade"] = [fmt_qtd(q, u) for q, u in zip(top["consumo"], top["unidade"])]
            st.dataframe(top[["produto", "Quantidade"]].rename(columns={"produto": "Produto"}),
                         hide_index=True, width="stretch")

    st.divider()
    a, b = st.columns(2)
    with a:
        st.subheader("🔻 Abaixo do estoque mínimo")
        if abaixo.empty:
            st.caption("Nenhum produto abaixo do mínimo (ou nenhum mínimo definido).")
        else:
            t = abaixo.assign(
                Saldo=[fmt_qtd(s, u) for s, u in zip(abaixo["saldo"], abaixo["unidade"])],
                Mínimo=[fmt_qtd(s, u) for s, u in zip(abaixo["estoque_minimo"], abaixo["unidade"])],
            )
            st.dataframe(t[["produto", "classe", "Saldo", "Mínimo"]], hide_index=True, width="stretch")
    with b:
        st.subheader("⏰ Validades críticas")
        crit = pd.concat([vencidos, a_vencer]).drop_duplicates("id")
        if crit.empty:
            st.caption("Nenhum produto vencido ou vencendo nos próximos 90 dias.")
        else:
            crit = crit.assign(Situação=[ui.status_validade(v, o) for v, o in zip(crit["validade"], crit["validade_obs"])])
            crit = crit.sort_values("validade", na_position="first")
            st.dataframe(crit[["produto", "local", "validade", "Situação"]], hide_index=True, width="stretch",
                         column_config={"validade": st.column_config.DateColumn("Validade", format="DD/MM/YYYY")})

    st.subheader("Últimas movimentações")
    lancamentos.lista(db.movimentos().head(12), "painel_ult", altura=300,
                      colunas=["id", "data", "Tipo", "produto", "quantidade", "unidade", "local", "fazenda",
                               "funcionario", "usuario"])
