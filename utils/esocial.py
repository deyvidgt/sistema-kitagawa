# -*- coding: utf-8 -*-
"""
utils/esocial.py
================
Exportação e-Social — eventos S-2200 (admissão), S-2220 (ASO),
S-2299 (desligamento). Gera XML conforme leiaute e-Social versão 2.5.

Referência: https://www.gov.br/esocial
"""
from __future__ import annotations

import logging
import io
import re
from datetime import date
from typing import Optional
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.cpf_cripto import decifrar_cpf
except ImportError:
    from cpf_cripto import decifrar_cpf

try:
    from utils.calculos_trabalhistas import calcular_inss, calcular_irrf
    from utils.constantes_trabalhistas import FGTS_ALIQUOTA
except ImportError:
    from calculos_trabalhistas import calcular_inss, calcular_irrf
    from constantes_trabalhistas import FGTS_ALIQUOTA


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa

logger = logging.getLogger(__name__)

_VERSAO_LEIAUTE = "S-1.3"
_AMBIENTE = "2"  # 1=Produção, 2=Testes


def _pretty(elem: Element) -> str:
    rough = tostring(elem, encoding="unicode", xml_declaration=False)
    return minidom.parseString(rough).toprettyxml(indent="  ")


def _cpf_limpo(cpf: str) -> str:
    return re.sub(r"\D", "", cpf or "")


def _cpf_trab(cpf: str) -> str:
    """CPF do trabalhador decifrado e reduzido a 11 dígitos (coluna cpf é cifrada)."""
    return re.sub(r"\D", "", decifrar_cpf(cpf) or "")


def _data_iso(dt: str) -> str:
    try:
        return str(dt)[:10]
    except Exception:
        return date.today().isoformat()


# ─────────────────────────────────────────────────────────────────────────────
# S-2200 — Admissão
# ─────────────────────────────────────────────────────────────────────────────

def gerar_s2200(
    funcionario: dict,
    empregador_cnpj: str,
    empregador_razao: str,
) -> str:
    raiz = Element("eSocial", xmlns="http://www.esocial.gov.br/schema/evt/evtAdmissao/v03_00_00")
    evt  = SubElement(raiz, "evtAdmissao", Id=f"ID1{empregador_cnpj.replace('.','').replace('/','').replace('-','')}{date.today().strftime('%Y%m%d%H%M%S')}00001")
    ide_evento = SubElement(evt, "ideEvento")
    SubElement(ide_evento, "indRetif").text = "1"
    SubElement(ide_evento, "tpAmb").text = _AMBIENTE
    SubElement(ide_evento, "procEmi").text = "1"
    SubElement(ide_evento, "verProc").text = "1.0"

    ide_emp = SubElement(evt, "ideEmpregador")
    SubElement(ide_emp, "tpInsc").text = "1"
    SubElement(ide_emp, "nrInsc").text = _cpf_limpo(empregador_cnpj)[:14]

    trabalhador = SubElement(evt, "trabalhador")
    SubElement(trabalhador, "cpfTrab").text = _cpf_trab(funcionario.get("cpf", ""))
    SubElement(trabalhador, "nmTrab").text  = funcionario.get("nome", "")
    SubElement(trabalhador, "sexo").text    = funcionario.get("sexo", "M")
    SubElement(trabalhador, "racaCor").text = "9"
    SubElement(trabalhador, "estCiv").text  = funcionario.get("estado_civil", "9")
    SubElement(trabalhador, "grauInstr").text = funcionario.get("grau_instrucao", "07")

    vinculo = SubElement(evt, "vinculo")
    SubElement(vinculo, "matricula").text    = funcionario.get("matricula", "")
    SubElement(vinculo, "tpRegTrab").text    = "1"
    SubElement(vinculo, "tpRegPrev").text    = "1"
    SubElement(vinculo, "dtAdm").text        = _data_iso(funcionario.get("data_admissao", ""))
    SubElement(vinculo, "tpAdmissao").text   = "1"
    SubElement(vinculo, "indAdmissao").text  = "1"
    SubElement(vinculo, "nrProcTrab").text   = ""

    info_cargo = SubElement(vinculo, "infoCargo")
    SubElement(info_cargo, "nmCargo").text    = funcionario.get("cargo", "")
    SubElement(info_cargo, "CBOCargo").text   = funcionario.get("cbo", "111110")

    remuneracao = SubElement(vinculo, "remuneracao")
    SubElement(remuneracao, "vrSalFx").text   = f"{float(funcionario.get('salario_base', 0)):.2f}"
    SubElement(remuneracao, "undSalFixo").text = "5"  # mensal
    SubElement(remuneracao, "dscSalVar").text  = ""

    return _pretty(raiz)


# ─────────────────────────────────────────────────────────────────────────────
# S-2299 — Desligamento
# ─────────────────────────────────────────────────────────────────────────────

def gerar_s2299(
    funcionario: dict,
    empregador_cnpj: str,
    motivo_desligamento: str = "01",
) -> str:
    raiz = Element("eSocial", xmlns="http://www.esocial.gov.br/schema/evt/evtDesligamento/v03_00_00")
    evt  = SubElement(raiz, "evtDesligamento",
                      Id=f"ID1{_cpf_limpo(empregador_cnpj)}{date.today().strftime('%Y%m%d%H%M%S')}00001")
    ide  = SubElement(evt, "ideEvento")
    SubElement(ide, "indRetif").text = "1"
    SubElement(ide, "tpAmb").text   = _AMBIENTE
    SubElement(ide, "procEmi").text = "1"
    SubElement(ide, "verProc").text = "1.0"

    ide_emp = SubElement(evt, "ideEmpregador")
    SubElement(ide_emp, "tpInsc").text = "1"
    SubElement(ide_emp, "nrInsc").text = _cpf_limpo(empregador_cnpj)[:14]

    ide_vinculo = SubElement(evt, "ideVinculo")
    SubElement(ide_vinculo, "cpfTrab").text  = _cpf_trab(funcionario.get("cpf", ""))
    SubElement(ide_vinculo, "matricula").text = funcionario.get("matricula", "")

    info_desl = SubElement(evt, "infoDeslig")
    SubElement(info_desl, "mtvDeslig").text = motivo_desligamento
    SubElement(info_desl, "dtDeslig").text  = _data_iso(funcionario.get("data_demissao", ""))

    return _pretty(raiz)


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

_MOTIVOS_DESLIG = {
    "01": "01 — Rescisão com justa causa por iniciativa do empregador",
    "02": "02 — Rescisão sem justa causa por iniciativa do empregador",
    "03": "03 — Rescisão por iniciativa do empregado com justa causa",
    "04": "04 — Pedido de demissão",
    "11": "11 — Término do contrato por prazo determinado",
}



# ─────────────────────────────────────────────────────────────────────────────
# S-2210 — CAT (Comunicação de Acidente de Trabalho)
# ─────────────────────────────────────────────────────────────────────────────

_MOTIVOS_CAT = {
    "1": "01 — Típico",
    "2": "02 — Doença Ocupacional",
    "3": "03 — Trajeto",
}

def gerar_s2210(cat: dict, empregador_cnpj: str) -> str:
    """Gera XML S-2210 — Comunicação de Acidente de Trabalho."""
    raiz = Element("eSocial", xmlns="http://www.esocial.gov.br/schema/evt/evtCAT/v01_00_00")
    evt = SubElement(raiz, "evtCAT",
                     Id=f"ID1{_cpf_limpo(empregador_cnpj)}{date.today().strftime('%Y%m%d%H%M%S')}00001")
    ide = SubElement(evt, "ideEvento")
    SubElement(ide, "indRetif").text = "1"
    SubElement(ide, "tpAmb").text   = _AMBIENTE
    SubElement(ide, "procEmi").text = "1"
    SubElement(ide, "verProc").text = "1.0"

    ide_emp = SubElement(evt, "ideEmpregador")
    SubElement(ide_emp, "tpInsc").text = "1"
    SubElement(ide_emp, "nrInsc").text = _cpf_limpo(empregador_cnpj)[:14]

    ide_vinculo = SubElement(evt, "ideVinculo")
    SubElement(ide_vinculo, "cpfTrab").text  = _cpf_trab(cat.get("cpf", ""))
    SubElement(ide_vinculo, "matricula").text = cat.get("matricula", "")

    cat_xml = SubElement(evt, "cat")
    SubElement(cat_xml, "dtAcid").text    = _data_iso(cat.get("data_acidente", ""))
    SubElement(cat_xml, "tpAcid").text    = cat.get("tipo_cod", "1")
    SubElement(cat_xml, "hrAcid").text    = (cat.get("hora_acidente", "") or "").replace(":", "")[:4] or "0000"
    SubElement(cat_xml, "hrsTrabAntesAcid").text = "0800"
    SubElement(cat_xml, "tpCat").text     = "1"   # 1=inicial
    SubElement(cat_xml, "indCatObito").text = "S" if cat.get("obito") else "N"
    SubElement(cat_xml, "dscLesao").text  = (cat.get("descricao", "") or "")[:200]
    SubElement(cat_xml, "dscCompLesao").text = ""
    SubElement(cat_xml, "diagProvavel").text = cat.get("cid", "") or ""
    SubElement(cat_xml, "codParteAtingBody").text = "799"   # outros/NI
    SubElement(cat_xml, "codAgntCaus").text = "09999"

    if cat.get("houve_afastamento"):
        ult_dia = SubElement(cat_xml, "ultDiaTrab")
        ult_dia.text = _data_iso(cat.get("data_acidente", ""))

    atend = SubElement(cat_xml, "atendimento")
    SubElement(atend, "dtAtendimento").text = _data_iso(cat.get("data_acidente", ""))
    SubElement(atend, "hrAtendimento").text = "0000"
    SubElement(atend, "indInternacao").text = "N"
    SubElement(atend, "duracaoTrat").text   = str(cat.get("dias_afastamento", 0) or 0)
    SubElement(atend, "indAfast").text      = "S" if cat.get("houve_afastamento") else "N"
    SubElement(atend, "dscLesao").text      = cat.get("diagnostico", "") or ""
    SubElement(atend, "diagProvavel").text  = cat.get("cid", "") or ""
    SubElement(atend, "codCID").text        = cat.get("cid", "") or ""
    SubElement(atend, "nmMed").text         = cat.get("medico_nome", "") or ""
    SubElement(atend, "nrOcMed").text       = cat.get("crm_medico", "") or ""
    SubElement(atend, "ufMed").text         = "SP"

    return _pretty(raiz)


# ─────────────────────────────────────────────────────────────────────────────
# S-2230 — Afastamento Temporário
# ─────────────────────────────────────────────────────────────────────────────

# Códigos de motivo de afastamento (e-Social tabela 18)
_COD_AFASTAMENTO = {
    "Auxílio-Doença (B31)":                               "01",
    "Auxílio-Doença por Acidente de Trabalho (B91)":      "03",
    "Aposentadoria por Invalidez (B32)":                  "04",
    "Licença Maternidade (B71)":                          "17",
    "Licença Paternidade":                                "18",
    "Licença Adoção":                                     "17",
    "Acidente de Trabalho sem afastamento":               "03",
}


def gerar_s2230(afastamento: dict, empregador_cnpj: str) -> str:
    """Gera XML S-2230 — Afastamento Temporário."""
    raiz = Element("eSocial", xmlns="http://www.esocial.gov.br/schema/evt/evtAfastTemp/v01_01_00")
    evt = SubElement(raiz, "evtAfastTemp",
                     Id=f"ID1{_cpf_limpo(empregador_cnpj)}{date.today().strftime('%Y%m%d%H%M%S')}00001")
    ide = SubElement(evt, "ideEvento")
    SubElement(ide, "indRetif").text = "1"
    SubElement(ide, "tpAmb").text   = _AMBIENTE
    SubElement(ide, "procEmi").text = "1"
    SubElement(ide, "verProc").text = "1.0"

    ide_emp = SubElement(evt, "ideEmpregador")
    SubElement(ide_emp, "tpInsc").text = "1"
    SubElement(ide_emp, "nrInsc").text = _cpf_limpo(empregador_cnpj)[:14]

    ide_vinculo = SubElement(evt, "ideVinculo")
    SubElement(ide_vinculo, "cpfTrab").text  = _cpf_trab(afastamento.get("cpf", ""))
    SubElement(ide_vinculo, "matricula").text = afastamento.get("matricula", "")

    info_afas = SubElement(evt, "infoAfastamento")
    ini = SubElement(info_afas, "iniAfastamento")
    cod = _COD_AFASTAMENTO.get(afastamento.get("tipo", ""), "01")
    SubElement(ini, "dtIniAfast").text    = _data_iso(afastamento.get("data_inicio", ""))
    SubElement(ini, "codMotAfast").text   = cod
    SubElement(ini, "tpAfast").text       = "1"  # 1=mesmo empregador
    if afastamento.get("cid"):
        SubElement(ini, "codCID").text = afastamento["cid"]
    if afastamento.get("protocolo_inss"):
        SubElement(ini, "nrCertObito").text = ""

    if afastamento.get("data_fim"):
        fim = SubElement(info_afas, "termAfastamento")
        SubElement(fim, "dtTermAfast").text = _data_iso(afastamento["data_fim"])

    return _pretty(raiz)


# ─────────────────────────────────────────────────────────────────────────────
# S-2220 — Monitoramento da Saúde do Trabalhador (ASO)
# ─────────────────────────────────────────────────────────────────────────────

# agenda_exames.tipo_exame → tpExameOcup (0 admissional, 1 periódico, 2 retorno,
# 3 mudança de função, 9 demissional)
_TP_EXAME_OCUP = {"admissional": "0", "periodico": "1", "retorno": "2", "mudanca": "3", "demissional": "9"}
_PROC_AVALIACAO_CLINICA = "0295"  # Tabela 27 do e-Social — avaliação clínica


def gerar_s2220(exame: dict, empregador_cnpj: str, medico: dict, responsavel: dict) -> str:
    """Gera XML S-2220 — ASO (exame realizado na Agenda de Exames).
    medico/responsavel: {"nome", "crm", "uf"} — quem assinou o ASO e o coordenador do PCMSO."""
    raiz = Element("eSocial", xmlns="http://www.esocial.gov.br/schema/evt/evtMonit/v_S_01_03_00")
    evt = SubElement(raiz, "evtMonit",
                     Id=f"ID1{_cpf_limpo(empregador_cnpj)}{date.today().strftime('%Y%m%d%H%M%S')}00001")
    ide = SubElement(evt, "ideEvento")
    SubElement(ide, "indRetif").text = "1"
    SubElement(ide, "tpAmb").text   = _AMBIENTE
    SubElement(ide, "procEmi").text = "1"
    SubElement(ide, "verProc").text = "1.0"

    ide_emp = SubElement(evt, "ideEmpregador")
    SubElement(ide_emp, "tpInsc").text = "1"
    SubElement(ide_emp, "nrInsc").text = _cpf_limpo(empregador_cnpj)[:8]

    ide_vinculo = SubElement(evt, "ideVinculo")
    SubElement(ide_vinculo, "cpfTrab").text  = _cpf_trab(exame.get("cpf", ""))
    SubElement(ide_vinculo, "matricula").text = exame.get("matricula", "") or ""

    ex = SubElement(evt, "exMedOcup")
    SubElement(ex, "tpExameOcup").text = _TP_EXAME_OCUP.get(exame.get("tipo_exame", ""), "1")
    aso = SubElement(ex, "aso")
    dt = _data_iso(exame.get("data_realizado", ""))
    SubElement(aso, "dtAso").text = dt
    SubElement(aso, "resAso").text = "2" if "inapto" in str(exame.get("resultado", "")).lower() else "1"
    exm = SubElement(aso, "exame")
    SubElement(exm, "dtExm").text = dt
    SubElement(exm, "procRealizado").text = _PROC_AVALIACAO_CLINICA
    med = SubElement(aso, "medico")
    SubElement(med, "nmMed").text = medico.get("nome", "")
    SubElement(med, "nrCRM").text = re.sub(r"\D", "", medico.get("crm", ""))
    SubElement(med, "ufCRM").text = medico.get("uf", "").upper()

    resp = SubElement(ex, "respMonit")
    SubElement(resp, "nmResp").text = responsavel.get("nome", "")
    SubElement(resp, "nrCRM").text = re.sub(r"\D", "", responsavel.get("crm", ""))
    SubElement(resp, "ufCRM").text = responsavel.get("uf", "").upper()
    return _pretty(raiz)


# ─────────────────────────────────────────────────────────────────────────────
# S-2240 — Condições Ambientais do Trabalho
# ─────────────────────────────────────────────────────────────────────────────

def gerar_s2240(funcionario: dict, empregador_cnpj: str, condicoes: dict) -> str:
    """Gera XML S-2240 — Condições Ambientais do Trabalho."""
    raiz = Element("eSocial", xmlns="http://www.esocial.gov.br/schema/evt/evtCAT/v01_00_00")
    evt = SubElement(raiz, "evtCondicoes",
                     Id=f"ID1{_cpf_limpo(empregador_cnpj)}{date.today().strftime('%Y%m%d%H%M%S')}00001")
    ide = SubElement(evt, "ideEvento")
    SubElement(ide, "indRetif").text = "1"
    SubElement(ide, "tpAmb").text   = _AMBIENTE
    SubElement(ide, "procEmi").text = "1"
    SubElement(ide, "verProc").text = "1.0"

    ide_emp = SubElement(evt, "ideEmpregador")
    SubElement(ide_emp, "tpInsc").text = "1"
    SubElement(ide_emp, "nrInsc").text = _cpf_limpo(empregador_cnpj)[:14]

    ide_vinculo = SubElement(evt, "ideVinculo")
    SubElement(ide_vinculo, "cpfTrab").text  = _cpf_trab(funcionario.get("cpf", ""))
    SubElement(ide_vinculo, "matricula").text = funcionario.get("matricula", "")

    info_amb = SubElement(evt, "infoAmb")
    SubElement(info_amb, "dscSetor").text     = funcionario.get("setor", "") or funcionario.get("equipe", "")
    SubElement(info_amb, "dscAtivDes").text   = funcionario.get("cargo", "")
    SubElement(info_amb, "dtIniCondicao").text = _data_iso(funcionario.get("data_admissao", ""))

    agentes = condicoes.get("agentes_nocivos", [])
    for agente in agentes[:5]:  # máximo 5 no XML
        ag = SubElement(info_amb, "agNoc")
        SubElement(ag, "codAgNoc").text  = agente.get("codigo", "09.01.001")
        SubElement(ag, "dscAgNoc").text  = agente.get("descricao", "Ruído")
        SubElement(ag, "tpAval").text    = agente.get("tipo_aval", "Q")  # Q=qualitativo
        SubElement(ag, "intConc").text   = agente.get("intensidade", "")
        epc = SubElement(ag, "epcEfic")
        SubElement(epc, "utilizEPC").text = "1"
        SubElement(epc, "eficEPC").text   = "S"
        epi = SubElement(ag, "epiEfic")
        SubElement(epi, "utilizEPI").text = "1"
        SubElement(epi, "eficEPI").text   = "S"

    if not agentes:
        ag = SubElement(info_amb, "agNoc")
        SubElement(ag, "codAgNoc").text  = "09.01.001"
        SubElement(ag, "dscAgNoc").text  = condicoes.get("agente_descricao", "Ruído")
        SubElement(ag, "tpAval").text    = "Q"
        SubElement(ag, "intConc").text   = ""

    return _pretty(raiz)


# ─────────────────────────────────────────────────────────────────────────────
# S-1200 — Remuneração Mensal
# ─────────────────────────────────────────────────────────────────────────────

def gerar_s1200(
    funcionario: dict,
    empregador_cnpj: str,
    competencia: str,  # "YYYY-MM"
    salario_bruto: float,
    inss: float = 0.0,
    irrf: float = 0.0,
    fgts: float = 0.0,
) -> str:
    """Gera XML S-1200 — Remuneração do Trabalhador vinculado ao Empregador."""
    cnpj_limpo = _cpf_limpo(empregador_cnpj)[:14]
    ts = date.today().strftime("%Y%m%d%H%M%S")
    raiz = Element("eSocial", xmlns="http://www.esocial.gov.br/schema/evt/evtRemun/v01_01_00")
    evt = SubElement(raiz, "evtRemun", Id=f"ID1{cnpj_limpo}{ts}00001")

    ide = SubElement(evt, "ideEvento")
    SubElement(ide, "indRetif").text = "1"
    SubElement(ide, "nrRec").text   = ""
    SubElement(ide, "tpAmb").text   = _AMBIENTE
    SubElement(ide, "procEmi").text = "1"
    SubElement(ide, "verProc").text = "1.0"

    ide_emp = SubElement(evt, "ideEmpregador")
    SubElement(ide_emp, "tpInsc").text = "1"
    SubElement(ide_emp, "nrInsc").text = cnpj_limpo

    ide_per = SubElement(evt, "idePeriodo")
    SubElement(ide_per, "iniValid").text = competencia
    SubElement(ide_per, "fimValid").text = competencia

    ide_estab = SubElement(evt, "ideEstab")
    SubElement(ide_estab, "tpInsc").text = "1"
    SubElement(ide_estab, "nrInsc").text = cnpj_limpo

    ide_vinc = SubElement(ide_estab, "ideVinculo")
    SubElement(ide_vinc, "cpfTrab").text  = _cpf_trab(funcionario.get("cpf", ""))
    SubElement(ide_vinc, "matricula").text = funcionario.get("matricula", "001")

    dm = SubElement(ide_vinc, "dmDev")
    SubElement(dm, "ideDmDev").text  = "1"
    SubElement(dm, "codCateg").text  = "101"  # empregado geral

    per_apur = SubElement(dm, "infoPerApur")
    estab_lot = SubElement(per_apur, "ideEstabLot")
    SubElement(estab_lot, "tpInsc").text    = "1"
    SubElement(estab_lot, "nrInsc").text    = cnpj_limpo
    SubElement(estab_lot, "codLotacao").text = "S01"

    # Rubrica 0001 — salário mensal
    verb = SubElement(estab_lot, "detVerbas")
    SubElement(verb, "codRubr").text    = "0001"
    SubElement(verb, "ideTabRubr").text = "S"
    SubElement(verb, "vrRubr").text     = f"{salario_bruto:.2f}"
    SubElement(verb, "indApurIR").text  = "0"

    if inss > 0:
        verb_inss = SubElement(estab_lot, "detVerbas")
        SubElement(verb_inss, "codRubr").text    = "9001"
        SubElement(verb_inss, "ideTabRubr").text = "S"
        SubElement(verb_inss, "vrRubr").text     = f"{inss:.2f}"
        SubElement(verb_inss, "indApurIR").text  = "9"

    dep = SubElement(dm, "infoComplDep")
    SubElement(dep, "qtdDepIRRF").text = "0"
    SubElement(dep, "qtdDepSF").text   = "0"

    irrf_info = SubElement(dm, "infoIRRF")
    import calendar
    _, last = calendar.monthrange(int(competencia[:4]), int(competencia[5:7]))
    SubElement(irrf_info, "dtFimTPAnterior").text = f"{competencia}-{last:02d}"

    ag_noc = SubElement(dm, "infoAgNocivo")
    SubElement(ag_noc, "grauExp").text = "0"

    return _pretty(raiz)


def aba_esocial() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "e-Social — Exportação XML",
        subtitulo="Gera eventos S-1200, S-2200, S-2210, S-2220, S-2230, S-2240 e S-2299 no formato XML do e-Social S-1.3.",
        icone="🏛️",
    )

    st.info("ℹ️ Os XMLs gerados são para homologação/testes (ambiente=2). "
            "Para produção, configure o ambiente nas opções abaixo.")

    c_emp1, c_emp2 = st.columns(2)
    with c_emp1:
        cnpj_emp = st.text_input("CNPJ do empregador", value=_dados_empresa()["cnpj"], placeholder="00.000.000/0001-00",
                                  key="es_cnpj")
    with c_emp2:
        razao   = st.text_input("Razão social", value=_dados_empresa()["nome"], key="es_razao")
    amb     = st.radio("Ambiente", ["2 — Testes/Homologação", "1 — Produção"],
                       index=0, key="es_amb", horizontal=True)

    global _AMBIENTE
    _AMBIENTE = amb[0]

    st.divider()

    tab_rem, tab_adm, tab_desl, tab_cat, tab_aso, tab_afas, tab_cond = st.tabs([
        "💰 S-1200 Remuneração",
        "📥 S-2200 Admissão",
        "📤 S-2299 Desligamento",
        "🚨 S-2210 CAT",
        "🩺 S-2220 ASO",
        "🏥 S-2230 Afastamento",
        "🌡️ S-2240 Condições Ambientais",
    ])

    try:
        from utils.download_utils import download_button as _dl
    except ImportError:
        from download_utils import download_button as _dl

    with tab_rem:
        st.caption("Gera XML S-1200 para remuneração mensal de um trabalhador (obrigação mensal).")
        try:
            with get_connection() as conn:
                rows_rem = conn.execute(
                    "SELECT nome, cpf, COALESCE(salario_base,0), matricula "
                    "FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                ).fetchall()
            func_rem = {r[0]: r for r in rows_rem}
        except Exception:
            func_rem = {}

        nome_rem = st.selectbox("Funcionário", list(func_rem.keys()), key="es_rem_nome")
        c_comp1, c_comp2 = st.columns(2)
        import datetime as _dt
        _hoje = _dt.date.today()
        competencia_ano  = c_comp1.number_input("Ano", value=_hoje.year, min_value=2020, max_value=2099,
                                                 step=1, key="es_rem_ano")
        competencia_mes  = c_comp2.number_input("Mês", value=_hoje.month, min_value=1, max_value=12,
                                                 step=1, key="es_rem_mes")
        competencia_str  = f"{int(competencia_ano):04d}-{int(competencia_mes):02d}"

        r_rem = func_rem.get(nome_rem)
        salario_default  = float(r_rem[2]) if r_rem else 0.0
        salario_bruto    = st.number_input("Salário bruto (R$)", value=salario_default,
                                            min_value=0.0, step=100.0, key="es_rem_sal")
        c_i1, c_i2, c_i3 = st.columns(3)
        _inss_sug = round(calcular_inss(salario_bruto), 2)
        _irrf_res = calcular_irrf(salario_bruto, deducao_inss=_inss_sug)
        _irrf_sug = round(_irrf_res["irrf"] if isinstance(_irrf_res, dict) else _irrf_res, 2)
        inss_val = c_i1.number_input("INSS (R$)",  value=_inss_sug,
                                      min_value=0.0, step=10.0, key="es_rem_inss")
        irrf_val = c_i2.number_input("IRRF (R$)",  value=_irrf_sug,
                                      min_value=0.0, step=10.0, key="es_rem_irrf")
        fgts_val = c_i3.number_input("FGTS (R$)", value=round(salario_bruto * FGTS_ALIQUOTA, 2),
                                      min_value=0.0, step=10.0, key="es_rem_fgts")

        if st.button("⚙️ Gerar S-1200", key="es_gerar_rem"):
            if not cnpj_emp:
                st.error("Informe o CNPJ do empregador.")
            elif not nome_rem:
                st.error("Selecione o funcionário.")
            else:
                func_dict = {
                    "cpf": r_rem[1] if r_rem else "",
                    "matricula": r_rem[3] if r_rem else "001",
                }
                xml = gerar_s1200(func_dict, cnpj_emp, competencia_str,
                                   salario_bruto, inss_val, irrf_val, fgts_val)
                st.code(xml, language="xml")
                nome_f = nome_rem.replace(" ", "_")
                _dl("⬇️ Baixar S-1200.xml", data=xml.encode("utf-8"),
                    file_name=f"S1200_{nome_f}_{competencia_str}.xml",
                    mime="application/xml", key="es_dl_rem")

    with tab_adm:
        try:
            with get_connection() as conn:
                rows = conn.execute(
                    "SELECT nome, cpf, cargo, COALESCE(salario_base,0), data_admissao "
                    "FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                ).fetchall()
            func_adm = {r[0]: r for r in rows}
        except Exception:
            func_adm = {}

        nome_adm = st.selectbox("Funcionário (admissão)", list(func_adm.keys()), key="es_adm_nome")
        if st.button("⚙️ Gerar S-2200", key="es_gerar_adm"):
            if not cnpj_emp:
                st.error("Informe o CNPJ do empregador.")
            else:
                dados = func_adm.get(nome_adm, ("", "", "", 0, ""))
                func_dict = {
                    "nome": dados[0], "cpf": dados[1] or "",
                    "cargo": dados[2] or "", "salario_base": dados[3],
                    "data_admissao": dados[4] or "",
                }
                xml = gerar_s2200(func_dict, cnpj_emp, razao)
                st.code(xml, language="xml")
                _dl("⬇️ Baixar S-2200.xml", data=xml.encode("utf-8"),
                    file_name=f"S2200_{nome_adm.replace(' ','_')}.xml",
                    mime="application/xml", key="es_dl_adm")

    with tab_desl:
        try:
            with get_connection() as conn:
                rows = conn.execute(
                    "SELECT nome, cpf, data_demissao FROM funcionarios "
                    "WHERE status='Demitido' ORDER BY nome"
                ).fetchall()
            func_dem = {r[0]: r for r in rows}
        except Exception:
            func_dem = {}

        if not func_dem:
            st.info("Nenhum funcionário com status Demitido.")
        else:
            nome_dem = st.selectbox("Funcionário (desligamento)", list(func_dem.keys()), key="es_dem_nome")
            motivo = st.selectbox("Motivo do desligamento", list(_MOTIVOS_DESLIG.keys()),
                                  format_func=lambda k: _MOTIVOS_DESLIG[k], key="es_motivo")
            if st.button("⚙️ Gerar S-2299", key="es_gerar_dem"):
                if not cnpj_emp:
                    st.error("Informe o CNPJ do empregador.")
                else:
                    dados = func_dem.get(nome_dem, ("", "", ""))
                    func_dict = {"nome": dados[0], "cpf": dados[1] or "",
                                 "data_demissao": dados[2] or ""}
                    xml = gerar_s2299(func_dict, cnpj_emp, motivo)
                    st.code(xml, language="xml")
                    _dl("⬇️ Baixar S-2299.xml", data=xml.encode("utf-8"),
                        file_name=f"S2299_{nome_dem.replace(' ','_')}.xml",
                        mime="application/xml", key="es_dl_dem")

    with tab_cat:
        st.caption("Gera XML S-2210 para CATs já registradas no módulo CAT do sistema.")
        try:
            with get_connection() as conn:
                rows_cat = conn.execute(
                    "SELECT c.id, c.funcionario, c.data_acidente, c.tipo_acidente, "
                    "c.descricao, c.parte_corpo, c.agente_causador, c.houve_afastamento, "
                    "c.dias_afastamento, c.obito, c.cid, c.diagnostico, c.medico_nome, "
                    "c.crm_medico, c.hora_acidente, f.cpf, f.matricula "
                    "FROM cat_registros c LEFT JOIN funcionarios f ON f.nome=c.funcionario "
                    "ORDER BY c.data_acidente DESC"
                ).fetchall()
            cats = {f"{r[0]} — {r[1]} ({r[2]})": r for r in rows_cat}
        except Exception:
            cats = {}

        if not cats:
            st.info("Nenhuma CAT registrada. Use o módulo CAT para registrar acidentes.")
        else:
            sel_cat = st.selectbox("Selecionar CAT", list(cats.keys()), key="es_cat_sel")
            tipo_cod = st.selectbox("Tipo de acidente (e-Social)",
                                    list(_MOTIVOS_CAT.keys()),
                                    format_func=lambda k: _MOTIVOS_CAT[k],
                                    key="es_cat_tipo_cod")
            if st.button("⚙️ Gerar S-2210", key="es_gerar_cat"):
                if not cnpj_emp:
                    st.error("Informe o CNPJ do empregador.")
                else:
                    r = cats[sel_cat]
                    cat_dict = {
                        "cpf": r[15] or "", "matricula": r[16] or "",
                        "data_acidente": r[2], "tipo_cod": tipo_cod,
                        "hora_acidente": r[14] or "",
                        "descricao": r[4] or "", "cid": r[10] or "",
                        "houve_afastamento": r[7], "dias_afastamento": r[8],
                        "obito": r[9], "diagnostico": r[11] or "",
                        "medico_nome": r[12] or "", "crm_medico": r[13] or "",
                    }
                    xml = gerar_s2210(cat_dict, cnpj_emp)
                    st.code(xml, language="xml")
                    nome_f = r[1].replace(" ", "_")
                    _dl("⬇️ Baixar S-2210.xml", data=xml.encode("utf-8"),
                        file_name=f"S2210_{nome_f}_{r[2]}.xml",
                        mime="application/xml", key="es_dl_cat")

    with tab_aso:
        st.caption("Gera XML S-2220 para exames já marcados como realizados na Agenda de Exames.")
        try:
            with get_connection() as conn:
                rows_ex = conn.execute(
                    "SELECT a.id, a.funcionario, a.tipo_exame, a.data_realizado, a.resultado, "
                    "COALESCE(a.medico, ''), f.cpf, f.matricula "
                    "FROM agenda_exames a LEFT JOIN funcionarios f ON f.nome = a.funcionario "
                    "WHERE a.status = 'realizado' ORDER BY a.data_realizado DESC"
                ).fetchall()
            exames = {f"{r[0]} — {r[1]} ({r[2]}) {r[3] or ''}": r for r in rows_ex}
        except Exception:
            exames = {}

        if not exames:
            st.info("Nenhum exame realizado na Agenda de Exames.")
        else:
            sel_ex = st.selectbox("Selecionar exame", list(exames.keys()), key="es_aso_sel")
            r_ex = exames[sel_ex]
            st.markdown("**Médico que assinou o ASO**")
            m1, m2, m3 = st.columns([3, 2, 1])
            med_nome = m1.text_input("Nome", value=r_ex[5], key="es_aso_med_nome")
            med_crm = m2.text_input("CRM", key="es_aso_med_crm")
            med_uf = m3.text_input("UF", max_chars=2, key="es_aso_med_uf")
            st.markdown("**Médico responsável pelo PCMSO**")
            p1, p2, p3 = st.columns([3, 2, 1])
            resp_nome = p1.text_input("Nome", key="es_aso_resp_nome")
            resp_crm = p2.text_input("CRM", key="es_aso_resp_crm")
            resp_uf = p3.text_input("UF", max_chars=2, key="es_aso_resp_uf")
            if st.button("⚙️ Gerar S-2220", key="es_gerar_aso"):
                if not cnpj_emp:
                    st.error("Informe o CNPJ do empregador.")
                elif not (med_nome and med_crm and med_uf and resp_nome and resp_crm and resp_uf):
                    st.error("Preencha nome, CRM e UF dos dois médicos.")
                else:
                    xml = gerar_s2220(
                        {"cpf": r_ex[6] or "", "matricula": r_ex[7] or "", "tipo_exame": r_ex[2],
                         "data_realizado": r_ex[3] or "", "resultado": r_ex[4] or ""},
                        cnpj_emp,
                        {"nome": med_nome, "crm": med_crm, "uf": med_uf},
                        {"nome": resp_nome, "crm": resp_crm, "uf": resp_uf},
                    )
                    st.code(xml, language="xml")
                    _dl("⬇️ Baixar S-2220.xml", data=xml.encode("utf-8"),
                        file_name=f"S2220_{r_ex[1].replace(' ', '_')}_{r_ex[3]}.xml",
                        mime="application/xml", key="es_dl_aso")

    with tab_afas:
        st.caption("Gera XML S-2230 para afastamentos já registrados no módulo Afastamentos.")
        try:
            with get_connection() as conn:
                rows_af = conn.execute(
                    "SELECT a.id, a.funcionario, a.tipo, a.cid, a.data_inicio, a.data_fim, "
                    "a.protocolo_inss, f.cpf, f.matricula "
                    "FROM afastamentos_inss a LEFT JOIN funcionarios f ON f.nome=a.funcionario "
                    "ORDER BY a.data_inicio DESC"
                ).fetchall()
            afasts = {f"{r[0]} — {r[1]} ({r[2][:20]}) {r[4]}": r for r in rows_af}
        except Exception:
            afasts = {}

        if not afasts:
            st.info("Nenhum afastamento registrado.")
        else:
            sel_af = st.selectbox("Selecionar afastamento", list(afasts.keys()), key="es_af_sel")
            if st.button("⚙️ Gerar S-2230", key="es_gerar_af"):
                if not cnpj_emp:
                    st.error("Informe o CNPJ do empregador.")
                else:
                    r = afasts[sel_af]
                    af_dict = {
                        "cpf": r[7] or "", "matricula": r[8] or "",
                        "tipo": r[2], "cid": r[3] or "",
                        "data_inicio": r[4], "data_fim": r[5] or "",
                        "protocolo_inss": r[6] or "",
                    }
                    xml = gerar_s2230(af_dict, cnpj_emp)
                    st.code(xml, language="xml")
                    nome_f = r[1].replace(" ", "_")
                    _dl("⬇️ Baixar S-2230.xml", data=xml.encode("utf-8"),
                        file_name=f"S2230_{nome_f}_{r[4]}.xml",
                        mime="application/xml", key="es_dl_af")

    with tab_cond:
        st.caption("Gera XML S-2240 — Condições Ambientais do Trabalho para um funcionário.")
        try:
            with get_connection() as conn:
                rows_f = conn.execute(
                    "SELECT nome, cpf, cargo, equipe, data_admissao, matricula "
                    "FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                ).fetchall()
            func_amb = {r[0]: r for r in rows_f}
        except Exception:
            func_amb = {}

        nome_cond = st.selectbox("Funcionário", list(func_amb.keys()), key="es_cond_func")
        st.markdown("**Agente nocivo principal**")
        c1, c2 = st.columns(2)
        agente_cod = c1.text_input("Código e-Social do agente nocivo",
                                    value="05.01.001", placeholder="05.01.001 = Ruído",
                                    key="es_cond_agcod")
        agente_desc = c2.text_input("Descrição do agente", value="Ruído", key="es_cond_agdesc")
        tipo_aval = st.radio("Tipo de avaliação",
                             ["Q — Qualitativa", "L — Laudo quantitativo"],
                             index=0, key="es_cond_aval", horizontal=True)

        if st.button("⚙️ Gerar S-2240", key="es_gerar_cond"):
            if not cnpj_emp:
                st.error("Informe o CNPJ do empregador.")
            else:
                r = func_amb.get(nome_cond, ("", "", "", "", "", ""))
                func_dict = {
                    "cpf": r[1] or "", "matricula": r[5] or "",
                    "cargo": r[2] or "", "equipe": r[3] or "",
                    "data_admissao": r[4] or "",
                }
                condicoes = {
                    "agente_descricao": agente_desc,
                    "agentes_nocivos": [{"codigo": agente_cod, "descricao": agente_desc,
                                         "tipo_aval": tipo_aval[0]}],
                }
                xml = gerar_s2240(func_dict, cnpj_emp, condicoes)
                st.code(xml, language="xml")
                nome_f = nome_cond.replace(" ", "_")
                _dl("⬇️ Baixar S-2240.xml", data=xml.encode("utf-8"),
                    file_name=f"S2240_{nome_f}.xml",
                    mime="application/xml", key="es_dl_cond")
