# =================================================================
# PAGES/PG_FROTA.PY
# =================================================================
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime
import db
from theme_web import get_theme, cabecalho, kpis, layout_grafico
from export_utils import (botoes_download, fmt_brl, numero_br, tabela_br,
                          df_to_pdf, df_to_excel_multi)
from etl_web import km_por_litro
from periodo import filtro_periodo

COLS_RESUMO = {
    "Último": st.column_config.DateColumn("Último", format="DD/MM/YYYY"),
    "% do Custo": st.column_config.ProgressColumn("% do Custo", format="%.1f%%",
                                                  min_value=0, max_value=100),
}


def _detalhes_veiculo(v: pd.DataFrame) -> pd.DataFrame:
    """Lançamentos do veículo, do mais antigo ao mais novo, com números de verdade
    (o PDF/Excel formatam e somam)."""
    d = v.sort_values("data")[["data_fmt", "produto", "categoria", "valor", "quantidade",
                               "horimetro", "responsavel"]].copy()
    d.columns = ["Data", "Produto", "Categoria", "Valor R$", "Litros", "Horímetro", "Condutor"]
    d["Categoria"] = d["Categoria"].str.capitalize()
    return d


def _pdf_veiculo(v, r, data_ini, data_fim) -> bytes:
    titulo = f"VEÍCULO {r['Placa']}" + (f" — {r['Modelo']}" if r["Modelo"] != "—" else "")
    if r["Tipo"] != "—":
        titulo += f" ({r['Tipo']})"
    resumo = (f"Período {data_ini.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')} · "
              f"Custo total {fmt_brl(r['Custo Total'])} · "
              f"Abastecimento {fmt_brl(r['Abastecimento'])} · "
              f"Manutenção {fmt_brl(r['Manutenção'])} · "
              f"{numero_br(r['Litros'], 2)} L · "
              f"Preço médio {fmt_brl(r['R$ / Litro'], 3)}/L · "
              f"Consumo {numero_br(r['km/L']) + ' km/L' if r['km/L'] else '—'} · "
              f"{r['Registros']} lançamentos · gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    return df_to_pdf(_detalhes_veiculo(v), titulo, subtitulo=resumo)


def _excel_veiculo(v) -> bytes:
    return df_to_excel_multi({"Lançamentos": _detalhes_veiculo(v)})


def render():
    t = get_theme()

    cabecalho("Gestão de Frota", "Custos, consumo e histórico por veículo", icon="local_shipping")

    data_ini, data_fim = filtro_periodo(
        "frota", {"30d": 30, "90d": 90, "1ano": 365, "Tudo": None},
        [1.4,1.4,.6,.6,.6,.8])

    # Dados cadastrais dos veículos
    df_veic = db.get_veiculos()
    veic_info = {}
    if not df_veic.empty:
        for _, row in df_veic.iterrows():
            veic_info[row["placa"]] = {
                "modelo": row.get("modelo") or "",
                "tipo":   row.get("tipo")   or "",
                "status": row.get("status") or "",
            }

    df = db.get_registros(data_ini=str(data_ini), data_fim=str(data_fim), limit=db.LIMITE_RELATORIOS)
    if df.empty:
        st.warning("Nenhum registro no período selecionado."); return
    df = df.dropna(subset=["data"])

    # Filtro por Frota / Centro de Custo (Opção 2)
    frotas_disp = sorted(df_veic["frota"].dropna().unique().tolist()) if not df_veic.empty and "frota" in df_veic.columns else []
    frotas_disp = [f for f in frotas_disp if f and f not in ("S/F", "")]
    if frotas_disp:
        c_f1, _ = st.columns([2, 4])
        with c_f1:
            frota_sel = st.selectbox(":material/domain: Filtrar por Frota", ["Todas as frotas"] + frotas_disp, key="frota_frota_sel")
        if frota_sel != "Todas as frotas":
            placas_frota = df_veic[df_veic["frota"] == frota_sel]["placa"].tolist()
            df = df[df["placa"].isin(placas_frota)]
            if df.empty:
                st.warning("Nenhum registro para esta frota no período."); return

    def label_veiculo(placa):
        modelo = veic_info.get(placa, {}).get("modelo", "")
        return f"{placa} — {modelo}" if modelo else placa

    placas_disp = sorted(df["placa"].dropna().unique().tolist())
    placa_map   = {label_veiculo(p): p for p in placas_disp}
    sel_label   = st.selectbox(":material/search: Filtrar por veículo",
                               ["Todos os veículos"] + list(placa_map), key="frota_placa")
    placa_sel   = placa_map.get(sel_label)
    if placa_sel:
        df = df[df["placa"] == placa_sel]
    if df.empty:
        st.warning("Nenhum registro no período selecionado."); return

    # ── Resumo por veículo ─────────────────────────────────────────
    custo_geral = df["valor"].sum()
    resumo = []
    for placa, v in df.groupby("placa"):
        info  = veic_info.get(placa, {})
        ab    = v[v["categoria"] == "ABASTECIMENTO"]
        ltrs  = ab["quantidade"].sum()
        frota = v["frota"].dropna()
        frota = frota[~frota.isin(["MANUAL", "S/F", ""])]
        resumo.append({
            "Placa":         placa,
            "Modelo":        info.get("modelo") or "—",
            "Tipo":          info.get("tipo") or "—",
            "Frota":         frota.mode().iloc[0] if not frota.empty else "—",
            "Registros":     len(v),
            "Custo Total":   round(v["valor"].sum(), 2),
            "Abastecimento": round(ab["valor"].sum(), 2),
            "Manutenção":    round(v[v["categoria"] == "MANUTENÇÃO"]["valor"].sum(), 2),
            "Litros":        round(ltrs, 2),
            "R$ / Litro":    round(ab["valor"].sum() / ltrs, 3) if ltrs > 0 else 0.0,
            "km/L":          round(km_por_litro(v), 2),
            "Último":        v["data"].max().strftime("%d/%m/%Y"),
            "% do Custo":    round(v["valor"].sum() / custo_geral * 100, 1) if custo_geral else 0,
        })
    df_res = pd.DataFrame(resumo).sort_values("Custo Total", ascending=False)

    # ── KPIs ──────────────────────────────────────────────────────
    kml_validos = df_res[df_res["km/L"] > 0]["km/L"]
    mais_caro   = df_res.iloc[0]
    kpis([
        (":material/local_shipping: Veículos", str(len(df_res)), f"{len(df)} lançamentos", t["C_ACCENT"]),
        (":material/payments: Custo total", fmt_brl(custo_geral),
         f"média {fmt_brl(custo_geral / len(df_res))} por veículo", t["C_WARNING"]),
        (":material/water_drop: Litros", f"{numero_br(df_res['Litros'].sum(), 2)} L", "combustível", t["C_SUCCESS"]),
        (":material/trending_up: km/L médio", numero_br(kml_validos.mean()) if not kml_validos.empty else "—",
         f"{len(kml_validos)} veículo(s) com leitura", t["C_SUCCESS"]),
        (":material/arrow_upward: Maior custo", mais_caro["Placa"], fmt_brl(mais_caro["Custo Total"]), t["C_DANGER"]),
    ])

    # ── Downloads ─────────────────────────────────────────────────
    det = df[["data_fmt","placa","produto","responsavel",
              "valor","quantidade","horimetro","categoria"]].copy()
    det.columns = ["Data","Placa","Produto","Condutor",
                   "Valor R$","Litros","Horímetro","Categoria"]
    sheets = {"Resumo": df_res, "Detalhes": det}
    botoes_download(st, df_res, "frota",
        f"GESTÃO DE FROTA — {data_ini.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')}",
        colunas_pdf=["Placa","Modelo","Registros","Custo Total","Litros","R$ / Litro","km/L"],
        sheets_excel=sheets)

    aba_res, aba_graf, aba_veic = st.tabs([":material/receipt_long: Resumo", ":material/space_dashboard: Gráficos", ":material/local_shipping: Por veículo"])

    with aba_res:
        st.dataframe(
            tabela_br(df_res, moeda=["Custo Total", "Abastecimento", "Manutenção"],
                      litros=["Litros"], decimais=["km/L"]).assign(**{
                "R$ / Litro": df_res["R$ / Litro"].map(lambda v: fmt_brl(v, 3) if v else "—"),
                "Último": pd.to_datetime(df_res["Último"], format="%d/%m/%Y")}),
            width="stretch", hide_index=True, column_config=COLS_RESUMO,
            height=min(36 * (len(df_res) + 1) + 3, 600))
        st.caption("Ordenado pelo maior custo. "
                   "km/L considera só abastecimentos com leitura de horímetro.")

    with aba_graf:
        top = df_res.head(15).iloc[::-1]
        fig = go.Figure()
        fig.add_trace(go.Bar(y=top["Placa"], x=top["Abastecimento"], name="Abastecimento",
                             orientation="h", marker_color=t["C_ACCENT"],
                             hovertemplate="%{y}<br>R$ %{x:,.2f}<extra>Abastecimento</extra>"))
        fig.add_trace(go.Bar(y=top["Placa"], x=top["Manutenção"], name="Manutenção",
                             orientation="h", marker_color=t["C_DANGER"],
                             hovertemplate="%{y}<br>R$ %{x:,.2f}<extra>Manutenção</extra>"))
        layout_grafico(fig, t, "Custo por veículo (15 maiores)",
                       altura=max(320, 28 * len(top) + 90))
        fig.update_layout(barmode="stack")
        fig.update_xaxes(tickprefix="R$ ")
        st.plotly_chart(fig, width="stretch", theme=None)

        # Gráfico de Eficiência (km/L ou Horas/L) — Opção 1
        df_ef = df_res[df_res["km/L"] > 0].sort_values("km/L", ascending=True)
        if not df_ef.empty:
            fig_ef = go.Figure(go.Bar(y=df_ef["Placa"], x=df_ef["km/L"], orientation="h",
                                      marker_color=t["C_SUCCESS"],
                                      hovertemplate="%{y}<br>%{x:,.2f} km/L<extra>Eficiência</extra>"))
            layout_grafico(fig_ef, t, "Eficiência da Frota (km/L ou Horas/L)")
            st.plotly_chart(fig_ef, width="stretch", theme=None)

        mensal = df.groupby(df["data"].dt.to_period("M")).agg(
            valor=("valor", "sum"), litros=("quantidade", "sum")).reset_index()
        mensal["data"] = mensal["data"].dt.to_timestamp()
        fig2 = go.Figure()
        fig2.add_trace(go.Bar(x=mensal["data"], y=mensal["valor"], name="Custo",
                              marker_color=t["C_ACCENT"],
                              hovertemplate="%{x|%m/%Y}<br>R$ %{y:,.2f}<extra></extra>"))
        fig2.add_trace(go.Scatter(x=mensal["data"], y=mensal["litros"], name="Litros",
                                  yaxis="y2", mode="lines+markers",
                                  line=dict(color=t["C_WARNING"], width=2),
                                  hovertemplate="%{x|%m/%Y}<br>%{y:,.2f} L<extra></extra>"))
        layout_grafico(fig2, t, "Custo e litros por mês")
        fig2.update_layout(yaxis=dict(tickprefix="R$ "),
                           yaxis2=dict(overlaying="y", side="right", ticksuffix=" L",
                                       showgrid=False))
        fig2.update_xaxes(tickformat="%m/%Y")
        st.plotly_chart(fig2, width="stretch", theme=None)

    with aba_veic:
        for _, r in df_res.iterrows():
            placa = r["Placa"]
            v = df[df["placa"] == placa].sort_values("data", ascending=False)
            titulo = f":material/local_shipping: **{placa}**"
            if r["Modelo"] != "—":
                titulo += f" · {r['Modelo']}"
            titulo += (f" — {fmt_brl(r['Custo Total'])} · "
                       f"{numero_br(r['Litros'], 2)} L · "
                       f"{numero_br(r['km/L']) if r['km/L'] else '—'} km/L")

            with st.expander(titulo):
                kpis([
                    ("Custo total", fmt_brl(r["Custo Total"]), f"{r['Registros']} lançamentos",
                     t["C_ACCENT"]),
                    ("Abastecimento", fmt_brl(r["Abastecimento"]),
                     f"{fmt_brl(r['R$ / Litro'], 3)} por litro", t["C_SUCCESS"]),
                    ("Manutenção", fmt_brl(r["Manutenção"]), "", t["C_DANGER"]),
                    ("Consumo", f"{numero_br(r['km/L'])} km/L" if r["km/L"] else "—",
                     f"último lançamento {r['Último']}", t["C_WARNING"]),
                ])
                df_v = v[["data","produto","categoria","valor","quantidade",
                          "horimetro","responsavel"]].copy()
                df_v.columns = ["Data","Produto","Categoria","Valor","Litros",
                                "Horímetro","Condutor"]
                st.dataframe(
                    tabela_br(df_v, moeda=["Valor"], litros=["Litros"],
                              inteiros=["Horímetro"]),
                    width="stretch", hide_index=True,
                    column_config={
                        "Data": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                    })

                nome_arq = f"frota_{placa}"
                if r["Modelo"] != "—":
                    nome_arq += f"_{r['Modelo'].replace(' ', '_')}"
                nome_arq += f"_{datetime.now().strftime('%Y%m%d')}"
                # Os arquivos só são gerados no clique (a página monta todos os
                # veículos, mesmo com as caixas fechadas)
                b1, b2, _ = st.columns([1, 1, 3])
                b1.download_button(
                    "PDF do veículo", lambda v=v, r=r: _pdf_veiculo(v, r, data_ini, data_fim),
                    f"{nome_arq}.pdf", "application/pdf", key=f"pdf_{placa}",
                    icon=":material/picture_as_pdf:", type="primary", width="stretch",
                    on_click="ignore")
                b2.download_button(
                    "Excel do veículo",
                    lambda v=v: _excel_veiculo(v), f"{nome_arq}.xlsx", key=f"dl_{placa}",
                    icon=":material/table_view:", width="stretch", on_click="ignore")

                from export_utils import botao_whatsapp
                msg_v = (
                    f"🚗 *Veículo: {placa}* ({r['Modelo']})\n"
                    f"💰 Custo Total: {fmt_brl(r['Custo Total'])}\n"
                    f"⛽ Litros: {numero_br(r['Litros'], 2)} L\n"
                    f"🔧 Manutenção: {fmt_brl(r['Manutenção'])}"
                )
                st.markdown(botao_whatsapp(msg_v, f"Enviar Prontuário no WhatsApp"), unsafe_allow_html=True)
