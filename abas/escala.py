# -*- coding: utf-8 -*-
import streamlit as st
import calendar
from datetime import date
import pandas as pd
try:
    from utils.db import get_connection, listar_feriados
except ImportError:
    from db import get_connection, listar_feriados
try:
    from utils.calculos import verificar_status_escala
except ImportError:
    from calculos import verificar_status_escala
try:
    from utils.cache import get_funcionarios_cached, invalidar
except ImportError:
    from cache import get_funcionarios_cached, invalidar

# ✅ FIX: import holidays protegido — módulo pesado e opcional
try:
    import holidays
    _HOLIDAYS_OK = True
except ImportError:
    holidays = None  # type: ignore
    _HOLIDAYS_OK = False

try:
    from fpdf import FPDF
except ImportError:
    FPDF = None


# NOMES DOS MESES EM PORTUGUÊS
# =====================================================
# ✅ FIX: NOMES_MESES derivado de formatadores.MESES_DICT (fonte única de verdade)
# em vez de duplicar a lista aqui. Fallback embutido mantém compatibilidade.
try:
    from utils.formatadores import MESES_DICT as NOMES_MESES, DIAS_SEMANA_ABREV as NOMES_DIAS_SEMANA
except Exception:
    NOMES_MESES = {
        1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
        5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
        9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
    }
    NOMES_DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


# ─────────────────────────────────────────────────────────────────────────────
# Seções extraídas para abas/escala_exportar.py (mural, PNG/IA via escala_mural.py
# e escala_ia.py, edição por planilha)
# ─────────────────────────────────────────────────────────────────────────────
try:
    from abas.escala_exportar import secao_exportar_mural, secao_editar_via_excel
except ImportError:
    from escala_exportar import secao_exportar_mural, secao_editar_via_excel



@st.cache_data(ttl=60, show_spinner=False)
def _dados_mapa_escala(ano_f: int, mes_f: int) -> tuple:
    """Busca funcionários/escala/férias e monta o grid do mês.

    Cacheado: o grid (funcionários × dias) era recalculado a cada rerun da aba.
    Invalidado por cache.invalidar("escala" | "ferias" | "funcionarios").
    Retorna (df_funcs, df_escalas, df_mapa, escala_por_func).
    """
    ultimo_dia = calendar.monthrange(ano_f, mes_f)[1]
    dias_mes = [date(ano_f, mes_f, d) for d in range(1, ultimo_dia + 1)]
    with get_connection() as conn:
        df_funcs = pd.read_sql(
            """
            SELECT nome, turno, equipe, tipo_escala, data_admissao, funcao 
            FROM funcionarios 
            WHERE status IS NULL OR TRIM(UPPER(status)) = 'ATIVO'
            ORDER BY nome ASC
            """,
            conn,
        )
        df_escalas = pd.read_sql(
            "SELECT nome, data, status FROM escala WHERE data LIKE ?",
            conn,
            params=[f"{ano_f}-{mes_f:02d}-%"],
        )
        try:
            df_ferias_total = pd.read_sql(
                "SELECT nome_funcionario, data_inicio, data_fim FROM ferias", conn
            )
        except Exception:
            df_ferias_total = pd.DataFrame(
                columns=["nome_funcionario", "data_inicio", "data_fim"]
            )

    df_mapa = pd.DataFrame()
    escala_por_func: dict = {}
    if not df_funcs.empty:
        mapa = []

        # ✅ FIX PERFORMANCE: pré-indexar escalas e férias por (nome, data)
        # Antes: para cada funcionário, filtrava df_escalas com 2 condições → O(N*M)
        # Agora: dict lookup → O(1) por célula

        # Índice de escala manual: (nome, data) → status
        if not df_escalas.empty:
            escala_idx: dict = {
                (r["nome"], r["data"]): (
                    # ✅ FIX: status NULL no banco vira NaN no pandas.
                    # "Folga" in NaN lança TypeError → convertemos NaN/None para None
                    # para que o if status is None: acione verificar_status_escala().
                    str(r["status"]) if (r["status"] is not None and str(r["status"]) not in ("nan", "None", ""))
                    else None
                )
                for r in df_escalas[["nome", "data", "status"]].to_dict("records")
            }
        else:
            escala_idx = {}

        # Índice de férias: nome → lista de (data_inicio, data_fim) como objetos date
        ferias_idx: dict = {}
        if not df_ferias_total.empty:
            for r in df_ferias_total.to_dict("records"):
                nome_f = r["nome_funcionario"]
                try:
                    d_i = pd.to_datetime(r["data_inicio"]).date()
                    d_f = pd.to_datetime(r["data_fim"]).date()
                    ferias_idx.setdefault(nome_f, []).append((d_i, d_f))
                except Exception as _e_fd:
                    import logging as _log_esc
                    _log_esc.getLogger(__name__).debug("escala: data férias inválida em '%s': %s", nome_f, _e_fd)

        for _, func in df_funcs.iterrows():
            nome_func = func["nome"]
            linha = {
                "Funcionário": nome_func,
                "Turno": func["turno"],
                "funcao": func.get("funcao", "N/D"),
            }
            total_folgas = 0
            ferias_func = ferias_idx.get(nome_func, [])
            dic_func: dict = {}

            for d in dias_mes:
                data_s = d.strftime("%Y-%m-%d")
                status = None

                # Verifica férias via lookup de intervalo
                for d_ini_f, d_fim_f in ferias_func:
                    if d_ini_f <= d <= d_fim_f:
                        status = "FÉRIAS"
                        break

                if status is None:
                    # Lookup O(1) em vez de filtro O(N)
                    status = escala_idx.get((nome_func, data_s))
                    if status is None:
                        res = verificar_status_escala(d, func["data_admissao"], func["tipo_escala"])
                        status = res if res not in [None, "", "nan"] else "Folga"

                if "Folga" in status or status == "F":
                    total_folgas += 1

                linha[d.strftime("%d")] = status
                dic_func[data_s] = status

            linha["Total Folgas"] = total_folgas
            mapa.append(linha)
            escala_por_func[nome_func] = dic_func

        df_mapa = pd.DataFrame(mapa)
    return df_funcs, df_escalas, df_mapa, escala_por_func


@st.cache_data(ttl=60, show_spinner=False)
def _html_calendario_escala(df_mapa_filtrado: pd.DataFrame, ano_f: int, mes_f: int,
                            equipe_cal: str) -> str:
    """HTML do calendário visual — cacheado pelo conteúdo do grid filtrado."""
    from utils.escala_pdf import _renderizar_calendario_html
    feriados_br = holidays.CountryHoliday("BR") if _HOLIDAYS_OK else {}
    return _renderizar_calendario_html(df_mapa_filtrado, ano_f, mes_f, feriados_br, equipe_cal)


def aba_escala():
    """Função principal da aba de escala"""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina("Mapa Mensal de Escalas", icone="📋")

    hoje = date.today()
    # ✅ FIX: holidays pode não estar instalado — usa objeto vazio como fallback
    feriados_br = holidays.CountryHoliday("BR") if _HOLIDAYS_OK else {}

    # 1. SELEÇÃO DE PERÍODO
    c_ano, c_mes = st.columns(2)
    # Lista de anos dinâmica: ano anterior, atual e os dois próximos
    ano_atual = date.today().year
    opcoes_anos = list(range(ano_atual - 1, ano_atual + 3))
    idx_ano_padrao = opcoes_anos.index(ano_atual)
    ano_f = c_ano.selectbox("Ano", opcoes_anos, index=idx_ano_padrao, key="escala_ano")
    mes_f = c_mes.selectbox(
        "Mês", list(range(1, 13)), index=hoje.month - 1, format_func=NOMES_MESES.get, key="escala_mes"
    )

    ultimo_dia = calendar.monthrange(ano_f, mes_f)[1]
    dias_mes = [date(ano_f, mes_f, d) for d in range(1, ultimo_dia + 1)]

    # --- FUNÇÃO DE ESTILO ---
    def aplicar_estilo_escala(col):
        nome_col = str(getattr(col, "name", ""))
        if not nome_col.isdigit():
            return [""] * len(col)
        try:
            dia_int = int(nome_col)
            data_col = date(ano_f, mes_f, dia_int)
            e_domingo = data_col.weekday() == 6
            e_feriado = data_col in feriados_br
            e_hoje = data_col == hoje
        except Exception:
            return [""] * len(col)

        estilos = []
        for val in col:
            val_str = str(val).strip() if pd.notna(val) else ""
            bg = ""

            if val_str in ["FÉRIAS", "FERIAS"]:
                bg = "background-color: #DDA0DD; color: black;"
            elif val_str in ["Folga", "F", ""]:
                bg = "background-color: #87CEEB; color: black;"
            elif val_str == "Atestado":
                bg = "background-color: #f1c40f; color: black;"
            elif val_str == "Dispensa":
                bg = "background-color: #9b59b6; color: white;"
            else:
                if e_feriado:
                    bg = "background-color: #ffebee; color: #d32f2f; font-weight: bold; border: 1px solid #ffcdd2;"
                elif e_domingo:
                    bg = "background-color: #f5f5f5; color: #757575;"
                else:
                    bg = "background-color: #ffffff; color: black;"

            if e_hoje:
                borda = "border: 2px solid #FF8C00 !important;"
                if "background-color: #ffffff" in bg or bg == "":
                    bg = f"background-color: #ffff00; color: black; {borda}"
                else:
                    bg += f" {borda}"

            estilos.append(bg)
        return estilos

    # 2. BUSCA DE DADOS (cacheada — ver _dados_mapa_escala)
    try:
        df_funcs, df_escalas, df_mapa, escala_por_func = _dados_mapa_escala(ano_f, mes_f)
    except Exception as e:
        st.error(f"❌ Erro crítico ao carregar dados do Mapa: {e}")
        df_funcs = pd.DataFrame()

    if not df_funcs.empty:

        # ── FEATURE 5: Geração automática da escala do mês ────────────────────
        with st.expander("⚡ Gerar Escala Automaticamente", expanded=False):
            st.caption(
                "Preenche a escala do mês inteiro para todos os funcionários com base "
                "no tipo de escala cadastrado (5x2, 12x36, 6x1, etc.). "
                "Sobrescreve apenas os dias **sem** registro manual existente."
            )
            c_auto1, c_auto2 = st.columns([3, 1])
            with c_auto1:
                sobrescrever = st.toggle(
                    "Sobrescrever registros manuais existentes",
                    value=False,
                    key="escala_auto_sobrescrever",
                    help="Se desativado, apenas dias sem registro são preenchidos.",
                )
            with c_auto2:
                gerar_auto = st.button(
                    "⚡ Gerar Agora",
                    type="primary",
                    key="btn_escala_auto",
                    width="stretch",
                )

            if gerar_auto:
                total_inseridos = 0
                total_ignorados = 0
                erros_auto = []
                barra = st.progress(0, text="Gerando escala automática...")

                try:
                    # Registros já existentes no mês: 1 query em vez de 1 por célula
                    # (no Turso cada execute é uma ida à rede — ~1.100 por mês).
                    existentes = set(
                        zip(df_escalas["nome"], df_escalas["data"])
                    ) if not df_escalas.empty else set()
                    updates, inserts = [], []
                    for i_f, (_, func) in enumerate(df_funcs.iterrows()):
                        barra.progress(
                            (i_f + 1) / max(len(df_funcs), 1),
                            text=f"Processando: {func['nome']} ({i_f+1}/{len(df_funcs)})",
                        )
                        nome_a = func["nome"]
                        tipo_a = func.get("tipo_escala") or "5x2"
                        adm_a  = func.get("data_admissao")

                        for d in dias_mes:
                            data_s = d.strftime("%Y-%m-%d")

                            # Verifica se já existe registro manual
                            existe = (nome_a, data_s) in existentes

                            if existe and not sobrescrever:
                                total_ignorados += 1
                                continue

                            # Calcula status baseado na escala cadastrada
                            try:
                                status_a = verificar_status_escala(d, adm_a, tipo_a)
                                if status_a in (None, "", "nan"):
                                    status_a = "Trabalho"
                            except Exception:
                                status_a = "Trabalho"

                            if existe:
                                updates.append((status_a, nome_a, data_s))
                            else:
                                inserts.append((nome_a, data_s, status_a))

                    with get_connection() as conn:
                        try:
                            if updates:
                                conn.executemany(
                                    "UPDATE escala SET status=? WHERE nome=? AND data=?",
                                    updates,
                                )
                            if inserts:
                                conn.executemany(
                                    "INSERT OR REPLACE INTO escala "
                                    "(nome, data, status) VALUES (?,?,?)",
                                    inserts,
                                )
                            total_inseridos = len(updates) + len(inserts)
                        except Exception as e_ins:
                            erros_auto.append(str(e_ins))
                    invalidar("escala")

                    barra.empty()
                    if erros_auto:
                        st.warning(
                            f"⚠️ {total_inseridos} dias gerados com {len(erros_auto)} erro(s)."
                        )
                    else:
                        st.success(
                            f"✅ Escala gerada! **{total_inseridos}** dia(s) preenchido(s)"
                            + (f", {total_ignorados} mantidos." if total_ignorados else ".")
                        )
                    st.rerun()

                except Exception as e:
                    barra.empty()
                    st.error(f"❌ Erro ao gerar escala automática: {e}")

    # ════════════════════════════════════════════════════════════
    # SEÇÃO 1 — RESUMO DE HOJE
    # ════════════════════════════════════════════════════════════
        # --- 3. RESUMO DE HOJE ---
        hoje_dia = hoje.strftime("%d")
        if ano_f == hoje.year and mes_f == hoje.month and hoje_dia in df_mapa.columns:
            st.subheader(f"📊 Resumo de Hoje — {hoje.strftime('%d/%m/%Y')}")
            col1, col2, col3 = st.columns(3)
            trabalhando = df_mapa[
                df_mapa[hoje_dia].isin(["Trabalho", "T"])
                | df_mapa[hoje_dia].str.startswith("H")
            ]
            folgas = df_mapa[df_mapa[hoje_dia].isin(["Folga", "F"])]
            outros = df_mapa[df_mapa[hoje_dia].isin(["Atestado", "Dispensa", "Falta"])]
            col1.metric("👷 Trabalhando", len(trabalhando))
            col2.metric("🖖 Folga", len(folgas))
            col3.metric("⚠️ Outros", len(outros))

            if len(folgas) > 0:
                st.markdown("**🏠 Funcionários de Folga Hoje:**")
                f_col1, f_col2 = st.columns(2)
                colunas_info = ["Funcionário", "Turno"]
                if "funcao" in df_mapa.columns:
                    colunas_info.append("funcao")
                lista_folgas = folgas[colunas_info].to_dict("records")
                metade = (len(lista_folgas) + 1) // 2
                with f_col1:
                    for reg in lista_folgas[:metade]:
                        cargo = f" - *{reg.get('funcao', '')}*" if reg.get("funcao") else ""
                        st.write(f"• **{reg['Funcionário']}**{cargo} :blue[({reg['Turno']})]")
                with f_col2:
                    for reg in lista_folgas[metade:]:
                        cargo = f" - *{reg.get('funcao', '')}*" if reg.get("funcao") else ""
                        st.write(f"• **{reg['Funcionário']}**{cargo} :blue[({reg['Turno']})]")
            else:
                st.info("✅ Todos os funcionários estão escalados para hoje.")
            st.divider()

    # ════════════════════════════════════════════════════════════
    # SEÇÃO 2 — EXIBIÇÃO DO MAPA VISUAL E TABELA
    # ════════════════════════════════════════════════════════════
        # --- 4. EXIBIÇÃO DO MAPA — CALENDÁRIO VISUAL + TABELA ---
        st.write("### 📅 Calendário Completo de Escalas")

        # Filtro de equipe
        equipes_disponiveis = ["Todas"]
        if "equipe" in df_funcs.columns:
            equipes_unicas = sorted(
                df_funcs["equipe"].dropna().unique().tolist()
            )
            equipes_disponiveis += [e for e in equipes_unicas if str(e).strip()]

        col_vis_eq, col_vis_mode = st.columns([2, 2])
        with col_vis_eq:
            equipe_cal = st.selectbox(
                "🏭 Filtrar por Equipe",
                equipes_disponiveis,
                key="escala_cal_equipe",
            )
        with col_vis_mode:
            modo_vis = st.radio(
                "Visualização",
                ["🗓️ Calendário Visual", "📊 Tabela Detalhada"],
                horizontal=True,
                key="escala_modo_vis",
            )

        # Filtra por equipe
        df_mapa_filtrado = df_mapa.copy()
        if equipe_cal != "Todas" and "equipe" in df_funcs.columns:
            nomes_equipe = df_funcs[
                df_funcs["equipe"].astype(str).str.strip() == equipe_cal
            ]["nome"].tolist()
            df_mapa_filtrado = df_mapa[
                df_mapa["Funcionário"].isin(nomes_equipe)
            ].copy()

        if modo_vis == "🗓️ Calendário Visual":
            # ✅ FIX: st.components.v1.html substituído por st.html.
            # st.components.v1.html está deprecated (removal: 2026-06-01) e criava
            # um novo iframe em cada Streamlit rerun → WebSocketClosedError no log.
            # Solução: envolvemos o HTML do calendário em um <div> com
            # overflow-y:auto + max-height fixo, replicando o comportamento de
            # height= e scrolling=True sem precisar de iframe.
            html_cal = _html_calendario_escala(df_mapa_filtrado, ano_f, mes_f, equipe_cal)
            altura_cal = max(320, min(90 + len(df_mapa_filtrado) * 26, 1200))
            html_scrollavel = (
                f"<div style='max-height:{altura_cal}px;"
                f"overflow-y:auto;overflow-x:auto;border:1px solid #e0e0e0;"
                f"border-radius:6px;padding:4px'>"
                f"{html_cal}"
                f"</div>"
            )
            st.html(html_scrollavel)

        else:
            st.markdown("""
                <style>
                .block-container { padding-left: 1rem !important; padding-right: 1rem !important; max-width: 95% !important; }
                [data-testid="stDataFrame"] { height: auto; max-height: 800px; }
                </style>
            """, unsafe_allow_html=True)

            leg = st.columns([1, 1, 1, 1, 1, 1, 1])
            legends = [
                ("#87CEEB", "Folga", "black"), ("#f1c40f", "Atestado", "black"),
                ("#DDA0DD", "Férias", "black"), ("#ffebee", "Feriado", "#d32f2f"),
                ("#f5f5f5", "Domingo", "#757575"), ("#ffff00", "Hoje", "black"),
                ("#ffffff", "Trabalho", "black"),
            ]
            for i, (cor, label, txt_cor) in enumerate(legends):
                with leg[i]:
                    st.markdown(
                        f'<div style="display:flex;align-items:center;">'
                        f'<div style="width:18px;height:18px;background-color:{cor};border:1px solid #ccc;border-radius:3px;margin-right:6px;"></div>'
                        f'<span style="font-size:13px;color:{txt_cor}">{label}</span></div>',
                        unsafe_allow_html=True,
                    )

            st.write("")
            st.dataframe(
                df_mapa_filtrado.style.apply(aplicar_estilo_escala, axis=0), width="stretch",
                hide_index=True,
                height=800,
            )

    # ════════════════════════════════════════════════════════════
    # SEÇÃO 3 — EXPORTAR MURAL DA EQUIPE (Excel/PDF)
    # ════════════════════════════════════════════════════════════
        secao_exportar_mural(
            df_funcs, df_escalas, df_mapa, escala_por_func, feriados_br, ano_f, mes_f
        )

    # ════════════════════════════════════════════════════════════
    # SEÇÃO 4 — EDITAR ESCALA VIA EXCEL
    # ════════════════════════════════════════════════════════════
        secao_editar_via_excel(df_mapa, ano_f, mes_f)

    # ════════════════════════════════════════════════════════════
    # SEÇÃO 5 — ALTERAÇÃO MANUAL DE STATUS
    # ════════════════════════════════════════════════════════════
        # --- 6. ALTERAÇÃO MANUAL ---
        st.markdown("---")
        with st.expander("✏️ Alterar Escala Manualmente (por dia)"):
            f_nome = st.selectbox(
                "Colaborador", df_funcs["nome"].tolist(), key="sel_func_manual"
            )
            c1, c2 = st.columns(2)
            f_data = c1.date_input("Data", hoje, key="data_f_escala", format="DD/MM/YYYY")
            f_status = c2.selectbox(
                "Status",
                ["Folga", "Trabalho", "Férias", "Dispensa", "Atestado", "Falta"],
            )
            if st.button("✅ Salvar Alteração", key="btn_save_escala"):
                with get_connection() as conn:
                    conn.execute("""
                        INSERT INTO escala (nome, data, status)
                        VALUES (?, ?, ?)
                        ON CONFLICT(nome, data) DO UPDATE SET status = excluded.status
                    """, (f_nome, str(f_data), f_status))
                # ✅ FIX: era invalidar("funcionarios") mas a tabela modificada é 'escala'
                invalidar("escala")
                st.success(f"Escala de {f_nome} atualizada para {f_status}!")
                st.rerun()

    # ════════════════════════════════════════════════════════════
    # SEÇÃO 6 — CONFIGURAR CICLO DE ESCALA
    # ════════════════════════════════════════════════════════════
        # --- 7. CONFIGURAR CICLO DE ESCALA ---
        with st.expander("⚙️ Configurar Ciclo de Escala / Data de Início"):
            st.info("💡 Alterar o Ciclo mudará as folgas automáticas no calendário.")
            col_f, col_tipo, col_ini = st.columns([2, 1, 1])
            with col_f:
                func_alvo = st.selectbox(
                    "Selecionar Colaborador",
                    df_funcs["nome"].tolist(),
                    key="sel_func_ciclo_final",
                )
            with col_tipo:
                # ✅ MEL 4: usa Config como fonte única — inclui 24x48, 3x3, 2x2, 4x3
                from config import Config
                novo_tipo = st.selectbox(
                    "Novo Tipo de Escala",
                    Config.schedule.ESCALAS_DISPONIVEIS,
                    key="novo_tipo_escala_final",
                )
            with col_ini:
                nova_data_ref = st.date_input(
                    "Início do Ciclo", hoje, key="nova_data_inicio_final", format="DD/MM/YYYY")

            if st.button("✅ Confirmar Nova Escala", width="stretch",
                         type="primary", key="btn_confirmar_ciclo"):
                try:
                    with get_connection() as conn:
                        cursor = conn.cursor()
                        cursor.execute("""
                            UPDATE funcionarios 
                            SET tipo_escala = ?, data_inicio_escala = ?
                            WHERE nome = ?
                        """, (novo_tipo, str(nova_data_ref), func_alvo))
                        # ✅ FIX: conn.commit() removido — get_connection() já faz commit.
                    if "funcionarios_cache" in st.session_state:
                        del st.session_state.funcionarios_cache
                    # ✅ FIX: era só invalidar("funcionarios"); tipo_escala e data_inicio_escala
                    # são colunas de 'funcionarios', mas o calendário depende de 'escala' —
                    # ambos devem ser invalidados para o mapa refletir o novo ciclo.
                    invalidar("escala", "funcionarios")
                    st.success(f"✅ Sucesso! A escala de {func_alvo} agora é {novo_tipo}.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro ao atualizar: {e}")

        # ── GERAÇÃO AUTOMÁTICA DE ESCALA ──────────────────────────────────────
        st.divider()
        with st.expander("🤖 Gerar Escala Automaticamente", expanded=False):
            st.caption(
                "Gera uma sugestão de escala para o mês selecionado. "
                "**Revise e ajuste antes de salvar** — a geração automática não considera "
                "particularidades individuais (saúde, preferências, acordos verbais)."
            )

            def _gerar_escala_auto(nomes, mes, ano, padrao, ferias_map, feriados_set):
                """Retorna dict {nome: {data_str: status}}."""
                import calendar as _cal
                n_dias = _cal.monthrange(ano, mes)[1]
                datas = [date(ano, mes, d) for d in range(1, n_dias + 1)]
                resultado = {}
                for idx, nome in enumerate(nomes):
                    dias_func = {}
                    ferias_func = ferias_map.get(nome, set())
                    if padrao == "12x36":
                        # Alterna trabalho/folga por índice par/ímpar
                        for i, dt in enumerate(datas):
                            if str(dt) in ferias_func:
                                dias_func[str(dt)] = "Férias"
                            elif dt in feriados_set:
                                dias_func[str(dt)] = "Feriado"
                            elif (i + idx) % 2 == 0:
                                dias_func[str(dt)] = "Trabalho"
                            else:
                                dias_func[str(dt)] = "Folga"
                    elif padrao == "6x1":
                        # 6 dias trabalho + 1 folga, rotação por índice
                        for i, dt in enumerate(datas):
                            if str(dt) in ferias_func:
                                dias_func[str(dt)] = "Férias"
                            elif dt in feriados_set:
                                dias_func[str(dt)] = "Feriado"
                            elif (i + idx) % 7 == 6:
                                dias_func[str(dt)] = "Folga"
                            else:
                                dias_func[str(dt)] = "Trabalho"
                    else:
                        # 5x2 — Mon-Sat work, Sun folga; feriados = feriado
                        for dt in datas:
                            if str(dt) in ferias_func:
                                dias_func[str(dt)] = "Férias"
                            elif dt in feriados_set:
                                dias_func[str(dt)] = "Feriado"
                            elif dt.weekday() == 6:
                                dias_func[str(dt)] = "Folga"
                            else:
                                dias_func[str(dt)] = "Trabalho"
                    resultado[nome] = dias_func
                return resultado

            _ag_c1, _ag_c2 = st.columns(2)
            _ag_padrao = _ag_c1.selectbox(
                "Padrão de turno",
                ["5x2 (Seg–Sáb)", "6x1 (Seg–Dom)", "12x36"],
                key="auto_esc_padrao",
            )
            _padrao_key = "5x2" if "5x2" in _ag_padrao else ("6x1" if "6x1" in _ag_padrao else "12x36")

            _nomes_todos = df_funcs["nome"].tolist()
            _nomes_sel   = _ag_c2.multiselect(
                "Funcionários", _nomes_todos, default=_nomes_todos, key="auto_esc_nomes", placeholder="Escolha uma ou mais opções"
            )

            if st.button("🤖 Gerar Escala", key="btn_gerar_auto_esc", type="primary"):
                if not _nomes_sel:
                    st.warning("Selecione ao menos um funcionário.")
                else:
                    # Férias aprovadas no mês
                    _ferias_map: dict = {}
                    try:
                        with get_connection() as _conn_ag:
                            _prim = date(ano_f, mes_f, 1)
                            import calendar as _cal2
                            _ult  = date(ano_f, mes_f, _cal2.monthrange(ano_f, mes_f)[1])
                            _rows_f = _conn_ag.execute(
                                "SELECT nome_funcionario, data_inicio, data_fim FROM ferias "
                                "WHERE data_inicio <= ? AND data_fim >= ?",
                                (str(_ult), str(_prim)),
                            ).fetchall()
                            for _r in _rows_f:
                                _nome_f, _di, _df = _r
                                from datetime import timedelta as _td2
                                try:
                                    _d = date.fromisoformat(_di[:10])
                                    _de = date.fromisoformat(_df[:10])
                                    _s: set = _ferias_map.setdefault(_nome_f, set())
                                    while _d <= _de:
                                        _s.add(str(_d))
                                        _d += _td2(days=1)
                                except Exception:
                                    pass
                    except Exception:
                        pass

                    # Feriados do mês
                    _feriados_set: set = set()
                    try:
                        with get_connection() as _conn_fh:
                            _fh_rows = _conn_fh.execute(
                                "SELECT data FROM feriados WHERE strftime('%Y-%m', data)=?",
                                (f"{ano_f}-{mes_f:02d}",),
                            ).fetchall()
                            _feriados_set = {date.fromisoformat(r[0][:10]) for r in _fh_rows}
                    except Exception:
                        if _HOLIDAYS_OK:
                            _feriados_set = {d for d in feriados_br if d.year == ano_f and d.month == mes_f}

                    _resultado = _gerar_escala_auto(
                        _nomes_sel, mes_f, ano_f, _padrao_key, _ferias_map, _feriados_set
                    )
                    st.session_state["_escala_auto_resultado"] = _resultado
                    st.session_state["_escala_auto_mes"]       = mes_f
                    st.session_state["_escala_auto_ano"]       = ano_f

            if "escala_auto_resultado" in st.session_state or "_escala_auto_resultado" in st.session_state:
                _res = st.session_state.get("_escala_auto_resultado", {})
                _m   = st.session_state.get("_escala_auto_mes", mes_f)
                _a   = st.session_state.get("_escala_auto_ano", ano_f)
                if _res:
                    import calendar as _cal3
                    _n_dias = _cal3.monthrange(_a, _m)[1]
                    _datas_str = [str(date(_a, _m, d)) for d in range(1, _n_dias + 1)]
                    _df_auto = pd.DataFrame(index=list(_res.keys()), columns=_datas_str)
                    for _nome, _dias in _res.items():
                        for _dt, _st in _dias.items():
                            if _dt in _df_auto.columns:
                                _df_auto.loc[_nome, _dt] = _st

                    # Simplifica cabeçalhos para dias (1, 2, ...)
                    _df_auto.columns = [int(c.split("-")[2]) for c in _df_auto.columns]
                    _df_auto.index.name = "Funcionário"
                    st.dataframe(_df_auto, width="stretch")

                    st.warning(
                        "⚠️ Esta é uma **sugestão automática**. "
                        "Revise e salve individualmente usando o editor acima, ou:"
                    )
                    if st.button("💾 Salvar esta escala no banco", key="btn_salvar_auto_esc",
                                 type="secondary"):
                        _n_salvos = 0
                        try:
                            with get_connection() as _conn_save:
                                for _nome, _dias in _res.items():
                                    for _dt_str, _status in _dias.items():
                                        _conn_save.execute(
                                            "INSERT OR REPLACE INTO escala "
                                            "(nome, data, status, observacao) VALUES (?,?,?,?)",
                                            (_nome, _dt_str, _status, "Gerado automaticamente"),
                                        )
                                        _n_salvos += 1
                            invalidar("escala")
                            st.success(f"✅ {_n_salvos} registros salvos. Recarregue a página para ver.")
                            del st.session_state["_escala_auto_resultado"]
                            st.rerun()
                        except Exception as _e_sv:
                            st.error(f"Erro ao salvar: {_e_sv}")

    else:
        st.warning("⚠️ Cadastre funcionários primeiro.")