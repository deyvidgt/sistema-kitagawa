# -*- coding: utf-8 -*-
"""
utils/efd_reinf.py
==================
EFD-Reinf — Escrituração Fiscal Digital de Retenções e Outras Informações Fiscais.
Gera eventos R-1000 (cadastro contribuinte) e R-2010 (serviços tomados — INSS retido).
Entregue mensalmente via eSocial web services ou programa SPED.
"""
from __future__ import annotations

import logging
import re
from datetime import date
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.download_utils import exibir_erro as _exibir_erro, download_button as _dl
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
    _dl = st.download_button


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa

logger = logging.getLogger(__name__)

_AMBIENTE = "2"  # 1=Produção, 2=Homologação/Testes
_VERSAO = "2.01.01"


def _cpf_limpo(v: str) -> str:
    return re.sub(r"\D", "", v or "")


def _pretty(elem: Element) -> str:
    rough = tostring(elem, encoding="unicode")
    return minidom.parseString(rough).toprettyxml(indent="  ")


def _ts_evento() -> str:
    from datetime import datetime
    return datetime.now().strftime("%Y%m%d%H%M%S")


# ─────────────────────────────────────────────────────────────────────────────
# R-1000 — Informações do Contribuinte
# ─────────────────────────────────────────────────────────────────────────────

def gerar_r1000(
    cnpj: str,
    razao_social: str,
    classificacao_tributaria: str = "01",  # 01=Geral, 07=MEI, 22=Imune, 99=Outras
    competencia: str = "",  # "AAAA-MM"
) -> str:
    """Gera XML R-1000 — cadastro do contribuinte na EFD-Reinf."""
    comp = competencia or date.today().strftime("%Y-%m")
    cnpj_limpo = _cpf_limpo(cnpj)[:14]
    ts = _ts_evento()

    reinf = Element("Reinf", xmlns=f"http://www.reinf.esocial.gov.br/api/schemas/evtInfoContribuinte/v{_VERSAO}")
    evt = SubElement(reinf, "evtInfoContri", Id=f"R-1000|{cnpj_limpo}|{comp}|{ts}")

    ide = SubElement(evt, "ideEvento")
    SubElement(ide, "tpAmb").text   = _AMBIENTE
    SubElement(ide, "procEmi").text = "1"  # 1=aplicativo do contribuinte
    SubElement(ide, "verProc").text = "1.0"

    ide_c = SubElement(evt, "ideContri")
    SubElement(ide_c, "tpInsc").text = "1"  # 1=CNPJ
    SubElement(ide_c, "nrInsc").text = cnpj_limpo[:8]  # CNPJ raiz

    info = SubElement(evt, "infoContri")
    incl = SubElement(info, "inclContri")
    SubElement(incl, "idePeriodo").text = comp
    SubElement(incl, "nmRazao").text    = razao_social[:100]
    SubElement(incl, "classTrib").text  = classificacao_tributaria
    SubElement(incl, "indEscrituracao").text = "1"  # 1=EFD-REINF
    SubElement(incl, "indDesoneracao").text  = "N"
    SubElement(incl, "indAcordoIsenMulta").text = "N"
    SubElement(incl, "indSitPJ").text    = "0"  # 0=ativa

    return _pretty(reinf)


# ─────────────────────────────────────────────────────────────────────────────
# R-2010 — Retenção Contribuição Previdenciária — Serviços Tomados
# ─────────────────────────────────────────────────────────────────────────────

def gerar_r2010(
    cnpj_contratante: str,
    cnpj_prestador: str,
    razao_prestador: str,
    competencia: str,      # "AAAA-MM"
    cnae_servico: str,
    valor_bruto: float,
    valor_bc_cp: float,    # base de cálculo da contribuição previdenciária
    valor_contrib: float,  # INSS retido (11% sobre BC)
    valor_senar: float = 0.0,
    cnpj_estab: str = "",  # estabelecimento contratante (se diferente da empresa)
) -> str:
    """Gera XML R-2010 — INSS retido sobre serviços tomados de terceiros."""
    comp = competencia or date.today().strftime("%Y-%m")
    cnpj_cont = _cpf_limpo(cnpj_contratante)[:14]
    cnpj_prest = _cpf_limpo(cnpj_prestador)[:14]
    cnpj_est = _cpf_limpo(cnpj_estab or cnpj_contratante)[:14]
    ts = _ts_evento()

    reinf = Element("Reinf", xmlns=f"http://www.reinf.esocial.gov.br/api/schemas/evtServTom/v{_VERSAO}")
    evt = SubElement(reinf, "evtServTom", Id=f"R-2010|{cnpj_cont}|{comp}|{ts}")

    ide = SubElement(evt, "ideEvento")
    SubElement(ide, "indRetif").text = "1"  # 1=original
    SubElement(ide, "perApur").text  = comp
    SubElement(ide, "tpAmb").text    = _AMBIENTE
    SubElement(ide, "procEmi").text  = "1"
    SubElement(ide, "verProc").text  = "1.0"

    ide_c = SubElement(evt, "ideContri")
    SubElement(ide_c, "tpInsc").text = "1"
    SubElement(ide_c, "nrInsc").text = cnpj_cont[:8]

    ide_est = SubElement(evt, "ideEstab")
    SubElement(ide_est, "tpInscEstab").text = "1"
    SubElement(ide_est, "nrInscEstab").text  = cnpj_est

    ide_prest = SubElement(ide_est, "idePrestador")
    SubElement(ide_prest, "tpInscPrestador").text = "1"
    SubElement(ide_prest, "nrInscPrestador").text  = cnpj_prest

    info_tom = SubElement(ide_prest, "infoTomador")
    ide_contrato = SubElement(info_tom, "ideEstabCont")
    SubElement(ide_contrato, "tpInscEstabCont").text = "1"
    SubElement(ide_contrato, "nrInscEstabCont").text  = cnpj_est

    info_servs = SubElement(info_tom, "infoServs")
    info_serv = SubElement(info_servs, "infoServ")
    SubElement(info_serv, "dtIniValid").text = comp
    SubElement(info_serv, "dtFimValid").text = comp
    SubElement(info_serv, "CNAEServ").text   = cnae_servico[:7]
    SubElement(info_serv, "vrBruto").text    = f"{valor_bruto:.2f}"
    SubElement(info_serv, "indCPRB").text    = "0"  # 0=não substitui

    info_cp = SubElement(info_serv, "infoCP")
    SubElement(info_cp, "vrBCCP").text    = f"{valor_bc_cp:.2f}"
    SubElement(info_cp, "vrContrib").text = f"{valor_contrib:.2f}"
    if valor_senar > 0:
        SubElement(info_cp, "vrSenar").text = f"{valor_senar:.2f}"

    return _pretty(reinf)


# ─────────────────────────────────────────────────────────────────────────────
# R-9001 — Fechamento de Período
# ─────────────────────────────────────────────────────────────────────────────

def gerar_r9001(cnpj: str, competencia: str, total_contrib: float) -> str:
    """Gera XML R-9001 — fechamento dos eventos R-2010 do período."""
    comp = competencia or date.today().strftime("%Y-%m")
    cnpj_limpo = _cpf_limpo(cnpj)[:14]
    ts = _ts_evento()

    reinf = Element("Reinf", xmlns=f"http://www.reinf.esocial.gov.br/api/schemas/evtFechamento/v{_VERSAO}")
    evt = SubElement(reinf, "evtFechamento", Id=f"R-9001|{cnpj_limpo}|{comp}|{ts}")

    ide = SubElement(evt, "ideEvento")
    SubElement(ide, "indRetif").text = "1"
    SubElement(ide, "perApur").text  = comp
    SubElement(ide, "tpAmb").text    = _AMBIENTE
    SubElement(ide, "procEmi").text  = "1"
    SubElement(ide, "verProc").text  = "1.0"

    ide_c = SubElement(evt, "ideContri")
    SubElement(ide_c, "tpInsc").text = "1"
    SubElement(ide_c, "nrInsc").text = cnpj_limpo[:8]

    fech = SubElement(evt, "infoFechamento")
    SubElement(fech, "dtFecham").text  = date.today().isoformat()
    SubElement(fech, "vrTotalContrib").text = f"{total_contrib:.2f}"

    return _pretty(reinf)


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_efd_reinf() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "EFD-Reinf — Escrituração Fiscal Digital",
        subtitulo="Gera eventos R-1000 (contribuinte), R-2010 (serviços tomados com INSS retido) e R-9001 (fechamento).",
        icone="📑",
    )

    global _AMBIENTE
    amb = st.radio("Ambiente", ["2 — Homologação/Testes", "1 — Produção"],
                   index=0, key="reinf_amb", horizontal=True)
    _AMBIENTE = amb[0]

    c1, c2 = st.columns(2)
    with c1:
        cnpj_emp = st.text_input("CNPJ da empresa (contratante)", value=_dados_empresa()["cnpj"], placeholder="00.000.000/0001-00",
                                  key="reinf_cnpj")
    with c2:
        razao = st.text_input("Razão social", value=_dados_empresa()["nome"], key="reinf_razao")

    if not cnpj_emp:
        st.warning("⚠️ Informe o CNPJ para gerar os XMLs.")
        return

    st.divider()

    tab_r1000, tab_r2010, tab_r9001 = st.tabs([
        "📋 R-1000 Contribuinte",
        "🔧 R-2010 Serviços Tomados",
        "🔒 R-9001 Fechamento",
    ])

    with tab_r1000:
        st.caption("R-1000: registra sua empresa no ambiente EFD-Reinf. Envio único ou quando houver alteração.")
        import datetime as _dt
        _hoje = _dt.date.today()
        comp_1000 = st.text_input("Competência (AAAA-MM)",
                                   value=f"{_hoje.year}-{_hoje.month:02d}",
                                   key="reinf_comp_1000")
        classe = st.selectbox("Classificação tributária",
                               ["01 — Empresa em geral", "07 — MEI",
                                "22 — Entidade imune/isenta", "99 — Outras"],
                               key="reinf_classe")
        if st.button("⚙️ Gerar R-1000", key="reinf_btn_1000"):
            try:
                xml = gerar_r1000(cnpj_emp, razao, classe[:2], comp_1000)
                st.code(xml, language="xml")
                _dl("⬇️ Baixar R-1000.xml",
                    data=xml.encode("utf-8"),
                    file_name=f"R1000_{comp_1000}.xml",
                    mime="application/xml",
                    key="reinf_dl_1000")
            except Exception as e:
                _exibir_erro(e, ctx="gerar R-1000")

    with tab_r2010:
        st.caption("R-2010: um evento por prestador por competência. Registra INSS (11%) retido na nota fiscal de serviços.")

        c_p1, c_p2 = st.columns(2)
        with c_p1:
            cnpj_prest = st.text_input("CNPJ do prestador de serviço",
                                        placeholder="00.000.000/0001-00", key="reinf_cnpj_prest")
            razao_prest = st.text_input("Nome/Razão do prestador", key="reinf_razao_prest")
        with c_p2:
            comp_2010 = st.text_input("Competência (AAAA-MM)",
                                       value=f"{_dt.date.today().year}-{_dt.date.today().month:02d}",
                                       key="reinf_comp_2010")
            cnae_serv = st.text_input("CNAE do serviço (7 dígitos)",
                                       value="7112000", help="Ex: 7112000 = Serv. de engenharia",
                                       key="reinf_cnae")

        c_v1, c_v2, c_v3 = st.columns(3)
        vr_bruto  = c_v1.number_input("Valor bruto NF (R$)", min_value=0.0, step=100.0, key="reinf_bruto")
        vr_bc     = c_v2.number_input("Base de cálculo INSS (R$)",
                                       value=round(vr_bruto, 2),
                                       min_value=0.0, step=100.0, key="reinf_bc")
        vr_inss   = c_v3.number_input("INSS retido (R$)",
                                       value=round(vr_bc * 0.11, 2),
                                       min_value=0.0, step=10.0, key="reinf_inss")
        vr_senar  = st.number_input("SENAR (R$) — apenas agropecuária",
                                     min_value=0.0, value=0.0, step=1.0, key="reinf_senar",
                                     help="Alíquota 0,2% para atividade rural conforme Lei 8.315/91")

        if st.button("⚙️ Gerar R-2010", key="reinf_btn_2010"):
            if not cnpj_prest:
                st.error("Informe o CNPJ do prestador.")
            else:
                try:
                    xml = gerar_r2010(cnpj_emp, cnpj_prest, razao_prest, comp_2010,
                                       cnae_serv, vr_bruto, vr_bc, vr_inss, vr_senar)
                    st.code(xml, language="xml")
                    nm = razao_prest.replace(" ", "_")[:30] or "prestador"
                    _dl("⬇️ Baixar R-2010.xml",
                        data=xml.encode("utf-8"),
                        file_name=f"R2010_{comp_2010}_{nm}.xml",
                        mime="application/xml",
                        key="reinf_dl_2010")
                except Exception as e:
                    _exibir_erro(e, ctx="gerar R-2010")

    with tab_r9001:
        st.caption("R-9001: fecha o período após enviar todos os R-2010. Obrigatório para validar a escrituração.")
        comp_fech = st.text_input("Competência (AAAA-MM)",
                                   value=f"{_dt.date.today().year}-{_dt.date.today().month:02d}",
                                   key="reinf_comp_fech")
        total_fech = st.number_input("Total INSS retido no período (R$)",
                                      min_value=0.0, step=10.0, key="reinf_total_fech")
        if st.button("⚙️ Gerar R-9001", key="reinf_btn_9001"):
            try:
                xml = gerar_r9001(cnpj_emp, comp_fech, total_fech)
                st.code(xml, language="xml")
                _dl("⬇️ Baixar R-9001.xml",
                    data=xml.encode("utf-8"),
                    file_name=f"R9001_{comp_fech}.xml",
                    mime="application/xml",
                    key="reinf_dl_9001")
            except Exception as e:
                _exibir_erro(e, ctx="gerar R-9001")

    st.divider()
    st.caption(
        "💡 Envie os XMLs via **SPED Escrituração Digital → EFD-Reinf** ou pelo portal "
        "e-CAC. Para atividade rural (cana-de-açúcar), verifique se há obrigatoriedade "
        "de SENAR (0,2%) e GILRAT (RAT × FAP) sobre mão de obra própria."
    )
