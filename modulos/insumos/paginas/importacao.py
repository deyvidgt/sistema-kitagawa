"""Assistente de importação da planilha: 1) analisar  2) conferir nomes e diferenças  3) importar."""
import hashlib
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from .. import db
from .. import importar
from .. import ui


def secao():
    st.subheader("📥 Importar planilha de estoque")
    st.markdown(
        "Formato da **Estoque Kitagawa 2026.xlsx**: catálogo na aba *Geral*, saldos nas abas de cada local "
        "(Escritório, SFS Barracão, Brejo, Rio Velho, Santo Antônio, Bio Sala SFS) e histórico nas abas "
        "*Controle de saídas*. **Nada é gravado até você conferir e confirmar.**"
    )
    arquivo = st.file_uploader("Planilha (.xlsx)", type=["xlsx"], key="imp_arquivo")
    usar_padrao = arquivo is None and importar.PLANILHA_PADRAO.exists()
    if usar_padrao:
        st.caption(f"Sem arquivo enviado: será usada `{importar.PLANILHA_PADRAO.name}` da pasta do sistema.")
    if not (arquivo or usar_padrao):
        return

    conteudo = arquivo.getvalue() if arquivo else importar.PLANILHA_PADRAO.read_bytes()
    nome = arquivo.name if arquivo else importar.PLANILHA_PADRAO.name
    assinatura = hashlib.sha1(conteudo).hexdigest()

    if st.button("🔍 1. Analisar planilha", type="primary", key="imp_analisar"):
        with st.spinner("Lendo a planilha e comparando com o sistema..."):
            with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
                tmp.write(conteudo)
            dados = importar.ler_planilha(Path(tmp.name))
            st.session_state["imp"] = {"assinatura": assinatura, "nome": nome, "caminho": tmp.name,
                                       "dados": dados, "analise": importar.analisar(dados)}
    imp = st.session_state.get("imp")
    if not imp or imp["assinatura"] != assinatura:
        st.caption("Clique em **Analisar** para ver o que a planilha tem antes de importar.")
        return
    conferir_e_importar(imp)


def conferir_e_importar(imp):
    dados, an = imp["dados"], imp["analise"]
    comp = pd.DataFrame(an["comparacao"])
    difs = comp[comp["diferenca"].abs() > 0] if len(comp) else comp

    st.markdown(f"#### 2. Conferir · `{imp['nome']}`")
    c = st.columns(5)
    c[0].metric("Produtos na planilha", len(dados["catalogo"]))
    c[1].metric("Já cadastrados", len(an["reconhecidos"]))
    c[2].metric("Não reconhecidos", len(an["nao_reconhecidos"]),
                help="Nomes que não batem com nenhum produto cadastrado. Confira na aba abaixo.")
    c[3].metric("Saldos diferentes do sistema", len(difs))
    c[4].metric("Saídas novas", len(an["saidas_novas"]),
                help=f"De {an['saidas_total']} linhas de saída na planilha, as que ainda não estão no sistema.")

    abas = st.tabs([f"🏷️ Nomes não reconhecidos ({len(an['nao_reconhecidos'])})",
                    f"⚖️ Diferenças de saldo ({len(difs)})", "📍 Resumo por local",
                    f"📤 Saídas novas ({len(an['saidas_novas'])})",
                    f"⚠️ Linhas ignoradas ({len(dados['avisos'])})"])
    mapa = {}
    with abas[0]:
        mapa = conferir_nomes(an)
    with abas[1]:
        if difs.empty:
            st.success("Os saldos da planilha batem com o sistema.")
        else:
            st.dataframe(difs.drop(columns=["chave"]).sort_values(["local", "produto"]), hide_index=True,
                         use_container_width=True, height=380,
                         column_config={"local": "Local", "produto": "Produto",
                                        "planilha": st.column_config.NumberColumn("Planilha"),
                                        "sistema": st.column_config.NumberColumn("Sistema"),
                                        "diferenca": st.column_config.NumberColumn("Diferença"),
                                        "reconhecido": st.column_config.CheckboxColumn("Já cadastrado")})
    with abas[2]:
        if len(comp):
            res = comp.groupby("local").agg(produtos=("produto", "count"),
                                            diferentes=("diferenca", lambda d: int((d.abs() > 0).sum())))
            st.dataframe(res.reset_index(), hide_index=True, use_container_width=True,
                         column_config={"local": "Local", "produtos": "Produtos com saldo na planilha",
                                        "diferentes": "Diferentes do sistema"})
    with abas[3]:
        if an["periodo"]:
            st.caption(f"Período das saídas na planilha: {an['periodo'][0]:%d/%m/%Y} a {an['periodo'][1]:%d/%m/%Y}.")
        if an["saidas_novas"]:
            df = pd.DataFrame(an["saidas_novas"])
            df["produto"] = df["chave"].map(lambda k: dados["catalogo"][k]["nome"].strip().upper())
            st.dataframe(df[["data", "tipo", "produto", "qtd", "unidade", "fazenda", "funcionario"]]
                         .sort_values("data", ascending=False), hide_index=True, use_container_width=True, height=320,
                         column_config={"data": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                                        "qtd": st.column_config.NumberColumn("Qtd")})
        else:
            st.success("Todas as saídas da planilha já estão no sistema.")
    with abas[4]:
        if dados["avisos"]:
            st.write("\n".join(f"- {a}" for a in dados["avisos"]))
        else:
            st.success("Nenhuma linha ignorada.")

    st.markdown("#### 3. Importar")
    opcoes = ["atualizar", "substituir"]
    rotulos = {"atualizar": "🔄 Atualizar sem apagar nada (recomendado)",
               "substituir": "🧨 Substituir tudo (apaga cadastros e lançamentos e importa do zero)"}
    modo = st.radio("Como importar", opcoes, format_func=rotulos.get, index=1 if an["banco_vazio"] else 0,
                    key="imp_modo")
    data_inv = st.date_input("Data da contagem da planilha", date.today(), format="DD/MM/YYYY", key="imp_data")

    if modo == "atualizar":
        c1, c2 = st.columns(2)
        atualizar_saldos = c1.checkbox(f"Ajustar os saldos para a contagem da planilha ({len(difs)} diferença(s))",
                                       value=len(difs) > 0, key="imp_saldos",
                                       help="Lança ajustes com motivo “Contagem de inventário” — o histórico fica.")
        zerar = c1.checkbox("Zerar produtos que não aparecem na aba do local", value=False, key="imp_zerar",
                            disabled=not atualizar_saldos,
                            help="Se a aba de um local não lista um produto que o sistema tem lá, o saldo vira 0.")
        importar_saidas = c2.checkbox(f"Adicionar as saídas novas ({len(an['saidas_novas'])})",
                                      value=len(an["saidas_novas"]) > 0, key="imp_saidas")
        descontam = c2.checkbox("As saídas novas descontam do estoque (SFS Barracão)", value=False,
                                key="imp_desc", disabled=not importar_saidas,
                                help="Deixe desmarcado se os saldos vieram da mesma planilha (já estão descontados); "
                                     "senão a saída seria descontada duas vezes.")
        pode = atualizar_saldos or importar_saidas
        if st.button("✅ Importar", type="primary", disabled=not pode, key="imp_ok"):
            barra = st.progress(0.0, text="Começando...")
            r = importar.aplicar(dados, an, mapa, atualizar_saldos=atualizar_saldos, importar_saidas=importar_saidas,
                                 data_inventario=data_inv, zerar_ausentes=zerar, saidas_descontam=descontam,
                                 nome_arquivo=imp["nome"], progresso=lambda f, t: barra.progress(min(f, 1.0), text=t))
            st.session_state.pop("imp", None)
            ui.ok_e_recarregar(
                f"Importação concluída: {r['ajustes']} saldo(s) ajustado(s), {r['zerados']} zerado(s), "
                f"{r['saidas']} saída(s) e {r['devolucoes']} devolução(ões) novas, {r['produtos_novos']} produto(s) "
                f"novo(s), {r['apelidos']} nome(s) ligado(s) a produtos existentes.")
    else:
        if not an["banco_vazio"]:
            st.error("Todos os cadastros, movimentações e lançamentos do sistema serão apagados e substituídos pela "
                     "planilha. A auditoria e os usuários são mantidos. Antes, o sistema guarda sozinho uma cópia de "
                     "tudo (dá para voltar em 🕒 Cópias automáticas, logo abaixo).", icon="⚠️")
        confirmar = st.checkbox("Entendo e quero substituir tudo", key="imp_conf") if not an["banco_vazio"] else True
        if st.button("✅ Importar", type="primary", disabled=not confirmar, key="imp_ok_sub"):
            with st.spinner("Importando..."):
                r = importar.importar(Path(imp["caminho"]), data_inv, substituir=True)
            st.session_state.pop("imp", None)
            ui.ok_e_recarregar(f"Importado: {r['produtos']} produtos, {r['saldos']} saldos por local, "
                               f"{r['saidas']} saídas e {r['devolucoes']} devoluções históricas.")


def conferir_nomes(an) -> dict:
    """Tabela para ligar nomes da planilha a produtos já cadastrados (ou cadastrar como novos)."""
    if not an["nao_reconhecidos"]:
        st.success("Todos os nomes da planilha já são conhecidos pelo sistema.")
        return {}
    st.caption("Para cada nome desconhecido, escolha o produto cadastrado que é o mesmo (o sistema sugere os "
               "parecidos) ou deixe **cadastrar como novo**. O nome fica ligado ao produto e é reconhecido nas "
               "próximas importações.")
    prods = db.produtos(apenas_ativos=True)
    opcoes = [importar.CRIAR_NOVO] + prods["nome"].tolist()
    id_por_nome = dict(zip(prods["nome"], prods["id"].astype(int)))
    tabela = pd.DataFrame([{
        "Nome na planilha": n["nome_planilha"],
        "Usar o produto": n["sugestao"] if n["sugestao"] in id_por_nome else importar.CRIAR_NOVO,
        "Semelhança": f"{n['semelhanca']}%" if n["semelhanca"] else "—",
        "_chave": n["chave"],
    } for n in an["nao_reconhecidos"]])
    editada = st.data_editor(
        tabela, hide_index=True, use_container_width=True, height=min(420, 38 + 35 * len(tabela)), key="imp_mapa",
        disabled=["Nome na planilha", "Semelhança"], column_order=["Nome na planilha", "Usar o produto", "Semelhança"],
        column_config={"Usar o produto": st.column_config.SelectboxColumn(options=opcoes, required=True,
                                                                          width="large")},
    )
    return {r["_chave"]: id_por_nome.get(r["Usar o produto"]) for _, r in editada.iterrows()}
