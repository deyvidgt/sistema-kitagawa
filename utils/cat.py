# -*- coding: utf-8 -*-
"""
utils/cat.py
============
CAT — Comunicação de Acidente de Trabalho (Lei 8.213/91, Art. 22).

Prazo legal: até o 1º dia útil após o acidente.
Em caso de óbito: comunicação imediata.

Tabela:
    cat_registros — Registro de acidentes com todos os campos legais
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

# ─── Constantes legais ────────────────────────────────────────────────────────

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

TIPOS_CAT = ["Inicial", "Reabertura", "Comunicação de Óbito"]

TIPOS_ACIDENTE = [
    "Típico — ocorrido no trabalho",
    "Trajeto — no percurso casa↔trabalho",
    "Doença Ocupacional / Equiparado",
]

PARTES_CORPO = [
    "Cabeça / Crânio",
    "Olho(s)",
    "Face / Boca / Dentes",
    "Pescoço",
    "Tronco / Costelas / Coluna",
    "Ombro",
    "Braço / Cotovelo / Antebraço",
    "Pulso / Mão / Dedos (direito)",
    "Pulso / Mão / Dedos (esquerdo)",
    "Quadril / Pelve",
    "Coxa / Joelho / Perna (direita)",
    "Coxa / Joelho / Perna (esquerda)",
    "Tornozelo / Pé / Dedos (direito)",
    "Tornozelo / Pé / Dedos (esquerdo)",
    "Órgãos internos",
    "Múltiplas partes",
    "Todo o corpo",
    "Outro",
]

AGENTES_CAUSADORES = [
    "Máquinas e equipamentos",
    "Ferramentas manuais",
    "Meios de transporte / Veículos",
    "Substâncias químicas / Tóxicas",
    "Esforço físico excessivo / Ergonomia",
    "Queda de pessoa (mesmo nível)",
    "Queda de pessoa (desnível / altura)",
    "Queda de objeto sobre a vítima",
    "Animais / Insetos / Picadas",
    "Temperatura extrema / Queimadura",
    "Choque elétrico",
    "Radiação",
    "Violência / Agressão",
    "Outro",
]

STATUS_LABELS = {
    "registrada":      "📋 Registrada",
    "comunicada_inss": "✅ Comunicada ao INSS",
    "encerrada":       "🔒 Encerrada",
    "Anulada":         "🚫 Anulada",
}


# ─── DB helpers ──────────────────────────────────────────────────────────────

def _buscar_dados_funcionario(nome: str) -> dict:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT cargo, setor, data_admissao, COALESCE(salario_base,0), pis "
                "FROM funcionarios WHERE nome=? LIMIT 1",
                (nome,),
            ).fetchone()
            if row:
                return {
                    "cargo": row[0] or "",
                    "setor": row[1] or "",
                    "data_admissao": row[2] or "",
                    "salario_base": row[3],
                    "pis": row[4] or "",
                }
    except Exception as e:
        logger.warning("cat: buscar dados funcionário: %s", e)
    return {"cargo": "", "setor": "", "data_admissao": "", "salario_base": 0.0, "pis": ""}


def registrar_cat(dados: dict) -> int:
    """Insere nova CAT. Retorna id gerado ou -1 em erro."""
    sql = """
        INSERT INTO cat_registros (
            tipo_cat, funcionario, cargo, setor, data_admissao, salario_base, pis_nis,
            tipo_acidente, data_acidente, hora_acidente, local_acidente,
            descricao, parte_corpo, agente_causador,
            houve_afastamento, data_inicio_afastamento, dias_afastamento, obito,
            cid, diagnostico, local_atendimento, medico_nome, crm_medico,
            status, numero_cat, registrado_por, observacoes
        ) VALUES (
            :tipo_cat, :funcionario, :cargo, :setor, :data_admissao, :salario_base, :pis_nis,
            :tipo_acidente, :data_acidente, :hora_acidente, :local_acidente,
            :descricao, :parte_corpo, :agente_causador,
            :houve_afastamento, :data_inicio_afastamento, :dias_afastamento, :obito,
            :cid, :diagnostico, :local_atendimento, :medico_nome, :crm_medico,
            :status, :numero_cat, :registrado_por, :observacoes
        )
    """
    try:
        with get_connection() as conn:
            cur = conn.execute(sql, dados)
            return cur.lastrowid
    except Exception as e:
        logger.error("cat.registrar_cat: %s", e)
        return -1


def listar_cats(funcionario: str = "", status: str = "") -> pd.DataFrame:
    conds, params = ["1=1"], []
    if funcionario:
        conds.append("funcionario = ?"); params.append(funcionario)
    if status:
        conds.append("status = ?"); params.append(status)
    sql = f"""
        SELECT id, tipo_cat, funcionario, cargo, setor, tipo_acidente,
               data_acidente, parte_corpo, houve_afastamento, dias_afastamento,
               obito, status, numero_cat, criado_em
        FROM cat_registros
        WHERE {' AND '.join(conds)}
        ORDER BY data_acidente DESC
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("cat.listar_cats: %s", e)
        return pd.DataFrame()


def obter_cat(cat_id: int) -> Optional[dict]:
    try:
        with get_connection() as conn:
            cur = conn.execute("SELECT * FROM cat_registros WHERE id=?", (cat_id,))
            row = cur.fetchone()
            if row:
                cols = [d[0] for d in cur.description]
                return dict(zip(cols, row))
    except Exception as e:
        logger.error("cat.obter_cat: %s", e)
    return None


def atualizar_status_cat(cat_id: int, status: str, numero_cat: str = "") -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                "UPDATE cat_registros SET status=?, numero_cat=? WHERE id=?",
                (status, numero_cat, cat_id),
            )
        return True
    except Exception as e:
        logger.error("cat.atualizar_status: %s", e)
        return False


# ─── PDF ─────────────────────────────────────────────────────────────────────

def _gerar_pdf_cat(dados: dict) -> bytes:
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("fpdf2 não instalado. Execute: pip install fpdf2")

    _MAP = {
        "ã": "a", "â": "a", "á": "a", "à": "a", "ä": "a",
        "õ": "o", "ô": "o", "ó": "o", "ò": "o",
        "ê": "e", "é": "e", "è": "e", "í": "i", "î": "i",
        "ú": "u", "û": "u", "ü": "u", "ç": "c", "ñ": "n",
        "Ã": "A", "Â": "A", "Á": "A", "Õ": "O", "Ô": "O",
        "Ó": "O", "Ê": "E", "É": "E", "Í": "I", "Ú": "U", "Ç": "C",
        "—": " - ", "–": " - ", "’": "'",
    }

    def s(v) -> str:
        txt = str(v) if v is not None else ""
        for src, dst in _MAP.items():
            txt = txt.replace(src, dst)
        return txt

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(15, 15, 15)
    pdf.add_page()
    W = 180

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(W, 8, "COMUNICACAO DE ACIDENTE DE TRABALHO - CAT", align="C", ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(W, 5, "Lei 8.213/91, Art. 22 - Portaria MPS 2013/2022", align="C", ln=True)
    pdf.ln(3)
    pdf.set_line_width(0.5)
    pdf.line(15, pdf.get_y(), 195, pdf.get_y())
    pdf.ln(4)

    def secao(titulo: str):
        pdf.set_fill_color(30, 58, 92)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(W, 6, f"  {s(titulo)}", fill=True, ln=True)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 9)
        pdf.ln(1)

    def campos_linha(*pares):
        n = len(pares)
        w_each = W // n
        for i, (lbl, val) in enumerate(pares):
            nl = (i == n - 1)
            w_lbl = min(40, w_each // 2)
            pdf.set_font("Helvetica", "B", 8)
            pdf.cell(w_lbl, 6, s(lbl) + ":", border="B")
            pdf.set_font("Helvetica", "", 8)
            pdf.cell(w_each - w_lbl, 6, s(val), border="B", ln=nl)
        pdf.ln(1)

    secao("1. IDENTIFICACAO DA CAT")
    campos_linha(
        ("Tipo de CAT", dados.get("tipo_cat", "")),
        ("Numero CAT INSS", dados.get("numero_cat", "") or "Em aberto"),
        ("Data de Registro", (dados.get("criado_em", "") or "")[:10]),
    )
    campos_linha(
        ("Registrado por", dados.get("registrado_por", "")),
        ("Status", STATUS_LABELS.get(dados.get("status", ""), dados.get("status", ""))),
    )
    pdf.ln(2)

    secao("2. ACIDENTADO")
    campos_linha(("Nome", dados.get("funcionario", "")))
    campos_linha(
        ("Cargo / Funcao", dados.get("cargo", "")),
        ("Setor", dados.get("setor", "")),
    )
    campos_linha(
        ("Data de Admissao", dados.get("data_admissao", "")),
        ("Salario Base R$", f"{dados.get('salario_base', 0):.2f}" if dados.get("salario_base") else ""),
        ("PIS / NIS", dados.get("pis_nis", "")),
    )
    pdf.ln(2)

    secao("3. DADOS DO ACIDENTE")
    campos_linha(
        ("Tipo de Acidente", dados.get("tipo_acidente", "")),
        ("Data", dados.get("data_acidente", "")),
        ("Hora", dados.get("hora_acidente", "") or "Nao informada"),
    )
    campos_linha(("Local do Acidente", dados.get("local_acidente", "")))
    pdf.ln(1)
    pdf.set_font("Helvetica", "B", 8); pdf.cell(W, 5, "Descricao do Acidente:", ln=True)
    pdf.set_font("Helvetica", "", 8)
    pdf.multi_cell(W, 5, s(dados.get("descricao", "")), border=1)
    pdf.ln(1)
    campos_linha(
        ("Parte do Corpo Atingida", dados.get("parte_corpo", "")),
        ("Agente Causador", dados.get("agente_causador", "")),
    )
    pdf.ln(2)

    secao("4. CONSEQUENCIAS")
    campos_linha(
        ("Houve Afastamento?", "Sim" if dados.get("houve_afastamento") else "Nao"),
        ("Inicio Afastamento", dados.get("data_inicio_afastamento", "") or "—"),
        ("Dias de Afastamento", str(dados.get("dias_afastamento", 0)) if dados.get("houve_afastamento") else "—"),
    )
    campos_linha(("Obito?", "SIM ⚠️" if dados.get("obito") else "Nao"))
    pdf.ln(2)

    secao("5. ATENDIMENTO MEDICO")
    campos_linha(
        ("CID Principal", dados.get("cid", "") or "Nao informado"),
        ("Medico", dados.get("medico_nome", "") or "Nao informado"),
        ("CRM", dados.get("crm_medico", "") or "—"),
    )
    campos_linha(("Local de Atendimento", dados.get("local_atendimento", "") or "Nao informado"))
    pdf.ln(1)
    pdf.set_font("Helvetica", "B", 8); pdf.cell(W, 5, "Diagnostico:", ln=True)
    pdf.set_font("Helvetica", "", 8)
    pdf.multi_cell(W, 5, s(dados.get("diagnostico", "") or "Nao informado"), border=1)
    pdf.ln(2)

    if dados.get("observacoes"):
        secao("6. OBSERVACOES")
        pdf.multi_cell(W, 5, s(dados["observacoes"]), border=1)
        pdf.ln(2)

    pdf.ln(5)
    pdf.set_line_width(0.3)
    pdf.set_font("Helvetica", "", 8)
    y = pdf.get_y()
    pdf.line(15, y, 95, y); pdf.line(105, y, 195, y)
    pdf.set_xy(15, y + 1); pdf.cell(80, 5, "Assinatura Responsavel RH / Empregador")
    pdf.set_xy(105, y + 1); pdf.cell(90, 5, "Assinatura do Acidentado (se possivel)")
    pdf.ln(8)
    pdf.set_font("Helvetica", "I", 7)
    pdf.cell(W, 5,
             f"Emitido pelo Sistema Kitagawa em {datetime.now().strftime('%d/%m/%Y %H:%M')} "
             "| Lei 8.213/91 Art.22 - Prazo: 1 dia util apos o acidente",
             align="C")

    return bytes(pdf.output())


# ─── UI ──────────────────────────────────────────────────────────────────────

def _tab_nova_cat() -> None:
    st.subheader("Registrar Nova CAT")

    funcionarios = listar_nomes_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo encontrado.")
        return

    c1, c2 = st.columns(2)
    with c1:
        tipo_cat = st.selectbox("Tipo de CAT *", TIPOS_CAT, key="cat_tipo")
        funcionario = st.selectbox("Funcionário Acidentado *", funcionarios, key="cat_func")
    with c2:
        tipo_acidente = st.selectbox("Tipo de Acidente *", TIPOS_ACIDENTE, key="cat_tipo_ac")

    dados_func = _buscar_dados_funcionario(funcionario)

    with st.expander("Dados do acidentado (auto-preenchido)", expanded=False):
        ca, cb, cc = st.columns(3)
        cargo = ca.text_input("Cargo", value=dados_func["cargo"], key="cat_cargo")
        setor = cb.text_input("Setor", value=dados_func["setor"], key="cat_setor")
        pis = cc.text_input("PIS / NIS", value=dados_func["pis"], key="cat_pis")
        data_admissao = ca.text_input("Data de Admissão", value=dados_func["data_admissao"], key="cat_admissao")
        salario = cb.number_input("Salário Base (R$)", value=float(dados_func["salario_base"]),
                                   min_value=0.0, step=100.0, format="%.2f", key="cat_sal")

    st.markdown("---")
    st.markdown("**Dados do Acidente**")
    d1, d2, d3 = st.columns(3)
    data_acidente = d1.date_input("Data do Acidente *", value=date.today(), key="cat_data", format="DD/MM/YYYY")
    hora_str = d2.text_input("Hora (HH:MM)", placeholder="08:30", key="cat_hora")
    local_acidente = d3.text_input("Local", placeholder="Galpão 2 - Setor colheita", key="cat_local")

    descricao = st.text_area(
        "Descrição do Acidente *",
        placeholder="Descreva o que ocorreu, como e em que circunstâncias...",
        height=100,
        key="cat_descricao",
    )

    p1, p2 = st.columns(2)
    parte_corpo = p1.selectbox("Parte do Corpo Atingida", PARTES_CORPO, key="cat_parte")
    agente = p2.selectbox("Agente Causador", AGENTES_CAUSADORES, key="cat_agente")

    st.markdown("---")
    st.markdown("**Consequências**")
    q1, q2, q3, q4 = st.columns(4)
    houve_afastamento = q1.checkbox("Houve afastamento?", key="cat_afastamento")
    obito = q2.checkbox("⚠️ Houve óbito?", key="cat_obito")
    data_ini_afastamento = ""
    dias_afastamento = 0
    if houve_afastamento:
        data_ini_afastamento = str(q3.date_input("Início afastamento", value=date.today(), key="cat_ini_afas", format="DD/MM/YYYY"))
        dias_afastamento = q4.number_input("Dias", min_value=1, max_value=365, value=1, key="cat_dias_afas")

    st.markdown("---")
    st.markdown("**Atendimento Médico**")
    m1, m2, m3 = st.columns(3)
    cid = m1.text_input("CID Principal", placeholder="S60.0", key="cat_cid")
    medico_nome = m2.text_input("Médico Responsável", key="cat_medico")
    crm = m3.text_input("CRM", key="cat_crm")
    local_atendimento = st.text_input("Local de Atendimento", placeholder="UPA Central", key="cat_local_med")
    diagnostico = st.text_area("Diagnóstico", height=68, key="cat_diag")
    observacoes = st.text_area("Observações adicionais", height=68, key="cat_obs")

    st.markdown("---")
    if obito:
        st.error("⚠️ Acidente com ÓBITO — comunicação imediata ao INSS obrigatória.")

    if st.button("💾 Registrar CAT", type="primary", width="stretch", key="cat_salvar"):
        if not descricao.strip():
            st.error("A descrição do acidente é obrigatória.")
            return

        usuario = st.session_state.get("usuario_logado", "Sistema")
        dados = {
            "tipo_cat": tipo_cat,
            "funcionario": funcionario,
            "cargo": cargo,
            "setor": setor,
            "data_admissao": data_admissao,
            "salario_base": salario,
            "pis_nis": pis,
            "tipo_acidente": tipo_acidente,
            "data_acidente": str(data_acidente),
            "hora_acidente": hora_str,
            "local_acidente": local_acidente,
            "descricao": descricao,
            "parte_corpo": parte_corpo,
            "agente_causador": agente,
            "houve_afastamento": int(houve_afastamento),
            "data_inicio_afastamento": data_ini_afastamento,
            "dias_afastamento": int(dias_afastamento),
            "obito": int(obito),
            "cid": cid,
            "diagnostico": diagnostico,
            "local_atendimento": local_atendimento,
            "medico_nome": medico_nome,
            "crm_medico": crm,
            "status": "registrada",
            "numero_cat": "",
            "registrado_por": usuario,
            "observacoes": observacoes,
        }
        cat_id = registrar_cat(dados)
        if cat_id > 0:
            st.success(f"✅ CAT registrada! ID interno: **#{cat_id}**")
            st.info("Acesse a aba **Histórico** para gerar PDF e atualizar status após comunicar ao INSS.")
        else:
            st.error("❌ Erro ao registrar CAT. Verifique os logs.")


def _tab_historico() -> None:
    st.subheader("Histórico de CATs")

    f1, f2 = st.columns(2)
    filtro_func = f1.selectbox("Funcionário", [""] + listar_nomes_funcionarios_ativos(), key="cat_h_func")
    filtro_status = f2.selectbox(
        "Status",
        ["", "registrada", "comunicada_inss", "encerrada", "Anulada"],
        format_func=lambda x: STATUS_LABELS.get(x, "Todos") if x else "Todos",
        key="cat_h_status",
    )

    df = listar_cats(filtro_func, filtro_status)
    if df.empty:
        st.info("Nenhuma CAT encontrada.")
        return

    df_exib = df.copy()
    df_exib["status"] = df_exib["status"].map(STATUS_LABELS).fillna(df_exib["status"])
    df_exib["houve_afastamento"] = df_exib["houve_afastamento"].map({0: "Não", 1: "Sim"})
    df_exib["obito"] = df_exib["obito"].map({0: "Não", 1: "⚠️ SIM"})
    df_exib.columns = ["ID", "Tipo CAT", "Funcionário", "Cargo", "Setor", "Tipo Acidente",
                       "Data Acidente", "Parte Corpo", "Afastamento", "Dias Afas.",
                       "Óbito", "Status", "N° CAT INSS", "Registrado Em"]
    st.dataframe(df_exib, width="stretch", hide_index=True)
    st.caption(f"{len(df)} registro(s)")

    # Corrigir ou anular (CAT é documento legal: não se apaga, fica "Anulada" com o motivo)
    try:
        with get_connection() as conn:
            _ph = ",".join("?" * len(df))
            df_full = pd.read_sql(f"SELECT * FROM cat_registros WHERE id IN ({_ph})", conn,
                                  params=[int(i) for i in df["id"]])
    except Exception as e:
        logger.warning("cat: carregar CATs para edição — %s", e)
        df_full = pd.DataFrame()
    secao_editar_excluir(
        df_full, "cat_registros",
        rotulo=lambda r: f"#{r['id']} — {r['funcionario']} — {r['data_acidente']} ({STATUS_LABELS.get(r['status'], r['status'])})",
        campos=[
            Campo("tipo_cat", "Tipo de CAT", "opcoes", TIPOS_CAT),
            Campo("tipo_acidente", "Tipo de acidente", "opcoes", TIPOS_ACIDENTE),
            Campo("data_acidente", "Data do acidente", "data", obrigatorio=True),
            Campo("hora_acidente", "Hora", "hora"),
            Campo("local_acidente", "Local"),
            Campo("parte_corpo", "Parte do corpo", "opcoes", PARTES_CORPO),
            Campo("agente_causador", "Agente causador", "opcoes", AGENTES_CAUSADORES),
            Campo("houve_afastamento", "Houve afastamento", "sim_nao"),
            Campo("data_inicio_afastamento", "Início do afastamento", "data"),
            Campo("dias_afastamento", "Dias de afastamento", "inteiro"),
            Campo("obito", "Óbito", "sim_nao"),
            Campo("cid", "CID"), Campo("diagnostico", "Diagnóstico"),
            Campo("local_atendimento", "Local de atendimento"),
            Campo("medico_nome", "Médico"), Campo("crm_medico", "CRM"),
            Campo("descricao", "Descrição do acidente", "area", obrigatorio=True),
            Campo("observacoes", "Observações", "area"),
        ],
        key="cat", anular=True, col_obs="observacoes",
        titulo="✏️ Corrigir ou anular uma CAT",
    )

    st.markdown("---")
    sel_id = st.selectbox("Selecionar CAT pelo ID para ações", df["id"].tolist(), key="cat_h_sel")
    if not sel_id:
        return

    dados_cat = obter_cat(sel_id)
    if not dados_cat:
        st.error("CAT não encontrada.")
        return

    col_pdf, col_esocial, col_status = st.columns(3)
    with col_pdf:
        if st.button("📄 Gerar PDF", key="cat_h_pdf", width="stretch"):
            try:
                pdf_bytes = _gerar_pdf_cat(dados_cat)
                fname = f"CAT_{dados_cat['funcionario'].replace(' ','_')}_{dados_cat['data_acidente']}.pdf"
                _dl_btn("⬇️ Baixar PDF", data=pdf_bytes, file_name=fname,
                        mime="application/pdf", key="cat_dl_pdf")
                botao_imprimir_pdf(pdf_bytes)
            except Exception as e:
                _exibir_erro(e, ctx="gerar PDF da CAT")

    with col_esocial:
        if st.button("🏛️ XML S-2210 (e-Social)", key="cat_h_esocial", width="stretch",
                     help="Abre o módulo e-Social na aba S-2210 para gerar o XML desta CAT"):
            st.session_state["_navegar_para_aba"] = "e-Social XML"
            st.rerun()

    with col_status:
        with st.expander("✏️ Atualizar status / N° INSS"):
            _status_opts = ["registrada", "comunicada_inss", "encerrada"]
            _st_atual = dados_cat.get("status", "registrada")
            idx_atual = _status_opts.index(_st_atual) if _st_atual in _status_opts else 0
            novo_status = st.selectbox(
                "Novo status",
                _status_opts,
                format_func=lambda x: STATUS_LABELS.get(x, x),
                index=idx_atual,
                key="cat_novo_status",
            )
            numero_inss = st.text_input("N° CAT (INSS)", value=dados_cat.get("numero_cat", ""), key="cat_numero_inss")
            if st.button("Salvar", key="cat_salvar_status"):
                if atualizar_status_cat(sel_id, novo_status, numero_inss):
                    st.success("Atualizado.")
                    st.rerun()
                else:
                    st.error("Erro ao atualizar.")


def _tab_dashboard() -> None:
    st.subheader("Painel de Acidentes")

    df = listar_cats()
    if not df.empty:
        df = df[df["status"] != "Anulada"]  # CAT anulada não conta nos indicadores
    if df.empty:
        st.info("Nenhuma CAT registrada ainda.")
        return

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total de CATs", len(df))
    m2.metric("Com Afastamento", int(df["houve_afastamento"].sum()))
    obitos = int(df["obito"].sum())
    m3.metric("Óbitos", obitos)
    pendentes = int((df["status"] == "registrada").sum())
    m4.metric("Pendentes (não comunicadas)", pendentes)

    if pendentes > 0:
        st.warning(f"⚠️ {pendentes} CAT(s) não comunicada(s) ao INSS. Prazo: 1 dia útil.")

    st.markdown("---")
    contagem = df["tipo_acidente"].value_counts().reset_index()
    contagem.columns = ["Tipo", "Quantidade"]
    st.markdown("**Acidentes por Tipo**")
    st.dataframe(contagem, width="stretch", hide_index=True)

    st.markdown("**Últimas 5 ocorrências**")
    df_rec = df.head(5)[["funcionario", "tipo_acidente", "data_acidente", "status"]].copy()
    df_rec["status"] = df_rec["status"].map(STATUS_LABELS).fillna(df_rec["status"])
    st.dataframe(df_rec, width="stretch", hide_index=True)


def aba_cat() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        try:
            from ui_estilo import cabecalho_pagina
        except ImportError:
            def cabecalho_pagina(t, s="", i=""): st.title(f"{i} {t}")

    cabecalho_pagina("CAT", "Comunicação de Acidente de Trabalho", "🚨")

    tab1, tab2, tab3 = st.tabs(["➕ Nova CAT", "📋 Histórico", "📊 Painel"])
    with tab1:
        _tab_nova_cat()
    with tab2:
        _tab_historico()
    with tab3:
        _tab_dashboard()
