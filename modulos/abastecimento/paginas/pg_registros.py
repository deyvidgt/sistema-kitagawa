# =================================================================
# PAGES/PG_REGISTROS.PY
# =================================================================
import streamlit as st
import pandas as pd
from datetime import datetime
import db
import avisos
from theme_web import get_theme, cabecalho, kpis
from export_utils import botoes_download, fmt_brl, numero_br, tabela_br

PRODUTOS = ["DIESEL S10","DIESEL S500","GASOLINA","ETANOL",
            "ARLA 32","ÓLEO","FILTRO","PNEU","OUTRO"]


def render():
    t = get_theme()

    cabecalho("Registros", "Pesquise, edite ou exclua lançamentos", icon="receipt_long")

    msg = st.session_state.pop("msg_registros", None)
    if msg:
        st.success(msg)
    aviso = st.session_state.pop("msg_registros_aviso", None)
    if aviso:
        st.warning(aviso, icon=":material/speed:")

    # ── Filtros ───────────────────────────────────────────────────
    c1,c2,c3,c4,c5,c6 = st.columns([1.3,1.3,1,1,1.2,.8])
    placa_f   = c1.text_input(":material/search: Placa / ID", placeholder="ex: ABC1234")
    produto_f = c2.text_input(":material/local_gas_station: Produto",    placeholder="ex: DIESEL")
    data_ini  = c3.date_input("De",  value=None, format="DD/MM/YYYY")
    data_fim  = c4.date_input("Até", value=None, format="DD/MM/YYYY")
    categ_f   = c5.selectbox(":material/folder: Categoria", ["Todas","ABASTECIMENTO","MANUTENÇÃO"])
    limite    = c6.selectbox("Mostrar", [100, 500, 2000, 10000], index=1)

    df = db.get_registros(
        data_ini=str(data_ini)    if data_ini   else None,
        data_fim=str(data_fim)    if data_fim   else None,
        placa=placa_f.upper()     if placa_f    else None,
        produto=produto_f.upper() if produto_f  else None,
        limit=limite)
    if not df.empty and categ_f != "Todas":
        df = df[df["categoria"] == categ_f]

    if df.empty:
        st.info("Nenhum registro encontrado."); return
    df = df.reset_index(drop=True)

    abast  = df[df["categoria"] == "ABASTECIMENTO"]
    litros = abast["quantidade"].sum()
    kpis([
        ("Registros", numero_br(len(df), 0),
         f"limite de {numero_br(limite, 0)}" if len(df) >= limite else "", t["C_ACCENT"]),
        ("Valor total", fmt_brl(df["valor"].sum()), "", t["C_WARNING"]),
        ("Litros", f"{numero_br(litros, 2)} L", "combustível", t["C_SUCCESS"]),
        ("Preço médio / L", fmt_brl(abast["valor"].sum() / litros) if litros else "—",
         "", t["C_MUTED"]),
    ])

    # ── Downloads ─────────────────────────────────────────────────
    df_exp = df[["id","data_fmt","placa","produto","responsavel",
                 "valor","quantidade","horimetro","categoria"]].copy()
    df_exp.columns = ["ID","Data","Placa","Produto","Condutor",
                      "Valor R$","Litros","Horímetro","Categoria"]

    botoes_download(st, df_exp, "registros",
        "REGISTROS — KITAGAWA",
        colunas_pdf=["Data","Placa","Produto","Valor R$","Litros","Categoria"],
        sheets_excel={"Registros": df_exp})

    from export_utils import botao_whatsapp
    detalhes_itens = ""
    for _, row in df.head(15).iterrows():
        detalhes_itens += f"• {row['data_fmt']} | *{row['placa']}* | {row['produto']} | {fmt_brl(row['valor'])}" + (f" | {numero_br(row['quantidade'], 2)}L" if row['quantidade'] > 0 else "") + "\n"
    if len(df) > 15:
        detalhes_itens += f"... e mais {len(df) - 15} registro(s).\n"

    msg_reg = (
        f"📋 *KITAGAWA — Relatório Filtrado*\n"
        f"Filtros: Placa [{placa_f or 'Todas'}] | Produto [{produto_f or 'Todos'}]\n"
        f"Lançamentos: {len(df)} | Valor: {fmt_brl(df['valor'].sum())} | Litros: {numero_br(litros, 2)} L\n\n"
        f"*Lançamentos Recentes:*\n"
        f"{detalhes_itens}"
    )
    st.markdown(botao_whatsapp(msg_reg, "Enviar Lançamentos Filtrados no WhatsApp"), unsafe_allow_html=True)

    # ── Tabela (clique numa linha para editar/excluir) ────────────
    df_tab = df[["id","data","placa","produto","responsavel",
                 "valor","quantidade","horimetro","categoria"]].copy()
    df_tab["categoria"] = df_tab["categoria"].map(
        {"ABASTECIMENTO": "Abastecimento", "MANUTENÇÃO": "Manutenção"}
    ).fillna(df_tab["categoria"])
    df_tab = tabela_br(df_tab, moeda=["valor"], litros=["quantidade"],
                       inteiros=["horimetro"])

    st.caption(":material/touch_app: Clique em uma linha para editar ou excluir o lançamento.")
    evento = st.dataframe(
        df_tab, width="stretch", hide_index=True, height=420,
        on_select="rerun", selection_mode="single-row", key="tab_registros",
        column_config={
            "id":          st.column_config.NumberColumn("ID", width="small"),
            "data":        st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
            "placa":       "Placa",
            "produto":     "Produto",
            "responsavel": "Condutor",
            "valor":       "Valor",
            "quantidade":  "Litros",
            "horimetro":   "Horímetro",
            "categoria":   "Categoria",
        })

    linhas = evento.selection.rows if evento and evento.selection else []
    if not linhas:
        return
    r = df.iloc[linhas[0]]
    reg_id = int(r["id"])

    st.divider()
    st.markdown(f"### :material/edit: Lançamento #{reg_id} — {r['data_fmt']} · {r['placa']} · "
                f"{r['produto']} · {fmt_brl(r['valor'])}")

    eventos = db.get_historico_item("registros", reg_id)
    if not eventos.empty:
        def _ev(e):
            return f"**{e['usuario']}** em {e['quando'].strftime('%d/%m/%Y às %H:%M')}"
        criado = eventos[eventos["acao"] == "criou"]
        editado = eventos[eventos["acao"] == "editou"]
        partes = []
        if not criado.empty:
            partes.append(f"Lançado por {_ev(criado.iloc[0])}")
        if not editado.empty:
            partes.append(f"última alteração por {_ev(editado.iloc[-1])} "
                          f"({len(editado)} alteração(ões))")
        if partes:
            st.caption(" · ".join(partes))
    elif str(r.get("arquivo_origem", "")) not in ("", "LANÇAMENTO MANUAL"):
        st.caption(f"Importado da planilha **{r['arquivo_origem']}**.")

    aba_edit, aba_del = st.tabs([":material/edit: Editar", ":material/delete: Excluir"])

    with aba_edit:
        veics = db.get_veiculos()
        conds = db.get_condutores()
        lv = veics["placa"].tolist() if not veics.empty else []
        lc = conds["nome"].tolist()  if not conds.empty else []
        if r["placa"] not in lv:
            lv.insert(0, r["placa"])
        if r["responsavel"] and r["responsavel"] not in lc:
            lc.insert(0, r["responsavel"])
        produtos = PRODUTOS.copy()
        # Mantém o produto atual (antes sempre voltava para DIESEL S10)
        if r["produto"] and r["produto"] not in produtos:
            produtos.insert(0, r["produto"])

        # Referência do horímetro anterior (o aviso aparece ao salvar)
        anterior = avisos.horimetro_anterior(
            r["placa"], r["data"].strftime("%Y-%m-%d") if pd.notna(r["data"]) else None,
            excluir_id=reg_id)
        aviso_atual = avisos.aviso_horimetro(anterior, r["horimetro"])
        if aviso_atual:
            st.warning(aviso_atual, icon=":material/speed:")
        elif anterior:
            st.caption(avisos.referencia_horimetro(anterior))

        with st.form(f"form_editar_{reg_id}"):
            c1,c2,c3 = st.columns(3)
            nova_data  = c1.date_input(":material/calendar_month: Data", format="DD/MM/YYYY",
                value=r["data"].date() if pd.notna(r["data"]) else datetime.now().date())
            nova_placa = c2.selectbox(":material/local_shipping: Placa", lv, index=lv.index(r["placa"]))
            nova_cat   = c3.selectbox(":material/folder: Categoria", ["ABASTECIMENTO","MANUTENÇÃO"],
                index=0 if r["categoria"] == "ABASTECIMENTO" else 1)
            novo_prod  = c1.selectbox(":material/local_gas_station: Produto", produtos,
                index=produtos.index(r["produto"]) if r["produto"] in produtos else 0)
            novo_cond  = c2.selectbox(":material/person: Condutor", lc or ["—"],
                index=lc.index(r["responsavel"]) if r["responsavel"] in lc else 0)
            novo_val   = c3.number_input(":material/payments: Valor R$",
                value=float(r["valor"]), step=0.01, format="%.2f")
            nova_qtd   = c1.number_input(":material/inventory_2: Litros",
                value=float(r["quantidade"]), step=0.1, format="%.1f")
            novo_hor   = c2.number_input(":material/speed: Horímetro",
                value=float(r["horimetro"]), step=1.0, format="%.0f")
            salvar = st.form_submit_button(
                ":material/save: SALVAR ALTERAÇÕES", width="stretch", type="primary")

        if salvar:
            anterior = avisos.horimetro_anterior(nova_placa, str(nova_data), excluir_id=reg_id)
            aviso_hor = avisos.aviso_horimetro(anterior, novo_hor)
            if db.atualizar_registro(reg_id, str(nova_data), novo_prod,
                                      novo_cond, nova_placa, novo_val,
                                      nova_qtd, novo_hor, nova_cat):
                if aviso_hor:
                    st.session_state["msg_registros_aviso"] = (
                        f"Registro #{reg_id} salvo com aviso: {aviso_hor}")
                st.session_state["msg_registros"] = f":material/check_circle: Registro #{reg_id} atualizado!"
                st.rerun()
            else:
                st.error("Não foi possível salvar.")

    with aba_del:
        st.warning("Esta ação não pode ser desfeita.", icon=":material/warning:")
        certeza = st.checkbox(f"Confirmo que quero excluir o lançamento #{reg_id}",
                              key=f"conf_del_{reg_id}")
        if st.button(":material/delete: EXCLUIR LANÇAMENTO", type="primary", disabled=not certeza,
                     key=f"btn_del_{reg_id}"):
            if db.excluir_registro(reg_id):
                st.session_state["msg_registros"] = f":material/delete: Registro #{reg_id} excluído."
                st.rerun()
            else:
                st.error("Não foi possível excluir.")
