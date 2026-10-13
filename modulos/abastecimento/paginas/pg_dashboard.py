# =================================================================
# PAGES/PG_DASHBOARD.PY
# =================================================================
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime
from .. import db
from ..theme_web import get_theme, cabecalho, kpis, layout_grafico, rgba
from ..export_utils import botoes_download, fmt_brl, numero_br
from ..periodo import filtro_periodo
from ..etl_web import km_por_litro


def render():
    t = get_theme()

    cabecalho("Dashboard Central",
              "Visão consolidada · use os filtros para ajustar o período", icon="space_dashboard")

    data_ini, data_fim, barra = filtro_periodo(
        "dash", {"7d": 7, "30d": 30, "90d": 90, "1ano": 365, "Tudo": None},
        [1.3,1.3,.55,.55,.55,.6,.6], exportar=True)

    df = db.get_registros(data_ini=str(data_ini), data_fim=str(data_fim), limit=db.LIMITE_RELATORIOS)
    if df.empty:
        st.info("Nenhum registro no período."); return
    df = df.dropna(subset=["data"])

    # ── Downloads ─────────────────────────────────────────────────
    df_exp = df[["data_fmt","placa","produto","responsavel","valor","quantidade","horimetro","categoria"]].copy()
    df_exp.columns = ["Data","Placa","Produto","Condutor","Valor R$","Litros","Horímetro","Categoria"]

    resumo = df.groupby("placa").agg(total=("valor","sum"),litros=("quantidade","sum"),n=("valor","count")).reset_index()
    resumo.columns = ["Placa","Total R$","Litros","Registros"]

    monthly_exp = df.groupby(df["data"].dt.to_period("M"))["valor"].sum().reset_index()
    monthly_exp["data"] = monthly_exp["data"].astype(str)
    monthly_exp.columns = ["Mês","Total R$"]

    botoes_download(barra, df_exp, "dashboard", compacto=True, titulo_pdf=
        f"DASHBOARD KITAGAWA | {data_ini.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')}",
        colunas_pdf=["Data","Placa","Produto","Valor R$","Litros","Categoria"],
        sheets_excel={"Registros":df_exp,"Por Veículo":resumo,"Mensal":monthly_exp})

    # ── KPIs ─────────────────────────────────────────────────────
    abast     = df[df["categoria"] == "ABASTECIMENTO"]
    total_val = df["valor"].sum()
    total_vol = abast["quantidade"].sum()
    media_pl  = abast["valor"].sum() / total_vol if total_vol > 0 else 0
    manut     = df[df["categoria"] == "MANUTENÇÃO"]["valor"].sum()

    # Compara mês/ano atual com o mês anterior (antes juntava todos os anos)
    mes_atual = pd.Period(datetime.now(), freq="M")
    periodos  = df["data"].dt.to_period("M")
    mes_a = df[periodos == mes_atual]["valor"].sum()
    mes_b = df[periodos == mes_atual - 1]["valor"].sum()
    if mes_b > 0:
        var = (mes_a - mes_b) / mes_b * 100
        delta, classe = f"{'▲' if var >= 0 else '▼'} {numero_br(abs(var), 1)}% vs mês anterior", (
            "up" if var >= 0 else "down")
    else:
        delta, classe = f"Este mês: {fmt_brl(mes_a)}", ""

    kpis([
        (":material/payments: Investimento total", fmt_brl(total_val), delta, t["C_ACCENT"], classe),
        (":material/water_drop: Volume abastecido", f"{numero_br(total_vol, 2)} L",
         f"{len(abast)} abastecimentos", t["C_SUCCESS"]),
        (":material/trending_up: Preço médio / litro", fmt_brl(media_pl), "somente combustível", t["C_WARNING"]),
        (":material/build: Manutenção", fmt_brl(manut),
         f"{manut / total_val * 100:.0f}% do total" if total_val else "", t["C_DANGER"]),
        (":material/local_shipping: Frota ativa", f"{df['placa'].nunique()} veículos",
         f"{len(df)} lançamentos", t["C_MUTED"]),
    ])

    hover_brl = "%{x}<br><b>R$ %{y:,.2f}</b><extra></extra>"

    # ── Evolução mensal + categorias ──────────────────────────────
    col_a, col_b = st.columns([2.2, 1])
    with col_a:
        m = df.groupby(df["data"].dt.to_period("M"))["valor"].sum().reset_index()
        m["data"] = m["data"].dt.to_timestamp()
        fig1 = go.Figure(go.Scatter(
            x=m["data"], y=m["valor"], fill="tozeroy",
            fillcolor=rgba(t["C_ACCENT"], .15),
            line=dict(color=t["C_ACCENT"], width=2.5, shape="spline"),
            mode="lines+markers", marker=dict(size=7),
            hovertemplate="%{x|%m/%Y}<br><b>R$ %{y:,.2f}</b><extra></extra>"))
        layout_grafico(fig1, t, "Evolução financeira mensal")
        fig1.update_yaxes(tickprefix="R$ ")
        fig1.update_xaxes(tickformat="%m/%Y")
        st.plotly_chart(fig1, width="stretch", theme=None)
    with col_b:
        cat = df.groupby("categoria")["valor"].sum().reset_index()
        fig2 = go.Figure(go.Pie(
            labels=cat["categoria"], values=cat["valor"], hole=.6,
            marker=dict(colors=[t["C_ACCENT"], t["C_DANGER"], t["C_WARNING"], t["C_SUCCESS"]]),
            textinfo="percent", textposition="outside", textfont=dict(color=t["C_TEXT"]),
            hovertemplate="%{label}<br><b>R$ %{value:,.2f}</b><extra></extra>"))
        layout_grafico(fig2, t, "Por categoria")
        fig2.update_layout(showlegend=True,
            legend=dict(orientation="h", y=-0.1, x=0.5, xanchor="center", yanchor="top"),
            annotations=[dict(text=f"<b>{fmt_brl(total_val)}</b>", showarrow=False,
                              font=dict(color=t["C_TEXT"], size=12))])
        st.plotly_chart(fig2, width="stretch", theme=None)

    # ── Top veículos + custo mensal empilhado ─────────────────────
    col_c, col_d = st.columns(2)
    with col_c:
        top10 = df.groupby("placa")["valor"].sum().sort_values().tail(10).reset_index()
        cores = [t["C_DANGER"] if v == top10["valor"].max() else t["C_ACCENT"]
                 for v in top10["valor"]]
        fig3 = go.Figure(go.Bar(
            x=top10["valor"], y=top10["placa"], orientation="h", marker_color=cores,
            text=[fmt_brl(v) for v in top10["valor"]], textposition="auto",
            textfont=dict(size=10),
            hovertemplate="%{y}<br><b>R$ %{x:,.2f}</b><extra></extra>"))
        layout_grafico(fig3, t, "Top 10 veículos por custo", altura=380)
        fig3.update_xaxes(tickprefix="R$ ")
        st.plotly_chart(fig3, width="stretch", theme=None)
    with col_d:
        dp = df.groupby([df["data"].dt.to_period("M"), "categoria"])["valor"].sum().unstack(fill_value=0)
        dp.index = dp.index.to_timestamp()
        fig5 = go.Figure()
        for cn, cc in [("ABASTECIMENTO", t["C_ACCENT"]), ("MANUTENÇÃO", t["C_DANGER"])]:
            if cn in dp.columns:
                fig5.add_trace(go.Bar(x=dp.index, y=dp[cn], name=cn.title(),
                    marker_color=cc, hovertemplate=hover_brl))
        layout_grafico(fig5, t, "Custo mensal por categoria", altura=380)
        fig5.update_layout(barmode="stack")
        fig5.update_yaxes(tickprefix="R$ ")
        fig5.update_xaxes(tickformat="%m/%Y")
        st.plotly_chart(fig5, width="stretch", theme=None)

    # ── Eficiência ────────────────────────────────────────────────
    medias = [{"placa": p, "kml": round(km_por_litro(v), 2)}
              for p, v in abast.groupby("placa")]
    medias = [m for m in medias if m["kml"] > 0]
    if medias:
        dk  = pd.DataFrame(medias).sort_values("kml", ascending=False).head(15)
        med = dk["kml"].median()
        fig4 = go.Figure(go.Bar(
            x=dk["placa"], y=dk["kml"],
            marker_color=[t["C_SUCCESS"] if v >= med else t["C_WARNING"] for v in dk["kml"]],
            text=[numero_br(v) for v in dk["kml"]], textposition="outside",
            textfont=dict(color=t["C_TEXT"], size=10),
            hovertemplate="%{x}<br><b>%{y:,.2f} km/L</b><extra></extra>"))
        fig4.add_hline(y=med, line_dash="dot", line_color=t["C_MUTED"],
                       annotation_text=f"mediana {numero_br(med)}",
                       annotation_font_color=t["C_MUTED"])
        layout_grafico(fig4, t, "Eficiência por veículo (km/L) — verde: acima da mediana")
        fig4.update_yaxes(title="km/L")
        st.plotly_chart(fig4, width="stretch", theme=None)
