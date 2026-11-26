# =================================================================
# THEME_WEB.PY — Temas visuais com CSS responsivo para mobile
# =================================================================
import re
import streamlit as st

THEMES = {
    # Cores da logo: verde-limão #A0C040 sobre grafite #303030
    "Kitagawa": {
        "label":       "Kitagawa",
        "C_BG":        "#141614",
        "C_SURFACE":   "#1E211D",
        "C_BORDER":    "#323830",
        "C_ACCENT":    "#A3C93A",
        "C_SUCCESS":   "#4ADE80",
        "C_WARNING":   "#F5B83D",
        "C_DANGER":    "#F87171",
        "C_TEXT":      "#EEF2E6",
        "C_MUTED":     "#A6B09A",
        "C_ON_ACCENT": "#1A2108",
        "mode":        "dark",
    },
    "Kitagawa Claro": {
        "label":       "Kitagawa Claro",
        "C_BG":        "#F3F5EE",
        "C_SURFACE":   "#FFFFFF",
        "C_BORDER":    "#D6DDC9",
        "C_ACCENT":    "#55730F",
        "C_SUCCESS":   "#15803D",
        "C_WARNING":   "#B45309",
        "C_DANGER":    "#DC2626",
        "C_TEXT":      "#1E2417",
        "C_MUTED":     "#566049",
        "C_ON_ACCENT": "white",
        "mode":        "light",
    },
    "Dark Blue": {
        "label":       "Dark Blue",
        "C_BG":        "#111318",
        "C_SURFACE":   "#1A1D23",
        "C_BORDER":    "#2A2D35",
        "C_ACCENT":    "#3B82F6",
        "C_SUCCESS":   "#22C55E",
        "C_WARNING":   "#F59E0B",
        "C_DANGER":    "#F87171",
        "C_TEXT":      "#E2E8F0",
        "C_MUTED":     "#94A3B8",
        "C_ON_ACCENT": "white",
        "mode":        "dark",
    },
    "Dark Emerald": {
        "label":       "Dark Emerald",
        "C_BG":        "#0D1612",
        "C_SURFACE":   "#14201A",
        "C_BORDER":    "#1F3328",
        "C_ACCENT":    "#10B981",
        "C_SUCCESS":   "#34D399",
        "C_WARNING":   "#F59E0B",
        "C_DANGER":    "#F87171",
        "C_TEXT":      "#D1FAE5",
        "C_MUTED":     "#7FB89C",
        "C_ON_ACCENT": "#052E21",
        "mode":        "dark",
    },
    "Dark Purple": {
        "label":       "Dark Purple",
        "C_BG":        "#0D0D1A",
        "C_SURFACE":   "#14142B",
        "C_BORDER":    "#252545",
        "C_ACCENT":    "#8B5CF6",
        "C_SUCCESS":   "#22C55E",
        "C_WARNING":   "#F59E0B",
        "C_DANGER":    "#F87171",
        "C_TEXT":      "#EDE9FE",
        "C_MUTED":     "#A497C2",
        "C_ON_ACCENT": "white",
        "mode":        "dark",
    },
    "Dark Amber": {
        "label":       "Dark Amber",
        "C_BG":        "#15100A",
        "C_SURFACE":   "#1E1610",
        "C_BORDER":    "#38280E",
        "C_ACCENT":    "#F59E0B",
        "C_SUCCESS":   "#22C55E",
        "C_WARNING":   "#FB923C",
        "C_DANGER":    "#F87171",
        "C_TEXT":      "#FEF3C7",
        "C_MUTED":     "#BE9A62",
        "C_ON_ACCENT": "#1E1610",
        "mode":        "dark",
    },
    "Light": {
        "label":       "Light",
        "C_BG":        "#F1F5F9",
        "C_SURFACE":   "#FFFFFF",
        "C_BORDER":    "#CBD5E1",
        "C_ACCENT":    "#2563EB",
        "C_SUCCESS":   "#15803D",
        "C_WARNING":   "#B45309",
        "C_DANGER":    "#DC2626",
        "C_TEXT":      "#1E293B",
        "C_MUTED":     "#475569",
        "C_ON_ACCENT": "white",
        "mode":        "light",
    },
    "Light Green": {
        "label":       "Light Green",
        "C_BG":        "#F0FDF4",
        "C_SURFACE":   "#FFFFFF",
        "C_BORDER":    "#BBF7D0",
        "C_ACCENT":    "#16A34A",
        "C_SUCCESS":   "#15803D",
        "C_WARNING":   "#D97706",
        "C_DANGER":    "#DC2626",
        "C_TEXT":      "#14532D",
        "C_MUTED":     "#4B7A5E",
        "C_ON_ACCENT": "white",
        "mode":        "light",
    },
}

DEFAULT_THEME = "Kitagawa Claro"
DEFAULT_LIGHT = "Kitagawa Claro"


def get_tema_usuario() -> str:
    return st.session_state.get("tema", DEFAULT_THEME)


def alternar_claro_escuro():
    """Troca entre o último tema escuro e o último tema claro usados."""
    atual = get_tema_usuario()
    if THEMES.get(atual, {}).get("mode") == "light":
        st.session_state["ultimo_tema_claro"] = atual
        novo = st.session_state.get("ultimo_tema_escuro", DEFAULT_THEME)
    else:
        st.session_state["ultimo_tema_escuro"] = atual
        novo = st.session_state.get("ultimo_tema_claro", DEFAULT_LIGHT)
    st.session_state["tema"] = novo
    st.session_state["tema_escolhido_login"] = True


def salvar_tema_usuario(tema: str):
    usuario = st.session_state.get("usuario", {})
    uid = usuario.get("usuario", "default")
    if "preferencias_usuario" not in st.session_state:
        st.session_state["preferencias_usuario"] = {}
    if uid not in st.session_state["preferencias_usuario"]:
        st.session_state["preferencias_usuario"][uid] = {}
    st.session_state["preferencias_usuario"][uid]["tema"] = tema
    st.session_state["tema"] = tema
    try:
        import db as db_module
        db_module.salvar_preferencia_usuario(uid, "tema", tema)
    except Exception:
        pass


def carregar_preferencias_usuario():
    usuario = st.session_state.get("usuario", {})
    uid = usuario.get("usuario", "default")
    try:
        import db as db_module
        tema = db_module.get_preferencia_usuario(uid, "tema")
        if tema and tema in THEMES:
            if "preferencias_usuario" not in st.session_state:
                st.session_state["preferencias_usuario"] = {}
            if uid not in st.session_state["preferencias_usuario"]:
                st.session_state["preferencias_usuario"][uid] = {}
            st.session_state["preferencias_usuario"][uid]["tema"] = tema
            st.session_state["tema"] = tema
    except Exception:
        pass


def get_theme(name: str = None) -> dict:
    if name is None:
        name = get_tema_usuario()
    return THEMES.get(name, THEMES[DEFAULT_THEME])


def _css(conteudo: str):
    st.html(f"<style>{str(conteudo).strip()}</style>")


def apply_css(theme_name: str = None):
    t = get_theme(theme_name)

    c_surface = t["C_SURFACE"]
    c_border = t["C_BORDER"]
    c_text = t["C_TEXT"]
    c_accent = t["C_ACCENT"]
    c_muted = t["C_MUTED"]
    c_bg = t["C_BG"]
    c_on_accent = t["C_ON_ACCENT"]
    c_danger = t["C_DANGER"]
    c_success = t["C_SUCCESS"]

    # 1. Ícones, layout base, sidebar e mobile
    _css(f"""
@import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,400,0..1,0&display=block');
[data-testid="stSidebarNav"], [data-testid="stDecoration"] {{ display: none !important; }}
.ic {{
    font-family: 'Material Symbols Rounded'; font-weight: normal; font-style: normal;
    font-size: 1.15em; line-height: 1; display: inline-block; vertical-align: -0.2em;
    letter-spacing: normal; text-transform: none; white-space: nowrap;
    font-feature-settings: 'liga'; -webkit-font-smoothing: antialiased;
}}
.pg-head h2, .login-title, .kpi .kpi-val, .marca {{
    font-family: 'Montserrat', 'Inter', sans-serif !important;
}}
.pg-head h2 .ic {{ color: {c_accent}; margin-right: 6px; }}
.kpi .kpi-rot .ic {{ font-size: 15px; margin-right: 4px; color: var(--kpi-cor, {c_accent}); }}
.stApp .rodape-versao {{ color: {c_muted} !important; font-size: 11px !important; text-align: center; margin-top: 18px; }}
.block-container {{ padding-top: 0.5rem !important; padding-left: 0.5rem !important; padding-right: 0.5rem !important; }}
@media (min-width: 768px) {{
    .block-container {{ padding-top: 1rem !important; padding-left: 1rem !important; padding-right: 1rem !important; }}
}}
[data-testid="stSidebar"] {{ background-color: {c_surface} !important; border-right: 1px solid {c_border}; }}
[data-testid="stSidebar"] * {{ color: {c_text} !important; }}
[data-testid="stSidebar"] .stButton button {{
    background: transparent !important; border: none !important; text-align: left !important;
    color: {c_text} !important; font-size: 13px !important; padding: 10px 12px !important;
    border-radius: 8px !important; width: 100% !important; min-height: 44px !important;
}}
[data-testid="stSidebar"] .stButton button:hover {{ background: {c_border} !important; }}
div[data-testid="metric-container"] {{
    background: {c_surface}; border: 1px solid {c_border}; border-radius: 12px; padding: 12px; min-width: 0;
}}
.stDataFrame, .stDataFrame > div {{ border-radius: 10px; overflow-x: auto !important; }}
@media (max-width: 768px) {{
    input, select, textarea {{ font-size: 16px !important; min-height: 44px !important; }}
    .stSelectbox > div > div, .stNumberInput input {{ min-height: 44px !important; }}
    .stButton button {{ min-height: 48px !important; font-size: 15px !important; }}
    .js-plotly-plot {{ max-height: 300px !important; }}
    [data-testid="column"] {{ min-width: 100% !important; }}
    .login-logo {{ width: 100px; height: 100px; }}
    .login-title {{ font-size: 1.5rem; letter-spacing: 3px; }}
}}
.login-logo {{
    width: 130px; height: 130px; object-fit: contain; border-radius: 50%;
    box-shadow: 0 0 40px {c_accent}80; animation: pulse 3s infinite;
    display: block; margin: 0 auto 16px auto;
}}
@keyframes pulse {{
    0% {{ box-shadow: 0 0 20px {c_accent}40; }}
    50% {{ box-shadow: 0 0 60px {c_accent}cc; }}
    100% {{ box-shadow: 0 0 20px {c_accent}40; }}
}}
.login-title {{
    font-size: 2rem; font-weight: 900; color: {c_text};
    letter-spacing: 6px; text-align: center; margin: 0 0 4px 0;
}}
.login-subtitle {{ color: {c_muted}; font-size: 0.9rem; text-align: center; margin-bottom: 28px; }}
.btn-importar button {{
    background: {c_accent} !important; color: {c_on_accent} !important;
    font-weight: bold !important; border-radius: 10px !important; height: 44px !important;
}}
""")

    # 2. Cores base, textos, formulários e botões
    _css(f"""
.stApp, [data-testid="stAppViewContainer"], .main, [data-testid="stHeader"] {{
    background-color: {c_bg} !important; color: {c_text} !important;
}}
.stApp p:not([style]):not([class]), .stApp li, .stApp label,
.stApp h1:not([style]), .stApp h2:not([style]), .stApp h3:not([style]),
.stApp h4:not([style]), .stApp h5, .stApp h6,
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"] *,
[data-testid="stMetricValue"], [data-testid="stMetricLabel"] *,
[data-testid="stCaptionContainer"] {{ color: {c_text} !important; }}
[data-testid="stCaptionContainer"] {{ opacity: .75; }}
.stApp input, .stApp textarea,
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"],
.stApp [data-baseweb="select"] > div, [data-baseweb="popover"] ul, [data-baseweb="popover"] li {{
    background-color: {c_surface} !important; color: {c_text} !important; border-color: {c_border} !important;
}}
.stApp input::placeholder, .stApp textarea::placeholder {{ color: {c_muted} !important; }}
[data-testid="stForm"], [data-testid="stExpander"] details {{
    background-color: {c_surface} !important; border-color: {c_border} !important;
}}
[data-testid="stExpander"] summary * {{ color: {c_text} !important; }}
.stApp button[kind="secondary"], .stApp button[kind="secondaryFormSubmit"],
[data-testid="stDownloadButton"] button {{
    background-color: {c_surface} !important; color: {c_text} !important; border: 1px solid {c_border} !important;
}}
.stApp button[kind="secondary"] p:not([style]):not([class]),
.stApp button[kind="secondaryFormSubmit"] p:not([style]):not([class]),
.stApp [data-testid="stDownloadButton"] button p:not([style]):not([class]) {{ color: {c_text} !important; }}
.stApp button[kind="primary"], .stApp button[kind="primaryFormSubmit"] {{
    background-color: {c_accent} !important; border-color: {c_accent} !important; color: {c_on_accent} !important;
}}
.stApp button[kind="primary"] p:not([style]):not([class]),
.stApp button[kind="primaryFormSubmit"] p:not([style]):not([class]) {{ color: {c_on_accent} !important; }}
hr {{ border-color: {c_border} !important; }}
""")

    # 3. Menu lateral e containers nativos
    _css(f"""
.stApp [data-testid="stSidebar"] .stButton button {{
    background: transparent !important; border: none !important; justify-content: flex-start !important;
}}
.stApp [data-testid="stSidebar"] .stButton button:hover {{ background: {c_border} !important; }}
.stApp [data-testid="stSidebar"] .stButton button[kind="primary"] {{
    background: {c_accent}26 !important; border-left: 3px solid {c_accent} !important; font-weight: 700 !important;
}}
.stApp [data-testid="stSidebar"] .stButton button[kind="primary"] p:not([style]):not([class]) {{ color: {c_accent} !important; }}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{ gap: 2px; }}
.stApp [data-testid="stSidebar"] .stButton button,
.stApp [data-testid="stSidebar"] .stButton button > div,
.stApp [data-testid="stSidebar"] .stButton button span {{ justify-content: flex-start !important; text-align: left !important; }}
.stApp [data-testid="stExpander"] summary, .stApp [data-testid="stExpander"] summary:hover {{
    background-color: {c_surface} !important; color: {c_text} !important;
}}
.stApp [data-testid="stTextInputRootElement"], .stApp [data-testid="stNumberInputContainer"],
.stApp [data-testid="stDateInputField"], .stApp [data-testid="stTextAreaRootElement"],
.stApp [data-testid="stSelectbox"] [role="group"], .stApp [data-testid="stMultiSelect"] [role="group"] {{
    background-color: {c_surface} !important; border: 1px solid {c_border} !important;
}}
""")

    # 4. Banners offline/sync e componentes de entrada
    _css(f"""
.offline-banner {{
    position: fixed; bottom: 16px; left: 50%; transform: translateX(-50%); z-index: 999999;
    background: #DC2626; color: white; padding: 10px 18px; border-radius: 24px;
    font-size: 13px; font-weight: 600; box-shadow: 0 4px 16px rgba(0,0,0,0.3);
    display: none; align-items: center; gap: 8px; white-space: nowrap;
}}
.offline-banner.ativo {{ display: flex; }}
.sync-badge {{
    position: fixed; bottom: 16px; right: 16px; z-index: 999999;
    background: {c_accent}; color: {c_on_accent}; padding: 8px 14px; border-radius: 20px;
    font-size: 12px; font-weight: 700; box-shadow: 0 4px 12px rgba(0,0,0,0.2);
    display: none; align-items: center; gap: 6px;
}}
.sync-badge.ativo {{ display: flex; }}
.stApp [data-testid="stTextInputRootElement"]:focus-within,
.stApp [data-testid="stNumberInputContainer"]:focus-within,
.stApp [data-testid="stDateInputField"]:focus-within,
.stApp [data-testid="stSelectbox"] [role="group"]:focus-within {{ border-color: {c_accent} !important; }}
.stApp [data-testid="stTextInputRootElement"] button,
.stApp [data-testid="stNumberInputContainer"] button,
.stApp [data-testid="stSelectbox"] [role="group"] button,
.stApp [data-testid="stDateInputField"] input {{
    background-color: transparent !important; border: none !important; color: {c_muted} !important;
}}
.stApp [data-testid="stTextInputRootElement"] svg,
.stApp [data-testid="stNumberInputContainer"] svg,
.stApp [data-testid="stSelectbox"] svg {{ fill: {c_muted} !important; color: {c_muted} !important; }}
.stApp [data-testid="stDateInputField"] *, .stApp [data-testid="stTimeInputField"] * {{ color: {c_text} !important; }}
.stApp [data-testid="stDateInputField"] [data-placeholder],
.stApp [data-testid="stDateInputField"] [aria-valuetext="Empty"] {{ color: {c_muted} !important; }}
""")

    # 5. Alertas, usuário na sidebar, cabeçalho e KPIs
    _css(f"""
.stApp [data-testid="stAlertContainer"] * {{ color: {c_text} !important; }}
[role="listbox"], [role="listbox"] [role="option"], [data-testid="stSelectboxVirtualDropdown"] {{
    background-color: {c_surface} !important; color: {c_text} !important;
}}
[role="listbox"] [role="option"]:hover, [role="listbox"] [aria-selected="true"] {{
    background-color: {c_border} !important;
}}
.stApp [data-testid="stAlert"] svg, .stApp [data-testid="stAlert"] [data-testid="stIconMaterial"] {{
    color: {c_text} !important; fill: {c_text} !important;
}}
.sb-user {{
    background: {c_bg}; border: 1px solid {c_border}; border-radius: 10px;
    padding: 10px 12px; margin: 8px 0;
}}
.sb-user b {{ color: {c_text}; font-size: 13px; }}
.sb-user span {{ color: {c_muted} !important; font-size: 11px; }}
.pg-head {{ margin: 4px 0 14px 0; padding-bottom: 10px; border-bottom: 1px solid {c_border}; }}
.pg-head h2 {{ margin: 0; font-size: 1.6rem; color: {c_text} !important; }}
.pg-head p {{ margin: 2px 0 0 0; color: {c_muted} !important; font-size: .9rem; }}
.kpi-grid {{ display: grid; gap: 12px; margin: 6px 0 14px 0; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); }}
.kpi {{
    background: {c_surface}; border: 1px solid {c_border};
    border-left: 4px solid var(--kpi-cor, {c_accent}); border-radius: 12px; padding: 14px 16px;
}}
.kpi .kpi-rot {{ color: {c_muted} !important; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: .5px; }}
.kpi .kpi-val {{ color: {c_text} !important; font-size: 1.45rem; font-weight: 800; margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.kpi .kpi-sub {{ color: {c_muted} !important; font-size: 12px; margin-top: 2px; }}
.kpi .kpi-sub.up {{ color: {c_danger} !important; }}
.kpi .kpi-sub.down {{ color: {c_success} !important; }}
""")

    # 6. Status offline/PWA e script
    st.markdown(f"""
<div id="offline-status" class="offline-banner">
    <span class="ic">wifi_off</span> Sem conexão — Lançamentos salvos localmente
</div>
<div id="sync-status" class="sync-badge">
    <span class="ic">sync</span> Sincronizando dados pendentes...
</div>
<script>
if (!window.__offlineSyncHandler) {{
    window.__offlineSyncHandler = true;
    window.addEventListener('load', () => {{
        const offlineBanner = document.getElementById('offline-status');
        const syncBadge = document.getElementById('sync-status');

        const checkStatus = () => {{
            if (!navigator.onLine) {{
                if (offlineBanner) offlineBanner.classList.add('ativo');
            }} else {{
                if (offlineBanner) offlineBanner.classList.remove('ativo');
                const queue = JSON.parse(localStorage.getItem('kitagawa_offline_queue') || '[]');
                if (queue.length > 0) {{
                    if (syncBadge) syncBadge.classList.add('ativo');
                    setTimeout(() => {{
                        localStorage.removeItem('kitagawa_offline_queue');
                        if (syncBadge) syncBadge.classList.remove('ativo');
                    }}, 2500);
                }}
            }}
        }};
        window.addEventListener('online', checkStatus);
        window.addEventListener('offline', checkStatus);
        checkStatus();
    }});
}}
</script>
""", unsafe_allow_html=True)

    # 7. Ajuste de tabela para tema claro
    if t["mode"] == "light":
        _css("[data-testid=\"stDataFrame\"] > div { filter: invert(1) hue-rotate(180deg); }")


# ── Componentes visuais compartilhados ────────────────────────────
def icone(nome: str) -> str:
    """Ícone de traço (Material Symbols) para usar dentro de HTML."""
    return f'<span class="ic">{nome}</span>'


def cabecalho(titulo: str, subtitulo: str = "", icon: str = ""):
    sub = f"<p>{subtitulo}</p>" if subtitulo else ""
    ic = icone(icon) if icon else ""
    st.markdown(f'<div class="pg-head"><h2>{ic}{titulo}</h2>{sub}</div>', unsafe_allow_html=True)


def css_login(t: dict):
    """Fundo com degradê da marca e cartão central na tela de login."""
    destaque = rgba(t["C_ACCENT"], .18 if t["mode"] == "dark" else .22)
    _css(f"""
.stApp {{
    background:
        radial-gradient(1100px 600px at 12% -10%, {destaque}, transparent 60%),
        radial-gradient(900px 500px at 110% 110%, {destaque}, transparent 55%),
        {t['C_BG']} !important;
}}
[data-testid="stAppViewContainer"], .main, [data-testid="stHeader"] {{ background: transparent !important; }}
[data-testid="stForm"] {{
    box-shadow: 0 18px 50px rgba(0,0,0,{.45 if t['mode'] == 'dark' else .10});
    border-radius: 16px !important; padding: 8px 6px !important;
}}
.login-tag {{
    display: flex; justify-content: center; gap: 8px; flex-wrap: wrap;
    margin: -14px 0 22px 0;
}}
.login-tag span {{
    font-size: 11px; font-weight: 600; letter-spacing: .5px;
    color: {t['C_ACCENT']} !important; background: {rgba(t['C_ACCENT'], .12)};
    border: 1px solid {rgba(t['C_ACCENT'], .35)}; border-radius: 99px; padding: 3px 10px;
}}
""")


def kpis(cartoes: list):
    """Grade de cartões. Cada cartão: (rótulo, valor, subtítulo, cor, classe).
    Os três últimos são opcionais; classe "up"/"down" colore o subtítulo."""
    html = []
    for c in cartoes:
        rot = re.sub(r":material/(\w+):\s*", lambda m: icone(m.group(1)), c[0])
        val = c[1]
        sub = c[2] if len(c) > 2 and c[2] else ""
        cor = f' style="--kpi-cor:{c[3]}"' if len(c) > 3 and c[3] else ""
        cls = c[4] if len(c) > 4 and c[4] else ""
        sub_html = f'<div class="kpi-sub {cls}">{sub}</div>' if sub else ""
        html.append(
            f'<div class="kpi"{cor}><div class="kpi-rot">{rot}</div>'
            f'<div class="kpi-val">{val}</div>{sub_html}</div>'
        )
    st.markdown(f'<div class="kpi-grid">{"".join(html)}</div>', unsafe_allow_html=True)


def layout_grafico(fig, t: dict, titulo: str = "", altura: int = 340):
    """Visual padrão dos gráficos Plotly, com números no formato brasileiro."""
    fig.update_layout(
        title=dict(
            text=titulo,
            x=0,
            xanchor="left",
            font=dict(color=t["C_TEXT"], size=14, family="Montserrat, Inter, sans-serif"),
        ),
        paper_bgcolor=t["C_SURFACE"],
        plot_bgcolor=t["C_SURFACE"],
        font=dict(color=t["C_MUTED"], size=11, family="Inter, sans-serif"),
        separators=",.",
        height=altura,
        margin=dict(l=70, r=20, t=55 if titulo else 15, b=45),
        hoverlabel=dict(bgcolor=t["C_SURFACE"], font_color=t["C_TEXT"], bordercolor=t["C_BORDER"]),
        legend=dict(
            font=dict(color=t["C_TEXT"]),
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
        ),
    )
    fig.update_xaxes(gridcolor=t["C_BORDER"], zerolinecolor=t["C_BORDER"], automargin=True)
    fig.update_yaxes(gridcolor=t["C_BORDER"], zerolinecolor=t["C_BORDER"], automargin=True)
    return fig


def rgba(hex_cor: str, alfa: float) -> str:
    h = hex_cor.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alfa})"