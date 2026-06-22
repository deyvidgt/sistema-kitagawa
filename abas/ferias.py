# -*- coding: utf-8 -*-
import logging
import streamlit as st
import pandas as pd
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta  # ✅ FIX: cálculo de meses correto
try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection
try:
    from utils.cache import get_funcionarios_cached
except ImportError:
    from cache import get_funcionarios_cached
from config import Config  # ✅ FIX: limiar de alertas agora configurável via config.py

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

logger = logging.getLogger(__name__)


def aba_ferias():
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina("Gestão de Férias", icone="🏖️")

    # ✅ FIX: CREATE TABLE removido daqui — a tabela `ferias` já é criada em init_db().
    # Recriar o schema a cada render do Streamlit era desnecessário e adicionava
    # uma transação extra em cada clique/rerun da aba.

    # --- LÓGICA DE NOTIFICAÇÃO DE FÉRIAS PENDENTES ---
    st.subheader("⚠️ Alertas de Período Aquisitivo")

    with get_connection() as conn:
        df_funcs = pd.read_sql(
            "SELECT nome, data_admissao FROM funcionarios "
            "WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO', 'INATIVO')",
            conn,
        )
        df_ferias_reg = pd.read_sql("SELECT nome_funcionario, data_inicio, data_fim FROM ferias", conn)

    if not df_funcs.empty:
        alertas = []
        hoje_dt = date.today()

        for _, func in df_funcs.iterrows():
            try:
                admissao = pd.to_datetime(func["data_admissao"]).date()

                # ✅ FIX: relativedelta calcula meses exatos corretamente em todos os
                # casos de borda (admissão em dezembro, virada de ano, mês 29/30/31).
                # O cálculo manual (diff_anos*12 + diff_meses) podia dar resultado
                # negativo quando o mês da admissão era posterior ao mês atual.
                rd = relativedelta(hoje_dt, admissao)
                total_meses = rd.years * 12 + rd.months

                if total_meses < 12:
                    continue  # ✅ FIX: < 12 — só entra após ao menos 1 período completo

                # Calcula início do período aquisitivo atual
                # Cada período dura 12 meses a partir da admissão
                periodos_completos = max(0, total_meses // 12)  # ✅ FIX: 0 = ainda no 1º período
                try:
                    inicio_periodo_atual = date(
                        admissao.year + periodos_completos,
                        admissao.month,
                        admissao.day,
                    )
                except ValueError:
                    # Dia 29/fev → ajusta para dia 28
                    inicio_periodo_atual = date(
                        admissao.year + periodos_completos,
                        admissao.month,
                        28,
                    )

                # Verifica se já tem férias agendadas/gozadas DENTRO do período aquisitivo atual
                ferias_do_func = df_ferias_reg[
                    df_ferias_reg["nome_funcionario"] == func["nome"]
                ]
                tem_ferias_periodo_atual = False
                if not ferias_do_func.empty:
                    for _, fer in ferias_do_func.iterrows():
                        try:
                            d_ini_fer = pd.to_datetime(fer["data_inicio"]).date()
                            if d_ini_fer >= inicio_periodo_atual:
                                tem_ferias_periodo_atual = True
                                break
                        except Exception:
                            continue

                if not tem_ferias_periodo_atual:
                    meses_no_periodo = total_meses - periodos_completos * 12
                    # ✅ FIX: limiares vindos do Config — configuráveis sem alterar código
                    _lim_vencida = getattr(Config.schedule, "FERIAS_ALERTA_VENCIDA_MESES", 10)
                    status = (
                        "🔴 VENCIDA (Risco de Dobra)"
                        if meses_no_periodo >= _lim_vencida
                        else "🟡 A VENCER"
                    )
                    alertas.append(
                        {
                            "Funcionário": func["nome"],
                            "Admissão": admissao.strftime("%d/%m/%Y"),
                            "Meses de Casa": total_meses,
                            "Início Período Atual": inicio_periodo_atual.strftime("%d/%m/%Y"),
                            "Status": status,
                        }
                    )
            except Exception as e:
                logger.warning(
                    f"Alerta férias — erro ao processar funcionário "
                    f"{func.get('nome', '?')!r}: {e}"
                )
                continue

        if alertas:
            df_alertas = pd.DataFrame(alertas)
            st.dataframe(
                df_alertas.style.apply(
                    lambda x: [
                        (
                            "color: red; font-weight: bold"
                            if "🔴" in str(v)
                            else "color: orange"
                        )
                        for v in x
                    ],
                    axis=1,
                ), use_container_width=True,
                hide_index=True,
            )

            # ── Notificação WhatsApp para o gestor ────────────────────────
            st.markdown("")
            with st.expander("📲 Notificar Gestor via WhatsApp", expanded=False):
                st.caption("Envia um resumo dos alertas de férias para o número do gestor.")
                col_tel, col_btn = st.columns([3, 1])
                tel_gestor = col_tel.text_input(
                    "📱 Telefone do gestor",
                    placeholder="(17) 99999-9999",
                    key="ferias_wa_tel",
                )
                with col_btn:
                    st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
                    _enviar_wa = st.button("📤 Enviar", key="ferias_wa_btn", use_container_width=True, type="primary")

                if _enviar_wa and tel_gestor:
                    import re as _re_wa, urllib.parse as _up
                    _vencidas = [a for a in alertas if "🔴" in a["Status"]]
                    _avencer  = [a for a in alertas if "🟡" in a["Status"]]
                    _linhas   = [f"🏖️ *ALERTA DE FÉRIAS — KITAGAWA*",
                                 f"Data: {date.today().strftime('%d/%m/%Y')}",
                                 ""]
                    if _vencidas:
                        _linhas.append(f"🔴 *VENCIDAS ({len(_vencidas)}):*")
                        for _a in _vencidas[:10]:
                            _linhas.append(f"  • {_a['Funcionário']} ({_a['Meses de Casa']} meses)")
                    if _avencer:
                        _linhas.append(f"\n🟡 *A VENCER ({len(_avencer)}):*")
                        for _a in _avencer[:10]:
                            _linhas.append(f"  • {_a['Funcionário']} ({_a['Meses de Casa']} meses)")
                    _linhas.append("\nFavor agendar as férias com urgência.")
                    _msg = "\n".join(_linhas)
                    _digits = _re_wa.sub(r"\D", "", tel_gestor)
                    if not _digits.startswith("55"):
                        _digits = "55" + _digits
                    _link = f"https://wa.me/{_digits}?text={_up.quote(_msg)}"
                    st.markdown(
                        f"<a href='{_link}' target='_blank'>"
                        f"<button style='background:#25D366;color:#fff;border:none;"
                        f"border-radius:8px;padding:8px 18px;font-size:14px;cursor:pointer'>"
                        f"💬 Abrir WhatsApp</button></a>",
                        unsafe_allow_html=True,
                    )
                    st.caption("Clique no botão acima para abrir o WhatsApp com a mensagem pronta.")
                elif _enviar_wa and not tel_gestor:
                    st.warning("Informe o telefone do gestor.")
        else:
            st.success(
                "✅ Todos os funcionários com direito a férias já possuem agendamentos."
            )

    st.divider()

    # --- 2. Formulário de Agendamento ---
    with st.expander("➕ Agendar Novas Férias", expanded=True):
        with get_connection() as conn:
            df_funcs = pd.read_sql(
                "SELECT nome, data_admissao FROM funcionarios "
                "WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO', 'INATIVO') "
                "ORDER BY nome",
                conn,
            )

        if not df_funcs.empty:
            with st.form("form_nova_ferias"):
                func_sel = st.selectbox("Funcionário", df_funcs["nome"].tolist())

                # ── Fracionamento ─────────────────────────────────────────
                col_tipo, col_per = st.columns([2, 1])
                with col_tipo:
                    tipo_ferias = st.selectbox(
                        "Tipo de férias",
                        ["Integrais (padrão)", "Fracionadas — 1º período",
                         "Fracionadas — 2º período", "Fracionadas — 3º período"],
                        help=(
                            "CLT art. 134 §1º (Reforma Trabalhista): férias podem ser "
                            "divididas em até 3 períodos. O maior deve ter ≥ 14 dias; "
                            "os demais ≥ 5 dias corridos cada."
                        ),
                    )
                with col_per:
                    ciclo_inicio_inp = st.date_input(
                        "Início do ciclo aquisitivo",
                        value=date.today().replace(month=1, day=1),
                        format="DD-MM-YYYY",
                        help="Data de início do período aquisitivo. Obrigatório para fracionadas.",
                        disabled=tipo_ferias == "Integrais (padrão)",
                    )

                c1, c2 = st.columns(2)
                d_ini = c1.date_input("Início das férias", format="DD-MM-YYYY")
                d_fim = c2.date_input("Fim das férias",    format="DD-MM-YYYY")

                obs_ferias = st.text_input(
                    "📝 Observação (opcional)",
                    placeholder="Ex: Férias coletivas, acordo com gestor, etc.",
                )

                if st.form_submit_button("Gravar Férias"):
                    _dias_periodo = (d_fim - d_ini).days + 1
                    _eh_fracionado = tipo_ferias != "Integrais (padrão)"
                    _periodo_num = (
                        1 if "1º" in tipo_ferias else
                        2 if "2º" in tipo_ferias else
                        3 if "3º" in tipo_ferias else 1
                    )
                    _ciclo_str = str(ciclo_inicio_inp) if _eh_fracionado else ""

                    _ok = True
                    if d_ini > d_fim:
                        st.error("❌ A data de início não pode ser maior que a de fim.")
                        _ok = False
                    elif _eh_fracionado and _dias_periodo < 5:
                        st.error("❌ Cada período fracionado deve ter ≥ 5 dias corridos (CLT art. 134 §1º).")
                        _ok = False

                    if _ok and _eh_fracionado and _ciclo_str:
                        try:
                            with get_connection() as _conn_fr:
                                _periodos_ciclo = _conn_fr.execute(
                                    "SELECT data_inicio, data_fim FROM ferias "
                                    "WHERE nome_funcionario = ? AND ciclo_inicio = ?",
                                    (func_sel, _ciclo_str),
                                ).fetchall()
                            _todos = _periodos_ciclo + [(str(d_ini), str(d_fim))]
                            _duracoes = [
                                (pd.to_datetime(f).date() - pd.to_datetime(i).date()).days + 1
                                for i, f in _todos
                            ]
                            if len(_todos) > 3:
                                st.error("❌ Já existem 3 períodos neste ciclo. Limite CLT atingido.")
                                _ok = False
                            elif max(_duracoes) < 14:
                                st.warning(
                                    "⚠️ Nenhum período atingirá 14 dias. "
                                    "A CLT exige que o maior período tenha ≥ 14 dias corridos."
                                )
                        except Exception as _e_val:
                            logger.debug("ferias fracionadas validação: %s", _e_val)

                    if _ok:
                        _sobreposicao = False
                        try:
                            with get_connection() as _conn_chk:
                                _rows = _conn_chk.execute(
                                    "SELECT data_inicio, data_fim FROM ferias "
                                    "WHERE nome_funcionario = ? "
                                    "AND data_inicio <= ? AND data_fim >= ?",
                                    (func_sel, str(d_fim), str(d_ini)),
                                ).fetchall()
                                if _rows:
                                    _sobreposicao = True
                                    _d1, _d2 = _rows[0]
                                    st.error(f"⚠️ Conflita com férias já registradas: {_d1} → {_d2}.")
                        except Exception as _e_sob:
                            logger.warning("ferias sobreposição: %s", _e_sob)

                        if not _sobreposicao:
                            _obs_final = obs_ferias.strip() if obs_ferias else ""
                            if _eh_fracionado:
                                _obs_final = (
                                    f"Fracionada — período {_periodo_num}/3"
                                    + (f" | {_obs_final}" if _obs_final else "")
                                )
                            with get_connection() as conn:
                                cursor = conn.cursor()
                                cursor.execute(
                                    "INSERT INTO ferias "
                                    "(nome_funcionario, data_inicio, data_fim, "
                                    " observacao, periodo_numero, ciclo_inicio) "
                                    "VALUES (?, ?, ?, ?, ?, ?)",
                                    (func_sel, str(d_ini), str(d_fim),
                                     _obs_final, _periodo_num, _ciclo_str),
                                )
                                if _audit:
                                    try:
                                        _audit.registrar_criacao("ferias", 0, {"funcionario": func_sel, "inicio": str(d_ini), "fim": str(d_fim), "dias": _dias_periodo})
                                    except Exception:
                                        pass
                                for i in range((d_fim - d_ini).days + 1):
                                    cursor.execute(
                                        "INSERT INTO escala (nome, data, status) VALUES (?, ?, ?) "
                                        "ON CONFLICT(nome, data) DO UPDATE SET status=excluded.status",
                                        (func_sel, str(d_ini + timedelta(days=i)), "Férias"),
                                    )
                            from utils.cache import invalidar
                            invalidar("ferias", "funcionarios")
                            st.success(
                                f"✅ {_dias_periodo} dias gravados para {func_sel} "
                                f"({'período ' + str(_periodo_num) + '/3' if _eh_fracionado else 'férias integrais'})!"
                            )
                            st.rerun()

        # ── Painel de resumo de ciclos fracionados ────────────────────────
        st.divider()
        st.markdown("##### 📊 Resumo de Ciclos Fracionados")
        try:
            with get_connection() as _conn_res:
                _df_frac = pd.read_sql(
                    "SELECT nome_funcionario, ciclo_inicio, periodo_numero, "
                    "data_inicio, data_fim, "
                    "(julianday(data_fim) - julianday(data_inicio) + 1) AS dias "
                    "FROM ferias WHERE ciclo_inicio != '' AND ciclo_inicio IS NOT NULL "
                    "ORDER BY nome_funcionario, ciclo_inicio, periodo_numero",
                    _conn_res,
                )
            if not _df_frac.empty:
                for (_nome_f, _ciclo_f), _grp in _df_frac.groupby(
                    ["nome_funcionario", "ciclo_inicio"]
                ):
                    _total = int(_grp["dias"].sum())
                    _cor = "#2e7d32" if _total >= 30 else "#e65100"
                    st.markdown(
                        f"**{_nome_f}** — ciclo {_ciclo_f} · "
                        f"<span style='color:{_cor};font-weight:600;'>"
                        f"{_total}/30 dias · {len(_grp)}/3 período(s)</span>",
                        unsafe_allow_html=True,
                    )
                    for _, _pr in _grp.iterrows():
                        st.caption(
                            f"  └ Período {int(_pr['periodo_numero'])}: "
                            f"{_pr['data_inicio']} → {_pr['data_fim']} "
                            f"({int(_pr['dias'])} dias)"
                        )
            else:
                st.caption("Nenhum ciclo fracionado registrado ainda.")
        except Exception as _e_res:
            logger.debug("ferias resumo ciclos: %s", _e_res)

    # 3. Listagem e Exclusão
    st.divider()
    st.subheader("📅 Férias Registadas")

    with get_connection() as conn:
        df_lista = pd.read_sql("SELECT * FROM ferias ORDER BY data_inicio DESC", conn)

    if not df_lista.empty:
        _hoje_f = date.today()
        _col_ff, _col_fs = st.columns([3, 2])
        with _col_ff:
            _nomes_f = ["Todos"] + sorted(df_lista["nome_funcionario"].dropna().unique().tolist())
            _filtro_func_f = st.selectbox("👤 Funcionário", _nomes_f, key="ferias_lista_func")
        with _col_fs:
            _filtro_status_f = st.radio(
                "Período:", ["Todos", "Futuras", "Em andamento", "Passadas"],
                horizontal=True, key="ferias_lista_status",
            )

        if _filtro_func_f != "Todos":
            df_lista = df_lista[df_lista["nome_funcionario"] == _filtro_func_f]
        if _filtro_status_f != "Todos":
            _d_ini_s = pd.to_datetime(df_lista["data_inicio"]).dt.date
            _d_fim_s = pd.to_datetime(df_lista["data_fim"]).dt.date
            if _filtro_status_f == "Futuras":
                df_lista = df_lista[_d_ini_s > _hoje_f]
            elif _filtro_status_f == "Em andamento":
                df_lista = df_lista[(_d_ini_s <= _hoje_f) & (_d_fim_s >= _hoje_f)]
            elif _filtro_status_f == "Passadas":
                df_lista = df_lista[_d_fim_s < _hoje_f]

        st.caption(f"{len(df_lista)} registro(s) encontrado(s)")

    if not df_lista.empty:
        for i, row in df_lista.iterrows():
            col_info, col_btn = st.columns([4, 1])
            _obs = f" — {row['observacao']}" if row.get('observacao') else ""
            # ✅ MEL 6: Calcular e exibir duração em dias ao lado do período
            try:
                _dur = (
                    pd.to_datetime(row["data_fim"]).date()
                    - pd.to_datetime(row["data_inicio"]).date()
                ).days + 1
                _dur_str = f" *({_dur} dias)*"
            except Exception:
                _dur_str = ""
            col_info.write(
                f"**{row['nome_funcionario']}**: {row['data_inicio']} até {row['data_fim']}{_dur_str}{_obs}"
            )

            # Botão de excluir para cada linha
            if col_btn.button("🗑️ Excluir", key=f"del_{row['id']}"):
                # ✅ FIX BUG 11: renomeadas para _d_ini_del/_d_fim_del para evitar shadowing
                # das variáveis d_ini/d_fim do formulário de agendamento acima.
                # st.rerun() permanece FORA do with get_connection() (evita StopException → rollback)
                funcionario_para_limpar = row["nome_funcionario"]
                _d_ini_del = row["data_inicio"]
                _d_fim_del = row["data_fim"]
                with get_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute("DELETE FROM ferias WHERE id = ?", (row["id"],))
                    if _audit:
                        try:
                            _audit.registrar_exclusao("ferias", int(row["id"]), {"funcionario": row["nome_funcionario"], "inicio": row["data_inicio"], "fim": row["data_fim"]})
                        except Exception:
                            pass
                    cursor.execute(
                        """
                        DELETE FROM escala
                        WHERE nome = ?
                        AND data BETWEEN ? AND ?
                        AND status = 'Férias'
                    """,
                        (funcionario_para_limpar, str(_d_ini_del), str(_d_fim_del)),
                    )
                from utils.cache import invalidar
                invalidar("ferias", "funcionarios")
                st.success(
                    f"Férias de {funcionario_para_limpar} removidas com sucesso!"
                )
                st.rerun()

    # ── Painel de Alertas via WhatsApp ────────────────────────────────────────
    st.divider()
    try:
        from utils.alertas_whatsapp import painel_alertas_ferias_whatsapp
        painel_alertas_ferias_whatsapp()
    except Exception as _e_wha:
        logger.debug("ferias: painel_alertas_whatsapp — %s", _e_wha)
