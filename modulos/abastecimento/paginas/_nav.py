# =================================================================
# PAGES/_NAV.PY — Sidebar e roteador central
# =================================================================
import streamlit as st
import base64
import html
from pathlib import Path
from theme_web import get_theme, alternar_claro_escuro, salvar_tema_usuario
from versao import VERSAO, DATA_VERSAO


LOGO = Path(__file__).parent.parent / "logo.png"


def _get_logo_b64():
    return base64.b64encode(LOGO.read_bytes()).decode() if LOGO.exists() else ""


def _trocar_tema():
    alternar_claro_escuro()
    st.session_state.pop("tema_escolhido_login", None)
    salvar_tema_usuario(st.session_state["tema"])


def _sair():
    for chave in ("logado", "usuario", "pagina", "preferencias_usuario", "lembrado"):
        st.session_state.pop(chave, None)
    # Sair também esquece este dispositivo (app.py apaga o cookie)
    st.session_state.cookie_apagar = True
    st.query_params.clear()


def render_sidebar():
    t = get_theme()

    with st.sidebar:
        # Logo + nome do sistema
        logo_b64 = _get_logo_b64()
        logo = (f'<img src="data:image/png;base64,{logo_b64}" style="width:64px;height:64px;'
                f'object-fit:contain;border-radius:50%;box-shadow:0 0 18px {t["C_ACCENT"]}66;"/>'
                if logo_b64 else '<span class="ic" style="font-size:40px;">local_shipping</span>')
        st.markdown(f"""
        <div style="display:flex;align-items:center;gap:12px;padding:14px 4px 10px 4px;">
            {logo}
            <div>
                <div class="marca" style="font-size:16px;font-weight:800;letter-spacing:2px;
                            color:{t['C_TEXT']};">KITAGAWA</div>
                <div style="font-size:11px;color:{t['C_MUTED']};">Gestão de Abastecimento</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        if "pagina" not in st.session_state:
            # A página fica no endereço (?pagina=...) para o F5 voltar nela
            st.session_state.pagina = st.query_params.get("pagina", "dashboard")

        def nav_group(label):
            st.markdown(f"""
            <p style="font-size:10px;font-weight:700;color:{t['C_MUTED']};
                      margin:18px 0 8px 10px;letter-spacing:1.2px;">{label}</p>
            """, unsafe_allow_html=True)

        def nav_btn(label, pagina, icon):
            ativo = st.session_state.pagina == pagina
            if st.button(label, key=f"nav_{pagina}", width="stretch",
                         icon=f":material/{icon}:",
                         type="primary" if ativo else "secondary"):
                st.session_state.pagina = pagina
                st.query_params["pagina"] = pagina
                st.rerun()

        nav_group("ANALÍTICOS")
        nav_btn("Dashboard",          "dashboard",     "space_dashboard")
        nav_btn("Gestão de Frota",    "frota",         "local_shipping")
        nav_btn("Centro de Custos",   "custos",        "payments")

        nav_group("LANÇAMENTOS")
        nav_btn("Novo Registro",      "novo_registro", "add_circle")
        nav_btn("Registros",          "registros",     "receipt_long")
        nav_btn("Importar Planilhas", "importacao",    "upload_file")

        nav_group("CADASTROS")
        nav_btn("Veículos",           "veiculos",      "directions_car")
        nav_btn("Condutores",         "condutores",    "badge")

        nav_group("SISTEMA")
        nav_btn("Log de Importações", "import_log",    "upload")
        if st.session_state.get("usuario", {}).get("perfil") == "admin":
            nav_btn("Histórico",      "historico",     "manage_history")
        nav_btn("Configurações",      "configuracoes", "settings")

        # Central de Notificações (Sino / Alertas)
        try:
            notifs = db.gerar_notificacoes()
            if notifs:
                with st.sidebar.expander(f":material/notifications_active: Alertas ({len(notifs)})"):
                    for n in notifs:
                        cor = "🔴" if n["prioridade"] == "alta" else "🟡"
                        st.markdown(f"**{cor} {n['titulo']}**\n\n{n['mensagem']}")
                    st.divider()
        except Exception:
            pass

        # Usuário logado
        u = st.session_state.get("usuario", {})
        perfil = "Administrador" if u.get("perfil") == "admin" else "Operador"
        st.markdown(f"""
        <div class="sb-user">
            <b><span class="ic">account_circle</span> {html.escape(str(u.get('usuario', '?')))}</b><br>
            <span>{perfil}</span>
        </div>
        """, unsafe_allow_html=True)

        claro = t["mode"] == "light"
        c1, c2 = st.columns(2)
        c1.button("Escuro" if claro else "Claro", key="btn_tema_sidebar",
                  icon=":material/dark_mode:" if claro else ":material/light_mode:",
                  width="stretch", on_click=_trocar_tema,
                  help="Alternar entre tema claro e escuro")
        c2.button("Sair", key="btn_sair", icon=":material/logout:",
                  width="stretch", on_click=_sair)
        st.markdown(f'<p class="rodape-versao">Versão {VERSAO} · {DATA_VERSAO}</p>',
                    unsafe_allow_html=True)


def render_page():
    """Mostra a página escolhida. Se o banco cair ou algo der errado, exibe
    uma mensagem clara em vez da tela de erro do Python."""
    try:
        _render_pagina(st.session_state.get("pagina", "dashboard"))
    except Exception as e:
        texto = str(e).lower()
        if any(p in texto for p in ("connect", "timeout", "network", "getaddrinfo",
                                     "name or service", "ssl", "socket")):
            st.error("Sem conexão com o banco de dados. Verifique a internet "
                     "e tente novamente.", icon=":material/cloud_off:")
        else:
            st.error("Algo deu errado ao abrir esta página. "
                     "Tente recarregar (F5); se continuar, avise o suporte.",
                     icon=":material/warning:")
        with st.expander("Detalhes técnicos"):
            st.exception(e)
        if st.button("Tentar novamente", icon=":material/refresh:"):
            st.rerun()


def _render_pagina(pagina):

    if pagina == "dashboard":
        from pages import pg_dashboard;      pg_dashboard.render()
    elif pagina == "frota":
        from pages import pg_frota;          pg_frota.render()
    elif pagina == "custos":
        from pages import pg_custos;         pg_custos.render()
    elif pagina == "novo_registro":
        from pages import pg_novo_registro;  pg_novo_registro.render()
    elif pagina == "registros":
        from pages import pg_registros;      pg_registros.render()
    elif pagina == "veiculos":
        from pages import pg_veiculos;       pg_veiculos.render()
    elif pagina == "condutores":
        from pages import pg_condutores;     pg_condutores.render()
    elif pagina == "importacao":
        from pages import pg_importacao;     pg_importacao.render()
    elif pagina == "import_log":
        from pages import pg_import_log;     pg_import_log.render()
    elif pagina == "historico":
        from pages import pg_historico;      pg_historico.render()
    elif pagina == "configuracoes":
        from pages import pg_configuracoes;  pg_configuracoes.render()
    else:   # endereço com ?pagina= desconhecida
        from pages import pg_dashboard;      pg_dashboard.render()
