from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st

from .. import db
from .. import ui
from ..utils import CLASSES, fmt_qtd


def _safras(primeiro_ano: int):
    """Safra de cana/grãos: 1º de abril a 31 de março."""
    hoje = date.today()
    atual = hoje.year if hoje.month >= 4 else hoje.year - 1
    return {f"Safra {a % 100:02d}/{(a + 1) % 100:02d}": (date(a, 4, 1), date(a + 1, 3, 31))
            for a in range(atual, primeiro_ano - 1, -1)}


def pagina():
    st.title("📈 Relatórios de consumo")
    st.caption("Consumo = saídas para fazendas − devoluções. Inclui o histórico importado da planilha.")

    primeira = db.escalar("SELECT MIN(data) FROM movimentos WHERE tipo = 'SAIDA'") or date.today().isoformat()
    hoje = date.today()
    atalhos = {
        "Este mês": (hoje.replace(day=1), hoje),
        "Últimos 3 meses": ((pd.Timestamp(hoje) - pd.DateOffset(months=3)).date(), hoje),
        "Últimos 12 meses": ((pd.Timestamp(hoje) - pd.DateOffset(months=12)).date(), hoje),
        f"Ano {hoje.year}": (date(hoje.year, 1, 1), hoje),
        **_safras(int(primeira[:4])),
        "Tudo": (date.fromisoformat(primeira[:10]), hoje),
        "Personalizado": None,
    }
    c1, c2 = st.columns([1, 2])
    escolha = c1.selectbox("Período", list(atalhos), index=2)
    if atalhos[escolha] is None:
        p = c2.date_input("Datas", (hoje.replace(day=1), hoje), format="DD/MM/YYYY")
        inicio, fim = (p[0], p[-1]) if isinstance(p, tuple) and p else (hoje, hoje)
    else:
        inicio, fim = atalhos[escolha]
        c2.markdown(f"<br>{inicio:%d/%m/%Y} a {fim:%d/%m/%Y}", unsafe_allow_html=True)

    perdas_ajustes(inicio, fim)
    df = db.consumo(inicio, fim)
    c1, c2, c3 = st.columns(3)
    fz = c1.multiselect("Fazendas", sorted(df["fazenda"].dropna().unique()), placeholder="Todas")
    cl = c2.multiselect("Classes", CLASSES + ["Sem classe"], placeholder="Todas")
    pr = c3.multiselect("Produtos", sorted(df["produto"].unique()), placeholder="Todos")
    df["classe"] = df["classe"].fillna("Sem classe")
    df["fazenda"] = df["fazenda"].fillna("(sem fazenda)")
    df["funcionario"] = df["funcionario"].fillna("(não informado)")
    if fz:
        df = df[df["fazenda"].isin(fz)]
    if cl:
        df = df[df["classe"].isin(cl)]
    if pr:
        df = df[df["produto"].isin(pr)]

    if df.empty:
        st.info("Nenhuma saída no período/filtros escolhidos.")
        return

    ui.cartoes([
        (int((df["tipo"] == "SAIDA").sum()), "lançamentos de saída"),
        (df["produto"].nunique(), "produtos diferentes"),
        (fmt_qtd(round(df.loc[df["unidade"] == "L", "consumo"].sum()), "L"), "total em litros"),
        (fmt_qtd(round(df.loc[df["unidade"] == "KG", "consumo"].sum()), "KG"), "total em quilos"),
    ], cor=ui.VERDE)

    abas = st.tabs(["Por produto", "Por fazenda", "Fazenda × produto", "Por classe", "Por mês", "Por funcionário"])

    with abas[0]:
        g = (df.groupby(["produto", "classe", "unidade"], as_index=False)
             .agg(consumo=("consumo", "sum"), saidas=("id", "count"))
             .sort_values("consumo", ascending=False))
        grafico_barras(g.head(25), "produto", "Top 25 produtos")
        tabela(g, {"produto": "Produto", "classe": "Classe", "unidade": "Un.", "consumo": "Consumo",
                   "saidas": "Nº saídas"})
        ui.botao_excel({"Por produto": g}, "consumo_por_produto", key="xl1")

    with abas[1]:
        g = por_unidade(df, "fazenda")
        grafico_barras(g.melt(id_vars="fazenda", var_name="unidade", value_name="consumo"), "fazenda", "Consumo por fazenda")
        tabela(g, {"fazenda": "Fazenda"})
        ui.botao_excel({"Por fazenda": g}, "consumo_por_fazenda", key="xl2")

    with abas[2]:
        piv = df.pivot_table(index=["produto", "unidade"], columns="fazenda", values="consumo", aggfunc="sum",
                             fill_value=0)
        piv["TOTAL"] = piv.sum(axis=1)
        piv = piv.sort_values("TOTAL", ascending=False).reset_index()
        st.dataframe(piv, hide_index=True, width="stretch", height=500,
                     column_config={c: st.column_config.NumberColumn() for c in piv.columns[2:]})
        ui.botao_excel({"Fazenda x produto": piv}, "consumo_fazenda_produto", key="xl3")

    with abas[3]:
        g = por_unidade(df, "classe")
        so_saidas = df[df["tipo"] == "SAIDA"]  # devoluções não contam como saída
        fig = px.pie(so_saidas.groupby("classe", as_index=False)["id"].count(), names="classe", values="id", hole=0.45,
                     color="classe", color_discrete_map=ui.COR_CLASSE, title="Nº de saídas por classe")
        fig.update_layout(separators=",.", height=380)
        st.plotly_chart(fig, width="stretch")
        tabela(g, {"classe": "Classe"})
        ui.botao_excel({"Por classe": g}, "consumo_por_classe", key="xl4")

    with abas[4]:
        df["mes"] = df["data"].dt.to_period("M").dt.to_timestamp()
        un = st.radio("Unidade", unidades_de(df), horizontal=True, key="rel_un")
        g = df[df["unidade"] == un].groupby(["mes", "classe"], as_index=False)["consumo"].sum()
        g["mes"] = g["mes"].map(ui.rotulo_mes)  # já vem em ordem de data
        fig = px.bar(g, x="mes", y="consumo", color="classe", color_discrete_map=ui.COR_CLASSE,
                     labels={"mes": "", "consumo": un, "classe": "Classe"})
        fig.update_layout(separators=",.", height=420, legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig, width="stretch")
        g2 = por_unidade(df, "mes").sort_values("mes", ascending=False)  # mais recente primeiro
        g2["mes"] = g2["mes"].map(ui.rotulo_mes)
        tabela(g2, {"mes": "Mês"})
        ui.botao_excel({"Por mês": g2}, "consumo_por_mes", key="xl5")

    with abas[5]:
        g = por_unidade(df, "funcionario")
        g["saidas"] = g["funcionario"].map(df[df["tipo"] == "SAIDA"].groupby("funcionario")["id"].count()).fillna(0)
        tabela(g, {"funcionario": "Funcionário", "saidas": "Nº saídas"})
        ui.botao_excel({"Por funcionário": g}, "consumo_por_funcionario", key="xl6")


def perdas_ajustes(inicio, fim):
    aj = db.movimentos(inicio, fim, tipos=["AJUSTE"])
    with st.expander(f"⚖️ Perdas, avarias e ajustes de inventário no período ({len(aj)} lançamento(s))"):
        if aj.empty:
            st.caption("Nenhum ajuste no período.")
            return
        aj["motivo"] = aj["motivo"].fillna("Não informado")
        g = (aj.groupby(["motivo", "unidade"], as_index=False)
             .agg(quantidade=("quantidade", "sum"), lancamentos=("id", "count")))
        st.dataframe(g, hide_index=True, width="stretch",
                     column_config={"motivo": "Motivo", "unidade": "Un.", "lancamentos": "Lançamentos",
                                    "quantidade": st.column_config.NumberColumn("Quantidade (− perda / + sobra)")})
        det = aj[["data", "motivo", "produto", "quantidade", "unidade", "local", "observacao", "usuario"]]
        st.dataframe(det, hide_index=True, width="stretch",
                     column_config={"data": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                                    "motivo": "Motivo", "produto": "Produto", "unidade": "Un.", "local": "Local",
                                    "observacao": "Observação", "usuario": "Lançado por"})
        ui.botao_excel({"Por motivo": g, "Detalhe": det}, "perdas_ajustes", key="xl_aj")


def unidades_de(df: pd.DataFrame) -> list[str]:
    """L e KG primeiro, depois as outras unidades que aparecem (UN, DOSE, BOMBONA...)."""
    presentes = [u for u in df["unidade"].dropna().unique()]
    return [u for u in ("L", "KG") if u in presentes] + sorted(u for u in presentes if u not in ("L", "KG"))


def por_unidade(df: pd.DataFrame, campo: str) -> pd.DataFrame:
    """Uma coluna por unidade (L, KG e as outras que existirem) — nenhum produto fica de fora."""
    g = df.pivot_table(index=campo, columns="unidade", values="consumo", aggfunc="sum", fill_value=0)
    for u in ("L", "KG"):
        if u not in g.columns:
            g[u] = 0.0
    g = g[["L", "KG"] + [u for u in unidades_de(df) if u not in ("L", "KG")]].reset_index()
    g.columns.name = None
    return g.sort_values(["L", "KG"], ascending=False)


def grafico_barras(g: pd.DataFrame, campo: str, titulo: str):
    cor = "classe" if "classe" in g.columns else "unidade"
    fig = px.bar(g, x="consumo", y=campo, color=cor, orientation="h", title=titulo,
                 color_discrete_map=ui.COR_CLASSE if cor == "classe" else None,
                 hover_data=["unidade"] if "unidade" in g.columns else None,
                 labels={"consumo": "Quantidade", campo: ""})
    fig.update_layout(separators=",.", height=max(320, 26 * g[campo].nunique() + 120), yaxis={"categoryorder": "total ascending"})
    st.plotly_chart(fig, width="stretch")


def tabela(g: pd.DataFrame, nomes: dict):
    # quantidades (colunas L, KG, DOSE... ou consumo) com separador brasileiro
    cfg = {c: st.column_config.NumberColumn(c) for c in g.columns
           if c not in nomes and c != "saidas" and pd.api.types.is_float_dtype(g[c])}
    cfg.update(nomes)
    if "consumo" in g.columns:
        cfg["consumo"] = st.column_config.NumberColumn("Consumo")
    st.dataframe(g, hide_index=True, width="stretch", column_config=cfg)
