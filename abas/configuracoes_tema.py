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
        "--on-accent":    "#0e1117",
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
        "--on-accent":    "#1a1a1a",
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
        "--on-accent":    "#002b36",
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
        "--on-accent":    "#0a1628",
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
font                     = "Inter:https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap, sans-serif"
codeFont                 = "monospace"
headingFontSizes         = ["1.5rem", "1.25rem", "1.125rem", "1rem", "0.875rem", "0.75rem"]
headingFontWeights       = [700, 600, 600, 600, 600, 600]
metricValueFontSize      = "1.375rem"
baseRadius               = "8px"
buttonRadius             = "8px"
greenColor               = "{green}"
orangeColor              = "{orange}"
redColor                 = "{red}"
blueColor                = "{blue}"
chartCategoricalColors   = {chart}

[logger]
level = "warning"
"""

# Cores de status e de gráfico do tema nativo, por base (design system em
# utils/ui_estilo.py — mesmas cores dos tokens --kit-success/warning/danger/info).
_STATUS_NATIVO = {
    "light": {"green": "#16a34a", "orange": "#d97706", "red": "#dc2626", "blue": "#2563eb",
              "chart": '["#2e6da4", "#16a34a", "#d97706", "#7c3aed", "#0891b2", "#dc2626", "#64748b"]'},
    "dark":  {"green": "#22c55e", "orange": "#f59e0b", "red": "#ef4444", "blue": "#60a5fa",
              "chart": '["#7ec8ff", "#22c55e", "#f59e0b", "#a78bfa", "#22d3ee", "#ef4444", "#94a3b8"]'},
}

_TEMA_CONFIG_MAP = {
    "🌞 Claro":           ("light",  "#1a3a5c",  "#ffffff",  "#eaf1fb",  "#1a2035"),
    "🌙 Escuro":          ("dark",   "#4da6ff",  "#0e1117",  "#1c2337",  "#e8edf8"),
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
.stDataFrame thead tr th {{ background-color: var(--accent) !important; color: var(--on-accent, #ffffff) !important; }}
.stDataFrame tbody tr:nth-child(even) {{ background-color: var(--table-alt) !important; }}
input, textarea, select, .stSelectbox select {{
    background-color: var(--bg-secondary) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
    border-radius: 4px;
}}
hr {{ border-color: var(--border) !important; }}
.nav-link {{ color: var(--text-primary) !important; }}
.nav-link.active {{ background-color: var(--accent) !important; color: var(--on-accent, #ffffff) !important; }}

/* ── Botões — contraste garantido em todos os temas ─────────────────────────
   Cobre botão comum, download, envio de formulário e popover. Usa descendente
   (não ">") porque botões com help= ganham um wrapper de tooltip no meio.
   kind^="primary" pega "primary" e "primaryFormSubmit". */
:is([data-testid="stButton"], [data-testid="stDownloadButton"],
    [data-testid="stFormSubmitButton"], [data-testid="stPopover"]) button {{
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
}}
:is([data-testid="stButton"], [data-testid="stDownloadButton"],
    [data-testid="stFormSubmitButton"], [data-testid="stPopover"]) button :is(p, span, div) {{
    color: inherit !important;
}}
/* Botão secundário (padrão) */
:is([data-testid="stButton"], [data-testid="stDownloadButton"],
    [data-testid="stFormSubmitButton"], [data-testid="stPopover"]) button:not([kind^="primary"]) {{
    background-color: var(--btn-bg, var(--bg-secondary)) !important;
}}
:is([data-testid="stButton"], [data-testid="stDownloadButton"],
    [data-testid="stFormSubmitButton"], [data-testid="stPopover"]) button:not([kind^="primary"]):hover {{
    background-color: var(--btn-hover, var(--card-bg)) !important;
    border-color: var(--accent) !important;
}}
/* Botão primário */
:is([data-testid="stButton"], [data-testid="stDownloadButton"],
    [data-testid="stFormSubmitButton"]) button[kind^="primary"] {{
    background-color: var(--accent) !important;
    color: var(--on-accent, #ffffff) !important;
    border: none !important;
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
/* aberto, o título ganhava o fundo claro do config.toml (ilegível nos temas escuros) */
[data-testid="stExpander"] summary {{
    background-color: var(--card-bg) !important;
}}
[data-testid="stExpander"] summary:hover {{
    background-color: var(--btn-hover, var(--bg-secondary)) !important;
}}
/* avisos flutuantes (st.toast): mesmo caso — fundo claro do config.toml com texto do tema */
[data-testid="stToast"] {{
    background-color: var(--card-bg) !important;
    border: 1px solid var(--border) !important;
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
[data-testid="stTabs"] [role="tab"] {{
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
[data-testid="stTabs"] [role="tab"]:hover {{
    background: var(--card-bg) !important;
    color: var(--accent) !important;
}}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {{
    background: var(--accent) !important;
    color: var(--on-accent, #ffffff) !important;
    border-color: var(--accent) !important;
    border-bottom-color: var(--accent) !important;
}}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p,
[data-testid="stTabs"] [role="tab"][aria-selected="true"] span {{
    color: var(--on-accent, #ffffff) !important;
}}
/* ── Sub-abas (dentro de tabpanel — underline sutil) ─────────────────────── */
[role="tabpanel"] [data-testid="stTabs"] [role="tab"] {{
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
[role="tabpanel"] [data-testid="stTabs"] [role="tab"]:hover {{
    opacity: 1;
    color: var(--accent) !important;
    background: transparent !important;
    border-bottom-color: var(--accent2, var(--accent)) !important;
}}
[role="tabpanel"] [data-testid="stTabs"] [role="tab"][aria-selected="true"] {{
    background: transparent !important;
    color: var(--accent) !important;
    border-bottom: 2px solid var(--accent) !important;
    opacity: 1;
    font-weight: 600;
}}
[role="tabpanel"] [data-testid="stTabs"] [role="tab"][aria-selected="true"] p,
[role="tabpanel"] [data-testid="stTabs"] [role="tab"][aria-selected="true"] span {{
    color: var(--accent) !important;
}}
/* Remove indicador padrão do BaseWeb (barra inferior animada) */
[data-testid="stTabs"] .react-aria-SelectionIndicator {{ display: none !important; }}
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
/* Streamlit 1.65: moldura dos campos de data, área de upload e botões
   segmentados (st.segmented_control / st.pills) vêm com fundo claro fixo —
   com o texto do tema escuro ficavam ilegíveis */
[data-testid="stDateInputField"],
[data-testid="stTimeInputTimeDisplay"],
[data-testid="stFileUploaderDropzone"] {{
    background-color: var(--bg-secondary) !important;
    border-color: var(--border) !important;
}}
[data-testid="stFileUploaderDropzone"] button,
[data-testid="stLinkButton"] a,
[data-testid="stButtonGroup"] button {{
    background-color: var(--btn-bg, var(--bg-secondary)) !important;
    border-color: var(--border) !important;
    color: var(--text-primary) !important;
}}
[data-testid="stButtonGroup"] button[aria-checked="true"] {{
    background-color: var(--accent) !important;
    border-color: var(--accent) !important;
}}
[data-testid="stButtonGroup"] button[aria-checked="true"] p {{
    color: var(--on-accent, #ffffff) !important;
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
/* botão primário (item ativo do menu): mantém o texto claro do próprio botão */
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] p,
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] span {{
    color: inherit !important;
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
    # Banco: vale para todas as sessões e sobrevive ao reinício do servidor
    # (no Streamlit Cloud o config.toml volta ao original). Lido no boot do app.py.
    try:
        from utils.db_config import set_configuracao
    except ImportError:
        from db_config import set_configuracao
    set_configuracao("tema_padrao", tema)
    base, primary, bg, bg2, text = _TEMA_CONFIG_MAP[tema]
    conteudo = _CONFIG_TOML_TEMPLATE.format(
        base=base, primary=primary, bg=bg, bg2=bg2, text=text, **_STATUS_NATIVO[base]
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
        try:
            from utils.ui_estilo import alternador_modo_facil
        except ImportError:
            from ui_estilo import alternador_modo_facil
        alternador_modo_facil("tgl_modo_facil_config")
        st.caption("Letras e botões maiores e mais contraste, só para o seu usuário. "
                   "Também dá para ligar pelo menu lateral, abaixo do seu nome.")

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
                    if st.button("Selecionar", key=f"btn_tema_{_idx}", width="stretch"):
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
            if st.button("💾 Salvar tema como padrão", width="stretch"):
                _salvar_tema_em_config(st.session_state.get("_tema_kitagawa", "🌞 Claro"))
        with col_info:
            st.info("Ao salvar, o tema vira o padrão de quem abrir o sistema "
                    "(fica gravado no banco e no `.streamlit/config.toml`).")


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

        if st.button("💾 Salvar e aplicar agora", width="stretch",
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
                st.iframe(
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
                    height=1, alt="kit-script",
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
                                         width="stretch", help="Mover para cima"):
                                ia, ib = ordem.index(nome), ordem.index(moveis[i - 1])
                                ordem[ia], ordem[ib] = ordem[ib], ordem[ia]
                                st.session_state.menu_ordem_edicao = ordem
                                st.rerun()
                        with col_dn:
                            if st.button("↓", key=f"_menu_dn_{nome}",
                                         disabled=(i == len(moveis) - 1),
                                         width="stretch", help="Mover para baixo"):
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
                                  width="stretch", help="Posição fixa")
                    with col_dn:
                        st.button("↓", key=f"_menu_dn_{nome}", disabled=True,
                                  width="stretch", help="Posição fixa")

        st.markdown("<div class='mord-action-bar'>💡 Use ↑ ↓ para reordenar. "
                    "Alterações entram em vigor na próxima recarga.</div>",
                    unsafe_allow_html=True)
        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)

        col_salvar, col_reset = st.columns([3, 1])
        with col_salvar:
            if st.button("💾 Salvar Ordem", type="primary", width="stretch",
                         key="btn_menu_salvar"):
                if salvar_ordem_menu(st.session_state.menu_ordem_edicao):
                    st.success("✅ Ordem salva! Recarregue o app para ver no menu lateral.")
                else:
                    st.error("❌ Não foi possível salvar. Verifique permissões da pasta config/.")
        with col_reset:
            if st.button("↩️ Padrão", width="stretch", key="btn_menu_reset",
                         help="Restaurar ordem original"):
                resetar_ordem_menu()
                st.session_state.pop("menu_ordem_edicao", None)
                st.success("✅ Ordem padrão restaurada.")
                st.rerun()
