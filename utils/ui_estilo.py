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
    cabecalho_pagina(titulo, ...)   — h1 + subtítulo padronizado
    card_metrica(label, valor, ...) — card HTML de métrica simples
    divisor_secao(label)            — divisor com label centralizado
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
    --kit-muted:   rgba(26,32,53,.55);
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
    /* border-radius */
    --kit-radius-sm: 4px;
    --kit-radius-md: 8px;
    --kit-radius-lg: 12px;
"""

# ─── CSS de componentes ───────────────────────────────────────────────────────
# Usa apenas tokens --kit-* para que funcione em todos os temas.

_KIT_COMPONENTS = """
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
/* ── Mobile responsivo (≤ 640px) ────────────────────────────────────────── */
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
    .stButton > button,
    .stDownloadButton > button { min-height: 44px !important; }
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


def cabecalho_pagina(titulo: str, subtitulo: str = "", icone: str = "") -> None:
    """Renderiza cabeçalho de página com título e subtítulo opcional."""
    _titulo = f"{icone} {titulo}" if icone else titulo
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
    _icone = f'<span style="margin-right:4px">{icone}</span>' if icone else ""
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
