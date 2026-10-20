# -*- coding: utf-8 -*-
"""
Aba WhatsApp — Sistema KITAGAWA
Integra envio de mensagens via:
  • WhatsApp Web  — link wa.me / web.whatsapp.com (sem API)
  • WhatsApp Business Cloud API  — Meta Graph API v20
"""

import html as _html_mod
import os
import re
import json
import logging
import urllib.parse
from datetime import datetime
from typing import Optional

import pandas as pd
import streamlit as st

# ✅ FIX: requests protegido com try/except — módulo externo, pode não estar instalado
try:
    import requests
    _REQUESTS_OK = True
except ImportError:
    requests = None  # type: ignore
    _REQUESTS_OK = False

from utils.db import get_connection

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────────────────────────────────────
META_API_URL = "https://graph.facebook.com/v20.0/{phone_number_id}/messages"

STATUS_CORES = {
    "enviado":  ("✅", "#27ae60"),
    "erro":     ("❌", "#e74c3c"),
    "pendente": ("⏳", "#f39c12"),
}

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS GERAIS
# ─────────────────────────────────────────────────────────────────────────────

def _apenas_digitos(tel: str) -> str:
    return re.sub(r"\D", "", tel or "")


def _formatar_tel_br(tel: str) -> str:
    d = _apenas_digitos(tel)
    if len(d) == 11:
        return f"({d[:2]}) {d[2:7]}-{d[7:]}"
    if len(d) == 10:
        return f"({d[:2]}) {d[2:6]}-{d[6:]}"
    return tel


def _numero_internacional(tel: str) -> str:
    """Garante prefixo 55 (Brasil) e retorna somente dígitos."""
    d = _apenas_digitos(tel)
    if not d.startswith("55"):
        d = "55" + d
    return d


def _link_whatsapp_web(tel: str, texto: str = "") -> str:
    d = _numero_internacional(tel)
    msg_enc = urllib.parse.quote(texto)
    return f"https://web.whatsapp.com/send?phone={d}&text={msg_enc}"


def _link_wa_me(tel: str, texto: str = "") -> str:
    d = _numero_internacional(tel)
    msg_enc = urllib.parse.quote(texto)
    return f"https://wa.me/{d}?text={msg_enc}"


# ─────────────────────────────────────────────────────────────────────────────
# BANCO DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _garantir_tabelas():
    """Cria tabelas de mensagens e configurações WhatsApp se não existirem."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS whatsapp_mensagens (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                destinatario TEXT NOT NULL,
                telefone    TEXT NOT NULL,
                mensagem    TEXT NOT NULL,
                metodo      TEXT NOT NULL DEFAULT 'web',
                status      TEXT NOT NULL DEFAULT 'pendente',
                erro        TEXT,
                data_envio  TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS whatsapp_templates (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                nome    TEXT UNIQUE NOT NULL,
                corpo   TEXT NOT NULL,
                criado_em TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        # Templates padrão
        templates_padrao = [
            ("🎉 Boas-vindas",
             "Olá {nome}! Seja bem-vindo(a) à equipe KITAGAWA. "
             "Estamos felizes em tê-lo(a) conosco. Qualquer dúvida, entre em contato!"),
            ("📅 Lembrete de Ponto",
             "Olá {nome}, lembrete: não se esqueça de registrar seu ponto hoje. "
             "Contamos com você! — Equipe KITAGAWA"),
            ("🏖️ Aviso de Férias",
             "Olá {nome}! Suas férias foram programadas. "
             "Qualquer dúvida entre em contato com o RH. Boas férias!"),
            ("⚠️ Aviso Geral",
             "Olá {nome}, passando um recado importante da equipe KITAGAWA. "
             "Por favor, verifique suas informações no sistema."),
            ("💰 Contracheque",
             "Olá {nome}, seu contracheque do mês está disponível. "
             "Acesse o sistema KITAGAWA para visualizar os detalhes."),
        ]
        for nome_t, corpo_t in templates_padrao:
            conn.execute(
                "INSERT OR IGNORE INTO whatsapp_templates (nome, corpo) VALUES (?,?)",
                (nome_t, corpo_t),
            )
        # ✅ FIX: conn.commit() removido — get_connection() já faz commit.


def _salvar_mensagem(destinatario: str, telefone: str, mensagem: str,
                     metodo: str, status: str, erro: Optional[str] = None):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO whatsapp_mensagens
                (destinatario, telefone, mensagem, metodo, status, erro, data_envio)
            VALUES (?,?,?,?,?,?, datetime('now','localtime'))
            """,
            (destinatario, telefone, mensagem, metodo, status, erro),
        )
        # ✅ FIX: conn.commit() removido — get_connection() já faz commit.


def _obter_historico(limite: int = 100) -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql(
            "SELECT * FROM whatsapp_mensagens ORDER BY id DESC LIMIT ?",
            conn, params=(limite,)
        )


def _obter_templates() -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql(
            "SELECT * FROM whatsapp_templates ORDER BY nome ASC", conn
        )


# ─────────────────────────────────────────────────────────────────────────────
# CONFIG (salva em session_state + tabela configuracoes)
# ─────────────────────────────────────────────────────────────────────────────

def _ofuscar(valor: str) -> str:
    """
    ✅ SEG — Cifra token sensível com Fernet antes de salvar no banco.
    Usa a mesma chave de cpf_cripto (kitagawa.key / st.secrets).
    Fallback para base64 se Fernet não estiver disponível ou sem chave configurada.
    """
    if not valor:
        return valor
    try:
        from utils.cpf_cripto import cifrar_cpf
        result = cifrar_cpf(valor)
        # Só usa resultado se efetivamente cifrou (diferente do original)
        if result and result != valor:
            return result
    except Exception:
        pass
    # Fallback garantido: base64 sempre produz valor diferente do original
    try:
        import base64
        return base64.b64encode(valor.encode("utf-8")).decode("ascii")
    except Exception:
        return valor


def _desofuscar(valor: str) -> str:
    """
    ✅ SEG — Decifra token com Fernet ou base64.
    Compatível com tokens salvos em Fernet, base64 ou texto puro.
    """
    if not valor:
        return valor
    try:
        from utils.cpf_cripto import decifrar_cpf
        result = decifrar_cpf(valor)
        if result and result != valor:
            return result
    except Exception:
        pass
    # Tenta base64 (fallback de _ofuscar sem Fernet)
    try:
        import base64
        decoded = base64.b64decode(valor.encode("ascii")).decode("utf-8")
        if decoded:
            return decoded
    except Exception:
        pass
    return valor


def _salvar_config(chave: str, valor: str):
    # ✅ Token ofuscado antes de salvar no banco (não fica em texto puro)
    _valor_salvo = _ofuscar(valor) if chave == "access_token" else valor
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO configuracoes (chave, valor) VALUES (?,?)
            ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor,
                updated_at=datetime('now','localtime')
            """,
            (f"whatsapp_{chave}", _valor_salvo),
        )


def _ler_config(chave: str, padrao: str = "") -> str:
    """
    ✅ SEG — Lê configuração com fallback para st.secrets.
    Ordem: st.secrets → banco de dados (cifrado) → padrão.
    """
    # 1. st.secrets tem prioridade (produção)
    secrets_map = {"access_token": "WA_ACCESS_TOKEN", "phone_number_id": "WA_PHONE_NUMBER_ID"}
    secret_key = secrets_map.get(chave)
    if secret_key:
        try:
            import streamlit as _st
            val = _st.secrets.get(secret_key, None)
            if val:
                return str(val)
        except Exception:
            pass  # st.secrets indisponível fora do Streamlit
    # 2. Banco de dados (cifrado)
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT valor FROM configuracoes WHERE chave=?",
                (f"whatsapp_{chave}",),
            ).fetchone()
            valor = row[0] if row else padrao
            return _desofuscar(valor) if chave == "access_token" and valor else valor
    except Exception:
        return padrao


# ─────────────────────────────────────────────────────────────────────────────
# ENVIO VIA META CLOUD API
# ─────────────────────────────────────────────────────────────────────────────

def _enviar_via_api(telefone: str, mensagem: str) -> dict:
    """
    Envia mensagem de texto simples via Meta WhatsApp Cloud API.
    Retorna dict com 'ok' (bool) e 'detalhe' (str).
    """
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return {"ok": False, "detalhe": "Modo demonstração: envio pela API desligado."}
    phone_id    = _ler_config("phone_number_id")
    access_tok  = _ler_config("access_token")

    if not phone_id or not access_tok:
        return {"ok": False, "detalhe": "Credenciais da API não configuradas."}

    numero = _numero_internacional(telefone)
    url    = META_API_URL.format(phone_number_id=phone_id)
    headers = {
        "Authorization": f"Bearer {access_tok}",
        "Content-Type":  "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to":   numero,
        "type": "text",
        "text": {"preview_url": False, "body": mensagem},
    }

    try:
        if not _REQUESTS_OK or requests is None:
            return {"ok": False, "detalhe": "Módulo 'requests' não instalado. Execute: pip install requests"}
        resp = requests.post(url, headers=headers, json=payload, timeout=15)
        if resp.status_code == 200:
            return {"ok": True, "detalhe": resp.json().get("messages", [{}])[0].get("id", "ok")}
        else:
            erro = resp.json().get("error", {}).get("message", resp.text)
            return {"ok": False, "detalhe": erro}
    except requests.exceptions.Timeout:
        return {"ok": False, "detalhe": "Tempo de conexão esgotado (timeout)."}
    except Exception as e:
        return {"ok": False, "detalhe": str(e)}


# ─────────────────────────────────────────────────────────────────────────────
# COMPONENTES DE UI
# ─────────────────────────────────────────────────────────────────────────────

def _renderizar_badge_status(status: str) -> str:
    icone, cor = STATUS_CORES.get(status, ("❓", "#888"))
    return (
        f"<span style='background:{cor}20; color:{cor}; border:1px solid {cor}; "
        f"border-radius:12px; padding:2px 10px; font-size:0.8rem;'>{icone} {status.capitalize()}</span>"
    )


def _secao_envio_individual(funcionarios_df: pd.DataFrame):
    st.markdown("### 📤 Enviar Mensagem Individual")

    col_dest, col_met = st.columns([3, 1])
    with col_dest:
        opcao = st.radio(
            "Destinatário",
            ["Funcionário cadastrado", "Número avulso"],
            horizontal=True,
            key="wa_dest_tipo",
        )
    with col_met:
        metodo = st.selectbox(
            "Método de envio",
            ["🌐 WhatsApp Web", "🚀 API (Business)"],
            key="wa_metodo",
        )

    nome_dest = ""
    tel_dest  = ""

    if opcao == "Funcionário cadastrado":
        if funcionarios_df.empty:
            st.warning("Nenhum funcionário com telefone cadastrado.")
            return
        opcoes_func = {
            f"{r['nome']} — {_formatar_tel_br(r['telefone'])}": r
            for _, r in funcionarios_df.iterrows()
        }
        selecionado = st.selectbox("Selecione o funcionário", list(opcoes_func.keys()), key="wa_func_sel")
        row_sel = opcoes_func[selecionado]
        nome_dest = str(row_sel["nome"])
        tel_dest  = str(row_sel["telefone"])
        st.caption(f"📱 Telefone: `{_formatar_tel_br(tel_dest)}`")
    else:
        c1, c2 = st.columns(2)
        nome_dest = c1.text_input("Nome do destinatário", key="wa_nome_avulso")
        tel_dest  = c2.text_input("Telefone", placeholder="(99) 99999-9999", key="wa_tel_avulso")

    # Templates
    df_tpl   = _obter_templates()
    tpl_map  = {"— Nenhum —": ""} | {r["nome"]: r["corpo"] for _, r in df_tpl.iterrows()}
    tpl_sel  = st.selectbox("📋 Template (opcional)", list(tpl_map.keys()), key="wa_tpl_sel")
    tpl_body = tpl_map[tpl_sel]

    # Preenchimento automático do template
    if tpl_body and nome_dest:
        tpl_body = tpl_body.replace("{nome}", nome_dest.split()[0].capitalize())

    mensagem = st.text_area(
        "✏️ Mensagem",
        value=tpl_body,
        height=130,
        max_chars=1024,
        key="wa_msg_individual",
        placeholder="Digite a mensagem ou escolha um template acima...",
    )
    chars = len(mensagem)
    st.caption(f"{chars}/1024 caracteres")

    # ── Botão de ação ──
    usar_api = "API" in metodo
    col_btn, col_prev = st.columns([1, 2])

    with col_btn:
        enviar = st.button(
            "📨 Enviar Agora" if usar_api else "🌐 Abrir WhatsApp Web",
            type="primary", width="stretch",
            key="wa_btn_enviar_ind",
        )

    with col_prev:
        if tel_dest:
            link_preview = _link_wa_me(tel_dest, mensagem)
            st.markdown(
                f"<a href='{link_preview}' target='_blank' style='text-decoration:none;'>"
                f"<button style='background:#25D366;color:#fff;border:none;padding:8px 16px;"
                f"border-radius:8px;cursor:pointer;font-size:0.9rem;'>💬 Abrir no wa.me</button></a>",
                unsafe_allow_html=True,
            )

    if enviar:
        d = _apenas_digitos(tel_dest)
        if not d or len(d) < 10:
            st.error("⚠️ Informe um número de telefone válido.")
            return
        if not mensagem.strip():
            st.error("⚠️ A mensagem não pode estar vazia.")
            return

        if usar_api:
            with st.spinner("Enviando via API…"):
                res = _enviar_via_api(d, mensagem)
            if res["ok"]:
                st.success(f"✅ Mensagem enviada! ID: `{res['detalhe']}`")
                _salvar_mensagem(nome_dest or d, d, mensagem, "api", "enviado")
            else:
                st.error(f"❌ Falha ao enviar: {res['detalhe']}")
                _salvar_mensagem(nome_dest or d, d, mensagem, "api", "erro", res["detalhe"])
        else:
            link = _link_whatsapp_web(d, mensagem)
            _salvar_mensagem(nome_dest or d, d, mensagem, "web", "enviado")
            st.success("✅ Registro salvo. Clique no link abaixo para enviar pelo WhatsApp Web:")
            st.markdown(
                f"<a href='{link}' target='_blank'>"
                f"<button style='background:#075E54;color:#fff;border:none;padding:10px 22px;"
                f"border-radius:8px;cursor:pointer;font-size:1rem;margin-top:6px;'>"
                f"📲 Abrir WhatsApp Web e Enviar</button></a>",
                unsafe_allow_html=True,
            )


def _secao_envio_massa(funcionarios_df: pd.DataFrame):
    st.markdown("### 📣 Disparo em Massa")

    if funcionarios_df.empty:
        st.warning("⚠️ Nenhum funcionário com telefone cadastrado. Cadastre telefones na aba **Funcionários**.")
        return

    # Filtros de seleção
    col_a, col_b = st.columns(2)
    with col_a:
        turno_filtro = st.multiselect(
            "Filtrar por Turno",
            options=sorted(funcionarios_df["turno"].dropna().unique().tolist()),
            key="wa_massa_turno", placeholder="Todos os turnos",
        )
    with col_b:
        equipe_filtro = st.multiselect(
            "Filtrar por Equipe",
            options=sorted(funcionarios_df["equipe"].dropna().unique().tolist()),
            key="wa_massa_equipe", placeholder="Todas as equipes",
        )

    df_filtrado = funcionarios_df.copy()
    if turno_filtro:
        df_filtrado = df_filtrado[df_filtrado["turno"].isin(turno_filtro)]
    if equipe_filtro:
        df_filtrado = df_filtrado[df_filtrado["equipe"].isin(equipe_filtro)]

    st.info(f"📋 **{len(df_filtrado)}** destinatários selecionados")

    # Prévia da lista
    with st.expander("👁️ Ver destinatários"):
        for _, r in df_filtrado.iterrows():
            st.write(f"• **{r['nome']}** — {_formatar_tel_br(r['telefone'])}")

    st.divider()

    # Templates
    df_tpl  = _obter_templates()
    tpl_map = {"— Nenhum —": ""} | {r["nome"]: r["corpo"] for _, r in df_tpl.iterrows()}
    tpl_sel = st.selectbox("📋 Template", list(tpl_map.keys()), key="wa_massa_tpl")

    mensagem_base = st.text_area(
        "✏️ Mensagem (use {nome} para personalizar)",
        value=tpl_map[tpl_sel],
        height=130,
        max_chars=1024,
        key="wa_msg_massa",
        placeholder="Ex.: Olá {nome}, aviso importante da KITAGAWA...",
    )

    metodo_massa = st.selectbox(
        "Método",
        ["🌐 WhatsApp Web (links gerados)", "🚀 API (Business) — envia automaticamente"],
        key="wa_metodo_massa",
    )
    usar_api = "API" in metodo_massa

    st.caption(
        "⚠️ **WhatsApp Web**: gera links para cada funcionário — você clica e confirma cada envio. "
        "**API**: dispara automaticamente para todos (requer configuração da API)."
    )

    if st.button("🚀 Iniciar Disparo", type="primary", key="wa_btn_massa"):
        if not mensagem_base.strip():
            st.error("❌ A mensagem não pode estar vazia.")
            return
        if df_filtrado.empty:
            st.error("❌ Nenhum destinatário selecionado.")
            return

        barra   = st.progress(0, text="Preparando…")
        total   = len(df_filtrado)
        sucesso = 0
        falha   = 0

        if usar_api:
            for idx, (_, row) in enumerate(df_filtrado.iterrows()):
                nome_p = row["nome"].split()[0].capitalize()
                msg_p  = mensagem_base.replace("{nome}", nome_p)
                tel    = _apenas_digitos(row["telefone"])
                barra.progress((idx + 1) / total, text=f"Enviando para {row['nome']}…")
                res = _enviar_via_api(tel, msg_p)
                if res["ok"]:
                    _salvar_mensagem(row["nome"], tel, msg_p, "api", "enviado")
                    sucesso += 1
                else:
                    _salvar_mensagem(row["nome"], tel, msg_p, "api", "erro", res["detalhe"])
                    falha += 1

            barra.empty()
            st.success(f"✅ Disparado! {sucesso} enviados | {falha} falhas.")
        else:
            # Gera tabela de links
            barra.empty()
            st.success("✅ Links gerados! Clique em cada um para abrir o WhatsApp Web.")
            for _, row in df_filtrado.iterrows():
                nome_p = row["nome"].split()[0].capitalize()
                msg_p  = mensagem_base.replace("{nome}", nome_p)
                tel    = _apenas_digitos(row["telefone"])
                link   = _link_whatsapp_web(tel, msg_p)
                _salvar_mensagem(row["nome"], tel, msg_p, "web", "enviado")
                st.markdown(
                    f"<div style='display:flex;align-items:center;gap:12px;margin:4px 0;'>"
                    f"<span style='min-width:220px;font-weight:600;'>👤 {_html_mod.escape(str(row['nome']))}</span>"
                    f"<span style='color:#888;min-width:140px;'>{_formatar_tel_br(tel)}</span>"
                    f"<a href='{link}' target='_blank'>"
                    f"<button style='background:#25D366;color:#fff;border:none;padding:4px 14px;"
                    f"border-radius:6px;cursor:pointer;'>💬 Enviar</button></a>"
                    f"</div>",
                    unsafe_allow_html=True,
                )


def _secao_templates():
    st.markdown("### 📋 Gerenciar Templates")

    df = _obter_templates()

    # Tabela de templates existentes
    for _, row in df.iterrows():
        with st.expander(f"📄 {row['nome']}"):
            novo_corpo = st.text_area(
                "Corpo",
                value=row["corpo"],
                key=f"tpl_corpo_{row['id']}",
                help="Use {nome} para personalizar com o primeiro nome do funcionário.",
            )
            c1, c2 = st.columns([1, 1])
            if c1.button("💾 Salvar", key=f"tpl_salvar_{row['id']}"):
                with get_connection() as conn:
                    conn.execute(
                        "UPDATE whatsapp_templates SET corpo=? WHERE id=?",
                        (novo_corpo, row["id"]),
                    )
                    # ✅ FIX: conn.commit() removido — get_connection() já faz commit.
                st.success("✅ Template atualizado!")
                st.rerun()
            _conf_tpl = st.checkbox("Confirmar exclusão do template", key=f"tpl_del_conf_{row['id']}")
            if c2.button("🗑️ Excluir", key=f"tpl_del_{row['id']}", type="secondary",
                         disabled=not _conf_tpl):
                with get_connection() as conn:
                    conn.execute("DELETE FROM whatsapp_templates WHERE id=?", (row["id"],))
                    # ✅ FIX: conn.commit() removido — get_connection() já faz commit.
                st.success("✅ Template excluído.")
                st.rerun()

    st.divider()
    st.markdown("#### ➕ Novo Template")
    with st.form("form_novo_template", clear_on_submit=True):
        nome_tpl  = st.text_input("Nome do template")
        corpo_tpl = st.text_area(
            "Corpo da mensagem",
            placeholder="Olá {nome}, ...",
            height=110,
        )
        if st.form_submit_button("✅ Criar Template"):
            if nome_tpl and corpo_tpl:
                # ✅ FIX: st.rerun() movido para FORA do with get_connection()
                _err_tpl = None
                with get_connection() as conn:
                    try:
                        conn.execute(
                            "INSERT INTO whatsapp_templates (nome, corpo) VALUES (?,?)",
                            (nome_tpl.strip(), corpo_tpl.strip()),
                        )
                    except Exception as e:
                        _err_tpl = e
                if _err_tpl:
                    st.error(f"Erro: {_err_tpl}")
                else:
                    st.success("✅ Template criado!")
                    st.rerun()
            else:
                st.warning("⚠️ Preencha nome e corpo do template.")


def _secao_historico():
    st.markdown("### 📜 Histórico de Mensagens")

    df = _obter_historico(200)
    if df.empty:
        st.info("Nenhuma mensagem registrada ainda.")
        return

    # Métricas rápidas
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total", len(df))
    m2.metric("Enviadas",  len(df[df["status"] == "enviado"]))
    m3.metric("Erros",     len(df[df["status"] == "erro"]))
    m4.metric("Via API",   len(df[df["metodo"]  == "api"]))

    st.divider()

    # Filtros
    c1, c2 = st.columns(2)
    fil_status = c1.selectbox("Status", ["Todos", "enviado", "erro", "pendente"], key="hist_status")
    fil_metodo = c2.selectbox("Método", ["Todos", "api", "web"],                  key="hist_metodo")

    df_f = df.copy()
    if fil_status != "Todos":
        df_f = df_f[df_f["status"] == fil_status]
    if fil_metodo != "Todos":
        df_f = df_f[df_f["metodo"] == fil_metodo]

    # Exibição
    for _, row in df_f.head(50).iterrows():
        icone, cor = STATUS_CORES.get(row["status"], ("❓", "#888"))
        with st.container():
            ca, cb, cc = st.columns([2.5, 1.5, 1])
            ca.markdown(
                f"**{_html_mod.escape(str(row['destinatario']))}** &nbsp; "
                f"<span style='color:#888;font-size:0.85rem;'>{_formatar_tel_br(row['telefone'])}</span>",
                unsafe_allow_html=True,
            )
            cb.markdown(str(row.get("data_envio", ""))[:16])
            cc.markdown(
                f"<span style='background:{cor}20;color:{cor};border:1px solid {cor};"
                f"border-radius:10px;padding:2px 8px;font-size:0.75rem;'>"
                f"{icone} {row['status']}</span> "
                f"<span style='font-size:0.75rem;color:#aaa;'>({row['metodo']})</span>",
                unsafe_allow_html=True,
            )
            with st.expander("💬 Ver mensagem"):
                st.write(row["mensagem"])
                if row.get("erro"):
                    st.error(f"Erro: {row['erro']}")

    st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
    _conf_hist = st.checkbox("Confirmar: apagar TODO o histórico de mensagens", key="wa_limpar_hist_conf")
    if st.button("🗑️ Limpar Histórico Completo", key="wa_limpar_hist", type="secondary",
                 disabled=not _conf_hist):
        with get_connection() as conn:
            conn.execute("DELETE FROM whatsapp_mensagens")
            # ✅ FIX: conn.commit() removido — get_connection() já faz commit.
        st.success("✅ Histórico limpo.")
        st.rerun()


def _secao_configuracoes():
    st.markdown("### ⚙️ Configurações da API WhatsApp Business")

    with st.container(border=True):
        st.markdown(
            """
            #### 📖 Como configurar a API
            1. Acesse o [Meta for Developers](https://developers.facebook.com/)
            2. Crie um App do tipo **Business**
            3. Ative o produto **WhatsApp**
            4. Vá em **WhatsApp > API Setup** e copie:
               - **Phone Number ID** (ex.: `123456789012345`)
               - **Temporary Access Token** (ou gere um permanente)
            5. Para envio de produção, você precisa de um número verificado e aprovação da Meta.
            """,
            unsafe_allow_html=False,
        )

    st.divider()

    phone_id_atual = _ler_config("phone_number_id")
    token_atual    = _ler_config("access_token")

    with st.form("form_wa_config"):
        phone_id = st.text_input(
            "📞 Phone Number ID",
            value=phone_id_atual,
            placeholder="123456789012345",
            help="Encontrado no painel Meta > WhatsApp > API Setup",
        )
        access_token = st.text_input(
            "🔑 Access Token",
            value=token_atual,
            type="password",
            placeholder="EAAxxxxxxxx...",
            help="Token temporário ou permanente da Meta API",
        )

        salvar = st.form_submit_button("💾 Salvar Configurações", type="primary")
        if salvar:
            _salvar_config("phone_number_id", phone_id.strip())
            _salvar_config("access_token",    access_token.strip())
            st.success("✅ Configurações salvas com segurança no banco de dados.")

    st.divider()
    st.markdown("#### 🧪 Testar Conexão com a API")
    tel_teste = st.text_input("Número de teste", placeholder="(99) 99999-9999", key="wa_tel_teste")
    if st.button("🔌 Testar Agora", key="wa_btn_teste"):
        d = _apenas_digitos(tel_teste)
        if len(d) < 10:
            st.error("❌ Informe um número válido.")
        else:
            with st.spinner("Testando…"):
                res = _enviar_via_api(d, "✅ Teste de conexão — Sistema KITAGAWA")
            if res["ok"]:
                st.success(f"✅ API funcionando! ID da mensagem: `{res['detalhe']}`")
            else:
                st.error(f"❌ Falha: {res['detalhe']}")


# ─────────────────────────────────────────────────────────────────────────────
# ABA PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

def aba_whatsapp():
    # ✅ FIX: _garantir_tabelas() mantida aqui intencionalmente — as tabelas WhatsApp
    # são opcionais e só existem quando o módulo é carregado. A migração 2.2 em
    # migrations.py também as cria, mas como fallback seguro para instalações que
    # pularam essa versão. A chamada é idempotente (CREATE TABLE IF NOT EXISTS).
    _garantir_tabelas()

    # Cabeçalho
    try:
        from utils.ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
    cabecalho_pagina(
        "WhatsApp — Central de Mensagens",
        subtitulo="Envie mensagens via WhatsApp Web ou API Business diretamente para os colaboradores",
        icone="💬",
    )

    # Carrega funcionários com telefone
    try:
        with get_connection() as conn:
            df_todos = pd.read_sql(
                """
                SELECT nome, telefone, turno, equipe, status
                FROM funcionarios
                WHERE TRIM(COALESCE(status,'')) != 'Demitido'
                  AND TRIM(COALESCE(telefone,'')) != ''
                ORDER BY nome
                """,
                conn,
            )
    except Exception as e:
        st.error(f"Erro ao carregar funcionários: {e}")
        df_todos = pd.DataFrame()

    qtd_com_tel = len(df_todos)
    qtd_sem_tel = 0
    try:
        with get_connection() as conn:
            row_sem = conn.execute(
                "SELECT COUNT(*) FROM funcionarios "
                "WHERE TRIM(COALESCE(status,'')) != 'Demitido' "
                "AND (telefone IS NULL OR TRIM(telefone)='')"
            ).fetchone()
            qtd_sem_tel = row_sem[0] if row_sem else 0
    except Exception as _e_wa:
        logger.debug("whatsapp: contagem sem telefone falhou — %s", _e_wa)
        pass

    # Métricas de topo
    m1, m2, m3 = st.columns(3)
    m1.metric("📱 Com telefone",  qtd_com_tel)
    m2.metric("⚠️ Sem telefone",  qtd_sem_tel,
              help="Cadastre o telefone na aba Funcionários")
    api_cfg = "✅ Configurada" if _ler_config("phone_number_id") else "❌ Não configurada"
    m3.metric("🔌 API Business", api_cfg)

    if qtd_sem_tel > 0:
        st.caption(
            f"⚠️ {qtd_sem_tel} colaborador(es) sem telefone cadastrado. "
            "Acesse a aba **👥 Funcionários** para adicionar."
        )

    st.divider()

    # ── CSS: aumenta fonte e padding das abas ────────────────────────────────
    st.markdown("""
        <style>
        div[data-testid="stTabs"] [role="tab"] p {
            font-size: 1.05rem !important;
            font-weight: 600 !important;
        }
        div[data-testid="stTabs"] [role="tab"] {
            padding: 10px 20px !important;
        }
        </style>
    """, unsafe_allow_html=True)

    # Sub-abas
    tab1, tab2, tab3, tab4, tab5, tab_conv = st.tabs([
        "📤 Individual",
        "📣 Disparo em Massa",
        "📋 Templates",
        "📜 Histórico",
        "⚙️ Configurações API",
        "🚨 Convocação de Urgência",
    ])

    with tab1:
        _secao_envio_individual(df_todos)

    with tab2:
        _secao_envio_massa(df_todos)

    with tab3:
        _secao_templates()

    with tab4:
        _secao_historico()

    with tab5:
        _secao_configuracoes()

    with tab_conv:
        from utils.convocacao_urgencia import aba_convocacao_urgencia
        aba_convocacao_urgencia()