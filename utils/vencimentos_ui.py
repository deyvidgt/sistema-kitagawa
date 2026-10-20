# -*- coding: utf-8 -*-
"""vencimentos_ui.py — Tela 📅 Vencimentos (lógica em vencimentos.py)."""
from __future__ import annotations

import urllib.parse
from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils import vencimentos as _v
except ImportError:
    import vencimentos as _v

try:
    from utils.ui_estilo import cabecalho_pagina
except ImportError:
    from ui_estilo import cabecalho_pagina

_ICONE_NIVEL = {"vencido": "🔴 Vencido", "critico": f"🟠 Até {_v.CRITICO_DIAS} dias", "atencao": "🟡 Atenção"}


@st.cache_data(ttl=300, show_spinner=False)
def _dados_cached(janela: int, hoje_iso: str) -> dict:
    return _v.listar_vencimentos(janela, date.fromisoformat(hoje_iso))


def _link_wa(tel: str, texto: str) -> str:
    d = "".join(c for c in (tel or "") if c.isdigit())
    if d and not d.startswith("55"):
        d = "55" + d
    return f"https://wa.me/{d}?text={urllib.parse.quote(texto)}" if d else ""


def _secao_aviso_semanal(dados: dict) -> None:
    st.markdown("**📲 Aviso semanal no WhatsApp do gestor**")
    ativo = _v._cfg_get(_v.CHAVE_ATIVO, "0") == "1"
    tel = _v._cfg_get(_v.CHAVE_TEL_GESTOR, "")
    try:
        dia = int(_v._cfg_get(_v.CHAVE_DIA_SEMANA, "0"))
    except ValueError:
        dia = 0
    c1, c2, c3 = st.columns([1, 1, 2])
    novo_ativo = c1.toggle("Enviar toda semana", value=ativo, key="venc_wha_ativo")
    novo_dia = c2.selectbox("Dia", range(7), index=min(max(dia, 0), 6),
                            format_func=lambda i: _v.DIAS_SEMANA[i], key="venc_wha_dia")
    novo_tel = c3.text_input("Telefone do gestor (com DDD)", value=tel, key="venc_wha_tel",
                             help="O mesmo número do aviso de férias.")
    if st.button("💾 Salvar aviso", key="venc_wha_salvar",
                 disabled=(novo_ativo, novo_dia, novo_tel.strip()) == (ativo, dia, tel)):
        ok = all((_v._cfg_set(_v.CHAVE_ATIVO, "1" if novo_ativo else "0"),
                  _v._cfg_set(_v.CHAVE_DIA_SEMANA, str(novo_dia)),
                  _v._cfg_set(_v.CHAVE_TEL_GESTOR, novo_tel.strip())))
        if ok:
            st.success("✅ Aviso salvo.")
            st.rerun()
        else:
            st.error("❌ Falha ao salvar.")
    st.caption(
        "O resumo sai pela API oficial do WhatsApp (configurada na tela 💬 WhatsApp) quando "
        "alguém abre o sistema a partir do dia escolhido, uma vez por semana. A Meta só entrega "
        "mensagem de texto se o gestor tiver escrito para o número da empresa nas últimas 24 h — "
        "se não chegar, use o botão abaixo."
    )

    texto = _v.montar_resumo(dados)
    b1, b2 = st.columns(2)
    link = _link_wa(novo_tel or tel, texto)
    if link:
        b1.link_button("💬 Abrir resumo no WhatsApp", link, width="stretch")
    else:
        b1.button("💬 Abrir resumo no WhatsApp", disabled=True, width="stretch",
                  key="venc_wha_link_off", help="Informe o telefone do gestor.")
    if b2.button("🤖 Enviar agora pela API", key="venc_wha_api", width="stretch",
                 disabled=not (novo_tel or tel)):
        res = _v.enviar_resumo(novo_tel or tel, texto)
        (st.success if res.get("ok") else st.error)(
            "✅ Resumo enviado." if res.get("ok") else f"❌ Não enviado: {res.get('detalhe')}"
        )
    with st.expander("Ver o texto do resumo"):
        st.code(texto, language=None)


def aba_vencimentos() -> None:
    cabecalho_pagina(
        "Vencimentos",
        subtitulo="ASO, cursos NR, CNH, contrato de experiência, EPI e documentos num lugar só.",
        icone="📅",
    )
    c1, c2 = st.columns([1, 3])
    janela = c1.selectbox("Mostrar o que vence em até", [15, 30, 60, 90, 180], index=2,
                          format_func=lambda d: f"{d} dias", key="venc_janela")
    if c2.button("🔄 Atualizar", key="venc_atualizar"):
        _dados_cached.clear()

    dados = _dados_cached(int(janela), date.today().isoformat())
    itens = dados["itens"]
    if dados["falhas"]:
        st.warning(f"⚠️ Não foi possível ler: {', '.join(dados['falhas'])}. A lista abaixo está incompleta.")

    vencidos = sum(1 for i in itens if i["nivel"] == "vencido")
    criticos = sum(1 for i in itens if i["nivel"] == "critico")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("🔴 Vencidos", vencidos)
    k2.metric(f"🟠 Até {_v.CRITICO_DIAS} dias", criticos)
    k3.metric(f"🟡 Até {janela} dias", len(itens) - vencidos - criticos)
    k4.metric("⚠️ Sem ASO registrado", dados["sem_aso"])

    if not itens:
        st.success(f"✅ Nada vencido nem vencendo nos próximos {janela} dias.")
    else:
        df = pd.DataFrame(itens)
        f1, f2, f3 = st.columns([2, 2, 3])
        tipos = f1.multiselect("Tipo", [t for t in _v.TIPOS if t in set(df["tipo"])], key="venc_f_tipo", placeholder="Todos os tipos")
        niveis = f2.multiselect("Situação", list(_ICONE_NIVEL), format_func=_ICONE_NIVEL.get,
                                key="venc_f_nivel", placeholder="Todas")
        busca = f3.text_input("Funcionário", placeholder="Buscar pelo nome", key="venc_f_busca")
        if tipos:
            df = df[df["tipo"].isin(tipos)]
        if niveis:
            df = df[df["nivel"].isin(niveis)]
        if busca.strip():
            df = df[df["funcionario"].str.contains(busca.strip(), case=False, na=False, regex=False)]

        vis = pd.DataFrame({
            "Situação": df["nivel"].map(_ICONE_NIVEL),
            "Tipo": df["tipo"],
            "Funcionário": df["funcionario"],
            "O quê": df["descricao"],
            "Vencimento": pd.to_datetime(df["vencimento"]).dt.strftime("%d/%m/%Y"),
            "Dias": df["dias"],
        })
        st.dataframe(vis, hide_index=True, width="stretch",
                     column_config={"Dias": st.column_config.NumberColumn(
                         help="Negativo = dias desde que venceu")})
        st.caption(f"{len(vis)} de {len(itens)} item(ns). Para resolver, abra a tela de origem "
                   "(Atestados/ASO, Cursos NR, CNH, Funcionários, EPI ou Arquivo Digital).")

    st.divider()
    _secao_aviso_semanal(dados)
