"""Portal do Colaborador — camada Streamlit (telas do colaborador e aba admin).

Lógica (token, consultas, comunicados, calendário) em ``portal_colaborador.py``.
"""

from __future__ import annotations

import calendar
import logging
import hashlib
import os
from datetime import date
from html import escape as html_escape

import pandas as pd

logger = logging.getLogger(__name__)

try:
    from utils.cpf_cripto import decifrar_cpf
    from utils.formatadores import num_br
except ImportError:
    from cpf_cripto import decifrar_cpf
    from formatadores import num_br

try:
    from utils.portal_colaborador import (
        _fmt_data, validar_token_portal, _base_url, _qr_png,
        url_portal, _ferias_do_funcionario, _competencias_disponiveis, _escala_do_mes,
        _beneficios_do_funcionario, _solicitacoes_do_funcionario, listar_comunicados_ativos, criar_comunicado,
        desativar_comunicado, _icones_pwa, _resumo_solicitacao, _consulta,
        _prazo, _STATUS_CORES, _feriados_do_mes, _calendario_png,
        _calendario_pdf, _gerar_ics_escala, _telefone_funcionario, links_whatsapp_portal,
    )
except ImportError:
    from portal_colaborador import (
        _fmt_data, validar_token_portal, _base_url, _qr_png,
        url_portal, _ferias_do_funcionario, _competencias_disponiveis, _escala_do_mes,
        _beneficios_do_funcionario, _solicitacoes_do_funcionario, listar_comunicados_ativos, criar_comunicado,
        desativar_comunicado, _icones_pwa, _resumo_solicitacao, _consulta,
        _prazo, _STATUS_CORES, _feriados_do_mes, _calendario_png,
        _calendario_pdf, _gerar_ics_escala, _telefone_funcionario, links_whatsapp_portal,
    )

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
    try:
        from utils import portal_recursos as pr
    except ImportError:
        import portal_recursos as pr
    pr.modo_facil_portal(nome)

    # Fotos guardadas no celular (internet fraca) saem sozinhas quando o Portal abre
    try:
        try:
            from utils.envio_leve import fila
        except ImportError:
            from envio_leve import fila
        _receber_envio(nome, fila("portal_fila_envios", nome))
    except Exception as e:
        logger.warning("portal: fila de envios indisponível: %s", e)
    _aviso = st.session_state.pop("_envio_leve_chegou", None)
    if _aviso:
        st.success(f"✅ {_aviso} chegou ao RH. A resposta aparece aqui no Portal.")

    # Respostas novas do RH e comunicado em destaque no topo; o convite para instalar fica no fim
    _avisos_respostas(nome)
    _destaque_comunicado()
    pr.meu_dia(nome)
    try:
        _receber_envio(nome, pr.para_assinar(nome))
    except Exception as e:
        logger.warning("portal: para assinar indisponível: %s", e)

    try:
        from utils.ui_estilo import abas_em_linhas
    except ImportError:
        from ui_estilo import abas_em_linhas
    abas_em_linhas()  # 10 abas: em linhas, sem rolar de lado no celular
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

    _convite_instalar()


def _receber_envio(nome: str, envio: dict | None) -> None:
    """Envio leve (foto guardada no celular) → pedido ao RH. Confirma ao celular só depois de criar;
    envio inválido é recusado com o motivo; falha passageira não confirma (o celular tenta de novo)."""
    if not envio:
        return
    import streamlit as st
    try:
        from utils import envio_leve, documentos_portal as dp, folha_ponto_foto as fp
    except ImportError:
        import envio_leve
        import documentos_portal as dp
        import folha_ponto_foto as fp
    if envio_leve.ja_recebido(envio["id"]):
        envio_leve.confirmar(envio["id"])
        st.rerun()
    try:
        from utils.portal_recursos import receber_assinatura
    except ImportError:
        from portal_recursos import receber_assinatura
    recebedores = {fp.TIPO: fp.receber, dp.ATESTADO: dp.receber_atestado, dp.DOCUMENTO: dp.receber_documento,
                   "assinatura": receber_assinatura}
    try:
        receber = recebedores.get(envio.get("tipo"))
        if not receber:
            raise ValueError("tipo de envio desconhecido")
        try:
            from abas.tab_holerite import _dados_cadastrais
        except ImportError:
            from tab_holerite import _dados_cadastrais
        gestor = (_dados_cadastrais(nome) or {}).get("gestor_direto") or None
        titulo = receber(nome, envio.get("meta") or {}, envio_leve.arquivos(envio), envio["id"], gestor)
    except ValueError as e:
        envio_leve.recusar(envio["id"], str(e))
        st.rerun()
    except Exception as e:  # banco fora do ar etc.: sem confirmação, o celular manda de novo depois
        logger.error("portal: envio %s não processado: %s", envio.get("id"), e)
        return
    envio_leve.confirmar(envio["id"])
    st.session_state["_envio_leve_chegou"] = titulo
    st.rerun()


def _convite_instalar() -> None:
    """📲 Instalar o Portal como app no celular.

    O Portal abre antes do main() do app.py, então não recebe o manifest do sistema: injeta um
    próprio com start_url = este link pessoal (com o token), para o ícone abrir direto no Portal.
    Android/Chrome: botão chama o prompt nativo (beforeinstallprompt). iPhone: Safari não tem
    prompt — mostra o passo a passo. Já instalado (display-mode standalone): o convite some.
    No Streamlit Cloud o app roda num iframe da página do Streamlit e o Chrome só instala a
    página de cima: manifest e beforeinstallprompt vão nela (mesma origem), no lugar do
    manifest do Streamlit — senão o "Instalar app" do menu instalaria o Streamlit.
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
  var w = window.parent;
  try {{ if (w.top !== w && w.top.document) w = w.top; }} catch (e) {{}}  // Streamlit Cloud: página de cima
  var d = w.document;
  var caixa = document.getElementById('kit-instalar');
  var passos = document.getElementById('kit-passos');
  if (w.matchMedia('(display-mode: standalone)').matches || w.navigator.standalone) return;
  caixa.style.display = 'block';
  if (!w.__kitPortalPwa) {{
    w.__kitPortalPwa = true;
    d.querySelectorAll('link[rel="manifest"], link[rel="apple-touch-icon"]').forEach(function(l) {{ l.remove(); }});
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
    try:
        from utils.portal_recursos import botao_ouvir
    except ImportError:
        from portal_recursos import botao_ouvir
    botao_ouvir(f"{r['titulo']}. {r['mensagem']}", f"destaque_{r['id']}")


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
    if st.toggle("📊 Comparar com o mês anterior", key="portal_hol_cmp"):
        try:
            from utils.portal_recursos import holerite_comparado
        except ImportError:
            from portal_recursos import holerite_comparado
        holerite_comparado(nome, ano, mes)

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
            try:
                from utils.portal_recursos import botao_ouvir
            except ImportError:
                from portal_recursos import botao_ouvir
            botao_ouvir(f"{r['titulo']}. {r['mensagem']}", f"comunicado_{r['id']}")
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
    tipo_lbl = st.radio("Tipo de solicitação",
                        ["Férias", "Abono de falta", "Ajuste de ponto", "Folha de ponto", "Atestado médico",
                         "Documento pessoal", "Documento", "EPI", "Adiantamento / vale"],
                        horizontal=True, key="portal_sol_tipo")

    if tipo_lbl in ("Folha de ponto", "Atestado médico", "Documento pessoal"):
        try:
            from utils import documentos_portal as dp, folha_ponto_foto as fp
        except ImportError:
            import documentos_portal as dp
            import folha_ponto_foto as fp
        form = {"Folha de ponto": fp.formulario_portal, "Atestado médico": dp.formulario_atestado,
                "Documento pessoal": dp.formulario_documento}[tipo_lbl]
        _receber_envio(nome, form(nome))
        return

    if tipo_lbl == "Adiantamento / vale":
        st.caption("Peça um vale ou adiantamento do salário. Quando o RH aprovar, o valor é "
                   "descontado na sua folha do mês.")
        tipo_vale = st.radio("Tipo", ["Vale", "Adiantamento salarial"], horizontal=True, key="portal_vale_tipo")
        valor = st.number_input("Valor (R$)", min_value=0.0, step=50.0, format="%.2f", key="portal_vale_valor")
        motivo = st.text_input("Motivo (opcional)", max_chars=200, key="portal_vale_motivo")
        if st.button("Pedir", type="primary", key="portal_vale_btn"):
            if valor <= 0:
                st.error("Informe o valor.")
                return
            gestor = (_dados_cadastrais(nome) or {}).get("gestor_direto") or None
            dados = {"valor": round(float(valor), 2), "motivo": motivo.strip(), "origem": "portal_colaborador",
                     "tipo_vale": "adiantamento" if tipo_vale.startswith("Adiantamento") else "vale"}
            try:
                criar_solicitacao("adiantamento", nome, dados, gestor)
            except Exception as e:
                st.error(f"Não foi possível enviar. Motivo: {e}")
                return
            limpar_formulario(("portal_vale_motivo",), "✅ Pedido enviado! A resposta aparece aqui no Portal.")
        return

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


def _aviso_whatsapp_comunicado() -> None:
    """Depois de publicar: mensagem pronta para o grupo da equipe e um botão por funcionário."""
    import streamlit as st
    aviso = st.session_state.get("_aviso_wa_com")
    if not aviso:
        return
    try:
        from utils import portal_recursos as pr
        from utils.cache import listar_nomes_funcionarios_ativos
    except ImportError:
        import portal_recursos as pr
        from cache import listar_nomes_funcionarios_ativos
    texto = pr.texto_comunicado(*aviso)
    with st.container(border=True):
        st.markdown("**💬 Avisar pelo WhatsApp**")
        st.caption("Copie a mensagem para o grupo da equipe ou mande para cada um.")
        st.link_button("💬 Abrir o WhatsApp para escolher o grupo", pr.link_whatsapp("", texto))
        if st.toggle("Mandar para cada funcionário", key="aviso_wa_com_cada"):
            for nome in listar_nomes_funcionarios_ativos():
                tel = pr.telefone(nome)
                if tel:
                    st.link_button(f"💬 {nome}", pr.link_whatsapp(tel, texto))
            st.caption("Só aparece quem tem telefone no cadastro.")
        if st.button("Dispensar", key="aviso_wa_com_ok"):
            st.session_state.pop("_aviso_wa_com", None)
            st.rerun()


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
                    st.session_state["_aviso_wa_com"] = (titulo.strip(), mensagem.strip())
                    st.success("✅ Comunicado publicado!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Não foi possível publicar. Motivo: {e}")
    _aviso_whatsapp_comunicado()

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
