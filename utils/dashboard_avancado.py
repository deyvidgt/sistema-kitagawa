# -*- coding: utf-8 -*-
import logging
import streamlit as st
from utils.download_utils import plotly_chart as _plotly_chart

import pandas as pd
from datetime import datetime

# Plotly importado de forma lazy para evitar falha em ambientes sem a lib
# (testes unitários, CI sem plotly instalado). Use _px() e _go() nas funções.
def _px():  # noqa: N802
    import plotly.express as _lib
    return _lib

def _go():  # noqa: N802
    import plotly.graph_objects as _lib
    return _lib
from typing import Tuple, Optional
import os
import glob
from fpdf import FPDF
logger = logging.getLogger(__name__)
# ✅ FIX: locale.setlocale() removido do nível de módulo.
# Chamá-lo no import afetava todos os threads do processo Streamlit, podendo
# interferir com formatações numéricas de outros módulos (separadores de milhar,
# símbolo de moeda, etc.) de forma imprevisível — especialmente em servidores
# Linux onde o locale pt_BR pode não estar instalado.
# A configuração de locale é agora feita de forma lazy dentro de _aplicar_locale_ptbr(),
# chamada apenas quando necessário na geração de PDFs/relatórios.

def _aplicar_locale_ptbr() -> None:
    """Tenta configurar locale pt_BR para exibição de datas. Falha silenciosa."""
    import locale as _locale
    for _loc in ("pt_BR.UTF-8", "Portuguese_Brazil.1252", "pt_BR", ""):
        try:
            _locale.setlocale(_locale.LC_TIME, _loc)
            return
        except _locale.Error:
            continue

# ==============================
# DASHBOARD AVANÇADO - KITAGAWA V2 (REFATORADO)
# ==============================


class DashboardConfig:
    """Classe para centralizar configurações do dashboard"""

    ORDEM_DIAS_SEMANA = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]
    LABELS_DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

    CORES = {
        "normal": "#28a745",
        "extra_50": "#FFA500",
        "extra_100": "#FF4500",
        "total": "#007bff",
    }

    METRICAS_DISPONIVEIS = ["total_horas", "extra_50", "extra_100", "normal"]


# ==============================
# FUNÇÕES AUXILIARES
# ==============================


def preparar_dados(df: pd.DataFrame) -> pd.DataFrame:
    """Prepara e normaliza os dados para análise"""
    df = df.copy()
    df["data"] = pd.to_datetime(df["data"])
    df["mes"] = df["data"].dt.to_period("M").astype(str)
    df["dia_semana"] = df["data"].dt.day_name()
    df["semana"] = df["data"].dt.isocalendar().week
    return df


def aplicar_filtros(
    df: pd.DataFrame, funcionario: str, periodo: Tuple, turno: str
) -> pd.DataFrame:
    """Aplica todos os filtros selecionados ao DataFrame"""
    df_filtrado = df.copy()

    if funcionario != "Todos":
        df_filtrado = df_filtrado[df_filtrado["nome"] == funcionario]

    if isinstance(periodo, tuple) and len(periodo) == 2:
        df_filtrado = df_filtrado[
            (df_filtrado["data"] >= pd.to_datetime(periodo[0]))
            & (df_filtrado["data"] <= pd.to_datetime(periodo[1]))
        ]

    if turno != "Todos" and "turno" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["turno"] == turno]

    return df_filtrado


def calcular_metricas_gerais(df: pd.DataFrame) -> dict:
    """Calcula métricas gerais do período"""
    return {
        "total_horas": df["total_horas"].sum() if "total_horas" in df.columns else 0,
        "normal": df["normal"].sum() if "normal" in df.columns else 0,
        "extra_50": df["extra_50"].sum() if "extra_50" in df.columns else 0,
        "extra_100": df["extra_100"].sum() if "extra_100" in df.columns else 0,
    }


def calcular_ranking_funcionarios(df: pd.DataFrame) -> pd.DataFrame:
    """Calcula ranking de funcionários por horas extras"""
    df_rank = (
        df.groupby("nome")
        .agg(
            {
                "total_horas": "sum",
                "normal": "sum",
                "extra_50": "sum",
                "extra_100": "sum",
            }
        )
        .reset_index()
    )

    df_rank["total_extra"] = df_rank["extra_50"] + df_rank["extra_100"]
    df_rank["perc_extra"] = (
        df_rank["total_extra"] / df_rank["total_horas"] * 100
    ).round(2)
    return df_rank.sort_values("total_extra", ascending=False)


def agrupar_dados_temporais(df: pd.DataFrame, agrupamento: str) -> pd.DataFrame:
    """Agrupa dados por período (Diário, Semanal, Mensal)"""
    colunas_agg = {
        "total_horas": "sum",
        "normal": "sum",
        "extra_50": "sum",
        "extra_100": "sum",
    }

    if agrupamento == "Semanal":
        # 'W' continua sendo aceito, mas recomenda-se 'W-SUN' ou similar se quiser precisão
        return df.set_index("data").resample("W").agg(colunas_agg).reset_index()
    elif agrupamento == "Mensal":
        # ALTERAÇÃO AQUI: De 'M' para 'ME' (Month End)
        return df.set_index("data").resample("ME").agg(colunas_agg).reset_index()
    else:  # Diário
        return df.groupby("data").agg(colunas_agg).reset_index()


def gerar_pdf_relatorio(df: pd.DataFrame, nome_funcionario: str) -> bytes:
    """Gera relatório em PDF do espelho de ponto"""
    df = df.copy()
    df["data"] = pd.to_datetime(df["data"])

    pdf = FPDF()
    pdf.add_page()

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    # Cabeçalho
    pdf.set_font("Arial", "B", 16)
    pdf.cell(190, 10, "KITAGAWA V2 - ESPELHO DE PONTO", ln=True, align="C")

    pdf.set_font("Arial", "", 11)
    pdf.cell(190, 8, f"Funcionario: {nome_funcionario}", ln=True, align="L")

    # ✅ FIX BUG #18: .min()/.max() retornam NaT em DataFrame vazio →
    # .strftime() em NaT levanta ValueError crashando a geração do PDF.
    _datas = df["data"].dropna()
    if not _datas.empty:
        data_min = _datas.min().strftime("%d/%m/%Y")
        data_max = _datas.max().strftime("%d/%m/%Y")
    else:
        data_min = data_max = "—"
    pdf.cell(190, 8, f"Periodo: {data_min} a {data_max}", ln=True, align="L")
    pdf.ln(5)

    # Cabeçalho da tabela
    pdf.set_font("Arial", "B", 10)
    pdf.set_fill_color(200, 220, 255)

    colunas = [
        ("Data", 35),
        ("Total (h)", 35),
        ("Normal (h)", 40),
        ("Extra 50%", 40),
        ("Extra 100%", 40),
    ]

    for nome, largura in colunas:
        pdf.cell(largura, 8, nome, 1, 0, "C", True)
    pdf.ln()

    # Dados
    pdf.set_font("Arial", "", 10)
    for _, row in df.iterrows():
        pdf.cell(35, 8, row["data"].strftime("%d/%m/%Y"), 1, 0, "C")
        pdf.cell(35, 8, f"{row['total_horas']:.2f}", 1, 0, "C")
        pdf.cell(40, 8, f"{row['normal']:.2f}", 1, 0, "C")
        pdf.cell(40, 8, f"{row['extra_50']:.2f}", 1, 0, "C")
        pdf.cell(40, 8, f"{row['extra_100']:.2f}", 1, 1, "C")

    return bytes(pdf.output(dest="S"))


# ==============================
# COMPONENTES DE VISUALIZAÇÃO
# ==============================


def renderizar_sidebar_seguranca():
    """Renderiza seção de segurança e backups na sidebar"""
    st.sidebar.subheader("🛡️ Segurança")

    files = glob.glob("backups/backup_ponto_*.db")
    if files:
        ultimo_backup = max(files, key=os.path.getmtime)
        data_backup = datetime.fromtimestamp(os.path.getmtime(ultimo_backup))
        st.sidebar.success(f"Último backup: {data_backup.strftime('%d/%m %H:%M')}")
    else:
        st.sidebar.error("⚠️ Nenhum backup encontrado!")

    if st.sidebar.button("💾 Backup Agora"):
        try:
            from gerenciar_backups import realizar_backup

            res = realizar_backup(descricao="manual_dash")
            if res:
                st.sidebar.toast("Backup realizado com sucesso!", icon="✅")
        except ImportError:
            st.sidebar.warning("Módulo de backup não disponível")


def renderizar_filtros(df: pd.DataFrame) -> dict:
    """Renderiza filtros na sidebar e retorna seleções"""
    st.sidebar.header("🎯 Filtros e Configurações")

    # Filtro de funcionário
    funcionarios = ["Todos"] + sorted(df["nome"].unique().tolist())
    funcionario_sel = st.sidebar.selectbox("👤 Funcionário", funcionarios)

    # Filtro de período — padrão: mês atual
    from datetime import date as _date
    _hoje = _date.today()
    _inicio_mes = _date(_hoje.year, _hoje.month, 1)
    data_min = df["data"].min()
    data_max = df["data"].max()
    # Garante que o padrão seja dentro do range disponível
    _default_ini = max(pd.Timestamp(_inicio_mes), data_min)
    _default_fim = data_max

    periodo = st.sidebar.date_input(
        "📅 Período",
        value=(_default_ini, _default_fim),
        min_value=data_min,
        max_value=data_max, format="DD/MM/YYYY")

    st.sidebar.divider()
    st.sidebar.subheader("⚙️ Visualização e Filtros")

    # Filtro de turno
    turnos = ["Todos"]
    if "turno" in df.columns:
        turnos += sorted(df["turno"].unique().tolist())
    turno_sel = st.sidebar.selectbox("🕐 Filtrar por Turno", turnos)

    # Agrupamento
    agrupamento = st.sidebar.radio(
        "📊 Agrupar Gráficos por:", ["Diário", "Semanal", "Mensal"], index=0
    )

    st.sidebar.divider()
    st.sidebar.subheader("🖼️ Ativar Gráficos")

    mostrar_comparativo = st.sidebar.toggle("📊 Comparativo Mensal", value=True)
    mostrar_heatmap = st.sidebar.toggle("🗺️ Mapa de Calor (Dias)", value=True)
    mostrar_alertas = st.sidebar.toggle("⚠️ Exibir Alertas de Compliance", value=True)

    # Métrica alvo
    metrica_alvo = st.sidebar.selectbox(
        "🎯 Métrica Principal", DashboardConfig.METRICAS_DISPONIVEIS
    )

    return {
        "funcionario": funcionario_sel,
        "periodo": periodo,
        "turno": turno_sel,
        "agrupamento": agrupamento,
        "mostrar_comparativo": mostrar_comparativo,
        "mostrar_heatmap": mostrar_heatmap,
        "mostrar_alertas": mostrar_alertas,
        "metrica_alvo": metrica_alvo,
    }


def renderizar_kpis(metricas: dict):
    """Renderiza KPIs principais"""
    st.subheader("📌 Indicadores-Chave de Performance")

    col1, col2, col3, col4 = st.columns(4)

    total = metricas["total_horas"]

    col1.metric(
        "⏱️ Horas Totais",
        f"{total:.2f}h",
        help="Soma de todas as horas trabalhadas no período",
    )

    col2.metric(
        "✅ Horas Normais",
        f"{metricas['normal']:.2f}h",
        delta=f"{(metricas['normal']/total*100):.1f}%" if total > 0 else "0%",
        help="Horas dentro da jornada regular",
    )

    col3.metric(
        "🔶 Extra 50%",
        f"{metricas['extra_50']:.2f}h",
        delta=f"{(metricas['extra_50']/total*100):.1f}%" if total > 0 else "0%",
        help="Horas extras com adicional de 50%",
    )

    col4.metric(
        "🔴 Extra 100%",
        f"{metricas['extra_100']:.2f}h",
        delta=f"{(metricas['extra_100']/total*100):.1f}%" if total > 0 else "0%",
        help="Horas extras com adicional de 100%",
    )


def renderizar_analise_funcionarios(
    df_ponto: pd.DataFrame, df_rank: pd.DataFrame, metricas: dict
):
    """Renderiza análise detalhada por funcionário"""
    st.subheader("👥 Análise por Funcionário")

    tab1, tab2, tab3 = st.tabs(["🏆 Ranking", "📊 Detalhamento", "💰 Custo Estimado"])

    with tab1:
        # Gráfico de ranking
        fig_rank = _px().bar(
            df_rank,
            x="nome",
            y=["extra_50", "extra_100"],
            title="🏆 Distribuição de Horas Extras por Funcionário",
            labels={"value": "Horas", "nome": "Funcionário"},
            barmode="stack",
            color_discrete_map=DashboardConfig.CORES,
        )
        fig_rank.update_layout(showlegend=True, legend_title_text="Tipo de Extra")
        _plotly_chart(fig_rank, use_container_width=True)

        # Tabela de ranking
        st.dataframe(
            df_rank[
                [
                    "nome",
                    "total_horas",
                    "normal",
                    "extra_50",
                    "extra_100",
                    "total_extra",
                    "perc_extra",
                ]
            ].rename(
                columns={
                    "nome": "Funcionário",
                    "total_horas": "Total (h)",
                    "normal": "Normal (h)",
                    "extra_50": "Extra 50% (h)",
                    "extra_100": "Extra 100% (h)",
                    "total_extra": "Total Extra (h)",
                    "perc_extra": "% Extra",
                }
            ), use_container_width=True,
            hide_index=True,
        )

    with tab2:
        # Gráfico de pizza
        fig_pizza = _go().Figure(
            data=[
                _go().Pie(
                    labels=["Horas Normais", "Extra 50%", "Extra 100%"],
                    values=[
                        metricas["normal"],
                        metricas["extra_50"],
                        metricas["extra_100"],
                    ],
                    hole=0.4,
                    marker_colors=[
                        DashboardConfig.CORES["normal"],
                        DashboardConfig.CORES["extra_50"],
                        DashboardConfig.CORES["extra_100"],
                    ],
                )
            ]
        )
        fig_pizza.update_layout(title="🥧 Distribuição de Tipos de Horas")
        _plotly_chart(fig_pizza, use_container_width=True)

    with tab3:
        renderizar_analise_custo(df_rank, metricas)


def renderizar_analise_custo(df_rank: pd.DataFrame, metricas: dict):
    """Renderiza análise de custo estimado"""
    st.write("💡 **Estimativa de Custo com Base em Valor/Hora**")

    valor_hora_base = st.number_input(
        "Valor da hora normal (R$)", min_value=0.0, value=50.0, step=5.0
    )

    if valor_hora_base > 0:
        custo_normal = metricas["normal"] * valor_hora_base
        custo_extra_50 = metricas["extra_50"] * valor_hora_base * 1.5
        custo_extra_100 = metricas["extra_100"] * valor_hora_base * 2.0
        custo_total = custo_normal + custo_extra_50 + custo_extra_100

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("💵 Custo Normal", f"R$ {custo_normal:,.2f}")
        col2.metric("💵 Custo Extra 50%", f"R$ {custo_extra_50:,.2f}")
        col3.metric("💵 Custo Extra 100%", f"R$ {custo_extra_100:,.2f}")
        col4.metric("💰 Custo Total", f"R$ {custo_total:,.2f}")

        # Gráfico de custo por funcionário
        df_custo = df_rank.copy()
        df_custo["custo_normal"] = df_custo["normal"] * valor_hora_base
        df_custo["custo_extra_50"] = df_custo["extra_50"] * valor_hora_base * 1.5
        df_custo["custo_extra_100"] = df_custo["extra_100"] * valor_hora_base * 2.0
        df_custo["custo_total"] = (
            df_custo["custo_normal"]
            + df_custo["custo_extra_50"]
            + df_custo["custo_extra_100"]
        )

        fig_custo = _px().bar(
            df_custo.sort_values("custo_total", ascending=False),
            x="nome",
            y="custo_total",
            text="custo_total",
            title="💰 Custo Total por Funcionário",
            labels={"custo_total": "Custo (R$)", "nome": "Funcionário"},
        )

        fig_custo.update_traces(
            hovertemplate="Funcionário: %{x}<br>Total: R$ %{y:.2f}<extra></extra>",
            texttemplate="R$ %{y:,.2f}",
            textposition="outside",
            cliponaxis=False,
        )

        fig_custo.update_layout(
            separators=",.",
            yaxis_tickprefix="R$ ",
            yaxis_tickformat=",.2f",
            margin=dict(t=50, b=50, l=50, r=50),
        )

        _plotly_chart(fig_custo, use_container_width=True)


def renderizar_analise_temporal(df_ponto: pd.DataFrame, config: dict):
    """Renderiza análise temporal com gráficos"""
    st.subheader(f"📈 Análise Temporal ({config['agrupamento']})")

    # Dados agrupados
    df_tempo = agrupar_dados_temporais(df_ponto, config["agrupamento"])

    # Gráfico de linha - métrica principal
    fig_linha_metrica = _px().line(
        df_tempo,
        x="data",
        y=config["metrica_alvo"],
        title=f"Evolução de {config['metrica_alvo']}",
        markers=True,
    )
    _plotly_chart(fig_linha_metrica, use_container_width=True)

    # Gráfico de evolução completo
    fig_linha = _go().Figure()

    fig_linha.add_trace(
        _go().Scatter(
            x=df_tempo["data"],
            y=df_tempo["total_horas"],
            mode="lines+markers",
            name="Total",
            line=dict(color=DashboardConfig.CORES["total"], width=2),
        )
    )

    fig_linha.add_trace(
        _go().Scatter(
            x=df_tempo["data"],
            y=df_tempo["normal"],
            mode="lines",
            name="Normal",
            line=dict(color=DashboardConfig.CORES["normal"], width=1, dash="dash"),
        )
    )

    fig_linha.update_layout(
        title="📊 Evolução de Horas Trabalhadas",
        xaxis_title="Data",
        yaxis_title="Horas",
        hovermode="x unified",
    )
    _plotly_chart(fig_linha, use_container_width=True)

    # Comparativo mensal
    if config["mostrar_comparativo"] and "mes" in df_ponto.columns:
        df_mensal = (
            df_ponto.groupby("mes")
            .agg({"total_horas": "sum", "extra_50": "sum", "extra_100": "sum"})
            .reset_index()
        )

        fig_mensal = _px().bar(
            df_mensal,
            x="mes",
            y=["extra_50", "extra_100"],
            title="📅 Horas Extras por Mês",
            labels={"value": "Horas", "mes": "Mês"},
            barmode="group",
            color_discrete_map=DashboardConfig.CORES,
        )
        _plotly_chart(fig_mensal, use_container_width=True)

    # Heatmap semanal
    if config["mostrar_heatmap"] and "dia_semana" in df_ponto.columns:
        df_heatmap = (
            df_ponto.groupby("dia_semana")["total_horas"]
            .mean()
            .reindex(DashboardConfig.ORDEM_DIAS_SEMANA)
            .fillna(0).infer_objects(copy=False)
        )

        fig_heat = _go().Figure(
            data=_go().Bar(
                x=DashboardConfig.LABELS_DIAS_SEMANA,
                y=df_heatmap.values,
                marker_color=df_heatmap.values,
                marker_colorscale="RdYlGn_r",
                text=df_heatmap.values.round(2),
                textposition="auto",
            )
        )

        fig_heat.update_layout(
            title="🗓️ Média de Horas por Dia da Semana",
            xaxis_title="Dia da Semana",
            yaxis_title="Média de Horas",
        )
        _plotly_chart(fig_heat, use_container_width=True)


def renderizar_alertas_compliance(df_ponto: pd.DataFrame, df_rank: pd.DataFrame):
    """Renderiza alertas e compliance"""
    st.subheader("⚠️ Alertas e Compliance")

    col1, col2 = st.columns(2)

    with col1:
        limite_extra = st.slider(
            "Limite de horas extras no período",
            min_value=10,
            max_value=200,
            value=40,
            step=5,
        )

    with col2:
        # Altere o 'value=10' para o limite de jornada diária (ex: 12h)
        limite_diario = st.slider(
            "Limite de horas por dia", 
            min_value=8, 
            max_value=16, 
            value=12,  # Exemplo: mudando de 10 para 12h
            step=1
        )

    # Alerta de excesso de extras
    df_alerta_extra = df_rank[df_rank["total_extra"] > limite_extra]

    if not df_alerta_extra.empty:
        st.error(
            f"🚨 {len(df_alerta_extra)} funcionário(s) acima do limite de {limite_extra}h extras"
        )
        st.dataframe(
            df_alerta_extra[["nome", "total_extra", "perc_extra"]].rename(
                columns={
                    "nome": "Funcionário",
                    "total_extra": "Total Extra (h)",
                    "perc_extra": "% Extra",
                }
            ), use_container_width=True,
            hide_index=True,
        )
    else:
        st.success(
            f"✅ Todos os funcionários dentro do limite de {limite_extra}h extras"
        )

    # Alerta de excesso diário
    df_alerta_diario = df_ponto[df_ponto["total_horas"] > limite_diario]

    if not df_alerta_diario.empty:
        st.warning(
            f"⚠️ {len(df_alerta_diario)} registro(s) com jornada acima de {limite_diario}h"
        )
        with st.expander("Ver detalhes"):
            st.dataframe(
                df_alerta_diario[["nome", "data", "total_horas"]]
                .sort_values("total_horas", ascending=False)
                .rename(
                    columns={
                        "nome": "Funcionário",
                        "data": "Data",
                        "total_horas": "Horas",
                    }
                ), use_container_width=True,
                hide_index=True,
            )
    else:
        st.success(f"✅ Todas as jornadas dentro do limite de {limite_diario}h diárias")


def renderizar_tabela_analitica(df_ponto: pd.DataFrame):
    """Renderiza tabela analítica detalhada"""
    st.subheader("📋 Visão Analítica Detalhada")

    df_exibicao = df_ponto.sort_values(["nome", "data"]).copy()
    df_exibicao["perc_extra"] = (
        (df_exibicao["extra_50"] + df_exibicao["extra_100"])
        / df_exibicao["total_horas"]
        * 100
    ).round(2)

    st.dataframe(
        df_exibicao, use_container_width=True,
        hide_index=True,
        column_config={
            "data": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
            "total_horas": st.column_config.NumberColumn("Total (h)", format="%.2f"),
            "normal": st.column_config.NumberColumn("Normal (h)", format="%.2f"),
            "extra_50": st.column_config.NumberColumn("Extra 50% (h)", format="%.2f"),
            "extra_100": st.column_config.NumberColumn("Extra 100% (h)", format="%.2f"),
            "perc_extra": st.column_config.NumberColumn("% Extra", format="%.2f%%"),
        },
    )

def renderizar_exportacao(
    df_exibicao: pd.DataFrame, df_rank: pd.DataFrame, funcionario_sel: str
):
    """Renderiza opções de exportação"""
    st.subheader("📤 Exportar Relatórios")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        csv_bin = df_exibicao.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Dados (CSV)", csv_bin, "relatorio_ponto.csv", "text/csv")

    with col2:
        try:
            pdf_bin = gerar_pdf_relatorio(df_exibicao, funcionario_sel)
            nome_arquivo = funcionario_sel.replace(" ", "_").lower()
            st.download_button(
                "📄 Gerar PDF", pdf_bin, f"ponto_{nome_arquivo}.pdf", "application/pdf"
            )
        except Exception as e:
            st.error(f"Erro ao gerar PDF: {e}")

    with col3:
        st.info("📸 **PNG:** Use o ícone da câmera no topo dos gráficos.")

    with col4:
        resumo_bin = df_rank.to_csv(index=False).encode("utf-8")
        st.download_button(
            "📊 Resumo (CSV)", resumo_bin, "resumo_geral.csv", "text/csv"
        )


def renderizar_analise_turnos(df_funcionarios: pd.DataFrame):
    """Renderiza análise de turnos (custos e quantidades)"""
    if df_funcionarios is None or df_funcionarios.empty:
        return

    st.subheader("🕐 Análise por Turno")

    col1, col2 = st.columns(2)

    with col1:
        # Custo por turno
        df_custo_turno = (
            df_funcionarios.groupby("turno")["salario_base"].sum().reset_index()
        )

        fig_custo = _px().bar(
            df_custo_turno,
            x="turno",
            y="salario_base",
            text="salario_base",
            title="Custo de Salário Base por Turno",
            labels={"salario_base": "Custo Total (R$)", "turno": "Turno"},
        )

        fig_custo.update_traces(texttemplate="R$ %{text:,.2f}", textposition="outside")

        _plotly_chart(fig_custo, use_container_width=True)

    with col2:
        # Quantidade por turno
        df_qtd_turno = (
            df_funcionarios.groupby("turno").size().reset_index(name="quantidade")
        )

        fig_qtd = _px().bar(
            df_qtd_turno,
            x="turno",
            y="quantidade",
            text="quantidade",
            title="Quantidade de Funcionários por Turno",
            color="turno",
        )

        fig_qtd.update_traces(textposition="outside")
        _plotly_chart(fig_qtd, use_container_width=True)


# ==============================
# FUNÇÃO PRINCIPAL
# ==============================


def mostrar_dashboard_avancado(
    df: pd.DataFrame, df_funcionarios: Optional[pd.DataFrame] = None
):
    """
    Função principal do dashboard avançado

    Args:
        df: DataFrame com dados de ponto
        df_funcionarios: DataFrame com dados de funcionários (opcional)
    """
    st.title("📊 Dashboard Avançado de Ponto e Horas Extras")

    # Validação inicial
    if df is None or df.empty:
        st.warning("Nenhum dado disponível para análise.")
        return

    # Preparar dados
    df = preparar_dados(df)

    # Renderizar sidebar
    renderizar_sidebar_seguranca()
    config = renderizar_filtros(df)

    # Aplicar filtros
    df_ponto = aplicar_filtros(
        df, config["funcionario"], config["periodo"], config["turno"]
    )

    if df_ponto.empty:
        st.warning("Nenhum dado encontrado com os filtros aplicados.")
        return

    # Calcular métricas gerais
    metricas = calcular_metricas_gerais(df_ponto)
    df_rank = calcular_ranking_funcionarios(df_ponto)

    # Renderizar análise de turnos (se dados disponíveis)
    if df_funcionarios is not None and not df_funcionarios.empty:
        renderizar_analise_turnos(df_funcionarios)
        st.divider()

    # Renderizar KPIs
    renderizar_kpis(metricas)
    st.divider()

    # Renderizar análise por funcionário
    renderizar_analise_funcionarios(df_ponto, df_rank, metricas)
    st.divider()

    # Renderizar análise temporal
    renderizar_analise_temporal(df_ponto, config)
    st.divider()

    # Renderizar alertas (se ativado)
    if config["mostrar_alertas"]:
        renderizar_alertas_compliance(df_ponto, df_rank)
        st.divider()

    # Renderizar tabela analítica
    renderizar_tabela_analitica(df_ponto)
    st.divider()

    # Renderizar exportação
    df_exibicao = df_ponto.sort_values(["nome", "data"]).copy()
    df_exibicao["perc_extra"] = (
        (df_exibicao["extra_50"] + df_exibicao["extra_100"])
        / df_exibicao["total_horas"]
        * 100
    ).round(2)

    renderizar_exportacao(df_exibicao, df_rank, config["funcionario"])

    # Rodapé
    st.divider()
    st.caption(
        f"📊 Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')} | Kitagawa v2.0"
    )


# ==============================
# EXPORTAR FUNÇÃO PRINCIPAL
# ==============================

__all__ = ["mostrar_dashboard_avancado"]
