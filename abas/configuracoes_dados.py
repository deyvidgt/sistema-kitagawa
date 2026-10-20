# -*- coding: utf-8 -*-
"""
abas/configuracoes_dados.py
============================
Seções de dados e manutenção extraídas de configuracoes.py:
  • _secao_tabelas_legais()   — atualização de INSS / salário mínimo
  • _atualizar_salario_config() — sincroniza config.py após atualização
  • _secao_recalcular_lote()  — recálculo em lote de horas mensais
  • _secao_log_erros()        — visualização de warnings/erros do log
"""

import contextlib
import logging
import os

import streamlit as st

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# TABELAS LEGAIS
# ─────────────────────────────────────────────────────────────────────────────

def _atualizar_salario_config(salario: float) -> None:
    """Atualiza SALARIO_MINIMO_BR em config.py para manter sincronia.
    Falha silenciosamente se não conseguir (as tabelas já foram salvas).
    """
    import re, tempfile, os
    try:
        from config import Config
        config_path = Config.paths.ROOT_DIR / "config.py"
        conteudo = config_path.read_text(encoding="utf-8")
        novo = re.sub(
            r"(SALARIO_MINIMO_BR\s*=\s*)[\d.]+",
            f"\\g<1>{salario:.2f}",
            conteudo,
        )
        if novo != conteudo:
            # ✅ FIX: escrita atômica via tempfile — evita corrupção do config.py
            # caso o processo seja interrompido durante a gravação.
            tmp_fd, tmp_path = tempfile.mkstemp(
                dir=config_path.parent, suffix=".tmp"
            )
            try:
                with os.fdopen(tmp_fd, "w", encoding="utf-8") as fh:
                    fh.write(novo)
                os.replace(tmp_path, config_path)  # atômico no mesmo filesystem
            except Exception:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)
                raise
            logger.info("SALARIO_MINIMO_BR atualizado para %.2f", salario)
    except Exception as e:
        logger.warning("_atualizar_salario_config: %s", e)


def _secao_tabelas_legais() -> None:
    """Seção de atualização de tabelas legais (INSS / salário mínimo)."""
    from datetime import datetime as _dt
    from utils.tabelas_auto import (
        verificar_desatualizacao, carregar_tabelas, salvar_tabelas,
        buscar_inpc_anual, buscar_salario_minimo_vigente, estimar_tabelas,
    )
    from utils.formatadores import formatar_moeda

    desatualizado, ano_tabela, ano_atual = verificar_desatualizacao()

    with st.container(border=True):
        col_tit, col_badge = st.columns([3, 1])
        with col_tit:
            st.markdown("### 📋 Tabelas Legais — INSS e Salário Mínimo")
        with col_badge:
            if desatualizado:
                st.error(f"⚠️ Tabelas de {ano_tabela}", icon=None)
            else:
                st.success(f"✅ {ano_tabela}", icon=None)

        tabelas = carregar_tabelas()
        inss    = tabelas.get("inss", {})
        outros  = tabelas.get("outros", {})

        if st.button("📑 Editar faixas do INSS, IRRF e salário mínimo em Tabelas Legais →",
                     key="cfg_ir_tabelas_legais"):
            st.session_state["_navegar_para_aba"] = "Tabelas Legais"
            st.rerun()

        with st.expander("📊 Ver tabelas vigentes", expanded=False):
            c1, c2 = st.columns(2)
            with c1:
                st.caption(f"**INSS {inss.get('ano_referencia', '?')}**")
                for fx in inss.get("faixas", []):
                    st.caption(f"• {fx.get('descricao', '')}")
                st.caption(f"Teto: {formatar_moeda(inss.get('teto_contribuicao', 0))}")
            with c2:
                st.caption("**Outros**")
                st.caption(f"• Salário mínimo: {formatar_moeda(outros.get('salario_minimo', 0))}")
                st.caption(f"• FGTS: {outros.get('fgts_aliquota', 0) * 100:.0f}%")

        if not desatualizado:
            st.caption(f"Tabelas atualizadas para {ano_atual}. "
                       "Em janeiro do próximo ano aparecerá um alerta aqui.")
            return

        st.warning(
            f"As tabelas estão com valores de **{ano_tabela}**. "
            f"Atualize para **{ano_atual}** com os valores da "
            f"Portaria Interministerial MPS/MF de janeiro/{ano_atual}.",
        )

        tab_auto, tab_manual = st.tabs(["🌐 Buscar automaticamente", "✏️ Editar manualmente"])

        with tab_auto:
            st.caption("Estima os valores do INSS aplicando o INPC acumulado (fonte: API IBGE). "
                       "Confirme com a Portaria MPS/MF oficial antes de salvar.")

            if st.button(f"🔍 Buscar INPC de {ano_tabela} via IBGE",
                         key="btn_buscar_inpc", type="primary", width="stretch"):
                with st.spinner("Consultando API do IBGE..."):
                    inpc    = buscar_inpc_anual(ano_tabela)
                    sal_min = buscar_salario_minimo_vigente()

                if inpc is not None:
                    st.session_state["_tabelas_inpc"] = inpc
                    st.session_state["_tabelas_sal"]  = sal_min
                    st.session_state["_tabelas_estimadas"] = estimar_tabelas(
                        tabelas, inpc, ano_atual, sal_min
                    )
                    st.success(
                        f"✅ INPC {ano_tabela}: **{inpc:.2f}%**"
                        + (f" | Salário mínimo estimado: {formatar_moeda(sal_min)}" if sal_min else "")
                    )
                    st.rerun()
                else:
                    st.error("❌ Não foi possível conectar à API do IBGE. "
                             "Use a aba **✏️ Editar manualmente**.")

            est = st.session_state.get("_tabelas_estimadas")
            if est and est.get("inss", {}).get("ano_referencia") == ano_atual:
                inpc_usado = st.session_state.get("_tabelas_inpc", 0)
                st.divider()
                st.markdown(f"**Estimativa gerada — INPC {inpc_usado:.2f}%**")
                st.caption("⚠️ Valores *estimados*. Confirme com a Portaria MPS/MF antes de salvar.")

                faixas_est  = est["inss"]["faixas"]
                faixas_edit = []
                col_f1, col_f2 = st.columns(2)
                for i, fx in enumerate(faixas_est):
                    with (col_f1 if i % 2 == 0 else col_f2):
                        novo_teto = st.number_input(
                            f"Faixa {i + 1} — teto (R$)", value=fx["teto"],
                            min_value=0.0, step=0.01, format="%.2f", key=f"est_teto_{i}",
                        )
                        faixas_edit.append({
                            "teto": novo_teto, "aliquota": fx["aliquota"],
                            "descricao": (f"Até R${novo_teto:,.2f} → {fx['aliquota'] * 100:.1f}%"
                                          .replace(",", "X").replace(".", ",").replace("X", ".")),
                        })

                sal_edit = st.number_input(
                    "Salário mínimo (R$)",
                    value=float(est.get("outros", {}).get("salario_minimo", 1621.0)),
                    min_value=0.0, step=0.01, format="%.2f", key="est_sal_min",
                )

                if st.button(f"💾 Salvar tabelas {ano_atual}", type="primary",
                             width="stretch", key="btn_salvar_est"):
                    est["inss"]["faixas"] = faixas_edit
                    est["inss"]["teto_contribuicao"] = faixas_edit[-1]["teto"]
                    if "outros" in est:
                        est["outros"]["salario_minimo"] = sal_edit
                    _atualizar_salario_config(sal_edit)
                    if salvar_tabelas(est):
                        for k in ("_tabelas_inpc", "_tabelas_sal", "_tabelas_estimadas"):
                            st.session_state.pop(k, None)
                        st.success(f"✅ Tabelas {ano_atual} salvas!")
                        st.rerun()
                    else:
                        st.error("❌ Erro ao salvar. Verifique permissões de escrita.")

        with tab_manual:
            st.caption(f"Informe manualmente os valores da Portaria MPS/MF de janeiro/{ano_atual}.")
            from copy import deepcopy

            faixas_atuais = inss.get("faixas", [])
            faixas_novas  = []
            nomes_faixas  = ["1ª faixa (7,5%)", "2ª faixa (9%)", "3ª faixa (12%)", "4ª faixa (14%)"]

            for i, (fx, nome) in enumerate(zip(faixas_atuais, nomes_faixas)):
                novo_teto = st.number_input(
                    f"Teto {nome} — R$", value=float(fx.get("teto", 0)),
                    min_value=0.0, step=0.01, format="%.2f", key=f"man_teto_{i}",
                )
                faixas_novas.append({
                    "teto": novo_teto, "aliquota": fx["aliquota"],
                    "descricao": (f"Até R${novo_teto:,.2f} → {fx['aliquota'] * 100:.1f}%"
                                  .replace(",", "X").replace(".", ",").replace("X", ".")),
                })

            sal_manual = st.number_input(
                "Salário mínimo (R$)", value=float(outros.get("salario_minimo", 1621.0)),
                min_value=0.0, step=0.01, format="%.2f", key="man_sal_min",
            )

            if st.button(f"💾 Salvar tabelas {ano_atual} (manual)", width="stretch",
                         type="primary", key="btn_salvar_manual"):
                novo = deepcopy(tabelas)
                chave_hist = f"historico_inss_{ano_tabela}"
                if "inss" in novo and chave_hist not in novo:
                    novo[chave_hist] = deepcopy(novo["inss"])
                novo["inss"]["ano_referencia"]    = ano_atual
                novo["inss"]["faixas"]            = faixas_novas
                novo["inss"]["teto_contribuicao"] = faixas_novas[-1]["teto"]
                if "outros" in novo:
                    novo["outros"]["salario_minimo"] = sal_manual
                novo["_meta"]["atualizado_em"] = _dt.now().strftime("%Y-%m-%d")
                novo["_meta"]["fonte_inss"]    = f"Editado manualmente em {_dt.now().strftime('%d/%m/%Y')}"
                _atualizar_salario_config(sal_manual)
                if salvar_tabelas(novo):
                    st.success(f"✅ Tabelas {ano_atual} salvas!")
                    st.rerun()
                else:
                    st.error("❌ Erro ao salvar. Verifique permissões de escrita.")


# ─────────────────────────────────────────────────────────────────────────────
# RECÁLCULO EM LOTE
# ─────────────────────────────────────────────────────────────────────────────

def _secao_recalcular_lote() -> None:
    """Painel para recalcular horas de um mês inteiro em lote."""
    import calendar
    from utils.calculos import recalcular_mes_lote

    with st.container(border=True):
        st.markdown("### 🔄 Recalcular Horas — Lote Mensal")
        st.caption(
            "Recalcula horas normais, extras e adicional noturno de todos os registros "
            "do mês selecionado. Use após corrigir horários ou mudar jornada de um funcionário."
        )

        from datetime import date
        col_m, col_a, col_func = st.columns([2, 1, 2])
        with col_m:
            try:
                from config import Config as _Cfg
                meses_pt = _Cfg.ui.MESES_PT
            except Exception:
                meses_pt = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho",
                            "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]
            mes_rc = st.selectbox(
                "Mês", list(range(1, 13)),
                index=date.today().month - 1,
                format_func=lambda m: meses_pt[m - 1],
                key="cfg_rc_mes",
            )
        with col_a:
            ano_rc = st.number_input("Ano", min_value=2020, max_value=2100,
                                     value=date.today().year, key="cfg_rc_ano")
        with col_func:
            from utils.cache import get_funcionarios_cached
            df_f = get_funcionarios_cached("ativo")
            nomes_rc = ["Todos os funcionários"] + (df_f["nome"].tolist() if not df_f.empty else [])
            func_rc = st.selectbox("Funcionário", nomes_rc, key="cfg_rc_func")

        col_btn, col_info = st.columns([1, 2])
        with col_btn:
            if st.button("🔄 Recalcular Agora", type="primary",
                         width="stretch", key="cfg_rc_btn"):
                nome_filtro = None if func_rc == "Todos os funcionários" else func_rc
                with st.spinner(f"Recalculando {func_rc} — {meses_pt[mes_rc - 1]}/{ano_rc}..."):
                    try:
                        resultado = recalcular_mes_lote(
                            mes=int(mes_rc), ano=int(ano_rc),
                            nome_funcionario=nome_filtro,
                        )
                        n = resultado.get("atualizados", 0)
                        erros_rc = resultado.get("erros", [])
                        if n > 0:
                            # ✅ FIX: invalida cache de registros após recálculo em lote.
                            # Sem isso, relatórios e dashboard continuavam exibindo os valores
                            # antigos até o TTL (5 min) expirar, mesmo após o recálculo.
                            try:
                                from utils.cache import invalidar as _inv_rc
                                _inv_rc("registros")
                            except Exception:
                                pass
                            st.success(f"✅ {n} registro(s) recalculados com sucesso!")
                        else:
                            st.info("Nenhum registro encontrado para o período selecionado.")
                        if erros_rc:
                            with st.expander(f"⚠️ {len(erros_rc)} erro(s) encontrado(s)"):
                                for err in erros_rc:
                                    st.caption(f"• {err}")
                    except Exception as e:
                        st.error(f"❌ Erro no recálculo: {e}")
        with col_info:
            _, dias_mes = calendar.monthrange(int(ano_rc), int(mes_rc))
            st.info(f"📅 {meses_pt[mes_rc - 1]}/{ano_rc} tem **{dias_mes} dias**.")


# ─────────────────────────────────────────────────────────────────────────────
# LOG DE ERROS
# ─────────────────────────────────────────────────────────────────────────────

def _secao_log_erros() -> None:
    """Exibe as últimas linhas do kitagawa.log filtradas por nível."""
    from config import Config

    with st.container(border=True):
        st.markdown("### 📋 Log do Sistema")
        st.caption("Últimas entradas de nível WARNING e ERROR registradas pelo sistema.")

        col_n, col_lvl, col_btn = st.columns([1, 1, 1])
        with col_n:
            n_linhas = st.number_input("Linhas a exibir", min_value=10, max_value=500,
                                       value=50, step=10, key="cfg_log_n")
        with col_lvl:
            filtro_nivel = st.selectbox("Nível mínimo",
                                        ["WARNING + ERROR", "Apenas ERROR", "Todos (INFO+)"],
                                        key="cfg_log_nivel")
        with col_btn:
            st.write("")
            st.write("")
            st.button("🔄 Atualizar", key="cfg_log_refresh", width="stretch")

        log_path = Config.paths.LOG_FILE
        if not log_path.exists():
            log_path = Config.paths.ROOT_DIR / "kitagawa.log"
        if not log_path.exists():
            st.info("ℹ️ Arquivo de log não encontrado ainda.")
            return

        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                todas = f.readlines()

            if filtro_nivel == "Apenas ERROR":
                filtradas = [l for l in todas if " ERROR " in l or " CRITICAL " in l]
            elif filtro_nivel == "Todos (INFO+)":
                filtradas = todas
            else:
                filtradas = [l for l in todas
                             if " WARNING " in l or " ERROR " in l or " CRITICAL " in l]

            ultimas = filtradas[-int(n_linhas):]
            if not ultimas:
                st.success("✅ Nenhuma entrada para o filtro selecionado.")
            else:
                n_err  = sum(1 for l in ultimas if " ERROR " in l or " CRITICAL " in l)
                n_warn = sum(1 for l in ultimas if " WARNING " in l)
                c1, c2, c3 = st.columns(3)
                c1.metric("Erros", n_err)
                c2.metric("Avisos", n_warn)
                c3.metric("Total exibido", len(ultimas))
                st.code("".join(ultimas), language="text")
                with open(log_path, "rb") as f:
                    st.download_button("⬇️ Baixar log completo", data=f.read(),
                                       file_name=log_path.name, mime="text/plain",
                                       key="cfg_log_download")
        except Exception as e:
            st.error(f"❌ Erro ao ler o log: {e}")
