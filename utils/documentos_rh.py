# -*- coding: utf-8 -*-
"""
utils/documentos_rh.py — Documentos pedidos pelo funcionário (aba Aprovações / Portal)
=======================================================================================
Gera em PDF, já preenchidos com os dados do cadastro e da empresa:

  • Declaração de vínculo empregatício
  • Declaração de horário de trabalho
  • Comprovante de rendimentos (informe anual — reaproveita utils/dirf.py)

"Nada consta / Outros" não tem modelo: o gestor anexa o arquivo ao aprovar.
As declarações saem com local, data e linha para assinatura do responsável do RH.
"""
from __future__ import annotations

import logging
from datetime import date, datetime

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.pdf_base import KitagawaPDF
except ImportError:
    from pdf_base import KitagawaPDF

logger = logging.getLogger(__name__)

DOC_VINCULO = "Declaração de vínculo empregatício"
DOC_RENDIMENTOS = "Comprovante de rendimentos"
DOC_HORARIO = "Declaração de horário de trabalho"
DOC_OUTROS = "Nada consta / Outros"

# Ordem exibida no Portal e na aba Aprovações
DOCUMENTOS: list[str] = [DOC_VINCULO, DOC_RENDIMENTOS, DOC_HORARIO, DOC_OUTROS]

# Documentos que o sistema sabe gerar preenchidos (os demais exigem anexo)
GERAVEIS: frozenset[str] = frozenset({DOC_VINCULO, DOC_RENDIMENTOS, DOC_HORARIO})

_MESES = ["", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
          "agosto", "setembro", "outubro", "novembro", "dezembro"]


# ─── Dados ────────────────────────────────────────────────────────────────────

def _dados_funcionario(nome: str) -> dict:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM funcionarios WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?)) LIMIT 1", (nome,)
        )
        row = cur.fetchone()
        cols = [d[0] for d in cur.description] if cur.description else []
    return dict(zip(cols, row)) if row else {}


def _dados_empresa() -> dict:
    try:
        from utils.db_config import get_configuracao
    except ImportError:
        from db_config import get_configuracao
    return {
        "nome": get_configuracao("empresa_nome", "") or "",
        "cnpj": get_configuracao("empresa_cnpj", "") or "",
        "endereco": get_configuracao("empresa_endereco", "") or "",
    }


def _cpf(valor) -> str:
    try:
        from utils.cpf_cripto import decifrar_cpf
        from utils.formatadores import formatar_cpf
    except ImportError:
        from cpf_cripto import decifrar_cpf
        from formatadores import formatar_cpf
    claro = decifrar_cpf(valor) if valor else ""
    return formatar_cpf(claro) if claro else ""


def _data(valor) -> date | None:
    """Aceita AAAA-MM-DD, AAAA/MM/DD e DD/MM/AAAA (todos aparecem no cadastro)."""
    texto = str(valor or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, fmt).date()
        except ValueError:
            continue
    return None


def _data_br(valor) -> str:
    d = _data(valor)
    return d.strftime("%d/%m/%Y") if d else ""


def _por_extenso(d: date) -> str:
    return f"{d.day} de {_MESES[d.month]} de {d.year}"


# ─── PDF das declarações ──────────────────────────────────────────────────────

def _declaracao(titulo: str, paragrafos: list[str], empresa: dict, hoje: date) -> bytes:
    pdf = KitagawaPDF(titulo=titulo.upper(), subtitulo=empresa["nome"])
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.ln(14)
    pdf.set_font("Helvetica", "", 11)
    for p in paragrafos:
        pdf.multi_cell(0, 7, pdf._safe(p), align="J")
        pdf.ln(4)

    local = empresa["endereco"].split(",")[-1].strip() if empresa["endereco"] else ""
    pdf.ln(10)
    pdf.cell(0, 7, pdf._safe(f"{local + ', ' if local else ''}{_por_extenso(hoje)}."), ln=True, align="R")

    pdf.ln(28)
    meio = pdf.w / 2
    pdf.line(meio - 45, pdf.get_y(), meio + 45, pdf.get_y())
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 5, pdf._safe("Responsável pelo RH"), ln=True, align="C")
    pdf.set_font("Helvetica", "", 9)
    if empresa["nome"]:
        pdf.cell(0, 5, pdf._safe(empresa["nome"]), ln=True, align="C")
    if empresa["cnpj"]:
        pdf.cell(0, 5, pdf._safe(f"CNPJ {empresa['cnpj']}"), ln=True, align="C")
    return bytes(pdf.output())


def _identificacao(f: dict, empresa: dict) -> str:
    cpf = _cpf(f.get("cpf"))
    emp = empresa["nome"] or "esta empresa"
    cnpj = f", inscrita no CNPJ sob o nº {empresa['cnpj']}" if empresa["cnpj"] else ""
    doc = f", inscrito(a) no CPF sob o nº {cpf}" if cpf else ""
    return f"{emp}{cnpj}, declara, para os devidos fins, que {f.get('nome', '')}{doc}"


def _desligado(f: dict) -> bool:
    status = str(f.get("status") or "").strip().upper()
    return bool(_data(f.get("data_demissao"))) or status in ("DEMITIDO", "INATIVO", "DESLIGADO")


def declaracao_vinculo(nome: str, hoje: date | None = None) -> bytes:
    hoje = hoje or date.today()
    f = _dados_funcionario(nome) or {"nome": nome}
    empresa = _dados_empresa()
    cargo = f.get("cargo") or f.get("funcao") or ""
    admissao = _data_br(f.get("data_admissao"))
    funcao = f", na função de {cargo}" if cargo else ""
    if _desligado(f):
        saida = _data_br(f.get("data_demissao"))
        periodo = f"no período de {admissao or '___/___/____'} a {saida or '___/___/____'}"
        texto = f"{_identificacao(f, empresa)}, foi empregado(a) desta empresa {periodo}{funcao}."
    else:
        desde = f" desde {admissao}" if admissao else ""
        texto = (f"{_identificacao(f, empresa)}, é empregado(a) desta empresa{desde}{funcao}, "
                 f"com contrato de trabalho regido pela Consolidação das Leis do Trabalho (CLT).")
    paragrafos = [texto]
    if f.get("matricula") or f.get("ctps"):
        extras = []
        if f.get("matricula"):
            extras.append(f"matrícula {f['matricula']}")
        if f.get("ctps"):
            serie = f", série {f['ctps_serie']}" if f.get("ctps_serie") else ""
            extras.append(f"CTPS nº {f['ctps']}{serie}")
        paragrafos.append("Dados do registro: " + "; ".join(extras) + ".")
    paragrafos.append("Por ser expressão da verdade, firmamos a presente declaração.")
    return _declaracao("Declaração de vínculo empregatício", paragrafos, empresa, hoje)


def declaracao_horario(nome: str, hoje: date | None = None) -> bytes:
    hoje = hoje or date.today()
    f = _dados_funcionario(nome) or {"nome": nome}
    empresa = _dados_empresa()
    partes = []
    if f.get("horario_trabalho"):
        partes.append(f"no horário {f['horario_trabalho']}")
    elif f.get("turno"):
        partes.append(f"no turno {f['turno']}")
    escala = f.get("tipo_escala") or f.get("escala")
    if escala:
        partes.append(f"em escala {escala}")
    if f.get("carga_horaria"):
        partes.append(f"com carga horária de {f['carga_horaria']} horas semanais")
    jornada = (", " + ", ".join(partes)) if partes else ""
    paragrafos = [
        f"{_identificacao(f, empresa)}, é empregado(a) desta empresa e cumpre sua jornada de trabalho{jornada}.",
        "Por ser expressão da verdade, firmamos a presente declaração.",
    ]
    return _declaracao("Declaração de horário de trabalho", paragrafos, empresa, hoje)


def comprovante_rendimentos(nome: str, ano: int) -> bytes | None:
    """Informe de rendimentos do ano-calendário (mesmo PDF da aba DIRF). None se não houver dados."""
    try:
        from utils.dirf import coletar_rendimentos_anuais, gerar_pdf_informe
    except ImportError:
        from dirf import coletar_rendimentos_anuais, gerar_pdf_informe
    df = coletar_rendimentos_anuais(int(ano))
    if df is None or df.empty:
        return None
    linhas = df[df["nome"].astype(str).str.strip().str.upper() == nome.strip().upper()]
    if linhas.empty:
        return None
    r = linhas.iloc[0]
    empresa = _dados_empresa()
    return gerar_pdf_informe(
        nome=str(r["nome"]), cpf=_cpf(r.get("cpf")),
        bruto=float(r.get("bruto", 0) or 0), inss=float(r.get("inss", 0) or 0),
        irrf=float(r.get("irrf", 0) or 0), fgts=float(r.get("fgts", 0) or 0),
        ano=int(ano), empresa=empresa["nome"], cnpj_empresa=empresa["cnpj"],
    )


def comprovante_ferias(nome: str, inicio, fim, periodo: int | None = None, hoje: date | None = None) -> bytes:
    """Comprovante das férias de um período (datas e dias), com linha para assinatura do RH."""
    hoje = hoje or date.today()
    f = _dados_funcionario(nome) or {"nome": nome}
    empresa = _dados_empresa()
    d_ini, d_fim = _data(inicio), _data(fim)
    dias = (d_fim - d_ini).days + 1 if d_ini and d_fim else None
    gozou = bool(d_fim and d_fim < hoje)
    periodo_txt = f", referentes ao {periodo}º período aquisitivo" if periodo else ""
    texto = (f"{_identificacao(f, empresa)}, {'gozou' if gozou else 'tem programadas'} férias no período "
             f"de {_data_br(inicio) or '___/___/____'} a {_data_br(fim) or '___/___/____'}"
             f"{f' ({dias} dias)' if dias else ''}{periodo_txt}.")
    paragrafos = [texto, "Por ser expressão da verdade, firmamos o presente comprovante."]
    return _declaracao("Comprovante de férias", paragrafos, empresa, hoje)


def demonstrativo_decimo(nome: str, ano: int) -> bytes | None:
    """Demonstrativo do 13º do ano (mesmo cálculo/PDF da aba 13º Salário). None sem salário/admissão."""
    try:
        from utils.calculos_trabalhistas import calcular_decimo_terceiro
        from utils.decimo_pdf import _gerar_pdf_decimo
    except ImportError:
        from calculos_trabalhistas import calcular_decimo_terceiro
        from decimo_pdf import _gerar_pdf_decimo
    f = _dados_funcionario(nome)
    admissao = _data(f.get("data_admissao")) if f else None
    salario = float((f or {}).get("salario_base") or 0)
    if not admissao or salario <= 0:
        return None
    dec = calcular_decimo_terceiro(salario, admissao, referencia=date(int(ano), 12, 1), ano=int(ano))
    return _gerar_pdf_decimo(f, dec)


def gerar_documento(documento: str, nome: str, ano: int | None = None) -> tuple[bytes, str] | None:
    """Gera o documento pedido. Devolve (bytes do PDF, nome do arquivo) ou None se não tiver modelo/dados."""
    base = "".join(c if c.isalnum() else "_" for c in nome.strip()).strip("_")
    if documento == DOC_VINCULO:
        return declaracao_vinculo(nome), f"declaracao_vinculo_{base}.pdf"
    if documento == DOC_HORARIO:
        return declaracao_horario(nome), f"declaracao_horario_{base}.pdf"
    if documento == DOC_RENDIMENTOS:
        ano = int(ano or date.today().year - 1)
        pdf = comprovante_rendimentos(nome, ano)
        return (pdf, f"comprovante_rendimentos_{ano}_{base}.pdf") if pdf else None
    return None
