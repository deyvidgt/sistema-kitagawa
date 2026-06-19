# -*- coding: utf-8 -*-
"""
utils/capslock_detector.py
===========================
Detector de CapsLock para a tela de login — Sistema Kitagawa.

Exibe um aviso flutuante quando o usuário pressiona CapsLock enquanto
o campo de senha está ativo.

Uso:
    from utils.capslock_detector import injetar_detector_capslock
    injetar_detector_capslock()

Implementação:
    Usa st.components.v1.html (height=1, invisível) para injetar um script
    que escuta eventos keydown/keyup no documento pai.

    O componente é renderizado em CADA rerun da tela de login.
    st.components.v1.html() REUTILIZA o mesmo iframe quando o conteúdo e a
    posição na árvore são idênticos — sem flood de WebSocketClosedError.
    A deduplicação de event listeners é feita no JS via window.__kitCapsLockAtivo.

    Histórico de bugs:
      Bug 1 (resolvido): session_state guard impedia re-renderização → iframe
        desaparecia após o primeiro rerun → CapsLock parava de ser detectado.
      Bug 2 (resolvido): st.components.v1.iframe(src="data:...") é cross-origin
        no Chrome 88+ → window.parent.document inacessível → script não funcionava.
      Solução atual: stc.html() (srcdoc = same-origin) + sem guard de sessão.
"""

import streamlit as st

# Chave de session_state usada para deduplicar a injeção do detector.
# Mantida por compatibilidade; a lógica atual de deduplicação é feita
# via window.__kitCapsLockAtivo no lado JavaScript.
_SESSION_KEY: str = "_kit_capslock_ativo"

# Cadeia de fallbacks para injetar HTML+JS no Streamlit:
#   1. st.components.v1.html — usa srcdoc (same-origin) → window.parent acessível.
#      data: URI iframes são cross-origin no Chrome 88+ e bloqueiam window.parent.
#   2. st.html         — renderiza no mesmo DOM (sem iframe); scripts podem
#                        ser bloqueados pelo sandbox. Fallback seguro.
#   3. st.markdown     — fallback final mínimo (sem execução de script).

def _html_inject(html: str, height: int = 1, scrolling: bool = False) -> None:
    """
    Injeta HTML+JS usando a melhor API disponível.

    Ordem de preferência:
      1. st.components.v1.html — usa srcdoc (same-origin) → window.parent funciona.
         ATENÇÃO: st.components.v1.iframe com data: URI é cross-origin no Chrome 88+
         e impede o script de acessar window.parent.document — NÃO usar.
      2. st.html — sem execução de script (Streamlit >= 1.36), fallback visual.
      3. st.markdown unsafe_allow_html — fallback final mínimo.
    """
    # Tentativa 1: st.components.v1.html (srcdoc = same-origin → window.parent funciona)
    try:
        import streamlit.components.v1 as _stc
        _stc.html(html, height=max(height, 1), scrolling=scrolling)
        return
    except Exception:
        pass
    # Tentativa 2: st.html (Streamlit >= 1.36 — sem execução de script)
    try:
        st.html(html)
        return
    except Exception:
        pass
    # Tentativa 3: markdown (sem execução de script)
    st.markdown(html, unsafe_allow_html=True)


_SCRIPT = """
<script>
(function() {
    /* ── Evita registro duplo se o Streamlit reusar o iframe ── */
    if (window.__kitCapsLockAtivo) return;
    window.__kitCapsLockAtivo = true;

    var AVISO_ID = 'kit-caps-lock-aviso';
    var doc = window.parent.document;
    var win = window.parent;

    /* ── Cria o elemento de aviso no documento pai ── */
    function criarAviso() {
        if (doc.getElementById(AVISO_ID)) return doc.getElementById(AVISO_ID);
        var el = doc.createElement('div');
        el.id = AVISO_ID;
        el.style.cssText = [
            'display:none',
            'align-items:center',
            'gap:8px',
            'background:rgba(255,165,0,0.18)',
            'border:1.5px solid rgba(255,193,7,0.7)',
            'border-radius:8px',
            'padding:9px 16px',
            'font-family:sans-serif',
            'font-size:13.5px',
            'color:#ffe066',
            'font-weight:600',
            'position:fixed',
            'z-index:2147483647',
            'box-sizing:border-box',
            'pointer-events:none',
            'letter-spacing:.01em',
            'box-shadow:0 2px 12px rgba(0,0,0,.35)',
        ].join(';');
        el.innerHTML =
            '<span style="font-size:18px;line-height:1">&#x21ea;</span>' +
            '<span>CAPS LOCK ativado \u2014 a senha diferencia mai\u00fasculas de min\u00fasculas</span>';
        doc.body.appendChild(el);
        return el;
    }

    /* ── Busca input[type=password] incluindo shadow roots do React/Streamlit ── */
    function findPasswordInput(root) {
        var direct = root.querySelector('input[type=password]');
        if (direct) return direct;
        var all = root.querySelectorAll('*');
        for (var i = 0; i < all.length; i++) {
            if (all[i].shadowRoot) {
                var found = findPasswordInput(all[i].shadowRoot);
                if (found) return found;
            }
        }
        return null;
    }

    /* ── Posiciona o aviso logo abaixo do campo de senha ── */
    function posicionarAviso(el) {
        var pw = findPasswordInput(doc);
        if (!pw) return;
        var r = pw.getBoundingClientRect();
        el.style.top   = (r.bottom + 6) + 'px';
        el.style.left  = r.left + 'px';
        el.style.width = r.width + 'px';
    }

    /* ── Registra listeners de CapsLock ── */
    function setup() {
        var el = criarAviso();

        /* getModifierState só reporta estado correto durante keydown/keyup de OUTRA tecla.
           Ao pressionar a própria tecla CapsLock, o estado já mudou antes do evento.
           Solução: tratar a tecla CapsLock como toggle explícito. */
        var capsAtivo = false;

        function mostrar()  { posicionarAviso(el); el.style.display = 'flex'; capsAtivo = true; }
        function esconder() { el.style.display = 'none'; capsAtivo = false; }

        function checarCaps(e) {
            /* Keydown na própria tecla CapsLock: toggler manual */
            if (e.key === 'CapsLock') {
                if (e.type === 'keydown') {
                    /* Após keydown de CapsLock, getModifierState já reflete o NOVO estado */
                    if (typeof e.getModifierState === 'function') {
                        e.getModifierState('CapsLock') ? mostrar() : esconder();
                    } else {
                        capsAtivo ? esconder() : mostrar();
                    }
                }
                return;
            }
            /* Qualquer outra tecla: usar getModifierState (confiável) */
            if (typeof e.getModifierState !== 'function') return;
            e.getModifierState('CapsLock') ? mostrar() : esconder();
        }

        /* Verificar estado inicial quando o mouse se move sobre o campo de senha */
        function checarMousemove(e) {
            if (typeof e.getModifierState !== 'function') return;
            /* getModifierState em mousemove reflete estado real do CapsLock */
            e.getModifierState('CapsLock') ? mostrar() : esconder();
        }

        doc.addEventListener('keydown',   checarCaps, true);
        doc.addEventListener('keyup',     checarCaps, true);
        doc.addEventListener('mousemove', checarMousemove, true);
        win.addEventListener('resize', function() {
            if (capsAtivo) posicionarAviso(el);
        });

        /* Checar estado atual imediatamente via um evento sintético (melhor esforço) */
        try {
            var pw = findPasswordInput(doc);
            if (pw) {
                var ev = new MouseEvent('mousemove', { bubbles: true, cancelable: false });
                pw.dispatchEvent(ev);
            }
        } catch (ignore) {}
    }

    /* ── Aguarda o campo de senha aparecer no DOM ──────────────────────────
       MutationObserver: detecta adições ao light DOM do documento pai.
       setInterval (300ms): fallback para mudanças dentro de shadow DOM,
       que o MutationObserver não observa.
    ── */
    function esperarSenha(callback) {
        if (findPasswordInput(doc)) { callback(); return; }

        var done = false;
        function disparar() {
            if (done) return;
            done = true;
            clearInterval(poll);
            obs.disconnect();
            callback();
        }

        var obs = new MutationObserver(function() {
            if (findPasswordInput(doc)) disparar();
        });
        var root = doc.body || doc.documentElement;
        if (root) obs.observe(root, { childList: true, subtree: true });

        var attempts = 0;
        var poll = setInterval(function() {
            if (findPasswordInput(doc)) { disparar(); }
            else if (++attempts > 100) {   /* timeout 30 s */
                obs.disconnect();
                clearInterval(poll);
            }
        }, 300);
    }

    esperarSenha(setup);
})();
</script>
"""


def injetar_detector_capslock() -> None:
    """
    Injeta o detector de CapsLock em cada rerun da tela de login.

    st.components.v1.html() mantém o mesmo iframe vivo entre reruns quando
    renderizado na mesma posição da árvore — NÃO cria nova conexão WebSocket.
    A deduplicação de listeners é feita no JS via window.__kitCapsLockAtivo.

    ATENÇÃO: NÃO usar session_state guard aqui. Com guard, o componente deixa
    de ser renderizado após o primeiro rerun e o Streamlit REMOVE o iframe da
    DOM — o script desaparece e o CapsLock para de ser detectado.

    Exemplo::

        from utils.capslock_detector import injetar_detector_capslock

        def _tela_login():
            injetar_detector_capslock()
            # ... resto do formulário de login
    """
    # height=1 torna o iframe invisível; scrolling=False evita barra de rolagem.
    # Renderizado em todo rerun — Streamlit reutiliza o iframe (mesmo conteúdo,
    # mesma posição na árvore → sem flood de WebSocket).
    _html_inject(_SCRIPT, height=1, scrolling=False)
