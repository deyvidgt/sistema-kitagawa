"""Tela de Pedidos de Compra: criar, enviar, acompanhar e receber."""
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import database as db
from .estoque_logica import (
    brl,
    embalagens_para_quantidade,
    fmt_qtd,
    link_whatsapp,
    numero_qtd,
    preparar_recebimento,
    qtd_permitida,
    texto_pedido,
    unidade_de_compra,
)
from .permissoes import usuario_atual
from . import telas_comum as tc
from .telas_comum import SEM_VALOR, avisar, baixar_excel, campo_almoxarifado, formatar_data, mostrar_aviso
from .telas_compras import modelo_recebimento_xlsx
from .utils import agora_brasilia

ICONE_STATUS = {
    db.PED_ABERTO: "📝 Aberto (não enviado)",
    db.PED_ENVIADO: "📤 Enviado",
    db.PED_PARCIAL: "📦 Recebido em parte",
    db.PED_RECEBIDO: "✅ Recebido",
    db.PED_CANCELADO: "❌ Cancelado",
}
FILTROS = {
    "pendentes": "Em andamento",
    "atrasados": "Atrasados",
    "concluidos": "Recebidos",
    "cancelados": "Cancelados",
    "todos": "Todos",
}


def _situacao(linha):
    texto = ICONE_STATUS.get(linha["Status"], linha["Status"])
    if linha.get("Atrasado"):
        texto += " · ⏰ atrasado"
    return texto


def _data_iso(valor):
    return valor.isoformat() if isinstance(valor, date) else ""


def _para_data(texto):
    try:
        return date.fromisoformat(str(texto)[:10])
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Página
# ---------------------------------------------------------------------------

def pagina_pedidos():
    mostrar_aviso()
    st.title("📋 Pedidos de Compra")
    st.caption("Registre o que foi pedido a cada fornecedor e acompanhe até a mercadoria chegar. "
               "Peças já pedidas não voltam a ser sugeridas na lista de compras.")
    from .configuracoes import eh_admin, secao_empresa
    if eh_admin():
        with st.expander("🏢 Nome da empresa nos pedidos"):
            secao_empresa(db.obter_configuracoes())

    todos = db.obter_pedidos()
    pendentes = todos[todos["Status"].isin(db.STATUS_PENDENTES)]
    atrasados = int(todos["Atrasado"].sum())
    tc.cartoes([
        (int((todos["Status"] == db.PED_ABERTO).sum()), "não enviados", tc.CINZA),
        (int(todos["Status"].isin([db.PED_ENVIADO, db.PED_PARCIAL]).sum()), "aguardando entrega", tc.AZUL),
        (atrasados, "atrasados", tc.VERMELHO if atrasados else tc.VERDE),
        (brl(pendentes["Valor_Pendente"].sum()), "valor a receber", tc.VERDE),
    ])

    aba_lista, aba_novo, aba_desempenho = st.tabs(["📋 Pedidos", "➕ Novo pedido", "📈 Fornecedores e preços"])
    with aba_lista:
        _lista_pedidos(todos)
    with aba_novo:
        _novo_pedido()
    with aba_desempenho:
        _desempenho()


def _lista_pedidos(todos):
    if todos.empty:
        st.info("Nenhum pedido ainda. Crie em **➕ Novo pedido** ou pela tela **Reposição** (botão *Gerar pedidos de compra*).")
        return
    c1, c2 = st.columns([2, 1])
    # O filtro só pode mudar antes de o rádio ser desenhado (o "Novo pedido" vem depois na página)
    if st.session_state.pop("_ped_filtro_pendente", None):
        st.session_state["ped_filtro"] = "pendentes"
    st.session_state.setdefault("ped_filtro", "pendentes")
    filtro = c1.radio("Mostrar", list(FILTROS), format_func=FILTROS.get, horizontal=True, key="ped_filtro")
    fornecedores = ["Todos"] + sorted(todos["Fornecedor"].unique().tolist())
    fornecedor = c2.selectbox("Fornecedor", fornecedores, key="ped_fornecedor")

    lista = todos
    if filtro == "pendentes":
        lista = lista[lista["Status"].isin(db.STATUS_PENDENTES)]
    elif filtro == "atrasados":
        lista = lista[lista["Atrasado"]]
    elif filtro == "concluidos":
        lista = lista[lista["Status"] == db.PED_RECEBIDO]
    elif filtro == "cancelados":
        lista = lista[lista["Status"] == db.PED_CANCELADO]
    if fornecedor != "Todos":
        lista = lista[lista["Fornecedor"] == fornecedor]
    lista = lista.reset_index(drop=True)

    if lista.empty:
        st.info("Nenhum pedido com esse filtro.")
    else:
        tabela = pd.DataFrame({
            "Pedido": lista["Numero_Formatado"],
            "Fornecedor": lista["Fornecedor"],
            "Situação": [_situacao(l) for _, l in lista.iterrows()],
            "Recebido": lista["Percentual_Recebido"],
            "Criado em": [formatar_data(d, com_hora=False) for d in lista["Criado_Em"]],
            "Previsão": [formatar_data(d, com_hora=False) if d else "—" for d in lista["Previsao_Entrega"]],
            "Itens": lista["Itens"],
            "Valor": lista["Valor_Total"],
            "A receber": lista["Valor_Pendente"],
        })
        evento = st.dataframe(
            tabela, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
            key="ped_tabela",
            column_config={
                "Recebido": st.column_config.ProgressColumn("Recebido", min_value=0, max_value=100, format="%d%%"),
                "Valor": st.column_config.NumberColumn(format="R$ %.2f"),
                "A receber": st.column_config.NumberColumn(format="R$ %.2f"),
            },
        )
        linhas = evento.selection.rows if evento is not None else []
        selecao = linhas[0] if linhas else None
        # Só abre outro pedido quando a pessoa clica numa linha: a posição marcada continua a mesma quando a
        # lista muda (pedido recebido sai dos pendentes, troca de filtro) e apontaria para outro pedido.
        if selecao != st.session_state.get("_ped_selecao"):
            st.session_state["_ped_selecao"] = selecao
            if selecao is not None and selecao < len(lista):
                st.session_state["ped_aberto"] = lista.iloc[selecao]["ID"]
        if "ped_aberto" not in st.session_state:
            st.caption("👆 Selecione um pedido para ver os detalhes, enviar ou receber.")

    aberto = st.session_state.get("ped_aberto")
    if aberto and aberto in set(todos["ID"]):
        detalhe_pedido(aberto)


# ---------------------------------------------------------------------------
# Detalhe
# ---------------------------------------------------------------------------

def detalhe_pedido(id_pedido):
    pedido = db.obter_pedido(id_pedido)
    if pedido is None:
        return
    itens = db.obter_itens_pedido(id_pedido)
    numero = pedido["Numero_Formatado"]
    st.divider()
    with st.container(border=True):
        a, b = st.columns([3, 1])
        a.markdown(f"### {numero} · {pedido['Fornecedor']}")
        a.caption(_situacao(pedido))
        if b.button("✖ Fechar", key=f"ped_fechar_{id_pedido}", width="stretch"):
            st.session_state.pop("ped_aberto", None)
            st.session_state.pop("ped_tabela", None)
            st.rerun()

        previsao = _para_data(pedido["Previsao_Entrega"])
        rotulo_prev, cor_prev = "previsão de entrega", tc.CINZA
        if previsao and pedido["Status"] in db.STATUS_PENDENTES:
            dias = (previsao - agora_brasilia().date()).days
            rotulo_prev += " · " + (f"{abs(dias)} dia(s) de atraso" if dias < 0
                                    else ("hoje" if dias == 0 else f"em {dias} dia(s)"))
            cor_prev = tc.VERMELHO if dias < 0 else tc.AZUL
        tc.cartoes([
            (brl(pedido["Valor_Total"]), "valor do pedido"),
            (brl(pedido["Valor_Pendente"]), "a receber"),
            (previsao.strftime("%d/%m/%Y") if previsao else "—", rotulo_prev, cor_prev),
            (f"{pedido['Percentual_Recebido']}%", "recebido", tc.VERDE),
        ])
        st.progress(pedido["Percentual_Recebido"] / 100)
        st.caption(
            f"Criado em {formatar_data(pedido['Criado_Em'])}" + (f" por {pedido['Criado_Por']}" if pedido["Criado_Por"] else "")
            + (f" · enviado em {formatar_data(pedido['Enviado_Em'])}" if pedido["Enviado_Em"] else "")
            + (f" · concluído em {formatar_data(pedido['Concluido_Em'])}" if pedido["Concluido_Em"] else "")
            + (f" · {pedido['Observacao']}" if pedido["Observacao"] else "")
        )

        st.dataframe(
            pd.DataFrame({
                "Código": itens["Codigo"], "Peça": itens["Nome_Peca"],
                "Comprado": [f"{fmt_qtd(q)} {u}" for q, u in zip(itens["Qtd_Compra"], itens["Unidade_Compra"])],
                "Pedido": itens["Qtd_Pedida"], "Recebido": itens["Qtd_Recebida"], "Falta": itens["Pendente"],
                "Un.": itens["Unidade"], "Custo unit.": itens["Custo_Unitario"], "Total": itens["Total"],
            }),
            hide_index=True, width="stretch",
            column_config={"Pedido": st.column_config.NumberColumn(format="%g"),
                           "Recebido": st.column_config.NumberColumn(format="%g"),
                           "Falta": st.column_config.NumberColumn(format="%g"),
                           "Custo unit.": st.column_config.NumberColumn(format="R$ %.2f"),
                           "Total": st.column_config.NumberColumn(format="R$ %.2f")},
        )
        _acoes_pedido(pedido, itens)

        eventos = db.obter_eventos_pedido(id_pedido)
        with st.expander(f"🕒 Histórico do pedido ({len(eventos)})"):
            for _, ev in eventos.iterrows():
                st.markdown(f"**{ev['Evento']}** · {formatar_data(ev['Data_Hora'])}"
                            + (f" · {ev['Usuario']}" if ev["Usuario"] else "")
                            + (f"  \n<small>{ev['Detalhe']}</small>" if ev["Detalhe"] else ""), unsafe_allow_html=True)


def _dados_fornecedor(nome):
    forn = db.obter_fornecedores()
    linha = forn[forn["Nome"] == nome]
    return linha.iloc[0].to_dict() if not linha.empty else {}


def _acoes_pedido(pedido, itens):
    status, id_pedido = pedido["Status"], pedido["ID"]
    info = _dados_fornecedor(pedido["Fornecedor"])
    cfg = db.obter_configuracoes()

    c_pdf, c_excel, c_previsao, c_cancelar = st.columns(4)
    c_pdf.download_button(
        "📄 PDF do pedido", data=_pdf_pedido(pedido, itens, info, cfg), mime="application/pdf",
        file_name=f"{pedido['Numero_Formatado']}_{pedido['Fornecedor'][:20]}.pdf", width="stretch",
        key=f"ped_pdf_{id_pedido}",
    )
    c_excel.download_button(
        "⬇️ Excel", data=baixar_excel({pedido["Numero_Formatado"]: itens.drop(columns=["ID"])}),
        file_name=f"{pedido['Numero_Formatado']}.xlsx", width="stretch", key=f"ped_xlsx_{id_pedido}",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    if status in db.STATUS_PENDENTES:
        with c_previsao.popover("📅 Previsão", width="stretch"):
            nova = st.date_input("Nova previsão de entrega", value=_para_data(pedido["Previsao_Entrega"]) or agora_brasilia().date(),
                                 format="DD/MM/YYYY", key=f"ped_prev_{id_pedido}")
            if st.button("Salvar previsão", key=f"ped_prev_ok_{id_pedido}"):
                try:
                    db.alterar_previsao_pedido(id_pedido, _data_iso(nova))
                except ValueError as erro:
                    st.error(str(erro))
                else:
                    avisar("success", f"Previsão de {pedido['Numero_Formatado']} alterada.")
                    st.rerun()
        with c_cancelar.popover("❌ Cancelar", width="stretch"):
            texto = "Cancela o que ainda falta chegar (o que já foi recebido continua no estoque)." if status == db.PED_PARCIAL \
                else "O pedido deixa de contar como 'já pedido' na lista de compras."
            st.write(texto)
            motivo = st.text_input("Motivo", key=f"ped_motivo_{id_pedido}", placeholder="Ex.: fornecedor sem estoque")
            if st.button("Sim, cancelar pedido", type="primary", key=f"ped_cancelar_{id_pedido}"):
                try:
                    db.cancelar_pedido(id_pedido, motivo)
                except ValueError as erro:
                    st.error(str(erro))
                else:
                    st.session_state.pop("ped_tabela", None)
                    avisar("success", f"Pedido {pedido['Numero_Formatado']} cancelado.")
                    st.rerun()

    if status == db.PED_ABERTO:
        st.markdown("##### 📤 Enviar ao fornecedor")
        mensagem = texto_pedido(
            pedido["Fornecedor"],
            itens.rename(columns={"Nome_Peca": "Nome", "Qtd_Pedida": "Qtd"}),
            empresa=cfg["nome_empresa"],
        ).replace("Gostaria de solicitar", f"Pedido {pedido['Numero_Formatado']}. Gostaria de solicitar")
        st.code(mensagem, language=None)
        c1, c2 = st.columns(2)
        link = link_whatsapp(info.get("Telefone"), mensagem)
        if link:
            c1.link_button("💬 Abrir no WhatsApp", link, width="stretch")
        prazo = int(info.get("Prazo_Entrega_Dias") or cfg["prazo_padrao_dias"])
        previsao = c2.date_input("Previsão de entrega", value=agora_brasilia().date() + timedelta(days=prazo),
                                 format="DD/MM/YYYY", key=f"ped_envio_prev_{id_pedido}",
                                 help=f"Sugerida pelo prazo do fornecedor ({prazo} dias)")
        if st.button("✅ Marcar como enviado", type="primary", key=f"ped_enviar_{id_pedido}", width="stretch"):
            try:
                db.marcar_pedido_enviado(id_pedido, _data_iso(previsao))
            except ValueError as erro:
                st.error(str(erro))
            else:
                avisar("success", f"{pedido['Numero_Formatado']} marcado como enviado. Previsão: {previsao:%d/%m/%Y}.")
                st.rerun()

    if status in db.STATUS_PENDENTES and float(itens["Pendente"].sum()) > 1e-9:
        _receber(pedido, itens)


def _receber(pedido, itens):
    id_pedido = pedido["ID"]
    st.markdown("##### 📦 Chegou mercadoria deste pedido?")
    st.caption("Ajuste a coluna **Chegou agora** (já vem com o que falta). Zere o que não veio. O estoque é atualizado na hora.")
    n = st.session_state.setdefault(f"ped_receb_n_{id_pedido}", 0)
    pendentes = itens[itens["Pendente"] > 1e-9].reset_index(drop=True)

    with st.expander("📄 Prefere planilha? Baixe, preencha e envie"):
        # Planilha na unidade de compra do pedido (ex.: caixas), com o preço da embalagem
        modelo = pd.DataFrame({
            "Codigo": pendentes["Codigo"], "Nome": pendentes["Nome_Peca"], "Fornecedor": pedido["Fornecedor"],
            "Unidade": pendentes["Unidade_Compra"], "Qtd_Pedida": pendentes["Pendente_Compra"],
            "Custo_Unitario": pendentes["Custo_Compra"],
        })
        st.download_button(
            "⬇️ Planilha de recebimento deste pedido", data=modelo_recebimento_xlsx(modelo),
            file_name=f"recebimento_{pedido['Numero_Formatado']}.xlsx", key=f"ped_modelo_{id_pedido}",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        arquivo = st.file_uploader("Planilha preenchida", type=["xlsx", "xls", "csv"], key=f"ped_arquivo_{id_pedido}_{n}")
        if arquivo is not None:
            try:
                bruto = pd.read_csv(arquivo, sep=None, engine="python", dtype=str) if arquivo.name.lower().endswith(".csv") \
                    else pd.read_excel(arquivo, sheet_name=0, dtype=str)
                prep = preparar_recebimento(
                    bruto, pendentes["Codigo"].tolist(), unidades=dict(zip(pendentes["Codigo"], pendentes["Unidade"])),
                    fatores=dict(zip(pendentes["Codigo"], pendentes["Qtd_Por_Embalagem"])),
                )
            except Exception as erro:
                st.error(f"Não consegui ler o arquivo: {erro}")
            else:
                fora = prep[prep["Situacao"] == "Erro: código não cadastrado"]
                if not fora.empty:
                    st.warning("Estas linhas não pertencem ao pedido e serão ignoradas: " + ", ".join(fora["Codigo"]))
                vindos = prep[prep["Situacao"] == "Entrar"]
                st.session_state[f"ped_planilha_{id_pedido}"] = {
                    "qtd": dict(zip(vindos["Codigo"], vindos["Qtd_Recebida"])),
                    "custo": {c: v for c, v in zip(vindos["Codigo"], vindos["Custo_Unitario"]) if v is not None},
                    "nf": next((nf for nf in vindos["Nota_Fiscal"] if nf), ""),
                }
                st.success(f"Planilha lida: {len(vindos)} item(ns) preenchidos. Confira a tabela abaixo e confirme.")

    da_planilha = st.session_state.get(f"ped_planilha_{id_pedido}") or {}
    qtd_planilha, custo_planilha = da_planilha.get("qtd"), da_planilha.get("custo", {})
    base = pd.DataFrame({
        "Código": pendentes["Codigo"],
        "Peça": pendentes["Nome_Peca"],
        "Falta": pendentes["Pendente"],
        "Un.": pendentes["Unidade"],
        "Chegou agora": [float(qtd_planilha.get(str(c).upper(), 0)) if qtd_planilha is not None else float(p)
                         for c, p in zip(pendentes["Codigo"], pendentes["Pendente"])],
        "Custo unit.": [float(custo_planilha.get(str(c).upper(), cu)) for c, cu in zip(pendentes["Codigo"], pendentes["Custo_Unitario"])],
    })
    editado = st.data_editor(
        base, hide_index=True, width="stretch", key=f"ped_editor_{id_pedido}_{n}",
        disabled=["Código", "Peça", "Falta", "Un."],
        column_config={
            "Falta": st.column_config.NumberColumn(format="%g"),
            "Chegou agora": st.column_config.NumberColumn(min_value=0, format="%g",
                                                          help="Na unidade do estoque (coluna Un.); L, kg e m aceitam vírgula"),
            "Custo unit.": st.column_config.NumberColumn(min_value=0.0, format="R$ %.2f"),
        },
    )
    excesso = editado[editado["Chegou agora"].fillna(0) > editado["Falta"] + 1e-9]
    quebrados = [c for c, q, u in zip(editado["Código"], editado["Chegou agora"].fillna(0), editado["Un."])
                 if not qtd_permitida(q, u)]
    chegou = editado[editado["Chegou agora"].fillna(0) > 0]
    mecanicos = db.obter_lista("mecanicos")
    nome_logado = (usuario_atual() or {}).get("Nome", "")
    c1, c2 = st.columns(2)
    nf = c1.text_input("Nota fiscal", value=da_planilha.get("nf", ""), key=f"ped_nf_{id_pedido}_{n}", placeholder="NF 12345")
    responsavel = c2.selectbox(
        "Quem recebeu", [SEM_VALOR] + mecanicos, key=f"ped_resp_{id_pedido}_{n}",
        index=([SEM_VALOR] + mecanicos).index(nome_logado) if nome_logado in mecanicos else 0,
        format_func=lambda x: x or "— selecione —",
    )
    almox_receb = campo_almoxarifado(f"ped_almox_{id_pedido}_{n}", "Chegou em qual almoxarifado?")
    bloqueio = None
    if quebrados:
        bloqueio = "Quantidade com vírgula em peça contada (só L, kg e m aceitam): " + ", ".join(quebrados) + "."
    elif not excesso.empty:
        bloqueio = "Quantidade acima do que falta em: " + ", ".join(excesso["Código"]) + ". Se veio a mais, lance o excedente como Entrada avulsa."
    elif chegou.empty:
        bloqueio = "Informe o que chegou em pelo menos uma linha."
    if bloqueio:
        st.info(bloqueio)
    valor = float((chegou["Chegou agora"] * chegou["Custo unit."]).sum()) if not chegou.empty else 0.0
    if st.button(f"✅ Confirmar recebimento · {len(chegou)} item(ns) · {brl(valor)}",
                 type="primary", width="stretch", disabled=bool(bloqueio), key=f"ped_receber_{id_pedido}_{n}"):
        try:
            resultado = db.receber_pedido(
                id_pedido,
                [{"codigo": l["Código"], "quantidade": numero_qtd(l["Chegou agora"]), "custo": float(l["Custo unit."])}
                 for _, l in chegou.iterrows()],
                nota_fiscal=nf, responsavel=responsavel, almoxarifado=almox_receb,
            )
        except (ValueError, db.PecaNaoEncontrada, db.EstoqueConcorrente) as erro:
            st.error(f"Nada foi lançado: {erro}")
            return
        st.session_state[f"ped_receb_n_{id_pedido}"] = n + 1
        st.session_state.pop(f"ped_planilha_{id_pedido}", None)
        st.session_state.pop("ped_tabela", None)
        fim = "Pedido completo! ✅" if resultado["status"] == db.PED_RECEBIDO else "Ainda falta receber parte do pedido."
        avisar("success", f"Recebimento registrado: {resultado['itens']} item(ns), {brl(resultado['valor'])}. {fim}")
        st.rerun()


def _pdf_pedido(pedido, itens, fornecedor, cfg):
    from .relatorio_pdf import gerar_pdf_pedido

    return gerar_pdf_pedido(pedido, itens, fornecedor, empresa=cfg["nome_empresa"],
                            usuario=(usuario_atual() or {}).get("Nome", ""))


# ---------------------------------------------------------------------------
# Novo pedido
# ---------------------------------------------------------------------------

def _novo_pedido():
    fornecedores = db.obter_fornecedores()
    if fornecedores.empty:
        st.info("Cadastre um fornecedor primeiro (Gestão → Fornecedores).")
        return
    pecas = db.obter_pecas()
    n = st.session_state.setdefault("ped_novo_n", 0)
    fornecedor = st.selectbox("Fornecedor", fornecedores["Nome"].tolist(), key=f"ped_novo_forn_{n}")
    do_fornecedor = pecas[pecas["Fornecedor"] == fornecedor]
    a_repor = do_fornecedor[do_fornecedor["Quantidade_Atual"] <= do_fornecedor["Quantidade_Minima"]]
    rotulos = {str(r["Codigo"]): f"{r['Nome']} · {r['Codigo']} (saldo {fmt_qtd(r['Quantidade_Atual'], r['Unidade'])})"
               for _, r in pecas.iterrows()}
    escolhidas = st.multiselect(
        "Peças do pedido", pecas["Codigo"].astype(str).tolist(), default=a_repor["Codigo"].astype(str).tolist(),
        format_func=lambda c: rotulos.get(c, c), key=f"ped_novo_pecas_{n}_{fornecedor}",
        help="Já vêm marcadas as peças deste fornecedor que estão no mínimo ou abaixo.", placeholder="Escolha uma ou mais opções",
    )
    if not escolhidas:
        st.caption("Escolha as peças para montar o pedido.")
        return
    em_pedido = db.em_pedido_por_peca()
    sel = pecas.set_index(pecas["Codigo"].astype(str)).loc[escolhidas]
    compra = [unidade_de_compra(e, f, u) for e, f, u in zip(sel["Embalagem_Compra"], sel["Qtd_Por_Embalagem"], sel["Unidade"])]
    fatores = [f for _, f in compra]
    # Completa o máximo (ou passa do mínimo), arredondado para embalagens fechadas
    falta = [max(float(ma or 0) - float(sa), float(mi) - float(sa) + 1, 1) for sa, mi, ma in
             zip(sel["Quantidade_Atual"], sel["Quantidade_Minima"], sel["Estoque_Maximo"])]
    sugestao = [embalagens_para_quantidade(q, f, u) for q, f, u in zip(falta, fatores, sel["Unidade"])]
    base = pd.DataFrame({
        "Código": escolhidas, "Peça": sel["Nome"].tolist(),
        "Saldo": [fmt_qtd(q, u) for q, u in zip(sel["Quantidade_Atual"], sel["Unidade"])],
        "Já pedido": [fmt_qtd(em_pedido.get(c.upper(), 0), u) if em_pedido.get(c.upper()) else "" for c, u in
                      zip(escolhidas, sel["Unidade"])],
        "Quantidade": [float(q) for q in sugestao], "Compra em": [r for r, _ in compra],
        "Preço": [round(float(c) * f, 2) for c, f in zip(sel["Custo_Unitario"], fatores)],
    })
    editado = st.data_editor(
        base, hide_index=True, width="stretch", key=f"ped_novo_editor_{n}_{fornecedor}_{len(escolhidas)}",
        disabled=["Código", "Peça", "Saldo", "Já pedido", "Compra em"],
        column_config={"Quantidade": st.column_config.NumberColumn(min_value=0, format="%g",
                                                                   help="Na unidade de compra (coluna 'Compra em')"),
                       "Preço": st.column_config.NumberColumn(min_value=0.0, format="R$ %.2f",
                                                              help="Preço por unidade de compra (caixa, balde…)")},
    )
    if any(base["Já pedido"]):
        st.warning("Algumas peças já estão em outro pedido ainda não recebido (coluna **Já pedido**). Confira para não pedir em dobro.")
    total = float((editado["Quantidade"].fillna(0) * editado["Preço"].fillna(0)).sum())
    c1, c2 = st.columns(2)
    obs = c1.text_input("Observação (opcional)", key=f"ped_novo_obs_{n}")
    c2.metric("Total do pedido", brl(total))
    if st.button("💾 Criar pedido", type="primary", width="stretch", key=f"ped_novo_ok_{n}"):
        try:
            novo = db.criar_pedido(fornecedor, [
                {"codigo": l["Código"], "quantidade": numero_qtd(float(l["Quantidade"] or 0) * f),
                 "custo": round(float(l["Preço"] or 0) / f, 6)}
                for (_, l), f in zip(editado.iterrows(), fatores)
            ], observacao=obs)
        except (ValueError, db.PecaNaoEncontrada) as erro:
            st.error(str(erro))
            return
        st.session_state["ped_novo_n"] = n + 1
        st.session_state["ped_aberto"] = novo["ID"]
        st.session_state.pop("ped_tabela", None)
        st.session_state["_ped_filtro_pendente"] = True  # aplicado na próxima execução, antes do rádio
        avisar("success", f"Pedido {db.numero_pedido(novo['Numero'])} criado. Abra-o na aba Pedidos para enviar ao fornecedor.")
        st.rerun()


# ---------------------------------------------------------------------------
# Desempenho e preços
# ---------------------------------------------------------------------------

def _desempenho():
    st.markdown("##### 🏭 Pontualidade dos fornecedores")
    desempenho = db.desempenho_fornecedores()
    if desempenho.empty:
        st.info("Aparece aqui depois que houver pedidos recebidos.")
    else:
        st.dataframe(
            desempenho.rename(columns={"Prazo_Medio_Dias": "Prazo real (dias)", "No_Prazo_Percentual": "Entregas no prazo",
                                       "Valor_Comprado": "Valor comprado"}),
            hide_index=True, width="stretch",
            column_config={"Entregas no prazo": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%"),
                           "Valor comprado": st.column_config.NumberColumn(format="R$ %.2f")},
        )

    st.markdown("##### 💲 Histórico de preços de uma peça")
    pecas = db.obter_pecas()
    rotulos = {str(r["Codigo"]): f"{r['Nome']} · {r['Codigo']}" for _, r in pecas.iterrows()}
    codigo = st.selectbox("Peça", pecas["Codigo"].astype(str).tolist(), index=None, format_func=lambda c: rotulos.get(c, c),
                          placeholder="Escolha uma peça para ver quanto foi pago em cada compra", key="ped_preco_peca")
    if codigo:
        mostrar_historico_precos(codigo)


def mostrar_historico_precos(codigo):
    hist = db.historico_precos(codigo)
    if hist.empty:
        st.caption("Nenhuma compra com preço registrado para esta peça.")
        return
    ultimo, menor, maior = hist["Custo_Unitario"].iloc[-1], hist["Custo_Unitario"].min(), hist["Custo_Unitario"].max()
    tc.cartoes([
        (brl(ultimo), "último preço"),
        (brl(menor), f"menor preço · {hist.loc[hist['Custo_Unitario'].idxmin(), 'Fornecedor'] or '—'}", tc.VERDE),
        (brl(maior), f"maior preço · {hist.loc[hist['Custo_Unitario'].idxmax(), 'Fornecedor'] or '—'}", tc.LARANJA),
    ])
    fig = go.Figure()
    for fornecedor, parte in hist.assign(Fornecedor=hist["Fornecedor"].replace("", "Sem fornecedor")).groupby("Fornecedor"):
        fig.add_trace(go.Scatter(x=parte["Data_Hora_dt"], y=parte["Custo_Unitario"], mode="lines+markers", name=fornecedor))
    fig.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10), yaxis_title="R$ por unidade", legend=dict(orientation="h"))
    st.plotly_chart(fig, width="stretch")
    st.dataframe(
        pd.DataFrame({"Data": [formatar_data(d) for d in hist["Data_Hora"]], "Fornecedor": hist["Fornecedor"],
                      "Preço unit.": hist["Custo_Unitario"], "Qtd": hist["Quantidade"], "Documento": hist["Documento"]}
                     ).iloc[::-1],
        hide_index=True, width="stretch",
        column_config={"Preço unit.": st.column_config.NumberColumn(format="R$ %.2f")},
    )
