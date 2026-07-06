# -*- coding: utf-8 -*-
import logging
import traceback
import streamlit as st
try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
import pandas as pd
from datetime import datetime, date, time as dt_time, timedelta
import calendar
import os

# Importação lazy de holidays (biblioteca pesada — carrega dados externos)
try:
    import holidays as _holidays_lib
    _HOLIDAYS_DISPONIVEL = True
except ImportError:
    _holidays_lib = None
    _HOLIDAYS_DISPONIVEL = False

# Logger do módulo
logger = logging.getLogger(__name__)


def aba_registro() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
    cabecalho_pagina("Registrar Ponto", icone="✏️")
    tab_reg, tab_qr = st.tabs([
        "✏️ Registrar Ponto",
        "📱 QR Ponto",
    ])

    with tab_reg:
        _aba_registro_manual()

    with tab_qr:
        from utils.qrponto import aba_qr_ponto
        aba_qr_ponto()


def _aba_registro_manual() -> None:
    st.subheader("🕐 Novo Registro de Ponto")

    # ======================================================
    # IMPORTAÇÕES SEGURAS
    # ======================================================
    try:
        from utils.db import get_connection, inserir_registro, DB_NAME
        from utils.calculos import calcular_detalhes_kitagawa, verificar_dia_escala

        modulos_ok = True
    except ImportError as e:
        logger.exception("Erro ao importar módulos em aba_registro")
        _exibir_erro(e, "Registro de Ponto")
        modulos_ok = False

    if modulos_ok:
        # ======================================================
        # 1. CARREGAMENTO DE FUNCIONÁRIOS
        # ======================================================
        try:
            with get_connection() as conn:
                df_lista_nomes = pd.read_sql(
                    "SELECT nome, tipo_escala, data_inicio_escala, data_admissao FROM funcionarios ORDER BY nome ASC",
                    conn,
                )
            funcionarios_carregados = True
        except Exception as e:
            logger.exception("Erro ao carregar lista de funcionários")
            _exibir_erro(e, "Registro de Ponto")
            df_lista_nomes = pd.DataFrame()
            funcionarios_carregados = False

        if funcionarios_carregados and not df_lista_nomes.empty:
            # ======================================================
            # 2. SELEÇÃO DE FUNCIONÁRIO (FORA DO FORM)
            # ======================================================
            lista_colaboradores = df_lista_nomes["nome"].tolist()
            nome_sel = st.selectbox(
                "👤 Selecione o Funcionário",
                lista_colaboradores,
                key="selecao_func_global",
            )

            # Buscar informações do funcionário selecionado
            _df_f_info = df_lista_nomes[df_lista_nomes["nome"] == nome_sel]
            if _df_f_info.empty:
                st.warning("⚠️ Funcionário não encontrado. Tente recarregar a página.")
                st.stop()
            f_info = _df_f_info.iloc[0]

            # ======================================================
            # 3. FORMULÁRIO DE REGISTRO MANUAL
            # ======================================================
            st.divider()
            st.subheader("📝 Registro Individual")

            with st.form("form_registro_ponto", clear_on_submit=True):
                st.info(f"📌 Registrando para: **{nome_sel}**")

                # Data
                hoje = date.today()
                data_sel = st.date_input(
                    "📅 Data do Trabalho", value=hoje, format="DD/MM/YYYY"
                )

                # Horários
                st.write("**⏰ Horários e Intervalos**")
                col1, col2, col3, col4 = st.columns(4)

                with col1:
                    # ✅ FIX: Keys únicas para evitar conflito com time_inputs do gerador de mês
                    ent_sel = st.time_input("Entrada", value=dt_time(8, 0), key="reg_entrada")
                with col2:
                    alm_ida = st.time_input("Almoço (Ida)", value=dt_time(12, 0), key="reg_alm_ida")
                with col3:
                    alm_ret = st.time_input("Almoço (Retorno)", value=dt_time(13, 0), key="reg_alm_ret")
                with col4:
                    sai_sel = st.time_input("Saída", value=dt_time(17, 0), key="reg_saida")

                # Botão de submissão
                submit = st.form_submit_button(
                    "💾 Salvar Registro", use_container_width=True
                )

            # ======================================================
            # 4. PROCESSAMENTO DO REGISTRO
            # ======================================================
            if submit:
                pode_processar = True
                data_str = str(data_sel)

                try:
                    # --- VALIDAÇÃO 1: VERIFICAR FÉRIAS (usa função centralizada) ---
                    try:
                        from utils.db import verificar_se_e_ferias
                        if verificar_se_e_ferias(nome_sel, data_str):
                            st.error(
                                f"🚫 REGISTRO NEGADO: {nome_sel} está em período de FÉRIAS em {data_sel.strftime('%d/%m/%Y')}."
                            )
                            pode_processar = False
                    except Exception as _e_fer:
                        logger.debug("Verificação de férias indisponível: %s", _e_fer)
                        pass  # Tabela ferias não existe ainda — continua normalmente

                    # --- VALIDAÇÃO 2: VERIFICAR SE JÁ EXISTE REGISTRO ---
                    if pode_processar:
                        with get_connection() as conn:
                            cursor = conn.cursor()

                            # ✅ FIX BUG 19: tabela correta é 'ponto_registros', não 'registros_ponto'
                            # 'registros_ponto' nunca existiu no schema → duplicate-check sempre retornava 0
                            cursor.execute(
                                "SELECT name FROM sqlite_master WHERE type='table' AND name='ponto_registros'"
                            )
                            if cursor.fetchone():
                                cursor.execute("PRAGMA table_info(ponto_registros)")
                                colunas_ponto = [col[1] for col in cursor.fetchall()]
                                col_nome_ponto = (
                                    "nome_funcionario"
                                    if "nome_funcionario" in colunas_ponto
                                    else "nome"
                                )

                                registro_existente_ponto = cursor.execute(
                                    f"""
                                    SELECT COUNT(*) FROM ponto_registros
                                    WHERE {col_nome_ponto} = ? AND data = ?
                                """,
                                    (nome_sel, data_str),
                                ).fetchone()[0]
                            else:
                                registro_existente_ponto = 0

                            # Verifica em registros
                            cursor.execute(
                                "SELECT name FROM sqlite_master WHERE type='table' AND name='registros'"
                            )
                            if cursor.fetchone():
                                cursor.execute("PRAGMA table_info(registros)")
                                colunas_registros = [
                                    col[1] for col in cursor.fetchall()
                                ]
                                col_nome_registros = (
                                    "nome_funcionario"
                                    if "nome_funcionario" in colunas_registros
                                    else "nome"
                                )

                                registro_existente = cursor.execute(
                                    f"""
                                    SELECT COUNT(*) FROM registros 
                                    WHERE {col_nome_registros} = ? AND data = ?
                                """,
                                    (nome_sel, data_str),
                                ).fetchone()[0]
                            else:
                                registro_existente = 0

                            if registro_existente > 0 or registro_existente_ponto > 0:
                                st.warning(
                                    f"⚠️ Já existe um registro para {nome_sel} na data {data_sel.strftime('%d/%m/%Y')}. O registro será atualizado."
                                )

                    # --- PROCESSAMENTO SE VALIDAÇÕES PASSARAM ---
                    if pode_processar:
                        with st.spinner("⏳ Calculando horas e salvando registro..."):
                            # Verificar feriado
                            e_feriado = False
                            try:
                                feriados_br = _holidays_lib.CountryHoliday("BR") if _HOLIDAYS_DISPONIVEL else None
                                e_feriado = bool(feriados_br and data_sel in feriados_br)
                            except Exception as _e_hol:
                                logger.warning("Falha ao verificar feriado: %s", _e_hol)
                                e_feriado = False

                            # Calcular intervalo (tratando possível virada de meia-noite)
                            dt_ida = datetime.combine(data_sel, alm_ida)
                            dt_ret = datetime.combine(data_sel, alm_ret)
                            if dt_ret < dt_ida:
                                dt_ret += timedelta(days=1)
                            duracao_intervalo = max(0.0, (dt_ret - dt_ida).total_seconds() / 3600)

                            # Obter data de início da escala
                            data_inicio_escala = f_info.get("data_inicio_escala")
                            if pd.isna(data_inicio_escala) or not data_inicio_escala:
                                data_inicio_escala = f_info.get("data_admissao")

                            # Calcular horas (Kitagawa)
                            res = calcular_detalhes_kitagawa(
                                data=data_sel,
                                h_ent=ent_sel,
                                h_sai=sai_sel,
                                h_alm_sai=alm_ida,
                                h_alm_ret=alm_ret,
                                tipo_escala=f_info["tipo_escala"],
                                data_inicio_escala=data_inicio_escala,
                            )

                            # Ajuste para feriado
                            if e_feriado:
                                h_total = (
                                    res["h_normal"] + res["h_extra_50"] + res["h_extra_100"]
                                )
                                res["h_normal"] = 0
                                res["h_extra_50"] = 0
                                res["h_extra_100"] = h_total

                            # Preparar dados
                            dados_registro = {
                                "nome": nome_sel,
                                "data": data_str,
                                "entrada": ent_sel.strftime("%H:%M"),
                                "saida": sai_sel.strftime("%H:%M"),
                                "almoco_ida": alm_ida.strftime("%H:%M"),
                                "almoco_retorno": alm_ret.strftime("%H:%M"),
                                "intervalo": round(duracao_intervalo, 2),
                                "normal": res["h_normal"],
                                "extra_50": res["h_extra_50"],
                                "extra_100": res["h_extra_100"],
                                "adicional_noturno": res.get("adicional_noturno", 0),
                                "total_horas": res["total_liquido"],
                            }

                            # Salvar no banco
                            with get_connection() as conn:
                                sucesso = inserir_registro(conn, dados_registro)

                        # st.rerun() FORA do spinner (evita StopException dentro do context manager)
                        if sucesso:
                            # ✅ FIX: invalidar cache de registros após salvar ponto.
                            # Sem isso, relatórios e dashboard continuavam exibindo dados
                            # antigos por até 5 minutos (TTL do @st.cache_data).
                            try:
                                from utils.cache import invalidar as _inv_reg
                                _inv_reg("registros")
                            except Exception:
                                pass
                            st.success(
                                f"✅ Registro de **{nome_sel}** salvo com sucesso para **{data_sel.strftime('%d/%m/%Y')}**!"
                            )
                            if e_feriado:
                                st.info(
                                    "🎉 Data identificada como feriado. Todas as horas foram registradas como Extra 100%."
                                )
                            st.balloons()
                            st.rerun()
                        else:
                            st.error(
                                "❌ Erro ao salvar registro no banco de dados."
                            )

                except Exception as e:
                    logger.exception("Erro ao processar registro")
                    _exibir_erro(e, "Registro de Ponto")
                    with st.expander("🔍 Detalhes do Erro"):
                        st.code(traceback.format_exc())

            # ======================================================
            # 5. GERADOR AUTOMÁTICO DE MÊS COMPLETO
            # ======================================================
            st.divider()
            with st.expander(
                "📅 Gerar Registros do Mês Automaticamente (conforme Escala)",
                expanded=False,
            ):
                st.warning(
                    "⚠️ Isso irá gerar e salvar registros de ponto para todos os dias de trabalho do mês selecionado, respeitando a escala configurada do funcionário."
                )

                col_m1, col_m2 = st.columns(2)

                with col_m1:
                    mes_alvo = st.selectbox(
                        "Mês",
                        range(1, 13),
                        index=datetime.now().month - 1,
                        format_func=lambda x: [
                            "Janeiro",
                            "Fevereiro",
                            "Março",
                            "Abril",
                            "Maio",
                            "Junho",
                            "Julho",
                            "Agosto",
                            "Setembro",
                            "Outubro",
                            "Novembro",
                            "Dezembro",
                        ][x - 1],
                        key="mes_gerador",
                    )

                with col_m2:
                    ano_alvo = st.number_input(
                        "Ano", value=datetime.now().year, min_value=2020,
                        max_value=datetime.now().year + 5, key="ano_gerador"
                    )

                # Horários padrão
                st.write("**⏰ Horários Padrão para o Mês**")
                col_h1, col_h2, col_h3, col_h4 = st.columns(4)

                with col_h1:
                    ent_padrao = st.time_input(
                        "Entrada Padrão", value=dt_time(8, 0), key="ent_mes"
                    )
                with col_h2:
                    alm_ida_padrao = st.time_input(
                        "Almoço (Ida)", value=dt_time(12, 0), key="alm_ida_mes"
                    )
                with col_h3:
                    alm_ret_padrao = st.time_input(
                        "Almoço (Retorno)", value=dt_time(13, 0), key="alm_ret_mes"
                    )
                with col_h4:
                    sai_padrao = st.time_input(
                        "Saída Padrão", value=dt_time(17, 0), key="sai_mes"
                    )

                if st.button(
                    "🚀 Gerar e Salvar Registros do Mês", use_container_width=True
                ):
                    try:
                        # ✅ FIX BUG 1b: spinner manual substituído por with st.spinner()
                        # O spinner cobre apenas a fase de carregamento inicial (feriados + calendar)
                        # antes da progress bar assumir o controle visual.
                        with st.spinner("⏳ Preparando geração do mês..."):
                            # Carregar feriados via cache centralizado (utils.calculos.obter_feriados)
                            # Evita recriar CountryHoliday a cada clique — @lru_cache(maxsize=12) já cobre isso.
                            try:
                                from utils.calculos import obter_feriados as _obter_feriados
                                feriados_br = _obter_feriados()
                            except Exception as _e_hol2:
                                logger.warning("Falha ao carregar feriados para gerador de mês: %s", _e_hol2)
                                feriados_br = None

                            num_dias = calendar.monthrange(ano_alvo, mes_alvo)[1]

                        registros_gerados = 0
                        registros_pulados = 0

                        progress_bar = st.progress(0)
                        status_text = st.empty()

                        # Obter data de início da escala
                        data_inicio_escala = f_info.get("data_inicio_escala")
                        if pd.isna(data_inicio_escala) or not data_inicio_escala:
                            data_inicio_escala = f_info.get("data_admissao")

                        # ✅ Pré-carrega períodos de férias do funcionário para o mês
                        _ferias_mes = []
                        try:
                            from utils.db import get_connection as _gc
                            with _gc() as _conn_fer:
                                _rows_fer = _conn_fer.execute(
                                    "SELECT data_inicio, data_fim FROM ferias WHERE nome_funcionario=?",
                                    (nome_sel,)
                                ).fetchall()
                                _ferias_mes = [
                                    (str(r[0])[:10], str(r[1])[:10]) for r in _rows_fer
                                ]
                        except Exception as _e_fer2:
                            logger.warning("Falha ao pré-carregar férias do mês: %s", _e_fer2)

                        def _esta_em_ferias(data_str: str) -> bool:
                            for d_ini, d_fim in _ferias_mes:
                                if d_ini <= data_str <= d_fim:
                                    return True
                            return False

                        # Abre UMA conexão para todo o mês (antes: abria/fechava 31x)
                        with get_connection() as conn_mes:
                            for dia in range(1, num_dias + 1):
                                data_atual = date(ano_alvo, mes_alvo, dia)

                                status_text.text(
                                    f"Processando {dia:02d}/{mes_alvo:02d}/{ano_alvo}..."
                                )

                                # Verificar escala
                                status_dia = verificar_dia_escala(
                                    data_atual, data_inicio_escala, f_info["tipo_escala"]
                                )

                                e_feriado = feriados_br and data_atual in feriados_br

                                # ✅ Pula dias de férias
                                if _esta_em_ferias(str(data_atual)):
                                    registros_pulados += 1
                                    progress_bar.progress(dia / num_dias)
                                    continue

                                # H1 = dia útil, H2 = sábado (extra 50%)
                                # H3 = domingo/folga cíclica → só gera registro se for feriado trabalhado
                                # Nota: verificar_dia_escala retorna 'H1','H2','H3'; nunca 'Trabalho'
                                eh_dia_trabalho = status_dia in ("H1", "H2") or (
                                    status_dia == "H3" and bool(e_feriado)
                                )

                                if eh_dia_trabalho:
                                    # Calcular intervalo (tratando possível virada de meia-noite)
                                    dt_ida = datetime.combine(data_atual, alm_ida_padrao)
                                    dt_ret = datetime.combine(data_atual, alm_ret_padrao)
                                    if dt_ret < dt_ida:
                                        dt_ret += timedelta(days=1)
                                    duracao_intervalo = max(0.0, (
                                        dt_ret - dt_ida
                                    ).total_seconds() / 3600)

                                    # Calcular horas
                                    res = calcular_detalhes_kitagawa(
                                        data=data_atual,
                                        h_ent=ent_padrao,
                                        h_sai=sai_padrao,
                                        h_alm_sai=alm_ida_padrao,
                                        h_alm_ret=alm_ret_padrao,
                                        tipo_escala=f_info["tipo_escala"],
                                        data_inicio_escala=data_inicio_escala,
                                    )

                                    # Ajuste para feriado
                                    if e_feriado:
                                        h_total = (
                                            res["h_normal"]
                                            + res["h_extra_50"]
                                            + res["h_extra_100"]
                                        )
                                        res["h_normal"] = 0
                                        res["h_extra_50"] = 0
                                        res["h_extra_100"] = h_total

                                    dados = {
                                        "nome": nome_sel,
                                        "data": str(data_atual),
                                        "entrada": ent_padrao.strftime("%H:%M"),
                                        "saida": sai_padrao.strftime("%H:%M"),
                                        "almoco_ida": alm_ida_padrao.strftime("%H:%M"),
                                        "almoco_retorno": alm_ret_padrao.strftime("%H:%M"),
                                        "intervalo": round(duracao_intervalo, 2),
                                        "normal": res["h_normal"],
                                        "extra_50": res["h_extra_50"],
                                        "extra_100": res["h_extra_100"],
                                        "adicional_noturno": res.get(
                                            "adicional_noturno", 0
                                        ),
                                        "total_horas": res["total_liquido"],
                                    }

                                    if inserir_registro(conn_mes, dados):
                                        registros_gerados += 1
                                    else:
                                        registros_pulados += 1
                                else:
                                    registros_pulados += 1

                                progress_bar.progress(dia / num_dias)

                        status_text.empty()
                        progress_bar.empty()

                        # ✅ FIX: invalidar cache de registros após geração em lote
                        try:
                            from utils.cache import invalidar as _inv_lote
                            _inv_lote("registros")
                        except Exception:
                            pass

                        st.success(
                            f"✅ Concluído! Gerados {registros_gerados} registros para **{nome_sel}**."
                        )
                        if registros_pulados > 0:
                            st.info(
                                f"ℹ️ {registros_pulados} dias foram pulados (folgas, férias ou feriados)."
                            )
                        st.balloons()
                        st.rerun()

                    except Exception as e:
                        logger.exception("Erro ao gerar mês de registros")
                        _exibir_erro(e, "Registro de Ponto")
                        # Expander interno removido: este bloco já roda dentro do
                        # expander "Gerar Registros do Mês" (Streamlit proíbe aninhar).
                        st.markdown("**🔍 Detalhes do Erro**")
                        st.code(traceback.format_exc())

            # ── Importação em massa e OCR (extraído para registro_importacao.py) ──────
            st.divider()
            st.subheader("📸 Importação por Foto ou Planilha - OCR Inteligente")
            try:
                try:
                    from abas.registro_importacao import _secao_ocr_foto, _secao_importacao_massa
                except ImportError:
                    from registro_importacao import _secao_ocr_foto, _secao_importacao_massa
                _secao_ocr_foto()
                st.divider()
                _secao_importacao_massa()
            except Exception as _e_imp:
                logger.exception("Erro ao carregar seção de importação em massa")
                _exibir_erro(_e_imp, "Registro de Ponto")
