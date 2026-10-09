import json
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from .. import db
from .. import ui

ICONES = {"CRIAR": "🟢", "ALTERAR": "✏️", "EXCLUIR": "🗑️", "MESCLAR": "🔗", "LOGIN": "🔓", "LOGOUT": "🚪",
          "LOGIN FALHOU": "⚠️", "BLOQUEIO": "🔒", "DESBLOQUEAR": "🔓", "SENHA": "🔑", "IMPORTAR": "📥",
          "RESTAURAR": "🛟", "ALERTA": "⛔"}


def pagina():
    st.title("🛡️ Auditoria")
    st.caption("Registro **inalterável** de tudo o que foi lançado, alterado ou excluído, e dos acessos ao sistema. "
               "O próprio banco de dados recusa alterar ou apagar estas linhas, e cada linha é encadeada à anterior "
               "por uma assinatura (hash): qualquer adulteração do arquivo é detectada.")

    c1, c2 = st.columns([3, 1])
    with c2:
        if st.button("🔍 Verificar integridade", use_container_width=True):
            ok, linha = db.verificar_auditoria()
            if ok:
                st.success("Íntegra: nenhuma linha foi alterada.")
            else:
                st.error(f"Adulteração detectada a partir da linha nº {linha}.")

    c1, c2, c3, c4 = st.columns([2, 1.5, 1.5, 2])
    periodo = c1.date_input("Período", (date.today() - timedelta(days=30), date.today()), format="DD/MM/YYYY")
    inicio, fim = (periodo + (None,))[:2] if isinstance(periodo, tuple) else (periodo, None)
    df = db.auditoria(inicio, fim)
    usuarios = c2.multiselect("Usuário", sorted(df["usuario"].dropna().unique()), placeholder="Todos")
    acoes = c3.multiselect("Ação", sorted(df["acao"].unique()), placeholder="Todas")
    busca = c4.text_input("Buscar na descrição")
    entidades = st.multiselect("O quê", sorted(df["entidade"].unique()), placeholder="Tudo")
    if usuarios:
        df = df[df["usuario"].isin(usuarios)]
    if acoes:
        df = df[df["acao"].isin(acoes)]
    if entidades:
        df = df[df["entidade"].isin(entidades)]
    if busca:
        df = df[df["descricao"].fillna("").str.upper().str.contains(busca.upper(), regex=False)]

    df = df.reset_index(drop=True)
    df["Ação"] = [f"{ICONES.get(a, '•')} {a.title()}" for a in df["acao"]]
    df["Quando"] = pd.to_datetime(df["data_hora"])
    st.caption(f"{len(df)} registro(s). Clique numa linha para ver o que mudou.")
    sel = ui.tabela_selecionavel(
        df, "tab_aud", ["id", "Quando", "usuario", "Ação", "entidade", "registro_id", "descricao"],
        {"id": st.column_config.NumberColumn("Nº", width="small"),
         "Quando": st.column_config.DatetimeColumn("Data e hora", format="DD/MM/YYYY HH:mm:ss"),
         "usuario": "Usuário", "entidade": "O quê", "registro_id": st.column_config.NumberColumn("Registro", format="%d"),
         "descricao": st.column_config.TextColumn("Descrição", width="large")}, altura=480)
    ui.botao_excel({"Auditoria": df.drop(columns=["Quando"])}, "auditoria_kitagawa")

    if sel is not None:
        st.subheader(f"Detalhe do registro nº {int(sel['id'])}")
        antes = json.loads(sel["antes"]) if sel["antes"] else {}
        depois = json.loads(sel["depois"]) if sel["depois"] else {}
        campos = list(dict.fromkeys(list(antes) + list(depois)))
        if campos:
            st.dataframe(pd.DataFrame({"Campo": campos, "Antes": [_fmt(antes.get(c)) for c in campos],
                                       "Depois": [_fmt(depois.get(c)) for c in campos]}),
                         hide_index=True, use_container_width=True)
        else:
            st.caption("Evento sem dados alterados.")
        st.caption(f"Assinatura: `{sel['hash'][:24]}…`")


def _fmt(v):
    return "—" if v is None else str(v)
