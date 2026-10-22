# -*- coding: utf-8 -*-
"""
utils/convocacao_urgencia.py
=============================
Convocação de urgência em massa por WhatsApp — Sistema Kitagawa.

Permite enviar uma mensagem para todos os funcionários de uma equipe
(ou selecionados individualmente) com um clique via WhatsApp Web.

Estratégia: gera links wa.me individuais + lista de destinatários
(sem API paga — funciona com WhatsApp Web normal).

Uso:
    from utils.convocacao_urgencia import aba_convocacao_urgencia
"""
from __future__ import annotations

from html import escape as _esc_html
import logging
import urllib.parse
from datetime import datetime
from typing import Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA — criado no import para que _historico_convocacoes() nunca falhe
# ─────────────────────────────────────────────────────────────────────────────

def _criar_tabela_convocacoes() -> None:
    """Cria tabela de histórico de convocações. Idempotente."""
    try:
        with get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS convocacoes_urgencia (
                    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                    data_hora           TEXT,
                    equipe              TEXT,
                    mensagem            TEXT,
                    total_destinatarios INTEGER,
                    destinatarios       TEXT,
                    usuario             TEXT
                )
            """)
    except Exception as _e:
        logger.warning("convocacao_urgencia: falha ao criar tabela: %s", _e)


try:
    _criar_tabela_convocacoes()
except Exception as _e_init:
    logger.warning("convocacao_urgencia: init: %s", _e_init)

# Templates de mensagem pré-definidos
_TEMPLATES = {
    "📢 Convocação Geral": (
        "📢 *Aviso Urgente — {empresa}*\n\n"
        "Prezado(a) *{nome}*, você está sendo convocado(a).\n\n"
        "{mensagem}\n\n"
        "Por favor, confirme o recebimento respondendo esta mensagem.\n\n"
        "_Enviado em {data} | RH Kitagawa_"
    ),
    "⏰ Mudança de Horário": (
        "⏰ *Mudança de Horário — {empresa}*\n\n"
        "Olá *{nome}*!\n\n"
        "{mensagem}\n\n"
        "Qualquer dúvida, entre em contato com o RH.\n\n"
        "_RH Kitagawa — {data}_"
    ),
    "🚨 Emergência": (
        "🚨 *URGENTE — {empresa}*\n\n"
        "*{nome}*, sua presença é solicitada IMEDIATAMENTE.\n\n"
        "{mensagem}\n\n"
        "_Contato: RH — {data}_"
    ),
    "🌿 Início de Safra": (
        "🌿 *Início de Safra — {empresa}*\n\n"
        "Olá *{nome}*!\n\n"
        "Informamos o início das atividades de safra.\n\n"
        "{mensagem}\n\n"
        "_Bom trabalho a todos! — RH Kitagawa — {data}_"
    ),
    "🔧 Manutenção Preventiva": (
        "🔧 *Aviso de Manutenção — {empresa}*\n\n"
        "Olá *{nome}*,\n\n"
        "{mensagem}\n\n"
        "_RH Kitagawa — {data}_"
    ),
    "✏️ Mensagem Personalizada": "{mensagem}",
}


def _link_whatsapp(telefone: str, texto: str) -> str:
    """Gera link wa.me para abertura direta no WhatsApp."""
    # Limpa o número
    num = "".join(c for c in telefone if c.isdigit())
    if len(num) == 11:   # DDD + número brasileiro
        num = "55" + num
    elif len(num) == 10:
        num = "55" + num
    msg_enc = urllib.parse.quote(texto)
    return f"https://wa.me/{num}?text={msg_enc}"


def _registrar_convocacao(
    equipe: str,
    mensagem: str,
    destinatarios: list[str],
    usuario: str,
) -> None:
    """Registra a convocação no banco para histórico."""
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO convocacoes_urgencia
                   (data_hora, equipe, mensagem, total_destinatarios,
                    destinatarios, usuario)
                   VALUES (?,?,?,?,?,?)""",
                (
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    equipe or "Selecionados",
                    mensagem[:200],
                    len(destinatarios),
                    ", ".join(destinatarios[:20]),
                    usuario or "—",
                ),
            )
    except Exception as e:
        logger.warning("_registrar_convocacao: %s", e)


def _historico_convocacoes() -> pd.DataFrame:
    """Retorna histórico das últimas 20 convocações."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT data_hora, equipe, total_destinatarios,
                          SUBSTR(mensagem,1,60) AS mensagem_resumo, usuario
                   FROM convocacoes_urgencia
                   ORDER BY id DESC LIMIT 20""",
                conn,
            )
    except Exception:
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# ABA PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

def aba_convocacao_urgencia() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Convocação de Urgência",
        subtitulo=(
            "Envie uma mensagem instantânea para uma equipe inteira ou funcionários "
            "selecionados via WhatsApp Web — sem API paga, sem cadastro extra."
        ),
        icone="🚨",
    )

    tab_env, tab_hist = st.tabs(["📤 Enviar Convocação", "📋 Histórico"])

    with tab_env:
        # ── Carregar funcionários ─────────────────────────────────────────────
        try:
            with get_connection() as conn:
                df_f = pd.read_sql(
                    """SELECT nome, equipe, telefone, funcao
                       FROM funcionarios
                       WHERE status = 'Ativo' AND telefone IS NOT NULL
                       AND telefone != ''
                       ORDER BY equipe, nome""",
                    conn,
                )
        except Exception as e:
            st.error(f"Erro ao carregar funcionários: {e}")
            return

        if df_f.empty:
            st.warning("⚠️ Nenhum funcionário ativo com telefone cadastrado.")
            st.info("Cadastre o telefone dos funcionários na aba Funcionários.")
            return

        equipes = ["Todas"] + sorted(df_f["equipe"].dropna().unique().tolist())

        col1, col2 = st.columns([2, 2])
        with col1:
            equipe_sel = st.selectbox("🏭 Equipe", equipes, key="cv_equipe")
        with col2:
            template_sel = st.selectbox("📝 Modelo de mensagem",
                                        list(_TEMPLATES.keys()), key="cv_template")

        # Filtra por equipe
        df_sel = df_f if equipe_sel == "Todas" else df_f[df_f["equipe"] == equipe_sel]

        # Seleção individual
        todos_nomes = df_sel["nome"].tolist()
        selecionados = st.multiselect(
            f"👥 Funcionários ({len(todos_nomes)} com telefone):",
            todos_nomes,
            default=todos_nomes,
            key="cv_selecionados", placeholder="Escolha uma ou mais opções",
        )

        if not selecionados:
            st.warning("Selecione pelo menos um destinatário.")
            return

        df_dest = df_sel[df_sel["nome"].isin(selecionados)]
        st.caption(f"✅ {len(df_dest)} destinatário(s) selecionado(s)")

        st.divider()

        # ── Mensagem ──────────────────────────────────────────────────────────
        col_m1, col_m2 = st.columns([3, 1])
        with col_m1:
            corpo = st.text_area(
                "Mensagem principal",
                height=120,
                placeholder="Digite o motivo da convocação, horário, local, etc.",
                key="cv_msg",
            )
        with col_m2:
            empresa = st.text_input("Nome da empresa", value="Kitagawa", key="cv_empresa")
            incluir_nome = st.checkbox("Personalizar com nome", value=True, key="cv_nome")

        # Preview
        if corpo:
            template = _TEMPLATES.get(template_sel, "{mensagem}")
            _preview_nome = selecionados[0] if selecionados else "Funcionário"
            _preview = template.format(
                nome=_preview_nome if incluir_nome else "Funcionário",
                mensagem=corpo,
                empresa=empresa,
                data=datetime.now().strftime("%d/%m/%Y %H:%M"),
            )
            with st.expander("👁️ Preview da mensagem", expanded=True):
                st.text(_preview)

        st.divider()

        # ── Gerar links ───────────────────────────────────────────────────────
        _chave_links = "_cv_links_gerados"

        if st.button("📲 Gerar Links de WhatsApp", type="primary",
                     width="stretch", key="cv_gerar"):
            if not corpo.strip():
                st.warning("⚠️ Digite a mensagem antes de gerar os links.")
            else:
                links = []
                template = _TEMPLATES.get(template_sel, "{mensagem}")
                for _, row in df_dest.iterrows():
                    msg_final = template.format(
                        nome=row["nome"].split()[0] if incluir_nome else "Funcionário",
                        mensagem=corpo,
                        empresa=empresa,
                        data=datetime.now().strftime("%d/%m/%Y %H:%M"),
                    )
                    link = _link_whatsapp(str(row["telefone"]), msg_final)
                    links.append({
                        "nome": row["nome"],
                        "telefone": row["telefone"],
                        "link": link,
                    })
                st.session_state[_chave_links] = links

                # Registra no histórico
                try:
                    from utils.auth import usuario_logado
                    user = usuario_logado()
                except Exception:
                    user = ""
                _registrar_convocacao(equipe_sel, corpo, selecionados, user)

        if _chave_links in st.session_state:
            links = st.session_state[_chave_links]
            st.success(f"✅ {len(links)} link(s) gerado(s)!")
            st.markdown("**Clique em cada botão para abrir o WhatsApp do destinatário:**")

            # Mostra em grade de 3 colunas
            cols = st.columns(3)
            for i, item in enumerate(links):
                with cols[i % 3]:
                    st.markdown(
                        f"<a href='{item['link']}' target='_blank'>"
                        f"<button style='width:100%;padding:8px;background:#25D366;"
                        f"color:#fff;border:none;border-radius:6px;cursor:pointer;"
                        f"margin-bottom:6px;font-size:.85rem'>"
                        f"📱 {_esc_html(str(item['nome'].split()[0]))}</button></a>",
                        unsafe_allow_html=True,
                    )

            # Exportar lista para copiar
            _lista_txt = "\n".join(
                f"{item['nome']}: {item['link']}" for item in links
            )
            st.text_area(
                "📋 Todos os links (copie e cole onde preferir):",
                _lista_txt, height=150, key="cv_links_txt"
            )

    with tab_hist:
        st.markdown("### 📋 Últimas Convocações")
        df_hist = _historico_convocacoes()
        if df_hist.empty:
            st.info("Nenhuma convocação registrada ainda.")
        else:
            df_hist.columns = ["Data/Hora", "Equipe", "Destinatários",
                                "Mensagem (resumo)", "Usuário"]
            st.dataframe(df_hist, width="stretch", hide_index=True)
