"""Portal do Colaborador — autoatendimento por link pessoal (token HMAC).

Cada funcionário acessa por um link pessoal ``?portal=<token>`` (token
HMAC-SHA256 estável, reusando a chave secreta do sistema — mesmo padrão do
QR Ponto). O acesso ocorre **antes** do login de admin: `processar_portal_se_presente()`
é chamado no boot do app (como `processar_qr_se_presente`) e, havendo token
válido, renderiza o portal do colaborador e encerra o script (`st.stop`).

No portal o colaborador vê o próprio holerite e espelho de ponto, seus saldos
(banco de horas + férias) e pode abrir solicitações de férias/abono que caem no
workflow de Aprovações. Toda consulta é escopada ao nome validado pelo token —
não há como acessar dados de outro funcionário.

A aba `aba_portal_colaborador()` (menu, restrita a admin/RH) gera e distribui os
links pessoais.
"""

from __future__ import annotations

import base64
import calendar
import functools
import hashlib
import hmac
import io
import os
from html import escape as html_escape
from datetime import date
from typing import Optional

import pandas as pd

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.qrponto import _chave_secreta
except ImportError:
    from qrponto import _chave_secreta

try:
    from utils.formatadores import formatar_data
    from utils.cpf_cripto import decifrar_cpf
except ImportError:
    from formatadores import formatar_data
    from cpf_cripto import decifrar_cpf



try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


def _fmt_data(v) -> str:
    """Data no padrão dd-mm-aaaa para exibição no portal."""
    return formatar_data(v, "%d-%m-%Y")


# ── Token pessoal (estável, sem estado no banco) ─────────────────────────────

def _chave() -> bytes:
    """Chave secreta como bytes, com fallback determinístico.

    Blinda contra `_chave_secreta()` retornar algo não-bytes (ex.: `st.secrets`
    substituído por Mock em testes) — nesse caso usa o hostname.
    """
    try:
        k = _chave_secreta()
        if isinstance(k, (bytes, bytearray)):
            return bytes(k)
    except Exception:
        pass
    import socket
    return hashlib.sha256(b"kitagawa-portal-" + socket.gethostname().encode()).digest()[:32]


def _assinatura(nome_norm: str, versao: int = 1) -> str:
    """Versão 1 = assinatura original (links já distribuídos continuam valendo);
    a partir da 2 ("Gerar link novo" no RH) a versão entra na assinatura e o link antigo morre."""
    msg = nome_norm if versao <= 1 else f"{nome_norm}|v{versao}"
    return hmac.new(_chave(), msg.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def _versao_link(nome_norm: str) -> int:
    try:
        from utils.portal_acesso import versao
    except ImportError:
        from portal_acesso import versao
    return versao(nome_norm)


def gerar_token_portal(nome: str) -> str:
    """Token = base64url(nome) + '.' + HMAC-SHA256(chave, nome[+versão])[:32]."""
    nome_norm = nome.strip()
    corpo = base64.urlsafe_b64encode(nome_norm.encode("utf-8")).decode().rstrip("=")
    return f"{corpo}.{_assinatura(nome_norm, _versao_link(nome_norm))}"


def validar_token_portal(token: str) -> Optional[str]:
    """Retorna o nome se o token for íntegro, senão None."""
    if not token or "." not in token:
        return None
    corpo, sig = token.rsplit(".", 1)
    try:
        pad = corpo + "=" * (-len(corpo) % 4)
        nome = base64.urlsafe_b64decode(pad.encode()).decode("utf-8")
    except Exception:
        return None
    if hmac.compare_digest(sig, _assinatura(nome.strip(), _versao_link(nome.strip()))):
        return nome
    return None


def _base_url() -> str:
    try:
        import streamlit as st
        u = str(st.secrets.get("APP_BASE_URL", "") or "")
        if u:
            return u.rstrip("/")
    except Exception:
        pass
    return ""


def _qr_png(texto: str) -> bytes:
    """QR code (PNG) do link pessoal — vazio se a biblioteca qrcode não estiver instalada."""
    try:
        import io
        import qrcode
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
        qr.add_data(texto)
        qr.make(fit=True)
        buf = io.BytesIO()
        qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return b""


def url_portal(nome: str) -> str:
    tok = gerar_token_portal(nome)
    base = _base_url()
    return f"{base}/?portal={tok}" if base else f"?portal={tok}"


# ── Handler pré-auth (chamado no boot, antes de exigir_login) ────────────────

def processar_portal_se_presente() -> bool:
    """Se houver token de portal válido (URL ou sessão), renderiza o portal e para."""
    import streamlit as st

    tok = st.query_params.get("portal") or st.session_state.get("_portal_token")
    if not tok:
        return False
    # Revalida a cada execução: "Gerar link novo" no RH derruba quem estiver com o link antigo.
    nome = validar_token_portal(tok)
    if not nome:
        for k in ("_portal_nome", "_portal_token", "_portal_liberado"):
            st.session_state.pop(k, None)
        st.query_params.clear()
        st.error("🔒 Link de portal inválido ou cancelado. Peça um link novo ao RH.")
        st.stop()
    st.session_state["_portal_nome"] = nome
    st.session_state["_portal_token"] = tok

    if st.session_state.get("_portal_liberado") != nome:
        if not st.session_state.get("_portal_saiu") and _aparelho_lembrado(nome):
            st.session_state["_portal_liberado"] = nome
        else:
            _tela_pin(nome)
            st.stop()

    _painel_colaborador(nome)
    _gravar_cookie_pendente()
    st.stop()


def _cookie_js(valor: str, max_age: int) -> None:
    """Grava/apaga o cookie de "lembrar este aparelho" (lido no servidor por st.context.cookies)."""
    import json
    import streamlit as st
    try:
        from utils.portal_acesso import COOKIE_LEMBRAR
    except ImportError:
        from portal_acesso import COOKIE_LEMBRAR
    st.iframe(f"""<script>
    (function() {{
      var sec = window.parent.location.protocol === 'https:' ? '; Secure' : '';
      window.parent.document.cookie = {json.dumps(COOKIE_LEMBRAR)} + '=' + {json.dumps(valor)} +
          '; path=/; max-age={int(max_age)}; SameSite=Lax' + sec;
    }})();
    </script>""", height=1, alt="kit-script")


def _aparelho_lembrado(nome: str) -> bool:
    import streamlit as st
    try:
        from utils.portal_acesso import COOKIE_LEMBRAR, aparelho_lembrado
    except ImportError:
        from portal_acesso import COOKIE_LEMBRAR, aparelho_lembrado
    try:
        cookie = st.context.cookies.get(COOKIE_LEMBRAR, "") or ""
    except Exception:
        cookie = ""
    return bool(cookie) and aparelho_lembrado(nome, cookie)


def _gravar_cookie_pendente() -> None:
    """Grava o cookie só depois do painel (no mesmo render do st.rerun() o script se perdia)."""
    import streamlit as st
    valor = st.session_state.pop("_portal_cookie_pendente", None)
    if valor:
        try:
            from utils.portal_acesso import LEMBRAR_DIAS
        except ImportError:
            from portal_acesso import LEMBRAR_DIAS
        _cookie_js(valor, LEMBRAR_DIAS * 86400)


def _tela_pin(nome: str) -> None:
    """Pede o PIN (ou cria no 1º acesso, conferindo os 4 últimos do CPF) antes de abrir o Portal."""
    import streamlit as st
    try:
        from utils import portal_acesso as pa
    except ImportError:
        import portal_acesso as pa

    st.markdown("<meta name='viewport' content='width=device-width,initial-scale=1'>",
                unsafe_allow_html=True)
    if st.session_state.pop("_portal_saiu_agora", False):
        _cookie_js("", 0)  # Sair: este aparelho deixa de ser lembrado
    primeiro = (nome.split() or [nome])[0].title()
    st.subheader(f"🔒 Olá, {primeiro}")
    st.caption("Portal do Colaborador — Sistema Kitagawa")

    ate = pa.bloqueado_ate(nome)
    if ate:
        st.error(f"Muitas tentativas erradas. Tente de novo às {ate.strftime('%H:%M')}.")
        return
    if os.environ.get("KITAGAWA_DEMO") == "1" and not pa.tem_pin(nome):
        st.info(f"🧪 Modo demonstração: os 4 últimos dígitos do CPF de exemplo são **{pa._cpf_final(nome)}**.")

    def _entrou(lembrar: bool) -> None:
        st.session_state["_portal_liberado"] = nome
        st.session_state.pop("_portal_saiu", None)
        if lembrar:
            st.session_state["_portal_cookie_pendente"] = pa.token_lembrar(nome)
        st.rerun()

    if not pa.tem_pin(nome):
        st.info(f"**Primeiro acesso:** crie um PIN de {pa.PIN_MIN} a {pa.PIN_MAX} números. "
                "Ele protege seu holerite se alguém pegar seu celular.")
        with st.form("portal_criar_pin"):
            cpf4 = st.text_input("4 últimos dígitos do seu CPF", max_chars=4, type="password")
            pin = st.text_input("Novo PIN", max_chars=pa.PIN_MAX, type="password")
            pin2 = st.text_input("Repita o PIN", max_chars=pa.PIN_MAX, type="password")
            lembrar = st.checkbox(f"Lembrar este aparelho por {pa.LEMBRAR_DIAS} dias", value=True)
            if st.form_submit_button("Criar PIN e entrar", type="primary", width="stretch"):
                ok, msg = pa.criar_pin(nome, cpf4, pin, pin2)
                if ok:
                    _entrou(lembrar)
                st.error(msg)
        return

    with st.form("portal_entrar_pin"):
        pin = st.text_input("Seu PIN", max_chars=pa.PIN_MAX, type="password")
        lembrar = st.checkbox(f"Lembrar este aparelho por {pa.LEMBRAR_DIAS} dias", value=True)
        if st.form_submit_button("Entrar", type="primary", width="stretch"):
            ok, msg = pa.conferir_pin(nome, pin)
            if ok:
                _entrou(lembrar)
            st.error(msg)
    st.caption("Esqueceu o PIN? Peça ao RH para resetar — você cria outro no próximo acesso.")


# ── Dados (escopados ao nome validado) ───────────────────────────────────────

def _ferias_do_funcionario(nome: str) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT * FROM ferias WHERE UPPER(TRIM(nome_funcionario))=UPPER(TRIM(?)) "
                "ORDER BY rowid DESC", conn, params=[nome],
            )
    except Exception:
        return pd.DataFrame()


def _competencias_disponiveis(nome: str) -> list[str]:
    """Competências (``AAAA-MM``) trabalhadas pelo funcionário, até o mês atual,
    mais recentes primeiro. Base da aba Holerite — nada de meses futuros.

    Une duas fontes: meses com registro de ponto (``registros``) e meses com
    folha processada (``folha_mensal``), para que meses anteriores sem ponto
    batido mas com salário lançado também gerem holerite."""
    limite = date.today().strftime("%Y-%m")
    comps: set[str] = set()
    try:
        with get_connection() as conn:
            for (c,) in conn.execute(
                "SELECT DISTINCT substr(data,1,7) FROM registros "
                "WHERE nome=? AND substr(data,1,7) <= ?",
                (nome, limite),
            ).fetchall():
                if c:
                    comps.add(c)
            for (c,) in conn.execute(
                "SELECT DISTINCT printf('%04d-%02d', ano, mes) AS comp "
                "FROM folha_mensal WHERE funcionario=? AND comp <= ?",
                (nome, limite),
            ).fetchall():
                if c:
                    comps.add(c)
    except Exception:
        pass
    return sorted(comps, reverse=True)


def _escala_do_mes(nome: str, ano: int, mes: int) -> dict[int, str]:
    """Mapa {dia_do_mês: status} da escala do funcionário.

    Replica a precedência do "Calendário Completo de Escalas" (aba Escala):
    férias (tabela ``ferias``) > override manual (tabela ``escala``) > ciclo
    computado (``verificar_status_escala`` a partir de ``tipo_escala`` +
    ``data_admissao``). Ler só a tabela ``escala`` perderia os dias que a aba
    Escala calcula pelo ciclo — que é o que a maioria dos funcionários tem.
    """
    try:
        from utils.calculos import verificar_status_escala
    except ImportError:
        try:
            from calculos import verificar_status_escala
        except ImportError:
            verificar_status_escala = None

    overrides: dict[str, str] = {}
    tipo_escala = data_admissao = None
    ferias_periodos: list = []

    try:
        with get_connection() as conn:
            try:
                row = conn.execute(
                    "SELECT tipo_escala, data_admissao FROM funcionarios "
                    "WHERE UPPER(TRIM(nome))=UPPER(TRIM(?)) LIMIT 1", (nome,),
                ).fetchone()
                if row:
                    tipo_escala, data_admissao = row[0], row[1]
            except Exception:
                pass
            try:
                for data_str, status in conn.execute(
                    "SELECT data, status FROM escala "
                    "WHERE UPPER(TRIM(nome))=UPPER(TRIM(?)) AND data LIKE ?",
                    (nome, f"{ano}-{mes:02d}%"),
                ).fetchall():
                    s = (status or "").strip()
                    if s and s.lower() not in ("nan", "none"):
                        overrides[str(data_str)[:10]] = s
            except Exception:
                pass
            try:
                for di, df in conn.execute(
                    "SELECT data_inicio, data_fim FROM ferias "
                    "WHERE UPPER(TRIM(nome_funcionario))=UPPER(TRIM(?))", (nome,),
                ).fetchall():
                    try:
                        ferias_periodos.append(
                            (date.fromisoformat(str(di)[:10]),
                             date.fromisoformat(str(df)[:10])))
                    except (ValueError, TypeError):
                        continue
            except Exception:
                pass
    except Exception:
        return {}

    ndias = calendar.monthrange(ano, mes)[1]
    out: dict[int, str] = {}
    for dia in range(1, ndias + 1):
        d = date(ano, mes, dia)
        status = None
        for d_i, d_f in ferias_periodos:            # 1) férias
            if d_i <= d <= d_f:
                status = "Férias"
                break
        if status is None:                          # 2) override manual
            status = overrides.get(d.strftime("%Y-%m-%d"))
        if status is None and verificar_status_escala is not None:  # 3) ciclo
            try:
                res = verificar_status_escala(d, data_admissao, tipo_escala)
                status = res if res not in (None, "", "nan") else "Folga"
            except Exception:
                status = None
        if status:
            out[dia] = status
    return out


def _beneficios_do_funcionario(nome: str) -> pd.DataFrame:
    """Benefícios ativos do funcionário com valor e desconto no mês corrente."""
    try:
        try:
            from utils.beneficios import calcular_beneficios_folha
        except ImportError:
            from beneficios import calcular_beneficios_folha
        df = calcular_beneficios_folha()
    except Exception:
        return pd.DataFrame()
    if df is None or df.empty or "funcionario" not in df.columns:
        return pd.DataFrame()
    return df[df["funcionario"].astype(str).str.strip().str.upper()
              == nome.strip().upper()].copy()


def _solicitacoes_do_funcionario(nome: str) -> pd.DataFrame:
    """Histórico de solicitações abertas pelo próprio funcionário."""
    try:
        try:
            from utils.aprovacao import listar_solicitacoes
        except ImportError:
            from aprovacao import listar_solicitacoes
        return listar_solicitacoes(funcionario=nome, limite=100)
    except Exception:
        return pd.DataFrame()


# ── Comunicados do RH ────────────────────────────────────────────────────────

def _garantir_comunicados() -> None:
    """Cria comunicados_rh se ausente (resiliência caso a migração não tenha rodado)."""
    try:
        with get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS comunicados_rh (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    titulo     TEXT NOT NULL,
                    mensagem   TEXT NOT NULL,
                    destaque   INTEGER NOT NULL DEFAULT 0,
                    ativo      INTEGER NOT NULL DEFAULT 1,
                    criado_em  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
                )
            """)
    except Exception:
        pass


def listar_comunicados_ativos() -> pd.DataFrame:
    _garantir_comunicados()
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT id, titulo, mensagem, destaque, criado_em FROM comunicados_rh "
                "WHERE ativo=1 ORDER BY destaque DESC, criado_em DESC", conn,
            )
    except Exception:
        return pd.DataFrame()


def criar_comunicado(titulo: str, mensagem: str, destaque: bool = False) -> int:
    _garantir_comunicados()
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO comunicados_rh (titulo, mensagem, destaque) VALUES (?,?,?)",
            (titulo.strip(), mensagem.strip(), 1 if destaque else 0),
        )
        return cur.lastrowid or 0


def desativar_comunicado(id_: int) -> None:
    _garantir_comunicados()
    with get_connection() as conn:
        conn.execute("UPDATE comunicados_rh SET ativo=0 WHERE id=?", (int(id_),))


# ── Painel do colaborador (self-service, sem login) ──────────────────────────

def _painel_colaborador(nome: str) -> None:
    import streamlit as st

    st.markdown(
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        unsafe_allow_html=True,
    )
    c_logo, c_top1, c_top2 = st.columns([1, 4, 1])
    with c_logo:
        try:
            try:
                from utils.pdf_base import get_logo_path
            except ImportError:
                from pdf_base import get_logo_path
            logo = get_logo_path()
            if logo:
                st.image(logo, width=64)
        except Exception:
            pass
    with c_top1:
        st.subheader(f"👋 Olá, {nome.split()[0] if nome.split() else nome}")
        st.caption("Portal do Colaborador — Sistema Kitagawa")
    with c_top2:
        if st.button("Sair", key="portal_sair", width="stretch"):
            st.session_state.pop("_portal_liberado", None)
            st.session_state["_portal_saiu"] = True        # não reentra pelo cookie
            st.session_state["_portal_saiu_agora"] = True  # a tela de PIN apaga o cookie
            st.rerun()

    # Convite para instalar no celular; respostas novas do RH e comunicado em destaque no topo
    _convite_instalar()
    _avisos_respostas(nome)
    _destaque_comunicado()

    abas = st.tabs([
        "📄 Holerite", "🕓 Espelho", "📅 Apontamento", "💰 Benefícios",
        "📊 Saldos", "📁 Documentos", "🦺 Saúde e Segurança", "📢 Comunicados", "📝 Solicitar",
        "👤 Meus Dados"])

    hoje = date.today()
    with abas[0]:
        _tab_holerite(nome, hoje)
    with abas[1]:
        _tab_espelho(nome, hoje)
    with abas[2]:
        _tab_apontamento(nome, hoje)
    with abas[3]:
        _tab_beneficios(nome)
    with abas[4]:
        _tab_saldos(nome)
    with abas[5]:
        _tab_documentos(nome, hoje)
    with abas[6]:
        _tab_saude(nome, hoje)
    with abas[7]:
        _tab_comunicados(nome)
    with abas[8]:
        _tab_solicitar(nome)
    with abas[9]:
        _tab_meus_dados(nome)


@functools.lru_cache(maxsize=1)
def _icones_pwa() -> tuple[str, str]:
    """Ícones 192/512 do app em data: URL, compactados (64 cores) para não pesar no celular."""
    from pathlib import Path
    from PIL import Image
    pasta = Path(__file__).resolve().parent.parent / "pwa"
    saida = []
    for arq, lado in (("icon-192.png", 192), ("icon-512.png", 512)):
        img = Image.open(pasta / arq).convert("RGBA").resize((lado, lado))
        buf = io.BytesIO()
        img.quantize(colors=64, method=Image.Quantize.FASTOCTREE).save(buf, "PNG", optimize=True)
        saida.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())
    return saida[0], saida[1]


def _convite_instalar() -> None:
    """📲 Instalar o Portal como app no celular.

    O Portal abre antes do main() do app.py, então não recebe o manifest do sistema: injeta um
    próprio com start_url = este link pessoal (com o token), para o ícone abrir direto no Portal.
    Android/Chrome: botão chama o prompt nativo (beforeinstallprompt). iPhone: Safari não tem
    prompt — mostra o passo a passo. Já instalado (display-mode standalone): o convite some.
    """
    import json
    import streamlit as st
    try:
        ico192, ico512 = _icones_pwa()
    except Exception:
        return
    icones = json.dumps([
        {"src": ico192, "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": ico512, "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
    ])
    st.iframe(f"""
<div id="kit-instalar" style="display:none;font-family:sans-serif;border:1px solid #c9d6e8;
     border-radius:10px;padding:10px 12px;background:#f4f8fd;color:#1a3550">
  <div style="display:flex;align-items:center;gap:10px;justify-content:space-between">
    <span style="font-size:.9rem"><b>📲 Instale o Portal no celular</b><br>
      <span style="font-size:.8rem;opacity:.8">Abra direto pela tela inicial, como um app.</span></span>
    <button id="kit-btn" style="border:0;border-radius:8px;background:#1e5099;color:#fff;
            padding:8px 14px;font-size:.85rem;cursor:pointer;white-space:nowrap">Instalar</button>
  </div>
  <div id="kit-passos" style="display:none;font-size:.82rem;margin-top:8px;line-height:1.45"></div>
</div>
<script>
(function() {{
  var w = window.parent, d = w.document;
  var caixa = document.getElementById('kit-instalar');
  var passos = document.getElementById('kit-passos');
  if (w.matchMedia('(display-mode: standalone)').matches || w.navigator.standalone) return;
  caixa.style.display = 'block';
  if (!w.__kitPortalPwa) {{
    w.__kitPortalPwa = true;
    d.querySelectorAll('link[rel="manifest"]').forEach(function(l) {{ l.remove(); }});
    var man = {{
      name: 'Meu Portal · Kitagawa', short_name: 'Meu Portal',
      start_url: w.location.href, scope: w.location.origin + '/',
      display: 'standalone', background_color: '#ffffff', theme_color: '#1e5099',
      lang: 'pt-BR', icons: {icones}
    }};
    var blob = new Blob([JSON.stringify(man)], {{type: 'application/manifest+json'}});
    var link = d.createElement('link'); link.rel = 'manifest'; link.href = URL.createObjectURL(blob);
    d.head.appendChild(link);
    var apple = d.createElement('link'); apple.rel = 'apple-touch-icon'; apple.href = man.icons[0].src;
    d.head.appendChild(apple);
    [['apple-mobile-web-app-capable', 'yes'], ['apple-mobile-web-app-title', 'Meu Portal'],
     ['theme-color', '#1e5099']].forEach(function(m) {{
      var t = d.createElement('meta'); t.name = m[0]; t.content = m[1]; d.head.appendChild(t);
    }});
    w.addEventListener('beforeinstallprompt', function(e) {{ e.preventDefault(); w.__kitInstalar = e; }});
    w.addEventListener('appinstalled', function() {{ w.__kitInstalado = true; }});
  }}
  document.getElementById('kit-btn').onclick = function() {{
    var ev = w.__kitInstalar;
    if (ev) {{
      ev.prompt();
      ev.userChoice.then(function(r) {{ if (r.outcome === 'accepted') caixa.style.display = 'none'; }});
      w.__kitInstalar = null;
      return;
    }}
    var ios = /iphone|ipad|ipod/i.test(w.navigator.userAgent);
    passos.innerHTML = ios
      ? 'No <b>Safari</b>: toque em <b>Compartilhar</b> (quadrado com seta ↑) e depois em ' +
        '<b>Adicionar à Tela de Início</b>.'
      : 'No <b>Chrome</b>: toque nos <b>três pontinhos ⋮</b> (canto de cima) e depois em ' +
        '<b>Instalar app</b> ou <b>Adicionar à tela inicial</b>.';
    passos.style.display = 'block';
  }};
}})();
</script>""", height="content")


def _resumo_solicitacao(tipo: str, dados: dict) -> str:
    """Texto curto do pedido para o aviso: qual documento, que período, que data."""
    if tipo == "documento":
        return dados.get("documento", "")
    if tipo == "ajuste_ponto":
        return _fmt_data(dados.get("data"))
    if tipo == "epi":
        return f"{dados.get('quantidade', 1)}x {dados.get('epi', '')} ({dados.get('tamanho', '')})"
    if tipo == "correcao_cadastral":
        rotulos = [c.get("rotulo") or c.get("campo", "") for c in dados.get("correcoes") or []]
        return ", ".join(rotulos) or dados.get("campo", "")
    ini = dados.get("data_inicio") or dados.get("inicio") or dados.get("data_original") or dados.get("data")
    fim = dados.get("data_fim") or dados.get("fim") or dados.get("data_nova")
    if ini and fim and fim != ini:
        return f"{_fmt_data(ini)} a {_fmt_data(fim)}"
    return _fmt_data(ini) if ini else ""


def _avisos_respostas(nome: str) -> None:
    """🔔 Pedidos aprovados/negados que o colaborador ainda não viu (some ao clicar em Ok)."""
    import json
    import streamlit as st
    try:
        from utils.aprovacao import respostas_nao_vistas, marcar_vistas, obter_anexo, _TIPOS
    except ImportError:
        from aprovacao import respostas_nao_vistas, marcar_vistas, obter_anexo, _TIPOS
    df = respostas_nao_vistas(nome)
    if df is None or df.empty:
        return
    with st.container(border=True):
        n = len(df)
        st.markdown(f"🔔 **{n} resposta{'s' if n > 1 else ''} nova{'s' if n > 1 else ''} do RH**")
        for _, r in df.iterrows():
            dados = json.loads(r.get("dados_json") or "{}")
            aprovado = r["status"] == "aprovado"
            tipo = _TIPOS.get(r["tipo"], r["tipo"])
            resumo = _resumo_solicitacao(r["tipo"], dados)
            linha = (f"{'✅ **Aprovado**' if aprovado else '❌ **Negado**'} — {tipo}"
                     f"{' · ' + resumo if resumo else ''} ({_fmt_data(r.get('resolvido_em'))})")
            if r.get("observacao"):
                linha += f"  \n💬 {r['observacao']}"
            (st.success if aprovado else st.error)(linha)
            if aprovado and r["tipo"] == "documento":
                anexo = obter_anexo(int(r["id"]))
                if anexo:
                    st.download_button(f"⬇️ Baixar {dados.get('documento', 'documento')}",
                                       data=anexo["conteudo"], file_name=anexo["nome_arquivo"],
                                       mime=anexo["mime"], key=f"portal_aviso_doc_{int(r['id'])}")
        if st.button("Ok, entendi", key="portal_avisos_ok", type="primary"):
            marcar_vistas(nome, df["id"])
            st.rerun()


def _destaque_comunicado() -> None:
    """Mostra o comunicado marcado como destaque no topo do portal."""
    import streamlit as st
    df = listar_comunicados_ativos()
    if df is None or df.empty:
        return
    dest = df[df["destaque"] == 1] if "destaque" in df.columns else df.iloc[0:0]
    if dest.empty:
        return
    r = dest.iloc[0]
    st.warning(f"📢 **{r['titulo']}** — {r['mensagem']}")


_MESES_PT = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
             "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]


def _seletor_competencia(prefixo: str, hoje: date):
    import streamlit as st
    c1, c2 = st.columns(2)
    with c1:
        mes = int(st.selectbox("Mês", list(range(1, 13)), index=hoje.month - 1,
                               format_func=lambda m: _MESES_PT[m - 1],
                               key=f"{prefixo}_mes"))
    with c2:
        ano = int(st.number_input("Ano", value=hoje.year, min_value=2015,
                                  max_value=hoje.year, step=1, key=f"{prefixo}_ano"))
    return mes, ano


def _tab_holerite(nome: str, hoje: date) -> None:
    import streamlit as st

    comps = _competencias_disponiveis(nome)
    if not comps:
        st.info("Nenhuma competência disponível ainda. O holerite fica acessível "
                "assim que houver registros de ponto do mês.")
        return

    meses_pt = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
                "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]

    def _rotulo(comp: str) -> str:
        a, m = comp.split("-")
        return f"{meses_pt[int(m) - 1]}/{a}"

    comp = st.selectbox("Competência", comps, format_func=_rotulo, key="portal_hol_comp")
    ano, mes = int(comp[:4]), int(comp[5:7])
    _ciencia(nome, "holerite", comp, f"Li e estou ciente do holerite de {_rotulo(comp)}")

    if not st.button("Gerar holerite", type="primary", key="portal_hol_btn"):
        return
    try:
        try:
            from abas.tab_holerite import _dados_cadastrais, _registros_ponto, _gerar_pdf
        except ImportError:
            from tab_holerite import _dados_cadastrais, _registros_ponto, _gerar_pdf
        try:
            from utils.descontos import obter_descontos
        except Exception:
            def obter_descontos(*a, **k):
                return []

        dados = _dados_cadastrais(nome)
        ponto = _registros_ponto(nome, f"{ano}-{mes:02d}")
        desc = obter_descontos(nome, mes, ano)
        pdf = _gerar_pdf(dados, ponto, mes, ano, desc)
    except Exception as e:
        st.error(f"Não foi possível gerar o holerite. Motivo: {e}")
        return

    st.download_button(
        "⬇️ Baixar holerite (PDF)", data=pdf,
        file_name=f"Holerite_{nome.replace(' ', '_')}_{mes:02d}-{ano}.pdf",
        mime="application/pdf", key="portal_hol_dl")


def _tab_espelho(nome: str, hoje: date) -> None:
    import streamlit as st
    mes, ano = _seletor_competencia("portal_esp", hoje)
    try:
        try:
            from abas.tab_holerite import _registros_ponto
        except ImportError:
            from tab_holerite import _registros_ponto
        df = _registros_ponto(nome, f"{ano}-{mes:02d}")
    except Exception as e:
        st.error(f"Não foi possível carregar o espelho. Motivo: {e}")
        return

    if df is None or df.empty:
        st.info("Nenhum registro de ponto neste mês.")
        return

    # PDF com os registros originais (antes de formatar a data para a tela)
    try:
        try:
            from utils.pdf_folha import gerar_espelho_ponto
            from abas.tab_holerite import _dados_cadastrais
        except ImportError:
            from pdf_folha import gerar_espelho_ponto
            from tab_holerite import _dados_cadastrais
        pdf = gerar_espelho_ponto(df, _dados_cadastrais(nome) or {"nome": nome}, mes, ano)
        st.download_button("📄 Baixar espelho em PDF", data=pdf,
                           file_name=f"espelho_{ano}_{mes:02d}.pdf", mime="application/pdf",
                           key="portal_esp_pdf", width="stretch")
    except Exception as e:
        st.caption(f"PDF indisponível no momento ({e}).")

    if "data" in df.columns:
        df = df.copy()
        df["data"] = df["data"].map(_fmt_data)
    cols = [c for c in ["data", "entrada", "almoco_ida", "almoco_retorno",
                        "saida", "total_horas"] if c in df.columns]
    st.dataframe(df[cols] if cols else df, width="stretch", hide_index=True)


def _ciencia(nome: str, tipo: str, referencia: str, rotulo: str) -> None:
    """Botão "Li e estou ciente" — depois de confirmado mostra a data e a hora."""
    import streamlit as st
    try:
        from utils.portal_acesso import ciencia_em, registrar_ciencia
    except ImportError:
        from portal_acesso import ciencia_em, registrar_ciencia
    quando = ciencia_em(nome, tipo, referencia)
    if quando:
        st.caption(f"✅ Ciente em {_fmt_data(quando)} às {quando[11:16]}")
        return
    if st.button(f"✍️ {rotulo}", key=f"portal_ciencia_{tipo}_{referencia}"):
        try:
            registrar_ciencia(nome, tipo, referencia)
            st.rerun()
        except Exception as e:
            st.error(f"Não foi possível registrar. Motivo: {e}")


def _tab_documentos(nome: str, hoje: date) -> None:
    """Documentos para baixar sem precisar pedir ao RH."""
    import streamlit as st
    try:
        from utils import documentos_rh as dr
    except ImportError:
        import documentos_rh as dr
    base = "".join(c if c.isalnum() else "_" for c in nome.strip()).strip("_")

    def _gerar_e_baixar(rotulo: str, chave: str, gerar, arquivo: str) -> None:
        """Gera só ao tocar (o informe varre a folha do ano) e oferece o download."""
        if st.button(f"Gerar {rotulo}", key=f"portal_doc_gerar_{chave}"):
            try:
                st.session_state[f"_portal_doc_{chave}"] = gerar()
            except Exception as e:
                st.session_state[f"_portal_doc_{chave}"] = None
                st.error(f"Não foi possível gerar. Motivo: {e}")
            if not st.session_state.get(f"_portal_doc_{chave}"):
                st.warning("Ainda não há dados para este documento. Fale com o RH.")
        pdf = st.session_state.get(f"_portal_doc_{chave}")
        if pdf:
            st.download_button(f"⬇️ Baixar {rotulo}", data=pdf, file_name=arquivo, mime="application/pdf",
                               key=f"portal_doc_baixar_{chave}", width="stretch")

    with st.container(border=True):
        st.markdown("**💰 Informe de rendimentos** (para o Imposto de Renda)")
        ano_ir = st.selectbox("Ano-calendário", list(range(hoje.year - 1, hoje.year - 6, -1)),
                              key="portal_doc_ano_ir")
        _gerar_e_baixar(f"informe {ano_ir}", f"ir_{ano_ir}", lambda: dr.comprovante_rendimentos(nome, ano_ir),
                        f"informe_rendimentos_{ano_ir}_{base}.pdf")

    with st.container(border=True):
        st.markdown("**🎄 13º salário** — demonstrativo do cálculo")
        ano_13 = st.selectbox("Ano", list(range(hoje.year, hoje.year - 5, -1)), key="portal_doc_ano_13")
        _gerar_e_baixar(f"13º {ano_13}", f"13_{ano_13}", lambda: dr.demonstrativo_decimo(nome, ano_13),
                        f"13_salario_{ano_13}_{base}.pdf")

    with st.container(border=True):
        st.markdown("**🏖️ Férias** — comprovante de cada período")
        df = _ferias_do_funcionario(nome)
        if df is None or df.empty:
            st.caption("Nenhum período de férias registrado.")
        else:
            for _, r in df.head(10).iterrows():
                ini, fim = r.get("data_inicio"), r.get("data_fim")
                st.download_button(
                    f"⬇️ {_fmt_data(ini)} a {_fmt_data(fim)}",
                    data=dr.comprovante_ferias(nome, ini, fim, r.get("periodo_numero")),
                    file_name=f"comprovante_ferias_{str(ini)[:10]}_{base}.pdf", mime="application/pdf",
                    key=f"portal_doc_ferias_{r.get('id', ini)}", width="stretch")

    with st.container(border=True):
        st.markdown("**📄 Documentos entregues pelo RH** (pedidos aprovados)")
        df_sol = _solicitacoes_do_funcionario(nome)
        if df_sol is None or df_sol.empty:
            st.caption("Nenhum documento entregue ainda. Peça na aba Solicitar.")
        else:
            _baixar_documentos(df_sol, "docs")


def _consulta(sql: str, params: list) -> pd.DataFrame:
    """SELECT → DataFrame (via cursor.description: libsql não tem row_factory); vazio se a tabela não existir."""
    try:
        with get_connection() as conn:
            cur = conn.execute(sql, params)
            cols = [d[0] for d in cur.description] if cur.description else []
            return pd.DataFrame(cur.fetchall(), columns=cols)
    except Exception:
        return pd.DataFrame()


def _prazo(data_txt, hoje: date) -> str:
    """'🔴 vencido há 3 dias' / '🟡 vence em 20 dias' / '🟢 em dia' / '' sem data."""
    try:
        d = pd.to_datetime(str(data_txt)[:10], errors="coerce")
        if pd.isna(d):
            return ""
        dias = (d.date() - hoje).days
    except Exception:
        return ""
    if dias < 0:
        return f"🔴 vencido há {-dias} dia{'s' if dias != -1 else ''}"
    if dias <= 30:
        return "🟡 vence hoje" if dias == 0 else f"🟡 vence em {dias} dia{'s' if dias != 1 else ''}"
    return "🟢 em dia"


def _tab_saude(nome: str, hoje: date) -> None:
    """Próximos exames (ASO), cursos NR e EPIs recebidos — só leitura."""
    import streamlit as st

    with st.container(border=True):
        st.markdown("**🩺 Exames (ASO)**")
        df = _consulta(
            "SELECT tipo_exame, data_prevista, data_realizado, status FROM agenda_exames "
            "WHERE UPPER(TRIM(funcionario)) = UPPER(TRIM(?)) ORDER BY data_prevista DESC", [nome])
        if df.empty:
            st.caption("Nenhum exame agendado.")
        else:
            pend = df[df["data_realizado"].isna() | (df["data_realizado"].astype(str).str.strip() == "")]
            feitos = df.drop(pend.index)
            for _, r in pend.sort_values("data_prevista").iterrows():
                st.write(f"**{r['tipo_exame']}** — previsto para {_fmt_data(r['data_prevista'])} · "
                         f"{_prazo(r['data_prevista'], hoje)}")
            if not feitos.empty:
                r = feitos.iloc[0]
                st.caption(f"Último realizado: {r['tipo_exame']} em {_fmt_data(r['data_realizado'])}")

    with st.container(border=True):
        st.markdown("**🎓 Cursos e treinamentos (NR)**")
        df = _consulta(
            "SELECT nr_codigo, nr_nome, data_realizacao, data_vencimento FROM cursos_nr "
            "WHERE UPPER(TRIM(nome_funcionario)) = UPPER(TRIM(?)) AND COALESCE(ativo, 1) = 1 "
            "ORDER BY data_vencimento", [nome])
        if df.empty:
            st.caption("Nenhum curso registrado.")
        else:
            for _, r in df.iterrows():
                titulo = " — ".join(str(x) for x in (r["nr_codigo"], r["nr_nome"]) if x)
                venc = (f"vence {_fmt_data(r['data_vencimento'])} · {_prazo(r['data_vencimento'], hoje)}"
                        if r["data_vencimento"] else "sem vencimento")
                st.write(f"**{titulo}** — feito em {_fmt_data(r['data_realizacao'])} · {venc}")

    with st.container(border=True):
        st.markdown("**🦺 EPIs recebidos**")
        df = _consulta(
            "SELECT COALESCE(e.nome, 'EPI') AS epi, e.ca_numero, x.quantidade, x.tamanho, "
            "x.data_entrega, x.data_validade FROM entrega_epi x LEFT JOIN epis e ON e.id = x.epi_id "
            "WHERE UPPER(TRIM(x.funcionario)) = UPPER(TRIM(?)) AND COALESCE(x.devolvido, 0) = 0 "
            "ORDER BY x.data_entrega DESC", [nome])
        if df.empty:
            st.caption("Nenhum EPI registrado.")
        else:
            for _, r in df.iterrows():
                extra = " · ".join(x for x in (
                    f"CA {r['ca_numero']}" if r["ca_numero"] else "",
                    f"tam. {r['tamanho']}" if r["tamanho"] else "",
                    f"{int(r['quantidade'])} un." if pd.notna(r["quantidade"]) and r["quantidade"] else "",
                ) if x)
                troca = (f" · troca {_fmt_data(r['data_validade'])} {_prazo(r['data_validade'], hoje)}"
                         if r["data_validade"] else "")
                st.write(f"**{r['epi']}** — recebido em {_fmt_data(r['data_entrega'])}"
                         f"{' · ' + extra if extra else ''}{troca}")


def _tab_saldos(nome: str) -> None:
    import streamlit as st

    hoje = date.today()

    # Horas do mês corrente a partir dos registros de ponto
    h_normal = h_extra = 0.0
    try:
        try:
            from abas.tab_holerite import _registros_ponto
        except ImportError:
            from tab_holerite import _registros_ponto
        try:
            from utils.calculos import calcular_pagamento
        except ImportError:
            from calculos import calcular_pagamento
        ponto = _registros_ponto(nome, hoje.strftime("%Y-%m"))
        if ponto is not None and not ponto.empty:
            res = calcular_pagamento(ponto, 0.0)  # salário 0: só usamos as horas
            h_normal = float(res.get("total_horas_normais", 0) or 0)
            h_extra = float(res.get("total_horas_extras", 0) or 0)
    except Exception:
        pass

    # Banco de horas — saldo acumulado (todo o histórico)
    try:
        try:
            from utils.banco_horas import obter_saldo
        except ImportError:
            from banco_horas import obter_saldo
        saldo = obter_saldo(nome)
    except Exception:
        saldo = 0.0

    c1, c2, c3 = st.columns(3)
    c1.metric("🕐 Horas no mês", f"{num_br(h_normal, '.1f')} h")
    c2.metric("⏱️ Horas extras no mês", f"{num_br(h_extra, '.1f')} h")
    c3.metric("🏦 Banco de horas", f"{num_br(saldo, '+.1f')} h")
    st.caption(
        f"Horas no mês referem-se a {hoje.strftime('%m/%Y')} (registros de ponto). "
        "Banco de horas é o saldo acumulado — todo o histórico de créditos e débitos."
    )

    st.divider()
    st.markdown("**Férias**")
    fer = _ferias_do_funcionario(nome)
    if fer is None or fer.empty:
        st.caption("Nenhuma férias registrada.")
    else:
        fer = fer.copy()
        for _c in ("data_inicio", "data_fim"):
            if _c in fer.columns:
                fer[_c] = fer[_c].map(_fmt_data)
        cols = [c for c in ["data_inicio", "data_fim", "periodo_numero", "observacao"]
                if c in fer.columns]
        st.dataframe(fer[cols] if cols else fer,
                     width="stretch", hide_index=True)


# Cores por status da escala (fundo, texto)
_STATUS_CORES = {
    "folga":    ("#3b82f6", "#ffffff"),
    "f":        ("#3b82f6", "#ffffff"),
    "trabalho": ("#e5e7eb", "#111827"),
    "férias":   ("#f59e0b", "#111827"),
    "ferias":   ("#f59e0b", "#111827"),
    "atestado": ("#f97316", "#ffffff"),
    "falta":    ("#ef4444", "#ffffff"),
    "dispensa": ("#9ca3af", "#111827"),
}


def _feriados_do_mes(ano: int, mes: int) -> dict[int, str]:
    """{dia: nome do feriado} cadastrados na aba Feriados para o mês."""
    df = _consulta("SELECT data, descricao FROM feriados WHERE data LIKE ?", [f"{ano}-{mes:02d}%"])
    out = {}
    for _, r in df.iterrows():
        try:
            out[int(str(r["data"])[8:10])] = str(r["descricao"] or "Feriado")
        except (ValueError, TypeError):
            continue
    return out


_MESES_NOME = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
               "Setembro", "Outubro", "Novembro", "Dezembro"]


def _fonte_png(tamanho: int, negrito: bool = False):
    """Fonte TrueType com acentos (a padrão do Pillow não tem "á", "é"...): Vera do reportlab,
    DejaVu do matplotlib ou, em último caso, a padrão."""
    from pathlib import Path
    from PIL import ImageFont
    candidatos = []
    try:
        import reportlab
        pasta = Path(reportlab.__file__).parent / "fonts"
        candidatos.append(pasta / ("VeraBd.ttf" if negrito else "Vera.ttf"))
    except Exception:
        pass
    try:
        import matplotlib
        pasta = Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
        candidatos.append(pasta / ("DejaVuSans-Bold.ttf" if negrito else "DejaVuSans.ttf"))
    except Exception:
        pass
    for arq in candidatos:
        if arq.is_file():
            return ImageFont.truetype(str(arq), tamanho)
    return ImageFont.load_default(size=tamanho)


def _calendario_png(nome: str, ano: int, mes: int, escala: dict[int, str],
                    feriados: dict[int, str], dia_hoje: int | None) -> bytes:
    """Calendário do mês em PNG (mesmas cores da tela; hoje contornado; feriados marcados)."""
    from PIL import Image, ImageDraw, ImageFont
    cel_w, cel_h, marg, topo = 130, 96, 24, 118
    semanas = calendar.monthcalendar(ano, mes)
    larg = marg * 2 + cel_w * 7
    alt = topo + cel_h * len(semanas) + 70
    img = Image.new("RGB", (larg, alt), "#ffffff")
    d = ImageDraw.Draw(img)
    f_tit, f_sub, f_dia, f_txt, f_peq = (_fonte_png(s, s in (26, 22)) for s in (26, 16, 22, 14, 12))

    d.text((marg, 18), f"Apontamento — {_MESES_NOME[mes - 1]}/{ano}", font=f_tit, fill="#1a3550")
    d.text((marg, 54), nome.title(), font=f_sub, fill="#4b5563")
    for i, sem in enumerate(["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]):
        d.text((marg + i * cel_w + cel_w / 2, topo - 18), sem, font=f_txt, fill="#6b7280", anchor="mm")

    for li, semana in enumerate(semanas):
        for ci, dia in enumerate(semana):
            if not dia:
                continue
            x0, y0 = marg + ci * cel_w + 4, topo + li * cel_h + 4
            x1, y1 = x0 + cel_w - 8, y0 + cel_h - 8
            status = escala.get(dia, "")
            bg, fg = _STATUS_CORES.get(status.lower(), ("#f3f4f6", "#111827")) if status else ("#f9fafb", "#9ca3af")
            hoje_cel = dia == dia_hoje
            d.rounded_rectangle((x0, y0, x1, y1), radius=10, fill=bg,
                                outline="#1e5099" if hoje_cel else "#e5e7eb", width=4 if hoje_cel else 1)
            d.text((x0 + 10, y0 + 8), str(dia), font=f_dia, fill=fg)
            if status:
                d.text(((x0 + x1) / 2, y0 + 50), status[:12], font=f_txt, fill=fg, anchor="mm")
            if dia in feriados:
                d.text(((x0 + x1) / 2, y1 - 14), feriados[dia][:16], font=f_peq, fill="#b91c1c", anchor="mm")
            if hoje_cel:
                d.text((x1 - 10, y0 + 10), "HOJE", font=f_peq, fill="#1e5099", anchor="ra")

    d.text((marg, alt - 44), "Folga (azul) · Trabalho (cinza) · Férias (amarelo) · Atestado (laranja) · "
                             "Falta (vermelho) · nome em vermelho = feriado · contorno azul = hoje",
           font=f_peq, fill="#6b7280")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _calendario_pdf(nome: str, ano: int, mes: int, png: bytes) -> bytes:
    """O mesmo calendário do PNG numa página A4 deitada, com o cabeçalho padrão do sistema."""
    try:
        from utils.pdf_base import KitagawaPDF
    except ImportError:
        from pdf_base import KitagawaPDF
    pdf = KitagawaPDF(titulo=f"APONTAMENTO — {_MESES_NOME[mes - 1].upper()}/{ano}", subtitulo=nome.title())
    pdf.orientacao = "L"
    pdf.alias_nb_pages()
    pdf.add_page(orientation="L")
    largura = pdf.w - 2 * pdf.margem
    pdf.image(io.BytesIO(png), x=pdf.margem, y=pdf.get_y() + 2, w=largura)
    return bytes(pdf.output())


def _gerar_ics_escala(nome: str, ano: int, mes: int, escala: dict[int, str]) -> bytes:
    """Gera um .ics (iCalendar) com a escala do mês como eventos de dia inteiro.

    Exclui dias normais de 'Trabalho' para não poluir a agenda pessoal — mantém
    folgas, férias, atestados, dispensas e faltas. Importável no Google Agenda,
    Apple Calendar e Outlook.
    """
    def _esc(t: str) -> str:
        return (t.replace("\\", "\\\\").replace(";", "\\;")
                 .replace(",", "\\,").replace("\n", "\\n"))

    stamp = date.today().strftime("%Y%m%d") + "T000000Z"
    linhas = [
        "BEGIN:VCALENDAR", "VERSION:2.0",
        "PRODID:-//Kitagawa//Portal do Colaborador//PT-BR",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
    ]
    for dia in sorted(escala):
        status = escala[dia]
        if status.lower() in ("trabalho", "t"):
            continue
        try:
            ini = date(ano, mes, dia)
        except ValueError:
            continue
        from datetime import timedelta
        fim = ini + timedelta(days=1)
        linhas += [
            "BEGIN:VEVENT",
            f"UID:kitagawa-{abs(hash(nome)) % 10**8}-{ini.strftime('%Y%m%d')}@kitagawa",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{ini.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{fim.strftime('%Y%m%d')}",
            f"SUMMARY:{_esc(status)} — Escala Kitagawa",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    linhas.append("END:VCALENDAR")
    return ("\r\n".join(linhas) + "\r\n").encode("utf-8")


def _tab_apontamento(nome: str, hoje: date) -> None:
    import streamlit as st
    st.caption("Calendário do mês com suas folgas e escala. Fonte: escala do RH.")
    mes, ano = _seletor_competencia("portal_apt", hoje)

    escala = _escala_do_mes(nome, ano, mes)
    if not escala:
        st.info("Nenhuma escala publicada para este mês.")
        return

    total_folgas = sum(1 for s in escala.values() if s.lower() in ("folga", "f"))
    st.metric("🖖 Folgas no mês", total_folgas)
    feriados = _feriados_do_mes(ano, mes)
    dia_hoje = hoje.day if (hoje.year, hoje.month) == (ano, mes) else None

    dias_semana = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    html = ["<table style='width:100%;border-collapse:collapse;text-align:center;"
            "font-size:13px'>", "<tr>"]
    for d in dias_semana:
        html.append(f"<th style='padding:6px;color:#6b7280'>{d}</th>")
    html.append("</tr>")
    for semana in calendar.monthcalendar(ano, mes):
        html.append("<tr>")
        for dia in semana:
            if dia == 0:
                html.append("<td></td>")
                continue
            status = escala.get(dia)
            if status:
                bg, fg = _STATUS_CORES.get(status.lower(), ("#e5e7eb", "#111827"))
                titulo = status
            else:
                bg, fg, titulo = "transparent", "#9ca3af", ""
            feriado = feriados.get(dia, "")
            dica = " · ".join(x for x in (titulo, f"Feriado: {feriado}" if feriado else "",
                                          "Hoje" if dia == dia_hoje else "") if x)
            contorno = "box-shadow:0 0 0 3px #1e5099;" if dia == dia_hoje else ""
            marca = "🎉" if feriado else ""
            rodape = "hoje" if dia == dia_hoje else titulo[:4]
            html.append(
                f"<td style='padding:3px'>"
                f"<div title='{html_escape(dica)}' style='background:{bg};color:{fg};{contorno}"
                f"border-radius:8px;padding:8px 2px;min-height:38px'>"
                f"<b>{dia}</b>{marca}<br><span style='font-size:10px'>{rodape}</span>"
                f"</div></td>"
            )
        html.append("</tr>")
    html.append("</table>")
    st.markdown("".join(html), unsafe_allow_html=True)
    st.caption("🔵 Folga · ⬜ Trabalho · 🟡 Férias · 🟠 Atestado · 🔴 Falta · ⚪ Dispensa · "
               "🎉 Feriado · contorno azul = hoje")
    if feriados:
        st.caption("Feriados do mês: " + " · ".join(f"{d:02d}/{mes:02d} {n}" for d, n in sorted(feriados.items())))

    png = _calendario_png(nome, ano, mes, escala, feriados, dia_hoje)
    base = f"Apontamento_{nome.replace(' ', '_')}_{mes:02d}-{ano}"
    c_pdf, c_png = st.columns(2)
    with c_pdf:
        st.download_button("📄 Baixar PDF", data=_calendario_pdf(nome, ano, mes, png),
                           file_name=f"{base}.pdf", mime="application/pdf", key="portal_apt_pdf",
                           width="stretch")
    with c_png:
        st.download_button("🖼️ Baixar imagem (PNG)", data=png, file_name=f"{base}.png",
                           mime="image/png", key="portal_apt_png", width="stretch")

    st.divider()
    ics = _gerar_ics_escala(nome, ano, mes, escala)
    st.download_button(
        "📅 Adicionar à minha agenda (.ics)", data=ics,
        file_name=f"Agenda_{nome.replace(' ', '_')}_{mes:02d}-{ano}.ics",
        mime="text/calendar", key="portal_apt_ics",
        help="Baixe e importe no Google Agenda, Apple Calendar ou Outlook",
    )
    st.caption(
        "💡 No Google Agenda: **Configurações → Importar e exportar → Importar** "
        "e selecione este arquivo. Inclui folgas, férias e atestados do mês."
    )


def _tab_beneficios(nome: str) -> None:
    import streamlit as st
    st.caption("Seus benefícios ativos e o valor descontado no mês corrente.")
    df = _beneficios_do_funcionario(nome)
    if df is None or df.empty:
        st.info("Nenhum benefício ativo no seu cadastro.")
        return

    def _brl(v) -> str:
        try:
            return f"R$ {float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        except (ValueError, TypeError):
            return "—"

    tot_desc = float(df.get("desconto_func", pd.Series(dtype=float)).sum() or 0)
    st.metric("💸 Total descontado no mês", _brl(tot_desc))

    vis = df.copy()
    ren = {"beneficio": "Benefício", "valor_total": "Valor total",
           "desconto_func": "Seu desconto", "custo_empresa": "Custeado p/ empresa"}
    cols = [c for c in ["beneficio", "valor_total", "desconto_func", "custo_empresa"]
            if c in vis.columns]
    vis = vis[cols].rename(columns=ren)
    for c in ("Valor total", "Seu desconto", "Custeado p/ empresa"):
        if c in vis.columns:
            vis[c] = vis[c].map(_brl)
    st.dataframe(vis, width="stretch", hide_index=True)


def _tab_comunicados(nome: str = "") -> None:
    import streamlit as st
    df = listar_comunicados_ativos()
    if df is None or df.empty:
        st.info("Nenhum comunicado no momento.")
        return
    for _, r in df.iterrows():
        icone = "📌" if r.get("destaque") == 1 else "📢"
        with st.container(border=True):
            st.markdown(f"{icone} **{r['titulo']}**")
            st.write(r["mensagem"])
            st.caption(f"Publicado em {_fmt_data(r.get('criado_em', ''))}")
            if nome:
                _ciencia(nome, "comunicado", str(r["id"]), "Li e estou ciente")


def _tab_meus_dados(nome: str) -> None:
    import streamlit as st
    try:
        try:
            from abas.tab_holerite import _dados_cadastrais
        except ImportError:
            from tab_holerite import _dados_cadastrais
        dados = _dados_cadastrais(nome) or {}
    except Exception as e:
        st.error(f"Não foi possível carregar seus dados. Motivo: {e}")
        return

    if not dados:
        st.info("Cadastro não encontrado.")
        return

    st.caption("Dados do seu cadastro. Para correções, fale com o RH.")

    def _cpf_mask(c) -> str:
        d = "".join(ch for ch in str(decifrar_cpf(c) or "") if ch.isdigit())
        return f"***.{d[3:6]}.***-**" if len(d) >= 6 else "—"

    linhas = [
        ("Nome",         dados.get("nome")),
        ("CPF",          _cpf_mask(dados.get("cpf")) if dados.get("cpf") else None),
        ("Cargo/Função", dados.get("funcao") or dados.get("cargo")),
        ("Setor/Equipe", dados.get("setor") or dados.get("equipe")),
        ("Admissão",     _fmt_data(dados.get("data_admissao")) or None),
        ("Telefone",     dados.get("telefone")),
        ("E-mail",       dados.get("email")),
        ("Gestor",       dados.get("gestor_direto")),
        ("Status",       dados.get("status")),
    ]
    pares = [(lbl, val) for lbl, val in linhas if val]
    cols = st.columns(2)
    for i, (lbl, val) in enumerate(pares):
        with cols[i % 2]:
            st.text_input(lbl, value=str(val), disabled=True, key=f"portal_dados_{i}")

    st.divider()
    with st.expander("✏️ Solicitar correção de dados"):
        st.caption("Encontrou algo errado? Escolha um ou mais dados e informe o valor correto. "
                   "Quando o RH aprovar, o cadastro é atualizado. Nome e CPF: fale com o RH.")
        try:
            from utils.aprovacao import (criar_solicitacao, formulario_correcoes,
                                         limpar_formulario, mostrar_aviso_envio)
        except ImportError:
            from aprovacao import (criar_solicitacao, formulario_correcoes,
                                   limpar_formulario, mostrar_aviso_envio)
        mostrar_aviso_envio()
        correcoes = formulario_correcoes(nome, "portal_corr")
        if st.button("Enviar correção", type="primary", key="portal_corr_btn"):
            if not correcoes:
                st.error("Informe ao menos um valor correto diferente do atual.")
                return
            try:
                criar_solicitacao(
                    "correcao_cadastral", nome,
                    {"correcoes": correcoes, "origem": "portal_colaborador"},
                    dados.get("gestor_direto") or None,
                )
            except Exception as e:
                st.error(f"Não foi possível enviar. Motivo: {e}")
                return
            limpar_formulario(("portal_corr_",),
                              "✅ Pedido de correção enviado ao RH! A resposta aparece aqui no Portal.")


_STATUS_LABEL = {
    "pendente":  "🟡 Pendente",
    "aprovado":  "🟢 Aprovado",
    "rejeitado": "🔴 Negado",
}


def _historico_solicitacoes(nome: str) -> None:
    """Expander com o status das solicitações que o próprio colaborador abriu."""
    import streamlit as st
    df = _solicitacoes_do_funcionario(nome)
    n_pend = 0
    if df is not None and not df.empty and "status" in df.columns:
        n_pend = int((df["status"] == "pendente").sum())
    titulo = f"📋 Minhas solicitações ({len(df) if df is not None else 0})"
    if n_pend:
        titulo += f" · {n_pend} pendente(s)"
    with st.expander(titulo):
        if df is None or df.empty:
            st.caption("Você ainda não abriu nenhuma solicitação.")
            return
        vis = df.copy()
        if "status" in vis.columns:
            vis["status"] = vis["status"].map(lambda s: _STATUS_LABEL.get(s, s))
        if "criado_em" in vis.columns:
            vis["criado_em"] = vis["criado_em"].map(_fmt_data)
        cols = [c for c in ["tipo", "status", "criado_em", "observacao"] if c in vis.columns]
        st.dataframe(vis[cols] if cols else vis,
                     width="stretch", hide_index=True)
        _baixar_documentos(df, "hist")


def _baixar_documentos(df: pd.DataFrame, onde: str) -> None:
    """Botão de baixar para cada documento aprovado que o RH entregou.

    `onde` entra na chave do botão: a função aparece em duas abas do Portal, renderizadas juntas."""
    import json
    import streamlit as st
    if df is None or df.empty or "id" not in df.columns:
        return
    try:
        from utils.aprovacao import ids_com_anexo, obter_anexo
    except ImportError:
        from aprovacao import ids_com_anexo, obter_anexo
    aprovados = df[df["status"] == "aprovado"] if "status" in df.columns else df
    com_doc = ids_com_anexo(aprovados["id"])
    for _, r in aprovados.iterrows():
        sid = int(r["id"])
        if sid not in com_doc:
            continue
        anexo = obter_anexo(sid)
        if not anexo:
            continue
        doc = json.loads(r.get("dados_json") or "{}").get("documento", "Documento")
        st.download_button(f"⬇️ {doc} ({_fmt_data(r.get('resolvido_em'))})", data=anexo["conteudo"],
                           file_name=anexo["nome_arquivo"], mime=anexo["mime"],
                           key=f"portal_doc_{onde}_{sid}", width="stretch")


def _tab_solicitar(nome: str) -> None:
    import streamlit as st
    try:
        try:
            from utils.aprovacao import criar_solicitacao
        except ImportError:
            from aprovacao import criar_solicitacao
        try:
            from abas.tab_holerite import _dados_cadastrais
        except ImportError:
            from tab_holerite import _dados_cadastrais
    except Exception as e:
        st.error(f"Solicitações indisponíveis: {e}")
        return

    try:
        from utils.aprovacao import limpar_formulario, mostrar_aviso_envio
    except ImportError:
        from aprovacao import limpar_formulario, mostrar_aviso_envio
    mostrar_aviso_envio()
    _historico_solicitacoes(nome)

    st.markdown("**Nova solicitação**")
    tipo_lbl = st.radio("Tipo de solicitação", ["Férias", "Abono de falta", "Ajuste de ponto", "Documento", "EPI"],
                        horizontal=True, key="portal_sol_tipo")

    if tipo_lbl == "EPI":
        try:
            from utils.aprovacao import formulario_epi
        except ImportError:
            from aprovacao import formulario_epi
        st.caption("Precisa de luva, bota, óculos ou outro EPI? Peça aqui — quando o RH aprovar, "
                   "a entrega fica registrada na sua ficha de EPI.")
        dados = formulario_epi("portal_epi")
        if dados and st.button("Pedir EPI", type="primary", key="portal_epi_btn"):
            gestor = (_dados_cadastrais(nome) or {}).get("gestor_direto") or None
            try:
                criar_solicitacao("epi", nome, {**dados, "origem": "portal_colaborador"}, gestor)
            except Exception as e:
                st.error(f"Não foi possível enviar. Motivo: {e}")
                return
            limpar_formulario(("portal_epi_qtd",), "✅ Pedido de EPI enviado! A resposta aparece aqui no Portal.")
        return

    if tipo_lbl == "Ajuste de ponto":
        try:
            from utils.aprovacao import formulario_ajuste_ponto, validar_ajuste_ponto
        except ImportError:
            from aprovacao import formulario_ajuste_ponto, validar_ajuste_ponto
        st.caption("Esqueceu de bater ou o horário ficou errado? Corrija os horários do dia — "
                   "quando o gestor aprovar, o ponto é ajustado.")
        dados = formulario_ajuste_ponto(nome, "portal_ap")
        if st.button("Pedir ajuste", type="primary", key="portal_ap_btn"):
            erro = validar_ajuste_ponto(dados)
            if erro:
                st.error(erro)
                return
            gestor = (_dados_cadastrais(nome) or {}).get("gestor_direto") or None
            try:
                criar_solicitacao("ajuste_ponto", nome, {**dados, "origem": "portal_colaborador"}, gestor)
            except Exception as e:
                st.error(f"Não foi possível enviar. Motivo: {e}")
                return
            limpar_formulario(("portal_ap_motivo",),
                              "✅ Pedido de ajuste enviado! A resposta aparece aqui no Portal.")
        return

    if tipo_lbl == "Documento":
        try:
            from utils.documentos_rh import DOCUMENTOS as _docs
        except ImportError:
            from documentos_rh import DOCUMENTOS as _docs
        doc = st.selectbox("Documento desejado", _docs, key="portal_sol_doc")
        obs_doc = st.text_area("Observação", key="portal_sol_doc_obs", placeholder="Opcional")
        if st.button("Solicitar documento", type="primary", key="portal_sol_doc_btn"):
            gestor = (_dados_cadastrais(nome) or {}).get("gestor_direto") or None
            dados = {"documento": doc, "motivo": obs_doc.strip(), "origem": "portal_colaborador"}
            try:
                criar_solicitacao("documento", nome, dados, gestor)
            except Exception as e:
                st.error(f"Não foi possível enviar. Motivo: {e}")
                return
            limpar_formulario(("portal_sol_doc_obs",),
                              "✅ Pedido de documento enviado! Quando o RH aprovar, ele aparece "
                              "para baixar aqui no Portal.")
        return

    c1, c2 = st.columns(2)
    with c1:
        d_ini = st.date_input("Data início", key="portal_sol_ini", format="DD-MM-YYYY")
    with c2:
        d_fim = st.date_input("Data fim", key="portal_sol_fim", format="DD-MM-YYYY")
    motivo = st.text_area("Observação / motivo", key="portal_sol_obs",
                          placeholder="Opcional")

    if st.button("Enviar solicitação", type="primary", key="portal_sol_btn"):
        if d_fim < d_ini:
            st.error("A data fim não pode ser anterior à data início.")
            return
        gestor = (_dados_cadastrais(nome) or {}).get("gestor_direto") or None
        tipo = "ferias" if tipo_lbl == "Férias" else "abono_falta"
        dados = {
            "data_inicio": d_ini.isoformat(),
            "data_fim": d_fim.isoformat(),
            "motivo": motivo.strip(),
            "origem": "portal_colaborador",
        }
        try:
            criar_solicitacao(tipo, nome, dados, gestor)
        except Exception as e:
            st.error(f"Não foi possível enviar. Motivo: {e}")
            return
        limpar_formulario(("portal_sol_ini", "portal_sol_fim", "portal_sol_obs"),
                          "✅ Solicitação enviada! O RH/gestor irá avaliar.")


# ── Aba admin (menu) — gera os links pessoais ────────────────────────────────

def aba_portal_colaborador() -> None:
    import streamlit as st

    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "Portal do Colaborador — Links de acesso",
        subtitulo="Gere o link pessoal de cada funcionário para o autoatendimento.",
        icone="🔗",
    )

    st.info(
        "🔒 O link é pessoal. No primeiro acesso o funcionário cria um **PIN** (confirmando os "
        "4 últimos dígitos do CPF) e depois entra com ele — o aparelho pode ficar lembrado por "
        "30 dias. Se o link vazar ou o celular for perdido, use **Gerar link novo** abaixo."
    )

    try:
        from utils.cache import listar_nomes_funcionarios_ativos
    except ImportError:
        from cache import listar_nomes_funcionarios_ativos

    nomes = list(listar_nomes_funcionarios_ativos())
    if not nomes:
        st.warning("Nenhum funcionário ativo cadastrado.")
    else:
        nome = st.selectbox("Funcionário", nomes, key="portal_admin_func")
        link = url_portal(nome)
        base = _base_url()
        if not base:  # sem APP_BASE_URL: completa com o endereço que o navegador está usando
            link = f"{(st.context.url or '').rstrip('/')}/{link}"

        col_link, col_qr = st.columns([3, 1])
        with col_link:
            # chave muda com o link: com chave fixa a caixa seguia mostrando o link anterior
            # (de outro funcionário ou já cancelado por "Gerar link novo")
            st.text_input("Link pessoal", value=link,
                          key=f"portal_admin_link_{hashlib.sha1(link.encode()).hexdigest()[:10]}")
            if any(h in link for h in ("://localhost", "://127.0.0.1")):
                st.warning("📱 Este endereço só abre neste computador. Para o QR funcionar no celular, abra o "
                           "sistema pelo endereço da rede (ex.: `http://192.168.x.x:8501`) ou configure "
                           "`APP_BASE_URL` em `st.secrets`.")
            c_cop, c_wa, c_web = st.columns(3)
            with c_cop:
                _botao_copiar(link)
            wa_app, wa_web = links_whatsapp_portal(nome, link, _telefone_funcionario(nome))
            c_wa.link_button("💬 Enviar pelo WhatsApp", wa_app, width="stretch")
            c_web.link_button("🌐 WhatsApp Web", wa_web, width="stretch")
            png = _qr_png(link)
            if png:
                st.download_button("⬇️ Baixar QR code (PNG)", data=png, file_name=f"portal_{nome}.png",
                                   mime="image/png", key="portal_admin_qr_dl")
        with col_qr:
            if png:
                st.image(png, caption="Aponte a câmera do celular", width=200)
        _admin_acesso(nome)

    st.divider()
    _admin_comunicados()
    st.divider()
    _admin_ciencias()


def _telefone_funcionario(nome: str) -> str:
    try:
        try:
            from abas.tab_holerite import _dados_cadastrais
        except ImportError:
            from tab_holerite import _dados_cadastrais
        return str((_dados_cadastrais(nome) or {}).get("telefone") or "")
    except Exception:
        return ""


def links_whatsapp_portal(nome: str, link: str, telefone: str = "") -> tuple[str, str]:
    """(app, web) com a mensagem do link pessoal. Sem telefone, o WhatsApp abre para escolher o contato."""
    from urllib.parse import quote
    primeiro = (nome.split() or [nome])[0].title()
    texto = quote(
        f"Olá, {primeiro}! Este é o seu link pessoal do Portal do Colaborador Kitagawa:\n{link}\n\n"
        "No primeiro acesso você cria um PIN, confirmando os 4 últimos dígitos do seu CPF. "
        "Não compartilhe este link."
    )
    d = "".join(c for c in telefone if c.isdigit())
    if len(d) in (10, 11):  # DDD + número, sem o 55
        d = "55" + d
    if len(d) not in (12, 13):
        d = ""
    app = f"https://wa.me/{d}?text={texto}" if d else f"https://wa.me/?text={texto}"
    web = (f"https://web.whatsapp.com/send?phone={d}&text={texto}" if d
           else f"https://web.whatsapp.com/send?text={texto}")
    return app, web


def _botao_copiar(texto: str) -> None:
    """Botão que copia o texto para a área de transferência.

    navigator.clipboard só existe em HTTPS/localhost; pelo IP da rede (http://192.168...) usa execCommand.
    """
    import json
    import streamlit as st
    st.iframe(f"""
<button id="b" style="width:100%;min-height:2.5rem;border-radius:.5rem;cursor:pointer;font:inherit;
        font-family:sans-serif;font-size:.9rem;border:1px solid rgba(128,128,128,.4);background:transparent">
  📋 Copiar link</button>
<script>
(function() {{
  var b = document.getElementById('b'), txt = {json.dumps(texto)};
  // cor do tema (variável --text-primary do :root); o body fica com a cor padrão do Streamlit
  try {{ var d = window.parent.document;
        b.style.color = getComputedStyle(d.documentElement).getPropertyValue('--text-primary').trim()
                        || getComputedStyle(d.body).color; }} catch (e) {{}}
  function ok() {{ b.textContent = '✅ Link copiado'; setTimeout(function() {{ b.textContent = '📋 Copiar link'; }}, 2000); }}
  function velho() {{
    var t = document.createElement('textarea'); t.value = txt; document.body.appendChild(t);
    t.select(); var r = false; try {{ r = document.execCommand('copy'); }} catch (e) {{}}
    t.remove(); if (r) ok(); else b.textContent = '❌ Copie da caixa acima';
  }}
  b.onclick = function() {{
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(txt).then(ok, velho);
    else velho();
  }};
}})();
</script>""", height="content")


def _admin_ciencias() -> None:
    """RH: quem deu "Li e estou ciente" em cada comunicado / holerite, com data e hora."""
    import streamlit as st
    try:
        from utils.portal_acesso import listar_ciencias
        from utils.cache import listar_nomes_funcionarios_ativos
    except ImportError:
        from portal_acesso import listar_ciencias
        from cache import listar_nomes_funcionarios_ativos
    st.markdown("### ✅ Ciência dos colaboradores")
    tipo = st.radio("Ciência de", ["Comunicado", "Holerite"], horizontal=True, key="portal_admin_ciencia_tipo")
    if tipo == "Comunicado":
        df = listar_comunicados_ativos()
        if df is None or df.empty:
            st.caption("Nenhum comunicado ativo.")
            return
        rotulos = {str(r["id"]): r["titulo"] for _, r in df.iterrows()}
        ref = st.selectbox("Comunicado", list(rotulos), format_func=lambda i: rotulos[i],
                           key="portal_admin_ciencia_com")
        chave = "comunicado"
    else:
        hoje = date.today()
        meses = [f"{(hoje.year * 12 + hoje.month - 1 - i) // 12}-{(hoje.month - 1 - i) % 12 + 1:02d}"
                 for i in range(12)]
        ref = st.selectbox("Competência", meses, format_func=lambda c: f"{c[5:7]}/{c[:4]}",
                           key="portal_admin_ciencia_hol")
        chave = "holerite"
    cientes = listar_ciencias(chave, ref)
    linhas = [{"Funcionário": n,
               "Ciente em": (f"{_fmt_data(cientes[n])} {cientes[n][11:16]}" if n in cientes else "—")}
              for n in sorted(set(listar_nomes_funcionarios_ativos()) | set(cientes))]
    st.caption(f"{len(cientes)} de {len(linhas)} deram ciência.")
    st.dataframe(pd.DataFrame(linhas), width="stretch", hide_index=True)


def _admin_acesso(nome: str) -> None:
    """RH: situação do PIN e ações de segurança do link pessoal."""
    import streamlit as st
    try:
        from utils import portal_acesso as pa
    except ImportError:
        import portal_acesso as pa
    sit = pa.situacao(nome)
    estado = "✅ PIN criado" if sit["tem_pin"] else "⏳ ainda não criou o PIN (pede no 1º acesso)"
    if sit["bloqueado_ate"]:
        estado += f" · 🔒 bloqueado até {sit['bloqueado_ate']}"
    st.caption(f"**Acesso:** {estado} · link versão {sit['versao']}")

    # toggle (não expander): marcar a confirmação recarrega a tela e o expander fechava sozinho
    if st.toggle("🔐 Mostrar opções de segurança do acesso", key="portal_admin_seg"):
        st.markdown("**Gerar link novo** — use se o funcionário perdeu o celular ou o link vazou. "
                    "O link e o QR antigos param de funcionar e os aparelhos lembrados saem.")
        st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
        conf_link = st.checkbox("Confirmar: cancelar o link atual", key="portal_admin_conf_link")
        if st.button("🔄 Gerar link novo", key="portal_admin_link_novo", type="secondary",
                     disabled=not conf_link):
            try:
                v = pa.gerar_link_novo(nome)
                st.success(f"Link novo gerado (versão {v}). Entregue o link/QR acima ao funcionário.")
                st.rerun()
            except Exception as e:
                st.error(f"Não foi possível gerar o link novo. Motivo: {e}")
        st.divider()
        st.markdown("**Resetar PIN** — o funcionário cria um PIN novo no próximo acesso "
                    "(confirmando os 4 últimos dígitos do CPF).")
        conf_pin = st.checkbox("Confirmar: apagar o PIN atual", key="portal_admin_conf_pin")
        if st.button("🔑 Resetar PIN", key="portal_admin_reset_pin", type="secondary",
                     disabled=not conf_pin):
            try:
                pa.resetar_pin(nome)
                st.success("PIN resetado.")
                st.rerun()
            except Exception as e:
                st.error(f"Não foi possível resetar o PIN. Motivo: {e}")


def _admin_comunicados() -> None:
    """Seção admin — RH publica e remove comunicados exibidos no portal."""
    import streamlit as st
    st.markdown("### 📢 Comunicados do portal")
    st.caption("Avisos que todos os colaboradores veem ao acessar o portal.")

    with st.form("portal_novo_comunicado", clear_on_submit=True):
        titulo = st.text_input("Título")
        mensagem = st.text_area("Mensagem")
        destaque = st.checkbox("Fixar em destaque no topo do portal")
        if st.form_submit_button("Publicar comunicado", type="primary"):
            if not titulo.strip() or not mensagem.strip():
                st.error("Preencha título e mensagem.")
            else:
                try:
                    criar_comunicado(titulo, mensagem, destaque)
                    st.success("✅ Comunicado publicado!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Não foi possível publicar. Motivo: {e}")

    df = listar_comunicados_ativos()
    if df is None or df.empty:
        st.caption("Nenhum comunicado ativo.")
        return
    st.markdown("**Ativos**")
    for _, r in df.iterrows():
        c1, c2 = st.columns([5, 1])
        with c1:
            marca = "📌 " if r.get("destaque") == 1 else ""
            st.write(f"{marca}**{r['titulo']}** — {r['mensagem']}")
        with c2:
            if st.session_state.get("_portal_com_del_pend") == int(r["id"]):
                if st.button("✅ Confirmar", key=f"portal_com_del_ok_{r['id']}", type="primary"):
                    st.session_state.pop("_portal_com_del_pend", None)
                    desativar_comunicado(int(r["id"]))
                    st.rerun()
                if st.button("Cancelar", key=f"portal_com_del_nao_{r['id']}"):
                    st.session_state.pop("_portal_com_del_pend", None)
                    st.rerun()
            elif st.button("Remover", key=f"portal_com_del_{r['id']}"):
                st.session_state["_portal_com_del_pend"] = int(r["id"])
                st.rerun()
