# -*- coding: utf-8 -*-
"""
utils/dashboard_alertas_ui.py
Camada de apresentação Streamlit — Central de Alertas.
"""
from __future__ import annotations

import logging
from datetime import date

import pandas as pd
import streamlit as st

from utils.download_utils import download_button as _dl_button

try:
    from utils.dashboard_alertas import AlertaRH, GeradorAlertasRH
except ImportError:
    from dashboard_alertas import AlertaRH, GeradorAlertasRH

logger = logging.getLogger(__name__)


def _painel_saude_backup() -> None:
    """
    Painel compacto de saúde do backup — sempre exibido no topo dos alertas.

    Três estados visuais:
    • ✅ OK       — backup recente (< 24 h): barra verde com info discreta
    • ⚠️ AVISO    — 24 h < último backup ≤ 48 h: banner laranja com botão de backup manual
    • 🔴 CRÍTICO  — sem backup ou último > 48 h: banner vermelho com botão de backup manual
    """
    try:
        from utils.backup import status_backup, BackupManager
    except ImportError:
        st.info("Módulo de backup não disponível.")
        return

    st_bkp = status_backup(limite_horas=48.0)
    nivel  = st_bkp["nivel"]

    col_info, col_btn = st.columns([4, 1])

    with col_info:
        if nivel == "OK":
            st.success(
                f"💾 **Backup OK** — {st_bkp['data_str']} "
                f"({st_bkp['horas']:.1f} h atrás) · {st_bkp['arquivo']}",
                icon="✅",
            )
        elif nivel == "AVISO":
            st.warning(
                f"⚠️ **Backup desatualizado** — último há **{st_bkp['horas']:.0f} h** "
                f"({st_bkp['data_str']}). Considere criar um backup agora.",
                icon="⚠️",
            )
        else:  # CRÍTICO
            if st_bkp["horas"] == float("inf"):
                st.error(
                    "🔴 **Nenhum backup encontrado.** "
                    "Crie um backup imediatamente para proteger os dados do sistema.",
                    icon="🔴",
                )
            else:
                st.error(
                    f"🔴 **Backup crítico** — último há **{st_bkp['horas']:.0f} h** "
                    f"({st_bkp['data_str']}). O sistema está sem proteção adequada.",
                    icon="🔴",
                )

    with col_btn:
        # Só mostra o botão de ação quando há algo a fazer
        if nivel != "OK":
            st.markdown("<div style='height: 4px'></div>", unsafe_allow_html=True)
            if st.button(
                "💾 Backup agora",
                key="alerta_backup_btn",
                type="primary" if nivel == "CRITICO" else "secondary",
                use_container_width=True,
                help="Cria um backup manual imediatamente",
            ):
                with st.spinner("Criando backup..."):
                    try:
                        mgr  = BackupManager()
                        path = mgr.realizar_backup()
                    except Exception as _e:
                        path = None
                        logger.error("backup manual via dashboard: %s", _e)

                if path:
                    st.success(f"✅ Backup criado: `{path.name}`")
                    st.rerun()
                else:
                    st.error("Falha ao criar backup. Verifique os logs.")


def mostrar_dashboard_alertas():
    """
    Função principal para exibir dashboard de alertas no Streamlit.
    Inclui painel fixo de saúde do backup no topo, independente dos demais alertas.
    """
    st.subheader("🚨 Central de Alertas e Notificações")
    st.caption("Situações que requerem atenção imediata")

    # ── Painel de saúde do backup (sempre visível) ────────────────────────────
    _painel_saude_backup()

    st.divider()
    
    # Gerar alertas — fonte única cacheada da home (gerar_todos_alertas direto
    # custava ~17 conexões ao banco a cada clique nesta aba). Só gera aqui no
    # cold start, antes do primeiro warm em background terminar.
    try:
        from abas.home_v2 import _alertas_estado
        pronto, alertas = _alertas_estado()
    except Exception:
        pronto, alertas = False, []
    if not pronto:
        with st.spinner("Analisando sistema..."):
            alertas = GeradorAlertasRH().gerar_todos_alertas()
    
    if not alertas:
        st.success("✅ Nenhum alerta no momento. Sistema operando normalmente!")
        return
    
    # Estatísticas rápidas
    col1, col2, col3, col4 = st.columns(4)
    
    criticos = len([a for a in alertas if a.severidade == 'CRÍTICA'])
    altos = len([a for a in alertas if a.severidade == 'ALTA'])
    medios = len([a for a in alertas if a.severidade == 'MÉDIA'])
    baixos = len([a for a in alertas if a.severidade == 'BAIXA'])
    
    col1.metric("🔴 Críticos", criticos, delta="Ação urgente" if criticos > 0 else None, delta_color="inverse")
    col2.metric("🟠 Altos", altos)
    col3.metric("🟡 Médios", medios)
    col4.metric("🔵 Baixos", baixos)
    
    st.divider()
    
    # Filtros
    col_filtro1, col_filtro2 = st.columns(2)
    
    with col_filtro1:
        severidades_unicas = list(set([a.severidade for a in alertas]))
        filtro_severidade = st.multiselect(
            "Filtrar por Severidade",
            severidades_unicas,
            default=severidades_unicas
        )
    
    with col_filtro2:
        tipos_unicos = list(set([a.tipo for a in alertas]))
        filtro_tipo = st.multiselect(
            "Filtrar por Tipo",
            tipos_unicos,
            default=tipos_unicos
        )
    
    # Aplicar filtros
    alertas_filtrados = [
        a for a in alertas 
        if a.severidade in filtro_severidade and a.tipo in filtro_tipo
    ]
    
    # Exibir alertas em grade lado a lado (3 colunas)
    if not alertas_filtrados:
        st.info("Nenhum alerta corresponde aos filtros selecionados.")
        return

    NUM_COLUNAS = 3
    for i in range(0, len(alertas_filtrados), NUM_COLUNAS):
        grupo = alertas_filtrados[i:i + NUM_COLUNAS]
        cols = st.columns(NUM_COLUNAS)

        for col, alerta in zip(cols, grupo):
            # Definir cor do card conforme severidade
            if alerta.severidade == 'CRÍTICA':
                cor_borda = '#D32F2F'
                bg_topo = '#FFEBEE'
                icone = '🔴'
            elif alerta.severidade == 'ALTA':
                cor_borda = '#FF9800'
                bg_topo = '#FFF3E0'
                icone = '🟠'
            elif alerta.severidade == 'MÉDIA':
                cor_borda = '#FFC107'
                bg_topo = '#FFFDE7'
                icone = '🟡'
            else:
                cor_borda = '#2196F3'
                bg_topo = '#E3F2FD'
                icone = '🔵'

            acao_html = (
                f'<div style="margin-top:8px; color:#1976D2; font-size:0.82em;">💡 <i>{alerta.acao_sugerida}</i></div>'
                if alerta.acao_sugerida else ''
            )

            with col:
                st.markdown(f"""
                    <div style="
                        border: 1px solid {cor_borda};
                        border-top: 4px solid {cor_borda};
                        border-radius: 8px;
                        overflow: hidden;
                        margin-bottom: 14px;
                        box-shadow: 0 1px 4px rgba(0,0,0,0.08);">
                        <div style="background:{bg_topo}; padding:8px 12px; font-size:0.8em; color:#555;">
                            {icone} <b>{alerta.severidade}</b> &nbsp;·&nbsp; {alerta.tipo.replace('_', ' ')}
                        </div>
                        <div style="padding:12px 14px; background:#fff;">
                            <div style="font-size:1.0em; font-weight:600; margin-bottom:6px; color:#222;">
                                {alerta.funcionario}
                            </div>
                            <div style="font-size:0.9em; color:#444; line-height:1.4;">
                                {alerta.mensagem}
                            </div>
                            {acao_html}
                        </div>
                    </div>
                """, unsafe_allow_html=True)
    
    # Exportar alertas
    st.divider()
    
    _chave_alertas_csv = "._alertas_csv_export"
    if st.button("📥 Exportar Alertas (CSV)"):
        df_alertas = pd.DataFrame([a.to_dict() for a in alertas_filtrados])
        st.session_state[_chave_alertas_csv] = df_alertas.to_csv(index=False, encoding='utf-8-sig')
    if _chave_alertas_csv in st.session_state:
        _dl_button(
            "⬇️ Baixar CSV",
            data=st.session_state[_chave_alertas_csv],
            file_name=f"alertas_rh_{date.today().strftime('%Y%m%d')}.csv",
            mime="text/csv",
            key="dl_alertas_csv",
        )




# ─────────────────────────────────────────────────────────────────────────────
# ABA DEDICADA — chamada pelo app.py
# ─────────────────────────────────────────────────────────────────────────────

def aba_alertas() -> None:
    """
    Aba dedicada de Alertas e Notificações — chamada pelo app.py.
    Substitui o expander dentro do Dashboard, dando espaço completo para
    filtros, cards e exportação CSV.
    """
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Central de Alertas e Notificações",
        subtitulo=(
            "Situações que requerem atenção imediata — "
            "férias pendentes, contratos vencendo, horas extras excessivas e mais."
        ),
        icone="🚨",
    )
    mostrar_dashboard_alertas()
