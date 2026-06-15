# -*- coding: utf-8 -*-
"""
abas/relatorios.py
==================
Relatórios de Ponto — Sistema Kitagawa.

Espelho de ponto, resumo financeiro e exportação por colaborador.

Módulo dividido em 2026.4 para reduzir tamanho e melhorar startup:
  • relatorios_dados.py  — consultas cacheadas (3 funções _carregar_*)
  • relatorios.py        — aba_relatorios() apenas
  • relatorios_extra.py  — pagina_dashboard_pessoal() + secao_produtividade_equipe()
"""
import logging
import streamlit as st
try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
try:
    from utils.download_utils import plotly_chart as _plotly_chart
except ImportError:
    from download_utils import plotly_chart as _plotly_chart

import pandas as pd
from datetime import datetime, date, time as dt_time
from typing import Optional
import calendar
import os

logger = logging.getLogger(__name__)

try:
    from utils.db import get_connection  # noqa: E402
except ImportError:
    from db import get_connection
try:
    from utils.cache import get_funcionarios_cached, invalidar
except ImportError:
    from cache import get_funcionarios_cached, invalidar

# Funções de cache extraídas para relatorios_dados.py
try:
    from abas.relatorios_dados import (
        _carregar_registros_funcionario,
        _carregar_ferias_funcionario,
        _carregar_escala_funcionario,
    )
except ImportError:
    from relatorios_dados import (
        _carregar_registros_funcionario,
        _carregar_ferias_funcionario,
        _carregar_escala_funcionario,
    )


def aba_relatorios():
    # 1. CABEÇALHO
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina("Relatórios de Ponto", subtitulo="Espelho de ponto, resumo financeiro e exportação por colaborador.", icone="📋")

    # 2. IMPORTAÇÕES E FUNÇÕES AUXILIARES
    try:
        from utils.db import get_funcionarios, get_connection
        from utils.calculos import (
            calcular_pagamento,
            calcular_detalhes_kitagawa,
        )
        from utils.formatadores import formatar_moeda as formatar_monetario
    except ImportError as e:
        _exibir_erro(e, "Relatórios")
        st.stop()

    def aplicar_ferias_no_ponto(
        df_ponto: pd.DataFrame, df_ferias: pd.DataFrame
    ) -> pd.DataFrame:
        if df_ferias.empty or df_ponto.empty:
            return df_ponto
        # ✅ FIX PERFORMANCE: vetorizado com reduce + OR de máscaras
        # Antes: for _, fer in df_ferias.iterrows() → loop Python
        # Agora: máscara booleana única combinada
        df_temp = df_ponto.copy()
        datas = pd.to_datetime(df_temp["data"], errors="coerce").dt.date

        mask_total = pd.Series(False, index=df_temp.index)
        for _, fer in df_ferias.iterrows():
            try:
                d_ini = pd.to_datetime(fer["data_inicio"]).date()
                d_fim = pd.to_datetime(fer["data_fim"]).date()
                mask_total |= (datas >= d_ini) & (datas <= d_fim)
            except Exception:
                continue

        for col in ["entrada", "saida", "almoco_ida", "almoco_retorno"]:
            if col in df_temp.columns:
                df_temp.loc[mask_total, col] = "FÉRIAS"
        for col in ["normal", "extra_50", "extra_100", "total_horas"]:
            if col in df_temp.columns:
                df_temp.loc[mask_total, col] = 0
        return df_temp

    def obter_status_salvo_escala(nome: str, data_alvo: date) -> str:
        """Busca status na escala. Se não achar nada, assume FOLGA."""
        try:
            with get_connection() as conn:
                query = "SELECT status FROM escala WHERE nome = ? AND data = ?"
                res = conn.execute(query, (nome, str(data_alvo))).fetchone()
                # Se o banco retornar None ou vazio, vira FOLGA
                return res[0] if (res and res[0]) else "FOLGA"
        except Exception:
            return "FOLGA"

    def calcular_metricas_presenca(df: pd.DataFrame) -> dict:
        if df.empty:
            return {"total": 0, "trabalhados": 0, "folgas": 0, "ferias": 0}
        total = len(df)
        folgas = df[
            df["entrada"].astype(str).str.contains("FOLGA", case=False, na=False)
        ].shape[0]
        ferias = df[
            df["entrada"].astype(str).str.contains("FÉRIAS", case=False, na=False)
        ].shape[0]
        trabalhados = total - folgas - ferias
        return {
            "total": total,
            "trabalhados": trabalhados,
            "folgas": folgas,
            "ferias": ferias,
        }

    def converter_str_para_time(valor) -> Optional[dt_time]:
        try:
            if pd.isna(valor) or str(valor).strip() in ["FOLGA", "FÉRIAS", ""]:
                return None
            return datetime.strptime(str(valor), "%H:%M").time()
        except Exception:
            return None

    # 3. SELEÇÃO DE PARÂMETROS
    df_funcionarios = get_funcionarios()

    if df_funcionarios.empty:
        st.warning("⚠️ Nenhum funcionário cadastrado.")
    else:
        col_func, col_data = st.columns(2)
        with col_func:
            funcionario_selecionado = st.selectbox(
                "👤 Selecionar Colaborador",
                df_funcionarios["nome"].tolist(),
                key="rel_func_sel",
            )
            nome_sel = funcionario_selecionado

        with col_data:
            # ✅ FIX BUG 18: usar Config.ui.MESES_PT — fonte única (evita DRY violation)
            from config import Config as _Cfg
            meses_pt = _Cfg.ui.MESES_PT

            col_m, col_a = st.columns(2)

            hoje = date.today()

            with col_m:
                mes_escolhido = st.selectbox(
                    "📅 Mês", meses_pt, index=hoje.month - 1, key="rel_mes_select"
                )
            with col_a:
                ano_ref = st.number_input(
                    "Ano",
                    min_value=2020,
                    max_value=2100,
                    value=hoje.year,
                    key="rel_ano_select",
                )

        # --- Variáveis de Apoio ---
        mes_ref_num = meses_pt.index(mes_escolhido) + 1
        mes_ref_label = f"{mes_escolhido}/{ano_ref}"

        # Criando o objeto de data para o restante do sistema
        data_referencia = date(ano_ref, mes_ref_num, 1)
        _data_escolhida = data_referencia
        filtro_mes = f"{ano_ref}-{mes_ref_num:02d}"

        # 4. BUSCA E FILTRAGEM DE DADOS — usando funções cacheadas (TTL 5 min)
        try:
            # Escala — cacheada
            try:
                _df_escala = _carregar_escala_funcionario(nome_sel, filtro_mes)
            except Exception as e:
                st.warning(f"⚠️ Tabela 'escala' não encontrada: {e}")
                _df_escala = pd.DataFrame(columns=["data", "status"])

            # Registros de ponto — cacheados
            colunas_padrao = [
                "id", "nome", "data", "entrada", "saida",
                "almoco_ida", "almoco_retorno", "normal",
                "extra_50", "extra_100", "total_horas",
            ]

            df_ponto_bruto = _carregar_registros_funcionario(nome_sel)
            if df_ponto_bruto.empty:
                df_ponto_bruto = pd.DataFrame(columns=colunas_padrao)

            # Filtra pelo mês
            df_ponto = pd.DataFrame(columns=colunas_padrao)
            if not df_ponto_bruto.empty:
                df_ponto_bruto["data_dt"] = pd.to_datetime(
                    df_ponto_bruto["data"], errors="coerce"
                )
                mask = (df_ponto_bruto["data_dt"].dt.month == mes_ref_num) & (
                    df_ponto_bruto["data_dt"].dt.year == ano_ref
                )
                df_ponto = df_ponto_bruto[mask].copy()

            # Cria a lista de TODOS os dias que o mês possui (1 a 28/30/31)
            _, ultimo_dia_mes = calendar.monthrange(ano_ref, mes_ref_num)
            datas_do_mes = [
                date(ano_ref, mes_ref_num, d) for d in range(1, ultimo_dia_mes + 1)
            ]

            # Garante que a coluna 'data' do banco seja string para comparação
            if not df_ponto.empty:
                df_ponto["data"] = df_ponto["data"].astype(str)

            # Férias cacheadas para o loop de dias
            df_ferias_cache = _carregar_ferias_funcionario(nome_sel)

            novos_registros = []
            for dt in datas_do_mes:
                data_str = str(dt)

                # Verifica se há batida de ponto
                tem_batida = (
                    any(df_ponto["data"].astype(str) == data_str)
                    if not df_ponto.empty
                    else False
                )

                if not tem_batida:
                    status_final = "FOLGA"  # Padrão

                    try:
                        # A. BUSCA NAS FÉRIAS (usa cache — evita query por dia)
                        if not df_ferias_cache.empty:
                            em_ferias = any(
                                (pd.to_datetime(row["data_inicio"]).date() <= dt <= pd.to_datetime(row["data_fim"]).date())
                                for _, row in df_ferias_cache.iterrows()
                            )
                            if em_ferias:
                                status_final = "FÉRIAS"

                        if status_final == "FOLGA":
                            # B. BUSCA NA ESCALA (dados já carregados em _df_escala)
                            res_escala = _df_escala[_df_escala["data"] == data_str]
                            if not res_escala.empty:
                                status_vinda = str(res_escala.iloc[0]["status"]).upper().strip()
                                if "FERIAS" in status_vinda or "FÉRIAS" in status_vinda:
                                    status_final = "FÉRIAS"
                                elif status_vinda not in ["TRABALHO", "NONE", "", "NAN"]:
                                    status_final = status_vinda
                    except Exception:
                        status_final = "FOLGA"

                    # Só adiciona linha sintética se NÃO há batida real neste dia
                    novos_registros.append(
                        {
                            "id": 0,
                            "nome": nome_sel,
                            "data": data_str,
                            "entrada": "",
                            "saida": "",
                            "almoco_ida": "",
                            "almoco_retorno": "",
                            "total_horas": 0.0,
                            "observacao": status_final,
                        }
                    )

            if novos_registros:
                # Transformamos os novos dados em DataFrame
                df_novos = pd.DataFrame(novos_registros)

                # Filtramos apenas DataFrames não-vazios para evitar FutureWarning do pandas
                tabelas_para_juntar = [
                    d for d in [df_ponto, df_novos]
                    if not d.empty and d.dropna(how="all").shape[0] > 0
                ]

                if tabelas_para_juntar:
                    df_ponto = pd.concat(tabelas_para_juntar, ignore_index=True)
                else:
                    # Se tudo estiver vazio, mantém a estrutura limpa
                    df_ponto = pd.DataFrame(columns=["data", "entrada", "saida", "normal", "extra_50", "total_horas"])

            # Ordenação e tratamento de ID (Apenas uma vez é suficiente)
            if not df_ponto.empty:
                df_ponto = df_ponto.sort_values(by="data")
               
                df_ponto["id"] = (
                    pd.to_numeric(df_ponto.get("id", 0), errors="coerce").fillna(0).infer_objects(copy=False).astype(int)
                )

                # Preenche observacao nos registros reais (que não têm esse campo no banco)
                if "observacao" not in df_ponto.columns:
                    df_ponto["observacao"] = ""
                mask_real = (
                    df_ponto["entrada"].astype(str).str.len() >= 4
                ) & (df_ponto["observacao"].isna() | (df_ponto["observacao"] == ""))
                df_ponto.loc[mask_real, "observacao"] = "TRABALHO"

            # --- RECALCULO ON-THE-FLY: corrige valores desatualizados no banco ---
            # Garante que normal/extra_50/extra_100 refletem os horarios atuais
            if not df_ponto.empty:
                from utils.calculos import calcular_detalhes_kitagawa
                from datetime import datetime as _dt_cls

                def _parse_time(v):
                    """Converte string HH:MM para time, retorna None se invalido."""
                    try:
                        if not v or str(v).strip() in ["", "None", "FOLGA", "FERIAS", "FALTA", "nan"]:
                            return None
                        return _dt_cls.strptime(str(v).strip()[:5], "%H:%M").time()
                    except Exception:
                        return None

                # ✅ FIX PERFORMANCE: recalcula em lote via SQL + vetorização
                # Antes: df.apply(_recalc_row, axis=1) → chama calcular_detalhes_kitagawa
                #        1× por linha = até 31 chamadas Python puras por mês
                # Agora: apenas normaliza tipos; recalculo pesado só no "Salvar Recálculo"

                # Obtém tipo_escala e data_inicio_escala do funcionário selecionado
                _dados_func_escala = df_funcionarios[df_funcionarios["nome"] == nome_sel]
                _tipo_escala_func = (
                    str(_dados_func_escala["tipo_escala"].iloc[0])
                    if not _dados_func_escala.empty and "tipo_escala" in _dados_func_escala.columns
                    else "5x2"
                )
                _data_inicio_func_raw = (
                    _dados_func_escala["data_inicio_escala"].iloc[0]
                    if not _dados_func_escala.empty and "data_inicio_escala" in _dados_func_escala.columns
                    else None
                )
                try:
                    # datetime já importado no topo como 'datetime'
                    _data_inicio_func = (
                        _dt_cls.strptime(str(_data_inicio_func_raw)[:10], "%Y-%m-%d").date()
                        if _data_inicio_func_raw and str(_data_inicio_func_raw).strip() not in ("", "None", "nan")
                        else None
                    )
                except Exception:
                    _data_inicio_func = None

                def _parse_time_fast(v: object):
                    try:
                        s = str(v).strip()
                        if not s or s in ("", "None", "FOLGA", "FERIAS", "FALTA", "nan"):
                            return None
                        return _dt_cls.strptime(s[:5], "%H:%M").time()
                    except Exception:
                        return None

                # Pré-converte as colunas de horário uma só vez (vetorizado)
                df_ponto["_h_ent"] = df_ponto["entrada"].map(_parse_time_fast)
                df_ponto["_h_sai"] = df_ponto["saida"].map(_parse_time_fast)
                df_ponto["_h_ai"]  = df_ponto.get("almoco_ida",    pd.Series()).map(_parse_time_fast)
                df_ponto["_h_ar"]  = df_ponto.get("almoco_retorno",pd.Series()).map(_parse_time_fast)
                df_ponto["_data_dt"] = pd.to_datetime(df_ponto["data"], errors="coerce").dt.date

                # Zera linhas sem entrada/saída
                sem_batida = df_ponto["_h_ent"].isna() | df_ponto["_h_sai"].isna()
                for col in ["normal", "extra_50", "extra_100", "total_horas"]:
                    if col not in df_ponto.columns:
                        df_ponto[col] = 0.0
                df_ponto.loc[sem_batida, ["normal","extra_50","extra_100","total_horas"]] = 0.0

                # Recalcula apenas linhas COM batida (tipicamente < 25 linhas úteis)
                mask_batida = ~sem_batida & df_ponto["_data_dt"].notna()
                for idx in df_ponto[mask_batida].index:
                    row = df_ponto.loc[idx]
                    try:
                        det = calcular_detalhes_kitagawa(
                            data=row["_data_dt"],
                            h_ent=row["_h_ent"],
                            h_sai=row["_h_sai"],
                            h_alm_sai=row["_h_ai"],
                            h_alm_ret=row["_h_ar"],
                            tipo_escala=_tipo_escala_func,
                            data_inicio_escala=_data_inicio_func,
                        )
                        df_ponto.at[idx, "normal"]      = round(det["h_normal"], 2)
                        df_ponto.at[idx, "extra_50"]    = round(det["h_extra_50"], 2)
                        df_ponto.at[idx, "extra_100"]   = round(det["h_extra_100"], 2)
                        df_ponto.at[idx, "total_horas"] = round(det["total_liquido"], 2)
                    except Exception as _e_calc:
                        logger.warning(
                            "relatorios: falha ao recalcular horas para linha %s — %s",
                            idx, _e_calc
                        )

                # Remove colunas temporárias
                df_ponto.drop(columns=["_h_ent","_h_sai","_h_ai","_h_ar","_data_dt"],
                              inplace=True, errors="ignore")

                # Garante tipos numéricos
                for _col in ["normal", "extra_50", "extra_100", "total_horas"]:
                    if _col in df_ponto.columns:
                        df_ponto[_col] = pd.to_numeric(df_ponto[_col], errors="coerce").fillna(0).infer_objects(copy=False)

                # ── Diagnóstico: avisa se horas ficaram zeradas mesmo com batidas registradas
                _h_recalc = df_ponto["total_horas"].sum() if "total_horas" in df_ponto.columns else 0
                _tem_batidas = (
                    df_ponto["entrada"].astype(str).str.len() >= 4
                ).any() if "entrada" in df_ponto.columns else False
                if _tem_batidas and _h_recalc == 0:
                    st.warning(
                        "⚠️ As horas ainda aparecem zeradas após o recálculo automático. "
                        "Clique em **💾 Salvar Recálculo no Banco** para forçar a gravação dos horários "
                        "e em seguida recarregue a página. Se o problema persistir, verifique o formato "
                        "de entrada/saída (esperado: HH:MM)."
                    )
            # --- FIM RECALCULO ---

            # Busca férias usando nova conexão (não reusa conn já fechada)
            _df_ferias = pd.DataFrame(columns=["nome_funcionario", "data_inicio", "data_fim"])
            try:
                with get_connection() as _conn_fer:
                    _df_ferias = pd.read_sql(
                        "SELECT * FROM ferias WHERE nome_funcionario = ?",
                        _conn_fer,
                        params=[nome_sel],
                    )
            except Exception as _e_fer_rel:
                logger.debug("relatorios: tabela férias indisponível — %s", _e_fer_rel)

        except Exception as e:
            _exibir_erro(e, "Relatórios")
            st.stop()

        # 6. MÉTRICAS (UNIFICADO E SEM ERROS)
        st.divider()
        _, dias_no_mes = calendar.monthrange(ano_ref, mes_ref_num)

        # Inicializamos os contadores com zero
        total_folgas = 0
        total_trabalhados = 0
        total_ferias = 0

        if not df_ponto.empty:
            # Conta qualquer variação de FÉRIAS na coluna observação
            total_ferias = len(
                df_ponto[
                    df_ponto["observacao"].str.contains(
                        "FÉRIA|FERIA", case=False, na=False
                    )
                ]
            )

            # Conta as folgas
            total_folgas = len(df_ponto[df_ponto["observacao"] == "FOLGA"])

            # 3. Conta Trabalhados (dias que têm horário de entrada e NÃO são folga/férias/falta)
            # Consideramos trabalhado qualquer dia que tenha algo escrito na 'entrada' e não seja folga
            total_trabalhados = len(
                df_ponto[
                    (df_ponto["entrada"] != "")
                    & (
                        ~df_ponto["observacao"].str.contains(
                            "FOLGA|FALTA|ATESTADO|FÉRIAS", case=False, na=False
                        )
                    )
                ]
            )

        # Exibição dos Cards
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("📆 Dias no Mês", dias_no_mes)
        c2.metric("💼 Trabalhados", total_trabalhados)
        c3.metric("🏠 Folgas", total_folgas)
        c4.metric("🏖️ Férias", total_ferias)

        # 7. VERIFICAÇÃO DE DADOS
        if df_ponto.empty:
            st.info(
                f"📅 O mês de **{mes_ref_label}** não possui lançamentos para este colaborador."
            )
        else:
            # 8. CÁLCULOS FINANCEIROS
            try:
                dados_f = df_funcionarios[
                    df_funcionarios["nome"] == funcionario_selecionado
                ]
                salario_base = (
                    float(dados_f["salario_base"].iloc[0]) if not dados_f.empty else 0.0
                )
            except Exception:
                salario_base = 0.0

            financeiro = calcular_pagamento(df_ponto, salario_base)
            total_extras = financeiro.get("total_50", 0) + financeiro.get("total_100", 0)
            valor_dsr    = financeiro.get("valor_dsr", 0.0)
            salario_bruto = financeiro.get("salario_bruto", salario_base)

            # ── FIX: calcula total_horas_mes a partir das colunas recalculadas
            # (após o recálculo on-the-fly, a coluna total_horas já tem os valores corretos)
            total_horas_mes = float(
                pd.to_numeric(df_ponto.get("total_horas", pd.Series()), errors="coerce")
                .fillna(0).infer_objects(copy=False)
                .sum()
            )

            st.divider()
            st.subheader("💰 Resumo Financeiro")
            col_f1, col_f2, col_f3, col_f4, col_f5 = st.columns(5)
            
            # 1. Salário Base
            col_f1.metric("💵 Salário Base", formatar_monetario(salario_base))
            
            # 2. Total de Horas
            total_h = f"{total_horas_mes:.2f}h" 
            col_f2.metric("⏱️ Horas Trabalhadas", total_h)
            
            # 3. Valor das Extras
            col_f3.metric("⏰ Valor Extras", formatar_monetario(total_extras))

            # 4. DSR sobre Extras (Súmula 172 TST)
            col_f4.metric(
                "📋 DSR s/ Extras",
                formatar_monetario(valor_dsr),
                help="Descanso Semanal Remunerado majorado pelas horas extras (Súmula 172 TST). "
                     "Calculado por semana: extras da semana ÷ dias úteis trabalhados."
            )
            
            # 5. Total Bruto
            col_f5.metric("💎 Total Bruto", formatar_monetario(salario_bruto))

            # Detalhamento do DSR por semana (expansível)
            dsr_semanas = financeiro.get("dsr_detalhe_semanas", [])
            if dsr_semanas:
                with st.expander(f"📊 Detalhamento DSR — {len(dsr_semanas)} semana(s) com extras"):
                    st.caption("Cálculo por semana ISO conforme Súmula 172 TST")
                    df_dsr = pd.DataFrame(dsr_semanas).rename(columns={
                        "semana": "Semana",
                        "dias_trabalhados": "Dias Trabalhados",
                        "h_extra_50": "H. Extra 50%",
                        "h_extra_100": "H. Extra 100%",
                        "valor_extras": "Valor Extras (R$)",
                        "valor_dsr": "DSR (R$)",
                    })
                    st.dataframe(df_dsr, use_container_width=True, hide_index=True)
                    st.info(f"**Total DSR do mês: {formatar_monetario(valor_dsr)}**")

            # ── Painel de Descontos ──────────────────────────────────────────
            st.divider()
            st.subheader("🔻 Descontos do Mês")
            _tem_modulo_desc = False
            try:
                from utils.descontos import (
                    criar_tabela_descontos, obter_descontos,
                    salvar_descontos, total_descontos,
                )
                criar_tabela_descontos()
                _tem_modulo_desc = True
            except Exception as _e_desc_import:
                st.caption(f"⚠️ Módulo de descontos indisponível: {_e_desc_import}")

            if _tem_modulo_desc:
                _descontos_salvos = obter_descontos(nome_sel, mes_ref_num, int(ano_ref))
                _total_desc = total_descontos(nome_sel, mes_ref_num, int(ano_ref))
                _liquido    = round(max(0.0, salario_bruto - _total_desc), 2)

                # Exibe resumo compacto
                _dc1, _dc2, _dc3 = st.columns(3)
                _dc1.metric("💎 Total Bruto",    formatar_monetario(salario_bruto))
                _dc2.metric("🔻 Total Descontos", formatar_monetario(_total_desc),
                            delta=f"-{formatar_monetario(_total_desc)}" if _total_desc > 0 else None,
                            delta_color="inverse")
                _dc3.metric("✅ Líquido",         formatar_monetario(_liquido))

                with st.expander("✏️ Editar descontos deste mês", expanded=bool(_descontos_salvos)):
                    st.caption(
                        "Adicione ou remova descontos (Unimed, VT, adiantamento, pensão, outros). "
                        "Os valores são salvos automaticamente ao clicar em 💾."
                    )
                    _CATS = ["Unimed/Plano Saúde", "Vale-Transporte", "Adiantamento",
                             "Pensão Alimentícia", "Outros"]

                    # Carrega os descontos já salvos como dict {descricao: valor}
                    _desc_map = {d["descricao"]: d["valor"] for d in _descontos_salvos}

                    _novos_descontos = []
                    for _cat in _CATS:
                        _val_atual = _desc_map.get(_cat, 0.0)
                        _col_cat, _col_val = st.columns([3, 2])
                        with _col_cat:
                            st.markdown(f"**{_cat}**")
                        with _col_val:
                            _novo_val = st.number_input(
                                "R$", min_value=0.0, value=float(_val_atual),
                                step=10.0, format="%.2f",
                                key=f"desc_{nome_sel}_{mes_ref_num}_{ano_ref}_{_cat}",
                                label_visibility="collapsed",
                            )
                        if _novo_val > 0:
                            _novos_descontos.append({"descricao": _cat, "valor": _novo_val})

                    # Campo livre
                    _col_livre_desc, _col_livre_val = st.columns([3, 2])
                    with _col_livre_desc:
                        _desc_livre = st.text_input(
                            "Outro desconto (descreva)",
                            placeholder="Ex: Empréstimo",
                            key=f"desc_livre_{nome_sel}_{mes_ref_num}_{ano_ref}",
                        )
                    with _col_livre_val:
                        _val_livre = st.number_input(
                            "R$", min_value=0.0, value=0.0, step=10.0, format="%.2f",
                            key=f"desc_livre_val_{nome_sel}_{mes_ref_num}_{ano_ref}",
                            label_visibility="collapsed",
                        )
                    if _desc_livre.strip() and _val_livre > 0:
                        _novos_descontos.append({"descricao": _desc_livre.strip(), "valor": _val_livre})

                    if st.button("💾 Salvar Descontos", key=f"btn_salvar_desc_{nome_sel}_{mes_ref_num}_{ano_ref}",
                                 type="primary", use_container_width=True):
                        if salvar_descontos(nome_sel, mes_ref_num, int(ano_ref), _novos_descontos):
                            st.success("✅ Descontos salvos com sucesso!")
                            st.rerun()
                        else:
                            st.error("❌ Falha ao salvar descontos.")

            # 9. TABELA DE REGISTROS
            st.divider()
            # ── Espelho de ponto ─────────────────────────────────────────────────────
            st.subheader("📋 Espelho de Ponto Mensal")
            try:
                try:
                    from utils.relatorios_espelho import _secao_espelho_ponto
                except ImportError:
                    try:
                        from relatorios_espelho import _secao_espelho_ponto
                    except ImportError:
                        from abas.relatorios_espelho import _secao_espelho_ponto

                # Buscar função e equipe do funcionário
                _funcao_esp = _equipe_esp = ""
                try:
                    with get_connection() as _ce:
                        _fe = _ce.execute(
                            "SELECT funcao, equipe FROM funcionarios WHERE nome=? LIMIT 1",
                            (nome_sel,)
                        ).fetchone()
                        if _fe:
                            _funcao_esp, _equipe_esp = str(_fe[0] or ""), str(_fe[1] or "")
                except Exception:
                    pass

                _secao_espelho_ponto(
                    df_ponto=df_ponto,
                    nome_sel=nome_sel,
                    mes_ref_num=mes_ref_num,
                    ano_ref=ano_ref,
                    total_horas_mes=total_horas_mes,
                    funcao=_funcao_esp,
                    equipe=_equipe_esp,
                )
            except Exception as _e_esp:
                logger.warning("relatorios: espelho: %s", _e_esp)
                st.caption("Espelho de ponto indisponível.")

            # ── 10. CARTA DE PONTO PARA ASSINATURA ──────────────────────────
            st.divider()
            st.subheader("📄 Carta de Ponto para Assinatura")
            st.caption(
                "Gera PDF mensal com todos os registros do colaborador, "
                "campos de assinatura e totalizações — arquivo para acervo trabalhista."
            )
            if st.button(
                f"📄 Gerar Carta de Ponto — {nome_sel} ({mes_ref_label})",
                key=f"btn_carta_ponto_{nome_sel}_{mes_ref_num}_{ano_ref}",
                type="secondary",
            ):
                try:
                    from utils.pdf import gerar_pdf_ponto as _gerar_pdf_ponto
                except ImportError:
                    from pdf import gerar_pdf_ponto as _gerar_pdf_ponto
                try:
                    with get_connection() as _conn_carta:
                        # Dados do funcionário
                        _row_f = _conn_carta.execute(
                            "SELECT COALESCE(matricula,''), COALESCE(funcao,cargo,''), "
                            "COALESCE(equipe,'A'), COALESCE(tipo_escala,'5x2'), "
                            "COALESCE(data_admissao,'') "
                            "FROM funcionarios WHERE nome=? LIMIT 1",
                            (nome_sel,),
                        ).fetchone()
                        _dados_func = {
                            "nome": nome_sel,
                            "matricula":   _row_f[0] if _row_f else "",
                            "funcao":      _row_f[1] if _row_f else "",
                            "equipe":      _row_f[2] if _row_f else "A",
                            "tipo_escala": _row_f[3] if _row_f else "5x2",
                            "data_admissao": _row_f[4] if _row_f else "",
                        }
                        # Registros do mês (usa df_ponto se disponível, senão re-query)
                        _df_carta = df_ponto.copy() if not df_ponto.empty else pd.DataFrame()
                        if _df_carta.empty:
                            _df_carta = pd.read_sql(
                                "SELECT data, entrada, saida, "
                                "COALESCE(normal,0) as normal, "
                                "COALESCE(extra_50,0) as extra_50, "
                                "COALESCE(extra_100,0) as extra_100 "
                                "FROM registros WHERE nome=? "
                                "AND strftime('%Y-%m', data)=? ORDER BY data",
                                _conn_carta,
                                params=[nome_sel, filtro_mes],
                            )
                        _pdf_bytes = _gerar_pdf_ponto(
                            df_funcionario=_df_carta,
                            dados_func=_dados_func,
                            mes_referencia=f"{mes_ref_num:02d}/{ano_ref}",
                            conn=_conn_carta,
                        )
                    n_dias = len(_df_carta)
                    st.metric("Dias com registro", n_dias)
                    try:
                        from utils.download_utils import download_button as _dl
                    except ImportError:
                        _dl = st.download_button
                    _dl(
                        "⬇️ Baixar Carta de Ponto (PDF)",
                        data=_pdf_bytes,
                        file_name=f"carta_ponto_{nome_sel.replace(' ','_')}_{mes_ref_num:02d}_{ano_ref}.pdf",
                        mime="application/pdf",
                        type="primary",
                    )
                except Exception as _e_carta:
                    _exibir_erro(_e_carta, "gerar carta de ponto")
