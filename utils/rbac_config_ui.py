# -*- coding: utf-8 -*-
"""
utils/rbac_config_ui.py
========================
UI de configuração de permissões RBAC — Sistema Kitagawa.

Acesso restrito a nível gestor.
"""
from __future__ import annotations

from html import escape as _esc_html
import logging

import streamlit as st

try:
    from utils.rbac import PERFIS, _ABAS_POR_PERFIL, pode_acessar, perfil_efetivo
    from utils.auth_core import _conn, _listar_usuarios
except ImportError:
    from rbac import PERFIS, _ABAS_POR_PERFIL, pode_acessar, perfil_efetivo
    from auth_core import _conn, _listar_usuarios

logger = logging.getLogger(__name__)


def _listar_usuarios_perfil() -> list[dict]:
    try:
        with _conn() as conn:
            rows = conn.execute(
                "SELECT usuario, nivel, perfil, ativo, created_at FROM usuarios_sistema ORDER BY usuario"
            ).fetchall()
        return [
            {
                "usuario":    r[0],
                "nivel":      r[1],
                "perfil":     r[2] or r[1],
                "ativo":      bool(r[3]),
                "created_at": r[4] or "",
            }
            for r in rows
        ]
    except Exception as e:
        logger.warning("rbac_config_ui._listar_usuarios_perfil: %s", e)
        return []


def _toggle_ativo(usuario: str, ativo: bool) -> tuple[bool, str]:
    try:
        with _conn() as conn:
            n = conn.execute(
                "UPDATE usuarios_sistema SET ativo=? WHERE LOWER(usuario)=LOWER(?)",
                (1 if ativo else 0, usuario),
            ).rowcount
        estado = "ativado" if ativo else "desativado"
        return (True, f"Usuário '{usuario}' {estado}.") if n else (False, "Usuário não encontrado.")
    except Exception as e:
        return False, f"Erro: {e}"


def _salvar_perfil(usuario: str, perfil: str) -> tuple[bool, str]:
    if perfil not in PERFIS:
        return False, f"Perfil inválido: {perfil}"
    try:
        with _conn() as conn:
            n = conn.execute(
                "UPDATE usuarios_sistema SET perfil=? WHERE LOWER(usuario)=LOWER(?)",
                (perfil, usuario),
            ).rowcount
        if n == 0:
            return False, "Usuário não encontrado."
        # Invalida o cache de perfil da sessão (usado por pode_acessar_aba).
        try:
            import streamlit as _st
            _st.session_state.pop("_rbac_perfil_cache", None)
        except Exception:
            pass
        return True, f"Perfil de '{usuario}' atualizado para **{PERFIS[perfil]}**."
    except Exception as e:
        return False, f"Erro: {e}"


def aba_rbac() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "Permissões por Módulo (RBAC)",
        subtitulo="Defina qual perfil cada usuário possui e quais módulos cada perfil pode acessar.",
        icone="🔐",
    )

    tab_users, tab_mapa = st.tabs(["👥 Usuários × Perfis", "📋 Mapa de Acesso"])

    with tab_users:
        _secao_usuarios()

    with tab_mapa:
        _secao_mapa()


def _secao_reset_emergencia() -> None:
    """Reset de senha e criação de usuário de emergência (break-glass, só gestor)."""
    try:
        from utils.auth import nivel_acesso as _nivel
        from utils.auth_core import alterar_senha_gestor, criar_usuario
    except ImportError:
        from auth import nivel_acesso as _nivel
        from auth_core import alterar_senha_gestor, criar_usuario

    try:
        if _nivel() != "gestor":
            return

        st.divider()
        st.markdown("#### 🔑 Reset de Emergência")
        st.caption(
            "Redefina a senha de qualquer usuário sem precisar saber a senha atual. "
            "Útil quando alguém esquece o acesso."
        )

        usuarios = _listar_usuarios()

        if not usuarios:
            st.info("Nenhum usuário cadastrado ainda.")
        else:
            opcoes = {
                f"{'✅' if u['ativo'] else '❌'} {u['usuario']} "
                f"({'gestor' if u['nivel'] == 'gestor' else 'operador'})": u['usuario']
                for u in usuarios
            }
            col_sel, col_senha, col_btn = st.columns([2, 2, 1])
            with col_sel:
                escolha_label = st.selectbox(
                    "Usuário", list(opcoes.keys()),
                    key="reset_usuario_sel", label_visibility="collapsed",
                )
                usuario_alvo = opcoes[escolha_label]
            with col_senha:
                nova_senha = st.text_input(
                    "Nova senha", type="password",
                    placeholder="Mínimo 6 caracteres",
                    key="reset_nova_senha", label_visibility="collapsed",
                )
            with col_btn:
                if st.button("🔑 Redefinir", key="btn_reset_senha",
                             width="stretch", type="primary"):
                    if not nova_senha:
                        st.warning("⚠️ Digite a nova senha.")
                    else:
                        ok, msg = alterar_senha_gestor(usuario_alvo, nova_senha)
                        if ok:
                            try:
                                with _conn() as _c:
                                    _c.execute(
                                        "UPDATE usuarios_sistema SET ativo=1 "
                                        "WHERE LOWER(usuario)=LOWER(?)",
                                        (usuario_alvo,),
                                    )
                            except Exception as e:
                                logger.warning("reset_emergencia: '%s' não foi reativado: %s",
                                               usuario_alvo, e)
                                st.warning("⚠️ A senha mudou, mas o usuário continua inativo. "
                                           "Tente de novo.")
                            st.success(f"✅ {msg}")
                            logger.info(
                                "reset_emergencia: senha de '%s' redefinida via UI.",
                                usuario_alvo,
                            )
                        else:
                            st.error(f"❌ {msg}")

            inativos = [u for u in usuarios if not u["ativo"]]
            if inativos:
                st.caption(
                    f"💡 **{len(inativos)} usuário(s) inativo(s):** "
                    + ", ".join(u["usuario"] for u in inativos)
                    + " — redefina a senha acima para reativar automaticamente."
                )

        st.divider()

        with st.expander("➕ Criar novo usuário de emergência", expanded=False):
            st.caption("Cria um novo acesso caso todos os gestores estejam bloqueados.")
            col_u, col_p, col_n = st.columns([2, 2, 1])
            with col_u:
                novo_user = st.text_input("Usuário", placeholder="nome_usuario", key="emerg_novo_user")
            with col_p:
                novo_pass = st.text_input("Senha", type="password", placeholder="Mínimo 6 caracteres", key="emerg_novo_pass")
            with col_n:
                novo_nivel = st.selectbox("Nível", ["gestor", "operador"], key="emerg_novo_nivel")
            if st.button("➕ Criar Usuário", key="btn_emerg_criar", width="stretch"):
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


def _secao_sessao_ttl() -> None:
    """Tempo de sessão (TTL) até novo login — só gestor."""
    try:
        from utils.auth import nivel_acesso as _nivel
    except ImportError:
        from auth import nivel_acesso as _nivel
    if _nivel() != "gestor":
        return
    try:
        from utils.db_config import get_configuracao, set_configuracao
    except ImportError:
        from db_config import get_configuracao, set_configuracao

    st.divider()
    st.markdown("#### 🔐 Tempo de Sessão")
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
        if st.button("💾 Salvar", key="btn_salvar_ttl", width="stretch"):
            if set_configuracao("session_ttl_horas", int(novo)):
                st.success(f"✅ Sessão: {novo} h — reinicie para aplicar.")
            else:
                st.error("❌ Falha ao salvar.")


def aba_usuarios_permissoes() -> None:
    """Aba unificada: gerenciamento de usuários + permissões RBAC por módulo."""
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "Usuários & Permissões",
        subtitulo="Gerencie os acessos ao sistema e defina o perfil e os módulos de cada usuário.",
        icone="👤",
    )

    tab_usuarios, tab_perfis, tab_mapa = st.tabs([
        "👤 Usuários",
        "🎭 Perfis por Usuário",
        "📋 Mapa de Acesso",
    ])

    with tab_usuarios:
        try:
            from utils.auth import renderizar_painel_usuarios
        except ImportError:
            from auth import renderizar_painel_usuarios
        renderizar_painel_usuarios()
        _secao_reset_emergencia()
        _secao_sessao_ttl()

    with tab_perfis:
        _secao_usuarios()

    with tab_mapa:
        _secao_mapa()


def _secao_usuarios() -> None:
    st.markdown("Selecione o perfil de cada usuário. Clique **Salvar** para confirmar.")
    st.caption("💡 Perfil **Gestor** tem acesso total. Os demais perfis limitam quais módulos o usuário vê no menu.")

    usuarios = _listar_usuarios_perfil()
    if not usuarios:
        st.info("Nenhum usuário cadastrado.")
        return

    perfis_opts = list(PERFIS.keys())
    perfis_labels = {k: v for k, v in PERFIS.items()}

    ativos   = [u for u in usuarios if u["ativo"]]
    inativos = [u for u in usuarios if not u["ativo"]]

    for u in ativos:
        perfil_atual = u["perfil"] if u["perfil"] in PERFIS else u["nivel"]
        c1, c2, c3, c4 = st.columns([2, 3, 1, 1])
        criado = u["created_at"][:10] if u["created_at"] else ""
        c1.markdown(f"**{_esc_html(str(u['usuario']))}**  \n`{u['nivel']}`" + (f"  \n<sub>{criado}</sub>" if criado else ""), unsafe_allow_html=True)
        idx = perfis_opts.index(perfil_atual) if perfil_atual in perfis_opts else 0
        novo = c2.selectbox(
            "Perfil",
            options=perfis_opts,
            index=idx,
            format_func=lambda p: perfis_labels.get(p, p),
            key=f"rbac_sel_{u['usuario']}",
            label_visibility="collapsed",
        )
        if c3.button("Salvar", key=f"rbac_sv_{u['usuario']}"):
            ok, msg = _salvar_perfil(u["usuario"], novo)
            st.success(msg) if ok else st.error(msg)
        if c4.button("Desativar", key=f"rbac_off_{u['usuario']}", type="secondary"):
            ok, msg = _toggle_ativo(u["usuario"], False)
            st.warning(msg) if ok else st.error(msg)
            if ok:
                st.rerun()

    if inativos:
        with st.expander(f"Usuários inativos ({len(inativos)})"):
            for u in inativos:
                c1, c2 = st.columns([4, 1])
                c1.markdown(f"~~{u['usuario']}~~ `{u['nivel']}`")
                if c2.button("Reativar", key=f"rbac_on_{u['usuario']}"):
                    ok, msg = _toggle_ativo(u["usuario"], True)
                    st.success(msg) if ok else st.error(msg)
                    if ok:
                        st.rerun()


def _secao_mapa() -> None:
    st.markdown("### Módulos liberados por perfil")

    for perfil_key, label in PERFIS.items():
        if perfil_key == "gestor":
            st.markdown(f"**{label}** — acesso total a todos os módulos")
            continue
        abas = _ABAS_POR_PERFIL.get(perfil_key)
        if not abas:
            continue
        with st.expander(f"**{label}** — {len(abas)} módulos"):
            cols = st.columns(3)
            for i, aba in enumerate(sorted(abas)):
                cols[i % 3].markdown(f"• {aba}")
