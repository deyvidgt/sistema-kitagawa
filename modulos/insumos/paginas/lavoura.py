"""🌾 Lavoura: chuvas por fazenda, colheita, aplicações aéreas, chegadas a granel e prazo do foliar."""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .. import auth
from .. import db
from .. import lancamentos
from .. import lavoura
from .. import ui
from ..utils import fmt_qtd

_br = ui.num_br
_cartoes = ui.cartoes

SECOES = {"chuvas": "🌧️ Chuvas", "colheita": "🚜 Colheita", "aereas": "🛩️ Aplicações aéreas",
          "granel": "🚛 Chegadas a granel", "foliar": "🍃 Foliar"}
MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
DATA = st.column_config.DateColumn("Data", format="DD/MM/YYYY")


def _versao(nome: str) -> int:
    """Número que muda a cada lançamento salvo, para limpar os campos."""
    return st.session_state.setdefault(f"v_lav_{nome}", 0)


def _limpar(nome: str, msg: str):
    st.session_state[f"v_lav_{nome}"] = _versao(nome) + 1
    ui.ok_e_recarregar(msg)


def _filtros(key: str) -> tuple:
    """Período (padrão: ano atual) e fazendas."""
    c1, c2 = st.columns([2, 3])
    hoje = date.today()
    periodo = c1.date_input("Período", (date(hoje.year, 1, 1), hoje), format="DD/MM/YYYY", key=f"{key}_per")
    inicio, fim = (tuple(periodo) + (None, None))[:2] if isinstance(periodo, (tuple, list)) else (periodo, None)
    faz = db.fazendas(False)
    mapa = dict(zip(faz["id"].astype(int), faz["nome"]))
    ids = c2.multiselect("Fazendas", list(mapa), format_func=mapa.get, placeholder="Todas", key=f"{key}_faz")
    return inicio, fim, ids


def _fazenda(con, escolha) -> int | None:
    return ui.resolver_cadastro(con, "fazendas", *escolha)


# fragmento: clicar numa linha / marcar a confirmação roda só este bloco, sem recarregar a tela e o menu
@st.fragment
def _lista_com_acoes(df: pd.DataFrame, tabela: str, key: str, colunas: list, config: dict):
    """Tabela onde se clica numa linha para corrigi-la (✏️ Editar) ou excluí-la (com confirmação)."""
    sel = ui.tabela_selecionavel(df.reset_index(drop=True), key, colunas, config, altura=320)
    if sel is None:
        st.caption("👆 Clique numa linha para editar ou excluir.")
        return
    registro = sel.to_dict()
    st.markdown(f"Selecionado: **{registro['fazenda']}** em **{pd.Timestamp(registro['data']):%d/%m/%Y}**")
    c1, c2, c3 = st.columns([1, 1, 3])
    if c1.button("✏️ Editar", key=f"{key}_editar", width="stretch"):
        _EDITAR[tabela](registro)
    confirmar = c3.checkbox("Confirmar exclusão (permanente, não pode ser desfeita)",
                            key=f"{key}_conf_{int(registro['id'])}")
    if c2.button("🗑️ Excluir", key=f"{key}_excluir", type="secondary", width="stretch", disabled=not confirmar):
        lavoura.excluir(tabela, int(registro["id"]))
        st.session_state.pop(key, None)  # a marcação é pela posição: cairia no registro seguinte
        ui.ok_e_recarregar("Registro excluído.")


def _mapa_fazendas(atual=None) -> dict:
    """Fazendas ativas + a do registro (mesmo se desativada depois)."""
    faz = db.fazendas(False)
    faz = faz[(faz["ativo"] == 1) | (faz["id"] == atual)]
    return dict(zip(faz["id"].astype(int), faz["nome"]))


def _campo_fazenda(atual) -> int:
    mapa = _mapa_fazendas(atual)
    chaves = list(mapa)
    return st.selectbox("Fazenda", chaves, format_func=mapa.get,
                        index=chaves.index(int(atual)) if int(atual) in chaves else 0)


def _salvar_correcao(tabela: str, registro: dict, campos: dict):
    try:
        lavoura.atualizar(tabela, int(registro["id"]), campos)
    except ValueError as e:
        st.error(str(e))
        return
    ui.ok_e_recarregar("Registro corrigido.")


def _num(v) -> float:
    return 0.0 if v is None or pd.isna(v) else float(v)


def _txt(v) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)


@st.dialog("✏️ Corrigir chuva")
def _editar_chuva(r: dict):
    with st.form("lav_ed_chuva"):
        c1, c2 = st.columns(2)
        dia = c1.date_input("Dia", pd.Timestamp(r["data"]).date(), format="DD/MM/YYYY")
        mm = c2.number_input("mm", min_value=0.0, step=0.5, format="%.1f", value=_num(r["milimetros"]))
        fazenda = _campo_fazenda(r["fazenda_id"])
        obs = st.text_input("Observação", _txt(r.get("observacao")))
        if st.form_submit_button("💾 Salvar correção", type="primary", width="stretch"):
            _salvar_correcao("chuvas", r, {"data": dia, "fazenda_id": fazenda, "milimetros": mm, "observacao": obs})


@st.dialog("✏️ Corrigir colheita", width="large")
def _editar_colheita(r: dict):
    with st.form("lav_ed_colheita"):
        c1, c2 = st.columns(2)
        dia = c1.date_input("Data", pd.Timestamp(r["data"]).date(), format="DD/MM/YYYY")
        frente = c2.text_input("Frente", _txt(r.get("frente")))
        fazenda = _campo_fazenda(r["fazenda_id"])
        c1, c2, c3 = st.columns(3)
        ton = c1.number_input("Toneladas colhidas", min_value=0.0, step=1.0, format="%.2f", value=_num(r["toneladas"]))
        atr = c2.number_input("ATR (kg/t)", min_value=0.0, step=1.0, format="%.1f", value=_num(r.get("atr")),
                              help="0 = ainda sem resultado da usina.")
        ar = c3.number_input("AR (%)", min_value=0.0, step=0.01, format="%.2f", value=_num(r.get("ar")))
        obs = st.text_input("Observação", _txt(r.get("observacao")))
        if st.form_submit_button("💾 Salvar correção", type="primary", width="stretch"):
            _salvar_correcao("colheitas", r, {"data": dia, "fazenda_id": fazenda, "frente": frente, "toneladas": ton,
                                              "atr": atr or None, "ar": ar or None, "observacao": obs})


@st.dialog("✏️ Corrigir aplicação aérea", width="large")
def _editar_aerea(r: dict):
    with st.form("lav_ed_aerea"):
        c1, c2, c3 = st.columns(3)
        dia = c1.date_input("Data", pd.Timestamp(r["data"]).date(), format="DD/MM/YYYY")
        meio = c2.selectbox("Meio", lavoura.MEIOS,
                            index=lavoura.MEIOS.index(r["meio"]) if r.get("meio") in lavoura.MEIOS else 0)
        opcoes = lavoura.FINALIDADES + ([r["finalidade"]] if r.get("finalidade") and
                                        r["finalidade"] not in lavoura.FINALIDADES else [])
        finalidade = c3.selectbox("Finalidade", opcoes,
                                  index=opcoes.index(r["finalidade"]) if r.get("finalidade") in opcoes else 0)
        fazenda = _campo_fazenda(r["fazenda_id"])
        c1, c2, c3 = st.columns([1, 3, 2])
        area = c1.number_input("Área (ha)", min_value=0.0, step=1.0, format="%.2f", value=_num(r.get("area_ha")))
        produtos = c2.text_input("Produtos e doses", _txt(r.get("produtos")))
        prestador = c3.text_input("Prestador / piloto", _txt(r.get("prestador")))
        obs = st.text_input("Observação", _txt(r.get("observacao")))
        if st.form_submit_button("💾 Salvar correção", type="primary", width="stretch"):
            _salvar_correcao("aplicacoes_aereas", r, {"data": dia, "fazenda_id": fazenda, "meio": meio,
                                                      "finalidade": finalidade, "area_ha": area or None,
                                                      "produtos": produtos, "prestador": prestador, "observacao": obs})


_EDITAR = {"chuvas": _editar_chuva, "colheitas": _editar_colheita, "aplicacoes_aereas": _editar_aerea}


def _nova_fazenda(prefixo: str):
    """➕ Nova fazenda sem sair da Lavoura (o mesmo botão aparece no topo e nas Chuvas)."""
    with st.popover("➕ Nova fazenda", width="stretch"):
        nome = st.text_input("Nome da fazenda", key=f"{prefixo}_nova_faz")
        if st.button("Cadastrar", type="primary", key=f"{prefixo}_nova_faz_ok"):
            try:
                db.salvar_simples("fazendas", nome)
            except ValueError as e:
                st.error(str(e))
            else:
                ui.ok_e_recarregar(f"Fazenda '{nome.strip().upper()}' cadastrada.")


def _gerenciar_fazendas(prefixo: str, coluna=st):
    """Atalho para renomear, desativar ou juntar fazendas (🌱 Insumos Agrícolas → 🗂️ Cadastros)."""
    if coluna.button("🗂️ Gerenciar fazendas", key=f"{prefixo}_ger_faz", width="stretch",
                     help="Renomear, desativar ou juntar fazendas duplicadas (🌱 Insumos Agrícolas → 🗂️ Cadastros)"):
        st.session_state["_navegar_para_aba"] = "Insumos Agrícolas"
        st.session_state["_ins_pagina"] = "cadastros"
        st.session_state["aba_cadastros_ativa"] = "🌾 Fazendas"
        st.rerun()


def pagina():
    c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
    c1.title("🌾 Lavoura")
    with c2:
        _nova_fazenda("lav_topo")
    ui.mensagem_pendente()
    secoes = dict(SECOES)
    if auth.eh_admin():
        secoes["importar"] = "📥 Importar histórico"
    if st.session_state.get("_ins_lavoura") not in secoes:  # 1ª vez, ou "importar" de quem não é mais admin
        st.session_state["_ins_lavoura"] = "chuvas"
    # Não é st.tabs: ele consultaria o banco de todas as seções a cada clique.
    secao = st.segmented_control("Seção", list(secoes), format_func=secoes.get, required=True,
                                 key="_ins_lavoura", label_visibility="collapsed")
    {"chuvas": _chuvas, "colheita": _colheita, "aereas": _aereas, "granel": _granel, "foliar": _foliar,
     "importar": _importar}[secao]()


def _importar():
    from . import importacao_lavoura
    importacao_lavoura.secao()


# ---------------------------------------------------------------- chuvas

def _chuvas():
    st.subheader("🌧️ Chuvas por fazenda")
    with st.expander("➕ Lançar chuva do dia", expanded=True):
        _lancar_chuvas()

    inicio, fim, ids = _filtros("chv")
    df = lavoura.chuvas(inicio, fim, ids)
    if df.empty:
        st.info("Nenhuma chuva registrada no período.")
        return
    df["mes"] = df["data"].dt.to_period("M")
    mensal = df.pivot_table(index="fazenda", columns="mes", values="milimetros", aggfunc="sum", fill_value=0)
    mensal.columns = [f"{MESES[p.month - 1]}/{p.year % 100:02d}" for p in mensal.columns]
    mensal["Total"] = mensal.sum(axis=1)
    mensal = mensal.sort_values("Total", ascending=False)
    historico = _historico_mensal(df, len(mensal))

    pico = historico.loc[historico["mm"].idxmax()]
    _cartoes([
        (_mm(mensal["Total"].mean()), f"mm no período · média de {len(mensal)} fazenda(s)"),
        (_mm(mensal["Total"].mean() / len(historico)), "média mensal"),
        (f"{pico['Mês']} ({_mm(pico['mm'])})", "mês mais chuvoso"),
        (str(len(df)), f"leituras registradas · {df['data'].nunique()} dia(s)"),
    ])
    _grafico_chuva(historico)

    st.markdown("**📋 Histórico mensal completo**")
    tabela = historico.iloc[::-1].assign(mm=historico["mm"].map(_mm), media=historico["media"].map(_mm))
    st.dataframe(tabela[["Mês", "mm", "media", "com_chuva", "leituras"]], hide_index=True,
                 width="stretch", column_config={  # texto com vírgula decimal, igual aos cartões
                     "mm": st.column_config.TextColumn("Total (mm)", help="Média das fazendas no mês"),
                     "media": st.column_config.TextColumn("Média/leitura", help="mm ÷ leituras com chuva"),
                     "com_chuva": "Leituras c/ chuva", "leituras": "Total de leituras"})

    st.markdown("**Milímetros por fazenda e mês**")
    st.dataframe(mensal, width="stretch", column_config={col: st.column_config.NumberColumn(col, format="%.0f")
                                                        for col in mensal.columns})

    st.markdown("**Leituras por dia**")
    _lista_com_acoes(df, "chuvas", "chv_tab", ["data", "fazenda", "milimetros", "observacao", "origem", "usuario"],
                        {"data": DATA, "fazenda": "Fazenda", "milimetros": st.column_config.NumberColumn("mm"),
                         "observacao": "Observação", "origem": "Origem", "usuario": "Lançado por"})
    ui.botao_excel({"Chuvas por mês": mensal.reset_index(),
                    "Chuvas por dia": df[["data", "fazenda", "milimetros", "observacao"]]},
                   "chuvas_kitagawa", key="exp_chuvas")


def _mm(v: float) -> str:
    return _br(v) + " mm"


def _ou_traco(v, casas: int, sufixo: str = "") -> str:
    """ATR/AR podem faltar (usina ainda sem resultado)."""
    return "—" if v is None or pd.isna(v) else _br(v, casas) + sufixo


def _historico_mensal(df: pd.DataFrame, n_fazendas: int) -> pd.DataFrame:
    """Uma linha por mês (do mais antigo ao mais novo). mm = média das fazendas, como o cartão do período."""
    g = df.groupby("mes")["milimetros"].agg(soma="sum", com=lambda s: int((s > 0).sum()), leituras="size")
    return pd.DataFrame({
        "Mês": [f"{MESES[p.month - 1]}/{p.year}" for p in g.index],
        # arredonda uma vez só: cartão, tabela e gráfico mostram o mesmo número
        "mm": (g["soma"] / n_fazendas).round(1).to_numpy(),
        "media": (g["soma"] / g["com"].where(g["com"] > 0)).fillna(0).round(1).to_numpy(),
        "com_chuva": [f"{c} de {t}" for c, t in zip(g["com"], g["leituras"])],
        "leituras": g["leituras"].to_numpy(),
    })


def _grafico_chuva(historico: pd.DataFrame):
    """Barras = mm do mês (mais escura quanto mais choveu); linha = média por leitura com chuva."""
    fig = go.Figure()
    fig.add_bar(x=historico["Mês"], y=historico["mm"], name="Total mm",
                marker=dict(color=historico["mm"], colorscale=[[0, "#90caf9"], [1, "#1565c0"]]),
                hovertemplate="%{x}: %{y:.1f} mm<extra></extra>")
    fig.add_scatter(x=historico["Mês"], y=historico["media"], name="Média/leitura", mode="lines+markers",
                    line=dict(color="#2e7d32", shape="spline"), marker=dict(size=8),
                    hovertemplate="%{x}: %{y:.1f} mm por leitura<extra></extra>")
    fig.update_layout(separators=",.", height=340, margin=dict(t=30, b=10, l=10, r=10),
                      legend=dict(orientation="h", y=1.12, x=0.5, xanchor="center"),
                      yaxis=dict(title="mm", ticksuffix=" mm"))
    st.plotly_chart(fig, width="stretch")


def _rotulo_mes(p) -> str:
    return f"{MESES[p.month - 1]}/{p.year}"


def _qtd(v: float, un: str) -> str:
    return f"{_br(v, 0 if abs(v) >= 100 else 2)} {un}".strip()


def _grafico_empilhado(meses, series: dict, un: str, cores: dict | None = None, paleta: list | None = None):
    """Barras por mês empilhadas por categoria (meio da aplicação, produto da chegada)."""
    fig = go.Figure()
    for nome, valores in series.items():
        fig.add_bar(x=list(meses), y=valores, name=nome, marker_color=(cores or {}).get(nome),
                    hovertemplate=f"%{{x}} · {nome}: %{{y:,.1f}} {un}<extra></extra>")
    fig.update_layout(barmode="stack", separators=",.", height=340, margin=dict(t=30, b=10, l=10, r=10),
                      showlegend=True, colorway=paleta,  # legenda mesmo com uma série: diz qual produto é
                      legend=dict(orientation="h", y=1.12, x=0.5, xanchor="center", traceorder="normal"),
                      yaxis=dict(title=un, ticksuffix=f" {un}", tickformat=",.0f"))
    st.plotly_chart(fig, width="stretch")


def _grafico_colheita(mensal: pd.DataFrame):
    """Barras = toneladas do mês; linha = ATR médio (eixo da direita, unidade diferente)."""
    fig = go.Figure()
    fig.add_bar(x=mensal["Mês"], y=mensal["toneladas"], name="Toneladas",
                marker=dict(color=mensal["toneladas"], colorscale=[[0, "#a5d6a7"], [1, "#2e7d32"]]),
                hovertemplate="%{x}: %{y:,.0f} t<extra></extra>")
    fig.add_scatter(x=mensal["Mês"], y=mensal["atr_medio"], name="ATR médio (kg/t)", mode="lines+markers",
                    yaxis="y2", line=dict(color="#ef6c00", shape="spline"), marker=dict(size=8),
                    hovertemplate="%{x}: ATR %{y:.1f} kg/t<extra></extra>")
    fig.update_layout(separators=",.", height=340, margin=dict(t=30, b=10, l=10, r=10),
                      legend=dict(orientation="h", y=1.12, x=0.5, xanchor="center"),
                      yaxis=dict(title="toneladas", ticksuffix=" t", tickformat=",.0f"),
                      # a partir do zero: senão 155→158 kg/t parece uma subida enorme
                      yaxis2=dict(title="ATR (kg/t)", overlaying="y", side="right", showgrid=False,
                                  rangemode="tozero", tickformat=".0f"))
    st.plotly_chart(fig, width="stretch")


def _lancar_chuvas():
    """O dia e uma grade com todas as fazendas, como na planilha. Só as linhas preenchidas são gravadas."""
    v = _versao("chuva")
    c1, c2, c3 = st.columns([2, 1, 1.3], vertical_alignment="bottom")
    dia = c1.date_input("Dia da chuva", date.today(), format="DD/MM/YYYY", key=f"chv_dia_{v}")
    with c2:
        _nova_fazenda("lav_chuva")
    _gerenciar_fazendas("lav_chuva", c3)
    faz = db.fazendas()
    if faz.empty:
        st.info("Cadastre as fazendas em 🗂️ Cadastros.")
        return
    lidas = lavoura.chuvas(dia, dia)
    ja = dict(zip(lidas["fazenda_id"].astype(int), lidas["milimetros"].astype(float)))
    grade = pd.DataFrame({"Fazenda": faz["nome"].to_numpy(),
                          "mm": [ja.get(int(i)) for i in faz["id"]]}).astype({"mm": "float"})
    editado = st.data_editor(grade, hide_index=True, width="stretch", key=f"chv_grade_{v}_{dia}",
                             disabled=["Fazenda"], height=min(38 + 35 * len(grade), 420), placeholder="",
                             column_config={"mm": st.column_config.NumberColumn("mm", min_value=0.0, step=0.5,
                                                                                format="%.1f")})
    st.caption("Deixe em branco as fazendas sem leitura. Um dia já lançado é corrigido com o novo valor. "
               "Para **✏️ editar** ou **🗑️ excluir** uma leitura, clique nela em *Leituras por dia*, "
               "mais abaixo.")
    if st.button("💾 Salvar chuvas do dia", type="primary", key=f"chv_salvar_{v}"):
        preenchidas = editado[editado["mm"].notna()]
        if preenchidas.empty:
            st.error("Preencha os milímetros de pelo menos uma fazenda.")
            return
        ids = dict(zip(faz["nome"], faz["id"].astype(int)))
        novas = corrigidas = 0
        with db.transacao() as con:
            for _, r in preenchidas.iterrows():
                _, nova = lavoura.gravar_chuva(con, dia, ids[r["Fazenda"]], float(r["mm"]))
                novas += nova
                corrigidas += not nova
        _limpar("chuva", f"Chuva de {dia:%d/%m/%Y}: {novas} leitura(s) nova(s)"
                + (f", {corrigidas} corrigida(s)." if corrigidas else "."))


# ---------------------------------------------------------------- colheita

def _colheita():
    st.subheader("🚜 Colheita")
    with st.expander("➕ Lançar colheita do dia", expanded=False):
        v = _versao("colheita")
        c1, c2, c3 = st.columns(3)
        dia = c1.date_input("Data", date.today(), format="DD/MM/YYYY", key=f"col_dia_{v}")
        with c2:
            fazenda = ui.escolher_com_cadastro("Fazenda", "fazendas", f"col_faz_{v}", obrigatorio=True)
        frente = c3.text_input("Frente", key=f"col_frente_{v}", placeholder="Ex.: FRENTE 67")
        c1, c2, c3 = st.columns(3)
        ton = c1.number_input("Toneladas colhidas *", min_value=0.0, step=1.0, format="%.2f", key=f"col_ton_{v}")
        atr = c2.number_input("ATR (kg/t)", min_value=0.0, step=1.0, format="%.1f", key=f"col_atr_{v}",
                              help="Deixe 0 se ainda não saiu o resultado da usina.")
        ar = c3.number_input("AR (%)", min_value=0.0, step=0.01, format="%.2f", key=f"col_ar_{v}")
        obs = st.text_input("Observação", key=f"col_obs_{v}")
        if st.button("💾 Salvar colheita", type="primary", key=f"col_salvar_{v}"):
            if fazenda == (None, None) or ton <= 0:
                st.error("Informe a fazenda e as toneladas colhidas.")
            else:
                with db.transacao() as con:
                    lavoura.gravar_colheita(con, dia, _fazenda(con, fazenda), ton, frente, atr or None, ar or None,
                                            obs)
                _limpar("colheita", f"Colheita de {dia:%d/%m/%Y} registrada: {fmt_qtd(ton, 't')}.")

    inicio, fim, ids = _filtros("col")
    df = lavoura.colheitas(inicio, fim, ids)
    if df.empty:
        st.info("Nenhuma colheita registrada no período.")
        return
    tudo = lavoura.resumo_colheita(df.assign(todas="Total"), "todas").iloc[0]
    df["mes"] = df["data"].dt.to_period("M")
    mensal = lavoura.resumo_colheita(df, "mes").sort_values("mes").reset_index(drop=True)
    mensal["Mês"] = [f"{MESES[p.month - 1]}/{p.year}" for p in mensal["mes"]]
    mensal["lancamentos"] = mensal["mes"].map(df.groupby("mes").size())

    pico = mensal.loc[mensal["toneladas"].idxmax()]
    _cartoes([
        (_br(tudo["toneladas"], 0) + " t", f"toneladas colhidas · {df['data'].nunique()} dia(s)"),
        (_ou_traco(tudo["atr_medio"], 1), "ATR médio (kg/t)"),
        (_ou_traco(tudo["ar_medio"], 2, "%"), "AR médio"),
        (f"{pico['Mês']} ({_br(pico['toneladas'], 0)} t)", "mês com mais colheita"),
    ], cor="#2e7d32")
    st.caption("ATR e AR médios são ponderados pelas toneladas, só dos dias com o resultado da usina.")
    _grafico_colheita(mensal)

    st.markdown("**📋 Histórico mensal completo**")
    tabela = mensal.iloc[::-1].assign(ton=mensal["toneladas"].map(lambda v: _br(v, 0) + " t"),
                                      atr=mensal["atr_medio"].map(lambda v: _ou_traco(v, 1)),
                                      ar=mensal["ar_medio"].map(lambda v: _ou_traco(v, 2, "%")))
    st.dataframe(tabela[["Mês", "ton", "atr", "ar", "dias", "lancamentos"]], hide_index=True, width="stretch",
                 column_config={"ton": "Toneladas", "atr": "ATR médio (kg/t)", "ar": "AR médio",
                                "dias": "Dias de colheita", "lancamentos": "Lançamentos"})

    cfg = {"toneladas": st.column_config.NumberColumn("Toneladas", format="%.0f"), "dias": "Dias",
           "atr_medio": st.column_config.NumberColumn("ATR médio", format="%.1f"),
           "ar_medio": st.column_config.NumberColumn("AR médio (%)", format="%.2f")}
    c1, c2 = st.columns(2)
    por_faz = lavoura.resumo_colheita(df, "fazenda")
    por_frente = lavoura.resumo_colheita(df, "frente")
    c1.markdown("**Por fazenda**")
    c1.dataframe(por_faz, hide_index=True, width="stretch", column_config={"fazenda": "Fazenda", **cfg})
    c2.markdown("**Por frente**")
    c2.dataframe(por_frente, hide_index=True, width="stretch", column_config={"frente": "Frente", **cfg})

    st.markdown("**Lançamentos**")
    _lista_com_acoes(df, "colheitas", "col_tab",
                        ["data", "fazenda", "frente", "toneladas", "atr", "ar", "observacao", "usuario"],
                        {"data": DATA, "fazenda": "Fazenda", "frente": "Frente",
                         "toneladas": st.column_config.NumberColumn("Toneladas", format="%.2f"),
                         "atr": st.column_config.NumberColumn("ATR", format="%.1f"),
                         "ar": st.column_config.NumberColumn("AR (%)", format="%.2f"),
                         "observacao": "Observação", "usuario": "Lançado por"})
    ui.botao_excel({"Colheita por fazenda": por_faz, "Colheita por frente": por_frente,
                    "Colheita por dia": df[["data", "fazenda", "frente", "toneladas", "atr", "ar", "observacao"]]},
                   "colheita_kitagawa", key="exp_colheita")


# ---------------------------------------------------------------- aplicações aéreas

def _aereas():
    st.subheader("🛩️ Aplicações aéreas (drone e avião)")
    with st.expander("➕ Lançar aplicação", expanded=False):
        v = _versao("aerea")
        c1, c2, c3, c4 = st.columns(4)
        dia = c1.date_input("Data", date.today(), format="DD/MM/YYYY", key=f"ae_dia_{v}")
        with c2:
            fazenda = ui.escolher_com_cadastro("Fazenda", "fazendas", f"ae_faz_{v}", obrigatorio=True)
        meio = c3.selectbox("Meio", lavoura.MEIOS, key=f"ae_meio_{v}")
        finalidade = c4.selectbox("Finalidade", lavoura.FINALIDADES, key=f"ae_fin_{v}")
        c1, c2, c3 = st.columns([1, 3, 2])
        area = c1.number_input("Área (ha)", min_value=0.0, step=1.0, format="%.2f", key=f"ae_area_{v}")
        produtos = c2.text_input("Produtos e doses", key=f"ae_prod_{v}",
                                 placeholder="Ex.: Triplex 1,05 L/ha + Lierite 0,5 mL")
        prestador = c3.text_input("Prestador / piloto", key=f"ae_prest_{v}")
        obs = st.text_input("Observação", key=f"ae_obs_{v}")
        if st.button("💾 Salvar aplicação", type="primary", key=f"ae_salvar_{v}"):
            if fazenda == (None, None):
                st.error("Informe a fazenda.")
            else:
                with db.transacao() as con:
                    lavoura.gravar_aplicacao(con, dia, _fazenda(con, fazenda), meio, finalidade, area or None,
                                             produtos, prestador, obs)
                _limpar("aerea", f"Aplicação de {dia:%d/%m/%Y} registrada.")

    inicio, fim, ids = _filtros("ae")
    df = lavoura.aplicacoes(inicio, fim, ids)
    if df.empty:
        st.info("Nenhuma aplicação aérea registrada no período.")
        return
    df["mes"] = df["data"].dt.to_period("M")
    df["_meio"] = df["meio"].fillna("Não informado")  # colunas auxiliares: a lista e a edição usam as originais
    df["_area"] = df["area_ha"].fillna(0)
    meios = [m for m in lavoura.MEIOS if (df["_meio"] == m).any()] + \
        sorted(set(df["_meio"]) - set(lavoura.MEIOS))
    mensal = (df.groupby("mes").agg(aplicacoes=("id", "count"), area_ha=("_area", "sum"),
                                    fazendas=("fazenda", "nunique")).reset_index())
    mensal["Mês"] = [_rotulo_mes(p) for p in mensal["mes"]]
    area_meio = df.pivot_table(index="mes", columns="_meio", values="_area", aggfunc="sum", fill_value=0)
    qtd_meio = df.pivot_table(index="mes", columns="_meio", values="id", aggfunc="count", fill_value=0)
    for m in meios:
        mensal[m] = mensal["mes"].map(qtd_meio[m]).astype(int)

    contagem = df["finalidade"].dropna().value_counts()
    comum = contagem[contagem == contagem.max()].index.tolist() if len(contagem) else []  # empate: mostra os dois
    _cartoes([
        (str(len(df)), f"aplicações · {df['data'].nunique()} dia(s)"),
        (_br(df["_area"].sum(), 0) + " ha", "área aplicada"),
        (" · ".join(f"{int((df['_meio'] == m).sum())} {m.lower()}" for m in meios), "por meio"),
        (" · ".join(comum[:2]) + (" …" if len(comum) > 2 else "") if comum else "—", "finalidade mais comum"),
    ], cor="#5e35b1")
    _grafico_empilhado(mensal["Mês"], {m: mensal["mes"].map(area_meio[m]).to_numpy() for m in meios}, "ha",
                       {"Drone": "#9575cd", "Avião": "#4527a0", "Não informado": "#9e9e9e"})

    st.markdown("**📋 Histórico mensal completo**")
    tabela = mensal.iloc[::-1].assign(area=mensal["area_ha"].map(lambda v: _br(v, 1) + " ha"))
    st.dataframe(tabela[["Mês", "aplicacoes", "area", *meios, "fazendas"]], hide_index=True, width="stretch",
                 column_config={"aplicacoes": "Aplicações", "area": "Área aplicada", "fazendas": "Fazendas"})

    st.markdown("**Por finalidade e meio**")
    resumo = (df.assign(finalidade=df["finalidade"].fillna("—"))
                .groupby(["finalidade", "meio"], as_index=False)
                .agg(aplicacoes=("id", "count"), area_ha=("area_ha", "sum"), fazendas=("fazenda", "nunique")))
    st.dataframe(resumo, hide_index=True, width="stretch",
                 column_config={"finalidade": "Finalidade", "meio": "Meio", "aplicacoes": "Aplicações",
                                "area_ha": st.column_config.NumberColumn("Área (ha)", format="%.1f"),
                                "fazendas": "Fazendas"})
    st.markdown("**Lançamentos**")
    _lista_com_acoes(df, "aplicacoes_aereas", "ae_tab",
                        ["data", "fazenda", "meio", "finalidade", "area_ha", "produtos", "prestador", "observacao",
                         "usuario"],
                        {"data": DATA, "fazenda": "Fazenda", "meio": "Meio", "finalidade": "Finalidade",
                         "area_ha": st.column_config.NumberColumn("Área (ha)", format="%.2f"),
                         "produtos": "Produtos e doses", "prestador": "Prestador", "observacao": "Observação",
                         "usuario": "Lançado por"})
    ui.botao_excel({"Aplicações aéreas": df[["data", "fazenda", "meio", "finalidade", "area_ha", "produtos",
                                             "prestador", "observacao"]]},
                   "aplicacoes_aereas_kitagawa", key="exp_aereas")


# ---------------------------------------------------------------- chegadas a granel

def _granel():
    st.subheader("🚛 Chegadas a granel")
    st.caption("Adubo, calcário, gesso e outros entregues **direto na área da fazenda**. Contam no consumo da "
               "fazenda (relatórios), mas não mexem no saldo dos depósitos nem geram aviso de estoque.")
    with st.expander("➕ Lançar chegada", expanded=False):
        v = _versao("granel")
        c1, c2, c3 = st.columns([1, 3, 1])
        dia = c1.date_input("Data da chegada", date.today(), format="DD/MM/YYYY", key=f"gr_dia_{v}")
        mapa = ui.mapa_produtos()
        produto = c2.selectbox("Produto *", list(mapa) + [ui.NOVO], index=None, key=f"gr_prod_{v}",
                               format_func=lambda p: p if p == ui.NOVO else mapa[p],
                               placeholder="Digite para buscar o produto...")
        novo_nome, unidade = None, None
        if produto == ui.NOVO:
            c4, c5 = st.columns([3, 1])
            novo_nome = c4.text_input("Nome do produto novo", key=f"gr_novo_{v}")
            unidade = c5.selectbox("Unidade", ["KG", "T"], key=f"gr_un_{v}")
        un = unidade or (db.escalar("SELECT unidade FROM produtos WHERE id = ?", (produto,)) if produto else "")
        qtd = c3.number_input(f"Quantidade ({un or 'un.'}) *", min_value=0.0, step=100.0, format="%.2f",
                              key=f"gr_qtd_{v}")
        c1, c2, c3 = st.columns(3)
        with c1:
            fazenda = ui.escolher_com_cadastro("Fazenda (área descarregada)", "fazendas", f"gr_faz_{v}",
                                               obrigatorio=True)
        talhao = c2.text_input("Talhão / área", key=f"gr_tal_{v}", placeholder="Ex.: Soqueira")
        with c3:
            responsavel = ui.escolher_com_cadastro("Responsável pelo recebimento", "funcionarios", f"gr_resp_{v}")
        c1, c2, c3 = st.columns(3)
        cultura = c1.text_input("Cultura", key=f"gr_cult_{v}", placeholder="Ex.: Cana, Soja")
        nf = c2.text_input("Nota fiscal", key=f"gr_nf_{v}")
        fornecedor = c3.text_input("Fornecedor", key=f"gr_forn_{v}")
        obs = st.text_input("Observação", key=f"gr_obs_{v}")
        if st.button("💾 Salvar chegada", type="primary", key=f"gr_salvar_{v}"):
            if produto is None or (produto == ui.NOVO and not (novo_nome or "").strip()):
                st.error("Escolha o produto (ou digite o nome do novo).")
            elif qtd <= 0 or fazenda == (None, None):
                st.error("Informe a quantidade e a fazenda.")
            else:
                with db.transacao() as con:
                    pid = (db.obter_ou_criar_produto(con, novo_nome, unidade=unidade) if produto == ui.NOVO
                           else produto)
                    lavoura.gravar_granel(con, dia, pid, qtd, _fazenda(con, fazenda),
                                          ui.resolver_cadastro(con, "funcionarios", *responsavel), cultura or None,
                                          talhao or None, nf or None, fornecedor or None, obs or None)
                _limpar("granel", f"Chegada de {dia:%d/%m/%Y} registrada: {fmt_qtd(qtd, un)}.")

    inicio, fim, ids = _filtros("gr")
    df = lavoura.granel(inicio, fim)
    if ids:
        df = df[df["fazenda_id"].isin(ids)]
    if df.empty:
        st.info("Nenhuma chegada a granel no período.")
        return
    df["mes"] = df["data"].dt.to_period("M")
    df["_un"] = df["unidade"].fillna("").str.lower()
    unidades = df["_un"].value_counts().index.tolist()  # a mais usada primeiro; kg e t não se somam
    total_un = df.groupby("_un")["quantidade"].sum()
    _cartoes([
        (str(len(df)), f"chegadas · {df['data'].nunique()} dia(s)"),
        (" · ".join(_qtd(total_un[u], u) for u in unidades), "quantidade recebida"),
        (str(df["produto"].nunique()), "produto(s)"),
        (str(df["fazenda"].nunique()), "fazenda(s) atendida(s)"),
    ], cor="#8d6e63")

    un = unidades[0]
    if len(unidades) > 1:
        un = st.radio("Unidade do gráfico", unidades, horizontal=True, key="gr_graf_un")
    meses = sorted(df["mes"].unique())
    por_prod = df[df["_un"] == un].pivot_table(index="mes", columns="produto", values="quantidade",
                                               aggfunc="sum", fill_value=0).reindex(meses, fill_value=0)
    _grafico_empilhado([_rotulo_mes(p) for p in meses], {c: por_prod[c].to_numpy() for c in por_prod.columns},
                       un, paleta=["#8d6e63", "#d4a373", "#5d4037", "#a1887f", "#6d4c41", "#bcaaa4"])

    st.markdown("**📋 Histórico mensal completo**")
    g = df.groupby("mes")
    historico = pd.DataFrame({
        "Mês": [_rotulo_mes(p) for p in meses],
        "chegadas": g.size().reindex(meses).to_numpy(),
        "quantidade": [" · ".join(_qtd(v, u) for u, v in df[df["mes"] == p].groupby("_un")["quantidade"].sum().items())
                       for p in meses],
        "produtos": g["produto"].nunique().reindex(meses).to_numpy(),
        "fazendas": g["fazenda"].nunique().reindex(meses).to_numpy(),
    }).iloc[::-1]
    st.dataframe(historico, hide_index=True, width="stretch",
                 column_config={"chegadas": "Chegadas", "quantidade": "Quantidade", "produtos": "Produtos",
                                "fazendas": "Fazendas"})

    resumo = df.pivot_table(index=["produto", "unidade"], columns="fazenda", values="quantidade", aggfunc="sum",
                            fill_value=0)
    resumo["Total"] = resumo.sum(axis=1)
    st.markdown("**Quanto chegou em cada fazenda**")
    st.dataframe(resumo, width="stretch",
                 column_config={c: st.column_config.NumberColumn(c, format="%.2f") for c in resumo.columns})
    st.markdown("**Chegadas**")
    exibido = lancamentos.lista(df, "gr_tab", ["id", "data", "produto", "quantidade", "unidade", "fazenda", "talhao",
                                               "cultura", "funcionario", "nota_fiscal", "fornecedor", "observacao",
                                               "Origem", "usuario"], altura=320)
    ui.botao_excel({"Granel por fazenda": resumo.reset_index(),
                    "Chegadas a granel": exibido[["data", "produto", "quantidade", "unidade", "fazenda", "talhao",
                                                  "cultura", "funcionario", "nota_fiscal", "fornecedor",
                                                  "observacao"]]},
                   "chegadas_granel_kitagawa", key="exp_granel")


# ---------------------------------------------------------------- foliar

def _foliar():
    st.subheader("🍃 Foliar — quando vence a próxima aplicação")
    intervalo, aviso = int(db.config("foliar_intervalo")), int(db.config("foliar_aviso"))
    st.caption(f"Conta como aplicação de foliar a **aplicação aérea** com finalidade *{lavoura.FINALIDADE_FOLIAR}* "
               f"e a **saída para a fazenda** (🔄 Movimentar) de produto da classe *{lavoura.CLASSE_FOLIAR}* "
               f"— a aplicação com bomba. A próxima vence **{intervalo} dias** depois da última; faltando até "
               f"**{aviso} dias**, a fazenda aparece como *vence em breve*.")
    with st.expander("⚙️ Prazos", expanded=False):
        admin = auth.eh_admin()
        if not admin:
            st.info("Somente administradores alteram os prazos.")
        with st.form("cfg_foliar"):
            c1, c2 = st.columns(2)
            novo_int = c1.number_input("Dias entre aplicações", 1, 365, intervalo, disabled=not admin)
            novo_av = c2.number_input("Avisar quando faltarem (dias)", 0, 365, aviso, disabled=not admin)
            if st.form_submit_button("Salvar", type="primary", disabled=not admin):
                db.salvar_config("foliar_intervalo", novo_int)
                db.salvar_config("foliar_aviso", novo_av)
                ui.ok_e_recarregar("Prazos do foliar salvos.")

    df = lavoura.situacao_foliar()
    if df.empty:
        st.info("Nenhuma fazenda ativa cadastrada.")
        return
    cont = df["situacao"].value_counts()
    _cartoes([
        (str(cont.get(lavoura.VENCIDA, 0)), "vencidas", "#c62828"),
        (str(cont.get(lavoura.EM_BREVE, 0)), f"vencem em até {aviso} dias", "#f9a825"),
        (str(cont.get(lavoura.EM_DIA, 0)), "em dia", "#2e7d32"),
        (str(cont.get(lavoura.SEM_REGISTRO, 0)), "sem aplicação registrada", "#9e9e9e"),
    ])
    escolha = st.pills("Mostrar", list(dict.fromkeys(df["situacao"])), selection_mode="multi", key="fol_sit")
    vista = df[df["situacao"].isin(escolha)] if escolha else df
    colunas = ["situacao", "fazenda", "ultima", "meio", "produtos", "proxima", "dias"]
    st.dataframe(vista[colunas], hide_index=True, width="stretch",
                 column_config={"situacao": "Situação", "fazenda": "Fazenda",
                                "ultima": st.column_config.DateColumn("Última aplicação", format="DD/MM/YYYY"),
                                "meio": "Meio", "produtos": "Produtos",
                                "proxima": st.column_config.DateColumn("Próxima", format="DD/MM/YYYY"),
                                "dias": st.column_config.NumberColumn("Dias restantes", format="%d",
                                                                      help="Negativo = dias de atraso")})

    st.markdown("**📋 Aplicações de foliar**")
    inicio, fim, ids = _filtros("fol")
    hist = lavoura.aplicacoes_foliar(inicio, fim, ids)
    if hist.empty:
        st.info("Nenhuma aplicação de foliar no período.")
        return
    st.dataframe(hist[["data", "fazenda", "meio", "produtos", "area_ha"]], hide_index=True, width="stretch",
                 column_config={"data": DATA, "fazenda": "Fazenda", "meio": "Meio", "produtos": "Produtos",
                                "area_ha": st.column_config.NumberColumn("Área (ha)", format="%.2f")})
    ui.botao_excel({"Prazo do foliar": df[colunas],
                    "Aplicações de foliar": hist[["data", "fazenda", "meio", "produtos", "area_ha"]]},
                   "foliar_kitagawa", key="exp_foliar")
