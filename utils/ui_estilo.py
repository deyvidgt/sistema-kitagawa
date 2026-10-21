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
