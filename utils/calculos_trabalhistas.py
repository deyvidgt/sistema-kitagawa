# -*- coding: utf-8 -*-
"""
utils/calculos_trabalhistas.py
================================
Funções puras de cálculo trabalhista extraídas de decimo_terceiro.py.
Não importa streamlit — testáveis isoladamente.

Cobre:
  - calcular_inss()
  - calcular_decimo_terceiro()
  - calcular_ferias_proporcionais()
  - calcular_aviso_previo()
  - calcular_rescisao()
  - calcular_provisoes_mensais()
  - _verbas_por_tipo()

Uso:
    from utils.calculos_trabalhistas import calcular_rescisao, calcular_decimo_terceiro
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd

try:
    from utils.formatadores import MESES_PT
except ImportError:
    from formatadores import MESES_PT
try:
    from utils.calculos import JORNADA_MENSAL, calcular_valor_hora
except ImportError:
    from calculos import JORNADA_MENSAL, calcular_valor_hora

try:
    from utils.constantes_trabalhistas import (
        SALARIO_MINIMO, JORNADA_MENSAL, FGTS_ALIQUOTA,
        ADICIONAL_NOTURNO, MULTIPLICADOR_HE_50, MULTIPLICADOR_HE_100,
        encargos_patronais,
    )
except ImportError:
    from constantes_trabalhistas import (
        SALARIO_MINIMO, JORNADA_MENSAL, FGTS_ALIQUOTA,
        ADICIONAL_NOTURNO, MULTIPLICADOR_HE_50, MULTIPLICADOR_HE_100,
        encargos_patronais,
    )

logger = logging.getLogger(__name__)

def _tabelas_vigentes() -> dict:
    """Tabelas salvas pela interface (banco) ou tabelas_legais.json."""
    try:
        from utils.constantes_trabalhistas import carregar_tabelas_do_json
    except ImportError:
        from constantes_trabalhistas import carregar_tabelas_do_json
    return carregar_tabelas_do_json()


def _carregar_tabela_inss():
    """Lê faixas e teto do tabelas_legais.json. Fallback embutido se arquivo ausente."""
    try:
        _tab = _tabelas_vigentes()
        faixas = [(f["teto"], f["aliquota"]) for f in _tab["inss"]["faixas"]]
        teto   = _tab["inss"]["teto_contribuicao"]
        return faixas, teto
    except Exception:
        # Fallback 2026 embutido caso o arquivo não seja encontrado
        # Portaria Interministerial MPS/MF nº 13, de 09/01/2026
        return [
            (1_621.00, 0.075),
            (2_902.84, 0.09),
            (4_354.27, 0.12),
            (8_475.55, 0.14),
        ], 8_475.55

_FAIXAS_INSS, _TETO_INSS = _carregar_tabela_inss()


def calcular_inss(salario_bruto: float) -> float:
    """
    Calcula INSS pelo regime progressivo (tabela vigente carregada de tabelas_legais.json).
    2026: até R$1.621,00 → 7,5% | R$1.621,01–R$2.902,84 → 9% |
          R$2.902,85–R$4.354,27 → 12% | R$4.354,28–R$8.475,55 → 14%
    (Portaria Interministerial MPS/MF nº 13, de 09/01/2026)

    O teto de contribuição é respeitado pelo próprio loop: quando salario_bruto > _TETO_INSS
    a última faixa usa min(salario_bruto, _TETO_INSS) — qualquer valor acima do teto não
    entra na base de cálculo. Não é necessário um min() externo, e usar _TETO_INSS * 0.14
    como cap era conceitualmente errado (R$1.186 vs teto real ≈ R$908).
    ✅ FIX: removido `min(inss, _TETO_INSS * 0.14)` — o cap é derivado do loop,
    idêntico ao cálculo da Previdência Social.
    """
    if salario_bruto <= 0:
        return 0.0
    inss = 0.0
    anterior = 0.0
    for teto, aliq in _FAIXAS_INSS:
        if salario_bruto <= anterior:
            break
        base = min(salario_bruto, teto) - anterior
        inss += base * aliq
        anterior = teto
    return round(inss, 2)


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS DE DATA
# ─────────────────────────────────────────────────────────────────────────────

def _anos_meses_dias(admissao: date, referencia: date) -> tuple[int, int, int]:
    """Retorna (anos, meses_restantes, dias_restantes) entre duas datas.

    ✅ FIX: implementação anterior usava `// 365` e `// 30` — imprecisa em anos
    bissextos (366 dias) e em meses com diferentes comprimentos (28–31 dias).
    Ex.: admissão 01/03/2023, ref 01/03/2025 = 2 anos exatos, mas 730 // 365 = 2
    enquanto 01/01/2024–31/12/2024 tem 366 dias (bissexto), deslocando o cálculo.
    Agora usa relativedelta (mesma lib de ferias.py) para resultado exato.
    """
    try:
        from dateutil.relativedelta import relativedelta
        rd = relativedelta(referencia, admissao)
        return rd.years, rd.months, rd.days
    except ImportError:
        # Fallback para ambientes sem dateutil (mantém comportamento anterior)
        delta_dias = (referencia - admissao).days
        anos = delta_dias // 365
        restante = delta_dias % 365
        meses = restante // 30
        dias = restante % 30
        return anos, meses, dias


def _meses_trabalhados_no_ano(
    admissao: date, referencia: date, ate_fim_do_mes: bool = True
) -> int:
    """
    Meses que contam para o 13º no ano da referência.
    Regra CLT: mês com >= 15 dias trabalhados = mês cheio.

    ate_fim_do_mes=False conta só até o próprio dia da referência — usado na
    rescisão, onde o vínculo termina na data de desligamento (ou na projeção do aviso).
    """
    from datetime import timedelta as _td  # ✅ FIX: stdlib timedelta, não pd.Timedelta
    ano_ref = referencia.year

    # ✅ FIX BUG: se a admissão for posterior ao ano de referência, o funcionário
    # ainda não estava empregado — retorna 0 meses imediatamente.
    if admissao.year > ano_ref:
        return 0

    inicio_contagem = date(ano_ref, 1, 1)
    if admissao.year == ano_ref:
        inicio_contagem = admissao
    # ✅ FIX: expandir referencia até o último dia do seu mês.
    # Antes, referencia=01/12 fazia dezembro contar apenas 1 dia (<15) → 13º errava 1 avo.
    # Com a expansão, referencia=01/12 equivale a 31/12 para fins de contagem.
    import calendar as _cal
    _ultimo_dia_ref = _cal.monthrange(ano_ref, referencia.month)[1]
    fim_contagem = date(ano_ref, referencia.month, _ultimo_dia_ref)
    if not ate_fim_do_mes:
        fim_contagem = referencia

    meses = 0
    for m in range(1, 13):
        if date(ano_ref, m, 1) > fim_contagem:
            break
        primeiro = date(ano_ref, m, 1)
        if m == 12:
            ultimo = date(ano_ref, 12, 31)
        else:
            # ✅ FIX: pd.Timedelta retornava pd.Timestamp em vez de date,
            # exigindo o isinstance() workaround na linha seguinte.
            # timedelta da stdlib retorna date diretamente — sem conversão.
            ultimo = date(ano_ref, m + 1, 1) - _td(days=1)

        # Quantos dias do funcionário estão neste mês
        inicio_mes = max(primeiro, inicio_contagem)
        fim_mes = min(ultimo, fim_contagem)
        if fim_mes >= inicio_mes:
            dias_no_mes = (fim_mes - inicio_mes).days + 1
            if dias_no_mes >= 15:
                meses += 1
    return meses


def _meses_aquisitivos_ferias(admissao: date, referencia: date) -> tuple[int, int]:
    """
    Retorna (meses_aquisitivos_no_periodo_atual, periodos_completos).
    Período aquisitivo = 12 meses a partir da admissão.
    """
    # ✅ FIX: admissão futura ou erro de digitação causava delta negativo → dias/valores
    # negativos de férias sem nenhum erro visível. Guard explícito evita o crash silencioso.
    if admissao > referencia:
        return 0, 0
    delta_total_meses = (referencia.year - admissao.year) * 12 + (referencia.month - admissao.month)
    if referencia.day < admissao.day:
        delta_total_meses -= 1
    periodos_completos = delta_total_meses // 12
    meses_no_periodo = delta_total_meses % 12
    # CLT art. 146, parágrafo único: fração superior a 14 dias conta como mês.
    # Limitado a 12 para não converter proporcionais em período vencido.
    try:
        from dateutil.relativedelta import relativedelta as _rd
        _ancora = admissao + _rd(months=delta_total_meses)
        if (referencia - _ancora).days + 1 > 14:
            meses_no_periodo = min(meses_no_periodo + 1, 12)
    except ImportError:
        pass
    return meses_no_periodo, periodos_completos


# ─────────────────────────────────────────────────────────────────────────────
# 1. 13º SALÁRIO
# ─────────────────────────────────────────────────────────────────────────────

def calcular_decimo_terceiro(
    salario_base: float,
    admissao: date,
    referencia: Optional[date] = None,
    ano: Optional[int] = None,
) -> dict:
    """
    Calcula 13º salário com base na legislação vigente.

    Lei 4.090/62 + Lei 4.749/65:
      - Valor bruto  = salário_base × (meses / 12)
      - 1ª parcela   = 50% do salário base (paga até 30/nov)
      - 2ª parcela   = bruto − 1ª parcela − INSS − (IRRF se aplicável)
      - INSS incide sobre a 2ª parcela pelo regime progressivo

    Args:
        salario_base: Salário base mensal
        admissao: Data de admissão
        referencia: Data de referência (padrão: hoje)
        ano: Ano do 13º (padrão: ano da referência)

    Returns:
        dict com todos os valores e metadados do cálculo
    """
    if referencia is None:
        referencia = date.today()
    if ano is None:
        ano = referencia.year

    # ✅ Validação: salário negativo retornaria 13º negativo
    if salario_base < 0:
        raise ValueError(f"Salário base não pode ser negativo: {salario_base}")

    meses = _meses_trabalhados_no_ano(admissao, referencia)
    meses = max(0, min(meses, 12))

    bruto = round(salario_base * meses / 12, 2)
    # ✅ FIX BUG: 1ª parcela = 50% do bruto PROPORCIONAL (não do salário base integral).
    # Lei 4.749/65 art. 2º: adiantamento de "metade do 13º salário" — ou seja, metade
    # do valor já calculado proporcionalmente. Usar salario_base * 0.5 superestimava
    # a 1ª parcela para admitidos no meio do ano, tornando segunda_parcela_bruta negativa
    # e liquido_total maior que o bruto (ex.: 4 meses → bruto=R$1.000, parcela=R$1.500).
    primeira_parcela = round(bruto * 0.5, 2)
    segunda_parcela_bruta = round(bruto - primeira_parcela, 2)
    segunda_parcela_bruta = max(0, segunda_parcela_bruta)

    inss_13 = calcular_inss(bruto)
    irrf_13 = calcular_irrf(bruto, deducao_inss=inss_13)
    segunda_parcela_liquida = round(segunda_parcela_bruta - inss_13 - irrf_13["irrf"], 2)
    segunda_parcela_liquida = max(0, segunda_parcela_liquida)

    liquido_total = round(primeira_parcela + segunda_parcela_liquida, 2)

    return {
        "ano":                    ano,
        "meses_computados":       meses,
        "salario_base":           salario_base,
        "valor_bruto":            bruto,
        "primeira_parcela":       primeira_parcela,
        "segunda_parcela_bruta":  segunda_parcela_bruta,
        "inss_13":                inss_13,
        "irrf_13":                irrf_13["irrf"],
        "irrf_13_detalhes":       irrf_13,
        "segunda_parcela_liquida":segunda_parcela_liquida,
        "liquido_total":          liquido_total,
        "proporcional":           meses < 12,
        "fracao":                 f"{meses}/12",
        "referencia":             referencia,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 2. FÉRIAS PROPORCIONAIS
# ─────────────────────────────────────────────────────────────────────────────

def calcular_ferias_proporcionais(
    salario_base: float,
    admissao: date,
    referencia: Optional[date] = None,
) -> dict:
    """
    Calcula férias proporcionais + 1/3 constitucional.

    CLT art. 146:
      - Direito = 2,5 dias por mês aquisitivo (máx 30 dias)
      - Valor   = (salário_base / 30) × dias_direito × (4/3)
                = férias + 1/3 constitucional
    CLT art. 147:
      - Férias vencidas = período aquisitivo completo não gozado
    """
    if referencia is None:
        referencia = date.today()

    # ✅ Validações de entrada: salário negativo retornaria férias negativas;
    # admissão futura retornaria meses negativos em _meses_aquisitivos_ferias.
    if salario_base < 0:
        raise ValueError(f"Salário base não pode ser negativo: {salario_base}")

    meses_prop, periodos_completos = _meses_aquisitivos_ferias(admissao, referencia)
    dias_proporcional = min(meses_prop * 2.5, 30.0)
    dias_vencidas = periodos_completos * 30.0  # períodos anteriores não gozados (CONSERVADOR)

    valor_dia = salario_base / 30
    valor_proporcional_base = round(valor_dia * dias_proporcional, 2)
    valor_um_terco_prop     = round(valor_proporcional_base / 3, 2)
    valor_proporcional_total = round(valor_proporcional_base + valor_um_terco_prop, 2)

    valor_vencidas_base  = round(valor_dia * dias_vencidas, 2)
    valor_um_terco_venc  = round(valor_vencidas_base / 3, 2)
    valor_vencidas_total = round(valor_vencidas_base + valor_um_terco_venc, 2)

    total_ferias = round(valor_proporcional_total + valor_vencidas_total, 2)

    anos, meses_r, _ = _anos_meses_dias(admissao, referencia)
    tempo_casa = f"{anos} ano(s) e {meses_r} mês(es)"

    return {
        "admissao":                admissao,
        "referencia":              referencia,
        "tempo_casa":              tempo_casa,
        "periodos_completos":      periodos_completos,
        "meses_proporcional":      meses_prop,
        "dias_proporcional":       round(dias_proporcional, 1),
        "dias_vencidas":           round(dias_vencidas, 1),
        "valor_proporcional_base": valor_proporcional_base,
        "valor_um_terco_prop":     valor_um_terco_prop,
        "valor_proporcional_total":valor_proporcional_total,
        "valor_vencidas_base":     valor_vencidas_base,
        "valor_um_terco_venc":     valor_um_terco_venc,
        "valor_vencidas_total":    valor_vencidas_total,
        "total_ferias":            total_ferias,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. AVISO PRÉVIO
# ─────────────────────────────────────────────────────────────────────────────

def calcular_aviso_previo(
    salario_base: float,
    admissao: date,
    referencia: Optional[date] = None,
    tipo: str = "trabalhado",   # "trabalhado" | "indenizado"
) -> dict:
    """
    Calcula aviso prévio conforme Lei 12.506/2011.

    Lei 12.506/2011:
      - Base: 30 dias
      - Acréscimo: 3 dias por ano completo de serviço (máx 60 dias extras → total máx 90 dias)

    Args:
        tipo: "trabalhado"  → funcionário cumpre o período
              "indenizado"  → empresa paga sem trabalho
    """
    if referencia is None:
        referencia = date.today()

    # ✅ Validação: salário negativo retornaria aviso prévio negativo
    if salario_base < 0:
        raise ValueError(f"Salário base não pode ser negativo: {salario_base}")

    # ✅ FIX: // 365 subestimava anos em anos bissextos (366 dias).
    # Ex.: admissão 01/01/2020, ref 01/01/2024 = 4 anos exatos,
    # mas (1461 dias) // 365 = 4 por acaso; casos como 29/02 davam 3 anos.
    # relativedelta conta anos completos de forma exata (mesma lib de ferias.py).
    try:
        from dateutil.relativedelta import relativedelta as _rd
        anos_completos = _rd(referencia, admissao).years
    except ImportError:
        anos_completos = (referencia - admissao).days // 365
    # Lei 12.506/2011: acréscimo de 3 dias por ANO DE SERVIÇO (a partir do 1º ano).
    # 1 ano = 33 dias; 2 anos = 36; 3 anos = 39; ... máx 90 dias (30 + 60 acréscimo).
    dias_acrescimo = min(anos_completos * 3, 60)
    dias_aviso = 30 + dias_acrescimo

    valor_dia = salario_base / 30
    # Aviso trabalhado: funcionário cumpre o período → valor financeiro = 0
    # (a remuneração já está embutida no salário do período)
    # Aviso indenizado: empresa paga o equivalente em dinheiro
    valor_aviso = round(valor_dia * dias_aviso, 2) if tipo == "indenizado" else 0.0

    # FGTS sobre o aviso indenizado: 8% sobre o valor do aviso
    fgts_aviso = round(valor_aviso * FGTS_ALIQUOTA, 2) if tipo == "indenizado" else 0.0

    return {
        "anos_completos":  anos_completos,
        "dias_base":       30,
        "dias_acrescimo":  dias_acrescimo,
        "dias_total":      dias_aviso,
        "tipo":            tipo,
        "valor_dia":       round(valor_dia, 2),
        "valor_aviso":     valor_aviso,
        "fgts_aviso":      fgts_aviso,
        "referencia":      referencia,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 4. RESCISÃO CONTRATUAL COMPLETA
# ─────────────────────────────────────────────────────────────────────────────

def calcular_rescisao(
    salario_base: float,
    admissao: date,
    demissao: date,
    tipo_demissao: str,          # ver _TIPOS_DEMISSAO abaixo
    saldo_banco_horas: float = 0.0,
    fgts_acumulado: float = 0.0,
    periodos_gozados: Optional[int] = None,
    aviso_modo: str = "",
    adiantamento_13: float = 0.0,
    outros_descontos: float = 0.0,
    data_fim_contrato: Optional[date] = None,
    indenizacao_safra: bool = False,
) -> dict:
    """
    Calcula rescisão contratual completa.

    periodos_gozados: quantos períodos aquisitivos completos já foram gozados.
      None → assume que nenhum foi gozado (todos os períodos completos são devidos).
      Os gozados são sempre os mais antigos; os não gozados que já passaram do
      prazo concessivo são pagos em dobro (CLT art. 137).

    aviso_modo (ver _AVISO_MODOS; vazio = o primeiro da lista):
      sem_justa_causa  → "indenizado" | "trabalhado" (30 dias cumpridos; o acréscimo
                         da Lei 12.506/2011 é indenizado e projetado)
      pedido_demissao  → "cumprido" | "dispensado" (empregador abre mão) |
                         "nao_cumprido" (desconta 30 dias — CLT art. 487, §2º)
    adiantamento_13: 1ª parcela do 13º já paga — sai como desconto.
    outros_descontos: vales e adiantamentos do mês ainda não descontados.
    data_fim_contrato: término previsto do contrato a prazo (obrigatória na rescisão antecipada).
    indenizacao_safra: no término de contrato de safra, paga 1/12 do salário por mês de
      serviço ou fração acima de 14 dias (Lei 5.889/73, art. 14).

    Tipos suportados:
      "sem_justa_causa"       → empresa demite sem motivo
      "justa_causa"           → demissão por falta grave do empregado
      "pedido_demissao"       → funcionário pede demissão
      "acordo"                → acordo mútuo (Lei 13.467/2017)
      "culpa_reciproca"       → CLT art. 484
      "termino_contrato"      → fim do prazo (experiência, determinado, safra)
      "antecipada_empregador" → CLT art. 479 (metade dos dias que faltavam + multa 40%)
      "antecipada_empregado"  → CLT art. 480 (indeniza o empregador até o limite do art. 479)

    Returns:
        dict com todos os verbas rescisórias e totais
    """
    ref = demissao

    # ✅ Validação: demissão não pode ser anterior à admissão
    if demissao < admissao:
        raise ValueError(
            f"Data de demissão ({demissao}) anterior à admissão ({admissao}). "
            "Verifique as datas informadas."
        )

    salario_base = float(salario_base or 0.0)
    # ✅ Validação: salário negativo retornaria verbas negativas
    if salario_base < 0:
        raise ValueError(f"Salário base não pode ser negativo: {salario_base}")

    # ✅ Tipo desconhecido calculava em silêncio como pedido de demissão
    tipo_demissao = str(tipo_demissao or "").strip().lower().replace(" ", "_")
    if tipo_demissao not in _TIPOS_DEMISSAO:
        raise ValueError(f"Tipo de demissão inválido: {tipo_demissao!r}. "
                         f"Use um de: {', '.join(_TIPOS_DEMISSAO)}.")

    modos = _AVISO_MODOS.get(tipo_demissao, ())
    aviso_modo = str(aviso_modo or "").strip().lower()
    if modos:
        aviso_modo = aviso_modo or modos[0]
        if aviso_modo not in modos:
            raise ValueError(f"Aviso prévio {aviso_modo!r} não se aplica a {tipo_demissao}. "
                             f"Use um de: {', '.join(modos)}.")
    else:
        aviso_modo = ""

    adiantamento_13 = float(adiantamento_13 or 0.0)
    outros_descontos = float(outros_descontos or 0.0)
    if adiantamento_13 < 0 or outros_descontos < 0:
        raise ValueError("Os descontos não podem ser negativos.")

    dias_restantes = 0
    if tipo_demissao in ("antecipada_empregador", "antecipada_empregado"):
        if data_fim_contrato is None or data_fim_contrato <= demissao:
            raise ValueError("Informe o término previsto do contrato (depois da data de saída).")
        dias_restantes = (data_fim_contrato - demissao).days

    # — Saldo de salário (dias trabalhados no mês da demissão) —
    # Mês comercial de 30 dias: demissão no dia 31 = salário integral, não 31/30.
    dias_no_mes = min(demissao.day, 30)
    saldo_salario = round((salario_base / 30) * dias_no_mes, 2)

    # — Aviso prévio —
    # Sem justa causa: indenizado (todo) ou trabalhado (30 dias cumpridos + acréscimo
    # da Lei 12.506/2011 indenizado). Acordo (art. 484-A, §1º, I) e culpa recíproca
    # (Súmula 14 TST): metade do aviso indenizado. Pedido de demissão: o aviso é do
    # empregado (30 dias; a proporcionalidade só vale a favor dele) — se não cumprir,
    # a empresa desconta (art. 487, §2º). Justa causa e contratos a prazo: sem aviso.
    tipo_av = "indenizado" if (tipo_demissao in ("acordo", "culpa_reciproca")
                               or aviso_modo == "indenizado") else "trabalhado"
    dados_av = calcular_aviso_previo(salario_base, admissao, referencia=ref, tipo=tipo_av)
    dias_indenizados = 0
    aviso_valor = 0.0
    if tipo_demissao == "sem_justa_causa":
        dias_indenizados = dados_av["dias_total"] if aviso_modo == "indenizado" else dados_av["dias_acrescimo"]
        aviso_valor = round(salario_base / 30 * dias_indenizados, 2)
    elif tipo_demissao in ("acordo", "culpa_reciproca"):
        dias_indenizados = dados_av["dias_total"] // 2
        aviso_valor = round(dados_av["valor_aviso"] * 0.5, 2)  # 50% — Lei 13.467/2017
    desconto_aviso = round(salario_base, 2) if aviso_modo == "nao_cumprido" else 0.0
    dados_av = {**dados_av, "modo": aviso_modo, "dias_indenizados": dias_indenizados,
                "fgts_aviso": round(aviso_valor * FGTS_ALIQUOTA, 2)}

    # — Projeção do aviso indenizado (CLT art. 487 §1º, OJ 82 SDI-1 TST) —
    # O período do aviso indenizado integra o tempo de serviço para 13º e férias.
    from datetime import timedelta as _td
    data_projetada = ref + _td(days=dias_indenizados)

    # — 13º proporcional — conta até a data projetada (não até o fim do mês)
    # ✅ FIX: justa causa (CLT art. 482) não tem direito ao 13º proporcional.
    meses_13 = _meses_trabalhados_no_ano(admissao, data_projetada, ate_fim_do_mes=False)
    if data_projetada.year > ref.year:
        # Projeção atravessou o ano: avos do ano da demissão + avos do ano seguinte
        meses_13 += _meses_trabalhados_no_ano(admissao, date(ref.year, 12, 31))
    decimo_bruto = round(salario_base * min(meses_13, 24) / 12, 2)
    decimo_terceiro_prop = 0.0 if tipo_demissao == "justa_causa" else decimo_bruto

    # — Férias —
    dados_ferias = calcular_ferias_proporcionais(salario_base, admissao, referencia=data_projetada)
    ferias_prop  = dados_ferias["valor_proporcional_total"]

    # Culpa recíproca: 50% do 13º e das férias proporcionais (Súmula 14 TST)
    if tipo_demissao == "culpa_reciproca":
        decimo_terceiro_prop = round(decimo_terceiro_prop * 0.5, 2)
        ferias_prop = round(ferias_prop * 0.5, 2)

    # Férias vencidas: só os períodos não gozados; após o prazo concessivo, em dobro
    periodos_completos = dados_ferias["periodos_completos"]
    n_gozados = 0 if periodos_gozados is None else max(0, int(periodos_gozados))
    n_vencidos = max(0, periodos_completos - n_gozados)
    n_dobro = 0
    try:
        from dateutil.relativedelta import relativedelta as _rd_f
        for k in range(periodos_completos - n_vencidos + 1, periodos_completos + 1):
            # período k termina em adm + 12k meses; prazo concessivo, 12 meses depois
            if admissao + _rd_f(months=12 * (k + 1)) <= data_projetada:
                n_dobro += 1
    except ImportError:
        pass
    valor_periodo = round(salario_base * 4 / 3, 2)   # 30 dias + 1/3
    ferias_venc = round(valor_periodo * (n_vencidos - n_dobro), 2)
    ferias_venc_dobro = round(valor_periodo * 2 * n_dobro, 2)

    # — Contratos a prazo —
    # Art. 479: o empregador paga metade da remuneração dos dias que faltavam;
    # art. 480: o empregado indeniza os prejuízos, até esse mesmo limite (desconto).
    indenizacao_prazo = round(salario_base / 30 * dias_restantes / 2, 2)
    indenizacao_479 = indenizacao_prazo if tipo_demissao == "antecipada_empregador" else 0.0
    desconto_480 = indenizacao_prazo if tipo_demissao == "antecipada_empregado" else 0.0
    # Safra (Lei 5.889/73, art. 14): 1/12 do salário por mês de serviço ou fração > 14 dias
    valor_safra = 0.0
    if indenizacao_safra and tipo_demissao == "termino_contrato":
        try:
            from dateutil.relativedelta import relativedelta as _rd_s
            _d = _rd_s(demissao + _td(days=1), admissao)
            meses_safra = _d.years * 12 + _d.months + (1 if _d.days > 14 else 0)
        except ImportError:
            meses_safra = ((demissao - admissao).days + 1 + 15) // 30
        valor_safra = round(salario_base / 12 * meses_safra, 2)

    # — FGTS e multa —
    # ✅ FIX: // 365 subestimava anos em anos bissextos — mesmo padrão corrigido
    # em calcular_aviso_previo. anos_completos só é exibido aqui como informação;
    # a multa FGTS é calculada sobre fgts_acumulado (passado pelo chamador).
    try:
        from dateutil.relativedelta import relativedelta as _rd
        anos_completos = _rd(demissao, admissao).years
    except ImportError:
        anos_completos = (demissao - admissao).days // 365
    # — Banco de horas —
    valor_banco_horas = 0.0
    if saldo_banco_horas != 0:
        valor_hora = calcular_valor_hora(salario_base)
        valor_banco_horas = round(saldo_banco_horas * valor_hora, 2)  # negativo = desconto
    # Horas do banco pagas na rescisão são horas extras: salário para INSS, IRRF e FGTS
    horas_pagas = max(0.0, valor_banco_horas)

    # FGTS do mês rescisório: 8% de saldo de salário, horas, 13º e aviso indenizado
    # (Súmula 305 TST). Férias indenizadas e indenizações não entram.
    fgts_mes = round((saldo_salario + horas_pagas + decimo_terceiro_prop + aviso_valor) * FGTS_ALIQUOTA, 2)
    # ✅ Garantir que FGTS acumulado nunca seja negativo para o cálculo de multa
    fgts_acumulado = max(0.0, fgts_acumulado)
    # Multa FGTS
    multa_fgts = 0.0
    if tipo_demissao in ("sem_justa_causa", "antecipada_empregador"):
        multa_fgts = round(fgts_acumulado * 0.40, 2)
    elif tipo_demissao == "acordo":
        multa_fgts = round(fgts_acumulado * 0.20, 2)
    elif tipo_demissao == "culpa_reciproca":
        multa_fgts = round(fgts_acumulado * 0.20, 2)

    # ✅ FIX: label dinâmico — "40%" só aparece quando a alíquota real é 40%.
    # Antes, o label era fixo "Multa FGTS (40%)" mesmo nos casos de acordo mútuo
    # (Lei 13.467/2017) e culpa recíproca (CLT art. 484), onde a alíquota legal é 20%.
    # O termo de rescisão e o holerite mostravam percentual incorreto ao trabalhador.
    if tipo_demissao in ("sem_justa_causa", "antecipada_empregador"):
        _label_multa = "Multa FGTS (40% — Lei 8.036/90)"
    elif tipo_demissao in ("acordo", "culpa_reciproca"):
        _label_multa = "Multa FGTS (20% — Lei 13.467/2017 / CLT art. 484)"
    else:
        _label_multa = "Multa FGTS"

    # — Define quais verbas são devidas por tipo —
    verbas = _verbas_por_tipo(tipo_demissao)

    # — Totais —
    total_bruto = 0.0
    detalhes = []

    def _add(descricao: str, valor: float, condicao: bool = True):
        nonlocal total_bruto
        if condicao and valor != 0:
            total_bruto += valor
            detalhes.append({"verba": descricao, "valor": round(valor, 2)})

    _add("Saldo de Salário",           saldo_salario)
    _add("13º Salário Proporcional",   decimo_terceiro_prop,   verbas["decimo_prop"])
    _add("Férias Proporcionais (+1/3)",ferias_prop,            verbas["ferias_prop"])
    _add("Férias Vencidas (+1/3)",     ferias_venc,            verbas["ferias_venc"] and ferias_venc > 0)
    _add("Férias Vencidas em Dobro (+1/3) — CLT art. 137", ferias_venc_dobro,
         verbas["ferias_venc"] and ferias_venc_dobro > 0)
    _add("Aviso Prévio Indenizado" if aviso_modo != "trabalhado"
         else f"Aviso Prévio Indenizado (acréscimo de {dias_indenizados} dias — Lei 12.506/2011)",
         aviso_valor,            verbas["aviso_ind"])
    _add("Indenização — CLT art. 479 (metade dos dias que faltavam do contrato)", indenizacao_479)
    _add("Indenização de safra — Lei 5.889/73, art. 14", valor_safra)
    _add("Banco de Horas",             valor_banco_horas,      valor_banco_horas != 0)
    _add("FGTS do mês",                fgts_mes,               verbas["fgts_mes"])
    _add(f"{_label_multa}",            multa_fgts,             multa_fgts > 0)

    # INSS do 13º é apurado em separado do salário (Lei 8.212/91 art. 28 §7º);
    # aviso indenizado, férias indenizadas e indenizações não têm incidência.
    inss_saldo = calcular_inss(saldo_salario + horas_pagas)
    inss_13 = calcular_inss(decimo_terceiro_prop)
    inss_rescisao = round(inss_saldo + inss_13, 2)

    # IRRF: tributam o saldo de salário (com as horas do banco) e, em separado, o 13º
    # (tributação exclusiva — RIR/2018 art. 700). São ISENTOS: o aviso prévio indenizado
    # e as indenizações por rescisão até o limite da lei trabalhista (Lei 7.713/88,
    # art. 6º, V), as férias indenizadas + 1/3 e a multa do FGTS.
    _base_irrf_rescisao = saldo_salario + horas_pagas

    irrf_rescisao = calcular_irrf(
        max(0.0, _base_irrf_rescisao),
        deducao_inss=inss_saldo,
    )
    irrf_13 = calcular_irrf(decimo_terceiro_prop, deducao_inss=inss_13)["irrf"]
    irrf_total = round(irrf_rescisao["irrf"] + irrf_13, 2)

    # Descontos que não são tributos (saem no TRCT abaixo do INSS/IRRF)
    descontos = [{"desconto": rot, "valor": round(val, 2)} for rot, val in (
        ("Aviso prévio não cumprido — CLT art. 487, §2º", desconto_aviso),
        ("Indenização ao empregador — CLT art. 480", desconto_480),
        ("Adiantamento do 13º (1ª parcela já paga)", adiantamento_13),
        ("Vales e adiantamentos do mês", outros_descontos),
    ) if val > 0]
    total_descontos = round(sum(d["valor"] for d in descontos), 2)

    # FGTS não entra no líquido pago ao funcionário (vai para conta FGTS separada)
    # Multa rescisória também é depositada na conta FGTS (GRRF), não paga no TRCT.
    total_sem_fgts = round(total_bruto - fgts_mes, 2) if verbas["fgts_mes"] else total_bruto
    total_sem_fgts = round(total_sem_fgts - multa_fgts, 2)
    total_liquido = round(total_sem_fgts - inss_rescisao - irrf_total - total_descontos, 2)

    anos, meses_r, _ = _anos_meses_dias(admissao, demissao)
    tempo_casa = f"{anos} ano(s) e {meses_r} mês(es)"

    return {
        "tipo_demissao":        tipo_demissao,
        "admissao":             admissao,
        "demissao":             demissao,
        "tempo_casa":           tempo_casa,
        "anos_completos":       anos_completos,
        "salario_base":         salario_base,
        "saldo_salario":        saldo_salario,
        "decimo_terceiro_prop": decimo_terceiro_prop,
        "ferias_prop":          ferias_prop,
        "ferias_venc":          ferias_venc,
        "ferias_venc_dobro":    ferias_venc_dobro,
        "periodos_vencidos":    n_vencidos,
        "periodos_em_dobro":    n_dobro,
        "aviso_valor":          aviso_valor,
        "aviso_modo":           aviso_modo,
        "valor_banco_horas":    valor_banco_horas,
        "indenizacao_479":      indenizacao_479,
        "indenizacao_safra":    valor_safra,
        "data_fim_contrato":    data_fim_contrato,
        "fgts_mes":             fgts_mes,
        "multa_fgts":           multa_fgts,
        "total_bruto":          round(total_bruto, 2),
        "inss_rescisao":        inss_rescisao,
        "irrf_rescisao":        irrf_total,
        "irrf_rescisao_detalhes": irrf_rescisao,
        "descontos":            descontos,
        "total_descontos":      total_descontos,
        "total_liquido":        total_liquido,
        "detalhes":             detalhes,
        "aviso_previo":         dados_av,
        "data_projetada":       data_projetada,
        # CLT art. 477, §6º: pagar em até 10 dias do término do contrato
        "prazo_pagamento":      demissao + _td(days=10),
    }


_TIPOS_DEMISSAO = {
    "sem_justa_causa":  "Sem Justa Causa (empresa demite)",
    "justa_causa":      "Justa Causa (falta grave do empregado)",
    "pedido_demissao":  "Pedido de Demissão (funcionário pede)",
    "acordo":           "Acordo Mútuo — Lei 13.467/2017",
    "culpa_reciproca":  "Culpa Recíproca — CLT art. 484",
    "termino_contrato": "Término do Contrato a Prazo (experiência, determinado, safra)",
    "antecipada_empregador": "Rescisão Antecipada pelo Empregador — CLT art. 479",
    "antecipada_empregado":  "Rescisão Antecipada pelo Empregado — CLT art. 480",
}

# Como o aviso prévio é dado, por tipo de desligamento (o primeiro é o padrão)
_AVISO_MODOS = {
    "sem_justa_causa": ("indenizado", "trabalhado"),
    "pedido_demissao": ("cumprido", "dispensado", "nao_cumprido"),
}

AVISO_MODOS_ROTULOS = {
    "indenizado":   "Indenizado (a empresa paga e o funcionário não trabalha)",
    "trabalhado":   "Trabalhado (cumpre 30 dias; o acréscimo da Lei 12.506 é indenizado)",
    "cumprido":     "Cumprido (o funcionário trabalha os 30 dias)",
    "dispensado":   "Dispensado pela empresa (sem desconto)",
    "nao_cumprido": "Não cumprido (desconta 30 dias — CLT art. 487, §2º)",
}


def descricao_aviso(r: dict) -> str:
    """Como o aviso prévio ficou nesta rescisão, em uma linha (TRCT, tela, histórico)."""
    tipo = r.get("tipo_demissao", "")
    av = r.get("aviso_previo") or {}
    modo = r.get("aviso_modo") or av.get("modo") or ""
    total = int(av.get("dias_total", 0) or 0)
    if tipo == "sem_justa_causa":
        if modo == "trabalhado":
            extra = int(av.get("dias_acrescimo", 0) or 0)
            return "Trabalhado - 30 dias" + (f" + {extra} dias indenizados" if extra else "")
        return f"Indenizado - {total} dias"
    if tipo in ("acordo", "culpa_reciproca"):
        return f"Indenizado pela metade - {total // 2} de {total} dias"
    if tipo == "pedido_demissao":
        return {"dispensado": "Dispensado pelo empregador",
                "nao_cumprido": "Não cumprido - 30 dias descontados"}.get(modo, "Cumprido pelo empregado - 30 dias")
    return "Não se aplica"


def _verbas_por_tipo(tipo: str) -> dict:
    """Retorna flags de quais verbas são devidas por tipo de demissão."""
    base = {
        "decimo_prop": True,
        "ferias_prop": True,
        "ferias_venc": True,
        "aviso_ind":   False,
        "fgts_mes":    True,
    }
    if tipo == "sem_justa_causa":
        base["aviso_ind"] = True
    elif tipo == "justa_causa":
        base["ferias_prop"] = False
        base["ferias_venc"] = True   # férias vencidas sempre devidas
        base["decimo_prop"] = False
    elif tipo == "acordo":
        base["aviso_ind"] = True     # mas só metade do aviso (calculado acima)
    elif tipo == "culpa_reciproca":
        base["aviso_ind"] = True     # 50% do aviso indenizado — CLT art. 484
    return base


# ─────────────────────────────────────────────────────────────────────────────
# 0.5  IRRF — IMPOSTO DE RENDA RETIDO NA FONTE
# ─────────────────────────────────────────────────────────────────────────────

def _carregar_tabela_irrf() -> tuple[list, float]:
    """Lê faixas de IRRF e dedução por dependente de tabelas_legais.json."""
    try:
        _tab = _tabelas_vigentes()
        faixas = [
            (f["teto"], f["aliquota"], f["deducao"])
            for f in _tab["irrf"]["faixas"]
        ]
        deducao_dep = _tab["irrf"].get("deducao_por_dependente", 189.59)
        return faixas, deducao_dep
    except Exception:
        # Fallback — tabela progressiva vigente desde 05/2025 (Lei 15.191/2025), mantida em 2026
        return [
            (2_428.80, 0.000,  0.00),
            (2_826.65, 0.075, 182.16),
            (3_751.05, 0.150, 394.16),
            (4_664.68, 0.225, 675.49),
            (99_999.99, 0.275, 908.73),
        ], 189.59


_FAIXAS_IRRF, _DEDUCAO_DEPENDENTE_IRRF = _carregar_tabela_irrf()


def _carregar_desconto_simplificado() -> float:
    """Desconto simplificado mensal do IRRF (25% da faixa de isenção: R$ 607,20 desde 05/2025)."""
    try:
        return float(_tabelas_vigentes()["irrf"].get("desconto_simplificado", 607.20))
    except Exception:
        return 607.20


_DESCONTO_SIMPLIFICADO_IRRF = _carregar_desconto_simplificado()


def recarregar_tabelas() -> None:
    """Relê INSS/IRRF depois que as tabelas são salvas (sem reiniciar o sistema)."""
    global _FAIXAS_INSS, _TETO_INSS, _FAIXAS_IRRF, _DEDUCAO_DEPENDENTE_IRRF, _DESCONTO_SIMPLIFICADO_IRRF
    _FAIXAS_INSS, _TETO_INSS = _carregar_tabela_inss()
    _FAIXAS_IRRF, _DEDUCAO_DEPENDENTE_IRRF = _carregar_tabela_irrf()
    _DESCONTO_SIMPLIFICADO_IRRF = _carregar_desconto_simplificado()

# Redutor Lei 15.270/2025 — vigência a partir de 01/01/2026
# Aplicado APÓS o cálculo tradicional, sobre o rendimento bruto mensal (base_calculo).
# Fonte: Lei nº 15.270/2025, art. 3º-A inserido na Lei nº 9.250/1995.
#
#   rendimento_bruto ≤ R$5.000,00  → redutor = total do IRRF (isenção efetiva)
#   R$5.000,01 a R$7.350,00        → redutor = 978,62 − 0,133145 × rendimento_bruto
#   rendimento_bruto > R$7.350,00  → sem redutor (tabela tradicional integral)
#
_IRRF_REDUTOR_TETO_ISENCAO  = 5_000.00   # ≤ R$5.000 → isento
_IRRF_REDUTOR_TETO_PARCIAL  = 7_350.00   # > R$7.350 → sem redutor
_IRRF_REDUTOR_CONSTANTE     = 978.62     # constante da fórmula linear
_IRRF_REDUTOR_COEFICIENTE   = 0.133145   # coeficiente da fórmula linear
_IRRF_REDUTOR_MAX           = 312.89     # redutor máximo (@ R$5.000 bruto)


def calcular_irrf(
    base_calculo: float,
    dependentes: int = 0,
    deducao_inss: float = 0.0,
    outras_deducoes: float = 0.0,
) -> dict:
    """
    Calcula IRRF pelo regime progressivo (tabela 2026 de tabelas_legais.json).

    Base de cálculo = base_calculo − maior entre (deducao_inss + dependentes × dedução +
    outras_deducoes) e o desconto simplificado mensal (R$ 607,20).

    Tabela progressiva 2026 (Lei 15.191/2025, mantida pela Lei 15.270/2025):
      Até R$ 2.428,80            → isento
      R$ 2.428,81 – R$ 2.826,65 →  7,5% (− R$ 182,16)
      R$ 2.826,66 – R$ 3.751,05 → 15,0% (− R$ 394,16)
      R$ 3.751,06 – R$ 4.664,68 → 22,5% (− R$ 675,49)
      Acima de R$ 4.664,68       → 27,5% (− R$ 908,73)

    Redutor Lei 15.270/2025 (aplicado APÓS tabela, sobre rendimento_bruto):
      ≤ R$ 5.000,00              → isenção total (IRRF = 0)
      R$ 5.000,01 – R$ 7.350,00 → redução parcial (978,62 − 0,133145 × bruto)
      > R$ 7.350,00              → sem redutor (tabela tradicional integral)

    Args:
        base_calculo:    salário bruto ou verba tributável
        dependentes:     número de dependentes declarados
        deducao_inss:    INSS já retido (dedutível da base IRRF)
        outras_deducoes: pensão alimentícia judicial, previdência privada, etc.

    Returns:
        dict com base_tributavel, aliquota_efetiva, irrf e detalhamento
    """
    deducao_dep_total = round(dependentes * _DEDUCAO_DEPENDENTE_IRRF, 2)
    # Desconto simplificado mensal: substitui INSS + dependentes + pensão etc.
    # quando é maior que a soma delas (a fonte usa o mais vantajoso ao trabalhador).
    deducoes_legais = deducao_inss + deducao_dep_total + outras_deducoes
    desconto_simplificado = (_DESCONTO_SIMPLIFICADO_IRRF
                             if _DESCONTO_SIMPLIFICADO_IRRF > deducoes_legais else 0.0)
    base_tributavel = round(
        max(0.0, base_calculo - max(deducoes_legais, desconto_simplificado)), 2
    )

    irrf = 0.0
    aliquota = 0.0
    deducao_tabela = 0.0

    for teto, aliq, ded in _FAIXAS_IRRF:
        if base_tributavel <= teto:
            aliquota = aliq
            deducao_tabela = ded
            irrf = max(0.0, round(base_tributavel * aliq - ded, 2))
            break

    aliquota_efetiva = round((irrf / base_tributavel * 100) if base_tributavel > 0 else 0.0, 2)

    # ── Redutor Lei 15.270/2025 (vigência 01/01/2026) ──────────────────────────
    # O redutor é calculado sobre o RENDIMENTO BRUTO (base_calculo), não sobre
    # a base tributável. Ele reduz ou zera o IRRF apurado pela tabela tradicional.
    redutor_lei15270 = 0.0
    if base_calculo <= _IRRF_REDUTOR_TETO_ISENCAO:
        # Isenção total: redutor = IRRF calculado (zera o imposto)
        redutor_lei15270 = irrf
    elif base_calculo <= _IRRF_REDUTOR_TETO_PARCIAL:
        # Redução parcial: fórmula linear decrescente de R$312,89 → R$0
        redutor_formula = round(
            _IRRF_REDUTOR_CONSTANTE - _IRRF_REDUTOR_COEFICIENTE * base_calculo, 2
        )
        # Limitado ao IRRF calculado (não gera crédito)
        redutor_lei15270 = min(irrf, max(0.0, redutor_formula))

    irrf_final = max(0.0, round(irrf - redutor_lei15270, 2))
    aliquota_efetiva_final = round(
        (irrf_final / base_tributavel * 100) if base_tributavel > 0 else 0.0, 2
    )

    return {
        "base_calculo":        base_calculo,
        "deducao_inss":        deducao_inss,
        "deducao_dependentes": deducao_dep_total,
        "outras_deducoes":     outras_deducoes,
        "desconto_simplificado": desconto_simplificado,  # 0.0 quando valem as deduções legais
        "base_tributavel":     base_tributavel,
        "aliquota":            aliquota,
        "deducao_tabela":      deducao_tabela,
        "irrf":                irrf_final,
        "irrf_sem_redutor":    irrf,       # IRRF pela tabela tradicional (antes do redutor)
        "redutor_lei15270":    redutor_lei15270,
        "aliquota_efetiva":    aliquota_efetiva_final,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 5. PROVISÕES MENSAIS (DRE / Contabilidade)
# ─────────────────────────────────────────────────────────────────────────────

def calcular_provisoes_mensais(
    salario_base: float,
    meses_trabalhados: int = 0,
) -> dict:
    """
    Calcula as provisões mensais obrigatórias para DRE/contabilidade.

    Provisões = valores que a empresa deve reservar todo mês
    para honrar obrigações trabalhistas futuras.

    Args:
        salario_base:      Salário base mensal do funcionário.
        meses_trabalhados: Tempo de casa em meses (usado para estimar o saldo
                           acumulado de FGTS e calcular a provisão de multa de
                           forma mais precisa). Padrão 0 → usa estimativa de 1 mês.
    """
    salario_base = float(salario_base or 0.0)
    # ✅ Validação: salário negativo retornaria provisões negativas sem sentido
    if salario_base < 0:
        raise ValueError(f"Salário base não pode ser negativo: {salario_base}")

    valor_hora = calcular_valor_hora(salario_base)
    provisao_13 = round(salario_base / 12, 2)
    # 1/3 sobre o 13º
    provisao_13_terco = round(provisao_13 / 3, 2)

    # Férias: 1/12 por mês (2,5 dias/mês)
    provisao_ferias = round(salario_base / 12, 2)
    # 1/3 constitucional sobre férias
    provisao_ferias_terco = round(provisao_ferias / 3, 2)

    # FGTS: 8% do salário mensal
    provisao_fgts = round(salario_base * FGTS_ALIQUOTA, 2)

    # ✅ FIX: Multa FGTS provisionada mensalmente sobre o saldo ACUMULADO estimado,
    # não apenas sobre o FGTS do mês corrente.
    # Lógica: saldo_fgts_acumulado ≈ fgts_mes × max(meses_trabalhados, 1)
    # provisao_mensal = multa_total_estimada / max(meses_trabalhados, 1)
    # = (saldo_acumulado × 40%) / meses = fgts_mes × 40%  (resultado idêntico)
    # MAS quando meses_trabalhados > 0 o saldo cresce, então a provisão mensal
    # deve crescer proporcionalmente: provisao = fgts_mes * meses * 0.40 / meses = fgts_mes * 0.40
    # O valor unitário por mês é sempre fgts_mes * 0.40, porém o passivo TOTAL estimado
    # é fgts_mes * meses_trabalhados * 0.40 — exposto abaixo para transparência contábil.
    _meses_ref = max(meses_trabalhados, 1)
    fgts_saldo_estimado = round(provisao_fgts * _meses_ref, 2)
    provisao_multa_fgts = round(provisao_fgts * 0.40, 2)          # provisão mensal (fluxo)
    passivo_multa_fgts  = round(fgts_saldo_estimado * 0.40, 2)    # passivo total acumulado

    # INSS patronal + RAT + terceiros conforme o regime da empresa (Configurações)
    _enc = encargos_patronais()
    provisao_inss_patronal = round(salario_base * _enc["patronal"], 2)
    provisao_rat_terceiros = round(salario_base * (_enc["rat"] + _enc["terceiros"]), 2)

    total_encargos = round(
        provisao_13 + provisao_13_terco +
        provisao_ferias + provisao_ferias_terco +
        provisao_fgts + provisao_multa_fgts +
        provisao_inss_patronal + provisao_rat_terceiros,
        2
    )
    custo_total_mensal = round(salario_base + total_encargos, 2)
    percentual_encargos = round((total_encargos / salario_base * 100) if salario_base > 0 else 0, 1)

    return {
        "salario_base":            salario_base,
        "provisao_13":             provisao_13,
        "provisao_13_terco":       provisao_13_terco,
        "provisao_ferias":         provisao_ferias,
        "provisao_ferias_terco":   provisao_ferias_terco,
        "provisao_fgts":           provisao_fgts,
        "provisao_multa_fgts":     provisao_multa_fgts,
        "fgts_saldo_estimado":     fgts_saldo_estimado,
        "passivo_multa_fgts":      passivo_multa_fgts,
        "provisao_inss_patronal":  provisao_inss_patronal,
        "provisao_rat_terceiros":  provisao_rat_terceiros,
        "total_encargos":          total_encargos,
        "custo_total_mensal":      custo_total_mensal,
        "percentual_encargos":     percentual_encargos,
        "valor_hora":              round(valor_hora, 2),
    }


# ─────────────────────────────────────────────────────────────────────────────
# PDF — TERMO DE RESCISÃO / RELATÓRIO
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# HELPER: sanitiza texto para fontes Latin-1 do fpdf2
