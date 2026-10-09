"""Janela (popup) com os avisos importantes: estoque crítico/acabou, vencidos, vencendo e aplicações irregulares."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from . import avisos
from . import db
from . import ui
from .utils import fmt_qtd


def coletar() -> dict[str, pd.DataFrame]:
    estoque = avisos.produtos_acabando()
    estoque = estoque[estoque["situacao"].isin([avisos.ACABOU, avisos.CRITICO])]
    val = avisos.validades_criticas(30)
    val = val.assign(Situação=[ui.status_validade(v, o) for v, o in zip(val["validade"], val["validade_obs"])])
    vencidos = val[val["Situação"] == "🔴 Vencido"]
    vencendo = val[val["Situação"] != "🔴 Vencido"]
    apl = avisos.aplicacoes_com_alerta()
    if not apl.empty:
        apl = apl[apl["alerta"].str.startswith(("⛔", "🚷"))]
    return {"estoque": estoque, "vencidos": vencidos, "vencendo": vencendo, "aplicacao": apl}


def tem_algo(dados: dict[str, pd.DataFrame]) -> bool:
    return any(len(df) for df in dados.values())


def ja_viu_hoje(uid: int) -> bool:
    return db.escalar("SELECT valor FROM configuracoes WHERE chave = ?", (f"popup_visto_{uid}",)) == \
        date.today().isoformat()


def marcar_visto(uid: int):
    with db.transacao() as con:  # sem auditoria: é só "já mostrei hoje"
        con.execute("INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
                    "ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                    (f"popup_visto_{uid}", date.today().isoformat()))


def _lista(df: pd.DataFrame, linhas: list[str], limite: int = 6):
    for t in linhas[:limite]:
        st.markdown(f"- {t}")
    if len(df) > limite:
        st.caption(f"…e mais {len(df) - limite}.")


@st.dialog("🔔 Avisos importantes", width="large")
def mostrar(dados: dict[str, pd.DataFrame]):
    est, venc, vcd, apl = dados["estoque"], dados["vencidos"], dados["vencendo"], dados["aplicacao"]
    c = st.columns(4)
    c[0].metric("🔴 Estoque crítico / acabou", len(est))
    c[1].metric("⛔ Vencidos com saldo", len(venc))
    c[2].metric("⏰ Vencem em 30 dias", len(vcd))
    c[3].metric("🚷 Carência / reentrada", len(apl))

    if len(est):
        st.error("**Estoque crítico ou acabou**", icon="📉")
        _lista(est, [f"**{r.produto}** — {r.situacao.split(' ', 1)[1].lower()}: saldo {fmt_qtd(r.saldo, r.unidade)}"
                     + (f", sugestão de compra {fmt_qtd(r.sugestao_compra, r.unidade)}" if r.sugestao_compra else "")
                     for r in est.itertuples()])
    if len(venc):
        st.error("**Produtos vencidos ainda em estoque**", icon="⛔")
        _lista(venc, [f"**{r.produto}** em {r.local} — {fmt_qtd(r.saldo, r.unidade)}"
                      + (f", venceu em {r.validade:%d/%m/%Y}" if pd.notna(r.validade) else "")
                      for r in venc.itertuples()])
    if len(vcd):
        st.warning("**Vencem nos próximos 30 dias**", icon="⏰")
        _lista(vcd, [f"**{r.produto}** em {r.local} — vence em {r.validade:%d/%m/%Y} "
                     f"({(r.validade.date() - date.today()).days} dias) · {fmt_qtd(r.saldo, r.unidade)}"
                     for r in vcd.sort_values("validade").itertuples()])
    if len(apl):
        st.warning("**Aplicações com restrição**", icon="🚷")
        _lista(apl, [f"{r.alerta} — **{r.produto}**" + (f" na fazenda {r.fazenda}" if r.fazenda else "")
                     for r in apl.itertuples()])

    st.divider()
    c1, c2 = st.columns(2)
    if c1.button("Ver todos os avisos", type="primary", use_container_width=True, key="popup_ver"):
        st.session_state["_ir_para_avisos"] = True
        st.rerun()
    if c2.button("Fechar", use_container_width=True, key="popup_fechar"):
        st.rerun()
    st.caption("Esta janela aparece ao entrar no sistema (uma vez por dia). Para abrir de novo, use 🔔 no menu.")
