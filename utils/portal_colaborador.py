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
import hashlib
import hmac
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


def _assinatura(nome_norm: str) -> str:
    return hmac.new(_chave(), nome_norm.encode("utf-8"),
                    hashlib.sha256).hexdigest()[:32]


def gerar_token_portal(nome: str) -> str:
    """Token = base64url(nome) + '.' + HMAC-SHA256(chave, nome)[:32]."""
    nome_norm = nome.strip()
    corpo = base64.urlsafe_b64encode(nome_norm.encode("utf-8")).decode().rstrip("=")
    return f"{corpo}.{_assinatura(nome_norm)}"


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
    if hmac.compare_digest(sig, _assinatura(nome.strip())):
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


def url_portal(nome: str) -> str:
    tok = gerar_token_portal(nome)
    base = _base_url()
    return f"{base}/?portal={tok}" if base else f"?portal={tok}"


# ── Handler pré-auth (chamado no boot, antes de exigir_login) ────────────────

def processar_portal_se_presente() -> bool:
    """Se houver token de portal válido (URL ou sessão), renderiza o portal e para."""
    import streamlit as st

    nome = st.session_state.get("_portal_nome")
    if not nome:
        tok = st.query_params.get("portal")
        if not tok:
            return False
        nome = validar_token_portal(tok)
        if not nome:
            st.query_params.clear()
            st.error("🔒 Link de portal inválido ou expirado.")
            st.stop()
        st.session_state["_portal_nome"] = nome

    _painel_colaborador(nome)
    st.stop()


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


# ── Painel do colaborador (self-service, sem login) ──────────────────────────

def _painel_colaborador(nome: str) -> None:
    import streamlit as st

    st.markdown(
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        unsafe_allow_html=True,
    )
    c_top1, c_top2 = st.columns([4, 1])
    with c_top1:
        st.subheader(f"👋 Olá, {nome}")
        st.caption("Portal do Colaborador — Sistema Kitagawa")
    with c_top2:
        if st.button("Sair", key="portal_sair"):
            st.session_state.pop("_portal_nome", None)
            st.query_params.clear()
            st.rerun()

    aba_hol, aba_esp, aba_sld, aba_sol, aba_dados = st.tabs(
        ["📄 Holerite", "🕓 Espelho de ponto", "📊 Saldos", "📝 Solicitar", "👤 Meus Dados"])

    hoje = date.today()
    with aba_hol:
        _tab_holerite(nome, hoje)
    with aba_esp:
        _tab_espelho(nome, hoje)
    with aba_sld:
        _tab_saldos(nome)
    with aba_sol:
        _tab_solicitar(nome)
    with aba_dados:
        _tab_meus_dados(nome)


def _seletor_competencia(prefixo: str, hoje: date):
    import streamlit as st
    c1, c2 = st.columns(2)
    with c1:
        mes = int(st.selectbox("Mês", list(range(1, 13)), index=hoje.month - 1,
                               key=f"{prefixo}_mes"))
    with c2:
        ano = int(st.number_input("Ano", value=hoje.year, min_value=2015,
                                  max_value=hoje.year, step=1, key=f"{prefixo}_ano"))
    return mes, ano


def _tab_holerite(nome: str, hoje: date) -> None:
    import streamlit as st
    mes, ano = _seletor_competencia("portal_hol", hoje)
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

    cols = [c for c in ["data", "entrada", "almoco_ida", "almoco_retorno",
                        "saida", "total_horas"] if c in df.columns]
    st.dataframe(df[cols] if cols else df, use_container_width=True, hide_index=True)


def _tab_saldos(nome: str) -> None:
    import streamlit as st
    try:
        try:
            from utils.banco_horas import obter_saldo
        except ImportError:
            from banco_horas import obter_saldo
        saldo = obter_saldo(nome)
    except Exception:
        saldo = 0.0
    st.metric("🏦 Banco de horas", f"{saldo:+.1f} h")

    st.divider()
    st.markdown("**Férias**")
    fer = _ferias_do_funcionario(nome)
    if fer is None or fer.empty:
        st.caption("Nenhuma férias registrada.")
    else:
        cols = [c for c in ["data_inicio", "data_fim", "periodo_numero", "observacao"]
                if c in fer.columns]
        st.dataframe(fer[cols] if cols else fer,
                     use_container_width=True, hide_index=True)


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
        d = "".join(ch for ch in str(c or "") if ch.isdigit())
        return f"***.{d[3:6]}.***-**" if len(d) >= 6 else "—"

    linhas = [
        ("Nome",         dados.get("nome")),
        ("CPF",          _cpf_mask(dados.get("cpf")) if dados.get("cpf") else None),
        ("Cargo/Função", dados.get("funcao") or dados.get("cargo")),
        ("Setor/Equipe", dados.get("setor") or dados.get("equipe")),
        ("Admissão",     dados.get("data_admissao")),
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

    tipo_lbl = st.radio("Tipo de solicitação", ["Férias", "Abono de falta", "Documento"],
                        horizontal=True, key="portal_sol_tipo")

    if tipo_lbl == "Documento":
        _docs = [
            "Declaração de vínculo empregatício",
            "Comprovante de rendimentos",
            "Declaração de horário de trabalho",
            "Nada consta / Outros",
        ]
        doc = st.selectbox("Documento desejado", _docs, key="portal_sol_doc")
        obs_doc = st.text_area("Observação", key="portal_sol_doc_obs", placeholder="Opcional")
        if st.button("Solicitar documento", type="primary", key="portal_sol_doc_btn"):
            gestor = (_dados_cadastrais(nome) or {}).get("gestor_direto") or None
            dados = {"documento": doc, "motivo": obs_doc.strip(), "origem": "portal_colaborador"}
            try:
                criar_solicitacao("documento", nome, dados, gestor)
                st.success("✅ Pedido de documento enviado! O RH irá providenciar.")
            except Exception as e:
                st.error(f"Não foi possível enviar. Motivo: {e}")
        return

    c1, c2 = st.columns(2)
    with c1:
        d_ini = st.date_input("Data início", key="portal_sol_ini")
    with c2:
        d_fim = st.date_input("Data fim", key="portal_sol_fim")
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
            st.success("✅ Solicitação enviada! O RH/gestor irá avaliar.")
        except Exception as e:
            st.error(f"Não foi possível enviar. Motivo: {e}")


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
        "🔒 O link é pessoal e funciona **sem senha** — quem tiver o link acessa o "
        "portal daquele funcionário (holerite, espelho, saldos e solicitações). "
        "Distribua com cuidado."
    )

    try:
        from utils.cache import listar_nomes_funcionarios_ativos
    except ImportError:
        from cache import listar_nomes_funcionarios_ativos

    nomes = list(listar_nomes_funcionarios_ativos())
    if not nomes:
        st.warning("Nenhum funcionário ativo cadastrado.")
        return

    nome = st.selectbox("Funcionário", nomes, key="portal_admin_func")
    link = url_portal(nome)
    base = _base_url()

    st.text_input("Link pessoal", value=link, key="portal_admin_link")
    if not base:
        st.caption("💡 O link é relativo. Configure `APP_BASE_URL` em `st.secrets` "
                   "para gerar a URL completa, ou prefixe com o endereço do sistema.")
