# -*- coding: utf-8 -*-
"""
abas/home_v3.py — Página Inicial v3 do Sistema Kitagawa
=========================================================
Navegação 100% horizontal: sidebar suprimida via CSS, barra de
hubs no topo (Tier 1) + sub-itens contextuais (Tier 2).
Layout full-width: [8,4] colunas, KPI 6-cards, alertas 4/linha.

NÃO altera app.py, home_v2.py, nem nenhum backend.
Ative em app.py: "Início": aba_home_v3
"""
from __future__ import annotations

import logging
from datetime import datetime, date, timedelta

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# MAPEAMENTO DE HUBS → MÓDULOS
# ─────────────────────────────────────────────────────────────────────────────

_HUBS: list[tuple[str, str]] = [
    ("Início",        "🏠"),
    ("Colaboradores", "👥"),
    ("Gestão",        "📋"),
    ("SST",           "🦺"),
    ("Sistema",       "⚙️"),
]

# Sub-itens de cada hub — (emoji, label, destino_rota)
_HUB_ITENS: dict[str, list[tuple[str, str, str]]] = {
    "Colaboradores": [
        ("👥", "Funcionários",          "Funcionários"),
        ("📁", "Ficha",                 "Ficha do Funcionário"),
        ("🧥", "Uniformes",             "Uniformes"),
        ("✅", "Aprovações",            "Aprovações"),
        ("🌐", "Organograma",           "Organograma"),
        ("⚠️","Ocorrências",           "Ocorrências"),
        ("📝", "Advertências",          "Advertências"),
        ("🩺", "Atestados",             "Atestados"),
        ("🚪", "Afastamentos",          "Afastamentos"),
        ("📋", "Onboarding",            "Onboarding"),
        ("📊", "Risco de Turnover",     "Risco de Turnover"),
        ("🌟", "Avaliação 360°",        "Avaliação 360°"),
        ("📖", "PDI",                   "PDI"),
        ("🔢", "9-Box Matrix",          "9-Box Matrix"),
        ("🤝", "Sucessão",              "Planejamento de Sucessão"),
        ("📈", "Cargos e Salários",     "Cargos e Salários"),
    ],
    "Gestão": [
        # Ponto & Escala
        ("✏️",  "Registrar Ponto",      "Registrar Ponto"),
        ("📋",  "Escala",               "Escala"),
        ("⏱️", "Banco de Horas",       "Banco de Horas"),
        ("🏖️","Férias",               "Férias"),
        ("📄",  "Relatórios Ponto",     "Relatórios de Ponto"),
        ("🌾",  "Período Operacional",  "Período Operacional"),
        ("🕐",  "Jornada 12x36",        "Jornada 12x36"),
        # Folha & Cálculos
        ("💰",  "Pagamentos",           "Pagamentos e Trabalhistas"),
        ("🏦",  "FGTS",                 "Guia do FGTS"),
        ("📅",  "Fechamento de Mês",    "Fechamento de Mês"),
        ("🧾",  "Folha Mensal",         "Folha Mensal"),
        ("📊",  "Comparativo Folha",    "Comparativo de Folha"),
        ("🔮",  "Previsão de Folha",    "Previsão de Folha"),
        ("🎟️","Benefícios",           "Benefícios VT/VA"),
        ("🧮",  "Rescisão",             "Calculadora de Rescisão"),
        ("💰",  "Simulador Reajuste",   "Simulador de Reajuste"),
        ("📦",  "Provisões",            "Provisões Automáticas"),
        # Obrigações Legais
        ("📄",  "Contrato PDF",         "Contrato PDF"),
        ("🌐",  "e-Social XML",         "e-Social XML"),
        ("📑",  "DIRF",                 "DIRF"),
        ("📊",  "GFIP/SEFIP",           "GFIP/SEFIP"),
        ("🏧",  "CNAB 240",             "CNAB 240"),
        ("♿",  "Cotas Sociais",        "Cotas Sociais"),
    ],
    "SST": [
        ("🦺",  "EPI",                  "EPI"),
        ("🚗",  "CNH",                  "CNH"),
        ("🎓",  "Cursos NR",            "Cursos NR"),
        ("📋",  "Ordem de Serviço",     "Ordem de Serviço"),
        ("🩻",  "PCMSO / LTCAT",        "PGRTR / PCMSO / LTCAT"),
        ("🌿",  "Ambiental",            "Ambiental"),
        ("🏥",  "CAT",                  "CAT"),
        ("📁",  "PPP",                  "PPP"),
        ("✔️",  "Compliance SST",       "Compliance SST"),
        ("📆",  "Agenda de Exames",     "Agenda de Exames"),
    ],
    "Sistema": [
        ("📊",  "Dashboard",            "Dashboard"),
        ("🚨",  "Alertas",              "Alertas"),
        ("📈",  "Produtividade",        "Produtividade"),
        ("📉",  "Absenteísmo",          "Absenteísmo"),
        ("🔥",  "Burnout",              "Burnout"),
        ("🤖",  "IA Avançada",          "IA Avançada"),
        ("💬",  "Chatbot RH",           "Chatbot RH"),
        ("📑",  "Relatório Executivo",  "Relatório Executivo"),
        ("🔵",  "Heatmap Absenteísmo",  "Heatmap Absenteísmo"),
        ("🔒",  "Permissões RBAC",      "Permissões RBAC"),
        ("⚙️",  "Configurações",        "Configurações"),
        ("🛡️", "Auditoria",            "Auditoria"),
        ("❓",  "Ajuda",                "Ajuda"),
    ],
}

# ─────────────────────────────────────────────────────────────────────────────
# CSS
# ─────────────────────────────────────────────────────────────────────────────

_CSS = """
<style>
/* ── Suprimir sidebar e toggle ───────────────────────────────────────── */
section[data-testid="stSidebar"]    { display: none !important; }
[data-testid="collapsedControl"]    { display: none !important; }

/* ── Navbar container (fundo escuro atrás dos hubs) ─────────────────── */
.nav-hub-row {
    display: flex;
    align-items: center;
    background: var(--nav-bg, #0d1b2a);
    border-radius: 10px;
    padding: 4px 8px;
    gap: 4px;
    margin-bottom: 4px;
}
.nav-brand {
    font-size: .95rem;
    font-weight: 800;
    color: #fff;
    letter-spacing: .5px;
    padding: 4px 10px 4px 6px;
    white-space: nowrap;
    border-right: 1px solid rgba(255,255,255,.15);
    margin-right: 4px;
}

/* ── Botões hub (Tier 1) — sobreescrevem padrão Streamlit ───────────── */
div[data-testid="stHorizontalBlock"] button[data-testid="baseButton-secondary"].hub-btn {
    background: transparent !important;
    border: none !important;
    color: rgba(255,255,255,.75) !important;
    border-radius: 7px !important;
    font-size: .83rem !important;
    font-weight: 600 !important;
    padding: 4px 12px !important;
    min-height: 0 !important;
    transition: background .15s, color .15s !important;
}
div[data-testid="stHorizontalBlock"] button[data-testid="baseButton-secondary"].hub-btn:hover {
    background: rgba(255,255,255,.12) !important;
    color: #fff !important;
}

/* ── Hub ativo ──────────────────────────────────────────────────────── */
div[data-testid="stHorizontalBlock"] button[data-testid="baseButton-primary"] {
    background: rgba(255,255,255,.2) !important;
    border: 1px solid rgba(255,255,255,.35) !important;
    color: #fff !important;
    border-radius: 7px !important;
    font-size: .83rem !important;
    font-weight: 700 !important;
    padding: 4px 12px !important;
    min-height: 0 !important;
}

/* ── Tier 2 sub-itens ────────────────────────────────────────────────── */
.tier2-row button[data-testid^="baseButton"] {
    height: 30px !important;
    font-size: .77rem !important;
    font-weight: 500 !important;
    border-radius: 20px !important;
    border: 1px solid var(--border, #c8d4e0) !important;
    background: var(--pill-bg, #eef3f9) !important;
    color: var(--text-primary, #1a3550) !important;
    padding: 0 12px !important;
    min-height: 0 !important;
    white-space: nowrap !important;
    transition: background .12s, border-color .12s !important;
}
.tier2-row button[data-testid^="baseButton"]:hover {
    background: var(--bg-secondary, #d4e4f5) !important;
    border-color: var(--accent, #2E75B6) !important;
}

/* ── Botões de acesso rápido (interior tabs) ─────────────────────────── */
div[data-testid="stButton"] > button {
    height: 62px !important;
    font-size: .88rem !important;
    font-weight: 500 !important;
    border-radius: 10px !important;
    border: 1.5px solid var(--border, #d0dce8) !important;
    background: var(--card-bg, #f7fafd) !important;
    color: var(--text-primary, #1a3550) !important;
    transition: background .15s, border-color .15s, box-shadow .15s !important;
    white-space: normal !important;
    line-height: 1.2 !important;
    padding: 0.3rem .7rem !important;
}
div[data-testid="stButton"] > button:hover {
    background: var(--bg-secondary, #e6f0fa) !important;
    border-color: var(--accent, #2E75B6) !important;
    box-shadow: 0 2px 8px rgba(0,0,0,.18) !important;
}

/* ── KPI boxes ──────────────────────────────────────────────────────── */
.kpi-box {
    border-radius: 10px;
    padding: 11px 14px;
    text-align: center;
    border: 1px solid var(--border, #dde3ec);
    background: var(--card-bg, #f8fafd);
}
.kpi-num  { font-size: 1.7rem; font-weight: 800; line-height: 1.1; }
.kpi-lbl  { font-size: .72rem; color: #666; margin-top: 2px; }

/* ── Sair button: tom vermelho suave ────────────────────────────────── */
button[data-testid="baseButton-secondary"][aria-label*="Sair"],
button[data-testid="baseButton-secondary"][aria-label*="sair"] {
    color: #ff6b6b !important;
}
</style>
"""


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS REUTILIZADOS DA V2
# ─────────────────────────────────────────────────────────────────────────────

def _saudacao() -> str:
    h = datetime.now().hour
    if h < 12:
        return "☀️ Bom dia"
    if h < 18:
        return "🌤️ Boa tarde"
    return "🌙 Boa noite"


def _header_slim(usuario: str) -> None:
    _DIAS  = ["Segunda","Terça","Quarta","Quinta","Sexta","Sábado","Domingo"]
    _MESES = ["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"]
    hoje   = date.today()
    data_s = f"{_DIAS[hoje.weekday()]}, {hoje.day:02d} {_MESES[hoje.month-1]} {hoje.year}"

    clima_txt = ""
    try:
        from abas.dashboard import _buscar_clima, _WMO_DESC
        _dados = _buscar_clima()
        if _dados:
            _cw    = _dados.get("current_weather", {})
            _temp  = _cw.get("temperature", "?")
            _wcode = int(_cw.get("weathercode", 0))
            _emoji, _desc = _WMO_DESC.get(_wcode, ("🌡️", ""))
            clima_txt = f"&nbsp;·&nbsp;{_emoji} {_temp}°C {_desc}"
    except Exception:
        pass

    msg_bv = st.session_state.get("boas_vindas", "")
    bv_html = (
        f"<span style='font-size:.82rem;color:#555;font-style:italic'>💬 {msg_bv}</span>"
        if msg_bv else ""
    )
    st.markdown(
        f"<div style='display:flex;align-items:center;justify-content:space-between;"
        f"flex-wrap:wrap;gap:5px;margin-bottom:2px'>"
        f"<div><span style='font-size:1.35rem;font-weight:800;"
        f"color:var(--text-primary,#1a3550)'>{_saudacao()}, {usuario.capitalize()}</span>"
        f"<span style='font-size:.8rem;color:#888;margin-left:10px'>📅 {data_s}{clima_txt}</span>"
        f"</div><div>{bv_html}</div></div>",
        unsafe_allow_html=True,
    )


def _kpi_bar_wide() -> None:
    """KPI bar expandida — 6 métricas para aproveitar full-width."""
    headcount = criticos = 0
    extras_hoje = folha_mes = 0.0
    anivs = admissoes = demissoes = 0

    try:
        with get_connection() as conn:
            headcount = conn.execute(
                "SELECT COUNT(*) FROM funcionarios WHERE status='Ativo'"
            ).fetchone()[0] or 0
    except Exception:
        pass

    try:
        from utils.dashboard_alertas import GeradorAlertasRH
        _alertas = GeradorAlertasRH().gerar_todos_alertas()
        criticos = sum(1 for a in _alertas if a.severidade == "CRÍTICA")
    except Exception:
        pass

    try:
        with get_connection() as conn:
            r = conn.execute(
                "SELECT COALESCE(SUM(extra_50+extra_100),0) FROM registros_ponto WHERE data=?",
                (date.today().isoformat(),),
            ).fetchone()
            extras_hoje = float(r[0]) if r else 0.0
    except Exception:
        pass

    try:
        hoje   = date.today()
        daqui7 = hoje + timedelta(days=7)
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT data_nascimento FROM funcionarios WHERE status='Ativo' "
                "AND data_nascimento IS NOT NULL AND TRIM(data_nascimento)!=''"
            ).fetchall()
        for (dn,) in rows:
            try:
                s = str(dn).strip()
                if s[4] in "-/":
                    m, d_ = int(s[5:7]), int(s[8:10])
                else:
                    d_, m = int(s[:2]), int(s[3:5])
                aniv = date(hoje.year, m, d_)
                if hoje <= aniv <= daqui7:
                    anivs += 1
            except Exception:
                pass
    except Exception:
        pass

    try:
        mes_ini = date.today().replace(day=1).isoformat()
        with get_connection() as conn:
            r = conn.execute(
                "SELECT COALESCE(SUM(COALESCE(salario_base,0)*1.30),0) "
                "FROM funcionarios WHERE status='Ativo'"
            ).fetchone()
            folha_mes = float(r[0]) if r else 0.0
            adm_row = conn.execute(
                "SELECT COUNT(*) FROM funcionarios WHERE data_admissao>=?", (mes_ini,)
            ).fetchone()
            dem_row = conn.execute(
                "SELECT COUNT(*) FROM funcionarios WHERE status='Demitido' "
                "AND data_demissao>=?", (mes_ini,)
            ).fetchone()
            admissoes  = adm_row[0] if adm_row else 0
            demissoes  = dem_row[0] if dem_row else 0
    except Exception:
        pass

    cor_crit = "#c62828" if criticos > 0 else "#2e7d32"
    cor_aniv = "#e65100" if anivs > 0 else "#888"
    cor_dem  = "#c62828" if demissoes > 0 else "#2e7d32"
    folha_fmt = f"R${folha_mes/1000:.0f}k" if folha_mes >= 1000 else f"R${folha_mes:.0f}"

    cards = [
        (str(headcount),          "👥 Colaboradores Ativos",  "#1565c0"),
        (str(criticos),           "🔴 Alertas Críticos",       cor_crit),
        (f"{extras_hoje:.0f}h",   "⏱️ Extras Hoje",           "#e65100"),
        (str(anivs),              "🎂 Aniversários (7d)",      cor_aniv),
        (folha_fmt,               "💰 Folha Estimada",         "#1b5e20"),
        (f"+{admissoes}/{demissoes}", "📋 Adm/Dem (mês)",      cor_dem),
    ]
    cols = st.columns(6)
    for col, (num, lbl, cor) in zip(cols, cards):
        with col:
            st.markdown(
                f"<div class='kpi-box'>"
                f"<div class='kpi-num' style='color:{cor}'>{num}</div>"
                f"<div class='kpi-lbl'>{lbl}</div></div>",
                unsafe_allow_html=True,
            )


def _faixa_alertas_wide() -> None:
    """Alert strip full-width: 4 cards por linha."""
    try:
        from utils.dashboard_alertas import GeradorAlertasRH
        alertas = GeradorAlertasRH().gerar_todos_alertas()
    except Exception as e:
        st.caption(f"Alertas indisponíveis: {e}")
        return

    urgentes = [a for a in alertas if a.severidade in ("CRÍTICA", "ALTA")]

    if not alertas:
        st.markdown(
            "<div style='background:#e8f5e9;border-radius:9px;padding:10px 14px;"
            "border-left:4px solid #2e7d32;font-size:.88rem;color:#2e7d32;font-weight:600'>"
            "✅ Sistema saudável — nenhum alerta pendente</div>",
            unsafe_allow_html=True,
        )
        return

    if not urgentes:
        medios = sum(1 for a in alertas if a.severidade == "MÉDIA")
        baixos = sum(1 for a in alertas if a.severidade == "BAIXA")
        st.markdown(
            f"<div style='background:#fff8e1;border-radius:9px;padding:10px 14px;"
            f"border-left:4px solid #f9a825;font-size:.88rem;color:#795548'>"
            f"🟡 {medios} alerta(s) médio(s) · 🔵 {baixos} baixo(s)</div>",
            unsafe_allow_html=True,
        )
        return

    _CORES = {
        "CRÍTICA": ("#fdecea", "#c62828", "🔴"),
        "ALTA":    ("#fff3e0", "#e65100", "🟠"),
    }
    POR_LINHA = 4
    for row_start in range(0, min(len(urgentes), 8), POR_LINHA):
        chunk = urgentes[row_start:row_start + POR_LINHA]
        cols  = st.columns(POR_LINHA)
        for col, alerta in zip(cols, chunk):
            bg, borda, emoji = _CORES.get(alerta.severidade, ("#f5f5f5","#9e9e9e","⚪"))
            acao = alerta.acao_sugerida or ""
            with col:
                st.markdown(
                    f"<div style='background:{bg};border-left:4px solid {borda};"
                    f"border-radius:8px;padding:8px 11px;'>"
                    f"<div style='font-size:.7rem;font-weight:700;color:{borda};"
                    f"letter-spacing:.3px'>{emoji} {alerta.severidade} · {alerta.tipo}</div>"
                    f"<div style='font-size:.84rem;font-weight:700;margin:2px 0'>{alerta.funcionario}</div>"
                    f"<div style='font-size:.78rem;color:#444'>{alerta.mensagem}</div>"
                    f"{'<div style=font-size:.73rem;color:' + borda + ';margin-top:3px>💡 ' + acao[:60] + '</div>' if acao else ''}"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        for col in cols[len(chunk):]:
            col.empty()

    total  = len(alertas)
    outros = total - min(len(urgentes), 8)
    label  = f"🚨 Ver todos os {total} alertas" + (f" (+{outros} outros)" if outros > 0 else "")
    if st.button(label, key="hv3_btn_alertas"):
        st.session_state["_navegar_para_aba"] = "Alertas"
        st.rerun()


_GRUPOS_RAPIDO: list[tuple[str, list[tuple[str, str, str]]]] = [
    ("⏱️ Rotina Diária", [
        ("✏️", "Registrar Ponto",     "Registrar Ponto"),
        ("📲", "QR Ponto",            "QR Ponto"),
        ("📋", "Escala",              "Escala"),
        ("⏱️", "Banco de Horas",     "Banco de Horas"),
        ("🏖️","Férias",              "Férias"),
        ("🎉", "Feriados",            "Feriados"),
        ("📄", "Relatórios de Ponto", "Relatórios de Ponto"),
        ("🕐", "Jornada 12x36",       "Jornada 12x36"),
    ]),
    ("👥 Colaboradores", [
        ("👥", "Funcionários",         "Funcionários"),
        ("📁", "Ficha",                "Ficha do Funcionário"),
        ("🧥", "Uniformes",            "Uniformes"),
        ("✅", "Aprovações",           "Aprovações"),
        ("🌐", "Organograma",          "Organograma"),
        ("⚠️","Ocorrências",          "Ocorrências"),
        ("📝", "Advertências",         "Advertências"),
        ("🩺", "Atestados",            "Atestados"),
    ]),
    ("💰 Financeiro", [
        ("💰", "Pagamentos",          "Pagamentos e Trabalhistas"),
        ("🏦", "FGTS",                "Guia do FGTS"),
        ("📅", "Fechamento",          "Fechamento de Mês"),
        ("🧾", "Folha Mensal",        "Folha Mensal"),
        ("📊", "Comparativo",         "Comparativo de Folha"),
        ("🔮", "Previsão",            "Previsão de Folha"),
        ("🎟️","Benefícios",         "Benefícios VT/VA"),
        ("🧮", "Rescisão",            "Calculadora de Rescisão"),
    ]),
    ("🦺 SST / Compliance", [
        ("🦺", "EPI",                "EPI"),
        ("🚗", "CNH",                "CNH"),
        ("🎓", "Cursos NR",          "Cursos NR"),
        ("📋", "Ordem de Serviço",   "Ordem de Serviço"),
        ("🩻", "PCMSO",              "PGRTR / PCMSO / LTCAT"),
        ("🌿", "Ambiental",          "Ambiental"),
        ("🏥", "CAT",                "CAT"),
        ("✔️", "Compliance",         "Compliance SST"),
    ]),
    ("📊 Análises & IA", [
        ("📊", "Dashboard",          "Dashboard"),
        ("🚨", "Alertas",            "Alertas"),
        ("📈", "Produtividade",      "Produtividade"),
        ("📉", "Absenteísmo",        "Absenteísmo"),
        ("🤖", "IA Avançada",        "IA Avançada"),
        ("💬", "Chatbot RH",         "Chatbot RH"),
        ("🔥", "Burnout",            "Burnout"),
        ("📑", "Rel. Executivo",     "Relatório Executivo"),
    ]),
    ("⚙️ Sistema", [
        ("🔒", "RBAC",               "Permissões RBAC"),
        ("⚙️", "Configurações",      "Configurações"),
        ("🛡️","Auditoria",          "Auditoria"),
        ("❓", "Ajuda",              "Ajuda"),
        ("🎓", "Cargos/Salários",    "Cargos e Salários"),
        ("📖", "PDI",                "PDI"),
        ("🔢", "9-Box",              "9-Box Matrix"),
        ("🤝", "Sucessão",           "Planejamento de Sucessão"),
    ]),
]


def _acesso_rapido_wide(pode_acessar_fn) -> None:
    st.markdown("#### 🔗 Acesso Rápido")
    tab_labels = [g[0] for g in _GRUPOS_RAPIDO]
    tabs = st.tabs(tab_labels)
    for tab, (_, atalhos) in zip(tabs, _GRUPOS_RAPIDO):
        with tab:
            visiveis = [(ico, nome, dest) for ico, nome, dest in atalhos
                        if pode_acessar_fn(dest)]
            if not visiveis:
                st.caption("Sem módulos disponíveis.")
                continue
            POR_COL = 5
            for row_start in range(0, len(visiveis), POR_COL):
                row  = visiveis[row_start:row_start + POR_COL]
                cols = st.columns(POR_COL)
                for col, (ico, nome, dest) in zip(cols, row):
                    with col:
                        if st.button(
                            f"{ico}  {nome}",
                            key=f"hv3_rap_{dest}",
                            use_container_width=True,
                        ):
                            st.session_state["_navegar_para_aba"] = dest
                            st.rerun()
                for col in cols[len(row):]:
                    col.empty()


def _card_periodo_mini() -> None:
    st.markdown("##### 🏭 Período Operacional")
    try:
        from utils.periodo_empresa import get_periodo_ativo, PERIODOS
        ativo = get_periodo_ativo()
    except Exception:
        ativo = None
    if not ativo:
        st.caption("Nenhum período ativo.")
        return
    periodo = ativo["periodo"]
    cfg     = PERIODOS.get(periodo, {})
    icone   = cfg.get("icone", "🏭")
    cor     = cfg.get("cor", "#555")
    cor_bg  = cfg.get("cor_bg", "#f5f5f5")
    cor_brd = cfg.get("cor_borda", "#ccc")
    try:
        inicio  = datetime.strptime(ativo["data_inicio"], "%Y-%m-%d").date()
        dias_tx = f"{inicio.strftime('%d/%m')} · {(date.today()-inicio).days}d"
    except Exception:
        dias_tx = ativo.get("data_inicio", "")
    st.markdown(
        f"<div style='background:{cor_bg};border:1.5px solid {cor_brd};"
        f"border-radius:9px;padding:10px 13px'>"
        f"<span style='font-weight:700;color:{cor};font-size:.93rem'>{icone} {periodo}</span>"
        f"<div style='font-size:.76rem;color:#666;margin-top:3px'>{dias_tx}</div></div>",
        unsafe_allow_html=True,
    )


def _mini_aniversarios() -> None:
    st.markdown("##### 🎂 Aniversários")
    hoje   = date.today()
    daqui7 = hoje + timedelta(days=7)
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome, data_nascimento FROM funcionarios "
                "WHERE status='Ativo' AND data_nascimento IS NOT NULL "
                "AND TRIM(data_nascimento)!=''"
            ).fetchall()
    except Exception:
        return
    hoje_l, prox_l = [], []
    for nome, dn in rows:
        try:
            s = str(dn).strip()
            if s[4] in "-/":
                m, d_ = int(s[5:7]), int(s[8:10]); ano = int(s[:4])
            else:
                d_, m = int(s[:2]), int(s[3:5]); ano = int(s[6:10])
            aniv = date(hoje.year, m, d_)
            idade = hoje.year - ano
            if aniv == hoje:
                hoje_l.append((nome, idade))
            elif hoje < aniv <= daqui7:
                prox_l.append((nome, aniv, idade))
        except Exception:
            pass
    if not hoje_l and not prox_l:
        st.caption("Nenhum aniversário nos próximos 7 dias.")
        return
    for nome, idade in hoje_l:
        st.markdown(
            f"<div style='background:#fff9c4;border-radius:8px;padding:7px 10px;"
            f"border-left:3px solid #ffc107;font-size:.83rem;margin-bottom:4px'>"
            f"🎉 <b>{nome.split()[0]}</b> — {idade} anos hoje!</div>",
            unsafe_allow_html=True,
        )
    for nome, aniv, _ in sorted(prox_l, key=lambda x: x[1])[:4]:
        dias_f = (aniv - hoje).days
        quando = "amanhã" if dias_f == 1 else f"em {dias_f}d"
        st.markdown(
            f"<div style='font-size:.8rem;color:#444;padding:3px 0;"
            f"border-bottom:1px solid #eee'>🎂 <b>{nome.split()[0]}</b> — "
            f"{aniv.strftime('%d/%m')} ({quando})</div>",
            unsafe_allow_html=True,
        )


def _insight_mini() -> None:
    st.markdown("##### 📊 Sazonalidade")
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                "SELECT SUBSTR(data,1,7) AS mes, SUM(extra_50+extra_100) AS extras "
                "FROM registros_ponto WHERE data>=date('now','-24 months') "
                "GROUP BY mes ORDER BY mes",
                conn,
            )
    except Exception:
        return
    if df.empty or len(df) < 6:
        return
    df["mes_num"] = df["mes"].str[5:7].astype(int)
    mg = df.groupby("mes_num")["extras"].mean()
    mg_geral = mg.mean()
    if mg_geral == 0:
        return
    mes_atual = date.today().month
    var = (mg.get(mes_atual, mg_geral) - mg_geral) / mg_geral * 100
    emoji = "📈" if var > 10 else "📉" if var < -10 else "➡️"
    cor   = "#c62828" if var > 10 else "#2e7d32" if var < -10 else "#555"
    sinal = f"+{var:.0f}%" if var > 0 else f"{var:.0f}%"
    st.markdown(
        f"<div style='border-radius:8px;padding:9px 12px;border:1px solid #dde3ec;"
        f"background:var(--card-bg,#f8fafd)'>"
        f"<div style='font-size:.78rem;color:#666'>Este mês vs histórico</div>"
        f"<div style='font-size:1.45rem;font-weight:800;color:{cor}'>{emoji} {sinal}</div>"
        f"<div style='font-size:.73rem;color:#888'>Média: {mg_geral:.0f}h extras/mês</div>"
        f"</div>",
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────────────────────
# [NAV] TOP NAV BAR — Tier 1 + Tier 2
# ─────────────────────────────────────────────────────────────────────────────

def _nav_tier1(hub_ativo: str, logout_fn) -> str | None:
    """
    Renderiza a barra de hubs horizontal.
    Retorna o novo hub selecionado (ou None se nenhum botão foi clicado).
    """
    # Fundo da navbar via CSS container wrapper
    st.markdown(
        "<div style='background:#0d1b2a;border-radius:10px;padding:5px 10px;"
        "margin-bottom:4px;display:flex;align-items:center;gap:8px'>"
        "<span style='font-size:.9rem;font-weight:800;color:#fff;"
        "letter-spacing:.4px;padding-right:10px;border-right:1px solid rgba(255,255,255,.15)'>"
        "🔷 Kitagawa</span></div>",
        unsafe_allow_html=True,
    )

    # Botões em colunas — pesos para o último botão (Sair) ficar pequeno à direita
    cols = st.columns([2, 2.5, 2.5, 2, 2, 1.2])
    itens_nav = _HUBS  # [("Início","🏠"), ...]

    novo_hub = None
    for col, (hub, emoji) in zip(cols[:len(itens_nav)], itens_nav):
        ativo = hub == hub_ativo
        with col:
            if st.button(
                f"{emoji} {hub}",
                key=f"hv3_hub_{hub}",
                use_container_width=True,
                type="primary" if ativo else "secondary",
            ):
                novo_hub = hub

    # Botão Sair na última coluna
    with cols[-1]:
        if st.button("🚪 Sair", key="hv3_sair", use_container_width=True,
                     type="secondary", help="Encerrar sessão"):
            logout_fn()

    return novo_hub


def _nav_tier2(hub_ativo: str, pode_acessar_fn) -> None:
    """Faixa de sub-itens pills para o hub selecionado."""
    if hub_ativo == "Início":
        return

    itens = _HUB_ITENS.get(hub_ativo, [])
    visiveis = [(ico, nome, dest) for ico, nome, dest in itens
                if pode_acessar_fn(dest)]
    if not visiveis:
        return

    st.markdown(
        "<div style='background:var(--bg-secondary,#eef3f9);border-radius:8px;"
        "padding:5px 10px;margin-bottom:6px'>",
        unsafe_allow_html=True,
    )

    # Até 10 pills por linha
    POR_LINHA = 10
    for row_start in range(0, len(visiveis), POR_LINHA):
        chunk = visiveis[row_start:row_start + POR_LINHA]
        cols  = st.columns(len(chunk))
        for col, (ico, nome, dest) in zip(cols, chunk):
            with col:
                if st.button(
                    f"{ico} {nome}",
                    key=f"hv3_t2_{dest}",
                    use_container_width=True,
                    type="secondary",
                ):
                    st.session_state["_navegar_para_aba"] = dest
                    st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_home_v3() -> None:
    """Página inicial v3 — navegação horizontal, sidebar suprimida."""

    # CSS + sidebar off
    st.markdown(_CSS, unsafe_allow_html=True)

    # Auth context
    try:
        from utils.auth import usuario_logado, pode_acessar_aba, nivel_acesso, logout
    except Exception:
        usuario_logado   = lambda: "Usuário"
        pode_acessar_aba = lambda _: True
        nivel_acesso     = lambda: "gestor"
        def logout(): pass  # noqa: E731

    usuario = usuario_logado()
    nivel   = nivel_acesso()

    # Hub state
    if "_h3_hub" not in st.session_state:
        st.session_state["_h3_hub"] = "Início"

    # ── Tier 1 ───────────────────────────────────────────────────────────────
    novo_hub = _nav_tier1(st.session_state["_h3_hub"], logout)
    if novo_hub is not None and novo_hub != st.session_state["_h3_hub"]:
        st.session_state["_h3_hub"] = novo_hub
        st.rerun()

    hub = st.session_state["_h3_hub"]

    # ── Tier 2 ───────────────────────────────────────────────────────────────
    _nav_tier2(hub, pode_acessar_aba)

    # ── Header ───────────────────────────────────────────────────────────────
    _header_slim(usuario)
    st.write("")

    # ── KPI bar 6 colunas ────────────────────────────────────────────────────
    _kpi_bar_wide()
    st.write("")

    # ── Faixa de alertas 4/linha ─────────────────────────────────────────────
    _faixa_alertas_wide()
    st.write("")

    # ── Painel operador (full-width antes das colunas) ────────────────────────
    if nivel == "operador":
        _painel_colaborador(usuario)
        st.divider()

    # ── Layout full-width [8, 4] ─────────────────────────────────────────────
    col_esq, col_dir = st.columns([8, 4], gap="medium")

    with col_esq:
        _acesso_rapido_wide(pode_acessar_aba)

    with col_dir:
        _card_periodo_mini()
        st.write("")
        _mini_aniversarios()
        st.write("")
        _insight_mini()


def _painel_colaborador(usuario: str) -> None:
    """Painel de autoatendimento para nível operador — igual v2."""
    st.markdown("#### 👤 Meu Painel")
    hoje   = date.today()
    filtro = f"{hoje.year}-{hoje.month:02d}-%"
    try:
        with get_connection() as conn:
            df_eu = pd.read_sql(
                "SELECT * FROM funcionarios WHERE UPPER(nome) LIKE ? LIMIT 1",
                conn, params=[f"%{usuario.upper()}%"],
            )
            if df_eu.empty:
                st.caption("Funcionário não localizado.")
                return
            df_pt = pd.read_sql(
                "SELECT data, entrada, saida, normal, extra_50, extra_100, total_horas "
                "FROM registros_ponto WHERE nome LIKE ? AND data LIKE ? ORDER BY data DESC",
                conn, params=[f"%{usuario}%", filtro],
            )
    except Exception as e:
        logger.debug("_painel_colaborador: %s", e)
        return

    _t1, _t2 = st.tabs(["📋 Meu Ponto", "📊 Resumo"])
    with _t1:
        if df_pt.empty:
            st.info("Nenhum registro este mês.")
        else:
            tot_h = df_pt["total_horas"].fillna(0).sum()
            tot_e = (df_pt["extra_50"].fillna(0) + df_pt["extra_100"].fillna(0)).sum()
            c1, c2, c3 = st.columns(3)
            c1.metric("Dias", len(df_pt))
            c2.metric("Horas", f"{tot_h:.1f}h")
            c3.metric("Extras", f"{tot_e:.1f}h")
            st.dataframe(df_pt, use_container_width=True, hide_index=True)
    with _t2:
        st.caption("Acesse 'Banco de Horas' e 'Férias' para detalhes completos.")
