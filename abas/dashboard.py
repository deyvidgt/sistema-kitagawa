# -*- coding: utf-8 -*-
"""
abas/dashboard.py
==================
Ponto de entrada do Dashboard Operacional — Sistema Kitagawa.

Módulo dividido em 2026.4:
  • dashboard_dados.py    — constantes + consultas cacheadas ao banco
  • dashboard_graficos.py — funções de gráfico e análise avançada
  • dashboard.py          — widget de clima + aba_dashboard() (ponto de entrada)

Uso:
    from abas.dashboard import aba_dashboard
"""
from __future__ import annotations

from html import escape as _esc_html
import logging
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection
try:
    from utils.formatadores import formatar_moeda, MESES_PT
except ImportError:
    from formatadores import formatar_moeda, MESES_PT
try:
    from utils.calculos import JORNADA_MENSAL
except ImportError:
    from calculos import JORNADA_MENSAL
try:
    from utils.download_utils import plotly_chart as _plotly_chart, reset_plotly_counter as _reset_plotly_counter
except ImportError:
    from download_utils import plotly_chart as _plotly_chart, reset_plotly_counter as _reset_plotly_counter

from abas.dashboard_dados import (
    _AZUL, _AZUL_MED, _AZUL_CLA, _VERDE, _LARANJA, _VERMELHO, _CINZA, _AMARELO,
    _CORES_STATUS, _PLOTLY_TEMPLATE,
    _dados_funcionarios, _dados_registros, _dados_escala, _dados_banco_horas,
    _dados_historico_12m,
)
from abas.dashboard_graficos import (
    _plotly_layout, _enriquecer_registros, _kpis_dia,
    _gauge_extras, _heatmap_presenca, _linha_tendencia,
    _sunburst_horas, _treemap_custo, _waterfall_folha,
    _scatter_produtividade, _ranking_extras, _grafico_banco_horas,
    _pizza_status, _alertas_compliance, _painel_filtros,
    _adv_agrupar_temporal, _adv_fig_temporal, _adv_fig_heatmap_dia_semana,
    _adv_fig_turno_custo, _adv_fig_extras_pizza, _adv_fig_ranking_enriquecido,
    _adv_tabela_analitica, _secao_analise_avancada,
    _kpi_absenteismo, _kpi_turnover, _kpi_custo_extras_pct,
    _kpi_ranking_horas_extras, _dados_admissoes_demissoes,
)

try:
    from plotly.subplots import make_subplots
    import plotly.graph_objects as go
except ImportError:
    pass


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)


@st.cache_data(ttl=300, show_spinner=False, max_entries=100)
def _fig_cacheada(nome: str, hoje: str, a=None, b=None, c=None):
    """Figura Plotly cacheada pelo conteúdo dos dados (+ data de hoje).

    Montar as ~10 figuras do Dashboard (update_layout/validação do Plotly) era
    o grosso do custo de cada clique na aba; recuperar uma figura do cache custa
    ~10ms. `hoje` entra na chave porque várias usam date.today() (mês atual).
    Lookup por nome no módulo para que monkeypatch em testes continue valendo.
    """
    args = [x for x in (a, b, c) if x is not None]
    return globals()[nome](*args)


@st.cache_data(ttl=120, show_spinner=False)
def _resumo_mes(mes: int, ano: int) -> dict:
    """Resumo do mês para o comparativo (2 consultas) — cacheado 120s."""
    _filtro = f"{ano}-{mes:02d}-%"
    with get_connection() as _c:
        _row = _c.execute(
            """
            SELECT
                COUNT(DISTINCT nome)          AS funcionarios,
                COALESCE(SUM(normal),0)       AS horas_normais,
                COALESCE(SUM(extra_50+extra_100),0) AS horas_extras,
                COALESCE(SUM(total_horas),0)  AS total_horas,
                COUNT(*)                      AS registros
            FROM registros WHERE data LIKE ?
            """,
            (_filtro,),
        ).fetchone()
        _fat  = _c.execute(
            "SELECT COUNT(*) FROM atestados WHERE data_inicio LIKE ?",
            (_filtro,)
        ).fetchone()
    return {
        "funcionarios": _row[0] or 0,
        "horas_normais": round(_row[1] or 0, 1),
        "horas_extras":  round(_row[2] or 0, 1),
        "total_horas":   round(_row[3] or 0, 1),
        "registros":     _row[4] or 0,
        "atestados":     _fat[0] if _fat else 0,
    }


def _fig(nome: str, *args):
    from datetime import date as _d
    return _fig_cacheada(nome, _d.today().isoformat(), *args)


# ── Re-exportações públicas ───────────────────────────────────────────────────
# Funções internas re-exportadas aqui para manter API estável.
# Testes e outros módulos podem importar de 'utils.dashboard' ou 'abas.dashboard'.
# Qualquer renomeação/movimentação interna deve manter estas re-exportações.
__all__ = [
    "aba_dashboard",
    "_enriquecer_registros",
    "_gauge_extras",
    "_plotly_layout",
    "_heatmap_presenca",
    "_linha_tendencia",
    "_ranking_extras",
    "_grafico_banco_horas",
]


# ─────────────────────────────────────────────────────────────────────────────
# WIDGET DE CLIMA — São Francisco de Sales, MG
# Usa Open-Meteo (gratuito, sem chave de API)
# ─────────────────────────────────────────────────────────────────────────────

_CIDADE_CLIMA    = "São Francisco de Sales, MG"
_LAT_CLIMA       = -19.858
_LON_CLIMA       = -49.789
_URL_CLIMA       = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude={lat}&longitude={lon}"
    "&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,"
    "weathercode,windspeed_10m_max"
    "&current_weather=true"
    "&timezone=America%2FSao_Paulo"
    "&forecast_days=4"
)
_WMO_DESC = {
    0: ("☀️", "Céu limpo"),    1: ("🌤️", "Principalmente limpo"),
    2: ("⛅", "Parcialmente nublado"),  3: ("☁️", "Nublado"),
    45: ("🌫️", "Nevoeiro"),    48: ("🌫️", "Nevoeiro c/ geada"),
    51: ("🌦️", "Garoa leve"),  53: ("🌦️", "Garoa moderada"),  55: ("🌧️", "Garoa intensa"),
    61: ("🌧️", "Chuva leve"),  63: ("🌧️", "Chuva moderada"),  65: ("🌧️", "Chuva forte"),
    71: ("🌨️", "Neve leve"),   73: ("🌨️", "Neve moderada"),   75: ("❄️", "Neve forte"),
    80: ("🌦️", "Pancadas leves"), 81: ("🌧️", "Pancadas mod."), 82: ("⛈️", "Pancadas fortes"),
    95: ("⛈️", "Trovoada"),    96: ("⛈️", "Trovoada c/ granizo"), 99: ("⛈️", "Trovoada forte"),
}
_DIAS_SEMANA = ["Seg","Ter","Qua","Qui","Sex","Sáb","Dom"]
_MESES_ABREV = ["Jan","Fev","Mar","Abr","Mai","Jun","Jul","Ago","Set","Out","Nov","Dez"]


@st.cache_data(ttl=300, show_spinner=False)
def _aniversariantes_mes(mes: int) -> list:
    """Retorna aniversariantes do mês — cache de 5 min."""
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT nome, data_nascimento
                FROM funcionarios
                WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')
                  AND data_nascimento IS NOT NULL AND data_nascimento != ''
                  AND CAST(strftime('%m', data_nascimento) AS INTEGER) = ?
                ORDER BY CAST(strftime('%d', data_nascimento) AS INTEGER)
                """,
                conn, params=[mes],
            )
        hoje = date.today()
        result = []
        for _, r in df.iterrows():
            try:
                dn = pd.to_datetime(r["data_nascimento"]).date()
                idade = hoje.year - dn.year - ((hoje.month, hoje.day) < (dn.month, dn.day))
                result.append({
                    "nome": r["nome"], "dia": dn.day,
                    "idade": idade, "hoje": (dn.day == hoje.day and dn.month == hoje.month),
                })
            except Exception:
                pass
        return result
    except Exception:
        return []


@st.cache_data(ttl=1800, show_spinner=False)   # cache de 30 min
def _buscar_clima() -> dict | None:
    """Busca previsão do tempo via Open-Meteo. Retorna None em caso de falha."""
    try:
        import urllib.request, json as _json
        url = _URL_CLIMA.format(lat=_LAT_CLIMA, lon=_LON_CLIMA)
        with urllib.request.urlopen(url, timeout=2) as resp:
            return _json.loads(resp.read().decode())
    except Exception as _e:
        logger.debug("clima Open-Meteo: %s", _e)
        return None


def _widget_clima() -> None:
    """Renderiza o card de clima no Dashboard."""
    dados = _buscar_clima()
    if dados is None:
        return  # falha silenciosa — não mostra nada

    try:
        cw      = dados.get("current_weather", {})
        temp_at = cw.get("temperature", "?")
        vento   = cw.get("windspeed", "?")
        wcode   = int(cw.get("weathercode", 0))
        emoji_at, desc_at = _WMO_DESC.get(wcode, ("🌡️", "Tempo atual"))

        daily    = dados.get("daily", {})
        datas    = daily.get("time", [])
        t_max    = daily.get("temperature_2m_max", [])
        t_min    = daily.get("temperature_2m_min", [])
        chuva    = daily.get("precipitation_sum", [])
        wcodes   = daily.get("weathercode", [])
        ventos   = daily.get("windspeed_10m_max", [])

        hoje = date.today()

        with st.container(border=True):
            _col_titulo, _col_atual = st.columns([2, 1])

            with _col_titulo:
                st.markdown(
                    f"<div style='font-weight:700;font-size:1rem;margin-bottom:2px;'>"
                    f"🌤️ Clima — {_CIDADE_CLIMA}</div>"
                    f"<div style='font-size:.78rem;color:#888;'>"
                    f"Agora: {emoji_at} {desc_at} · {temp_at}°C · 💨 {vento} km/h</div>",
                    unsafe_allow_html=True,
                )
            with _col_atual:
                _is_chuva = len(chuva) > 0 and float(chuva[0] or 0) > 1
                _alerta = "⚠️ **Chuva hoje**" if _is_chuva else "✅ Sem chuva"
                st.markdown(
                    f"<div style='text-align:right;font-size:.82rem;margin-top:4px;'>"
                    f"{_alerta}</div>",
                    unsafe_allow_html=True,
                )

            # Próximos 3 dias (index 1, 2, 3 — hoje é 0)
            _dias_cols = st.columns(min(3, len(datas) - 1))
            for _i, _col in enumerate(_dias_cols, start=1):
                if _i >= len(datas):
                    break
                try:
                    _d = date.fromisoformat(datas[_i])
                    _dia_nome = _DIAS_SEMANA[_d.weekday()]
                    _dia_str  = f"{_dia_nome} {_d.day}/{_d.month}"
                    _wc   = int(wcodes[_i]) if _i < len(wcodes) else 0
                    _em, _dc = _WMO_DESC.get(_wc, ("🌡️", "—"))
                    _mx  = f"{t_max[_i]:.0f}" if _i < len(t_max) and t_max[_i] is not None else "?"
                    _mn  = f"{t_min[_i]:.0f}" if _i < len(t_min) and t_min[_i] is not None else "?"
                    _ch  = float(chuva[_i] or 0) if _i < len(chuva) else 0
                    _vt  = f"{ventos[_i]:.0f}" if _i < len(ventos) and ventos[_i] is not None else "?"
                    _bg  = "#fff3e0" if _ch > 5 else "#f0f8f0"
                    with _col:
                        st.markdown(
                            f"<div style='background:{_bg};border-radius:8px;padding:7px 8px;"
                            f"text-align:center;border:1px solid #e0e0e0;'>"
                            f"<div style='font-size:.75rem;font-weight:600;color:#555;'>{_dia_str}</div>"
                            f"<div style='font-size:1.4rem;margin:3px 0;'>{_em}</div>"
                            f"<div style='font-size:.8rem;font-weight:700;'>{_mx}° / {_mn}°</div>"
                            f"<div style='font-size:.72rem;color:#1565c0;'>💧 {_ch:.1f}mm</div>"
                            f"<div style='font-size:.7rem;color:#777;'>💨 {_vt} km/h</div>"
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                except Exception:
                    pass

            st.caption(
                "Fonte: [Open-Meteo](https://open-meteo.com) · Atualiza a cada 30 min · "
                f"Coordenadas: {_LAT_CLIMA}°S, {abs(_LON_CLIMA)}°W"
            )
    except Exception as _e_clima:
        logger.debug("_widget_clima render: %s", _e_clima)


def aba_dashboard() -> None:
    # Reseta o contador de chaves dos botões "📷 Baixar PNG" para garantir
    # que a chave seja idêntica em cada render — sem isso o clique nunca é detectado.
    _reset_plotly_counter()

    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina("Dashboard Operacional", subtitulo="Visão consolidada de horas, custos, presença e alertas de compliance.", icone="📊")
    st.info(
        "**O que você encontra aqui:** KPIs do dia · comparativo mês a mês · "
        "horas extras por turno e equipe · heatmap de presença · custo da folha · "
        "banco de horas. Use os filtros de equipe e período para recortar a análise."
    )

    # ── Badge de período operacional ─────────────────────────────────────────
    try:
        from utils.periodo_empresa import get_periodo_ativo, PERIODOS
        import pandas as _pd_per
        _per_ativo = get_periodo_ativo()
        if _per_ativo:
            _cfg_per = PERIODOS.get(_per_ativo["periodo"], {})
            _icone_per = _cfg_per.get("icone", "📅")
            _cor_per   = _cfg_per.get("cor", "#555")
            _bg_per    = _cfg_per.get("cor_bg", "#f5f5f5")
            _borda_per = _cfg_per.get("cor_borda", "#ccc")
            try:
                _inicio_per = _pd_per.to_datetime(_per_ativo["data_inicio"]).strftime("%d/%m/%Y")
                _dias_per = (date.today() - date.fromisoformat(_per_ativo["data_inicio"])).days
                _dias_str = f"{_dias_per}d"
            except Exception:
                _inicio_per, _dias_str = "—", "—"
            st.markdown(
                f"""<div style="background:{_bg_per};border:1.5px solid {_borda_per};
                    border-radius:8px;padding:.55rem 1rem;margin-bottom:.75rem;
                    display:flex;align-items:center;gap:.6rem;">
                    <span style="font-size:1.1rem;">{_icone_per}</span>
                    <span style="font-weight:600;color:{_cor_per};font-size:.9rem;">
                        {_per_ativo["periodo"]}</span>
                    <span style="color:#888;font-size:.82rem;">
                        · desde {_inicio_per} · {_dias_str} em andamento</span>
                </div>""",
                unsafe_allow_html=True,
            )
    except Exception as _e_per_dash:
        logger.debug("dashboard: badge período operacional — %s", _e_per_dash)

    # ── Badge de alertas — link para aba dedicada ────────────────────────────
    # O expander foi removido: a aba "Alertas" oferece experiência completa
    # com filtros, cards e exportação CSV sem comprimir o Dashboard.
    try:
        # Fonte única cacheada (gerar_todos_alertas direto = ~17 conexões por rerun)
        from abas.home_v2 import _alertas_rh_cached
        _tots = _alertas_rh_cached()
        if _tots:
            _crit = sum(1 for a in _tots if a.severidade == "CRÍTICA")
            _alto = sum(1 for a in _tots if a.severidade == "ALTA")
            _cor_badge = "#c62828" if _crit > 0 else "#e65100" if _alto > 0 else "#f9a825"
            _icone_b   = "🔴" if _crit > 0 else "🟠" if _alto > 0 else "🟡"
            col_badge, _ = st.columns([2, 5])
            with col_badge:
                if st.button(
                    f"{_icone_b} {len(_tots)} alerta(s) pendente(s) — ver Central de Alertas",
                    key="dash_btn_ir_alertas",
                    width="stretch",
                    help="Clique para abrir a aba de Alertas",
                ):
                    st.session_state["_navegar_para_aba"] = "Alertas"
                    st.rerun()
    except Exception as e:
        logger.debug("Alertas RH badge: %s", e)

    # ── Clima — São Francisco de Sales, MG ───────────────────────────────────
    _widget_clima()

    # ── Aniversariantes do mês ────────────────────────────────────────────────
    try:
        _hoje_aniv = date.today()
        _mes_aniv  = _hoje_aniv.month
        _MESES_PT  = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho",
                      "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]
        _aniversariantes = _aniversariantes_mes(_mes_aniv)
        if _aniversariantes:
            _n = len(_aniversariantes)
            _hoje_lst = [a for a in _aniversariantes if a["hoje"]]
            _emoji_tit = "🎂" if _hoje_lst else "🎁"
            _titulo = (
                f"{_emoji_tit} Aniversariantes de {_MESES_PT[_mes_aniv - 1]} ({_n})"
            )
            with st.expander(_titulo, expanded=bool(_hoje_lst)):
                _cols_aniv = st.columns(min(_n, 4))
                for _i, _a in enumerate(_aniversariantes):
                    with _cols_aniv[_i % len(_cols_aniv)]:
                        _destaque = "🎂 **HOJE!**" if _a["hoje"] else f"Dia {_a['dia']:02d}"
                        _bg = "#fff8e1" if _a["hoje"] else "transparent"
                        st.markdown(
                            f"<div style='background:{_bg};border-radius:8px;"
                            f"padding:8px 10px;margin-bottom:6px;border:1px solid "
                            f"{'#ffd54f' if _a['hoje'] else '#e8ecf0'};'>"
                            f"<div style='font-weight:600;font-size:.9rem;'>"
                            f"{'🎂' if _a['hoje'] else '🎁'} {_esc_html(str(_a['nome']))}</div>"
                            f"<div style='font-size:.78rem;color:#888;margin-top:2px;'>"
                            f"{_destaque} · {_a['idade']} anos</div></div>",
                            unsafe_allow_html=True,
                        )
    except Exception as _e_aniv:
        logger.debug("dashboard: aniversariantes — %s", _e_aniv)

    # ── Carregamento de dados ─────────────────────────────────────────────────
    try:
        df_f  = _dados_funcionarios()
        df_esc = _dados_escala(60)
        df_bh  = _dados_banco_horas()
    except Exception as e:
        st.error(f"❌ Erro ao carregar dados: {e}")
        return

    if df_f.empty:
        st.warning("⚠️ Nenhum funcionário ativo. Cadastre colaboradores na aba Funcionários.")
        return

    # ── Filtros ──────────────────────────────────────────────────────────────
    cfg = _painel_filtros(df_f)

    # Filtra funcionários
    df_f_fil = df_f.copy()
    if cfg["equipe"] != "Todas":
        df_f_fil = df_f_fil[df_f_fil["equipe"] == cfg["equipe"]]
    if cfg["turno"] != "Todos":
        df_f_fil = df_f_fil[df_f_fil["turno"] == cfg["turno"]]

    # Registros do período selecionado
    try:
        df_r_raw = _dados_registros(cfg["dias"])
    except Exception:
        df_r_raw = pd.DataFrame()

    if not df_r_raw.empty and not df_f_fil.empty:
        nomes_fil = set(df_f_fil["nome"])
        df_r = _enriquecer_registros(
            df_r_raw[df_r_raw["nome"].isin(nomes_fil)].copy(), df_f_fil
        )
    else:
        df_r = pd.DataFrame()

    # ── KPIs do dia ─────────────────────────────────────────────────────────
    divisor_secao()
    _kpis_dia(df_f_fil, df_esc)
    divisor_secao()

    # ── Comparativo Mês a Mês ────────────────────────────────────────────────
    try:
        _hoje_cmp   = date.today()
        _mes_cmp    = _hoje_cmp.month
        _ano_cmp    = _hoje_cmp.year
        _mes_ant    = (_mes_cmp - 2) % 12 + 1
        _ano_ant    = _ano_cmp if _mes_cmp > 1 else _ano_cmp - 1
        _MESES_ABREV = ["Jan","Fev","Mar","Abr","Mai","Jun",
                         "Jul","Ago","Set","Out","Nov","Dez"]

        _atual = _resumo_mes(_mes_cmp, _ano_cmp)
        _ant   = _resumo_mes(_mes_ant, _ano_ant)

        def _delta(a, b):
            """Variação de b→a com seta."""
            if b == 0:
                return None, "off"
            pct = (a - b) / b * 100
            return f"{pct:+.1f}%", "normal"

        with st.expander(
            f"📅 Comparativo: {_MESES_ABREV[_mes_cmp-1]}/{_ano_cmp} vs "
            f"{_MESES_ABREV[_mes_ant-1]}/{_ano_ant}",
            expanded=True,
        ):
            _c1, _c2, _c3, _c4 = st.columns(4)
            _d, _dc = _delta(_atual["total_horas"], _ant["total_horas"])
            _c1.metric("⏱️ Total horas",
                       f"{num_br(_atual['total_horas'], '.0f')}h",
                       delta=_d, delta_color=_dc,
                       help=f"Mês anterior: {num_br(_ant['total_horas'], '.0f')}h")
            _d, _dc = _delta(_atual["horas_extras"], _ant["horas_extras"])
            _c2.metric("⚡ Horas extras",
                       f"{num_br(_atual['horas_extras'], '.1f')}h",
                       delta=_d, delta_color="inverse",
                       help=f"Mês anterior: {num_br(_ant['horas_extras'], '.1f')}h — extras altas = custo maior")
            _d, _dc = _delta(_atual["atestados"], _ant["atestados"])
            _c3.metric("🏥 Atestados",
                       _atual["atestados"],
                       delta=_d, delta_color="inverse",
                       help=f"Mês anterior: {_ant['atestados']}")
            _d, _dc = _delta(_atual["registros"], _ant["registros"])
            _c4.metric("📋 Registros de ponto",
                       _atual["registros"],
                       delta=_d, delta_color=_dc,
                       help=f"Mês anterior: {_ant['registros']}")

            # Mini-tabela comparativa
            _df_cmp = pd.DataFrame({
                "Indicador": ["Funcionários com ponto", "Horas normais",
                              "Horas extras", "Total horas", "Atestados"],
                f"{_MESES_ABREV[_mes_ant-1]}/{_ano_ant}": [
                    str(_ant["funcionarios"]), f"{_ant['horas_normais']:.0f}h",
                    f"{_ant['horas_extras']:.1f}h", f"{_ant['total_horas']:.0f}h",
                    str(_ant["atestados"]),
                ],
                f"{_MESES_ABREV[_mes_cmp-1]}/{_ano_cmp}": [
                    str(_atual["funcionarios"]), f"{_atual['horas_normais']:.0f}h",
                    f"{_atual['horas_extras']:.1f}h", f"{_atual['total_horas']:.0f}h",
                    str(_atual["atestados"]),
                ],
            })
            st.dataframe(_df_cmp, width="stretch", hide_index=True)
    except Exception as _e_cmp:
        logger.debug("dashboard comparativo mês a mês: %s", _e_cmp)

    # ── KPIs de RH ──────────────────────────────────────────────────────────
    with st.expander("📊 KPIs de RH — Absenteísmo · Turnover · Custo de Extras · Ranking", expanded=True):

        # Filtro por equipe (novo — granularidade por equipe)
        _equipes_kpi = ["Todas as equipes"]
        if "equipe" in df_f_fil.columns:
            _eq_disponiveis = sorted(df_f_fil["equipe"].dropna().unique().tolist())
            if _eq_disponiveis:
                _equipes_kpi += _eq_disponiveis
        _sel_equipe = st.selectbox(
            "🏭 Filtrar por equipe:",
            _equipes_kpi,
            key="kpi_sel_equipe",
        )
        # Aplica filtro nos DataFrames passados aos KPIs
        if _sel_equipe != "Todas as equipes":
            _nomes_equipe = df_f_fil[df_f_fil["equipe"] == _sel_equipe]["nome"].tolist()
            _df_f_kpi = df_f_fil[df_f_fil["nome"].isin(_nomes_equipe)].copy()
            _df_r_kpi = df_r[df_r["nome"].isin(_nomes_equipe)].copy() if "nome" in df_r.columns else df_r
        else:
            _df_f_kpi = df_f_fil
            _df_r_kpi = df_r

        tab_abs, tab_turn, tab_custo, tab_rank = st.tabs([
            "📉 Absenteísmo",
            "🔄 Turnover",
            "💸 Custo de Extras",
            "🏆 Ranking de Extras",
        ])
        with tab_abs:
            _kpi_absenteismo(_df_f_kpi, _df_r_kpi)
        with tab_turn:
            df_todos = _dados_admissoes_demissoes()
            if _sel_equipe != "Todas as equipes":
                df_todos = df_todos[df_todos["nome"].isin(_nomes_equipe)] if "nome" in df_todos.columns else df_todos
            _kpi_turnover(df_todos)
        with tab_custo:
            _kpi_custo_extras_pct(_df_f_kpi, _df_r_kpi)
        with tab_rank:
            _kpi_ranking_horas_extras(_df_r_kpi, _df_f_kpi, top_n=cfg["top_n"])
    divisor_secao()

    # ── Linha 1: Gauge + Pizza status ────────────────────────────────────────
    col_g, col_p = st.columns([1, 1])

    with col_g:
        if not df_r.empty:
            fig_gauge = _fig("_gauge_extras", df_r)
            if fig_gauge:
                _plotly_chart(fig_gauge, width="stretch")
            else:
                st.info("Sem dados de extras no mês atual.")
        else:
            st.info("Sem registros de ponto no período.")

    with col_p:
        fig_pizza = _fig("_pizza_status", df_esc)
        if fig_pizza:
            _plotly_chart(fig_pizza, width="stretch")
        else:
            st.info("Sem dados de escala no mês atual.")

    divisor_secao()

    # ── Linha 2: Tendência mensal ─────────────────────────────────────────────
    if not df_r.empty:
        fig_tend = _fig("_linha_tendencia", df_r)
        if fig_tend:
            _plotly_chart(fig_tend, width="stretch")
    divisor_secao()

    # ── Linha 3: Sunburst + Treemap ──────────────────────────────────────────
    col_sun, col_tree = st.columns(2)
    with col_sun:
        if not df_r.empty:
            fig_sun = _fig("_sunburst_horas", df_r, df_f_fil)
            if fig_sun:
                _plotly_chart(fig_sun, width="stretch")
    with col_tree:
        if not df_r.empty:
            fig_tree = _fig("_treemap_custo", df_r, df_f_fil)
            if fig_tree:
                _plotly_chart(fig_tree, width="stretch")

    divisor_secao()

    # ── Linha 4: Ranking + Heatmap ───────────────────────────────────────────
    col_rank, col_heat = st.columns(2)
    with col_rank:
        if not df_r.empty:
            fig_rank = _fig("_ranking_extras", df_r, cfg["top_n"])
            if fig_rank:
                _plotly_chart(fig_rank, width="stretch")
    with col_heat:
        if not df_r.empty:
            fig_heat = _fig("_heatmap_presenca", df_r)
            if fig_heat:
                _plotly_chart(fig_heat, width="stretch")

    divisor_secao()

    # ── Linha 5: Scatter produtividade + Banco de horas ──────────────────────
    col_sc, col_bh_gr = st.columns(2)
    with col_sc:
        if not df_r.empty:
            fig_sc = _fig("_scatter_produtividade", df_r, df_f_fil)
            if fig_sc:
                _plotly_chart(fig_sc, width="stretch")
    with col_bh_gr:
        df_bh_fil = df_bh[df_bh["nome"].isin(df_f_fil["nome"])] if not df_bh.empty else df_bh
        fig_bh = _fig("_grafico_banco_horas", df_bh_fil)
        if fig_bh:
            _plotly_chart(fig_bh, width="stretch")
        else:
            st.info("Sem saldos no banco de horas para os filtros selecionados.")

    divisor_secao()

    # ── Waterfall folha ──────────────────────────────────────────────────────
    fig_wf = _fig("_waterfall_folha", df_f_fil, df_r)
    if fig_wf:
        _plotly_chart(fig_wf, width="stretch")

    divisor_secao()

    # ── Alertas de compliance ────────────────────────────────────────────────
    st.subheader("⚠️ Compliance e Alertas de Jornada")
    if not df_r.empty:
        _alertas_compliance(df_r, df_f_fil)
    else:
        st.info("Sem registros de ponto para análise de compliance.")

    divisor_secao()

    # ── Análise Avançada (integrada de dashboard_avancado.py) ────────────────
    _secao_analise_avancada(df_r, df_f_fil)

    divisor_secao()

    # ── Comparativo mês a mês — últimos 12 meses ─────────────────────────────
    with st.expander("📈 Comparativo Mês a Mês — Últimos 12 Meses", expanded=False):
        st.caption(
            "Evolução de faltas, horas extras e custo estimado da folha "
            "nos últimos 12 meses. Linha pontilhada = tendência."
        )
        _grafico_comparativo_12m()

    divisor_secao()
    from datetime import datetime
    st.caption(
        f"⏱️ Dashboard atualizado em {datetime.now().strftime('%d/%m/%Y %H:%M')} "
        f"· {len(df_f_fil)} colaborador(es) · {cfg['dias']} dias analisados"
    )


# ─────────────────────────────────────────────────────────────────────────────
# COMPARATIVO MÊS A MÊS — últimos 12 meses
# ─────────────────────────────────────────────────────────────────────────────

def _grafico_comparativo_12m() -> None:
    """Renderiza o gráfico de linha comparativo dos últimos 12 meses."""
    df = _dados_historico_12m()
    if df.empty:
        st.info("📊 Ainda não há dados suficientes para o comparativo mensal.")
        return

    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=(
            "Faltas por mês",
            "Horas extras acumuladas",
            "Custo de extras (R$)",
            "Estimativa de custo da folha (R$)",
        ),
        vertical_spacing=0.18,
        horizontal_spacing=0.10,
    )

    kw = dict(x=df["rotulo"], mode="lines+markers",
              marker=dict(size=7), line=dict(width=2.5))

    fig.add_trace(go.Scatter(y=df["total_faltas"],   name="Faltas",
                             line_color=_VERMELHO,   **kw), row=1, col=1)
    fig.add_trace(go.Scatter(y=df["total_extras_h"], name="H. Extras",
                             line_color=_LARANJA,    **kw), row=1, col=2)
    fig.add_trace(go.Scatter(y=df["custo_extras"],   name="Custo Extras",
                             line_color=_AMARELO,    **kw), row=2, col=1)
    fig.add_trace(go.Scatter(y=df["custo_folha"],    name="Custo Folha",
                             line_color=_AZUL_MED,   **kw), row=2, col=2)

    # Linha de tendência (regressão linear simples) em cada série
    import numpy as np
    for row, col, serie in [(1,1,"total_faltas"),(1,2,"total_extras_h"),
                             (2,1,"custo_extras"),(2,2,"custo_folha")]:
        y = df[serie].values.astype(float)
        x = np.arange(len(y))
        if len(y) >= 3:
            m_coef, b_coef = np.polyfit(x, y, 1)
            trend = m_coef * x + b_coef
            fig.add_trace(go.Scatter(
                x=df["rotulo"], y=trend,
                mode="lines", line=dict(dash="dot", width=1.2, color="#94a3b8"),
                showlegend=False, name="Tendência",
            ), row=row, col=col)

    fig.update_layout(
        height=480, template=_PLOTLY_TEMPLATE,
        title_text="📈 Evolução Mensal — Últimos 12 meses",
        title_font_size=14,
        showlegend=False,
        margin=dict(t=60, b=30, l=40, r=20),
    )
    fig.update_yaxes(rangemode="tozero")

    _plotly_chart(fig, width="stretch")

    # Tabela resumo embaixo — não pode usar expander (já estamos dentro de um expander)
    if st.toggle("🗂️ Ver dados tabulares", key="_dash_cmp12_tabela"):
        df_show = df[["rotulo","total_faltas","total_extras_h","custo_extras","custo_folha"]].copy()
        df_show.columns = ["Mês","Faltas","H.Extras","Custo Extras (R$)","Est. Folha (R$)"]
        df_show["Custo Extras (R$)"] = df_show["Custo Extras (R$)"].map(formatar_moeda)
        df_show["Est. Folha (R$)"]   = df_show["Est. Folha (R$)"].map(formatar_moeda)
        st.dataframe(df_show, hide_index=True, width="stretch")
