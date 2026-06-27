# -*- coding: utf-8 -*-
"""
abas/home_v2.py — Página Inicial v2 do Sistema Kitagawa
=========================================================
Layout redesenhado: hierarquia visual clara, alertas no topo,
acesso rápido categorizado em tabs, coluna lateral com contexto.

NÃO altera backend, queries ou lógica de auth — apenas apresentação.
Ative substituindo aba_home por aba_home_v2 em app.py.
"""
from __future__ import annotations

import logging
from datetime import datetime, date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# ATALHOS CATEGORIZADOS
# ─────────────────────────────────────────────────────────────────────────────

_GRUPOS_ATALHOS: list[tuple[str, list[tuple[str, str, str]]]] = [
    ("⏱️ Rotina Diária", [
        ("✏️", "Registrar Ponto",     "Registrar Ponto"),
        ("📲", "QR Ponto",            "Registrar Ponto"),
        ("📋", "Escala",              "Escala"),
        ("⏱️", "Banco de Horas",     "Banco de Horas"),
        ("🏖️","Férias",              "Férias"),
        ("🎉", "Feriados",            "Feriados"),
        ("📄", "Relatórios de Ponto", "Relatórios de Ponto"),
        ("🌾", "Período Operacional", "Período Operacional"),
    ]),
    ("👥 Colaboradores", [
        ("👥", "Funcionários",         "Funcionários"),
        ("📁", "Ficha do Funcionário", "Ficha do Funcionário"),
        ("🧥", "Uniformes",            "Uniformes"),
        ("✅", "Aprovações",           "Aprovações"),
        ("🌐", "Organograma",          "Organograma"),
        ("⚠️","Ocorrências",          "Ocorrências"),
        ("📝", "Advertências",         "Advertências"),
        ("🩺", "Atestados",            "Atestados"),
    ]),
    ("💰 Financeiro", [
        ("💰", "Pagamentos",          "Pagamentos e Trabalhistas"),
        ("🏦", "Guia do FGTS",        "Guia do FGTS"),
        ("📅", "Fechamento de Mês",   "Fechamento de Mês"),
        ("🧾", "Folha Mensal",        "Folha Mensal"),
        ("📊", "Comparativo Folha",   "Comparativo de Folha"),
        ("🔮", "Previsão de Folha",   "Previsão de Folha"),
        ("🎟️","Benefícios VT/VA",    "Benefícios VT/VA"),
        ("🧮", "Calculadora Rescisão","Calculadora de Rescisão"),
    ]),
    ("🦺 SST / Segurança", [
        ("🦺", "EPI",                "EPI"),
        ("🚗", "CNH",                "CNH"),
        ("🎓", "Cursos NR",          "Cursos NR"),
        ("📋", "Ordem de Serviço",   "Ordem de Serviço"),
        ("🩻", "PCMSO / LTCAT",      "PGRTR / PCMSO / LTCAT"),
        ("🌿", "Ambiental",          "Ambiental"),
        ("🏥", "CAT",                "CAT"),
        ("✔️", "Compliance SST",     "Compliance SST"),
    ]),
    ("📊 Análises & IA", [
        ("📊", "Dashboard",        "Dashboard"),
        ("🚨", "Alertas",          "Alertas"),
        ("📈", "Produtividade",    "Produtividade"),
        ("📉", "Absenteísmo",      "Absenteísmo"),
        ("🤖", "IA Avançada",      "IA Avançada"),
        ("💬", "Chatbot RH",       "Chatbot RH"),
        ("🔥", "Burnout",          "Burnout"),
        ("👔", "Risco de Turnover","Risco de Turnover"),
    ]),
]


# ─────────────────────────────────────────────────────────────────────────────
# CSS INJETADO UMA VEZ
# ─────────────────────────────────────────────────────────────────────────────

_CSS = """
<style>
/* ── Botões de acesso rápido ─────────────────────────────────────────── */
div[data-testid="stButton"] > button {
    height: 64px !important;
    font-size: .92rem !important;
    font-weight: 500 !important;
    border-radius: 10px !important;
    border: 1.5px solid var(--border, #d0dce8) !important;
    background: var(--card-bg, #f7fafd) !important;
    color: var(--text-primary, #1a3550) !important;
    transition: background .15s, border-color .15s, box-shadow .15s !important;
    white-space: normal !important;
    line-height: 1.25 !important;
    padding: 0.4rem .8rem !important;
}
div[data-testid="stButton"] > button:hover {
    background: var(--bg-secondary, #e6f0fa) !important;
    border-color: var(--accent, #2E75B6) !important;
    box-shadow: 0 2px 8px rgba(0,0,0,.18) !important;
}
/* ── Faixa de alerta crítico ─────────────────────────────────────────── */
.alerta-card {
    border-radius: 9px;
    padding: 10px 13px;
    margin-bottom: 7px;
    border-left: 4px solid;
    font-size: .84rem;
}
/* ── KPI bar ─────────────────────────────────────────────────────────── */
.kpi-box {
    border-radius: 10px;
    padding: 12px 16px;
    text-align: center;
    border: 1px solid var(--border, #dde3ec);
    background: var(--card-bg, #f8fafd);
}
.kpi-num  { font-size: 1.8rem; font-weight: 800; line-height: 1.1; }
.kpi-lbl  { font-size: .75rem; color: #666; margin-top: 2px; }
</style>
"""


# ─────────────────────────────────────────────────────────────────────────────
# [1] HEADER SLIM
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
    dia_s  = _DIAS[hoje.weekday()]
    mes_s  = _MESES[hoje.month - 1]
    data_s = f"{dia_s}, {hoje.day:02d} {mes_s} {hoje.year}"

    # Clima inline (best-effort) — usa Open-Meteo via _buscar_clima de dashboard.py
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
        f"<span style='font-size:.85rem;color:#555;font-style:italic'>💬 {msg_bv}</span>"
        if msg_bv else ""
    )

    st.markdown(f"""
    <div style="display:flex;align-items:center;justify-content:space-between;
                flex-wrap:wrap;gap:6px;margin-bottom:4px">
        <div>
            <span style="font-size:1.4rem;font-weight:800;
                         color:var(--text-primary,#1a3550)">
                {_saudacao()}, {usuario.capitalize()}
            </span>
            <span style="font-size:.82rem;color:#888;margin-left:10px">
                📅 {data_s}{clima_txt}
            </span>
        </div>
        <div>{bv_html}</div>
    </div>
    """, unsafe_allow_html=True)

    # Toast nova versão
    try:
        from utils.launcher import carregar_cfg as _cfg
        _nova_v = _cfg().get("nova_versao_disponivel")
        if _nova_v:
            st.toast(f"🔔 Nova versão disponível: v{_nova_v}", icon="🔔")
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# [2] KPI BAR — headcount, alertas críticos, extras hoje, aniversários
# ─────────────────────────────────────────────────────────────────────────────

def _kpi_bar() -> None:
    headcount, criticos, extras_hoje, anivs = 0, 0, 0.0, 0

    try:
        with get_connection() as conn:
            headcount = conn.execute(
                "SELECT COUNT(*) FROM funcionarios WHERE status='Ativo'"
            ).fetchone()[0] or 0
    except Exception:
        pass

    try:
        from utils.dashboard_alertas import GeradorAlertasRH
        alertas = GeradorAlertasRH().gerar_todos_alertas()
        criticos = sum(1 for a in alertas if a.severidade == "CRÍTICA")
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
        hoje  = date.today()
        daqui7 = hoje + timedelta(days=7)
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT data_nascimento FROM funcionarios WHERE status='Ativo' "
                "AND data_nascimento IS NOT NULL AND TRIM(data_nascimento)!=''"
            ).fetchall()
        for (dn,) in rows:
            try:
                s = str(dn).strip()
                mes_n = int(s[5:7]) if s[4] in "-/" else int(s[3:5])
                dia_n = int(s[8:10]) if s[4] in "-/" else int(s[:2])
                aniv  = date(hoje.year, mes_n, dia_n)
                if hoje <= aniv <= daqui7:
                    anivs += 1
            except Exception:
                pass
    except Exception:
        pass

    cor_crit = "#c62828" if criticos > 0 else "#2e7d32"
    cor_aniv = "#e65100" if anivs > 0 else "#888"

    k = [
        (str(headcount),     "👥 Ativos",              "#1565c0"),
        (str(criticos),      "🔴 Alertas Críticos",    cor_crit),
        (f"{extras_hoje:.0f}h","⏱️ Extras Hoje",       "#e65100"),
        (str(anivs),         "🎂 Aniversários (7d)",   cor_aniv),
    ]
    cols = st.columns(4)
    for col, (num, lbl, cor) in zip(cols, k):
        with col:
            st.markdown(
                f"<div class='kpi-box'>"
                f"<div class='kpi-num' style='color:{cor}'>{num}</div>"
                f"<div class='kpi-lbl'>{lbl}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )


# ─────────────────────────────────────────────────────────────────────────────
# [3] FAIXA DE ALERTAS — apenas CRÍTICA e ALTA, 3 por linha
# ─────────────────────────────────────────────────────────────────────────────

def _faixa_alertas() -> None:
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
            f"🟡 {medios} alerta(s) médio(s) · 🔵 {baixos} baixo(s) — sem urgências críticas. "
            f"<a href='#' style='color:#1565c0'>Ver todos →</a></div>",
            unsafe_allow_html=True,
        )
        return

    _CORES = {
        "CRÍTICA": ("#fdecea", "#c62828", "🔴"),
        "ALTA":    ("#fff3e0", "#e65100", "🟠"),
    }

    POR_LINHA = 3
    for row_start in range(0, min(len(urgentes), 6), POR_LINHA):
        chunk = urgentes[row_start:row_start + POR_LINHA]
        cols  = st.columns(POR_LINHA)
        for col, alerta in zip(cols, chunk):
            bg, borda, emoji = _CORES.get(alerta.severidade, ("#f5f5f5", "#9e9e9e", "⚪"))
            acao = alerta.acao_sugerida or ""
            with col:
                st.markdown(
                    f"<div style='background:{bg};border-left:4px solid {borda};"
                    f"border-radius:8px;padding:9px 12px;'>"
                    f"<div style='font-size:.72rem;font-weight:700;color:{borda};"
                    f"letter-spacing:.4px'>{emoji} {alerta.severidade} · {alerta.tipo}</div>"
                    f"<div style='font-size:.87rem;font-weight:700;margin:2px 0'>"
                    f"{alerta.funcionario}</div>"
                    f"<div style='font-size:.8rem;color:#444'>{alerta.mensagem}</div>"
                    f"{'<div style=font-size:.75rem;color:' + borda + ';margin-top:4px>💡 ' + acao + '</div>' if acao else ''}"
                    f"</div>",
                    unsafe_allow_html=True,
                )

    total  = len(alertas)
    outros = total - min(len(urgentes), 6)
    label  = f"🚨 Ver todos os {total} alertas" + (f" (+{outros} outros)" if outros > 0 else "")
    if st.button(label, key="home_v2_btn_alertas"):
        st.session_state["_navegar_para_aba"] = "Alertas"
        st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# [4] ACESSO RÁPIDO CATEGORIZADO — tabs com botões por grupo
# ─────────────────────────────────────────────────────────────────────────────

def _acesso_rapido(pode_acessar_fn) -> None:
    st.markdown("#### 🔗 Acesso Rápido")

    tab_labels = [g[0] for g in _GRUPOS_ATALHOS]
    tabs = st.tabs(tab_labels)

    for tab, (_, atalhos) in zip(tabs, _GRUPOS_ATALHOS):
        with tab:
            visiveis = [(ico, nome, dest) for ico, nome, dest in atalhos
                        if pode_acessar_fn(dest)]
            if not visiveis:
                st.caption("Sem módulos disponíveis para seu perfil.")
                continue
            POR_COL = 4
            for row_start in range(0, len(visiveis), POR_COL):
                row   = visiveis[row_start:row_start + POR_COL]
                cols  = st.columns(POR_COL)
                for col, (ico, nome, dest) in zip(cols, row):
                    with col:
                        if st.button(
                            f"{ico}  {nome}",
                            key=f"hv2_{nome}",
                            use_container_width=True,
                        ):
                            st.session_state["_navegar_para_aba"] = dest
                            st.rerun()
                for col in cols[len(row):]:
                    col.empty()


# ─────────────────────────────────────────────────────────────────────────────
# [5] COLUNA LATERAL — período + aniversários + insight mini
# ─────────────────────────────────────────────────────────────────────────────

def _card_periodo_mini() -> None:
    """Versão mini do card de período operacional para coluna lateral."""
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
        dias    = (date.today() - inicio).days
        dias_tx = f"{inicio.strftime('%d/%m')} · {dias}d"
    except Exception:
        dias_tx = ativo.get("data_inicio", "")

    st.markdown(
        f"<div style='background:{cor_bg};border:1.5px solid {cor_brd};"
        f"border-radius:9px;padding:11px 14px'>"
        f"<span style='font-weight:700;color:{cor};font-size:.95rem'>{icone} {periodo}</span>"
        f"<div style='font-size:.78rem;color:#666;margin-top:3px'>{dias_tx}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )


def _aniversariantes_mes_local(mes: int) -> list:
    """Aniversariantes do mês — fallback inline se import de dashboard falhar."""
    try:
        with get_connection() as conn:
            import pandas as _pd
            df = _pd.read_sql(
                """SELECT nome, data_nascimento FROM funcionarios
                   WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')
                     AND data_nascimento IS NOT NULL AND data_nascimento != ''
                     AND CAST(strftime('%m', data_nascimento) AS INTEGER) = ?
                   ORDER BY CAST(strftime('%d', data_nascimento) AS INTEGER)""",
                conn, params=[mes],
            )
        hoje = date.today()
        result = []
        for _, r in df.iterrows():
            try:
                dn = _pd.to_datetime(r["data_nascimento"]).date()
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


def _mini_aniversarios() -> None:
    """Aniversários do mês: hoje em destaque, restantes compactos."""
    st.markdown("##### 🎂 Aniversários do Mês")
    hoje = date.today()

    try:
        from abas.dashboard import _aniversariantes_mes
        lista = _aniversariantes_mes(hoje.month)
    except Exception:
        lista = _aniversariantes_mes_local(hoje.month)

    if not lista:
        st.caption("Nenhum aniversário este mês.")
        return

    st.caption(f"{len(lista)} aniversariante(s) em {hoje.strftime('%B')}")

    hoje_l  = [p for p in lista if p["hoje"]]
    prox_l  = [p for p in lista if not p["hoje"] and p["dia"] >= hoje.day]
    pass_l  = [p for p in lista if not p["hoje"] and p["dia"] < hoje.day]

    for p in hoje_l:
        prims = p["nome"].split()[0]
        st.markdown(
            f"<div style='background:#fff9c4;border-radius:8px;padding:8px 11px;"
            f"border-left:3px solid #ffc107;font-size:.85rem;margin-bottom:5px'>"
            f"🎉 <b>{prims}</b> — {p['idade']} anos hoje!</div>",
            unsafe_allow_html=True,
        )

    for p in prox_l:
        aniv   = date(hoje.year, hoje.month, p["dia"])
        dias_f = (aniv - hoje).days
        quando = "amanhã" if dias_f == 1 else f"em {dias_f}d"
        prims  = p["nome"].split()[0]
        st.markdown(
            f"<div style='font-size:.82rem;color:#444;padding:4px 0;"
            f"border-bottom:1px solid #eee'>"
            f"🎂 <b>{prims}</b> — dia {p['dia']:02d} ({quando})</div>",
            unsafe_allow_html=True,
        )

    if pass_l:
        with st.expander(f"Já comemorados ({len(pass_l)})", expanded=False):
            for p in pass_l:
                prims = p["nome"].split()[0]
                st.caption(f"🎂 {prims} — dia {p['dia']:02d} ({p['idade']} anos)")


def _insight_mini() -> None:
    """Card compacto de sazonalidade: só o número mais relevante."""
    st.markdown("##### 📊 Sazonalidade")
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT SUBSTR(data,1,7) AS mes,
                          SUM(extra_50+extra_100) AS extras
                   FROM registros_ponto WHERE data >= date('now','-24 months')
                   GROUP BY mes ORDER BY mes""",
                conn,
            )
    except Exception:
        st.caption("Sem dados de ponto disponíveis.")
        return

    if df.empty or len(df) < 6:
        st.caption("Histórico insuficiente — necessário ao menos 6 meses de registros.")
        return

    df["mes_num"] = df["mes"].str[5:7].astype(int)
    media_mes   = df.groupby("mes_num")["extras"].mean()
    media_geral = media_mes.mean()
    if media_geral == 0:
        st.caption("Nenhuma hora extra registrada no período.")
        return

    mes_atual = date.today().month
    media_at  = media_mes.get(mes_atual, media_geral)
    var       = (media_at - media_geral) / media_geral * 100

    emoji = "📈" if var > 10 else "📉" if var < -10 else "➡️"
    cor   = "#c62828" if var > 10 else "#2e7d32" if var < -10 else "#555"
    sinal = f"+{var:.0f}%" if var > 0 else f"{var:.0f}%"

    _MESES_PT = ["","Jan","Fev","Mar","Abr","Mai","Jun",
                 "Jul","Ago","Set","Out","Nov","Dez"]
    st.markdown(
        f"<div style='border-radius:8px;padding:10px 13px;border:1px solid #dde3ec;"
        f"background:var(--card-bg,#f8fafd)'>"
        f"<div style='font-size:.8rem;color:#666'>{_MESES_PT[mes_atual]} vs histórico</div>"
        f"<div style='font-size:1.5rem;font-weight:800;color:{cor}'>{emoji} {sinal}</div>"
        f"<div style='font-size:.75rem;color:#888'>Média histórica: {media_geral:.0f}h extras/mês</div>"
        f"</div>",
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────────────────────
# [6] PAINEL DO COLABORADOR (operador) — reutilizado sem alterar lógica
# ─────────────────────────────────────────────────────────────────────────────

def _painel_colaborador(usuario: str) -> None:
    """Painel de autoatendimento para nível operador."""
    st.markdown("#### 👤 Meu Painel")
    st.caption("Seu ponto, banco de horas e férias.")

    hoje     = date.today()
    filtro   = f"{hoje.year}-{hoje.month:02d}-%"

    try:
        with get_connection() as conn:
            df_eu = pd.read_sql(
                "SELECT * FROM funcionarios WHERE UPPER(nome) LIKE ? LIMIT 1",
                conn, params=[f"%{usuario.upper()}%"],
            )
            if df_eu.empty:
                st.caption("Funcionário não encontrado no banco.")
                return

            df_pt = pd.read_sql(
                "SELECT data, entrada, saida, normal, extra_50, extra_100, total_horas "
                "FROM registros_ponto WHERE nome LIKE ? AND data LIKE ? ORDER BY data DESC",
                conn, params=[f"%{usuario}%", filtro],
            )
            try:
                from utils.db_helpers import obter_nome_coluna_funcionario
                _cbh  = obter_nome_coluna_funcionario("banco_horas")
                _cfer = obter_nome_coluna_funcionario("ferias")
            except Exception:
                _cbh = _cfer = "nome_funcionario"
            df_bh = pd.read_sql(
                f"SELECT tipo, horas, observacao, data_lancamento "
                f"FROM banco_horas WHERE {_cbh} LIKE ? ORDER BY data_lancamento DESC LIMIT 10",
                conn, params=[f"%{usuario}%"],
            )
            df_fer = pd.read_sql(
                f"SELECT data_inicio, data_fim, observacao FROM ferias "
                f"WHERE {_cfer} LIKE ? ORDER BY data_inicio DESC LIMIT 5",
                conn, params=[f"%{usuario}%"],
            )
    except Exception as e:
        logger.debug("_painel_colaborador: %s", e)
        return

    _tab_pt, _tab_bh, _tab_fer = st.tabs(
        ["📋 Meu Ponto", "⏱️ Banco de Horas", "🏖️ Minhas Férias"]
    )

    with _tab_pt:
        if df_pt.empty:
            st.info("Nenhum registro de ponto este mês.")
        else:
            tot_ext = (df_pt["extra_50"].fillna(0) + df_pt["extra_100"].fillna(0)).sum()
            tot_h   = df_pt["total_horas"].fillna(0).sum()
            m1, m2, m3 = st.columns(3)
            m1.metric("Dias registrados", len(df_pt))
            m2.metric("Total de horas",   f"{tot_h:.1f}h")
            m3.metric("Horas extras",     f"{tot_ext:.1f}h",
                      delta_color="inverse" if tot_ext > 20 else "normal")
            st.dataframe(df_pt.rename(columns={
                "data": "Data", "entrada": "Entrada", "saida": "Saída",
                "normal": "H. Normais", "extra_50": "Extra 50%",
                "extra_100": "Extra 100%", "total_horas": "Total",
            }), use_container_width=True, hide_index=True)

    with _tab_bh:
        if df_bh.empty:
            st.info("Nenhuma movimentação no banco de horas.")
        else:
            saldo = sum(
                r["horas"] if r["tipo"] == "CREDITO" else -r["horas"]
                for _, r in df_bh.iterrows()
            )
            cor_s = "#2e7d32" if saldo >= 0 else "#c62828"
            st.markdown(
                f"<div style='font-size:1.05rem;font-weight:700;color:{cor_s};"
                f"margin-bottom:6px'>Saldo: {saldo:+.1f}h</div>",
                unsafe_allow_html=True,
            )
            st.dataframe(df_bh.rename(columns={
                "tipo": "Tipo", "horas": "Horas",
                "observacao": "Observação", "data_lancamento": "Data",
            }), use_container_width=True, hide_index=True)

    with _tab_fer:
        if df_fer.empty:
            st.info("Nenhuma férias registrada.")
        else:
            for _, fr in df_fer.iterrows():
                try:
                    dias_f = (
                        pd.to_datetime(fr["data_fim"]).date()
                        - pd.to_datetime(fr["data_inicio"]).date()
                    ).days + 1
                except Exception:
                    dias_f = "?"
                st.markdown(
                    f"🏖️ **{fr['data_inicio']}** → **{fr['data_fim']}** · {dias_f} dias"
                    + (f" · *{fr['observacao']}*" if fr.get("observacao") else "")
                )


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_home_v2() -> None:
    """Página inicial v2 — layout limpo e hierarquizado."""

    # Injetar CSS uma vez
    st.markdown(_CSS, unsafe_allow_html=True)

    # Auth context
    try:
        from utils.auth import usuario_logado, pode_acessar_aba, nivel_acesso
    except Exception:
        usuario_logado  = lambda: "Usuário"
        pode_acessar_aba = lambda _: True
        nivel_acesso    = lambda: "gestor"

    usuario = usuario_logado()
    nivel   = nivel_acesso()

    # Preferências de widgets (sidebar)
    if "_home_widgets" not in st.session_state:
        st.session_state["_home_widgets"] = {
            "alertas": True,
            "aniversarios": True,
            "periodo_operacional": True,
            "insights_sazonalidade": True,
            "grade_atalhos": True,
        }
    with st.sidebar:
        with st.expander("🎛️ Personalizar Início", expanded=False):
            st.caption("Seções visíveis:")
            for _wk, _wlbl in [
                ("alertas",               "🚨 Alertas"),
                ("aniversarios",          "🎂 Aniversários"),
                ("periodo_operacional",   "🏭 Período Operacional"),
                ("insights_sazonalidade", "📊 Sazonalidade"),
                ("grade_atalhos",         "🔗 Acesso Rápido"),
            ]:
                st.session_state["_home_widgets"][_wk] = st.checkbox(
                    _wlbl,
                    value=st.session_state["_home_widgets"].get(_wk, True),
                    key=f"_widget_{_wk}",
                )

    _w = st.session_state["_home_widgets"]

    # ── [1] Cabeçalho slim ────────────────────────────────────────────────────
    _header_slim(usuario)

    # ── [1.5] Banner de configuração inicial (admin, wizard não concluído) ────
    if nivel in ("admin", "rh"):
        try:
            from utils.setup_wizard import wizard_concluido
            if not wizard_concluido():
                st.warning(
                    "⚙️ **Sistema não configurado.** Complete a **Configuração Inicial** "
                    "para ativar contratos PDF, relatórios e exportações com os dados da empresa.",
                    icon="⚠️",
                )
                if st.button("🚀 Iniciar Configuração", key="home_wizard_btn", type="primary"):
                    st.session_state["_menu_escolha"] = "Configuração Inicial"
                    st.rerun()
        except Exception:
            pass

    # ── [2] KPI bar ───────────────────────────────────────────────────────────
    with st.spinner("Carregando indicadores..."):
        _kpi_bar()

    st.write("")  # espaçamento

    # ── [3] Faixa de alertas ──────────────────────────────────────────────────
    if _w.get("alertas", True):
        _faixa_alertas()
        st.write("")

    # ── Painel operador (aparece ANTES dos atalhos, ocupa largura total) ───────
    if nivel == "operador":
        _painel_colaborador(usuario)
        st.divider()

    # ── Layout em duas colunas ────────────────────────────────────────────────
    col_esq, col_dir = st.columns([5, 3], gap="medium")

    with col_esq:
        # [4] Acesso rápido categorizado
        if _w.get("grade_atalhos", True):
            _acesso_rapido(pode_acessar_aba)

    with col_dir:
        # [5a] Período Operacional
        if _w.get("periodo_operacional", True):
            _card_periodo_mini()
            st.write("")

        # [5b] Aniversários compactos
        if _w.get("aniversarios", True):
            _mini_aniversarios()
            st.write("")

        # [5c] Insight de sazonalidade mini
        if _w.get("insights_sazonalidade", True):
            _insight_mini()
