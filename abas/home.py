# -*- coding: utf-8 -*-
"""
abas/home.py — Página Inicial do Sistema Kitagawa
===================================================
Exibe:
  1. Saudação personalizada (Bom dia / Boa tarde / Boa noite) + usuário logado
  2. Mensagem aleatória de boas-vindas (sorteada no login)
  3. Card do Período Operacional ativo
  4. Resumo de alertas críticos e altos com link para o Dashboard
  5. Grade de atalhos para todas as abas acessíveis

Navegação: clicar em um atalho define st.session_state["_navegar_para_aba"]
e chama st.rerun(), fazendo o menu lateral saltar para a aba correta.
"""
from __future__ import annotations

import logging
from datetime import datetime, date
from typing import Optional

import pandas as pd
import streamlit as st
try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# ATALHOS — label, ícone-emoji, chave de navegação
# ─────────────────────────────────────────────────────────────────────────────
# Ordem e ícones iguais aos do menu lateral; separadores ignorados.
_ATALHOS = [
    # ── Ponto ─────────────────────────────────────────────────────────────────
    ("✏️",  "Registrar Ponto",           "Registrar Ponto"),
    ("📲",  "QR Ponto",                  "QR Ponto"),
    ("📋",  "Escala",                    "Escala"),
    ("📄",  "Relatórios de Ponto",       "Relatórios de Ponto"),
    # ── Colaboradores ─────────────────────────────────────────────────────────
    ("👥",  "Funcionários",              "Funcionários"),
    ("📁",  "Ficha do Funcionário",      "Ficha do Funcionário"),
    ("📉",  "Absenteísmo",               "Absenteísmo"),
    ("🏖️", "Férias",                    "Férias"),
    ("🎉",  "Feriados",                  "Feriados"),
    # ── Financeiro ────────────────────────────────────────────────────────────
    ("💰",  "Pagamentos",                "Pagamentos e Trabalhistas"),
    ("🏦",  "Guia do FGTS",             "Guia do FGTS"),
    ("📅",  "Fechamento de Mês",         "Fechamento de Mês"),
    ("⏱️", "Banco de Horas",            "Banco de Horas"),
    # ── Análise ───────────────────────────────────────────────────────────────
    ("📊",  "Dashboard",                 "Dashboard"),
    ("🚨",  "Alertas",                   "Alertas"),
    ("📈",  "Produtividade",             "Produtividade"),
    # ── SST / RH ──────────────────────────────────────────────────────────────
    ("🩺",  "Atestados",                "Atestados"),
    ("⚠️", "Ocorrências",               "Ocorrências"),
    ("🦺",  "EPI",                       "EPI"),
    ("🚗",  "CNH",                       "CNH"),
    ("📋",  "Ordem de Serviço",          "Ordem de Serviço"),
    ("🎓",  "Cursos NR",                 "Cursos NR"),
    ("🩻",  "PGRTR / PCMSO / LTCAT",    "PGRTR / PCMSO / LTCAT"),
    # ── Operacional ───────────────────────────────────────────────────────────
    ("🌾",  "Período Operacional",       "Período Operacional"),
    ("🌿",  "Ambiental",                 "Ambiental"),
    ("💬",  "WhatsApp",                  "WhatsApp"),
    # ── IA ───────────────────────────────────────────────────────────────────
    ("🤖",  "IA Avançada",               "IA Avançada"),
    ("🔥",  "Burnout",                   "Burnout"),
    # ── Sistema ───────────────────────────────────────────────────────────────
    ("⚙️", "Configurações",             "Configurações"),
    ("🔍",  "Auditoria",                "Auditoria"),
    ("❓",  "Ajuda",                    "Ajuda"),
]


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _saudacao() -> str:
    hora = datetime.now().hour
    if hora < 12:
        return "☀️ Bom dia"
    if hora < 18:
        return "🌤️ Boa tarde"
    return "🌙 Boa noite"


def _card_periodo() -> None:
    """Exibe o card de Período Operacional ativo (ou aviso se nenhum)."""
    try:
        from utils.periodo_empresa import get_periodo_ativo, PERIODOS
        ativo = get_periodo_ativo()
    except Exception:
        ativo = None

    if ativo:
        periodo = ativo["periodo"]
        cfg = PERIODOS.get(periodo, {})
        icone   = cfg.get("icone", "🏭")
        cor     = cfg.get("cor", "#555")
        cor_bg  = cfg.get("cor_bg", "#f5f5f5")
        cor_brd = cfg.get("cor_borda", "#ccc")
        dica    = cfg.get("dica", "")

        # Dias em andamento
        try:
            from datetime import date
            inicio = datetime.strptime(ativo["data_inicio"], "%Y-%m-%d").date()
            dias = (date.today() - inicio).days
            dias_txt = f"Desde {inicio.strftime('%d/%m/%Y')} · {dias} dia{'s' if dias != 1 else ''} em andamento"
        except Exception:
            dias_txt = ativo.get("data_inicio", "")

        st.markdown(f"""
        <div style="
            background:{cor_bg};border:1.5px solid {cor_brd};
            border-radius:10px;padding:14px 18px;margin-bottom:4px
        ">
            <div style="font-size:1.05rem;font-weight:700;color:{cor}">
                {icone} Período ativo: {periodo}
            </div>
            <div style="font-size:.85rem;color:var(--text-primary,#555);opacity:0.78;margin-top:3px">{dias_txt}</div>
            {"<div style='font-size:.82rem;color:var(--text-primary,#666);opacity:0.72;margin-top:6px;font-style:italic'>💡 " + dica + "</div>" if dica else ""}
        </div>
        """, unsafe_allow_html=True)
    else:
        st.info("Nenhum período operacional ativo. Configure em **Período Operacional**.")


def _insights_sazonalidade() -> None:
    """Card de insights automáticos de sazonalidade na Home."""
    from datetime import date
    from utils.db import get_connection

    _chave = "_sazonalidade_insight_home"
    if _chave in st.session_state:
        _exibir_insights(st.session_state[_chave])
        return

    try:
        hoje = date.today()
        with get_connection() as conn:
            # Horas extras por mês dos últimos 2 anos
            df = pd.read_sql(
                """SELECT SUBSTR(data,1,7) as mes,
                          SUM(extra_50 + extra_100) as total_extras,
                          COUNT(DISTINCT nome) as funcionarios
                   FROM registros_ponto
                   WHERE data >= date('now', '-24 months')
                   GROUP BY mes ORDER BY mes""",
                conn,
            )
    except Exception:
        return

    if df.empty or len(df) < 4:
        return

    # Calcula média por mês do ano
    df["mes_num"] = df["mes"].str[5:7].astype(int)
    media_mes = df.groupby("mes_num")["total_extras"].mean()
    media_geral = media_mes.mean()

    if media_geral == 0:
        return

    mes_atual = hoje.month
    media_atual = media_mes.get(mes_atual, media_geral)
    variacao = ((media_atual - media_geral) / media_geral * 100) if media_geral > 0 else 0

    # Identifica meses de pico e vale
    top_mes = media_mes.idxmax()
    bot_mes = media_mes.idxmin()
    _meses_pt = ["", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
                 "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

    insights = {
        "mes_atual": mes_atual,
        "variacao": round(variacao, 1),
        "top_mes": top_mes,
        "top_mes_nome": _meses_pt[top_mes],
        "bot_mes": bot_mes,
        "bot_mes_nome": _meses_pt[bot_mes],
        "media_geral": round(float(media_geral), 1),
    }
    st.session_state[_chave] = insights
    _exibir_insights(insights)


def _exibir_insights(ins: dict) -> None:
    """Renderiza o card de insights de sazonalidade."""
    _meses_pt = ["", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
                 "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
    var = ins["variacao"]
    emoji = "📈" if var > 10 else "📉" if var < -10 else "➡️"
    cor = "#c62828" if var > 10 else "#2e7d32" if var < -10 else "#1565c0"
    sinal = f"+{var:.0f}%" if var > 0 else f"{var:.0f}%"

    with st.expander(f"📊 Insight de Sazonalidade — {_meses_pt[ins['mes_atual']]} {emoji}", expanded=True):
        c1, c2, c3 = st.columns(3)
        c1.metric(
            f"Este mês ({_meses_pt[ins['mes_atual']]})",
            sinal,
            delta=f"vs média histórica ({ins['media_geral']:.0f}h extras/mês)",
            delta_color="inverse" if var > 10 else "normal",
        )
        c2.metric("📈 Mês de maior demanda", ins["top_mes_nome"],
                  help="Mês historicamente com mais horas extras")
        c3.metric("📉 Mês de menor demanda", ins["bot_mes_nome"],
                  help="Mês historicamente com menos horas extras")

        if abs(var) > 10:
            if var > 10:
                st.warning(
                    f"⚠️ **{_meses_pt[ins['mes_atual']]}** historicamente tem **{var:.0f}% mais extras** "
                    f"que a média. Considere reforçar o quadro ou planejar compensações."
                )
            else:
                st.success(
                    f"✅ **{_meses_pt[ins['mes_atual']]}** historicamente tem **{abs(var):.0f}% menos extras** "
                    f"que a média — ótimo período para férias e manutenção."
                )


def _painel_aniversarios() -> None:
    """
    Painel completo de aniversariantes:
      • Hoje    — destaque visual com confetes, idade e botão WhatsApp
      • Semana  — próximos 7 dias (expandível)
      • Mês     — restante do mês (expandível)

    Melhoria v2026.5:
      - Query normaliza data_nascimento em qualquer formato (YYYY-MM-DD ou DD-MM-YYYY)
      - Nomes dos meses em português (não depende do locale do sistema)
      - Botão de parabéns via WhatsApp (Web ou API, conforme configuração)
      - Avatar com iniciais quando não há foto
    """
    from datetime import date, timedelta
    from utils.db import get_connection

    _MESES_PT = ["", "Janeiro","Fevereiro","Março","Abril","Maio","Junho",
                 "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]

    hoje = date.today()
    daqui7  = hoje + timedelta(days=7)

    # ── Busca todos os ativos com data de nascimento ──────────────────────────
    try:
        with get_connection() as conn:
            # Puxa telefone junto para o botão WhatsApp
            rows = conn.execute(
                """SELECT nome,
                          data_nascimento,
                          COALESCE(telefone, '') AS telefone,
                          foto_bytes,
                          foto_mime
                   FROM funcionarios
                   WHERE UPPER(TRIM(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')
                     AND data_nascimento IS NOT NULL
                     AND TRIM(data_nascimento) != ''""",
            ).fetchall()
    except Exception as _e:
        logger.debug("_painel_aniversarios: %s", _e)
        return

    if not rows:
        return

    # ── Classifica cada aniversariante ────────────────────────────────────────
    hoje_list, semana_list, mes_list = [], [], []

    for nome, nasc_raw, tel, foto, mime in rows:
        try:
            nasc_s = str(nasc_raw).strip()
            # Suporta YYYY-MM-DD e DD-MM-YYYY
            if len(nasc_s) >= 10 and nasc_s[4] in "-/":
                ano, mes_n, dia_n = int(nasc_s[:4]), int(nasc_s[5:7]), int(nasc_s[8:10])
            elif len(nasc_s) >= 10 and nasc_s[2] in "-/":
                dia_n, mes_n, ano = int(nasc_s[:2]), int(nasc_s[3:5]), int(nasc_s[6:10])
            else:
                continue

            # Aniversário neste ano
            try:
                aniv = date(hoje.year, mes_n, dia_n)
            except ValueError:
                continue  # 29/fev em ano não-bissexto

            idade = hoje.year - ano

            entry = (nome, aniv, idade, tel or "", foto, mime)

            if aniv == hoje:
                hoje_list.append(entry)
            elif hoje < aniv <= daqui7:
                semana_list.append(entry)
            elif aniv.month == hoje.month and aniv > hoje:
                mes_list.append(entry)
        except Exception:
            continue

    if not hoje_list and not semana_list and not mes_list:
        return

    # ── Helper: avatar (foto ou iniciais) ────────────────────────────────────
    def _avatar(nome: str, foto, mime, size: int = 72) -> None:
        if foto:
            try:
                st.image(foto, width=size)
                return
            except Exception:
                pass
        iniciais = "".join(p[0] for p in nome.split()[:2]).upper()
        st.markdown(
            f"<div style='width:{size}px;height:{size}px;background:linear-gradient(135deg,#FFA726,#FF7043);"
            f"border-radius:50%;display:flex;align-items:center;justify-content:center;"
            f"font-size:{size//2.8:.0f}px;font-weight:700;color:#fff;"
            f"box-shadow:0 2px 8px #FF702440'>{iniciais}</div>",
            unsafe_allow_html=True,
        )

    # ── Helper: link WhatsApp ─────────────────────────────────────────────────
    def _btn_wha(nome: str, tel: str, msg: str) -> None:
        if not tel:
            return
        import urllib.parse, re as _re
        d = _re.sub(r"\D", "", tel)
        if not d.startswith("55"):
            d = "55" + d
        url = f"https://wa.me/{d}?text={urllib.parse.quote(msg)}"
        st.link_button("💬 Parabéns", url, use_container_width=True)

    # ── HOJE ─────────────────────────────────────────────────────────────────
    if hoje_list:
        st.markdown(
            "<div style='background:linear-gradient(135deg,#FFF9C4,#FFE082);"
            "border-left:4px solid #FFC107;border-radius:10px;"
            "padding:12px 16px;margin-bottom:8px;font-size:.95rem;font-weight:700;color:#5D4037'>"
            "🎉 Aniversário(s) hoje! Não esqueça de parabenizar.</div>",
            unsafe_allow_html=True,
        )
        cols = st.columns(min(4, len(hoje_list)))
        for i, (nome, aniv, idade, tel, foto, mime) in enumerate(hoje_list):
            with cols[i % len(cols)]:
                _avatar(nome, foto, mime, size=76)
                st.markdown(f"**{nome.split()[0]}**")
                st.caption(f"🎂 {idade} anos hoje!")
                msg_wha = (
                    f"Olá, {nome.split()[0]}! 🎉🎂\n"
                    f"A equipe Kitagawa deseja um feliz aniversário!\n"
                    f"Que seu dia seja especial. Parabéns pelos {idade} anos! 🥳"
                )
                _btn_wha(nome, tel, msg_wha)
        st.markdown("")

    # ── SEMANA ────────────────────────────────────────────────────────────────
    if semana_list:
        with st.expander(f"📅 Próximos 7 dias ({len(semana_list)} aniversário(s))", expanded=True):
            for nome, aniv, idade, tel, foto, mime in sorted(semana_list, key=lambda x: x[1]):
                col_av, col_inf, col_wha = st.columns([1, 4, 2])
                with col_av:
                    _avatar(nome, foto, mime, size=46)
                with col_inf:
                    dias_faltam = (aniv - hoje).days
                    st.markdown(f"**{nome}**")
                    st.caption(
                        f"{aniv.strftime('%d/%m')} · {idade} anos · "
                        f"{'amanhã' if dias_faltam == 1 else f'em {dias_faltam} dias'}"
                    )
                with col_wha:
                    msg_wha = (
                        f"Olá, {nome.split()[0]}! Antecipando os parabéns pelo seu "
                        f"aniversário em {aniv.strftime('%d/%m')}! 🎂🎉\n"
                        f"Que seus {idade} anos sejam repletos de saúde e alegria!"
                    )
                    _btn_wha(nome, tel, msg_wha)

    # ── RESTANTE DO MÊS ───────────────────────────────────────────────────────
    if mes_list:
        nome_mes = _MESES_PT[hoje.month]
        with st.expander(f"🗓️ Restante de {nome_mes} ({len(mes_list)} aniversário(s))", expanded=False):
            for nome, aniv, idade, tel, foto, mime in sorted(mes_list, key=lambda x: x[1]):
                col_av, col_inf = st.columns([1, 5])
                with col_av:
                    _avatar(nome, foto, mime, size=38)
                with col_inf:
                    st.markdown(f"**{nome}** — {aniv.strftime('%d/%m')} · {idade} anos")


def _resumo_alertas() -> None:
    """Painel de alertas visual aprimorado com barra de saúde, agrupamento e timeline."""
    try:
        from utils.dashboard_alertas import GeradorAlertasRH
        alertas = GeradorAlertasRH().gerar_todos_alertas()
    except Exception as e:
        st.warning(f"Não foi possível carregar alertas: {e}")
        return

    if not alertas:
        st.markdown("""
        <div style="background:#e8f5e9;border-radius:12px;padding:18px 20px;
                    border-left:4px solid #2e7d32;display:flex;align-items:center;gap:12px">
            <span style="font-size:2rem">✅</span>
            <div>
                <div style="font-weight:700;color:#2e7d32;font-size:1rem">Sistema saudável</div>
                <div style="font-size:.85rem;color:#388e3c">Nenhum alerta pendente — tudo operando normalmente.</div>
            </div>
        </div>
        """, unsafe_allow_html=True)
        return

    criticos = [a for a in alertas if a.severidade == "CRÍTICA"]
    altos    = [a for a in alertas if a.severidade == "ALTA"]
    medios   = [a for a in alertas if a.severidade == "MÉDIA"]
    baixos   = [a for a in alertas if a.severidade == "BAIXA"]
    total    = len(alertas)

    # ── Barra de saúde do sistema ─────────────────────────────────────────────
    # Pontuação: crítico=40pts, alto=20, médio=8, baixo=2 (max ~200)
    score_ruim = min(len(criticos)*40 + len(altos)*20 + len(medios)*8 + len(baixos)*2, 200)
    saude = max(0, 100 - int(score_ruim / 2))
    cor_saude = "#c62828" if saude < 40 else "#e65100" if saude < 70 else "#2e7d32"
    emoji_saude = "🔴" if saude < 40 else "🟠" if saude < 70 else "🟢"
    st.markdown(f"""
    <div style="background:var(--bg-secondary,#f5f5f5);border-radius:12px;
                padding:14px 18px;margin-bottom:12px">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <span style="font-weight:700;font-size:.9rem">{emoji_saude} Saúde do Sistema</span>
            <span style="font-weight:800;font-size:1.2rem;color:{cor_saude}">{saude}%</span>
        </div>
        <div style="background:#e0e0e0;border-radius:6px;height:10px;overflow:hidden">
            <div style="background:{cor_saude};width:{saude}%;height:100%;
                        border-radius:6px;transition:width .5s"></div>
        </div>
        <div style="font-size:.75rem;color:#666;margin-top:5px">
            {total} alerta(s) · {len(criticos)} crítico(s) · {len(altos)} alto(s)
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── Contadores compactos ──────────────────────────────────────────────────
    c1, c2, c3, c4 = st.columns(4)
    for col, label, n, bg, cor in [
        (c1, "🔴 Críticos", len(criticos), "#fdecea", "#c62828"),
        (c2, "🟠 Altos",    len(altos),    "#fff3e0", "#e65100"),
        (c3, "🟡 Médios",   len(medios),   "#fffde7", "#f9a825"),
        (c4, "🔵 Baixos",   len(baixos),   "#e3f2fd", "#1565c0"),
    ]:
        with col:
            st.markdown(_badge_contador(label, n, bg, cor), unsafe_allow_html=True)

    st.write("")

    # ── Alertas urgentes em cards ─────────────────────────────────────────────
    urgentes = (criticos + altos)[:6]
    if urgentes:
        st.markdown("**⚠️ Requerem atenção imediata:**")
        cols = st.columns(min(3, len(urgentes)))
        for i, alerta in enumerate(urgentes):
            with cols[i % len(cols)]:
                _card_alerta(alerta)

    # ── Agrupamento por tipo (médios/baixos em expander) ─────────────────────
    nao_urgentes = medios + baixos
    if nao_urgentes:
        # Agrupa por tipo para não poluir a UI
        por_tipo: dict = {}
        for a in nao_urgentes:
            por_tipo.setdefault(a.tipo, []).append(a)

        with st.expander(f"📋 Ver {len(nao_urgentes)} alerta(s) médio(s)/baixo(s)", expanded=False):
            for tipo, lista in por_tipo.items():
                sev_emoji = "🟡" if lista[0].severidade == "MÉDIA" else "🔵"
                st.markdown(f"**{sev_emoji} {tipo}** ({len(lista)})")
                for a in lista[:5]:  # máx 5 por tipo para não sobrecarregar
                    st.markdown(
                        f"  • **{a.funcionario}** — {a.mensagem}",
                        unsafe_allow_html=False,
                    )
                if len(lista) > 5:
                    st.caption(f"  …e mais {len(lista)-5} ocorrência(s)")

    # ── Botão navegar para Alertas ────────────────────────────────────────────
    restantes = total - len(urgentes)
    label = f"🚨 Ver todos os {total} alertas"
    if restantes > 0:
        label += f" (+{restantes} outros)"
    if st.button(label, key="home_btn_ver_alertas"):
        st.session_state["_navegar_para_aba"] = "Alertas"
        st.rerun()


def _badge_contador(label: str, n: int, bg: str, cor: str) -> str:
    opacidade = "1" if n > 0 else "0.4"
    return f"""
    <div style="
        background:{bg};border-radius:10px;padding:12px 16px;
        border-left:4px solid {cor};margin-bottom:4px;opacity:{opacidade}
    ">
        <div style="font-size:.85rem;color:{cor};font-weight:600">{label}</div>
        <div style="font-size:2rem;font-weight:800;color:{cor};line-height:1.1">{n}</div>
    </div>
    """


def _card_alerta(alerta) -> None:
    cores = {
        "CRÍTICA": ("#fdecea", "#c62828", "🔴"),
        "ALTA":    ("#fff3e0", "#e65100", "🟠"),
        "MÉDIA":   ("#fffde7", "#f9a825", "🟡"),
        "BAIXA":   ("#e3f2fd", "#1565c0", "🔵"),
    }
    bg, borda, emoji = cores.get(alerta.severidade, ("#f5f5f5", "#9e9e9e", "⚪"))
    acao = alerta.acao_sugerida or ""
    st.markdown(f"""
    <div style="
        background:{bg};border:1px solid {borda};
        border-radius:8px;padding:11px 14px;margin-bottom:8px
    ">
        <div style="font-size:.75rem;color:{borda};font-weight:700;letter-spacing:.5px">
            {emoji} {alerta.severidade} · {alerta.tipo}
        </div>
        <div style="font-size:.9rem;font-weight:700;margin:4px 0 2px">{alerta.funcionario}</div>
        <div style="font-size:.82rem;color:var(--text-primary,#444)">{alerta.mensagem}</div>
        {"<div style='font-size:.78rem;color:" + borda + ";margin-top:5px'>💡 " + acao + "</div>" if acao else ""}
    </div>
    """, unsafe_allow_html=True)



def _grade_atalhos(abas_visiveis: set) -> None:
    """Renderiza a grade de atalhos com cards maiores e visuais aprimorados."""
    atalhos_visiveis = [
        (ico, nome, destino)
        for ico, nome, destino in _ATALHOS
        if destino in abas_visiveis
    ]

    if not atalhos_visiveis:
        return

    # CSS global dos cards — aplicado uma vez
    st.markdown("""
    <style>
    /* ── Botões de Acesso Rápido: usa variáveis do tema em vez de cores fixas ── */
    div[data-testid="stButton"] > button {
        height: 72px !important;
        font-size: 1.0rem !important;
        font-weight: 500 !important;
        border-radius: 10px !important;
        border: 1.5px solid var(--border, #d0dce8) !important;
        background: var(--card-bg, #f7fafd) !important;
        color: var(--text-primary, #1a3550) !important;
        transition: background 0.15s, border-color 0.15s, box-shadow 0.15s !important;
        white-space: normal !important;
        line-height: 1.3 !important;
        padding: 0.5rem 1rem !important;
    }
    div[data-testid="stButton"] > button:hover {
        background: var(--bg-secondary, #e6f0fa) !important;
        border-color: var(--accent, #2E75B6) !important;
        box-shadow: 0 2px 8px rgba(0,0,0,0.2) !important;
        color: var(--text-primary, #1F4E79) !important;
    }
    div[data-testid="stButton"] > button:active {
        background: var(--table-alt, #d0e4f5) !important;
    }
    div[data-testid="stButton"] > button p,
    div[data-testid="stButton"] > button span {
        color: var(--text-primary, #1a3550) !important;
    }
    </style>
    """, unsafe_allow_html=True)

    colunas = 3
    for row_start in range(0, len(atalhos_visiveis), colunas):
        row = atalhos_visiveis[row_start: row_start + colunas]
        cols = st.columns(colunas)
        for col, (ico, nome, destino) in zip(cols, row):
            with col:
                if st.button(
                    f"{ico}  {nome}",
                    key=f"home_atalho_{destino}", use_container_width=True,
                ):
                    st.session_state["_navegar_para_aba"] = destino
                    st.rerun()
        for col in cols[len(row):]:
            with col:
                st.empty()


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_home() -> None:
    """Aba inicial do Sistema Kitagawa."""
    from datetime import date as _date  # compat com resto da função

    # ── Toast de nova versão disponível ──────────────────────────────────────
    try:
        from utils.launcher import carregar_cfg as _cfg  # type: ignore
        _cfg_data = _cfg()
        _nova_v = _cfg_data.get("nova_versao_disponivel")
        if _nova_v:
            st.toast(
                f"🔔 **Nova versão disponível: v{_nova_v}**  "
                "— baixe o instalador mais recente para atualizar.",
                icon="🔔",
            )
    except Exception:
        pass

    # ── Importações de contexto ───────────────────────────────────────────────
    try:
        from utils.auth import usuario_logado, pode_acessar_aba
    except Exception:
        usuario_logado = lambda: "Usuário"
        pode_acessar_aba = lambda _: True

    usuario = usuario_logado()
    hoje    = _date.today()

    # ── Widgets customizáveis: preferências por sessão ───────────────────────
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
            st.caption("Escolha quais seções exibir:")
            for _wk, _wlabel in [
                ("alertas",               "🚨 Alertas"),
                ("aniversarios",          "🎂 Aniversários"),
                ("periodo_operacional",   "🏭 Período Operacional"),
                ("insights_sazonalidade", "📊 Insights Sazonalidade"),
                ("grade_atalhos",         "🔗 Grade de Atalhos"),
            ]:
                st.session_state["_home_widgets"][_wk] = st.checkbox(
                    _wlabel,
                    value=st.session_state["_home_widgets"].get(_wk, True),
                    key=f"_widget_{_wk}",
                )

    # ── Cabeçalho ─────────────────────────────────────────────────────────────
    try:
        from utils.ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
    saud = _saudacao()
    cabecalho_pagina(f"{saud}, {usuario.capitalize()}!", icone="🏠")
    # Data completamente em português — sem depender do locale do sistema
    _DIAS_PT   = ["Segunda-feira","Terça-feira","Quarta-feira","Quinta-feira",
                  "Sexta-feira","Sábado","Domingo"]
    _MESES_PT  = ["janeiro","fevereiro","março","abril","maio","junho",
                  "julho","agosto","setembro","outubro","novembro","dezembro"]
    _dia_sem   = _DIAS_PT[hoje.weekday()]
    _mes_nome  = _MESES_PT[hoje.month - 1]
    st.caption(f"📅 {_dia_sem}, {hoje.day:02d} de {_mes_nome} de {hoje.year} · Sistema Kitagawa")
    st.info(
        "**Acesso rápido:** use os botões abaixo para navegar. "
        "Alertas críticos e aniversariantes aparecem automaticamente. "
        "Para registrar ponto: **✏️ Registrar Ponto** · Para ver a equipe: **👥 Funcionários**."
    )

    # Mensagem aleatória de boas-vindas
    msg_bv = st.session_state.get("boas_vindas", "")
    if msg_bv:
        st.markdown(
            f"<div style='background:#EBF3FB;border-left:4px solid #2E75B6;"
            f"border-radius:6px;padding:10px 16px;margin:10px 0;font-size:.92rem;"
            f"color:#1F4E79;font-style:italic'>💬 {msg_bv}</div>",
            unsafe_allow_html=True,
        )

    # ── Clima — São Francisco de Sales, MG ───────────────────────────────────
    try:
        from abas.dashboard import _widget_clima
        _widget_clima()
    except Exception as _e_clima_home:
        logger.debug("home: widget clima — %s", _e_clima_home)

    st.divider()

    # ── Painel do Colaborador (autoatendimento — apenas operadores) ───────────
    try:
        from utils.auth import nivel_acesso as _nivel_fn, usuario_logado as _usr_fn
        _nivel_atual = _nivel_fn()
        _usr_atual   = _usr_fn()
        if _nivel_atual == "operador":
            st.markdown("#### 👤 Meu Painel")
            st.caption("Suas informações pessoais — ponto, banco de horas, férias e holerites.")

            # Tenta identificar o funcionário pelo nome de usuário
            with get_connection() as _conn_op:
                _df_eu = pd.read_sql(
                    "SELECT * FROM funcionarios WHERE UPPER(nome) LIKE ? LIMIT 1",
                    _conn_op,
                    params=[f"%{_usr_atual.upper()}%"],
                )
                # Busca registros de ponto do mês atual
                _hoje_op = date.today()
                _filtro_op = f"{_hoje_op.year}-{_hoje_op.month:02d}-%"
                _df_ponto_op = pd.read_sql(
                    "SELECT data, entrada, saida, normal, extra_50, extra_100, total_horas "
                    "FROM registros WHERE nome LIKE ? AND data LIKE ? ORDER BY data DESC",
                    _conn_op,
                    params=[f"%{_usr_atual}%", _filtro_op],
                ) if not _df_eu.empty else pd.DataFrame()
                # Banco de horas
                try:
                    from utils.db_helpers import obter_nome_coluna_funcionario
                    _col_bh  = obter_nome_coluna_funcionario("banco_horas")
                    _col_fer2 = obter_nome_coluna_funcionario("ferias")
                except Exception:
                    _col_bh = _col_fer2 = "nome_funcionario"
                _df_bh_op = pd.read_sql(
                    f"SELECT tipo, horas, observacao, data_lancamento "
                    f"FROM banco_horas WHERE {_col_bh} LIKE ? ORDER BY data_lancamento DESC LIMIT 10",
                    _conn_op,
                    params=[f"%{_usr_atual}%"],
                ) if not _df_eu.empty else pd.DataFrame()
                # Férias
                _df_fer_op = pd.read_sql(
                    f"SELECT data_inicio, data_fim, observacao FROM ferias "
                    f"WHERE {_col_fer2} LIKE ? ORDER BY data_inicio DESC LIMIT 5",
                    _conn_op,
                    params=[f"%{_usr_atual}%"],
                ) if not _df_eu.empty else pd.DataFrame()

            _tab_pt, _tab_bh, _tab_fer = st.tabs(
                ["📋 Meu Ponto", "⏱️ Banco de Horas", "🏖️ Minhas Férias"]
            )

            with _tab_pt:
                if _df_ponto_op.empty:
                    st.info("Nenhum registro de ponto encontrado para este mês.")
                else:
                    _tot_ext = _df_ponto_op["extra_50"].fillna(0).infer_objects(copy=False).sum() + _df_ponto_op["extra_100"].fillna(0).infer_objects(copy=False).sum()
                    _tot_h   = _df_ponto_op["total_horas"].fillna(0).infer_objects(copy=False).sum()
                    _m1, _m2, _m3 = st.columns(3)
                    _m1.metric("Dias registrados", len(_df_ponto_op))
                    _m2.metric("Total de horas", f"{_tot_h:.1f}h")
                    _m3.metric("Horas extras", f"{_tot_ext:.1f}h",
                               delta_color="inverse" if _tot_ext > 20 else "normal")
                    st.dataframe(
                        _df_ponto_op.rename(columns={
                            "data": "Data", "entrada": "Entrada", "saida": "Saída",
                            "normal": "H. Normais", "extra_50": "Extra 50%",
                            "extra_100": "Extra 100%", "total_horas": "Total",
                        }), use_container_width=True, hide_index=True,
                    )

            with _tab_bh:
                if _df_bh_op.empty:
                    st.info("Nenhuma movimentação no banco de horas.")
                else:
                    _saldo_bh = sum(
                        r["horas"] if r["tipo"] == "CREDITO" else -r["horas"]
                        for _, r in _df_bh_op.iterrows()
                    )
                    _cor_saldo = "#2e7d32" if _saldo_bh >= 0 else "#c62828"
                    st.markdown(
                        f"<div style='font-size:1.1rem;font-weight:700;color:{_cor_saldo};"
                        f"margin-bottom:8px;'>Saldo atual: {_saldo_bh:+.1f}h</div>",
                        unsafe_allow_html=True,
                    )
                    st.dataframe(
                        _df_bh_op.rename(columns={
                            "tipo": "Tipo", "horas": "Horas",
                            "observacao": "Observação", "data_lancamento": "Data",
                        }), use_container_width=True, hide_index=True,
                    )

            with _tab_fer:
                if _df_fer_op.empty:
                    st.info("Nenhuma férias registrada.")
                else:
                    for _, _fr in _df_fer_op.iterrows():
                        try:
                            _dias_f = (
                                pd.to_datetime(_fr["data_fim"]).date()
                                - pd.to_datetime(_fr["data_inicio"]).date()
                            ).days + 1
                        except Exception:
                            _dias_f = "?"
                        st.markdown(
                            f"🏖️ **{_fr['data_inicio']}** → **{_fr['data_fim']}** "
                            f"· {_dias_f} dias"
                            + (f" · *{_fr['observacao']}*" if _fr.get("observacao") else ""),
                        )
            st.divider()
    except Exception as _e_op:
        logger.debug("home: painel operador — %s", _e_op)

    # ── Linha: Período Operacional + Alertas ──────────────────────────────────
    _widgets = st.session_state.get("_home_widgets", {})
    _show_per  = _widgets.get("periodo_operacional", True)
    _show_ale  = _widgets.get("alertas", True)
    _show_aniv = _widgets.get("aniversarios", True)
    _show_ins  = _widgets.get("insights_sazonalidade", True)

    if _show_per or _show_ale or _show_aniv or _show_ins:
        col_per, col_alert = st.columns([1, 2])

        with col_per:
            if _show_per:
                st.markdown("#### 🏭 Período Operacional")
                _card_periodo()

        with col_alert:
            st.markdown("#### 🚨 Alertas do Sistema")
            with st.spinner("Verificando alertas..."):
                if _show_ins:
                    _insights_sazonalidade()
                if _show_aniv:
                    _painel_aniversarios()
                if _show_ale:
                    _resumo_alertas()

        st.divider()

    # ── Grade de atalhos ──────────────────────────────────────────────────────
    if _widgets.get("grade_atalhos", True):
        st.markdown("#### 🔗 Acesso Rápido")
        st.caption("Clique em qualquer módulo para navegar diretamente.")

        todas_abas = {destino for _, _, destino in _ATALHOS}
        abas_visiveis = {a for a in todas_abas if pode_acessar_aba(a)}

        _grade_atalhos(abas_visiveis)
