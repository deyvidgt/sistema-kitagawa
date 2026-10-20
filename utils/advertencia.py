# -*- coding: utf-8 -*-
"""
utils/advertencia.py
====================
Advertência e Suspensão formal de funcionários.

Tabela:
    advertencias — registros formais com geração de PDF assinável
"""
from __future__ import annotations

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
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.download_utils import exibir_erro as _exibir_erro, download_button as _dl_btn
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
    _dl_btn = st.download_button

logger = logging.getLogger(__name__)

TIPOS = ["Advertência Verbal (registro)", "Advertência Escrita", "Suspensão"]
MOTIVOS_PADRAO = [
    "Atraso reiterado",
    "Falta injustificada",
    "Descumprimento de normas internas",
    "Comportamento inadequado",
    "Descuido com EPIs/equipamentos",
    "Desobediência a ordens do superior",
    "Uso indevido de celular/recursos da empresa",
    "Outro (especificar)",
]
STATUS_LABELS = {"ativa": "✅ Ativa", "cancelada": "🚫 Cancelada", "cumprida": "🔒 Cumprida"}

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir


# ─── DB ──────────────────────────────────────────────────────────────────────

def registrar_advertencia(dados: dict) -> int:
    sql = """
        INSERT INTO advertencias (
            tipo, funcionario, cargo, setor, data_ocorrencia, motivo,
            descricao, dias_suspensao, testemunha_1, testemunha_2,
            status, registrado_por, observacoes
        ) VALUES (
            :tipo, :funcionario, :cargo, :setor, :data_ocorrencia, :motivo,
            :descricao, :dias_suspensao, :testemunha_1, :testemunha_2,
            'ativa', :registrado_por, :observacoes
        )
    """
    try:
        with get_connection() as conn:
            cur = conn.execute(sql, dados)
            return cur.lastrowid
    except Exception as e:
        logger.error("advertencia.registrar: %s", e)
        return -1


def listar_advertencias(funcionario: str = "", tipo: str = "") -> pd.DataFrame:
    conds, params = ["1=1"], []
    if funcionario:
        conds.append("funcionario=?"); params.append(funcionario)
    if tipo:
        conds.append("tipo=?"); params.append(tipo)
    sql = f"""
        SELECT id, tipo, funcionario, cargo, setor, data_ocorrencia,
               motivo, dias_suspensao, status, criado_em
        FROM advertencias WHERE {' AND '.join(conds)}
        ORDER BY data_ocorrencia DESC
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("advertencia.listar: %s", e)
        return pd.DataFrame()


def obter_advertencia(adv_id: int) -> Optional[dict]:
    try:
        with get_connection() as conn:
            cur = conn.execute("SELECT * FROM advertencias WHERE id=?", (adv_id,))
            row = cur.fetchone()
            if row:
                return dict(zip([d[0] for d in cur.description], row))
    except Exception as e:
        logger.error("advertencia.obter: %s", e)
    return None


def atualizar_status(adv_id: int, status: str) -> bool:
    try:
        with get_connection() as conn:
            conn.execute("UPDATE advertencias SET status=? WHERE id=?", (status, adv_id))
        return True
    except Exception as e:
        logger.error("advertencia.atualizar_status: %s", e)
        return False


def _buscar_func(nome: str) -> dict:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT cargo, setor FROM funcionarios WHERE nome=? LIMIT 1", (nome,)
            ).fetchone()
            if row:
                return {"cargo": row[0] or "", "setor": row[1] or ""}
    except Exception as e:
        logger.warning("advertencia.buscar_func: %s", e)
    return {"cargo": "", "setor": ""}


# ─── PDF ─────────────────────────────────────────────────────────────────────

def _gerar_pdf(dados: dict) -> bytes:
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("fpdf2 não instalado.")

    _MAP = {
        "ã":"a","â":"a","á":"a","à":"a","õ":"o","ô":"o","ó":"o",
        "ê":"e","é":"e","í":"i","ú":"u","ç":"c","ñ":"n",
        "Ã":"A","Â":"A","Á":"A","Õ":"O","Ô":"O","Ó":"O",
        "Ê":"E","É":"E","Í":"I","Ú":"U","Ç":"C",
        "—":" - ","–":" - ","'":"'",
    }
    def s(v) -> str:
        t = str(v) if v is not None else ""
        for a, b in _MAP.items(): t = t.replace(a, b)
        return t

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(20, 20, 20)
    pdf.add_page()
    W = 170

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    eh_suspensao = "Suspensão" in str(dados.get("tipo", ""))

    pdf.set_font("Helvetica", "B", 14)
    titulo = "TERMO DE SUSPENSAO DISCIPLINAR" if eh_suspensao else "TERMO DE ADVERTENCIA"
    pdf.cell(W, 10, titulo, align="C", ln=True)
    pdf.ln(4)
    pdf.set_line_width(0.5); pdf.line(20, pdf.get_y(), 190, pdf.get_y()); pdf.ln(6)

    # Empresa
    pdf.set_font("Helvetica", "", 10)
    empresa = dados.get("empresa", "IRMÃOS KITAGAWA LTDA")
    cidade = dados.get("cidade", "")
    data_str = dados.get("data_ocorrencia", str(date.today()))
    try:
        dt = datetime.strptime(str(data_str), "%Y-%m-%d")
        data_ext = dt.strftime("%d de %B de %Y").replace(
            "January","janeiro").replace("February","fevereiro").replace("March","marco").replace(
            "April","abril").replace("May","maio").replace("June","junho").replace(
            "July","julho").replace("August","agosto").replace("September","setembro").replace(
            "October","outubro").replace("November","novembro").replace("December","dezembro")
    except Exception:
        data_ext = str(data_str)

    corpo = (
        f"A empresa {s(empresa)}{', ' + s(cidade) if cidade else ''}, "
        f"por meio deste documento, comunica ao(a) funcionario(a):\n\n"
        f"Nome: {s(dados.get('funcionario',''))}     "
        f"Cargo: {s(dados.get('cargo',''))}     "
        f"Setor: {s(dados.get('setor',''))}\n\n"
    )
    if eh_suspensao:
        dias = dados.get("dias_suspensao", 1) or 1
        corpo += (
            f"Que esta sendo SUSPENSO(A) por {dias} dia(s), conforme "
            f"art. 474 da CLT, em virtude do(s) seguinte(s) motivo(s):\n\n"
        )
    else:
        corpo += (
            f"Que esta recebendo uma ADVERTENCIA {s(dados.get('tipo','ESCRITA')).upper()}, "
            f"em virtude do(s) seguinte(s) motivo(s):\n\n"
        )

    motivo = s(dados.get("motivo", ""))
    descricao = s(dados.get("descricao", ""))
    corpo += f"Motivo: {motivo}\n\nDescricao: {descricao}\n\n"

    if eh_suspensao:
        corpo += (
            f"O periodo de suspensao sera de {dias} dia(s) a partir de {data_ext}.\n\n"
        )

    corpo += (
        "Esperamos que o(a) funcionario(a) reflita sobre esta situacao e nao incida em novas "
        "ocorrencias. A reincidencia podera acarretar penas mais graves, inclusive demissao "
        "por justa causa (CLT, art. 482).\n\n"
        f"{s(cidade) + ', ' if cidade else ''}{data_ext}\n\n"
    )

    pdf.multi_cell(W, 6, corpo)
    pdf.ln(6)

    # Assinaturas
    pdf.set_line_width(0.3)
    y = pdf.get_y()
    pdf.line(20, y, 90, y); pdf.line(110, y, 190, y)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_xy(20, y+2); pdf.cell(70, 4, "Assinatura do Funcionario")
    pdf.set_xy(110, y+2); pdf.cell(80, 4, "Assinatura Empregador / RH")
    pdf.ln(10)

    # Testemunhas
    t1 = s(dados.get("testemunha_1",""))
    t2 = s(dados.get("testemunha_2",""))
    if t1 or t2:
        pdf.set_font("Helvetica", "B", 9); pdf.cell(W, 5, "Testemunhas:", ln=True)
        pdf.set_font("Helvetica", "", 8)
        y2 = pdf.get_y() + 6
        if t1:
            pdf.line(20, y2, 90, y2)
            pdf.set_xy(20, y2+1); pdf.cell(70, 4, s(t1))
        if t2:
            pdf.line(110, y2, 190, y2)
            pdf.set_xy(110, y2+1); pdf.cell(80, 4, s(t2))
        pdf.ln(12)

    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 7)
    pdf.cell(W, 4,
             f"Emitido pelo Sistema Kitagawa em {datetime.now().strftime('%d/%m/%Y %H:%M')} "
             f"| CLT Art. 474/482", align="C")

    return bytes(pdf.output())


# ─── UI ──────────────────────────────────────────────────────────────────────

def _tab_nova() -> None:
    st.subheader("Nova Advertência / Suspensão")
    funcionarios = listar_nomes_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo."); return

    c1, c2 = st.columns(2)
    func = c1.selectbox("Funcionário *", funcionarios, key="adv_func")
    tipo = c2.selectbox("Tipo *", TIPOS, key="adv_tipo")

    df = _buscar_func(func)
    ca, cb, cc = st.columns(3)
    cargo = ca.text_input("Cargo", value=df["cargo"], key="adv_cargo")
    setor = cb.text_input("Setor", value=df["setor"], key="adv_setor")
    data_oc = cc.date_input("Data da ocorrência *", value=date.today(), key="adv_data", format="DD/MM/YYYY")

    motivo_sel = st.selectbox("Motivo *", MOTIVOS_PADRAO, key="adv_motivo")
    motivo = motivo_sel
    if motivo_sel == "Outro (especificar)":
        motivo = st.text_input("Especificar motivo", key="adv_motivo_outro")

    descricao = st.text_area("Descrição detalhada dos fatos *", height=100, key="adv_desc")

    dias_susp = 0
    if "Suspensão" in tipo:
        dias_susp = st.number_input("Dias de suspensão *", min_value=1, max_value=30,
                                     value=1, key="adv_dias")
        st.info("CLT Art. 474: máximo 30 dias consecutivos de suspensão.")

    t1, t2 = st.columns(2)
    test1 = t1.text_input("Testemunha 1 (nome)", key="adv_t1")
    test2 = t2.text_input("Testemunha 2 (nome)", key="adv_t2")
    obs = st.text_area("Observações internas", height=68, key="adv_obs")

    st.markdown("---")
    if st.button("💾 Registrar e Gerar PDF", type="primary", width="stretch", key="adv_salvar"):
        if not descricao.strip():
            st.error("Descrição obrigatória."); return
        if not motivo.strip():
            st.error("Motivo obrigatório."); return

        dados = {
            "tipo": tipo, "funcionario": func, "cargo": cargo, "setor": setor,
            "data_ocorrencia": str(data_oc), "motivo": motivo,
            "descricao": descricao, "dias_suspensao": int(dias_susp),
            "testemunha_1": test1, "testemunha_2": test2,
            "registrado_por": st.session_state.get("usuario_logado", "Sistema"),
            "observacoes": obs,
        }
        adv_id = registrar_advertencia(dados)
        if adv_id > 0:
            st.success(f"✅ Registrado! ID #{adv_id}")
            try:
                pdf_b = _gerar_pdf(dados)
                fname = f"Advertencia_{func.replace(' ','_')}_{data_oc}.pdf"
                _dl_btn("⬇️ Baixar PDF", data=pdf_b, file_name=fname,
                        mime="application/pdf", key="adv_dl")
                botao_imprimir_pdf(pdf_b)
                _botao_assinar(func, f"Termo de {tipo.lower()} de {data_oc}", fname, pdf_b, "adv_assinar")
            except Exception as e:
                _exibir_erro(e, ctx="gerar PDF")
        else:
            st.error("Erro ao registrar.")


def _botao_assinar(func: str, titulo: str, fname: str, pdf_b: bytes, key: str) -> None:
    try:
        from utils.assinaturas import botao_enviar_assinatura as _assinar
    except ImportError:
        from assinaturas import botao_enviar_assinatura as _assinar
    _assinar("advertencia", func, titulo, fname, pdf_b, key=key)


def _tab_historico() -> None:
    st.subheader("Histórico de Advertências")
    f1, f2 = st.columns(2)
    filt_f = f1.selectbox("Funcionário", [""] + listar_nomes_funcionarios_ativos(), key="adv_h_f")
    filt_t = f2.selectbox("Tipo", [""] + TIPOS, key="adv_h_t")

    df = listar_advertencias(filt_f, filt_t)
    if df.empty:
        st.info("Nenhum registro."); return

    df_ex = df.copy()
    df_ex["status"] = df_ex["status"].map(STATUS_LABELS).fillna(df_ex["status"])
    st.dataframe(df_ex, width="stretch", hide_index=True)
    st.caption(f"{len(df)} registro(s)")

    # Corrigir ou anular (documento disciplinar: não se apaga, fica "cancelada" com o motivo)
    try:
        with get_connection() as conn:
            _ph = ",".join("?" * len(df))
            df_full = pd.read_sql(f"SELECT * FROM advertencias WHERE id IN ({_ph})", conn,
                                  params=[int(i) for i in df["id"]])
    except Exception as e:
        logger.warning("advertencia: carregar para edição — %s", e)
        df_full = pd.DataFrame()
    secao_editar_excluir(
        df_full, "advertencias",
        rotulo=lambda r: f"#{r['id']} — {r['funcionario']} — {r['tipo']} — {r['data_ocorrencia']} "
                         f"({STATUS_LABELS.get(r['status'], r['status'])})",
        campos=[
            Campo("tipo", "Tipo", "opcoes", TIPOS),
            Campo("data_ocorrencia", "Data da ocorrência", "data", obrigatorio=True),
            Campo("motivo", "Motivo", "opcoes", MOTIVOS_PADRAO, obrigatorio=True),
            Campo("dias_suspensao", "Dias de suspensão", "inteiro"),
            Campo("cargo", "Cargo"), Campo("setor", "Setor"),
            Campo("testemunha_1", "Testemunha 1"), Campo("testemunha_2", "Testemunha 2"),
            Campo("descricao", "Descrição dos fatos", "area", obrigatorio=True),
            Campo("observacoes", "Observações", "area"),
        ],
        key="adv", anular=True, col_obs="observacoes", valor_anulado="cancelada",
        titulo="✏️ Corrigir ou anular uma advertência",
    )

    st.markdown("---")
    sel = st.selectbox("Selecionar ID para ações", df["id"].tolist(), key="adv_h_sel")
    if not sel: return
    dados = obter_advertencia(sel)
    if not dados: return

    col_pdf, col_status = st.columns(2)
    with col_pdf:
        if st.button("📄 Reemitir PDF", key="adv_repdf", width="stretch"):
            try:
                pdf_b = _gerar_pdf(dados)
                fname = f"Advertencia_{dados['funcionario'].replace(' ','_')}_{dados['data_ocorrencia']}.pdf"
                _dl_btn("⬇️ Baixar PDF", data=pdf_b, file_name=fname,
                        mime="application/pdf", key="adv_dl2")
                botao_imprimir_pdf(pdf_b)
                _botao_assinar(dados["funcionario"],
                               f"Termo de {str(dados.get('tipo', 'advertência')).lower()} de {dados['data_ocorrencia']}",
                               fname, pdf_b, "adv_assinar2")
            except Exception as e:
                _exibir_erro(e, ctx="gerar PDF")
    with col_status:
        with st.expander("✏️ Alterar status"):
            opts = ["ativa", "cumprida", "cancelada"]
            idx = opts.index(dados.get("status", "ativa")) if dados.get("status") in opts else 0
            novo = st.selectbox("Status", opts, format_func=lambda x: STATUS_LABELS.get(x,x),
                                index=idx, key="adv_novo_status")
            if st.button("Salvar", key="adv_save_status"):
                if atualizar_status(sel, novo):
                    st.success("Atualizado."); st.rerun()


def _tab_dashboard() -> None:
    st.subheader("Painel de Advertências")
    df = listar_advertencias()
    if df.empty:
        st.info("Nenhum registro ainda."); return

    m1, m2, m3 = st.columns(3)
    m1.metric("Total", len(df))
    m2.metric("Ativas", int((df["status"] == "ativa").sum()))
    m3.metric("Suspensões", int(df["tipo"].str.contains("Suspensão", na=False).sum()))

    por_func = df.groupby("funcionario").size().reset_index(name="total").sort_values("total", ascending=False)
    st.markdown("**Ocorrências por Funcionário**")
    st.dataframe(por_func.head(10), width="stretch", hide_index=True)


def aba_advertencias() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        try:
            from ui_estilo import cabecalho_pagina
        except ImportError:
            def cabecalho_pagina(t, s="", i=""): st.title(f"{i} {t}")

    cabecalho_pagina("Advertências", "Advertência e Suspensão Disciplinar Formal", "📋")
    _c_txt, _c_btn = st.columns([3, 1], vertical_alignment="center")
    _c_txt.caption("Ocorrências do dia a dia (elogios, quase-acidentes, advertência verbal) ficam em ⚠️ Ocorrências.")
    if _c_btn.button("⚠️ Abrir Ocorrências →", key="adv_ir_ocorrencias", width="stretch"):
        st.session_state["_navegar_para_aba"] = "Ocorrências"
        st.rerun()
    tab1, tab2, tab3 = st.tabs(["➕ Nova", "📋 Histórico", "📊 Painel"])
    with tab1: _tab_nova()
    with tab2: _tab_historico()
    with tab3: _tab_dashboard()
