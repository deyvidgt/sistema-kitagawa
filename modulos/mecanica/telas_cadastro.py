"""Telas de cadastro: Cadastrar peça, importação de planilhas e Fornecedores."""
import io

import pandas as pd
import streamlit as st

from . import database as db
from . import imagens_pecas
from .estoque_logica import (
    COLUNAS_IMPORTACAO,
    EMBALAGENS_PADRAO,
    descrever_embalagem,
    fmt_qtd,
    numero_qtd,
    preparar_importacao,
    separar_maquinas,
    sugerir_embalagem,
    sugerir_unidade,
)
from .navegacao import ir_para
from .permissoes import pode
from .telas_comum import (
    avisar,
    baixar_excel,
    CONFIG_TABELA_PECAS,
    mostrar_aviso,
    SEM_VALOR,
    tabela_pecas_para_exibir,
)
from .utils import scanner_botao


# ---------------------------------------------------------------------------
# ➕ Cadastro e importação
# ---------------------------------------------------------------------------

def pagina_cadastro():
    mostrar_aviso()
    st.title("➕ Cadastrar Peças")
    from .configuracoes import eh_admin, secao_almoxarifados
    nomes = ["➕ Nova peça", "📤 Importar planilha", "📒 Planilha do almoxarifado", "🗄️ Peças arquivadas"]
    abas = st.tabs(nomes + (["📍 Almoxarifados"] if eh_admin() else []))
    with abas[0]:
        _formulario_nova_peca()
    with abas[1]:
        _importar_planilha()
    with abas[2]:
        _importar_planilha_almoxarifado()
    with abas[3]:
        _pecas_arquivadas()
    if len(abas) > 4:
        with abas[4]:
            secao_almoxarifados()


UNIDADE_AUTOMATICA = "Automático (pelo nome)"


def resolver_unidade(escolhida, nome):
    """'Automático' vira a unidade sugerida pelo nome da peça (ou 'un')."""
    if escolhida != UNIDADE_AUTOMATICA:
        return escolhida
    return sugerir_unidade(nome) or "un"


def _formulario_nova_peca():
    st.caption("Só o nome é obrigatório. Sem código, o sistema cria um automático (SC-00001...); o resto pode ser preenchido depois.")
    n = st.session_state.setdefault("cad_form_n", 0)
    chave_codigo = f"cad_codigo_{n}"
    preenchido = st.session_state.pop("cad_codigo_prefill", None)
    if preenchido:
        st.session_state[chave_codigo] = preenchido
    if st.session_state.get("cad_voltar") and st.session_state.get(chave_codigo):
        st.info(f"📦 Código **{st.session_state[chave_codigo]}** já preenchido. Complete o nome e o resto; "
                "depois de cadastrar você volta direto para o lançamento.")
    scanner_botao(chave_codigo, rotulo="📷 Ler o código da etiqueta com a câmera")

    categorias = db.obter_categorias()
    fornecedores = [SEM_VALOR] + db.obter_fornecedores()["Nome"].tolist()
    maquinas_lista = db.obter_lista("maquinas")

    with st.form(f"form_nova_peca_{n}"):
        st.markdown("**🏷️ Identificação**")
        c1, c2 = st.columns(2)
        codigo = c1.text_input("Código / Part Number", key=chave_codigo, placeholder="Em branco = automático (SC-00001)")
        nome = c2.text_input("Nome da peça *", placeholder="Ex.: Filtro de óleo do motor", key=f"cad_nome_{n}")
        marca = c1.text_input("Marca / fabricante", placeholder="Ex.: Donaldson")
        modelo = c2.text_input("Modelo / medidas", placeholder="Ex.: P550425")

        st.markdown("**📦 Armazenagem**")
        c1, c2, c3 = st.columns(3)
        categoria = c1.selectbox("Categoria", categorias, index=len(categorias) - 1)
        unidade = c2.selectbox("Unidade", [UNIDADE_AUTOMATICA] + db.UNIDADES_PADRAO, key=f"cad_unidade_{n}",
                               help="Automático: o sistema escolhe pelo nome (óleo → L, graxa → kg, parafuso → pç…). "
                                    "L, kg e m aceitam quantidade com vírgula.")
        local = c3.text_input("Localização", placeholder="Ex.: B-02-1")
        c1, c2 = st.columns(2)
        embalagem = c1.selectbox("Embalagem de compra", [SEM_VALOR] + EMBALAGENS_PADRAO, key=f"cad_emb_{n}",
                                 format_func=lambda x: x or "— automático pelo nome / avulsa —",
                                 help="Como o fornecedor vende (caixa, balde…). Em branco: o sistema tenta ler do nome, "
                                      "ex.: 'Parafuso M8 cx c/ 100'.")
        fator = c2.number_input("Unidades por embalagem", min_value=0.0, value=1.0, step=1.0, format="%g", key=f"cad_fator_{n}",
                                help="Ex.: caixa com 100 parafusos = 100; balde de 20 L = 20.")

        st.markdown("**🔢 Quantidades e custo**  ·  na unidade do estoque (L, kg e m aceitam vírgula)")
        c1, c2, c3, c4 = st.columns(4)
        saldo = c1.number_input("Saldo inicial", min_value=0.0, value=0.0, step=1.0, format="%g", key=f"cad_saldo_{n}")
        minimo = c2.number_input("Estoque mínimo", min_value=0.0, value=float(db.obter_configuracoes()["minimo_padrao"]), step=1.0, format="%g", help="Abaixo disso a peça entra na lista de compras")
        maximo = c3.number_input("Estoque máximo", min_value=0.0, value=0.0, step=1.0, format="%g", help="Até quanto comprar. 0 = sistema calcula")
        custo = c4.number_input("Custo por unidade (R$)", min_value=0.0, value=0.0, step=0.5, format="%.2f")

        st.markdown("**🔗 Fornecedor e aplicação**")
        fornecedor = st.selectbox("Fornecedor principal", fornecedores, format_func=lambda x: x or "— nenhum —")
        maquinas = st.multiselect("Máquinas que usam esta peça", maquinas_lista, placeholder="Escolha uma ou mais opções")
        obs = st.text_area("Observações", placeholder="Ex.: trocar a cada 500 h; usar com junta nova")

        enviado = st.form_submit_button("📦 Cadastrar peça", type="primary", width="stretch")

    if enviado:
        if not nome.strip():
            st.error("Preencha o **nome** da peça.")
            return
        if maximo and maximo < minimo:
            st.error("O estoque máximo não pode ser menor que o mínimo.")
            return
        unidade = resolver_unidade(unidade, nome)
        if not embalagem:
            embalagem, fator = sugerir_embalagem(nome) or (SEM_VALOR, 1)
        try:
            cod = db.cadastrar_peca(
                {
                    "Codigo": codigo, "Nome": nome, "Marca": marca, "Modelo_Medidas": modelo, "Categoria": categoria,
                    "Unidade": unidade, "Localizacao": local, "Quantidade_Atual": saldo, "Quantidade_Minima": minimo,
                    "Estoque_Maximo": maximo, "Custo_Unitario": float(custo), "Fornecedor": fornecedor, "Observacoes": obs,
                    "Embalagem_Compra": embalagem, "Qtd_Por_Embalagem": fator if embalagem else 1,
                },
                maquinas=maquinas,
            )
        except ValueError as erro:
            st.error(str(erro))
            return
        imagens_pecas.buscar_em_segundo_plano([{"Codigo": cod, "Nome": nome, "Marca": marca, "Modelo_Medidas": modelo}])
        compra = descrever_embalagem(embalagem, fator, unidade)
        avisar("success", f"Peça {cod} — {nome.strip()} cadastrada com saldo {fmt_qtd(saldo, unidade)}"
                          + (f" · compra em {compra}" if compra else "") + ".")
        st.session_state["cad_form_n"] = n + 1
        voltar = st.session_state.pop("cad_voltar", None)
        if voltar:
            ir_para(voltar, mov_codigo=cod)
        st.rerun()


def _modelo_planilha():
    exemplo = pd.DataFrame(
        [
            {
                "Codigo": "AXE24510", "Nome": "Filtro de Óleo do Motor", "Marca": "Donaldson", "Modelo_Medidas": "P550425",
                "Categoria": "Filtros", "Localizacao": "B-02-1", "Unidade": "un", "Quantidade_Atual": 8, "Quantidade_Minima": 4,
                "Estoque_Maximo": 16, "Custo_Unitario": 78.0, "Fornecedor": "Agropeças Ribeirão",
                "Maquinas": "Trator Transbordo T1; Trator Transbordo T2", "Observacoes": "",
                "Embalagem_Compra": "", "Qtd_Por_Embalagem": 1,
            },
            {
                "Codigo": "OL-15W40", "Nome": "Óleo de Motor 15W40", "Marca": "Lubrax", "Modelo_Medidas": "API CI-4",
                "Categoria": "Lubrificantes", "Localizacao": "D-01-1", "Unidade": "L", "Quantidade_Atual": 37.5,
                "Quantidade_Minima": 20, "Estoque_Maximo": 100, "Custo_Unitario": 24.9, "Fornecedor": "",
                "Maquinas": "", "Observacoes": "", "Embalagem_Compra": "balde", "Qtd_Por_Embalagem": 20,
            },
        ],
        columns=COLUNAS_IMPORTACAO,
    )
    return baixar_excel({"Pecas": exemplo})


def _importar_planilha():
    st.markdown(
        "1. Baixe o **modelo**, preencha uma peça por linha (pode usar sua planilha atual — o sistema reconhece colunas como "
        "*código, descrição, qtd, mínimo, preço*).  \n"
        "2. Envie o arquivo, confira a prévia e clique em **Importar**. Só o nome é obrigatório: sem código, o sistema "
        "cria um automático; quantidade, mínimo e custo em branco ficam zero na peça nova e não mudam na que já existe.  \n"
        "Peças que já existem são **atualizadas**; se o saldo for diferente, é feito um ajuste de inventário registrado no histórico."
    )
    st.download_button("⬇️ Baixar modelo de planilha", data=_modelo_planilha(), file_name="modelo_importacao_pecas.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    arquivo = st.file_uploader("Planilha (.xlsx ou .csv)", type=["xlsx", "xls", "csv"], key="import_arquivo")
    if arquivo is None:
        return
    if arquivo.name.lower().endswith(".xlsx") and _e_planilha_do_almoxarifado(arquivo):
        st.info("📒 Este arquivo é a **planilha de controle do almoxarifado** (várias abas de estoque e saídas). "
                "Ele foi aberto no modo certo abaixo, igual à aba *Planilha do almoxarifado*.")
        _importar_planilha_almoxarifado(arquivo)
        return
    try:
        if arquivo.name.lower().endswith(".csv"):
            bruto = pd.read_csv(arquivo, sep=None, engine="python", dtype=str)
        else:
            bruto = pd.read_excel(arquivo, dtype=str)
    except Exception as erro:
        st.error(f"Não consegui ler o arquivo: {erro}")
        return
    if bruto.empty:
        st.warning("A planilha está vazia.")
        return

    existentes = db.obter_pecas(incluir_inativas=True)
    nomes = existentes["Nome"].astype(str).str.strip().str.upper()
    unicos = existentes[~nomes.duplicated(keep=False)]
    preparado = preparar_importacao(bruto, existentes["Codigo"].tolist(), dict(zip(unicos["Nome"], unicos["Codigo"])))
    novas = int((preparado["Acao"] == "Nova").sum())
    atualizar = int((preparado["Acao"] == "Atualizar").sum())
    erros = int(preparado["Acao"].str.startswith("Erro").sum())
    c1, c2, c3 = st.columns(3)
    c1.metric("Novas", novas)
    c2.metric("Atualizar", atualizar)
    c3.metric("Com erro (serão ignoradas)", erros)
    st.dataframe(preparado, hide_index=True, width="stretch")

    if st.button(f"📥 Importar {novas + atualizar} peça(s)", type="primary", disabled=(novas + atualizar) == 0):
        resultado = importar_pecas(preparado, existentes)
        _buscar_fotos_das_novas(existentes["Codigo"])
        resumo = (f"Importação concluída: {resultado['novas']} nova(s), {resultado['atualizadas']} atualizada(s), "
                  f"{resultado['ajustes']} ajuste(s) de saldo.")
        if resultado["erros"]:
            avisar("warning", resumo + f" {len(resultado['erros'])} linha(s) não entraram: " + "; ".join(resultado["erros"][:5])
                   + (" …" if len(resultado["erros"]) > 5 else ""))
        else:
            avisar("success", resumo)
        st.session_state.pop("import_arquivo", None)
        st.rerun()


@st.cache_data(show_spinner="Lendo a planilha…", max_entries=3)
def _ler_planilha_almox(conteudo):
    from . import importacao_planilha as ip

    return ip.ler_planilha(io.BytesIO(conteudo))


def _e_planilha_do_almoxarifado(arquivo):
    """Várias abas reconhecidas ou uma aba de saídas: é a planilha de controle, não a lista simples de peças."""
    from . import importacao_planilha as ip

    try:
        abas = _ler_planilha_almox(arquivo.getvalue())
    except Exception:
        return False
    return len(abas) > 1 or any(a.tipo == ip.SAIDAS for a in abas)


def _importar_planilha_almoxarifado(arquivo=None):
    import dataclasses

    from . import importacao_planilha as ip

    st.markdown(
        "Importa de uma vez a planilha de controle do almoxarifado (várias abas): as abas de **estoque** viram o "
        "cadastro de peças com o saldo de cada cidade, e as abas de **saídas** viram o histórico de retiradas "
        "(data, frota, fazenda/setor e quem retirou).  \n"
        "O saldo das abas de estoque é tratado como o saldo **de hoje**; as saídas entram com as datas da planilha."
    )
    if not pode("editar_pecas"):
        st.info("🔒 Seu perfil não pode cadastrar peças.")
        return
    if arquivo is None:
        arquivo = st.file_uploader("Planilha do almoxarifado (.xlsx)", type=["xlsx"], key="impalm_arquivo")
    if arquivo is None:
        return
    try:
        abas = _ler_planilha_almox(arquivo.getvalue())
    except Exception as erro:
        st.error(f"Não consegui ler o arquivo: {erro}")
        return
    if not abas:
        st.warning("Não reconheci nenhuma aba. Cada aba precisa de um cabeçalho com PRODUTO (ou CÓDIGO) e QUANTIDADE.")
        return

    prefixo = f"impalm_{arquivo.file_id}"
    existentes = db.obter_pecas(incluir_inativas=True, almoxarifado=db.ALMOX_TODOS)
    locais = db.obter_almoxarifados()
    catalogo_previo = ip.montar_catalogo([a for a in abas if a.tipo == ip.ESTOQUE], existentes["Codigo"].tolist())

    st.markdown("##### 1️⃣ Abas encontradas")
    st.caption("Desmarque o que não quiser importar e confira o almoxarifado (cidade) de cada aba.")
    escolhidas = []
    for indice, aba in enumerate(abas):
        sugestao = ""
        padrao_uso = True
        if aba.tipo == ip.SAIDAS:
            teste = dataclasses.replace(aba, almoxarifado=aba.almoxarifado or (locais[0] if locais else ip.SAO_FRANCISCO))
            previa, _ = ip.montar_saidas([teste], catalogo_previo, existentes)
            ligadas = int((previa["Situacao"] == ip.OK).sum()) if not previa.empty else 0
            padrao_uso = bool(len(previa)) and ligadas / len(previa) >= 0.2
            sem_data = ip.contar_sem_data([aba])
            sugestao = f"{len(previa)} saídas com data, {ligadas} batem com peças do estoque"
            if sem_data and not len(previa):
                sugestao = (f"nenhuma retirada com data ({sem_data} linha(s) sem data): parece um controle ainda "
                            "não preenchido, não importa nada")
            elif sem_data:
                sugestao += f" · {sem_data} linha(s) sem data serão ignoradas"
            if len(previa) and not padrao_uso:
                sugestao += " · poucos produtos batem com o estoque (parece outro tipo de produto)"
        else:
            sugestao = f"{len(aba.linhas)} linhas de estoque"
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 2, 2], vertical_alignment="center")
            usar = c1.checkbox(f"**{aba.nome}**", value=padrao_uso, key=f"{prefixo}_usar_{indice}")
            c1.caption(("📦 Estoque" if aba.tipo == ip.ESTOQUE else "📤 Saídas") + " · " + sugestao)
            almox = c2.text_input("Almoxarifado", value=aba.almoxarifado or (locais[0] if locais else ""),
                                  key=f"{prefixo}_almox_{indice}", placeholder="Ex.: São Francisco")
            c3.caption(", ".join(k for k in aba.colunas))
        if usar:
            escolhidas.append(dataclasses.replace(aba, almoxarifado=almox.strip() or None))

    abas_estoque = [a for a in escolhidas if a.tipo == ip.ESTOQUE]
    abas_saida = [a for a in escolhidas if a.tipo == ip.SAIDAS]
    sem_almox = [a.nome for a in escolhidas if not a.almoxarifado]
    if sem_almox:
        st.warning("Informe o almoxarifado das abas: " + ", ".join(sem_almox))
        return

    uma_linha = st.session_state.get(f"{prefixo}_uma_linha")  # None = automático
    catalogo = ip.montar_catalogo(abas_estoque, existentes["Codigo"].tolist(), uma_linha=uma_linha)
    st.markdown("##### 2️⃣ Peças")
    novas_n = int((catalogo["Acao"] == "Nova").sum())
    ja_n = int((catalogo["Acao"] == "Já cadastrada").sum())
    erros_n = int(catalogo["Acao"].str.startswith("Erro").sum())
    m1, m2, m3 = st.columns(3)
    m1.metric("Peças novas", novas_n)
    m2.metric("Já cadastradas", ja_n)
    m3.metric("Com erro (ignoradas)", erros_n)
    repetidas = catalogo[catalogo["Repetida_Na_Aba"]].reset_index(drop=True)
    if len(repetidas):
        st.warning(
            f"⚠️ **Confira {len(repetidas)} peça(s)** que aparecem mais de uma vez na mesma aba. Pode ser estoque "
            "anotado em duas linhas (some) ou a mesma linha digitada duas vezes (conte uma só). Já vem marcado "
            "**contar uma só** quando as linhas são vizinhas e com a mesma quantidade."
        )
        tabela = pd.DataFrame({
            "Contar uma linha só": repetidas["Uma_Linha"], "Código": repetidas["Codigo"], "Peça": repetidas["Nome"],
            "Linhas da planilha": repetidas["Detalhe_Linhas"], "Saldo que vai entrar": repetidas["Por_Almoxarifado"],
        })
        editado = st.data_editor(tabela, hide_index=True, width="stretch", key=f"{prefixo}_rep_editor",
                                 disabled=["Código", "Peça", "Linhas da planilha", "Saldo que vai entrar"])
        if editado["Contar uma linha só"].tolist() != tabela["Contar uma linha só"].tolist():
            if st.button("🔄 Recalcular saldos com esta escolha", key=f"{prefixo}_rep_aplicar"):
                marcados = set(editado.loc[editado["Contar uma linha só"], "Código"])
                outros = set(catalogo.loc[catalogo["Uma_Linha"] & ~catalogo["Repetida_Na_Aba"], "Codigo"])
                st.session_state[f"{prefixo}_uma_linha"] = marcados | outros
                st.rerun()
    juntas = catalogo[(catalogo["Linhas_Planilha"] > 1) & ~catalogo["Repetida_Na_Aba"]]
    if len(juntas):
        with st.expander(f"ℹ️ {len(juntas)} peça(s) estão nas duas cidades (ou em duas abas) e viraram um cadastro só"):
            st.dataframe(juntas[["Codigo", "Nome", "Por_Almoxarifado", "Detalhe_Linhas"]].rename(columns={
                "Codigo": "Código", "Nome": "Peça", "Por_Almoxarifado": "Saldo por cidade",
                "Detalhe_Linhas": "Linhas da planilha"}), hide_index=True, width="stretch")
    exibir = catalogo.drop(columns=["Saldos", "Minimos", "Linhas_Planilha", "Repetida_Na_Aba", "Uma_Linha",
                                    "Detalhe_Linhas"]).rename(columns={
        "Acao": "Ação", "Codigo": "Código", "Nome": "Peça", "Quantidade_Atual": "Total", "Por_Almoxarifado": "Por almoxarifado",
        "Quantidade_Minima": "Mínimo", "Embalagem_Compra": "Embalagem", "Qtd_Por_Embalagem": "Qtd/emb.",
        "Maquinas": "Máquinas", "Observacoes": "Observações"})
    st.dataframe(exibir, hide_index=True, width="stretch", height=320,
                 column_config={"Total": st.column_config.NumberColumn(format="%g"),
                                "Mínimo": st.column_config.NumberColumn(format="%g"),
                                "Qtd/emb.": st.column_config.NumberColumn(format="%g")})
    ajustar = ja_n > 0 and st.checkbox(
        f"Ajustar o saldo das {ja_n} peça(s) já cadastradas para o da planilha", value=False, key=f"{prefixo}_ajustar",
        help="Faz um ajuste de inventário em cada almoxarifado. O histórico de saídas dessas peças não é importado.")

    saidas = ip.montar_saidas([], catalogo)[0]
    novas_das_saidas = saidas.iloc[0:0]
    if abas_saida:
        st.markdown("##### 3️⃣ Histórico de saídas")
        vinculos = st.session_state.setdefault(f"{prefixo}_vinculos", {})
        criar = st.toggle(
            "Cadastrar também os produtos das saídas que não estão nas abas de estoque (ficam com saldo zero)",
            value=True, key=f"{prefixo}_criar",
            help="Assim todo o histórico entra e o consumo aparece nos relatórios e na reposição.")
        saidas, novas_das_saidas = ip.montar_saidas(abas_saida, catalogo, existentes, vinculos, criar)
        contagem = saidas["Situacao"].str.split(":").str[0].value_counts()
        st.markdown(" · ".join(f"{situacao}: **{n}**" for situacao, n in contagem.items()) or "Nenhuma saída com data.")
        if len(novas_das_saidas):
            st.caption(f"➕ {len(novas_das_saidas)} produto(s) das saídas serão cadastrados como peças novas.")

        pendentes = ip.produtos_pendentes(saidas)
        if not pendentes.empty:
            with st.expander(f"🔗 Ligar à mão os {len(pendentes)} produto(s) que não acharam peça"):
                st.caption("Escolha a peça certa (ex.: 'OLEO 15W40' → o óleo Rimula 15W40) e clique em Aplicar. "
                           "'(ignorar)' deixa as saídas desse produto de fora.")
                validos = catalogo[catalogo["Acao"] == "Nova"]
                opcoes = ["", "(ignorar)"] + [f"{c} — {n}" for c, n in zip(validos["Codigo"], validos["Nome"])]
                tabela = pendentes[["Produto", "Saidas", "Exemplo", "Situacao"]].copy()
                tabela.insert(0, "Ligar a", "")
                editado = st.data_editor(
                    tabela, hide_index=True, width="stretch", key=f"{prefixo}_editor",
                    disabled=["Produto", "Saidas", "Exemplo", "Situacao"],
                    column_config={"Ligar a": st.column_config.SelectboxColumn("Ligar a", options=opcoes, width="large"),
                                   "Saidas": st.column_config.NumberColumn("Saídas")})
                if st.button("✅ Aplicar ligações", key=f"{prefixo}_aplicar"):
                    for chave, escolha in zip(pendentes["Chave"], editado["Ligar a"]):
                        if escolha == "(ignorar)":
                            vinculos[chave] = ""
                        elif escolha:
                            vinculos[chave] = escolha.split(" — ")[0]
                    st.rerun()
        st.dataframe(
            saidas.drop(columns=["Data_Hora"]).rename(columns={
                "Situacao": "Situação", "Qtd_Planilha": "Qtd na planilha", "Codigo": "Código", "Peca": "Peça",
                "Maquina": "Máquina", "Destino": "Fazenda / setor", "Responsavel": "Responsável"}),
            hide_index=True, width="stretch", height=320,
            column_config={"Data": st.column_config.DateColumn(format="DD/MM/YYYY"),
                           "Quantidade": st.column_config.NumberColumn(format="%g")})

    prontas = ip.saidas_prontas(saidas)
    listas = st.checkbox("Adicionar frotas, pessoas, fazendas/setores e fornecedores às listas do sistema", value=True,
                         key=f"{prefixo}_listas")
    total_pecas = novas_n + len(novas_das_saidas)
    rotulo = f"📥 Importar {total_pecas} peça(s)" + (f" e {len(prontas)} saída(s)" if len(prontas) else "")
    if ajustar:
        rotulo += f" e ajustar {ja_n}"
    if st.button(rotulo, type="primary", width="stretch", disabled=not (total_pecas or ajustar),
                 key=f"{prefixo}_ok"):
        pecas = catalogo[~catalogo["Acao"].str.startswith("Erro")].to_dict("records") + novas_das_saidas.to_dict("records")
        codigos_antes = db.obter_pecas(incluir_inativas=True)["Codigo"]
        try:
            resultado = db.importar_planilha_almoxarifado(pecas, prontas.to_dict("records"), ajustar_existentes=ajustar,
                                                          listas=listas)
        except Exception as erro:  # nada foi gravado (transação única)
            st.error(f"Nada foi importado: {erro}")
            return
        _buscar_fotos_das_novas(codigos_antes)
        avisar("success", f"Importação concluída: {resultado['novas']} peça(s), {resultado['saidas']} saída(s) no histórico, "
                          f"{resultado['ajustes']} ajuste(s), {resultado['almoxarifados']} almoxarifado(s) criado(s).")
        st.session_state.pop("impalm_arquivo", None)
        st.session_state.pop("import_arquivo", None)
        st.rerun()


def _buscar_fotos_das_novas(codigos_antes):
    """Depois de uma importação, busca (em segundo plano) a foto de cada peça que entrou agora."""
    if not imagens_pecas.busca_web_permitida():
        return
    antes = set(pd.Series(codigos_antes, dtype=str).str.upper())
    todas = db.obter_pecas(incluir_inativas=True)
    novas = todas[~todas["Codigo"].astype(str).str.upper().isin(antes)]
    imagens_pecas.buscar_em_segundo_plano(novas.to_dict("records"))


_NUMEROS_IMPORTACAO = ("Quantidade_Atual", "Quantidade_Minima", "Estoque_Maximo", "Custo_Unitario")


def importar_pecas(preparado, existentes):
    """Grava as linhas válidas da prévia. Retorna contagens e as linhas que não puderam ser gravadas."""
    resultado = {"novas": 0, "atualizadas": 0, "ajustes": 0, "erros": []}
    por_codigo = {str(c).upper(): linha for c, linha in zip(existentes["Codigo"], existentes.to_dict("records"))}
    automaticos = preparado.attrs.get("preenchidos_automaticamente", {})
    for indice, linha in preparado.iterrows():
        dados = linha.to_dict()
        try:
            _importar_linha(dados, automaticos.get(indice, set()), por_codigo, preparado, resultado)
        except (ValueError, db.EstoqueInsuficiente, db.PecaNaoEncontrada, db.EstoqueConcorrente) as erro:
            # uma linha com problema não interrompe as outras (nem deixa a tela com erro)
            resultado["erros"].append(f"{dados.get('Codigo') or dados.get('Nome')}: {erro}")
    return resultado


def _importar_linha(dados, automaticos, por_codigo, preparado, resultado):
    maquinas = separar_maquinas(dados.pop("Maquinas", ""))
    acao = dados.pop("Acao")
    vazios = {k for k in _NUMEROS_IMPORTACAO if pd.isna(dados.get(k))}
    if acao == "Nova":
        dados.update({k: 0 for k in vazios})
        db.cadastrar_peca(dados, maquinas=maquinas, responsavel="Importação de planilha")
        resultado["novas"] += 1
    elif acao == "Atualizar":
        atual = por_codigo[dados["Codigo"]]
        presentes = preparado.attrs.get("colunas_presentes", COLUNAS_IMPORTACAO)
        # célula em branco (ou preenchida pelo sistema, como unidade/categoria) não muda a peça que já existe
        mudancas = {
            k: v for k, v in dados.items()
            if k in presentes and k not in ("Codigo", "Quantidade_Atual") and k not in vazios | automaticos
            and v not in ("", None)
        }
        if not mudancas.get("Nome"):
            mudancas.pop("Nome", None)
        db.atualizar_peca(dados["Codigo"], mudancas, maquinas=maquinas if maquinas else None)
        if not int(atual.get("Ativo", 1)):
            db.definir_ativo(dados["Codigo"], True)
        if "Quantidade_Atual" in presentes and "Quantidade_Atual" not in vazios and numero_qtd(dados["Quantidade_Atual"]) != numero_qtd(atual["Quantidade_Atual"]):
            db.movimentar_estoque(dados["Codigo"], db.AJUSTE, numero_qtd(dados["Quantidade_Atual"]), modo="saldo",
                                  motivo="Importação de planilha", responsavel="Importação de planilha")
            resultado["ajustes"] += 1
        resultado["atualizadas"] += 1


def _pecas_arquivadas():
    todas = db.obter_pecas(incluir_inativas=True)
    arquivadas = todas[todas["Ativo"] == 0]
    if arquivadas.empty:
        st.info("Nenhuma peça arquivada.")
        return
    st.caption("Peças arquivadas não aparecem nas listas nem nos alertas. Restaure se voltar a usar.")
    for _, peca in arquivadas.iterrows():
        with st.container(border=True):
            a, b = st.columns([4, 1])
            a.markdown(f"**{peca['Nome']}** · `{peca['Codigo']}`  \n<small>saldo {fmt_qtd(peca['Quantidade_Atual'], peca['Unidade'])}</small>", unsafe_allow_html=True)
            if b.button("♻️ Restaurar", key=f"restaurar_{peca['Codigo']}", width="stretch"):
                db.definir_ativo(peca["Codigo"], True)
                avisar("success", f"Peça {peca['Codigo']} restaurada.")
                st.rerun()


# ---------------------------------------------------------------------------
# 🏭 Fornecedores
# ---------------------------------------------------------------------------

def pagina_fornecedores():
    mostrar_aviso()
    st.title("🏭 Fornecedores")
    st.caption("Contatos e prazos de entrega. O prazo é usado para avisar quando uma peça vai acabar antes de a compra chegar.")

    forn = db.obter_fornecedores()
    pecas = db.obter_pecas()
    if st.button("➕ Novo fornecedor", type="primary"):
        dialogo_fornecedor(None)

    if forn.empty:
        st.info("Nenhum fornecedor cadastrado ainda.")
        return

    resumo = pecas.groupby("Fornecedor").agg(Pecas=("Codigo", "count"), Valor=("Valor_Total", "sum")).reset_index()
    tabela = forn.merge(resumo, left_on="Nome", right_on="Fornecedor", how="left").fillna({"Pecas": 0, "Valor": 0})
    exibir = pd.DataFrame(
        {
            "Fornecedor": tabela["Nome"],
            "Contato": tabela["Contato"],
            "Telefone": tabela["Telefone"],
            "E-mail": tabela["Email"],
            "Prazo (dias)": tabela["Prazo_Entrega_Dias"],
            "Peças": tabela["Pecas"].astype(int),
            "Valor em estoque": tabela["Valor"],
        }
    )
    evento = st.dataframe(
        exibir,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key="forn_tabela",
        column_config={"Valor em estoque": st.column_config.NumberColumn(format="R$ %.2f")},
    )
    linhas = evento.selection.rows if evento is not None else []
    if not linhas:
        st.caption("👆 Selecione um fornecedor para editar ou excluir.")
        return
    escolhido = tabela.iloc[linhas[0]]
    c1, c2 = st.columns(2)
    if c1.button(f"✏️ Editar {escolhido['Nome']}", width="stretch"):
        dialogo_fornecedor(escolhido["ID"])
    with c2.popover("🗑️ Excluir", width="stretch"):
        st.write(f"Excluir **{escolhido['Nome']}**? As peças ligadas a ele ficarão sem fornecedor.")
        if st.button("Sim, excluir", type="primary", key="forn_excluir_ok"):
            db.excluir_fornecedor(escolhido["ID"])
            st.session_state.pop("forn_tabela", None)  # a linha marcada passaria a ser outro fornecedor
            avisar("success", f"Fornecedor {escolhido['Nome']} excluído.")
            st.rerun()

    das_pecas = pecas[pecas["Fornecedor"] == escolhido["Nome"]]
    if not das_pecas.empty:
        st.markdown(f"**Peças fornecidas por {escolhido['Nome']}**")
        st.dataframe(tabela_pecas_para_exibir(das_pecas), hide_index=True, width="stretch", column_config=CONFIG_TABELA_PECAS)


@st.dialog("🏭 Fornecedor")
def dialogo_fornecedor(id_fornecedor):
    atual = {}
    if id_fornecedor:
        df = db.obter_fornecedores()
        linha = df[df["ID"] == id_fornecedor]
        if not linha.empty:
            atual = linha.iloc[0].to_dict()
    with st.form("form_fornecedor"):
        nome = st.text_input("Nome *", value=atual.get("Nome", ""))
        c1, c2 = st.columns(2)
        contato = c1.text_input("Pessoa de contato", value=atual.get("Contato", ""))
        telefone = c2.text_input("Telefone / WhatsApp", value=atual.get("Telefone", ""), placeholder="(16) 99999-0000")
        email = c1.text_input("E-mail", value=atual.get("Email", ""))
        cnpj = c2.text_input("CNPJ", value=atual.get("CNPJ", ""))
        prazo = st.number_input("Prazo de entrega (dias)", min_value=0, value=int(atual.get("Prazo_Entrega_Dias", 7)))
        obs = st.text_area("Observações", value=atual.get("Observacoes", ""))
        salvar = st.form_submit_button("💾 Salvar", type="primary", width="stretch")
    if salvar:
        try:
            db.salvar_fornecedor(
                {"Nome": nome, "Contato": contato, "Telefone": telefone, "Email": email, "CNPJ": cnpj,
                 "Prazo_Entrega_Dias": int(prazo), "Observacoes": obs},
                id_fornecedor=id_fornecedor,
            )
        except ValueError as erro:
            st.error(str(erro))
            return
        st.session_state.pop("forn_tabela", None)  # novo nome muda a ordem da lista
        avisar("success", f"Fornecedor {nome.strip()} salvo.")
        st.rerun()
