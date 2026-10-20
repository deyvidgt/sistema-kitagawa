"""Telas de consulta: Consultar (ficha da peça), Histórico, Relatórios e relatório em PDF."""
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from . import database as db
from . import imagens_pecas
from .estoque_logica import (
    EMBALAGENS_PADRAO,
    brl,
    curva_abc,
    descrever_embalagem,
    filtrar_pecas,
    fmt_qtd,
    normalizar,
    numero_qtd,
    situacao,
)
from .navegacao import ir_para
from .permissoes import pode, usuario_atual
from . import telas_comum as tc
from .telas_comum import (
    atalho_cadastrar,
    avisar,
    baixar_excel,
    calcular_reposicao_configurada,
    CONFIG_TABELA_PECAS,
    EMOJI_TIPO,
    fmt_delta,
    formatar_data,
    mapa_maquinas_por_peca,
    mostrar_aviso,
    SEM_VALOR,
    tabela_pecas_para_exibir,
)
from .utils import agora_brasilia, scanner_botao


# ---------------------------------------------------------------------------
# 🔎 Consultar
# ---------------------------------------------------------------------------

def pagina_consultar():
    mostrar_aviso()
    st.title("🔎 Consultar Estoque")
    st.caption("Procure por nome, código, marca, prateleira ou máquina. Toque numa linha para abrir a ficha da peça.")

    df = db.obter_pecas()
    if df.empty:
        st.info("Nenhuma peça cadastrada ainda.")
        if st.button("➕ Cadastrar peça", type="primary"):
            ir_para("cadastro")
        return

    maquinas_por_peca = mapa_maquinas_por_peca()
    scanner_botao("consulta_busca", rotulo="📷 Procurar lendo o código de barras")
    busca = st.text_input("Buscar", key="consulta_busca", placeholder="Ex.: filtro donaldson, B-02, colhedora…")

    c1, c2, c3 = st.columns([1, 1, 1])
    categoria = c1.selectbox("Categoria", ["Todas"] + sorted(df["Categoria"].unique().tolist()), key="consulta_categoria")
    maquina = c2.selectbox("Máquina", ["Todas"] + db.obter_lista("maquinas"), key="consulta_maquina")
    st.session_state.setdefault("consulta_situacao", "Todas")
    with c3:
        situacao_filtro = st.radio("Situação", ["Todas", "🔴 Em falta", "🟡 Repor", "🟢 OK"], key="consulta_situacao", horizontal=True)

    filtrado = filtrar_pecas(df, busca, categoria, situacao_filtro, maquina, maquinas_por_peca).reset_index(drop=True)

    tc.cartoes([
        (len(filtrado), "peças encontradas"),
        (fmt_qtd(filtrado["Quantidade_Atual"].clip(lower=0).sum()), "unidades em estoque"),
        (brl(filtrado["Valor_Total"].sum()), "valor", tc.VERDE),
    ])

    if filtrado.empty:
        termo = busca.strip()
        if termo and " " not in termo and any(ch.isdigit() for ch in termo):
            atalho_cadastrar(termo.upper(), "consulta")
        else:
            st.warning("Nenhuma peça encontrada com esses filtros. Tente uma palavra mais curta.")
        return
    _tabela_e_ficha(filtrado, maquinas_por_peca, busca, categoria, maquina, situacao_filtro)


# fragmento: tocar numa linha abre a ficha sem recarregar a tela, o menu e o cabeçalho (cada recarga refazia
# as consultas no Turso). Salvar/arquivar/excluir na ficha chamam st.rerun() e recarregam tudo.
@st.fragment
def _tabela_e_ficha(filtrado, maquinas_por_peca, busca, categoria, maquina, situacao_filtro):
    evento = st.dataframe(
        tabela_pecas_para_exibir(filtrado),
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        column_config=CONFIG_TABELA_PECAS,
        key="consulta_tabela",
    )

    pedido = st.session_state.pop("consulta_codigo", None)
    if pedido:
        st.session_state["consulta_codigo_aberto"] = pedido

    codigo_sel = None
    linhas = evento.selection.rows if evento is not None else []
    if linhas and linhas[0] < len(filtrado):
        codigo_sel = filtrado.iloc[linhas[0]]["Codigo"]
    elif len(filtrado) == 1:
        codigo_sel = filtrado.iloc[0]["Codigo"]
    elif st.session_state.get("consulta_codigo_aberto"):
        codigo_sel = st.session_state["consulta_codigo_aberto"]

    b_excel, b_pdf, _ = st.columns([1, 1, 2])
    b_excel.download_button(
        "⬇️ Excel desta lista",
        data=baixar_excel({"Estoque": tabela_pecas_para_exibir(filtrado)}),
        file_name=f"estoque_{agora_brasilia().strftime('%Y%m%d_%H%M')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    filtros_txt = [f"busca: {busca.strip()}"] if busca.strip() else []
    filtros_txt += [f"categoria: {categoria}"] if categoria != "Todas" else []
    filtros_txt += [f"máquina: {maquina}"] if maquina != "Todas" else []
    filtros_txt += [f"situação: {situacao_filtro.split(' ', 1)[-1]}"] if situacao_filtro != "Todas" else []
    chave_pdf = "|".join(filtrado["Codigo"].astype(str))
    if st.session_state.get("_pdf_consulta_chave") != chave_pdf:
        st.session_state.pop("_pdf_consulta", None)
    if st.session_state.get("_pdf_consulta"):
        b_pdf.download_button("⬇️ Baixar PDF", data=st.session_state["_pdf_consulta"], mime="application/pdf",
                              file_name=f"estoque_{agora_brasilia().strftime('%Y%m%d_%H%M')}.pdf",
                              width="stretch", type="primary", key="consulta_pdf_baixar")
    elif b_pdf.button("📄 PDF desta lista", width="stretch", key="consulta_pdf"):
        st.session_state["_pdf_consulta"] = gerar_pdf_estoque(
            filtrado, ["resumo", "posicao"],
            filtro_descricao=("Filtro: " + "; ".join(filtros_txt)) if filtros_txt else "Todas as peças",
        )
        st.session_state["_pdf_consulta_chave"] = chave_pdf
        st.rerun()

    if codigo_sel:
        ficha_peca(codigo_sel, maquinas_por_peca)
    else:
        st.caption("👆 Toque numa linha da tabela para ver a ficha completa da peça.")


def ficha_peca(codigo, maquinas_por_peca=None):
    peca = db.obter_peca(codigo)
    if peca is None:
        return
    maquinas_por_peca = maquinas_por_peca if maquinas_por_peca is not None else mapa_maquinas_por_peca()
    maquinas = maquinas_por_peca.get(str(codigo).upper(), [])
    atual, minimo = numero_qtd(peca["Quantidade_Atual"]), numero_qtd(peca["Quantidade_Minima"])
    unidade = peca["Unidade"]
    custo = float(peca["Custo_Unitario"] or 0)
    locais = db.obter_almoxarifados()
    local_ficha = db.almoxarifado_atual() if db.almoxarifado_atual() in locais else None
    saldos_locais = db.saldos_por_almoxarifado(codigo) if locais else None
    if local_ficha:
        linha_local = saldos_locais[saldos_locais["Almoxarifado"] == local_ficha]
        atual = numero_qtd(linha_local.iloc[0]["Quantidade"]) if not linha_local.empty else 0
        minimo = numero_qtd(linha_local.iloc[0]["Minimo"]) if not linha_local.empty else 0

    st.divider()
    with st.container(border=True):
        st.markdown(f"### {situacao(atual, minimo)} · {peca['Nome']}")
        st.caption(f"Código `{peca['Codigo']}` · {peca['Marca'] or 'sem marca'} · {peca['Modelo_Medidas'] or 'sem modelo/medidas'}")
        imagens_pecas.mostrar_foto(codigo, peca)

        tc.cartoes([
            (fmt_qtd(atual, unidade), f"saldo em {local_ficha}" if local_ficha else "saldo",
             tc.VERMELHO if atual <= 0 else (tc.AMARELO if atual <= minimo else tc.VERDE)),
            (f"{fmt_qtd(minimo)} / {fmt_qtd(peca['Estoque_Maximo']) if float(peca['Estoque_Maximo'] or 0) else '—'}",
             "mínimo / máximo", tc.CINZA),
            (brl(custo), "custo médio"),
            (brl(max(atual, 0) * custo), "valor em estoque"),
        ])
        if locais:
            if not saldos_locais.empty:
                partes = [f"**📍 {a}:** {fmt_qtd(q, unidade)} (mín. {fmt_qtd(mi)})"
                          for a, q, mi in zip(saldos_locais["Almoxarifado"], saldos_locais["Quantidade"], saldos_locais["Minimo"])]
                st.markdown(" · ".join(partes))
        ja_pedido = db.em_pedido_por_peca().get(str(codigo).upper(), 0)
        if ja_pedido:
            st.info(f"📋 **{fmt_qtd(ja_pedido, unidade)}** desta peça já estão em pedido de compra e ainda não chegaram.")

        i1, i2 = st.columns(2)
        i1.markdown(
            f"**📍 Localização:** {peca['Localizacao'] or '—'}  \n"
            f"**🏷️ Categoria:** {peca['Categoria']}  \n"
            f"**🏭 Fornecedor:** {peca['Fornecedor'] or '—'}  \n"
            f"**📦 Compra em:** {descrever_embalagem(peca['Embalagem_Compra'], peca['Qtd_Por_Embalagem'], unidade) or unidade}"
        )
        i2.markdown(
            f"**🚜 Usada em:** {', '.join(maquinas) if maquinas else '—'}  \n"
            f"**📝 Observações:** {peca['Observacoes'] or '—'}  \n"
            f"**🕒 Atualizada em:** {formatar_data(peca['Atualizado_Em'])}"
        )

        botoes = []
        if pode("entrada"):
            botoes.append(("📥 Entrada", "ent", lambda: ir_para("movimentar", mov_tipo=db.ENTRADA, mov_codigo=codigo)))
        if pode("saida"):
            botoes.append(("📤 Saída", "sai", lambda: ir_para("movimentar", mov_tipo=db.SAIDA, mov_codigo=codigo)))
        if pode("ajuste"):
            botoes.append(("⚖️ Ajustar", "aju", lambda: ir_para("movimentar", mov_tipo=db.AJUSTE, mov_codigo=codigo)))
        if pode("editar_pecas"):
            botoes.append(("✏️ Editar", "edit", lambda: dialogo_editar_peca(codigo)))
            botoes.append(("🖼️ Foto", "foto", lambda: dialogo_foto_peca(codigo)))
            botoes.append(("🗄️ Arquivar", "arq", lambda: dialogo_arquivar_peca(codigo)))
        if botoes:
            for coluna, (rotulo, sufixo, acao) in zip(st.columns(len(botoes)), botoes):
                if coluna.button(rotulo, key=f"ficha_{sufixo}_{codigo}", width="stretch"):
                    acao()

        with st.expander("💲 Histórico de preços (quanto foi pago em cada compra)"):
            from .pedidos import mostrar_historico_precos

            mostrar_historico_precos(codigo)

        movs = db.obter_movimentacoes(codigo=codigo)
        if movs.empty:
            st.caption("Esta peça ainda não tem lançamentos.")
        else:
            serie = movs.sort_values("Data_Hora_dt")
            local = db.almoxarifado_atual()
            eixo = "Saldo_Local" if local in locais and "Saldo_Local" in serie.columns else "Saldo_Novo"
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=serie["Data_Hora_dt"], y=serie[eixo], mode="lines+markers", line_shape="hv", name="Saldo"))
            if minimo > 0:
                fig.add_hline(y=minimo, line_dash="dash", line_color="#d97706", annotation_text="mínimo")
            fig.update_layout(title="Evolução do saldo", height=280, margin=dict(l=10, r=10, t=40, b=10), showlegend=False)
            st.plotly_chart(fig, width="stretch")
            resumo_uso_peca(movs, unidade)
            st.markdown("**Últimos lançamentos**")
            st.dataframe(tabela_movimentacoes(movs.head(15)), hide_index=True, width="stretch")


def _usar_foto(codigo, dados, origem, url_fonte=""):
    try:
        jpeg = imagens_pecas.para_jpeg(dados)
    except Exception:
        st.error("Esse arquivo não é uma imagem que eu consiga abrir. Tente JPG ou PNG.")
        return
    imagens_pecas.salvar_imagem(codigo, jpeg, origem, url_fonte, confirmada=True)
    st.session_state.pop(f"foto_cand_{codigo}", None)
    st.rerun()


@st.dialog("🖼️ Foto da peça", width="large")
def dialogo_foto_peca(codigo):
    peca = db.obter_peca(codigo)
    if peca is None:
        st.error("Peça não encontrada.")
        return
    st.markdown(f"**{peca['Nome']}** · `{peca['Codigo']}`")
    registro = imagens_pecas.obter_registro(codigo)
    tem_foto = bool(registro and registro["Imagem"])
    if tem_foto:
        st.image(registro["Imagem"], width=200, caption="Foto atual")

    aba_web, aba_arquivo, aba_camera = st.tabs(["🌐 Buscar na internet", "📤 Enviar arquivo", "📷 Tirar foto"])
    with aba_web:
        if not imagens_pecas.busca_web_permitida():
            st.info("A busca na internet não está disponível aqui. Envie um arquivo ou tire uma foto.")
        else:
            termo = st.text_input("Procurar por", value=imagens_pecas.termo_busca(peca), key=f"foto_termo_{codigo}",
                                  help="Marca e part number acham a peça certa bem mais que só o nome.")
            if st.button("🔍 Buscar fotos", key=f"foto_buscar_{codigo}"):
                with st.spinner("Buscando..."):
                    st.session_state[f"foto_cand_{codigo}"] = imagens_pecas.buscar_candidatas(termo, 8)
            candidatas = st.session_state.get(f"foto_cand_{codigo}")
            if candidatas == []:
                st.warning("Nenhuma foto encontrada. Tente outras palavras (ex.: só a marca e o código).")
            elif candidatas:
                st.caption("Toque em **Usar esta** na foto que mostra a peça certa.")
                colunas = st.columns(4)
                for i, cand in enumerate(candidatas):
                    with colunas[i % 4]:
                        st.image(cand.get("thumbnail") or cand.get("image"), width="stretch")
                        if st.button("Usar esta", key=f"foto_usar_{codigo}_{i}", width="stretch"):
                            jpeg = imagens_pecas.baixar_jpeg(cand.get("image", "")) or                                 imagens_pecas.baixar_jpeg(cand.get("thumbnail", ""))
                            if not jpeg:
                                st.error("Não consegui baixar essa foto; escolha outra.")
                            else:
                                imagens_pecas.salvar_imagem(codigo, jpeg, imagens_pecas.WEB, cand.get("image", ""),
                                                            confirmada=True)
                                st.session_state.pop(f"foto_cand_{codigo}", None)
                                st.rerun()
    with aba_arquivo:
        arquivo = st.file_uploader("Foto da peça", type=["jpg", "jpeg", "png", "webp"], key=f"foto_arquivo_{codigo}")
        if arquivo is not None and st.button("💾 Usar este arquivo", type="primary", key=f"foto_salvar_arq_{codigo}"):
            _usar_foto(codigo, arquivo.getvalue(), imagens_pecas.ENVIADA)
    with aba_camera:
        st.caption("No celular, fotografe a peça na prateleira — é a foto mais confiável.")
        # Só liga a câmera quando pedida (as abas desenham tudo de uma vez e o navegador pediria permissão ao abrir).
        foto = None
        if st.toggle("📷 Abrir câmera", key=f"foto_camera_on_{codigo}"):
            foto = st.camera_input("Foto da peça", key=f"foto_camera_{codigo}")
        if foto is not None and st.button("💾 Usar esta foto", type="primary", key=f"foto_salvar_cam_{codigo}"):
            _usar_foto(codigo, foto.getvalue(), imagens_pecas.ENVIADA)

    if tem_foto and st.button("🗑️ Tirar a foto da peça", key=f"foto_remover_{codigo}"):
        imagens_pecas.marcar_sem_foto(codigo)
        st.rerun()


def resumo_uso_peca(movs, unidade):
    """Onde a peça foi usada (máquina, fazenda/setor, pessoa) e quando chegou."""
    validos = movs[movs["Estornado"] == 0]
    saidas = validos[validos["Tipo"].isin([db.SAIDA, db.SAIDA_OS])].copy()
    entradas = validos[validos["Tipo"] == db.ENTRADA]
    if saidas.empty and entradas.empty:
        return
    with st.expander("🚜 Onde foi usada e quando chegou"):
        if not saidas.empty:
            saidas["Qtd"] = -saidas["Quantidade"]

            def agrupar(coluna, titulo, vazio):
                if coluna not in saidas.columns:
                    return None
                tabela = (saidas.assign(**{coluna: saidas[coluna].fillna("").replace("", vazio)})
                          .groupby(coluna, as_index=False)
                          .agg(Retiradas=("ID", "count"), Quantidade=("Qtd", "sum"), Ultima=("Data_Hora", "max"))
                          .sort_values("Quantidade", ascending=False))
                tabela["Quantidade"] = [fmt_qtd(q, unidade) for q in tabela["Quantidade"]]
                tabela["Ultima"] = [formatar_data(d, com_hora=False) for d in tabela["Ultima"]]
                return tabela.rename(columns={coluna: titulo, "Ultima": "Última vez"})

            colunas = st.columns(3)
            for alvo, (coluna, titulo, vazio) in zip(colunas, [("Maquina", "Máquina", "Uso geral"),
                                                               ("Destino", "Fazenda / setor", "Não informado"),
                                                               ("Responsavel", "Quem retirou", "Não informado")]):
                tabela = agrupar(coluna, titulo, vazio)
                if tabela is not None:
                    alvo.dataframe(tabela, hide_index=True, width="stretch")
        if not entradas.empty:
            st.markdown("**📥 Quando chegou** (entradas)")
            chegadas = pd.DataFrame({
                "Data": [formatar_data(d) for d in entradas["Data_Hora"]],
                "Qtd": [fmt_qtd(q, unidade) for q in entradas["Quantidade"]],
                "Fornecedor": entradas["Fornecedor"].fillna(""),
                "Documento / NF": entradas["Documento"].fillna(""),
                "Quem recebeu": entradas["Responsavel"].fillna(""),
                "Lançado por": entradas["Usuario"].fillna("") if "Usuario" in entradas.columns else "",
            })
            if "Almoxarifado" in entradas.columns and entradas["Almoxarifado"].fillna("").astype(str).str.strip().any():
                chegadas.insert(1, "Almoxarifado", entradas["Almoxarifado"].fillna("").values)
            st.dataframe(chegadas.head(20), hide_index=True, width="stretch")


@st.dialog("✏️ Editar peça", width="large")
def dialogo_editar_peca(codigo):
    peca = db.obter_peca(codigo)
    if peca is None:
        st.error("Peça não encontrada.")
        return
    categorias = db.obter_categorias()
    if peca["Categoria"] not in categorias:
        categorias.append(peca["Categoria"])
    unidades = db.UNIDADES_PADRAO + ([peca["Unidade"]] if peca["Unidade"] not in db.UNIDADES_PADRAO else [])
    fornecedores = [SEM_VALOR] + db.obter_fornecedores()["Nome"].tolist()
    if peca["Fornecedor"] and peca["Fornecedor"] not in fornecedores:
        fornecedores.append(peca["Fornecedor"])
    todas_maquinas = db.obter_lista("maquinas")
    atuais = db.obter_compatibilidade(codigo)["Maquina"].tolist()
    opcoes_maquinas = todas_maquinas + [m for m in atuais if m not in todas_maquinas]

    st.caption(f"Código `{peca['Codigo']}` (o código não pode ser alterado). O saldo muda só por Entrada/Saída/Ajuste.")
    local = db.almoxarifado_atual()
    rotulo_minimo = "Estoque mínimo"
    locais_edicao = db.obter_almoxarifados()
    minimo_travado = bool(locais_edicao) and local not in locais_edicao
    if minimo_travado:
        rotulo_minimo = "Estoque mínimo (soma das cidades)"
    if local in locais_edicao:
        saldos_locais = db.saldos_por_almoxarifado(codigo)
        linha_local = saldos_locais[saldos_locais["Almoxarifado"] == local]
        # sem linha neste local o mínimo de lá é zero (não a soma das outras cidades)
        peca["Quantidade_Minima"] = float(linha_local.iloc[0]["Minimo"]) if not linha_local.empty else 0.0
        rotulo_minimo = f"Estoque mínimo em {local}"
    with st.form(f"form_editar_{codigo}"):
        c1, c2 = st.columns(2)
        nome = c1.text_input("Nome da peça *", value=peca["Nome"])
        marca = c2.text_input("Marca / fabricante", value=peca["Marca"])
        modelo = c1.text_input("Modelo / medidas", value=peca["Modelo_Medidas"])
        local = c2.text_input("Localização (corredor-prateleira)", value=peca["Localizacao"])
        categoria = c1.selectbox("Categoria", categorias, index=categorias.index(peca["Categoria"]))
        unidade = c2.selectbox("Unidade", unidades, index=unidades.index(peca["Unidade"]))
        minimo = c1.number_input(rotulo_minimo, min_value=0.0, value=float(peca["Quantidade_Minima"]), step=1.0, format="%g",
                                 disabled=minimo_travado,
                                 help="Escolha a cidade no topo da tela para mudar o mínimo de cada almoxarifado."
                                 if minimo_travado else None)
        maximo = c2.number_input("Estoque máximo (0 = sem máximo)", min_value=0.0, value=float(peca["Estoque_Maximo"]), step=1.0, format="%g")
        embalagens = [SEM_VALOR] + EMBALAGENS_PADRAO
        if peca["Embalagem_Compra"] and peca["Embalagem_Compra"] not in embalagens:
            embalagens.append(peca["Embalagem_Compra"])
        embalagem = c1.selectbox("Embalagem de compra", embalagens, index=embalagens.index(peca["Embalagem_Compra"] or SEM_VALOR),
                                 format_func=lambda x: x or "— compra avulsa (na unidade) —",
                                 help="Como o fornecedor vende: caixa, balde, galão… A lista de compras e o pedido saem nessa embalagem.")
        fator = c2.number_input("Quantas unidades vêm em cada embalagem", min_value=0.0, value=float(peca["Qtd_Por_Embalagem"]),
                                step=1.0, format="%g", help="Ex.: caixa com 100 parafusos = 100; balde de 20 L = 20.")
        custo = c1.number_input("Custo médio por unidade (R$)", min_value=0.0, value=float(peca["Custo_Unitario"]), format="%.2f")
        fornecedor = c2.selectbox("Fornecedor", fornecedores, index=fornecedores.index(peca["Fornecedor"]) if peca["Fornecedor"] in fornecedores else 0, format_func=lambda x: x or "— nenhum —")
        maquinas = st.multiselect("Máquinas que usam esta peça", opcoes_maquinas, default=atuais, placeholder="Escolha uma ou mais opções")
        obs = st.text_area("Observações", value=peca["Observacoes"])
        salvar = st.form_submit_button("💾 Salvar alterações", type="primary", width="stretch")

    if salvar:
        if maximo and maximo < minimo:
            st.error("O estoque máximo não pode ser menor que o mínimo.")
            return
        try:
            db.atualizar_peca(
                codigo,
                {
                    "Nome": nome.strip(), "Marca": marca.strip(), "Modelo_Medidas": modelo.strip(), "Localizacao": local,
                    "Categoria": categoria, "Unidade": unidade, "Estoque_Maximo": maximo,
                    **({} if minimo_travado else {"Quantidade_Minima": minimo}),
                    "Custo_Unitario": float(custo), "Fornecedor": fornecedor, "Observacoes": obs.strip(),
                    "Embalagem_Compra": embalagem, "Qtd_Por_Embalagem": fator if embalagem else 1,
                },
                maquinas=maquinas,
            )
        except ValueError as erro:
            st.error(str(erro))
            return
        # o nome pode ter mudado a ordem da tabela: a ficha continua nesta peça
        st.session_state.pop("consulta_tabela", None)
        st.session_state["consulta_codigo_aberto"] = codigo
        avisar("success", f"Peça {codigo} atualizada.")
        st.rerun()


@st.dialog("🗄️ Arquivar peça")
def dialogo_arquivar_peca(codigo):
    peca = db.obter_peca(codigo)
    if peca is None:
        st.error("Peça não encontrada.")
        return
    # histórico em qualquer almoxarifado (não só no escolhido no topo)
    tem_historico = not db.obter_movimentacoes(codigo=codigo, limite=1, almoxarifado=db.ALMOX_TODOS).empty
    st.markdown(
        f"Arquivar **{peca['Nome']}** (`{codigo}`)?\n\n"
        "A peça some das listas, mas o histórico é mantido. Você pode restaurá-la em "
        "*➕ Cadastrar Peça → Peças arquivadas*."
    )
    if float(peca["Quantidade_Atual"] or 0) > 0:
        st.warning(f"Atenção: ela ainda tem saldo de {fmt_qtd(peca['Quantidade_Atual'], peca['Unidade'])}.")
    confirmar_exclusao = (not tem_historico) and st.checkbox(
        "Quero excluir de vez (não dá para desfazer)", key=f"excluir_peca_conf_{codigo}")
    c1, c2 = st.columns(2)
    if c1.button("🗄️ Sim, arquivar", type="primary", width="stretch"):
        db.definir_ativo(codigo, False)
        st.session_state.pop("consulta_codigo_aberto", None)
        st.session_state.pop("consulta_tabela", None)
        avisar("success", f"Peça {codigo} arquivada.")
        st.rerun()
    if not tem_historico and c2.button("🗑️ Excluir de vez", width="stretch", disabled=not confirmar_exclusao):
        try:
            db.excluir_peca_definitivo(codigo)
        except ValueError as erro:
            st.error(str(erro))
            return
        st.session_state.pop("consulta_codigo_aberto", None)
        st.session_state.pop("consulta_tabela", None)
        avisar("success", f"Peça {codigo} excluída.")
        st.rerun()


def tabela_movimentacoes(movs):
    tabela = pd.DataFrame(
        {
            "Data": [formatar_data(d) for d in movs["Data_Hora"]],
            "Tipo": [EMOJI_TIPO.get(t, t) + (" (estornado)" if e else "") for t, e in zip(movs["Tipo"], movs["Estornado"])],
            "Código": movs["Codigo"],
            "Peça": movs["Nome_Peca"],
            "Qtd": [fmt_delta(q) for q in movs["Quantidade"]],
            "Saldo": [f"{fmt_qtd(a)} → {fmt_qtd(n)}" for a, n in zip(movs["Saldo_Anterior"], movs["Saldo_Novo"])],
            "Valor": [brl(v) for v in movs["Valor_Total"]],
            "Máquina": movs["Maquina"],
            "Responsável": movs["Responsavel"],
            "Documento": movs["Documento"],
            "Motivo / Obs.": [" · ".join(x for x in (m, o) if x) for m, o in zip(movs["Motivo"], movs["Observacao"])],
            "Lançado por": movs["Usuario"].fillna("") if "Usuario" in movs.columns else "",
        }
    )
    if "Saldo_Local" in movs.columns and movs["Saldo_Local"].notna().any():
        tabela = tabela.rename(columns={"Saldo": "Saldo total"})
        tabela.insert(tabela.columns.get_loc("Saldo total"), "Saldo no almoxarifado", [
            f"{fmt_qtd(l - q)} → {fmt_qtd(l)}" if pd.notna(l) else ""
            for l, q in zip(movs["Saldo_Local"], movs["Quantidade"])
        ])
    # Colunas que só aparecem quando usadas: almoxarifado, fazenda/setor e lote
    extras = [("Almoxarifado", "Almoxarifado", 1), ("Destino", "Fazenda / setor", "Máquina"), ("Lote", "Lote", "Documento")]
    for coluna, rotulo, depois in extras:
        if coluna in movs.columns and movs[coluna].fillna("").astype(str).str.strip().any():
            posicao = depois if isinstance(depois, int) else tabela.columns.get_loc(depois) + 1
            tabela.insert(posicao, rotulo, movs[coluna].fillna("").astype(str).values)
    return tabela


# ---------------------------------------------------------------------------
# 🧾 Histórico
# ---------------------------------------------------------------------------

def pagina_historico():
    mostrar_aviso()
    st.title("🧾 Histórico de Movimentações")
    st.caption("Tudo o que entrou e saiu, com data, quem fez e para onde foi. Selecione uma linha para estornar um lançamento errado.")

    hoje = agora_brasilia().date()
    c1, c2, c3 = st.columns([1.2, 1, 1])
    periodo = c1.date_input("Período", value=(hoje - timedelta(days=30), hoje), format="DD/MM/YYYY", key="hist_periodo")
    if isinstance(periodo, (tuple, list)):
        inicio = periodo[0] if len(periodo) > 0 else hoje
        fim = periodo[1] if len(periodo) > 1 else inicio
    else:
        inicio = fim = periodo if isinstance(periodo, date) else hoje
    tipos = c2.multiselect("Tipos", db.TIPOS_MOVIMENTACAO, default=db.TIPOS_MOVIMENTACAO, key="hist_tipos", format_func=lambda t: EMOJI_TIPO.get(t, t), placeholder="Escolha uma ou mais opções")
    busca = c3.text_input("Peça, pessoa, máquina, fazenda ou documento", key="hist_busca")

    movs = db.obter_movimentacoes(data_inicio=inicio.isoformat(), data_fim=fim.isoformat())
    if tipos:
        movs = movs[movs["Tipo"].isin(tipos)]
    if busca.strip():
        termo = normalizar(busca)
        texto = (movs["Codigo"] + " " + movs["Nome_Peca"].fillna("") + " " + movs["Responsavel"].fillna("") + " "
                 + movs["Maquina"].fillna("") + " " + movs["Documento"].fillna("") + " " + movs["Fornecedor"].fillna(""))
        for extra in ("Destino", "Lote", "Almoxarifado"):
            if extra in movs.columns:
                texto = texto + " " + movs[extra].fillna("").astype(str)
        movs = movs[texto.apply(normalizar).str.contains(termo, regex=False)]
    movs = movs.reset_index(drop=True)

    validos = movs[movs["Estornado"] == 0]
    entradas = validos[validos["Tipo"] == db.ENTRADA]
    saidas = validos[validos["Tipo"].isin([db.SAIDA, db.SAIDA_OS])]
    tc.cartoes([
        (len(movs), "lançamentos", tc.CINZA),
        (len(entradas), f"entradas · {brl(entradas['Valor_Total'].sum())}", tc.VERDE),
        (len(saidas), f"saídas · {brl(saidas['Valor_Total'].sum())}", tc.AZUL),
        (int((validos["Tipo"] == db.AJUSTE).sum()), "ajustes", tc.LARANJA),
    ])

    if movs.empty:
        st.info("Nenhum lançamento no período/filtro escolhido.")
        return
    _historico_e_estorno(movs, inicio, fim)


# fragmento: marcar uma linha e abrir o estorno não recarregam a tela inteira (nem refazem a consulta do período)
@st.fragment
def _historico_e_estorno(movs, inicio, fim):
    evento = st.dataframe(
        tabela_movimentacoes(movs),
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key="hist_tabela",
    )
    st.download_button(
        "⬇️ Baixar histórico (Excel)",
        data=baixar_excel({"Movimentações": tabela_movimentacoes(movs)}),
        file_name=f"historico_estoque_{inicio:%Y%m%d}_{fim:%Y%m%d}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    linhas = evento.selection.rows if evento is not None else []
    if linhas and linhas[0] < len(movs):
        mov = movs.iloc[linhas[0]]
        with st.container(border=True):
            st.markdown(
                f"**{EMOJI_TIPO.get(mov['Tipo'], mov['Tipo'])}** de **{fmt_delta(mov['Quantidade'])}** · {mov['Nome_Peca']} (`{mov['Codigo']}`)  \n"
                f"{formatar_data(mov['Data_Hora'])} · saldo {fmt_qtd(mov['Saldo_Anterior'])} → {fmt_qtd(mov['Saldo_Novo'])} · {mov['Responsavel'] or 'sem responsável'}"
            )
            if mov["Tipo"] == db.ESTORNO:
                st.caption("Este lançamento é um estorno e não pode ser desfeito.")
            elif mov["Estornado"]:
                st.caption("Este lançamento já foi estornado.")
            elif not pode("estornar"):
                st.caption("🔒 Só o almoxarifado ou o administrador pode estornar lançamentos.")
            else:
                with st.popover("↩️ Estornar este lançamento"):
                    st.write("Será criado um lançamento inverso que desfaz este. Confirma?")
                    pessoas = db.obter_lista("mecanicos")
                    logado = (usuario_atual() or {}).get("Nome", "")
                    if logado and logado not in pessoas:  # com a lista vazia também dá para estornar
                        pessoas = [logado] + pessoas
                    resp = st.selectbox("Quem está estornando", [SEM_VALOR] + pessoas, key="hist_estorno_resp", format_func=lambda x: x or "— selecione —")
                    if st.button("Sim, estornar", type="primary", disabled=not resp, key="hist_estorno_ok"):
                        try:
                            db.estornar_movimentacao(mov["ID"], responsavel=resp)
                        except (ValueError, db.EstoqueInsuficiente, db.EstoqueConcorrente) as erro:
                            st.error(str(erro))
                        else:
                            # o estorno entra no topo da lista: a linha marcada passaria a ser outro lançamento
                            st.session_state.pop("hist_tabela", None)
                            avisar("success", "Lançamento estornado e saldo corrigido.")
                            st.rerun()


# ---------------------------------------------------------------------------
# 📊 Relatórios
# ---------------------------------------------------------------------------

def pagina_relatorios():
    mostrar_aviso()
    st.title("📊 Relatórios do Estoque")

    st.session_state.setdefault("rel_periodo", "90 dias")
    periodo = st.radio("Período de análise", ["30 dias", "90 dias", "180 dias", "365 dias"], key="rel_periodo", horizontal=True)
    dias = int(periodo.split()[0])
    hoje = agora_brasilia().date()
    inicio = hoje - timedelta(days=dias)

    pecas = db.obter_pecas()
    movs = db.obter_movimentacoes(data_inicio=inicio.isoformat(), data_fim=hoje.isoformat())
    saidas = movs[(movs["Tipo"].isin([db.SAIDA, db.SAIDA_OS])) & (movs["Estornado"] == 0)].copy()
    entradas = movs[(movs["Tipo"] == db.ENTRADA) & (movs["Estornado"] == 0)].copy()

    valor_estoque = pecas["Valor_Total"].sum()
    giro = (saidas["Valor_Total"].sum() / valor_estoque) * (365 / dias) if valor_estoque > 0 else 0
    tc.cartoes([
        (brl(valor_estoque), "valor em estoque", tc.VERDE),
        (brl(saidas["Valor_Total"].sum()), f"consumo ({periodo})", tc.AZUL),
        (brl(entradas["Valor_Total"].sum()), f"compras ({periodo})", tc.AZUL),
        (f"{giro:.1f}x".replace(".", ","), "giro anual estimado", tc.CINZA,
         "Quantas vezes por ano o estoque 'gira' no ritmo de consumo do período"),
    ])

    aba_pdf, aba_valor, aba_consumo, aba_abc, aba_parados, aba_export = st.tabs(
        ["📄 Relatório em PDF", "💰 Valor do estoque", "📈 Consumo", "🅰️ Curva ABC", "💤 Itens parados", "📥 Exportar"]
    )

    with aba_valor:
        if pecas.empty:
            st.info("Sem peças cadastradas.")
        else:
            por_categoria = pecas.groupby("Categoria", as_index=False)["Valor_Total"].sum().sort_values("Valor_Total", ascending=True)
            fig = px.bar(por_categoria, x="Valor_Total", y="Categoria", orientation="h", title="Valor parado em estoque por categoria",
                         labels={"Valor_Total": "Valor (R$)", "Categoria": ""})
            st.plotly_chart(fig, width="stretch")
            top = pecas.sort_values("Valor_Total", ascending=False).head(10)
            st.markdown("**10 peças com mais dinheiro parado**")
            st.dataframe(tabela_pecas_para_exibir(top), hide_index=True, width="stretch", column_config=CONFIG_TABELA_PECAS)

    with aba_consumo:
        if saidas.empty:
            st.info("Sem saídas no período.")
        else:
            saidas["Semana"] = saidas["Data_Hora_dt"].dt.to_period("W").dt.start_time
            semanal = saidas.groupby("Semana", as_index=False)["Valor_Total"].sum()
            st.plotly_chart(
                px.bar(semanal, x="Semana", y="Valor_Total", title="Consumo de peças por semana (R$)",
                       labels={"Valor_Total": "R$", "Semana": ""}),
                width="stretch",
            )
            c1, c2 = st.columns(2)
            por_maquina = saidas.assign(Maquina=saidas["Maquina"].replace("", "Uso geral")).groupby("Maquina", as_index=False)["Valor_Total"].sum()
            c1.plotly_chart(px.pie(por_maquina, names="Maquina", values="Valor_Total", title="Gasto com peças por máquina", hole=0.45),
                            width="stretch")
            top_qtd = saidas.assign(Q=-saidas["Quantidade"]).groupby("Nome_Peca", as_index=False)["Q"].sum().sort_values("Q").tail(10)
            c2.plotly_chart(px.bar(top_qtd, x="Q", y="Nome_Peca", orientation="h", title="Peças mais retiradas (unidades)",
                                   labels={"Q": "Unidades", "Nome_Peca": ""}),
                            width="stretch")
            por_pessoa = saidas.assign(Responsavel=saidas["Responsavel"].replace("", "Não informado")).groupby("Responsavel", as_index=False).agg(
                Retiradas=("ID", "count"), Valor=("Valor_Total", "sum"))
            st.markdown("**Retiradas por responsável**")
            st.dataframe(por_pessoa.sort_values("Valor", ascending=False), hide_index=True, width="stretch",
                         column_config={"Valor": st.column_config.NumberColumn(format="R$ %.2f")})
            if "Destino" in saidas.columns and saidas["Destino"].fillna("").astype(str).str.strip().any():
                por_destino = saidas.assign(Destino=saidas["Destino"].fillna("").replace("", "Não informado")).groupby(
                    "Destino", as_index=False).agg(Retiradas=("ID", "count"), Valor=("Valor_Total", "sum"))
                st.markdown("**Retiradas por fazenda / setor**")
                st.dataframe(por_destino.sort_values(["Retiradas", "Valor"], ascending=False), hide_index=True,
                             width="stretch", column_config={"Valor": st.column_config.NumberColumn(format="R$ %.2f")})

    with aba_abc:
        st.caption("**A** = poucas peças que concentram ~80% do gasto (controle rigoroso) · **B** = próximos 15% · **C** = o restante.")
        abc = curva_abc(saidas)
        if abc.empty:
            st.info("Sem consumo no período para calcular a curva ABC.")
        else:
            cor_classe = {"A": "#dc2626", "B": "#f59e0b", "C": "#16a34a"}  # as mesmas das barras
            tc.cartoes([(f"{len(abc[abc['Classe'] == c])} peças",
                         f"classe {c} · {brl(abc.loc[abc['Classe'] == c, 'Valor'].sum())}", cor_classe[c])
                        for c in "ABC"])
            fig = go.Figure()
            fig.add_bar(x=abc["Nome_Peca"], y=abc["Valor"], name="Valor consumido", marker_color=abc["Classe"].map({"A": "#dc2626", "B": "#f59e0b", "C": "#16a34a"}))
            fig.add_scatter(x=abc["Nome_Peca"], y=abc["Acumulado"], name="% acumulado", yaxis="y2", mode="lines+markers")
            fig.update_layout(title="Curva ABC (Pareto)", yaxis=dict(title="R$"), yaxis2=dict(title="%", overlaying="y", side="right", range=[0, 105]),
                              xaxis=dict(showticklabels=False), height=380, legend=dict(orientation="h"))
            st.plotly_chart(fig, width="stretch")
            st.dataframe(abc, hide_index=True, width="stretch", column_config={
                "Valor": st.column_config.NumberColumn(format="R$ %.2f"),
                "Percentual": st.column_config.NumberColumn(format="%.1f%%"),
                "Acumulado": st.column_config.NumberColumn(format="%.1f%%"),
            })

    with aba_parados:
        st.caption(f"Peças com saldo que **não tiveram nenhuma saída nos últimos {dias} dias** — dinheiro parado na prateleira.")
        ultimas = db.ultima_saida_por_peca()
        ultimas["Codigo"] = ultimas["Codigo"].astype(str).str.upper()
        base = pecas.assign(_c=pecas["Codigo"].astype(str).str.upper()).merge(ultimas, left_on="_c", right_on="Codigo", how="left", suffixes=("", "_u"))
        base["Ultima_Saida_dt"] = pd.to_datetime(base["Ultima_Saida"], errors="coerce")
        limite = pd.Timestamp(inicio)
        parados = base[(base["Quantidade_Atual"] > 0) & ((base["Ultima_Saida_dt"].isna()) | (base["Ultima_Saida_dt"] < limite))]
        if parados.empty:
            st.success("Nenhuma peça parada no período. 👏")
        else:
            tc.cartoes([(brl(parados["Valor_Total"].sum()), f"valor parado · {len(parados)} peça(s)", tc.LARANJA)])
            st.dataframe(
                pd.DataFrame({
                    "Código": parados["Codigo"], "Peça": parados["Nome"], "Saldo": parados["Quantidade_Atual"],
                    "Valor": parados["Valor_Total"], "Última saída": [formatar_data(d, com_hora=False) if pd.notna(d) else "nunca" for d in parados["Ultima_Saida_dt"]],
                    "Local": parados["Localizacao"],
                }).sort_values("Valor", ascending=False),
                hide_index=True, width="stretch",
                column_config={"Valor": st.column_config.NumberColumn(format="R$ %.2f")},
            )

    with aba_pdf:
        secao_relatorio_pdf(dias_padrao=dias)

    with aba_export:
        st.write("Planilha completa com estoque, movimentações do período, fornecedores e lista de reposição.")
        reposicao = calcular_reposicao_configurada(pecas, db.obter_fornecedores(), db.obter_configuracoes())
        st.download_button(
            "⬇️ Baixar relatório completo (Excel)",
            data=baixar_excel({
                "Estoque": tabela_pecas_para_exibir(pecas),
                "Movimentações": tabela_movimentacoes(movs),
                "Reposição": reposicao.replace([float("inf")], None),
                "Fornecedores": db.obter_fornecedores().drop(columns=["ID"]),
                "Curva ABC": curva_abc(saidas),
            }),
            file_name=f"relatorio_estoque_{hoje:%Y%m%d}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
        )


# ---------------------------------------------------------------------------
# 📄 Relatório de estoque em PDF
# ---------------------------------------------------------------------------

OPCOES_FILTRO_PDF = {
    "todas": "Todas as peças",
    "atencao": "Só em falta e abaixo do mínimo",
    "com_saldo": "Só peças com saldo",
}
OPCOES_AGRUPAR_PDF = {"categoria": "Categoria", "localizacao": "Localização (prateleira)", "nenhum": "Sem agrupamento"}


def gerar_pdf_estoque(pecas, secoes, dias=90, agrupar_por="categoria", filtro_descricao="", inventario_com_saldo=False):
    """Busca os dados de cada seção pedida e devolve os bytes do PDF."""
    from .relatorio_pdf import gerar_relatorio_estoque

    cfg = db.obter_configuracoes()
    hoje = agora_brasilia()
    reposicao = movs = abc = None
    if db.obter_almoxarifados():
        local = db.almoxarifado_atual()
        onde = f"Almoxarifado: {local}" if local != db.ALMOX_TODOS else "Todos os almoxarifados (soma)"
        filtro_descricao = f"{onde} · {filtro_descricao}" if filtro_descricao else onde
    if "reposicao" in secoes:
        reposicao = calcular_reposicao_configurada(db.obter_pecas(), db.obter_fornecedores(), cfg)
        codigos = set(pecas["Codigo"].astype(str).str.upper())
        reposicao = reposicao[reposicao["Codigo"].astype(str).str.upper().isin(codigos)]
    if "movimentacoes" in secoes or "abc" in secoes:
        inicio = (hoje - timedelta(days=dias)).date().isoformat()
        movs = db.obter_movimentacoes(data_inicio=inicio, data_fim=hoje.date().isoformat())
        saidas = movs[(movs["Tipo"].isin([db.SAIDA, db.SAIDA_OS])) & (movs["Estornado"] == 0)]
        abc = curva_abc(saidas)
    usuario = (usuario_atual() or {}).get("Nome", "")
    return gerar_relatorio_estoque(
        pecas, secoes=secoes, empresa=cfg["nome_empresa"], usuario=usuario, gerado_em=hoje.strftime("%d/%m/%Y %H:%M"),
        filtro_descricao=filtro_descricao, agrupar_por=agrupar_por, reposicao=reposicao, movimentacoes=movs, abc=abc,
        periodo_dias=dias, inventario_com_saldo=inventario_com_saldo,
    )


def secao_relatorio_pdf(dias_padrao=90):
    from .relatorio_pdf import SECOES

    st.markdown("Monte o relatório: escolha o que entra, filtre as peças e baixe o PDF para imprimir ou enviar.")
    pecas = db.obter_pecas()
    secoes = st.multiselect(
        "O que incluir no relatório", list(SECOES), default=["resumo", "posicao", "reposicao"],
        format_func=SECOES.get, key="pdf_secoes", placeholder="Escolha uma ou mais opções",
    )
    c1, c2, c3 = st.columns(3)
    filtro = c1.selectbox("Quais peças", list(OPCOES_FILTRO_PDF), format_func=OPCOES_FILTRO_PDF.get, key="pdf_filtro")
    agrupar = c2.selectbox("Agrupar a posição por", list(OPCOES_AGRUPAR_PDF), format_func=OPCOES_AGRUPAR_PDF.get, key="pdf_agrupar")
    dias = c3.selectbox("Período (movimentações e ABC)", [30, 90, 180, 365], index=[30, 90, 180, 365].index(dias_padrao)
                        if dias_padrao in (30, 90, 180, 365) else 1, format_func=lambda d: f"{d} dias", key="pdf_dias")
    categorias = st.multiselect("Categorias (vazio = todas)", sorted(pecas["Categoria"].unique()), key="pdf_categorias", placeholder="Todas")
    com_saldo = False
    if "inventario" in secoes:
        com_saldo = st.toggle("Mostrar o saldo do sistema na folha de inventário",
                              value=False, key="pdf_inv_saldo",
                              help="Desligado = contagem às cegas: quem conta não vê o número esperado (mais confiável).")

    selecionadas = pecas
    descricao = []
    if filtro == "atencao":
        selecionadas = selecionadas[selecionadas["Quantidade_Atual"] <= selecionadas["Quantidade_Minima"]]
        descricao.append("em falta e abaixo do mínimo")
    elif filtro == "com_saldo":
        selecionadas = selecionadas[selecionadas["Quantidade_Atual"] > 0]
        descricao.append("com saldo")
    if categorias:
        selecionadas = selecionadas[selecionadas["Categoria"].isin(categorias)]
        descricao.append("categorias: " + ", ".join(categorias))
    st.caption(f"{len(selecionadas)} peça(s) no relatório · valor {brl(selecionadas['Valor_Total'].sum())}")

    if st.button("📄 Gerar relatório em PDF", type="primary", disabled=not secoes, key="pdf_gerar"):
        with st.spinner("Montando o PDF..."):
            try:
                st.session_state["_pdf_estoque"] = gerar_pdf_estoque(
                    selecionadas, secoes, dias=dias, agrupar_por=agrupar,
                    filtro_descricao=("Peças " + "; ".join(descricao)) if descricao else "",
                    inventario_com_saldo=com_saldo,
                )
            except Exception as erro:
                st.error(f"Não foi possível gerar o PDF: {erro}")
    if st.session_state.get("_pdf_estoque"):
        st.download_button(
            "⬇️ Baixar relatório em PDF", data=st.session_state["_pdf_estoque"], type="primary",
            file_name=f"relatorio_estoque_{agora_brasilia().strftime('%Y%m%d_%H%M')}.pdf", mime="application/pdf",
            key="pdf_baixar",
        )
