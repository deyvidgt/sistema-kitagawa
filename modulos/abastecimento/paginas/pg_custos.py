# =================================================================
# PAGES/PG_CUSTOS.PY
# =================================================================
import streamlit as st
import pandas as pd
import db
from theme_web import get_theme, cabecalho, kpis
from periodo import filtro_periodo
from export_utils import botoes_download, fmt_brl, tabela_br


def render():
    t = get_theme()

    cabecalho("Centro de Custos", "Manutenção e despesas por veículo", icon="payments")

    data_ini, data_fim = filtro_periodo(
        "cust", {"30d": 30, "90d": 90, "1ano": 365, "Tudo": None},
        [1.4,1.4,.6,.6,.6,.8])

    df = db.get_registros(data_ini=str(data_ini), data_fim=str(data_fim), limit=db.LIMITE_RELATORIOS)
    df = df.dropna(subset=["data"]) if not df.empty else df

    if df.empty:
        st.warning("Nenhum registro no período selecionado."); return

    st.caption(f":material/calendar_month: {data_ini.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')} · {len(df)} registros")

    # ── KPIs ─────────────────────────────────────────────────────
    cats = df.groupby("categoria")["valor"].agg(["sum","count"]).reset_index()
    cores = {"ABASTECIMENTO": t["C_ACCENT"], "MANUTENÇÃO": t["C_DANGER"]}
    kpis([(":material/payments: Total", fmt_brl(df["valor"].sum()), f"{len(df)} registros", t["C_WARNING"])] +
         [(row["categoria"], fmt_brl(row["sum"]), f"{int(row['count'])} registros",
           cores.get(row["categoria"], t["C_MUTED"]))
          for _, row in cats.iterrows()])

    # ── Downloads ─────────────────────────────────────────────────
    resumo_cat = df.groupby("categoria").agg(
        total=("valor","sum"),registros=("valor","count"),
        media=("valor","mean")).reset_index()
    resumo_cat.columns = ["Categoria","Total R$","Registros","Média R$"]

    por_placa = df.groupby(["placa","categoria"])["valor"].sum().unstack(fill_value=0).reset_index()

    det = df[["data_fmt","produto","placa","categoria","valor","quantidade","responsavel"]].copy()
    det.columns = ["Data","Produto","Placa","Categoria","Valor R$","Litros","Responsável"]

    df2 = df.copy()
    df2["mes"] = df2["data"].dt.to_period("M").astype(str)
    mensal = df2.groupby(["mes","categoria"])["valor"].sum().unstack(fill_value=0).reset_index()

    botoes_download(st, resumo_cat, "custos",
        f"CENTRO DE CUSTOS — {data_ini.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')}",
        colunas_pdf=["Categoria","Total R$","Registros","Média R$"],
        sheets_excel={"Resumo":resumo_cat,"Por Veículo":por_placa,"Detalhes":det,"Mensal":mensal})

    from export_utils import botao_whatsapp
    msg_cust = (
        f"💳 *KITAGAWA — Centro de Custos*\n"
        f"Período: {data_ini.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')}\n"
        f"💰 Total Geral: {fmt_brl(df['valor'].sum())}\n"
        f"📊 Lançamentos: {len(df)}"
    )
    st.markdown(botao_whatsapp(msg_cust, "Enviar Centro de Custos no WhatsApp"), unsafe_allow_html=True)

    st.divider()

    c1,c2 = st.columns([2,4])
    cat_f   = c1.selectbox("Categoria", ["Todas"]+df["categoria"].dropna().unique().tolist())
    placa_f = c2.text_input("Placa", placeholder="ex: ABC1234")

    df_show = det.copy()
    if cat_f != "Todas":
        df_show = df_show[df_show["Categoria"]==cat_f]
    if placa_f:
        df_show = df_show[df_show["Placa"].str.contains(placa_f.upper(),na=False)]

    df_show = df_show.assign(Data=pd.to_datetime(df_show["Data"], format="%d/%m/%Y"))
    st.dataframe(tabela_br(df_show, moeda=["Valor R$"], litros=["Litros"]),
                 width="stretch", hide_index=True,
                 column_config={"Data": st.column_config.DateColumn("Data", format="DD/MM/YYYY")})
