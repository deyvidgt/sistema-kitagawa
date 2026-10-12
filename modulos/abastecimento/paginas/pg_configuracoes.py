# =================================================================
# PG_CONFIGURACOES.PY — Backup do banco de abastecimento
# (login, senha, usuários e tema vêm do sistema RH)
# =================================================================
import streamlit as st
from .. import db
from ..versao import VERSAO, DATA_VERSAO
from ..theme_web import get_theme, cabecalho, kpis


NOMES_TABELAS = {"veiculos": "Veículos", "condutores": "Condutores", "registros": "Registros",
                 "usuarios": "Usuários", "preferencias_usuario": "Preferências",
                 "import_log": "Importações"}


def _aba_backup(t):
    from .. import backup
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
    eh_admin = st.session_state.get("usuario", {}).get("perfil") == "admin"

    cabecalho("Configurações", "Backup do banco de abastecimento", icon="settings")

    st.info("Login, senha, usuários e tema são os do sistema RH "
            "(⚙️ Configurações e Usuários & Permissões).", icon=":material/info:")
    if eh_admin:
        _aba_backup(t)
    else:
        st.caption("O backup é feito pelos administradores.")

    st.caption(f"Kitagawa · Gestão de Abastecimento · versão {VERSAO} ({DATA_VERSAO})")
