from datetime import date

import pandas as pd
import streamlit as st

from .. import avisos
from .. import db
from .. import sincronia_rh
from .. import ui
from ..utils import fmt_moeda, fmt_qtd


def _versao(nome: str) -> int:
    """Número que muda a cada lançamento salvo, para limpar os campos do formulário."""
    return st.session_state.setdefault(f"v_{nome}", 0)


def _limpar(nome: str, msg: str):
    st.session_state[f"v_{nome}"] = _versao(nome) + 1
    ui.ok_e_recarregar(msg)


def _info_saldo(pid, lid, unidade_de=None):
    if pid is None or lid is None:
        return 0.0
    s = db.saldo(pid, lid)
    un = db.escalar("SELECT unidade FROM produtos WHERE id = ?", (pid,))
    st.caption(f"Saldo atual neste local: **{fmt_qtd(s, un)}**")
    return s


def pagina():
    st.title("🔄 Movimentar estoque")
    ui.mensagem_pendente()
    if db.banco_vazio():
        st.info("Cadastre produtos ou importe a planilha antes de lançar movimentações.")
        return
    abas = st.tabs(["📤 Saída para fazenda", "📥 Entrada / compra", "🔁 Transferência", "↩️ Devolução",
                    "⚖️ Ajuste / contagem"])
    with abas[0]:
        saida()
    with abas[1]:
        entrada()
    with abas[2]:
        transferencia()
    with abas[3]:
        devolucao()
    with abas[4]:
        ajuste()


# ---------------------------------------------------------------- saída
def saida():
    v = _versao("saida")
    st.caption("Lance vários produtos de uma vez para a mesma fazenda (como na folha de controle de saídas).")
    c1, c2, c3, c4 = st.columns(4)
    data_ = c1.date_input("Data", date.today(), format="DD/MM/YYYY", key=f"s_data{v}")
    with c2:
        local = ui.escolher_local("Sai do local", key=f"s_local{v}")
    with c3:
        faz_id, faz_novo = ui.escolher_com_cadastro("Fazenda", "fazendas", key=f"s_faz{v}", obrigatorio=True)
    with c4:
        fun_id, fun_novo = ui.escolher_com_cadastro("Funcionário", "funcionarios", key=f"s_fun{v}")
    if fun_id is not None or fun_novo:
        _funcs = db.funcionarios()
        _nome_apl = fun_novo or dict(zip(_funcs["id"].astype(int), _funcs["nome"])).get(fun_id)
        _aviso_nr31 = sincronia_rh.aviso_nr31(_nome_apl)
        if _aviso_nr31:
            st.warning(_aviso_nr31)

    mapa = ui.mapa_produtos()
    por_rotulo = {r: i for i, r in mapa.items()}
    cad = db.produtos().set_index("id")
    unidades = cad["unidade"].to_dict()
    minimos = db.saldo_total_por_produto().set_index("produto_id")["estoque_minimo"].to_dict()
    itens = st.data_editor(
        pd.DataFrame({"Produto": pd.Series([None] * 3, dtype="object"), "Quantidade": pd.Series([None] * 3, dtype="float")}),
        num_rows="dynamic", width="stretch", key=f"s_itens{v}",
        column_config={
            "Produto": st.column_config.SelectboxColumn("Produto", options=list(mapa.values()), width="large"),
            "Quantidade": st.column_config.NumberColumn("Quantidade (na unidade do produto)", min_value=0.0,
                                                        step=0.5),
        },
    )
    with st.expander("🌱 Dados da aplicação (opcional) — confere carência, reentrada e dose", expanded=False):
        c1, c2, c3 = st.columns(3)
        cultura = c1.text_input("Cultura", placeholder="ex.: Cana, Soja, Citros", key=f"s_cult{v}")
        talhao = c2.text_input("Talhão / quadra", key=f"s_tal{v}")
        area = c3.number_input("Área aplicada (ha)", min_value=0.0, step=1.0, format="%.2f", key=f"s_area{v}")
        c1, c2 = st.columns(2)
        hora = c1.time_input("Hora da aplicação", value=None, key=f"s_hora{v}", step=900)
        colheita = c2.date_input("Colheita prevista (ou próxima entrada para colher)", None, format="DD/MM/YYYY",
                                 key=f"s_colh{v}")
    obs = st.text_input("Observação (receituário, aplicação...)", key=f"s_obs{v}")

    itens = itens.dropna(subset=["Produto"])
    itens = itens[itens["Quantidade"].fillna(0) > 0]
    falta, fora_carencia = [], []
    if not itens.empty and local is not None:
        prev = []
        ja_sai = {}  # o mesmo produto pode estar em mais de uma linha: cada linha desconta das anteriores
        for _, r in itens.iterrows():
            pid = por_rotulo[r["Produto"]]
            atual = db.saldo(pid, local) - ja_sai.get(pid, 0.0)
            ja_sai[pid] = ja_sai.get(pid, 0.0) + r["Quantidade"]
            un = unidades[pid]
            depois = atual - r["Quantidade"]
            if depois < 0:
                falta.append(r["Produto"])
            p = cad.loc[pid]
            alertas = avisos.alertas_aplicacao(
                data_, r["Quantidade"], un, area or None, colheita, hora.strftime("%H:%M") if hora else None,
                p["carencia_dias"], p["reentrada_horas"], p["dose_ha"], p["dose_unidade"])
            if depois < 0:
                alertas.insert(0, "⚠️ Saldo insuficiente")
            elif depois < minimos.get(pid, 0):
                alertas.insert(0, "🟠 Ficará abaixo do mínimo")
            if any(a.startswith("⛔") for a in alertas):
                fora_carencia.append(r["Produto"])
            prev.append({"Produto": r["Produto"], "Saldo atual": fmt_qtd(atual, un),
                         "Sai": fmt_qtd(r["Quantidade"], un), "Fica": fmt_qtd(depois, un),
                         "Alertas": " · ".join(alertas)})
        st.dataframe(pd.DataFrame(prev), hide_index=True, width="stretch")
    permitir = False
    if falta:
        permitir = st.checkbox("Registrar mesmo assim (o saldo ficará negativo)", key=f"s_neg{v}")
    ciente = True
    if fora_carencia:
        st.error("⛔ Aplicação fora do intervalo de carência para: " + ", ".join(fora_carencia))
        ciente = st.checkbox("Estou ciente e quero registrar mesmo assim (fica registrado na auditoria)",
                             key=f"s_car{v}")

    if st.button("Registrar saída", type="primary", key=f"s_btn{v}"):
        if itens.empty:
            st.error("Adicione pelo menos um produto com quantidade.")
        elif faz_id is None and not faz_novo:
            st.error("Informe a fazenda de destino.")
        elif falta and not permitir:
            st.error("Há produtos com saldo insuficiente. Confira as quantidades ou marque a opção acima.")
        elif not ciente:
            st.error("Confirme que está ciente da aplicação fora da carência.")
        else:
            with db.transacao() as con:
                fid = ui.resolver_cadastro(con, "fazendas", faz_id, faz_novo)
                fuid = ui.resolver_cadastro(con, "funcionarios", fun_id, fun_novo)
                for _, r in itens.iterrows():
                    db.registrar(con, data=data_, tipo="SAIDA", produto_id=por_rotulo[r["Produto"]],
                                 quantidade=r["Quantidade"], local_id=local, fazenda_id=fid,
                                 funcionario_id=fuid, observacao=obs or None, cultura=cultura.strip() or None,
                                 talhao=talhao.strip() or None, area_ha=area or None, data_colheita=colheita,
                                 hora_aplicacao=hora.strftime("%H:%M") if hora else None)
                if fora_carencia:
                    db.auditar(con, "ALERTA", "aplicação", None,
                               "Registrada aplicação FORA DA CARÊNCIA: " + ", ".join(fora_carencia))
            _limpar("saida", f"Saída registrada: {len(itens)} produto(s).")


# ---------------------------------------------------------------- entrada
def entrada():
    v = _versao("entrada")
    c1, c2 = st.columns(2)
    data_ = c1.date_input("Data de recebimento", date.today(), format="DD/MM/YYYY", key=f"e_data{v}")
    with c2:
        local = ui.escolher_local("Entra no local", key=f"e_local{v}")
    c1, c2 = st.columns([3, 1])
    with c1:
        pid = ui.escolher_produto("Produto", key=f"e_prod{v}")
    prod = db.produtos().set_index("id").loc[pid] if pid is not None else None
    conteudo = float(prod["conteudo_embalagem"] or 0) if prod is not None and pd.notna(prod["conteudo_embalagem"]) else 0
    if conteudo:
        n_emb = c2.number_input(f"Nº de {str(prod['embalagem'] or 'embalagens').lower()}s", min_value=0, step=1,
                                key=f"e_nemb{v}_{pid}",
                                help=f"Cada {prod['embalagem'] or 'embalagem'} = {fmt_qtd(conteudo, prod['unidade'])}")
        qtd = n_emb * conteudo
        st.caption(f"= **{fmt_qtd(qtd, prod['unidade'])}** ({n_emb} × {fmt_qtd(conteudo, prod['unidade'])})")
    else:
        qtd = c2.number_input("Quantidade", min_value=0.0, step=1.0, format="%.3f", key=f"e_qtd{v}")
    _info_saldo(pid, local)

    c1, c2, c3 = st.columns(3)
    tem_val = c1.checkbox("Informar validade", value=True, key=f"e_tv{v}")
    validade = c1.date_input("Validade", None, format="DD/MM/YYYY", key=f"e_val{v}", disabled=not tem_val)
    lote = c2.text_input("Lote", key=f"e_lote{v}")
    nf = c3.text_input("Nota fiscal", key=f"e_nf{v}")
    c1, c2 = st.columns(2)
    fornecedor = c1.text_input("Fornecedor", key=f"e_forn{v}")
    valor = c2.number_input("Valor unitário (R$) — opcional", min_value=0.0, step=0.01, format="%.2f", key=f"e_vu{v}")
    if valor and qtd:
        st.caption(f"Valor total desta entrada: **{fmt_moeda(valor * qtd)}** "
                   f"({fmt_qtd(qtd)} × {fmt_moeda(valor)})")
    obs = st.text_input("Observação", key=f"e_obs{v}")

    if st.button("Registrar entrada", type="primary", key=f"e_btn{v}"):
        if pid is None or local is None or qtd <= 0:
            st.error("Escolha produto, local e uma quantidade maior que zero.")
            return
        with db.transacao() as con:
            db.registrar(con, data=data_, tipo="ENTRADA", produto_id=pid, quantidade=qtd, local_id=local,
                         validade=validade if tem_val else None, lote=lote or None, nota_fiscal=nf or None,
                         fornecedor=fornecedor or None, valor_unitario=valor or None, observacao=obs or None)
        _limpar("entrada", "Entrada registrada.")


# ---------------------------------------------------------------- transferência
def transferencia():
    v = _versao("transf")
    c1, c2, c3 = st.columns(3)
    data_ = c1.date_input("Data", date.today(), format="DD/MM/YYYY", key=f"t_data{v}")
    with c2:
        origem = ui.escolher_local("De (origem)", key=f"t_orig{v}")
    with c3:
        destino = ui.escolher_local("Para (destino)", key=f"t_dest{v}", excluir=origem, padrao_primeiro=False)
    c1, c2 = st.columns([3, 1])
    with c1:
        pid = ui.escolher_produto("Produto", key=f"t_prod{v}")
    qtd = c2.number_input("Quantidade", min_value=0.0, step=1.0, format="%.3f", key=f"t_qtd{v}")
    atual = _info_saldo(pid, origem)
    # a validade vai junto: sugere a do lote mais antigo que ainda está na origem (dá para trocar)
    lote_origem = db.validade_para_transferir(pid, origem) if pid is not None and origem is not None else None
    c1, c2 = st.columns(2)
    validade = c1.date_input("Validade do produto transferido", lote_origem["validade"] if lote_origem else None,
                             format="DD/MM/YYYY", key=f"t_val{v}_{pid}_{origem}",
                             help="Preenchida com a validade do lote mais antigo na origem. Deixe vazia se não "
                                  "souber.")
    lote_txt = (lote_origem or {}).get("lote")
    lote = c2.text_input("Lote", "" if lote_txt is None or pd.isna(lote_txt) else str(lote_txt),
                         key=f"t_lote{v}_{pid}_{origem}")
    if lote_origem and qtd > lote_origem["resta"] + 1e-9:
        st.caption(f"ℹ️ O lote mais antigo tem só **{fmt_qtd(lote_origem['resta'])}** na origem; o restante deve "
                   "ser de outro lote. Para separar as validades, lance duas transferências.")
    c1, c2 = st.columns(2)
    with c1:
        fun_id, fun_novo = ui.escolher_com_cadastro("Funcionário", "funcionarios", key=f"t_fun{v}")
    obs = c2.text_input("Observação", key=f"t_obs{v}")
    permitir = qtd > atual and st.checkbox("Transferir mesmo com saldo insuficiente", key=f"t_neg{v}")

    if st.button("Registrar transferência", type="primary", key=f"t_btn{v}"):
        if pid is None or origem is None or destino is None or qtd <= 0:
            st.error("Escolha produto, origem, destino e uma quantidade maior que zero.")
        elif qtd > atual and not permitir:
            st.error("Saldo insuficiente na origem.")
        else:
            with db.transacao() as con:
                db.registrar(con, data=data_, tipo="TRANSFERENCIA", produto_id=pid, quantidade=qtd,
                             local_id=origem, local_destino_id=destino, validade=validade,
                             lote=lote.strip() or None,
                             funcionario_id=ui.resolver_cadastro(con, "funcionarios", fun_id, fun_novo),
                             observacao=obs or None)
            _limpar("transf", "Transferência registrada.")


# ---------------------------------------------------------------- devolução
def devolucao():
    v = _versao("dev")
    st.caption("Produto que voltou da fazenda para o depósito (soma no saldo e desconta do consumo da fazenda).")
    c1, c2, c3 = st.columns(3)
    data_ = c1.date_input("Data", date.today(), format="DD/MM/YYYY", key=f"d_data{v}")
    with c2:
        faz_id, faz_novo = ui.escolher_com_cadastro("Fazenda que devolveu", "fazendas", key=f"d_faz{v}")
    with c3:
        local = ui.escolher_local("Volta para o local", key=f"d_local{v}")
    c1, c2 = st.columns([3, 1])
    with c1:
        pid = ui.escolher_produto("Produto", key=f"d_prod{v}")
    qtd = c2.number_input("Quantidade", min_value=0.0, step=1.0, format="%.3f", key=f"d_qtd{v}")
    c1, c2 = st.columns(2)
    with c1:
        fun_id, fun_novo = ui.escolher_com_cadastro("Funcionário", "funcionarios", key=f"d_fun{v}")
    obs = c2.text_input("Observação", key=f"d_obs{v}")

    if st.button("Registrar devolução", type="primary", key=f"d_btn{v}"):
        if pid is None or local is None or qtd <= 0:
            st.error("Escolha produto, local e uma quantidade maior que zero.")
            return
        with db.transacao() as con:
            db.registrar(con, data=data_, tipo="DEVOLUCAO", produto_id=pid, quantidade=qtd, local_id=local,
                         fazenda_id=ui.resolver_cadastro(con, "fazendas", faz_id, faz_novo),
                         funcionario_id=ui.resolver_cadastro(con, "funcionarios", fun_id, fun_novo),
                         observacao=obs or None)
        _limpar("dev", "Devolução registrada.")


# ---------------------------------------------------------------- ajuste
def ajuste():
    v = _versao("aj")
    modo = st.radio("Como ajustar", ["Um produto", "Contagem do local inteiro"], horizontal=True, key=f"a_modo{v}")
    c1, c2, c3 = st.columns(3)
    data_ = c1.date_input("Data", date.today(), format="DD/MM/YYYY", key=f"a_data{v}")
    with c2:
        local = ui.escolher_local("Local", key=f"a_local{v}")
    if modo == "Um produto":
        tipo_motivo = c3.selectbox("Motivo", db.MOTIVOS_AJUSTE, key=f"a_mot{v}",
                                   help="Perdas, avarias, vazamentos, amostras grátis, contagem...")
    else:
        tipo_motivo = "Contagem de inventário"
    motivo = st.text_input("Observação", placeholder="ex.: embalagem furada no transporte, inventário mensal...",
                           key=f"a_obs{v}")

    if modo == "Um produto":
        c1, c2 = st.columns([3, 1])
        with c1:
            pid = ui.escolher_produto("Produto", key=f"a_prod{v}")
        atual = _info_saldo(pid, local)
        if tipo_motivo == "Contagem de inventário":
            contado = c2.number_input("Quantidade contada", min_value=0.0, step=1.0, format="%.3f",
                                      value=float(max(atual, 0)), key=f"a_cont{v}_{pid}_{local}")
            diferenca = round(contado - atual, 4)
        else:
            qtd = c2.number_input("Quantidade", min_value=0.0, step=1.0, format="%.3f", key=f"a_qtd{v}")
            if tipo_motivo == "Amostra grátis":
                sinal = 1
            elif tipo_motivo == "Outro":
                sinal = 1 if st.radio("Efeito", ["Diminui o estoque", "Aumenta o estoque"], horizontal=True,
                                      key=f"a_sinal{v}") == "Aumenta o estoque" else -1
            else:
                sinal = -1
            diferenca = round(sinal * qtd, 4)
        st.markdown(f"Lançamento: **{'+' if diferenca >= 0 else ''}{fmt_qtd(diferenca)}** · {tipo_motivo}")
        if st.button("Registrar ajuste", type="primary", key=f"a_btn{v}"):
            if pid is None or local is None:
                st.error("Escolha produto e local.")
            elif diferenca == 0:
                st.info("Nada a ajustar.")
            else:
                with db.transacao() as con:
                    db.registrar(con, data=data_, tipo="AJUSTE", produto_id=pid, quantidade=diferenca,
                                 local_id=local, motivo=tipo_motivo, observacao=motivo or None)
                _limpar("aj", f"Ajuste registrado ({'+' if diferenca >= 0 else ''}{fmt_qtd(diferenca)} · "
                              f"{tipo_motivo}).")
        return

    if local is None:
        return
    s = db.saldos().query("local_id == @local")[["produto_id", "produto", "unidade", "saldo"]]
    s = s.sort_values("produto").reset_index(drop=True)
    s["contado"] = s["saldo"]
    st.caption("Digite a quantidade contada de cada produto. Para incluir um produto que não aparece aqui, "
               "use o modo **Um produto**.")
    editado = st.data_editor(
        s, hide_index=True, width="stretch", height=450, key=f"a_tab{v}_{local}",
        disabled=["produto", "unidade", "saldo"], column_order=["produto", "unidade", "saldo", "contado"],
        column_config={"produto": "Produto", "unidade": "Un.",
                       "saldo": st.column_config.NumberColumn("No sistema"),
                       "contado": st.column_config.NumberColumn("Contado", min_value=0.0)},
    )
    # célula apagada = "não contei" (não vira zero)
    editado["dif"] = (editado["contado"] - editado["saldo"]).round(4)
    mudou = editado[editado["contado"].notna() & (editado["dif"] != 0)]
    st.markdown(f"**{len(mudou)}** produto(s) com diferença.")
    if len(mudou):
        st.dataframe(mudou[["produto", "saldo", "contado", "dif"]], hide_index=True, width="stretch")
    if st.button("Registrar contagem", type="primary", key=f"a_btn_lote{v}", disabled=mudou.empty):
        with db.transacao() as con:
            for _, r in mudou.iterrows():
                db.registrar(con, data=data_, tipo="AJUSTE", produto_id=int(r["produto_id"]), quantidade=r["dif"],
                             local_id=local, motivo="Contagem de inventário", observacao=motivo or None)
        _limpar("aj", f"Contagem registrada: {len(mudou)} ajuste(s).")
