# -*- coding: utf-8 -*-
"""
utils/quota_social.py
=====================
Quota PCD e Jovem Aprendiz — rastreia % obrigatório por porte da empresa
e alerta quando abaixo do mínimo legal (Lei 8.213/91 + Lei 10.097/00).
"""
from __future__ import annotations

import logging
from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)

# Lei 8.213/91 — Art. 93: cotas PCD por nº empregados
_COTAS_PCD = [
    (200,   0.02),   # 100–200: 2%
    (500,   0.03),   # 201–500: 3%
    (1000,  0.04),   # 501–1000: 4%
    (float("inf"), 0.05),  # >1000: 5%
]

# Lei 10.097/00 — Aprendiz: 5% a 15% de cada função regulamentada
_QUOTA_APRENDIZ_MIN = 0.05
_QUOTA_APRENDIZ_MAX = 0.15
_QUOTA_APRENDIZ_REF = 0.05  # mínimo prático adotado


def _pct_pcd_obrigatorio(headcount: int) -> float:
    if headcount < 100:
        return 0.0
    for teto, pct in _COTAS_PCD:
        if headcount <= teto:
            return pct
    return 0.05


def calcular_quotas() -> dict:
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT nome, pcd, tipo_cota, cargo, equipe, status
                   FROM funcionarios WHERE status = 'Ativo'""",
                conn,
            )
    except Exception as e:
        logger.error("calcular_quotas: %s", e)
        return {}

    headcount = len(df)
    pct_pcd   = _pct_pcd_obrigatorio(headcount)
    cotas_pcd = int(headcount * pct_pcd)
    cotas_aprendiz = max(1, int(headcount * _QUOTA_APRENDIZ_REF)) if headcount >= 7 else 0

    pcd_atual       = int(df.get("pcd", pd.Series([])).fillna(0).astype(bool).sum()) if "pcd" in df.columns else 0
    aprendiz_atual  = int((df.get("tipo_cota", pd.Series([])) == "aprendiz").sum()) if "tipo_cota" in df.columns else 0

    return {
        "headcount": headcount,
        "pct_pcd_legal": pct_pcd,
        "cota_pcd_obrig": cotas_pcd,
        "pcd_atual": pcd_atual,
        "deficit_pcd": max(0, cotas_pcd - pcd_atual),
        "cota_aprendiz_obrig": cotas_aprendiz,
        "aprendiz_atual": aprendiz_atual,
        "deficit_aprendiz": max(0, cotas_aprendiz - aprendiz_atual),
        "conforme_pcd": pcd_atual >= cotas_pcd,
        "conforme_aprendiz": aprendiz_atual >= cotas_aprendiz,
    }


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_quota_social() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Cotas Sociais — PCD e Aprendiz",
        subtitulo="Monitora conformidade com Lei 8.213/91 (PCD) e Lei 10.097/00 (Jovem Aprendiz).",
        icone="♿",
    )

    dados = calcular_quotas()

    if not dados:
        st.info("Sem dados de funcionários.")
        return

    hc = dados["headcount"]
    st.markdown(f"**Headcount ativo:** {hc} funcionários")
    if hc < 100:
        st.info(f"ℹ️ Empresa com {hc} funcionários — cota PCD não obrigatória (mínimo 100).")
    if hc < 7:
        st.info("ℹ️ Empresa com menos de 7 funcionários — cota de aprendiz não obrigatória.")

    # ── PCD ───────────────────────────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### ♿ Cota PCD — Lei 8.213/91 Art. 93")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("📊 % Legal",        f"{num_br(dados['pct_pcd_legal']*100, '.0f')}%")
    k2.metric("✅ Cotas obrig.",   dados["cota_pcd_obrig"])
    k3.metric("👤 PCD ativos",     dados["pcd_atual"])
    status_pcd = "✅ CONFORME" if dados["conforme_pcd"] else f"❌ DÉFICIT: {dados['deficit_pcd']} vaga(s)"
    k4.metric("Status",            status_pcd)

    if not dados["conforme_pcd"]:
        st.error(
            f"⚠️ A empresa está em **não conformidade** com a Lei 8.213/91. "
            f"Necessita contratar mais {dados['deficit_pcd']} PCD(s). "
            f"Multa: art. 133 da Lei 8.213/91."
        )
    else:
        st.success("✅ Cota PCD em conformidade.")

    # ── Aprendiz ──────────────────────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 👨‍🎓 Jovem Aprendiz — Lei 10.097/00")
    j1, j2, j3, j4 = st.columns(4)
    j1.metric("📊 % Mínimo",       f"{num_br(_QUOTA_APRENDIZ_REF*100, '.0f')}%")
    j2.metric("✅ Vagas obrig.",   dados["cota_aprendiz_obrig"])
    j3.metric("👤 Aprendizes",     dados["aprendiz_atual"])
    status_ap = "✅ CONFORME" if dados["conforme_aprendiz"] else f"❌ DÉFICIT: {dados['deficit_aprendiz']}"
    j4.metric("Status",            status_ap)

    if not dados["conforme_aprendiz"]:
        st.error(
            f"⚠️ Déficit de {dados['deficit_aprendiz']} aprendiz(es). "
            f"Multa de 1 a 3 salários mínimos por vaga descumprida (Portaria MTE 723/2012)."
        )
    else:
        st.success("✅ Cota de aprendiz em conformidade.")

    # ── Instrução de cadastro ─────────────────────────────────────────────────
    st.divider()
    with st.expander("ℹ️ Como registrar PCD e Aprendizes no sistema"):
        st.markdown("""
        **PCD:** No cadastro do funcionário, marque o campo **"É PCD"** e informe o CID ou tipo de deficiência.

        **Aprendiz:** No cadastro, selecione **"Tipo de Cota" = "Aprendiz"**.
        O sistema contabilizará automaticamente neste painel.

        Os campos `pcd` e `tipo_cota` precisam estar preenchidos na tabela `funcionarios`
        (adicionados pela migração 4.0).
        """)
