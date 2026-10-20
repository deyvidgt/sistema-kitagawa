# -*- coding: utf-8 -*-
"""
utils/documentos_rh.py — Documentos pedidos pelo funcionário (aba Aprovações / Portal)
=======================================================================================
Gera em PDF, já preenchidos com os dados do cadastro e da empresa:

  • Declaração de vínculo empregatício
  • Declaração de horário de trabalho
  • Comprovante de rendimentos (informe anual — reaproveita utils/dirf.py)
  • Aviso de férias (CLT art. 135) e recibo de férias (art. 145) — botões na aba Férias

"Nada consta / Outros" não tem modelo: o gestor anexa o arquivo ao aprovar.
As declarações saem com local, data e linha para assinatura do responsável do RH.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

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


# ─── Aviso e recibo de férias (CLT arts. 135 e 145) ──────────────────────────

def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _somar_anos(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:  # 29/02
        return d.replace(year=d.year + n, day=28)


def periodo_aquisitivo(admissao: date | None, inicio: date, ciclo_inicio=None) -> tuple[date, date] | None:
    """Período aquisitivo das férias: o do registro (ciclo_inicio, nas fracionadas) ou o último
    completo antes do início, contado da admissão. None se não der para saber."""
    ini = _data(ciclo_inicio)
    if not ini and admissao:
        anos = inicio.year - admissao.year - ((inicio.month, inicio.day) < (admissao.month, admissao.day))
        if anos < 1:
            return None
        ini = _somar_anos(admissao, anos - 1)
    if not ini:
        return None
    return ini, _somar_anos(ini, 1) - timedelta(days=1)


def situacao_ferias(admissao: date, registros: list, hoje: date) -> dict:
    """Situação das férias pela CLT: 12 meses de casa dão direito (art. 130), a empresa tem os
    12 meses seguintes para conceder (art. 134) e, passado esse prazo, as férias estão vencidas —
    pagas em dobro (art. 137). registros: [(data_inicio, ciclo_inicio)] das férias lançadas;
    partes fracionadas do mesmo período contam uma vez. Os períodos são quitados do mais antigo
    para o mais novo. Devolve cor, label, pct (barra), nivel (em_dia/a_conceder/conceder/vencidas),
    vencidos (nº de períodos) e prazo (fim do prazo para conceder o período mais antigo, ou None)."""
    gozados = set()
    for inicio, ciclo in registros:
        p = periodo_aquisitivo(admissao, inicio, ciclo)
        if p:
            gozados.add((p[0].year, p[0].month))
    adquiridos = 0
    while _somar_anos(admissao, adquiridos + 1) <= hoje:
        adquiridos += 1
    pendentes = [_somar_anos(admissao, k) for k in range(min(len(gozados), adquiridos), adquiridos)]

    if not pendentes:
        inicio_atual = _somar_anos(admissao, adquiridos)
        pct = (hoje - inicio_atual).days / 365 * 100
        return {"cor": "#2e7d32", "label": "🟢 Em dia", "pct": min(100, pct),
                "nivel": "em_dia", "vencidos": 0, "prazo": None}
    limite = _somar_anos(pendentes[0], 2)
    vencidos = sum(1 for p in pendentes if _somar_anos(p, 2) <= hoje)
    if vencidos:
        return {"cor": "#c62828", "pct": 100, "nivel": "vencidas", "vencidos": vencidos, "prazo": limite,
                "label": f"⛔ VENCIDAS ({vencidos} período{'s' if vencidos > 1 else ''})"}
    dias = (limite - hoje).days
    pct = min(100, (365 - dias) / 365 * 100)
    if dias <= 60:
        return {"cor": "#e65100", "label": f"⚠️ Conceder em {dias}d", "pct": pct,
                "nivel": "conceder", "vencidos": 0, "prazo": limite}
    return {"cor": "#f9a825", "label": f"🟡 A conceder — prazo em {dias}d", "pct": pct,
            "nivel": "a_conceder", "vencidos": 0, "prazo": limite}


def valores_ferias(salario: float, dias: int, dependentes: int = 0, abono_dias: int = 0) -> dict:
    """Férias (salário ÷ 30 × dias) + 1/3 constitucional, com INSS e IRRF sobre elas.
    Dias vendidos (abono pecuniário, CLT art. 143) + 1/3 entram no líquido, isentos de INSS
    (art. 144) e de IRRF. Não inclui médias de horas extras/adicionais — conferir com a folha."""
    try:
        from utils.calculos_trabalhistas import calcular_inss, calcular_irrf
    except ImportError:
        from calculos_trabalhistas import calcular_inss, calcular_irrf
    ferias = round(salario / 30 * dias, 2)
    terco = round(ferias / 3, 2)
    bruto = round(ferias + terco, 2)
    inss = calcular_inss(bruto)
    irrf_r = calcular_irrf(bruto, int(dependentes or 0), deducao_inss=inss)
    irrf = float(irrf_r["irrf"] if isinstance(irrf_r, dict) else irrf_r)
    abono = round(salario / 30 * int(abono_dias or 0), 2)
    terco_abono = round(abono / 3, 2)
    return {"ferias": ferias, "terco": terco, "bruto": bruto, "inss": inss, "irrf": round(irrf, 2),
            "abono": abono, "terco_abono": terco_abono,
            "liquido": round(bruto - inss - irrf + abono + terco_abono, 2)}


def _duas_assinaturas(pdf, empresa: dict, nome: str) -> None:
    pdf.ln(24)
    y = pdf.get_y()
    pdf.line(15, y, 95, y)
    pdf.line(pdf.w - 95, y, pdf.w - 15, y)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_xy(15, y + 1)
    pdf.cell(80, 5, pdf._safe(empresa["nome"] or "Empregador"), align="C")
    pdf.set_xy(pdf.w - 95, y + 1)
    pdf.cell(80, 5, pdf._safe(nome), align="C", ln=True)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_x(15)
    pdf.cell(80, 4, "Empregador", align="C")
    pdf.set_x(pdf.w - 95)
    pdf.cell(80, 4, pdf._safe("Empregado(a)"), align="C", ln=True)


def _local_data(pdf, empresa: dict, hoje: date) -> None:
    local = empresa["endereco"].split(",")[-1].strip() if empresa["endereco"] else ""
    pdf.cell(0, 7, pdf._safe(f"{local + ', ' if local else ''}{_por_extenso(hoje)}."), ln=True, align="R")


TESTEMUNHAS_COLETIVAS = 4


def comunicado_ferias_coletivas(nomes: list[str], inicio, fim, observacao: str = "",
                                hoje: date | None = None) -> bytes:
    """Comunicado de férias coletivas (CLT art. 139): período, lista dos funcionários com a
    ciência de cada um, assinatura do empregador e de 4 testemunhas."""
    hoje = hoje or date.today()
    empresa = _dados_empresa()
    d_ini, d_fim = _data(inicio), _data(fim)
    dias = (d_fim - d_ini).days + 1
    pdf = KitagawaPDF(titulo="COMUNICADO DE FÉRIAS COLETIVAS", subtitulo=empresa["nome"])
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.ln(6)
    pdf.set_font("Helvetica", "", 11)
    paragrafos = [
        f"Comunicamos que, nos termos do art. 139 da Consolidação das Leis do Trabalho, os "
        f"funcionários relacionados abaixo gozarão férias coletivas no período de {d_ini:%d/%m/%Y} a "
        f"{d_fim:%d/%m/%Y} ({dias} dias), devendo retornar ao trabalho em "
        f"{d_fim + timedelta(days=1):%d/%m/%Y}.",
        "A remuneração das férias, acrescida de 1/3, será paga até 2 (dois) dias antes do início do "
        "período (CLT art. 145). Quem tem menos de 12 meses de casa goza férias proporcionais e "
        "inicia novo período aquisitivo (art. 140).",
    ]
    if observacao.strip():
        paragrafos.append(f"Observação: {observacao.strip()}")
    for p in paragrafos:
        pdf.multi_cell(0, 6, pdf._safe(p), align="J")
        pdf.ln(2)

    pdf.ln(2)
    pdf.cabecalho_secao("Ciência dos funcionários")
    largura = pdf.w - pdf.l_margin - pdf.r_margin
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(10, 7, "#", border=1, align="C")
    pdf.cell(largura * 0.5 - 10, 7, "Nome", border=1)
    pdf.cell(largura * 0.5, 7, "Assinatura", border=1, ln=True)
    pdf.set_font("Helvetica", "", 9)
    for i, nome in enumerate(nomes, 1):
        pdf.cell(10, 9, str(i), border=1, align="C")
        pdf.cell(largura * 0.5 - 10, 9, pdf._safe(nome), border=1)
        pdf.cell(largura * 0.5, 9, "", border=1, ln=True)

    pdf.ln(6)
    _local_data(pdf, empresa, hoje)
    if pdf.get_y() > pdf.h - 110:  # empregador + 4 testemunhas não cabem: tudo na próxima página
        pdf.add_page()
    pdf.ln(16)
    y = pdf.get_y()
    pdf.line(pdf.w / 2 - 45, y, pdf.w / 2 + 45, y)
    pdf.set_xy(pdf.w / 2 - 45, y + 1)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(90, 5, pdf._safe(empresa["nome"] or "Empregador"), align="C", ln=True)
    pdf.set_x(pdf.w / 2 - 45)
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(90, 4, "Empregador", align="C", ln=True)

    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 7, "Testemunhas", ln=True)
    for linha in range(TESTEMUNHAS_COLETIVAS // 2):
        pdf.ln(16)
        y = pdf.get_y()
        for coluna, x in enumerate((15, pdf.w - 95)):
            n = linha * 2 + coluna + 1
            pdf.line(x, y, x + 80, y)
            pdf.set_xy(x, y + 1)
            pdf.set_font("Helvetica", "B", 8)
            pdf.cell(80, 4, pdf._safe(f"Testemunha {n}"), align="C")
            pdf.set_xy(x, y + 5)
            pdf.set_font("Helvetica", "", 8)
            pdf.cell(80, 4, pdf._safe("Nome: ______________________________"), align="L")
            pdf.set_xy(x, y + 10)
            pdf.cell(80, 4, pdf._safe("CPF: _______________________________"), align="L")
        pdf.set_y(y + 14)
    return bytes(pdf.output())


def aviso_ferias(nome: str, inicio, fim, ciclo_inicio=None, hoje: date | None = None,
                 abono_dias: int = 0) -> bytes:
    """Aviso de férias: entregue ao funcionário com 30 dias de antecedência (CLT art. 135),
    com a ciência dele assinada."""
    hoje = hoje or date.today()
    f = _dados_funcionario(nome) or {"nome": nome}
    empresa = _dados_empresa()
    d_ini, d_fim = _data(inicio), _data(fim)
    dias = (d_fim - d_ini).days + 1
    aq = periodo_aquisitivo(_data(f.get("data_admissao")), d_ini, ciclo_inicio)
    aq_txt = f", referentes ao período aquisitivo de {aq[0]:%d/%m/%Y} a {aq[1]:%d/%m/%Y}," if aq else ""
    pdf = KitagawaPDF(titulo="AVISO DE FÉRIAS", subtitulo=empresa["nome"])
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.ln(10)
    pdf.set_font("Helvetica", "", 11)
    funcao = f" - {f['funcao']}" if f.get("funcao") else ""
    pdf.multi_cell(0, 7, pdf._safe(f"A(o) Sr(a). {f.get('nome', nome)}{funcao}"), align="L")
    pdf.ln(4)
    paragrafos = [
        f"Nos termos do art. 135 da Consolidação das Leis do Trabalho, comunicamos que suas férias{aq_txt} "
        f"serão concedidas no período de {d_ini:%d/%m/%Y} a {d_fim:%d/%m/%Y} ({dias} dias), devendo "
        f"retornar ao trabalho em {d_fim + timedelta(days=1):%d/%m/%Y}."
        + (f" A seu pedido, {int(abono_dias)} dias foram convertidos em abono pecuniário "
           f"(CLT art. 143)." if abono_dias else ""),
        "A remuneração das férias, acrescida de 1/3, será paga até 2 (dois) dias antes do início "
        "do período (CLT art. 145).",
        "Solicitamos que dê ciência deste aviso assinando abaixo.",
    ]
    for p in paragrafos:
        pdf.multi_cell(0, 7, pdf._safe(p), align="J")
        pdf.ln(3)
    pdf.ln(4)
    _local_data(pdf, empresa, hoje)
    _duas_assinaturas(pdf, empresa, f.get("nome", nome))
    pdf.ln(8)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, pdf._safe("Ciente em ____/____/________"), ln=True, align="R")
    return bytes(pdf.output())


def termo_abono_pecuniario(nome: str, inicio, fim, abono_dias: int, ciclo_inicio=None,
                           hoje: date | None = None) -> bytes:
    """Requerimento de abono pecuniário (venda de até 1/3 das férias, CLT art. 143): o pedido é
    do funcionário, que assina; o empregador dá o de acordo."""
    hoje = hoje or date.today()
    f = _dados_funcionario(nome) or {"nome": nome}
    empresa = _dados_empresa()
    d_ini, d_fim = _data(inicio), _data(fim)
    dias = (d_fim - d_ini).days + 1
    abono_dias = int(abono_dias)
    aq = periodo_aquisitivo(_data(f.get("data_admissao")), d_ini, ciclo_inicio)
    aq_txt = f", referentes ao período aquisitivo de {aq[0]:%d/%m/%Y} a {aq[1]:%d/%m/%Y}," if aq else ""
    pdf = KitagawaPDF(titulo="REQUERIMENTO DE ABONO PECUNIÁRIO", subtitulo=empresa["nome"])
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.ln(10)
    pdf.set_font("Helvetica", "", 11)
    pdf.multi_cell(0, 7, pdf._safe(f"À {empresa['nome'] or 'empresa'}"), align="L")
    pdf.ln(4)
    cpf = _cpf(f.get("cpf"))
    ident = f.get("nome", nome) + (f", CPF {cpf}" if cpf else "")
    if f.get("funcao"):
        ident += f", na função de {f['funcao']}"
    paragrafos = [
        f"Eu, {ident}, venho requerer, nos termos do art. 143 da Consolidação das Leis do Trabalho, "
        f"a conversão de {abono_dias} dias das minhas férias{aq_txt} em abono pecuniário.",
        f"Assim, gozarei {dias} dias de descanso, de {d_ini:%d/%m/%Y} a {d_fim:%d/%m/%Y}, e receberei "
        f"em dinheiro os {abono_dias} dias convertidos, acrescidos de 1/3, junto com a remuneração "
        "das férias (CLT art. 145).",
        "Declaro que faço este pedido por livre vontade.",
    ]
    salario = float(f.get("salario_base") or 0)
    if salario > 0:
        v = valores_ferias(salario, dias, abono_dias=abono_dias)
        paragrafos.append(
            f"Valor estimado do abono: {_brl(v['abono'])} + 1/3 de {_brl(v['terco_abono'])}, "
            f"total de {_brl(v['abono'] + v['terco_abono'])}, sem desconto de INSS (CLT art. 144).")
    for p in paragrafos:
        pdf.multi_cell(0, 7, pdf._safe(p), align="J")
        pdf.ln(3)
    pdf.ln(4)
    _local_data(pdf, empresa, hoje)
    _duas_assinaturas(pdf, empresa, f.get("nome", nome))
    pdf.ln(8)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, pdf._safe("De acordo do empregador em ____/____/________"), ln=True, align="L")
    return bytes(pdf.output())


def recibo_ferias(nome: str, inicio, fim, ciclo_inicio=None, hoje: date | None = None,
                  abono_dias: int = 0) -> bytes | None:
    """Recibo de pagamento das férias (CLT art. 145). None se o funcionário não tem salário no cadastro."""
    hoje = hoje or date.today()
    f = _dados_funcionario(nome)
    salario = float((f or {}).get("salario_base") or 0)
    if salario <= 0:
        return None
    empresa = _dados_empresa()
    d_ini, d_fim = _data(inicio), _data(fim)
    dias = (d_fim - d_ini).days + 1
    v = valores_ferias(salario, dias, int(f.get("dependentes_salario_familia") or 0), int(abono_dias or 0))
    aq = periodo_aquisitivo(_data(f.get("data_admissao")), d_ini, ciclo_inicio)
    pdf = KitagawaPDF(titulo="RECIBO DE FÉRIAS", subtitulo=empresa["nome"])
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.ln(6)
    pdf.campo("Empregado(a)", f.get("nome", nome))
    if f.get("funcao"):
        pdf.campo("Função", f["funcao"])
    cpf = _cpf(f.get("cpf"))
    if cpf:
        pdf.campo("CPF", cpf)
    pdf.campo("Admissão", _data_br(f.get("data_admissao")) or "-")
    if aq:
        pdf.campo("Período aquisitivo", f"{aq[0]:%d/%m/%Y} a {aq[1]:%d/%m/%Y}")
    pdf.campo("Período de gozo", f"{d_ini:%d/%m/%Y} a {d_fim:%d/%m/%Y} ({dias} dias)")
    if abono_dias:
        pdf.campo("Dias vendidos", f"{int(abono_dias)} (abono pecuniário - CLT art. 143)")
    pdf.campo("Salário-base", _brl(salario))
    pdf.ln(4)
    pdf.cabecalho_secao("Valores")
    linhas = [("Férias", v["ferias"], ""), ("1/3 constitucional", v["terco"], ""),
              ("INSS", v["inss"], "-"), ("IRRF", v["irrf"], "-")]
    if abono_dias:
        linhas[2:2] = [("Abono pecuniário (isento)", v["abono"], ""),
                       ("1/3 sobre o abono (isento)", v["terco_abono"], "")]
    pdf.set_font("Helvetica", "", 10)
    for rot, val, sinal in linhas:
        pdf.cell(120, 7, pdf._safe(rot), border="B")
        pdf.cell(0, 7, pdf._safe(f"{sinal}{_brl(val)}"), border="B", ln=True, align="R")
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(120, 8, pdf._safe("Líquido a receber"))
    pdf.cell(0, 8, pdf._safe(_brl(v["liquido"])), ln=True, align="R")
    pdf.ln(4)
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 6, pdf._safe(
        f"Recebi de {empresa['nome'] or 'meu empregador'} a importância líquida de {_brl(v['liquido'])}, "
        "referente às minhas férias acima discriminadas, paga nos termos do art. 145 da CLT, "
        "dando plena quitação."), align="J")
    pdf.ln(1)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 5, pdf._safe("Valores sobre o salário-base. Médias de horas extras e adicionais, "
                                   "se houver, devem ser somadas conforme a folha."))
    pdf.set_font("Helvetica", "", 10)
    pdf.ln(3)
    _local_data(pdf, empresa, hoje)
    _duas_assinaturas(pdf, empresa, f.get("nome", nome))
    return bytes(pdf.output())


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
