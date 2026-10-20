# -*- coding: utf-8 -*-
"""
utils/calculos_pagamento.py
============================
Cálculos financeiros de pagamento — extraído de calculos.py.

Cobre: valor da hora, extras 50%/100%, DSR, adicional noturno,
pagamento mensal consolidado e distribuição de extras por dia.

Nenhuma dependência de Streamlit.
"""

from __future__ import annotations

import calendar
import logging
from datetime import datetime, timedelta, date, time
from typing import Dict, List, Optional

import pandas as pd

logger = logging.getLogger(__name__)

# ── Constantes (fonte única: config.py) ──────────────────────────────────────
try:
    from config import Config as _Cfg
    JORNADA_PADRAO:       float = _Cfg.schedule.HORAS_DIA_PADRAO
    JORNADA_MENSAL:       float = _Cfg.schedule.HORAS_MES_PADRAO
    MULTIPLICADOR_50:     float = _Cfg.finance.PERCENTUAL_H1
    MULTIPLICADOR_100:    float = _Cfg.finance.PERCENTUAL_H2_H3
    MULTIPLICADOR_NOTURNO: float = _Cfg.finance.PERCENTUAL_ADICIONAL_NOTURNO
    INICIO_NOTURNO:       time  = _Cfg.schedule.INICIO_NOTURNO
    FIM_NOTURNO:          time  = _Cfg.schedule.FIM_NOTURNO
except Exception:
    JORNADA_PADRAO        = 8.0
    JORNADA_MENSAL        = 220.0
    MULTIPLICADOR_50      = 1.5
    MULTIPLICADOR_100     = 2.0
    MULTIPLICADOR_NOTURNO = 0.2
    INICIO_NOTURNO        = time(22, 0)
    FIM_NOTURNO           = time(5, 0)

# ── Regra do adicional noturno (configuração da empresa, chave "regra_noturno") ──
# Rural: Lei 5.889/73 art. 7º — lavoura 21h–5h, pecuária 20h–4h, adicional 25%,
# sem hora reduzida. Urbana: CLT art. 73 — 22h–5h, 20%.
REGRAS_NOTURNO: Dict[str, tuple] = {
    "rural_lavoura":  (time(21, 0), time(5, 0), 0.25),
    "rural_pecuaria": (time(20, 0), time(4, 0), 0.25),
    "urbana":         (INICIO_NOTURNO, FIM_NOTURNO, MULTIPLICADOR_NOTURNO),
}
REGRA_NOTURNO_PADRAO = "rural_lavoura"


def regra_noturno() -> tuple:
    """(início, fim, percentual) do adicional noturno conforme a configuração da empresa."""
    try:
        try:
            from utils.db_config import get_configuracao
        except ImportError:
            from db_config import get_configuracao
        chave = get_configuracao("regra_noturno", REGRA_NOTURNO_PADRAO)
    except Exception:
        chave = REGRA_NOTURNO_PADRAO
    return REGRAS_NOTURNO.get(chave, REGRAS_NOTURNO[REGRA_NOTURNO_PADRAO])


# ─────────────────────────────────────────────────────────────────────────────
# VALOR DA HORA
# ─────────────────────────────────────────────────────────────────────────────

def calcular_valor_hora(
    salario_base: float,
    jornada_mensal: float = JORNADA_MENSAL,
) -> float:
    """Calcula o valor da hora base do funcionário."""
    try:
        sal = float(salario_base)
        if sal <= 0 or jornada_mensal <= 0:
            return 0.0
        return sal / jornada_mensal
    except (ValueError, TypeError):
        logger.warning("calcular_valor_hora: entrada inválida salario_base=%s", salario_base)
        return 0.0


# ─────────────────────────────────────────────────────────────────────────────
# PAGAMENTO DE HORAS (valores financeiros por tipo)
# ─────────────────────────────────────────────────────────────────────────────

def calcular_pagamento_horas(
    horas_normais: float,
    horas_extra_50: float,
    horas_extra_100: float,
    horas_noturno: float,
    salario_base: float,
) -> Dict[str, float]:
    """Calcula valores financeiros de todas as horas trabalhadas."""
    vh = calcular_valor_hora(salario_base)
    v_normal   = horas_normais   * vh
    v_extra_50 = horas_extra_50  * vh * MULTIPLICADOR_50
    v_extra_100= horas_extra_100 * vh * MULTIPLICADOR_100
    v_noturno  = horas_noturno   * vh * regra_noturno()[2]
    total_extras= v_extra_50 + v_extra_100
    return {
        "valor_hora":      round(vh,            2),
        "valor_normal":    round(v_normal,       2),
        "valor_extra_50":  round(v_extra_50,     2),
        "valor_extra_100": round(v_extra_100,    2),
        "valor_noturno":   round(v_noturno,      2),
        "total_extras":    round(total_extras,   2),
        "total_geral":     round(v_normal + total_extras + v_noturno, 2),
        "total_bruto":     round(salario_base + total_extras + v_noturno, 2),
    }


def calcular_pago_final(
    salario_base: float,
    total_h_extra_50: float,
    total_h_extra_100: float,
) -> float:
    """Calcula o valor total de pagamento de extras (alias de compatibilidade)."""
    vh = calcular_valor_hora(salario_base)
    return round(
        total_h_extra_50  * vh * MULTIPLICADOR_50 +
        total_h_extra_100 * vh * MULTIPLICADOR_100,
        2,
    )

# Alias retroativo
calcular_fechamento_financeiro = calcular_pago_final


# ─────────────────────────────────────────────────────────────────────────────
# ADICIONAL NOTURNO
# ─────────────────────────────────────────────────────────────────────────────

def calcular_adicional_noturno(
    h_entrada: time,
    h_saida: time,
    data: date,
) -> float:
    """Calcula horas de adicional noturno na janela de regra_noturno()
    (rural lavoura 21h–5h por padrão; urbana 22h–5h).

    ✅ FIX BUG: a versão anterior calculava apenas a janela noturna do próprio
    dia (22h de `data` → 05h de `data+1`). Turnos que começam após meia-noite
    (ex: 00:00–05:00) já estão dentro do período noturno, mas o
    `max(dt_ent=00:00, not_inicio=22:00)` resultava em `not_inicio=22:00` →
    `efetivo_fim(05:00) < efetivo_ini(22:00)` → retornava 0 horas.

    Correção: verifica sobreposição com AMBAS as janelas noturnas adjacentes:
      - Janela do dia anterior: 22:00(data−1) → 05:00(data)   — cobre 00h–05h
      - Janela do próprio dia:  22:00(data)   → 05:00(data+1) — cobre 22h–24h+
    """
    if h_entrada is None or h_saida is None:
        return 0.0

    dt_ent = datetime.combine(data, h_entrada)
    dt_sai = datetime.combine(data, h_saida)
    if dt_sai <= dt_ent:
        dt_sai += timedelta(days=1)

    inicio_not, fim_not, _ = regra_noturno()
    total = 0.0
    for d_janela in (data - timedelta(days=1), data):
        j_ini = datetime.combine(d_janela, inicio_not)
        j_fim = datetime.combine(d_janela + timedelta(days=1), fim_not)
        eff_ini = max(dt_ent, j_ini)
        eff_fim = min(dt_sai, j_fim)
        if eff_fim > eff_ini:
            total += (eff_fim - eff_ini).total_seconds() / 3600

    return round(total, 2)


# ─────────────────────────────────────────────────────────────────────────────
# DSR — DESCANSO SEMANAL REMUNERADO (CLT art. 7º + Súmula 172 TST)
# ─────────────────────────────────────────────────────────────────────────────

def _dias_descanso_mes(ano: int, mes: int) -> int:
    """Domingos + feriados (fora de domingo) do mês."""
    try:
        try:
            from utils.calculos import obter_feriados
        except ImportError:
            from calculos import obter_feriados
        feriados = obter_feriados()
    except Exception:
        feriados = {}
    n_dias = calendar.monthrange(ano, mes)[1]
    total = 0
    for d in range(1, n_dias + 1):
        dia = date(ano, mes, d)
        if dia.weekday() == 6 or dia in feriados:
            total += 1
    return total


def calcular_dsr_mensal(
    df_ponto: pd.DataFrame,
    salario_base: float,
) -> Dict[str, object]:
    """Calcula o DSR sobre horas extras (Lei 605/49 art. 7º + Súmula 172 TST).

    DSR do mês = valor das extras do mês (já com 50%/100%)
                 ÷ dias úteis do mês × domingos e feriados do mês.
    Dias úteis = dias do mês − domingos − feriados (sábado conta como útil).
    Registros de meses diferentes são calculados mês a mês e somados.
    """
    resultado_vazio = {
        "valor_dsr": 0.0,
        "semanas_com_extra": 0,
        "detalhe_semanas": [],
    }
    if df_ponto is None or df_ponto.empty:
        return resultado_vazio
    if "data" not in df_ponto.columns:
        return resultado_vazio

    vh = calcular_valor_hora(salario_base)
    df = df_ponto.copy()
    df["_data"] = pd.to_datetime(df["data"], errors="coerce")
    df = df.dropna(subset=["_data"])
    if df.empty:
        return resultado_vazio

    # df.get() retorna 0 (int) quando a coluna não existe — precisamos de Series
    _col_50  = df["extra_50"]  if "extra_50"  in df.columns else pd.Series(0.0, index=df.index)
    _col_100 = df["extra_100"] if "extra_100" in df.columns else pd.Series(0.0, index=df.index)
    df["_h50"]  = pd.to_numeric(_col_50,  errors="coerce").fillna(0)
    df["_h100"] = pd.to_numeric(_col_100, errors="coerce").fillna(0)
    df["_valor_extras"] = (df["_h50"] * MULTIPLICADOR_50 + df["_h100"] * MULTIPLICADOR_100) * vh
    df["_semana"] = df["_data"].dt.isocalendar().week.astype(int)

    total_dsr = 0.0
    detalhe_semanas: list = []
    for (ano_m, mes_m), grp_mes in df.groupby([df["_data"].dt.year, df["_data"].dt.month]):
        descanso = _dias_descanso_mes(int(ano_m), int(mes_m))
        uteis = calendar.monthrange(int(ano_m), int(mes_m))[1] - descanso
        if uteis <= 0:
            continue
        fator = descanso / uteis
        for sem_s, grp in grp_mes.groupby("_semana"):
            valor_extras = float(grp["_valor_extras"].sum())
            if valor_extras <= 0:
                continue
            dsr_sem = valor_extras * fator
            total_dsr += dsr_sem
            detalhe_semanas.append({
                "semana": int(sem_s),
                "h_extra_50": round(float(grp["_h50"].sum()), 2),
                "h_extra_100": round(float(grp["_h100"].sum()), 2),
                "valor_extras": round(valor_extras, 2),
                "valor_dsr": round(dsr_sem, 2),
            })

    return {
        "valor_dsr":        round(total_dsr, 2),
        "semanas_com_extra": len(detalhe_semanas),
        "detalhe_semanas":  detalhe_semanas,
    }


# ─────────────────────────────────────────────────────────────────────────────
# PAGAMENTO MENSAL CONSOLIDADO
# ─────────────────────────────────────────────────────────────────────────────

def calcular_pagamento(df_ponto: pd.DataFrame, salario_base: float) -> Dict:
    """Calcula totais de pagamento a partir de DataFrame de registros mensais."""
    _vazio = {
        "valor_hora": 0.0, "total_horas_normais": 0.0,
        "total_horas_extra_50": 0.0, "total_horas_extra_100": 0.0,
        "total_horas_noturno": 0.0, "total_horas_extras": 0.0,
        "total_50": 0.0, "total_100": 0.0, "total_adic_noturno": 0.0,
        "total_extras": 0.0, "dias_ferias": 0, "valor_um_terco": 0.0,
        "valor_dsr": 0.0, "dsr_semanas_com_extra": 0, "dsr_detalhe_semanas": [],
        "salario_bruto": float(salario_base), "vazio": True,
    }
    if df_ponto.empty:
        return _vazio

    # Férias detectadas em 'entrada' ou 'observacao'
    mask_ent = (
        df_ponto["entrada"].astype(str).str.contains(r"F[ÉE]RIAS", case=False, na=False, regex=True)
        if "entrada" in df_ponto.columns else pd.Series([False] * len(df_ponto))
    )
    mask_obs = (
        df_ponto["observacao"].astype(str).str.contains(r"F[ÉE]RIAS", case=False, na=False, regex=True)
        if "observacao" in df_ponto.columns else pd.Series([False] * len(df_ponto))
    )
    dias_ferias = int(df_ponto[mask_ent | mask_obs].shape[0])
    valor_um_terco = (salario_base / 30) * dias_ferias * (1 / 3)

    def _soma(col: str) -> float:
        return pd.to_numeric(pd.Series(df_ponto.get(col)), errors="coerce").fillna(0).sum()

    t_normal  = _soma("normal")
    t_50      = _soma("extra_50")
    t_100     = _soma("extra_100")
    t_noturno = _soma("adicional_noturno")

    res      = calcular_pagamento_horas(t_normal, t_50, t_100, t_noturno, salario_base)
    dsr_info = calcular_dsr_mensal(df_ponto, salario_base)
    valor_dsr= dsr_info["valor_dsr"]

    res.update({
        "total_horas_normais":   round(t_normal, 2),
        "total_horas_extra_50":  round(t_50, 2),
        "total_horas_extra_100": round(t_100, 2),
        "total_horas_noturno":   round(t_noturno, 2),
        "total_horas_extras":    round(t_50 + t_100, 2),
        "total_50":              res["valor_extra_50"],
        "total_100":             res["valor_extra_100"],
        "total_adic_noturno":    res["valor_noturno"],
        "total_extras":          res["total_extras"],
        "dias_ferias":           dias_ferias,
        "valor_um_terco":        round(valor_um_terco, 2),
        "valor_dsr":             valor_dsr,
        "dsr_semanas_com_extra": dsr_info["semanas_com_extra"],
        "dsr_detalhe_semanas":   dsr_info["detalhe_semanas"],
        "salario_bruto": round(
            res["total_bruto"]
            + (valor_um_terco if dias_ferias > 0 else 0.0)
            + valor_dsr,
            2,
        ),
    })
    return res


# ─────────────────────────────────────────────────────────────────────────────
# DISTRIBUIÇÃO DE EXTRAS
# ─────────────────────────────────────────────────────────────────────────────

def calcular_distribuicao_extras(
    total_extra_mensal: float,
    dias_trabalhados: List[Dict],
) -> List[Dict]:
    """Distribui horas extras mensais proporcionalmente entre os dias trabalhados."""
    import copy
    dias_trabalhados = copy.deepcopy(dias_trabalhados)
    disponiveis = [d for d in dias_trabalhados if d.get("observacao") == "Trabalho"]

    if not disponiveis or total_extra_mensal <= 0:
        return dias_trabalhados

    total_base = sum(float(d.get("total_horas", 0.0)) for d in disponiveis)
    restante   = total_extra_mensal

    for i, dia in enumerate(disponiveis):
        if i == len(disponiveis) - 1:
            quota = restante
        elif total_base > 0:
            quota = round((float(dia.get("total_horas", 0.0)) / total_base) * total_extra_mensal, 2)
            restante -= quota
        else:
            quota = round(total_extra_mensal / len(disponiveis), 2)
            restante -= quota
        dia["extra_50"]    = round(float(dia.get("extra_50",    0.0)) + quota, 2)
        dia["total_horas"] = round(float(dia.get("total_horas", 0.0)) + quota, 2)

    return dias_trabalhados


# ─────────────────────────────────────────────────────────────────────────────
# REGRAS DE PONTO
# ─────────────────────────────────────────────────────────────────────────────

def aplicar_regras_ponto(horas_brutas: float) -> Dict[str, float]:
    """Separa horas brutas em normal e extra conforme JORNADA_PADRAO."""
    return {
        "normal":   min(horas_brutas, JORNADA_PADRAO),
        "extra_50": max(0.0, horas_brutas - JORNADA_PADRAO),
        "total":    horas_brutas,
    }


# ─────────────────────────────────────────────────────────────────────────────
# CÁLCULO DE PAGAMENTO — DIARISTA
# ─────────────────────────────────────────────────────────────────────────────

def calcular_pagamento_diarista(
    df_ponto: "pd.DataFrame",
    valor_dia: float,
) -> Dict:
    """
    Calcula o pagamento mensal de um DIARISTA.

    Regras:
      • salario_base = valor de UM dia de trabalho
      • Total base   = valor_dia × dias_efetivamente_trabalhados
      • Horas extras = calculadas sobre valor_hora = valor_dia / 8h
      • Sem DSR automático, sem férias proporcionais, sem 13º automático
    """
    _zero: Dict = {
        "valor_dia": valor_dia, "dias_trabalhados": 0,
        "total_base": 0.0, "horas_extra_50": 0.0, "horas_extra_100": 0.0,
        "horas_noturno": 0.0, "valor_extras": 0.0, "valor_noturno": 0.0,
        "total_bruto": 0.0,
        "detalhe": "Sem registros no período.", "vazio": True,
        # campos de compatibilidade com calcular_pagamento()
        "valor_hora": 0.0, "total_horas_normais": 0.0, "total_horas_extras": 0.0,
        "total_50": 0.0, "total_100": 0.0, "total_adic_noturno": 0.0,
        "valor_dsr": 0.0, "salario_bruto": 0.0,
    }
    if df_ponto.empty or valor_dia <= 0:
        return _zero

    def _soma(col: str) -> float:
        return pd.to_numeric(pd.Series(df_ponto.get(col)), errors="coerce").fillna(0).sum()

    # Conta apenas dias com entrada registrada (efetivamente trabalhados)
    if "entrada" in df_ponto.columns:
        dias_trab = int(
            df_ponto["entrada"].astype(str).str.strip()
            .apply(lambda v: v not in ("", "nan", "NaN", "None")).sum()
        )
    else:
        dias_trab = len(df_ponto)

    total_base = round(valor_dia * dias_trab, 2)

    JORNADA_DIA = 8.0
    valor_hora  = round(valor_dia / JORNADA_DIA, 4) if JORNADA_DIA > 0 else 0.0

    h50   = round(_soma("extra_50"), 2)
    h100  = round(_soma("extra_100"), 2)
    h_not = round(_soma("adicional_noturno"), 2)

    val_50  = round(h50  * valor_hora * 1.5, 2)
    val_100 = round(h100 * valor_hora * 2.0, 2)
    val_not = round(h_not * valor_hora * regra_noturno()[2], 2)  # antes 20% fixo (urbano)
    extras  = round(val_50 + val_100 + val_not, 2)

    return {
        "valor_dia":        valor_dia,
        "dias_trabalhados": dias_trab,
        "total_base":       total_base,
        "horas_extra_50":   h50,
        "horas_extra_100":  h100,
        "horas_noturno":    h_not,
        "valor_extras":     extras,
        "valor_noturno":    val_not,
        "total_bruto":      round(total_base + extras, 2),
        "detalhe": (
            f"{dias_trab} dia(s) × R$ {valor_dia:.2f} = R$ {total_base:.2f}"
            + (f" + extras R$ {extras:.2f}" if extras > 0 else "")
        ),
        "vazio": dias_trab == 0,
        # campos de compatibilidade
        "valor_hora":           valor_hora,
        "total_horas_normais":  round(_soma("normal"), 2),
        "total_horas_extras":   round(h50 + h100, 2),
        "total_50":             val_50,
        "total_100":            val_100,
        "total_adic_noturno":   val_not,
        "valor_dsr":            0.0,
        "salario_bruto":        round(total_base + extras, 2),
    }
