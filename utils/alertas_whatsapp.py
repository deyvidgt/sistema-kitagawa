# -*- coding: utf-8 -*-
"""
utils/alertas_whatsapp.py
==========================
Alertas automáticos de férias via WhatsApp — Sistema Kitagawa v2026.5

Envia notificações proativas ao gestor (e opcionalmente ao colaborador)
quando férias estão próximas do vencimento legal (11 meses sem tirar)
ou quando um período de férias agendado está prestes a começar ou terminar.

Gatilhos configuráveis:
  • Férias vencidas / próximas do vencimento (período aquisitivo)
  • Início de férias agendadas (X dias antes)
  • Fim de férias agendadas / retorno iminente

Integra com whatsapp.py de duas formas:
  • WhatsApp Web  — gera links wa.me para o gestor clicar
  • Meta API      — envia automaticamente se as credenciais estiverem configuradas

Uso:
    from utils.alertas_whatsapp import painel_alertas_ferias_whatsapp
    # chamada na aba Férias ou em qualquer ponto de acesso gestor
    painel_alertas_ferias_whatsapp()

    # Envio automático no app.py (silencioso, 1x por sessão):
    from utils.alertas_whatsapp import verificar_e_notificar_ferias
    verificar_e_notificar_ferias()
"""
from __future__ import annotations

from html import escape as _esc_html
import logging
import re
import urllib.parse
from datetime import date, timedelta
from typing import NamedTuple

import pandas as pd
import streamlit as st

from utils.db import get_connection, get_configuracao

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES — ajustáveis nas Configurações
# ─────────────────────────────────────────────────────────────────────────────

_CHAVE_NOTIF_ATIVA   = "alertas_wha_ferias_ativo"
_CHAVE_DIAS_INICIO   = "alertas_wha_dias_inicio"   # alertar N dias antes do início
_CHAVE_DIAS_FIM      = "alertas_wha_dias_fim"       # alertar N dias antes do fim
_CHAVE_TEL_GESTOR    = "alertas_wha_tel_gestor"     # telefone do gestor para receber alertas
_CHAVE_ULTIMA_EXEC   = "alertas_wha_ultima_exec"    # data da última execução automática

_DIAS_INICIO_PADRAO = 7
_DIAS_FIM_PADRAO    = 3

_MESES_PT = ["","Jan","Fev","Mar","Abr","Mai","Jun",
             "Jul","Ago","Set","Out","Nov","Dez"]


# ─────────────────────────────────────────────────────────────────────────────
# TIPOS
# ─────────────────────────────────────────────────────────────────────────────

class AlertaFerias(NamedTuple):
    tipo: str           # "vencimento" | "inicio" | "fim"
    urgencia: str       # "CRÍTICA" | "ALTA" | "AVISO"
    nome: str
    telefone: str       # do colaborador (pode ser vazio)
    mensagem_gestor: str
    mensagem_colaborador: str
    dias_faltam: int


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _digitos(tel: str) -> str:
    return re.sub(r"\D", "", tel or "")


def _link_wa(tel: str, texto: str) -> str:
    d = _digitos(tel)
    if d and not d.startswith("55"):
        d = "55" + d
    return f"https://wa.me/{d}?text={urllib.parse.quote(texto)}" if d else ""


def _fmt_data(d: date) -> str:
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def _cfg_get(chave: str, padrao: str = "") -> str:
    try:
        return get_configuracao(chave) or padrao
    except Exception:
        return padrao


def _cfg_set(chave: str, valor: str) -> None:
    try:
        from utils.db import set_configuracao
        set_configuracao(chave, valor)
    except Exception as e:
        logger.warning("alertas_whatsapp: falha ao salvar config %s — %s", chave, e)


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _buscar_alertas_vencimento() -> list[AlertaFerias]:
    """
    Detecta colaboradores com período aquisitivo vencido ou próximo do vencimento.
    Regra CLT: direito a férias após 12 meses de trabalho contínuo.
    Vencimento: 24 meses (dobra obrigatória).
    """
    alertas = []
    hoje = date.today()

    try:
        with get_connection() as conn:
            df_funcs = pd.read_sql(
                """SELECT f.nome,
                          COALESCE(f.telefone,'') AS telefone,
                          f.data_admissao
                   FROM funcionarios f
                   WHERE UPPER(TRIM(COALESCE(f.status,''))) NOT IN ('DEMITIDO','INATIVO')
                     AND f.data_admissao IS NOT NULL""",
                conn,
            )
            # Férias já tiradas
            df_ferias = pd.read_sql(
                "SELECT nome_funcionario, data_inicio, data_fim FROM ferias",
                conn,
            )
    except Exception as e:
        logger.warning("alertas_whatsapp._buscar_alertas_vencimento: %s", e)
        return []

    for _, func in df_funcs.iterrows():
        try:
            admissao = pd.to_datetime(func["data_admissao"]).date()
            nome     = func["nome"]
            tel      = func["telefone"] or ""

            # Meses desde a admissão
            diff = (hoje - admissao)
            meses_total = diff.days // 30

            if meses_total < 11:
                continue  # ainda não tem direito a férias

            # Verifica se já tirou férias no período mais recente
            ferias_func = df_ferias[df_ferias["nome_funcionario"] == nome]
            ultima_ferias = None
            if not ferias_func.empty:
                datas = pd.to_datetime(ferias_func["data_fim"], errors="coerce").dropna()
                if not datas.empty:
                    ultima_ferias = datas.max().date()

            # Referência: quantos meses desde as últimas férias (ou desde admissão)
            ref = ultima_ferias if ultima_ferias else admissao
            meses_sem_ferias = (hoje - ref).days // 30

            if meses_sem_ferias < 11:
                continue

            if meses_sem_ferias >= 23:
                urgencia = "CRÍTICA"
                txt_urg  = "🚨 VENCIDAS (risco de dobra)"
            elif meses_sem_ferias >= 18:
                urgencia = "ALTA"
                txt_urg  = "⚠️ Vencimento próximo"
            else:
                urgencia = "AVISO"
                txt_urg  = "📋 Período aquisitivo completado"

            msg_g = (
                f"{txt_urg}\n\n"
                f"Colaborador: *{nome}*\n"
                f"Tempo sem férias: *{meses_sem_ferias} meses*\n"
                f"Última referência: {_fmt_data(ref)}\n\n"
                f"{'🔴 Férias VENCIDAS — dobra obrigatória pode ser exigida! (CLT art. 137)' if meses_sem_ferias >= 24 else '⏰ Agende as férias em breve para evitar penalidades.'}"
            )
            msg_c = (
                f"Olá, {nome.split()[0]}! 🏖️\n"
                f"Você está há {meses_sem_ferias} meses sem tirar férias.\n"
                f"Entre em contato com o RH para agendar seu descanso merecido!"
            )

            alertas.append(AlertaFerias(
                tipo="vencimento",
                urgencia=urgencia,
                nome=nome,
                telefone=tel,
                mensagem_gestor=msg_g,
                mensagem_colaborador=msg_c,
                dias_faltam=meses_sem_ferias * 30,
            ))

        except Exception as e:
            logger.debug("alertas_whatsapp: erro em %s — %s", func.get("nome"), e)
            continue

    return alertas


def _buscar_alertas_agendadas(dias_inicio: int, dias_fim: int) -> list[AlertaFerias]:
    """
    Detecta férias agendadas com início ou fim próximos.
    """
    alertas = []
    hoje = date.today()

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT f.nome_funcionario AS nome,
                          f.data_inicio,
                          f.data_fim,
                          COALESCE(fu.telefone,'') AS telefone
                   FROM ferias f
                   LEFT JOIN funcionarios fu ON UPPER(fu.nome) = UPPER(f.nome_funcionario)
                   WHERE f.data_inicio >= ?
                      OR (f.data_fim BETWEEN ? AND ?)
                   ORDER BY f.data_inicio""",
                conn,
                params=[
                    str(hoje),
                    str(hoje),
                    str(hoje + timedelta(days=max(dias_inicio, dias_fim) + 2)),
                ],
            )
    except Exception as e:
        logger.warning("alertas_whatsapp._buscar_alertas_agendadas: %s", e)
        return []

    for _, row in df.iterrows():
        try:
            nome    = row["nome"]
            tel     = row["telefone"] or ""
            inicio  = pd.to_datetime(row["data_inicio"]).date()
            fim     = pd.to_datetime(row["data_fim"]).date()
            duracao = (fim - inicio).days + 1

            # Alerta de início próximo
            dias_para_inicio = (inicio - hoje).days
            if 0 < dias_para_inicio <= dias_inicio:
                msg_g = (
                    f"🏖️ Férias iniciando em breve\n\n"
                    f"Colaborador: *{nome}*\n"
                    f"Início: *{_fmt_data(inicio)}* (em {dias_para_inicio} dia(s))\n"
                    f"Fim: {_fmt_data(fim)} · {duracao} dias\n\n"
                    f"Lembre-se de organizar a cobertura das atividades!"
                )
                msg_c = (
                    f"Olá, {nome.split()[0]}! 🏖️\n"
                    f"Suas férias começam em {dias_para_inicio} dia(s), em {_fmt_data(inicio)}.\n"
                    f"Boas férias! Descanse bem. 🌴"
                )
                alertas.append(AlertaFerias(
                    tipo="inicio",
                    urgencia="AVISO",
                    nome=nome,
                    telefone=tel,
                    mensagem_gestor=msg_g,
                    mensagem_colaborador=msg_c,
                    dias_faltam=dias_para_inicio,
                ))

            # Alerta de fim próximo (retorno iminente)
            dias_para_fim = (fim - hoje).days
            if 0 <= dias_para_fim <= dias_fim:
                retorno = fim + timedelta(days=1)
                msg_g = (
                    f"🔔 Retorno de férias iminente\n\n"
                    f"Colaborador: *{nome}*\n"
                    f"Retorno: *{_fmt_data(retorno)}* (em {dias_para_fim + 1} dia(s))\n\n"
                    f"Prepare o posto de trabalho e atualize o colaborador sobre pendências."
                )
                msg_c = (
                    f"Olá, {nome.split()[0]}! 👋\n"
                    f"Seu retorno de férias está chegando: *{_fmt_data(retorno)}*.\n"
                    f"Esperamos que tenha descansado bem! Até breve. 😊"
                )
                alertas.append(AlertaFerias(
                    tipo="fim",
                    urgencia="AVISO",
                    nome=nome,
                    telefone=tel,
                    mensagem_gestor=msg_g,
                    mensagem_colaborador=msg_c,
                    dias_faltam=dias_para_fim,
                ))

        except Exception as e:
            logger.debug("alertas_whatsapp: erro em férias de %s — %s", row.get("nome"), e)
            continue

    return alertas


# ─────────────────────────────────────────────────────────────────────────────
# ENVIO VIA API (silencioso — para o app.py chamar 1x por sessão)
# ─────────────────────────────────────────────────────────────────────────────

def verificar_e_notificar_ferias() -> None:
    """
    Verificação automática silenciosa — deve ser chamada 1x por sessão no app.py.
    Só executa se 'alertas_wha_ferias_ativo' == '1' e ainda não rodou hoje.
    Tenta enviar via API; se não configurada, registra apenas no log.
    """
    _chave_sessao = "_alertas_wha_ferias_verificado"
    if st.session_state.get(_chave_sessao):
        return

    st.session_state[_chave_sessao] = True

    ativo = _cfg_get(_CHAVE_NOTIF_ATIVA, "0")
    if ativo != "1":
        return

    # Evita executar mais de 1x por dia
    ultima = _cfg_get(_CHAVE_ULTIMA_EXEC, "")
    hoje_str = date.today().isoformat()
    if ultima == hoje_str:
        return

    tel_gestor  = _cfg_get(_CHAVE_TEL_GESTOR, "")
    dias_inicio = int(_cfg_get(_CHAVE_DIAS_INICIO, str(_DIAS_INICIO_PADRAO)))
    dias_fim    = int(_cfg_get(_CHAVE_DIAS_FIM,    str(_DIAS_FIM_PADRAO)))

    alertas = (
        _buscar_alertas_vencimento()
        + _buscar_alertas_agendadas(dias_inicio, dias_fim)
    )

    criticos = [a for a in alertas if a.urgencia == "CRÍTICA"]

    if not alertas:
        _cfg_set(_CHAVE_ULTIMA_EXEC, hoje_str)
        return

    # Tenta envio via API
    enviados = 0
    try:
        from abas.whatsapp import _enviar_via_api, _ler_config
        api_ok = bool(_ler_config("phone_number_id") and _ler_config("access_token"))
    except Exception:
        api_ok = False

    if api_ok and tel_gestor:
        # Consolida em uma mensagem resumo para o gestor
        linhas = ["*🏖️ Resumo de Alertas de Férias — Kitagawa*\n"]
        for a in alertas:
            icone = {"CRÍTICA": "🔴", "ALTA": "🟠", "AVISO": "🟡"}.get(a.urgencia, "⚪")
            linhas.append(f"{icone} {a.nome} — {a.mensagem_gestor.splitlines()[0]}")
        linhas.append(f"\n_Total: {len(alertas)} alerta(s) · {len(criticos)} crítico(s)_")

        try:
            from abas.whatsapp import _enviar_via_api
            res = _enviar_via_api(tel_gestor, "\n".join(linhas))
            if res.get("ok"):
                enviados += 1
                logger.info("alertas_whatsapp: resumo enviado ao gestor (%s)", tel_gestor)
        except Exception as e:
            logger.warning("alertas_whatsapp: falha no envio ao gestor — %s", e)

    # Toast no Streamlit para alertas críticos (mesmo sem API)
    if criticos:
        try:
            for a in criticos[:3]:
                st.toast(
                    f"🔴 Férias vencidas: {a.nome} — {a.dias_faltam // 30} meses",
                    icon="🏖️",
                )
        except Exception:
            pass

    _cfg_set(_CHAVE_ULTIMA_EXEC, hoje_str)
    logger.info(
        "alertas_whatsapp: %d alerta(s), %d crítico(s), %d enviado(s) via API",
        len(alertas), len(criticos), enviados,
    )


# ─────────────────────────────────────────────────────────────────────────────
# PAINEL DE CONTROLE — renderizado na aba Férias
# ─────────────────────────────────────────────────────────────────────────────

def painel_alertas_ferias_whatsapp() -> None:
    """
    Painel completo de alertas de férias via WhatsApp.
    Exibe configurações, lista de alertas e botões de envio.
    Deve ser chamado dentro da aba Férias (via st.expander ou st.tabs).
    """
    st.subheader("💬 Alertas de Férias via WhatsApp")
    st.caption(
        "Detecta automaticamente férias vencidas, próximas de começar ou terminar "
        "e gera mensagens prontas para envio no WhatsApp."
    )

    # ── Configurações ─────────────────────────────────────────────────────────
    with st.expander("⚙️ Configurações de Alerta", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            ativo = st.toggle(
                "Alertas automáticos ativos",
                value=(_cfg_get(_CHAVE_NOTIF_ATIVA, "0") == "1"),
                key="wha_ativo",
                help="Quando ativo, envia um resumo diário ao gestor (via API Meta ou toast no sistema)",
            )
            tel_gestor = st.text_input(
                "📱 Telefone do gestor (recebe o resumo)",
                value=_cfg_get(_CHAVE_TEL_GESTOR, ""),
                placeholder="(34) 99999-9999",
                key="wha_tel_gestor",
            )
        with col2:
            dias_inicio = st.number_input(
                "Alertar N dias antes do início das férias",
                min_value=1, max_value=30,
                value=int(_cfg_get(_CHAVE_DIAS_INICIO, str(_DIAS_INICIO_PADRAO))),
                key="wha_dias_inicio",
            )
            dias_fim = st.number_input(
                "Alertar N dias antes do fim das férias",
                min_value=1, max_value=14,
                value=int(_cfg_get(_CHAVE_DIAS_FIM, str(_DIAS_FIM_PADRAO))),
                key="wha_dias_fim",
            )

        if st.button("💾 Salvar configurações", key="wha_salvar_cfg"):
            _cfg_set(_CHAVE_NOTIF_ATIVA,  "1" if ativo else "0")
            _cfg_set(_CHAVE_TEL_GESTOR,   tel_gestor.strip())
            _cfg_set(_CHAVE_DIAS_INICIO,  str(int(dias_inicio)))
            _cfg_set(_CHAVE_DIAS_FIM,     str(int(dias_fim)))
            st.success("✅ Configurações salvas.")

    # ── Busca alertas atuais ──────────────────────────────────────────────────
    dias_ini_val = int(_cfg_get(_CHAVE_DIAS_INICIO, str(_DIAS_INICIO_PADRAO)))
    dias_fim_val = int(_cfg_get(_CHAVE_DIAS_FIM,    str(_DIAS_FIM_PADRAO)))

    with st.spinner("Verificando alertas de férias..."):
        alertas_venc = _buscar_alertas_vencimento()
        alertas_ag   = _buscar_alertas_agendadas(dias_ini_val, dias_fim_val)
        todos = alertas_venc + alertas_ag

    if not todos:
        st.success("✅ Nenhum alerta de férias no momento.")
        return

    # ── KPIs ─────────────────────────────────────────────────────────────────
    criticos = [a for a in todos if a.urgencia == "CRÍTICA"]
    altos    = [a for a in todos if a.urgencia == "ALTA"]
    avisos   = [a for a in todos if a.urgencia == "AVISO"]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("🔴 Críticos (vencidas)", len(criticos))
    k2.metric("🟠 Alta prioridade",     len(altos))
    k3.metric("🟡 Avisos",              len(avisos))
    k4.metric("📊 Total",               len(todos))

    st.divider()

    # ── Botão de envio em massa para o gestor ─────────────────────────────────
    tel_ges = _cfg_get(_CHAVE_TEL_GESTOR, "")
    col_env, col_wha = st.columns([3, 1])

    with col_wha:
        if tel_ges:
            # Mensagem consolidada
            linhas = ["*🏖️ Relatório de Férias — Kitagawa*\n"]
            for a in todos:
                icone = {"CRÍTICA": "🔴", "ALTA": "🟠", "AVISO": "🟡"}.get(a.urgencia, "⚪")
                linhas.append(f"{icone} *{a.nome}*\n   {a.mensagem_gestor.splitlines()[0]}")
            linhas.append(
                f"\n_Gerado em {date.today().strftime('%d/%m/%Y')} · "
                f"{len(criticos)} crítico(s), {len(altos)} alto(s)_"
            )
            msg_total = "\n".join(linhas)
            link = _link_wa(tel_ges, msg_total)
            if link:
                st.link_button("📤 Enviar resumo ao gestor", link, width="stretch")

    with col_env:
        # Tentar envio automático via API
        try:
            from abas.whatsapp import _ler_config
            api_ok = bool(_ler_config("phone_number_id") and _ler_config("access_token"))
        except Exception:
            api_ok = False

        if api_ok:
            if st.button("🤖 Enviar via API Meta (automático)", key="wha_enviar_api"):
                with st.spinner("Enviando..."):
                    linhas = ["*🏖️ Relatório de Férias — Kitagawa*\n"]
                    for a in todos:
                        icone = {"CRÍTICA": "🔴", "ALTA": "🟠", "AVISO": "🟡"}.get(a.urgencia, "⚪")
                        linhas.append(f"{icone} {a.nome}: {a.mensagem_gestor.splitlines()[0]}")
                    from abas.whatsapp import _enviar_via_api
                    res = _enviar_via_api(tel_ges, "\n".join(linhas))
                    if res.get("ok"):
                        st.success("✅ Mensagem enviada via API!")
                    else:
                        st.error(f"❌ Falha: {res.get('detalhe')}")
        else:
            st.caption("💡 Configure a API Meta em **WhatsApp → Configurações** para envio automático.")

    st.divider()

    # ── Lista de alertas com botões individuais ───────────────────────────────
    _ICONES = {"CRÍTICA": "🔴", "ALTA": "🟠", "AVISO": "🟡"}
    _CORES  = {
        "CRÍTICA": ("#FDECEA", "#C62828"),
        "ALTA":    ("#FFF3E0", "#E65100"),
        "AVISO":   ("#E8F5E9", "#2E7D32"),
    }

    for i, alerta in enumerate(todos):
        bg, brd = _CORES.get(alerta.urgencia, ("#F5F5F5", "#9E9E9E"))
        icone   = _ICONES.get(alerta.urgencia, "⚪")

        with st.container():
            st.markdown(
                f"<div style='background:{bg};border-left:4px solid {brd};"
                f"border-radius:8px;padding:10px 14px;margin-bottom:8px'>"
                f"<b>{icone} {_esc_html(str(alerta.nome))}</b> — "
                f"{_esc_html(str(alerta.mensagem_gestor.splitlines()[0]))}"
                f"</div>",
                unsafe_allow_html=True,
            )

            col_mg, col_mc, col_det = st.columns([2, 2, 1])

            # Botão: mensagem para o gestor
            with col_mg:
                link_g = _link_wa(tel_ges, alerta.mensagem_gestor) if tel_ges else ""
                if link_g:
                    st.link_button(
                        f"📋 Avisar gestor",
                        link_g,
                        width="stretch",
                        key=f"wha_g_{i}",
                    )
                else:
                    st.caption("Configure o telefone do gestor acima.")

            # Botão: mensagem para o colaborador
            with col_mc:
                link_c = _link_wa(alerta.telefone, alerta.mensagem_colaborador)
                if link_c:
                    st.link_button(
                        f"💬 Avisar {alerta.nome.split()[0]}",
                        link_c,
                        width="stretch",
                        key=f"wha_c_{i}",
                    )
                else:
                    st.caption("Sem telefone cadastrado")

            # Detalhes completos
            with col_det:
                with st.expander("Ver msg", expanded=False):
                    st.text(alerta.mensagem_gestor)

        if i < len(todos) - 1:
            st.markdown(
                "<hr style='border:none;border-top:0.5px solid var(--secondary-background-color);"
                "margin:4px 0'>",
                unsafe_allow_html=True,
            )


# ─────────────────────────────────────────────────────────────────────────────
# ALERTA BANCO DE HORAS CRÍTICO
# ─────────────────────────────────────────────────────────────────────────────

def _gerar_link_wha(tel: str, msg: str) -> str:
    import urllib.parse
    num = re.sub(r"\D", "", tel)
    return f"https://wa.me/{num}?text={urllib.parse.quote(msg)}"


def verificar_banco_horas_critico(
    limite_horas: float = 40.0,
    tel_gestor: str = "",
) -> list[dict]:
    """Retorna funcionários com saldo de banco de horas acima do limite configurável."""
    try:
        with get_connection() as conn:
            # banco_horas guarda lançamentos (CREDITO/DEBITO), não saldo: soma como banco_horas.obter_saldos_todos
            cur = conn.execute(
                """SELECT nome, saldo, telefone FROM (
                       SELECT f.nome, f.telefone,
                              ROUND(COALESCE(SUM(CASE WHEN b.tipo='CREDITO' THEN b.horas ELSE 0 END), 0)
                                  - COALESCE(SUM(CASE WHEN b.tipo='DEBITO' THEN b.horas ELSE 0 END), 0), 2) AS saldo
                       FROM funcionarios f
                       JOIN banco_horas b ON b.nome_funcionario = f.nome
                       WHERE UPPER(TRIM(COALESCE(f.status, ''))) = 'ATIVO'
                       GROUP BY f.nome, f.telefone)
                   WHERE ABS(saldo) > ?
                   ORDER BY ABS(saldo) DESC""",
                (limite_horas,),
            )
            df = pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])
    except Exception as e:
        logger.error("verificar_banco_horas_critico: %s", e)
        return []

    resultado = []
    for _, r in df.iterrows():
        tel = r.get("telefone") or tel_gestor
        msg = (
            f"⏰ Banco de Horas Crítico — {r['nome']}\n"
            f"Saldo atual: *{r['saldo']:.1f}h* (limite: {limite_horas}h)\n"
            f"Por favor, tome as medidas necessárias. — Sistema Kitagawa"
        )
        resultado.append({
            "nome":    r["nome"],
            "saldo":   round(float(r["saldo"]), 1),
            "telefone": tel,
            "link_wha": _gerar_link_wha(tel, msg) if tel else "",
            "mensagem": msg,
        })
    return resultado


def secao_alertas_banco_horas() -> None:
    """Exibe painel de alertas de banco de horas crítico na aba WhatsApp."""
    st.markdown("---")
    st.markdown("### ⏰ Alertas de Banco de Horas Crítico")

    c1, c2 = st.columns([1, 2])
    with c1:
        limite = st.number_input(
            "Limite de horas (positivo ou negativo)",
            min_value=1.0, max_value=500.0, value=40.0, step=5.0,
            key="bh_alerta_limite",
        )
    with c2:
        tel_gestor = st.text_input(
            "Tel. gestor padrão (55XX...)",
            key="bh_alerta_tel",
            placeholder="5511999999999",
        )

    criticos = verificar_banco_horas_critico(float(limite), tel_gestor)

    if not criticos:
        st.success(f"✅ Nenhum funcionário com saldo de banco de horas acima de {limite:.0f}h.")
        return

    st.warning(f"⚠️ {len(criticos)} funcionário(s) com saldo crítico de banco de horas:")

    for c in criticos:
        cor = "🔴" if abs(c["saldo"]) > limite * 1.5 else "🟠"
        col1, col2, col3 = st.columns([3, 2, 2])
        col1.markdown(f"{cor} **{c['nome']}** — saldo: **{c['saldo']:.1f}h**")
        col2.markdown(c.get("telefone") or "Sem telefone")
        if c.get("link_wha"):
            col3.markdown(f"[📲 WhatsApp]({c['link_wha']})", unsafe_allow_html=True)
