# -*- coding: utf-8 -*-
"""
HTML/JS da janela do launcher (tela de loading e controle de zoom).
Extraído de launcher.py; lá ficam os wrappers html_loading() / js_zoom()
que injetam versão, pastas da logo e limites de zoom.

Não importa launcher.py: ele roda como __main__ e seria executado de novo.
"""


# ── HTML de loading ───────────────────────────────────────────────────────────
def html_loading(versao: str, pastas_logo: list) -> str:
    """Tela de loading com a logo real animada (pulse + spin suave)."""
    import base64, os

    # Tenta carregar a logo do disco para embutir em base64
    logo_b64 = ""
    logo_tag  = ""
    for tentativa in [os.path.join(_p, "logo.png") for _p in pastas_logo]:
        if os.path.isfile(tentativa):
            try:
                with open(tentativa, "rb") as _f:
                    logo_b64 = base64.b64encode(_f.read()).decode()
                logo_tag = f'<img src="data:image/png;base64,{logo_b64}" class="logo" alt="Kitagawa">'
                break
            except Exception:
                pass

    # Fallback: ícone K em CSS caso a logo não seja encontrada
    if not logo_tag:
        logo_tag = '<div class="logo-fallback">K</div>'

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
    display:flex; align-items:center; justify-content:center;
    height:100vh; font-family:'Segoe UI',Arial,sans-serif; color:white;
    overflow:hidden;
  }}
  .box {{ text-align:center; user-select:none; }}

  /* ── Logo animada ── */
  .logo {{
    width: 120px;
    height: 120px;
    border-radius: 50%;
    margin-bottom: 22px;
    animation: pulse 2s ease-in-out infinite, floatY 3s ease-in-out infinite;
    filter: drop-shadow(0 0 18px rgba(141,198,63,0.55));
  }}
  .logo-fallback {{
    width:120px; height:120px; border-radius:50%;
    background:linear-gradient(135deg,#8dc63f,#4a7c1e);
    display:flex; align-items:center; justify-content:center;
    font-size:64px; font-weight:900; color:white;
    margin:0 auto 22px;
    animation: pulse 2s ease-in-out infinite, floatY 3s ease-in-out infinite;
    box-shadow:0 0 24px rgba(141,198,63,0.5);
  }}

  @keyframes pulse {{
    0%,100% {{ transform: scale(1);    filter: drop-shadow(0 0 18px rgba(141,198,63,0.55)); }}
    50%      {{ transform: scale(1.06); filter: drop-shadow(0 0 32px rgba(141,198,63,0.85)); }}
  }}
  @keyframes floatY {{
    0%,100% {{ margin-top:0;    }}
    50%      {{ margin-top:-8px; }}
  }}

  h1 {{ font-size:1.9rem; font-weight:700; margin-bottom:5px;
        letter-spacing:.5px; }}
  .ver {{ font-size:.82rem; color:#8dc63f; margin-bottom:34px;
          letter-spacing:1px; text-transform:uppercase; }}

  /* ── Barra de progresso ── */
  .track {{
    width:300px; height:5px; background:rgba(255,255,255,.12);
    border-radius:3px; overflow:hidden; margin:0 auto 14px;
  }}
  .bar {{
    height:100%;
    background:linear-gradient(90deg,#8dc63f,#4a7c1e,#8dc63f);
    background-size:200% 100%;
    border-radius:3px;
    animation: slide 1.8s ease-in-out infinite,
               shimmer 2s linear infinite;
  }}
  @keyframes slide {{
    0%   {{ width:0%;  margin-left:0; }}
    50%  {{ width:65%; margin-left:0; }}
    100% {{ width:0%;  margin-left:100%; }}
  }}
  @keyframes shimmer {{
    0%   {{ background-position: 200% 0; }}
    100% {{ background-position: -200% 0; }}
  }}

  .status {{ font-size:.8rem; color:#94a3b8; letter-spacing:.3px; }}

  /* ── Pontos animados no texto ── */
  .dots::after {{
    content: '';
    animation: dots 1.5s steps(4, end) infinite;
  }}
  @keyframes dots {{
    0%   {{ content: '';    }}
    25%  {{ content: '.';   }}
    50%  {{ content: '..';  }}
    75%  {{ content: '...'; }}
    100% {{ content: '';    }}
  }}
</style>
</head>
<body>
<div class="box">
  {logo_tag}
  <h1>Sistema Kitagawa</h1>
  <p class="ver">v{versao}</p>
  <div class="track"><div class="bar"></div></div>
  <p class="status">Iniciando o sistema<span class="dots"></span></p>
</div>
</body>
</html>"""


# ── JS de controle de zoom (injetado após carregar a página) ──────────────────
def js_zoom(zoom_inicial: int, zoom_min: int, zoom_max: int, zoom_passo: int) -> str:
    """
    Retorna o JS que:
      1. Aplica zoom inicial via document.body.style.zoom
      2. Intercepta Ctrl+Scroll para ajustar zoom
      3. Intercepta Ctrl++ / Ctrl+- / Ctrl+0
      4. Mostra um indicador flutuante com slider e botões +/-
      5. Persiste o zoom via pywebview.api.salvar_zoom(valor)
    """
    return f"""
(function() {{
  var zoom = {zoom_inicial};
  var MIN  = {zoom_min};
  var MAX  = {zoom_max};
  var STEP = {zoom_passo};

  function aplicar() {{
    /* zoom no elemento html — igual ao zoom nativo do Chrome.
       Quando html tem zoom:0.9, o Streamlit enxerga viewport 11% maior
       e expande o layout para preencher, sem espaço morto. */
    document.documentElement.style.zoom = zoom + '%';

    /* Remove transform que estava causando espaço branco */
    document.body.style.transform  = '';
    document.body.style.width      = '';
    document.body.style.height     = '';

    /* Dispara resize para o Streamlit recalcular colunas */
    setTimeout(function() {{
      window.dispatchEvent(new Event('resize'));
    }}, 80);

    /* Atualiza indicadores da UI */
    var el = document.getElementById('_kit_zoom_val');
    var sl = document.getElementById('_kit_zoom_sl');
    if (el) el.textContent = zoom + '%';
    if (sl) sl.value = zoom;

    /* Persiste via API pywebview */
    try {{ window.pywebview.api.salvar_zoom(zoom); }} catch(e) {{}}
  }}

  /* ── Painel flutuante ─────────────────────────────────────────────── */
  var painel = document.createElement('div');
  painel.id  = '_kit_zoom_painel';
  painel.innerHTML = `
    <div id="_kit_zoom_inner" style="
      display:flex; align-items:center; gap:6px;
      background:rgba(20,30,50,.82); backdrop-filter:blur(6px);
      border:1px solid rgba(255,255,255,.15); border-radius:22px;
      padding:6px 12px; color:#fff; font-size:13px;
      font-family:'Segoe UI',Arial,sans-serif; user-select:none;
      box-shadow:0 4px 16px rgba(0,0,0,.35);
    ">
      <span style="opacity:.7; font-size:15px;">🔍</span>
      <button id="_kit_zoom_m" style="
        background:none; border:none; color:#fff; font-size:18px;
        cursor:pointer; padding:0 4px; line-height:1; opacity:.85;
      " title="Zoom - (Ctrl+-)">−</button>
      <input id="_kit_zoom_sl" type="range"
        min="{zoom_min}" max="{zoom_max}" step="{zoom_passo}" value="${{zoom}}"
        style="width:90px; accent-color:#ff4b4b; cursor:pointer;"
        title="Arraste para ajustar o zoom"
      />
      <button id="_kit_zoom_p" style="
        background:none; border:none; color:#fff; font-size:18px;
        cursor:pointer; padding:0 4px; line-height:1; opacity:.85;
      " title="Zoom + (Ctrl++)">+</button>
      <span id="_kit_zoom_val" style="
        min-width:38px; text-align:right; font-weight:500; opacity:.9;
      ">${{zoom}}%</span>
      <button id="_kit_zoom_r" style="
        background:none; border:none; color:#aaa; font-size:10px;
        cursor:pointer; padding:0 2px; opacity:.7;
      " title="Zoom padrão (Ctrl+0)">↺</button>
    </div>
  `;
  Object.assign(painel.style, {{
    position:'fixed', bottom:'14px', right:'14px', zIndex:'2147483647',
  }});
  document.body.appendChild(painel);

  /* Eventos dos botões */
  document.getElementById('_kit_zoom_m').onclick = function() {{
    zoom = Math.max(MIN, zoom - STEP); aplicar();
  }};
  document.getElementById('_kit_zoom_p').onclick = function() {{
    zoom = Math.min(MAX, zoom + STEP); aplicar();
  }};
  document.getElementById('_kit_zoom_r').onclick = function() {{
    zoom = 100; aplicar();
  }};
  document.getElementById('_kit_zoom_sl').oninput = function() {{
    zoom = parseInt(this.value); aplicar();
  }};

  /* Ctrl+Scroll */
  window.addEventListener('wheel', function(e) {{
    if (!e.ctrlKey) return;
    e.preventDefault();
    zoom = e.deltaY < 0
      ? Math.min(MAX, zoom + STEP)
      : Math.max(MIN, zoom - STEP);
    aplicar();
  }}, {{ passive: false }});

  /* Ctrl++ / Ctrl+- / Ctrl+0 */
  window.addEventListener('keydown', function(e) {{
    if (!e.ctrlKey) return;
    if (e.key === '+' || e.key === '=') {{
      e.preventDefault(); zoom = Math.min(MAX, zoom + STEP); aplicar();
    }} else if (e.key === '-') {{
      e.preventDefault(); zoom = Math.max(MIN, zoom - STEP); aplicar();
    }} else if (e.key === '0') {{
      e.preventDefault(); zoom = 100; aplicar();
    }}
  }});

  aplicar();
}})();
"""
