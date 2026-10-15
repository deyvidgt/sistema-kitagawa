# -*- coding: utf-8 -*-
"""
ordem_servico.py — Gestão de Ordens de Serviço de SST
======================================================
Sistema Kitagawa v2026.5

Ordem de Serviço conforme NR-01, item 1.7 letra "b" — Portaria 3214/MTE.
Obrigatória para todo funcionário, devendo ser assinada e arquivada.

Campos rastreados:
  • Funcionário, função, obra/setor
  • Data de emissão e assinatura
  • Renovação (OS deve ser atualizada ao mudar de função)
  • Arquivo PDF assinado
"""
from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.uploads_manager import (
        salvar_no_funcionario, garantir_pasta_funcionario,
        salvar_em_pasta_global, garantir_pastas_globais,
        gerar_nome_ordem_servico,
    )
    _UPLOADS_OK = True
except ImportError:
    try:
        from uploads_manager import (
            salvar_no_funcionario, garantir_pasta_funcionario,
            salvar_em_pasta_global, garantir_pastas_globais,
            gerar_nome_ordem_servico,
        )
        _UPLOADS_OK = True
    except ImportError:
        _UPLOADS_OK = False

_OS_EMPRESA = "MARCELO KITAGAWA E OUTRO"
_OS_CNPJ    = "80.014.078/0001-86"

try:
    from fpdf import FPDF as _FPDF_BASE
except ImportError:
    _FPDF_BASE = object  # type: ignore


class _OrdemServicoPDF(_FPDF_BASE):
    def header(self):
        try:
            from utils.pdf_base import inserir_logo as _inserir_logo
        except ImportError:
            from pdf_base import inserir_logo as _inserir_logo
        _inserir_logo(self)
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 8, _OS_EMPRESA, ln=True, align="C")
        self.set_font("Helvetica", "", 9)
        self.cell(0, 5, f"CNPJ: {_OS_CNPJ}", ln=True, align="C")
        self.set_font("Helvetica", "B", 12)
        self.cell(0, 7, "ORDEM DE SERVICO - NR-01", ln=True, align="C")
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(2)

    def footer(self):
        from datetime import date as _d
        self.set_y(-13)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5,
                  f"Sistema Kitagawa · Emitida em {_d.today().strftime('%d/%m/%Y')}",
                  align="C")


# ── Banco ─────────────────────────────────────────────────────────────────────

def _garantir_tabela(conn) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS ordens_servico (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT    NOT NULL,
            funcao           TEXT    DEFAULT '',
            obra             TEXT    DEFAULT '',
            data_emissao     TEXT    DEFAULT '',
            data_assinatura  TEXT    DEFAULT '',
            assinado         INTEGER DEFAULT 0,
            numero_os        TEXT    DEFAULT '',
            responsavel      TEXT    DEFAULT '',
            observacao       TEXT    DEFAULT '',
            arquivo_nome     TEXT    DEFAULT '',
            arquivo_bytes    BLOB,
            arquivo_tipo     TEXT    DEFAULT 'application/pdf',
            created_at       TIMESTAMP DEFAULT (datetime('now','localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_os_func
            ON ordens_servico (nome_funcionario);
        CREATE INDEX IF NOT EXISTS idx_os_data
            ON ordens_servico (data_emissao);
    """)


def salvar_os(
    nome_funcionario: str,
    funcao: str = "",
    obra: str = "",
    data_emissao: str = "",
    data_assinatura: str = "",
    assinado: bool = True,
    numero_os: str = "",
    responsavel: str = "",
    observacao: str = "",
    arquivo_bytes: Optional[bytes] = None,
    arquivo_nome: str = "",
    arquivo_tipo: str = "application/pdf",
) -> int:
    """
    Insere uma nova OS. Retorna o id inserido ou -1 em caso de erro.
    Permite múltiplas OS por funcionário (ao mudar de função).
    """
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            cur = conn.execute("""
                INSERT INTO ordens_servico
                  (nome_funcionario, funcao, obra, data_emissao, data_assinatura,
                   assinado, numero_os, responsavel, observacao,
                   arquivo_bytes, arquivo_nome, arquivo_tipo)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                nome_funcionario, funcao, obra, data_emissao, data_assinatura,
                1 if assinado else 0, numero_os, responsavel, observacao,
                arquivo_bytes, arquivo_nome, arquivo_tipo,
            ))
            return cur.lastrowid or -1
    except Exception as e:
        logger.exception("ordem_servico: erro ao salvar OS de %s: %s", nome_funcionario, e)
        return -1


def listar_os(nome_funcionario: Optional[str] = None) -> pd.DataFrame:
    """Retorna DataFrame com todas as OS ou filtradas por funcionário."""
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            if nome_funcionario:
                df = pd.read_sql(
                    "SELECT * FROM ordens_servico WHERE nome_funcionario=? ORDER BY data_emissao DESC",
                    conn, params=(nome_funcionario,)
                )
            else:
                df = pd.read_sql(
                    "SELECT * FROM ordens_servico ORDER BY data_emissao DESC",
                    conn
                )
    except Exception:
        return pd.DataFrame()

    if not df.empty:
        df["Assinado"] = df["assinado"].apply(lambda x: "✅ Sim" if x else "❌ Não")
    return df


def funcionarios_sem_os() -> list[str]:
    """Retorna lista de funcionários ativos que nunca receberam OS."""
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            todos = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]
            com_os = {r[0] for r in conn.execute(
                "SELECT DISTINCT nome_funcionario FROM ordens_servico"
            ).fetchall()}
            return [n for n in todos if n not in com_os]
    except Exception:
        return []


def alertas_os() -> list[dict]:
    """
    Retorna alertas para funcionários sem OS ou com OS desatualizada (> 1 ano).
    Integra com dashboard_alertas.py.
    """
    alertas = []
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            # Sem OS
            sem = funcionarios_sem_os()
            for nome in sem:
                alertas.append({
                    "funcionario": nome,
                    "nivel": "atencao",
                    "mensagem": f"Sem Ordem de Serviço registrada — emitir OS obrigatória (NR-01)",
                })
            # OS antiga (> 365 dias)
            hoje = date.today()
            rows = conn.execute("""
                SELECT nome_funcionario, MAX(data_emissao) as ultima
                FROM ordens_servico
                GROUP BY nome_funcionario
            """).fetchall()
            for nome, ultima in rows:
                if not ultima:
                    continue
                try:
                    d = date.fromisoformat(ultima)
                    dias = (hoje - d).days
                    if dias > 365:
                        alertas.append({
                            "funcionario": nome,
                            "nivel": "atencao",
                            "mensagem": f"OS com {dias} dias — verificar se houve mudança de função",
                        })
                except ValueError:
                    pass
    except Exception as e:
        logger.debug("ordem_servico: alertas: %s", e)
    return alertas


# ── Interface ─────────────────────────────────────────────────────────────────

def aba_ordem_servico() -> None:
    """Aba de gestão de Ordens de Serviço."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Ordens de Serviço (NR-01)",
        subtitulo=(
            "OS obrigatória por funcionário — NR-01 item 1.7 letra 'b', Portaria 3214/MTE. "
            "Deve ser assinada e renovada ao mudar de função."
        ),
        icone="📋",
    )

    # Alertas
    alertas = alertas_os()
    if alertas:
        sem = [a for a in alertas if "Sem Ordem" in a["mensagem"]]
        ant = [a for a in alertas if "dias" in a["mensagem"]]
        if sem:
            with st.expander(f"⚠️ {len(sem)} funcionário(s) sem OS", expanded=True):
                for a in sem:
                    st.warning(f"**{a['funcionario']}** — {a['mensagem']}")
        if ant:
            with st.expander(f"🕐 {len(ant)} OS com mais de 1 ano"):
                for a in ant:
                    st.info(f"**{a['funcionario']}** — {a['mensagem']}")

    tab_lista, tab_nova, tab_pendentes = st.tabs([
        "📋 Listagem",
        "➕ Registrar OS",
        "⚠️ Pendentes",
    ])

    # ── LISTAGEM ──────────────────────────────────────────────────────────────
    with tab_lista:
        try:
            with get_connection() as conn:
                _garantir_tabela(conn)
                funcs_os = ["Todos"] + sorted({
                    r[0] for r in conn.execute(
                        "SELECT DISTINCT nome_funcionario FROM ordens_servico"
                    ).fetchall()
                })
        except Exception:
            funcs_os = ["Todos"]

        filtro = st.selectbox("👤 Filtrar por funcionário", funcs_os, key="os_filtro")
        nome_f = None if filtro == "Todos" else filtro

        df = listar_os(nome_f)
        if df.empty:
            st.info("Nenhuma OS registrada ainda.")
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("Total OS", len(df))
            c2.metric("✅ Assinadas", int(df["assinado"].sum()))
            c3.metric("Funcionários distintos", df["nome_funcionario"].nunique())

            exibir = df[[
                "nome_funcionario","funcao","obra",
                "data_emissao","Assinado","numero_os"
            ]].rename(columns={
                "nome_funcionario": "Funcionário",
                "funcao":           "Função",
                "obra":             "Obra/Setor",
                "data_emissao":     "Emissão",
                "numero_os":        "Nº OS",
            })
            st.dataframe(exibir, width="stretch", hide_index=True)

    # ── REGISTRAR ─────────────────────────────────────────────────────────────
    with tab_nova:
        try:
            with get_connection() as conn:
                _garantir_tabela(conn)
                funcs = [r[0] for r in conn.execute(
                    "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                ).fetchall()]
        except Exception:
            funcs = []

        if not funcs:
            st.warning("Nenhum funcionário ativo encontrado.")
        else:
            with st.form("form_os", clear_on_submit=True):
                # Sincronizar com funcionário ativo
                _func_ativo_os_func_sel = st.session_state.get("kitagawa_func_ativo")
                func_sel = st.selectbox("👤 Funcionário", funcs, key="os_func")

                col1, col2 = st.columns(2)
                if func_sel:
                    st.session_state["kitagawa_func_ativo"] = func_sel

                with col1:
                    funcao   = st.text_input("💼 Função", key="os_funcao")
                    obra     = st.text_input("🏗️ Obra / Setor", value="Plantio cana de açúcar", key="os_obra")
                    num_os   = st.text_input("🔢 Nº da OS (opcional)", key="os_num")
                with col2:
                    dt_emis  = st.date_input("📅 Data de emissão", value=date.today(), format="DD/MM/YYYY", key="os_emissao")
                    dt_ass   = st.date_input("📅 Data de assinatura", value=date.today(), format="DD/MM/YYYY", key="os_assinatura")
                    assinado = st.checkbox("✅ Funcionário assinou", value=True, key="os_assinado")
                    resp     = st.text_input("👨‍💼 Responsável", value="Marcelo Kitagawa", key="os_resp")

                obs  = st.text_input("💬 Observação", key="os_obs")
                arq  = st.file_uploader(
                    "📎 PDF da OS assinada — salvo em exports/funcionarios/{Nome}/Ordem de Serviço/",
                    type=["pdf", "jpg", "jpeg", "png"], key="os_arq"
                )

                if st.form_submit_button("💾 Salvar OS", type="primary", width="stretch"):
                    if not funcao.strip():
                        st.error("❌ Informe a função do funcionário.")
                    else:
                        arq_bytes = arq.read() if arq else None
                        arq_nome  = arq.name  if arq else gerar_nome_ordem_servico(func_sel, num_os) if _UPLOADS_OK else f"OS_{func_sel[:10]}.pdf"
                        arq_tipo  = arq.type  if arq else "application/pdf"

                        with st.spinner("💾 Salvando..."):
                            os_id = salvar_os(
                                nome_funcionario=func_sel,
                                funcao=funcao.strip(),
                                obra=obra.strip(),
                                data_emissao=str(dt_emis),
                                data_assinatura=str(dt_ass) if assinado else "",
                                assinado=assinado,
                                numero_os=num_os.strip(),
                                responsavel=resp.strip(),
                                observacao=obs.strip(),
                                arquivo_bytes=arq_bytes,
                                arquivo_nome=arq_nome,
                                arquivo_tipo=arq_tipo,
                            )

                            if os_id > 0 and arq_bytes and _UPLOADS_OK:
                                try:
                                    garantir_pasta_funcionario(func_sel)
                                    salvar_no_funcionario(func_sel, "ORDEM DE SERVIÇO", arq_nome, arq_bytes)
                                    garantir_pastas_globais()
                                    salvar_em_pasta_global("ORDEM DE SERVIÇO", arq_nome, arq_bytes, subfuncionario=func_sel)
                                except Exception as e_d:
                                    logger.warning("OS: falha ao salvar disco: %s", e_d)

                        if os_id > 0:
                            st.success(
                                f"✅ OS de **{func_sel}** registrada — "
                                f"Função: {funcao} | Obra: {obra} | "
                                f"{'Assinada' if assinado else 'Pendente de assinatura'}"
                            )
                            st.rerun()
                        else:
                            st.error("❌ Erro ao salvar. Verifique os logs.")

    # ── PENDENTES ─────────────────────────────────────────────────────────────
    with tab_pendentes:
        sem_os = funcionarios_sem_os()
        if not sem_os:
            st.success("✅ Todos os funcionários ativos têm OS registrada.")
        else:
            st.error(f"**{len(sem_os)} funcionário(s) sem OS** — emissão obrigatória pela NR-01:")
            for nome in sem_os:
                st.markdown(f"• {nome}")
            st.info(
                "💡 Emita a OS em papel, colete a assinatura e registre aqui "
                "com o PDF digitalizado — ou gere abaixo e envie para assinatura no gov.br."
            )
            _secao_os_para_assinatura(sem_os)


def _secao_os_para_assinatura(sem_os: list[str]) -> None:
    """Gera a OS de quem está sem e envia para assinatura gov.br (assinaturas.py)."""
    st.markdown("**✍️ Gerar OS e enviar para assinatura gov.br**")
    nome = st.selectbox("Funcionário", sem_os, key="os_ass_func")
    if not nome:
        return
    try:
        with get_connection() as conn:
            rows = conn.execute("SELECT funcao FROM funcionarios WHERE nome=?", (nome,)).fetchall()
        funcao = (rows[0][0] or "") if rows else ""
        pdf = gerar_pdf_os(nome_funcionario=nome, funcao=funcao, data_emissao=str(date.today()))
    except Exception as e:
        st.error(f"❌ Não foi possível gerar a OS. Motivo: {e}")
        return
    try:
        from utils.assinaturas import botao_enviar_assinatura as _assinar
    except ImportError:
        from assinaturas import botao_enviar_assinatura as _assinar
    _assinar("os_nr01", nome, "Ordem de Serviço NR-01", f"OS_{nome.split()[0]}_{date.today()}.pdf",
             pdf, key="os_ass_btn")

# ── Gerador de PDF da Ordem de Serviço ────────────────────────────────────────

def gerar_pdf_os(
    nome_funcionario: str,
    funcao: str = "",
    obra: str = "",
    data_emissao: str = "",
    responsavel: str = "",
    numero_os: str = "",
    observacao: str = "",
) -> bytes:
    """
    Gera PDF da Ordem de Serviço pronto para impressão e assinatura.
    Retorna bytes do arquivo PDF.
    """
    import io
    from datetime import date as _date
    try:
        from fpdf import FPDF  # noqa: F401 — verifica disponibilidade
    except ImportError:
        raise ImportError("fpdf2 não instalado — pip install fpdf2")

    data_fmt = data_emissao or str(_date.today())
    try:
        from datetime import datetime as _dt
        d = _dt.strptime(data_fmt[:10], "%Y-%m-%d")
        data_fmt = d.strftime("%d/%m/%Y")
    except Exception:
        pass

    pdf = _OrdemServicoPDF(format="A4")
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=20)

    def _campo(label, valor, largura_label=50):
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(largura_label, 7, label + ":", border="B")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 7, str(valor or ""), border="B", ln=True)
        pdf.ln(1)

    _campo("Nº OS",         numero_os or "______")
    _campo("Funcionário",   nome_funcionario)
    _campo("Função",        funcao)
    _campo("Local / Obra",  obra)
    _campo("Data emissão",  data_fmt)
    _campo("Responsável",   responsavel)
    pdf.ln(4)

    # Corpo da OS
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "INSTRUÇÕES DE SEGURANÇA", ln=True)
    pdf.set_draw_color(180, 180, 180)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(2)

    instrucoes = [
        ("1. EPIs obrigatórios", "Utilize sempre os EPIs fornecidos pela empresa. "
         "A recusa do uso é motivo de advertência (CLT art. 158 parágrafo único)."),
        ("2. Acidentes", "Comunique imediatamente qualquer acidente ou incidente ao "
         "supervisor responsável, mesmo que não haja lesão aparente."),
        ("3. Máquinas e equipamentos", "Opere somente máquinas e equipamentos para os "
         "quais esteja habilitado. Proibido operar com defeito mecânico ou sob efeito "
         "de álcool/substâncias."),
        ("4. Agrotóxicos", "Aplique agrotóxicos somente com treinamento NR-31 e EPI "
         "completo (máscara, luva, avental e botas impermeáveis)."),
        ("5. Pausas e hidratação", "Realize pausas conforme escala e mantenha "
         "hidratação adequada, especialmente em atividades a céu aberto."),
    ]
    if observacao:
        instrucoes.append(("6. Observações específicas", observacao))

    for titulo, texto in instrucoes:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, titulo, ln=True)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 5, texto)
        pdf.ln(2)

    # Assinatura
    pdf.ln(8)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(90, 5, "_" * 52, ln=False)
    pdf.cell(0, 5, "_" * 45, ln=True)
    pdf.cell(90, 5, f"Assinatura do Colaborador - {nome_funcionario}", ln=False)
    pdf.cell(0, 5, f"Responsável / Data: ______/______/________", ln=True)
    pdf.ln(2)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 4,
        "Declaro que recebi as instruções de segurança acima e me comprometo a cumpri-las "
        "integralmente durante o exercício de minhas atividades.")

    buf = io.BytesIO()
    pdf.output(buf)
    return buf.getvalue()
