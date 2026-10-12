# =================================================================
# THEME_WEB.PY — Cores e componentes visuais do módulo de abastecimento
# Dentro do RH a aba segue o tema claro/escuro do sistema: só as cores
# dos cartões e gráficos vêm daqui (o CSS global do app antigo mudava o
# RH inteiro e não é aplicado).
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
}
DEFAULT_THEME = "Kitagawa"
DEFAULT_LIGHT = "Kitagawa Claro"


def get_theme(name: str = None) -> dict:
    """Paleta do tema pedido; sem nome, a que combina com o tema atual do RH."""
    if name is None:
        try:
            escuro = st.context.theme.type == "dark"
        except Exception:
            escuro = False
        name = DEFAULT_THEME if escuro else DEFAULT_LIGHT
    return THEMES.get(name, THEMES[DEFAULT_LIGHT])


def css_modulo():
    """CSS só dos componentes do módulo (ícones, cabeçalho e cartões)."""
    t = get_theme()
    st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,400,0..1,0&display=block');
.ic {{
    font-family: 'Material Symbols Rounded'; font-weight: normal; font-style: normal;
    font-size: 1.15em; line-height: 1; display: inline-block; vertical-align: -0.2em;
    letter-spacing: normal; text-transform: none; white-space: nowrap;
    font-feature-settings: 'liga'; -webkit-font-smoothing: antialiased;
}}
.pg-head h2 .ic {{ color: {t['C_ACCENT']}; margin-right: 6px; }}
.kpi .kpi-rot .ic {{ font-size: 15px; margin-right: 4px; color: var(--kpi-cor, {t['C_ACCENT']}); }}
.pg-head {{ margin: 4px 0 14px 0; padding-bottom: 10px; border-bottom: 1px solid {t['C_BORDER']}; }}
.pg-head h2 {{ margin: 0; padding: 0; font-size: 1.6rem; }}
.pg-head p  {{ margin: 2px 0 0 0; opacity: .75; font-size: .9rem; }}
.kpi-grid {{ display: grid; gap: 12px; margin: 6px 0 14px 0;
             grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); }}
.kpi {{
    background: {t['C_SURFACE']}; border: 1px solid {t['C_BORDER']};
    border-left: 4px solid var(--kpi-cor, {t['C_ACCENT']});
    border-radius: 12px; padding: 14px 16px;
}}
.kpi .kpi-rot {{ color: {t['C_MUTED']}; font-size: 12px; font-weight: 600;
                 text-transform: uppercase; letter-spacing: .5px; }}
.kpi .kpi-val {{ color: {t['C_TEXT']}; font-size: 1.45rem; font-weight: 800;
                 margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.kpi .kpi-sub {{ color: {t['C_MUTED']}; font-size: 12px; margin-top: 2px; }}
.kpi .kpi-sub.up   {{ color: {t['C_DANGER']}; }}
.kpi .kpi-sub.down {{ color: {t['C_SUCCESS']}; }}
</style>
""", unsafe_allow_html=True)


# ── Componentes visuais compartilhados ────────────────────────────
def icone(nome: str) -> str:
    """Ícone de traço (Material Symbols) para usar dentro de HTML."""
    return f'<span class="ic">{nome}</span>'


def cabecalho(titulo: str, subtitulo: str = "", icon: str = ""):
    sub = f"<p>{subtitulo}</p>" if subtitulo else ""
    ic  = icone(icon) if icon else ""
    st.markdown(f'<div class="pg-head"><h2>{ic}{titulo}</h2>{sub}</div>',
                unsafe_allow_html=True)


def kpis(cartoes: list):
    """Grade de cartões. Cada cartão: (rótulo, valor, subtítulo, cor, classe).
    Os três últimos são opcionais; classe "up"/"down" colore o subtítulo."""
    html = []
    for c in cartoes:
        rot, val = re.sub(r":material/(\w+):\s*", lambda m: icone(m.group(1)), c[0]), c[1]
        sub  = c[2] if len(c) > 2 and c[2] else ""
        cor  = f' style="--kpi-cor:{c[3]}"' if len(c) > 3 and c[3] else ""
        cls  = c[4] if len(c) > 4 and c[4] else ""
        sub_html = f'<div class="kpi-sub {cls}">{sub}</div>' if sub else ""
        html.append(f'<div class="kpi"{cor}><div class="kpi-rot">{rot}</div>'
                    f'<div class="kpi-val">{val}</div>{sub_html}</div>')
    st.markdown(f'<div class="kpi-grid">{"".join(html)}</div>',
                unsafe_allow_html=True)


def layout_grafico(fig, t: dict, titulo: str = "", altura: int = 340):
    """Visual padrão dos gráficos Plotly, com números no formato brasileiro."""
    fig.update_layout(
        title=dict(text=titulo, x=0, xanchor="left",
                   font=dict(color=t["C_TEXT"], size=14, family="Montserrat, Inter, sans-serif")),
        paper_bgcolor=t["C_SURFACE"], plot_bgcolor=t["C_SURFACE"],
        font=dict(color=t["C_MUTED"], size=11, family="Inter, sans-serif"),
        separators=",.", height=altura,
        margin=dict(l=70, r=20, t=55 if titulo else 15, b=45),
        hoverlabel=dict(bgcolor=t["C_SURFACE"], font_color=t["C_TEXT"],
                        bordercolor=t["C_BORDER"]),
        legend=dict(font=dict(color=t["C_TEXT"]), orientation="h",
                    yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig.update_xaxes(gridcolor=t["C_BORDER"], zerolinecolor=t["C_BORDER"], automargin=True)
    fig.update_yaxes(gridcolor=t["C_BORDER"], zerolinecolor=t["C_BORDER"], automargin=True)
    return fig


def rgba(hex_cor: str, alfa: float) -> str:
    h = hex_cor.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alfa})"
