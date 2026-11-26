# =================================================================
# PAGES/PG_DASHBOARD.PY
# =================================================================
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime
import db
from theme_web import get_theme, cabecalho, kpis, layout_grafico, rgba
from export_utils import botoes_download, fmt_brl, numero_br
from periodo import filtro_periodo
from etl_web import km_por_litro


def render():
    t = get_theme()

    cabecalho("Dashboard Central",
              "Visão consolidada · use os filtros para ajustar o período", icon="space_dashboard")

    data_ini, data_fim = filtro_periodo(
        "dash", {"7d": 7, "30d": 30, "90d": 90, "1ano": 365, "Tudo": None},
        [1.4,1.4,.6,.6,.6,.6,.7])

    df = db.get_registros(data_ini=str(data_ini), data_fim=str(data_fim), limit=db.LIMITE_RELATORIOS)
    if df.empty:
        st.info("Nenhum registro no período."); return
    df = df.dropna(subset=["data"])

    # Filtro por Frota / Centro de Custo (Opção 2)
    df_veic = db.get_veiculos()
    frotas_disp = sorted(df_veic["frota"].dropna().unique().tolist()) if not df_veic.empty and "frota" in df_veic.columns else []
    frotas_disp = [f for f in frotas_disp if f and f not in ("S/F", "")]
    if frotas_disp:
        c_f1, _ = st.columns([2, 4])
        with c_f1:
            frota_sel = st.selectbox(":material/domain: Filtrar por Frota", ["Todas as frotas"] + frotas_disp, key="dash_frota_sel")
        if frota_sel != "Todas as frotas":
            placas_frota = df_veic[df_veic["frota"] == frota_sel]["placa"].tolist()
            df = df[df["placa"].isin(placas_frota)]
            if df.empty:
                st.info("Nenhum registro para esta frota no período."); return

    # ── Downloads ─────────────────────────────────────────────────
    df_exp = df[["data_fmt","placa","produto","responsavel","valor","quantidade","horimetro","categoria"]].copy()
    df_exp.columns = ["Data","Placa","Produto","Condutor","Valor R$","Litros","Horímetro","Categoria"]

    resumo = df.groupby("placa").agg(total=("valor","sum"),litros=("quantidade","sum"),n=("valor","count")).reset_index()
    resumo.columns = ["Placa","Total R$","Litros","Registros"]

    monthly_exp = df.groupby(df["data"].dt.to_period("M"))["valor"].sum().reset_index()
    monthly_exp["data"] = monthly_exp["data"].astype(str)
    monthly_exp.columns = ["Mês","Total R$"]

    botoes_download(st, df_exp, "dashboard",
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

    # Botão de Envio via WhatsApp Web
    from export_utils import botao_whatsapp
    msg_zap = (
        f"🚛 *KITAGAWA — Resumo da Frota*\n"
        f"Período: {data_ini.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')}\n"
        f"💰 Investimento Total: {fmt_brl(total_val)}\n"
        f"⛽ Volume Abastecido: {numero_br(total_vol, 2)} L\n"
        f"🔧 Manutenção: {fmt_brl(manut)}\n"
        f"🚗 Veículos Ativos: {df['placa'].nunique()}"
    )
    st.markdown(botao_whatsapp(msg_zap, "Enviar Resumo no WhatsApp"), unsafe_allow_html=True)

    # ── Alertas Automáticos de Manutenção Preventiva (Opção 2) ──
    try:
        df_v = db.get_veiculos()
        if not df_v.empty and "horimetro_atual" in df_v.columns:
            alerta_veics = df_v[df_v["horimetro_atual"] > 1000] # Exemplo de regra para manutenção
            if not alerta_veics.empty:
                placas_alerta = ", ".join(alerta_veics["placa"].tolist())
                st.warning(f"**Alerta de Manutenção Preventiva / Troca de Óleo:** Os seguintes veículos atingiram alta quilometragem/horímetro e requerem inspeção: **{placas_alerta}**.", icon=":material/build_circle:")
    except Exception:
        pass

    # ── Alertas de Anomalias de Consumo (Opção 3) ──────────────────
    try:
        from etl_web import detectar_anomalias_consumo
        anomalias = detectar_anomalias_consumo(df)
        if not anomalias.empty:
            st.error(f"**Alerta de Auditoria — Anomalias de Consumo Detectadas:** {len(anomalias)} lançamento(s) de abastecimento apresentam custos ou volumes 40% acima da média histórica do respectivo veículo. Verifique na aba de Registros.", icon=":material/gpp_bad:")
    except Exception:
        pass

    # ── Alertas de Horímetro Inconsistente (Sugestão 1) ──
    try:
        from etl_web import detectar_anomalias_horimetro
        anom_hor = detectar_anomalias_horimetro(df)
        if not anom_hor.empty:
            st.error(f"**Alerta de Integridade — Horímetros Inconsistentes:** {len(anom_hor)} lançamento(s) possuem leitura de horímetro regressiva ou salto irreal (> 5.000 unidades). Verifique na aba de Registros.", icon=":material/speed:")
    except Exception:
        pass

    # ── Monitoramento Ambiental de Arla 32 ──
    try:
        diesel_vol = df[df["produto"].str.contains("DIESEL", na=False)]["quantidade"].sum()
        arla_vol = df[df["produto"].str.contains("ARLA", na=False)]["quantidade"].sum()
        if diesel_vol > 500 and (arla_vol / diesel_vol < 0.01):
            st.warning(f"**Alerta Ambiental / Arla 32:** Alto consumo de Diesel ({numero_br(diesel_vol, 1)} L) com baixo volume de Arla 32 registrado ({numero_br(arla_vol, 1)} L). Verifique se os abastecimentos de Arla estão sendo lançados corretamente.", icon=":material/eco:")
    except Exception:
        pass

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

    # ── Histórico de Preços do Combustível (Inflação do Diesel/Combustíveis) ──
    abast_preco = df[(df["categoria"] == "ABASTECIMENTO") & (df["quantidade"] > 0)].copy()
    if not abast_preco.empty:
        abast_preco["mes"] = abast_preco["data"].dt.to_period("M").dt.to_timestamp()
        preco_mes = abast_preco.groupby(["mes", "produto"]).agg(
            total_val=("valor", "sum"), total_qtd=("quantidade", "sum")
        ).reset_index()
        preco_mes["preco_medio"] = preco_mes["total_val"] / preco_mes["total_qtd"]
        
        fig_preco = go.Figure()
        cores_prod = [t["C_ACCENT"], t["C_SUCCESS"], t["C_WARNING"], t["C_DANGER"]]
        for i, prod in enumerate(preco_mes["produto"].unique()):
            df_p = preco_mes[preco_mes["produto"] == prod]
            fig_preco.add_trace(go.Scatter(
                x=df_p["mes"], y=df_p["preco_medio"], name=prod,
                mode="lines+markers", line=dict(width=2.5, color=cores_prod[i % len(cores_prod)]),
                hovertemplate="%{x|%m/%Y}<br>%{text}: <b>R$ %{y:,.3f}/L</b><extra></extra>",
                text=[prod]*len(df_p)))
        layout_grafico(fig_preco, t, "Evolução do preço médio por litro de combustível (R$/L)")
        fig_preco.update_yaxes(tickprefix="R$ ")
        fig_preco.update_xaxes(tickformat="%m/%Y")
        st.plotly_chart(fig_preco, width="stretch", theme=None)
