# -*- coding: utf-8 -*-
"""
configuracoes.py — Aba de Configurações do Sistema Kitagawa
============================================================
Reorganizado em 5 grupos temáticos via st.tabs():

  👤 Usuários     — usuários, senha, TTL de sessão
  🎨 Aparência    — tema, menu, janela
  ⚖️  Legais       — INSS, salário mínimo, recálculo em lote
  💾 Banco        — backup, exportar, restaurar, importar, templates
  🛠️  Manutenção   — log, limpeza, zona de perigo
"""

import logging
import os
from datetime import datetime
from io import BytesIO

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection, get_configuracao, set_configuracao
    from utils.cache import invalidar
    from utils.importar import ExcelImporter, importar_da_planilha
    from utils.download_utils import download_button as _dl_button
except ImportError:
    from db import get_connection, get_configuracao, set_configuracao
    from cache import invalidar
    from importar import ExcelImporter, importar_da_planilha
    from download_utils import download_button as _dl_button

# Re-exporta para compatibilidade com app.py
try:
    from abas.configuracoes_tema import (   # noqa: F401
        _aplicar_tema_css,
        _secao_aparencia,
        _secao_estilo_menu,
        _secao_resolucao_janela,
        _secao_ordem_menu,
    )
except ImportError:
    from configuracoes_tema import (   # noqa: F401
        _aplicar_tema_css,
        _secao_aparencia,
        _secao_estilo_menu,
        _secao_resolucao_janela,
        _secao_ordem_menu,
    )
try:
    from abas.configuracoes_dados import (  # noqa: F401
        _secao_tabelas_legais,
        _secao_recalcular_lote,
        _secao_log_erros,
    )
except ImportError:
    from configuracoes_dados import (  # noqa: F401
        _secao_tabelas_legais,
        _secao_recalcular_lote,
        _secao_log_erros,
    )

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS INTERNOS
# ═══════════════════════════════════════════════════════════════════════════════

def _card(titulo: str, icone: str = "") -> None:
    """Cabeçalho estilizado de seção dentro de um tab."""
    st.markdown(
        f"<h4 style='margin:0 0 .4rem;color:var(--accent,#1a3a5c)'>"
        f"{icone} {titulo}</h4>",
        unsafe_allow_html=True,
    )


def _divisor() -> None:
    st.markdown("<hr style='margin:.8rem 0;opacity:.15'>", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 1 — USUÁRIOS & SEGURANÇA
# ═══════════════════════════════════════════════════════════════════════════════

def _tab_usuarios() -> None:
    # ── Gerenciamento de usuários ─────────────────────────────────────────────
    _card("Gerenciamento de Usuários", "👥")
    st.caption("Adicione, edite ou remova acessos ao sistema.")
    try:
        from utils.auth import renderizar_painel_usuarios, nivel_acesso
        renderizar_painel_usuarios()
    except Exception as e:
        st.info("Painel de usuários indisponível neste ambiente.")
        logger.debug("painel usuários: %s", e)

    _divisor()

    # ── Reset de emergência (somente gestores) ────────────────────────────────
    try:
        from utils.auth import nivel_acesso as _nivel
        from utils.auth_core import (
            _listar_usuarios, alterar_senha_gestor, criar_usuario,
        )

        if _nivel() == "gestor":
            _card("Reset de Emergência", "🔑")
            st.caption(
                "Redefina a senha de qualquer usuário sem precisar saber a senha atual. "
                "Útil quando alguém esquece o acesso."
            )

            usuarios = _listar_usuarios()

            if not usuarios:
                st.info("Nenhum usuário cadastrado ainda.")
            else:
                # Monta lista: mostra status (ativo/inativo) e nível
                opcoes = {
                    f"{'✅' if u['ativo'] else '❌'} {u['usuario']} "
                    f"({'gestor' if u['nivel'] == 'gestor' else 'operador'})": u['usuario']
                    for u in usuarios
                }
                col_sel, col_senha, col_btn = st.columns([2, 2, 1])
                with col_sel:
                    escolha_label = st.selectbox(
                        "Usuário",
                        list(opcoes.keys()),
                        key="reset_usuario_sel",
                        label_visibility="collapsed",
                    )
                    usuario_alvo = opcoes[escolha_label]
                with col_senha:
                    nova_senha = st.text_input(
                        "Nova senha",
                        type="password",
                        placeholder="Mínimo 6 caracteres",
                        key="reset_nova_senha",
                        label_visibility="collapsed",
                    )
                with col_btn:
                    if st.button("🔑 Redefinir", key="btn_reset_senha",
                                 use_container_width=True, type="primary"):
                        if not nova_senha:
                            st.warning("⚠️ Digite a nova senha.")
                        else:
                            ok, msg = alterar_senha_gestor(usuario_alvo, nova_senha)
                            if ok:
                                # Reativa o usuário se estava inativo
                                try:
                                    from utils.auth_core import _conn as _auth_conn
                                    with _auth_conn() as _c:
                                        _c.execute(
                                            "UPDATE usuarios_sistema SET ativo=1 "
                                            "WHERE LOWER(usuario)=LOWER(?)",
                                            (usuario_alvo,),
                                        )
                                except Exception:
                                    pass
                                st.success(f"✅ {msg}")
                                logger.info(
                                    "reset_emergencia: senha de '%s' redefinida via UI.",
                                    usuario_alvo,
                                )
                            else:
                                st.error(f"❌ {msg}")

                # Usuários inativos — botão de reativação rápida
                inativos = [u for u in usuarios if not u["ativo"]]
                if inativos:
                    st.caption(
                        f"💡 **{len(inativos)} usuário(s) inativo(s):** "
                        + ", ".join(u["usuario"] for u in inativos)
                        + " — redefina a senha acima para reativar automaticamente."
                    )

            _divisor()

            # ── Criar novo gestor de emergência ───────────────────────────────
            with st.expander("➕ Criar novo usuário de emergência", expanded=False):
                st.caption(
                    "Cria um novo acesso caso todos os gestores estejam bloqueados."
                )
                col_u, col_p, col_n = st.columns([2, 2, 1])
                with col_u:
                    novo_user = st.text_input(
                        "Usuário", placeholder="nome_usuario",
                        key="emerg_novo_user",
                    )
                with col_p:
                    novo_pass = st.text_input(
                        "Senha", type="password", placeholder="Mínimo 6 caracteres",
                        key="emerg_novo_pass",
                    )
                with col_n:
                    novo_nivel = st.selectbox(
                        "Nível", ["gestor", "operador"],
                        key="emerg_novo_nivel",
                    )
                if st.button("➕ Criar Usuário", key="btn_emerg_criar",
                             use_container_width=True):
                    if not novo_user or not novo_pass:
                        st.warning("⚠️ Preencha usuário e senha.")
                    else:
                        ok, msg = criar_usuario(novo_user.strip(), novo_pass, novo_nivel)
                        if ok:
                            st.success(f"✅ {msg}")
                            st.rerun()
                        else:
                            st.error(f"❌ {msg}")

    except Exception as e:
        logger.debug("reset emergência: %s", e)

    _divisor()

    # ── TTL de sessão ─────────────────────────────────────────────────────────
    _card("Tempo de Sessão", "🔐")
    st.caption(
        "Após quantas horas sem interação o sistema pedirá novo login. "
        "A alteração entra em vigor ao reiniciar."
    )
    try:
        from config import Config as _C
        _default = int(_C.auth.SESSION_TTL_HORAS)
    except Exception:
        _default = 8

    _ttl = int(get_configuracao("session_ttl_horas", default=_default))
    col_v, col_b = st.columns([3, 1])
    with col_v:
        novo = st.slider(
            "Horas de inatividade até logout",
            min_value=1, max_value=72, value=_ttl, step=1,
            key="cfg_session_ttl",
            help="Padrão: 8 h. Menos horas = mais segurança.",
        )
    with col_b:
        st.write("")
        if st.button("💾 Salvar", key="btn_salvar_ttl", use_container_width=True):
            if set_configuracao("session_ttl_horas", int(novo)):
                st.success(f"✅ Sessão: {novo} h — reinicie para aplicar.")
            else:
                st.error("❌ Falha ao salvar.")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 2 — APARÊNCIA
# ═══════════════════════════════════════════════════════════════════════════════

def _tab_aparencia() -> None:
    _card("Tema Visual", "🎨")
    _secao_aparencia()

    _divisor()
    _card("Estilo do Menu Lateral", "🖌️")
    _secao_estilo_menu()

    _divisor()
    _card("Ordem do Menu Lateral", "📋")
    _secao_ordem_menu()

    _divisor()
    _card("Resolução da Janela (Launcher)", "🖥️")
    _secao_resolucao_janela()


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 3 — TABELAS LEGAIS
# ═══════════════════════════════════════════════════════════════════════════════

def _tab_legais() -> None:
    _card("Tabelas INSS e Salário Mínimo", "⚖️")
    st.caption(
        "Atualize as alíquotas e o salário mínimo sempre que o governo publicar "
        "novas tabelas. Os cálculos de holerite usarão os valores aqui salvos."
    )
    _secao_tabelas_legais()

    _divisor()
    _card("Recálculo em Lote", "🔄")
    st.caption("Recalcula horas extras de todos os registros usando as regras atuais.")
    _secao_recalcular_lote()


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 4 — BANCO DE DADOS
# ═══════════════════════════════════════════════════════════════════════════════

def _tab_banco() -> None:

    # ── Backup ───────────────────────────────────────────────────────────────
    _card("Backup de Segurança", "🛡️")
    col_desc, col_btn = st.columns([3, 1])
    with col_desc:
        st.write("Cria uma cópia do banco na pasta `backups/` com carimbo de data e hora.")
    with col_btn:
        if st.button("💾 Gerar Backup Agora", use_container_width=True, type="primary",
                     key="btn_backup_agora"):
            with st.spinner("Criando cópia..."):
                try:
                    from utils.gerenciar_backups import realizar_backup
                    if realizar_backup():
                        st.success("✅ Backup salvo com sucesso!")
                    else:
                        st.error("❌ Erro ao salvar backup.")
                except Exception as e:
                    st.error(f"Erro: {e}")

    _divisor()

    # ── Exportar / Restaurar ─────────────────────────────────────────────────
    _card("Exportar / Restaurar Banco", "📦")
    col_exp, col_res = st.columns(2)

    with col_exp:
        with st.container(border=True):
            st.markdown("**📤 Exportar**")
            st.caption("Baixe o arquivo `.db` atual para guardar externamente.")
            try:
                from config import Config as _C
                db_path = str(_C.db.get_db_path())
                if os.path.exists(db_path):
                    with open(db_path, "rb") as f:
                        db_bytes = f.read()
                    nome = f"kitagawa_{datetime.now().strftime('%d%m%Y_%Hh%M')}.db"
                    _dl_button(
                        "💾 Baixar Banco de Dados",
                        data=db_bytes,
                        file_name=nome,
                        mime="application/x-sqlite3",
                        use_container_width=True,
                        key="dl_banco_db",
                    )
                else:
                    st.warning("⚠️ Banco não encontrado.")
            except Exception as e:
                st.error(f"❌ Erro: {e}")

    with col_res:
        with st.container(border=True):
            st.markdown("**📥 Restaurar**")
            st.caption("Substitui o banco atual por um arquivo `.db` enviado.")
            arq_db = st.file_uploader(
                "Selecione o arquivo .db",
                type=["db"],
                key="uploader_db",
                label_visibility="collapsed",
            )
            if arq_db:
                if st.button("⚠️ Restaurar Agora", type="primary",
                             use_container_width=True, key="btn_restaurar_db"):
                    try:
                        import gc; gc.collect()
                        with get_connection() as c:
                            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    except Exception:
                        pass
                    try:
                        from config import Config as _C
                        with open(str(_C.db.get_db_path()), "wb") as f:
                            f.write(arq_db.getbuffer())
                        st.success("✅ Banco restaurado! O sistema será reiniciado.")
                        st.cache_resource.clear()
                        invalidar("todos")
                        st.rerun()
                    except Exception as e:
                        st.error(f"❌ Erro ao restaurar: {e}")

    _divisor()

    # ── Importação ───────────────────────────────────────────────────────────
    _card("Importar Dados do Excel", "📥")
    tipo = st.radio(
        "Tipo de importação:",
        ["👤 Apenas Funcionários", "📊 Planilha Completa (Funcionários + Calendários)"],
        horizontal=True,
        key="radio_tipo_importacao",
    )
    arquivo = st.file_uploader(
        "Selecione o arquivo .xlsx",
        type=["xlsx"],
        key="upload_importacao",
        label_visibility="collapsed",
    )

    if arquivo is None:
        st.info("👆 Selecione um arquivo Excel para continuar.")
    elif "Apenas Funcionários" in tipo:
        from utils.importar import secao_wizard_importar
        secao_wizard_importar(arquivo, key_prefix="cfg_func")
    else:
        _sobrescrever = st.toggle(
            "🔄 Sobrescrever registros existentes",
            value=False,
            key="imp_sobrescrever",
            help="Se ativado, dados já existentes serão substituídos.",
        )
        if _sobrescrever:
            st.warning("⚠️ Dados de ponto existentes serão **substituídos**.")

        if st.button("🚀 Processar Planilha Completa", type="primary",
                     use_container_width=True, key="btn_imp_completa"):
            with st.spinner("Processando todas as abas..."):
                try:
                    resultado = ExcelImporter().importar_planilha_completa(
                        arquivo, sobrescrever=_sobrescrever
                    )
                    if resultado["sucesso"]:
                        c1, c2, c3 = st.columns(3)
                        c1.metric("👥 Funcionários", resultado["funcionarios_importados"])
                        c2.metric("📅 Registros",    resultado["registros_importados"])
                        c3.metric("📋 Abas",         len(resultado["abas_processadas"]))
                        if resultado.get("registros_ignorados", 0) > 0:
                            st.warning(f"⚠️ {resultado['registros_ignorados']} registro(s) preservados.")
                        st.success("✅ Importação concluída!")
                        with st.expander("📊 Ver detalhes"):
                            for aba in resultado["abas_processadas"]:
                                st.write(f"✅ {aba}")
                            for erro in resultado.get("erros", []):
                                st.write(f"⚠️ {erro}")
                        st.snow()
                        st.rerun()
                    else:
                        st.error("❌ Erro ao processar o arquivo.")
                        for erro in resultado.get("erros", []):
                            st.error(erro)
                except Exception as e:
                    st.error(f"❌ Erro crítico: {e}")

    _divisor()

    # ── Templates ────────────────────────────────────────────────────────────
    _card("Templates de Importação", "📄")
    st.caption("Baixe os modelos de planilha para preenchimento e importação.")
    try:
        from utils.importar import gerar_template_excel
        col_t1, col_t2 = st.columns(2)
        with col_t1:
            if st.button("📄 Gerar Template — Funcionários",
                         use_container_width=True, key="btn_tmpl_func"):
                buf = BytesIO()
                gerar_template_excel("funcionarios").to_excel(buf, index=False)
                buf.seek(0)
                st.session_state["_tmpl_func"] = buf.read()
            if "_tmpl_func" in st.session_state:
                _dl_button(
                    "⬇️ Baixar Template Funcionários",
                    data=st.session_state["_tmpl_func"],
                    file_name="TEMPLATE_FUNCIONARIOS.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="dl_tmpl_func",
                )
        with col_t2:
            if st.button("📅 Gerar Template — Calendário",
                         use_container_width=True, key="btn_tmpl_cal"):
                buf = BytesIO()
                gerar_template_excel("calendario").to_excel(buf, index=False)
                buf.seek(0)
                st.session_state["_tmpl_cal"] = buf.read()
            if "_tmpl_cal" in st.session_state:
                _dl_button(
                    "⬇️ Baixar Template Calendário",
                    data=st.session_state["_tmpl_cal"],
                    file_name="TEMPLATE_CALENDARIO.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="dl_tmpl_cal",
                )
    except Exception as e:
        st.warning(f"Templates indisponíveis: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 5 — MANUTENÇÃO
# ═══════════════════════════════════════════════════════════════════════════════

def _tab_manutencao() -> None:

    # ── Log do sistema ────────────────────────────────────────────────────────
    _card("Log do Sistema", "📋")
    _secao_log_erros()

    _divisor()

    # ── Limpeza de tabelas ────────────────────────────────────────────────────
    _card("Limpeza de Tabelas", "🧹")
    st.caption("Remove dados selecionados permanentemente. Um backup automático é criado antes.")

    col_f, col_p = st.columns(2)

    with col_f:
        with st.container(border=True):
            st.markdown("**👥 Funcionários**")
            try:
                with get_connection() as c:
                    total = pd.read_sql("SELECT COUNT(*) as n FROM funcionarios", c)["n"][0]
                st.metric("Cadastrados", int(total))
                if not st.session_state.get("conf_limpar_f", False):
                    if st.button("🗑️ Apagar Tudo", key="btn_f_limpar",
                                 use_container_width=True):
                        st.session_state.conf_limpar_f = True
                        st.rerun()
                else:
                    st.warning("⚠️ Confirmar exclusão de todos os funcionários?")
                    c1, c2 = st.columns(2)
                    if c1.button("✅ Confirmar", key="conf_f_sim", use_container_width=True):
                        try:
                            from utils.backup import BackupManager
                            BackupManager().realizar_backup("pre_limpeza_funcionarios")
                        except Exception:
                            pass
                        with get_connection() as conn:
                            conn.execute("DELETE FROM funcionarios")
                            conn.execute("DELETE FROM escala")
                        invalidar("funcionarios"); invalidar("todos")
                        st.session_state.conf_limpar_f = False
                        st.rerun()
                    if c2.button("❌ Cancelar", key="conf_f_nao", use_container_width=True):
                        st.session_state.conf_limpar_f = False
                        st.rerun()
            except Exception:
                st.error("❌ Erro ao acessar funcionários.")

    with col_p:
        with st.container(border=True):
            st.markdown("**⏱️ Registros de Ponto**")
            try:
                with get_connection() as c:
                    total = pd.read_sql("SELECT COUNT(*) as n FROM registros", c)["n"][0]
                st.metric("Registros", int(total))
                if not st.session_state.get("conf_limpar_p", False):
                    if st.button("🔥 Limpar Histórico", key="btn_p_limpar",
                                 use_container_width=True):
                        st.session_state.conf_limpar_p = True
                        st.rerun()
                else:
                    st.warning("⚠️ Confirmar limpeza de todo o histórico?")
                    c3, c4 = st.columns(2)
                    if c3.button("✅ Confirmar", key="conf_p_sim", use_container_width=True):
                        try:
                            from utils.backup import BackupManager
                            BackupManager().realizar_backup("pre_limpeza_registros")
                        except Exception:
                            pass
                        with get_connection() as conn:
                            conn.execute("DELETE FROM registros")
                            conn.execute("DELETE FROM registros_ponto")
                            conn.execute("DELETE FROM ponto_registros")
                        invalidar("registros"); invalidar("todos")
                        st.session_state.conf_limpar_p = False
                        st.rerun()
                    if c4.button("❌ Cancelar", key="conf_p_nao", use_container_width=True):
                        st.session_state.conf_limpar_p = False
                        st.rerun()
            except Exception:
                st.error("❌ Erro ao acessar registros.")

    _divisor()

    # ── Zona de perigo ────────────────────────────────────────────────────────
    with st.expander("☢️ ZONA DE PERIGO — Reset Total", expanded=False):
        st.error(
            "**Esta ação é IRREVERSÍVEL.** O arquivo físico do banco será apagado. "
            "Um backup automático é criado imediatamente antes."
        )
        confirmar = st.checkbox(
            "Eu entendo que todos os dados serão perdidos permanentemente.",
            key="check_reset_global",
        )
        if st.button("💥 EXECUTAR RESET DE FÁBRICA", type="primary",
                     use_container_width=True, key="btn_reset_fabrica"):
            if not confirmar:
                st.warning("⚠️ Marque a caixa de confirmação acima.")
            else:
                try:
                    try:
                        from utils.backup import BackupManager
                        BackupManager().realizar_backup("pre_reset_total")
                        st.info("💾 Backup criado antes do reset.")
                    except Exception:
                        pass
                    st.cache_resource.clear()
                    import gc; gc.collect()
                    try:
                        with get_connection() as c:
                            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    except Exception:
                        pass
                    from config import Config as _C
                    db = _C.db.get_db_path()
                    if db.exists():
                        db.unlink()
                    st.success("✅ Sistema resetado! Reiniciando...")
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro: {e}. Exclua o arquivo .db manualmente se necessário.")


# ═══════════════════════════════════════════════════════════════════════════════
# ORQUESTRADOR PRINCIPAL
# ═══════════════════════════════════════════════════════════════════════════════

def _tab_sobre_sistema() -> None:
    """Aba com informações do sistema, versão, créditos e canal de feedback."""
    import platform
    from datetime import date

    st.subheader("ℹ️ Sobre o Sistema Kitagawa")

    # Card de versão
    col_v, col_d = st.columns([1, 2])
    with col_v:
        st.metric("Versão", "2026.6")
        st.metric("Data de build", str(date.today()))
    with col_d:
        st.markdown("""
**Sistema Kitagawa** — Gestão de RH para operações agrícolas.

Desenvolvido para a fazenda **Marcelo Kitagawa e Outro** (CNPJ 80.014.078/0001-86),
atendendo ~35 colaboradores com cobertura de SST, folha, FGTS, ponto e CAGED.
        """)

    st.divider()

    # Informações do ambiente
    st.subheader("🖥️ Ambiente")
    c1, c2, c3 = st.columns(3)
    c1.metric("Python", platform.python_version())
    try:
        import streamlit as _st
        c2.metric("Streamlit", _st.__version__)
    except Exception:
        c2.metric("Streamlit", "—")
    c3.metric("Sistema", platform.system() + " " + platform.release())

    st.divider()

    # Módulos do sistema
    st.subheader("📦 Módulos ativos")
    from pathlib import Path
    modulos = sorted(p.stem for p in Path(__file__).parent.glob("*.py")
                     if not p.name.startswith(("test_", "_", "conftest")))
    # Mostrar em 3 colunas
    cols = st.columns(3)
    for i, mod in enumerate(modulos):
        cols[i % 3].caption(f"• {mod}")

    st.divider()

    # Canal de feedback
    st.subheader("🐛 Bugs e sugestões")
    st.info(
        "Encontrou um problema ou tem uma sugestão de melhoria? "
        "Registre abaixo e o responsável pelo sistema será notificado.",
        icon="💡"
    )
    with st.form("form_feedback"):
        tipo = st.selectbox("Tipo", ["🐛 Bug", "💡 Sugestão", "❓ Dúvida", "⚠️ Erro crítico"],
                            key="fb_tipo")
        modulo = st.text_input("Módulo / Tela afetada",
                               placeholder="Ex: EPI, CAGED, Folha de Ponto...",
                               key="fb_modulo")
        descricao = st.text_area("Descrição", height=120,
                                 placeholder="Descreva o que aconteceu ou o que gostaria de ver...",
                                 key="fb_desc")
        enviado = st.form_submit_button("📨 Registrar feedback", use_container_width=True,
                                        type="primary")
        if enviado:
            if descricao.strip():
                try:
                    from utils.db_core import get_connection
                except ImportError:
                    from db_core import get_connection
                try:
                    with get_connection() as conn:
                        conn.execute("""
                            CREATE TABLE IF NOT EXISTS feedbacks (
                                id INTEGER PRIMARY KEY AUTOINCREMENT,
                                tipo TEXT, modulo TEXT, descricao TEXT,
                                data TEXT DEFAULT (date('now')),
                                resolvido INTEGER DEFAULT 0
                            )
                        """)
                        conn.execute(
                            "INSERT INTO feedbacks (tipo, modulo, descricao) VALUES (?,?,?)",
                            (tipo, modulo, descricao.strip())
                        )
                    st.success("✅ Feedback registrado! Obrigado.")
                except Exception as _e:
                    st.warning(f"⚠️ Não foi possível salvar: {_e}. Anote a sugestão manualmente.")
            else:
                st.warning("⚠️ Preencha a descrição antes de enviar.")

    # Feedbacks registrados (só para admin)
    try:
        from utils.db_core import get_connection
    except ImportError:
        from db_core import get_connection
    try:
        with get_connection() as conn:
            # Garantir que a tabela existe antes de qualquer consulta
            conn.execute("""
                CREATE TABLE IF NOT EXISTS feedbacks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tipo TEXT, modulo TEXT, descricao TEXT,
                    data TEXT DEFAULT (date('now')),
                    resolvido INTEGER DEFAULT 0
                )
            """)
            feedbacks = conn.execute(
                "SELECT id, tipo, modulo, descricao, data, resolvido FROM feedbacks ORDER BY id DESC LIMIT 20"
            ).fetchall()
        if feedbacks:
            st.divider()
            st.subheader("📋 Feedbacks registrados")
            import pandas as pd
            df_fb = pd.DataFrame(feedbacks,
                                 columns=["ID","Tipo","Módulo","Descrição","Data","Resolvido"])
            df_fb["Resolvido"] = df_fb["Resolvido"].map({0:"❌ Pendente", 1:"✅ Resolvido"})
            st.dataframe(df_fb, use_container_width=True, hide_index=True)
    except Exception:
        pass  # Tabela ainda não existe — ok


def _tab_ia() -> None:
    """Aba de configuração de chaves de IA (Groq e Anthropic)."""
    _card("Inteligência Artificial — Chaves de API", "🤖")
    st.caption(
        "O sistema usa IA para análise preditiva, chatbot RH e diagnósticos. "
        "**Groq é gratuito** e recomendado. Claude (Anthropic) é o fallback premium."
    )

    # ── Status atual ─────────────────────────────────────────────────────────
    try:
        groq_key  = st.secrets.get("GROQ_API_KEY", "")
        anth_key  = st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        import os
        groq_key  = os.environ.get("GROQ_API_KEY", "")
        anth_key  = os.environ.get("ANTHROPIC_API_KEY", "")

    col_g, col_a = st.columns(2)
    with col_g:
        with st.container(border=True):
            if groq_key:
                st.success("🟢 **Groq** — chave configurada")
                st.caption(f"Chave: `{groq_key[:8]}...{groq_key[-4:]}`")
            else:
                st.error("🔴 **Groq** — chave não configurada")
            st.markdown("**Modelo:** llama-3.3-70b-versatile")
            st.markdown("**Custo:** gratuito (tier free console.groq.com)")
            st.markdown("**Uso:** chatbot RH, análise preditiva (principal)")

    with col_a:
        with st.container(border=True):
            if anth_key:
                st.success("🟢 **Claude (Anthropic)** — chave configurada")
                st.caption(f"Chave: `{anth_key[:8]}...{anth_key[-4:]}`")
            else:
                st.info("⚪ **Claude (Anthropic)** — não configurado")
            st.markdown("**Modelo:** claude-sonnet-4 / claude-haiku-4")
            st.markdown("**Custo:** pago (api.anthropic.com)")
            st.markdown("**Uso:** fallback premium quando Groq indisponível")

    _divisor()

    # ── Instruções ───────────────────────────────────────────────────────────
    _card("Como configurar", "📋")
    st.markdown(
        "As chaves ficam no arquivo `.streamlit/secrets.toml` "
        "na pasta do sistema (ao lado do `KITAGAWA.exe`)."
    )
    with st.expander("📄 Ver exemplo de secrets.toml"):
        st.code(
            '[secrets]\nGROQ_API_KEY = "gsk_..."\nANTHROPIC_API_KEY = ""  # opcional',
            language="toml",
        )
    st.info(
        "**Groq gratuito:** acesse [console.groq.com](https://console.groq.com), "
        "crie conta, vá em API Keys → Create API Key. Cole a chave no arquivo acima.",
        icon="💡",
    )

    _divisor()

    # ── Teste de conexão ──────────────────────────────────────────────────────
    _card("Testar conexão Groq", "🔌")
    if st.button("▶️ Testar Groq agora", key="btn_testar_groq", use_container_width=False):
        with st.spinner("Enviando mensagem de teste..."):
            try:
                from utils.llm_local import chamar_groq, verificar_groq
            except ImportError:
                from llm_local import chamar_groq, verificar_groq  # type: ignore
            if not verificar_groq():
                st.error("❌ GROQ_API_KEY não encontrada em secrets.toml.")
            else:
                resp = chamar_groq(
                    "Responda apenas: 'Sistema Kitagawa conectado.'",
                    max_tokens=30,
                )
                if resp:
                    st.success(f"✅ Groq respondeu: *{resp.strip()}*")
                else:
                    st.error("❌ Sem resposta. Verifique a chave e tente novamente.")


def _tab_favoritos() -> None:
    """Aba de gerenciamento de favoritos do menu lateral."""
    try:
        from utils.menu_config import (
            ABAS_MENU, carregar_favoritos, salvar_favoritos, alternar_favorito,
        )
        from utils.auth import usuario_logado as _usr_logado
    except ImportError:
        st.error("menu_config indisponível."); return

    _usr = _usr_logado() or "default"
    favs = carregar_favoritos(_usr)

    st.markdown("#### ⭐ Meus Favoritos")
    st.caption(
        "Fixe até **5 módulos** para acesso rápido no topo do menu lateral. "
        "Clique no ⭐ para adicionar ou remover."
    )

    if favs:
        st.info(f"Favoritos ativos ({len(favs)}/5): " + " · ".join(f"**{f}**" for f in favs))
    else:
        st.info("Nenhum favorito configurado. Marque módulos abaixo.")

    st.markdown("---")

    # Lista todas as abas com toggle
    _nomes_validos = [nome for nome, _ in ABAS_MENU if nome not in ("Início", "Configurações", "Ajuda")]
    for _nome in _nomes_validos:
        _eh_fav = _nome in favs
        _icone  = "⭐" if _eh_fav else "☆"
        _desab  = not _eh_fav and len(favs) >= 5
        _col_n, _col_b = st.columns([5, 1])
        _col_n.markdown(f"{'**' if _eh_fav else ''}{_nome}{'**' if _eh_fav else ''}")
        _help = "Remover dos favoritos" if _eh_fav else ("Limite de 5 favoritos atingido" if _desab else "Adicionar aos favoritos")
        if _col_b.button(_icone, key=f"_fav_tog_{_nome}", disabled=_desab, help=_help):
            alternar_favorito(_nome, _usr)
            st.rerun()


def aba_configuracoes() -> None:
    """Orquestrador principal da aba de Configurações."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina("Configurações", subtitulo="Gerencie usuários, aparência, tabelas legais, banco de dados e manutenção.", icone="⚙️")

    _aplicar_tema_css()

    tab_usr, tab_ap, tab_leg, tab_banco, tab_man, tab_rec, tab_ia, tab_fav, tab_sobre = st.tabs([
        "👤 Usuários",
        "🎨 Aparência",
        "⚖️ Legais",
        "💾 Banco de Dados",
        "🛠️ Manutenção",
        "🚑 Recuperação de Emergência",
        "🤖 IA",
        "⭐ Favoritos",
        "ℹ️ Sobre o Sistema",
    ])

    with tab_usr:
        _tab_usuarios()

    with tab_ap:
        _tab_aparencia()

    with tab_leg:
        _tab_legais()

    with tab_banco:
        _tab_banco()

    with tab_man:
        _tab_manutencao()

    with tab_rec:
        from utils.recuperacao_emergencia import aba_recuperacao_emergencia
        aba_recuperacao_emergencia()

    with tab_ia:
        _tab_ia()

    with tab_fav:
        _tab_favoritos()


    with tab_sobre:
        _tab_sobre_sistema()


# ── Compatibilidade: aba_visualizar_logs ─────────────────────────────────────
def aba_visualizar_logs() -> None:
    """Visualizador rápido do log de operações."""
    st.subheader("📋 Log de Operações")
    if st.button("🔄 Atualizar", key="btn_refresh_log"):
        try:
            from config import Config as _C
            log_path = _C.paths.LOG_FILE
            if not log_path.exists():
                log_path = _C.paths.ROOT_DIR / "kitagawa.log"
            with open(log_path, encoding="utf-8") as f:
                linhas = f.readlines()
            for linha in reversed(linhas[-50:]):
                st.text(linha.strip())
        except FileNotFoundError:
            st.error("Arquivo de log ainda não foi criado.")
