"""Tela de Configurações e aplicação da aparência (tema claro/escuro, cor, botões)."""
import os

import streamlit as st
from streamlit import config as st_config

from . import database as db
from .telas_comum import avisar, mostrar_aviso
from .utils import agora_brasilia, gerar_excel_completo

VERSAO = "2026.10.7"

# (nome antigo, nome novo) do almoxarifado renomeado; o seletor do topo troca a escolha antes de se desenhar.
CHAVE_ALMOX_RENOMEADO = "_almox_renomeado"

TEMAS = {
    "auto": "🌗 Automático (segue o aparelho)",
    "claro": "☀️ Claro",
    "escuro": "🌙 Escuro",
}

# Cor de destaque (botões principais, seleção, links). O par é (tema claro, tema escuro):
# no escuro usamos um tom mais vivo para manter o contraste.
CORES_DESTAQUE = {
    "Verde Kitagawa": ("#15803d", "#22c55e"),
    "Azul": ("#1e5099", "#60a5fa"),
    "Laranja": ("#c2410c", "#fb923c"),
    "Vermelho": ("#b91c1c", "#f87171"),
    "Roxo": ("#6d28d9", "#a78bfa"),
    "Cinza grafite": ("#374151", "#9ca3af"),
}

_OPCOES_TEMA = ("theme.base", "theme.primaryColor")


def opcoes_tema(cfg):
    """Valores de theme.* para a configuração. Automático = nenhum valor (o navegador decide)."""
    tema = cfg.get("tema", "auto")
    if tema not in ("claro", "escuro"):
        return {"theme.base": None, "theme.primaryColor": None}
    claro, escuro = CORES_DESTAQUE.get(cfg.get("cor_destaque"), CORES_DESTAQUE["Verde Kitagawa"])
    if tema == "escuro":
        return {"theme.base": "dark", "theme.primaryColor": escuro}
    return {"theme.base": "light", "theme.primaryColor": claro}


def aplicar_aparencia(cfg=None):
    """Aplica o tema salvo. O tema vai para o navegador no início de cada execução,
    então, se ele mudou, roda a página mais uma vez para o novo tema aparecer."""
    cfg = cfg or db.obter_configuracoes()
    desejado = opcoes_tema(cfg)
    mudou = False
    for chave, valor in desejado.items():
        if st_config.get_option(chave) != valor:
            st_config.set_option(chave, valor)
            mudou = True
    if cfg.get("botoes_grandes"):
        st.markdown(
            """
            <style>
            .stButton > button, .stFormSubmitButton > button, .stDownloadButton > button, .stLinkButton > a {
                min-height: 3.6rem !important; font-size: 1.12rem !important;
            }
            div[data-baseweb="select"] > div, .stTextInput input, .stNumberInput input { min-height: 3rem; font-size: 1.05rem; }
            </style>
            """,
            unsafe_allow_html=True,
        )
    if mudou and not st.session_state.get("_tema_reaplicado"):
        st.session_state["_tema_reaplicado"] = True
        st.rerun()
    st.session_state["_tema_reaplicado"] = False


def _trocar_modo_escuro():
    """Callback do botão rápido da barra lateral."""
    ligado = st.session_state.get(st.session_state["_chave_toggle_tema"], False)
    db.salvar_configuracoes({"tema": "escuro" if ligado else "claro"})


def botao_tema_rapido(cfg):
    """Chave 'Modo escuro' na barra lateral, para trocar o tema com um toque."""
    chave = f"toggle_tema_{cfg['tema']}"
    st.session_state["_chave_toggle_tema"] = chave
    st.toggle("🌙 Escuro", value=cfg["tema"] == "escuro", key=chave, on_change=_trocar_modo_escuro)


# ---------------------------------------------------------------------------
# Tela
# ---------------------------------------------------------------------------

def pagina_configuracoes():
    mostrar_aviso()
    st.title("⚙️ Configurações")
    st.caption("As configurações valem para todos que usam o sistema e ficam salvas no banco de dados.")
    cfg = db.obter_configuracoes()

    # Aparência e Segurança (login) ficam de fora: dentro do sistema RH valem o tema e o login do RH.
    aba_empresa, aba_estoque, aba_backup, aba_sobre = st.tabs(
        ["🏢 Empresa", "📦 Regras do estoque", "💾 Backup", "ℹ️ Sobre"]
    )
    with aba_empresa:
        _aba_empresa(cfg)
    with aba_estoque:
        _aba_estoque(cfg)
    with aba_backup:
        _aba_backup()
    with aba_sobre:
        _aba_sobre(cfg)


def _amostra_cor(nome, tema):
    claro, escuro = CORES_DESTAQUE[nome]
    cor = escuro if tema == "escuro" else claro
    return f"<span style='display:inline-block;width:1.1em;height:1.1em;border-radius:4px;background:{cor};vertical-align:middle'></span> {nome}"


def _aba_aparencia(cfg):
    with st.form("form_aparencia"):
        tema = st.radio(
            "Tema", list(TEMAS), index=list(TEMAS).index(cfg["tema"]) if cfg["tema"] in TEMAS else 0,
            format_func=TEMAS.get, horizontal=True,
        )
        cores = list(CORES_DESTAQUE)
        cor = st.selectbox(
            "Cor de destaque (botões principais e seleção)", cores,
            index=cores.index(cfg["cor_destaque"]) if cfg["cor_destaque"] in cores else 0,
        )
        grandes = st.toggle(
            "👆 Botões e campos grandes (bom para tablet, celular ou uso com luva)", value=bool(cfg["botoes_grandes"])
        )
        salvar = st.form_submit_button("💾 Salvar aparência", type="primary", use_container_width=True)

    st.markdown(
        "**Cores disponíveis:** " + " &nbsp; ".join(_amostra_cor(n, cfg["tema"]) for n in CORES_DESTAQUE),
        unsafe_allow_html=True,
    )
    st.caption(
        "💡 No modo **Automático** o sistema acompanha o tema claro/escuro do celular ou computador e usa a cor padrão. "
        "Se a tela não mudar na hora ao voltar para o Automático, aperte **F5** para recarregar. "
        "Também dá para trocar rápido pela chave **🌙 Modo escuro** na barra lateral."
    )

    if salvar:
        db.salvar_configuracoes({"tema": tema, "cor_destaque": cor, "botoes_grandes": grandes})
        avisar("success", f"Aparência salva: {TEMAS[tema]} · {cor}.")
        st.rerun()


def _aba_empresa(cfg):
    with st.form("form_empresa"):
        nome = st.text_input(
            "Nome da empresa / oficina", value=cfg["nome_empresa"],
            help="Aparece na tela inicial e no texto dos pedidos enviados aos fornecedores.",
        )
        salvar = st.form_submit_button("💾 Salvar", type="primary", use_container_width=True)
    st.caption(f"Prévia do pedido: *“Olá, Fornecedor! Aqui é da {cfg['nome_empresa']}…”*")
    if salvar:
        if not nome.strip():
            st.error("Informe o nome da empresa.")
            return
        db.salvar_configuracoes({"nome_empresa": nome})
        avisar("success", "Dados da empresa salvos.")
        st.rerun()


def _aba_estoque(cfg):
    with st.form("form_regras_estoque"):
        st.markdown("**🛒 Lista de compras (reposição)**")
        c1, c2, c3 = st.columns(3)
        dias = c1.number_input(
            "Analisar consumo dos últimos (dias)", min_value=7, max_value=730, value=int(cfg["dias_consumo"]), step=1,
            help="Base para calcular quantos dias o estoque dura.",
        )
        margem = c2.number_input(
            "Margem de segurança (dias)", min_value=0, max_value=90, value=int(cfg["margem_seguranca_dias"]), step=1,
            help="Avisa quando a peça acaba antes do prazo de entrega + esta margem.",
        )
        prazo = c3.number_input(
            "Prazo de entrega padrão (dias)", min_value=0, max_value=120, value=int(cfg["prazo_padrao_dias"]), step=1,
            help="Usado para peças sem fornecedor cadastrado.",
        )
        st.markdown("**📦 Cadastro e lançamentos**")
        c1, c2 = st.columns(2)
        minimo = c1.number_input("Estoque mínimo sugerido para peça nova", min_value=0, value=int(cfg["minimo_padrao"]), step=1)
        alerta = c2.number_input(
            "Avisar se o custo da entrada variar mais que (%)", min_value=0, max_value=500,
            value=int(cfg["alerta_custo_percentual"]), step=5, help="0 desliga o aviso.",
        )
        exigir = st.toggle("Exigir 'quem retirou' em toda saída de peça", value=bool(cfg["exigir_responsavel_saida"]))
        salvar = st.form_submit_button("💾 Salvar regras", type="primary", use_container_width=True)

    if salvar:
        db.salvar_configuracoes({
            "dias_consumo": int(dias), "margem_seguranca_dias": int(margem), "prazo_padrao_dias": int(prazo),
            "minimo_padrao": int(minimo), "alerta_custo_percentual": int(alerta), "exigir_responsavel_saida": exigir,
        })
        avisar("success", "Regras do estoque salvas.")
        st.rerun()

    _secao_almoxarifados()

    with st.popover("↺ Voltar tudo ao padrão"):
        st.write("Restaura **todas** as configurações (aparência, empresa e regras) para os valores de fábrica.")
        if st.button("Sim, restaurar padrão", type="primary", key="cfg_restaurar"):
            db.restaurar_configuracoes_padrao()
            avisar("success", "Configurações restauradas para o padrão.")
            st.rerun()


def _secao_almoxarifados():
    st.divider()
    st.markdown("**📍 Almoxarifados (cidades / locais de estoque)**")
    st.caption(
        "Com almoxarifados cadastrados, cada peça tem saldo e mínimo em cada local. No topo da tela escolha um "
        "deles para ver e lançar só nele, ou **Todos** para ver tudo somado. O primeiro cadastrado recebe o "
        "estoque que já existe."
    )
    locais = db.obter_almoxarifados()
    for indice, nome in enumerate(locais):
        with st.container(border=True):
            a, b, c = st.columns([3, 2, 1], vertical_alignment="bottom")
            novo = a.text_input("Nome", value=nome, key=f"almox_nome_{indice}")
            if b.button("💾 Renomear", key=f"almox_ren_{indice}", use_container_width=True, disabled=novo.strip() == nome):
                try:
                    novo = db.renomear_almoxarifado(nome, novo)
                except ValueError as erro:
                    st.error(str(erro))
                else:
                    # O seletor do topo já foi desenhado nesta execução: a troca é aplicada antes do próximo desenho.
                    st.session_state[CHAVE_ALMOX_RENOMEADO] = (nome, novo)
                    avisar("success", f"Almoxarifado renomeado para {novo}.")
                    st.rerun()
            if c.button("🗑️", key=f"almox_del_{indice}", use_container_width=True, help="Excluir (só sem saldo)"):
                try:
                    db.excluir_almoxarifado(nome)
                except ValueError as erro:
                    st.error(str(erro))
                else:
                    avisar("success", f"Almoxarifado {nome} excluído.")
                    st.rerun()
    with st.form("form_novo_almox", clear_on_submit=True):
        novo = st.text_input("Novo almoxarifado", placeholder="Ex.: São Francisco, Barretos")
        if st.form_submit_button("➕ Adicionar almoxarifado") and novo.strip():
            try:
                db.criar_almoxarifado(novo)
            except ValueError as erro:
                st.error(str(erro))
            else:
                avisar("success", f"Almoxarifado {novo.strip()} criado.")
                st.rerun()


def _aba_seguranca(cfg):
    with st.form("form_seguranca"):
        c1, c2 = st.columns(2)
        lembrar = c1.number_input(
            "“Manter conectado” vale por (dias)", min_value=0, max_value=365, value=int(cfg["lembrar_dias"]), step=1,
            help="Ao atualizar a página a pessoa continua logada. 0 desliga a opção.",
        )
        sessao = c2.number_input(
            "Sair sozinho após ficar parado (minutos)", min_value=0, max_value=10080, value=int(cfg["sessao_minutos"]), step=30,
            help="0 = nunca sai sozinho.",
        )
        tentativas = c1.number_input(
            "Bloquear após quantas senhas erradas seguidas", min_value=0, max_value=50, value=int(cfg["tentativas_bloqueio"]), step=1,
            help="0 = nunca bloqueia.",
        )
        minutos = c2.number_input(
            "Tempo de bloqueio (minutos)", min_value=1, max_value=1440, value=int(cfg["minutos_bloqueio"]), step=1,
        )
        salvar = st.form_submit_button("💾 Salvar segurança", type="primary", use_container_width=True)
    st.caption(
        "🔐 As senhas são guardadas com hash (ninguém consegue lê-las). O “manter conectado” guarda no navegador "
        "um código aleatório que vale só para aquele aparelho; trocar a senha ou desativar o usuário desconecta todos os aparelhos."
    )
    if salvar:
        db.salvar_configuracoes({
            "lembrar_dias": int(lembrar), "sessao_minutos": int(sessao),
            "tentativas_bloqueio": int(tentativas), "minutos_bloqueio": int(minutos),
        })
        avisar("success", "Configurações de segurança salvas.")
        st.rerun()


def _aba_backup():
    st.markdown("Guarde uma cópia dos dados de vez em quando (por exemplo, toda sexta-feira).")
    carimbo = agora_brasilia().strftime("%Y%m%d_%H%M")
    if st.button("📦 Preparar planilha de backup (Excel)", use_container_width=True):
        st.session_state["_backup_excel"] = gerar_excel_completo(db.get_cached_connection())
    if st.session_state.get("_backup_excel"):
        st.download_button(
            "⬇️ Baixar backup em Excel", data=st.session_state["_backup_excel"], file_name=f"backup_kitagawa_{carimbo}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary", use_container_width=True,
        )

    modo, destino = db.configuracao_banco()
    if modo == "local":
        st.divider()
        st.markdown("**Cópia completa do banco local** (arquivo `.db`, pode ser copiado para outro computador).")
        if os.path.exists(destino):
            conn = db.get_db_connection()
            try:
                conn.execute("PRAGMA wal_checkpoint(FULL)")  # grava no arquivo o que ainda está no diário
            finally:
                conn.close()
            with open(destino, "rb") as arquivo:
                st.download_button("⬇️ Baixar arquivo do banco (.db)", data=arquivo.read(),
                                   file_name=f"estoque_kitagawa_{carimbo}.db", mime="application/octet-stream",
                                   use_container_width=True)
    else:
        st.info("☁️ Os dados estão no Turso (nuvem), que já mantém cópias automáticas. A planilha acima é uma cópia extra.")


def _aba_sobre(cfg):
    modo, destino = db.configuracao_banco()
    c1, c2 = st.columns(2)
    c1.metric("Versão", VERSAO)
    c2.metric("Banco de dados", "Turso (nuvem)" if modo == "turso" else "Local (SQLite)")
    if modo == "local":
        st.caption(f"Arquivo: `{os.path.abspath(destino)}`")
    st.markdown("**Registros no banco**")
    resumo = db.resumo_banco()
    colunas = st.columns(3)
    for indice, (nome, total) in enumerate(resumo.items()):
        colunas[indice % 3].metric(nome, total)
    st.caption("Novidades de cada versão: veja o arquivo CHANGELOG.md na pasta do sistema.")
