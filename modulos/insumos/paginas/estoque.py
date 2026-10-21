import pandas as pd
import streamlit as st

from .. import bulas
from .. import db
from .. import lancamentos
from .. import ui
from ..utils import CLASSES, fmt_qtd


def pagina():
    st.title("📦 Estoque")
    ui.mensagem_pendente()
    s = db.saldos()
    prods = db.produtos()
    bulas.buscar_em_segundo_plano(prods)  # link da bula dos produtos que ainda não têm (sem travar a tela)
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
    base = prods.set_index("id")[["nome", "principio_ativo", "classe", "unidade", "ativo", "bula_url"]]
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
    exibir = ["nome", "bula_url", "classe", "principio_ativo", "unidade"] + colunas_locais + ["Total", "estoque_minimo",
                                                                                           "Situação"]

    st.caption(f"{len(tabela)} produto(s). Quantidades na unidade de cada produto (L, KG ou UN). "
               "A bula é procurada sozinha na internet — confira na ficha do produto.")
    config = {
        "nome": st.column_config.TextColumn("Produto", width="medium"),
        "classe": "Classe",
        "principio_ativo": "Princípio ativo",
        "unidade": st.column_config.TextColumn("Un.", width="small"),
        "Total": st.column_config.NumberColumn("Total"),
        "estoque_minimo": st.column_config.NumberColumn(
            "Mínimo",
            help=f"Digitado no cadastro ou, se vazio, {db.config('minimo_percentual')}% do total que chegou"),
        "bula_url": st.column_config.LinkColumn(
            "Bula", display_text="📄 abrir",
            help="Achada na internet (confira na ficha do produto, abaixo) ou confirmada por alguém"),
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
    _bula(pid, p)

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


def _bula(pid: int, p):
    """📄 Link da bula: sugerido pela internet, confirmado, trocado ou tirado."""
    url, origem = p.get("bula_url"), p.get("bula_origem")
    url = url if isinstance(url, str) and url else None
    with st.container(border=True):
        if url:
            situacao = "✅ conferida" if origem == bulas.CONFIRMADA else "🔎 achada na internet — confira se é a certa"
            st.markdown(f"**📄 Bula:** {situacao}")
            st.link_button("📄 Abrir a bula", url)
        elif origem == bulas.NAO_ENCONTRADA:
            st.markdown("**📄 Bula:** não achada na internet — busque as opções ou cole o link.")
        elif bulas.tem_bula(p.get("classe")):
            st.markdown("**📄 Bula:** procurando na internet… (aparece aqui em instantes)")
        else:
            st.markdown("**📄 Bula:** esta classe de produto normalmente não tem bula — cole o link se tiver.")
        c1, c2, c3, c4 = st.columns(4)
        if url and origem != bulas.CONFIRMADA and c1.button("✔️ Está certa", key=f"bula_ok_{pid}", width="stretch"):
            bulas.salvar(pid, url, bulas.CONFIRMADA, registrar=True)
            st.rerun()
        if bulas.busca_permitida() and c2.button("🔎 Ver opções", key=f"bula_busca_{pid}", width="stretch"):
            with st.spinner("Procurando a bula na internet…"):
                st.session_state[f"bula_opcoes_{pid}"] = bulas.candidatas(p["nome"], p.get("classe"), 6)
        colar = c3.toggle("✏️ Colar link", key=f"bula_colar_{pid}")
        if url and c4.button("🗑️ Tirar", key=f"bula_tirar_{pid}", width="stretch"):
            bulas.salvar(pid, None, bulas.NAO_ENCONTRADA, registrar=True)
            st.rerun()
        opcoes = st.session_state.get(f"bula_opcoes_{pid}")
        if opcoes is not None:
            if not opcoes:
                st.caption("Nada encontrado agora (ou a busca está fora do ar). Cole o link, se tiver.")
            else:
                escolha = st.radio("Opções achadas (a primeira é a mais provável)", range(len(opcoes)),
                                   format_func=lambda i: f"{opcoes[i]['titulo'][:70] or opcoes[i]['url'][:70]} — "
                                                         f"{opcoes[i]['url'].split('/')[2]}",
                                   key=f"bula_radio_{pid}")
                st.link_button("Abrir esta opção", opcoes[escolha]["url"])
                if st.button("Usar esta", key=f"bula_usar_{pid}", type="primary"):
                    bulas.salvar(pid, opcoes[escolha]["url"], bulas.CONFIRMADA, registrar=True)
                    st.session_state.pop(f"bula_opcoes_{pid}", None)
                    st.rerun()
        if colar:
            novo = st.text_input("Link da bula (PDF ou página)", value=url or "", key=f"bula_link_{pid}",
                                 placeholder="https://…")
            if st.button("Salvar link", key=f"bula_salvar_{pid}", type="primary"):
                novo = novo.strip()
                if not novo.lower().startswith(("http://", "https://")):
                    st.error("O link precisa começar com http:// ou https://")
                else:
                    bulas.salvar(pid, novo, bulas.CONFIRMADA, registrar=True)
                    st.rerun()
