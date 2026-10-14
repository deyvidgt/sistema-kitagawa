# =================================================================
# PAGES/PG_CONDUTORES.PY
# =================================================================
import streamlit as st
from .. import db, sincronia_rh
from ..theme_web import get_theme, cabecalho


def render():
    get_theme()
    cabecalho("Condutores", "Motoristas e operadores da frota", icon="badge")

    # Mensagem guardada antes do rerun (senão some na hora)
    msg = st.session_state.pop("msg_condutores", None)
    if msg:
        st.success(msg, icon=":material/check_circle:")

    with st.expander(":material/add_circle: Novo condutor", expanded=True):
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        nome = c1.text_input("Nome completo", placeholder="ex: JOÃO SILVA")
        if c2.button("Adicionar", icon=":material/add_circle:", type="primary",
                     width="stretch", key="add_cond"):
            n = nome.upper().strip()
            if not n:
                st.warning("Informe o nome.")
            elif db.inserir_condutor(n):
                st.session_state["msg_condutores"] = f"{n} cadastrado!"
                st.rerun()
            else:
                st.error("Condutor já existe.")

        _df_atual = db.get_condutores()
        _ja = ({sincronia_rh.chave(n) for n in _df_atual["nome"]}
               if not _df_atual.empty and "nome" in _df_atual.columns else set())
        do_rh = [n for n in sincronia_rh.funcionarios_ativos() if sincronia_rh.chave(n) not in _ja]
        if do_rh:
            c3, c4 = st.columns([3, 1], vertical_alignment="bottom")
            sel_rh = c3.selectbox("Ou escolha um funcionário do RH", do_rh, key="cond_rh_sel",
                                  help="Lista os funcionários ativos do RH que ainda não são condutores.")
            if c4.button("Adicionar do RH", icon=":material/group_add:", width="stretch", key="add_cond_rh"):
                n = sel_rh.upper().strip()
                if db.inserir_condutor(n):
                    st.session_state["msg_condutores"] = f"{n} cadastrado!"
                    st.rerun()
                else:
                    st.error("Condutor já existe.")

    st.divider()
    df = db.get_condutores()
    if df.empty or "nome" not in df.columns:
        st.info("Nenhum condutor cadastrado.", icon=":material/info:")
        return

    nomes = df["nome"].tolist()
    tabela = df[["nome"]].rename(columns={"nome": "Nome"})
    situacoes = [sincronia_rh.texto_rh(n) for n in nomes]
    if any(situacoes):  # sem ligação com o RH a coluna ficaria vazia
        tabela["Situação no RH"] = situacoes
    tabela["CNH (cadastro do RH)"] = [sincronia_rh.texto_cnh(n) for n in nomes]
    st.dataframe(tabela, width="stretch", hide_index=True)
    desligados = [n for n in nomes if sincronia_rh.situacao_rh(n) == "desligado"]
    if desligados:
        st.warning(f"{len(desligados)} condutor(es) desligado(s) no RH não aparecem mais em "
                   f"Novo Registro: {', '.join(desligados)}. Exclua do cadastro se não voltar.",
                   icon=":material/person_off:")

    col_edit, col_del = st.columns(2)

    with col_edit:
        with st.expander(":material/edit: Editar condutor"):
            sel = st.selectbox("Condutor", nomes, key="cond_edit_sel")
            novo = st.text_input("Novo nome", value=sel, key=f"cond_edit_nome_{sel}")
            qtd = db.contar_registros_condutor(sel)
            if qtd:
                st.caption(f"Os {qtd} lançamento(s) de {sel} passam a ter o nome novo.")
            if st.button("Salvar", icon=":material/save:", type="primary",
                         key="cond_edit_btn"):
                n = novo.upper().strip()
                if not n:
                    st.warning("Informe o nome.")
                elif n == sel:
                    st.info("O nome não mudou.", icon=":material/info:")
                elif n in nomes:
                    st.error(f"Já existe um condutor chamado {n}.")
                elif db.atualizar_condutor(sel, n):
                    st.session_state["msg_condutores"] = f"{sel} agora se chama {n}."
                    st.rerun()
                else:
                    st.error("Não foi possível salvar.")

    with col_del:
        with st.expander(":material/delete: Excluir condutor"):
            sel_del = st.selectbox("Condutor", nomes, key="cond_del_sel")
            qtd = db.contar_registros_condutor(sel_del)
            if qtd:
                st.caption(f"{sel_del} tem {qtd} lançamento(s). Eles continuam com o "
                           "nome; só sai do cadastro (da lista de condutores).")
            certeza = st.checkbox(f"Confirmo a exclusão de {sel_del}",
                                  key=f"cond_del_ok_{sel_del}")
            if st.button("Excluir", icon=":material/delete:", disabled=not certeza,
                         key="cond_del_btn"):
                if db.excluir_condutor(sel_del):
                    st.session_state["msg_condutores"] = f"{sel_del} removido do cadastro."
                    st.rerun()
                else:
                    st.error("Não foi possível excluir.")
