# -*- coding: utf-8 -*-
"""
utils/ocorrencias_ui.py
========================
Camada de UI para Ocorrencias Disciplinares.

Extraido de ocorrencias.py para reducir o tempo de carga inicial.
A funcao publica aba_ocorrencias() e reexportada via facade em ocorrencias.py.
"""
from __future__ import annotations

import io
import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf
try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

from utils.db import get_connection
from utils.cache import get_funcionarios_cached, invalidar
from utils.formatadores import formatar_data, MESES_PT
from utils.download_utils import download_button as _st_download_button
from utils.decimo_pdf import _pdf_safe

# Importa constantes, helpers de banco e funções PDF dos submódulos
from utils.ocorrencias_db import (
    TIPOS_OCORRENCIA, GRAVIDADES, TIPOS_ADVERTENCIA, LIMITE_ALERTA,
    _criar_tabela, _criar_tabela_boletinhos,
    _listar_funcionarios_ativos, _listar_todos_funcionarios,
    _contagem_advertencias, _icone_tipo, _df_to_excel,
    registrar_edicao, obter_historico_edicoes,
)
from utils.ocorrencias_pdf import (
    gerar_termo_advertencia, gerar_boletinho_pdf,
    _fmt_data_br, _sp_b,
)
from utils.tooltips import tip

logger = logging.getLogger(__name__)
def _secao_boletinho() -> None:
    """
    Aba de registro e geração do Boletinho de Ocorrência —
    formulário fiel ao documento físico com campos: setor, local,
    equipamento, frota, km, histórico, testemunhas, chefia imediata.
    """
    st.subheader("📋 Boletinho de Ocorrência de Acidente")
    st.caption(
        "Preencha os dados abaixo para registrar o acidente e gerar o PDF do boletinho, "
        "fiel ao formulário físico utilizado na empresa."
    )

    funcionarios = _listar_funcionarios_ativos()

    with st.form("form_boletinho", clear_on_submit=False):
        # ── Linha 1: Data / Horário ──────────────────────────────────────────
        c1, c2 = st.columns([3, 1])
        with c1:
            data_b = st.date_input("📅 Data do Acidente *", value=date.today(), key="bolt_data", format="DD/MM/YYYY")
        with c2:
            horario_b = st.text_input("⏰ Horário", max_chars=10, key="bolt_hora",
                                      placeholder="Ex: 14:30")

        # ── Linha 2: Setor / Local ────────────────────────────────────────────
        c3, c4 = st.columns(2)
        with c3:
            setor_b = st.text_input("🏭 Setor", max_chars=80, key="bolt_setor")
        with c4:
            local_b = st.text_input("📍 Local", max_chars=80, key="bolt_local",
                                    placeholder="Ex: Pátio, via pública, armazém...")

        # ── Linha 3: Equipamento ──────────────────────────────────────────────
        equip_b = st.text_input(
            "🚜 Equipamento", max_chars=100, key="bolt_equip",
            placeholder="Descrição do equipamento/veículo envolvido",
        )

        # ── Linha 4: Funcionário responsável pelo equipamento ─────────────────
        func_resp_b = st.text_input(
            "👷 Funcionário responsável pelo equipamento", max_chars=100, key="bolt_func_resp",
            placeholder="Nome do operador habitual do equipamento",
        )

        # ── Linha 5: Funcionário causador ─────────────────────────────────────
        st.markdown("**👤 Funcionário causador do acidente**")
        ca1, ca2, ca3 = st.columns([3, 2, 2])
        with ca1:
            if funcionarios:
                opcoes_causador = ["(digitar manualmente)"] + funcionarios
                func_causador_sel = st.selectbox("Selecionar da lista", opcoes_causador, key="bolt_causador_sel")
            else:
                func_causador_sel = "(digitar manualmente)"
            nome_causador_b = st.text_input(
                "Nome *", max_chars=100, key="bolt_nome_causador",
                value=func_causador_sel if func_causador_sel != "(digitar manualmente)" else "",
                placeholder="Nome completo",
            )
        with ca2:
            matricula_b = st.text_input("Matrícula", max_chars=30, key="bolt_matricula")
        with ca3:
            funcao_b = st.text_input("Função", max_chars=60, key="bolt_funcao",
                                     placeholder="Cargo/função do colaborador")

        # ── Linha 6: Dados do Equipamento ─────────────────────────────────────
        st.markdown("**🚗 Dados do equipamento**")
        de1, de2 = st.columns(2)
        frota_b = de1.text_input("Frota / Placa", max_chars=30, key="bolt_frota")
        km_b    = de2.text_input("Quilometragem (KM)", max_chars=20, key="bolt_km")

        # ── Histórico do acidente ──────────────────────────────────────────────
        historico_b = st.text_area(
            "📝 Histórico do Acidente *", max_chars=2000, key="bolt_historico",
            height=130,
            placeholder="Descreva detalhadamente como ocorreu o acidente: sequência de eventos, "
                        "condições do local, ações do colaborador, consequências...",
        )

        # ── Testemunhas ────────────────────────────────────────────────────────
        st.markdown("**👥 Testemunhas**")
        t1, t2 = st.columns(2)
        test1_b = t1.text_input("Nome da 1ª testemunha", max_chars=100, key="bolt_test1")
        test2_b = t2.text_input("Nome da 2ª testemunha", max_chars=100, key="bolt_test2")

        # ── Chefia / Responsável ───────────────────────────────────────────────
        ch1, ch2 = st.columns(2)
        chefia_b    = ch1.text_input("👔 Chefia Imediata", max_chars=100, key="bolt_chefia",
                                     placeholder="Nome do supervisor imediato")
        resp_desc_b = ch2.text_input(
            "✍️ Responsável pela descrição do boletim", max_chars=100,
            key="bolt_resp_desc", placeholder="Quem preencheu este boletim",
        )

        sub = st.form_submit_button(
            "💾 Salvar e Gerar PDF do Boletinho",
            type="primary", width="stretch",
        )

    # ── Processamento fora do form ─────────────────────────────────────────────
    if sub:
        if not nome_causador_b.strip() and not historico_b.strip():
            st.error("❌ Preencha ao menos o nome do causador e o histórico do acidente.")
        else:
            dados_bolt = {
                "data":              str(data_b),
                "horario":           horario_b.strip(),
                "setor":             setor_b.strip(),
                "local":             local_b.strip(),
                "equipamento":       equip_b.strip(),
                "func_responsavel_equip": func_resp_b.strip(),
                "nome_causador":     nome_causador_b.strip(),
                "matricula":         matricula_b.strip(),
                "funcao":            funcao_b.strip(),
                "frota":             frota_b.strip(),
                "km":                km_b.strip(),
                "historico":         historico_b.strip(),
                "testemunha1":       test1_b.strip(),
                "testemunha2":       test2_b.strip(),
                "chefia":            chefia_b.strip(),
                "resp_descricao":    resp_desc_b.strip(),
            }

            try:
                with get_connection() as conn:
                    conn.execute(
                        """
                        INSERT INTO boletinhos_acidente
                        (data_ocorrencia, horario, setor, local, equipamento,
                         func_responsavel, nome_causador, matricula, funcao,
                         frota, km, historico, testemunha1, testemunha2,
                         chefia, resp_descricao)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            dados_bolt["data"], dados_bolt["horario"],
                            dados_bolt["setor"], dados_bolt["local"],
                            dados_bolt["equipamento"], dados_bolt["func_responsavel_equip"],
                            dados_bolt["nome_causador"], dados_bolt["matricula"],
                            dados_bolt["funcao"], dados_bolt["frota"], dados_bolt["km"],
                            dados_bolt["historico"], dados_bolt["testemunha1"],
                            dados_bolt["testemunha2"], dados_bolt["chefia"],
                            dados_bolt["resp_descricao"],
                        ),
                    )
                invalidar("atestados")
                st.success(
                    f"✅ Boletinho registrado — **{nome_causador_b.strip() or 'N/I'}** "
                    f"em {_fmt_data_br(str(data_b))}."
                )

                # Gera PDF imediatamente
                pdf_bytes = gerar_boletinho_pdf(dados_bolt)
                fname = f"boletinho_{(nome_causador_b or 'acidente').replace(' ','_')}_{date.today()}.pdf"
                _st_download_button(
                    "📄 Baixar Boletinho de Ocorrência (PDF)",
                    data=pdf_bytes,
                    file_name=fname,
                    mime="application/pdf",
                    type="primary", width="stretch",
                )
                botao_imprimir_pdf(pdf_bytes)
                st.info("💡 O PDF já está disponível acima. Após o download, o formulário pode ser limpo.")

            except Exception as ex:
                st.error(f"❌ Erro ao salvar: {ex}")
                logger.exception("boletinho: %s", ex)

    # ── Histórico de boletinhos ────────────────────────────────────────────────
    st.divider()
    st.markdown("**📁 Boletinhos registrados**")
    try:
        with get_connection() as conn:
            df_bolt = pd.read_sql(
                """
                SELECT id, data_ocorrencia, horario, nome_causador,
                       setor, equipamento, frota, chefia, created_at
                FROM boletinhos_acidente
                ORDER BY data_ocorrencia DESC
                LIMIT 50
                """,
                conn,
            )
    except Exception:
        df_bolt = pd.DataFrame()

    if df_bolt.empty:
        st.info("Nenhum boletinho registrado ainda.")
    else:
        df_bolt["data_ocorrencia"] = df_bolt["data_ocorrencia"].apply(_fmt_data_br)
        st.dataframe(
            df_bolt[["data_ocorrencia","horario","nome_causador","setor","equipamento","frota","chefia"]].rename(
                columns={
                    "data_ocorrencia": "Data", "horario": "Horário",
                    "nome_causador": "Causador", "setor": "Setor",
                    "equipamento": "Equipamento", "frota": "Frota",
                    "chefia": "Chefia",
                }
            ), width="stretch", hide_index=True,
        )

        # Re-gerar PDF de boletinho já salvo
        st.markdown("**🔄 Re-gerar PDF de boletinho salvo**")
        sel_id = st.selectbox(
            "Selecione o registro",
            df_bolt["id"].tolist(),
            format_func=lambda i: f"#{i} — {df_bolt[df_bolt['id']==i]['data_ocorrencia'].values[0]} "
                                  f"| {df_bolt[df_bolt['id']==i]['nome_causador'].values[0]}",
            key="bolt_regen_sel",
        )
        _chave_bolt = f"_pdf_bolt_{sel_id}"
        if st.button("📄 Gerar PDF do boletinho selecionado", key="bolt_regen_btn"):
            try:
                with get_connection() as conn:
                    row = conn.execute(
                        "SELECT * FROM boletinhos_acidente WHERE id=?", (sel_id,)
                    ).fetchone()
                    cols = [d[0] for d in conn.execute(
                        "SELECT * FROM boletinhos_acidente WHERE id=?", (sel_id,)
                    ).description]
                if row:
                    rd = dict(zip(cols, row))
                    dados_r = {
                        "data": rd.get("data_ocorrencia", ""),
                        "horario": rd.get("horario", ""),
                        "setor": rd.get("setor", ""),
                        "local": rd.get("local", ""),
                        "equipamento": rd.get("equipamento", ""),
                        "func_responsavel_equip": rd.get("func_responsavel", ""),
                        "nome_causador": rd.get("nome_causador", ""),
                        "matricula": rd.get("matricula", ""),
                        "funcao": rd.get("funcao", ""),
                        "frota": rd.get("frota", ""),
                        "km": rd.get("km", ""),
                        "historico": rd.get("historico", ""),
                        "testemunha1": rd.get("testemunha1", ""),
                        "testemunha2": rd.get("testemunha2", ""),
                        "chefia": rd.get("chefia", ""),
                        "resp_descricao": rd.get("resp_descricao", ""),
                    }
                    st.session_state[_chave_bolt] = (gerar_boletinho_pdf(dados_r), sel_id)
            except Exception as ex_r:
                st.error(f"Erro: {ex_r}")
        if _chave_bolt in st.session_state:
            _pdf_b, _id_b = st.session_state[_chave_bolt]
            _st_download_button(
                "📄 Baixar PDF",
                data=_pdf_b,
                file_name=f"boletinho_{_id_b}_{date.today()}.pdf",
                mime="application/pdf",
                key="bolt_regen_dl",
            )
            botao_imprimir_pdf(_pdf_b)


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 1 — REGISTRAR NOVA OCORRÊNCIA
# ─────────────────────────────────────────────────────────────────────────────

def _secao_nova_ocorrencia() -> None:
    st.subheader("➕ Registrar Nova Ocorrência")

    funcionarios = _listar_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo cadastrado.")
        return


    # Funcionário e botão da ficha FORA do form (dentro do form a troca só chega ao código no envio)
    _col_func, _col_ficha = st.columns([3, 2])
    with _col_func:
        _kfa_oc = st.session_state.get("kitagawa_func_ativo")
        _idx_oc = funcionarios.index(_kfa_oc) if _kfa_oc and _kfa_oc in funcionarios else 0
        nome_sel   = st.selectbox(
            "👤 Funcionário", funcionarios, index=_idx_oc, key="oc_func",
            help="Selecione o colaborador a que se refere a ocorrência.",
        )
        if nome_sel:
            st.session_state["kitagawa_func_ativo"] = nome_sel
    with _col_ficha:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if nome_sel and st.button(f"📁 Ver ficha de {nome_sel}", key="ficha_btn_oc",
                                  type="secondary", width="stretch"):
            st.session_state["_navegar_para_aba"] = "Ficha do Funcionário"
            st.rerun()

    # Descrição fora do form: a classificação por IA precisa ler o texto antes de salvar
    if st.session_state.pop("_oc_limpar_desc", False):
        st.session_state["oc_desc"] = ""
        st.session_state.pop("_nlp_oc_desc", None)
    descricao = st.text_area(
        "📝 Descrição dos fatos *",
        max_chars=1000, key="oc_desc", height=110,
        placeholder="Descreva objetivamente o ocorrido: data, local, comportamento observado...",
        help="Seja objetivo e específico. Evite julgamentos. Ex: 'Em dd/mm/aaaa, às HH:MM, o colaborador...'",
    )
    try:
        from utils.ocorrencias_nlp import widget_classificar_ocorrencia, tipo_para_tela
    except ImportError:
        from ocorrencias_nlp import widget_classificar_ocorrencia, tipo_para_tela
    _sugestao = widget_classificar_ocorrencia("oc_desc")
    if _sugestao:
        _tipo_sug = tipo_para_tela(_sugestao, descricao)
        if st.button(f"✅ Usar sugestão: {_tipo_sug}", key="oc_usar_sugestao",
                     help="Preenche o tipo e, se estiver vazia, a providência com a ação recomendada."):
            st.session_state["oc_tipo"] = _tipo_sug
            if not (st.session_state.get("oc_prov") or "").strip():
                st.session_state["oc_prov"] = _sugestao.get("acao_recomendada", "")[:500]
            st.rerun()

    with st.form("form_nova_ocorrencia", clear_on_submit=True):
        col1, col2 = st.columns(2)

        with col1:
            tipo_sel   = st.selectbox(
                "📋 Tipo de Ocorrência", TIPOS_OCORRENCIA, key="oc_tipo",
                help="Advertência Verbal/Escrita = registro formal. 3 advertências escritas podem embasar justa causa (CLT art. 482 'h'). Suspensão = afastamento sem remuneração (máx. 30 dias).",
            )
            data_oc    = st.date_input(
                "📅 Data da Ocorrência", value=date.today(), key="oc_data",
                help="Data em que o fato ocorreu (não a data do registro).", format="DD/MM/YYYY")
            dias_susp  = st.number_input(
                "⏸️ Dias de Suspensão (se aplicável)", min_value=0, max_value=30,
                value=0, step=1, key="oc_dias_susp",
                help="Preencha apenas para ocorrências do tipo 'Suspensão'.",
            )
            ciencia = st.checkbox(
                "✅ Funcionário assinou ciência do documento",
                key="oc_ciencia",
                help="Marque se o colaborador assinou o termo. "
                     "Se recusou, deixe desmarcado e registre testemunhas.",
            )

        with col2:
            responsavel  = st.text_input(
                "👔 Responsável pelo registro", max_chars=100, key="oc_resp",
                placeholder="Nome do gestor ou RH",
                help="Nome de quem aplica ou registra a ocorrência. Fica no documento gerado.",
            )
            artigo_violado = st.text_input(
                "⚖️ Artigo / dispositivo violado (opcional)", max_chars=200, key="oc_artigo",
                placeholder="Ex.: CLT art. 482, alínea b — Regulamento Interno §12",
                help="Indique o fundamento legal ou normativo. Obrigatório para suspensões e pré-justa causa.",
            )
            testemunhas  = st.text_input(
                "👥 Testemunhas (opcional)", max_chars=200, key="oc_test",
                placeholder="Nomes separados por vírgula",
                help="Importante quando o colaborador se recusa a assinar. Duas testemunhas têm validade jurídica equivalente à assinatura.",
            )
            providencia  = st.text_area(
                "📌 Providência / Orientação dada", max_chars=500,
                key="oc_prov", height=80,
                placeholder="O que foi acordado ou determinado...",
                help="Registre o que foi comunicado e o que se espera do colaborador. Fortalece o documento em caso de contestação.",
            )
            observacao   = st.text_area(
                "💬 Observações adicionais", max_chars=300,
                key="oc_obs", height=68,
                help="Informações complementares que não se enquadram nos campos acima.",
            )

        arquivo = st.file_uploader(
            "📎 Anexar documento assinado (PDF, PNG, JPG — máx 10 MB)",
            type=["pdf", "png", "jpg", "jpeg"],
            key="oc_arq",
        )

        submitted = st.form_submit_button(
            "💾 Salvar Ocorrência", type="primary", width="stretch"
        )

    if submitted:
        if not descricao.strip():
            st.error("❌ A descrição dos fatos é obrigatória.")
            return

        _, grav, _ = GRAVIDADES.get(tipo_sel, ("⚪", "Média", "#546E7A"))
        arq_bytes = arquivo.read() if arquivo else None
        arq_nome  = arquivo.name   if arquivo else ""
        arq_tipo  = arquivo.type   if arquivo else ""

        with st.spinner("⏳ Salvando ocorrência..."):
            try:
                with get_connection() as conn:
                    conn.execute(
                        """
                        INSERT INTO ocorrencias
                        (nome_funcionario, data_ocorrencia, tipo, gravidade,
                         descricao, providencia, responsavel, testemunhas,
                         dias_suspensao, artigo_violado, ciencia_func, arquivo_bytes,
                         arquivo_nome, arquivo_tipo, observacao, status)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'Ativo')
                        """,
                        (
                            nome_sel, str(data_oc), tipo_sel, grav,
                            descricao.strip(), providencia.strip(),
                            responsavel.strip(), testemunhas.strip(),
                            dias_susp, artigo_violado.strip(), int(ciencia),
                            arq_bytes, arq_nome, arq_tipo,
                            observacao.strip(),
                        ),
                    )

                if _audit:
                    try:
                        _audit.registrar_criacao("ocorrencias", 0, {"funcionario": nome_sel, "tipo": tipo_sel, "data": str(data_oc)})
                    except Exception:
                        logger.warning("auditoria não registrada (ocorrencias)", exc_info=True)
                n_adv = _contagem_advertencias(nome_sel)
                # ── Salvar arquivo de ocorrência na pasta do funcionário ──────
                if arq_bytes and arq_nome:
                    try:
                        from utils.uploads_manager import salvar_documento_funcionario as _sdf
                        _sdf(nome_sel, "Termo de Advertência", arq_nome, arq_bytes)
                    except Exception as _ed:
                        logger.debug("ocorrencias: pasta funcionario falhou: %s", _ed)
                st.success(
                    f"✅ Ocorrência registrada para **{nome_sel}** — "
                    f"{tipo_sel} em {_fmt_data_br(str(data_oc))}."
                )

                if n_adv >= LIMITE_ALERTA and tipo_sel in TIPOS_ADVERTENCIA:
                    st.error(
                        f"🚨 **ALERTA:** {nome_sel} atingiu **{n_adv} advertências/suspensões** ativas. "
                        f"Avalie medidas cabíveis (CLT art. 482)."
                    )

                if tipo_sel == "Suspensão" and dias_susp > 0:
                    st.warning(
                        f"⏸️ Suspensão de **{dias_susp} dia(s)** registrada. "
                        "Lembre-se de atualizar a escala do colaborador."
                    )

                # ✅ v2026.4: "ocorrencias" agora tem handler dedicado em cache.py
                # que limpa _dados_atestados_faltas + _dados_funcionarios
                invalidar("ocorrencias")
                st.session_state["_oc_limpar_desc"] = True
                st.rerun()

            except Exception as e:
                _exibir_erro(e, "Ocorrências")
                logger.exception("Erro ao salvar ocorrência: %s", e)


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 2 — CONSULTAR / GERENCIAR
# ─────────────────────────────────────────────────────────────────────────────

def _renderizar_historico_edicoes(ocorrencia_id: int) -> None:
    """
    Exibe o histórico de edições de uma ocorrência em formato de linha do tempo.
    Chamada tanto em _secao_consultar quanto em _secao_timeline.
    """
    df_ed = obter_historico_edicoes(ocorrencia_id)

    if df_ed.empty:
        st.caption(f"Nenhuma edição registrada para a ocorrência #{ocorrencia_id}.")
        return

    st.caption(f"**{len(df_ed)} edição(ões)** registrada(s) para a ocorrência #{ocorrencia_id}:")

    _CAMPOS_PT = {
        "status":        "Status",
        "descricao":     "Descrição",
        "providencia":   "Providência",
        "responsavel":   "Responsável",
        "observacao":    "Observação",
        "ciencia_func":  "Ciência do Funcionário",
        "dias_suspensao":"Dias de Suspensão",
        "artigo_violado":"Artigo Violado",
        "tipo":          "Tipo",
        "gravidade":     "Gravidade",
    }

    for _, row in df_ed.iterrows():
        campo_pt  = _CAMPOS_PT.get(row["campo"], row["campo"])
        ant       = row["valor_anterior"] or "—"
        novo      = row["valor_novo"]     or "—"
        editor    = row["editado_por"]    or "desconhecido"
        quando    = row["editado_em"]     or ""
        obs       = row["observacao"]     or ""

        # Formata timestamp para PT-BR
        try:
            dt = datetime.fromisoformat(quando)
            quando_fmt = dt.strftime("%d/%m/%Y às %H:%M")
        except Exception:
            quando_fmt = quando

        with st.container():
            col_ico, col_body = st.columns([0.06, 0.94])
            with col_ico:
                st.markdown("🔵")
            with col_body:
                st.markdown(
                    f"**{campo_pt}** alterado por **{editor}** "
                    f"em _{quando_fmt}_"
                )
                st.markdown(
                    f"~~{ant}~~ → **{novo}**"
                    + (f"  \n_Motivo: {obs}_" if obs else "")
                )
        st.markdown(
            "<hr style='margin:4px 0;border:none;border-top:"
            "1px solid var(--border-color,#e0e0e0)'>",
            unsafe_allow_html=True,
        )


def _secao_consultar() -> None:
    st.subheader("🔍 Consultar e Gerenciar Ocorrências")

    todos_funcs = ["Todos"] + _listar_todos_funcionarios()
    col_f, col_t, col_a, col_m = st.columns([2, 2, 1, 1])

    with col_f:
        filtro_func = st.selectbox("Funcionário", todos_funcs, key="cons_oc_func")
    with col_t:
        filtro_tipo = st.selectbox(
            "Tipo", ["Todos"] + TIPOS_OCORRENCIA, key="cons_oc_tipo"
        )
    with col_a:
        filtro_ano = st.number_input(
            "Ano", min_value=2020, max_value=date.today().year + 1,
            value=date.today().year, key="cons_oc_ano",
        )
    with col_m:
        filtro_mes = st.selectbox(
            "Mês",
            ["Todos", "Jan","Fev","Mar","Abr","Mai","Jun",
             "Jul","Ago","Set","Out","Nov","Dez"],
            key="cons_oc_mes",
        )

    col_g, col_s, col_resp, _ = st.columns([2, 2, 2, 2])
    with col_g:
        filtro_grav = st.selectbox(
            "⚡ Gravidade", ["Todas", "Baixa", "Média", "Alta", "Info"], key="cons_oc_grav"
        )
    with col_s:
        filtro_status = st.selectbox(
            "📌 Status", ["Todos", "Ativo", "Cumprido", "Cancelado"], key="cons_oc_status"
        )
    with col_resp:
        filtro_resp = st.text_input("🔍 Responsável", placeholder="Nome...", key="cons_oc_resp")

    # Monta query
    where, params_q = ["strftime('%Y', data_ocorrencia) = ?"], [str(filtro_ano)]
    if filtro_func != "Todos":
        where.append("nome_funcionario = ?"); params_q.append(filtro_func)
    if filtro_tipo != "Todos":
        where.append("tipo = ?"); params_q.append(filtro_tipo)
    if filtro_grav != "Todas":
        where.append("gravidade = ?"); params_q.append(filtro_grav)
    if filtro_status != "Todos":
        where.append("status = ?"); params_q.append(filtro_status)
    if filtro_resp:
        where.append("responsavel LIKE ?"); params_q.append(f"%{filtro_resp.strip()}%")
    meses_map = {"Jan":"01","Fev":"02","Mar":"03","Abr":"04","Mai":"05","Jun":"06",
                 "Jul":"07","Ago":"08","Set":"09","Out":"10","Nov":"11","Dez":"12"}
    if filtro_mes != "Todos":
        where.append("strftime('%m', data_ocorrencia) = ?")
        params_q.append(meses_map[filtro_mes])

    sql = f"""
        SELECT id, nome_funcionario, data_ocorrencia, tipo, gravidade,
               descricao, providencia, responsavel, dias_suspensao,
               ciencia_func, arquivo_nome, status, created_at
        FROM ocorrencias
        WHERE {' AND '.join(where)}
        ORDER BY data_ocorrencia DESC, id DESC
    """

    try:
        with get_connection() as conn:
            df = pd.read_sql(sql, conn, params=params_q)
    except Exception as e:
        _exibir_erro(e, "Ocorrências")
        return

    if df.empty:
        st.info("Nenhuma ocorrência encontrada para os filtros selecionados.")
        return

    # ── Métricas resumo ───────────────────────────────────────────────────────
    total_oc    = len(df)
    adv_ativas  = len(df[df["tipo"].isin(TIPOS_ADVERTENCIA) & (df["status"] == "Ativo")])
    n_suspensao = int(df[df["tipo"] == "Suspensão"]["dias_suspensao"].sum())
    func_criticos = (
        df[df["tipo"].isin(TIPOS_ADVERTENCIA) & (df["status"] == "Ativo")]
        .groupby("nome_funcionario").size()
    )
    func_criticos = func_criticos[func_criticos >= LIMITE_ALERTA]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("📋 Total de Ocorrências", total_oc)
    m2.metric("⚠️ Advertências Ativas", adv_ativas)
    m3.metric("⏸️ Dias de Suspensão", n_suspensao)
    m4.metric("🚨 Func. em Risco (≥3 adv.)", len(func_criticos),
              delta="Verificar" if len(func_criticos) > 0 else None,
              delta_color="inverse" if len(func_criticos) > 0 else "normal")

    if not func_criticos.empty:
        nomes_risco = ", ".join(func_criticos.index.tolist())
        st.error(
            f"🚨 **Funcionários com {LIMITE_ALERTA}+ advertências ativas (risco de justa causa):** "
            f"{nomes_risco}"
        )

    # ── Tabela principal ──────────────────────────────────────────────────────
    df_exib = df.copy()
    df_exib["Ícone"]  = df_exib["tipo"].map(_icone_tipo)
    df_exib["Ciência"] = df_exib["ciencia_func"].map({1: "✅ Sim", 0: "❌ Não/Pendente"})
    df_exib["data_ocorrencia"] = df_exib["data_ocorrencia"].apply(_fmt_data_br)

    colunas_tabela = {
        "id":               "ID",
        "Ícone":            "Grau",
        "nome_funcionario": "Funcionário",
        "data_ocorrencia":  "Data",
        "tipo":             "Tipo",
        "gravidade":        "Gravidade",
        "responsavel":      "Responsável",
        "status":           "Status",
        "Ciência":          "Ciência",
        "arquivo_nome":     "Documento",
    }
    st.dataframe(
        df_exib[[c for c in colunas_tabela if c in df_exib.columns]].rename(columns=colunas_tabela), width="stretch",
        hide_index=True,
    )

    # ── Ações por registro ────────────────────────────────────────────────────
    with st.expander("📄 Gerar Termo de Advertência PDF"):
        ids_disp = df["id"].tolist()
        id_pdf = st.selectbox(
            "Selecione o ID da ocorrência",
            ids_disp,
            format_func=lambda i: (
                f"ID {i} — "
                + df[df["id"] == i]["nome_funcionario"].iloc[0]
                + " (" + df[df["id"] == i]["data_ocorrencia"].iloc[0] + ")"
                + " | " + df[df["id"] == i]["tipo"].iloc[0]
            ),
            key="pdf_oc_sel",
        )
        _chave_oc_pdf = f"_pdf_oc_{id_pdf}"
        if st.button("📄 Gerar PDF", key="btn_oc_pdf"):
            with st.spinner("Gerando documento..."):
                try:
                    row = df[df["id"] == id_pdf].iloc[0].to_dict()
                    with get_connection() as conn:
                        func_row = conn.execute(
                            "SELECT nome, funcao, equipe, matricula FROM funcionarios WHERE nome = ?",
                            (row["nome_funcionario"],),
                        ).fetchone()
                    dados_func = {
                        "nome":      row["nome_funcionario"],
                        "funcao":    func_row[1] if func_row else "",
                        "equipe":    func_row[2] if func_row else "",
                        "matricula": func_row[3] if func_row else "—",
                    }
                    nome_arq = (
                        f"termo_{''.join(c for c in row['nome_funcionario'] if c.isalnum() or c=='_')}"
                        f"_{row['data_ocorrencia']}.pdf"
                    )
                    st.session_state[_chave_oc_pdf] = (gerar_termo_advertencia(dados_func, row), nome_arq)
                except Exception as e:
                    _exibir_erro(e, "Ocorrências")
            if _chave_oc_pdf in st.session_state:
                _pdf_oc, _nome_oc = st.session_state[_chave_oc_pdf]
                _st_download_button(
                    "⬇️ Baixar Termo PDF",
                    data=_pdf_oc,
                    file_name=_nome_oc,
                    mime="application/pdf",
                    key="dl_oc_pdf",
                )
                botao_imprimir_pdf(_pdf_oc)

    with st.expander("📎 Baixar Documento Anexado"):
        ids_com_doc = df[
            df["arquivo_nome"].notna() & (df["arquivo_nome"].str.strip() != "")
        ]["id"].tolist()
        if not ids_com_doc:
            st.caption("Nenhuma ocorrência com documento anexado nos filtros atuais.")
        else:
            id_doc = st.selectbox(
                "Selecione o ID",
                ids_com_doc,
                format_func=lambda i: (
                    f"ID {i} — "
                    + df[df["id"] == i]["nome_funcionario"].iloc[0]
                    + " — " + df[df["id"] == i]["arquivo_nome"].iloc[0]
                ),
                key="doc_oc_sel",
            )
            _chave_doc = f"_doc_oc_{id_doc}"
            if st.button("📥 Baixar Documento", key="btn_dl_doc_oc"):
                try:
                    with get_connection() as conn:
                        r = conn.execute(
                            "SELECT arquivo_bytes, arquivo_nome, arquivo_tipo FROM ocorrencias WHERE id=?",
                            (int(id_doc),),
                        ).fetchone()
                    if r and r[0]:
                        st.session_state[_chave_doc] = (r[0], r[1], r[2] or "application/octet-stream")
                    else:
                        st.warning("Documento não encontrado ou vazio.")
                except Exception as e:
                    _exibir_erro(e, "Ocorrências")
            if _chave_doc in st.session_state:
                _doc_b, _doc_n, _doc_m = st.session_state[_chave_doc]
                _st_download_button(
                    f"⬇️ {_doc_n}",
                    data=_doc_b,
                    file_name=_doc_n,
                    mime=_doc_m,
                )

    with st.expander("✏️ Atualizar Status da Ocorrência"):
        st.caption("Use para marcar como 'Cumprido' (suspensão encerrada) ou 'Cancelado' (erro de registro).")
        id_status = st.number_input("ID da ocorrência", min_value=1, step=1, key="oc_status_id")
        novo_status = st.selectbox("Novo status", ["Ativo", "Cumprido", "Cancelado"], key="oc_novo_status")
        obs_edicao  = st.text_input(
            "Motivo da alteração (opcional)",
            key="oc_status_obs",
            placeholder="Ex.: suspensão cumprida em 12/05/2026, registro duplicado…",
        )
        if st.button("💾 Atualizar Status", key="btn_oc_status"):
            try:
                # Busca status atual antes de alterar (para registrar o anterior)
                with get_connection() as conn:
                    row_atual = conn.execute(
                        "SELECT status FROM ocorrencias WHERE id=?", (int(id_status),)
                    ).fetchone()
                status_anterior = row_atual[0] if row_atual else ""

                with get_connection() as conn:
                    conn.execute(
                        "UPDATE ocorrencias SET status=?, updated_at=? WHERE id=?",
                        (novo_status, datetime.now().isoformat(), int(id_status)),
                    )

                if _audit:
                    try:
                        _audit.registrar_edicao("ocorrencias", int(id_status), {"status": status_anterior}, {"status": novo_status})
                    except Exception:
                        logger.warning("auditoria não registrada (ocorrencias)", exc_info=True)

                # Detecta usuário logado para auditoria
                try:
                    from utils.auth import usuario_logado
                    _editor = usuario_logado() or "sistema"
                except Exception:
                    _editor = "sistema"

                registrar_edicao(
                    ocorrencia_id=int(id_status),
                    campo="status",
                    valor_anterior=status_anterior,
                    valor_novo=novo_status,
                    editado_por=_editor,
                    observacao=obs_edicao.strip(),
                )

                st.success(f"Status da ocorrência {id_status} atualizado para '{novo_status}'.")
                invalidar("ocorrencias")
                st.rerun()
            except Exception as e:
                _exibir_erro(e, "Ocorrências")

    with st.expander("🕐 Histórico de Edições por Registro"):
        st.caption(
            "Audit trail completo de alterações — quem mudou, quando e o que foi alterado."
        )
        ids_disp_ed = df["id"].tolist()
        id_hist = st.selectbox(
            "Selecione o ID da ocorrência",
            ids_disp_ed,
            format_func=lambda i: (
                f"ID {i} — "
                + df[df["id"] == i]["nome_funcionario"].iloc[0]
                + " (" + df[df["id"] == i]["data_ocorrencia"].iloc[0] + ")"
            ),
            key="oc_hist_id",
        )
        _renderizar_historico_edicoes(id_hist)

    with st.expander("🗑️ Excluir Ocorrência"):
        st.caption("A exclusão é permanente. Use apenas para erros de registro.")
        id_del  = st.number_input("ID a excluir", min_value=1, step=1, key="oc_del_id")
        conf_del = st.checkbox("Confirmar exclusão permanente", key="oc_del_conf")
        if st.button("❌ Excluir", type="secondary", disabled=not conf_del, key="btn_oc_del"):
            try:
                with get_connection() as conn:
                    conn.execute("DELETE FROM ocorrencias WHERE id=?", (int(id_del),))
                if _audit:
                    try:
                        _audit.registrar_exclusao("ocorrencias", int(id_del), {})
                    except Exception:
                        logger.warning("auditoria não registrada (ocorrencias)", exc_info=True)
                st.success(f"Ocorrência {id_del} excluída.")
                # ✅ FIX: invalidar() centralizado
                invalidar("ocorrencias")
                st.rerun()
            except Exception as e:
                _exibir_erro(e, "Ocorrências")

    # ── Exportação ────────────────────────────────────────────────────────────
    st.divider()
    col_exp1, col_exp2 = st.columns(2)
    with col_exp1:
        df_exp = df.drop(columns=["arquivo_nome"], errors="ignore")
        _st_download_button(
            "📊 Exportar Excel",
            data=_df_to_excel(df_exp),
            file_name=f"ocorrencias_{filtro_ano}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch",
        )
    with col_exp2:
        csv = df_exp.to_csv(index=False).encode("utf-8")
        _st_download_button(
            "📄 Exportar CSV",
            data=csv,
            file_name=f"ocorrencias_{filtro_ano}.csv",
            mime="text/csv", width="stretch",
        )


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 3 — TIMELINE POR FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────────────────────

def _secao_timeline() -> None:
    st.subheader("📅 Histórico / Timeline por Funcionário")

    todos = _listar_todos_funcionarios()
    if not todos:
        st.info("Nenhum funcionário cadastrado.")
        return

    func_sel = st.selectbox("👤 Selecione o Funcionário", todos, key="tl_func")

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT id, data_ocorrencia, tipo, gravidade, descricao,
                          providencia, responsavel, dias_suspensao,
                          ciencia_func, status, created_at
                   FROM ocorrencias
                   WHERE nome_funcionario = ?
                   ORDER BY data_ocorrencia DESC""",
                conn, params=[func_sel],
            )
    except Exception as e:
        _exibir_erro(e, "Ocorrências")
        return

    if df.empty:
        st.info(f"Nenhuma ocorrência registrada para {func_sel}.")
        return

    # Resumo do funcionário
    n_adv   = len(df[df["tipo"].isin(TIPOS_ADVERTENCIA) & (df["status"] == "Ativo")])
    n_elog  = len(df[df["tipo"] == "Elogio / Reconhecimento"])
    n_susp  = int(df[df["tipo"] == "Suspensão"]["dias_suspensao"].sum())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("📋 Total de Ocorrências", len(df))
    c2.metric("⚠️ Advertências Ativas", n_adv,
              delta="🚨 Risco" if n_adv >= LIMITE_ALERTA else None,
              delta_color="inverse" if n_adv >= LIMITE_ALERTA else "normal")
    c3.metric("⏸️ Total Dias Suspenso", n_susp)
    c4.metric("🏆 Elogios", n_elog)

    if n_adv >= LIMITE_ALERTA:
        st.error(
            f"🚨 **{func_sel}** possui **{n_adv} advertências/suspensões ativas**. "
            f"Risco de demissão por justa causa (CLT art. 482)."
        )
    elif n_adv > 0:
        st.warning(f"⚠️ {func_sel} possui {n_adv} advertência(s) ativa(s).")

    st.divider()

    # Timeline visual (cartões empilhados)
    for _, row in df.iterrows():
        emoji, grav, cor = GRAVIDADES.get(row["tipo"], ("⚪", "Info", "#546E7A"))
        status_badge = {
            "Ativo":    "🟢 Ativo",
            "Cumprido": "✅ Cumprido",
            "Cancelado":"❌ Cancelado",
        }.get(row["status"], row["status"])

        with st.container():
            col_icone, col_conteudo = st.columns([1, 11])
            with col_icone:
                st.markdown(
                    f"<div style='font-size:28px;margin-top:6px;text-align:center'>{emoji}</div>",
                    unsafe_allow_html=True,
                )
            with col_conteudo:
                st.markdown(
                    f"**{_fmt_data_br(str(row['data_ocorrencia']))}** — "
                    f"**{row['tipo']}** &nbsp; `{status_badge}`"
                )
                if row["descricao"]:
                    st.caption(str(row["descricao"])[:200] + ("…" if len(str(row["descricao"])) > 200 else ""))
                cols_det = st.columns(3)
                if row["responsavel"]:
                    cols_det[0].caption(f"👔 {row['responsavel']}")
                if row["tipo"] == "Suspensão" and row["dias_suspensao"]:
                    cols_det[1].caption(f"⏸️ {int(row['dias_suspensao'])} dia(s)")
                cols_det[2].caption(
                    "✅ Assinou ciência" if row["ciencia_func"] else "❌ Sem ciência"
                )
                # Histórico de edições — expander compacto por cartão
                with st.expander(f"🕐 Edições do registro #{int(row['id'])}"):
                    _renderizar_historico_edicoes(int(row["id"]))
        st.divider()


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO 4 — RELATÓRIO ANALÍTICO
# ─────────────────────────────────────────────────────────────────────────────

def _secao_relatorio() -> None:
    st.subheader("📊 Relatório Analítico")
    st.caption("Padrões disciplinares por equipe, tipo e período.")

    col_a, col_ag = st.columns(2)
    with col_a:
        ano_rel = st.number_input(
            "Ano", min_value=2020, max_value=date.today().year + 1,
            value=date.today().year, key="rel_oc_ano",
        )
    with col_ag:
        agrupar = st.radio(
            "Agrupar por",
            ["Funcionário", "Tipo", "Gravidade", "Mês", "Equipe"],
            horizontal=True, key="rel_oc_grupo",
        )

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT o.id, o.nome_funcionario, o.data_ocorrencia,
                       o.tipo, o.gravidade, o.dias_suspensao, o.status,
                       f.equipe
                FROM ocorrencias o
                LEFT JOIN funcionarios f ON f.nome = o.nome_funcionario
                WHERE strftime('%Y', o.data_ocorrencia) = ?
                """,
                conn, params=[str(ano_rel)],
            )
    except Exception as e:
        _exibir_erro(e, "Ocorrências")
        return

    if df.empty:
        st.info(f"Nenhuma ocorrência em {ano_rel}.")
        return

    df["dias_suspensao"] = pd.to_numeric(df["dias_suspensao"], errors="coerce").fillna(0).infer_objects(copy=False).astype(int)
    df["mes"] = pd.to_datetime(df["data_ocorrencia"], errors="coerce").dt.month
    meses_nome = {1:"Jan",2:"Fev",3:"Mar",4:"Abr",5:"Mai",6:"Jun",
                  7:"Jul",8:"Ago",9:"Set",10:"Out",11:"Nov",12:"Dez"}

    if agrupar == "Funcionário":
        resumo = (
            df.groupby("nome_funcionario")
            .agg(total=("id","count"), suspensao_dias=("dias_suspensao","sum"))
            .reset_index()
            .sort_values("total", ascending=False)
        )
        resumo.columns = ["Funcionário", "Total Ocorrências", "Dias Suspenso"]

    elif agrupar == "Tipo":
        resumo = (
            df.groupby("tipo")
            .agg(total=("id","count"), suspensao_dias=("dias_suspensao","sum"))
            .reset_index()
            .sort_values("total", ascending=False)
        )
        resumo.columns = ["Tipo", "Total", "Dias Suspenso"]

    elif agrupar == "Gravidade":
        resumo = (
            df.groupby("gravidade")
            .agg(total=("id","count"))
            .reset_index()
            .sort_values("total", ascending=False)
        )
        resumo.columns = ["Gravidade", "Total"]

    elif agrupar == "Mês":
        resumo = (
            df.groupby("mes")
            .agg(total=("id","count"), suspensao_dias=("dias_suspensao","sum"))
            .reset_index()
            .sort_values("mes")
        )
        resumo["mes"] = resumo["mes"].map(meses_nome)
        resumo.columns = ["Mês", "Total", "Dias Suspenso"]

    else:  # Equipe
        df["equipe"] = df["equipe"].fillna("Sem equipe")
        resumo = (
            df.groupby("equipe")
            .agg(total=("id","count"), suspensao_dias=("dias_suspensao","sum"))
            .reset_index()
            .sort_values("total", ascending=False)
        )
        resumo.columns = ["Equipe", "Total Ocorrências", "Dias Suspenso"]

    st.dataframe(resumo, width="stretch", hide_index=True)

    # Métricas gerais do ano
    st.info(
        f"📌 **{ano_rel}:** {len(df)} ocorrências registradas | "
        f"{int(df['dias_suspensao'].sum())} dias de suspensão no total | "
        f"{df['nome_funcionario'].nunique()} colaborador(es) envolvido(s)."
    )

    # Alerta geral
    reincidentes = (
        df[df["tipo"].isin(TIPOS_ADVERTENCIA)]
        .groupby("nome_funcionario").size()
        .reset_index(name="count")
        .query(f"count >= {LIMITE_ALERTA}")
        .sort_values("count", ascending=False)
    )
    if not reincidentes.empty:
        st.warning(
            f"⚠️ **{len(reincidentes)} funcionário(s) com {LIMITE_ALERTA}+ advertências em {ano_rel}:** "
            + ", ".join(
                f"{r['nome_funcionario']} ({r['count']}x)"
                for _, r in reincidentes.iterrows()
            )
        )

    col_rel1, col_rel2 = st.columns(2)
    with col_rel1:
        _st_download_button(
            "📊 Exportar Relatório Excel",
            data=_df_to_excel(resumo, sheet="Relatório"),
            file_name=f"relatorio_ocorrencias_{ano_rel}_{agrupar.lower()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch",
        )
    with col_rel2:
        csv_rel = resumo.to_csv(index=False).encode("utf-8")
        _st_download_button(
            "📄 Exportar Relatório CSV",
            data=csv_rel,
            file_name=f"relatorio_ocorrencias_{ano_rel}_{agrupar.lower()}.csv",
            mime="text/csv", width="stretch",
        )


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA — chamado pelo app.py
# ─────────────────────────────────────────────────────────────────────────────

def aba_ocorrencias() -> None:
    """Aba principal de Ocorrências Disciplinares. Chamada pelo app.py."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Ocorrências",
        subtitulo=(
            "Registro do dia a dia: advertências verbais, elogios, quase-acidentes e demais ocorrências. "
            "Documentos conservados conforme CLT — base legal para aplicação de justa causa (art. 482)."
        ),
        icone="⚠️",
    )
    _c_txt, _c_btn = st.columns([3, 1], vertical_alignment="center")
    _c_txt.caption("A **advertência escrita e a suspensão formal** (PDF para o funcionário assinar) "
                   "ficam em 📋 Advertências.")
    if _c_btn.button("📋 Abrir Advertências →", key="oc_ir_advertencias", width="stretch"):
        st.session_state["_navegar_para_aba"] = "Advertências"
        st.rerun()

    # ✅ FIX 7: _criar_tabela() removida daqui — era chamada em cada rerun do Streamlit,
    # causando I/O e locking desnecessários. A tabela agora é garantida via
    # migrations.py (já existe schema em migrar_para_2_3). A chamada foi movida para o
    # nível de módulo abaixo (executada uma única vez no import).

    # Alerta rápido de funcionários críticos (sempre visível)
    try:
        with get_connection() as conn:
            df_criticos = pd.read_sql(
                """
                SELECT nome_funcionario, COUNT(*) as n
                FROM ocorrencias
                WHERE tipo IN ('Advertência Verbal','Advertência Escrita',
                               'Suspensão','Falta Injustificada')
                  AND UPPER(TRIM(COALESCE(status,''))) = 'ATIVO'
                GROUP BY nome_funcionario
                HAVING n >= ?
                ORDER BY n DESC
                LIMIT 5
                """,
                conn, params=[LIMITE_ALERTA],
            )
        if not df_criticos.empty:
            nomes_crit = " · ".join(
                f"{r['nome_funcionario']} ({r['n']} adv.)"
                for _, r in df_criticos.iterrows()
            )
            st.error(f"🚨 **Funcionários em zona de risco (≥{LIMITE_ALERTA} advertências ativas):** {nomes_crit}")
    except Exception as _e_oco:
        import logging as _log_oco
        _log_oco.getLogger(__name__).debug("ocorrencias: painel alertas falhou — %s", _e_oco)

    # ── CSS: aumenta fonte e padding das abas ────────────────────────────────
    try:
        from utils.ui_estilo import aplicar_css
    except ImportError:
        from ui_estilo import aplicar_css
    aplicar_css("abas_grandes")

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "➕ Nova Ocorrência",
        "🔍 Consultar / Gerenciar",
        "📅 Timeline por Funcionário",
        "📊 Relatório Analítico",
        "📋 Boletinho de Acidente",
    ])

    with tab1:
        _secao_nova_ocorrencia()
    with tab2:
        _secao_consultar()
    with tab3:
        _secao_timeline()
    with tab4:
        _secao_relatorio()
    with tab5:
        _secao_boletinho()
