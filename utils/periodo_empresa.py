# -*- coding: utf-8 -*-
"""
utils/periodo_empresa.py — Períodos Operacionais da Empresa
============================================================
Controla o período operacional atual da Kitagawa:
  • Safra       — período de colheita / produção intensa
  • Entressafra — período de intervalo entre safras
  • Manutenção  — período de manutenção de equipamentos e infraestrutura

O período ativo fica gravado no banco e é exibido em destaque no menu.
O histórico de todos os períodos é mantido para auditoria.

Uso em app.py:
    from utils.periodo_empresa import aba_safra, aba_entressafra, aba_manutencao
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection
from utils.audit import audit

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────────────────────────────────────

PERIODOS = {
    "Safra": {
        "icone":     "🌾",
        "cor":       "#2e7d32",
        "cor_bg":    "#e8f5e9",
        "cor_borda": "#66bb6a",
        "descricao": "Período de colheita e produção intensa.",
        "dica":      "Durante a safra, a equipe opera em ritmo máximo. "
                     "Horas extras e escalas 6x1 são comuns.",
    },
    "Entressafra": {
        "icone":     "🌿",
        "cor":       "#1565c0",
        "cor_bg":    "#e3f2fd",
        "cor_borda": "#64b5f6",
        "descricao": "Intervalo entre safras — ritmo reduzido.",
        "dica":      "Bom momento para agendar férias e compensar banco de horas.",
    },
    "Manutenção": {
        "icone":     "🔧",
        "cor":       "#e65100",
        "cor_bg":    "#fff3e0",
        "cor_borda": "#ffa726",
        "descricao": "Período de manutenção de equipamentos e infraestrutura.",
        "dica":      "Equipes de manutenção em foco. Escala diferenciada pode ser necessária.",
    },
}

# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

# 1× por processo (era 1 ida ao banco em todo clique da Início/Dashboard).
# Guarda a get_connection usada para que testes que trocam o banco recriem.
_tabela_criada_em = None


def _criar_tabela() -> None:
    """Cria tabela de períodos operacionais. Idempotente."""
    global _tabela_criada_em
    if _tabela_criada_em is get_connection:
        return
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS periodos_empresa (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                periodo     TEXT    NOT NULL CHECK(periodo IN ('Safra','Entressafra','Manutenção')),
                data_inicio TEXT    NOT NULL,
                data_fim    TEXT,
                observacao  TEXT    DEFAULT '',
                ativado_por TEXT    DEFAULT '',
                created_at  TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_periodos_data
            ON periodos_empresa (data_inicio DESC)
        """)
    _tabela_criada_em = get_connection


# ─────────────────────────────────────────────────────────────────────────────
# LÓGICA DE NEGÓCIO
# ─────────────────────────────────────────────────────────────────────────────

def get_periodo_ativo() -> Optional[dict]:
    """Retorna o período atualmente ativo (sem data_fim) ou None."""
    try:
        _criar_tabela()
        with get_connection() as conn:
            row = conn.execute("""
                SELECT id, periodo, data_inicio, observacao, ativado_por, created_at
                FROM periodos_empresa
                WHERE data_fim IS NULL
                ORDER BY data_inicio DESC
                LIMIT 1
            """).fetchone()
        if row:
            return {
                "id":          row[0],
                "periodo":     row[1],
                "data_inicio": row[2],
                "observacao":  row[3],
                "ativado_por": row[4],
                "created_at":  row[5],
            }
        return None
    except Exception as e:
        logger.warning("periodo_empresa.get_periodo_ativo: %s", e)
        return None


def ativar_periodo(periodo: str, observacao: str = "", ativado_por: str = "") -> bool:
    """
    Encerra o período atual (seta data_fim = hoje) e inicia o novo.
    Retorna True se OK.
    """
    try:
        _criar_tabela()
        hoje = str(date.today())
        with get_connection() as conn:
            # Encerra período anterior
            conn.execute("""
                UPDATE periodos_empresa
                SET data_fim = ?
                WHERE data_fim IS NULL
            """, (hoje,))
            # Inicia novo período
            conn.execute("""
                INSERT INTO periodos_empresa (periodo, data_inicio, observacao, ativado_por)
                VALUES (?, ?, ?, ?)
            """, (periodo, hoje, observacao.strip(), ativado_por.strip()))

        try:
            audit.registrar_evento(
                operacao="PERIODO_EMPRESA",
                descricao=f"Período alterado para '{periodo}' por {ativado_por or 'sistema'}. Obs: {observacao or '—'}",
            )
        except Exception as _e:
            # ✅ FIX: registrar warning — falha de auditoria não deve ser silenciada
            logger.warning(
                "periodo_empresa: falha ao registrar evento de auditoria (%s) "
                "— operação prosseguiu mesmo assim", _e
            )

        logger.info("periodo_empresa: período '%s' ativado por '%s'", periodo, ativado_por)
        return True
    except Exception as e:
        logger.error("periodo_empresa.ativar_periodo: %s", e)
        return False


def get_historico(limit: int = 30) -> pd.DataFrame:
    """Retorna histórico de períodos mais recentes."""
    try:
        _criar_tabela()
        with get_connection() as conn:
            return pd.read_sql("""
                SELECT
                    periodo,
                    data_inicio,
                    COALESCE(data_fim, 'Em andamento') AS data_fim,
                    CASE
                        WHEN data_fim IS NULL THEN NULL
                        ELSE CAST(
                            julianday(data_fim) - julianday(data_inicio)
                            AS INTEGER
                        )
                    END AS duracao_dias,
                    observacao,
                    ativado_por
                FROM periodos_empresa
                ORDER BY data_inicio DESC
                LIMIT ?
            """, conn, params=[limit])
    except Exception as e:
        logger.warning("periodo_empresa.get_historico: %s", e)
        return pd.DataFrame()


def _dias_no_periodo_atual() -> Optional[int]:
    """Retorna quantos dias o período atual está ativo."""
    ativo = get_periodo_ativo()
    if not ativo:
        return None
    try:
        inicio = date.fromisoformat(ativo["data_inicio"])
        return (date.today() - inicio).days
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# COMPONENTES DE UI REUTILIZÁVEIS
# ─────────────────────────────────────────────────────────────────────────────

def _card_periodo_ativo(ativo: Optional[dict]) -> None:
    """Exibe card com o período atualmente ativo usando componentes nativos."""
    if not ativo:
        st.info("Nenhum período operacional ativo no momento.")
        return

    cfg      = PERIODOS.get(ativo["periodo"], {})
    icone    = cfg.get("icone", "📅")
    cor      = cfg.get("cor", "#555")
    borda    = cfg.get("cor_borda", "#ccc")
    dias     = _dias_no_periodo_atual()
    dias_str = f"{dias} dia{'s' if dias != 1 else ''}" if dias is not None else "—"

    _inicio_fmt = pd.to_datetime(ativo["data_inicio"]).strftime("%d/%m/%Y")
    _ativ       = (ativo.get("ativado_por") or "").strip()
    _obs        = (ativo.get("observacao")  or "").strip()

    ativado_txt = f" · Ativado por **{_ativ}**" if _ativ else ""

    # ✅ FIX DEFINITIVO: usa st.container nativo em vez de st.markdown com HTML
    # O st.markdown(unsafe_allow_html=True) renderiza as tags </div> como texto
    # quando a variável obs_html está vazia — comportamento do parser interno
    # do Streamlit. Componentes nativos não têm esse problema.
    with st.container(border=True):
        # Linha colorida de título via CSS inline em elemento <p> simples
        st.markdown(
            f"<p style='margin:0;font-size:1.05rem;font-weight:600;color:{cor};'>"
            f"{icone} Período ativo: {ativo['periodo']}</p>",
            unsafe_allow_html=True,
        )
        st.caption(
            f"Desde {_inicio_fmt} · {dias_str} em andamento{ativado_txt}"
        )
        if _obs:
            st.caption(f"💬 {_obs}")

    # Faixa colorida de fundo via CSS aplicado ao container acima
    st.markdown(
        f"""<style>
        [data-testid="stVerticalBlockBorderWrapper"]:has(
            p[style*="{cor}"]
        ) {{
            background: {cor}1f !important;
            border-color: {borda} !important;
            border-width: 2px !important;
            border-radius: 12px !important;
        }}
        </style>""",
        unsafe_allow_html=True,
    )


def _form_ativar(periodo_destino: str, periodo_atual: Optional[str]) -> None:
    """Formulário para ativar o período informado."""
    cfg = PERIODOS[periodo_destino]

    if periodo_atual == periodo_destino:
        st.success(f"{cfg['icone']} Este é o período atualmente ativo.")
        return

    # ✅ FIX: usa st.info nativo com ícone + texto em vez de HTML raw.
    # st.markdown com blocos </div> multilinhas causa renderização como texto
    # no Streamlit quando há variáveis vazias no f-string.
    st.markdown(
        f"<p style='margin:0 0 .2rem;font-size:.93rem;font-weight:600;"
        f"color:{cfg['cor']};'>{cfg['icone']} {cfg['descricao']}</p>"
        f"<p style='margin:0;font-size:.84rem;color:var(--text-primary,#555);opacity:.8;'>{cfg['dica']}</p>",
        unsafe_allow_html=True,
    )
    st.markdown(
        f"""<style>
        [data-testid="stVerticalBlock"] > [data-testid="stMarkdownContainer"]:has(
            p[style*="{cfg['cor']}"]
        ) {{
            background: {cfg['cor']}1f;
            border-left: 4px solid {cfg['cor_borda']};
            border-radius: 8px;
            padding: .85rem 1.1rem;
            margin-bottom: .5rem;
        }}
        </style>""",
        unsafe_allow_html=True,
    )

    with st.form(f"form_ativar_{periodo_destino}", clear_on_submit=True):
        obs  = st.text_area(
            "Observação (opcional)",
            placeholder="Ex.: início da colheita de cana — turno estendido",
            max_chars=300,
            key=f"obs_{periodo_destino}",
        )
        resp = st.text_input(
            "Registrado por",
            placeholder="Seu nome",
            max_chars=80,
            key=f"resp_{periodo_destino}",
        )
        enviado = st.form_submit_button(
            f"{cfg['icone']} Ativar {periodo_destino}",
            type="primary",
            use_container_width=True,
        )
        if enviado:
            if not resp or not resp.strip():
                st.warning("⚠️ O campo 'Registrado por' é obrigatório.")
            else:
                ok = ativar_periodo(periodo_destino, obs, resp)
                if ok:
                    st.session_state.pop("periodo_sel", None)
                    st.success(f"✅ Período **{periodo_destino}** ativado com sucesso!")
                    st.balloons()
                    st.rerun()
                else:
                    st.error("❌ Erro ao ativar período. Verifique os logs.")


def _secao_historico() -> None:
    """Exibe o histórico de períodos."""
    with st.expander("📋 Histórico de Períodos", expanded=False):
        df = get_historico()
        if df.empty:
            st.info("Nenhum registro ainda.")
            return

        # Formatar datas
        for col in ("data_inicio", "data_fim"):
            df[col] = df[col].apply(
                lambda v: pd.to_datetime(v).strftime("%d/%m/%Y")
                if v not in ("Em andamento", None, "")
                else "Em andamento"
            )

        df["duracao_dias"] = df["duracao_dias"].apply(
            lambda v: f"{int(v)}d" if pd.notna(v) else "Em andamento"
        )

        # Ícones na coluna período
        df["periodo"] = df["periodo"].apply(
            lambda p: f"{PERIODOS.get(p, {}).get('icone', '')} {p}"
        )

        df.columns = ["Período", "Início", "Fim", "Duração", "Observação", "Registrado por"]
        st.dataframe(df, use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA — chamado pelo app.py
# ─────────────────────────────────────────────────────────────────────────────

def aba_periodo_operacional() -> None:
    """Ponto de entrada único — chamado pelo app.py."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Período Operacional",
        subtitulo="Classifique o momento atual da empresa para orientar escalas e relatórios.",
        icone="🌾",
    )

    ativo = get_periodo_ativo()
    periodo_atual = ativo["periodo"] if ativo else None

    # ✅ FIX: sincroniza periodo_sel com o período real do banco sempre que
    # (a) ainda não foi definido, ou (b) o valor armazenado não é válido.
    if st.session_state.get("periodo_sel") not in PERIODOS:
        st.session_state["periodo_sel"] = periodo_atual or list(PERIODOS.keys())[0]

    # Card do período ativo no topo
    _card_periodo_ativo(ativo)

    st.divider()

    opcoes          = list(PERIODOS.keys())
    periodo_escolhido = st.session_state["periodo_sel"]

    cols = st.columns(3)
    for col, nome in zip(cols, opcoes):
        cfg         = PERIODOS[nome]
        ativo_label = " ✓" if nome == periodo_atual else ""
        with col:
            if st.button(
                f"{cfg['icone']} {nome}{ativo_label}",
                key=f"btn_per_{nome}",
                use_container_width=True,
                type="primary" if nome == periodo_escolhido else "secondary",
            ):
                st.session_state["periodo_sel"] = nome
                st.rerun()

    st.markdown("")

    # Formulário do período selecionado
    _form_ativar(periodo_escolhido, periodo_atual)

    st.divider()

    # Histórico
    _secao_historico()
