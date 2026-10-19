"""Tabela de movimentações com botões ✏️ Editar e 🗑️ Excluir — usada em todos os históricos."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from . import db
from . import ui
from .utils import fmt_moeda, fmt_qtd

COLUNAS = ["id", "data", "Tipo", "produto", "quantidade", "unidade", "local", "local_destino", "fazenda",
           "funcionario", "motivo", "cultura", "talhao", "area_ha", "data_colheita", "validade", "lote",
           "nota_fiscal", "fornecedor", "Valor unit.", "Valor total", "observacao", "Origem", "usuario"]

CONFIG = {
    "id": st.column_config.NumberColumn("Nº", width="small"),
    "data": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
    "produto": "Produto", "quantidade": st.column_config.NumberColumn("Qtd"),
    "unidade": "Un.", "local": "Local", "local_destino": "Destino", "fazenda": "Fazenda",
    "funcionario": "Funcionário", "validade": st.column_config.DateColumn("Validade", format="DD/MM/YYYY"),
    "lote": "Lote", "nota_fiscal": "NF", "fornecedor": "Fornecedor", "observacao": "Observação",
    "usuario": "Lançado por", "motivo": "Motivo", "cultura": "Cultura", "talhao": "Talhão",
    "area_ha": st.column_config.NumberColumn("Área (ha)"),
    "data_colheita": st.column_config.DateColumn("Colheita prev.", format="DD/MM/YYYY"),
}


def preparar(df: pd.DataFrame) -> pd.DataFrame:
    df = df.reset_index(drop=True).copy()
    df["Tipo"] = df["tipo"].map(db.TIPOS)
    df["Origem"] = df["origem"].map({"planilha": "Planilha", "sistema": "Sistema"}).fillna(df["origem"].str.title())
    df["Valor unit."] = df["valor_unitario"].map(fmt_moeda)
    df["Valor total"] = (df["valor_unitario"] * df["quantidade"]).map(fmt_moeda)
    return df


def lista(df: pd.DataFrame, key: str, colunas: list | None = None, altura: int = 460):
    """Mostra os lançamentos; o usuário seleciona uma linha e usa os botões Editar / Excluir."""
    df = preparar(df)
    _tabela_com_acoes(df, key, [c for c in (colunas or COLUNAS) if c in df.columns], altura)
    return df


# fragmento: clicar numa linha roda só a tabela e os botões — não recarrega a tela inteira nem o menu do
# sistema (cada recarga refazia as consultas da página no banco remoto). Salvar/excluir recarrega tudo.
@st.fragment
def _tabela_com_acoes(df: pd.DataFrame, key: str, colunas: list, altura: int):
    sel = ui.tabela_selecionavel(df, key, colunas, CONFIG, altura)
    rotulo = None
    if sel is not None:
        rotulo = f"nº {int(sel['id'])} · {sel['produto']} · {fmt_qtd(sel['quantidade'], sel['unidade'])}"
    _, editar, excluir = ui.barra_acoes(key, rotulo)
    if editar and sel is not None:
        dialogo_editar(sel.to_dict(), key)
    elif excluir and sel is not None:
        dialogo_excluir(sel.to_dict(), key)


def _t(v):
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)


def _n(v):
    return 0.0 if v is None or (isinstance(v, float) and pd.isna(v)) else v


def _idx(mapa: dict, valor):
    chaves = list(mapa)
    valor = None if valor is None or pd.isna(valor) else int(valor)
    return chaves.index(valor) if valor in chaves else 0


def _desmarcar(tabela_key):
    """A marcação da tabela é pela posição: depois de excluir (ou mudar a data) ela cairia noutro lançamento."""
    if tabela_key:
        st.session_state.pop(tabela_key, None)


@st.dialog("✏️ Editar lançamento", width="large")
def dialogo_editar(m: dict, tabela_key: str | None = None):
    mid = int(m["id"])
    st.markdown(f"**Nº {mid} — {db.TIPOS[m['tipo']]}**")
    if m["origem"] == "planilha" and not m["afeta_estoque"]:
        st.caption("Lançamento histórico da planilha: conta nos relatórios de consumo, não altera o saldo.")

    locais = db.locais(apenas_ativos=False)
    mapa_l = dict(zip(locais["id"].astype(int), locais["nome"]))
    faz = db.fazendas(False)
    mapa_f = {None: "—", **dict(zip(faz["id"].astype(int), faz["nome"]))}
    fun = db.funcionarios(False)
    mapa_fu = {None: "—", **dict(zip(fun["id"].astype(int), fun["nome"]))}
    mapa_p = ui.mapa_produtos(apenas_ativos=False)

    with st.form(f"edit_{mid}"):
        c1, c2 = st.columns([1, 3])
        data_ = c1.date_input("Data", pd.Timestamp(m["data"]).date(), format="DD/MM/YYYY")
        produto = c2.selectbox("Produto", list(mapa_p), format_func=mapa_p.get, index=_idx(mapa_p, m["produto_id"]))
        c1, c2, c3 = st.columns(3)
        qtd = c1.number_input("Quantidade", value=float(m["quantidade"]), format="%.3f",
                              min_value=None if m["tipo"] == "AJUSTE" else 0.0,
                              help="No ajuste: positivo = sobra, negativo = perda." if m["tipo"] == "AJUSTE" else None)
        local = None  # chegada a granel: foi direto para a área, sem local
        if not (m["local_id"] is None or pd.isna(m["local_id"])):
            local = c2.selectbox("Local", list(mapa_l), format_func=mapa_l.get, index=_idx(mapa_l, m["local_id"]))
        destino = None
        if m["tipo"] == "TRANSFERENCIA":
            destino = c3.selectbox("Destino", list(mapa_l), format_func=mapa_l.get,
                                   index=_idx(mapa_l, m["local_destino_id"]))
        c1, c2 = st.columns(2)
        fazenda = c1.selectbox("Fazenda", list(mapa_f), format_func=mapa_f.get, index=_idx(mapa_f, m["fazenda_id"]))
        funcionario = c2.selectbox("Funcionário", list(mapa_fu), format_func=mapa_fu.get,
                                   index=_idx(mapa_fu, m["funcionario_id"]))
        c1, c2, c3 = st.columns(3)
        val = m.get("validade")
        validade = c1.date_input("Validade", None if val is None or pd.isna(val) else pd.Timestamp(val).date(),
                                 format="DD/MM/YYYY")
        lote = c2.text_input("Lote", m.get("lote") or "")
        nf = c3.text_input("Nota fiscal", m.get("nota_fiscal") or "")
        extras = {}
        if m["tipo"] == "ENTRADA":
            c1, c2 = st.columns(2)
            extras["fornecedor"] = c1.text_input("Fornecedor", _t(m.get("fornecedor"))).strip() or None
            vu = c2.number_input("Valor unitário (R$)", min_value=0.0, step=0.01, format="%.2f",
                                 value=float(_n(m.get("valor_unitario"))), help="Deixe 0 se não souber o preço.")
            extras["valor_unitario"] = vu or None
        if m["tipo"] == "AJUSTE":
            mot = m.get("motivo")
            extras["motivo"] = st.selectbox("Motivo", db.MOTIVOS_AJUSTE,
                                            index=db.MOTIVOS_AJUSTE.index(mot) if mot in db.MOTIVOS_AJUSTE else 0)
        if m["tipo"] == "SAIDA":
            c1, c2, c3, c4 = st.columns(4)
            extras["cultura"] = c1.text_input("Cultura", _t(m.get("cultura"))) or None
            extras["talhao"] = c2.text_input("Talhão", _t(m.get("talhao"))) or None
            area = c3.number_input("Área (ha)", min_value=0.0, value=float(_n(m.get("area_ha"))), format="%.2f")
            extras["area_ha"] = area or None
            col = m.get("data_colheita")
            extras["data_colheita"] = c4.date_input(
                "Colheita prevista", None if col is None or pd.isna(col) else pd.Timestamp(col).date(),
                format="DD/MM/YYYY")
        obs = st.text_input("Observação", m.get("observacao") or "")
        c1, c2 = st.columns(2)
        salvar = c1.form_submit_button("💾 Salvar correção", type="primary", width="stretch")
        cancelar = c2.form_submit_button("Cancelar", width="stretch")
    if cancelar:
        st.rerun()
    if salvar:
        if m["tipo"] == "TRANSFERENCIA" and destino == local:
            st.error("Origem e destino não podem ser o mesmo local.")
            return
        campos = dict(data=data_, produto_id=produto, quantidade=qtd, local_id=local, fazenda_id=fazenda,
                      funcionario_id=funcionario, validade=validade, lote=lote or None, nota_fiscal=nf or None,
                      observacao=obs or None, **extras)
        if m["tipo"] == "TRANSFERENCIA":
            campos["local_destino_id"] = destino
        db.atualizar_movimento(mid, campos)
        _desmarcar(tabela_key)
        ui.ok_e_recarregar(f"Lançamento nº {mid} corrigido.")


@st.dialog("🗑️ Excluir lançamento")
def dialogo_excluir(m: dict, tabela_key: str | None = None):
    mid = int(m["id"])
    st.markdown(f"Excluir o lançamento **nº {mid}**?")
    st.markdown(f"- {db.TIPOS[m['tipo']]}\n- **{m['produto']}** · {fmt_qtd(m['quantidade'], m['unidade'])}\n"
                f"- {pd.Timestamp(m['data']):%d/%m/%Y}"
                + (f" · {m['fazenda']}" if m.get("fazenda") else ""))
    if m["afeta_estoque"]:
        st.warning("O saldo será recalculado como se este lançamento nunca tivesse existido.")
    c1, c2 = st.columns(2)
    if c1.button("Sim, excluir", type="primary", width="stretch"):
        db.excluir_movimento(mid)
        _desmarcar(tabela_key)
        ui.ok_e_recarregar(f"Lançamento nº {mid} excluído.")
    if c2.button("Cancelar", width="stretch"):
        st.rerun()
