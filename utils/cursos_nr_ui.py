# -*- coding: utf-8 -*-
"""
utils/cursos_nr_ui.py
=====================
Camada de UI para Cursos e Treinamentos NR.

Extraído de cursos_nr.py para reduzir o tempo de carga inicial.
A função pública aba_cursos_nr() é reexportada via facade em cursos_nr.py.
"""
from __future__ import annotations

import io
import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.cursos_nr import (
        listar_treinamentos,
        _listar_funcionarios,
        _status_vencimento,
        _fmt,
        _calcular_vencimento,
        _dias_ate_vencer,
        _exportar_excel,
        _gerar_pdf_funcionario,
        _garantir_tabela,
        _criar_tabelas,
        NRS,
        NR_CODIGOS,
        ALERTA_CRITICO,
        ALERTA_ATENCAO,
        OUTRO_NOMES,
        _NR_MAP,
        _OUTRO_NOME_MAP,
        _SEM_VENCIMENTO,
    )
except ImportError:
    from cursos_nr import (
        listar_treinamentos,
        _listar_funcionarios,
        _status_vencimento,
        _fmt,
        _calcular_vencimento,
        _dias_ate_vencer,
        _exportar_excel,
        _gerar_pdf_funcionario,
        _garantir_tabela,
        _criar_tabelas,
        NRS,
        NR_CODIGOS,
        ALERTA_CRITICO,
        ALERTA_ATENCAO,
        OUTRO_NOMES,
        _NR_MAP,
        _OUTRO_NOME_MAP,
        _SEM_VENCIMENTO,
    )

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir


def _recalcular_vencimento(curso_id: int) -> None:
    """Realização ou validade corrigida: refaz o vencimento como no cadastro."""
    with get_connection() as conn:
        row = conn.execute("SELECT data_realizacao, validade_meses FROM cursos_nr WHERE id=?",
                           (curso_id,)).fetchone()
        if not row or not row[0]:
            return
        venc = _calcular_vencimento(date.fromisoformat(str(row[0])[:10]), int(row[1] or 0))
        conn.execute("UPDATE cursos_nr SET data_vencimento=? WHERE id=?",
                     (venc.isoformat() if venc else None, curso_id))


def _limpar_cache_cursos() -> None:
    try:
        listar_treinamentos.clear()
    except Exception:
        pass


try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)


def _dl_btn(data: bytes, label: str, file_name: str, mime: str) -> None:
    """Download button wrapper."""
    st.download_button(label=label, data=data, file_name=file_name,
                       mime=mime, width="stretch")


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÕES DA UI
# ─────────────────────────────────────────────────────────────────────────────

def _secao_registrar() -> None:
    st.subheader("📝 Registrar Treinamento")

    funcionarios = _listar_funcionarios()
    if not funcionarios:
        st.warning("⚠️ Nenhum funcionário ativo encontrado.")
        return

    # ── Tipo de treinamento ───────────────────────────────────────────────────
    tipo_radio = st.radio(
        "Tipo de treinamento",
        ["📋 Norma Regulamentadora (NR)", "🚗 Outros Treinamentos"],
        horizontal=True,
        key="cnr_tipo_radio",
    )
    e_nr = tipo_radio.startswith("📋")

    with st.form("form_cursos_nr", clear_on_submit=True):
        c1, c2 = st.columns(2)

        with c1:
            _kfa_cnr_func = st.session_state.get("kitagawa_func_ativo")
            _idx_cnr_func = funcionarios.index(_kfa_cnr_func) if _kfa_cnr_func and _kfa_cnr_func in funcionarios else 0
            funcionario = st.selectbox("👤 Funcionário *", funcionarios, index=_idx_cnr_func, key="cnr_func")
            if funcionario:
                st.session_state["kitagawa_func_ativo"] = funcionario

            if e_nr:
                # ── Seleção de NR ─────────────────────────────────────────
                nr_sel = st.selectbox(
                    "📋 Norma Regulamentadora *",
                    NR_CODIGOS,
                    format_func=lambda c: f"{c} — {_NR_MAP[c][0][:48]}",
                    key="cnr_nr_sel",
                )
                validade_padrao = _NR_MAP[nr_sel][1]
                codigo_final = nr_sel
                nome_final_auto = _NR_MAP[nr_sel][0]
                tipo_db = "NR"
            else:
                # ── Seleção de Outro treinamento ──────────────────────────
                outro_sel = st.selectbox(
                    "🎓 Treinamento *",
                    OUTRO_NOMES,
                    key="cnr_outro_sel",
                )
                cod_outro, val_outro = _OUTRO_NOME_MAP[outro_sel]
                validade_padrao = val_outro
                codigo_final = cod_outro
                nome_final_auto = outro_sel
                tipo_db = "OUTRO"

                # Campo livre quando "Personalizado"
                if outro_sel == "Personalizado":
                    nome_personalizado = st.text_input(
                        "✏️ Nome do curso *",
                        max_chars=120,
                        key="cnr_nome_custom",
                        placeholder="Ex.: Direção Defensiva Avançada",
                    )
                    nome_final_auto = nome_personalizado

            data_real = st.date_input(
                "📅 Data de Realização *",
                value=date.today(),
                max_value=date.today(),
                format="DD/MM/YYYY",
                key="cnr_data",
            )

            if validade_padrao == _SEM_VENCIMENTO:
                st.info("ℹ️ Este treinamento não possui data de vencimento (ex.: integração).")
                validade = 0
            else:
                validade = st.number_input(
                    "⏱️ Validade (meses) *",
                    min_value=0, max_value=120,
                    value=validade_padrao,
                    step=1,
                    key="cnr_val",
                    help="0 = sem vencimento",
                )

        with c2:
            instrutor = st.text_input(
                "👨‍🏫 Instrutor / Responsável",
                max_chars=120, key="cnr_inst",
                placeholder="Nome do instrutor ou empresa",
            )
            carga_h = st.number_input(
                "🕐 Carga Horária (h)",
                min_value=0, max_value=999,
                value=0, step=1, key="cnr_ch",
            )
            certificado_num = st.text_input(
                "🔖 Nº do Certificado",
                max_chars=80, key="cnr_cert",
                placeholder="Ex.: CERT-2026-001",
            )
            instituicao = st.text_input(
                "🏢 Instituição / Empresa Formadora",
                max_chars=120, key="cnr_inst2",
                placeholder="Ex.: DETRAN, SENAI, SESI...",
            )

        observacao = st.text_area(
            "📝 Observações",
            max_chars=500, height=68, key="cnr_obs",
        )
        cert_upload = st.file_uploader(
            "📎 Certificado (PDF ou imagem — opcional)",
            type=["pdf", "png", "jpg", "jpeg"],
            key="cnr_upload",
        )

        # Preview de vencimento
        if data_real and validade > 0:
            venc_calc = _calcular_vencimento(data_real, int(validade))
            if venc_calc:
                emoji, label, _ = _status_vencimento(venc_calc.isoformat())
                st.info(
                    f"📅 **Vencimento calculado:** {_fmt(venc_calc.isoformat())}  —  {emoji} {label}"
                )
        elif validade == 0:
            st.info("📅 **Sem vencimento** — treinamento permanente.")

        enviado = st.form_submit_button(
            "💾 Salvar Treinamento", type="primary", width="stretch"
        )

    if enviado:
        # Validações pós-form (fora do bloco with)
        nome_curso = nome_final_auto.strip() if not e_nr else nome_final_auto
        if not nome_curso:
            st.error("❌ Informe o nome do curso.")
            return
        try:
            venc = _calcular_vencimento(data_real, int(validade))
            cert_bytes = cert_mime = cert_nome = None
            if cert_upload:
                cert_bytes = cert_upload.read()
                cert_mime  = cert_upload.type or "application/octet-stream"
                cert_nome  = cert_upload.name
            try:
                from utils.auth import usuario_logado as _ul
                usuario = _ul()
            except Exception:
                usuario = "sistema"

            with get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO cursos_nr (
                        nome_funcionario, nr_codigo, nr_nome, tipo_treinamento,
                        data_realizacao, data_vencimento, validade_meses,
                        instrutor, carga_horaria, certificado_num,
                        instituicao, observacao,
                        certificado_blob, certificado_mime, certificado_nome,
                        usuario_registro, data_registro, ativo
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,date('now','localtime'),1)
                    """,
                    (
                        funcionario, codigo_final, nome_curso, tipo_db,
                        data_real.isoformat(),
                        venc.isoformat() if venc else None,
                        int(validade),
                        instrutor.strip() or None,
                        int(carga_h) if carga_h else None,
                        certificado_num.strip() or None,
                        instituicao.strip() or None,
                        observacao.strip() or None,
                        cert_bytes, cert_mime, cert_nome,
                        usuario,
                    ),
                )

            venc_label = f"Vencimento: {_fmt(venc.isoformat())}" if venc else "Sem vencimento"
            # ── Salvar certificado na pasta do funcionário em disco ───────────
            if cert_bytes and cert_nome:
                try:
                    from utils.uploads_manager import salvar_documento_funcionario as _sdf
                    _sdf(funcionario, "Certificado de Treinamento", cert_nome, cert_bytes)
                except Exception as _ed:
                    logger.debug("cursos_nr: pasta funcionario falhou: %s", _ed)
            st.success(
                f"✅ **{nome_curso}** registrado para **{funcionario}**!  {venc_label}"
            )
            st.rerun()
        except Exception as exc:
            logger.error("cursos_nr._secao_registrar: %s", exc)


def _secao_consultar() -> None:
    st.subheader("🔍 Consultar Treinamentos")

    funcionarios = _listar_funcionarios()
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        filtro_func = st.selectbox("👤 Funcionário", ["Todos"] + funcionarios, key="cnr_filt_func")
    with col2:
        filtro_tipo = st.selectbox(
            "📂 Tipo", ["Todos", "Normas NR", "Outros Treinamentos"], key="cnr_filt_tipo"
        )
    with col3:
        filtro_nr = st.selectbox(
            "📋 NR específica", ["Todas"] + NR_CODIGOS, key="cnr_filt_nr"
        )
    with col4:
        filtro_status = st.selectbox(
            "🔴 Status",
            ["Todos", "Vencidos", "Críticos (≤30d)", "Atenção (≤60d)", "Válidos", "Sem vencimento"],
            key="cnr_filt_status",
        )

    tipo_db = None
    if filtro_tipo == "Normas NR":
        tipo_db = "NR"
    elif filtro_tipo == "Outros Treinamentos":
        tipo_db = "OUTRO"

    df = listar_treinamentos(
        nome_func=None if filtro_func == "Todos" else filtro_func,
        nr_codigo=None if filtro_nr == "Todas" or tipo_db == "OUTRO" else filtro_nr,
        tipo=tipo_db,
    )

    if df.empty:
        st.info("📭 Nenhum treinamento encontrado.")
        return

    df["_dias"] = df["data_vencimento"].apply(_dias_ate_vencer)
    df["Status"] = df["_dias"].apply(
        lambda d: "⬜ Sem venc." if d is None
        else ("🔴 Vencido" if d < 0
              else ("🟠 Crítico" if d <= ALERTA_CRITICO
                    else ("🟡 Atenção" if d <= ALERTA_ATENCAO
                          else "🟢 Válido")))
    )

    # Filtro status
    if filtro_status == "Vencidos":
        df = df[df["_dias"].notna() & (df["_dias"] < 0)]
    elif filtro_status == "Críticos (≤30d)":
        df = df[df["_dias"].notna() & (df["_dias"] >= 0) & (df["_dias"] <= ALERTA_CRITICO)]
    elif filtro_status == "Atenção (≤60d)":
        df = df[df["_dias"].notna() & (df["_dias"] > ALERTA_CRITICO) & (df["_dias"] <= ALERTA_ATENCAO)]
    elif filtro_status == "Válidos":
        df = df[df["_dias"].notna() & (df["_dias"] > ALERTA_ATENCAO)]
    elif filtro_status == "Sem vencimento":
        df = df[df["_dias"].isna()]

    if df.empty:
        st.info("📭 Nenhum resultado para o filtro selecionado.")
        return

    # Métricas
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("🔴 Vencidos",     int((df["_dias"].notna() & (df["_dias"] < 0)).sum()))
    m2.metric("🟠 Críticos",     int((df["_dias"].notna() & (df["_dias"] >= 0) & (df["_dias"] <= ALERTA_CRITICO)).sum()))
    m3.metric("🟡 Atenção",      int((df["_dias"].notna() & (df["_dias"] > ALERTA_CRITICO) & (df["_dias"] <= ALERTA_ATENCAO)).sum()))
    m4.metric("🟢 Válidos",      int((df["_dias"].notna() & (df["_dias"] > ALERTA_ATENCAO)).sum()))
    m5.metric("⬜ Sem venc.",    int(df["_dias"].isna().sum()))

    df_show = df[["Status", "nome_funcionario", "tipo_treinamento",
                  "nr_codigo", "nr_nome",
                  "data_realizacao", "data_vencimento",
                  "instrutor", "carga_horaria"]].copy()
    df_show.columns = ["Status", "Funcionário", "Tipo", "Código",
                       "Treinamento", "Realização", "Vencimento",
                       "Instrutor", "C.H."]
    df_show["Realização"] = df_show["Realização"].apply(_fmt)
    df_show["Vencimento"] = df_show["Vencimento"].apply(_fmt)
    df_show["C.H."] = df_show["C.H."].apply(
        lambda x: f"{int(x)}h" if pd.notna(x) and x else "—"
    )
    df_show["Tipo"] = df_show["Tipo"].map({"NR": "📋 NR", "OUTRO": "🎓 Outro"}).fillna("—")

    st.dataframe(df_show, width="stretch", hide_index=True)

    col_exp, _ = st.columns([1, 3])
    with col_exp:
        _dl_btn(
            data=_exportar_excel(df.drop(columns=["_dias", "Status"], errors="ignore")),
            label="📊 Exportar Excel",
            file_name=f"treinamentos_{date.today().isoformat()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    # Corrigir ou inativar (escolhe pela lista — antes pedia um ID que a tabela não mostra)
    secao_editar_excluir(
        df.assign(ativo=1), "cursos_nr",  # a consulta só traz ativos (e não a coluna)
        rotulo=lambda r: f"{r['nome_funcionario']} — {r['nr_codigo']} {r['nr_nome']} — "
                         f"realizado {_fmt(r['data_realizacao'])}",
        campos=[
            Campo("data_realizacao", "Data de realização", "data", obrigatorio=True),
            Campo("validade_meses", "Validade (meses; 0 = não vence)", "inteiro"),
            Campo("instrutor", "Instrutor / responsável"), Campo("instituicao", "Instituição"),
            Campo("carga_horaria", "Carga horária (h)", "inteiro"),
            Campo("certificado_num", "Nº do certificado"),
            Campo("ativo", "Registro ativo (desmarque para inativar)", "sim_nao"),
            Campo("observacao", "Observação", "area"),
        ],
        key="cnr", permitir_excluir=False, ao_salvar=_recalcular_vencimento, ao_mudar=_limpar_cache_cursos,
        titulo="✏️ Corrigir ou inativar um treinamento",
    )


def _secao_por_funcionario() -> None:
    st.subheader("👤 Histórico por Funcionário")

    funcionarios = _listar_funcionarios()
    if not funcionarios:
        st.info("📭 Nenhum funcionário ativo.")
        return

    func = st.selectbox("Selecione o funcionário", funcionarios, key="cnr_hist_func")
    df = listar_treinamentos(nome_func=func)

    if df.empty:
        st.info(f"📭 Nenhum treinamento registrado para **{func}**.")
    else:
        df["_dias"] = df["data_vencimento"].apply(_dias_ate_vencer)

        # Agrupa: primeiro NRs, depois Outros
        for tipo_label, tipo_key, emoji_tipo in [
            ("Normas Regulamentadoras (NR)", "NR",    "📋"),
            ("Outros Treinamentos",          "OUTRO", "🎓"),
        ]:
            df_sec = df[df["tipo_treinamento"] == tipo_key] \
                if "tipo_treinamento" in df.columns else (df if tipo_key == "NR" else pd.DataFrame())
            if df_sec.empty:
                continue

            st.markdown(f"#### {emoji_tipo} {tipo_label}")
            for _, row in df_sec.iterrows():
                emoji, label, _ = _status_vencimento(row.get("data_vencimento"))
                with st.container(border=True):
                    cc1, cc2, cc3 = st.columns([2, 2, 1])
                    with cc1:
                        st.markdown(f"**{row['nr_codigo']}** — {row['nr_nome']}")
                        st.caption(
                            f"📅 Realização: {_fmt(str(row['data_realizacao']))}  ·  "
                            f"Validade: {'Permanente' if row['validade_meses'] == 0 else str(row['validade_meses']) + ' meses'}"
                        )
                    with cc2:
                        st.markdown(f"{emoji} **{label}**")
                        st.caption(
                            f"Vencimento: {_fmt(str(row['data_vencimento'])) if row.get('data_vencimento') else 'Sem vencimento'}"
                        )
                    with cc3:
                        if row.get("carga_horaria"):
                            st.metric("C.H.", f"{int(row['carga_horaria'])}h")

                    partes = []
                    if row.get("instrutor"):
                        partes.append(f"Instrutor: {row['instrutor']}")
                    if row.get("instituicao"):
                        partes.append(f"Instituição: {row['instituicao']}")
                    if row.get("certificado_num"):
                        partes.append(f"Cert: {row['certificado_num']}")
                    if partes:
                        st.caption(" · ".join(partes))

    st.divider()
    if st.button("📄 Gerar PDF do Histórico", key="cnr_pdf_hist",
                 type="primary", width="stretch"):
        try:
            pdf_bytes = _gerar_pdf_funcionario(
                func, df if not df.empty else pd.DataFrame()
            )
            _dl_btn(
                data=pdf_bytes,
                label="⬇️ Baixar PDF",
                file_name=f"treinamentos_{func.replace(' ', '_')}_{date.today().isoformat()}.pdf",
                mime="application/pdf",
            )
        except Exception as exc:
            pass


def _secao_alertas() -> None:
    st.subheader("🚨 Alertas de Vencimento")
    st.caption(
        f"Treinamentos vencidos ou com vencimento nos próximos **{ALERTA_ATENCAO} dias**. "
        "Treinamentos sem vencimento não aparecem aqui."
    )

    df = listar_treinamentos()
    if df.empty:
        st.success("✅ Nenhum treinamento registrado ainda.")
        return

    df["_dias"] = df["data_vencimento"].apply(_dias_ate_vencer)
    # Exclui os sem vencimento (None)
    alertas = df[df["_dias"].notna() & (df["_dias"] <= ALERTA_ATENCAO)].copy()

    if alertas.empty:
        st.success("✅ Todos os treinamentos com vencimento estão dentro do prazo.")
        return

    vencidos = alertas[alertas["_dias"] < 0]
    criticos = alertas[(alertas["_dias"] >= 0) & (alertas["_dias"] <= ALERTA_CRITICO)]
    atencao  = alertas[(alertas["_dias"] > ALERTA_CRITICO) & (alertas["_dias"] <= ALERTA_ATENCAO)]

    for grupo, emoji, titulo in [
        (vencidos, "🔴", f"Vencidos ({len(vencidos)})"),
        (criticos, "🟠", f"Críticos — vence em até {ALERTA_CRITICO} dias ({len(criticos)})"),
        (atencao,  "🟡", f"Atenção — vence em até {ALERTA_ATENCAO} dias ({len(atencao)})"),
    ]:
        if grupo.empty:
            continue
        st.markdown(f"#### {emoji} {titulo}")
        for _, row in grupo.iterrows():
            dias = int(row["_dias"])
            prazo = f"Vencido há {abs(dias)}d" if dias < 0 else f"Vence em {dias}d"
            tipo_badge = "📋" if row.get("tipo_treinamento") == "NR" else "🎓"
            st.markdown(
                f"- {tipo_badge} **{row['nome_funcionario']}** · "
                f"{row['nr_codigo']} — {row['nr_nome'][:50]} · "
                f"{prazo} *(vencimento: {_fmt(str(row['data_vencimento']))})*"
            )


def _secao_conformidade() -> None:
    st.subheader("📊 Dashboard de Conformidade")

    funcionarios = _listar_funcionarios()
    total_funcs = len(funcionarios)
    if total_funcs == 0:
        st.info("📭 Nenhum funcionário ativo.")
        return

    df = listar_treinamentos()
    if df.empty:
        st.info("📭 Nenhum treinamento registrado ainda.")
        return

    hoje = date.today()
    df["_valido"] = df["data_vencimento"].apply(
        lambda v: True if not v or str(v).strip() in ("", "None", "nan")  # sem vencimento = sempre válido
        else (date.fromisoformat(str(v)) - hoje).days > 0
    )

    tab_nr, tab_outros = st.tabs(["📋 NRs Obrigatórias", "🎓 Outros Treinamentos"])

    with tab_nr:
        st.caption("Conformidade dos treinamentos NR por norma regulamentadora.")
        rows = []
        for cod, nome, validade in NRS:
            df_nr = df[df["nr_codigo"] == cod]
            funcs_ok   = df_nr[df_nr["_valido"]]["nome_funcionario"].nunique()
            funcs_venc = df_nr[~df_nr["_valido"]]["nome_funcionario"].nunique()
            total_reg  = len(df_nr)
            pct = round(funcs_ok / total_funcs * 100, 1) if total_funcs > 0 else 0.0
            rows.append({
                "NR": cod, "Treinamento": nome[:55],
                "Val.": f"{validade}m",
                "✅ Válidos": funcs_ok, "🔴 Vencidos": funcs_venc,
                "📋 Registros": total_reg, "Conf. %": pct,
                "Status": "🟢" if pct >= 80 else ("🟡" if pct >= 50 else "🔴"),
            })
        df_conf = pd.DataFrame(rows)
        st.dataframe(
            df_conf[["Status", "NR", "Treinamento", "Val.",
                     "✅ Válidos", "🔴 Vencidos", "📋 Registros", "Conf. %"]],
            width="stretch", hide_index=True,
        )
        try:
            import altair as alt
            st.altair_chart(
                alt.Chart(df_conf).mark_bar().encode(
                    x=alt.X("NR:N", title="NR"),
                    y=alt.Y("Conf. %:Q", scale=alt.Scale(domain=[0, 100])),
                    # alt.when (Altair >= 5.4): o Altair 6 não aceita alt.condition aninhado
                    color=alt.when(alt.datum["Conf. %"] >= 80).then(alt.value("#27ae60"))
                             .when(alt.datum["Conf. %"] >= 50).then(alt.value("#f39c12"))
                             .otherwise(alt.value("#c0392b")),
                    tooltip=["NR", "Treinamento", "Conf. %", "✅ Válidos", "🔴 Vencidos"],
                ).properties(height=260, title="Conformidade por NR"),
                width="stretch",
            )
        except ImportError:
            pass

    with tab_outros:
        st.caption("Resumo dos outros treinamentos registrados por funcionário.")
        df_o = df[df.get("tipo_treinamento", pd.Series(["NR"] * len(df))) == "OUTRO"] \
            if "tipo_treinamento" in df.columns else pd.DataFrame()
        if df_o.empty:
            st.info("📭 Nenhum outro treinamento registrado ainda.")
        else:
            # Tabela resumida por curso
            resumo = (
                df_o.groupby("nr_nome")
                .agg(
                    Registros=("id", "count"),
                    Funcionários=("nome_funcionario", "nunique"),
                    Válidos=("_valido", "sum"),
                )
                .reset_index()
                .rename(columns={"nr_nome": "Treinamento"})
            )
            resumo["Vencidos"] = resumo["Registros"] - resumo["Válidos"]
            st.dataframe(resumo, width="stretch", hide_index=True)


def _secao_importacao_lote_nr() -> None:
    """Importação em lote de certificados NR — planilha ou arquivo por arquivo."""
    from datetime import date as _date

    st.subheader("📦 Importação em Lote — Cursos NR")
    st.caption("Registre treinamentos de múltiplos colaboradores de uma vez após um treinamento coletivo.")

    aba_plan, aba_arq = st.tabs(["📊 Via Planilha", "📎 Arquivo por Arquivo"])

    with aba_plan:
        # Modelo
        dados_mod = {
            "funcionario":    ["LUIZ MIRANDA FELIPE JUNIOR", "LUIS CARLOS RODRIGUES TEIXEIRA DIAS"],
            "nr_codigo":      ["NR-31", "NR-31"],
            "nr_nome":        ["Atividades e Operações Agrícolas", "Atividades e Operações Agrícolas"],
            "data_realizacao":["15/05/2026", "15/05/2026"],
            "data_vencimento":["15/05/2028", "15/05/2028"],
            "carga_horaria":  [8, 8],
            "instrutor":      ["SENAR-MG", "SENAR-MG"],
            "instituicao":    ["SENAR", "SENAR"],
            "certificado_num":["CERT-001", "CERT-002"],
        }
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            pd.DataFrame(dados_mod).to_excel(w, index=False, sheet_name="Cursos NR")
        st.download_button("⬇️ Baixar modelo Excel", data=buf.getvalue(),
                           file_name="modelo_cursos_nr_lote.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           width="stretch")

        arq = st.file_uploader("📎 Upload da planilha", type=["xlsx","xls","csv"],
                               key="nr_lote_plan")
        if not arq:
            return

        try:
            df = (pd.read_csv(arq, dtype=str) if arq.name.endswith(".csv")
                  else pd.read_excel(arq, dtype=str))
            df.columns = [c.strip().lower().replace(" ","_") for c in df.columns]
            df = df.fillna("")
        except Exception as e:
            st.error(f"❌ Erro ao ler arquivo: {e}")
            return

        faltam = {"funcionario","nr_codigo","data_realizacao"} - set(df.columns)
        if faltam:
            st.error(f"❌ Colunas faltando: **{', '.join(sorted(faltam))}**")
            return

        df = df[df["funcionario"].str.strip() != ""]
        st.info(f"📋 **{len(df)} linha(s)** carregadas.")
        st.dataframe(df, width="stretch", hide_index=True)

        if st.button(f"💾 Importar {len(df)} curso(s)", key="nr_lote_salvar",
                     type="primary", width="stretch"):
            ok = err = 0
            with st.spinner("Importando..."):
                with get_connection() as conn:
                    _garantir_tabela(conn)
                    for _, row in df.iterrows():
                        try:
                            from datetime import datetime as _dt
                            def _parse_data(v):
                                for fmt in ("%d/%m/%Y","%Y-%m-%d","%d-%m-%Y"):
                                    try:
                                        return _dt.strptime(str(v).strip(), fmt).strftime("%Y-%m-%d")
                                    except Exception:
                                        pass
                                return str(v)[:10]

                            conn.execute("""
                                INSERT INTO cursos_nr
                                (nome_funcionario, nr_codigo, nr_nome, tipo_treinamento,
                                 data_realizacao, data_vencimento, carga_horaria,
                                 instrutor, instituicao, certificado_num, ativo)
                                VALUES (?,?,?,?,?,?,?,?,?,?,1)
                            """, (
                                str(row["funcionario"]).strip().upper(),
                                str(row.get("nr_codigo","")).strip(),
                                str(row.get("nr_nome","")).strip(),
                                "NR",
                                _parse_data(row.get("data_realizacao","")),
                                _parse_data(row.get("data_vencimento","")) if row.get("data_vencimento") else None,
                                int(float(row.get("carga_horaria",0) or 0)),
                                str(row.get("instrutor","")).strip(),
                                str(row.get("instituicao","")).strip(),
                                str(row.get("certificado_num","")).strip(),
                            ))
                            ok += 1
                        except Exception as _e:
                            err += 1
            if ok:
                st.success(f"✅ **{ok}** curso(s) registrado(s)!")
            if err:
                st.warning(f"⚠️ **{err}** com erro.")

    with aba_arq:
        st.caption("Upload de certificados individuais com formulário por arquivo.")
        with get_connection() as _c:
            _funcs = [r[0] for r in _c.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]

        arquivos = st.file_uploader("📎 Selecione os certificados",
                                    type=["pdf","jpg","jpeg","png"],
                                    accept_multiple_files=True,
                                    key="nr_lote_arqs")
        if not arquivos:
            return

        for arq_f in arquivos:
            with st.expander(f"📄 {arq_f.name}", expanded=True):
                c1, c2 = st.columns(2)
                with c1:
                    func_nr = st.selectbox("👤 Funcionário", _funcs, key=f"nr_la_f_{arq_f.name}")
                    nr_cod  = st.text_input("📋 Código NR (ex: NR-31)", key=f"nr_la_c_{arq_f.name}",
                                            help="Número da Norma Regulamentadora")
                    nr_nom  = st.text_input("📖 Nome do curso", key=f"nr_la_n_{arq_f.name}")
                with c2:
                    dt_rea  = st.date_input("📅 Data realização", value=_date.today(),
                                            key=f"nr_la_dr_{arq_f.name}", format="DD/MM/YYYY")
                    dt_venc = st.date_input("📅 Validade", value=None,
                                            key=f"nr_la_dv_{arq_f.name}", format="DD/MM/YYYY")
                    ch      = st.number_input("⏱️ Carga horária (h)", min_value=0, value=8,
                                             key=f"nr_la_ch_{arq_f.name}")

                if st.button("💾 Salvar", key=f"nr_la_sv_{arq_f.name}",
                             width="stretch", type="primary"):
                    try:
                        arq_bytes = arq_f.read()
                        with get_connection() as conn:
                            _garantir_tabela(conn)
                            conn.execute("""
                                INSERT INTO cursos_nr
                                (nome_funcionario, nr_codigo, nr_nome, tipo_treinamento,
                                 data_realizacao, data_vencimento, carga_horaria,
                                 certificado_blob, certificado_nome, certificado_mime, ativo)
                                VALUES (?,?,?,?,?,?,?,?,?,?,1)
                            """, (
                                func_nr, nr_cod, nr_nom, "NR",
                                str(dt_rea),
                                str(dt_venc) if dt_venc else None,
                                ch, arq_bytes, arq_f.name, arq_f.type or "application/pdf",
                            ))
                        st.success(f"✅ {arq_f.name} salvo!")
                    except Exception as _e:
                        st.error(f"Erro: {_e}")


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_cursos_nr() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    _criar_tabelas()

    cabecalho_pagina(
        "Cursos e Treinamentos",
        subtitulo=(
            "Controle de **NRs obrigatórias** (NR-01, 06, 07, 11, 12, 17, 23, 26, 31, 35) "
            "e **outros treinamentos** (Direção Defensiva, MOPP, Primeiros Socorros, etc.)."
        ),
        icone="🎓",
    )

    # Badge de alertas
    try:
        df_check = listar_treinamentos()
        if not df_check.empty:
            df_check["_d"] = df_check["data_vencimento"].apply(_dias_ate_vencer)
            n = int((df_check["_d"].notna() & (df_check["_d"] <= ALERTA_ATENCAO)).sum())
            if n > 0:
                st.warning(
                    f"⚠️ **{n} treinamento(s)** vencido(s) ou vencendo em até "
                    f"{ALERTA_ATENCAO} dias. Veja a aba **🚨 Alertas**."
                )
    except Exception:
        pass

    tab1, tab2, tab3, tab4, tab5, tab_lote = st.tabs([
        "📝 Registrar",
        "🔍 Consultar",
        "👤 Por Funcionário",
        "🚨 Alertas",
        "📊 Conformidade",
        "📦 Importar em Lote",
    ])

    with tab1:
        _secao_registrar()
    with tab2:
        _secao_consultar()
    with tab3:
        _secao_por_funcionario()
    with tab4:
        _secao_alertas()
    with tab5:
        _secao_conformidade()
    with tab_lote:
        _secao_importacao_lote_nr()
