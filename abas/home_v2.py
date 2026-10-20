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
except (ImportError, KeyError):
    from db import get_connection


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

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
    ]),
    ("👥 Colaboradores", [
        ("👥", "Funcionários",         "Funcionários"),
        ("📁", "Ficha do Funcionário", "Ficha do Funcionário"),
        ("✅", "Aprovações",           "Aprovações"),
        ("🔗", "Portal do Colaborador","Portal do Colaborador"),
        ("🩺", "Atestados",            "Atestados"),
        ("⚠️","Ocorrências",          "Ocorrências"),
        ("📝", "Advertências",         "Advertências"),
        ("🌐", "Organograma",          "Organograma"),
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
    ("🦺 Saúde e Segurança", [
        ("🦺", "EPI",                "EPI"),
        ("🎓", "Cursos NR",          "Cursos NR"),
        ("🩺", "Agenda de Exames",   "Agenda de Exames"),
        ("📋", "Ordem de Serviço",   "Ordem de Serviço"),
        ("🩺", "PCMSO / LTCAT",      "PGRTR / PCMSO / LTCAT"),
        ("🚗", "CNH",                "CNH"),
        ("🏥", "CAT",                "CAT"),
    ]),
    ("📊 Análises & IA", [
        ("📊", "Dashboard",        "Dashboard"),
        ("🎯", "KPIs de RH",       "KPIs de RH"),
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
/* ── Botões de acesso rápido (só eles: o resto da página usa o botão padrão) ── */
.st-key-hv2_atalhos div[data-testid="stButton"] > button {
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
.st-key-hv2_atalhos div[data-testid="stButton"] > button:hover {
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
    min-height: 112px;
    box-sizing: border-box;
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
.kpi-lbl  { font-size: .75rem; color: var(--text-primary, #555); opacity: .78; margin-top: 2px; }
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
# [2] KPI BAR — headcount, alertas críticos, extras hoje
# ─────────────────────────────────────────────────────────────────────────────

import threading as _threading_al

# ── Alertas RH: warm em BACKGROUND (não bloqueia o render) ────────────────────
# gerar_todos_alertas() custa ~6s (~15 idas ao Turso + treino ML). Antes rodava
# síncrono e travava a home/sidebar a cada expiração do cache (5 min) — inclusive
# no login. Agora um store process-wide é aquecido por uma thread daemon; a UI
# lê o resultado quando pronto (a home faz polling via fragment até ficar pronto)
# e nunca mais bloqueia após a 1ª geração (serve o último resultado e re-aquece).
# Re-aquece em background após isso. Era 5 min: no Turso cada geração congela o
# app por alguns segundos (o libsql segura o GIL nas ~17 consultas) e os alertas
# (férias, experiência, CNH, cursos...) mudam em dias, não minutos.
_ALERTAS_TTL = 1800  # segundos
_alertas_lock = _threading_al.Lock()
_alertas_store: dict = {"ts": 0.0, "alertas": [], "running": False, "pronto": False}


def _gerar_alertas_rh() -> list:
    try:
        from utils.dashboard_alertas import GeradorAlertasRH
        return GeradorAlertasRH().gerar_todos_alertas()
    except Exception:
        return []


def _disparar_warm_alertas() -> None:
    """Garante a geração dos alertas em background (idempotente)."""
    import time as _t
    _agora = _t.time()
    with _alertas_lock:
        if _alertas_store["running"]:
            return
        if _alertas_store["pronto"] and (_agora - _alertas_store["ts"] < _ALERTAS_TTL):
            return  # ainda fresco
        _alertas_store["running"] = True

    def _run() -> None:
        res = _gerar_alertas_rh()
        with _alertas_lock:
            _alertas_store["alertas"] = res
            _alertas_store["ts"] = _t.time()
            _alertas_store["running"] = False
            _alertas_store["pronto"] = True

    _threading_al.Thread(target=_run, daemon=True).start()


def _alertas_estado() -> tuple[bool, list]:
    """Retorna (pronto, alertas). Dispara o warm em background se necessário.

    `pronto` só é False antes da 1ª geração (cold start do processo). Depois
    disso serve sempre o último resultado — re-aquecendo em background após o TTL,
    sem nunca voltar a bloquear."""
    _disparar_warm_alertas()
    with _alertas_lock:
        return _alertas_store["pronto"], list(_alertas_store["alertas"])


def _alertas_rh_cached() -> list:
    """Compat: alertas já computados (pode vir vazio enquanto carrega em
    background). Prefira _alertas_estado() para saber se está pronto."""
    _, alertas = _alertas_estado()
    return alertas


@st.cache_data(ttl=60, show_spinner=False)
def _kpi_contagens(hoje: str) -> tuple:
    """(headcount, extras_hoje) numa conexão só, cacheado 60s — eram 2 idas ao
    Turso a cada clique na tela inicial."""
    headcount, extras_hoje = 0, 0.0
    try:
        with get_connection() as conn:
            headcount = conn.execute(
                "SELECT COUNT(*) FROM funcionarios WHERE status='Ativo'"
            ).fetchone()[0] or 0
            r = conn.execute(
                "SELECT COALESCE(SUM(extra_50+extra_100),0) FROM registros_ponto WHERE data=?",
                (hoje,),
            ).fetchone()
            extras_hoje = float(r[0]) if r else 0.0
    except Exception:
        pass
    return headcount, extras_hoje


def _kpi_bar(pode_acessar_fn=None) -> None:
    headcount, extras_hoje = _kpi_contagens(date.today().isoformat())

    _pronto_al, _alertas_kpi = _alertas_estado()
    # Mesma conta do contador do menu (crítica + alta)
    urgentes = sum(1 for a in _alertas_kpi if a.severidade in ("CRÍTICA", "ALTA"))

    # Tons médios: contraste >= 3:1 tanto em fundo claro quanto nos temas escuros
    cor_crit = "#e53935" if urgentes > 0 else "#2a9247"
    # Enquanto os alertas carregam em background, mostra "…" em vez de 0 (evita
    # exibir "0 urgentes" falso antes da 1ª geração).
    _crit_txt = str(urgentes) if _pronto_al else "…"

    k = [
        (str(headcount),        "👥 Funcionários ativos", "#3b82f6"),
        (_crit_txt,             "🔴 Alertas urgentes",    cor_crit),
    ]
    if pode_acessar_fn is None or pode_acessar_fn("Aprovações"):
        try:
            pendentes = sum(n for _, n in _pendentes_por_tipo())
        except Exception:
            pendentes = 0
        k.append((str(pendentes), "✅ Aprovações pendentes", "#6a3fb5" if pendentes else "#2a9247"))
    k.append((f"{extras_hoje:.0f}h", "⏱️ Extras hoje", "#ea580c"))
    cols = st.columns(len(k), gap="small")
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

@st.fragment(run_every=1.5)
def _faixa_alertas_carregando() -> None:
    """Placeholder enquanto os alertas são gerados em background. Faz polling
    (run_every) e, quando prontos, força um rerun completo para a página
    re-renderizar com dados reais (faixa + KPI + badge da sidebar)."""
    pronto, _ = _alertas_estado()
    if pronto:
        st.rerun()
    st.caption("🔄 Carregando alertas de RH em segundo plano…")


def _grade(cartoes: list, por_linha: int = 3) -> None:
    """Desenha cartões (funções sem argumento) numa grade de colunas iguais."""
    for ini in range(0, len(cartoes), por_linha):
        cols = st.columns(por_linha, gap="small")
        for col, desenhar in zip(cols, cartoes[ini:ini + por_linha]):
            with col:
                desenhar()


def _faixa_alertas(pode_acessar_fn=None) -> None:
    """Alertas CRÍTICA/ALTA (até 6) e avisos dos módulos de estoque numa grade única de 3 colunas."""
    _, alertas = _alertas_estado()

    urgentes = [a for a in alertas if a.severidade in ("CRÍTICA", "ALTA")]
    cartoes = []

    if not alertas:
        st.markdown(
            "<div style='background:#e8f5e9;border-radius:9px;padding:10px 14px;"
            "border-left:4px solid #2e7d32;font-size:.88rem;color:#2e7d32;font-weight:600'>"
            "✅ Sistema saudável — nenhum alerta pendente</div>",
            unsafe_allow_html=True,
        )
    elif not urgentes:
        medios = sum(1 for a in alertas if a.severidade == "MÉDIA")
        baixos = sum(1 for a in alertas if a.severidade == "BAIXA")
        st.markdown(
            f"<div style='background:#fff8e1;border-radius:9px;padding:10px 14px;"
            f"border-left:4px solid #f9a825;font-size:.88rem;color:#795548'>"
            f"🟡 {medios} alerta(s) médio(s) · 🔵 {baixos} baixo(s) — sem urgências críticas. "
            f"<a href='#' style='color:#1565c0'>Ver todos →</a></div>",
            unsafe_allow_html=True,
        )

    _CORES = {
        "CRÍTICA": ("#fdecea", "#c62828", "🔴"),
        "ALTA":    ("#fff3e0", "#e65100", "🟠"),
    }

    def _cartao_alerta(grupo: list, idx: int) -> None:
        """Um cartão por tipo de alerta: um caso mostra a pessoa; vários, quantos e quem."""
        try:
            from utils.dashboard_alertas import AlertaRH, destino_alerta
            from utils.dashboard_alertas_ui import _ir_resolver
        except ImportError:
            AlertaRH = destino_alerta = _ir_resolver = None
        a = grupo[0]
        bg, borda, emoji = _CORES.get(a.severidade, ("#f5f5f5", "#9e9e9e", "⚪"))
        acao = a.acao_sugerida or ""
        if len(grupo) == 1:
            titulo, texto, alvo = a.funcionario, a.mensagem, a
        else:
            nomes = [g.funcionario for g in grupo]
            lista = ", ".join(n.split()[0].title() for n in nomes[:4]) + (f" e mais {len(nomes) - 4}" if len(nomes) > 4 else "")
            titulo = f"{len(grupo)} casos"
            texto = lista
            if AlertaRH:
                alvo = AlertaRH(a.tipo, a.severidade, "Vários",
                                f"{len(grupo)} casos de {a.tipo.replace('_', ' ').lower()}: {', '.join(nomes)}",
                                acao_sugerida=acao)
        st.markdown(
            f"<div class='alerta-card' style='background:{bg};border-left-color:{borda};"
            f"color:#1a2035'>"  # cartão claro em qualquer tema
            f"<div style='font-size:.72rem;font-weight:700;color:{borda};"
            f"letter-spacing:.4px'>{emoji} {a.severidade} · {a.tipo.replace('_', ' ')}</div>"
            f"<div style='font-size:.87rem;font-weight:700;margin:2px 0'>{titulo}</div>"
            f"<div style='font-size:.8rem;color:#444'>{texto}</div>"
            f"{'<div style=font-size:.75rem;color:' + borda + ';margin-top:4px>💡 ' + acao + '</div>' if acao else ''}"
            f"</div>",
            unsafe_allow_html=True,
        )
        if not destino_alerta:
            return
        destino = destino_alerta(a)
        if destino and (pode_acessar_fn is None or pode_acessar_fn(destino)):
            if st.button(f"Resolver em {destino} →", key=f"home_resolver_{idx}", width="stretch"):
                _ir_resolver(alvo, destino)

    # Agrupa por tipo (mantém a ordem de gravidade): 5 férias vencidas viram 1 cartão,
    # e sobra espaço para os outros problemas aparecerem
    grupos: dict[str, list] = {}
    for a in urgentes:
        grupos.setdefault(a.tipo, []).append(a)
    grupos_l = list(grupos.values())
    cartoes += [lambda g=g, i=i: _cartao_alerta(g, i) for i, g in enumerate(grupos_l[:6])]
    if pode_acessar_fn is not None:
        cartoes += _cartoes_aprovacoes(pode_acessar_fn) + _cartoes_estoque(pode_acessar_fn)
    _grade(cartoes)

    if urgentes:
        total  = len(alertas)
        outros = total - sum(len(g) for g in grupos_l[:6])
        label  = f"🚨 Ver todos os {total} alertas" + (f" (+{outros} outros)" if outros > 0 else "")
        if st.button(label, key="home_v2_btn_alertas"):
            st.session_state["_navegar_para_aba"] = "Alertas"
            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# [3.5] ESTOQUE — avisos dos módulos (só para quem acessa cada um)
# ─────────────────────────────────────────────────────────────────────────────

def _cartoes_estoque(pode_acessar_fn) -> list:
    """Peças em falta e insumos acabando/vencendo, como cartões da grade de alertas.
    Cada módulo lê o próprio banco (cache de 5 min)."""
    import importlib
    itens = []
    for aba, modulo in (("Estoque de Peças", "modulos.mecanica.integracao"),
                        ("Insumos Agrícolas", "modulos.insumos.integracao")):
        if not pode_acessar_fn(aba):
            continue
        try:
            r = importlib.import_module(modulo).resumo_alertas()
        except Exception as e:  # banco do módulo fora do ar não pode travar o Início
            logger.warning("home: resumo de %s indisponível: %s", aba, e)
            continue
        if aba == "Estoque de Peças":
            partes = ([f"🔴 {r['em_falta']} peça(s) em falta"] if r["em_falta"] else []) + \
                     ([f"🟡 {r['repor']} a repor"] if r["repor"] else []) + \
                     ([f"🗓️ {r['revisoes_vencidas']} revisão(ões) vencida(s)"] if r.get("revisoes_vencidas") else []) + \
                     ([f"🗓️ {r['revisoes_perto']} revisão(ões) perto de vencer"] if r.get("revisoes_perto") else [])
        else:
            partes = ([f"📉 {r['estoque']} insumo(s) acabando ou abaixo do mínimo"] if r["estoque"] else []) + \
                     ([f"⏰ {r['validade']} vencido(s) ou vencendo"] if r["validade"] else []) + \
                     ([f"🌱 {r['aplicacao']} aplicação(ões) com alerta"] if r["aplicacao"] else [])
        if partes:
            itens.append((aba, partes))

    def _cartao(aba: str, partes: list) -> None:
        icone = "🔧" if aba == "Estoque de Peças" else "🌱"
        linhas = "".join(f"<div style='font-size:.8rem;color:#444'>{p}</div>" for p in partes)
        st.markdown(
            f"<div class='alerta-card' style='background:#eef4fb;border-left-color:#2E75B6;"
            f"color:#1a2035'>"
            f"<div style='font-size:.72rem;font-weight:700;color:#2E75B6;letter-spacing:.4px'>"
            f"{icone} ESTOQUE</div>"
            f"<div style='font-size:.87rem;font-weight:700;margin:2px 0'>{aba}</div>"
            f"{linhas}</div>",
            unsafe_allow_html=True,
        )
        if st.button(f"Abrir {aba}", key=f"home_estoque_{aba}", width="stretch"):
            st.session_state["_navegar_para_aba"] = aba
            st.rerun()

    return [lambda aba=aba, partes=partes: _cartao(aba, partes) for aba, partes in itens]


@st.cache_data(ttl=60, show_spinner=False)
def _pendentes_por_tipo() -> list[tuple[str, int]]:
    """[(rótulo do tipo, quantidade)] das solicitações pendentes. Cache curto: muda a cada aprovação."""
    try:
        from utils.aprovacao import _TIPOS, listar_solicitacoes
    except ImportError:
        from aprovacao import _TIPOS, listar_solicitacoes
    df = listar_solicitacoes(status="pendente")
    if df is None or df.empty or "tipo" not in df.columns:
        return []
    return [(_TIPOS.get(t, t), int(n)) for t, n in df["tipo"].value_counts().items()]


def _cartoes_aprovacoes(pode_acessar_fn) -> list:
    """Pedidos aguardando aprovação, como cartão da grade de avisos."""
    if not pode_acessar_fn("Aprovações"):
        return []
    try:
        por_tipo = _pendentes_por_tipo()
    except Exception as e:
        logger.warning("home: aprovações pendentes indisponíveis: %s", e)
        return []
    if not por_tipo:
        return []

    def _cartao() -> None:
        total = sum(n for _, n in por_tipo)
        linhas = "".join(f"<div style='font-size:.8rem;color:#444'>{rot}: {n}</div>" for rot, n in por_tipo)
        st.markdown(
            f"<div class='alerta-card' style='background:#f3eefb;border-left-color:#6a3fb5;"
            f"color:#1a2035'>"
            f"<div style='font-size:.72rem;font-weight:700;color:#6a3fb5;letter-spacing:.4px'>"
            f"✅ APROVAÇÕES</div>"
            f"<div style='font-size:.87rem;font-weight:700;margin:2px 0'>"
            f"{total} pedido{'s' if total > 1 else ''} aguardando</div>"
            f"{linhas}</div>",
            unsafe_allow_html=True,
        )
        if st.button("Abrir Aprovações", key="home_aprovacoes", width="stretch"):
            st.session_state["_navegar_para_aba"] = "Aprovações"
            st.rerun()

    return [_cartao]


def _faixa_estoque(pode_acessar_fn) -> None:
    """Só os cartões de aprovações e estoque (usado enquanto os alertas de RH ainda carregam)."""
    _grade(_cartoes_aprovacoes(pode_acessar_fn) + _cartoes_estoque(pode_acessar_fn))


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
                            width="stretch",
                        ):
                            st.session_state["_navegar_para_aba"] = dest
                            st.rerun()
                for col in cols[len(row):]:
                    col.empty()


# ─────────────────────────────────────────────────────────────────────────────
# [5] COLUNA LATERAL — período + aniversários + insight mini
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=60, show_spinner=False)
def _periodo_ativo_cached() -> Optional[dict]:
    """Período ativo (1 ida ao banco por minuto, não 2 por render do Início)."""
    try:
        from utils.periodo_empresa import get_periodo_ativo
        return get_periodo_ativo()
    except Exception:
        return None


def _tem_periodo_ativo() -> bool:
    return bool(_periodo_ativo_cached())


def _tem_historico_extras() -> bool:
    """Sazonalidade precisa de 6 meses de ponto com alguma hora extra."""
    try:
        df = _extras_por_mes_24m()
        return len(df) >= 6 and float(df["extras"].fillna(0).sum()) > 0
    except Exception:
        return False


def _card_periodo_mini() -> None:
    """Versão mini do card de período operacional para coluna lateral."""
    st.markdown("##### 🏭 Período Operacional")
    try:
        from utils.periodo_empresa import PERIODOS
    except Exception:
        PERIODOS = {}
    ativo = _periodo_ativo_cached()

    if not ativo:
        st.caption("Nenhum período ativo.")
        return

    periodo = ativo["periodo"]
    cfg     = PERIODOS.get(periodo, {})
    icone   = cfg.get("icone", "🏭")
    cor     = cfg.get("cor", "#555")
    cor_brd = cfg.get("cor_borda", "#ccc")

    try:
        inicio  = datetime.strptime(ativo["data_inicio"], "%Y-%m-%d").date()
        dias    = (date.today() - inicio).days
        dias_tx = f"{inicio.strftime('%d/%m')} · {dias}d"
    except Exception:
        dias_tx = ativo.get("data_inicio", "")

    st.markdown(
        # Tom translúcido da cor do período: pastel no tema claro, tinta escura nos escuros
        f"<div style='background:{cor}1f;border:1.5px solid {cor_brd};"
        f"border-radius:9px;padding:11px 14px'>"
        f"<span style='font-weight:700;color:{cor};font-size:.95rem'>{icone} {periodo}</span>"
        f"<div style='font-size:.78rem;color:var(--text-primary,#555);opacity:.75;margin-top:3px'>{dias_tx}</div>"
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

    _MESES_PT = ["", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
                 "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
    st.caption(f"{len(lista)} aniversariante(s) em {_MESES_PT[hoje.month]}")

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
            f"<div style='font-size:.82rem;color:var(--text-primary, #444);padding:4px 0;"
            f"border-bottom:1px solid var(--border, #eee)'>"
            f"🎂 <b>{prims}</b> — dia {p['dia']:02d} ({quando})</div>",
            unsafe_allow_html=True,
        )

    if pass_l:
        with st.expander(f"Já comemorados ({len(pass_l)})", expanded=False):
            for p in pass_l:
                prims = p["nome"].split()[0]
                st.caption(f"🎂 {prims} — dia {p['dia']:02d} ({p['idade']} anos)")


@st.cache_data(ttl=300, show_spinner=False)
def _extras_por_mes_24m() -> pd.DataFrame:
    """Extras por mês dos últimos 24 meses (histórico — cacheado 5 min)."""
    with get_connection() as conn:
        return pd.read_sql(
            """SELECT SUBSTR(data,1,7) AS mes,
                      SUM(extra_50+extra_100) AS extras
               FROM registros_ponto WHERE data >= date('now','-24 months')
               GROUP BY mes ORDER BY mes""",
            conn,
        )


def _insight_mini() -> None:
    """Card compacto de sazonalidade: só o número mais relevante."""
    st.markdown("##### 📊 Sazonalidade")
    try:
        df = _extras_por_mes_24m().copy()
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
            m2.metric("Total de horas",   f"{num_br(tot_h, '.1f')}h")
            m3.metric("Horas extras",     f"{num_br(tot_ext, '.1f')}h",
                      delta_color="inverse" if tot_ext > 20 else "normal")
            st.dataframe(df_pt.rename(columns={
                "data": "Data", "entrada": "Entrada", "saida": "Saída",
                "normal": "H. Normais", "extra_50": "Extra 50%",
                "extra_100": "Extra 100%", "total_horas": "Total",
            }), width="stretch", hide_index=True)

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
            }), width="stretch", hide_index=True)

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
        with st.expander("Personalizar Início", expanded=False, icon=":material/tune:"):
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
        _kpi_bar(pode_acessar_aba)

    st.write("")  # espaçamento

    # ── [3] Alertas críticos + estoque numa grade única de 3 colunas ─────────
    if _w.get("alertas", True):
        _pronto_faixa, _ = _alertas_estado()
        if _pronto_faixa:
            _faixa_alertas(pode_acessar_aba)
        else:
            _faixa_alertas_carregando()  # polling até os alertas ficarem prontos
            _faixa_estoque(pode_acessar_aba)
        st.write("")

    # ── Painel operador (aparece ANTES dos atalhos, ocupa largura total) ───────
    if nivel == "operador":
        _painel_colaborador(usuario)
        st.divider()

    # ── [4] Período, aniversários e sazonalidade lado a lado, em colunas iguais ─
    # Período e sazonalidade só aparecem quando têm o que mostrar (sem cartão "vazio")
    _cartoes_info = [fn for chave, fn, tem in (
        ("periodo_operacional",   _card_periodo_mini, _tem_periodo_ativo),
        ("aniversarios",          _mini_aniversarios, lambda: True),
        ("insights_sazonalidade", _insight_mini,      _tem_historico_extras),
    ) if _w.get(chave, True) and tem()]
    if _cartoes_info:
        for col, desenhar in zip(st.columns(len(_cartoes_info), gap="medium"), _cartoes_info):
            with col:
                desenhar()
        st.write("")

    # ── [5] Acesso rápido categorizado (largura total) ───────────────────────
    if _w.get("grade_atalhos", True):
        with st.container(key="hv2_atalhos"):
            _acesso_rapido(pode_acessar_aba)
