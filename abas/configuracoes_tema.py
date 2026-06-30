# -*- coding: utf-8 -*-
"""
abas/configuracoes_tema.py
==========================
Seções de aparência do Sistema Kitagawa extraídas de configuracoes.py:
  • _TEMAS / _TEMA_CONFIG_MAP  — paletas de cor
  • _css_para_tema()           — geração do bloco CSS
  • _aplicar_tema_css()        — injeção no Streamlit
  • _secao_aparencia()         — seletor visual de tema
  • _salvar_tema_em_config()   — persiste no config.toml
  • _secao_resolucao_janela()  — resolução da janela do Launcher
  • _secao_ordem_menu()        — reordenação das abas do menu lateral
"""

import logging
import os
import streamlit as st
try:
    from utils.db import get_configuracao, set_configuracao
except ImportError:
    from db import get_configuracao, set_configuracao

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# PALETAS DE TEMA
# ─────────────────────────────────────────────────────────────────────────────

_TEMAS = {
    "🌞 Claro": {
        "--bg-primary":   "#ffffff",
        "--bg-secondary": "#eaf1fb",
        "--text-primary": "#1a2035",
        "--accent":       "#1a3a5c",
        "--accent2":      "#2e6da4",
        "--border":       "#d0d9e8",
        "--card-bg":      "#f5f8fd",
        "--table-alt":    "#eaf1fb",
        "--metric-bg":    "#f0f4fa",
    },
    "🌙 Escuro": {
        "--bg-primary":   "#0e1117",
        "--bg-secondary": "#1c2337",
        "--text-primary": "#e8edf8",
        "--accent":       "#4da6ff",
        "--accent2":      "#7ec8ff",
        "--border":       "#3a5080",
        "--card-bg":      "#1a2540",
        "--table-alt":    "#1f2d4e",
        "--metric-bg":    "#1e2d4a",
        "--btn-bg":       "#1e2d4a",
        "--btn-hover":    "#253563",
    },
    "🏭 Kitagawa Azul": {
        "--bg-primary":   "#f0f4fa",
        "--bg-secondary": "#dce8f5",
        "--text-primary": "#0d2040",
        "--accent":       "#0a2a5e",
        "--accent2":      "#1a5fa8",
        "--border":       "#b0c8e8",
        "--card-bg":      "#e5edf8",
        "--table-alt":    "#d5e5f5",
        "--metric-bg":    "#cfe0f0",
    },
    "🌿 Kitagawa Verde": {
        "--bg-primary":   "#222222",
        "--bg-secondary": "#2d2d2d",
        "--text-primary": "#eeeeea",
        "--accent":       "#8dc63f",
        "--accent2":      "#a8d95a",
        "--border":       "#596e38",
        "--card-bg":      "#292929",
        "--table-alt":    "#2e2e2e",
        "--metric-bg":    "#313825",
        "--btn-bg":       "#303030",
        "--btn-hover":    "#3a4228",
    },
    "☕ Solarized": {
        "--bg-primary":   "#fdf6e3",
        "--bg-secondary": "#eee8d5",
        "--text-primary": "#586e75",
        "--accent":       "#268bd2",
        "--accent2":      "#2aa198",
        "--border":       "#d4c9a8",
        "--card-bg":      "#f5eedb",
        "--table-alt":    "#ece5cf",
        "--metric-bg":    "#f0e8d5",
    },
    "🌊 Oceano": {
        "--bg-primary":   "#0a1628",
        "--bg-secondary": "#0f2040",
        "--text-primary": "#b8cfe8",
        "--accent":       "#00b4d8",
        "--accent2":      "#48cae4",
        "--border":       "#1a3560",
        "--card-bg":      "#0d1e38",
        "--table-alt":    "#0f2244",
        "--metric-bg":    "#0e2040",
        "--btn-bg":       "#122040",
        "--btn-hover":    "#1a2f58",
    },
    "🌅 Pôr do Sol": {
        "--bg-primary":   "#fffbf5",
        "--bg-secondary": "#fef3e2",
        "--text-primary": "#3d2b1f",
        "--accent":       "#c2440c",
        "--accent2":      "#e07a28",
        "--border":       "#f0d5b0",
        "--card-bg":      "#fef8f0",
        "--table-alt":    "#fef0dc",
        "--metric-bg":    "#feecd5",
    },
    "🖤 Midnight": {
        "--bg-primary":   "#030308",
        "--bg-secondary": "#0d0d18",
        "--text-primary": "#e2e8f0",
        "--accent":       "#7c3aed",
        "--accent2":      "#a855f7",
        "--border":       "#2d1b4e",
        "--card-bg":      "#080812",
        "--table-alt":    "#0f0f1c",
        "--metric-bg":    "#100d1f",
        "--btn-bg":       "#12101e",
        "--btn-hover":    "#1e1438",
    },
}

_CONFIG_TOML_TEMPLATE = """
[server]
address = "0.0.0.0"
port = 8501
headless = true
# enableCORS omitido — padrão true, compatível com enableXsrfProtection=true
enableXsrfProtection = true
maxUploadSize = 50
maxMessageSize = 50

[browser]
gatherUsageStats = false

[theme]
base                     = "{base}"
primaryColor             = "{primary}"
backgroundColor          = "{bg}"
secondaryBackgroundColor = "{bg2}"
textColor                = "{text}"
font                     = "sans serif"

[logger]
level = "warning"
"""

_TEMA_CONFIG_MAP = {
    "🌞 Claro":           ("light",  "#1a3a5c",  "#ffffff",  "#eaf1fb",  "#1a2035"),
    "🌙 Escuro":          ("dark",   "#4da6ff",  "#0e1117",  "#1a2035",  "#e8eaf0"),
    "🏭 Kitagawa Azul":   ("light",  "#0a2a5e",  "#f0f4fa",  "#dce8f5",  "#0d2040"),
    "🌿 Kitagawa Verde":  ("dark",   "#8dc63f",  "#2b2b2b",  "#3a3a3a",  "#f0f4e8"),
    "☕ Solarized":        ("light",  "#268bd2",  "#fdf6e3",  "#eee8d5",  "#586e75"),
    "🌊 Oceano":           ("dark",   "#00b4d8",  "#0a1628",  "#0f2040",  "#b8cfe8"),
    "🌅 Pôr do Sol":       ("light",  "#c2440c",  "#fffbf5",  "#fef3e2",  "#3d2b1f"),
    "🖤 Midnight":         ("dark",   "#7c3aed",  "#030308",  "#0d0d18",  "#e2e8f0"),
}


# ─────────────────────────────────────────────────────────────────────────────
# CSS
# ─────────────────────────────────────────────────────────────────────────────

def _css_para_tema(vars_dict: dict) -> str:
    css_vars = "\n".join(f"    {k}: {v};" for k, v in vars_dict.items())
    if os.environ.get("KITAGAWA_EXE") == "1":
        bloco_sidebar_fixa = """/* ── Impede modo mobile / colapso da sidebar no launcher (pywebview) ── */
@media (max-width: 1024px) {
    section[data-testid="stSidebar"] {
        display: flex !important;
        width: 230px !important;
        min-width: 230px !important;
        transform: none !important;
        visibility: visible !important;
    }
    .stMainBlockContainer, [data-testid="stMain"] {
        margin-left: 230px !important;
        width: calc(100% - 230px) !important;
    }
    [data-testid="collapsedControl"] { display: none !important; }
}"""
    else:
        bloco_sidebar_fixa = ""
    return f"""
<style>
:root {{
{css_vars}
}}
{bloco_sidebar_fixa}
/* ── Força sidebar sempre visível independente do tamanho da janela ── */
section[data-testid="stSidebar"] {{
    min-width: 220px !important;
    max-width: 260px !important;
}}
.stApp {{ background-color: var(--bg-primary) !important; color: var(--text-primary) !important; }}
section[data-testid="stSidebar"] {{ background-color: var(--bg-secondary) !important; }}
[data-testid="stVerticalBlock"] > div[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stExpander"],
.element-container div.stContainer {{
    background-color: var(--card-bg) !important;
    border: 1px solid var(--border) !important;
    border-radius: 6px;
}}
[data-testid="stMetric"] {{
    background-color: var(--metric-bg) !important;
    border-left: 3px solid var(--accent2) !important;
    border-radius: 4px;
    padding: 6px 10px !important;
}}
.stDataFrame thead tr th {{ background-color: var(--accent) !important; color: white !important; }}
.stDataFrame tbody tr:nth-child(even) {{ background-color: var(--table-alt) !important; }}
input, textarea, select, .stSelectbox select {{
    background-color: var(--bg-secondary) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
    border-radius: 4px;
}}
.stButton > button[kind="primary"] {{ background-color: var(--accent) !important; color: white !important; border: none !important; }}
hr {{ border-color: var(--border) !important; }}
.nav-link {{ color: var(--text-primary) !important; }}
.nav-link.active {{ background-color: var(--accent) !important; color: white !important; }}

/* ── Botões — contraste garantido em todos os temas ─────────────────────────
   Sem esse bloco, botões secundários ficam invisíveis em fundos escuros
   porque Streamlit usa rgba(38,39,48) como fundo mas sem cor de texto explícita. */
.stButton > button {{
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
}}
.stButton > button p,
.stButton > button span,
.stButton > button div[data-testid] {{
    color: var(--text-primary) !important;
}}
/* Botão secundário (padrão) */
.stButton > button:not([kind="primary"]) {{
    background-color: var(--btn-bg, var(--bg-secondary)) !important;
}}
.stButton > button:not([kind="primary"]):hover {{
    background-color: var(--btn-hover, var(--card-bg)) !important;
    border-color: var(--accent) !important;
}}
/* Botão primário */
.stButton > button[kind="primary"] {{
    background-color: var(--accent) !important;
    color: #ffffff !important;
    border: none !important;
}}
.stButton > button[kind="primary"] p,
.stButton > button[kind="primary"] span {{
    color: #ffffff !important;
}}
/* Popover trigger button */
.stPopover .stButton > button {{
    background-color: var(--btn-bg, var(--bg-secondary)) !important;
    color: var(--text-primary) !important;
}}

/* ── Texto: garante legibilidade em temas escuros ─────────────────────────────
   Streamlit aplica cores de texto do config.toml (tema light/dark base).
   Quando o CSS muda o fundo para escuro em tempo real, os textos nativos
   ficam invisíveis. Os seletores abaixo forçam var(--text-primary) em todos
   os elementos de texto que o Streamlit renderiza como componentes próprios. */

/* Texto genérico */
.stApp p, .stApp span, .stApp label, .stApp small,
.stApp li, .stApp h1, .stApp h2, .stApp h3,
.stApp h4, .stApp h5, .stApp h6 {{
    color: var(--text-primary) !important;
}}
/* caption / subheader */
[data-testid="stCaptionContainer"] p,
[data-testid="stCaptionContainer"] span,
.stCaption, .stCaption p {{
    color: var(--text-primary) !important;
    opacity: 0.82;
}}
/* labels de widgets */
[data-testid="stWidgetLabel"] p,
[data-testid="stWidgetLabel"] span,
.stSelectbox label p, .stNumberInput label p,
.stRadio label span, .stCheckbox label span,
.stSlider label p, .stTextInput label p {{
    color: var(--text-primary) !important;
}}
/* expander header */
[data-testid="stExpander"] summary span,
details > summary span {{
    color: var(--text-primary) !important;
}}
/* alert / info / warning / success */
[data-testid="stAlert"] {{
    background-color: var(--card-bg) !important;
    border-color: var(--border) !important;
}}
[data-testid="stAlert"] p, [data-testid="stAlert"] span {{
    color: var(--text-primary) !important;
}}
/* divider */
[data-testid="stDivider"] {{ border-color: var(--border) !important; }}
/* markdown containers */
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] span,
[data-testid="stMarkdownContainer"] li {{
    color: var(--text-primary) !important;
}}
/* ── Abas mestres (nível raiz — estilo bloco preenchido) ─────────────────── */
[data-testid="stTabs"] button[role="tab"] {{
    color: var(--text-primary) !important;
    font-weight: 600;
    font-size: 0.88rem;
    padding: 7px 18px !important;
    border-radius: 6px 6px 0 0 !important;
    background: var(--btn-bg, var(--bg-secondary)) !important;
    border: 1px solid var(--border) !important;
    border-bottom: 3px solid transparent !important;
    margin-right: 2px;
    transition: background 0.15s, color 0.15s, border-color 0.15s;
}}
[data-testid="stTabs"] button[role="tab"]:hover {{
    background: var(--card-bg) !important;
    color: var(--accent) !important;
}}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
    background: var(--accent) !important;
    color: #ffffff !important;
    border-color: var(--accent) !important;
    border-bottom-color: var(--accent) !important;
}}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] p,
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] span {{
    color: #ffffff !important;
}}
/* ── Sub-abas (dentro de tabpanel — underline sutil) ─────────────────────── */
[role="tabpanel"] [data-testid="stTabs"] button[role="tab"] {{
    font-weight: 400;
    font-size: 0.84rem;
    padding: 5px 12px !important;
    background: transparent !important;
    border: none !important;
    border-bottom: 2px solid transparent !important;
    border-radius: 0 !important;
    color: var(--text-primary) !important;
    opacity: 0.75;
    margin-right: 0;
    transition: opacity 0.12s, border-color 0.12s, color 0.12s;
}}
[role="tabpanel"] [data-testid="stTabs"] button[role="tab"]:hover {{
    opacity: 1;
    color: var(--accent) !important;
    background: transparent !important;
    border-bottom-color: var(--accent2, var(--accent)) !important;
}}
[role="tabpanel"] [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
    background: transparent !important;
    color: var(--accent) !important;
    border-bottom: 2px solid var(--accent) !important;
    opacity: 1;
    font-weight: 600;
}}
[role="tabpanel"] [data-testid="stTabs"] button[role="tab"][aria-selected="true"] p,
[role="tabpanel"] [data-testid="stTabs"] button[role="tab"][aria-selected="true"] span {{
    color: var(--accent) !important;
}}
/* Remove indicador padrão do BaseWeb (barra inferior animada) */
[data-baseweb="tab-highlight"] {{ display: none !important; }}
[data-baseweb="tab-border"] {{ background: var(--border) !important; }}
/* inputs */
[data-baseweb="input"] input,
[data-baseweb="textarea"] textarea {{
    color: var(--text-primary) !important;
    background-color: var(--bg-secondary) !important;
}}
/* selectbox / multiselect displayed value */
[data-testid="stSelectbox"] div[data-baseweb="select"] span,
[data-testid="stMultiSelect"] div[data-baseweb="select"] span {{
    color: var(--text-primary) !important;
}}

/* ── Métricas (st.metric) ──────────────────────────────────────────────────── */
[data-testid="stMetricValue"] {{
    color: var(--text-primary) !important;
}}
[data-testid="stMetricLabel"] {{
    color: var(--text-primary) !important;
    opacity: 0.82;
}}
[data-testid="stMetricDelta"] {{
    /* mantém cor semântica (verde/vermelho) mas força legibilidade */
    filter: brightness(1.3);
}}

/* ── Cards e containers de conteúdo ─────────────────────────────────────────
   Garante que divs inline com background claro (#f8f9fb etc.) fiquem visíveis
   em temas escuros quando usam CSS variables via var(). */
[data-testid="stVerticalBlockBorderWrapper"] {{
    background-color: var(--card-bg) !important;
    border-color: var(--border) !important;
}}
/* Inputs de número e texto — fundo adaptativo */
[data-baseweb="input"],
[data-baseweb="textarea"],
[data-baseweb="select"] {{
    background-color: var(--bg-secondary) !important;
    border-color: var(--border) !important;
}}
[data-baseweb="input"] input,
[data-baseweb="textarea"] textarea {{
    color: var(--text-primary) !important;
    background-color: var(--bg-secondary) !important;
}}
/* Placeholder */
[data-baseweb="input"] input::placeholder,
[data-baseweb="textarea"] textarea::placeholder {{
    color: var(--text-primary) !important;
    opacity: 0.45;
}}
/* Select aberto (dropdown) */
[data-baseweb="popover"] [role="option"] {{
    background-color: var(--bg-secondary) !important;
    color: var(--text-primary) !important;
}}
[data-baseweb="popover"] [role="option"]:hover,
[data-baseweb="popover"] [aria-selected="true"] {{
    background-color: var(--card-bg) !important;
    color: var(--accent) !important;
}}
/* Número input setas */
[data-baseweb="input"] button {{
    color: var(--text-primary) !important;
    background-color: transparent !important;
}}
/* Checkboxes e radio */
[data-testid="stCheckbox"] span,
[data-testid="stRadio"] span {{
    color: var(--text-primary) !important;
}}
/* Slider */
[data-testid="stSlider"] div[data-baseweb="slider"] [role="slider"] {{
    background-color: var(--accent) !important;
}}

/* ── Divs com cor inline hardcoded (fallback de legibilidade) ────────────────
   O fallback garante legibilidade quando código legado usa color:#444/#555/#666
   que ficam invisíveis em fundos escuros. */
.stApp div, .stApp section {{
    /* Não força cor em divs de layout — apenas herda do ancestor */
    /* Elementos com cor inline explícita são cobertos pelos seletores acima */
}}

/* ── Sidebar texto e links ───────────────────────────────────────────────── */
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] a {{
    color: var(--text-primary) !important;
}}

/* ── Sidebar scrollbar sempre visível e mais grossa ── */
section[data-testid="stSidebar"] > div:first-child {{
    overflow-y: scroll !important;
    scrollbar-width: thick;
    scrollbar-color: #94a3b8 transparent;
}}
section[data-testid="stSidebar"] > div:first-child::-webkit-scrollbar {{
    width: 8px;
    display: block !important;
}}
section[data-testid="stSidebar"] > div:first-child::-webkit-scrollbar-track {{
    background: rgba(0,0,0,0.05);
    border-radius: 4px;
}}
section[data-testid="stSidebar"] > div:first-child::-webkit-scrollbar-thumb {{
    background: #94a3b8;
    border-radius: 4px;
    min-height: 40px;
}}
section[data-testid="stSidebar"] > div:first-child::-webkit-scrollbar-thumb:hover {{
    background: #64748b;
}}
</style>
"""


def _aplicar_tema_css() -> None:
    """Injeta o CSS do tema selecionado. Chame uma vez por página."""
    tema_atual = st.session_state.get("_tema_kitagawa", "🌞 Claro")
    if tema_atual in _TEMAS:
        st.markdown(_css_para_tema(_TEMAS[tema_atual]), unsafe_allow_html=True)


def _salvar_tema_em_config(tema: str) -> None:
    """Escreve o config.toml com as cores do tema selecionado."""
    if tema not in _TEMA_CONFIG_MAP:
        st.error(f"Tema '{tema}' não encontrado.")
        return
    base, primary, bg, bg2, text = _TEMA_CONFIG_MAP[tema]
    conteudo = _CONFIG_TOML_TEMPLATE.format(
        base=base, primary=primary, bg=bg, bg2=bg2, text=text
    ).strip()
    try:
        from config import Config as _Cfg
        streamlit_dir = _Cfg.paths.ROOT_DIR / ".streamlit"
        streamlit_dir.mkdir(exist_ok=True)
        config_path = streamlit_dir / "config.toml"
        config_path.write_text(conteudo + "\n", encoding="utf-8")
        st.success(f"✅ Tema **{tema}** salvo em `.streamlit/config.toml`! "
                   "O Streamlit aplicará na próxima recarga.")
        logger.info("Tema '%s' salvo em config.toml", tema)
    except Exception as e:
        st.error(f"❌ Erro ao salvar config.toml: {e}")
        logger.error("_salvar_tema_em_config: %s", e)


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO: APARÊNCIA
# ─────────────────────────────────────────────────────────────────────────────

def _secao_aparencia() -> None:
    """Seletor visual de tema dentro de aba_configuracoes."""
    with st.container(border=True):
        st.markdown("### 🎨 Aparência e Tema")

        tema_atual = st.session_state.get("_tema_kitagawa", "🌞 Claro")
        opcoes = list(_TEMAS.keys())

        _ROW = 4  # temas por linha
        for _row_start in range(0, len(opcoes), _ROW):
            _row_temas = opcoes[_row_start:_row_start + _ROW]
            cols = st.columns(_ROW)
            for i, (col, tema) in enumerate(zip(cols, _row_temas)):
                _idx = _row_start + i
                with col:
                    vars_t = _TEMAS[tema]
                    bg   = vars_t["--bg-primary"]
                    acc  = vars_t["--accent"]
                    text = vars_t["--text-primary"]
                    ativo = "border: 3px solid #e74c3c;" if tema == tema_atual else "border: 1px solid #ccc;"
                    st.markdown(f"""
                    <div style="{ativo} border-radius:8px; padding:10px; text-align:center;
                        background:{bg}; cursor:pointer; margin-bottom:4px;">
                        <div style="font-size:20px;">{tema.split()[0]}</div>
                        <div style="color:{text}; font-size:10px; font-weight:bold; margin-top:2px;">{tema[2:]}</div>
                        <div style="display:flex; gap:3px; justify-content:center; margin-top:5px;">
                            <div style="width:14px;height:14px;border-radius:50%;background:{bg};border:1px solid #999"></div>
                            <div style="width:14px;height:14px;border-radius:50%;background:{acc}"></div>
                            <div style="width:14px;height:14px;border-radius:50%;background:{vars_t['--bg-secondary']}"></div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
                    if st.button("Selecionar", key=f"btn_tema_{_idx}", use_container_width=True):
                        st.session_state["_tema_kitagawa"] = tema
                        st.session_state["_tema_auto"] = False
                        st.rerun()

        st.divider()
        # ── Indicador de modo automático ───────────────────────────────────
        _is_auto = st.session_state.get("_tema_auto", True)
        if _is_auto:
            try:
                from datetime import datetime as _dta
                _h = _dta.now().hour
                _periodo = "noturno 🌙 (18h–6h)" if (_h >= 18 or _h < 6) else "diurno 🌞 (6h–18h)"
                st.caption(
                    f"🤖 **Modo automático ativo** — tema definido pelo horário {_periodo}. "
                    "Selecione um tema acima para fixar manualmente."
                )
            except Exception:
                pass
        else:
            st.caption("✋ **Tema fixado manualmente.** O dark mode automático está pausado para esta sessão.")
        st.caption("💡 O tema é aplicado em tempo real via CSS. "
                   "Para tornar permanente, salve no arquivo de configuração.")
        col_save, col_info = st.columns([1, 2])
        with col_save:
            if st.button("💾 Salvar tema como padrão", use_container_width=True):
                _salvar_tema_em_config(st.session_state.get("_tema_kitagawa", "🌞 Claro"))
        with col_info:
            st.info("Ao salvar, o `.streamlit/config.toml` é atualizado. "
                    "O Streamlit aplica o novo tema automaticamente no próximo rerun.")


# ─────────────────────────────────────────────────────────────────────────────
# ESTILOS DE MENU
# ─────────────────────────────────────────────────────────────────────────────

_ESTILOS_MENU: dict[str, dict] = {
    "01 | Clean Moderno": {
        "desc": "Design leve, ícones lineares com destaque em azul.",
        "preview_bg": "#ffffff",
        "preview_ativo_bg": "#e8f0fe",
        "preview_ativo_border": "#1a3a5c",
        "preview_ativo_color": "#1a3a5c",
        "preview_inativo_color": "#555",
        "preview_sidebar_bg": "#f8f9fb",
        "css": """
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"] {
    background: transparent !important; border: none !important;
    border-radius: 6px !important; padding: 5px 10px 5px 14px !important;
    font-size: 13px !important; color: var(--text-primary) !important;
    text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"]:hover {
    background: rgba(26,58,92,0.08) !important; color: var(--accent) !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] {
    background: rgba(26,58,92,0.10) !important; border: none !important;
    border-left: 3px solid var(--accent) !important;
    border-radius: 0 6px 6px 0 !important; color: var(--accent) !important;
    font-weight: 600 !important; text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] p,
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] span {
    color: var(--accent) !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"]:has(.cat-hdr)
  ~ [data-testid="stButton"] button[data-testid="baseButton-secondary"] {
    background: rgba(0,0,0,0.05) !important; color: rgba(50,50,50,0.85) !important;
}
""",
    },
    "02 | Escuro Profissional": {
        "desc": "Moderno e elegante, ideal para uso prolongado e foco.",
        "preview_bg": "#111827",
        "preview_ativo_bg": "rgba(59,130,246,0.25)",
        "preview_ativo_border": "#60a5fa",
        "preview_ativo_color": "#93c5fd",
        "preview_inativo_color": "#d1d5db",
        "preview_sidebar_bg": "#111827",
        "css": """
section[data-testid="stSidebar"] {
    background: #111827 !important;
}
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] small {
    color: #d1d5db !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"] {
    background: rgba(255,255,255,0.03) !important; border: none !important;
    border-radius: 6px !important; color: #d1d5db !important;
    padding: 5px 10px 5px 14px !important; font-size: 13px !important;
    text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"]:hover {
    background: rgba(255,255,255,0.10) !important; color: #ffffff !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] {
    background: rgba(59,130,246,0.20) !important; border: none !important;
    border-left: 3px solid #60a5fa !important;
    border-radius: 0 6px 6px 0 !important; color: #93c5fd !important;
    font-weight: 600 !important; text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] p,
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] span {
    color: #93c5fd !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"]:has(.cat-hdr)
  ~ [data-testid="stButton"] button[data-testid="baseButton-secondary"] {
    background: rgba(255,255,255,0.06) !important; color: #9ca3af !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"]:has(.cat-hdr)
  ~ [data-testid="stButton"] button[data-testid="baseButton-secondary"]:hover {
    background: rgba(255,255,255,0.11) !important; color: #e5e7eb !important;
}
""",
    },
    "03 | Suave & Amigável": {
        "desc": "Cores suaves e cantos arredondados para leveza.",
        "preview_bg": "#f9fafb",
        "preview_ativo_bg": "#e8f5e9",
        "preview_ativo_border": "#81c784",
        "preview_ativo_color": "#1b5e20",
        "preview_inativo_color": "#4a5568",
        "preview_sidebar_bg": "#f9fafb",
        "css": """
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"] {
    background: transparent !important; border: none !important;
    border-radius: 14px !important; padding: 7px 12px 7px 16px !important;
    font-size: 13.5px !important; color: var(--text-primary) !important;
    text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"]:hover {
    background: #e8f5e9 !important; color: #2e7d32 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] {
    background: #e8f5e9 !important; border: 2px solid #81c784 !important;
    border-radius: 14px !important; color: #1b5e20 !important;
    font-weight: 600 !important; text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] p,
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] span {
    color: #1b5e20 !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"]:has(.cat-hdr)
  ~ [data-testid="stButton"] button[data-testid="baseButton-secondary"] {
    background: #f1f8e9 !important; color: #558b2f !important;
    border-radius: 12px !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"]:has(.cat-hdr)
  ~ [data-testid="stButton"] button[data-testid="baseButton-secondary"]:hover {
    background: #dcedc8 !important;
}
""",
    },
    "04 | Gradiente & Marca": {
        "desc": "Visual moderno com gradiente e identidade forte.",
        "preview_bg": "#0a1628",
        "preview_ativo_bg": "linear-gradient(90deg,#00b4d8,#0077b6)",
        "preview_ativo_border": "#00b4d8",
        "preview_ativo_color": "#ffffff",
        "preview_inativo_color": "#b8cfe8",
        "preview_sidebar_bg": "#0a1628",
        "css": """
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0a1628 0%, #0d2040 60%, #112255 100%) !important;
}
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] small {
    color: #b8cfe8 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"] {
    background: transparent !important; border: none !important;
    border-radius: 6px !important; color: #b8cfe8 !important;
    padding: 5px 10px 5px 14px !important; font-size: 13px !important;
    text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"]:hover {
    background: rgba(0,180,216,0.15) !important; color: #00d4f7 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] {
    background: linear-gradient(90deg, #00b4d8 0%, #0077b6 100%) !important;
    border: none !important; border-radius: 6px !important;
    color: #ffffff !important; font-weight: 600 !important;
    text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] p,
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] span {
    color: #ffffff !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"]:has(.cat-hdr)
  ~ [data-testid="stButton"] button[data-testid="baseButton-secondary"] {
    background: rgba(0,180,216,0.08) !important; color: #7ec8d8 !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"]:has(.cat-hdr)
  ~ [data-testid="stButton"] button[data-testid="baseButton-secondary"]:hover {
    background: rgba(0,180,216,0.15) !important; color: #b8cfe8 !important;
}
""",
    },
    "05 | Ícones & Cores": {
        "desc": "Ícones coloridos para fácil identificação dos módulos.",
        "preview_bg": "#ffffff",
        "preview_ativo_bg": "rgba(26,58,92,0.07)",
        "preview_ativo_border": "#1a3a5c",
        "preview_ativo_color": "#1a3a5c",
        "preview_inativo_color": "#555",
        "preview_sidebar_bg": "#f8f9fb",
        "css": """
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"] {
    background: transparent !important; border: none !important;
    border-left: 3px solid transparent !important;
    border-radius: 0 6px 6px 0 !important; padding: 5px 10px 5px 12px !important;
    font-size: 13px !important; color: var(--text-primary) !important;
    text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"]:hover {
    background: rgba(0,0,0,0.04) !important;
    border-left-color: var(--accent) !important; color: var(--accent) !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] {
    background: rgba(26,58,92,0.07) !important; border: none !important;
    border-left: 4px solid var(--accent) !important;
    border-radius: 0 6px 6px 0 !important; color: var(--accent) !important;
    font-weight: 600 !important; text-align: left !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] p,
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] span {
    color: var(--accent) !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"]:has(.cat-hdr)
  ~ [data-testid="stButton"] button[data-testid="baseButton-secondary"] {
    border-left: none !important; border-radius: 5px !important;
    background: rgba(0,0,0,0.05) !important;
}
""",
    },
    "06 | Compacto Minimalista": {
        "desc": "Mais espaço para o conteúdo, ícones compactos e limpos.",
        "preview_bg": "#f8f9fb",
        "preview_ativo_bg": "#1a3a5c",
        "preview_ativo_border": "#1a3a5c",
        "preview_ativo_color": "#ffffff",
        "preview_inativo_color": "#555",
        "preview_sidebar_bg": "#f8f9fb",
        "css": """
section[data-testid="stSidebar"] {
    min-width: 72px !important; max-width: 72px !important; width: 72px !important;
}
.stMainBlockContainer, [data-testid="stMain"] {
    margin-left: 72px !important; width: calc(100% - 72px) !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"],
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] {
    width: 50px !important; min-height: 40px !important; max-width: 50px !important;
    padding: 6px 2px !important; border-radius: 10px !important;
    overflow: hidden !important; white-space: nowrap !important;
    text-align: center !important; min-height: 0 !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"] p,
section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"] span,
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] p,
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] span {
    max-width: 22px !important; overflow: hidden !important;
    white-space: nowrap !important; font-size: 17px !important;
    line-height: 1.3 !important; display: block !important; margin: 0 auto !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] {
    background: var(--accent) !important; border: none !important;
}
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] p,
section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] span {
    color: #ffffff !important;
}
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
section[data-testid="stSidebar"] .stCaption,
section[data-testid="stSidebar"] hr {
    display: none !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"]:has(.cat-hdr)
  ~ [data-testid="stButton"] button[data-testid="baseButton-secondary"] {
    background: transparent !important; font-size: 12px !important;
    text-transform: none !important; letter-spacing: 0 !important;
    color: var(--text-primary) !important;
}
""",
    },
}


_ESTILO_IMGS = {
    "01 | Clean Moderno":        "01_clean_moderno.png",
    "02 | Escuro Profissional":  "02_escuro_profissional.png",
    "03 | Suave & Amigável":     "03_suave_amigavel.png",
    "04 | Gradiente & Marca":    "04_gradiente_marca.png",
    "05 | Ícones & Cores":       "05_icones_cores.png",
    "06 | Compacto Minimalista": "06_compacto_minimalista.png",
}

_IMG_B64_CACHE: dict[str, str] = {}


def _img_b64(filename: str) -> str:
    """Carrega a imagem de preview como base64 (cacheado em memória)."""
    if filename in _IMG_B64_CACHE:
        return _IMG_B64_CACHE[filename]
    from pathlib import Path
    import base64
    img_path = Path(__file__).parent.parent / "static" / "menu_estilos" / filename
    try:
        _IMG_B64_CACHE[filename] = base64.b64encode(img_path.read_bytes()).decode()
    except Exception:
        _IMG_B64_CACHE[filename] = ""
    return _IMG_B64_CACHE[filename]


def _css_estilo_menu(estilo: str) -> str:
    """Retorna o CSS do estilo de menu, com especificidade elevada via :is(html).

    O prefixo ':is(html)' adiciona um nível de especificidade a cada seletor,
    garantindo que o CSS do estilo de menu vence qualquer !important do tema
    ou do CSS hardcoded do app.py, independente da ordem de injeção no DOM.
    """
    import re
    css = _ESTILOS_MENU.get(estilo, {}).get("css", "")
    if not css:
        return ""
    # Boost: adiciona ':is(html) ' no início de cada linha de seletor
    css = re.sub(r"(?m)^(section\[)", r":is(html) \1", css)
    css = re.sub(r"(?m)^(\.stMainBlockContainer)", r":is(html) \1", css)
    css = re.sub(r"(?m)^(\[data-testid=\"stMain\"\])", r":is(html) \1", css)
    return css


def _secao_estilo_menu() -> None:
    """Seletor visual de estilo do menu lateral com previews reais."""
    with st.container(border=True):
        st.markdown("### 🖌️ Estilo do Menu Lateral")
        st.caption("Escolha como os itens de navegação aparecem na barra lateral.")

        estilo_atual = st.session_state.get("_estilo_menu", "01 | Clean Moderno")
        estilos = list(_ESTILOS_MENU.keys())

        _ROW = 3
        for row_start in range(0, len(estilos), _ROW):
            row_estilos = estilos[row_start:row_start + _ROW]
            cols = st.columns(_ROW)
            for col, estilo in zip(cols, row_estilos):
                info = _ESTILOS_MENU[estilo]
                ativo = estilo == estilo_atual
                borda_cor = "#e74c3c" if ativo else "#ddd"
                borda_w = "3px" if ativo else "1px"
                b64 = _img_b64(_ESTILO_IMGS.get(estilo, ""))
                img_html = (
                    f'<img src="data:image/png;base64,{b64}"'
                    f' style="width:100%;display:block;">'
                    if b64 else
                    f'<div style="padding:20px;text-align:center;font-size:11px;">{estilo}</div>'
                )
                with col:
                    st.markdown(
                        f'<div style="border:{borda_w} solid {borda_cor};'
                        f'border-radius:10px;overflow:hidden;margin-bottom:6px;">'
                        f'<div style="max-height:290px;overflow:hidden;">{img_html}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    label = "✅ Ativo" if ativo else "Selecionar"
                    if st.button(label, key=f"btn_estilo_{estilo}", use_container_width=True,
                                 type="primary" if ativo else "secondary"):
                        if not ativo:
                            st.session_state["_estilo_menu"] = estilo
                            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO: RESOLUÇÃO DA JANELA
# ─────────────────────────────────────────────────────────────────────────────

def _secao_resolucao_janela() -> None:
    """Seção para configurar a resolução da janela do Launcher."""
    RESOLUCOES = {
        "📱 Compacto  — 1024 × 640":  (1024,  640),
        "🖥️ Padrão    — 1280 × 800":  (1280,  800),
        "🖥️ HD        — 1366 × 768":  (1366,  768),
        "🖥️ HD+       — 1440 × 900":  (1440,  900),
        "🖥️ Full HD   — 1920 × 1080": (1920, 1080),
        "🖥️ Full HD+  — 1920 × 1200": (1920, 1200),
        "🖥️ 2K        — 2560 × 1440": (2560, 1440),
        "⚙️ Personalizado":            None,
    }
    LABELS = list(RESOLUCOES.keys())

    with st.container(border=True):
        st.markdown("### 🖥️ Resolução da Janela")
        st.caption("Define o tamanho inicial da janela ao abrir via `KITAGAWA.exe`. "
                   "Só tem efeito no Launcher — não afeta o acesso pelo navegador.")

        try:
            largura_salva = int(get_configuracao("janela_largura", 1280) or 1280)
            altura_salva  = int(get_configuracao("janela_altura",   800) or 800)
        except (TypeError, ValueError):
            largura_salva, altura_salva = 1280, 800

        idx_atual = 1
        for i, lbl in enumerate(LABELS):
            dims = RESOLUCOES[lbl]
            if dims and dims == (largura_salva, altura_salva):
                idx_atual = i
                break

        opcao = st.selectbox("Resolução da janela", LABELS, index=idx_atual, key="cfg_resolucao_sel")
        dims_sel = RESOLUCOES[opcao]

        if dims_sel is None:
            c1, c2 = st.columns(2)
            with c1:
                largura_sel = int(st.number_input("Largura (px)", min_value=800, max_value=3840,
                                                  value=largura_salva, step=10, key="cfg_jan_larg"))
            with c2:
                altura_sel = int(st.number_input("Altura (px)", min_value=600, max_value=2160,
                                                 value=altura_salva, step=10, key="cfg_jan_alt"))
        else:
            largura_sel, altura_sel = dims_sel
            st.info(f"📐 **{largura_sel} × {altura_sel} px**", icon=None)

        if st.button("💾 Salvar e aplicar agora", use_container_width=True,
                     key="btn_salvar_resolucao", type="primary"):
            ok1 = set_configuracao("janela_largura", str(largura_sel))
            ok2 = set_configuracao("janela_altura",  str(altura_sel))

            if ok1 and ok2:
                st.success(
                    f"✅ Resolução salva: **{largura_sel} × {altura_sel} px**. "
                    "A janela será redimensionada imediatamente."
                )
                # ─────────────────────────────────────────────────────────────
                # Executa o resize via pywebview.api.redimensionar().
                #
                # Por que st.components.v1.html + parent.pywebview:
                #   • st.markdown(<script>) é SANITIZADO pelo Streamlit → não executa
                #   • st.components.v1.html() renderiza um iframe REAL com JS próprio
                #   • O iframe do Streamlit está dentro da webview do pywebview,
                #     então parent == o window do pywebview onde pywebview.api existe
                # ─────────────────────────────────────────────────────────────
                import streamlit.components.v1 as _stc
                _stc.html(
                    f"""
                    <script>
                    (function() {{
                        try {{
                            // Tenta via api exposta pelo pywebview (executável)
                            if (window.parent && window.parent.pywebview && window.parent.pywebview.api) {{
                                window.parent.pywebview.api.redimensionar({largura_sel}, {altura_sel})
                                    .then(function(r) {{
                                        console.log('resize:', r);
                                    }}).catch(function(e) {{
                                        console.warn('resize error:', e);
                                    }});
                            }}
                        }} catch(e) {{
                            console.warn('resize: fora do launcher', e);
                        }}
                    }})();
                    </script>
                    """,
                    height=0,
                )

                # Fallback direto: escreve no launcher.cfg via Python
                # (garante que na próxima abertura a resolução já estará correta
                #  mesmo que o resize imediato falhe por qualquer razão)
                try:
                    import json as _json, pathlib as _pl
                    _cfg_paths = [
                        _pl.Path("launcher.cfg"),
                        _pl.Path(__file__).parent / "launcher.cfg",
                    ]
                    for _cp in _cfg_paths:
                        if _cp.exists():
                            _cfg_data = _json.loads(_cp.read_text(encoding="utf-8"))
                            _cfg_data["largura"] = largura_sel
                            _cfg_data["altura"]  = altura_sel
                            _cp.write_text(
                                _json.dumps(_cfg_data, indent=2, ensure_ascii=False),
                                encoding="utf-8",
                            )
                            break
                except Exception:
                    pass
            else:
                st.error("❌ Erro ao salvar. Verifique os logs.")


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO: ORDEM DO MENU
# ─────────────────────────────────────────────────────────────────────────────

_EMOJI_MENU: dict[str, str] = {
    "Início": "🏠", "Registrar Ponto": "✏️", "QR Ponto": "📱",
    "Escala": "📋", "Funcionários": "👥", "Dashboard": "📊",
    "Alertas": "🔔", "Relatórios de Ponto": "📄", "Absenteísmo": "📉",
    "Pagamentos e Trabalhistas": "💰", "Fechamento de Mês": "📅",
    "Produtividade": "📈", "Banco de Horas": "🏦",
    "Férias": "☀️", "Atestados": "❤️", "Ocorrências": "⚠️",
    "Período Operacional": "🗓️", "WhatsApp": "💬",
    "Feriados": "🎉", "Configurações": "⚙️",
    "Auditoria": "🛡️", "Ajuda": "📖",
}

_CSS_MENU_ORDEM = """
<style>
.mord-row { display:flex; align-items:center; gap:10px; padding:9px 14px;
    border-radius:10px; margin-bottom:4px; border:1px solid rgba(128,128,128,0.15);
    background:var(--background-color,#fff); transition:box-shadow 0.15s; }
.mord-row:hover { box-shadow:0 2px 10px rgba(0,0,0,0.08); }
.mord-row-fixed { background:rgba(128,128,128,0.06)!important; border-style:dashed!important; }
.mord-pos { min-width:26px; height:26px; border-radius:6px;
    background:linear-gradient(135deg,#1d74e7,#0c52b8); color:#fff;
    font-size:11px; font-weight:700; display:flex; align-items:center;
    justify-content:center; flex-shrink:0; }
.mord-pos-fixed { background:linear-gradient(135deg,#94a3b8,#64748b)!important; }
.mord-emoji { font-size:1.15rem; width:26px; text-align:center; flex-shrink:0; }
.mord-nome { flex:1; font-size:0.88rem; font-weight:500;
    color:var(--text-color,#31333f); white-space:nowrap;
    overflow:hidden; text-overflow:ellipsis; }
.mord-nome-fixed { color:#94a3b8!important; }
.mord-handle { color:#cbd5e1; font-size:0.9rem; flex-shrink:0; cursor:default; letter-spacing:-2px; }
.mord-lock { font-size:0.8rem; color:#94a3b8; flex-shrink:0; }
.mord-sep { display:flex; align-items:center; gap:8px; margin:10px 0 6px; }
.mord-sep-line { flex:1; height:1px; background:rgba(128,128,128,0.18); }
.mord-sep-label { font-size:10px; font-weight:700; letter-spacing:0.8px;
    text-transform:uppercase; color:#94a3b8; white-space:nowrap; }
.mord-action-bar { margin-top:14px; padding:12px 14px; border-radius:10px;
    background:rgba(29,116,231,0.06); border:1px solid rgba(29,116,231,0.15);
    display:flex; align-items:center; gap:8px; font-size:0.82rem; color:#64748b; }

/* ── Barra lateral do Streamlit — scrollbar sempre visível e grossa ── */
section[data-testid="stSidebar"] > div:first-child {
    overflow-y: scroll !important;
    scrollbar-width: thick;          /* Firefox */
    scrollbar-color: #94a3b8 transparent;
}
section[data-testid="stSidebar"] > div:first-child::-webkit-scrollbar {
    width: 8px;
    display: block !important;
}
section[data-testid="stSidebar"] > div:first-child::-webkit-scrollbar-track {
    background: rgba(0,0,0,0.05);
    border-radius: 4px;
}
section[data-testid="stSidebar"] > div:first-child::-webkit-scrollbar-thumb {
    background: #94a3b8;
    border-radius: 4px;
    min-height: 40px;
}
section[data-testid="stSidebar"] > div:first-child::-webkit-scrollbar-thumb:hover {
    background: #64748b;
}
</style>
"""


def _secao_ordem_menu() -> None:
    """Permite ao gestor reordenar as abas do menu lateral com botões ↑/↓."""

    def _row_html(pos: str, nome: str, fixo: bool = False) -> str:
        emoji  = _EMOJI_MENU.get(nome, "▪️")
        cls_r  = "mord-row mord-row-fixed" if fixo else "mord-row"
        cls_p  = "mord-pos mord-pos-fixed" if fixo else "mord-pos"
        cls_n  = "mord-nome mord-nome-fixed" if fixo else "mord-nome"
        dir_   = '<span class="mord-lock">🔒</span>' if fixo else '<span class="mord-handle">⋮⋮</span>'
        return (f"<div class='{cls_r}'><div class='{cls_p}'>{pos}</div>"
                f"<span class='mord-emoji'>{emoji}</span>"
                f"<span class='{cls_n}'>{nome}</span>{dir_}</div>")

    def _sep(label: str) -> None:
        st.markdown(
            f"<div class='mord-sep'><div class='mord-sep-line'></div>"
            f"<span class='mord-sep-label'>{label}</span>"
            f"<div class='mord-sep-line'></div></div>",
            unsafe_allow_html=True,
        )

    with st.expander("📋 Ordem do Menu Lateral", expanded=False):
        try:
            from utils.menu_config import (
                carregar_ordem_menu, salvar_ordem_menu,
                resetar_ordem_menu, ABAS_FIXAS, ABAS_SEMPRE_FINAL,
            )
        except ImportError:
            st.warning("⚠️ Módulo menu_config não encontrado.")
            return

        st.markdown(_CSS_MENU_ORDEM, unsafe_allow_html=True)

        if "menu_ordem_edicao" not in st.session_state:
            st.session_state.menu_ordem_edicao = carregar_ordem_menu()

        ordem: list[str] = st.session_state.menu_ordem_edicao
        moveis       = [n for n in ordem if n not in ABAS_FIXAS and n not in ABAS_SEMPRE_FINAL]
        fixas_inicio = [n for n in ordem if n == "Início"]
        fixas_final  = [n for n in ordem if n in ABAS_SEMPRE_FINAL]

        for bloco, label, btn_label in [
            (fixas_inicio, "Fixas — sempre no topo", "🔝"),
            (None, None, None),
            (fixas_final, "Fixas — sempre no final", "🔚"),
        ]:
            if bloco is None:
                # abas móveis
                if moveis:
                    _sep(f"Personalizáveis — {len(moveis)} abas")
                    for i, nome in enumerate(moveis):
                        col_card, col_up, col_dn = st.columns([6, 0.55, 0.55])
                        with col_card:
                            st.markdown(_row_html(str(i + 1), nome), unsafe_allow_html=True)
                        with col_up:
                            if st.button("↑", key=f"_menu_up_{nome}", disabled=(i == 0),
                                         use_container_width=True, help="Mover para cima"):
                                ia, ib = ordem.index(nome), ordem.index(moveis[i - 1])
                                ordem[ia], ordem[ib] = ordem[ib], ordem[ia]
                                st.session_state.menu_ordem_edicao = ordem
                                st.rerun()
                        with col_dn:
                            if st.button("↓", key=f"_menu_dn_{nome}",
                                         disabled=(i == len(moveis) - 1),
                                         use_container_width=True, help="Mover para baixo"):
                                ia, ib = ordem.index(nome), ordem.index(moveis[i + 1])
                                ordem[ia], ordem[ib] = ordem[ib], ordem[ia]
                                st.session_state.menu_ordem_edicao = ordem
                                st.rerun()
            elif bloco:
                _sep(label)
                for nome in bloco:
                    col_card, col_up, col_dn = st.columns([6, 0.55, 0.55])
                    with col_card:
                        st.markdown(_row_html(btn_label, nome, fixo=True), unsafe_allow_html=True)
                    with col_up:
                        st.button("↑", key=f"_menu_up_{nome}", disabled=True,
                                  use_container_width=True, help="Posição fixa")
                    with col_dn:
                        st.button("↓", key=f"_menu_dn_{nome}", disabled=True,
                                  use_container_width=True, help="Posição fixa")

        st.markdown("<div class='mord-action-bar'>💡 Use ↑ ↓ para reordenar. "
                    "Alterações entram em vigor na próxima recarga.</div>",
                    unsafe_allow_html=True)
        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)

        col_salvar, col_reset = st.columns([3, 1])
        with col_salvar:
            if st.button("💾 Salvar Ordem", type="primary", use_container_width=True,
                         key="btn_menu_salvar"):
                if salvar_ordem_menu(st.session_state.menu_ordem_edicao):
                    st.success("✅ Ordem salva! Recarregue o app para ver no menu lateral.")
                else:
                    st.error("❌ Não foi possível salvar. Verifique permissões da pasta config/.")
        with col_reset:
            if st.button("↩️ Padrão", use_container_width=True, key="btn_menu_reset",
                         help="Restaurar ordem original"):
                resetar_ordem_menu()
                st.session_state.pop("menu_ordem_edicao", None)
                st.success("✅ Ordem padrão restaurada.")
                st.rerun()
