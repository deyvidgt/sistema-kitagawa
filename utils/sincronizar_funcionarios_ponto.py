# -*- coding: utf-8 -*-
"""
sincronizar_funcionarios_ponto.py
==================================
Sincroniza a lista de funcionários ativos do Sistema Kitagawa com a
aba "Funcionários" da planilha Google usada pelo app de ponto offline.

Fluxo:
  1. Lê funcionários ativos do banco local (SQLite)
  2. Envia a lista para o Apps Script via POST
  3. O Apps Script sobrescreve a aba "Funcionários" na planilha
  4. O app de ponto busca essa lista ao abrir

Uso no Streamlit (chamada direta):
    from sincronizar_funcionarios_ponto import sincronizar, aba_sincronizacao

    sincronizar()                          # retorna dict com resultado
    aba_sincronizacao()                    # renderiza aba completa na UI
"""
from __future__ import annotations

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import streamlit as st

from utils.db import get_connection

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURAÇÃO
# ─────────────────────────────────────────────────────────────────────────────

_APPS_SCRIPT_URL_PADRAO = (
    "https://script.google.com/macros/s/"
    "AKfycbxtLyIzv-23KYlMbXvItegasyYvvgTEjDDWqiDt3s_hgoKjuVbxkUu_KICM0Rdc-WCw/exec"
)


def _obter_script_url() -> str:
    """Retorna URL do Apps Script com fallback para a URL padrão."""
    try:
        url = st.secrets.get("APPS_SCRIPT_PONTO_URL", "")
        if url and url.startswith("http"):
            return str(url).strip()
    except Exception:
        pass
    url_env = os.environ.get("APPS_SCRIPT_PONTO_URL", "")
    if url_env and url_env.startswith("http"):
        return url_env.strip()
    return _APPS_SCRIPT_URL_PADRAO


# ─────────────────────────────────────────────────────────────────────────────
# ENVIO (Sistema → App de Ponto)
# ─────────────────────────────────────────────────────────────────────────────

def listar_funcionarios_ativos() -> list[str]:
    """
    Retorna lista de nomes dos funcionários ativos, ordenada alfabeticamente.
    Exclui demitidos e inativos — os mesmos critérios do app de ponto.
    """
    try:
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT nome FROM funcionarios
                WHERE TRIM(UPPER(COALESCE(status, '')))
                      NOT IN ('DEMITIDO', 'INATIVO', 'DEMISSÃO')
                ORDER BY nome ASC
                """
            ).fetchall()
        return [r[0].strip() for r in rows if r[0] and r[0].strip()]
    except Exception as e:
        logger.error("sincronizar_funcionarios_ponto.listar: %s", e)
        return []


def sincronizar(forcar: bool = False) -> dict:
    """
    Envia a lista de funcionários ativos para o Apps Script.
    Retorna dict com: ok, total, mensagem, timestamp.
    """
    try:
        import requests as _req
    except ImportError:
        return {
            "ok": False, "total": 0, "timestamp": "",
            "mensagem": "Biblioteca 'requests' não instalada. Execute: pip install requests",
        }

    url = _obter_script_url()
    funcionarios = listar_funcionarios_ativos()

    if not funcionarios:
        return {
            "ok": False, "total": 0, "timestamp": "",
            "mensagem": "Nenhum funcionário ativo encontrado no banco.",
        }

    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    try:
        resp = _req.post(
            url,
            json={"acao": "sincronizar_funcionarios", "funcionarios": funcionarios},
            timeout=15,
        )
        if resp.status_code < 400:
            logger.info(
                "sincronizar_funcionarios_ponto: %d funcionários enviados em %s",
                len(funcionarios), agora,
            )
            return {
                "ok": True,
                "total": len(funcionarios),
                "timestamp": agora,
                "mensagem": f"✅ {len(funcionarios)} funcionários sincronizados com o app de ponto ({agora})",
            }
        else:
            return {
                "ok": False, "total": 0, "timestamp": agora,
                "mensagem": f"❌ Apps Script retornou status {resp.status_code}. Verifique a implantação.",
            }
    except Exception as e:
        logger.error("sincronizar_funcionarios_ponto.sincronizar: %s", e)
        return {
            "ok": False, "total": 0, "timestamp": agora,
            "mensagem": f"❌ Erro ao conectar com o Apps Script: {e}",
        }


# ─────────────────────────────────────────────────────────────────────────────
# RECEBIMENTO (App de Ponto → Sistema) — sync bidirecional
# ─────────────────────────────────────────────────────────────────────────────

def buscar_registros_pendentes() -> list[dict]:
    """
    Busca registros de ponto gravados no app externo que ainda não foram
    importados para o banco local. Chama o Apps Script com acao=buscar_pendentes.

    Cada registro retornado tem o formato:
        {
          "nome": str,
          "data": "YYYY-MM-DD",
          "entrada": "HH:MM" | "",
          "saida": "HH:MM" | "",
          "tipo": "entrada" | "saida" | "manual",
          "dispositivo": str,
          "timestamp_app": str,
          "id_externo": str   # ID único no App Script (para marcar como importado)
        }

    Returns:
        Lista de registros pendentes (vazia se nenhum ou em caso de erro).
    """
    try:
        import requests as _req
    except ImportError:
        logger.warning("buscar_registros_pendentes: 'requests' não instalado")
        return []

    url = _obter_script_url()
    try:
        resp = _req.post(
            url,
            json={"acao": "buscar_pendentes"},
            timeout=20,
        )
        if resp.status_code >= 400:
            logger.warning("buscar_pendentes: HTTP %s", resp.status_code)
            return []
        dados = resp.json()
        registros = dados.get("registros", []) if isinstance(dados, dict) else dados
        logger.info("buscar_registros_pendentes: %d registro(s) encontrado(s)", len(registros))
        return registros if isinstance(registros, list) else []
    except Exception as e:
        logger.error("buscar_registros_pendentes: %s", e)
        return []


def importar_registro(registro: dict) -> bool:
    """
    Importa um único registro de ponto externo para a tabela `registros`
    do banco local, com proteção contra duplicatas via UPSERT.

    Args:
        registro: dict com campos nome, data, entrada, saida (ver buscar_registros_pendentes).

    Returns:
        True se inserido/atualizado, False se erro.
    """
    nome   = (registro.get("nome") or "").strip()
    data   = (registro.get("data") or "").strip()
    entrad = (registro.get("entrada") or "").strip()
    saida  = (registro.get("saida") or "").strip()

    if not nome or not data:
        logger.warning("importar_registro: registro sem nome/data ignorado")
        return False

    try:
        with get_connection() as conn:
            # Verifica se já existe registro para esse funcionário nessa data
            existe = conn.execute(
                "SELECT id FROM registros WHERE nome=? AND data=?",
                (nome, data),
            ).fetchone()

            if existe:
                # Atualiza só campos vazios — não sobrescreve lançamento manual
                conn.execute("""
                    UPDATE registros SET
                        entrada = CASE WHEN (entrada IS NULL OR entrada='') AND ? != ''
                                       THEN ? ELSE entrada END,
                        saida   = CASE WHEN (saida   IS NULL OR saida  ='') AND ? != ''
                                       THEN ? ELSE saida   END,
                        origem  = COALESCE(origem, 'app_ponto')
                    WHERE nome=? AND data=?
                """, (entrad, entrad, saida, saida, nome, data))
            else:
                conn.execute("""
                    INSERT INTO registros (nome, data, entrada, saida, origem)
                    VALUES (?, ?, ?, ?, 'app_ponto')
                """, (nome, data, entrad or None, saida or None))

        return True
    except Exception as e:
        logger.error("importar_registro (%s %s): %s", nome, data, e)
        return False


def marcar_importados(ids_externos: list[str]) -> bool:
    """
    Notifica o Apps Script que os registros com os IDs informados foram
    importados com sucesso, para que não sejam retornados novamente.

    Args:
        ids_externos: lista de id_externo retornados por buscar_registros_pendentes.

    Returns:
        True se o Apps Script confirmou, False em caso de erro.
    """
    if not ids_externos:
        return True
    try:
        import requests as _req
        resp = _req.post(
            _obter_script_url(),
            json={"acao": "marcar_importados", "ids": ids_externos},
            timeout=15,
        )
        return resp.status_code < 400
    except Exception as e:
        logger.error("marcar_importados: %s", e)
        return False


def importar_todos_pendentes() -> dict:
    """
    Busca e importa todos os registros de ponto pendentes do app externo.

    Returns:
        dict com:
            ok          (bool)  — True se executou sem erro crítico
            importados  (int)   — registros inseridos/atualizados com sucesso
            erros       (int)   — registros que falharam na importação
            total       (int)   — total encontrado no app
            mensagem    (str)   — texto para exibir ao usuário
            timestamp   (str)   — data/hora da execução
    """
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    resultado = {
        "ok": True, "importados": 0, "erros": 0,
        "total": 0, "mensagem": "", "timestamp": agora,
    }

    pendentes = buscar_registros_pendentes()
    resultado["total"] = len(pendentes)

    if not pendentes:
        resultado["mensagem"] = f"✅ Nenhum registro pendente no app de ponto ({agora})"
        return resultado

    ids_ok: list[str] = []
    for reg in pendentes:
        if importar_registro(reg):
            resultado["importados"] += 1
            if reg.get("id_externo"):
                ids_ok.append(reg["id_externo"])
        else:
            resultado["erros"] += 1

    # Marcar como importados no Apps Script
    if ids_ok:
        marcar_importados(ids_ok)

    erros = resultado["erros"]
    imp   = resultado["importados"]
    if erros == 0:
        resultado["mensagem"] = (
            f"✅ {imp} registro(s) importado(s) do app de ponto ({agora})"
        )
    else:
        resultado["ok"] = erros == resultado["total"]  # só False se tudo falhou
        resultado["mensagem"] = (
            f"⚠️ {imp} importado(s), {erros} erro(s) — verifique os logs ({agora})"
        )

    logger.info(
        "importar_todos_pendentes: total=%d ok=%d erros=%d",
        resultado["total"], imp, erros,
    )
    return resultado
    """
    Retorna lista de nomes dos funcionários ativos, ordenada alfabeticamente.
    Exclui demitidos e inativos — os mesmos critérios do app de ponto.
    """
    try:
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT nome FROM funcionarios
                WHERE TRIM(UPPER(COALESCE(status, '')))
                      NOT IN ('DEMITIDO', 'INATIVO', 'DEMISSÃO')
                ORDER BY nome ASC
                """
            ).fetchall()
        return [r[0].strip() for r in rows if r[0] and r[0].strip()]
    except Exception as e:
        logger.error("sincronizar_funcionarios_ponto.listar: %s", e)
        return []


def sincronizar(forcar: bool = False) -> dict:
    """
    Envia a lista de funcionários ativos para o Apps Script,
    que grava na aba 'Funcionários' da planilha de ponto.

    Args:
        forcar: ignora cache de tempo e sempre sincroniza

    Returns:
        dict com chaves:
            ok        (bool)  — True se a sincronização foi bem-sucedida
            total     (int)   — quantidade de funcionários enviados
            mensagem  (str)   — mensagem para exibir ao usuário
            timestamp (str)   — data/hora da sincronização
    """
    try:
        import requests as _req
    except ImportError:
        return {
            "ok": False, "total": 0, "timestamp": "",
            "mensagem": "Biblioteca 'requests' não instalada. Execute: pip install requests",
        }

    url = _obter_script_url()
    funcionarios = listar_funcionarios_ativos()

    if not funcionarios:
        return {
            "ok": False, "total": 0, "timestamp": "",
            "mensagem": "Nenhum funcionário ativo encontrado no banco.",
        }

    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    try:
        resp = _req.post(
            url,
            json={"acao": "sincronizar_funcionarios", "funcionarios": funcionarios},
            timeout=15,
        )
        # Apps Script com mode no-cors retorna resposta opaca — qualquer 2xx = OK
        if resp.status_code < 400:
            logger.info(
                "sincronizar_funcionarios_ponto: %d funcionários enviados em %s",
                len(funcionarios), agora,
            )
            return {
                "ok": True,
                "total": len(funcionarios),
                "timestamp": agora,
                "mensagem": f"✅ {len(funcionarios)} funcionários sincronizados com o app de ponto ({agora})",
            }
        else:
            return {
                "ok": False, "total": 0, "timestamp": agora,
                "mensagem": f"❌ Apps Script retornou status {resp.status_code}. Verifique a implantação.",
            }
    except Exception as e:
        logger.error("sincronizar_funcionarios_ponto.sincronizar: %s", e)
        return {
            "ok": False, "total": 0, "timestamp": agora,
            "mensagem": f"❌ Erro ao conectar com o Apps Script: {e}",
        }


# ─────────────────────────────────────────────────────────────────────────────
# UI STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def atualizar_html_local(funcionarios=None):
    """Atualiza as opcoes fixas do ponto_kitagawa.html com funcionarios do banco."""
    import re as _re
    from pathlib import Path as _Path

    if funcionarios is None:
        funcionarios = listar_funcionarios_ativos()
    if not funcionarios:
        return {"ok": False, "total": 0, "mensagem": "Nenhum funcionario ativo."}

    _html_path = _Path(__file__).parent / "ponto_kitagawa.html"
    if not _html_path.exists():
        return {"ok": False, "total": 0,
                "mensagem": "ponto_kitagawa.html nao encontrado."}
    try:
        src_html = _html_path.read_text(encoding="utf-8")
        sep = "\n      "
        opcoes = sep.join(
            "<option>" + nome + "</option>" for nome in sorted(funcionarios)
        )
        placeholder = "Selecionar funcionario..."
        # Localizar placeholder real (com acentos)
        import unicodedata
        for variante in ["Selecionar funcionário...", "Selecionar funcionario..."]:
            if variante in src_html:
                placeholder = variante
                break
        def _sub(m):
            return m.group(1) + "\n      " + opcoes + "\n    " + m.group(3)
        padrao = (
            r'(<option value="">'  + _re.escape(placeholder) + r'</option>)'
            r'(.*?)'
            r'(</select>)'
        )
        novo_html, n = _re.subn(padrao, _sub, src_html, flags=_re.DOTALL)
        if n == 0:
            return {"ok": False, "total": 0, "mensagem": "Padrao nao encontrado no HTML."}
        _html_path.write_text(novo_html, encoding="utf-8")
        logger.info("atualizar_html_local: %d funcionarios", len(funcionarios))
        return {
            "ok": True, "total": len(funcionarios),
            "mensagem": "HTML atualizado com " + str(len(funcionarios)) + " funcionarios.",
        }
    except Exception as e:
        logger.error("atualizar_html_local: %s", e)
        return {"ok": False, "total": 0, "mensagem": str(e)}


def aba_sincronizacao() -> None:
    """
    Renderiza a seção de sincronização bidirecional com o app de ponto.
    Envio: Sistema → App (lista de funcionários).
    Recebimento: App → Sistema (registros de ponto pendentes).
    """
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "App de Ponto Offline — Sincronização Bidirecional",
        subtitulo=(
            "Mantém o app de ponto atualizado com os funcionários do sistema e "
            "importa automaticamente os registros batidos no campo."
        ),
        icone="📱",
    )

    funcionarios = listar_funcionarios_ativos()
    total = len(funcionarios)

    # ── KPIs ────────────────────────────────────────────────
    c1, c2, c3 = st.columns(3)
    c1.metric("Funcionários ativos", total)
    c2.metric("Último envio", st.session_state.get("_sync_ponto_ts", "—"))
    c3.metric("Última importação", st.session_state.get("_sync_import_ts", "—"))

    tab_envio, tab_import = st.tabs([
        "📤 Enviar funcionários para o app",
        "📥 Importar registros do app",
    ])

    # ── ABA ENVIO ────────────────────────────────────────────
    with tab_envio:
        if funcionarios:
            with st.expander(f"Prévia — {total} funcionário(s)", expanded=False):
                for i, nome in enumerate(funcionarios, 1):
                    st.write(f"{i:02d}. {nome}")
        else:
            st.warning("⚠️ Nenhum funcionário ativo encontrado no banco.")

        col_btn, col_html = st.columns(2)
        with col_btn:
            if st.button(
                "🔄 Sincronizar lista agora",
                type="primary",
                use_container_width=True,
                disabled=total == 0,
                help="Envia a lista de funcionários ativos para a planilha Google do app",
            ):
                with st.spinner(f"Enviando {total} funcionários…"):
                    res = sincronizar(forcar=True)
                if res["ok"]:
                    st.success(res["mensagem"])
                    st.session_state["_sync_ponto_ts"] = res["timestamp"]
                    st.balloons()
                else:
                    st.error(res["mensagem"])

        with col_html:
            if st.button(
                "📄 Atualizar HTML local",
                use_container_width=True,
                disabled=total == 0,
                help="Atualiza ponto_kitagawa.html para uso offline sem internet",
            ):
                res_html = atualizar_html_local(funcionarios)
                if res_html["ok"]:
                    st.success("✅ " + res_html["mensagem"])
                else:
                    st.error("❌ " + res_html["mensagem"])

        st.info(
            "💡 Sincronize sempre que admitir ou demitir um funcionário. "
            "O app atualiza a lista automaticamente na próxima abertura com internet.",
            icon=None,
        )

    # ── ABA IMPORTAÇÃO ───────────────────────────────────────
    with tab_import:
        st.markdown(
            "Busca no app de ponto os registros batidos no campo que ainda "
            "não chegaram ao sistema e importa automaticamente."
        )

        col_imp, col_info = st.columns([1, 2])
        with col_imp:
            if st.button(
                "📥 Importar registros pendentes",
                type="primary",
                use_container_width=True,
                help="Busca e importa registros de ponto gravados no app externo",
            ):
                with st.spinner("Buscando registros no app de ponto…"):
                    res = importar_todos_pendentes()

                st.session_state["_sync_import_ts"] = res["timestamp"]
                st.session_state["_sync_import_res"] = res

                if res["erros"] == 0:
                    st.success(res["mensagem"])
                    if res["importados"] > 0:
                        st.balloons()
                else:
                    st.warning(res["mensagem"])

        with col_info:
            if "_sync_import_res" in st.session_state:
                r = st.session_state["_sync_import_res"]
                m1, m2, m3 = st.columns(3)
                m1.metric("Encontrados", r["total"])
                m2.metric("Importados", r["importados"])
                m3.metric("Erros", r["erros"])

        st.divider()
        with st.expander("ℹ️ Como funciona a sincronização bidirecional"):
            st.markdown("""
**Envio (Sistema → App):**
1. Funcionário admitido ou demitido no sistema
2. Clique em "Sincronizar lista" — atualiza a planilha Google
3. App de ponto busca a lista atualizada na próxima abertura com internet

**Recebimento (App → Sistema):**
1. Colaborador registra ponto no app (online ou offline)
2. Registro fica em fila no Apps Script aguardando importação
3. Clique em "Importar registros pendentes" — traz todos de uma vez
4. Sistema marca os registros como importados — não duplica na próxima vez

**Proteção contra duplicatas:**
- Registros existentes não são sobrescritos
- Campos vazios (ex: saída ainda não batida) são preenchidos sem apagar o horário anterior
- Origem gravada como `app_ponto` para auditoria
            """)

    # ── Auto-sync na abertura ────────────────────────────────
    if "_sync_ponto_auto" not in st.session_state:
        st.session_state["_sync_ponto_auto"] = True
        res_env = sincronizar()
        if res_env["ok"]:
            st.session_state["_sync_ponto_ts"] = res_env["timestamp"]
            atualizar_html_local(funcionarios)
        # Importação automática silenciosa na abertura
        res_imp = importar_todos_pendentes()
        if res_imp["importados"] > 0:
            st.session_state["_sync_import_ts"] = res_imp["timestamp"]
            st.toast(f"📥 {res_imp['importados']} registro(s) importado(s) do app", icon="✅")
    st.subheader("📱 App de Ponto Offline — Sincronização de Funcionários")
    st.caption(
        "Exporta automaticamente os funcionários ativos do sistema para o app de "
        "registro de ponto offline. A lista fica disponível mesmo sem internet."
    )

    # ── Status atual ─────────────────────────────────────────
    funcionarios = listar_funcionarios_ativos()
    total = len(funcionarios)

    col1, col2 = st.columns(2)
    with col1:
        st.metric("Funcionários ativos no sistema", total)
    with col2:
        ultimo = st.session_state.get("_sync_ponto_ts", "Nunca sincronizado")
        st.metric("Última sincronização", ultimo)

    # ── Lista prévia ─────────────────────────────────────────
    if funcionarios:
        with st.expander(f"Ver lista ({total} funcionários)", expanded=False):
            for i, nome in enumerate(funcionarios, 1):
                st.write(f"{i:02d}. {nome}")
    else:
        st.warning("⚠️ Nenhum funcionário ativo encontrado no banco.")

    divisor_secao()

    # ── Botão de sincronização ────────────────────────────────
    col_btn, col_auto = st.columns([1, 2])

    with col_btn:
        if st.button(
            "🔄 Sincronizar agora",
            type="primary",
            use_container_width=True,
            disabled=total == 0,
            help="Envia a lista atual de funcionários ativos para o app de ponto",
        ):
            with st.spinner(f"Enviando {total} funcionários para a planilha..."):
                resultado = sincronizar(forcar=True)

            if resultado["ok"]:
                st.success(resultado["mensagem"])
                st.session_state["_sync_ponto_ts"] = resultado["timestamp"]
                st.balloons()
            else:
                st.error(resultado["mensagem"])

        # ── Atualizar lista embutida no HTML ─────────────────
        if st.button(
            "📄 Atualizar HTML local",
            use_container_width=True,
            disabled=total == 0,
            help="Atualiza a lista de funcionários embutida no ponto_kitagawa.html "
                 "(fallback quando não há internet)",
        ):
            res_html = atualizar_html_local(funcionarios)
            if res_html["ok"]:
                st.success("✅ " + res_html["mensagem"])
            else:
                st.error("❌ " + res_html["mensagem"])

    with col_auto:
        st.info(
            "💡 **Dica:** Sincronize sempre que admitir ou demitir um funcionário. "
            "O app de ponto atualiza a lista automaticamente na próxima abertura com internet.",
            icon=None,
        )

    # ── Sincronização automática ao abrir a tela ──────────────
    # Sincroniza em background na primeira vez da sessão
    if "_sync_ponto_auto" not in st.session_state:
        st.session_state["_sync_ponto_auto"] = True
        resultado = sincronizar()
        if resultado["ok"]:
            st.session_state["_sync_ponto_ts"] = resultado["timestamp"]
            logger.info("sincronizar_funcionarios_ponto: auto-sync OK")
            # Atualiza também o HTML local silenciosamente
            atualizar_html_local(funcionarios)

    # ── Instruções ────────────────────────────────────────────
    with st.expander("ℹ️ Como funciona a integração"):
        st.markdown("""
**Ciclo automático:**

1. 👤 Você admite ou demite um funcionário no Sistema Kitagawa
2. 🔄 Clica em "Sincronizar agora" nesta tela (ou reabre a tela — sincroniza automaticamente)
3. 📋 A lista de funcionários ativos é enviada para a planilha Google
4. 📱 O app de ponto busca a lista atualizada na próxima abertura com internet
5. ✅ Funcionário novo aparece no app / demitido desaparece

**Funcionamento offline do app de ponto:**
- O app guarda a lista em cache local por até 1 hora
- Sem internet, usa a lista da última sincronização
- Registros feitos offline ficam em fila e são enviados automaticamente quando a internet voltar
        """)
