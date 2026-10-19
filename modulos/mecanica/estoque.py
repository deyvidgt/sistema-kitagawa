"""Telas do módulo de Estoque de Peças: Início e Entrada/Saída.

As demais telas ficam em telas_consulta, telas_compras e telas_cadastro; este módulo
continua expondo todas, para o app.py e os testes.
"""
import pandas as pd
import streamlit as st

from . import database as db
from .estoque_logica import brl, descrever_embalagem, fator_embalagem, fmt_qtd, numero_qtd, situacao
from .navegacao import ir_para
from .permissoes import pode, pode_abrir, usuario_atual
from .telas_compras import secao_recebimento_planilha
from . import telas_comum as tc
from .telas_comum import (
    avisar,
    campo_destino,
    campo_qtd,
    EMOJI_TIPO,
    fmt_delta,
    formatar_data,
    mapa_maquinas_por_peca,
    mostrar_aviso,
    MOTIVOS_AJUSTE,
    ROTULO_TRANSFERENCIA,
    ROTULOS_MOVIMENTO,
    seletor_peca,
    SEM_VALOR,
)
from .telas_consulta import tabela_movimentacoes
from .utils import agora_brasilia


# ---------------------------------------------------------------------------
# 🏠 Início
# ---------------------------------------------------------------------------

def pagina_inicio():
    mostrar_aviso()
    agora = agora_brasilia()
    st.title("📦 Estoque de Peças")
    st.caption(f"{db.obter_configuracoes()['nome_empresa']} · visão geral do almoxarifado · {agora.strftime('%d/%m/%Y %H:%M')}")

    df = db.obter_pecas()
    movs_recentes = db.obter_movimentacoes(limite=8)
    hoje = agora.strftime("%Y-%m-%d")
    movs_hoje = db.obter_movimentacoes(data_inicio=hoje, data_fim=hoje)

    em_falta = df[df["Quantidade_Atual"] <= 0]
    repor = df[(df["Quantidade_Atual"] > 0) & (df["Quantidade_Atual"] <= df["Quantidade_Minima"])]

    # vermelho/amarelo só quando há algo a resolver
    tc.cartoes([
        (len(df), "peças cadastradas", tc.CINZA),
        (brl(df["Valor_Total"].sum()), "valor em estoque", tc.VERDE),
        (len(em_falta), "em falta", tc.VERMELHO if len(em_falta) else tc.VERDE),
        (len(repor), "abaixo do mínimo", tc.AMARELO if len(repor) else tc.VERDE),
        (len(movs_hoje), "lançamentos hoje", tc.AZUL),
    ])

    pedidos_pendentes = db.obter_pedidos(status=db.STATUS_PENDENTES)
    atrasados = pedidos_pendentes[pedidos_pendentes["Atrasado"]]
    nao_enviados = pedidos_pendentes[pedidos_pendentes["Status"] == db.PED_ABERTO]
    if (len(atrasados) or len(nao_enviados)) and pode_abrir("pedidos"):
        partes = ([f"⏰ **{len(atrasados)} pedido(s) de compra atrasado(s)**: "
                   + ", ".join(f"{p} ({f})" for p, f in zip(atrasados["Numero_Formatado"], atrasados["Fornecedor"]))]
                  if len(atrasados) else [])
        partes += [f"📝 {len(nao_enviados)} pedido(s) criado(s) e ainda não enviado(s) ao fornecedor"] if len(nao_enviados) else []
        a, b = st.columns([4, 1], vertical_alignment="center")
        a.warning("  \n".join(partes))
        if b.button("📋 Ver pedidos", width="stretch", key="inicio_pedidos"):
            ir_para("pedidos")

    st.markdown("#### O que você quer fazer agora?")
    acoes = [
        ("📥 Chegou peça\n(Entrada)", "movimentar", {"mov_tipo": db.ENTRADA}),
        ("📤 Retirar peça\n(Saída)", "movimentar", {"mov_tipo": db.SAIDA}),
        ("🔎 Procurar\numa peça", "consultar", {}),
        ("🛒 Ver o que\nprecisa comprar", "reposicao", {}),
        ("➕ Cadastrar\npeça nova", "cadastro", {}),
        ("⚖️ Conferir saldo\n(Inventário)", "movimentar", {"mov_tipo": db.AJUSTE}),
    ]
    acao_por_tipo = {db.ENTRADA: "entrada", db.SAIDA: "saida", db.AJUSTE: "ajuste"}
    acoes = [
        a for a in acoes
        if pode_abrir(a[1]) and (a[1] != "movimentar" or pode(acao_por_tipo[a[2]["mov_tipo"]]))
    ]
    linhas = [acoes[i:i + 3] for i in range(0, len(acoes), 3)]
    for linha in linhas:
        colunas = st.columns(3)
        for coluna, (rotulo, destino, estado) in zip(colunas, linha):
            if coluna.button(rotulo, key=f"inicio_{rotulo}", width="stretch", type="primary" if destino == "movimentar" else "secondary"):
                ir_para(destino, **estado)

    st.write("")
    col_alerta, col_movs = st.columns([1, 1])
    with col_alerta:
        st.markdown("#### ⚠️ Precisa de atenção")
        atencao = pd.concat([em_falta, repor])
        if atencao.empty:
            st.success("Tudo certo! Nenhuma peça em falta ou abaixo do mínimo.")
        else:
            for _, peca in atencao.head(8).iterrows():
                with st.container(border=True):
                    a, b = st.columns([3, 1])
                    a.markdown(f"{situacao(peca['Quantidade_Atual'], peca['Quantidade_Minima'])} **{peca['Nome']}**")
                    a.caption(
                        f"`{peca['Codigo']}` · saldo {fmt_qtd(peca['Quantidade_Atual'], peca['Unidade'])} · "
                        f"mínimo {fmt_qtd(peca['Quantidade_Minima'])}"
                        + (f" · 📍 {peca['Localizacao']}" if peca["Localizacao"] else "")
                    )
                    if pode("entrada") and b.button("Repor", key=f"inicio_repor_{peca['Codigo']}", width="stretch"):
                        ir_para("movimentar", mov_tipo=db.ENTRADA, mov_codigo=peca["Codigo"])
            if len(atencao) > 8:
                st.caption(f"…e mais {len(atencao) - 8} peça(s).")
            if pode_abrir("reposicao") and st.button("🛒 Abrir lista de compras completa", width="stretch"):
                ir_para("reposicao")

    with col_movs:
        st.markdown("#### 🕒 Últimos lançamentos")
        if movs_recentes.empty:
            st.info("Nenhum lançamento ainda. Use **📥 Chegou peça** ou **📤 Retirar peça** para começar.")
        else:
            for _, mov in movs_recentes.iterrows():
                riscado = " ~~(estornado)~~" if mov["Estornado"] else ""
                st.markdown(
                    f"{EMOJI_TIPO.get(mov['Tipo'], mov['Tipo'])} · **{fmt_delta(mov['Quantidade'])}** {mov['Nome_Peca']}{riscado}  \n"
                    f"<small>{formatar_data(mov['Data_Hora'])} · {mov['Responsavel'] or '—'}"
                    f"{' · ' + mov['Maquina'] if mov['Maquina'] else ''}</small>",
                    unsafe_allow_html=True,
                )
            if pode_abrir("historico") and st.button("🧾 Ver histórico completo", width="stretch"):
                ir_para("historico")

    with st.expander("❓ Primeira vez aqui? Veja como usar em 4 passos"):
        st.markdown(
            """
1. **Cadastre suas peças** em *➕ Cadastrar Peça* (uma a uma ou importando uma planilha do Excel).
2. **Quando chegar mercadoria**, clique em *📥 Chegou peça*, escolha a peça, digite a quantidade e confirme.
3. **Quando alguém retirar uma peça**, use *📤 Retirar peça* e informe quem retirou e para qual máquina.
   Peças lançadas numa **Ordem de Serviço** já saem do estoque sozinhas.
4. **Uma vez por semana**, abra *🛒 Reposição* para ver o que comprar — o sistema monta a lista
   e o texto do pedido para mandar ao fornecedor pelo WhatsApp.

💡 Errou um lançamento? Em *🧾 Histórico*, selecione a linha e clique em **↩️ Estornar**.
            """
        )


# ---------------------------------------------------------------------------
# 🔄 Movimentar (entrada / saída / ajuste)
# ---------------------------------------------------------------------------

def pagina_movimentar():
    mostrar_aviso()
    st.title("🔄 Entrada e Saída de Peças")
    st.caption("Registre aqui tudo o que entra ou sai do almoxarifado. Siga os passos 1, 2 e 3.")

    df = db.obter_pecas()
    if df.empty:
        st.info("Ainda não há peças cadastradas.")
        if st.button("➕ Cadastrar a primeira peça", type="primary"):
            ir_para("cadastro")
        return

    locais = db.obter_almoxarifados()
    rotulos = dict(ROTULOS_MOVIMENTO)
    if len(locais) > 1:
        rotulos[ROTULO_TRANSFERENCIA] = db.TRANSFERENCIA
    acao_por_tipo = {db.ENTRADA: "entrada", db.SAIDA: "saida", db.AJUSTE: "ajuste", db.TRANSFERENCIA: "ajuste"}
    permitidos = [r for r, t in rotulos.items() if pode(acao_por_tipo[t])]
    if not permitidos:
        st.info("🔒 Seu perfil de usuário só pode consultar o estoque.")
        return
    tipo_pedido = st.session_state.pop("mov_tipo", None)
    rotulo_por_tipo = {t: r for r, t in rotulos.items()}
    if tipo_pedido in rotulo_por_tipo:
        st.session_state["mov_tipo_sel"] = rotulo_por_tipo[tipo_pedido]
    if st.session_state.get("mov_tipo_sel") not in permitidos:
        st.session_state["mov_tipo_sel"] = permitidos[0]

    rotulo_tipo = st.radio("O que você vai fazer?", permitidos, key="mov_tipo_sel", horizontal=True)
    if not rotulo_tipo:
        st.info("👆 Escolha **Entrada**, **Saída** ou **Ajuste de inventário**.")
        return
    tipo = rotulos[rotulo_tipo]
    explicacao = {
        db.ENTRADA: "Use quando chegar peça comprada ou devolvida. O saldo **aumenta**.",
        db.SAIDA: "Use quando alguém retirar peça do almoxarifado. O saldo **diminui**.",
        db.AJUSTE: "Use depois de contar a prateleira: informe a quantidade real e o sistema corrige o saldo.",
        db.TRANSFERENCIA: "Use quando levar peça de um almoxarifado para o outro. O total não muda.",
    }[tipo]
    if locais and tipo in (db.ENTRADA, db.AJUSTE, db.TRANSFERENCIA):
        # Entrada pode ser de peça que ainda não existe neste almoxarifado: mostra o catálogo todo.
        df = db.obter_pecas(almoxarifado=db.ALMOX_TODOS)
    st.caption(explicacao)
    if tipo == db.ENTRADA:
        with st.expander("📄 Chegou muita peça? Receba tudo de uma vez por planilha"):
            secao_recebimento_planilha("receb_mov")

    n = st.session_state.setdefault("mov_form_n", 0)
    cfg = db.obter_configuracoes()

    st.markdown("##### 1️⃣ Qual peça?")
    codigo = seletor_peca(f"mov_peca_{n}", df, rotulo="Peça", chave_preenchimento="mov_codigo")
    if not codigo:
        st.info("Escolha a peça acima para continuar (dá para digitar parte do nome, ex.: *filtro*).")
        return

    peca = df[df["Codigo"] == codigo].iloc[0]
    saldo = numero_qtd(peca["Quantidade_Atual"])
    minimo_ref = float(peca["Quantidade_Minima"])
    unidade = peca["Unidade"]
    almox_mov = None
    if locais:
        saldos_locais = db.saldos_por_almoxarifado(codigo)
        por_local = dict(zip(saldos_locais["Almoxarifado"], saldos_locais["Quantidade"]))
        minimos = dict(zip(saldos_locais["Almoxarifado"], saldos_locais["Minimo"]))
        selecionado = db.almoxarifado_atual()

        def _rotulo_local(nome):
            return f"📍 {nome} — saldo {fmt_qtd(por_local.get(nome, 0), unidade)}"

        if tipo == db.TRANSFERENCIA:
            padrao = max(locais, key=lambda l: por_local.get(l, 0))
            almox_mov = st.selectbox("Sai de qual almoxarifado?", locais, index=locais.index(padrao),
                                     key=f"mov_almox_{n}", format_func=_rotulo_local)
        elif selecionado in locais:
            almox_mov = selecionado
        else:
            padrao = max(locais, key=lambda l: por_local.get(l, 0))
            almox_mov = st.selectbox("Em qual almoxarifado?", locais, index=locais.index(padrao), key=f"mov_almox_{n}",
                                     format_func=_rotulo_local,
                                     help="Escolha no topo da tela para não precisar perguntar sempre.")
        saldo = numero_qtd(por_local.get(almox_mov, 0))
        minimo_ref = float(minimos.get(almox_mov, minimo_ref))
    with st.container(border=True):
        a, b, c = st.columns([3, 1, 1])
        a.markdown(f"**{peca['Nome']}**  \n`{peca['Codigo']}` · {peca['Marca'] or '—'} · {peca['Modelo_Medidas'] or '—'}")
        b.metric(f"Saldo em {almox_mov}" if almox_mov else "Saldo agora", fmt_qtd(saldo, unidade))
        c.metric("Onde fica", peca["Localizacao"] or "—")

    st.markdown("##### 2️⃣ Detalhes")
    mecanicos = db.obter_lista("mecanicos")
    nome_logado = (usuario_atual() or {}).get("Nome", "")
    indice_resp = ([SEM_VALOR] + mecanicos).index(nome_logado) if nome_logado in mecanicos else 0
    maquinas = db.obter_lista("maquinas")
    fornecedores = db.obter_fornecedores()["Nome"].tolist()

    kwargs = {}
    bloqueio = None
    if tipo == db.ENTRADA:
        embalagem = descrever_embalagem(peca["Embalagem_Compra"], peca["Qtd_Por_Embalagem"], unidade)
        fator = fator_embalagem(peca["Qtd_Por_Embalagem"])
        em_embalagens = bool(embalagem) and st.toggle(
            f"Informar em embalagens ({embalagem})", value=True, key=f"mov_emb_{n}_{codigo}",
            help="Digite quantas embalagens chegaram e o preço de cada uma; o sistema converte para o estoque.",
        )
        c1, c2 = st.columns(2)
        if em_embalagens:
            qtd_emb = c1.number_input(f"Quantas embalagens chegaram ({peca['Embalagem_Compra']})", min_value=1, value=1, step=1,
                                      key=f"mov_qtd_emb_{n}_{codigo}")
            custo_emb = c2.number_input(f"Preço de cada {peca['Embalagem_Compra']} (R$)", min_value=0.0,
                                        value=round(float(peca["Custo_Unitario"]) * fator, 2), step=0.5, format="%.2f",
                                        key=f"mov_custo_emb_{n}_{codigo}")
            qtd = numero_qtd(qtd_emb * fator)
            custo = round(custo_emb / fator, 6)
            st.caption(f"= **{fmt_qtd(qtd, unidade)}** no estoque · custo de {brl(custo)} por {unidade}")
        else:
            qtd = numero_qtd(campo_qtd(c1, f"Quantidade que chegou ({unidade})", unidade, key=f"mov_qtd_{n}_{codigo}"))
            custo = c2.number_input(f"Custo por {unidade} (R$)", min_value=0.0, value=float(peca["Custo_Unitario"]), step=0.5,
                                    format="%.2f", key=f"mov_custo_{n}_{codigo}")
        opcoes_forn = [SEM_VALOR] + fornecedores
        indice_forn = opcoes_forn.index(peca["Fornecedor"]) if peca["Fornecedor"] in opcoes_forn else 0
        fornecedor = c1.selectbox("Fornecedor", opcoes_forn, index=indice_forn, key=f"mov_forn_{n}", format_func=lambda x: x or "— não informado —")
        documento = c2.text_input("Nota fiscal / documento", key=f"mov_doc_{n}", placeholder="Ex.: NF 12345")
        responsavel = c1.selectbox("Quem recebeu", [SEM_VALOR] + mecanicos, index=indice_resp, key=f"mov_resp_{n}", format_func=lambda x: x or "— selecione —")
        lote = c2.text_input("Lote (opcional)", key=f"mov_lote_{n}", placeholder="Ex.: lote do óleo")
        observacao = st.text_input("Observação (opcional)", key=f"mov_obs_{n}")
        novo = numero_qtd(saldo + qtd)
        kwargs = dict(custo_unitario=custo, fornecedor=fornecedor, documento=documento, responsavel=responsavel,
                      observacao=observacao, lote=lote)
        quantidade = qtd
        limite_alerta = cfg["alerta_custo_percentual"] / 100
        if limite_alerta > 0 and custo > 0 and float(peca["Custo_Unitario"]) > 0 and abs(custo - float(peca["Custo_Unitario"])) / float(peca["Custo_Unitario"]) > limite_alerta:
            st.warning(f"O custo informado ({brl(custo)}) está bem diferente do custo médio atual ({brl(peca['Custo_Unitario'])}). Confira antes de confirmar.")

    elif tipo == db.SAIDA:
        compat = mapa_maquinas_por_peca().get(str(codigo).upper(), [])
        opcoes_maq = [SEM_VALOR] + compat + [m for m in maquinas if m not in compat]
        c1, c2 = st.columns(2)
        qtd = numero_qtd(campo_qtd(c1, f"Quantidade retirada ({unidade})", unidade, key=f"mov_qtd_{n}_{codigo}"))
        maquina = c2.selectbox(
            "Para qual máquina?", opcoes_maq, key=f"mov_maq_{n}",
            format_func=lambda x: x or "— nenhuma / uso geral —",
            help="As máquinas compatíveis com esta peça aparecem primeiro.",
        )
        responsavel = c1.selectbox("Quem retirou", [SEM_VALOR] + mecanicos, index=indice_resp, key=f"mov_resp_{n}", format_func=lambda x: x or "— selecione —")
        destino = campo_destino(c2, f"mov_destino_{n}")
        documento = c1.text_input("Nº da O.S. ou requisição (opcional)", key=f"mov_doc_{n}")
        lote = c2.text_input("Lote (opcional)", key=f"mov_lote_{n}")
        observacao = st.text_input("Observação (opcional)", key=f"mov_obs_{n}")
        novo = numero_qtd(saldo - qtd)
        kwargs = dict(maquina=maquina, responsavel=responsavel, documento=documento, observacao=observacao,
                      destino=destino, lote=lote)
        quantidade = -qtd
        if not responsavel and cfg["exigir_responsavel_saida"]:
            bloqueio = "Selecione **quem retirou** a peça."
        if novo < 0:
            bloqueio = f"Não há saldo suficiente: existem só **{fmt_qtd(saldo, unidade)}**. Se a prateleira tem mais, faça um *Ajuste de inventário* antes."

    elif tipo == db.TRANSFERENCIA:
        c1, c2 = st.columns(2)
        destinos_alm = [l for l in locais if l != almox_mov]
        almox_destino = c2.selectbox("Vai para qual almoxarifado?", destinos_alm, key=f"mov_almox_dest_{n}",
                                     format_func=lambda l: f"📍 {l}")
        qtd = numero_qtd(campo_qtd(c1, f"Quantidade transferida ({unidade})", unidade, key=f"mov_qtd_{n}_{codigo}"))
        responsavel = c1.selectbox("Quem levou", [SEM_VALOR] + mecanicos, index=indice_resp, key=f"mov_resp_{n}", format_func=lambda x: x or "— selecione —")
        observacao = c2.text_input("Observação (opcional)", key=f"mov_obs_{n}")
        novo = numero_qtd(saldo - qtd)
        quantidade = qtd
        kwargs = dict(responsavel=responsavel, observacao=observacao)
        if novo < 0:
            bloqueio = f"Não há saldo suficiente em {almox_mov}: existem só **{fmt_qtd(saldo, unidade)}**."

    else:  # AJUSTE
        c1, c2 = st.columns(2)
        contagem = campo_qtd(c1, f"Quantidade contada na prateleira ({unidade})", unidade, valor=max(saldo, 0),
                             key=f"mov_cont_{n}_{codigo}")
        motivo = c2.selectbox("Motivo", MOTIVOS_AJUSTE, key=f"mov_motivo_{n}")
        responsavel = c1.selectbox("Quem conferiu", [SEM_VALOR] + mecanicos, index=indice_resp, key=f"mov_resp_{n}", format_func=lambda x: x or "— selecione —")
        observacao = c2.text_input("Observação (opcional)", key=f"mov_obs_{n}")
        novo = numero_qtd(contagem)
        kwargs = dict(modo="saldo", motivo=motivo, responsavel=responsavel, observacao=observacao)
        quantidade = novo
        if novo == saldo:
            bloqueio = "A contagem é igual ao saldo do sistema — não há nada para ajustar. 👍"

    st.markdown("##### 3️⃣ Conferir e confirmar")
    c1, c2, c3 = st.columns(3)
    c1.metric("Saldo antes", fmt_qtd(saldo, unidade))
    c2.metric("Saldo depois", fmt_qtd(max(novo, 0) if tipo != db.SAIDA else novo, unidade), delta=fmt_delta(novo - saldo))
    c3.metric("Situação depois", situacao(novo, minimo_ref))
    if tipo != db.AJUSTE and qtd <= 0 and not bloqueio:
        bloqueio = "Informe uma quantidade maior que zero."
    if tipo == db.SAIDA and 0 <= novo <= minimo_ref and not bloqueio:
        st.warning("Depois desta retirada a peça ficará **abaixo do mínimo**. Ela vai aparecer na lista de compras.")

    if bloqueio:
        st.info(bloqueio)

    if st.button(f"✅ Confirmar {rotulo_tipo}", type="primary", width="stretch", disabled=bool(bloqueio), key=f"mov_ok_{n}"):
        try:
            if tipo == db.TRANSFERENCIA:
                db.transferir_entre_almoxarifados(codigo, almox_mov, almox_destino, quantidade, **kwargs)
            else:
                if almox_mov:
                    kwargs["almoxarifado"] = almox_mov
                registro = db.movimentar_estoque(codigo, tipo, quantidade, **kwargs)
                # saldo realmente gravado (outra pessoa pode ter lançado depois que a tela abriu)
                novo = registro["Saldo_Local"] if registro.get("Saldo_Local") is not None else registro["Saldo_Novo"]
                if kwargs.get("destino"):
                    db.adicionar_destino(kwargs["destino"])
        except (db.EstoqueInsuficiente, db.PecaNaoEncontrada, db.EstoqueConcorrente, ValueError) as erro:
            st.error(str(erro))
        else:
            onde = f" em {almox_mov}" if almox_mov else ""
            if tipo == db.TRANSFERENCIA:
                avisar("success", f"Transferência registrada: {fmt_qtd(quantidade, unidade)} de {peca['Nome']} "
                                  f"de {almox_mov} para {almox_destino}.")
            else:
                avisar("success", f"{rotulo_tipo} registrada: {peca['Nome']} — saldo{onde} agora {fmt_qtd(novo, unidade)}.")
            st.session_state["mov_form_n"] = n + 1
            st.rerun()

    historico = db.obter_movimentacoes(codigo=codigo, limite=5)
    if not historico.empty:
        with st.expander("🕒 Últimos lançamentos desta peça"):
            st.dataframe(tabela_movimentacoes(historico), hide_index=True, width="stretch")


# As telas que foram para outros módulos continuam acessíveis por aqui (app.py e testes).
from . import telas_cadastro  # noqa: E402
from . import telas_compras  # noqa: E402
from . import telas_comum  # noqa: E402
from . import telas_consulta  # noqa: E402

for _modulo in (telas_comum, telas_consulta, telas_compras, telas_cadastro):
    for _nome, _valor in vars(_modulo).items():
        if not _nome.startswith("__"):
            globals().setdefault(_nome, _valor)  # não troca o que este módulo define
del _modulo, _nome, _valor
