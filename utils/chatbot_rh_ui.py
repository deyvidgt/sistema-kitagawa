# -*- coding: utf-8 -*-
"""
utils/chatbot_rh_ui.py
=======================
Camada Streamlit do chatbot RH — extraída de chatbot_rh.py (facade pattern).
Contém: _painel_cid_analise(), aba_chatbot_rh()
"""
from __future__ import annotations
import streamlit as st
import pandas as pd
from datetime import date

try:
    from utils.db import get_connection
    from utils.chatbot_rh import (
        _cid_agregado, _resposta_regra,
        _saldo_banco_horas, _ferias_info, _ponto_mes,
        _montar_contexto, _detectar_intencao,
        _chamar_api_tools, _chamar_api, _chamar_groq_rh, ATALHO_POR_INTENCAO, _alvo_da_pergunta,
    )
except ImportError:
    from db import get_connection
    from chatbot_rh import (
        _cid_agregado, _resposta_regra,
        _saldo_banco_horas, _ferias_info, _ponto_mes,
        _montar_contexto, _detectar_intencao,
        _chamar_api_tools, _chamar_api, _chamar_groq_rh, ATALHO_POR_INTENCAO, _alvo_da_pergunta,
    )



try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

def _responder(pergunta: str, nome_func: str, nivel: str, historico: list[dict]) -> tuple[str, str]:
    """(resposta, backend). Groq (principal) → Claude com ferramentas → Claude com contexto → regras."""
    resposta = _chamar_groq_rh(pergunta, nome_func, nivel, historico)
    if resposta:
        return resposta, "groq"
    resposta = _chamar_api_tools(pergunta, nome_func, nivel, historico)
    if resposta:
        return resposta, "claude"
    _eq_cid = st.session_state.get("cid_eq_sel")
    _per_cid = st.session_state.get("cid_per_sel", "Últimos 12 meses")
    _meses_cid = {"Últimos 3 meses": 3, "Últimos 6 meses": 6, "Últimos 12 meses": 12}.get(_per_cid, 12)
    alvo, meses, empatados = _alvo_da_pergunta(pergunta, nome_func, nivel)
    contexto = _montar_contexto(alvo, nivel,
                                equipe_cid=None if _eq_cid in (None, "Todas") else _eq_cid,
                                meses_cid=_meses_cid, meses_ponto=meses, empatados=empatados)
    resposta = _chamar_api(pergunta, contexto, historico)
    if resposta:
        return resposta, "claude"
    return _resposta_regra(_detectar_intencao(pergunta), alvo, nivel), "regras"



def _painel_cid_analise() -> None:
    """
    Painel expandível de análise de CID por setor e período.
    Visível apenas para gestor/admin. Dados sempre agregados — sem PII.
    """
    with st.expander("📊 Análise de CID por setor e período", expanded=False):
        st.caption(
            "Padrões de afastamento por doença — dados agregados, sem identificação individual."
        )

        col_e, col_p, col_btn = st.columns([2, 2, 1])
        with col_e:
            # Lista de equipes disponíveis
            try:
                with get_connection() as conn:
                    eqs = ["Todas"] + [
                        r[0] for r in conn.execute(
                            "SELECT DISTINCT TRIM(equipe) FROM funcionarios "
                            "WHERE equipe IS NOT NULL AND TRIM(equipe) != '' ORDER BY equipe"
                        ).fetchall()
                    ]
            except Exception:
                eqs = ["Todas"]
            eq_sel = st.selectbox("Equipe", eqs, key="cid_eq_sel")

        with col_p:
            periodo_sel = st.selectbox(
                "Período", ["Últimos 3 meses", "Últimos 6 meses", "Últimos 12 meses"],
                index=2, key="cid_per_sel",
            )

        with col_btn:
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            analisar = st.button("🔍 Analisar", key="cid_analisar_btn", width="stretch")

        meses_map = {"Últimos 3 meses": 3, "Últimos 6 meses": 6, "Últimos 12 meses": 12}
        meses = meses_map[periodo_sel]
        equipe = None if eq_sel == "Todas" else eq_sel

        chave_cache = f"cid_{equipe}_{meses}"
        if analisar or chave_cache not in st.session_state:
            with st.spinner("Calculando padrões de CID..."):
                st.session_state[chave_cache] = _cid_agregado(equipe=equipe, meses=meses)

        dados = st.session_state.get(chave_cache)
        if not dados or dados["total_atestados"] == 0:
            st.info("Nenhum atestado registrado no período selecionado.")
            return

        # ── KPIs ──────────────────────────────────────────────────────────────
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("📄 Atestados",         dados["total_atestados"])
        k2.metric("📅 Dias afastamento",   dados["total_dias"])
        k3.metric("👥 Func. afetados",     dados["funcionarios_afetados"])
        cid_top = dados["top_cids"][0]["cid"] if dados["top_cids"] else "—"
        k4.metric("🏆 CID mais frequente", cid_top)

        st.divider()

        tab_cids, tab_equipes, tab_tend = st.tabs([
            "🏆 Ranking de CIDs", "📍 Por equipe", "📈 Tendência mensal"
        ])

        # ── Tab 1: Ranking de CIDs ─────────────────────────────────────────────
        with tab_cids:
            if dados["top_cids"]:
                df_cid = pd.DataFrame(dados["top_cids"])
                df_cid_exib = df_cid.copy()
                df_cid_exib["pct"] = df_cid_exib["pct"].apply(lambda v: f"{v:.1f}%")
                df_cid_exib.columns = [
                    "CID", "Descrição", "Ocorrências", "Dias totais", "% do total"
                ]
                st.dataframe(df_cid_exib, width="stretch", hide_index=True)

                # Barra horizontal simples via markdown
                st.caption("Distribuição relativa:")
                max_oc = df_cid["ocorrencias"].max() or 1
                for _, row in df_cid.head(8).iterrows():
                    pct_barra = int(row["ocorrencias"] / max_oc * 100)
                    desc = f" — {row['descricao']}" if row["descricao"] else ""
                    st.markdown(
                        f"**{row['cid']}**{desc}: {row['ocorrencias']}x  "
                        f"`{'█' * (pct_barra // 10)}{'░' * (10 - pct_barra // 10)}` "
                        f"{row['pct']}%"
                    )
            else:
                st.info("Nenhum CID registrado no período.")

        # ── Tab 2: Por equipe ──────────────────────────────────────────────────
        with tab_equipes:
            if dados["por_equipe"]:
                df_eq = pd.DataFrame(dados["por_equipe"])
                df_eq["media_dias"] = (df_eq["dias"] / df_eq["atestados"]).round(1)
                df_eq_exib = df_eq.rename(columns={
                    "equipe": "Equipe",
                    "atestados": "Atestados",
                    "dias": "Dias totais",
                    "func_afetados": "Func. afetados",
                    "media_dias": "Média dias/atestado",
                })
                st.dataframe(df_eq_exib, width="stretch", hide_index=True)
            else:
                st.info("Sem dados de equipe para o período.")

        # ── Tab 3: Tendência mensal ────────────────────────────────────────────
        with tab_tend:
            if dados["por_mes"]:
                df_mes = pd.DataFrame(dados["por_mes"])
                df_mes = df_mes.sort_values("mes")

                try:
                    import plotly.graph_objects as go
                    fig = go.Figure()
                    fig.add_trace(go.Bar(
                        x=df_mes["mes"], y=df_mes["atestados"],
                        name="Atestados", marker_color="#2E5FA3", opacity=0.8,
                    ))
                    fig.add_trace(go.Scatter(
                        x=df_mes["mes"], y=df_mes["dias"],
                        name="Dias afastamento", mode="lines+markers",
                        line=dict(color="#C0392B", width=2),
                        yaxis="y2",
                    ))
                    fig.update_layout(
                        height=280,
                        margin=dict(l=4, r=4, t=20, b=4),
                        plot_bgcolor="white",
                        paper_bgcolor="rgba(0,0,0,0)",
                        yaxis=dict(title="Atestados"),
                        yaxis2=dict(title="Dias", overlaying="y", side="right"),
                        legend=dict(orientation="h", y=1.02),
                        barmode="overlay",
                    )
                    st.plotly_chart(fig, width="stretch")
                except ImportError:
                    df_mes_exib = df_mes.rename(columns={
                        "mes": "Mês", "atestados": "Atestados", "dias": "Dias"
                    })
                    st.dataframe(df_mes_exib, width="stretch", hide_index=True)
            else:
                st.info("Sem dados de tendência para o período.")

        # Botão de inserir contexto no chat
        if st.button(
            "💬 Perguntar ao assistente sobre esses dados",
            key="cid_para_chat", width="stretch",
        ):
            cid_top_nome = dados["top_cids"][0]["cid"] if dados["top_cids"] else "CID"
            pergunta_auto = (
                f"Quais são os padrões de CID dos atestados "
                + (f"da equipe {eq_sel} " if equipe else "")
                + f"nos últimos {meses} meses? O CID mais frequente é {cid_top_nome}."
            )
            if "chatbot_msgs" not in st.session_state:
                st.session_state.chatbot_msgs = []
            st.session_state.chatbot_msgs.append({"role": "user", "content": pergunta_auto})
            resposta = _resposta_regra("cid_analise", "", "gestor")
            st.session_state.chatbot_msgs.append({"role": "assistant", "content": resposta})
            st.rerun()


def aba_chatbot_rh() -> None:
    """
    Aba de chatbot de autoatendimento RH.
    Registrar em app.py:
        _ROTAS["Chatbot RH"] = aba_chatbot_rh
    E em menu_config.py:
        ("Chatbot RH", "chat-dots"),
    """
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    from utils.auth import usuario_logado, nivel_acesso

    cabecalho_pagina(
        "Assistente de RH",
        subtitulo=(
            "Consulte banco de horas, férias, pedidos, exames e alertas — "
            "sem precisar chamar o RH."
        ),
        icone="🤖",
    )

    nivel = nivel_acesso()
    usuario = usuario_logado()

    # ── Seleção de funcionário ────────────────────────────────────────────────
    # Gestor/admin pode consultar qualquer funcionário; colaborador só a si mesmo
    if nivel in ("gestor", "admin"):
        try:
            with get_connection() as conn:
                nomes = [
                    r[0] for r in conn.execute(
                        "SELECT nome FROM funcionarios WHERE UPPER(TRIM(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO') ORDER BY nome"
                    ).fetchall()
                ]
        except Exception:
            nomes = [usuario]

        nome_func = st.selectbox(
            "Consultar funcionário", nomes,
            index=nomes.index(usuario) if usuario in nomes else 0,
            key="chatbot_func_sel",
        )
    else:
        # Tenta mapear usuário logado para nome no banco
        nome_func = usuario
        try:
            with get_connection() as conn:
                row = conn.execute(
                    "SELECT nome FROM funcionarios WHERE nome LIKE ? LIMIT 1",
                    (f"%{usuario}%",),
                ).fetchone()
            if row:
                nome_func = row[0]
        except Exception:
            pass
        st.info(f"Consultando dados de: **{nome_func}**")

    # ── KPIs rápidos no topo ──────────────────────────────────────────────────
    saldo_bh = _saldo_banco_horas(nome_func)
    ferias_info = _ferias_info(nome_func)
    df_ponto = _ponto_mes(nome_func)

    k1, k2, k3 = st.columns(3)
    sinal_bh = "+" if saldo_bh >= 0 else ""
    k1.metric("⏱️ Banco de horas", f"{sinal_bh}{num_br(saldo_bh, '.1f')}h")
    k2.metric(
        "🏖️ Próximas férias",
        ferias_info["proximas"][0]["inicio"] if ferias_info["proximas"] else "Não agendadas",
    )
    k3.metric("📋 Dias no ponto (mês)", len(df_ponto))

    divisor_secao()

    # ── Painel de análise de CID (apenas gestor/admin) ────────────────────────
    if nivel in ("gestor", "admin"):
        _painel_cid_analise()
        st.divider()

    # ── Chat ──────────────────────────────────────────────────────────────────
    if "chatbot_msgs" not in st.session_state:
        st.session_state.chatbot_msgs = []

    # ✅ FIX: gestor pode trocar de funcionário via selectbox — sem este guard
    # o histórico da conversa anterior (funcionário A) continuava visível ao
    # selecionar o funcionário B, exibindo dados errados no contexto do chat.
    _func_anterior = st.session_state.get("chatbot_func_atual")
    if _func_anterior != nome_func:
        st.session_state.chatbot_msgs = []
        st.session_state.chatbot_func_atual = nome_func

    # Mensagem de boas-vindas apenas na primeira vez (ou após troca)
    if not st.session_state.chatbot_msgs:
        bv = (
            f"Olá! Sou o assistente de RH do Kitagawa. "
            f"Posso te ajudar com banco de horas, férias, escala, ponto, pedidos ao RH, "
            f"exames, cursos NR e alertas de **{nome_func}**. O que deseja saber?"
        )
        st.session_state.chatbot_msgs.append({"role": "assistant", "content": bv})

    try:
        from utils.auth_core import pode_acessar_aba
    except ImportError:
        from auth_core import pode_acessar_aba

    # Exibe histórico — cada resposta pode trazer um atalho para a tela do assunto
    for i, msg in enumerate(st.session_state.chatbot_msgs):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("backend") == "groq":
                st.caption("🚀 Respondido via Groq (llama-3.3-70b)")
            aba = msg.get("atalho")
            if aba and pode_acessar_aba(aba):
                if st.button(f"Abrir {aba} →", key=f"chat_atalho_{i}"):
                    st.session_state["_navegar_para_aba"] = aba
                    st.rerun()

    # Input do usuário (ou um dos exemplos clicados — passam pelo mesmo caminho)
    pergunta = (st.chat_input("Pergunte sobre banco de horas, férias, pedidos, exames, alertas…")
                or st.session_state.pop("_chat_pendente", None))
    if pergunta:
        historico = [{"role": m["role"], "content": m["content"]}
                     for m in st.session_state.chatbot_msgs[1:]]  # sem a boas-vindas
        st.session_state.chatbot_msgs.append({"role": "user", "content": pergunta})
        with st.chat_message("user"):
            st.markdown(pergunta)
        with st.chat_message("assistant"):
            with st.spinner("Consultando…"):
                resposta, backend = _responder(pergunta, nome_func, nivel, historico)
        st.session_state.chatbot_msgs.append({
            "role": "assistant", "content": resposta, "backend": backend,
            "atalho": ATALHO_POR_INTENCAO.get(_detectar_intencao(pergunta)),
        })
        st.rerun()

    # Botão para limpar histórico
    if st.session_state.chatbot_msgs:
        if st.button("🗑️ Limpar conversa", key="chatbot_clear"):
            st.session_state.chatbot_msgs = []
            st.rerun()

    # Sugestões de perguntas
    with st.expander("💡 Exemplos de perguntas"):
        sugestoes_base = [
            "Qual meu saldo de banco de horas?",
            "Tenho férias agendadas?",
            "Como está minha escala esta semana?",
            "Quantas horas registrei esse mês?",
            "Como estão meus pedidos ao RH?",
            "Tenho exame ou curso NR vencendo?",
        ]
        sugestoes_gestor = [
            "Quais os problemas mais urgentes hoje?",
            "Quem está com férias vencidas?",
            "Quantas aprovações estão pendentes?",
            "Quais CIDs são mais frequentes nos atestados?",
            "Qual equipe tem mais dias de afastamento?",
        ]
        sugestoes = sugestoes_base + (sugestoes_gestor if nivel in ("gestor", "admin") else [])
        for s in sugestoes:
            if st.button(s, key=f"sug_{s[:20]}", width="stretch"):
                st.session_state["_chat_pendente"] = s  # responde pela IA, como o chat
                st.rerun()
