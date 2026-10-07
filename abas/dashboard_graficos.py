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
# SEÇÃO ANÁLISE AVANÇADA — em abas/dashboard_graficos_avancado.py
# Re-exportada sob demanda (lazy) para compatibilidade retroativa.
# ─────────────────────────────────────────────────────────────────────────────
_NOMES_AVANCADO = frozenset({
    "_adv_agrupar_temporal", "_adv_fig_temporal", "_adv_fig_heatmap_dia_semana",
    "_adv_fig_turno_custo", "_adv_fig_extras_pizza", "_adv_fig_ranking_enriquecido",
    "_adv_tabela_analitica", "_secao_analise_avancada",
})


def __getattr__(nome: str):
    if nome in _NOMES_AVANCADO:
        try:
            from abas import dashboard_graficos_avancado as _mod
        except ImportError:
            import dashboard_graficos_avancado as _mod
        return getattr(_mod, nome)
    raise AttributeError(f"module {__name__!r} has no attribute {nome!r}")
