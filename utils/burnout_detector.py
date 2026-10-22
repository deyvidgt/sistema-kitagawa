# -*- coding: utf-8 -*-
"""
utils/burnout_detector.py
==========================
Detector de risco de burnout por funcionário — Sistema Kitagawa.

Combina 7 indicadores objetivos extraídos do próprio banco:
  1. Excesso de horas extras acumuladas (últimos 30 dias)
  2. Sequência de dias sem folga
  3. Atestados médicos recentes (últimos 90 dias)
  4. Ocorrências disciplinares recentes
  5. Faltas inexplicadas recentes
  6. Banco de horas negativo (trabalhando sem compensação)
  7. Queda na produtividade (horas normais caindo ao longo do tempo)

Cada indicador gera 0–20 pontos. Score total 0–100:
  0–29:  🟢 Normal
  30–49: 🟡 Atenção
  50–69: 🟠 Risco
  70–100: 🔴 Crítico — intervir urgente

Uso:
    from utils.burnout_detector import calcular_score_burnout, aba_burnout
"""
from __future__ import annotations

from html import escape as _esc_html
import logging
from datetime import date, timedelta
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection

logger = logging.getLogger(__name__)


@dataclass
class ScoreBurnout:
    nome: str
    score_total: int
    nivel: str          # "normal" | "atencao" | "risco" | "critico"
    emoji: str
    cor: str
    indicadores: dict   # {nome_indicador: (pontos, descricao)}
    recomendacao: str
    dados: dict = field(default_factory=dict)   # dados brutos para debug


# ── Pesos e limiares de cada indicador ───────────────────────────────────────
def _score_extras(h_extra_30d: float) -> tuple[int, str]:
    """Excesso de horas extras nos últimos 30 dias."""
    if h_extra_30d >= 60:
        return 20, f"{h_extra_30d:.0f}h extras em 30 dias — limite crítico"
    if h_extra_30d >= 40:
        return 15, f"{h_extra_30d:.0f}h extras em 30 dias — acima do recomendável"
    if h_extra_30d >= 20:
        return 8,  f"{h_extra_30d:.0f}h extras em 30 dias — atenção"
    return 0, f"{h_extra_30d:.0f}h extras em 30 dias — normal"


def _score_dias_sem_folga(max_sequencia: int) -> tuple[int, str]:
    """Maior sequência de dias consecutivos sem folga."""
    if max_sequencia >= 14:
        return 20, f"{max_sequencia} dias consecutivos trabalhando — ilegal (CLT art. 67)"
    if max_sequencia >= 10:
        return 15, f"{max_sequencia} dias consecutivos — muito acima do recomendável"
    if max_sequencia >= 7:
        return 8,  f"{max_sequencia} dias consecutivos — monitorar"
    return 0, f"{max_sequencia} dias — dentro do normal"


def _score_atestados(total_atestados: int, total_dias: int) -> tuple[int, str]:
    """Atestados médicos nos últimos 90 dias."""
    if total_atestados >= 4:
        return 20, f"{total_atestados} atestados ({total_dias} dias) em 90d — padrão de adoecimento"
    if total_atestados >= 2:
        return 12, f"{total_atestados} atestados ({total_dias} dias) em 90d — atenção"
    if total_atestados == 1:
        return 4,  f"1 atestado ({total_dias} dias) em 90d — normal"
    return 0, "Sem atestados nos últimos 90 dias"


def _score_ocorrencias(total_oc: int) -> tuple[int, str]:
    """Ocorrências disciplinares recentes (últimos 60 dias)."""
    if total_oc >= 3:
        return 20, f"{total_oc} ocorrências em 60 dias — comportamento indicativo de estresse"
    if total_oc >= 2:
        return 12, f"{total_oc} ocorrências em 60 dias — atenção"
    if total_oc == 1:
        return 5,  "1 ocorrência em 60 dias — monitorar"
    return 0, "Sem ocorrências recentes"


def _score_faltas(total_faltas: int) -> tuple[int, str]:
    """Faltas não justificadas nos últimos 30 dias."""
    if total_faltas >= 5:
        return 20, f"{total_faltas} faltas injustificadas em 30d — padrão crítico"
    if total_faltas >= 3:
        return 12, f"{total_faltas} faltas injustificadas em 30d — atenção"
    if total_faltas >= 1:
        return 5,  f"{total_faltas} falta(s) injustificada(s) em 30d"
    return 0, "Sem faltas injustificadas recentes"


def _score_banco_horas(saldo_bh: float) -> tuple[int, str]:
    """Banco de horas muito negativo = trabalhando sem compensação."""
    if saldo_bh <= -40:
        return 15, f"Banco de horas: {saldo_bh:.0f}h — trabalhando sem compensação há muito tempo"
    if saldo_bh <= -20:
        return 8,  f"Banco de horas: {saldo_bh:.0f}h — déficit significativo"
    if saldo_bh <= -5:
        return 3,  f"Banco de horas: {saldo_bh:.0f}h — pequeno déficit"
    return 0, f"Banco de horas: {saldo_bh:+.0f}h — OK"


def _score_queda_produtividade(h_mes_atual: float, h_media_anterior: float) -> tuple[int, str]:
    """Queda nas horas normais trabalhadas vs média dos 3 meses anteriores."""
    if h_media_anterior <= 0:
        return 0, "Histórico insuficiente"
    queda_pct = (h_media_anterior - h_mes_atual) / h_media_anterior * 100
    if queda_pct >= 30:
        return 15, f"Queda de {queda_pct:.0f}% na produtividade — sinal de desengajamento"
    if queda_pct >= 15:
        return 8,  f"Queda de {queda_pct:.0f}% na produtividade — atenção"
    if queda_pct >= 5:
        return 3,  f"Leve queda de {queda_pct:.0f}% na produtividade"
    return 0, f"Produtividade estável ({h_mes_atual:.0f}h vs média {h_media_anterior:.0f}h)"


def _nivel_e_cor(score: int) -> tuple[str, str, str]:
    if score >= 70:
        return "Crítico",  "🔴", "#c62828"
    if score >= 50:
        return "Risco",    "🟠", "#e65100"
    if score >= 30:
        return "Atenção",  "🟡", "#f57f17"
    return "Normal",       "🟢", "#2e7d32"


def _recomendacao(score: int, indicadores: dict) -> str:
    if score >= 70:
        return (
            "⚠️ **Intervenção urgente necessária.** "
            "Agendar conversa individual imediatamente. "
            "Considerar redução de carga horária, afastamento preventivo "
            "ou encaminhamento ao serviço de saúde. "
            "Verificar se há problemas pessoais ou organizacionais."
        )
    if score >= 50:
        return (
            "🟠 **Monitoramento ativo recomendado.** "
            "Conversar com o funcionário nas próximas 48h. "
            "Revisar escala e banco de horas. "
            "Verificar se o volume de trabalho é sustentável."
        )
    if score >= 30:
        return (
            "🟡 **Acompanhar de perto.** "
            "Checar o bem-estar na próxima reunião de equipe. "
            "Garantir que folgas estão sendo respeitadas."
        )
    return "✅ Funcionário dentro dos parâmetros normais. Continue monitorando mensalmente."


# ─────────────────────────────────────────────────────────────────────────────
# CÁLCULO PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

def calcular_score_burnout(nome: str) -> Optional[ScoreBurnout]:
    """Calcula o score de risco de burnout de um funcionário.

    Returns:
        ScoreBurnout com score, nível, indicadores e recomendação.
        None se não houver dados suficientes.
    """
    hoje = date.today()
    d30  = (hoje - timedelta(days=30)).strftime("%Y-%m-%d")
    d60  = (hoje - timedelta(days=60)).strftime("%Y-%m-%d")
    d90  = (hoje - timedelta(days=90)).strftime("%Y-%m-%d")

    dados = {}

    try:
        with get_connection() as conn:

            # 1. Horas extras (últimos 30 dias)
            row = conn.execute(
                """SELECT COALESCE(SUM(extra_50 + extra_100), 0)
                   FROM registros_ponto
                   WHERE nome=? AND data>=? AND entrada!=''""",
                (nome, d30),
            ).fetchone()
            dados["h_extra_30d"] = float(row[0]) if row else 0.0

            # 2. Sequência máxima de dias trabalhados consecutivos
            rows_datas = conn.execute(
                """SELECT data FROM registros_ponto
                   WHERE nome=? AND data>=? AND entrada!=''
                   ORDER BY data""",
                (nome, d60),
            ).fetchall()
            datas = [r[0] for r in rows_datas]
            max_seq = 0
            seq_atual = 1
            for i in range(1, len(datas)):
                try:
                    d1 = date.fromisoformat(datas[i-1])
                    d2 = date.fromisoformat(datas[i])
                    if (d2 - d1).days == 1:
                        seq_atual += 1
                        max_seq = max(max_seq, seq_atual)
                    else:
                        seq_atual = 1
                except Exception:
                    pass
            dados["max_seq_dias"] = max_seq

            # 3. Atestados (últimos 90 dias)
            row = conn.execute(
                """SELECT COUNT(*), COALESCE(SUM(dias), 0)
                   FROM atestados
                   WHERE nome_funcionario=? AND data_inicio>=?""",
                (nome, d90),
            ).fetchone()
            dados["total_atestados"] = int(row[0]) if row else 0
            dados["total_dias_atestado"] = int(row[1]) if row else 0

            # 4. Ocorrências (últimos 60 dias)
            try:
                row = conn.execute(
                    """SELECT COUNT(*) FROM ocorrencias
                       WHERE nome_funcionario=? AND data_ocorrencia>=?""",
                    (nome, d60),
                ).fetchone()
                dados["total_ocorrencias"] = int(row[0]) if row else 0
            except Exception:
                dados["total_ocorrencias"] = 0

            # 5. Faltas (últimos 30 dias)
            row = conn.execute(
                """SELECT COUNT(*) FROM registros_ponto
                   WHERE nome=? AND data>=?
                   AND (entrada IS NULL OR entrada='')""",
                (nome, d30),
            ).fetchone()
            dados["total_faltas"] = int(row[0]) if row else 0

            # 6. Banco de horas
            try:
                row = conn.execute(
                    "SELECT SUM(CASE tipo WHEN 'CREDITO' THEN horas WHEN 'DEBITO' THEN -horas ELSE 0 END) FROM banco_horas WHERE nome_funcionario=?",
                    (nome,),
                ).fetchone()
                dados["saldo_bh"] = float(row[0]) if row and row[0] is not None else 0.0
            except Exception:
                dados["saldo_bh"] = 0.0

            # 7. Queda de produtividade
            row_atual = conn.execute(
                """SELECT COALESCE(SUM(normal), 0), COUNT(*)
                   FROM registros_ponto
                   WHERE nome=? AND SUBSTR(data,1,7)=? AND entrada!=''""",
                (nome, hoje.strftime("%Y-%m")),
            ).fetchone()
            h_mes_atual = float(row_atual[0]) if row_atual and row_atual[1] > 0 else 0.0

            rows_prev = conn.execute(
                """SELECT COALESCE(AVG(h_mes), 0) FROM (
                     SELECT SUBSTR(data,1,7) as mes, SUM(normal) as h_mes
                     FROM registros_ponto
                     WHERE nome=? AND data<? AND entrada!=''
                     GROUP BY mes ORDER BY mes DESC LIMIT 3
                   )""",
                (nome, hoje.strftime("%Y-%m")),
            ).fetchone()
            h_media_anterior = float(rows_prev[0]) if rows_prev else 0.0

            dados["h_mes_atual"]     = h_mes_atual
            dados["h_media_anterior"] = h_media_anterior

    except Exception as e:
        logger.error("calcular_score_burnout(%s): %s", nome, e)
        return None

    # ── Calcula scores individuais ────────────────────────────────────────────
    indicadores = {}
    s1, d1 = _score_extras(dados["h_extra_30d"])
    indicadores["Horas Extras (30d)"] = (s1, d1)

    s2, d2 = _score_dias_sem_folga(dados["max_seq_dias"])
    indicadores["Dias sem Folga"] = (s2, d2)

    s3, d3 = _score_atestados(dados["total_atestados"], dados["total_dias_atestado"])
    indicadores["Atestados (90d)"] = (s3, d3)

    s4, d4 = _score_ocorrencias(dados["total_ocorrencias"])
    indicadores["Ocorrências (60d)"] = (s4, d4)

    s5, d5 = _score_faltas(dados["total_faltas"])
    indicadores["Faltas Injustificadas (30d)"] = (s5, d5)

    s6, d6 = _score_banco_horas(dados["saldo_bh"])
    indicadores["Banco de Horas"] = (s6, d6)

    s7, d7 = _score_queda_produtividade(dados["h_mes_atual"], dados["h_media_anterior"])
    indicadores["Queda de Produtividade"] = (s7, d7)

    score = min(100, s1 + s2 + s3 + s4 + s5 + s6 + s7)
    nivel, emoji, cor = _nivel_e_cor(score)
    rec = _recomendacao(score, indicadores)

    return ScoreBurnout(
        nome=nome, score_total=score,
        nivel=nivel, emoji=emoji, cor=cor,
        indicadores=indicadores,
        recomendacao=rec, dados=dados,
    )


def calcular_todos(limite: int = 50) -> list[ScoreBurnout]:
    """Calcula o score de burnout de todos os funcionários ativos."""
    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome LIMIT ?",
                (limite,),
            ).fetchall()]
    except Exception:
        return []

    resultados = []
    for nome in nomes:
        s = calcular_score_burnout(nome)
        if s is not None:
            resultados.append(s)

    return sorted(resultados, key=lambda x: -x.score_total)


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_burnout() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Alerta de Risco de Burnout",
        subtitulo=(
            "7 indicadores objetivos do banco de dados — extras, sequência sem folga, "
            "atestados, ocorrências, faltas, banco de horas e produtividade. "
            "Sem subjetividade: só dados."
        ),
        icone="🔥",
    )

    tab_visao, tab_ind = st.tabs(["📊 Visão Geral da Equipe", "🔍 Análise Individual"])

    with tab_visao:
        if st.button("🔄 Calcular Riscos de Toda a Equipe", type="primary",
                     key="bo_calc_todos", width="stretch"):
            with st.spinner("Analisando indicadores de todos os funcionários..."):
                resultados = calcular_todos()
            st.session_state["_bo_resultados"] = resultados

        if "_bo_resultados" in st.session_state:
            resultados = st.session_state["_bo_resultados"]
            if not resultados:
                st.info("Sem dados suficientes para análise.")
                return

            # Contadores por nível
            niveis = {"Crítico": 0, "Risco": 0, "Atenção": 0, "Normal": 0}
            for r in resultados:
                niveis[r.nivel] = niveis.get(r.nivel, 0) + 1

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("🔴 Crítico",  niveis["Crítico"],  help="Score ≥ 70 — intervenção urgente")
            c2.metric("🟠 Risco",    niveis["Risco"],    help="Score 50–69 — monitoramento ativo")
            c3.metric("🟡 Atenção",  niveis["Atenção"],  help="Score 30–49 — acompanhar")
            c4.metric("🟢 Normal",   niveis["Normal"],   help="Score < 30 — OK")

            st.divider()

            # Lista filtrada
            filtro = st.multiselect(
                "Mostrar apenas:",
                ["🔴 Crítico", "🟠 Risco", "🟡 Atenção", "🟢 Normal"],
                default=["🔴 Crítico", "🟠 Risco", "🟡 Atenção"],
                key="bo_filtro", placeholder="Escolha uma ou mais opções",
            )
            map_nivel = {
                "🔴 Crítico": "Crítico", "🟠 Risco": "Risco",
                "🟡 Atenção": "Atenção", "🟢 Normal": "Normal",
            }
            niveis_filtro = [map_nivel[f] for f in filtro]

            for r in resultados:
                if r.nivel not in niveis_filtro:
                    continue

                with st.container():
                    col_n, col_s, col_r = st.columns([3, 1, 4])
                    with col_n:
                        st.markdown(f"{r.emoji} **{r.nome}**")
                    with col_s:
                        st.markdown(
                            f"<div style='background:{r.cor};color:#fff;border-radius:6px;"
                            f"padding:2px 8px;text-align:center;font-weight:bold'>"
                            f"{r.score_total}/100</div>",
                            unsafe_allow_html=True,
                        )
                    with col_r:
                        # Top indicador
                        top = max(r.indicadores.items(), key=lambda x: x[1][0])
                        if top[1][0] > 0:
                            st.caption(f"⚡ {top[0]}: {top[1][1]}")

            # Export resumo
            try:
                import pandas as pd
                from utils.export_utils import botoes_exportar as _bex
            except ImportError:
                try:
                    from export_utils import botoes_exportar as _bex
                    import pandas as pd
                except Exception:
                    _bex = None
            if _bex is not None:
                df_exp = pd.DataFrame([{
                    "Funcionário": r.nome,
                    "Score": r.score_total,
                    "Nível": r.nivel,
                    "Top Indicador": max(r.indicadores.items(), key=lambda x: x[1][0])[0],
                    "Recomendação": r.recomendacao[:100],
                } for r in resultados])
                _bex(df_exp, "risco_burnout", key_prefix="bo_exp",
                     titulo_pdf="Relatorio de Risco de Burnout")

    with tab_ind:
        try:
            with get_connection() as conn:
                nomes = [r[0] for r in conn.execute(
                    "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                ).fetchall()]
        except Exception:
            nomes = []

        if not nomes:
            st.info("Sem funcionários ativos.")
            return

        nome_sel = st.selectbox("Selecione o funcionário:", nomes, key="bo_nome",
                                label_visibility="collapsed")

        if st.button("🔍 Analisar", type="primary", key="bo_analisar",
                     width="stretch"):
            with st.spinner("Calculando score de burnout..."):
                resultado = calcular_score_burnout(nome_sel)
            st.session_state["_bo_ind"] = resultado

        if "_bo_ind" in st.session_state:
            r = st.session_state["_bo_ind"]
            if r is None:
                st.warning("Dados insuficientes para análise.")
                return

            # Score visual
            st.markdown(
                f"""<div style="background:{r.cor};border-radius:12px;padding:16px 20px;
                    display:flex;align-items:center;gap:16px;margin-bottom:12px">
                    <div style="font-size:2.5rem">{r.emoji}</div>
                    <div>
                        <div style="color:#fff;font-weight:800;font-size:1.3rem">
                            {_esc_html(str(r.nome))} — Score {r.score_total}/100
                        </div>
                        <div style="color:rgba(255,255,255,.85);font-size:1rem">
                            Nível: {r.nivel}
                        </div>
                    </div>
                </div>""",
                unsafe_allow_html=True,
            )

            # Barra de score
            st.progress(r.score_total / 100)

            # Indicadores detalhados
            st.markdown("**📋 Detalhamento dos indicadores:**")
            for nome_ind, (pts, desc) in r.indicadores.items():
                emoji_pts = "🔴" if pts >= 15 else "🟠" if pts >= 8 else "🟡" if pts >= 3 else "🟢"
                st.markdown(f"{emoji_pts} **{nome_ind}** (+{pts} pontos): {desc}")

            st.divider()
            st.markdown("**💡 Recomendação:**")
            st.markdown(r.recomendacao)
