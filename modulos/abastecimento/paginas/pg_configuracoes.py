# =================================================================
# PAGES/PG_CONFIGURACOES.PY — Aparência, conta e usuários
# =================================================================
import streamlit as st
import db
from versao import VERSAO, DATA_VERSAO
from theme_web import (THEMES, get_theme, get_tema_usuario,
                        salvar_tema_usuario, DEFAULT_THEME, cabecalho, kpis)


def _aplicar_tema(nome):
    salvar_tema_usuario(nome)
    st.session_state["msg_config"] = f":material/palette: Tema {THEMES[nome]['label'].strip()} aplicado!"


def _card_tema(nome, td, ativo):
    borda = f"3px solid {td['C_ACCENT']}" if ativo else f"1px solid {td['C_BORDER']}"
    bolinhas = "".join(
        f'<div style="width:14px;height:14px;border-radius:50%;background:{td[c]};"></div>'
        for c in ("C_ACCENT", "C_SUCCESS", "C_WARNING", "C_DANGER"))
    st.markdown(f"""
    <div style="background:{td['C_BG']};border:{borda};border-radius:12px;
                padding:12px;margin-bottom:6px;">
        <div style="background:{td['C_SURFACE']};border:1px solid {td['C_BORDER']};
                    border-radius:8px;padding:8px;margin-bottom:8px;">
            <div style="height:6px;width:60%;background:{td['C_TEXT']};opacity:.8;
                        border-radius:3px;margin-bottom:6px;"></div>
            <div style="height:6px;width:40%;background:{td['C_MUTED']};
                        border-radius:3px;"></div>
        </div>
        <div style="display:flex;justify-content:center;gap:4px;margin-bottom:6px;">{bolinhas}</div>
        <div style="color:{td['C_TEXT']};font-weight:700;font-size:12px;
                    text-align:center;">{td['label']}</div>
        <div style="color:{td['C_ACCENT']};font-size:10px;margin-top:2px;
                    text-align:center;">{"✔ Em uso" if ativo else "&nbsp;"}</div>
    </div>
    """, unsafe_allow_html=True)
    st.button("Em uso" if ativo else "Aplicar", key=f"tema_{nome}",
              width="stretch", disabled=ativo,
              type="primary" if ativo else "secondary",
              on_click=_aplicar_tema, args=(nome,))


def _aba_aparencia(usuario_logado):
    st.caption(f"A preferência é salva para **{usuario_logado}** e volta no próximo login.")
    tema_atual = get_tema_usuario()
    for titulo, modo in ((":material/dark_mode: Temas escuros", "dark"), (":material/light_mode: Temas claros", "light")):
        st.markdown(f"**{titulo}**")
        temas = {k: v for k, v in THEMES.items() if v["mode"] == modo}
        cols = st.columns(4)
        for i, (nome, td) in enumerate(temas.items()):
            with cols[i % 4]:
                _card_tema(nome, td, nome == tema_atual)


def _aba_conta(usuario_logado):
    st.markdown("#### :material/key: Alterar minha senha")
    with st.form("form_minha_senha", clear_on_submit=True):
        atual = st.text_input("Senha atual", type="password")
        c1, c2 = st.columns(2)
        nova  = c1.text_input("Nova senha", type="password")
        conf  = c2.text_input("Confirmar nova senha", type="password")
        ok = st.form_submit_button(":material/save: Salvar nova senha", type="primary")
    if ok:
        if not db.verificar_login(usuario_logado, atual):
            st.error("Senha atual incorreta.")
        elif len(nova) < 6:
            st.warning("A nova senha precisa ter no mínimo 6 caracteres.")
        elif nova != conf:
            st.error("As senhas não coincidem.")
        elif db.alterar_senha(usuario_logado, nova):
            st.success("Senha alterada!", icon=":material/check_circle:")
            # A senha nova invalida o "lembrar neste dispositivo": renova o deste
            if st.session_state.get("lembrado"):
                token = db.criar_token_lembrar(usuario_logado)
                if token:
                    st.session_state.cookie_gravar = token
        else:
            st.error("Não foi possível alterar a senha.")


def _aba_usuarios(t, usuario_logado):
    df_u = db.listar_usuarios()
    if not df_u.empty:
        ativos = int(df_u["ativo"].sum())
        admins = int((df_u["perfil"] == "admin").sum())
        kpis([
            ("Usuários", str(len(df_u)), f"{ativos} ativo(s)", t["C_ACCENT"]),
            ("Administradores", str(admins), "", t["C_WARNING"]),
            ("Inativos", str(len(df_u) - ativos), "não conseguem entrar", t["C_DANGER"]),
        ])
        st.dataframe(df_u[["usuario","perfil","ativo","criado_em"]],
                     width="stretch", hide_index=True,
                     column_config={
                         "usuario":   "Usuário",
                         "perfil":    "Perfil",
                         "ativo":     st.column_config.CheckboxColumn("Ativo"),
                         "criado_em": st.column_config.DatetimeColumn(
                             "Criado em", format="DD/MM/YYYY HH:mm"),
                     })

    c_novo, c_edit = st.columns(2)

    with c_novo:
        st.markdown("#### :material/add_circle: Novo usuário")
        with st.form("form_novo_usuario", clear_on_submit=True):
            novo_user  = st.text_input("Usuário")
            nova_senha = st.text_input("Senha", type="password")
            perfil     = st.selectbox("Perfil", ["operador", "admin"])
            criar = st.form_submit_button("Criar usuário", type="primary",
                                          width="stretch")
        if criar:
            if not novo_user or not nova_senha:
                st.warning("Preencha todos os campos.")
            elif len(nova_senha) < 6:
                st.warning("Mínimo 6 caracteres.")
            elif db.criar_usuario(novo_user, nova_senha, perfil):
                st.session_state["msg_config"] = f":material/check_circle: Usuário '{novo_user}' criado!"
                st.rerun()
            else:
                st.error("Usuário já existe.")

    with c_edit:
        st.markdown("#### :material/manage_accounts: Gerenciar usuário")
        if df_u.empty:
            st.info("Nenhum usuário cadastrado.")
            return
        sel = st.selectbox("Usuário", df_u["usuario"].tolist(), key="cfg_sel_user")
        linha = df_u[df_u["usuario"] == sel].iloc[0]
        proprio = sel == usuario_logado

        n_senha = st.text_input("Nova senha", type="password", key="cfg_nova_senha")
        if st.button(":material/key: Definir nova senha", width="stretch", key="cfg_btn_senha"):
            if len(n_senha) < 6:
                st.warning("Mínimo 6 caracteres.")
            elif db.alterar_senha(sel, n_senha):
                st.success(f"Senha de '{sel}' alterada!")
            else:
                st.error("Não foi possível alterar a senha.")

        c1, c2 = st.columns(2)
        novo_perfil = "operador" if linha["perfil"] == "admin" else "admin"
        if c1.button(f":material/shield_person: Tornar {novo_perfil}", width="stretch",
                     key="cfg_btn_perfil", disabled=proprio,
                     help="Você não pode mudar o próprio perfil" if proprio else None):
            db.alterar_perfil(sel, novo_perfil)
            st.session_state["msg_config"] = f"Perfil de '{sel}' agora é {novo_perfil}."
            st.rerun()
        ativo = bool(linha["ativo"])
        if c2.button(":material/block: Desativar" if ativo else ":material/check_circle: Reativar", width="stretch",
                     key="cfg_btn_ativo", disabled=proprio,
                     help="Você não pode desativar a si mesmo" if proprio else None):
            db.definir_ativo(sel, not ativo)
            st.session_state["msg_config"] = (
                f"Usuário '{sel}' {'desativado' if ativo else 'reativado'}.")
            st.rerun()


NOMES_TABELAS = {"veiculos": "Veículos", "condutores": "Condutores", "registros": "Registros",
                 "usuarios": "Usuários", "preferencias_usuario": "Preferências",
                 "import_log": "Importações"}


def _aba_backup(t):
    import backup
    from datetime import datetime

    st.markdown("#### :material/cloud_download: Fazer backup")
    st.caption("Baixa uma cópia de todas as tabelas: registros, veículos, condutores, "
               "usuários, preferências e histórico de importações. Guarde o arquivo "
               "num lugar seguro (pendrive, Google Drive...).")

    c1, c2 = st.columns(2)
    if c1.button("Preparar backup completo (.zip)", icon=":material/inventory_2:",
                 type="primary", width="stretch", key="bk_preparar"):
        with st.spinner("Lendo o banco de dados..."):
            tabelas = {nome: db.exportar_tabela(nome) for nome in db.TABELAS_BACKUP}
        st.session_state["bk_tabelas"] = tabelas
        st.session_state["bk_hora"] = datetime.now().strftime("%Y%m%d_%H%M")

    tabelas = st.session_state.get("bk_tabelas")
    if tabelas:
        hora = st.session_state["bk_hora"]
        kpis([(NOMES_TABELAS.get(nome, nome), str(len(linhas)), "linhas", t["C_ACCENT"])
              for nome, linhas in tabelas.items()])
        d1, d2 = st.columns(2)
        d1.download_button("Baixar backup (.zip)", backup.gerar_zip(tabelas),
                           f"backup_kitagawa_{hora}.zip", "application/zip",
                           icon=":material/download:", type="primary", width="stretch")
        d2.download_button("Exportar para Excel (.xlsx)", backup.gerar_excel(tabelas),
                           f"dados_kitagawa_{hora}.xlsx",
                           icon=":material/table_view:", width="stretch")
        st.caption("O .zip serve para restaurar. O Excel é só para consulta "
                   "e não inclui as senhas.")

    st.divider()
    st.markdown("#### :material/cloud_upload: Restaurar backup")
    st.caption("Mescla o backup com o banco atual: o que existe no backup e não no banco "
               "é adicionado; o que existe nos dois é atualizado com a versão do backup. "
               "Nada é apagado.")
    arq = st.file_uploader("Arquivo de backup (.zip)", type=["zip"], key="bk_arquivo")
    if not arq:
        return
    try:
        manifesto, dados = backup.ler_zip(arq.getvalue())
    except ValueError as e:
        st.error(str(e), icon=":material/error:")
        return

    st.info(f"Backup da versão {manifesto.get('versao', '?')}, gerado em "
            f"{str(manifesto.get('gerado_em', '?')).replace('T', ' ')}.",
            icon=":material/info:")
    kpis([(NOMES_TABELAS.get(nome, nome), str(len(linhas)), "linhas", t["C_MUTED"])
          for nome, linhas in dados.items()])
    incluir_usuarios = st.checkbox(
        "Restaurar também usuários e senhas", value=False, key="bk_usuarios",
        help="Se marcado, as senhas voltam a ser as do dia do backup.")
    certeza = st.checkbox("Entendi: os dados do backup vão substituir os registros "
                          "iguais que já estão no banco.", key="bk_certeza")
    if st.button("Restaurar agora", icon=":material/restore:", type="primary",
                 disabled=not certeza, key="bk_restaurar"):
        pular = set() if incluir_usuarios else {"usuarios"}
        # Ordem: cadastros antes dos registros que dependem deles
        ordem = [n for n in db.TABELAS_BACKUP if n in dados and n not in pular]
        resultado = {}
        with st.spinner("Restaurando..."):
            for nome in ordem:
                try:
                    resultado[nome] = db.restaurar_tabela(nome, dados[nome])
                except Exception as e:
                    st.error(f"Erro ao restaurar '{nome}': {e}", icon=":material/error:")
                    return
        db.registrar_historico(
            "restaurou backup", "backup", arq.name,
            detalhe=", ".join(f"{NOMES_TABELAS.get(n, n)}: {q}" for n, q in resultado.items()))
        st.success("Backup restaurado: " + ", ".join(
            f"{NOMES_TABELAS.get(n, n)} ({q})" for n, q in resultado.items()),
            icon=":material/check_circle:")
        st.session_state.pop("bk_tabelas", None)


def render():
    t = get_theme()
    u = st.session_state.get("usuario", {})
    usuario_logado = u.get("usuario", "?")
    eh_admin = u.get("perfil") == "admin"

    cabecalho("Configurações", "Aparência, conta, usuários e backup", icon="settings")

    msg = st.session_state.pop("msg_config", None)
    if msg:
        st.success(msg)

    nomes = [":material/palette: Aparência", ":material/person: Minha conta"]
    if eh_admin:
        nomes += [":material/group: Usuários", ":material/backup: Backup"]
    abas = st.tabs(nomes)

    with abas[0]:
        _aba_aparencia(usuario_logado)
    with abas[1]:
        _aba_conta(usuario_logado)
    if eh_admin:
        with abas[2]:
            _aba_usuarios(t, usuario_logado)
        with abas[3]:
            _aba_backup(t)

    st.caption(f"Kitagawa · Gestão de Abastecimento · versão {VERSAO} ({DATA_VERSAO})")
