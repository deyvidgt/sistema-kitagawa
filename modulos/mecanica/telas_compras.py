"""Telas de compras: Reposição, planilha de recebimento e geração de pedidos."""
import io

import pandas as pd
import streamlit as st

from . import database as db
from .estoque_logica import (
    brl,
    fmt_qtd,
    link_whatsapp,
    numero_qtd,
    preparar_recebimento,
    qtd_permitida,
    texto_pedido,
    unidade_de_compra,
)
from .navegacao import ir_para
from .permissoes import pode, usuario_atual
from . import telas_comum as tc
from .telas_comum import (
    avisar,
    baixar_excel,
    calcular_reposicao_configurada,
    campo_almoxarifado,
    mostrar_aviso,
    SEM_VALOR,
)
from .utils import agora_brasilia


# ---------------------------------------------------------------------------
# 🛒 Reposição
# ---------------------------------------------------------------------------

def pagina_reposicao():
    mostrar_aviso()
    st.title("🛒 Reposição e Lista de Compras")
    cfg = db.obter_configuracoes()
    st.caption(
        f"O sistema olha o saldo, o estoque mínimo e o consumo dos últimos {cfg['dias_consumo']} dias. "
        "Ajuste as quantidades se quiser e gere o pedido para cada fornecedor."
    )
    from .configuracoes import eh_admin, secao_regras_estoque
    if eh_admin():
        with st.expander("⚙️ Regras da reposição e dos lançamentos"):
            secao_regras_estoque(cfg)

    df = db.obter_pecas()
    fornecedores = db.obter_fornecedores()
    lista = calcular_reposicao_configurada(df, fornecedores, cfg)

    if lista.empty:
        st.success("🎉 Nada para comprar agora: todas as peças estão acima do mínimo e com estoque para o prazo de entrega.")
        return

    tc.cartoes([
        (int((lista["Motivo"] == "🔴 Em falta").sum()), "em falta", tc.VERMELHO),
        (int((lista["Motivo"] == "🟡 Abaixo do mínimo").sum()), "abaixo do mínimo", tc.AMARELO),
        (int((lista["Motivo"] == "🟠 Acaba antes da entrega").sum()), "acabam antes da entrega", tc.LARANJA),
    ])

    # Fator (unidades por embalagem) e unidade do estoque de cada peça, para converter o que for editado.
    chaves = lista["Codigo"].astype(str).str.upper()
    fator_por_codigo = dict(zip(chaves, lista["Qtd_Por_Embalagem"]))
    unidade_por_codigo = dict(zip(chaves, lista["Unidade"]))
    editor_base = pd.DataFrame(
        {
            "Comprar": lista["Sugestao_Compra"] > 0,
            "Motivo": lista["Motivo"],
            "Código": lista["Codigo"],
            "Peça": lista["Nome"],
            "Fornecedor": lista["Fornecedor"].replace("", "— sem fornecedor —"),
            "Saldo": lista["Quantidade_Atual"],
            "Mínimo": lista["Quantidade_Minima"],
            "Dura (dias)": pd.Series([float("nan") if c == float("inf") else float(round(c)) for c in lista["Cobertura_Dias"]], dtype=float),
            "Já pedido": lista["Em_Pedido"],
            "Qtd a comprar": lista["Sugestao_Compra"].astype(float),
            "Compra em": lista["Unidade_Compra"],
            "Preço": (lista["Custo_Unitario"] * lista["Qtd_Por_Embalagem"]).round(2),
        }
    )
    opcoes_forn = ["— sem fornecedor —"] + fornecedores["Nome"].tolist()
    st.markdown("##### Itens sugeridos  ·  marque/desmarque e altere a quantidade se precisar")
    editado = st.data_editor(
        editor_base,
        hide_index=True,
        width="stretch",
        key="reposicao_editor",
        disabled=["Motivo", "Código", "Peça", "Saldo", "Mínimo", "Dura (dias)", "Já pedido", "Compra em", "Preço"],
        column_config={
            "Comprar": st.column_config.CheckboxColumn("Comprar?"),
            "Saldo": st.column_config.NumberColumn("Saldo", format="%g"),
            "Mínimo": st.column_config.NumberColumn("Mínimo", format="%g"),
            "Qtd a comprar": st.column_config.NumberColumn("Qtd a comprar", min_value=0, format="%g",
                                                           help="Na unidade de compra (coluna 'Compra em'): caixas, baldes…"),
            "Preço": st.column_config.NumberColumn("Preço", format="R$ %.2f", help="Custo médio por unidade de compra"),
            "Fornecedor": st.column_config.SelectboxColumn("Fornecedor", options=opcoes_forn, required=True),
            "Dura (dias)": st.column_config.NumberColumn("Dura (dias)", help=f"Quantos dias o saldo atual dura no ritmo de consumo dos últimos {cfg['dias_consumo']} dias"),
            "Já pedido": st.column_config.NumberColumn("Já pedido", format="%g", help="Já está em pedido de compra e ainda não chegou (já descontado da sugestão), na unidade do estoque"),
        },
    )
    if float(lista["Em_Pedido"].sum()) > 0:
        st.caption("📋 Peças que já estão em pedidos de compra ainda não recebidos tiveram essa quantidade descontada da sugestão.")

    pedido = editado[(editado["Comprar"]) & (editado["Qtd a comprar"].fillna(0) > 0)].copy()
    if pedido.empty:
        st.info("Nenhum item marcado para compra.")
        return
    pedido["Qtd a comprar"] = pedido["Qtd a comprar"].map(numero_qtd)
    chaves_pedido = pedido["Código"].astype(str).str.upper()
    pedido["Fator"] = chaves_pedido.map(fator_por_codigo).fillna(1.0)
    pedido["Un."] = chaves_pedido.map(unidade_por_codigo).fillna("un")
    pedido["Qtd (estoque)"] = [numero_qtd(q * f) for q, f in zip(pedido["Qtd a comprar"], pedido["Fator"])]
    pedido["Custo unit."] = (pedido["Preço"] / pedido["Fator"]).round(6)
    pedido["Total"] = (pedido["Qtd a comprar"] * pedido["Preço"]).round(2)
    invalidas = [c for c, q, u in zip(pedido["Código"], pedido["Qtd (estoque)"], pedido["Un."]) if not qtd_permitida(q, u)]
    if invalidas:
        st.error("Quantidade com vírgula em peça contada (só L, kg e m aceitam): " + ", ".join(invalidas)
                 + ". Corrija a coluna **Qtd a comprar**.")
        return

    st.metric("💰 Valor estimado do pedido", brl(pedido["Total"].sum()))
    if pode("entrada"):
        _botao_gerar_pedidos(pedido)
    st.download_button(
        "⬇️ Baixar pedido completo (Excel)",
        data=baixar_excel({"Pedido de compra": pedido.drop(columns=["Comprar", "Fator", "Custo unit."])}),
        file_name=f"pedido_compra_{agora_brasilia().strftime('%Y%m%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    with st.expander("📄 Planilha de recebimento: baixe agora, preencha quando as peças chegarem"):
        quantidades = dict(zip(pedido["Código"].astype(str).str.upper(), pedido["Qtd (estoque)"]))
        itens = itens_para_recebimento(df, codigos=pedido["Código"].tolist(), quantidades=quantidades)
        forn_editado = dict(zip(pedido["Código"].astype(str).str.upper(), pedido["Fornecedor"]))
        itens["Fornecedor"] = [forn_editado.get(str(c).upper(), f) for c, f in zip(itens["Codigo"], itens["Fornecedor"])]
        itens["Fornecedor"] = itens["Fornecedor"].replace("— sem fornecedor —", "")
        secao_recebimento_planilha("receb_repo", itens_pedido=itens)

    st.markdown("##### 📨 Pedido por fornecedor")
    dados_forn = fornecedores.set_index("Nome").to_dict("index") if not fornecedores.empty else {}
    for nome_forn, itens in pedido.groupby("Fornecedor", sort=True):
        info = dados_forn.get(nome_forn, {})
        titulo = f"🏭 {nome_forn} — {len(itens)} item(ns) · {brl(itens['Total'].sum())}"
        with st.expander(titulo):
            st.dataframe(
                itens[["Código", "Peça", "Qtd a comprar", "Compra em", "Preço", "Total"]],
                hide_index=True,
                width="stretch",
                column_config={
                    "Qtd a comprar": st.column_config.NumberColumn(format="%g"),
                    "Preço": st.column_config.NumberColumn(format="R$ %.2f"),
                    "Total": st.column_config.NumberColumn(format="R$ %.2f"),
                },
            )
            itens_txt = itens.rename(columns={"Código": "Codigo", "Peça": "Nome", "Qtd (estoque)": "Qtd", "Un.": "Unidade",
                                              "Qtd a comprar": "Qtd_Compra", "Compra em": "Unidade_Compra"})
            mensagem = texto_pedido(nome_forn if not nome_forn.startswith("—") else "fornecedor", itens_txt, empresa=cfg["nome_empresa"])
            st.caption("Texto do pedido (use o botão de copiar no canto do quadro):")
            st.code(mensagem, language=None)
            if info:
                st.caption(f"📞 {info.get('Telefone') or '—'} · ✉️ {info.get('Email') or '—'} · 👤 {info.get('Contato') or '—'} · prazo {info.get('Prazo_Entrega_Dias', '—')} dias")
                link = link_whatsapp(info.get("Telefone"), mensagem)
                if link:
                    st.link_button("💬 Abrir no WhatsApp", link)

            if not nome_forn.startswith("—"):
                _formulario_recebimento(nome_forn, itens)


def _formulario_recebimento(fornecedor, itens):
    with st.popover("📦 A mercadoria chegou? Dar entrada em tudo"):
        st.caption("Registra a entrada de todos os itens acima, com as quantidades e custos da tabela.")
        chave = f"receb_{fornecedor}"
        nf = st.text_input("Nota fiscal", key=f"{chave}_nf", placeholder="NF 12345")
        responsavel = st.selectbox("Quem recebeu", [SEM_VALOR] + db.obter_lista("mecanicos"), key=f"{chave}_resp", format_func=lambda x: x or "— selecione —")
        almox_receb = campo_almoxarifado(f"{chave}_almox", "Chegou em qual almoxarifado?")
        if st.button("✅ Confirmar recebimento", key=f"{chave}_ok", type="primary", disabled=not responsavel):
            lancamentos = [
                {
                    "codigo": linha["Código"],
                    "tipo": db.ENTRADA,
                    "quantidade": linha["Qtd (estoque)"],
                    "custo_unitario": float(linha["Custo unit."]),
                    "fornecedor": fornecedor,
                    "documento": nf,
                    "responsavel": responsavel,
                    "motivo": "Recebimento de pedido",
                    "almoxarifado": almox_receb,
                }
                for _, linha in itens.iterrows()
            ]
            try:
                db.movimentar_lote(lancamentos)
            except Exception as erro:  # mostra qualquer falha sem perder a tela
                st.error(f"Não foi possível registrar: {erro}")
            else:
                st.session_state.pop("reposicao_editor", None)
                avisar("success", f"Entrada de {len(lancamentos)} item(ns) de {fornecedor} registrada.")
                st.rerun()


# ---------------------------------------------------------------------------
# 📄 Planilha de recebimento (dar entrada em muitas peças de uma vez)
# ---------------------------------------------------------------------------

def modelo_recebimento_xlsx(itens):
    """Planilha pronta para preencher quando a mercadoria chega.

    `itens`: DataFrame com Codigo, Nome, Fornecedor, Unidade, Qtd_Pedida e Custo_Unitario, já na unidade de compra
    (ver `itens_para_recebimento`). As colunas amarelas são as que a pessoa preenche.
    """
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    tabela = pd.DataFrame({
        "Código": itens["Codigo"].astype(str),
        "Peça": itens["Nome"],
        "Fornecedor": itens["Fornecedor"],
        "Unidade": itens["Unidade"],
        "Qtd pedida": itens["Qtd_Pedida"],
        "Qtd recebida (preencha)": [None] * len(itens),
        "Custo unitário": itens["Custo_Unitario"].round(2),
        "Nota fiscal": [""] * len(itens),
        "Observação": [""] * len(itens),
    })
    instrucoes = pd.DataFrame({"Como usar": [
        "1. Quando a mercadoria chegar, preencha a coluna amarela 'Qtd recebida' com o que veio de verdade.",
        "   Quantidade e custo vão na unidade da coluna 'Unidade' (ex.: 'cx c/ 100 pç' = número de caixas e preço da caixa).",
        "2. Deixe em branco (ou 0) o que não chegou: essas linhas são ignoradas.",
        "3. Corrija o 'Custo unitário' se o preço da nota for diferente (o custo médio é recalculado).",
        "4. Informe a 'Nota fiscal' em cada linha ou uma só na tela, na hora de enviar.",
        "5. No sistema: Entrada e Saída → 📄 Receber por planilha → envie este arquivo → confira → Dar entrada.",
        "Não altere a coluna 'Código'. Pode acrescentar linhas de outras peças cadastradas.",
    ]})

    saida = io.BytesIO()
    with pd.ExcelWriter(saida, engine="openpyxl") as escritor:
        tabela.to_excel(escritor, sheet_name="Recebimento", index=False)
        instrucoes.to_excel(escritor, sheet_name="Como usar", index=False)
        folha = escritor.sheets["Recebimento"]
        amarelo = PatternFill("solid", fgColor="FFF3B0")
        cabecalho = PatternFill("solid", fgColor="1F2937")
        larguras = [14, 38, 26, 9, 11, 22, 14, 16, 28]
        for indice, largura in enumerate(larguras, start=1):
            letra = get_column_letter(indice)
            folha.column_dimensions[letra].width = largura
            celula = folha[f"{letra}1"]
            celula.font = Font(bold=True, color="FFFFFF")
            celula.fill = cabecalho
            celula.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for linha in range(2, len(tabela) + 2):
            for letra in ("F", "G", "H"):
                folha[f"{letra}{linha}"].fill = amarelo
            folha[f"G{linha}"].number_format = '"R$" #,##0.00'
        folha.freeze_panes = "A2"
        escritor.sheets["Como usar"].column_dimensions["A"].width = 110
    return saida.getvalue()


def fatores_compra(pecas):
    """{CODIGO: unidades por embalagem de compra} (1 quando a peça é comprada avulsa)."""
    return {
        str(c).upper(): unidade_de_compra(e, f, u)[1]
        for c, e, f, u in zip(pecas["Codigo"], pecas["Embalagem_Compra"], pecas["Qtd_Por_Embalagem"], pecas["Unidade"])
    }


def itens_para_recebimento(pecas, codigos=None, quantidades=None):
    """Monta as linhas do modelo a partir do cadastro (opcionalmente só alguns códigos).

    `quantidades` ({CODIGO: qtd}) vem na unidade do estoque; a planilha sai na unidade de compra
    (ex.: 300 pç de uma peça comprada em 'cx c/ 100 pç' viram 3 na coluna Qtd pedida).
    """
    base = pecas.copy()
    if codigos is not None:
        ordem = {str(c).upper(): i for i, c in enumerate(codigos)}
        base = base[base["Codigo"].astype(str).str.upper().isin(ordem)]
        base = base.assign(_o=base["Codigo"].astype(str).str.upper().map(ordem)).sort_values("_o")
    quantidades = quantidades or {}
    compra = [unidade_de_compra(e, f, u) for e, f, u in zip(base["Embalagem_Compra"], base["Qtd_Por_Embalagem"], base["Unidade"])]
    fatores = [f for _, f in compra]
    pedidas = [quantidades.get(str(c).upper()) for c in base["Codigo"]]
    return pd.DataFrame({
        "Codigo": base["Codigo"],
        "Nome": base["Nome"],
        "Fornecedor": base["Fornecedor"],
        "Unidade": [rotulo for rotulo, _ in compra],
        "Qtd_Pedida": [None if q is None else numero_qtd(q / f) for q, f in zip(pedidas, fatores)],
        "Custo_Unitario": [round(c * f, 4) for c, f in zip(base["Custo_Unitario"], fatores)],
    })


def secao_recebimento_planilha(chave, itens_pedido=None):
    """Baixar o modelo de recebimento e enviar a planilha preenchida para dar entrada em lote."""
    pecas_local = db.obter_pecas()
    # Chega peça que ainda não existe neste almoxarifado (igual à Entrada avulsa): reconhece o catálogo todo.
    pecas = db.obter_pecas(almoxarifado=db.ALMOX_TODOS)
    agora = agora_brasilia().strftime("%Y%m%d_%H%M")
    st.markdown("**1️⃣ Baixe o modelo, 2️⃣ preencha o que chegou, 3️⃣ envie aqui e confirme.**")
    c1, c2 = st.columns(2)
    if itens_pedido is not None and not itens_pedido.empty:
        c1.download_button(
            "⬇️ Modelo com as peças pedidas", data=modelo_recebimento_xlsx(itens_pedido),
            file_name=f"recebimento_pedido_{agora}.xlsx", key=f"{chave}_modelo_pedido", width="stretch",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary",
        )
    abaixo = pecas_local[pecas_local["Quantidade_Atual"] <= pecas_local["Quantidade_Minima"]]
    if not abaixo.empty:
        c2.download_button(
            f"⬇️ Modelo com as {len(abaixo)} peças a repor", data=modelo_recebimento_xlsx(itens_para_recebimento(abaixo)),
            file_name=f"recebimento_repor_{agora}.xlsx", key=f"{chave}_modelo_repor", width="stretch",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    st.download_button(
        "⬇️ Modelo com todas as peças cadastradas", data=modelo_recebimento_xlsx(itens_para_recebimento(pecas)),
        file_name=f"recebimento_todas_{agora}.xlsx", key=f"{chave}_modelo_todas",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    n = st.session_state.setdefault(f"{chave}_n", 0)
    arquivo = st.file_uploader("Planilha preenchida (.xlsx ou .csv)", type=["xlsx", "xls", "csv"], key=f"{chave}_arquivo_{n}")
    if arquivo is None:
        return
    try:
        if arquivo.name.lower().endswith(".csv"):
            bruto = pd.read_csv(arquivo, sep=None, engine="python", dtype=str)
        else:
            bruto = pd.read_excel(arquivo, sheet_name=0, dtype=str)
    except Exception as erro:
        st.error(f"Não consegui ler o arquivo: {erro}")
        return

    prep = preparar_recebimento(bruto, pecas["Codigo"].tolist(), unidades=dict(zip(pecas["Codigo"], pecas["Unidade"])),
                                fatores=fatores_compra(pecas))
    if prep.empty:
        st.warning("A planilha está vazia.")
        return
    entrar = prep[prep["Situacao"] == "Entrar"]
    erros = prep[prep["Situacao"].str.startswith("Erro")]
    nomes = dict(zip(pecas["Codigo"].astype(str).str.upper(), pecas["Nome"]))
    custos = dict(zip(pecas["Codigo"].astype(str).str.upper(), pecas["Custo_Unitario"]))

    m1, m2, m3 = st.columns(3)
    m1.metric("✅ Vão entrar", f"{len(entrar)} itens")
    m2.metric("⏭️ Não chegaram", int((prep["Situacao"] == "Não chegou").sum()))
    m3.metric("⚠️ Com erro", len(erros))
    unidades = dict(zip(pecas["Codigo"].astype(str).str.upper(), pecas["Unidade"]))
    previa = prep.assign(
        Peca=[p or nomes.get(c, "") for p, c in zip(prep["Peca"], prep["Codigo"])],
        Custo=[c if c is not None else custos.get(cod) for c, cod in zip(prep["Custo_Unitario"], prep["Codigo"])],
        Entra=[fmt_qtd(q, unidades.get(c, "")) if s == "Entrar" else "" for q, c, s in
               zip(prep["Qtd_Recebida"], prep["Codigo"], prep["Situacao"])],
    )
    st.dataframe(
        previa[["Situacao", "Codigo", "Peca", "Qtd_Compra", "Entra", "Custo", "Nota_Fiscal", "Fornecedor", "Observacao"]].rename(columns={
            "Situacao": "Situação", "Codigo": "Código", "Peca": "Peça", "Qtd_Compra": "Qtd na planilha",
            "Entra": "Entra no estoque", "Custo": "Custo por unidade", "Nota_Fiscal": "Nota fiscal", "Observacao": "Observação",
        }),
        hide_index=True, width="stretch",
        column_config={"Custo por unidade": st.column_config.NumberColumn(format="R$ %.2f"),
                       "Qtd na planilha": st.column_config.NumberColumn(format="%g")},
    )
    if not erros.empty:
        st.warning("As linhas com erro serão ignoradas. Corrija a planilha e envie de novo se precisar delas.")
    if entrar.empty:
        st.info("Nenhuma linha com quantidade recebida para dar entrada.")
        return

    mecanicos = db.obter_lista("mecanicos")
    nome_logado = (usuario_atual() or {}).get("Nome", "")
    c1, c2 = st.columns(2)
    nf_geral = c1.text_input("Nota fiscal (para as linhas sem NF)", key=f"{chave}_nf_{n}", placeholder="NF 12345")
    almox_receb = campo_almoxarifado(f"{chave}_almox_{n}", "Chegou em qual almoxarifado?")
    responsavel = c2.selectbox(
        "Quem recebeu", [SEM_VALOR] + mecanicos, key=f"{chave}_resp_{n}",
        index=([SEM_VALOR] + mecanicos).index(nome_logado) if nome_logado in mecanicos else 0,
        format_func=lambda x: x or "— selecione —",
    )
    valor = sum(q * (c if c is not None else custos.get(cod, 0)) for q, c, cod in
                zip(entrar["Qtd_Recebida"], entrar["Custo_Unitario"], entrar["Codigo"]))
    if st.button(f"✅ Dar entrada em {len(entrar)} item(ns) · {brl(valor)}", type="primary", width="stretch",
                 key=f"{chave}_ok_{n}"):
        fornecedor_cadastro = dict(zip(pecas["Codigo"].astype(str).str.upper(), pecas["Fornecedor"]))
        lancamentos = [
            {
                "codigo": linha["Codigo"],
                "tipo": db.ENTRADA,
                "quantidade": numero_qtd(linha["Qtd_Recebida"]),
                "custo_unitario": linha["Custo_Unitario"],
                "documento": linha["Nota_Fiscal"] or nf_geral,
                "fornecedor": linha["Fornecedor"] or fornecedor_cadastro.get(linha["Codigo"], ""),
                "responsavel": responsavel,
                "motivo": "Recebimento por planilha",
                "observacao": linha["Observacao"],
                "almoxarifado": almox_receb,
            }
            for _, linha in entrar.iterrows()
        ]
        try:
            db.movimentar_lote(lancamentos)
        except Exception as erro:
            st.error(f"Nada foi lançado (a planilha entra inteira ou não entra): {erro}")
            return
        st.session_state[f"{chave}_n"] = n + 1
        avisar("success", f"Entrada registrada: {len(lancamentos)} item(ns) · {brl(valor)}.")
        st.rerun()


def _botao_gerar_pedidos(pedido):
    """Cria um pedido de compra por fornecedor com os itens marcados na lista de reposição."""
    com_fornecedor = pedido[~pedido["Fornecedor"].str.startswith("—")]
    sem_fornecedor = len(pedido) - len(com_fornecedor)
    grupos = com_fornecedor.groupby("Fornecedor")
    rotulo = f"📋 Gerar {grupos.ngroups} pedido(s) de compra" if grupos.ngroups else "📋 Gerar pedidos de compra"
    if st.button(rotulo, type="primary", disabled=grupos.ngroups == 0, key="repo_gerar_pedidos",
                 help="Um pedido por fornecedor, para acompanhar o que foi pedido até chegar."):
        criados = []
        try:
            for fornecedor, itens in grupos:
                novo = db.criar_pedido(fornecedor, [
                    {"codigo": l["Código"], "quantidade": l["Qtd (estoque)"], "custo": float(l["Custo unit."])}
                    for _, l in itens.iterrows()
                ], observacao="Gerado pela lista de reposição")
                criados.append(db.numero_pedido(novo["Numero"]))
        except (ValueError, db.PecaNaoEncontrada) as erro:
            if not criados:
                st.error(f"Não foi possível criar os pedidos: {erro}")
                return
            # os anteriores já foram gravados: avisa para não gerar de novo (ficariam em dobro)
            st.session_state.pop("reposicao_editor", None)
            avisar("warning", f"Pedido(s) criado(s): {', '.join(criados)}. Não foi possível criar o de {fornecedor}: "
                              f"{erro}. Confira em Pedidos de Compra antes de gerar de novo.")
            ir_para("pedidos")
            return
        st.session_state.pop("reposicao_editor", None)
        avisar("success", f"Pedido(s) criado(s): {', '.join(criados)}. Agora é só enviar ao fornecedor e acompanhar.")
        ir_para("pedidos")
    if sem_fornecedor:
        st.caption(f"⚠️ {sem_fornecedor} item(ns) sem fornecedor não entram no pedido: escolha o fornecedor na tabela acima.")
