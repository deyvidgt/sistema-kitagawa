"""Importação do histórico da lavoura (chuvas, colheita, voos, chegadas a granel): analisar → conferir → importar."""
import hashlib
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from .. import db
from .. import importar_lavoura
from .. import ui
from ..utils import chave

NOVA = "➕ Cadastrar como nova"


def secao():
    st.subheader("📥 Importar histórico da planilha")
    st.markdown(
        "Lê as abas **Chuvas**, **colheita** (toneladas/ATR), **Voos drone e avião** e **Chegadas de produtos da "
        "roça** da planilha do cliente. Reimportar a mesma planilha não duplica nada. "
        "**Nada é gravado até você conferir e confirmar.**"
    )
    arquivo = st.file_uploader("Planilha (.xlsx)", type=["xlsx"], key="lav_arquivo")
    if arquivo is None:
        return
    conteudo = arquivo.getvalue()
    assinatura = hashlib.sha1(conteudo).hexdigest()
    if st.button("🔍 Analisar planilha", type="primary", key="lav_analisar"):
        with st.spinner("Lendo a planilha..."):
            with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
                tmp.write(conteudo)
            dados = importar_lavoura.ler(Path(tmp.name))
            Path(tmp.name).unlink(missing_ok=True)
            st.session_state["lav_imp"] = {"assinatura": assinatura, "dados": dados,
                                           "sugestao": importar_lavoura.sugerir_fazendas(dados["fazendas"])}
    imp = st.session_state.get("lav_imp")
    if not imp or imp["assinatura"] != assinatura:
        st.caption("Clique em **Analisar** para ver o que a planilha tem antes de importar.")
        return
    conferir_e_importar(imp)


def conferir_e_importar(imp):
    dados = imp["dados"]
    leituras, conflitos = importar_lavoura.chuvas_sem_repeticao(dados)
    c = st.columns(4)
    c[0].metric("🌧️ Leituras de chuva", len(leituras))
    c[1].metric("🚜 Dias de colheita", len(dados["colheita"]))
    c[2].metric("🛩️ Aplicações aéreas", len(dados["voos"]))
    c[3].metric("🚛 Chegadas a granel", len(dados["granel"]))
    avisos = dados["avisos"] + conflitos
    if avisos:
        with st.expander(f"⚠️ {len(avisos)} aviso(s) — confira antes de importar"):
            st.markdown("\n".join(f"- {a}" for a in avisos))

    st.markdown("##### Fazendas da planilha")
    st.caption("Nomes parecidos com uma fazenda já cadastrada (ou com outro nome da planilha) já vêm ligados. "
               "Troque na coluna **Ligar a** se a sugestão estiver errada. O nome ligado vira apelido da fazenda: "
               "as próximas importações já reconhecem.")
    faz = db.fazendas(False)
    existentes = dict(zip(faz["id"].astype(int), faz["nome"]))
    opcoes = [NOVA] + [f"🏠 {n}" for n in existentes.values()] + [f"↪ {n}" for n in dados["fazendas"]]

    def rotulo(s):
        if s is None:
            return NOVA
        return f"🏠 {existentes[s]}" if isinstance(s, int) and s in existentes else f"↪ {s}"

    tabela = pd.DataFrame({"Nome na planilha": list(dados["fazendas"]),
                           "Registros": list(dados["fazendas"].values()),
                           "Ligar a": [rotulo(imp["sugestao"].get(n)) for n in dados["fazendas"]]})
    editada = st.data_editor(tabela, hide_index=True, width="stretch", key=f"lav_mapa_{imp['assinatura'][:8]}",
                             disabled=["Nome na planilha", "Registros"],
                             column_config={"Ligar a": st.column_config.SelectboxColumn("Ligar a", options=opcoes,
                                                                                        required=True)})
    por_nome = {f"🏠 {n}": i for i, n in existentes.items()}
    mapa = {}
    for _, r in editada.iterrows():
        escolha = r["Ligar a"]
        if escolha in por_nome:
            mapa[r["Nome na planilha"]] = por_nome[escolha]
        elif isinstance(escolha, str) and escolha.startswith("↪ ") and escolha[2:] != r["Nome na planilha"]:
            mapa[r["Nome na planilha"]] = escolha[2:]
        else:
            mapa[r["Nome na planilha"]] = None
    novas = [n for n, v in mapa.items() if v is None and not chave(n) in set(faz["chave"])]
    if novas:
        st.info(f"Serão cadastradas **{len(novas)}** fazenda(s) nova(s): {', '.join(novas)}.")

    with st.expander("👀 Prévia dos dados"):
        for titulo, lista, colunas in (
            ("Chuvas", leituras, ["data", "fazenda", "mm", "aba", "linha"]),
            ("Colheita", dados["colheita"], ["data", "fazenda", "frente", "toneladas", "atr", "ar", "observacao"]),
            ("Aplicações aéreas", dados["voos"], ["data", "fazenda", "finalidade", "produtos", "observacao"]),
            ("Chegadas a granel (kg)", dados["granel"], ["data", "produto", "kg", "fazenda", "talhao", "responsavel",
                                                         "observacao"]),
        ):
            st.markdown(f"**{titulo}** ({len(lista)})")
            if lista:
                st.dataframe(pd.DataFrame(lista)[colunas].head(200), hide_index=True, width="stretch", height=220)

    if st.button("📥 Importar histórico da lavoura", type="primary", key="lav_importar"):
        with st.spinner("Gravando..."):
            r = importar_lavoura.aplicar(dados, mapa)
        st.session_state.pop("lav_imp", None)
        ja = sum(v for k, v in r.items() if k.endswith("_existentes"))
        ui.ok_e_recarregar(
            f"Importado: {r.get('chuvas', 0)} chuvas, {r.get('colheita', 0)} colheitas, {r.get('voos', 0)} aplicações "
            f"aéreas e {r.get('granel', 0)} chegadas a granel." + (f" {ja} já estavam no sistema." if ja else "")
            + (f" {r['granel_unidade_diferente']} chegada(s) não entraram: o produto está cadastrado em outra "
               "unidade (nem KG nem T)." if r.get("granel_unidade_diferente") else ""))
