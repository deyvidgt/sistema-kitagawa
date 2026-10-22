# -*- coding: utf-8 -*-
"""
utils/epi.py
=============
Interface Streamlit do módulo de EPI — Sistema Kitagawa.

Módulo dividido em 2026.4:
  • epi_db.py  — constantes, schema e helpers de banco
  • epi_pdf.py — geração da Ficha de EPI em PDF
  • epi.py     — 4 seções de UI + ponto de entrada aba_epi()

Fundamento legal: NR-6 (Portaria MTE 3.214/78).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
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
    _audit = None

from utils.db import get_connection
from utils.formatadores import formatar_data
from utils.download_utils import download_button as _st_download_button

from utils.epi_db import (
    TIPOS_EPI, TAMANHOS_PADRAO,
    DIAS_ALERTA_VENCIMENTO, ESTOQUE_MINIMO_PADRAO,
    _criar_tabelas, _listar_funcionarios_ativos, _listar_epis_ativos,
    _fmt_data, _df_to_excel, _sp,
)
from utils.epi_pdf import gerar_catalogo_epi_pdf, gerar_ficha_epi_pdf

try:
    from utils.uploads_manager import salvar_arquivo_disco as _salvar_epi_disco
    _UPLOADS_OK = True
except Exception:
    _UPLOADS_OK = False
from utils.tooltips import tip

logger = logging.getLogger(__name__)


def _secao_catalogo() -> None:
    """Gerencia o catálogo de EPIs disponíveis."""
    st.subheader("🛡️ Catálogo de EPIs")
    st.caption("Cadastre e gerencie os EPIs disponíveis na empresa, com número de CA e estoque.")

    # ── Formulário de cadastro ────────────────────────────────────────────────
    with st.expander("➕ Cadastrar Novo EPI", expanded=False):
        with st.form("form_novo_epi", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                nome_epi   = st.text_input("🏷️ Nome / Descrição *", max_chars=100, key="epi_nome",
                                           placeholder="Ex: Capacete aba frontal branco")
                tipo_epi   = st.selectbox("📂 Tipo", TIPOS_EPI, key="epi_tipo")
                ca_num     = st.text_input("🔖 Número do CA", max_chars=30, key="epi_ca",
                                           placeholder="Ex: CA 12345")
                ca_val     = st.date_input("📅 Validade do CA", value=None, key="epi_ca_val",
                                           help="Data de vencimento da certificação do MTE.",
                                           min_value=date.today(), format="DD/MM/YYYY")
            with c2:
                descricao  = st.text_area("📝 Descrição técnica", max_chars=300, key="epi_desc",
                                          height=80, placeholder="Especificações técnicas, materiais, norma...")
                estoque    = st.number_input("📦 Quantidade em estoque", min_value=0, max_value=9999,
                                             value=0, step=1, key="epi_estoque")
                est_min    = st.number_input("⚠️ Estoque mínimo", min_value=0, max_value=999,
                                             value=ESTOQUE_MINIMO_PADRAO, step=1, key="epi_est_min",
                                             help="Será emitido alerta quando o estoque cair abaixo deste valor.")

            if st.form_submit_button("💾 Cadastrar EPI", type="primary", width="stretch"):
                if not nome_epi.strip():
                    st.error("❌ O nome do EPI é obrigatório.")
                else:
                    try:
                        with get_connection() as conn:
                            conn.execute(
                                """
                                INSERT INTO epis (nome, tipo, ca_numero, ca_validade, descricao,
                                                  estoque, estoque_minimo, ativo)
                                VALUES (?,?,?,?,?,?,?,1)
                                """,
                                (
                                    nome_epi.strip(), tipo_epi,
                                    ca_num.strip(),
                                    str(ca_val) if ca_val else "",
                                    descricao.strip(), estoque, est_min,
                                ),
                            )
                        st.success(f"✅ EPI **{nome_epi}** cadastrado com sucesso!")
                        try:
                            if _audit:
                                _audit.registrar_criacao("epis", 0, {"nome": nome_epi, "tipo": tipo_epi, "ca_numero": ca_num})
                        except Exception:
                            logger.warning("auditoria não registrada (epis)", exc_info=True)
                        st.rerun()
                    except Exception as e:
                        _exibir_erro(e, "EPI")

    # ── Listagem ──────────────────────────────────────────────────────────────
    st.divider()
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT id, nome, tipo, ca_numero, ca_validade, descricao,
                       estoque, estoque_minimo, ativo
                FROM epis ORDER BY nome
                """,
                conn,
            )
    except Exception as e:
        _exibir_erro(e, "EPI")
        return

    if df.empty:
        st.info("Nenhum EPI cadastrado ainda. Use o formulário acima para começar.")
        return

    hoje = date.today()

    # Métricas rápidas
    mc1, mc2, mc3, mc4 = st.columns(4)
    ativos       = df[df["ativo"] == 1]
    # ✅ FIX BUG #19: strptime sem try/except crashava com datas malformadas
    # (ex: '2024-13-01', '00-00-0000'). Adicionado fallback para False em caso de erro.
    def _ca_vencido(v: str) -> bool:
        if not v:
            return False
        try:
            return datetime.strptime(v[:10], "%Y-%m-%d").date() < hoje
        except Exception:
            return False

    vencidos_ca  = ativos[ativos["ca_validade"].apply(_ca_vencido)]
    estoque_baixo = ativos[
        ativos.apply(lambda r: int(r["estoque"] or 0) < int(r["estoque_minimo"] or 0), axis=1)
    ]

    mc1.metric("Total de EPIs", len(ativos))
    mc2.metric("Estoque total (un.)", int(ativos["estoque"].fillna(0).sum()))
    mc3.metric("CAs vencidos", len(vencidos_ca), delta=len(vencidos_ca) if len(vencidos_ca) else None,
               delta_color="inverse" if len(vencidos_ca) else "off")
    mc4.metric("Estoque baixo", len(estoque_baixo),
               delta=len(estoque_baixo) if len(estoque_baixo) else None,
               delta_color="inverse" if len(estoque_baixo) else "off")

    st.divider()

    # Filtro
    col_f1, col_f2 = st.columns(2)
    filtro_tipo    = col_f1.selectbox("Filtrar por tipo", ["Todos"] + TIPOS_EPI, key="cat_filtro_tipo")
    filtro_status  = col_f2.selectbox("Status", ["Ativos", "Inativos", "Todos"], key="cat_filtro_status")

    df_view = df.copy()
    if filtro_tipo != "Todos":
        df_view = df_view[df_view["tipo"] == filtro_tipo]
    if filtro_status == "Ativos":
        df_view = df_view[df_view["ativo"] == 1]
    elif filtro_status == "Inativos":
        df_view = df_view[df_view["ativo"] == 0]

    # Formatação para exibição
    def _status_ca(row):
        v = row.get("ca_validade", "")
        if not v:
            return "—"
        try:
            dt = datetime.strptime(v[:10], "%Y-%m-%d").date()
            if dt < hoje:
                return f"⛔ Vencido ({_fmt_data(v)})"
            elif (dt - hoje).days <= DIAS_ALERTA_VENCIMENTO:
                return f"⚠️ Vence em {(dt - hoje).days}d ({_fmt_data(v)})"
            return f"✅ {_fmt_data(v)}"
        except Exception:
            return v

    def _status_estoque(row):
        est  = int(row.get("estoque", 0) or 0)
        minn = int(row.get("estoque_minimo", 0) or 0)
        if est <= 0:
            return f"🔴 {est} (sem estoque)"
        elif est < minn:
            return f"🟡 {est} (mín: {minn})"
        return f"🟢 {est}"

    df_show = df_view.copy()
    df_show["CA / Validade"] = df_show.apply(_status_ca, axis=1)
    df_show["Estoque"]       = df_show.apply(_status_estoque, axis=1)
    df_show["Status"]        = df_show["ativo"].map({1: "✅ Ativo", 0: "❌ Inativo"})

    st.dataframe(
        df_show[["nome", "tipo", "ca_numero", "CA / Validade", "Estoque", "Status"]].rename(
            columns={"nome": "EPI", "tipo": "Tipo", "ca_numero": "Num. CA"}
        ),
        width="stretch", hide_index=True,
    )

    # ── Editar / excluir ──────────────────────────────────────────────────────
    st.divider()
    st.markdown("**✏️ Editar ou excluir EPI**")
    epi_opts = {f"{r['nome']} (CA {r['ca_numero'] or 'sem CA'})"
                + ("" if r["ativo"] == 1 else " — inativo"): r["id"]
                for _, r in df.iterrows()}
    sel_epi_key = st.selectbox("Selecione o EPI", list(epi_opts.keys()), key="cat_edit_sel")
    sel_id      = epi_opts[sel_epi_key]
    row_sel     = df[df["id"] == sel_id].iloc[0]
    k = f"cat_ed_{sel_id}"  # chaves por EPI: trocar a seleção recarrega os valores

    ec1, ec2 = st.columns(2)
    with ec1:
        ed_nome = st.text_input("🏷️ Nome / Descrição *", value=row_sel["nome"] or "", max_chars=100,
                                key=f"{k}_nome")
        tipo_atual = row_sel["tipo"] if row_sel["tipo"] in TIPOS_EPI else "Outros"
        ed_tipo = st.selectbox("📂 Tipo", TIPOS_EPI, index=TIPOS_EPI.index(tipo_atual), key=f"{k}_tipo")
        ed_ca = st.text_input("🔖 Número do CA", value=row_sel["ca_numero"] or "", max_chars=30,
                              key=f"{k}_ca")
        try:
            _val_atual = datetime.strptime(str(row_sel["ca_validade"])[:10], "%Y-%m-%d").date()
        except ValueError:
            _val_atual = None
        ed_val = st.date_input("📅 Validade do CA", value=_val_atual, format="DD/MM/YYYY", key=f"{k}_val")
    with ec2:
        ed_desc = st.text_area("📝 Descrição técnica", value=row_sel.get("descricao") or "", max_chars=300,
                               height=80, key=f"{k}_desc")
        ed_est = st.number_input("📦 Estoque", min_value=0, value=int(row_sel["estoque"] or 0), key=f"{k}_est")
        ed_min = st.number_input("⚠️ Estoque mínimo", min_value=0, value=int(row_sel["estoque_minimo"] or 0),
                                 key=f"{k}_min")
        ed_ativo = st.checkbox("✅ Ativo (aparece para entrega)", value=bool(row_sel["ativo"]), key=f"{k}_ativo")

    if st.button("💾 Salvar alterações", key="cat_salvar", type="primary"):
        if not ed_nome.strip():
            st.error("❌ O nome do EPI é obrigatório.")
        else:
            try:
                with get_connection() as conn:
                    conn.execute(
                        "UPDATE epis SET nome=?, tipo=?, ca_numero=?, ca_validade=?, descricao=?, estoque=?, "
                        "estoque_minimo=?, ativo=?, updated_at=datetime('now','localtime') WHERE id=?",
                        (ed_nome.strip(), ed_tipo, ed_ca.strip(), str(ed_val) if ed_val else "",
                         ed_desc.strip(), ed_est, ed_min, 1 if ed_ativo else 0, sel_id),
                    )
                st.success(f"✅ EPI **{ed_nome.strip()}** atualizado!")
                st.rerun()
            except Exception as e:
                _exibir_erro(e, ctx="salvar o EPI")

    with st.expander("🗑️ Excluir este EPI"):
        try:
            with get_connection() as conn:
                n_entregas = conn.execute("SELECT COUNT(*) FROM entrega_epi WHERE epi_id=?",
                                          (sel_id,)).fetchone()[0]
        except Exception:
            n_entregas = 0
        if n_entregas:
            st.info(f"Este EPI tem **{n_entregas} entrega(s)** registrada(s) e não pode ser excluído — "
                    "a NR-6 exige guardar o histórico. Desmarque **Ativo** acima para tirá-lo das listas.")
        else:
            st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
            confirmar = st.checkbox(f"Confirmar exclusão de {row_sel['nome']}", key=f"{k}_conf")
            if st.button("🗑️ Remover", key="cat_excluir_btn", type="secondary", disabled=not confirmar):
                try:
                    with get_connection() as conn:
                        conn.execute("DELETE FROM epis WHERE id=?", (sel_id,))
                    try:
                        if _audit:
                            _audit.registrar_exclusao("epis", int(sel_id), {"nome": row_sel["nome"],
                                                                             "ca_numero": row_sel["ca_numero"]})
                    except Exception:
                        logger.warning("auditoria não registrada (epis)", exc_info=True)
                    st.success(f"✅ EPI **{row_sel['nome']}** excluído.")
                    st.rerun()
                except Exception as e:
                    _exibir_erro(e, ctx="excluir o EPI")

    # Export
    st.divider()
    _cols_exp = df_view[["nome", "tipo", "ca_numero", "ca_validade", "estoque", "estoque_minimo"]]
    c_xls, c_pdf = st.columns(2)
    with c_xls:
        _st_download_button(
            "📥 Exportar Catálogo Excel",
            data=_df_to_excel(_cols_exp.rename(
                columns={"nome":"EPI","tipo":"Tipo","ca_numero":"Num. CA",
                         "ca_validade":"Val. CA","estoque":"Estoque","estoque_minimo":"Mínimo"}
            ), sheet="Catálogo EPI"),
            file_name=f"catalogo_epi_{date.today()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
        )
    with c_pdf:
        _st_download_button(
            "📄 Exportar Catálogo PDF",
            data=gerar_catalogo_epi_pdf(df_view.to_dict(orient="records")),
            file_name=f"catalogo_epi_{date.today()}.pdf",
            mime="application/pdf",
            width="stretch",
        )


def _secao_entrega() -> None:
    """Registra a entrega (ou devolução) de EPI para um funcionário."""
    st.subheader("📋 Registrar Entrega de EPI")
    st.caption("Toda entrega gera registro auditável. A ficha pode ser impressa para assinatura do colaborador.")

    funcionarios = _listar_funcionarios_ativos()
    df_epis      = _listar_epis_ativos()

    if not funcionarios:
        st.warning("Nenhum funcionário ativo cadastrado.")
        return
    if df_epis.empty:
        st.warning("Nenhum EPI cadastrado no catálogo. Cadastre na aba **Catálogo de EPIs** primeiro.")
        return

    epi_opts = {f"{r['nome']} (CA {r['ca_numero'] or 'sem CA'}) — estoque: {r['estoque']}": r["id"]
                for _, r in df_epis.iterrows()}


    # Funcionário e botão da ficha FORA do form (dentro do form a troca só chega ao código no envio)
    _col_func, _col_ficha = st.columns([3, 2])
    with _col_func:
        _kfa_epi = st.session_state.get("kitagawa_func_ativo")
        func_sel = st.selectbox("👤 Funcionário *", funcionarios, key="ent_func",
                                index=funcionarios.index(_kfa_epi) if _kfa_epi in funcionarios else 0)
        if func_sel:
            st.session_state["kitagawa_func_ativo"] = func_sel
    with _col_ficha:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if func_sel and st.button(f"📁 Ver ficha de {func_sel}", key="ficha_btn_epi",
                                  type="secondary", width="stretch"):
            st.session_state["_navegar_para_aba"] = "Ficha do Funcionário"
            st.rerun()

    with st.form("form_entrega_epi", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            epi_sel_key = st.selectbox("🛡️ EPI *", list(epi_opts.keys()), key="ent_epi")

            tamanho     = st.selectbox("📏 Tamanho", TAMANHOS_PADRAO, key="ent_tam")
            quantidade  = st.number_input("📦 Quantidade", min_value=1, max_value=100,
                                          value=1, step=1, key="ent_qtd")
        with c2:
            data_ent    = st.date_input("📅 Data de Entrega *", value=date.today(), key="ent_data", format="DD/MM/YYYY")
            data_val    = st.date_input("⏳ Validade do EPI (do item entregue)",
                                        value=None, key="ent_val",
                                        help="Data de validade do item (ex: respirador). Deixe em branco se não aplicável.",
                                        min_value=date.today(), format="DD/MM/YYYY")
            responsavel = st.text_input("👔 Responsável pela entrega", max_chars=100, key="ent_resp",
                                        placeholder="Nome do encarregado / RH")
            observacao  = st.text_area("💬 Observações", max_chars=300, key="ent_obs",
                                       height=68, placeholder="Motivo de substituição, condições do EPI...")

        sub = st.form_submit_button("💾 Registrar Entrega", type="primary", width="stretch")

    if sub:
        epi_id = epi_opts[epi_sel_key]
        epi_info = df_epis[df_epis["id"] == epi_id].iloc[0]

        if int(epi_info["estoque"] or 0) < quantidade:
            st.error(
                f"❌ Estoque insuficiente. Disponível: **{int(epi_info['estoque'] or 0)}** unidade(s). "
                "Atualize o estoque no catálogo antes de registrar a entrega."
            )
            return

        try:
            with get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO entrega_epi
                    (funcionario, epi_id, tamanho, quantidade, data_entrega,
                     data_validade, responsavel, observacao)
                    VALUES (?,?,?,?,?,?,?,?)
                    """,
                    (
                        func_sel, epi_id, tamanho, quantidade,
                        str(data_ent),
                        str(data_val) if data_val else "",
                        responsavel.strip(), observacao.strip(),
                    ),
                )
                # Decrementar estoque
                conn.execute(
                    "UPDATE epis SET estoque = MAX(0, estoque - ?), updated_at=datetime('now','localtime') WHERE id=?",
                    (quantidade, epi_id),
                )
            st.success(
                f"✅ Entrega registrada: **{int(quantidade)}x {epi_info['nome']}** "
                f"para **{func_sel}** em {_fmt_data(str(data_ent))}."
            )
            try:
                if _audit:
                    _audit.registrar_criacao("entrega_epi", 0, {
                        "funcionario": func_sel,
                        "epi": epi_info["nome"],
                        "quantidade": int(quantidade),
                        "data_entrega": str(data_ent),
                        "responsavel": responsavel.strip(),
                    })
            except Exception:
                logger.warning("auditoria não registrada (entrega_epi)", exc_info=True)
            st.info("💡 Acesse a aba **Ficha por Funcionário** para gerar o PDF de assinatura.")
            st.session_state.pop("_ent_ficha_pdf", None)  # ficha gerada antes ficou desatualizada
            st.rerun()
        except Exception as e:
            _exibir_erro(e, "EPI")
            logger.exception("epi.entrega: %s", e)

    # Ficha de Controle e Entrega de EPI (PDF para assinatura) do funcionário selecionado
    if func_sel and st.button(f"🖨️ Gerar ficha de EPI (PDF) — {func_sel}", key="ent_gerar_ficha", width="stretch"):
        try:
            with get_connection() as conn:
                df_ent = pd.read_sql(
                    """
                    SELECT ep.nome as nome_epi, ep.ca_numero, e.quantidade,
                           e.data_entrega, e.data_validade, e.devolvido, e.data_devolucao
                    FROM entrega_epi e
                    JOIN epis ep ON ep.id = e.epi_id
                    WHERE e.funcionario = ?
                    ORDER BY e.data_entrega, e.id
                    """,
                    conn, params=[func_sel],
                )
                row_func = conn.execute(
                    "SELECT COALESCE(funcao,''), COALESCE(equipe,''), "
                    "COALESCE(matricula,''), COALESCE(data_admissao,'') "
                    "FROM funcionarios WHERE nome=?",
                    (func_sel,),
                ).fetchone() or ("", "", "", "")
            st.session_state["_ent_ficha_pdf"] = (func_sel, gerar_ficha_epi_pdf(
                funcionario=func_sel, funcao=row_func[0], setor=row_func[1],
                matricula=row_func[2], data_adm=row_func[3],
                entregas=df_ent.to_dict(orient="records"),
            ))
        except Exception as e:
            _exibir_erro(e, ctx="gerar a ficha de EPI")
    _ficha_pdf = st.session_state.get("_ent_ficha_pdf")
    if _ficha_pdf and _ficha_pdf[0] == func_sel:
        _st_download_button(
            f"📄 Baixar ficha de EPI — {func_sel}",
            data=_ficha_pdf[1],
            file_name=f"ficha_epi_{func_sel.replace(' ','_')}_{date.today()}.pdf",
            mime="application/pdf",
            type="primary",
            key="ent_baixar_ficha",
        )
        botao_imprimir_pdf(_ficha_pdf[1])

    # ── Devoluções ────────────────────────────────────────────────────────────
    st.divider()
    st.markdown("**↩️ Registrar Devolução**")
    st.caption("Marque quando o colaborador devolve ou troca um EPI.")

    try:
        with get_connection() as conn:
            df_pend = pd.read_sql(
                """
                SELECT e.id, e.funcionario, ep.nome as nome_epi,
                       e.tamanho, e.quantidade, e.data_entrega
                FROM entrega_epi e
                JOIN epis ep ON ep.id = e.epi_id
                WHERE e.devolvido = 0
                ORDER BY e.funcionario, e.data_entrega DESC
                """,
                conn,
            )
    except Exception:
        df_pend = pd.DataFrame()

    if df_pend.empty:
        st.info("Nenhuma entrega pendente de devolução.")
        return

    dev_opts = {
        f"{r['funcionario']} — {r['nome_epi']} (tam: {r['tamanho'] or '—'}, "
        f"entregue em {_fmt_data(r['data_entrega'])})": r["id"]
        for _, r in df_pend.iterrows()
    }
    sel_dev = st.selectbox("Selecione o registro a devolver", list(dev_opts.keys()), key="dev_sel")
    motivo_dev = st.text_input("Motivo / observação da devolução", max_chars=200, key="dev_motivo",
                               placeholder="Ex: Desgaste, substituição, término do vínculo...")

    if st.button("↩️ Confirmar Devolução", key="btn_dev"):
        reg_id = dev_opts[sel_dev]
        try:
            with get_connection() as conn:
                reg = conn.execute(
                    "SELECT epi_id, quantidade FROM entrega_epi WHERE id=?", (reg_id,)
                ).fetchone()
                if reg:
                    conn.execute(
                        """
                        UPDATE entrega_epi
                        SET devolvido=1, data_devolucao=?, motivo_troca=?
                        WHERE id=?
                        """,
                        (str(date.today()), motivo_dev.strip(), reg_id),
                    )
                    # Repor estoque
                    conn.execute(
                        "UPDATE epis SET estoque = estoque + ?, updated_at=datetime('now','localtime') WHERE id=?",
                        (reg[1], reg[0]),
                    )
            st.success("✅ Devolução registrada e estoque atualizado.")
            st.session_state.pop("_ent_ficha_pdf", None)
            st.rerun()
        except Exception as e:
            _exibir_erro(e, "EPI")


def _secao_ficha() -> None:
    """Exibe e gera PDF da ficha de EPI por funcionário."""
    st.subheader("👤 Ficha de EPI por Funcionário")
    st.caption("Visualize o histórico completo de EPIs entregues e gere o PDF para assinatura (NR-6).")

    funcionarios = _listar_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo.")
        return

    func_sel = st.selectbox("👤 Selecione o funcionário", funcionarios, key="ficha_func")
    mostrar_devolvidos = st.checkbox("Incluir EPIs já devolvidos", key="ficha_devol")

    try:
        with get_connection() as conn:
            where_dev = "" if mostrar_devolvidos else "AND e.devolvido = 0"
            df_ficha = pd.read_sql(
                f"""
                SELECT ep.nome as nome_epi, ep.ca_numero, e.tamanho,
                       e.quantidade, e.data_entrega, e.data_validade,
                       e.devolvido, e.data_devolucao, e.motivo_troca,
                       e.responsavel, e.observacao
                FROM entrega_epi e
                JOIN epis ep ON ep.id = e.epi_id
                WHERE e.funcionario = ? {where_dev}
                ORDER BY e.data_entrega DESC
                """,
                conn, params=[func_sel],
            )

            # Dados do funcionário
            row_func = conn.execute(
                "SELECT COALESCE(funcao,'') as funcao, COALESCE(equipe,'') as equipe, "
                "COALESCE(matricula,'') as matricula, "
                "COALESCE(data_admissao,'') as data_admissao "
                "FROM funcionarios WHERE nome=?",
                (func_sel,),
            ).fetchone()
    except Exception as e:
        _exibir_erro(e, "EPI")
        return

    funcao    = row_func[0] if row_func else ""
    setor     = row_func[1] if row_func else ""
    matricula = row_func[2] if row_func else ""
    data_adm  = row_func[3] if row_func else ""

    if df_ficha.empty:
        st.info(f"Nenhum EPI registrado para **{func_sel}**.")
    else:
        # Formatação
        df_show = df_ficha.copy()
        df_show["data_entrega"]  = df_show["data_entrega"].apply(_fmt_data)
        df_show["data_validade"] = df_show["data_validade"].apply(lambda v: _fmt_data(v) if v else "—")
        df_show["devolvido"]     = df_show["devolvido"].map({0: "Em uso", 1: "✅ Devolvido"})
        df_show["data_devolucao"] = df_show["data_devolucao"].apply(lambda v: _fmt_data(v) if v else "—")

        st.dataframe(
            df_show[["nome_epi","ca_numero","tamanho","quantidade",
                     "data_entrega","data_validade","devolvido","data_devolucao"]].rename(
                columns={
                    "nome_epi": "EPI", "ca_numero": "CA",
                    "tamanho": "Tam.", "quantidade": "Qtd.",
                    "data_entrega": "Dt. Entrega", "data_validade": "Validade",
                    "devolvido": "Status", "data_devolucao": "Dt. Devolução",
                }
            ),
            width="stretch", hide_index=True,
        )

        # Métricas
        em_uso = df_ficha[df_ficha["devolvido"] == 0]
        mc1, mc2, mc3 = st.columns(3)
        mc1.metric("Total de entregas", len(df_ficha))
        mc2.metric("EPIs em uso", len(em_uso))
        mc3.metric("Devolvidos", len(df_ficha) - len(em_uso))

        # PDF
        st.divider()
        lista_entregas = df_ficha.to_dict(orient="records")
        with st.spinner("⏳ Aguarde — gerando arquivo..."):
            pdf_bytes = gerar_ficha_epi_pdf(
            funcionario=func_sel,
            funcao=funcao, setor=setor, matricula=matricula,
            entregas=lista_entregas,
            data_adm=data_adm,
        )
        _nome_pdf = f"ficha_epi_{func_sel.replace(' ','_')}_{date.today()}.pdf"

        # Salva automaticamente na pasta uploads/Ficha de EPI/
        if _UPLOADS_OK:
            try:
                _salvar_epi_disco(
                    tipo_doc="Ficha de EPI",
                    nome_arquivo=_nome_pdf,
                    conteudo=pdf_bytes,
                    nome_funcionario=func_sel,
                    sobrescrever=True,
                )
            except Exception as _e_disco:
                logger.warning("epi: falha ao salvar ficha em disco: %s", _e_disco)

        # Salva também na pasta individual do funcionário
        try:
            from utils.uploads_manager import salvar_documento_funcionario as _sdf
            _sdf(func_sel, "Ficha de EPI", _nome_pdf, pdf_bytes, sobrescrever=True)
        except Exception as _e2:
            logger.debug("epi: pasta funcionario falhou: %s", _e2)

        _st_download_button(
            f"📄 Baixar Ficha EPI — {func_sel}",
            data=pdf_bytes,
            file_name=_nome_pdf,
            mime="application/pdf",
            type="primary",
        )
        botao_imprimir_pdf(pdf_bytes)
        try:
            from utils.assinaturas import botao_enviar_assinatura as _assinar
        except ImportError:
            from assinaturas import botao_enviar_assinatura as _assinar
        _assinar("recibo_epi", func_sel, f"Ficha de EPI ({date.today().strftime('%d/%m/%Y')})",
                 _nome_pdf, pdf_bytes, key="epi_assinar")

    # Export Excel
    if not df_ficha.empty:
        _st_download_button(
            "📊 Exportar Excel",
            data=_df_to_excel(df_ficha.rename(columns={
                "nome_epi": "EPI", "ca_numero": "CA",
                "tamanho": "Tamanho", "quantidade": "Quantidade",
                "data_entrega": "Dt. Entrega", "data_validade": "Validade",
                "devolvido": "Devolvido (0/1)", "data_devolucao": "Dt. Devolução",
                "responsavel": "Responsável", "observacao": "Observação",
            }), sheet="Ficha EPI"),
            file_name=f"ficha_epi_{func_sel.replace(' ','_')}_{date.today()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


def _secao_alertas() -> None:
    """Painel de alertas de vencimento de CA e estoque baixo."""
    st.subheader("⚠️ Alertas de EPI")
    st.caption("Monitore vencimentos de Certificado de Aprovação (CA) e níveis críticos de estoque.")

    hoje       = date.today()
    limite_alerta = hoje + timedelta(days=DIAS_ALERTA_VENCIMENTO)

    try:
        with get_connection() as conn:
            df_ca = pd.read_sql(
                """
                SELECT nome, tipo, ca_numero, ca_validade, estoque
                FROM epis WHERE ativo=1 AND ca_validade != '' ORDER BY ca_validade
                """,
                conn,
            )
            df_est = pd.read_sql(
                "SELECT nome, tipo, estoque, estoque_minimo FROM epis WHERE ativo=1 ORDER BY nome",
                conn,
            )
            df_epi_val = pd.read_sql(
                """
                SELECT e.funcionario, ep.nome as nome_epi, e.data_validade, e.tamanho
                FROM entrega_epi e
                JOIN epis ep ON ep.id = e.epi_id
                WHERE e.devolvido=0 AND e.data_validade != ''
                ORDER BY e.data_validade
                """,
                conn,
            )
    except Exception as ex:
        st.error(f"Erro: {ex}")
        return

    # ── CA vencidos ou próximos do vencimento ─────────────────────────────────
    st.markdown("### 📜 Certificados de Aprovação (CA)")
    if df_ca.empty:
        st.info("Nenhum CA registrado no catálogo.")
    else:
        def _classif(v: str):
            try:
                dt = datetime.strptime(v[:10], "%Y-%m-%d").date()
                if dt < hoje:
                    return "⛔ Vencido"
                elif dt <= limite_alerta:
                    return f"⚠️ Vence em {(dt - hoje).days}d"
                return "✅ OK"
            except Exception:
                return "—"

        df_ca["Status CA"]      = df_ca["ca_validade"].apply(_classif)
        df_ca["ca_validade_br"] = df_ca["ca_validade"].apply(_fmt_data)

        vencidos  = df_ca[df_ca["Status CA"].str.startswith("⛔")]
        proximos  = df_ca[df_ca["Status CA"].str.startswith("⚠️")]
        ok_ca     = df_ca[df_ca["Status CA"].str.startswith("✅")]

        c1, c2, c3 = st.columns(3)
        c1.metric("CAs vencidos",    len(vencidos),  delta=len(vencidos) or None,  delta_color="inverse" if len(vencidos) else "off")
        c2.metric("Vencem em 30d",   len(proximos),  delta=len(proximos) or None,   delta_color="inverse" if len(proximos) else "off")
        c3.metric("CAs em dia",      len(ok_ca))

        if not vencidos.empty:
            st.error("**⛔ CAs VENCIDOS — regularização imediata necessária:**")
            st.dataframe(vencidos[["nome","tipo","ca_numero","ca_validade_br","estoque"]].rename(
                columns={"nome":"EPI","tipo":"Tipo","ca_numero":"CA","ca_validade_br":"Validade","estoque":"Estoque"}
            ), width="stretch", hide_index=True)

        if not proximos.empty:
            st.warning("**⚠️ CAs próximos do vencimento:**")
            st.dataframe(proximos[["nome","tipo","ca_numero","ca_validade_br","Status CA","estoque"]].rename(
                columns={"nome":"EPI","tipo":"Tipo","ca_numero":"CA","ca_validade_br":"Validade","Status CA":"Status","estoque":"Estoque"}
            ), width="stretch", hide_index=True)

    # ── Estoque crítico ───────────────────────────────────────────────────────
    st.divider()
    st.markdown("### 📦 Estoque")

    if not df_est.empty:
        df_est["estoque"]        = pd.to_numeric(df_est["estoque"], errors="coerce").fillna(0).astype(int)
        df_est["estoque_minimo"] = pd.to_numeric(df_est["estoque_minimo"], errors="coerce").fillna(0).astype(int)
        df_critico = df_est[df_est["estoque"] < df_est["estoque_minimo"]]
        df_zerado  = df_critico[df_critico["estoque"] <= 0]
        df_baixo   = df_critico[df_critico["estoque"] > 0]

        ec1, ec2 = st.columns(2)
        ec1.metric("Sem estoque",    len(df_zerado),  delta=len(df_zerado) or None,  delta_color="inverse" if len(df_zerado) else "off")
        ec2.metric("Estoque abaixo do mínimo", len(df_baixo), delta=len(df_baixo) or None, delta_color="inverse" if len(df_baixo) else "off")

        if not df_zerado.empty:
            st.error("**🔴 EPIs SEM ESTOQUE:**")
            st.dataframe(df_zerado[["nome","tipo","estoque","estoque_minimo"]].rename(
                columns={"nome":"EPI","tipo":"Tipo","estoque":"Estoque","estoque_minimo":"Mínimo"}
            ), width="stretch", hide_index=True)

        if not df_baixo.empty:
            st.warning("**🟡 Estoque abaixo do mínimo:**")
            st.dataframe(df_baixo[["nome","tipo","estoque","estoque_minimo"]].rename(
                columns={"nome":"EPI","tipo":"Tipo","estoque":"Estoque","estoque_minimo":"Mínimo"}
            ), width="stretch", hide_index=True)

        if df_critico.empty:
            st.success("✅ Todos os EPIs estão com estoque acima do mínimo configurado.")

    # ── Validade dos itens entregues ──────────────────────────────────────────
    st.divider()
    st.markdown("### ⏳ Validade dos EPIs entregues (em uso)")

    if df_epi_val.empty:
        st.info("Nenhum EPI em uso com data de validade registrada.")
    else:
        def _classif_item(v: str):
            try:
                dt = datetime.strptime(v[:10], "%Y-%m-%d").date()
                if dt < hoje:
                    return "⛔ Vencido"
                elif dt <= limite_alerta:
                    return f"⚠️ {(dt - hoje).days}d"
                return "✅ OK"
            except Exception:
                return "—"

        df_epi_val["Status"]   = df_epi_val["data_validade"].apply(_classif_item)
        df_epi_val["Validade"] = df_epi_val["data_validade"].apply(_fmt_data)
        df_crit_itens = df_epi_val[~df_epi_val["Status"].str.startswith("✅")]

        if df_crit_itens.empty:
            st.success("✅ Todos os itens em uso estão dentro da validade.")
        else:
            st.warning(f"**{len(df_crit_itens)} item(s) vencido(s) ou próximos do vencimento:**")
            st.dataframe(
                df_crit_itens[["funcionario","nome_epi","tamanho","Validade","Status"]].rename(
                    columns={"funcionario":"Funcionário","nome_epi":"EPI","tamanho":"Tam."}
                ),
                width="stretch", hide_index=True,
            )


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA — chamado pelo app.py
# ─────────────────────────────────────────────────────────────────────────────

def aba_epi() -> None:
    """Aba principal de Gestão de EPI. Chamada pelo app.py."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Gestão de EPI — Equipamentos de Proteção Individual",
        subtitulo=(
            "Controle completo de EPIs conforme **NR-6** (Portaria MTE 3.214/78). "
            "Registro de entrega, validade de CA, estoque e ficha de assinatura por colaborador."
        ),
        icone="🦺",
    )

    try:
        from utils.ui_estilo import aplicar_css
    except ImportError:
        from ui_estilo import aplicar_css
    aplicar_css("abas_grandes_epi")

    st.info(
        "**🛡️ Catálogo** — cadastre EPIs e defina estoque mínimo.  "
        "**📋 Registrar Entrega** — registre entrega com assinatura digital.  "
        "**👤 Ficha** — histórico de EPIs por colaborador + PDF para assinatura.  "
        "**⚠️ Alertas** — CAs vencidos, estoque crítico e validades próximas.  "
        "**📦 Importar** — carga em lote via planilha."
    )

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "🛡️ Catálogo de EPIs",
        "📋 Registrar Entrega",
        "👤 Ficha por Funcionário",
        "⚠️ Alertas",
        "📦 Importar em Lote",
    ])

    with tab1:
        _secao_catalogo()
    with tab2:
        _secao_entrega()
    with tab3:
        _secao_ficha()
    with tab4:
        _secao_alertas()

    with tab5:
        try:
            from utils.epi_importacao_lote import secao_importacao_lote_epi
        except ImportError:
            from epi_importacao_lote import secao_importacao_lote_epi
        secao_importacao_lote_epi()
