# -*- coding: utf-8 -*-
import html as _html_mod
from utils.download_utils import download_button as _st_download_button
import io
import logging
import streamlit as st
import pandas as pd
import re
from datetime import date, datetime, timedelta
from utils.db import get_connection

from utils.cpf_cripto import (
    cifrar_cpf, decifrar_cpf, cpf_para_exibicao,
    validar_cpf_formato as _validar_cpf_formato,  # ✅ consolidado: remove duplicação com funcionarios.py
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────

def _fmt_data_br(valor_iso: str) -> str:
    """Converte 'YYYY-MM-DD' -> 'DD-MM-YYYY'. Retorna '' se inválido."""
    s = str(valor_iso or "").strip().split(" ")[0]
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        return f"{s[8:10]}-{s[5:7]}-{s[0:4]}"
    return s  # já em outro formato ou vazio — devolve como está


def _parse_data_iso(valor_br: str) -> str | None:
    """Converte 'DD-MM-YYYY' (ou 'DD/MM/YYYY') -> 'YYYY-MM-DD' para salvar no banco.
    Aceita também YYYY-MM-DD direto. Retorna None se vazio ou inválido.
    """
    s = str(valor_br or "").strip().replace("/", "-")
    if not s:
        return None
    # Já está em ISO
    if len(s) == 10 and s[4] == "-":
        return s
    # DD-MM-YYYY
    if len(s) == 10 and s[2] == "-" and s[5] == "-":
        return f"{s[6:10]}-{s[3:5]}-{s[0:2]}"
    return None  # formato não reconhecido — descarta


def _formatar_telefone(tel: str) -> str:
    """Formata string de telefone para exibição amigável."""
    if not tel:
        return "—"
    digits = re.sub(r"\D", "", tel)
    if len(digits) == 11:
        return f"({digits[:2]}) {digits[2:7]}-{digits[7:]}"
    if len(digits) == 10:
        return f"({digits[:2]}) {digits[2:6]}-{digits[6:]}"
    return tel  # retorna original se não reconhecer padrão




def _migrar_colunas():
    """Executa todas as migrações suaves de colunas na tabela funcionarios."""
    migracoes = [
        ("data_demissao",           "TEXT",  None),
        ("cpf",                     "TEXT",  None),
        ("contratado_proprietario", "TEXT",  "''"),
        ("telefone",                "TEXT",  None),
        ("tipo_contrato",           "TEXT",  "'CLT'"),
        ("data_fim_experiencia",    "TEXT",  None),
    ]
    with get_connection() as conn:
        cursor = conn.execute("PRAGMA table_info(funcionarios)")
        colunas_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo, default in migracoes:
            if col not in colunas_existentes:
                try:
                    ddl = f"ALTER TABLE funcionarios ADD COLUMN {col} {tipo}"
                    if default is not None:
                        ddl += f" DEFAULT {default}"
                    conn.execute(ddl)
                except Exception as e:
                    logger.warning("_migrar_colunas: falha ao adicionar '%s' — %s", col, e)
        # Converte valores legados de contratado_proprietario (0/1 → ''/SIM)
        try:
            conn.execute(
                "UPDATE funcionarios SET contratado_proprietario = 'SIM' "
                "WHERE contratado_proprietario = '1'"
            )
            conn.execute(
                "UPDATE funcionarios SET contratado_proprietario = '' "
                "WHERE contratado_proprietario = '0'"
            )
        except Exception as _e_norm:
            logger.debug("_migrar_colunas: normalização contratado_proprietario ignorada — %s", _e_norm)


def _invalidar_cache():
    """Invalida todos os caches dependentes da tabela funcionarios."""
    # ✅ FIX: o except anterior executava exatamente o mesmo código do try —
    # se invalidar() falhasse na primeira chamada, falharia na segunda também.
    # Fallback real: st.cache_data.clear() garante limpeza mesmo sem o módulo cache.
    try:
        from utils.cache import invalidar
        invalidar("funcionarios")
    except Exception:
        try:
            import streamlit as _st
            _st.cache_data.clear()
        except Exception:
            pass



# ─────────────────────────────────────────────────────────────────────────────
# EXPORTAÇÕES — extraídas para funcionarios_exportacao.py (fase 2)
# Re-exportadas aqui para compatibilidade retroativa.
# ─────────────────────────────────────────────────────────────────────────────
from utils.funcionarios_exportacao import (  # noqa: F401
    _gerar_excel_ativos,
    _gerar_excel_demitidos,
    _gerar_pdf_ficha_funcionario,
    _gerar_zip_fichas_todos,
)
# Nota: _gerar_modelo_importacao é closure definida dentro de aba_funcionarios()
# e permanece lá — não é exportável como função de módulo.

# ─────────────────────────────────────────────────────────────
# ABA PRINCIPAL
# ─────────────────────────────────────────────────────────────

    # ════════════════════════════════════════════════════════════
    # ABA FUNCIONÁRIOS — 5 seções abaixo
    # ════════════════════════════════════════════════════════════
def aba_funcionarios():
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina("Gestão de Colaboradores KITAGAWA", icone="👥")

    tab_gest, tab_cracha, tab_hist_at, tab_hist_sal = st.tabs([
        "👥 Cadastro e Gestão",
        "🏷️ Crachá",
        "📜 Histórico de Atividades",
        "💰 Histórico Salarial",
    ])

    with tab_gest:
        _aba_gestao_funcionarios()

    with tab_cracha:
        from utils.cracha import aba_cracha
        aba_cracha()

    with tab_hist_at:
        from utils.historico_atividades import aba_historico_atividades
        aba_historico_atividades()

    with tab_hist_sal:
        from utils.historico_salarial import secao_historico_salarial
        secao_historico_salarial()


def _aba_gestao_funcionarios():

    # ── FEATURE 8: Alerta de contratos de experiência vencendo ───────────
    try:
        from utils.dashboard_alertas import alertas_experiencia_vencendo
        _exp_alertas = alertas_experiencia_vencendo(dias=7)
        if _exp_alertas:
            for _al in _exp_alertas:
                dr = _al["dias_restantes"]
                if dr < 0:
                    st.error(
                        f"🚨 **{_al['nome']}** — contrato de experiência venceu há "
                        f"{abs(dr)} dia(s)! Efetivar ou desligar imediatamente."
                    )
                elif dr == 0:
                    st.error(
                        f"🚨 **{_al['nome']}** — contrato de experiência vence **hoje**! "
                        "Decisão necessária."
                    )
                else:
                    st.warning(
                        f"⚠️ **{_al['nome']}** — contrato de experiência vence em "
                        f"**{dr} dia(s)** ({_al['data_fim'].strftime('%d/%m/%Y')}). "
                        "Efetivação ou desligamento necessário."
                    )
    except Exception:
        pass

    # --- MIGRAÇÕES (uma só vez por sessão) ---
    if "col_migracoes_v3_ok" not in st.session_state:
        _migrar_colunas()
        st.session_state["col_migracoes_v3_ok"] = True
def _aba_gestao_funcionarios() -> None:
    """Orquestra as seções de gestão de funcionários (lazy-loaded por seção)."""

    # ── Alertas de contratos de experiência vencendo ──────────────────────
    try:
        from utils.dashboard_alertas import alertas_experiencia_vencendo
        for _al in alertas_experiencia_vencendo(dias=7):
            dr = _al["dias_restantes"]
            if dr < 0:
                st.error(f"🚨 **{_al['nome']}** — contrato venceu há {abs(dr)} dia(s)!")
            elif dr == 0:
                st.error(f"🚨 **{_al['nome']}** — contrato vence **hoje**!")
            else:
                st.warning(f"⚠️ **{_al['nome']}** — contrato vence em {dr} dia(s).")
    except Exception:
        pass

    if "col_migracoes_v3_ok" not in st.session_state:
        _migrar_colunas()
        st.session_state["col_migracoes_v3_ok"] = True

    # ── Seções extraídas para módulos dedicados (lazy import) ─────────────
    from utils.funcionarios_cadastro import secao_cadastro
    from utils.funcionarios_listagem import secao_listagem
    from utils.funcionarios_export_tabs import secao_exportacao

    secao_cadastro()
    secao_listagem()
    secao_exportacao()

