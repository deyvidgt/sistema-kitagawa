import streamlit as st

from .. import avisos
from .. import db
from .. import sincronia_rh
from .. import ui
from ..utils import fmt_qtd


def pagina():
    st.title("🔔 Avisos")
    ui.mensagem_pendente()
    if db.banco_vazio():
        st.info("Sem produtos cadastrados.")
        return

    r = avisos.resumo()
    c = st.columns(4)
    c[0].metric(avisos.ACABOU, r["acabou"], help="Saldo zerado em produto que vinha sendo usado (ou que tem mínimo)")
    c[1].metric(avisos.CRITICO, r["critico"],
                help=f"Saldo abaixo de {db.config('critico_percentual')}% do estoque mínimo")
    c[2].metric(avisos.MINIMO, r["minimo"], help="Saldo menor que o estoque mínimo")
    c[3].metric(avisos.ACABANDO, r["acabando"],
                help=f"O saldo dura menos de {db.config('dias_alerta')} dias no ritmo de consumo atual")
    c = st.columns(4)
    c[0].metric("⚠️ Saldo negativo", r["negativos"])
    c[1].metric("⏰ Vencidos / vencem em 30 dias", r["validade"])
    c[2].metric("🌱 Aplicações com alerta", r["aplicacao"],
                help="Fora da carência, reentrada em andamento ou dose acima da recomendada")

    abas = st.tabs([f"📉 Estoque ({r['total']})", f"⏰ Validade ({r['validade']})",
                    f"🌱 Carência / reentrada / dose ({r['aplicacao']})", f"⚠️ Saldo negativo ({r['negativos']})"])
    with abas[0]:
        acabando()
    with abas[1]:
        validade()
    with abas[2]:
        aplicacoes()
    with abas[3]:
        negativos()
    # Antes ficava numa página ⚙️ Configurações só para isto (e um "Sobre" com a versão, que já está no RH).
    with st.expander("⚙️ Regras dos avisos e do estoque mínimo"):
        configurar()


def acabando():
    df = avisos.produtos_acabando()
    st.caption(
        f"Consumo médio dos últimos **{db.config('dias_consumo')} dias**. “Acabando” = o saldo dá para menos de "
        f"**{db.config('dias_alerta')} dias**. A sugestão de compra repõe o suficiente para "
        f"{int(db.config('dias_alerta')) * 2} dias (ou até o mínimo)."
    )
    if df.empty:
        st.success("Nenhum produto acabando. 👍")
        return
    filtro = st.multiselect("Mostrar", list(avisos.ORDEM), default=list(avisos.ORDEM), key="av_filtro", placeholder="Escolha uma ou mais opções")
    df = df[df["situacao"].isin(filtro)]
    st.dataframe(
        df[["situacao", "produto", "classe", "unidade", "saldo", "estoque_minimo", "minimo_origem", "consumo_dia", "dias_restantes",
            "acaba_em", "ultima_saida", "sugestao_compra"]],
        hide_index=True, width="stretch", height=520,
        column_config={
            "situacao": "Situação", "produto": "Produto", "classe": "Classe", "unidade": "Un.",
            "saldo": st.column_config.NumberColumn("Saldo total"),
            "estoque_minimo": st.column_config.NumberColumn("Mínimo"),
            "minimo_origem": "Mínimo vem de",
            "consumo_dia": st.column_config.NumberColumn("Consumo/dia"),
            "dias_restantes": st.column_config.NumberColumn("Dura (dias)"),
            "acaba_em": st.column_config.DateColumn("Previsão de acabar", format="DD/MM/YYYY"),
            "ultima_saida": st.column_config.DateColumn("Última saída", format="DD/MM/YYYY"),
            "sugestao_compra": st.column_config.NumberColumn("Sugestão de compra"),
        },
    )
    ui.botao_excel({"Produtos acabando": df.drop(columns=["produto_id", "ativo", "minimo_manual"])}, "lista_de_compras",
                   label="⬇️ Baixar lista de compras (Excel)")
    st.caption(f"Estoque mínimo automático = {db.config('minimo_percentual')}% do total que chegou (saldo inicial "
               "+ entradas). Para um valor fixo, digite o mínimo em 🗂️ Cadastros › Produtos.")


def negativos():
    df = avisos.saldos_negativos()
    if df.empty:
        st.success("Nenhum saldo negativo.")
        return
    st.caption("Saldo negativo quase sempre é entrada que não foi lançada, ou saída lançada no local errado. "
               "Corrija com uma Entrada, Transferência ou Ajuste em 🔄 Movimentar.")
    df = df.assign(Saldo=[fmt_qtd(s, u) for s, u in zip(df["saldo"], df["unidade"])])
    st.dataframe(df[["produto", "local", "Saldo"]], hide_index=True, width="stretch",
                 column_config={"produto": "Produto", "local": "Local"})


def validade():
    prazo = st.radio("Mostrar produtos vencidos e que vencem em até", [30, 60, 90], horizontal=True,
                     format_func=lambda d: f"{d} dias", key="av_prazo")
    df = avisos.validades_criticas(prazo)
    if df.empty:
        st.success(f"Nenhum produto com saldo vencido ou vencendo nos próximos {prazo} dias.")
        return
    df = df.assign(Situação=[ui.status_validade(v, o) for v, o in zip(df["validade"], df["validade_obs"])])
    resumo = df["Situação"].value_counts()
    c = st.columns(4)
    for col, sit in zip(c, ["🔴 Vencido", "🟠 Vence em até 30 dias", "🟡 Vence em até 60 dias",
                            "🔵 Vence em até 90 dias"]):
        col.metric(sit, int(resumo.get(sit, 0)))
    st.dataframe(df[["Situação", "produto", "local", "validade", "lote", "saldo", "unidade"]], hide_index=True,
                 width="stretch",
                 column_config={"produto": "Produto", "local": "Local", "unidade": "Un.", "lote": "Lote",
                                "validade": st.column_config.DateColumn("Validade", format="DD/MM/YYYY"),
                                "saldo": st.column_config.NumberColumn("Saldo")})
    ui.botao_excel({"Validades": df}, "validades_criticas", key="xl_val_av")


def aplicacoes():
    sem_nr31 = sincronia_rh.aplicadores_sem_nr31()
    if sem_nr31:
        st.warning("👷 **Aplicadores sem NR-31 válida no RH** (aplicaram nos últimos 90 dias): "
                   + ", ".join(f"{n} ({'sem curso' if s == 'sem' else 'vencido'})" for n, s in sem_nr31)
                   + ". A NR-31 exige capacitação para quem aplica agrotóxico — registre em Cursos NR, no RH.")
    st.caption("Saídas com dados de aplicação (área, colheita prevista, hora) conferidas com a carência, a "
               "reentrada e a dose recomendada cadastradas no produto. Últimos 12 meses.")
    df = avisos.aplicacoes_com_alerta()
    if df.empty:
        st.success("Nenhuma aplicação com alerta.")
        st.caption("Para conferir, cadastre carência/reentrada/dose no produto e preencha “Dados da aplicação” "
                   "na saída.")
        return
    st.dataframe(df[["alerta", "data", "hora_aplicacao", "produto", "quantidade", "unidade", "fazenda", "cultura",
                     "talhao", "area_ha", "data_colheita", "carencia_dias", "reentrada_horas"]],
                 hide_index=True, width="stretch",
                 column_config={"alerta": "Alerta", "data": st.column_config.DateColumn("Aplicação", format="DD/MM/YYYY"),
                                "hora_aplicacao": "Hora", "produto": "Produto",
                                "quantidade": st.column_config.NumberColumn("Qtd"), "unidade": "Un.",
                                "fazenda": "Fazenda", "cultura": "Cultura", "talhao": "Talhão",
                                "area_ha": st.column_config.NumberColumn("Área (ha)"),
                                "data_colheita": st.column_config.DateColumn("Colheita prevista", format="DD/MM/YYYY"),
                                "carencia_dias": "Carência (d)", "reentrada_horas": "Reentrada (h)"})


def configurar():
    admin = st.session_state.get("usuario", {}).get("perfil") == "admin"
    if not admin:
        st.info("Somente administradores alteram estes parâmetros.")
    with st.form("cfg_avisos"):
        c1, c2 = st.columns(2)
        pct = c1.number_input("Estoque mínimo automático (% do total que chegou)", 0.0, 100.0,
                              float(db.config("minimo_percentual")), step=0.5, disabled=not admin,
                              help="Vale para produtos sem mínimo digitado no cadastro.")
        crit = c2.number_input("Estoque crítico (% do mínimo)", 0.0, 100.0, float(db.config("critico_percentual")),
                               step=5.0, disabled=not admin,
                               help="Abaixo deste percentual do mínimo, o produto aparece como crítico.")
        c1, c2 = st.columns(2)
        dc = c1.number_input("Calcular consumo médio com os últimos (dias)", 7, 730,
                             int(db.config("dias_consumo")), disabled=not admin)
        da = c2.number_input("Avisar quando o estoque durar menos de (dias)", 1, 365,
                             int(db.config("dias_alerta")), disabled=not admin)
        if st.form_submit_button("Salvar", type="primary", disabled=not admin):
            db.salvar_config("dias_consumo", dc)
            db.salvar_config("dias_alerta", da)
            db.salvar_config("minimo_percentual", pct)
            db.salvar_config("critico_percentual", crit)
            ui.ok_e_recarregar("Configuração dos avisos salva.")
