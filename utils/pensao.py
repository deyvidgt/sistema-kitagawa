# -*- coding: utf-8 -*-
"""
utils/pensao.py — Pensão alimentícia descontada em folha
========================================================
Cada pensão (tabela pensoes_alimenticias) diz, como na sentença/ofício, como calcular:
  • pct_bruto           — % dos rendimentos brutos (proventos − faltas)
  • pct_liquido         — % dos rendimentos líquidos (bruto − INSS − IRRF)
  • pct_salario_minimo  — % do salário mínimo vigente
  • valor_fixo          — valor em R$
A Folha Mensal e o Assistente de Folha descontam sozinhos as pensões ativas na competência.
A pensão judicial é dedutível da base do IRRF (Lei 9.250/95, art. 4º, II): por isso a pensão sobre
o líquido e o IRRF dependem um do outro — calcular_descontos() repete a conta até fechar.
O valor de cada pensão fica em descontos_json["pensao_detalhe"] da folha e alimenta o
comprovante anual do beneficiário. A tela fica em utils/pensao_ui.py.
"""
from __future__ import annotations

import logging
import re
from calendar import monthrange
from datetime import date

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

logger = logging.getLogger(__name__)

TIPOS_CALCULO: dict[str, str] = {
    "pct_bruto":          "% dos rendimentos brutos",
    "pct_liquido":        "% do líquido (bruto − INSS − IRRF)",
    "pct_salario_minimo": "% do salário mínimo",
    "valor_fixo":         "Valor fixo (R$)",
}

_COLUNAS = ("id", "funcionario", "beneficiario", "tipo_calculo", "percentual", "valor_fixo", "processo",
            "pagamento", "inicio", "fim", "ativo", "observacao")
_SELECT = ("SELECT id, funcionario, beneficiario, tipo_calculo, percentual, valor_fixo, processo, "
           "pagamento, inicio, fim, ativo, observacao FROM pensoes_alimenticias")
_MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
          "outubro", "novembro", "dezembro"]


# ─── Cálculo ──────────────────────────────────────────────────────────────────

def calcular_descontos(regras: list[dict], bruto: float, inss: float, dependentes: int,
                       salario_minimo: float) -> tuple[dict[int, float], float]:
    """Devolve ({id da pensão: valor}, irrf) já com a pensão deduzida da base do IRRF."""
    try:
        from utils.calculos_trabalhistas import calcular_irrf
    except ImportError:
        from calculos_trabalhistas import calcular_irrf

    def _irrf(deducao: float) -> float:
        r = calcular_irrf(bruto, dependentes, deducao_inss=inss, outras_deducoes=deducao)
        return float(r["irrf"] if isinstance(r, dict) else r)

    fixos: dict[int, float] = {}
    sobre_liquido: dict[int, float] = {}
    for r in regras:
        pid, pct, tipo = int(r["id"]), float(r.get("percentual") or 0) / 100, r.get("tipo_calculo")
        if tipo == "pct_bruto":
            fixos[pid] = bruto * pct
        elif tipo == "pct_salario_minimo":
            fixos[pid] = salario_minimo * pct
        elif tipo == "valor_fixo":
            fixos[pid] = float(r.get("valor_fixo") or 0)
        elif tipo == "pct_liquido":
            sobre_liquido[pid] = pct

    valores = dict(fixos)
    irrf = _irrf(sum(valores.values()))
    for _ in range(30):  # ponto fixo: pensão sobre o líquido ↔ IRRF com a pensão deduzida
        liquido = max(0.0, bruto - inss - irrf)
        novos = {**fixos, **{pid: liquido * pct for pid, pct in sobre_liquido.items()}}
        novo_irrf = _irrf(sum(novos.values()))
        convergiu = abs(novo_irrf - irrf) < 0.005 and all(abs(novos[k] - valores.get(k, 0)) < 0.005 for k in novos)
        valores, irrf = novos, novo_irrf
        if convergiu:
            break
    return {k: round(v, 2) for k, v in valores.items()}, round(irrf, 2)


# ─── Banco ────────────────────────────────────────────────────────────────────

def _cifrar(texto: str) -> str | None:
    digitos = re.sub(r"\D", "", texto or "")
    if not digitos:
        return None
    try:
        from utils.cpf_cripto import cifrar_cpf
    except ImportError:
        from cpf_cripto import cifrar_cpf
    return cifrar_cpf(digitos)


def cadastrar(funcionario: str, beneficiario: str, tipo_calculo: str, percentual: float = 0.0,
              valor_fixo: float = 0.0, processo: str = "", pagamento: str = "", inicio: date | None = None,
              fim: date | None = None, cpf_beneficiario: str = "", observacao: str = "") -> int:
    if not funcionario or not beneficiario.strip():
        raise ValueError("Informe o funcionário e o beneficiário.")
    if tipo_calculo not in TIPOS_CALCULO:
        raise ValueError("Forma de cálculo inválida.")
    if tipo_calculo == "valor_fixo" and valor_fixo <= 0:
        raise ValueError("Informe o valor fixo.")
    if tipo_calculo != "valor_fixo" and not 0 < percentual <= 100:
        raise ValueError("O percentual precisa estar entre 0 e 100.")
    inicio = inicio or date.today()
    if fim and fim < inicio:
        raise ValueError("O fim é antes do início.")
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO pensoes_alimenticias (funcionario, beneficiario, cpf_beneficiario, tipo_calculo, percentual, "
            "valor_fixo, processo, pagamento, inicio, fim, observacao) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (funcionario, beneficiario.strip().upper(), _cifrar(cpf_beneficiario), tipo_calculo,
             float(percentual or 0), float(valor_fixo or 0), processo.strip(), pagamento.strip(),
             str(inicio), str(fim) if fim else None, observacao.strip()),
        )
        novo = int(cur.lastrowid or 0)
    if _audit:
        try:
            _audit.registrar_criacao("pensoes_alimenticias", novo, {"funcionario": funcionario,
                                                                   "beneficiario": beneficiario, "tipo": tipo_calculo})
        except Exception:
            logger.warning("auditoria não registrada (pensoes_alimenticias)", exc_info=True)
    return novo


def listar(apenas_ativas: bool = True, funcionario: str = "") -> list[dict]:
    sql = _SELECT + " WHERE 1=1"
    params: list = []
    if apenas_ativas:
        sql += " AND ativo = 1"
    if funcionario:
        sql += " AND funcionario = ?"
        params.append(funcionario)
    sql += " ORDER BY funcionario, beneficiario"
    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(zip(_COLUNAS, r)) for r in rows]


def encerrar(pensao_id: int, fim: date) -> None:
    """Encerra (exoneração, maioridade, acordo): para de descontar depois do mês de fim. Histórico fica."""
    with get_connection() as conn:
        conn.execute("UPDATE pensoes_alimenticias SET fim = ?, ativo = 0 WHERE id = ?", (str(fim), int(pensao_id)))
    if _audit:
        try:
            _audit.registrar_edicao("pensoes_alimenticias", int(pensao_id), {"ativo": 1}, {"ativo": 0, "fim": str(fim)})
        except Exception:
            logger.warning("auditoria não registrada (pensoes_alimenticias)", exc_info=True)


def regras_da_competencia(mes: int, ano: int) -> dict[str, list[dict]]:
    """{funcionário: [pensões que valem no mês]} — início até o fim do mês e fim (se houver) a partir do 1º dia.
    Encerradas continuam valendo no próprio mês do fim."""
    ini_mes = date(int(ano), int(mes), 1).isoformat()
    fim_mes = date(int(ano), int(mes), monthrange(int(ano), int(mes))[1]).isoformat()
    try:
        with get_connection() as conn:
            rows = conn.execute(
                _SELECT + " WHERE inicio <= ? AND (fim IS NULL OR fim = '' OR fim >= ?)",
                (fim_mes, ini_mes),
            ).fetchall()
    except Exception as e:  # tabela ainda não criada (banco antigo)
        logger.warning("pensao.regras_da_competencia: %s", e)
        return {}
    por_func: dict[str, list[dict]] = {}
    for r in rows:
        d = dict(zip(_COLUNAS, r))
        por_func.setdefault(d["funcionario"], []).append(d)
    return por_func


def descontos_do_ano(pensao_id: int, ano: int) -> list[tuple[int, float, str]]:
    """[(mês, valor, status da folha)] lidos das folhas lançadas (descontos_json → pensao_detalhe)."""
    import json
    with get_connection() as conn:
        func = conn.execute("SELECT funcionario FROM pensoes_alimenticias WHERE id = ?", (int(pensao_id),)).fetchone()
        if not func:
            return []
        rows = conn.execute("SELECT mes, descontos_json, status FROM folha_mensal WHERE funcionario = ? AND ano = ? "
                            "ORDER BY mes", (func[0], int(ano))).fetchall()
    meses = []
    for mes, desc_json, status in rows:
        try:
            det = (json.loads(desc_json or "{}") or {}).get("pensao_detalhe") or {}
        except ValueError:
            det = {}
        valor = float(det.get(str(int(pensao_id))) or 0)
        if valor > 0:
            meses.append((int(mes), round(valor, 2), status or ""))
    return meses


# ─── PDF: comprovante anual para o beneficiário ───────────────────────────────

def comprovante_anual(pensao_id: int, ano: int) -> bytes | None:
    """Comprovante dos valores descontados no ano (para o beneficiário declarar). None sem pensão."""
    try:
        from utils.documentos_rh import _dados_empresa, _brl, _local_data
        from utils.pdf_base import KitagawaPDF
    except ImportError:
        from documentos_rh import _dados_empresa, _brl, _local_data
        from pdf_base import KitagawaPDF
    regra = next((p for p in listar(apenas_ativas=False) if p["id"] == int(pensao_id)), None)
    if not regra:
        return None
    meses = descontos_do_ano(pensao_id, ano)
    empresa = _dados_empresa()
    pdf = KitagawaPDF(titulo="COMPROVANTE DE PENSÃO ALIMENTÍCIA", subtitulo=empresa["nome"])
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.ln(6)
    pdf.campo("Ano-calendário", str(ano))
    pdf.campo("Fonte pagadora", empresa["nome"] + (f" — CNPJ {empresa['cnpj']}" if empresa["cnpj"] else ""))
    pdf.campo("Alimentante (empregado)", regra["funcionario"])
    pdf.campo("Beneficiário", regra["beneficiario"])
    if regra["processo"]:
        pdf.campo("Processo", regra["processo"])
    pdf.campo("Forma de cálculo", TIPOS_CALCULO.get(regra["tipo_calculo"], regra["tipo_calculo"])
              + (f" — {float(regra['percentual']):g}%" if regra["tipo_calculo"] != "valor_fixo"
                 else f" — {_brl(float(regra['valor_fixo']))}"))
    pdf.ln(4)
    pdf.cabecalho_secao("Valores descontados em folha")
    pdf.set_font("Helvetica", "", 10)
    if not meses:
        pdf.cell(0, 7, pdf._safe("Nenhum desconto lançado em folha neste ano."), ln=True)
    for mes, valor, _ in meses:
        pdf.cell(120, 7, pdf._safe(_MESES[mes - 1].capitalize()), border="B")
        pdf.cell(0, 7, pdf._safe(_brl(valor)), border="B", ln=True, align="R")
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(120, 8, "Total no ano")
    pdf.cell(0, 8, pdf._safe(_brl(sum(v for _, v, _ in meses))), ln=True, align="R")
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 5, pdf._safe("Valores descontados do salário do alimentante e repassados ao beneficiário, "
                                   "conforme as folhas de pagamento lançadas no sistema."))
    pdf.set_font("Helvetica", "", 10)
    pdf.ln(4)
    _local_data(pdf, empresa, date.today())
    pdf.ln(22)
    meio = pdf.w / 2
    pdf.line(meio - 45, pdf.get_y(), meio + 45, pdf.get_y())
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 5, pdf._safe("Responsável pelo RH"), ln=True, align="C")
    return bytes(pdf.output())


def aba_pensao() -> None:
    """Facade — implementação em utils/pensao_ui.py."""
    try:
        from utils.pensao_ui import aba_pensao as _fn
    except ImportError:
        from pensao_ui import aba_pensao as _fn
    _fn()
