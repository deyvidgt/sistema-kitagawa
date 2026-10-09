"""Comandos executados no navegador: cookie da sessão de login e tema claro/escuro.

O Streamlit lê o tema do localStorage (chave stActiveTheme-<caminho da página>-v2) quando a página carrega;
por isso trocar o tema grava essa chave para todas as páginas do sistema e recarrega a página.
O login continua ativo depois de recarregar graças ao cookie de sessão (ver auth.py).
"""
from __future__ import annotations

import json

import streamlit as st

COOKIE = "kitagawa_sessao"
PARAM_SESSAO = "sessao"
TEMAS = {"auto": "System", "claro": "Light", "escuro": "Dark"}
NOMES_TEMA = {"auto": "🖥️ Automático (igual ao aparelho)", "claro": "☀️ Claro", "escuro": "🌙 Escuro"}

# caminhos das páginas (url_path do app.py); a página inicial é a raiz
PAGINAS = ["", "painel", "avisos", "estoque", "validades", "movimentar", "historico", "relatorios", "cadastros",
           "configuracoes", "auditoria", "dados"]


def _js(codigo: str):
    """Roda o código no navegador dentro de um quadro invisível (mesma origem do sistema).

    Um iframe novo é criado sempre que o código muda, então o script SEMPRE executa — com st.html o
    Streamlit às vezes reaproveita o bloco anterior e o script não roda de novo.
    Dentro do código use W (a janela do sistema): W.document.cookie, W.localStorage, W.location.
    """
    st.iframe(f"<script>(function(){{var W = window.parent; {codigo}}})();</script>", height=1, tab_index=-1)


def gravar_cookie(token: str, dias: float):
    segundos = int(dias * 86400)
    _js(f"""
      var seguro = W.location.protocol === 'https:' ? '; Secure' : '';
      W.document.cookie = '{COOKIE}=' + {json.dumps(token)} + '; path=/; max-age={segundos}; SameSite=Lax' + seguro;
      // cópia no armazenamento do navegador (usada por recuperar_sessao)
      try {{ W.localStorage.setItem('{COOKIE}', JSON.stringify({{t: {json.dumps(token)}, ate: Date.now() + {segundos} * 1000}})); }} catch (e) {{}}
    """)


def apagar_cookie():
    _js(f"""
      W.document.cookie = '{COOKIE}=; path=/; max-age=0; SameSite=Lax';
      try {{ W.localStorage.removeItem('{COOKIE}'); }} catch (e) {{}}
    """)


def recuperar_sessao():
    """Depois do F5, entrega ao servidor o token guardado no navegador, pelo endereço (?{PARAM_SESSAO}=...).

    No Streamlit Cloud o cookie fica gravado no navegador mas nem sempre chega ao servidor ao recarregar
    a página; o servidor lê o token do endereço, confere no banco e o remove do endereço em seguida.
    """
    _js(f"""
      var token = null;
      var m = W.document.cookie.match(/(?:^|; ){COOKIE}=([^;]+)/);
      if (m) token = decodeURIComponent(m[1]);
      if (!token) {{
        try {{
          var g = JSON.parse(W.localStorage.getItem('{COOKIE}') || 'null');
          if (g && g.t && g.ate > Date.now()) token = g.t;
        }} catch (e) {{}}
      }}
      var url = new URL(W.location.href);
      if (token && !url.searchParams.has('{PARAM_SESSAO}')) {{
        url.searchParams.set('{PARAM_SESSAO}', token);
        // o quadro não pode recarregar a página (bloqueio do navegador); quem recarrega é a própria página
        var s = W.document.createElement('script');
        s.textContent = 'location.replace(' + JSON.stringify(url.toString()) + ');';
        W.document.head.appendChild(s);
      }}
    """)


def aplicar_tema(tema: str, recarregar: bool = True):
    """Grava o tema para todas as páginas. Só recarrega se algo mudou (evita recarregar em looping)."""
    valor = json.dumps(TEMAS.get(tema, "System"))
    paginas = json.dumps(PAGINAS)
    _js(f"""
      var atual = W.location.pathname;
      var paginas = {paginas};
      // base = caminho até a página atual (no Streamlit Cloud é algo como /~/+/)
      var base = atual;
      for (var i = 1; i < paginas.length; i++) {{
        var p = paginas[i];
        if (base === '/' + p || base.endsWith('/' + p)) {{ base = base.slice(0, base.length - p.length); break; }}
      }}
      if (!base.endsWith('/')) base += '/';
      var mudou = false;
      var caminhos = [atual];
      paginas.forEach(function (p) {{ caminhos.push(base + p, (base + p).replace(/\\/$/, '')); }});
      caminhos.forEach(function (caminho) {{
        if (!caminho) caminho = '/';
        var chave = 'stActiveTheme-' + caminho + '-v2';
        if (W.localStorage.getItem(chave) !== {json.dumps(valor)}) {{
          W.localStorage.setItem(chave, {json.dumps(valor)});
          if (caminho === atual) mudou = true;
        }}
      }});
      if (mudou && {json.dumps(recarregar)}) {{ setTimeout(function () {{ W.location.reload(); }}, 150); }}
    """)
