# -*- coding: utf-8 -*-
"""
utils/trct.py
=============
Termo de Rescisão do Contrato de Trabalho (TRCT) em PDF, para o empregador e o
trabalhador assinarem, a partir do resultado de calcular_rescisao().

As verbas, os descontos e o líquido são os da calculadora (abas/rescisao.py); FGTS do mês
e multa rescisória vão para a conta vinculada e aparecem só como informação.
"""
from __future__ import annotations

from datetime import date

try:
    from utils.documentos_rh import (KitagawaPDF, _brl, _cpf, _dados_empresa, _dados_funcionario,
                                     _data_br, _local_data)
    from utils.calculos_trabalhistas import _TIPOS_DEMISSAO, descricao_aviso
except ImportError:
    from documentos_rh import (KitagawaPDF, _brl, _cpf, _dados_empresa, _dados_funcionario,
                               _data_br, _local_data)
    from calculos_trabalhistas import _TIPOS_DEMISSAO, descricao_aviso

# Verbas de calcular_rescisao() que não são pagas ao trabalhador no TRCT
_VERBAS_FGTS = ("FGTS do mês", "Multa")


def _eh_fgts(verba: str) -> bool:
    return verba.startswith(_VERBAS_FGTS)


def gerar_trct(nome: str, resultado: dict, hoje: date | None = None) -> bytes:
    """PDF do TRCT. `resultado` é o dict de calcular_rescisao(); `nome` busca CPF, função etc.
    no cadastro (se não achar, sai só o nome)."""
    hoje = hoje or date.today()
    f = _dados_funcionario(nome) or {"nome": nome}
    empresa = _dados_empresa()
    r = resultado

    pdf = KitagawaPDF(titulo="TERMO DE RESCISÃO DO CONTRATO DE TRABALHO", subtitulo=empresa["nome"])
    pdf.alias_nb_pages()
    pdf.add_page()

    pdf.cabecalho_secao("Empregador")
    _campos(pdf, [("Razão social / Nome", empresa["nome"] or "-"),
                  ("CNPJ / CPF / CAEPF", empresa["cnpj"]),
                  ("Endereço", empresa["endereco"])])

    pdf.cabecalho_secao("Trabalhador")
    funcao = f.get("funcao") or f.get("cargo")
    ctps = str(f.get("ctps") or "") + (f" série {f['ctps_serie']}" if f.get("ctps") and f.get("ctps_serie") else "")
    _campos(pdf, [("Nome", f.get("nome", nome)),
                  ("CPF", _cpf(f.get("cpf"))),
                  ("PIS/PASEP", str(f.get("pis") or "")),
                  ("CTPS", ctps),
                  ("Nascimento", _data_br(f.get("data_nascimento"))),
                  ("Função", funcao or ""),
                  ("Matrícula", str(f.get("matricula") or ""))])

    pdf.cabecalho_secao("Contrato")
    projecao = r.get("data_projetada")
    fim_contrato = r.get("data_fim_contrato")
    _campos(pdf, [("Causa do afastamento", _TIPOS_DEMISSAO.get(r["tipo_demissao"], r["tipo_demissao"])),
                  ("Admissão", f"{r['admissao']:%d/%m/%Y}"),
                  ("Data do afastamento", f"{r['demissao']:%d/%m/%Y}"),
                  ("Aviso prévio", descricao_aviso(r)),
                  ("Término previsto", f"{fim_contrato:%d/%m/%Y}" if fim_contrato else ""),
                  ("Projeção do aviso", f"{projecao:%d/%m/%Y}" if projecao and projecao != r["demissao"] else ""),
                  ("Tempo de casa", r["tempo_casa"]),
                  ("Salário-base", _brl(r["salario_base"]))])

    pdf.cabecalho_secao("Discriminação das verbas rescisórias")
    largura = pdf.w - pdf.l_margin - pdf.r_margin
    pdf.set_font("Helvetica", "", 10)
    proventos = [d for d in r.get("detalhes", []) if not _eh_fgts(d["verba"])]
    for d in proventos:
        pdf.cell(largura - 45, 6, pdf._safe(d["verba"]), border="B")
        pdf.cell(45, 6, pdf._safe(_brl(d["valor"])), border="B", ln=True, align="R")
    total_proventos = round(sum(d["valor"] for d in proventos), 2)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(largura - 45, 7, pdf._safe("Total bruto"))
    pdf.cell(45, 7, pdf._safe(_brl(total_proventos)), ln=True, align="R")

    pdf.ln(2)
    pdf.set_font("Helvetica", "", 10)
    descontos = [("INSS", r.get("inss_rescisao", 0)), ("IRRF", r.get("irrf_rescisao", 0))]
    descontos += [(d["desconto"], d["valor"]) for d in r.get("descontos", [])]
    for rot, val in descontos:
        pdf.cell(largura - 45, 6, pdf._safe(f"(-) {rot}"), border="B")
        pdf.cell(45, 6, pdf._safe(_brl(val)), border="B", ln=True, align="R")
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(largura - 45, 9, pdf._safe("Valor líquido a receber"))
    pdf.cell(45, 9, pdf._safe(_brl(r["total_liquido"])), ln=True, align="R")

    fgts = [d for d in r.get("detalhes", []) if _eh_fgts(d["verba"])]
    if fgts:
        pdf.set_font("Helvetica", "I", 8)
        pdf.multi_cell(0, 5, pdf._safe(
            "Depositado na conta vinculada do FGTS (não incluído no líquido): "
            + "; ".join(f"{d['verba']} {_brl(d['valor'])}" for d in fgts) + "."))

    pdf.ln(3)
    pdf.set_font("Helvetica", "", 9)
    prazo = f", ou seja, até {r['prazo_pagamento']:%d/%m/%Y}" if r.get("prazo_pagamento") else ""
    pdf.multi_cell(0, 5, pdf._safe(
        "O pagamento das verbas rescisórias deve ser feito em até 10 (dez) dias contados do término "
        f"do contrato (CLT art. 477, §6º){prazo}. A assinatura deste termo dá quitação apenas das parcelas e "
        "valores nele discriminados (CLT art. 477, §2º)."), align="J")
    pdf.ln(3)
    _local_data(pdf, empresa, hoje)
    if pdf.get_y() > pdf.h - 50:  # assinaturas não cabem: vão para a próxima página
        pdf.add_page()
    _assinaturas(pdf, empresa, f.get("nome", nome))
    return bytes(pdf.output())


def _campos(pdf, pares: list[tuple[str, str]]) -> None:
    """Rótulo: valor em duas colunas; pula os vazios."""
    pares = [(r, v) for r, v in pares if v]
    meia = (pdf.w - pdf.l_margin - pdf.r_margin) / 2
    for i in range(0, len(pares), 2):
        for j, (rot, val) in enumerate(pares[i:i + 2]):
            pdf.set_x(pdf.l_margin + j * meia)
            pdf.set_font("Helvetica", "B", 8)
            pdf.cell(34, 5.5, pdf._safe(f"{rot}:"))
            pdf.set_font("Helvetica", "", 9)
            pdf.cell(meia - 34, 5.5, pdf._safe(val))
        pdf.ln(5.5)
    pdf.ln(1)


def _assinaturas(pdf, empresa: dict, nome: str) -> None:
    pdf.ln(14)
    y = pdf.get_y()
    for x, titulo, rotulo in ((15, empresa["nome"] or "Empregador", "Empregador"),
                              (pdf.w - 95, nome, "Trabalhador(a)")):
        pdf.line(x, y, x + 80, y)
        pdf.set_xy(x, y + 1)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(80, 5, pdf._safe(titulo), align="C")
        pdf.set_xy(x, y + 6)
        pdf.set_font("Helvetica", "", 8)
        pdf.cell(80, 4, pdf._safe(rotulo), align="C")
