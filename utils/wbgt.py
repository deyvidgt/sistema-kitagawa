# -*- coding: utf-8 -*-
"""
utils/wbgt.py
=============
Monitoramento de calor — WBGT (Wet Bulb Globe Temperature).

NR-15 Anexo 3 fixa limites de exposição ao calor para atividades rurais.
Corte de cana manual = regime Pesado (≈417 W/m²).

Cálculo WBGT:
  Com radiação solar (campo aberto):  WBGT = 0.7×Tbu + 0.2×Tg + 0.1×Tbs
  Sem radiação solar (sombra/noite):  WBGT = 0.7×Tbu + 0.3×Tg
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

logger = logging.getLogger(__name__)

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

# ── Quadro 3 NR-15 Anexo 3 — limites WBGT por regime de trabalho ─────────────
# Fonte: NR-15 Portaria MTE 3214/1978, Anexo 3 (calor)
# chave = regime → lista de (% trabalho, % descanso, WBGT_leve, WBGT_moderado, WBGT_pesado)
_LIMITES_NR15: dict[str, dict] = {
    "Leve":     {"continuo": 30.5, "75_25": 31.4, "50_50": 32.2, "25_75": 33.0,
                 "descricao": "Trabalho sentado / movimentos leves de braços"},
    "Moderado": {"continuo": 26.7, "75_25": 28.0, "50_50": 29.0, "25_75": 30.0,
                 "descricao": "Trabalho em pé / caminhada moderada / máquinas leves"},
    "Pesado":   {"continuo": 25.0, "75_25": 25.9, "50_50": 27.9, "25_75": 30.0,
                 "descricao": "Corte de cana / carga pesada / esforço intenso contínuo"},
}

# Regimes de pausa (chave interna → rótulo legível)
_PAUSA_LABEL: dict[str, str] = {
    "continuo": "Trabalho contínuo (sem pausa)",
    "75_25":    "45 min trabalho / 15 min descanso",
    "50_50":    "30 min trabalho / 30 min descanso",
    "25_75":    "15 min trabalho / 45 min descanso",
}

REGIMES_TRABALHO = list(_LIMITES_NR15.keys())


def calcular_wbgt(
    tbu: float,
    tg: float,
    tbs: float = 0.0,
    com_radiacao_solar: bool = True,
) -> float:
    """
    Calcula WBGT conforme ISO 7243 / NR-15 Anexo 3.
    tbu = bulbo úmido, tg = globo, tbs = bulbo seco (necessário apenas com sol).
    """
    if com_radiacao_solar:
        return round(0.7 * tbu + 0.2 * tg + 0.1 * tbs, 2)
    return round(0.7 * tbu + 0.3 * tg, 2)


def avaliar_exposicao(wbgt: float, regime: str) -> dict:
    """
    Retorna dicionário com:
      regime_recomendado, limite_aplicado, status ('OK'/'ALERTA'/'CRITICO'), cor, mensagem
    """
    limites = _LIMITES_NR15.get(regime, _LIMITES_NR15["Pesado"])

    if wbgt <= limites["continuo"]:
        return {
            "regime_recomendado": _PAUSA_LABEL["continuo"],
            "limite_aplicado": limites["continuo"],
            "status": "OK",
            "cor": "green",
            "mensagem": "Trabalho contínuo permitido dentro dos limites NR-15.",
        }
    if wbgt <= limites["75_25"]:
        return {
            "regime_recomendado": _PAUSA_LABEL["75_25"],
            "limite_aplicado": limites["75_25"],
            "status": "ALERTA",
            "cor": "orange",
            "mensagem": "Limite excedido para trabalho contínuo. Adotar pausas.",
        }
    if wbgt <= limites["50_50"]:
        return {
            "regime_recomendado": _PAUSA_LABEL["50_50"],
            "limite_aplicado": limites["50_50"],
            "status": "ALERTA",
            "cor": "orange",
            "mensagem": "Calor elevado. Trabalho 30 min com 30 min de descanso.",
        }
    if wbgt <= limites["25_75"]:
        return {
            "regime_recomendado": _PAUSA_LABEL["25_75"],
            "limite_aplicado": limites["25_75"],
            "status": "ALERTA",
            "cor": "red",
            "mensagem": "Calor extremo. Apenas 15 min de trabalho por hora.",
        }
    return {
        "regime_recomendado": "SUSPENDER ATIVIDADE",
        "limite_aplicado": limites["25_75"],
        "status": "CRITICO",
        "cor": "red",
        "mensagem": "WBGT acima de todos os limites NR-15. Suspenda o trabalho.",
    }


# ── DB ────────────────────────────────────────────────────────────────────────

def criar_tabela_wbgt() -> None:
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS monitoramento_calor (
                id                    INTEGER PRIMARY KEY AUTOINCREMENT,
                data                  TEXT NOT NULL,
                hora                  TEXT NOT NULL,
                local                 TEXT NOT NULL DEFAULT 'Campo',
                regime_trabalho       TEXT NOT NULL DEFAULT 'Pesado',
                temperatura_bulbo_seco  REAL NOT NULL DEFAULT 0,
                temperatura_bulbo_umido REAL NOT NULL,
                temperatura_globo       REAL NOT NULL,
                com_radiacao_solar    INTEGER NOT NULL DEFAULT 1,
                wbgt                  REAL NOT NULL,
                limite_nr15           REAL NOT NULL,
                status                TEXT NOT NULL,
                regime_recomendado    TEXT DEFAULT '',
                operador              TEXT DEFAULT '',
                criado_em             TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_wbgt_data ON monitoramento_calor(data)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_wbgt_status ON monitoramento_calor(status)"
        )


def registrar_leitura(
    data: str, hora: str, local: str, regime: str,
    tbs: float, tbu: float, tg: float, com_sol: bool,
    operador: str,
) -> dict:
    wbgt = calcular_wbgt(tbu, tg, tbs, com_sol)
    avaliacao = avaliar_exposicao(wbgt, regime)

    with get_connection() as conn:
        conn.execute(
            """INSERT INTO monitoramento_calor
               (data, hora, local, regime_trabalho,
                temperatura_bulbo_seco, temperatura_bulbo_umido, temperatura_globo,
                com_radiacao_solar, wbgt, limite_nr15, status, regime_recomendado, operador)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (data, hora, local, regime, tbs, tbu, tg,
             1 if com_sol else 0, wbgt,
             avaliacao["limite_aplicado"], avaliacao["status"],
             avaliacao["regime_recomendado"], operador),
        )
    return {"wbgt": wbgt, **avaliacao}


def recalcular_leitura(leitura_id: int) -> None:
    """Refaz WBGT, limite e situação a partir das temperaturas gravadas (depois de uma correção)."""
    with get_connection() as conn:
        row = conn.execute(
            """SELECT regime_trabalho, temperatura_bulbo_seco, temperatura_bulbo_umido,
                      temperatura_globo, com_radiacao_solar FROM monitoramento_calor WHERE id=?""",
            (leitura_id,),
        ).fetchone()
        if not row:
            return
        regime, tbs, tbu, tg, sol = row
        wbgt = calcular_wbgt(float(tbu), float(tg), float(tbs), bool(sol))
        av = avaliar_exposicao(wbgt, regime)
        conn.execute(
            """UPDATE monitoramento_calor SET wbgt=?, limite_nr15=?, status=?, regime_recomendado=?
               WHERE id=?""",
            (wbgt, av["limite_aplicado"], av["status"], av["regime_recomendado"], leitura_id),
        )


def listar_leituras(dias: int = 30) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT * FROM monitoramento_calor
                   WHERE date(data) >= date('now','localtime',?)
                   ORDER BY data DESC, hora DESC
                   LIMIT 1000""",
                conn, params=(f"-{dias} days",),
            )
    except Exception as e:
        logger.error("wbgt.listar_leituras: %s", e)
        return pd.DataFrame()


def contar_criticos_hoje() -> int:
    try:
        with get_connection() as conn:
            r = conn.execute(
                """SELECT COUNT(*) FROM monitoramento_calor
                   WHERE date(data)=date('now','localtime') AND status='CRITICO'"""
            ).fetchone()
        return r[0] if r else 0
    except Exception:
        return 0


# ── UI ────────────────────────────────────────────────────────────────────────

def aba_wbgt() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "Monitoramento de Calor (WBGT)",
        subtitulo="NR-15 Anexo 3 — controle de exposição ao calor para colheita de cana. "
                  "Corte manual = Regime Pesado (limite: 25°C WBGT contínuo).",
        icone="🌡️",
    )

    criar_tabela_wbgt()

    tab_lan, tab_hist, tab_ref = st.tabs(["🌡️ Lançar Leitura", "📊 Histórico", "📖 Tabela NR-15"])

    # ── LANÇAMENTO ────────────────────────────────────────────────────────────
    with tab_lan:
        c1, c2, c3 = st.columns(3)
        with c1:
            data_sel = st.date_input("Data", value=date.today(), key="wbgt_data", format="DD/MM/YYYY")
            hora_sel = st.time_input("Hora", value=datetime.now().time(), key="wbgt_hora")
        with c2:
            local_sel = st.text_input("Local / Frente", placeholder="ex: Frente A – Quadra 5", key="wbgt_local")
            regime_sel = st.selectbox("Regime de trabalho", REGIMES_TRABALHO,
                                      index=2, key="wbgt_regime",
                                      help="\n".join(f"**{k}**: {v['descricao']}"
                                                     for k, v in _LIMITES_NR15.items()))
        with c3:
            operador_sel = st.text_input("Medido por", placeholder="Nome do técnico de segurança", key="wbgt_op")
            com_sol = st.checkbox("Com radiação solar (campo aberto)", value=True, key="wbgt_sol")

        st.divider()
        st.markdown("**Temperaturas medidas** (termômetro de globo negro + psicrômetro)")
        t1, t2, t3 = st.columns(3)
        with t1:
            tbu = st.number_input("Bulbo Úmido (°C)", min_value=0.0, max_value=60.0,
                                  value=26.0, step=0.1, key="wbgt_tbu")
        with t2:
            tg = st.number_input("Globo Negro (°C)", min_value=0.0, max_value=80.0,
                                 value=40.0, step=0.1, key="wbgt_tg")
        with t3:
            tbs = st.number_input("Bulbo Seco (°C)", min_value=0.0, max_value=60.0,
                                  value=32.0, step=0.1, key="wbgt_tbs",
                                  disabled=not com_sol,
                                  help="Usado apenas com radiação solar")

        # Preview em tempo real
        _wbgt_preview = calcular_wbgt(tbu, tg, tbs if com_sol else 0.0, com_sol)
        _aval = avaliar_exposicao(_wbgt_preview, regime_sel)

        st.divider()
        km1, km2, km3 = st.columns(3)
        km1.metric("WBGT Calculado", f"{_wbgt_preview}°C")
        km2.metric("Limite NR-15 (contínuo)", f"{_LIMITES_NR15[regime_sel]['continuo']}°C")
        km3.metric("Status", _aval["status"])

        if _aval["status"] == "CRITICO":
            st.error(f"🚨 **CRÍTICO** — {_aval['mensagem']}\n\n"
                     f"Regime máximo permitido: **{_aval['regime_recomendado']}**")
        elif _aval["status"] == "ALERTA":
            st.warning(f"⚠️ **ALERTA** — {_aval['mensagem']}\n\n"
                       f"Adotar: **{_aval['regime_recomendado']}**")
        else:
            st.success(f"✅ **OK** — {_aval['mensagem']}")

        if st.button("💾 Registrar Leitura", type="primary",
                     width="stretch", key="wbgt_btn_salvar"):
            try:
                resultado = registrar_leitura(
                    data=str(data_sel),
                    hora=str(hora_sel),
                    local=local_sel or "Campo",
                    regime=regime_sel,
                    tbs=tbs,
                    tbu=tbu,
                    tg=tg,
                    com_sol=com_sol,
                    operador=operador_sel,
                )
                st.success(
                    f"✅ Leitura registrada — WBGT {resultado['wbgt']}°C | "
                    f"{resultado['status']}"
                )
            except Exception as e:
                _exibir_erro(e, "registrar leitura WBGT")

    # ── HISTÓRICO ─────────────────────────────────────────────────────────────
    with tab_hist:
        dias_sel = st.slider("Período (dias)", 1, 90, 30, key="wbgt_dias")
        df = listar_leituras(dias=dias_sel)

        if df.empty:
            st.info("Nenhuma leitura registrada no período.")
        else:
            # KPIs
            n_crit = (df["status"] == "CRITICO").sum()
            n_alert = (df["status"] == "ALERTA").sum()
            wbgt_max = df["wbgt"].max()

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Leituras", len(df))
            k2.metric("WBGT máximo", f"{wbgt_max}°C")
            k3.metric("Alertas", n_alert)
            k4.metric("Críticos", n_crit)

            if n_crit > 0:
                st.error(f"🚨 {n_crit} leitura(s) CRÍTICA(s) no período — atividades deveriam ter sido suspensas.")

            def _cor_status(row):
                s = row.get("Status", "")
                if s == "CRITICO":
                    return ["background-color:#ffebee"] * len(row)
                if s == "ALERTA":
                    return ["background-color:#fff8e1"] * len(row)
                return ["background-color:#e8f5e9"] * len(row)

            df_ex = df[[
                "data","hora","local","regime_trabalho","wbgt",
                "limite_nr15","status","regime_recomendado","operador"
            ]].rename(columns={
                "data":"Data","hora":"Hora","local":"Local",
                "regime_trabalho":"Regime","wbgt":"WBGT (°C)",
                "limite_nr15":"Limite NR-15","status":"Status",
                "regime_recomendado":"Ação","operador":"Medidor",
            })
            st.dataframe(
                df_ex.style.apply(_cor_status, axis=1),
                width="stretch", hide_index=True,
            )
            st.caption(f"{len(df)} leitura(s) nos últimos {dias_sel} dias")
            try:
                try:
                    from utils.pdf_documentos import gerar_pdf_wbgt
                except ImportError:
                    from pdf_documentos import gerar_pdf_wbgt
                _pdf_wbgt = gerar_pdf_wbgt(df.to_dict("records"), f"últimos {dias_sel} dias")
                st.download_button(
                    "📄 Baixar registro das leituras (PDF)", mime="application/pdf", key="wbgt_pdf",
                    data=_pdf_wbgt,
                    file_name=f"Monitoramento_calor_{date.today()}.pdf",
                )
                botao_imprimir_pdf(_pdf_wbgt)
            except Exception as e:
                _exibir_erro(e, "gerar o PDF das leituras")
            secao_editar_excluir(
                df, "monitoramento_calor",
                rotulo=lambda r: f"{r['data']} {r['hora']} · {r['local']} · WBGT {r['wbgt']}°C ({r['status']})",
                campos=[
                    Campo("data", "Data", "data", obrigatorio=True), Campo("hora", "Hora", "hora", obrigatorio=True),
                    Campo("local", "Local / Frente"), Campo("operador", "Medido por"),
                    Campo("regime_trabalho", "Regime de trabalho", "opcoes", REGIMES_TRABALHO),
                    Campo("com_radiacao_solar", "Com radiação solar (campo aberto)", "sim_nao"),
                    Campo("temperatura_bulbo_umido", "Bulbo úmido (°C)", "numero"),
                    Campo("temperatura_globo", "Globo negro (°C)", "numero"),
                    Campo("temperatura_bulbo_seco", "Bulbo seco (°C)", "numero"),
                ],
                key="wbgt", ao_salvar=recalcular_leitura,
                titulo="✏️ Corrigir ou excluir uma leitura",
            )

    # ── REFERÊNCIA NR-15 ──────────────────────────────────────────────────────
    with tab_ref:
        st.markdown("""
### Tabela de Limites WBGT — NR-15 Anexo 3

| Regime de Trabalho | Trabalho Contínuo | 45min/15min | 30min/30min | 15min/45min |
|--------------------|:-----------------:|:-----------:|:-----------:|:-----------:|
| **Leve**           | 30,5°C            | 31,4°C      | 32,2°C      | 33,0°C      |
| **Moderado**       | 26,7°C            | 28,0°C      | 29,0°C      | 30,0°C      |
| **Pesado**         | **25,0°C**        | **25,9°C**  | **27,9°C**  | **30,0°C**  |

> **Corte de cana manual = Regime Pesado.** Ao ultrapassar os limites, adotar
> regime de pausas mais restritivo. Se WBGT > 30,0°C (regime pesado / 15min/45min),
> **suspender a atividade** até resfriamento.

#### Fórmulas WBGT (ISO 7243)

- **Campo aberto (com sol):** WBGT = 0,7 × Tbu + 0,2 × Tg + 0,1 × Tbs
- **Sombra / interior (sem sol):** WBGT = 0,7 × Tbu + 0,3 × Tg

Onde:
- **Tbu** = temperatura de bulbo úmido (psicrômetro)
- **Tg** = temperatura de globo negro (globo de Vernon)
- **Tbs** = temperatura de bulbo seco (termômetro comum)

#### Importância para defesa trabalhista

Registro sistemático diário de WBGT é evidência essencial em:
- Ações por LER/DORT e doenças relacionadas ao calor
- Fiscalizações da SRTE (Superintendência Regional do Trabalho)
- Justificativa de interrupção de jornada por motivo de saúde (art. 483 CLT)
""")
