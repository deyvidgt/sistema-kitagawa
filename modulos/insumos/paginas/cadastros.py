import difflib

import pandas as pd
import streamlit as st

from .. import auth
from .. import db
from .. import sincronia_rh
from .. import ui
from ..utils import CLASSES, CLASSES_TOXICOLOGICAS, DOSE_UNIDADES, EMBALAGENS, UNIDADES, chave

NOMES = {"produtos": "produto", "locais": "local", "fazendas": "fazenda", "funcionarios": "funcionário"}
COLUNA_MOV = {"produtos": "produto_id", "locais": "local_id", "fazendas": "fazenda_id",
              "funcionarios": "funcionario_id"}


def pagina():
    st.title("🗂️ Cadastros")
    ui.mensagem_pendente()
    # Usuários ficam no sistema RH (Usuários & Permissões).
    nomes_abas = ["🧪 Produtos", "🏠 Locais de estoque", "🌾 Fazendas", "👷 Funcionários", "🔗 Mesclar duplicados"]
    # key fixa: a mensagem "excluído" aparece acima das abas e, sem key, as abas eram recriadas e voltavam
    # para Produtos; com key + rerun a aba ativa fica em st.session_state["aba_cadastros_ativa"]
    abas = st.tabs(nomes_abas, key="aba_cadastros_ativa", on_change="rerun")
    # só a aba aberta roda: cada aba faz consultas ao banco remoto, e antes todas rodavam a cada clique
    if abas[0].open:
        with abas[0]:
            produtos()
    if abas[1].open:
        with abas[1]:
            simples("locais", "Locais onde o produto fica guardado (depósitos, barracões, salas).")
    if abas[2].open:
        with abas[2]:
            simples("fazendas", "Destinos das saídas de produto.")
    if abas[3].open:
        with abas[3]:
            if auth.eh_admin():
                sincronia_rh.tela()
            simples("funcionarios", "Quem retira / transporta os produtos.")
    if abas[4].open:
        with abas[4]:
            mesclar()


# ---------------------------------------------------------------- componentes comuns
def _usos(tabela: str) -> pd.Series:
    col = COLUNA_MOV[tabela]
    extra = (" UNION ALL SELECT local_destino_id FROM movimentos WHERE local_destino_id IS NOT NULL"
             if tabela == "locais" else "")
    df = db.consulta(f"SELECT id, COUNT(*) AS n FROM (SELECT {col} AS id FROM movimentos WHERE {col} IS NOT NULL"
                     f"{extra}) GROUP BY id")
    return df.set_index("id")["n"]


# colunas Ativo / Lançamentos iguais em todas as tabelas de cadastro
COLUNAS_STATUS = {
    "Ativo": st.column_config.TextColumn("Ativo", width="small", alignment="center"),
    "n": st.column_config.NumberColumn("Lançamentos", format="%d", width="small", alignment="right"),
}


def _rotulo_sel(sel: pd.DataFrame):
    """Texto da barra de ações: None (nada marcado), o nome (1) ou a quantidade (vários)."""
    if sel.empty:
        return None
    return sel.iloc[0]["nome"] if len(sel) == 1 else f"{len(sel)} itens marcados"


def _txt(v):
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)


def _nomes(regs: list[dict]) -> str:
    nomes = [str(r["nome"]) for r in regs]
    return ", ".join(nomes[:10]) + (f" e mais {len(nomes) - 10}" if len(nomes) > 10 else "")


def _limpar_selecao(tabela: str):
    # as marcações da tabela são por posição de linha: depois de excluir, as linhas mudam de lugar
    # e a marcação cairia em outros cadastros — trocar a key da tabela zera a seleção
    k = f"_cad_ver_{tabela}"
    st.session_state[k] = st.session_state.get(k, 0) + 1


@st.dialog("🗑️ Excluir")
def dialogo_excluir(tabela: str, registros: list[dict]):
    nome = NOMES[tabela]
    usados = [r for r in registros if int(r.get("n") or 0)]
    livres = [r for r in registros if not int(r.get("n") or 0)]
    st.markdown(f"Excluir **{len(registros)}** {nome}(s)?" if len(registros) > 1
                else f"Excluir {nome} **{registros[0]['nome']}**?")
    if usados:
        ativos = [r for r in usados if r.get("ativo", 1)]
        st.error(f"Não é possível excluir **{len(usados)}** com movimentações ligadas: {_nomes(usados)}. "
                 "Você pode **desativar** (some das listas, mas o histórico fica) ou usar *Mesclar duplicados*.")
        if ativos and st.button(f"🚫 Desativar {len(ativos)} com movimentações", width="stretch"):
            for r in ativos:
                _desativar(tabela, r)
            _limpar_selecao(tabela)
            ui.ok_e_recarregar(f"{_nomes(ativos)} desativado(s).")
    c1, c2 = st.columns(2)
    if livres:
        st.warning(f"Serão excluídos: {_nomes(livres)}. Esta ação não pode ser desfeita.")
        if c1.button(f"Sim, excluir {len(livres)}" if len(registros) > 1 else "Sim, excluir",
                     type="primary", width="stretch"):
            feitos, erros = [], []
            for r in livres:
                try:
                    db.excluir_cadastro(tabela, int(r["id"]))
                    feitos.append(r)
                except ValueError as e:
                    erros.append(f"{r['nome']}: {e}")
            if feitos:
                _limpar_selecao(tabela)
            if erros:
                st.error("Não excluídos — " + "; ".join(erros))
                if feitos:  # o diálogo fica aberto mostrando o erro; a lista se atualiza ao fechar
                    st.cache_data.clear()
                    st.session_state["_msg_ok"] = f"{_nomes(feitos)} excluído(s)."
            else:
                ui.ok_e_recarregar(f"{_nomes(feitos)} excluído(s).")
    if c2.button("Cancelar", width="stretch"):
        st.rerun()


def _desativar(tabela, r):
    if tabela == "produtos":
        dados = {k: (None if isinstance(v, float) and pd.isna(v) else v) for k, v in r.items()}
        db.salvar_produto({**dados, "ativo": False}, int(r["id"]))
    else:
        db.salvar_simples(tabela, r["nome"], int(r["id"]), False, r.get("descricao"))


# ---------------------------------------------------------------- produtos
def _sel(label, opcoes, atual, **kw):
    return st.selectbox(label, opcoes, index=opcoes.index(atual) if atual in opcoes else None, **kw)


@st.dialog("🧪 Produto", width="large")
def dialogo_produto(p: dict | None):
    p = {k: (None if isinstance(v, float) and pd.isna(v) else v) for k, v in (p or {}).items()}
    with st.form("form_produto"):
        nome = st.text_input("Nome comercial *", _txt(p.get("nome")))
        ab = st.tabs(["Identificação", "Agronômico / segurança", "Estoque e embalagem"])
        with ab[0]:
            c1, c2 = st.columns(2)
            classe = _sel("Categoria", CLASSES, p.get("classe"), placeholder="Herbicida, Inseticida...")
            principio = c1.text_input("Princípio ativo", _txt(p.get("principio_ativo")))
            conc = c2.text_input("Concentração", _txt(p.get("concentracao")), placeholder="ex.: 480 g/L")
            obs = st.text_area("Observação", _txt(p.get("observacao")), height=70)
        with ab[1]:
            tox = _sel("Classe toxicológica", CLASSES_TOXICOLOGICAS, p.get("classe_toxicologica"),
                       placeholder="Classificação ANVISA")
            c1, c2 = st.columns(2)
            grupo = c1.text_input("Grupo químico", _txt(p.get("grupo_quimico")), placeholder="ex.: Neonicotinoide")
            modo = c2.text_input("Modo de ação (grupo HRAC/IRAC/FRAC)", _txt(p.get("modo_acao")),
                                 placeholder="ex.: IRAC 4A",
                                 help="Use para rotacionar modos de ação e evitar resistência de pragas.")
            c1, c2, c3, c4 = st.columns(4)
            dose = c1.number_input("Dose recomendada", min_value=0.0, value=float(p.get("dose_ha") or 0),
                                   format="%.3f", help="Por hectare")
            dose_un = c2.selectbox("Unidade da dose", DOSE_UNIDADES,
                                   index=DOSE_UNIDADES.index(p["dose_unidade"]) if p.get("dose_unidade") in DOSE_UNIDADES else 0)
            carencia = c3.number_input("Carência (dias)", min_value=0, step=1, value=int(p.get("carencia_dias") or 0),
                                       help="Intervalo de segurança entre a aplicação e a colheita.")
            reentrada = c4.number_input("Reentrada (horas)", min_value=0, step=1,
                                        value=int(p.get("reentrada_horas") or 0),
                                        help="Tempo após a aplicação em que ninguém pode entrar na área sem EPI.")
        with ab[2]:
            c1, c2 = st.columns(2)
            un = p.get("unidade") or "L"
            unidade = c1.selectbox("Unidade de estoque", UNIDADES, index=UNIDADES.index(un) if un in UNIDADES else 0)
            minimo = c2.number_input("Estoque mínimo", min_value=0.0, value=float(p.get("estoque_minimo") or 0),
                                     help=f"Deixe 0 para usar o automático ({db.config('minimo_percentual')}% "
                                          "do total que chegou)")
            c1, c2 = st.columns(2)
            emb = _sel("Embalagem", EMBALAGENS, p.get("embalagem"), placeholder="Bombona, Bag, Galão...")
            conteudo = c2.number_input("Conteúdo de cada embalagem (na unidade de estoque)", min_value=0.0,
                                       value=float(p.get("conteudo_embalagem") or 0),
                                       help="ex.: bombona de 20 L → 20. Permite lançar entradas em embalagens.")
            ativo = st.checkbox("Ativo", value=bool(p.get("ativo", True)))
        if st.form_submit_button("💾 Salvar", type="primary", width="stretch"):
            try:
                db.salvar_produto(dict(
                    nome=nome, principio_ativo=principio.strip().upper() or None, classe=classe,
                    concentracao=conc.strip() or None, unidade=unidade, estoque_minimo=minimo,
                    observacao=obs.strip() or None, ativo=ativo, classe_toxicologica=tox,
                    grupo_quimico=grupo.strip() or None, modo_acao=modo.strip().upper() or None,
                    dose_ha=dose or None, dose_unidade=dose_un if dose else None,
                    carencia_dias=carencia or None, reentrada_horas=reentrada or None,
                    embalagem=emb, conteudo_embalagem=conteudo or None,
                ), int(p["id"]) if p.get("id") else None)
                ui.ok_e_recarregar(f"Produto {nome.strip().upper()} salvo.")
            except ValueError as e:
                st.error(str(e))


def produtos():
    df = db.produtos()
    c1, c2, c3 = st.columns([3, 2, 1.5])
    busca = c1.text_input("Buscar produto, princípio ativo ou modo de ação", key="cad_busca")
    classe = c2.selectbox("Classe", ["Todas", "Sem classe"] + CLASSES, key="cad_classe")
    inativos = c3.toggle("Mostrar inativos", key="cad_inat")
    if busca:
        b = busca.upper()
        df = df[df["nome"].str.contains(b, regex=False)
                | df["principio_ativo"].fillna("").str.upper().str.contains(b, regex=False)
                | df["modo_acao"].fillna("").str.upper().str.contains(b, regex=False)
                | df["grupo_quimico"].fillna("").str.upper().str.contains(b, regex=False)]
    if classe == "Sem classe":
        df = df[df["classe"].isna() | (df["classe"] == "")]
    elif classe != "Todas":
        df = df[df["classe"] == classe]
    if not inativos:
        df = df[df["ativo"] == 1]
    df = df.reset_index(drop=True)
    df["n"] = df["id"].map(_usos("produtos")).fillna(0).astype(int)
    df["Ativo"] = df["ativo"].map({1: "✅", 0: "🚫"})
    df["Dose"] = [f"{d:g} {u or ''}".strip() if pd.notna(d) and d else "" for d, u in zip(df["dose_ha"], df["dose_unidade"])]

    sel = ui.tabela_selecionavel(
        df, f"tab_prod_{busca}_{classe}_{inativos}_{st.session_state.get('_cad_ver_produtos', 0)}",
        ["nome", "principio_ativo", "classe", "classe_toxicologica", "modo_acao", "Dose", "carencia_dias",
         "reentrada_horas", "unidade", "embalagem", "estoque_minimo", "Ativo", "n"],
        {"nome": st.column_config.TextColumn("Produto", width="medium", alignment="left"),
         "principio_ativo": "Princípio ativo", "classe": "Categoria", "concentracao": "Concentração",
         "classe_toxicologica": "Classe toxicológica", "modo_acao": "Modo de ação",
         "carencia_dias": st.column_config.NumberColumn("Carência (d)", format="%d"),
         "reentrada_horas": st.column_config.NumberColumn("Reentrada (h)", format="%d"), "embalagem": "Embalagem",
         "unidade": "Un.", "estoque_minimo": st.column_config.NumberColumn("Mínimo (cadastro)"),
         **COLUNAS_STATUS},
        multiplo=True,
    )
    st.caption(f"{len(df)} produto(s). Mínimo 0 = automático ({db.config('minimo_percentual')}% do que chegou).")
    novo, editar, excluir = ui.barra_acoes("prod", _rotulo_sel(sel), "Novo produto", pode_editar=len(sel) == 1)
    if novo:
        dialogo_produto(None)
    elif editar and len(sel) == 1:
        dialogo_produto(sel.iloc[0].to_dict())
    elif excluir and len(sel):
        dialogo_excluir("produtos", sel.to_dict("records"))


# ---------------------------------------------------------------- locais / fazendas / funcionários
@st.dialog("✏️ Cadastro")
def dialogo_simples(tabela: str, r: dict | None):
    r = r or {}
    st.markdown(f"**{'Editar' if r.get('id') else 'Novo(a)'} {NOMES[tabela]}**")
    with st.form(f"form_{tabela}"):
        nome = st.text_input("Nome *", _txt(r.get("nome")))
        descricao = st.text_input("Descrição", _txt(r.get("descricao"))) if tabela == "locais" else None
        ativo = st.checkbox("Ativo", value=bool(r.get("ativo", True)))
        if st.form_submit_button("💾 Salvar", type="primary", width="stretch"):
            try:
                db.salvar_simples(tabela, nome, int(r["id"]) if r.get("id") else None, ativo,
                                  (descricao or "").strip() or None)
                ui.ok_e_recarregar(f"{nome.strip().upper()} salvo.")
            except ValueError as e:
                st.error(str(e))


def simples(tabela: str, ajuda: str):
    st.caption(ajuda)
    df = {"locais": db.locais, "fazendas": db.fazendas, "funcionarios": db.funcionarios}[tabela](False)
    df = df.reset_index(drop=True)
    df["n"] = df["id"].map(_usos(tabela)).fillna(0).astype(int)
    df["Ativo"] = df["ativo"].map({1: "✅", 0: "🚫"})
    colunas = ["nome"] + (["descricao"] if tabela == "locais" else []) + ["Ativo", "n"]
    sel = ui.tabela_selecionavel(df, f"tab_{tabela}_{st.session_state.get(f'_cad_ver_{tabela}', 0)}", colunas,
                                 {"nome": st.column_config.TextColumn("Nome", width="large", alignment="left"),
                                  "descricao": "Descrição", **COLUNAS_STATUS}, altura=400, multiplo=True)
    novo, editar, excluir = ui.barra_acoes(tabela, _rotulo_sel(sel), f"Novo(a) {NOMES[tabela]}",
                                           pode_editar=len(sel) == 1)
    if novo:
        dialogo_simples(tabela, None)
    elif editar and len(sel) == 1:
        dialogo_simples(tabela, sel.iloc[0].to_dict())
    elif excluir and len(sel):
        dialogo_excluir(tabela, sel.to_dict("records"))


# ---------------------------------------------------------------- usuários
@st.dialog("👤 Usuário")
def dialogo_usuario(u: dict | None):
    u = u or {}
    novo = not u.get("id")
    with st.form("form_usuario"):
        login = st.text_input("Usuário (para entrar) *", _txt(u.get("usuario")), disabled=not novo)
        nome = st.text_input("Nome *", _txt(u.get("nome")))
        perfis = list(auth.PERFIS)
        perfil = st.selectbox("Perfil", perfis, format_func=auth.PERFIS.get,
                              index=perfis.index(u.get("perfil", "operador")),
                              help="Administrador: tudo, inclusive usuários e importação. Operador: lançamentos, "
                                   "consultas e cadastros.")
        ativo = st.checkbox("Ativo", value=bool(u.get("ativo", True)))
        st.markdown("**Senha**" + ("" if novo else " — preencha só para redefinir"))
        senha = st.text_input("Senha", type="password")
        conf = st.text_input("Confirme a senha", type="password")
        if st.form_submit_button("💾 Salvar", type="primary", width="stretch"):
            try:
                if novo:
                    auth.validar_senha(senha, conf)
                    auth.criar(login, nome, senha, perfil)
                else:
                    if senha or conf:
                        auth.validar_senha(senha, conf)  # antes de gravar: senha errada não salva nada pela metade
                    auth.atualizar(int(u["id"]), nome, perfil, ativo)
                    if senha:
                        auth.trocar_senha(int(u["id"]), senha)
                ui.ok_e_recarregar("Usuário salvo.")
            except ValueError as e:
                st.error(str(e))
    auth.aviso_capslock()


@st.dialog("🗑️ Excluir usuário")
def dialogo_excluir_usuario(u: dict):
    st.markdown(f"Excluir o usuário **{u['nome']}** ({u['usuario']})?")
    st.caption("Os lançamentos feitos por ele continuam no histórico.")
    c1, c2 = st.columns(2)
    if c1.button("Sim, excluir", type="primary", width="stretch"):
        try:
            auth.excluir(int(u["id"]))
            ui.ok_e_recarregar("Usuário excluído.")
        except ValueError as e:
            st.error(str(e))
    if c2.button("Cancelar", width="stretch"):
        st.rerun()


def usuarios():
    st.caption("Quem pode entrar no sistema. Só administradores veem esta aba.")
    df = auth.listar().reset_index(drop=True)
    df["Perfil"] = df["perfil"].map(auth.PERFIS)
    df["Ativo"] = df["ativo"].map({1: "✅", 0: "🚫"})
    agora = pd.Timestamp.now()
    df["Bloqueado"] = [("🔒 até " + pd.Timestamp(b).strftime("%H:%M")) if b and pd.Timestamp(b) > agora else ""
                       for b in df["bloqueado_ate"]]
    sel = ui.tabela_selecionavel(df, "tab_usuarios",
                                 ["usuario", "nome", "Perfil", "Ativo", "Bloqueado", "ultimo_acesso"],
                                 {"usuario": "Usuário", "nome": "Nome", "ultimo_acesso": "Último acesso"}, altura=300)
    novo, editar, excluir = ui.barra_acoes("usr", None if sel is None else sel["nome"], "Novo usuário")
    if sel is not None and sel["Bloqueado"] and st.button("🔓 Desbloquear usuário"):
        auth.desbloquear(int(sel["id"]))
        ui.ok_e_recarregar("Usuário desbloqueado.")
    if novo:
        dialogo_usuario(None)
    elif editar and sel is not None:
        dialogo_usuario(sel.to_dict())
    elif excluir and sel is not None:
        dialogo_excluir_usuario(sel.to_dict())


# fragmento: marcar caixinhas, procurar e escolher o que fica rodam só este bloco, sem recarregar o
# sistema inteiro (menu do RH, outras abas). Mesclar/limpar chamam st.rerun() e recarregam tudo.
@st.fragment
def mesclar():
    st.caption("Junte nomes diferentes que são a mesma coisa (ex.: 'TE-AX' e 'TE AX', 'R.CUNHA' e 'RONALDO CUNHA'). "
               "Todas as movimentações passam para o cadastro que fica, e o nome antigo vira apelido "
               "(numa próxima importação ele é reconhecido).")
    tabela = st.radio("O que mesclar", ["produtos", "fazendas", "funcionarios"], horizontal=True,
                      format_func={"produtos": "Produtos", "fazendas": "Fazendas", "funcionarios": "Funcionários"}.get)
    df = {"produtos": db.produtos, "fazendas": lambda: db.fazendas(False),
          "funcionarios": lambda: db.funcionarios(False)}[tabela]()
    col = {"produtos": "produto_id", "fazendas": "fazenda_id", "funcionarios": "funcionario_id"}[tabela]
    usos = db.consulta(f"SELECT {col} AS id, COUNT(*) AS n FROM movimentos WHERE {col} IS NOT NULL GROUP BY 1")
    df = df.merge(usos, on="id", how="left").fillna({"n": 0})
    # o id no rótulo evita que dois cadastros com o mesmo nome virem a mesma opção
    rotulo = {int(r["id"]): f"{r['nome']}  ({int(r['n'])} lanç.) · #{int(r['id'])}" for _, r in df.iterrows()}

    def fmt(i):
        # nunca devolver None: o Streamlit quebra (TypeError) se um valor guardado não está mais na lista
        return rotulo.get(i, f"#{i}")

    # marcados para mesclar (guardados por tabela); descarta os que não existem mais (ex.: já mesclados)
    k_sel, k_manter, k_ver = f"m_sel_{tabela}", f"m_manter_{tabela}", f"m_ver_{tabela}"
    sel = [i for i in st.session_state.get(k_sel, []) if i in rotulo]
    st.session_state.setdefault(k_ver, 0)

    def marcar(ids, manter=None):
        st.session_state[k_sel] = list(ids)
        st.session_state.pop(k_manter, None)
        if manter is not None:
            st.session_state[k_manter] = manter
        st.session_state[k_ver] += 1  # recria a lista com as novas marcações
        st.rerun()

    sug = st.expander("💡 Sugestões de possíveis duplicados", expanded=not sel, key=f"m_exp_{tabela}",
                      on_change="rerun")
    with sug:
        ids = df["id"].astype(int)
        sugestoes = (_orientar(_pares_cache(tuple(zip(ids, df["nome"]))), dict(zip(ids, df["n"])))
                     if sug.open else None)  # só compara os nomes com a caixa aberta
        if sugestoes == []:
            st.caption("Nenhuma sugestão encontrada.")
        elif sugestoes:
            st.caption("Pares com nomes parecidos — confira antes de mesclar. Clique em um para marcar os dois na lista.")
            for i, (a, b, nota) in enumerate(sugestoes[:40]):
                if st.button(f"{rotulo[a]}  ⟷  {rotulo[b]}", key=f"sug_{tabela}_{i}"):
                    marcar([a, b], manter=a)

    busca = st.text_input("🔎 Procurar", key=f"m_busca_{tabela}", placeholder="Digite parte do nome")
    lista = pd.DataFrame({"Mesclar": df["id"].astype(int).isin(sel), "Nome": df["nome"],
                          "Lançamentos": df["n"].astype(int), "Nº": df["id"].astype(int)})
    if busca and busca.strip():
        alvo = chave(busca)
        lista = lista[lista["Nome"].map(lambda n: alvo in chave(n))]
    # ordem fixa: a lista não pode mudar de lugar enquanto se marca (as marcações são guardadas por linha)
    lista = lista.sort_values(["Nome", "Nº"]).reset_index(drop=True)
    st.caption("Marque na coluna **Mesclar** os cadastros que são a mesma coisa. Dá para procurar um nome, "
               "marcar, procurar outro e marcar também.")
    editada = st.data_editor(
        lista, hide_index=True, width="stretch", height=380,
        key=f"m_lista_{tabela}_{st.session_state[k_ver]}_{chave(busca or '')}",
        disabled=["Nome", "Lançamentos", "Nº"],
        column_config={"Mesclar": st.column_config.CheckboxColumn("Mesclar", width="small"),
                       "Lançamentos": st.column_config.NumberColumn(width="small"),
                       "Nº": st.column_config.NumberColumn(width="small", format="%d")},
    )
    visiveis = set(lista["Nº"])
    sel = [i for i in sel if i not in visiveis] + [int(i) for i in editada.loc[editada["Mesclar"], "Nº"]]
    st.session_state[k_sel] = sel

    if len(sel) < 2:
        st.info("Marque pelo menos **2** cadastros para mesclar.")
        return

    # sugere manter o que tem mais lançamentos
    if st.session_state.get(k_manter) not in sel:
        st.session_state[k_manter] = max(sel, key=lambda i: (df.loc[df["id"] == i, "n"].iloc[0], -i))
    manter = st.radio("Qual nome fica? (os outros são juntados nele e removidos)", sel, format_func=fmt,
                      key=k_manter)
    remover = [i for i in sel if i != manter]
    st.warning(f"**{len(remover)}** cadastro(s) serão juntados em **{fmt(manter)}**: "
               + ", ".join(fmt(i) for i in remover)
               + ". Não dá para desfazer (faça um backup antes se tiver dúvida).")
    c1, c2 = st.columns([1, 1])
    if c1.button(f"🔗 Mesclar {len(sel)} cadastros", type="primary", width="stretch"):
        try:
            db.mesclar(tabela, manter, remover)
        except ValueError as e:
            st.error(str(e))
            return
        st.session_state[k_sel] = []
        st.session_state.pop(k_manter, None)
        st.session_state[k_ver] += 1
        ui.ok_e_recarregar("Cadastros mesclados.")
    if c2.button("Limpar marcações", width="stretch"):
        marcar([])


# cache_resource (e não cache_data): ok_e_recarregar limpa o cache_data a cada salvar/excluir, e esta
# comparação de todos os nomes entre si é a parte pesada da aba. A chave são só (id, nome) — mudar a
# contagem de lançamentos não refaz a comparação.
@st.cache_resource(show_spinner="Procurando nomes parecidos...", max_entries=16)
def _pares_cache(itens: tuple) -> list:
    return _pares_parecidos(itens)


def _pares_parecidos(itens) -> list[tuple[int, int, float]]:
    chaves = [(ia, chave(nome)) for ia, nome in itens]
    chaves = [(ia, k) for ia, k in chaves if len(k) >= 3]
    pares = []
    for j, (ib, kb) in enumerate(chaves):
        sm = difflib.SequenceMatcher(None, b=kb)  # b fixo: o difflib guarda a análise dele entre comparações
        for i, (ia, ka) in enumerate(chaves[:j]):
            sm.set_seq1(ka)
            contem = min(len(ka), len(kb)) >= 4 and (ka.startswith(kb) or kb.startswith(ka))
            # real_quick_ratio/quick_ratio são limites superiores baratos do ratio: descartam a maioria sem calcular
            if contem or (sm.real_quick_ratio() >= 0.85 and sm.quick_ratio() >= 0.85):
                nota = sm.ratio()
                if nota >= 0.85 or contem:
                    pares.append((i, j, ia, ib, nota))
    return [(ia, ib, nota) for _, _, ia, ib, nota in sorted(pares, key=lambda p: (-p[4], p[0], p[1]))]


def _orientar(pares, n: dict) -> list[tuple[int, int, float]]:
    # sugere manter o que tem mais lançamentos
    return [(a, b, nota) if n[a] >= n[b] else (b, a, nota) for a, b, nota in pares]


def sugerir_duplicados(df: pd.DataFrame) -> list[tuple[int, int, float]]:
    ids = df["id"].astype(int)
    return _orientar(_pares_parecidos(zip(ids, df["nome"])), dict(zip(ids, df["n"])))
