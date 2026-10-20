import pandas as pd
import streamlit as st

from .. import db
from .. import lancamentos
from .. import ui
from ..utils import CLASSES, fmt_qtd


def pagina():
    st.title("📦 Estoque")
    ui.mensagem_pendente()
    s = db.saldos()
    prods = db.produtos()
    # locais ativos + desativados que ainda têm saldo (senão o saldo some da tela)
    com_saldo = set(s.loc[s["saldo"] != 0, "local"])
    locais = [n for n, a in db.locais(False)[["nome", "ativo"]].itertuples(index=False) if a or n in com_saldo]

    f1, f2, f3, f4 = st.columns([3, 2, 2, 1.4])
    busca = f1.text_input("Buscar produto ou princípio ativo", placeholder="ex.: glifosato, XEQUE MATE")
    classes = f2.multiselect("Classe", CLASSES + ["Sem classe"], placeholder="Escolha uma ou mais opções")
    locs = f3.multiselect("Locais", locais, placeholder="Todos")
    zerados = f4.toggle("Mostrar zerados", value=False)

    pivo = (s.pivot_table(index="produto_id", columns="local", values="saldo", aggfunc="sum")
            .reindex(columns=locais).fillna(0.0))
    minimos = db.saldo_total_por_produto().set_index("produto_id")["estoque_minimo"]
    base = prods.set_index("id")[["nome", "principio_ativo", "classe", "unidade", "ativo"]]
    base["estoque_minimo"] = minimos
    tabela = base.join(pivo, how="left").fillna({c: 0.0 for c in locais})
    colunas_locais = locs or locais
    tabela["Total"] = tabela[colunas_locais].sum(axis=1)

    if busca:
        b = busca.upper()
        tabela = tabela[tabela["nome"].str.upper().str.contains(b, regex=False)
                        | tabela["principio_ativo"].fillna("").str.upper().str.contains(b, regex=False)]
    if classes:
        tabela = tabela[tabela["classe"].fillna("Sem classe").isin(classes)]
    tabela["Situação"] = [
        "🔴 Negativo" if t < 0 else ("🟠 Abaixo do mínimo" if m and t < m else ("⚪ Zerado" if t == 0 else "🟢 OK"))
        for t, m in zip(tabela["Total"], tabela["estoque_minimo"])
    ]
    # conta antes de esconder os zerados (busca, classe e locais já valem)
    n = tabela["Situação"].value_counts()
    ui.cartoes([
        (int(n.get("🟢 OK", 0)), "com saldo ok", ui.VERDE),
        (int(n.get("🟠 Abaixo do mínimo", 0)), "abaixo do mínimo",
         ui.LARANJA if n.get("🟠 Abaixo do mínimo", 0) else ui.VERDE),
        (int(n.get("🔴 Negativo", 0)), "saldo negativo", ui.VERMELHO if n.get("🔴 Negativo", 0) else ui.VERDE,
         "Provavelmente faltou lançar uma entrada"),
        (int(n.get("⚪ Zerado", 0)), "zerados", ui.CINZA, "Aparecem na tabela com “Mostrar zerados”"),
    ])

    if not zerados:
        tabela = tabela[(tabela[colunas_locais] != 0).any(axis=1)]
    tabela = tabela.reset_index().rename(columns={"index": "id"}).sort_values("nome")
    exibir = ["nome", "classe", "principio_ativo", "unidade"] + colunas_locais + ["Total", "estoque_minimo", "Situação"]

    st.caption(f"{len(tabela)} produto(s). Quantidades na unidade de cada produto (L, KG ou UN).")
    config = {
        "nome": st.column_config.TextColumn("Produto", width="medium"),
        "classe": "Classe",
        "principio_ativo": "Princípio ativo",
        "unidade": st.column_config.TextColumn("Un.", width="small"),
        "Total": st.column_config.NumberColumn("Total"),
        "estoque_minimo": st.column_config.NumberColumn(
            "Mínimo",
            help=f"Digitado no cadastro ou, se vazio, {db.config('minimo_percentual')}% do total que chegou"),
    }
    for c in colunas_locais:
        config[c] = st.column_config.NumberColumn(c.title())
    evento = st.dataframe(tabela[exibir], hide_index=True, width="stretch", height=520,
                          column_config=config, on_select="rerun", selection_mode="single-row", key="tab_estoque")

    ui.botao_excel({"Estoque": tabela[exibir]}, "estoque_kitagawa")

    st.divider()
    st.subheader("🔎 Ficha do produto")
    linhas = evento.selection.rows if evento and evento.selection else []
    sel_id = int(tabela.iloc[linhas[0]]["id"]) if linhas else None
    mapa = ui.mapa_produtos(apenas_ativos=False)
    ids = list(mapa)
    pid = st.selectbox("Produto", ids, format_func=mapa.get, index=ids.index(sel_id) if sel_id in ids else None,
                       placeholder="Clique numa linha da tabela acima ou busque aqui", key=f"ficha_{sel_id}")
    if pid is None:
        return
    ficha(pid)


def ficha(pid: int):
    p = db.produtos().set_index("id").loc[pid]
    t = db.saldo_total_por_produto().set_index("produto_id").loc[pid]
    c = st.columns(4)
    c[0].markdown(f"**Classe:** {p['classe'] or '—'}")
    c[1].markdown(f"**Princípio ativo:** {p['principio_ativo'] or '—'}")
    c[2].markdown(f"**Concentração:** {p['concentracao'] or '—'}")
    c[3].markdown(f"**Estoque mínimo:** {fmt_qtd(t['estoque_minimo'], p['unidade'])} ({t['minimo_origem']})")

    s = db.saldos().query("produto_id == @pid")
    if s.empty:
        st.info("Sem saldo em nenhum local.")
    else:
        ui.cartoes([(fmt_qtd(r["saldo"], p["unidade"]), r["local"].title(),
                     ui.VERMELHO if r["saldo"] < 0 else ui.AZUL) for _, r in s.iterrows()])

    mov = db.movimentos(produto_ids=[pid])
    if mov.empty:
        return
    st.markdown("**Extrato de movimentações**")
    mov["Efeito"] = [
        ("—" if not a else
         f"-{fmt_qtd(q)} em {l}" + (f" / +{fmt_qtd(q)} em {d}" if t == "TRANSFERENCIA" else "")
         if t in ("SAIDA", "TRANSFERENCIA") else f"{'+' if q >= 0 else ''}{fmt_qtd(q)} em {l}")
        for t, q, l, d, a in zip(mov["tipo"], mov["quantidade"], mov["local"], mov["local_destino"],
                                 mov["afeta_estoque"])
    ]
    lancamentos.lista(mov, f"extrato_{pid}", altura=350,
                      colunas=["id", "data", "Tipo", "quantidade", "Efeito", "fazenda", "funcionario", "validade",
                               "observacao", "usuario"])
    st.caption("“—” no efeito = lançamento histórico da planilha (conta no consumo, não no saldo).")
    ui.botao_excel({"Extrato": mov.drop(columns=[c for c in mov.columns if c.endswith("_id")])},
                   f"extrato_{p['nome'][:20]}", key="xl_extrato")
