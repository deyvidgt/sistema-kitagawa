# -*- coding: utf-8 -*-
import logging
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf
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

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils.documentos_rh import (TESTEMUNHAS_COLETIVAS, aviso_ferias, comunicado_ferias_coletivas,
                                     recibo_ferias, termo_abono_pecuniario)
except ImportError:
    from documentos_rh import (TESTEMUNHAS_COLETIVAS, aviso_ferias, comunicado_ferias_coletivas,
                               recibo_ferias, termo_abono_pecuniario)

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
                ), width="stretch",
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
                    _enviar_wa = st.button("📤 Enviar", key="ferias_wa_btn", width="stretch", type="primary")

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

                abono_dias = st.number_input(
                    "💰 Dias vendidos (abono pecuniário)", min_value=0, max_value=10, value=0, step=1,
                    help=(
                        "CLT art. 143: o funcionário pode converter 1/3 das férias em dinheiro "
                        "(ex.: 20 dias de descanso + 10 vendidos). O pedido é dele, feito até "
                        "15 dias antes do fim do período aquisitivo."
                    ),
                )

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
                    elif abono_dias * 2 > _dias_periodo:
                        st.error(
                            f"❌ Só dá para vender até 1/3 das férias (CLT art. 143): com {_dias_periodo} "
                            f"dias de descanso, no máximo {_dias_periodo // 2} dias vendidos."
                        )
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
                                    " observacao, periodo_numero, ciclo_inicio, abono_dias) "
                                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                                    (func_sel, str(d_ini), str(d_fim),
                                     _obs_final, _periodo_num, _ciclo_str, int(abono_dias)),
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
                                f"({'período ' + str(_periodo_num) + '/3' if _eh_fracionado else 'férias integrais'})"
                                + (f" + {int(abono_dias)} dias vendidos" if abono_dias else "") + "!"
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

    _secao_ferias_coletivas()

    # 3. Listagem: editar, aviso/recibo e excluir (com confirmação)
    st.divider()
    st.subheader("📅 Férias Registradas")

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
            col_info, col_ed, col_doc, col_btn = st.columns([5, 1, 1, 1])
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
            _ab = int(row.get("abono_dias") or 0)
            if _ab:
                _dur_str += f" *+ {_ab} vendidos*"
            col_info.write(
                f"**{row['nome_funcionario']}**: {row['data_inicio']} até {row['data_fim']}{_dur_str}{_obs}"
            )

            _fid = int(row["id"])
            for _col, _acao, _rot, _ajuda in ((col_ed, "editar", "✏️", "Editar período"),
                                              (col_doc, "docs", "📄", "Aviso e recibo de férias"),
                                              (col_btn, "excluir", "🗑️", "Excluir")):
                if _col.button(_rot, key=f"ferias_{_acao}_{_fid}", help=_ajuda, width="stretch"):
                    _atual = st.session_state.get("_ferias_acao")
                    st.session_state["_ferias_acao"] = None if _atual == (_acao, _fid) else (_acao, _fid)
                    st.rerun()

            if st.session_state.get("_ferias_acao") == ("excluir", _fid):
                with st.container(border=True):
                    st.warning("⚠️ Esta ação é permanente e não pode ser desfeita. "
                               "Os dias de férias saem também da escala.")
                    _conf = st.checkbox("Confirmar exclusão destas férias", key=f"ferias_del_conf_{_fid}")
                    if st.button("🗑️ Remover", key=f"ferias_del_btn_{_fid}", type="secondary",
                                 disabled=not _conf):
                        try:
                            excluir_ferias(_fid)
                        except Exception as _e_del:
                            _exibir_erro(_e_del, ctx="excluir as férias")
                        else:
                            st.session_state["_ferias_acao"] = None
                            st.rerun()

            elif st.session_state.get("_ferias_acao") == ("editar", _fid):
                with st.container(border=True):
                    _c1, _c2 = st.columns(2)
                    _novo_ini = _c1.date_input("Início", value=pd.to_datetime(row["data_inicio"]).date(),
                                               format="DD/MM/YYYY", key=f"ferias_ed_ini_{_fid}")
                    _novo_fim = _c2.date_input("Fim", value=pd.to_datetime(row["data_fim"]).date(),
                                               format="DD/MM/YYYY", key=f"ferias_ed_fim_{_fid}")
                    _nova_obs = st.text_input("Observação", value=row.get("observacao") or "",
                                              key=f"ferias_ed_obs_{_fid}")
                    if st.button("💾 Salvar alteração", key=f"ferias_ed_btn_{_fid}", type="primary"):
                        try:
                            editar_ferias(_fid, _novo_ini, _novo_fim, _nova_obs)
                        except ValueError as _e_ed:
                            st.error(f"❌ {_e_ed}")
                        except Exception as _e_ed:
                            _exibir_erro(_e_ed, ctx="salvar as férias")
                        else:
                            st.session_state["_ferias_acao"] = None
                            st.rerun()

            elif st.session_state.get("_ferias_acao") == ("docs", _fid):
                with st.container(border=True):
                    st.caption("O **aviso** deve ser entregue com 30 dias de antecedência (CLT art. 135); "
                               "o **recibo**, assinado no pagamento, até 2 dias antes do início (art. 145)."
                               + (" O **termo de venda** é o pedido do funcionário para vender os dias "
                                  "(art. 143): ele assina e a empresa guarda." if _ab else ""))
                    _d1, _d2, *_d3 = st.columns(3 if _ab else 2)
                    _base = "".join(c if c.isalnum() else "_" for c in row["nome_funcionario"]).strip("_")
                    try:
                        _aviso = aviso_ferias(row["nome_funcionario"], row["data_inicio"], row["data_fim"],
                                              row.get("ciclo_inicio"), abono_dias=_ab)
                        _d1.download_button(
                            "⬇️ Aviso de férias (PDF)", data=_aviso,
                            file_name=f"aviso_ferias_{_base}_{row['data_inicio']}.pdf",
                            mime="application/pdf", key=f"ferias_aviso_{_fid}", width="stretch")
                        with _d1:
                            botao_imprimir_pdf(_aviso)
                        _recibo = recibo_ferias(row["nome_funcionario"], row["data_inicio"], row["data_fim"],
                                                row.get("ciclo_inicio"), abono_dias=_ab)
                        if _recibo:
                            _d2.download_button(
                                "⬇️ Recibo de férias (PDF)", data=_recibo,
                                file_name=f"recibo_ferias_{_base}_{row['data_inicio']}.pdf",
                                mime="application/pdf", key=f"ferias_recibo_{_fid}", width="stretch")
                            with _d2:
                                botao_imprimir_pdf(_recibo)
                        else:
                            _d2.info("Recibo indisponível: cadastre o salário-base do funcionário.")
                        _termo = None
                        if _ab:
                            _termo = termo_abono_pecuniario(row["nome_funcionario"], row["data_inicio"],
                                                            row["data_fim"], _ab, row.get("ciclo_inicio"))
                            _d3[0].download_button(
                                "⬇️ Termo de venda de férias (PDF)", data=_termo,
                                file_name=f"termo_venda_ferias_{_base}_{row['data_inicio']}.pdf",
                                mime="application/pdf", key=f"ferias_termo_{_fid}", width="stretch")
                            with _d3[0]:
                                botao_imprimir_pdf(_termo)
                        try:
                            from utils.email_envio import botao_enviar as _enviar_email
                        except ImportError:
                            from email_envio import botao_enviar as _enviar_email
                        _anexos = [(f"aviso_ferias_{_base}.pdf", _aviso, "application/pdf")]
                        if _recibo:
                            _anexos.append((f"recibo_ferias_{_base}.pdf", _recibo, "application/pdf"))
                        if _termo:
                            _anexos.append((f"termo_venda_ferias_{_base}.pdf", _termo, "application/pdf"))
                        _enviar_email(
                            row["nome_funcionario"], "Aviso de férias",
                            f"Olá, {row['nome_funcionario']}.\n\nSegue o aviso de férias de "
                            f"{row['data_inicio']} a {row['data_fim']}"
                            + (", o recibo" if _recibo else "")
                            + (" e o termo de venda de férias" if _termo else "")
                            + ".\nPor favor, confira e assine.\n\nRH",
                            _anexos, chave=f"ferias_email_{_fid}")
                    except Exception as _e_doc:
                        _exibir_erro(_e_doc, ctx="gerar o documento de férias")

    # ── Painel de Alertas via WhatsApp ────────────────────────────────────────
    st.divider()
    try:
        from utils.alertas_whatsapp import painel_alertas_ferias_whatsapp
        painel_alertas_ferias_whatsapp()
    except Exception as _e_wha:
        logger.debug("ferias: painel_alertas_whatsapp — %s", _e_wha)


def _secao_ferias_coletivas() -> None:
    with st.expander("👥 Férias Coletivas (CLT art. 139)", expanded=False):
        st.caption(
            "Lança o mesmo período para vários funcionários de uma vez: até 2 períodos por ano, "
            "cada um com 10 dias ou mais. Comunique o Ministério do Trabalho e o sindicato com "
            "15 dias de antecedência (art. 139 §§2º e 3º). Quem tem menos de 12 meses de casa "
            "goza férias proporcionais e começa um novo período aquisitivo (art. 140)."
        )
        with get_connection() as conn:
            df_col = pd.read_sql(
                "SELECT nome, COALESCE(equipe, '') AS equipe FROM funcionarios "
                "WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO', 'INATIVO') "
                "ORDER BY nome",
                conn,
            )
        if df_col.empty:
            st.info("Nenhum funcionário ativo.")
            return
        equipes = sorted(e for e in df_col["equipe"].unique() if e)
        equipe = st.selectbox("Equipe", ["Todas"] + equipes, key="ferias_col_equipe",
                              help="Preenche a lista abaixo com a equipe escolhida.")
        sugeridos = (df_col["nome"] if equipe == "Todas"
                     else df_col.loc[df_col["equipe"] == equipe, "nome"]).tolist()
        with st.form("form_ferias_coletivas"):
            nomes = st.multiselect("Funcionários", df_col["nome"].tolist(), default=sugeridos,
                                   key=f"ferias_col_nomes_{equipe}")
            c1, c2 = st.columns(2)
            d_ini = c1.date_input("Início", format="DD/MM/YYYY", key="ferias_col_ini")
            d_fim = c2.date_input("Fim", format="DD/MM/YYYY", key="ferias_col_fim")
            obs = st.text_input("📝 Observação (opcional)", placeholder="Ex: Entressafra", key="ferias_col_obs")
            enviar = st.form_submit_button("Gravar férias coletivas", type="primary", key="ferias_col_gravar")
        if enviar and not nomes:
            st.warning("Escolha ao menos um funcionário.")
        elif enviar:
            try:
                gravados, pulados = lancar_ferias_coletivas(nomes, d_ini, d_fim, obs)
            except ValueError as e:
                st.error(f"❌ {e}")
            except Exception as e:
                _exibir_erro(e, ctx="gravar as férias coletivas")
            else:
                if gravados:
                    st.success(f"✅ Férias coletivas gravadas para {len(gravados)} funcionário(s). "
                               "Gere o comunicado abaixo para assinatura.")
                if pulados:
                    st.warning("Ficaram de fora:\n\n"
                               + "\n".join(f"- **{n}**: {m}" for n, m in pulados.items()))

        st.markdown("**📄 Comunicado para assinatura**")
        periodos = periodos_ferias_coletivas()
        if not periodos:
            st.caption("Nenhuma férias coletiva lançada ainda.")
            return
        rotulos = [f"{p['inicio']} a {p['fim']} — {len(p['nomes'])} funcionário(s)" for p in periodos]
        escolha = st.selectbox("Período", range(len(periodos)), format_func=lambda i: rotulos[i],
                               key="ferias_col_periodo")
        p = periodos[escolha]
        st.caption(f"Lista de ciência dos funcionários, assinatura do empregador e de "
                   f"{TESTEMUNHAS_COLETIVAS} testemunhas.")
        try:
            pdf = comunicado_ferias_coletivas(p["nomes"], p["inicio"], p["fim"], p["observacao"])
            st.download_button(
                "⬇️ Gerar comunicado de férias coletivas (PDF)", data=pdf,
                file_name=f"comunicado_ferias_coletivas_{p['inicio']}.pdf",
                mime="application/pdf", key="ferias_col_pdf", width="stretch")
            botao_imprimir_pdf(pdf)
        except Exception as e:
            _exibir_erro(e, ctx="gerar o comunicado de férias coletivas")


def periodos_ferias_coletivas() -> list[dict]:
    """Férias coletivas lançadas, agrupadas por período (mais recente primeiro):
    [{inicio, fim, observacao, nomes}]."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT data_inicio, data_fim, nome_funcionario, COALESCE(observacao, '') FROM ferias "
            "WHERE coletiva = 1 ORDER BY data_inicio DESC, data_fim, nome_funcionario"
        ).fetchall()
    periodos: dict[tuple, dict] = {}
    for ini, fim, nome, obs in rows:
        p = periodos.setdefault((ini, fim), {"inicio": ini, "fim": fim, "nomes": [],
                                             "observacao": obs.removeprefix("Férias coletivas").lstrip(" |")})
        p["nomes"].append(nome)
    return list(periodos.values())


def lancar_ferias_coletivas(nomes: list[str], inicio: date, fim: date,
                            observacao: str = "") -> tuple[list[str], dict[str, str]]:
    """Grava o mesmo período para vários funcionários (CLT art. 139), com a escala junto.
    Devolve (gravados, {nome: motivo}) — quem já tem férias no período ou já teve 2 coletivas
    no ano fica de fora. Levanta ValueError se o período for inválido."""
    if fim < inicio:
        raise ValueError("O fim das férias é antes do início.")
    if (fim - inicio).days + 1 < 10:
        raise ValueError("Cada período de férias coletivas deve ter pelo menos 10 dias corridos "
                         "(CLT art. 139 §1º).")
    obs = "Férias coletivas" + (f" | {observacao.strip()}" if observacao.strip() else "")
    gravados: list[str] = []
    pulados: dict[str, str] = {}
    with get_connection() as conn:
        for nome in nomes:
            conflito = conn.execute(
                "SELECT data_inicio, data_fim FROM ferias WHERE nome_funcionario = ? "
                "AND data_inicio <= ? AND data_fim >= ? LIMIT 1",
                (nome, str(fim), str(inicio)),
            ).fetchone()
            if conflito:
                pulados[nome] = f"já tem férias de {conflito[0]} a {conflito[1]}"
                continue
            n_coletivas = conn.execute(
                "SELECT COUNT(*) FROM ferias WHERE nome_funcionario = ? AND coletiva = 1 "
                "AND substr(data_inicio, 1, 4) = ?",
                (nome, str(inicio.year)),
            ).fetchone()[0]
            if n_coletivas >= 2:
                pulados[nome] = f"já teve 2 férias coletivas em {inicio.year} (limite do art. 139 §1º)"
                continue
            conn.execute(
                "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim, observacao, coletiva) "
                "VALUES (?, ?, ?, ?, 1)",
                (nome, str(inicio), str(fim), obs),
            )
            for i in range((fim - inicio).days + 1):
                conn.execute(
                    "INSERT INTO escala (nome, data, status) VALUES (?, ?, ?) "
                    "ON CONFLICT(nome, data) DO UPDATE SET status=excluded.status",
                    (nome, str(inicio + timedelta(days=i)), "Férias"),
                )
            gravados.append(nome)
    if gravados:
        if _audit:
            try:
                _audit.registrar_criacao("ferias", 0, {"coletivas": gravados, "inicio": str(inicio),
                                                       "fim": str(fim)})
            except Exception:
                pass
        _invalidar_ferias()
    return gravados, pulados


def excluir_ferias(ferias_id: int) -> None:
    """Remove o registro de férias e os dias 'Férias' dele na escala."""
    with get_connection() as conn:
        row = conn.execute("SELECT nome_funcionario, data_inicio, data_fim FROM ferias WHERE id = ?",
                           (int(ferias_id),)).fetchone()
        if not row:
            return
        conn.execute("DELETE FROM ferias WHERE id = ?", (int(ferias_id),))
        conn.execute("DELETE FROM escala WHERE nome = ? AND data BETWEEN ? AND ? AND status = 'Férias'",
                     (row[0], str(row[1]), str(row[2])))
    if _audit:
        try:
            _audit.registrar_exclusao("ferias", int(ferias_id),
                                      {"funcionario": row[0], "inicio": row[1], "fim": row[2]})
        except Exception:
            pass
    _invalidar_ferias()


def editar_ferias(ferias_id: int, inicio: date, fim: date, observacao: str = "") -> None:
    """Muda o período (e a escala junto). Levanta ValueError se o período for inválido ou
    conflitar com outras férias do mesmo funcionário."""
    if fim < inicio:
        raise ValueError("O fim das férias é antes do início.")
    with get_connection() as conn:
        row = conn.execute("SELECT nome_funcionario, data_inicio, data_fim FROM ferias WHERE id = ?",
                           (int(ferias_id),)).fetchone()
        if not row:
            raise ValueError("Registro de férias não encontrado.")
        nome = row[0]
        conflito = conn.execute(
            "SELECT data_inicio, data_fim FROM ferias WHERE nome_funcionario = ? AND id != ? "
            "AND data_inicio <= ? AND data_fim >= ? LIMIT 1",
            (nome, int(ferias_id), str(fim), str(inicio)),
        ).fetchone()
        if conflito:
            raise ValueError(f"Conflita com férias já registradas: {conflito[0]} → {conflito[1]}.")
        conn.execute("UPDATE ferias SET data_inicio = ?, data_fim = ?, observacao = ? WHERE id = ?",
                     (str(inicio), str(fim), observacao.strip(), int(ferias_id)))
        conn.execute("DELETE FROM escala WHERE nome = ? AND data BETWEEN ? AND ? AND status = 'Férias'",
                     (nome, str(row[1]), str(row[2])))
        for i in range((fim - inicio).days + 1):
            conn.execute(
                "INSERT INTO escala (nome, data, status) VALUES (?, ?, ?) "
                "ON CONFLICT(nome, data) DO UPDATE SET status=excluded.status",
                (nome, str(inicio + timedelta(days=i)), "Férias"),
            )
    if _audit:
        try:
            _audit.registrar_edicao("ferias", int(ferias_id),
                                    {"inicio": row[1], "fim": row[2]},
                                    {"inicio": str(inicio), "fim": str(fim)})
        except Exception:
            pass
    _invalidar_ferias()


def _invalidar_ferias() -> None:
    try:
        from utils.cache import invalidar
    except ImportError:
        from cache import invalidar
    invalidar("ferias", "escala", "funcionarios")
