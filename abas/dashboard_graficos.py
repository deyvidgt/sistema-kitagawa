# -*- coding: utf-8 -*-
import logging
import streamlit as st
import pandas as pd
from datetime import date, timedelta
from typing import Optional

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda, MESES_PT, DIAS_SEMANA_PT
    from utils.calculos import JORNADA_MENSAL
    from utils.download_utils import plotly_chart as _plotly_chart
    from utils.constantes_trabalhistas import FGTS_ALIQUOTA
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda, MESES_PT, DIAS_SEMANA_PT
    FGTS_ALIQUOTA = 0.08
    from calculos import JORNADA_MENSAL
    from download_utils import plotly_chart as _plotly_chart

try:
    from abas.dashboard_dados import (
        _dados_funcionarios, _dados_registros, _dados_escala,
        _dados_banco_horas, _dados_historico_12m,
    )
    # Constantes de cor e template: fonte em abas/dashboard_dados.py
    from abas.dashboard_dados import (
        _AZUL, _AZUL_MED, _AZUL_CLA, _VERDE, _LARANJA, _VERMELHO, _CINZA, _AMARELO,
        _CORES_STATUS, _PLOTLY_TEMPLATE,
    )
except ImportError:
    from dashboard_dados import (
        _dados_funcionarios, _dados_registros, _dados_escala,
        _dados_banco_horas, _dados_historico_12m,
    )
    from dashboard_dados import (
        _AZUL, _AZUL_MED, _AZUL_CLA, _VERDE, _LARANJA, _VERMELHO, _CINZA, _AMARELO,
        _CORES_STATUS, _PLOTLY_TEMPLATE,
    )


# go disponível como namespace para type hints (import real é lazy por função)
try:
    import plotly.graph_objects as go
except ImportError:
    go = None  # type: ignore[assignment]


def _importar_plotly():
    """Importa plotly de forma lazy — carregado só quando um gráfico é exibido."""
    import plotly.express as px
    import plotly.graph_objects as go
    try:
        from plotly.subplots import make_subplots
    except ImportError:
        make_subplots = None
    return px, go, make_subplots


logger = logging.getLogger(__name__)


def _plotly_layout(fig: go.Figure, title: str = "", height: int = 380) -> go.Figure:
    """Aplica tema padrão Kitagawa a qualquer figura Plotly."""
    fig.update_layout(
        template=_PLOTLY_TEMPLATE,
        height=height,
        title=dict(text=title, font=dict(size=14, color=_AZUL), x=0, xanchor="left"),
        margin=dict(t=45, b=30, l=10, r=10),
        font=dict(family="Arial, sans-serif", size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hoverlabel=dict(bgcolor="white", font_size=12),
    )
    return fig


def _enriquecer_registros(df_r: pd.DataFrame, df_f: pd.DataFrame) -> pd.DataFrame:
    """Junta registros com dados de funcionários (equipe, turno, salário)."""
    if df_r.empty or df_f.empty:
        return df_r
    df = df_r.copy()
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    df["mes"]  = df["data"].dt.to_period("M").astype(str)
    df["semana"] = df["data"].dt.isocalendar().week.astype(int)
    df["dia_semana_num"] = df["data"].dt.weekday          # 0=Seg
    dias_pt = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    df["dia_semana"] = df["dia_semana_num"].map(lambda x: dias_pt[x] if 0<=x<=6 else "?")
    df["extra_total"] = pd.to_numeric(df.get("extra_50",0), errors="coerce").fillna(0) \
                      + pd.to_numeric(df.get("extra_100",0), errors="coerce").fillna(0)
    # Só mescla colunas de df_f que ainda não existem em df_r,
    # evitando KeyError/colunas duplicadas _x/_y quando df_r já traz salario_base.
    _merge_cols = [c for c in ["equipe", "turno", "salario_base"] if c not in df.columns]
    if _merge_cols:
        df = df.merge(
            df_f[["nome"] + _merge_cols].drop_duplicates("nome"),
            on="nome", how="left",
        )
    # Garante colunas com defaults seguros mesmo que o merge não as tenha trazido
    for _col, _default in [("equipe", ""), ("turno", ""), ("salario_base", 0.0)]:
        if _col not in df.columns:
            df[_col] = _default
    # ✅ FIX: multiplicadores hardcoded substituídos por Config — fonte única de verdade.
    # Se PERCENTUAL_H1 ou PERCENTUAL_H2_H3 forem alterados em config.py, o custo
    # exibido no dashboard reflete automaticamente, sem divergência.
    try:
        from config import Config as _Cfg
        _mult_50  = _Cfg.finance.PERCENTUAL_H1       # 1.5
        _mult_100 = _Cfg.finance.PERCENTUAL_H2_H3    # 2.0
    except Exception:
        _mult_50, _mult_100 = 1.5, 2.0

    df["valor_hora"] = (pd.to_numeric(df["salario_base"], errors="coerce").fillna(0) / JORNADA_MENSAL)
    df["custo_extras"] = (
        pd.to_numeric(df.get("extra_50",0), errors="coerce").fillna(0) * df["valor_hora"] * _mult_50
      + pd.to_numeric(df.get("extra_100",0), errors="coerce").fillna(0) * df["valor_hora"] * _mult_100
    )
    return df


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 1 — KPIs DO DIA
# ─────────────────────────────────────────────────────────────────────────────

def _kpis_dia(df_f: pd.DataFrame, df_esc: pd.DataFrame) -> None:
    px, go, make_subplots = _importar_plotly()
    hoje = date.today()
    hoje_str = str(hoje)
    ontem_str = str(hoje - timedelta(days=1))

    n_ativos = len(df_f)
    folha_base = pd.to_numeric(df_f["salario_base"], errors="coerce").sum()

    trabalhando_hoje = 0
    folga_hoje = 0
    atestado_hoje = 0
    falta_hoje = 0

    if not df_esc.empty:
        esc_hoje = df_esc[df_esc["data"] == hoje_str]
        trabalhando_hoje = (esc_hoje["status"].str.upper() == "TRABALHO").sum()
        folga_hoje       = (esc_hoje["status"].str.upper().isin(["FOLGA","FÉRIAS"])).sum()
        atestado_hoje    = (esc_hoje["status"].str.upper() == "ATESTADO").sum()
        falta_hoje       = (esc_hoje["status"].str.upper() == "FALTA").sum()

    # Tendência vs ontem
    trabalhando_ontem = 0
    if not df_esc.empty:
        esc_ont = df_esc[df_esc["data"] == ontem_str]
        trabalhando_ontem = (esc_ont["status"].str.upper() == "TRABALHO").sum()
    delta_trab = trabalhando_hoje - trabalhando_ontem

    nome_dia = MESES_PT[hoje.month - 1]
    dia_semana = DIAS_SEMANA_PT[hoje.weekday()]
    st.caption(f"📅 {dia_semana}, {hoje.day} de {nome_dia} de {hoje.year}")

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("👷 Colaboradores ativos", n_ativos)
    c2.metric("💼 Trabalhando hoje",   trabalhando_hoje,
              delta=f"{delta_trab:+d} vs ontem",
              delta_color="normal" if delta_trab >= 0 else "inverse")
    c3.metric("🏠 Folga / Férias",     folga_hoje)
    c4.metric("🏥 Atestados",          atestado_hoje,
              delta="Atenção" if atestado_hoje > 2 else None,
              delta_color="inverse" if atestado_hoje > 2 else "normal")
    c5.metric("⚠️ Faltas",             falta_hoje,
              delta="Verificar" if falta_hoje > 0 else None,
              delta_color="inverse" if falta_hoje > 0 else "normal")
    c6.metric("💰 Folha base/mês",     formatar_moeda(folha_base))

    # ── Drill-down: botões de navegação sob cada KPI ──────────────────────────
    _kd1, _kd2, _kd3, _kd4, _kd5, _kd6 = st.columns(6)
    _NAV = [
        (_kd1, "Funcionários",   "_kn_func"),
        (_kd2, "Escala",         "_kn_esc"),
        (_kd3, "Férias",         "_kn_fer"),
        (_kd4, "Atestados",      "_kn_ates"),
        (_kd5, "Banco de Horas", "_kn_bh"),
        (_kd6, "Folha Mensal",   "_kn_folha"),
    ]
    for _col, _aba, _key in _NAV:
        with _col:
            if st.button(f"→ {_aba}", key=_key, use_container_width=True,
                         help=f"Abrir {_aba}"):
                st.session_state["_navegar_para_aba"] = _aba
                st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 2 — GAUGE DE HORAS EXTRAS DA EQUIPE (mês atual)
# ─────────────────────────────────────────────────────────────────────────────

def _gauge_extras(df: pd.DataFrame) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df.empty:
        return None
    mes_atual = date.today().strftime("%Y-%m")
    df_mes = df[df["mes"] == mes_atual]
    if df_mes.empty:
        return None

    total_e50  = pd.to_numeric(df_mes.get("extra_50",0), errors="coerce").fillna(0).sum()
    total_e100 = pd.to_numeric(df_mes.get("extra_100",0), errors="coerce").fillna(0).sum()
    total_ext  = total_e50 + total_e100
    limite_alerta = 40 * len(df_mes["nome"].unique())  # 40h por funcionário

    fig = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=round(total_ext, 1),
        delta={"reference": limite_alerta * 0.7, "increasing": {"color": _VERMELHO}},
        number={"suffix": "h", "font": {"color": _AZUL, "size": 32}},
        gauge={
            "axis": {"range": [0, limite_alerta], "ticksuffix": "h"},
            "bar":  {"color": _VERMELHO if total_ext > limite_alerta * 0.8 else _AZUL_MED},
            "steps": [
                {"range": [0, limite_alerta * 0.5],  "color": "#E8F5E9"},
                {"range": [limite_alerta * 0.5, limite_alerta * 0.8], "color": "#FFF9C4"},
                {"range": [limite_alerta * 0.8, limite_alerta],       "color": "#FFEBEE"},
            ],
            "threshold": {
                "line": {"color": _VERMELHO, "width": 3},
                "thickness": 0.75,
                "value": limite_alerta * 0.8,
            },
        },
        title={"text": f"Horas Extras — {MESES_PT[date.today().month-1]}/{date.today().year}",
               "font": {"color": _AZUL, "size": 13}},
    ))
    _plotly_layout(fig, height=280)
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 3 — HEATMAP PRESENÇA (funcionário × dia da semana)
# ─────────────────────────────────────────────────────────────────────────────

def _heatmap_presenca(df: pd.DataFrame) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df.empty or "dia_semana_num" not in df.columns:
        return None

    dias_pt = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    pivot = (
        df.groupby(["nome", "dia_semana_num"])["total_horas"]
        .mean().reset_index()
        .pivot(index="nome", columns="dia_semana_num", values="total_horas")
        .reindex(columns=range(7), fill_value=0)
        .fillna(0)
    )
    pivot.columns = [dias_pt[c] for c in pivot.columns]

    # Limita a 20 funcionários para legibilidade
    if len(pivot) > 20:
        pivot = pivot.iloc[:20]

    fig = go.Figure(go.Heatmap(
        z=pivot.values,
        x=pivot.columns.tolist(),
        y=pivot.index.tolist(),
        colorscale=[[0, "#F5F5F5"], [0.5, _AZUL_CLA], [1, _AZUL]],
        hovertemplate="<b>%{y}</b><br>%{x}: %{z:.1f}h média<extra></extra>",
        zmin=0,
        showscale=True,
        colorbar=dict(title="Horas<br>Média", thickness=12),
    ))
    _plotly_layout(fig, "🗓️ Média de horas por dia da semana", height=max(300, len(pivot) * 22 + 60))
    fig.update_xaxes(side="top")
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 4 — LINHA DE TENDÊNCIA MENSAL (horas e custo)
# ─────────────────────────────────────────────────────────────────────────────

def _linha_tendencia(df: pd.DataFrame) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df.empty or "mes" not in df.columns:
        return None

    df_m = (
        df.groupby("mes")
        .agg(
            h_normal=("normal", "sum"),
            h_e50=("extra_50", "sum"),
            h_e100=("extra_100", "sum"),
            custo=("custo_extras", "sum"),
        )
        .reset_index()
        .sort_values("mes")
    )
    if len(df_m) < 2:
        return None

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    fig.add_trace(go.Bar(
        x=df_m["mes"], y=df_m["h_normal"],
        name="H. Normal", marker_color=_VERDE, opacity=0.75,
        hovertemplate="%{x}<br>Normal: %{y:.1f}h<extra></extra>",
    ), secondary_y=False)

    fig.add_trace(go.Bar(
        x=df_m["mes"], y=df_m["h_e50"],
        name="Extra 50%", marker_color=_LARANJA, opacity=0.85,
        hovertemplate="%{x}<br>Extra 50%%: %{y:.1f}h<extra></extra>",
    ), secondary_y=False)

    fig.add_trace(go.Bar(
        x=df_m["mes"], y=df_m["h_e100"],
        name="Extra 100%", marker_color=_VERMELHO, opacity=0.85,
        hovertemplate="%{x}<br>Extra 100%%: %{y:.1f}h<extra></extra>",
    ), secondary_y=False)

    fig.add_trace(go.Scatter(
        x=df_m["mes"], y=df_m["custo"],
        name="Custo extras (R$)", mode="lines+markers",
        line=dict(color=_AZUL, width=2.5, dash="dot"),
        marker=dict(size=7, symbol="diamond"),
        hovertemplate="%{x}<br>Custo extras: R$ %{y:,.2f}<extra></extra>",
    ), secondary_y=True)

    fig.update_layout(
        barmode="stack",
        template=_PLOTLY_TEMPLATE,
        height=380,
        title=dict(text="📈 Evolução mensal de horas e custo de extras",
                   font=dict(size=14, color=_AZUL), x=0),
        margin=dict(t=45, b=30, l=10, r=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hoverlabel=dict(bgcolor="white"),
    )
    fig.update_yaxes(title_text="Horas", secondary_y=False, gridcolor="#E0E0E0")
    fig.update_yaxes(title_text="Custo extras (R$)", secondary_y=True,
                     tickprefix="R$ ", showgrid=False)
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 5 — SUNBURST DISTRIBUIÇÃO DE HORAS
# ─────────────────────────────────────────────────────────────────────────────

def _sunburst_horas(df: pd.DataFrame, df_f: pd.DataFrame) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df.empty:
        return None

    # Agrega por equipe e tipo
    df_eq = df.groupby("equipe").agg(
        h_normal=("normal", "sum"),
        h_e50=("extra_50", "sum"),
        h_e100=("extra_100", "sum"),
    ).reset_index().fillna("")

    ids, labels, parents, values, colors = [], [], [], [], []
    palette = [_AZUL, _VERDE, _LARANJA, "#7B1FA2", _CINZA, _AMARELO, _AZUL_MED]
    cor_tipo = {"Normal": _VERDE, "Extra 50%": _LARANJA, "Extra 100%": _VERMELHO}

    ids.append("total"); labels.append("Total"); parents.append("")
    total_geral = df[["normal","extra_50","extra_100"]].apply(
        pd.to_numeric, errors="coerce").fillna(0).values.sum()
    values.append(total_geral); colors.append(_AZUL)

    for i, row in df_eq.iterrows():
        eq = str(row["equipe"]) or "Sem equipe"
        eq_id = f"eq_{i}"
        total_eq = row["h_normal"] + row["h_e50"] + row["h_e100"]
        if total_eq <= 0:
            continue
        ids.append(eq_id); labels.append(eq); parents.append("total")
        values.append(total_eq); colors.append(palette[i % len(palette)])

        for tipo, col in [("Normal","h_normal"),("Extra 50%","h_e50"),("Extra 100%","h_e100")]:
            v = row[col]
            if v > 0:
                ids.append(f"{eq_id}_{col}"); labels.append(tipo)
                parents.append(eq_id); values.append(v)
                colors.append(cor_tipo[tipo])

    if len(ids) < 3:
        return None

    fig = go.Figure(go.Sunburst(
        ids=ids, labels=labels, parents=parents, values=values,
        branchvalues="total",
        marker=dict(colors=colors),
        hovertemplate="<b>%{label}</b><br>%{value:.1f}h (%{percentParent:.1%})<extra></extra>",
        textinfo="label+percent parent",
        insidetextorientation="radial",
        maxdepth=3,
    ))
    _plotly_layout(fig, "☀️ Distribuição de horas por equipe", height=380)
    fig.update_layout(margin=dict(t=45, b=10, l=10, r=10))
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 6 — TREEMAP CUSTO POR EQUIPE → FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────────────────────

def _treemap_custo(df: pd.DataFrame, df_f: pd.DataFrame) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df.empty or "equipe" not in df.columns:
        return None

    df_func = (
        df.groupby(["equipe","nome"])
        .agg(custo_total=("custo_extras","sum"), h_extra=("extra_total","sum"))
        .reset_index()
    )
    df_func = df_func[df_func["custo_total"] > 0]
    if df_func.empty:
        return None

    # Adiciona salário base
    sal_map = dict(zip(df_f["nome"], pd.to_numeric(df_f["salario_base"], errors="coerce").fillna(0)))
    df_func["salario_base"] = df_func["nome"].map(sal_map).fillna(0)
    df_func["custo_label"] = df_func["custo_total"].apply(
        lambda x: f"R$ {x:,.0f}".replace(",",".")
    )

    fig = px.treemap(
        df_func,
        path=[px.Constant("Empresa"), "equipe", "nome"],
        values="custo_total",
        color="h_extra",
        color_continuous_scale=["#E8F5E9", _AMARELO, _VERMELHO],
        hover_data={"custo_total": ":.2f", "h_extra": ":.1f", "salario_base": ":.2f"},
        labels={"custo_total": "Custo extras (R$)", "h_extra": "H. extras",
                "salario_base": "Salário base (R$)"},
        color_continuous_midpoint=df_func["h_extra"].median(),
    )
    _plotly_layout(fig, "🗂️ Custo de extras por equipe e funcionário", height=420)
    fig.update_traces(
        hovertemplate="<b>%{label}</b><br>Custo extras: R$ %{value:,.2f}<br>H. extras: %{color:.1f}h<extra></extra>",
        texttemplate="%{label}<br>R$ %{value:,.0f}",
    )
    fig.update_coloraxes(colorbar_title="H.<br>extras", colorbar_thickness=12)
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 7 — WATERFALL COMPOSIÇÃO DA FOLHA
# ─────────────────────────────────────────────────────────────────────────────

def _waterfall_folha(df_f: pd.DataFrame, df: pd.DataFrame) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df_f.empty:
        return None

    folha_base = pd.to_numeric(df_f["salario_base"], errors="coerce").fillna(0).sum()
    mes_atual = date.today().strftime("%Y-%m")
    df_mes = df[df["mes"] == mes_atual] if not df.empty else pd.DataFrame()

    v_e50  = pd.to_numeric(df_mes.get("extra_50",  pd.Series([0])), errors="coerce").fillna(0).sum() \
             * (pd.to_numeric(df_mes.get("valor_hora", pd.Series([0])), errors="coerce").fillna(0).mean() or 0) * 1.5 \
             if not df_mes.empty else 0
    v_e100 = pd.to_numeric(df_mes.get("extra_100", pd.Series([0])), errors="coerce").fillna(0).sum() \
             * (pd.to_numeric(df_mes.get("valor_hora", pd.Series([0])), errors="coerce").fillna(0).mean() or 0) * 2.0 \
             if not df_mes.empty else 0
    v_not  = pd.to_numeric(df_mes.get("adicional_noturno", pd.Series([0])), errors="coerce").fillna(0).sum() \
             * (pd.to_numeric(df_mes.get("valor_hora", pd.Series([0])), errors="coerce").fillna(0).mean() or 0) * 0.2 \
             if not df_mes.empty else 0

    # Provisões mensais estimadas (base legal)
    prov_13    = round(folha_base / 12, 2)
    prov_ferias= round(folha_base / 12 * 1.333, 2)
    prov_fgts  = round(folha_base * FGTS_ALIQUOTA, 2)

    total = folha_base + v_e50 + v_e100 + v_not + prov_13 + prov_ferias + prov_fgts

    medidas  = ["absolute", "relative","relative","relative","relative","relative","relative","total"]
    labels   = ["Folha Base","Extra 50%","Extra 100%","Ad. Noturno","Prov. 13º","Prov. Férias","FGTS","TOTAL"]
    valores  = [folha_base, v_e50, v_e100, v_not, prov_13, prov_ferias, prov_fgts, total]
    cor_texto= [_AZUL, _LARANJA, _VERMELHO, _CINZA, _AMARELO, _VERDE, _AZUL_MED, _AZUL]

    fig = go.Figure(go.Waterfall(
        orientation="v",
        measure=medidas,
        x=labels,
        y=valores,
        connector={"line": {"color": "#BDBDBD", "width": 1}},
        increasing={"marker": {"color": _LARANJA}},
        decreasing={"marker": {"color": _VERDE}},
        totals={"marker": {"color": _AZUL}},
        text=[formatar_moeda(v) for v in valores],
        textposition="outside",
        hovertemplate="%{x}: R$ %{y:,.2f}<extra></extra>",
    ))
    _plotly_layout(fig, "💧 Composição do custo mensal (folha + encargos estimados)", height=420)
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f", gridcolor="#E0E0E0")
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 8 — SCATTER PRODUTIVIDADE
# ─────────────────────────────────────────────────────────────────────────────

def _scatter_produtividade(df: pd.DataFrame, df_f: pd.DataFrame) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df.empty:
        return None

    df_func = (
        df.groupby("nome")
        .agg(
            h_total=("total_horas","sum"),
            h_extra=("extra_total","sum"),
            custo=("custo_extras","sum"),
            dias=("total_horas","count"),
        )
        .reset_index()
    )
    df_func["media_diaria"] = (df_func["h_total"] / df_func["dias"]).round(2)
    df_func = df_func.merge(
        df_f[["nome","equipe","salario_base"]].drop_duplicates("nome"), on="nome", how="left"
    )
    df_func["pct_extra"] = (df_func["h_extra"] / df_func["h_total"] * 100).round(1).fillna(0)
    df_func["equipe"] = df_func["equipe"].fillna("Sem equipe")

    if df_func.empty:
        return None

    fig = px.scatter(
        df_func,
        x="media_diaria",
        y="pct_extra",
        size="h_total",
        color="equipe",
        text="nome",
        hover_data={
            "h_total": ":.1f",
            "h_extra": ":.1f",
            "pct_extra": ":.1f",
            "custo": ":.2f",
            "nome": False,
        },
        labels={
            "media_diaria": "Média de horas/dia",
            "pct_extra": "% de horas extras",
            "h_total": "H. totais",
            "h_extra": "H. extras",
            "custo": "Custo extras (R$)",
        },
        size_max=40,
        opacity=0.82,
    )
    fig.update_traces(textposition="top center", textfont_size=9)
    _plotly_layout(fig, "🎯 Produtividade: horas médias vs. % extras (bolha = total de horas)", height=420)
    fig.update_xaxes(gridcolor="#E0E0E0")
    fig.update_yaxes(gridcolor="#E0E0E0", ticksuffix="%")

    # Linha de referência: 8h/dia e 0% extras
    fig.add_hline(y=0, line_color=_VERDE, line_dash="dash", opacity=0.4)
    fig.add_vline(x=8, line_color=_AZUL_CLA, line_dash="dot", opacity=0.4)
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 9 — RANKING INTERATIVO (bar chart horizontal)
# ─────────────────────────────────────────────────────────────────────────────

def _ranking_extras(df: pd.DataFrame, top_n: int = 15) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df.empty:
        return None

    df_rank = (
        df.groupby("nome")
        .agg(e50=("extra_50","sum"), e100=("extra_100","sum"))
        .reset_index()
    )
    df_rank["total"] = df_rank["e50"] + df_rank["e100"]
    df_rank = df_rank.nlargest(top_n, "total").sort_values("total")

    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=df_rank["nome"], x=df_rank["e50"],
        name="Extra 50%", orientation="h",
        marker_color=_LARANJA, opacity=0.88,
        hovertemplate="%{y}<br>Extra 50%%: %{x:.1f}h<extra></extra>",
    ))
    fig.add_trace(go.Bar(
        y=df_rank["nome"], x=df_rank["e100"],
        name="Extra 100%", orientation="h",
        marker_color=_VERMELHO, opacity=0.88,
        hovertemplate="%{y}<br>Extra 100%%: %{x:.1f}h<extra></extra>",
    ))
    _plotly_layout(fig, f"🏆 Top {top_n} em horas extras (período selecionado)",
                   height=max(300, top_n * 28 + 60))
    fig.update_layout(barmode="stack", xaxis_title="Horas extras")
    fig.update_xaxes(gridcolor="#E0E0E0")
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 10 — BANCO DE HORAS: SALDO GERAL
# ─────────────────────────────────────────────────────────────────────────────

def _grafico_banco_horas(df_bh: pd.DataFrame) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df_bh.empty:
        return None
    df_bh = df_bh.copy()
    df_bh["saldo"] = pd.to_numeric(df_bh["saldo"], errors="coerce").fillna(0)
    df_bh = df_bh[df_bh["saldo"] != 0].sort_values("saldo", ascending=True)
    if df_bh.empty:
        return None

    cores = [_VERDE if s >= 0 else _VERMELHO for s in df_bh["saldo"]]
    fig = go.Figure(go.Bar(
        x=df_bh["saldo"], y=df_bh["nome"],
        orientation="h",
        marker_color=cores,
        hovertemplate="%{y}: %{x:.1f}h<extra></extra>",
        text=df_bh["saldo"].round(1).astype(str) + "h",
        textposition="outside",
    ))
    _plotly_layout(fig, "🏦 Saldo do Banco de Horas por Funcionário",
                   height=max(280, len(df_bh) * 28 + 60))
    fig.add_vline(x=0, line_color=_AZUL, line_width=1.5)
    fig.add_vline(x=40, line_color=_VERMELHO, line_dash="dash",
                  annotation_text="Alerta 40h", annotation_position="top right")
    fig.update_xaxes(title="Saldo (horas)", gridcolor="#E0E0E0")
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 11 — STATUS DO MÊS (pizza animada)
# ─────────────────────────────────────────────────────────────────────────────

def _pizza_status(df_esc: pd.DataFrame) -> Optional[go.Figure]:
    px, go, make_subplots = _importar_plotly()
    if df_esc.empty:
        return None

    mes_atual = date.today().strftime("%Y-%m")
    df_m = df_esc[df_esc["data"].str.startswith(mes_atual)]
    if df_m.empty:
        return None

    contagem = df_m["status"].value_counts().reset_index()
    contagem.columns = ["status", "qtd"]

    cores = [_CORES_STATUS.get(s, _CINZA) for s in contagem["status"]]

    fig = go.Figure(go.Pie(
        labels=contagem["status"],
        values=contagem["qtd"],
        marker=dict(colors=cores, line=dict(color="white", width=1.5)),
        hole=0.45,
        hovertemplate="%{label}: %{value} registros (%{percent})<extra></extra>",
        textinfo="label+percent",
        textfont_size=11,
        pull=[0.05 if s in ("Falta","Atestado") else 0 for s in contagem["status"]],
    ))
    _plotly_layout(fig, f"📋 Distribuição de status — {MESES_PT[date.today().month-1]}", height=320)
    fig.update_layout(margin=dict(t=45, b=10, l=10, r=10))
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# ALERTAS DE COMPLIANCE (badge visual)
# ─────────────────────────────────────────────────────────────────────────────

def _alertas_compliance(df: pd.DataFrame, df_f: pd.DataFrame) -> None:
    px, go, make_subplots = _importar_plotly()
    if df.empty:
        return

    alertas = []

    # 1. Horas extras excessivas no período (> 40h)
    df_ext = (
        df.groupby("nome")["extra_total"].sum().reset_index()
    )
    df_ext = df_ext[df_ext["extra_total"] > 40]
    for _, r in df_ext.iterrows():
        alertas.append({
            "Severidade": "🔴 Alta",
            "Funcionário": r["nome"],
            "Descrição": f"Extras acima de 40h no período: {r['extra_total']:.1f}h",
            "Ação": "Agendar compensação",
        })

    # 2. Jornadas acima de 10h em dias únicos
    df_j = df[pd.to_numeric(df["total_horas"], errors="coerce") > 10]
    if not df_j.empty:
        for nome, grp in df_j.groupby("nome"):
            alertas.append({
                "Severidade": "🟠 Média",
                "Funcionário": nome,
                "Descrição": f"{len(grp)} dia(s) com jornada > 10h",
                "Ação": "Verificar registros",
            })

    if not alertas:
        st.success("✅ Nenhum alerta de compliance no período analisado.")
        return

    df_alert = pd.DataFrame(alertas)
    # Gráfico de barras de criticidade
    contagem = df_alert["Severidade"].value_counts().reset_index()
    contagem.columns = ["Nível","Qtd"]
    cores_alert = {"🔴 Alta": _VERMELHO, "🟠 Média": _LARANJA, "🟡 Baixa": _AMARELO}

    fig = go.Figure(go.Bar(
        x=contagem["Nível"], y=contagem["Qtd"],
        marker_color=[cores_alert.get(n, _CINZA) for n in contagem["Nível"]],
        text=contagem["Qtd"], textposition="outside",
        hovertemplate="%{x}: %{y} alerta(s)<extra></extra>",
    ))
    _plotly_layout(fig, "⚠️ Alertas de compliance por nível", height=260)
    _plotly_chart(fig, use_container_width=True)

    with st.expander(f"📋 Ver todos os {len(df_alert)} alertas"):
        st.dataframe(df_alert, use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# FILTROS (inline, não na sidebar)
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# KPIs DE RH — extraídos para dashboard_kpis_rh.py (fase 2)
# Re-exportados aqui para compatibilidade retroativa.
# ─────────────────────────────────────────────────────────────────────────────
from utils.dashboard_kpis_rh import (  # noqa: F401
    _dados_admissoes_demissoes,
    _dados_atestados_faltas,
    _kpi_absenteismo,
    _kpi_turnover,
    _kpi_custo_extras_pct,
    _kpi_ranking_horas_extras,
)

def _painel_filtros(df_f: pd.DataFrame) -> dict:
    """Renderiza os filtros do dashboard na sidebar e retorna as seleções."""
    px, go, make_subplots = _importar_plotly()
    with st.expander("🎛️ Filtros do Dashboard", expanded=False):
        col1, col2, col3, col4 = st.columns(4)

        equipes = ["Todas"] + sorted(df_f["equipe"].dropna().unique().tolist())
        turnos  = ["Todos"] + sorted(df_f["turno"].dropna().unique().tolist())

        with col1:
            equipe_sel = st.selectbox("Equipe", equipes, key="db_equipe")
        with col2:
            turno_sel  = st.selectbox("Turno",  turnos,  key="db_turno")
        with col3:
            periodos = {"30 dias": 30, "60 dias": 60, "90 dias": 90, "180 dias": 180, "1 ano": 365}
            periodo_label = st.selectbox("Período de análise", list(periodos.keys()),
                                         index=2, key="db_periodo")
            dias = periodos[periodo_label]
        with col4:
            top_n = st.slider("Top funcionários no ranking", 5, 30, 15, key="db_topn")

    return {"equipe": equipe_sel, "turno": turno_sel, "dias": dias, "top_n": top_n}


# ─────────────────────────────────────────────────────────────────────────────
# FUNÇÃO PRINCIPAL DA ABA
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO ANÁLISE AVANÇADA — integrada de dashboard_avancado.py
# Funcionalidades únicas: análise temporal, por turno, tabela analítica, CSV
# ─────────────────────────────────────────────────────────────────────────────

def _adv_agrupar_temporal(df: pd.DataFrame, agrupamento: str) -> pd.DataFrame:
    """Agrega registros por período para análise de tendência."""
    px, go, make_subplots = _importar_plotly()
    if df.empty or "data" not in df.columns:
        return pd.DataFrame()
    df = df.copy()
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    df = df.dropna(subset=["data"])
    cols = {c: "sum" for c in ["total_horas", "normal", "extra_50", "extra_100", "custo_extras"]
            if c in df.columns}
    if not cols:
        return pd.DataFrame()
    freq = {"Semanal": "W-MON", "Mensal": "ME"}.get(agrupamento, "D")
    return df.set_index("data").resample(freq).agg(cols).reset_index()


def _adv_fig_temporal(df_tempo: pd.DataFrame, agrupamento: str) -> Optional[go.Figure]:
    """Gráfico de área empilhada: normal vs extras ao longo do tempo."""
    px, go, make_subplots = _importar_plotly()
    if df_tempo.empty:
        return None
    fig = go.Figure()
    # Área normal
    fig.add_trace(go.Scatter(
        x=df_tempo["data"], y=df_tempo.get("normal", pd.Series(dtype=float)),
        name="Normal", mode="lines",
        line=dict(color=_VERDE, width=0),
        fill="tozeroy", fillcolor=f"rgba(46,125,50,0.18)",
        hovertemplate="%{x|%d/%m}<br>Normal: %{y:.1f}h<extra></extra>",
    ))
    # Extras 50%
    if "extra_50" in df_tempo.columns:
        fig.add_trace(go.Scatter(
            x=df_tempo["data"], y=df_tempo["extra_50"],
            name="Extra 50%", mode="lines",
            line=dict(color=_LARANJA, width=1.5),
            fill="tozeroy", fillcolor=f"rgba(230,81,0,0.15)",
            hovertemplate="%{x|%d/%m}<br>Extra 50%%: %{y:.1f}h<extra></extra>",
        ))
    # Extras 100%
    if "extra_100" in df_tempo.columns:
        fig.add_trace(go.Scatter(
            x=df_tempo["data"], y=df_tempo["extra_100"],
            name="Extra 100%", mode="lines",
            line=dict(color=_VERMELHO, width=1.5),
            fill="tozeroy", fillcolor=f"rgba(198,40,40,0.12)",
            hovertemplate="%{x|%d/%m}<br>Extra 100%%: %{y:.1f}h<extra></extra>",
        ))
    _plotly_layout(fig, f"Evolução de horas — agrupamento {agrupamento}", height=340)
    fig.update_xaxes(tickformat="%d/%m" if agrupamento == "Diário" else "%b/%Y")
    return fig


def _adv_fig_heatmap_dia_semana(df: pd.DataFrame) -> Optional[go.Figure]:
    """Heatmap: média de horas por dia da semana (visão de padrão de trabalho)."""
    px, go, make_subplots = _importar_plotly()
    if df.empty or "dia_semana_num" not in df.columns:
        return None
    dias_pt = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    media = (
        df.groupby("dia_semana_num")["total_horas"].mean()
        .reindex(range(7)).fillna(0)
    )
    cores = [_VERDE if v <= 8 else _LARANJA if v <= 10 else _VERMELHO
             for v in media.values]
    fig = go.Figure(go.Bar(
        x=dias_pt, y=media.values,
        marker_color=cores,
        text=[f"{v:.1f}h" for v in media.values],
        textposition="outside",
        hovertemplate="%{x}<br>Média: %{y:.2f}h<extra></extra>",
    ))
    _plotly_layout(fig, "Média de horas por dia da semana", height=320)
    fig.update_yaxes(range=[0, max(media.max() * 1.25, 10)])
    fig.add_hline(y=8, line_dash="dash", line_color=_CINZA,
                  annotation_text="Jornada padrão 8h",
                  annotation_position="top right")
    return fig


def _adv_fig_turno_custo(df_f: pd.DataFrame) -> Optional[go.Figure]:
    """Barras horizontais: custo de folha base por turno."""
    px, go, make_subplots = _importar_plotly()
    if df_f.empty or "turno" not in df_f.columns:
        return None
    df_t = (
        df_f.groupby("turno")
        .agg(custo=("salario_base", "sum"), qtd=("nome", "count"))
        .reset_index()
        .sort_values("custo", ascending=True)
    )
    fig = make_subplots(rows=1, cols=2, subplot_titles=("Custo folha base (R$)", "Qtd. funcionários"))
    from utils.formatadores import formatar_moeda as _fmt_custo  # ✅ FIX: usa fonte canônica
    fig.add_trace(go.Bar(
        y=df_t["turno"], x=df_t["custo"], orientation="h",
        marker_color=_AZUL_MED, name="Custo",
        text=[_fmt_custo(v) for v in df_t["custo"]],
        textposition="outside",
        hovertemplate="%{y}<br>R$ %{x:,.2f}<extra></extra>",
    ), row=1, col=1)
    fig.add_trace(go.Bar(
        y=df_t["turno"], x=df_t["qtd"], orientation="h",
        marker_color=_AZUL_CLA, name="Qtd.",
        text=df_t["qtd"], textposition="outside",
        hovertemplate="%{y}<br>%{x} pessoas<extra></extra>",
    ), row=1, col=2)
    _plotly_layout(fig, "Distribuição por turno", height=320)
    fig.update_layout(showlegend=False, bargap=0.3)
    return fig


def _adv_fig_extras_pizza(df: pd.DataFrame) -> Optional[go.Figure]:
    """Donut: proporção normal / extra 50% / extra 100%."""
    px, go, make_subplots = _importar_plotly()
    if df.empty:
        return None
    normal  = pd.to_numeric(df.get("normal", 0),    errors="coerce").fillna(0).sum()
    e50     = pd.to_numeric(df.get("extra_50", 0),  errors="coerce").fillna(0).sum()
    e100    = pd.to_numeric(df.get("extra_100", 0), errors="coerce").fillna(0).sum()
    total   = normal + e50 + e100
    if total <= 0:
        return None
    fig = go.Figure(go.Pie(
        labels=["Normais", "Extras 50%", "Extras 100%"],
        values=[normal, e50, e100],
        hole=0.55,
        marker_colors=[_VERDE, _LARANJA, _VERMELHO],
        textinfo="label+percent",
        hovertemplate="%{label}<br>%{value:.1f}h (%{percent})<extra></extra>",
        textfont_size=12,
    ))
    _plotly_layout(fig, "Composição de horas", height=320)
    fig.add_annotation(
        text=f"<b>{total:.0f}h</b><br>total",
        x=0.5, y=0.5, showarrow=False,
        font=dict(size=14, color=_AZUL),
        xanchor="center", yanchor="middle",
    )
    return fig


def _adv_fig_ranking_enriquecido(df: pd.DataFrame) -> Optional[go.Figure]:
    """Ranking de extras com % sobre total — barras horizontais + linha de %."""
    px, go, make_subplots = _importar_plotly()
    if df.empty or "nome" not in df.columns:
        return None
    df_rank = (
        df.groupby("nome")
        .agg(total_h=("total_horas", "sum"),
             normal=("normal", "sum"),
             e50=("extra_50", "sum"),
             e100=("extra_100", "sum"))
        .reset_index()
    )
    df_rank["extra_total"] = df_rank["e50"] + df_rank["e100"]
    df_rank["pct"] = (df_rank["extra_total"] / df_rank["total_h"].replace(0, 1) * 100).round(1)
    df_rank = df_rank.sort_values("extra_total", ascending=True).tail(10)

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(
        y=df_rank["nome"], x=df_rank["e50"],
        name="Extra 50%", orientation="h",
        marker_color=_LARANJA,
        hovertemplate="%{y}<br>Extra 50%%: %{x:.1f}h<extra></extra>",
    ), secondary_y=False)
    fig.add_trace(go.Bar(
        y=df_rank["nome"], x=df_rank["e100"],
        name="Extra 100%", orientation="h",
        marker_color=_VERMELHO,
        hovertemplate="%{y}<br>Extra 100%%: %{x:.1f}h<extra></extra>",
    ), secondary_y=False)
    fig.add_trace(go.Scatter(
        y=df_rank["nome"], x=df_rank["pct"],
        name="% extras", mode="markers",
        marker=dict(symbol="diamond", size=9, color=_AZUL,
                    line=dict(width=1.5, color="white")),
        hovertemplate="%{y}<br>%{x:.1f}% do total<extra></extra>",
    ), secondary_y=True)
    _plotly_layout(fig, "Top extras — horas e % do total (◆)", height=max(280, len(df_rank)*32))
    fig.update_layout(barmode="stack", bargap=0.25)
    fig.update_yaxes(secondary_y=True, title_text="% extras", showgrid=False)
    return fig


def _adv_tabela_analitica(df: pd.DataFrame) -> None:
    """Tabela detalhada com todas as colunas e download CSV."""
    if df.empty:
        st.info("Sem registros no período selecionado.")
        return
    cols_show = [c for c in
                 ["nome", "data", "turno", "entrada", "saida",
                  "total_horas", "normal", "extra_50", "extra_100",
                  "custo_extras", "observacao"]
                 if c in df.columns]
    df_exib = df[cols_show].copy()
    df_exib = df_exib.sort_values(["nome", "data"] if "nome" in df_exib.columns else ["data"])

    # Adiciona coluna % extra
    if "total_horas" in df_exib.columns:
        e_tot = (df_exib.get("extra_50", 0).fillna(0)
                 + df_exib.get("extra_100", 0).fillna(0))
        df_exib.insert(len(df_exib.columns), "pct_extra",
                       (e_tot / df_exib["total_horas"].replace(0, 1) * 100).round(1))

    col_cfg = {}
    if "data" in cols_show:
        col_cfg["data"] = st.column_config.DateColumn("Data", format="DD/MM/YYYY")
    for c, lbl in [("total_horas","Total (h)"), ("normal","Normal (h)"),
                   ("extra_50","Extra 50%"), ("extra_100","Extra 100%"),
                   ("custo_extras","Custo extras (R$)"), ("pct_extra","% extra")]:
        if c in df_exib.columns:
            fmt = "%.2f" if c != "pct_extra" else "%.1f%%"
            col_cfg[c] = st.column_config.NumberColumn(lbl, format=fmt)

    st.dataframe(df_exib, use_container_width=True, hide_index=True,
                 column_config=col_cfg)

    # Download CSV
    csv = df_exib.to_csv(index=False, encoding="utf-8-sig")
    st.download_button(
        "⬇️ Baixar tabela (CSV)",
        data=csv,
        file_name=f"analise_ponto_{date.today()}.csv",
        mime="text/csv",
        use_container_width=False,
    )


def _secao_analise_avancada(df_r: pd.DataFrame, df_f: pd.DataFrame) -> None:
    """
    Seção de Análise Avançada integrada ao Dashboard principal.
    Funcionalidades únicas: tendência temporal, heatmap dia/semana,
    distribuição por turno, tabela analítica completa com CSV.
    """
    with st.expander("📈 Análise Avançada — Temporal · Turnos · Tabela detalhada",
                     expanded=False):
        if df_r.empty:
            st.info("Sem registros de ponto no período selecionado para análise avançada.")
            return

        # ── Controles ─────────────────────────────────────────────────────
        ctrl1, ctrl2 = st.columns([1, 3])
        with ctrl1:
            agrupamento = st.radio(
                "Agrupar por",
                ["Diário", "Semanal", "Mensal"],
                index=1,
                key="adv_agrupamento",
                horizontal=False,
            )
        with ctrl2:
            st.caption(
                "Análise detalhada dos padrões de trabalho: tendência temporal, "
                "comportamento por dia da semana, distribuição por turno e tabela "
                "completa para exportação."
            )

        st.divider()

        # ── Linha 1: Evolução temporal (largura total) ─────────────────────
        df_tempo = _adv_agrupar_temporal(df_r, agrupamento)
        fig_temp = _adv_fig_temporal(df_tempo, agrupamento)
        if fig_temp:
            _plotly_chart(fig_temp, use_container_width=True)

        # ── Linha 2: Heatmap dia-semana | Donut composição ─────────────────
        col_heat, col_donut = st.columns(2)
        with col_heat:
            fig_heat = _adv_fig_heatmap_dia_semana(df_r)
            if fig_heat:
                _plotly_chart(fig_heat, use_container_width=True)
            else:
                st.info("Heatmap indisponível.")
        with col_donut:
            fig_donut = _adv_fig_extras_pizza(df_r)
            if fig_donut:
                _plotly_chart(fig_donut, use_container_width=True)
            else:
                st.info("Composição indisponível.")

        # ── Linha 3: Ranking enriquecido | Distribuição por turno ──────────
        col_rank, col_turno = st.columns(2)
        with col_rank:
            fig_rank = _adv_fig_ranking_enriquecido(df_r)
            if fig_rank:
                _plotly_chart(fig_rank, use_container_width=True)
            else:
                st.info("Ranking indisponível.")
        with col_turno:
            fig_turno = _adv_fig_turno_custo(df_f)
            if fig_turno:
                _plotly_chart(fig_turno, use_container_width=True)
            else:
                st.info("Dados de turno indisponíveis.")

        # ── Tabela analítica completa ──────────────────────────────────────
        st.divider()
        st.subheader("📋 Tabela Analítica Completa")
        _adv_tabela_analitica(df_r)


