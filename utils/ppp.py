# -*- coding: utf-8 -*-
"""
utils/ppp.py
============
PPP — Perfil Profissiográfico Previdenciário (IN INSS 128/2022).

Gera o documento em PDF a partir dos dados já existentes no banco:
funcionarios, epi_controle e pcmso.
Sem tabela nova — leitura apenas.
"""
from __future__ import annotations

import logging
from datetime import date, datetime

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

try:
    from utils.cpf_cripto import decifrar_cpf
except ImportError:
    from cpf_cripto import decifrar_cpf
try:
    from utils.formatadores import formatar_cpf
except ImportError:
    from formatadores import formatar_cpf


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa

logger = logging.getLogger(__name__)


# ─── Consultas ────────────────────────────────────────────────────────────────

def _buscar_dados_funcionario(nome: str) -> dict:
    try:
        with get_connection() as conn:
            row = conn.execute(
                """SELECT nome, cargo, setor, data_admissao,
                          COALESCE(salario_base,0) as salario_base,
                          COALESCE(pis_pasep, pis, '') as pis_nis,
                          cpf, rg, data_nascimento, cbo
                   FROM funcionarios WHERE nome=? LIMIT 1""",
                (nome,),
            ).fetchone()
            if row:
                cols = ["nome","cargo","setor","data_admissao","salario_base",
                        "pis_nis","cpf","rg","data_nascimento","cbo"]
                dados = dict(zip(cols, row))
                dados["cpf"] = formatar_cpf(decifrar_cpf(dados.get("cpf")))
                return dados
    except Exception as e:
        logger.warning("ppp.buscar_func: %s", e)
    return {}


def _tabelas_existentes() -> set[str]:
    """Retorna conjunto de tabelas presentes no banco."""
    try:
        with get_connection() as conn:
            return {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
    except Exception:
        return set()


def _buscar_epis(nome: str) -> list[dict]:
    tabelas_db = _tabelas_existentes()
    candidatos = [
        ("epi_controle",
         "SELECT descricao as epi, ca, data_entrega, validade, quantidade "
         "FROM epi_controle WHERE funcionario_nome=? ORDER BY data_entrega DESC"),
        ("controle_epi",
         "SELECT descricao as epi, ca, data_entrega, validade, 1 as quantidade "
         "FROM controle_epi WHERE funcionario=? ORDER BY data_entrega DESC"),
    ]
    for tabela, sql in candidatos:
        if tabela not in tabelas_db:
            continue
        try:
            with get_connection() as conn:
                df = pd.read_sql(sql, conn, params=(nome,))
                if not df.empty:
                    return df.to_dict("records")
        except Exception as e:
            logger.debug("ppp._buscar_epis[%s]: %s", tabela, e)
    return []


def _buscar_aso(nome: str) -> list[dict]:
    tabelas_db = _tabelas_existentes()
    candidatos = [
        ("aso_funcionarios",
         "SELECT tipo_aso, data_aso, resultado, medico, crm, proximo_aso as proximo "
         "FROM aso_funcionarios WHERE funcionario=? ORDER BY data_aso DESC"),
        ("pcmso_exames",
         "SELECT tipo_exame as tipo_aso, data_exame as data_aso, resultado, "
         "medico_responsavel as medico, crm_medico as crm, proximo_exame as proximo "
         "FROM pcmso_exames WHERE funcionario_nome=? ORDER BY data_exame DESC"),
    ]
    for tabela, sql in candidatos:
        if tabela not in tabelas_db:
            continue
        try:
            with get_connection() as conn:
                df = pd.read_sql(sql, conn, params=(nome,))
                if not df.empty:
                    return df.to_dict("records")
        except Exception as e:
            logger.debug("ppp._buscar_aso[%s]: %s", tabela, e)
    return []


def _buscar_riscos(cargo: str, setor: str) -> list[dict]:
    tabelas_db = _tabelas_existentes()
    candidatos = [
        ("riscos_ocupacionais",
         "SELECT tipo_risco as risco, descricao, nivel_exposicao as intensidade, medida_controle "
         "FROM riscos_ocupacionais WHERE cargo=? OR setor=?"),
        ("laudo_riscos",
         "SELECT agente_risco as risco, descricao, grau as intensidade, controle as medida_controle "
         "FROM laudo_riscos WHERE cargo=? OR setor=?"),
    ]
    for tabela, sql in candidatos:
        if tabela not in tabelas_db:
            continue
        try:
            with get_connection() as conn:
                df = pd.read_sql(sql, conn, params=(cargo, setor))
                if not df.empty:
                    return df.to_dict("records")
        except Exception as e:
            logger.debug("ppp._buscar_riscos[%s]: %s", tabela, e)
    return []


# ─── PDF ─────────────────────────────────────────────────────────────────────

def _gerar_ppp(
    funcionario: dict,
    epis: list[dict],
    asos: list[dict],
    riscos: list[dict],
    empresa: str,
    cnpj: str,
    responsavel: str,
    crea_cnpj_resp: str,
    data_saida: str = "",
    obs: str = "",
) -> bytes:
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("fpdf2 não instalado.")

    _MAP = {
        "ã":"a","â":"a","á":"a","à":"a","õ":"o","ô":"o","ó":"o","ê":"e","é":"e",
        "í":"i","ú":"u","ç":"c","Ã":"A","Â":"A","Á":"A","Õ":"O","Ô":"O","Ó":"O",
        "Ê":"E","É":"E","Í":"I","Ú":"U","Ç":"C","—":" - ","–":" - ",
        "º":"o","ª":"a",
    }
    def s(v) -> str:
        t = str(v) if v is not None else ""
        for a, b in _MAP.items(): t = t.replace(a, b)
        return t

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(15, 15, 15)
    pdf.add_page()
    W = 180

    def _titulo_secao(txt: str) -> None:
        pdf.set_fill_color(30, 58, 92)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(W, 6, txt, fill=True, ln=True)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 9)

    def _campo(label: str, valor, w_label: float = 50, w_val: float = 80) -> None:
        pdf.set_font("Helvetica", "B", 8); pdf.cell(w_label, 5, s(label) + ":")
        pdf.set_font("Helvetica", "", 8); pdf.cell(w_val, 5, s(valor), ln=True)

    def _linha(a: tuple, b: tuple | None = None) -> None:
        pdf.set_font("Helvetica", "B", 8); pdf.cell(a[2], 5, s(a[0]) + ":")
        pdf.set_font("Helvetica", "", 8); pdf.cell(a[3], 5, s(a[1]))
        if b:
            pdf.set_font("Helvetica", "B", 8); pdf.cell(b[2], 5, s(b[0]) + ":")
            pdf.set_font("Helvetica", "", 8); pdf.cell(b[3], 5, s(b[1]))
        pdf.ln()

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    # Cabeçalho
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(W, 8, "PERFIL PROFISSIOGRAFICO PREVIDENCIARIO - PPP", align="C", ln=True)
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(W, 4, "IN INSS n. 128/2022 | Art. 58 da Lei 8.213/91", align="C", ln=True)
    pdf.ln(3)

    # I — Dados da Empresa
    _titulo_secao("I - DADOS DA EMPRESA")
    _linha(("Razao Social", empresa, 45, 90), ("CNPJ", cnpj, 15, 30))
    pdf.ln(1)

    # II — Dados do Trabalhador
    _titulo_secao("II - DADOS DO TRABALHADOR")
    nome = funcionario.get("nome","")
    _linha(("Nome", nome, 15, 100), ("Data Nasc.", s(funcionario.get("data_nascimento","")), 20, 35))
    _linha(("CPF", s(funcionario.get("cpf","")), 15, 50), ("PIS/PASEP", s(funcionario.get("pis_nis","")), 20, 40))
    _linha(("Cargo/Funcao", s(funcionario.get("cargo","")), 30, 60), ("CBO", s(funcionario.get("cbo","")), 15, 55))
    _linha(("Setor", s(funcionario.get("setor","")), 15, 60), ("Adm.", s(funcionario.get("data_admissao","")), 15, 60))
    if data_saida:
        _linha(("Data Saida", data_saida, 20, 40))
    pdf.ln(2)

    # III — Registros Ambientais
    _titulo_secao("III - REGISTROS AMBIENTAIS (Riscos Identificados)")
    if riscos:
        pdf.set_font("Helvetica", "B", 8)
        for col, w in [("Agente de Risco",65),("Descricao",65),("Intensidade",25),("Controle",25)]:
            pdf.cell(w, 5, col, border=1, align="C")
        pdf.ln()
        pdf.set_font("Helvetica", "", 7)
        for r in riscos[:15]:
            pdf.cell(65, 4, s(r.get("risco","")), border=1)
            pdf.cell(65, 4, s(r.get("descricao","")), border=1)
            pdf.cell(25, 4, s(r.get("intensidade","")), border=1, align="C")
            pdf.cell(25, 4, s(r.get("medida_controle","")), border=1)
            pdf.ln()
    else:
        pdf.set_font("Helvetica","I",8)
        pdf.cell(W, 5, "Nenhum risco registrado no sistema.", ln=True)
    pdf.ln(2)

    # IV — EPIs
    _titulo_secao("IV - EQUIPAMENTOS DE PROTECAO INDIVIDUAL (EPIs)")
    if epis:
        pdf.set_font("Helvetica","B",8)
        for col, w in [("EPI",75),("CA",20),("Data Entrega",30),("Validade",30),("Qtd",25)]:
            pdf.cell(w, 5, col, border=1, align="C")
        pdf.ln()
        pdf.set_font("Helvetica","",7)
        for e in epis[:15]:
            pdf.cell(75, 4, s(e.get("epi","")), border=1)
            pdf.cell(20, 4, s(e.get("ca","")), border=1, align="C")
            pdf.cell(30, 4, s(e.get("data_entrega","")), border=1, align="C")
            pdf.cell(30, 4, s(e.get("validade","")), border=1, align="C")
            pdf.cell(25, 4, s(e.get("quantidade","")), border=1, align="C")
            pdf.ln()
    else:
        pdf.set_font("Helvetica","I",8)
        pdf.cell(W, 5, "Nenhum EPI registrado.", ln=True)
    pdf.ln(2)

    # V — Exames / ASO
    _titulo_secao("V - RESULTADO DE MONITORIZACAO BIOLOGICA / EXAMES (ASO)")
    if asos:
        pdf.set_font("Helvetica","B",8)
        for col, w in [("Tipo ASO",50),("Data",25),("Resultado",35),("Medico",45),("CRM",25)]:
            pdf.cell(w, 5, col, border=1, align="C")
        pdf.ln()
        pdf.set_font("Helvetica","",7)
        for a in asos[:10]:
            pdf.cell(50, 4, s(a.get("tipo_aso","")), border=1)
            pdf.cell(25, 4, s(a.get("data_aso","")), border=1, align="C")
            pdf.cell(35, 4, s(a.get("resultado","")), border=1)
            pdf.cell(45, 4, s(a.get("medico","")), border=1)
            pdf.cell(25, 4, s(a.get("crm","")), border=1, align="C")
            pdf.ln()
    else:
        pdf.set_font("Helvetica","I",8)
        pdf.cell(W, 5, "Nenhum ASO registrado.", ln=True)
    pdf.ln(2)

    # VI — Responsável
    _titulo_secao("VI - RESPONSAVEL PELAS INFORMACOES")
    _campo("Nome/Razao Social", responsavel)
    _campo("CNPJ/CPF do Responsavel", crea_cnpj_resp)
    _campo("Data de Emissao", datetime.now().strftime("%d/%m/%Y"))
    pdf.ln(2)

    if obs:
        _titulo_secao("OBSERVACOES")
        pdf.set_font("Helvetica","",8)
        pdf.multi_cell(W, 5, s(obs))
        pdf.ln(1)

    # Assinatura
    pdf.ln(6)
    y = pdf.get_y()
    pdf.line(20, y, 90, y); pdf.line(110, y, 190, y)
    pdf.set_font("Helvetica","",8)
    pdf.set_xy(20, y+2); pdf.cell(70, 4, "Assinatura e Carimbo do Responsavel")
    pdf.set_xy(110, y+2); pdf.cell(80, 4, "Assinatura do Trabalhador")
    pdf.ln(10)
    pdf.set_font("Helvetica","I",6)
    pdf.cell(W, 3,
             f"PPP emitido pelo Sistema Kitagawa em {datetime.now().strftime('%d/%m/%Y %H:%M')} "
             f"| IN INSS 128/2022", align="C")

    return bytes(pdf.output())


# ─── UI ──────────────────────────────────────────────────────────────────────

def aba_ppp() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        try:
            from ui_estilo import cabecalho_pagina
        except ImportError:
            def cabecalho_pagina(t, s="", i=""): st.title(f"{i} {t}")

    cabecalho_pagina("PPP", "Perfil Profissiográfico Previdenciário — IN INSS 128/2022", "📜")

    st.info("O PPP consolida dados de riscos, EPIs e exames do banco para geração do documento previdenciário.")

    funcionarios = listar_nomes_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo."); return

    c1, c2 = st.columns(2)
    func_nome = c1.selectbox("Funcionário *", funcionarios, key="ppp_func")
    data_saida = c2.date_input("Data de Saída (apenas rescisão)",
                                value=None, key="ppp_saida", format="DD/MM/YYYY")

    func_dados = _buscar_dados_funcionario(func_nome)

    with st.expander("🏢 Dados da Empresa"):
        empresa = st.text_input("Razão Social *", value=_dados_empresa()["nome"] or "IRMÃOS KITAGAWA LTDA", key="ppp_emp")
        cnpj = st.text_input("CNPJ", value=_dados_empresa()["cnpj"], key="ppp_cnpj")

    with st.expander("👤 Responsável Técnico"):
        resp = st.text_input("Nome / Razão Social do Responsável *", key="ppp_resp")
        crea_cnpj = st.text_input("CNPJ/CPF ou CREA", key="ppp_crea")

    obs = st.text_area("Observações adicionais", height=68, key="ppp_obs")

    # Preview dos dados
    col_a, col_b, col_c = st.columns(3)
    epis = _buscar_epis(func_nome)
    asos = _buscar_aso(func_nome)
    riscos = _buscar_riscos(
        func_dados.get("cargo",""),
        func_dados.get("setor","")
    )
    col_a.metric("EPIs registrados", len(epis))
    col_b.metric("ASOs registrados", len(asos))
    col_c.metric("Riscos identificados", len(riscos))

    if not epis:
        st.caption("⚠️ Nenhum EPI encontrado. Registre na aba EPI antes de gerar o PPP.")
    if not asos:
        st.caption("⚠️ Nenhum ASO encontrado. Registre no PCMSO antes de gerar o PPP.")

    st.markdown("---")
    if st.button("📄 Gerar PPP (PDF)", type="primary", width="stretch", key="ppp_gerar"):
        if not empresa.strip():
            st.error("Razão Social obrigatória."); return
        if not resp.strip():
            st.error("Responsável técnico obrigatório."); return
        try:
            pdf_b = _gerar_ppp(
                funcionario=func_dados,
                epis=epis,
                asos=asos,
                riscos=riscos,
                empresa=empresa,
                cnpj=cnpj,
                responsavel=resp,
                crea_cnpj_resp=crea_cnpj,
                data_saida=str(data_saida) if data_saida else "",
                obs=obs,
            )
            fname = f"PPP_{func_nome.replace(' ','_')}_{date.today()}.pdf"
            _dl_btn("⬇️ Baixar PPP PDF", data=pdf_b, file_name=fname,
                    mime="application/pdf", key="ppp_dl")
            botao_imprimir_pdf(pdf_b)
            st.success("PPP gerado com sucesso!")
        except Exception as e:
            _exibir_erro(e, ctx="gerar PPP")
