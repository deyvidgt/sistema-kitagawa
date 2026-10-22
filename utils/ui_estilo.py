# -*- coding: utf-8 -*-
"""
utils/ui_estilo.py — Fundação visual do Sistema Kitagawa
=========================================================
Ponto único de injeção CSS a partir do app.py.

Delega o CSS de tema (vars + regras Streamlit) para _aplicar_tema_css()
de configuracoes_tema.py e acrescenta:
  • aliases --kit-* (retrocompat: arquivos existentes continuam usando as
    vars antigas, novo código usa --kit-*)
  • tokens de tipografia, espaçamento e status semântico
  • CSS de componentes reutilizáveis (cabeçalho, card, divisor)

Interface pública:
    aplicar_estilos()               — injeção CSS única; chame em app.py
    modo_facil_ativo() / definir_modo_facil(bool) — preferência por usuário
    cabecalho_pagina(titulo, ...)   — h1 + subtítulo padronizado
    card_metrica(label, valor, ...) — card HTML de métrica simples
    divisor_secao(label)            — divisor com label centralizado
    caixa(titulo, variante)         — container com borda (with caixa(...):)
    aplicar_css(nome, onde=None)    — CSS próprio de uma tela (_CSS_TELAS); aplicar_css_*() p/ valores da hora

Design system: cores, fonte (Inter), tamanhos de título/métrica, cantos e
cores de status/gráfico ficam no tema NATIVO (.streamlit/config.toml); este
módulo só cobre o que o tema não alcança. Ícones: Material Symbols
(":material/nome:", estilo Rounded do Streamlit); emoji continua aceito.
"""

import streamlit as st

# ─── Tokens extra por tema ────────────────────────────────────────────────────
# Valores que dependem do tema mas não estão nos --vars antigos.
# Chaves devem coincidir com _TEMAS em abas/configuracoes_tema.py.

_KIT_STATUS_CLARO = """
    --kit-success: #16a34a;
    --kit-warning: #d97706;
    --kit-danger:  #dc2626;
    --kit-info:    #2563eb;
    --kit-muted:   #5b6478;
"""

_KIT_STATUS_ESCURO = """
    --kit-success: #22c55e;
    --kit-warning: #f59e0b;
    --kit-danger:  #ef4444;
    --kit-info:    #60a5fa;
    --kit-muted:   rgba(232,237,248,.55);
"""

_KIT_STATUS_VERDE = """
    --kit-success: #86c53f;
    --kit-warning: #f59e0b;
    --kit-danger:  #ef4444;
    --kit-info:    #60a5fa;
    --kit-muted:   rgba(238,238,234,.55);
"""

_STATUS_POR_TEMA: dict[str, str] = {
    "🌞 Claro":          _KIT_STATUS_CLARO,
    "🌙 Escuro":         _KIT_STATUS_ESCURO,
    "🏭 Kitagawa Azul":  _KIT_STATUS_CLARO,
    "🌿 Kitagawa Verde": _KIT_STATUS_VERDE,
    "☕ Solarized":       _KIT_STATUS_CLARO,
    "🌊 Oceano":          _KIT_STATUS_ESCURO,
    "🌅 Pôr do Sol":      _KIT_STATUS_CLARO,
    "🖤 Midnight":        _KIT_STATUS_ESCURO,
}

# ─── Tokens fixos (independentes de tema) ────────────────────────────────────

_KIT_ALIASES = """
    /* aliases --kit-* → vars canônicas (retrocompat com arquivos existentes) */
    --kit-bg:      var(--bg-primary);
    --kit-bg2:     var(--bg-secondary);
    --kit-text:    var(--text-primary);
    --kit-accent:  var(--accent);
    --kit-accent2: var(--accent2);
    --kit-border:  var(--border);
    --kit-card:    var(--card-bg);
    --kit-metric:  var(--metric-bg);
"""

_KIT_TYPOGRAPHY = """
    /* tipografia */
    --kit-text-xs:          0.75rem;
    --kit-text-sm:          0.8125rem;
    --kit-text-base:        0.875rem;
    --kit-text-lg:          1.125rem;
    --kit-text-xl:          1.375rem;
    --kit-weight-medium:    500;
    --kit-weight-semibold:  600;
    --kit-weight-bold:      700;
"""

_KIT_SPACING = """
    /* espaçamento (grid 8px) */
    --kit-space-1: 4px;
    --kit-space-2: 8px;
    --kit-space-3: 12px;
    --kit-space-4: 16px;
    --kit-space-6: 24px;
    --kit-space-8: 32px;
    /* border-radius */
    --kit-radius-sm: 4px;
    --kit-radius-md: 8px;
    --kit-radius-lg: 12px;
"""

# ─── CSS de componentes ───────────────────────────────────────────────────────
# Usa apenas tokens --kit-* para que funcione em todos os temas.

_KIT_COMPONENTS = """
/* ── rótulos de botão quebram linha (o Streamlit 1.65 corta com "…") ─────── */
.stApp button[data-testid^="stBaseButton"] [data-testid="stMarkdownContainer"],
.stApp button[data-testid^="stBaseButton"] [data-testid="stMarkdownContainer"] p {
    white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
}
/* ── cabecalho_pagina ───────────────────────────────────────────────────── */
.kit-page-header {
    padding: var(--kit-space-4) 0 var(--kit-space-2);
    border-bottom: 2px solid var(--kit-accent);
    margin-bottom: var(--kit-space-4);
}
.kit-page-header h1 {
    font-size: var(--kit-text-xl);
    font-weight: var(--kit-weight-bold);
    color: var(--kit-text);
    margin: 0 0 var(--kit-space-1) 0;
    line-height: 1.25;
}
.kit-page-header .kit-subtitle {
    font-size: var(--kit-text-sm);
    color: var(--kit-muted);
    margin: 0;
}
/* ── card_metrica ───────────────────────────────────────────────────────── */
.kit-card-metric {
    background: var(--kit-metric);
    border-left: 3px solid var(--kit-accent2);
    border-radius: var(--kit-radius-md);
    padding: var(--kit-space-3) var(--kit-space-4);
    margin-bottom: var(--kit-space-2);
}
.kit-card-metric .kit-card-label {
    font-size: var(--kit-text-xs);
    font-weight: var(--kit-weight-semibold);
    color: var(--kit-muted);
    text-transform: uppercase;
    letter-spacing: .5px;
    margin-bottom: var(--kit-space-1);
}
.kit-card-metric .kit-card-value {
    font-size: var(--kit-text-xl);
    font-weight: var(--kit-weight-bold);
    color: var(--kit-text);
    line-height: 1.2;
}
.kit-card-metric .kit-card-delta {
    font-size: var(--kit-text-xs);
    color: var(--kit-muted);
    margin-top: var(--kit-space-1);
}
/* ── card_metrica — variantes de status ─────────────────────────────── */
.kit-card-metric[data-status="ok"] { border-left-color: var(--kit-success); }
.kit-card-metric[data-status="ok"] .kit-card-value { color: var(--kit-success); }
.kit-card-metric[data-status="alerta"] { border-left-color: var(--kit-warning); }
.kit-card-metric[data-status="alerta"] .kit-card-value { color: var(--kit-warning); }
.kit-card-metric[data-status="perigo"] { border-left-color: var(--kit-danger); }
.kit-card-metric[data-status="perigo"] .kit-card-value { color: var(--kit-danger); }
/* ── divisor_secao ──────────────────────────────────────────────────────── */
.kit-divider {
    display: flex;
    align-items: center;
    gap: var(--kit-space-2);
    margin: var(--kit-space-4) 0;
}
.kit-divider-line {
    flex: 1;
    height: 1px;
    background: var(--kit-border);
}
.kit-divider-label {
    font-size: var(--kit-text-xs);
    font-weight: var(--kit-weight-semibold);
    color: var(--kit-muted);
    text-transform: uppercase;
    letter-spacing: .6px;
    white-space: nowrap;
}
/* ── caixa (st.container nativo; a variante só muda a borda) ──────────── */
/* borda do tema de sessão: a nativa vem do config.toml claro e some nos temas escuros */
.stApp [class*="st-key-kitcx_"]          { border-color: var(--kit-border) !important; }
.stApp [class*="st-key-kitcx_destaque_"] { border-color: var(--kit-accent) !important; border-left-width: 4px !important; }
.stApp [class*="st-key-kitcx_ok_"]       { border-color: var(--kit-success) !important; border-left-width: 4px !important; }
.stApp [class*="st-key-kitcx_alerta_"]   { border-color: var(--kit-warning) !important; border-left-width: 4px !important; }
.stApp [class*="st-key-kitcx_perigo_"]   { border-color: var(--kit-danger) !important; border-left-width: 4px !important; }
/* ícone Material dentro de HTML próprio (o :material/x: só vira ícone no markdown) */
.kit-icone {
    font-family: "Material Symbols Rounded";
    font-weight: normal; font-style: normal; line-height: 1;
    font-size: 1.15em; vertical-align: -0.18em;
    -webkit-font-feature-settings: "liga"; font-feature-settings: "liga";
}
/* ── abas animadas: botões entram em cascata, conteúdo surge ao trocar ──── */
@keyframes kit-aba-entra {
    from { opacity: 0; transform: translateY(-8px); }
    to   { opacity: 1; transform: none; }
}
@keyframes kit-painel-entra {
    from { opacity: 0; transform: translateY(6px); }
    to   { opacity: 1; transform: none; }
}
.stApp [data-testid="stTabs"] [role="tab"] { animation: kit-aba-entra .35s ease-out backwards; }
.stApp [data-testid="stTabs"] [role="tab"]:nth-child(2) { animation-delay: .05s; }
.stApp [data-testid="stTabs"] [role="tab"]:nth-child(3) { animation-delay: .10s; }
.stApp [data-testid="stTabs"] [role="tab"]:nth-child(4) { animation-delay: .15s; }
.stApp [data-testid="stTabs"] [role="tab"]:nth-child(5) { animation-delay: .20s; }
.stApp [data-testid="stTabs"] [role="tab"]:nth-child(6) { animation-delay: .25s; }
.stApp [data-testid="stTabs"] [role="tab"]:nth-child(n+7) { animation-delay: .30s; }
.stApp [role="tabpanel"] { animation: kit-painel-entra .3s ease-out; }
/* muitas abas (Configurações, Pagamentos, WhatsApp...) quebram linha em vez de
   esconder as últimas atrás da setinha; no celular continua a rolagem lateral */
@media (min-width: 640px) {
    .stApp [data-testid="stTabs"] [role="tablist"] { flex-wrap: wrap; row-gap: 4px; }
}
@media (prefers-reduced-motion: reduce) {
    .stApp [data-testid="stTabs"] [role="tab"], .stApp [role="tabpanel"] { animation: none; }
}
/* ── Mobile responsivo (≤ 640px)────────────────────────────────────────── */
@media (max-width: 640px) {
    /* Cabeçalho menor */
    .kit-page-header h1 { font-size: 1.05rem !important; }
    .kit-page-header .kit-subtitle { font-size: 0.75rem; }
    /* Bloco principal sem padding lateral excessivo */
    .block-container { padding: 0.75rem 0.75rem 2rem !important; }
    /* Tabelas rolam horizontalmente */
    .stDataFrame, [data-testid="stDataFrameResizable"] {
        overflow-x: auto !important;
        max-width: 100vw;
    }
    /* Botões com altura mínima para toque */
    .stButton button,
    .stDownloadButton button { min-height: 44px !important; }
    /* Métricas empilhadas */
    [data-testid="metric-container"] { padding: 6px 8px !important; }
    /* Expanders com gap menor */
    .streamlit-expanderHeader { padding: 6px 10px !important; }
    /* Cards de métricas mais compactos */
    .kit-card-metric { padding: 6px 10px; }
    /* Inputs full-width sem overflow */
    .stTextInput input,
    .stSelectbox select,
    .stNumberInput input { font-size: 16px !important; }
    /* Evita zoom no iOS ao focar inputs (16px mínimo) */
    textarea { font-size: 16px !important; }
}
/* ── Tablet (641–1024px) — ajustes menores ──────────────────────────────── */
@media (min-width: 641px) and (max-width: 1024px) {
    .block-container { padding: 1rem 1.25rem 2rem !important; }
    .kit-page-header h1 { font-size: 1.2rem; }
}
"""


# ─── API pública ──────────────────────────────────────────────────────────────

def aplicar_estilos() -> None:
    """Ponto único de injeção CSS. Chamado pelo app.py em cada rerun."""
    st.session_state[_CHAVE_CONTADOR_CAIXA] = 0  # chaves das caixas recomeçam a cada execução
    # 1. CSS do tema: vars canônicas + regras Streamlit (sidebar, botões, etc.)
    try:
        from abas.configuracoes_tema import _aplicar_tema_css
    except ImportError:
        from configuracoes_tema import _aplicar_tema_css
    _aplicar_tema_css()

    # 2. Tokens extras: aliases --kit-*, tipografia, espaçamento, status
    tema = st.session_state.get("_tema_kitagawa", "🌞 Claro")
    status_vars = _STATUS_POR_TEMA.get(tema, _KIT_STATUS_CLARO)

    st.markdown(
        f"""<style>
:root {{
{_KIT_ALIASES}
{_KIT_TYPOGRAPHY}
{_KIT_SPACING}
{status_vars}
}}
{_KIT_COMPONENTS}
</style>""",
        unsafe_allow_html=True,
    )

    # 3. Modo fácil (preferência por usuário): letras e alvos de clique maiores
    if modo_facil_ativo():
        st.markdown(_CSS_MODO_FACIL, unsafe_allow_html=True)


# ─── Modo fácil ───────────────────────────────────────────────────────────────
# Quase todo o layout do Streamlit e do tema usa rem: subir a fonte-base da
# página escala texto, botões e campos juntos. O resto reforça contraste e foco.

_CSS_MODO_FACIL = """<style>
html { font-size: 18px !important; }
.stApp p, .stApp li, .stApp label { line-height: 1.6; }
/* texto comum: o tema usa .875rem; no modo fácil fica no tamanho cheio */
.stApp [data-testid="stMarkdownContainer"] p, .stApp [data-testid="stMarkdownContainer"] li { font-size: 1rem !important; }
/* ...menos nos números grandes das métricas, que seguem o tamanho próprio */
.stApp [data-testid="stMetricValue"] [data-testid="stMarkdownContainer"] p { font-size: inherit !important; }
/* botões e campos: alvo de clique maior e borda mais visível */
.stApp button[data-testid^="stBaseButton"] { min-height: 3rem; font-weight: 600; }
.stApp [data-testid="stSidebar"] button { min-height: 2.75rem; }
/* menu lateral: o app.py fixa 13px / 10.5px com !important */
.stApp section[data-testid="stSidebar"] [class*="st-key-_nav_"] button { font-size: 1rem !important; }
.stApp section[data-testid="stSidebar"] [class*="st-key-_cat_"] button { font-size: .72rem !important; }
.stApp section[data-testid="stSidebar"] [class*="st-key-_cat_"] button p { white-space: nowrap !important; text-align: left !important; }
.stApp [data-baseweb="input"], .stApp [data-baseweb="select"] > div,
.stApp [data-baseweb="textarea"] { min-height: 3rem; border-width: 2px !important; }
/* textos secundários sem esmaecimento */
.stApp [data-testid="stCaptionContainer"] { opacity: 1 !important; color: inherit !important; font-size: .95rem; }
.stApp ::placeholder { opacity: .85 !important; }
/* abas internas maiores */
.stApp [role="tab"] p { font-size: 1.05rem; font-weight: 600; }
/* foco do teclado bem visível */
.stApp :focus-visible { outline: 3px solid #f59e0b !important; outline-offset: 2px; }
</style>"""

_CHAVE_MODO_FACIL = "modo_facil:{}"


def modo_facil_ativo(usuario: str | None = None) -> bool:
    """True se o usuário (padrão: o logado; no Portal, 'portal:<nome>') ligou o modo fácil.
    Lido do banco 1x por sessão."""
    usuario = (usuario if usuario is not None else st.session_state.get("usuario_logado") or "").strip().lower()
    if not usuario:
        return False
    cache = st.session_state.get("_modo_facil")
    if cache and cache[0] == usuario:
        return cache[1]
    try:
        from utils.db_config import get_configuracao
    except ImportError:
        from db_config import get_configuracao
    ativo = str(get_configuracao(_CHAVE_MODO_FACIL.format(usuario), "0")) == "1"
    st.session_state["_modo_facil"] = (usuario, ativo)
    return ativo


def definir_modo_facil(ativo: bool, usuario: str | None = None) -> bool:
    """Liga/desliga o modo fácil do usuário (padrão: o logado) e grava no banco."""
    usuario = (usuario if usuario is not None else st.session_state.get("usuario_logado") or "").strip().lower()
    if not usuario:
        return False
    try:
        from utils.db_config import set_configuracao
    except ImportError:
        from db_config import set_configuracao
    st.session_state["_modo_facil"] = (usuario, bool(ativo))
    return set_configuracao(_CHAVE_MODO_FACIL.format(usuario), "1" if ativo else "0")


def alternador_modo_facil(key: str, usuario: str | None = None, rotulo: str = "🔎 Modo fácil") -> None:
    """Toggle do modo fácil. Vários na mesma página ficam sincronizados: o estado
    do widget é reposto pelo valor salvo a cada execução e o callback grava antes
    do rerun (o CSS já sai certo na mesma execução)."""
    st.session_state[key] = modo_facil_ativo(usuario)
    st.toggle(
        rotulo,
        key=key,
        on_change=lambda: definir_modo_facil(st.session_state[key], usuario),
        help="Letras e botões maiores e mais contraste. Fica salvo para o seu usuário.",
    )


def aplicar_modo_facil(usuario: str | None = None) -> None:
    """CSS do modo fácil quando ligado — para telas que não passam pelo aplicar_estilos()
    (Portal do Colaborador)."""
    if modo_facil_ativo(usuario):
        st.markdown(_CSS_MODO_FACIL, unsafe_allow_html=True)


def _icone_html(icone: str) -> str:
    """":material/nome:" vira o ícone Material; emoji/texto passa como está."""
    if icone.startswith(":material/") and icone.endswith(":"):
        return f'<span class="kit-icone">{icone[len(":material/"):-1]}</span>'
    return icone


_CSS_ABAS_EM_LINHAS = """<style>
.stApp [data-testid="stTabs"] [role="tablist"] { flex-wrap: wrap; row-gap: 4px; }
@media (max-width: 640px) {
    .stApp [data-testid="stTabs"] [role="tablist"] {
        display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 2px; overflow: visible;
    }
    /* alvo de toque de 44px (recomendado para dedo) */
    .stApp [data-testid="stTabs"] [role="tab"] {
        min-width: 0; min-height: 44px; padding: 6px 2px; height: auto; border-radius: 8px;
    }
    .stApp [data-testid="stTabs"] [role="tab"] p {
        font-size: .66rem; line-height: 1.15; white-space: normal; text-align: center;
        overflow-wrap: normal !important; word-break: normal !important;  /* quebra entre palavras, nunca no meio */
    }
    /* aba escolhida bem visível (o risco fino embaixo some na grade) */
    .stApp [data-testid="stTabs"] [role="tab"][aria-selected="true"] { background: rgba(30, 80, 153, .12); }
    .stApp [data-testid="stTabs"] [role="tab"][aria-selected="true"] p { font-weight: 700; }
}
</style>"""


def abas_em_linhas() -> None:
    """Abas (st.tabs) quebram em linhas em vez de rolar de lado; no celular, 5 por linha.
    Para telas com muitas abas fora do app.py (ex.: Portal do Colaborador, que não chama
    aplicar_estilos). Chame antes de st.tabs."""
    st.markdown(_CSS_ABAS_EM_LINHAS, unsafe_allow_html=True)


def cabecalho_pagina(titulo: str, subtitulo: str = "", icone: str = "") -> None:
    """Renderiza cabeçalho de página com título e subtítulo opcional.

    icone: emoji ou ":material/nome:" (ex.: ":material/badge:").
    """
    _titulo = f"{_icone_html(icone)} {titulo}" if icone else titulo
    _sub = f'<p class="kit-subtitle">{subtitulo}</p>' if subtitulo else ""
    st.markdown(
        f'<div class="kit-page-header"><h1>{_titulo}</h1>{_sub}</div>',
        unsafe_allow_html=True,
    )


def card_metrica(
    label: str,
    valor: str,
    delta: str = "",
    icone: str = "",
    status: str = "",
) -> None:
    """Card HTML de métrica. Use st.metric() nativo quando possível.

    status: "" (neutro/azul) | "ok" (verde) | "alerta" (laranja) | "perigo" (vermelho)
    """
    _icone = f'<span style="margin-right:4px">{_icone_html(icone)}</span>' if icone else ""
    _delta = f'<div class="kit-card-delta">{delta}</div>' if delta else ""
    _status_attr = f' data-status="{status}"' if status else ""
    st.markdown(
        f"""<div class="kit-card-metric"{_status_attr}>
<div class="kit-card-label">{_icone}{label}</div>
<div class="kit-card-value">{valor}</div>
{_delta}
</div>""",
        unsafe_allow_html=True,
    )


def divisor_secao(label: str = "") -> None:
    """Divisor de seção com label centralizado opcional. Sem label usa st.divider() nativo."""
    if label:
        st.markdown(
            f'<div class="kit-divider">'
            f'<div class="kit-divider-line"></div>'
            f'<span class="kit-divider-label">{label}</span>'
            f'<div class="kit-divider-line"></div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    else:
        st.divider()


_CHAVE_CONTADOR_CAIXA = "_kit_caixa_n"
_VARIANTES_CAIXA = ("destaque", "ok", "alerta", "perigo")


def caixa(titulo: str = "", variante: str = ""):
    """Container com borda para agrupar conteúdo. Use com ``with``:

        with caixa(":material/badge: Dados pessoais"):
            st.text_input(...)

    titulo:   opcional, em negrito (aceita ":material/nome:" e emoji).
    variante: "" (neutra) | "destaque" | "ok" | "alerta" | "perigo" — muda só a borda.
    """
    if variante and variante not in _VARIANTES_CAIXA:
        raise ValueError(f"variante inválida: {variante!r} (use {', '.join(_VARIANTES_CAIXA)})")
    n = st.session_state.get(_CHAVE_CONTADOR_CAIXA, 0) + 1
    st.session_state[_CHAVE_CONTADOR_CAIXA] = n
    box = st.container(border=True, key=f"kitcx_{variante or 'neutra'}_{n}")
    if titulo:
        box.markdown(f"**{titulo}**")
    return box

# ─── CSS das telas ────────────────────────────────────────────────────────────
# Blocos que cada tela injetava com st.markdown("<style>..."). O texto é o mesmo de
# antes (mesmo resultado visual); a tela chama aplicar_css("nome") no mesmo ponto.
# Blocos que dependem de valores da hora (cor, logo) viram funções aplicar_css_*().

# app.py — layout global (menu lateral, header, container)
_CSS_TELA_APP_LAYOUT = """
    <style>
    /* ── Sidebar: largura inicial configurável via CSS var ── */
    :root { --sidebar-w: 260px; }

    /* Sidebar aberta */
    section[data-testid="stSidebar"][aria-expanded="true"],
    section[data-testid="stSidebar"]:not([aria-expanded="false"]) {
        min-width: var(--sidebar-w) !important;
        max-width: var(--sidebar-w) !important;
        width:     var(--sidebar-w) !important;
        position: relative !important;
        overflow: visible !important;
        transition: width .18s, min-width .18s, max-width .18s;
    }

    /* ── SIDEBAR COLAPSADA — remove do fluxo e main preenche a tela ── */
    section[data-testid="stSidebar"][aria-expanded="false"] {
        min-width: 0 !important;
        max-width: 0 !important;
        width:     0 !important;
        overflow:  hidden !important;
        transition: width .18s, min-width .18s, max-width .18s;
    }

    /* CSS :has() — Chrome 105+, Edge 105+, Firefox 121+, Safari 15.4+ */
    .stApp:has(section[data-testid="stSidebar"][aria-expanded="false"])
        section[data-testid="stMain"] {
        margin-left: 0 !important;
        width: 100vw !important;
        max-width: 100vw !important;
        flex: 1 1 100vw !important;
    }

    /* ── Alça de resize (borda direita da sidebar) ── */
    #kit-resize-handle {
        position: fixed;
        top: 0;
        width: 6px;
        height: 100vh;
        cursor: col-resize;
        z-index: 9999;
        background: transparent;
        transition: background .2s;
    }
    #kit-resize-handle:hover,
    #kit-resize-handle.dragging {
        background: rgba(77,166,255,.4);
    }

    /* ── Header e decorações nativas do Streamlit — ocultos ──
       O header fica transparente e sem altura, mas NÃO display:none: na 1.65 o botão que
       reabre o menu lateral (stExpandSidebarButton) mora dentro dele — escondido, o
       celular (menu começa fechado) não tinha como navegar. */
    header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0 !important;
        min-height: 0 !important;
        overflow: visible !important;
        pointer-events: none !important;
    }
    header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"] {
        pointer-events: auto !important;
        position: fixed !important;
        top: 10px; left: 10px; z-index: 999991;
        background: var(--secondary-background-color, #f0f2f6) !important;
        border-radius: 8px !important;
        box-shadow: 0 1px 4px rgba(0,0,0,.18) !important;
    }
    [data-testid="stDecoration"] {
        display: none !important;
    }
    /* Barra de ferramentas: some tudo (Deploy, menu ⋮...) menos o caminho até o botão do menu */
    [data-testid="stToolbar"] {
        background: transparent !important;
        pointer-events: none !important;
    }
    [data-testid="stToolbar"] *:not([data-testid="stExpandSidebarButton"]):not(:has([data-testid="stExpandSidebarButton"])):not([data-testid="stExpandSidebarButton"] *) {
        display: none !important;
    }

    /* ── Celular: menu lateral mais curto (sem a logo grande) para chegar logo às telas ── */
    @media (max-width: 767px) {
        section[data-testid="stSidebar"] [data-testid="stImage"] { display: none !important; }
    }

    /* ── Colapsa iframes invisíveis de script: st.iframe(..., alt="kit-script") ── */
    .stApp [data-testid="stElementContainer"]:has(iframe[title="kit-script"]) {
        position: absolute !important;
        height: 0 !important;
        width: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
        overflow: hidden !important;
        pointer-events: none !important;
    }
    .stApp iframe[title="kit-script"] {
        height: 0 !important;
        min-height: 0 !important;
        border: 0 !important;
    }

    /* ── Botão de colapso do Streamlit — sempre visível ── */
    [data-testid="collapsedControl"] {
        display: flex !important;
        visibility: visible !important;
        opacity: 1 !important;
        z-index: 9998 !important;
    }

    /* ── Container principal ── */
    .block-container,
    [data-testid="stMainBlockContainer"] {
        max-width: 100% !important;
        width: 100% !important;
        padding-left: 1.2rem !important;
        padding-right: 1.2rem !important;
        padding-top: 0.8rem !important;
        padding-bottom: 1rem !important;
    }
    section[data-testid="stMain"] {
        flex: 1 1 0% !important;
        min-width: 0 !important;
        overflow-x: hidden !important;
        transition: width .18s, margin-left .18s;
    }
    .stApp > div:first-child {
        display: flex !important;
        flex-direction: row !important;
        min-height: 100vh !important;
        width: 100vw !important;
    }
    </style>
    """

# app.py — campo e resultados da busca rápida (sidebar)
_CSS_TELA_BUSCA_SIDEBAR = """
    <style>
    /* ── campo de busca ── */
    div[data-testid="stSidebar"] div[data-testid="stTextInput"] input {
        border-radius: 20px !important;
        border: 1.5px solid rgba(100,130,180,0.30) !important;
        padding-left: 14px !important;
        font-size: 13px !important;
        transition: border-color .2s, box-shadow .2s !important;
    }
    div[data-testid="stSidebar"] div[data-testid="stTextInput"] input:focus {
        border-color: #1d74e7 !important;
        box-shadow: 0 0 0 3px rgba(29,116,231,.15) !important;
    }
    /* ── cabeçalho de seção dos resultados ── */
    .bs-sec {
        font-size: 10px;
        font-weight: 700;
        letter-spacing: .2px;
        color: #6b8aaa;
        margin: 8px 0 4px;
        padding: 0 2px;
    }
    /* ── card de resultado ── */
    .bs-card {
        display: flex;
        align-items: center;
        gap: 9px;
        padding: 7px 10px;
        border-radius: 9px;
        border: 0.5px solid rgba(100,130,180,0.18);
        background: var(--background-color, #fff);
        margin-bottom: 4px;
        cursor: pointer;
    }
    .bs-card:hover { border-color: #1d74e7; background: rgba(29,116,231,.05); }
    .bs-ico { font-size: 14px; flex-shrink: 0; }
    .bs-txt { flex: 1; min-width: 0; }
    .bs-nome { font-size: 12px; font-weight: 600;
                color: var(--text-color,#1a2a3a);
                white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .bs-sub  { font-size: 10px; color: #7a90a8; margin-top: 1px; }
    .bs-arr  { font-size: 11px; color: #1d74e7; flex-shrink: 0; }
    /* ── sem resultado ── */
    .bs-empty {
        text-align: center; font-size: 12px; color: #94a3b8;
        padding: 10px 0 6px;
    }
    /* ── esconde o label do input ── */
    div[data-testid="stSidebar"] div[data-testid="stTextInput"] label { display: none !important; }
    </style>
    """

# app.py — navegação do menu lateral
_CSS_TELA_MENU_LATERAL = """<style>
            /* ── Títulos de seção (Pessoas & RH, Gestão & Estratégia...) ── */
            /* altura própria: sem isso o texto vaza para cima do botão seguinte */
            section[data-testid="stSidebar"] [class*="st-key-_sec_"] {
                margin-top: 10px; min-height: 20px; flex-shrink: 0;
            }
            section[data-testid="stSidebar"] [class*="st-key-_sec_"] [data-testid="stCaptionContainer"],
            section[data-testid="stSidebar"] [class*="st-key-_sec_"] p {
                font-size: 11.5px !important; font-weight: 600 !important; line-height: 20px !important;
                opacity: .62; letter-spacing: .2px; margin: 0 0 0 4px !important;
            }
            /* ── Itens: telas (_nav_*), recentes (_rec_*) e favoritos (_fav_*) ── */
            section[data-testid="stSidebar"] [class*="st-key-_nav_"] button,
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button {
                height: auto !important; min-height: 0 !important;
                justify-content: flex-start !important; text-align: left !important;
                padding: 5px 10px 5px 38px !important; line-height: 1.35 !important;
                font-size: 13.5px !important; font-weight: 400 !important;
                border-radius: 8px !important;
            }
            /* Início, Alertas, recentes e favoritos têm ícone próprio: sem recuo extra */
            section[data-testid="stSidebar"] .st-key-_nav_inicio button,
            section[data-testid="stSidebar"] .st-key-_nav_alertas button,
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button {
                padding-left: 10px !important;
            }
            /* Streamlit 1.65 envolve o rótulo num div centralizado */
            section[data-testid="stSidebar"] [class*="st-key-_nav_"] button > div,
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button > div,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button > div,
            section[data-testid="stSidebar"] [class*="st-key-_cat_"] button > div {
                justify-content: flex-start !important;
            }
            section[data-testid="stSidebar"] [class*="st-key-_nav_"] button[data-testid="stBaseButton-secondary"],
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button {
                background: transparent !important; border: none !important;
                box-shadow: none !important; color: var(--text-primary, inherit) !important;
            }
            /* cinza translúcido: escurece fundo claro e clareia fundo escuro */
            section[data-testid="stSidebar"] [class*="st-key-_nav_"] button[data-testid="stBaseButton-secondary"]:hover,
            section[data-testid="stSidebar"] [class*="st-key-_rec_"] button:hover,
            section[data-testid="stSidebar"] [class*="st-key-_fav_"] button:hover {
                background: rgba(128,128,128,0.14) !important; border: none !important;
            }
            /* ── Categoria (cabeçalho do acordeão): Title Case, ícone + seta ── */
            section[data-testid="stSidebar"] [class*="st-key-_cat_"] button {
                height: auto !important; min-height: 0 !important;
                background: transparent !important; border: none !important;
                box-shadow: none !important; justify-content: flex-start !important;
                padding: 6px 10px !important; border-radius: 8px !important;
                font-size: 14px !important; font-weight: 600 !important;
                color: var(--text-primary, inherit) !important;
            }
            section[data-testid="stSidebar"] [class*="st-key-_cat_"] button:hover {
                background: rgba(128,128,128,0.14) !important;
            }
            /* Itens do menu mais próximos entre si (o gap padrão é 1rem) */
            section[data-testid="stSidebar"] .st-key-_menu_lateral {
                gap: 2px !important;
            }
            /* Sub-itens entram em cascata ao abrir a categoria (só existem quando aberta) */
            @keyframes kit-menu-entra {
                from { opacity: 0; transform: translateX(-10px); }
                to   { opacity: 1; transform: none; }
            }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] { gap: 2px !important; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > * {
                animation: kit-menu-entra .28s ease-out backwards;
            }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(2) { animation-delay: .04s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(3) { animation-delay: .08s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(4) { animation-delay: .12s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(5) { animation-delay: .16s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(6) { animation-delay: .20s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(7) { animation-delay: .24s; }
            section[data-testid="stSidebar"] [class*="st-key-_sub_"] > :nth-child(n+8) { animation-delay: .28s; }
            @media (prefers-reduced-motion: reduce) {
                section[data-testid="stSidebar"] [class*="st-key-_sub_"] > * { animation: none; }
            }
            </style>"""

# abas/home_v2.py — atalhos, alertas e KPIs da tela inicial
_CSS_TELA_HOME_V2 = """
<style>
/* ── Botões de acesso rápido (só eles: o resto da página usa o botão padrão) ── */
.st-key-hv2_atalhos div[data-testid="stButton"] > button {
    height: 64px !important;
    font-size: .92rem !important;
    font-weight: 500 !important;
    border-radius: 10px !important;
    border: 1.5px solid var(--border, #d0dce8) !important;
    background: var(--card-bg, #f7fafd) !important;
    color: var(--text-primary, #1a3550) !important;
    transition: background .15s, border-color .15s, box-shadow .15s !important;
    white-space: normal !important;
    line-height: 1.25 !important;
    padding: 0.4rem .8rem !important;
}
.st-key-hv2_atalhos div[data-testid="stButton"] > button:hover {
    background: var(--bg-secondary, #e6f0fa) !important;
    border-color: var(--accent, #2E75B6) !important;
    box-shadow: 0 2px 8px rgba(0,0,0,.18) !important;
}
/* ── Faixa de alerta crítico ─────────────────────────────────────────── */
.alerta-card {
    border-radius: 9px;
    padding: 10px 13px;
    margin-bottom: 7px;
    border-left: 4px solid;
    font-size: .84rem;
    min-height: 112px;
    box-sizing: border-box;
}
/* ── KPI bar ─────────────────────────────────────────────────────────── */
.kpi-box {
    border-radius: 10px;
    padding: 12px 16px;
    text-align: center;
    border: 1px solid var(--border, #dde3ec);
    background: var(--card-bg, #f8fafd);
}
.kpi-num  { font-size: 1.8rem; font-weight: 800; line-height: 1.1; }
.kpi-lbl  { font-size: .75rem; color: var(--text-primary, #555); opacity: .78; margin-top: 2px; }
</style>
"""

# abas/configuracoes_tema.py — editor da ordem do menu
_CSS_TELA_MENU_ORDEM = """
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

# abas/escala.py — modo tabela do mapa de escala
_CSS_TELA_ESCALA_TABELA = """
                <style>
                .block-container { padding-left: 1rem !important; padding-right: 1rem !important; max-width: 95% !important; }
                [data-testid="stDataFrame"] { height: auto; max-height: 800px; }
                </style>
            """

# atestados, banco de horas, 13º, ocorrências, WhatsApp — abas maiores
_CSS_TELA_ABAS_GRANDES = """
        <style>
        div[data-testid="stTabs"] [role="tab"] p {
            font-size: 1.05rem !important;
            font-weight: 600 !important;
        }
        div[data-testid="stTabs"] [role="tab"] {
            padding: 10px 20px !important;
        }
        </style>
    """

# utils/epi.py — abas maiores (mesmo efeito, texto do EPI)
_CSS_TELA_ABAS_GRANDES_EPI = """
        <style>
        div[data-testid="stTabs"] [role="tab"] p {
            font-size: 1.05rem !important; font-weight: 600 !important;
        }
        div[data-testid="stTabs"] [role="tab"] {
            padding: 10px 20px !important;
        }
        </style>
    """

# utils/ficha_funcionario.py — painel 360° do funcionário
_CSS_TELA_FICHA_P360 = """
    <style>
    .p360-avatar{width:52px;height:52px;border-radius:50%;background:#E1F5EE;
        display:flex;align-items:center;justify-content:center;
        font-weight:600;font-size:16px;color:#0F6E56;flex-shrink:0}
    .p360-badge{display:inline-flex;align-items:center;gap:4px;font-size:11px;
        font-weight:500;padding:2px 9px;border-radius:20px;margin:2px 3px 2px 0}
    /* .p360-badge.x + !important: o tema força a cor de todo span (texto claro
       no tema escuro), e o selo tem fundo claro próprio */
    .p360-badge.p360-ok  {background:#E1F5EE;color:#0F6E56 !important}
    .p360-badge.p360-warn{background:#FAEEDA;color:#854F0B !important}
    .p360-badge.p360-err {background:#FCEBEB;color:#A32D2D !important}
    .p360-badge.p360-info{background:#E6F1FB;color:#185FA5 !important}
    .p360-badge.p360-gray{background:#F1EFE8;color:#5F5E5A !important}
    .p360-card{background:var(--color-background-primary);border:0.5px solid var(--color-border-tertiary);
        border-radius:12px;padding:14px 16px;height:100%}
    .p360-metric-val{font-size:24px;font-weight:600;color:var(--color-text-primary);line-height:1.2}
    .p360-metric-lbl{font-size:12px;color:var(--color-text-secondary);margin-top:3px}
    .p360-section{font-size:11px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;
        color:var(--color-text-secondary);margin:16px 0 6px}
    .p360-row{display:flex;justify-content:space-between;align-items:center;
        padding:7px 0;border-bottom:0.5px solid var(--color-border-tertiary);font-size:13px}
    .p360-row:last-child{border-bottom:none}
    .p360-tl{display:flex;gap:10px;padding:6px 0;border-bottom:0.5px solid var(--color-border-tertiary)}
    .p360-tl:last-child{border-bottom:none}
    .p360-dot{width:8px;height:8px;border-radius:50%;margin-top:5px;flex-shrink:0}
    .p360-alert-bar{border-left:3px solid;padding:8px 12px;border-radius:0 8px 8px 0;
        margin-bottom:6px;font-size:13px}
    .p360-alert-err{border-color:#E24B4A;background:#FCEBEB;color:#A32D2D}
    .p360-alert-warn{border-color:#EF9F27;background:#FAEEDA;color:#854F0B}
    .p360-alert-ok{border-color:#1D9E75;background:#E1F5EE;color:#0F6E56}
    </style>
    """

# utils/funcionarios_cadastro.py — seções da ficha de admissão
_CSS_TELA_CADASTRO_FICHA = """
        <style>
        .ficha-section {
            background: var(--background-color,#f8f9fb);
            border: 1px solid rgba(30,90,180,0.18);
            border-left: 4px solid #1d74e7;
            border-radius: 0 8px 8px 0;
            padding: 8px 14px 4px;
            margin: 6px 0 10px;
        }
        .ficha-section-title {
            font-size: 11px;
            font-weight: 700;
            letter-spacing: .8px;
            text-transform: uppercase;
            color: #1d74e7;
            margin-bottom: 6px;
        }
        </style>
        """

# login — tema claro (soma ao botão de tema)
_CSS_TELA_LOGIN_CLARO = """
<style>
  .stApp::before { background: rgba(238,243,250,0.90) !important; }  /* cobre o fundo escuro; o logo fica leve */
  .login-card, [data-testid="stForm"] {
      background: rgba(255,255,255,0.82) !important;
      border-color: rgba(15,36,68,0.12) !important;
      box-shadow: 0 24px 60px rgba(15,36,68,0.16) !important;
  }
  .login-title { color: #0f2444 !important; text-shadow: none !important; }
  .login-sub { color: rgba(15,36,68,0.62) !important; }
  .stTextInput label, [data-testid="stTextInput"] label, div[data-testid="stForm"] label {
      color: rgba(15,36,68,0.82) !important;
  }
  .stTextInput input, [data-testid="stTextInput"] input, div[data-testid="stForm"] input {
      background: #ffffff !important; border-color: rgba(15,36,68,0.22) !important;
      color: #0f2444 !important; caret-color: #0f2444 !important;
  }
  [data-testid="stTextInputRootElement"] { background: #ffffff !important; }
  .stTextInput input::placeholder { color: rgba(15,36,68,0.40) !important; }
  [data-testid="stTextInput"] button svg { fill: rgba(15,36,68,0.55) !important; stroke: rgba(15,36,68,0.55) !important; }
  .st-key-login_btn_tema button { background: rgba(255,255,255,0.85) !important; color: #0f2444 !important;
                                  border-color: rgba(15,36,68,0.20) !important; }
  .st-key-login_btn_tema button p { color: #0f2444 !important; }
  .login-esqueceu { color: rgba(15,36,68,0.65) !important; }
</style>
"""

# login — botão claro/escuro
_CSS_TELA_LOGIN_BTN_TEMA = """<style>
      .st-key-login_btn_tema { margin-left: auto !important; width: fit-content !important; }
      .st-key-login_btn_tema button { background: rgba(255,255,255,0.08) !important; color: #ffffff !important;
          border: 1px solid rgba(255,255,255,0.22) !important; border-radius: 999px !important; }
      .st-key-login_btn_tema button p { color: #ffffff !important; font-size: .85rem !important; }
    </style>"""

_CSS_TELAS: dict[str, str] = {
    "app_layout": _CSS_TELA_APP_LAYOUT,
    "busca_sidebar": _CSS_TELA_BUSCA_SIDEBAR,
    "menu_lateral": _CSS_TELA_MENU_LATERAL,
    "home_v2": _CSS_TELA_HOME_V2,
    "menu_ordem": _CSS_TELA_MENU_ORDEM,
    "escala_tabela": _CSS_TELA_ESCALA_TABELA,
    "abas_grandes": _CSS_TELA_ABAS_GRANDES,
    "abas_grandes_epi": _CSS_TELA_ABAS_GRANDES_EPI,
    "ficha_p360": _CSS_TELA_FICHA_P360,
    "cadastro_ficha": _CSS_TELA_CADASTRO_FICHA,
}


def aplicar_css(nome: str, onde=None) -> None:
    """Injeta o bloco CSS da tela ``nome`` (chave de _CSS_TELAS).

    onde: container do Streamlit (ex.: st.sidebar); padrão é a página (st).
    """
    (onde or st).markdown(_CSS_TELAS[nome], unsafe_allow_html=True)


def aplicar_css_login_fundo(_url_bg_extra: str, _size_extra: str) -> None:
    """Fundo da tela de login (gradiente + logo). Recebe os trechos já montados em auth_ui."""
    st.markdown(f"""
    <style>
      /* ── esconde chrome do Streamlit ── */
      header[data-testid="stHeader"],
      [data-testid="stSidebar"],
      [data-testid="stToolbar"],
      [data-testid="stDecoration"],
      footer {{ display: none !important; }}

      /* ── fundo gradiente azul escuro + logo ── */
      .stApp {{
          background-color: #0a1628 !important;
          background-image:
            linear-gradient(145deg,
              rgba(10,22,40,0.92) 0%,
              rgba(15,36,68,0.88) 45%,
              rgba(22,46,82,0.85) 75%,
              rgba(10,22,40,0.92) 100%){_url_bg_extra} !important;
          background-repeat: no-repeat !important;
          background-position: center center !important;
          background-size:
            100% 100%{_size_extra} !important;
          background-attachment: fixed !important;
          min-height: 100vh;
      }}

      /* ── overlay sobre o logo para não "poluir" ── */
      .stApp::before {{
          content: "";
          position: fixed;
          inset: 0;
          background: rgba(10, 22, 40, 0.42);
          pointer-events: none;
          z-index: 0;
      }}

      /* ── container principal: centraliza o card ── */
      .main .block-container {{
          min-height: 100vh;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          padding: 0 1rem 2rem !important;
          max-width: 440px !important;
          position: relative;
          z-index: 1;
          /* Centraliza o card horizontalmente na janela toda */
          margin-left: auto !important;
          margin-right: auto !important;
      }}

      /* Garante que .main ocupe toda a largura e centralize o block-container */
      .main {{
          display: flex !important;
          justify-content: center !important;
          align-items: stretch !important;
          width: 100% !important;
          min-height: 100vh !important;
          padding: 0 !important;
      }}

      /* ── card de login (glass-morphism) ── */
      .login-card {{
          background: rgba(255,255,255,0.05);
          backdrop-filter: blur(28px) saturate(1.6);
          -webkit-backdrop-filter: blur(28px) saturate(1.6);
          border: 1px solid rgba(255,255,255,0.12);
          border-bottom: none;
          border-radius: 20px 20px 0 0;
          padding: 2.4rem 2.2rem 1.8rem;
          width: 100%;
          box-shadow:
            0 2px 0 rgba(255,255,255,0.06) inset,
            0 28px 72px rgba(0,0,0,0.60);
      }}

      /* ── área do formulário Streamlit — "fundo" contínuo com o card ── */
      [data-testid="stForm"] {{
          background: rgba(255,255,255,0.05) !important;
          backdrop-filter: blur(28px) !important;
          -webkit-backdrop-filter: blur(28px) !important;
          border: 1px solid rgba(255,255,255,0.12) !important;
          border-top: none !important;
          border-radius: 0 0 20px 20px !important;
          padding: 1.4rem 2.2rem 1.8rem !important;
          width: 100%;
          box-shadow: 0 28px 72px rgba(0,0,0,0.60) !important;
      }}

      /* ── logo no card ── */
      .login-logo {{
          display: flex;
          justify-content: center;
          margin-bottom: 0.7rem;
      }}
      .login-logo img {{
          width: 100px;
          height: 100px;
          object-fit: contain;
          filter: drop-shadow(0 6px 20px rgba(0,0,0,0.55));
          border-radius: 50%;
      }}

      /* ── textos ── */
      .login-title {{
          text-align: center;
          font-size: 1.55rem;
          font-weight: 800;
          color: #ffffff !important;
          letter-spacing: .4px;
          margin-bottom: .25rem;
          text-shadow: 0 2px 14px rgba(0,0,0,0.5);
      }}
      .login-divider {{
          width: 36px; height: 3px;
          background: linear-gradient(90deg,#2e7de9,#5ba4f5);
          border-radius: 4px;
          margin: 0 auto .85rem;
      }}
      .login-sub {{
          text-align: center;
          color: rgba(255,255,255,0.46);
          font-size: .81rem;
          letter-spacing: .3px;
      }}

      /* ── labels dos inputs ── */
      .stTextInput label,
      [data-testid="stTextInput"] label,
      [data-baseweb="form-control"] label,
      div[data-testid="stForm"] label {{
          color: rgba(255,255,255,0.75) !important;
          font-size: .84rem !important;
          font-weight: 500 !important;
      }}

      /* ── campos de texto ── */
      .stTextInput input,
      [data-baseweb="input"] input,
      [data-testid="stTextInput"] input,
      div[data-testid="stForm"] input {{
          background: rgba(255,255,255,0.08) !important;
          border: 1px solid rgba(255,255,255,0.18) !important;
          border-radius: 10px !important;
          color: #ffffff !important;
          caret-color: #ffffff !important;
          padding: .58rem .85rem !important;
          font-size: .92rem !important;
      }}
      [data-baseweb="input"],
      [data-baseweb="base-input"],
      [data-testid="stTextInputRootElement"] {{  /* 1.65: o fundo claro do tema fica aqui */
          background: rgba(255,255,255,0.08) !important;
          border-radius: 10px !important;
      }}
      .stTextInput input:focus,
      [data-baseweb="input"] input:focus {{
          border-color: #3d8ef0 !important;
          box-shadow: 0 0 0 3px rgba(61,142,240,0.28) !important;
          background: rgba(255,255,255,0.12) !important;
          outline: none !important;
      }}
      .stTextInput input::placeholder,
      [data-baseweb="input"] input::placeholder {{
          color: rgba(255,255,255,0.28) !important;
      }}

      /* ── ícone do olho no campo de senha ── */
      [data-baseweb="input"] button svg,
      [data-testid="stTextInput"] button svg {{
          fill: rgba(255,255,255,0.55) !important;
          stroke: rgba(255,255,255,0.55) !important;
      }}

      /* ── botão primário ── */
      .stFormSubmitButton button,
      .stFormSubmitButton > button,
      div[data-testid="stForm"] .stFormSubmitButton button {{
          background: linear-gradient(135deg,#1d74e7 0%,#0c52b8 100%) !important;
          border: none !important;
          border-radius: 10px !important;
          color: #ffffff !important;
          font-weight: 700 !important;
          font-size: .95rem !important;
          padding: .65rem 1rem !important;
          margin-top: .3rem;
          width: 100% !important;
          box-shadow: 0 6px 20px rgba(29,116,231,0.48) !important;
          transition: opacity .15s, transform .12s !important;
          letter-spacing: .3px;
          cursor: pointer;
      }}
      .stFormSubmitButton button:hover {{
          opacity: .88 !important;
          transform: translateY(-1px) !important;
      }}
      .stFormSubmitButton button:active {{
          transform: translateY(0) !important;
      }}

      /* ── alertas ── */
      .stAlert {{ border-radius: 10px !important; }}

      /* ── aviso "esqueceu a senha" abaixo do Entrar ── */
      .login-esqueceu {{
          text-align: center;
          color: rgba(255,255,255,0.62) !important;
          font-size: .82rem;
          margin-top: .2rem;
      }}

      /* ── remove fundo branco do bloco padrão do Streamlit ── */
      .main, [data-testid="stAppViewContainer"] {{
          background: transparent !important;
      }}
    </style>
    """, unsafe_allow_html=True)


def aplicar_css_login_botao_tema(claro: bool) -> None:
    """Botão claro/escuro do login; no tema claro soma o CSS que clareia a tela."""
    st.markdown(_CSS_TELA_LOGIN_BTN_TEMA + (_CSS_TELA_LOGIN_CLARO if claro else ""), unsafe_allow_html=True)


def aplicar_css_periodo_ativo(cor: str, borda: str) -> None:
    """Faixa colorida do período operacional ativo (utils/periodo_empresa.py)."""
    st.markdown(
        f"""<style>
        [data-testid="stVerticalBlockBorderWrapper"]:has(
            p[style*="{cor}"]
        ) {{
            background: {cor}1f !important;
            border-color: {borda} !important;
            border-width: 2px !important;
            border-radius: 12px !important;
        }}
        </style>""",
        unsafe_allow_html=True,
    )


def aplicar_css_periodo_destino(cfg: dict) -> None:
    """Destaque do período a ativar (utils/periodo_empresa.py); cfg = PERIODOS[periodo]."""
    st.markdown(
        f"""<style>
        [data-testid="stVerticalBlock"] > [data-testid="stMarkdownContainer"]:has(
            p[style*="{cfg['cor']}"]
        ) {{
            background: {cfg['cor']}1f;
            border-left: 4px solid {cfg['cor_borda']};
            border-radius: 8px;
            padding: .85rem 1.1rem;
            margin-bottom: .5rem;
        }}
        </style>""",
        unsafe_allow_html=True,
    )
