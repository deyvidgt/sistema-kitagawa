# -*- coding: utf-8 -*-
"""
utils/calculos.py — CORE de cálculos de jornada e escala — Sistema Kitagawa
=============================================================================

Contém:
  • Constantes (JORNADA_PADRAO, MULTIPLICADORES, horário noturno)
  • obter_feriados()            — frozenset de feriados por estado (lru_cache)
  • verificar_dia_escala()      — tipo de dia (H1/H2/H3) por escala/data
  • calcular_horas_trabalhadas() — horas normais, extras, noturno de um registro
  • calcular_detalhes_kitagawa() — detalhamento completo por dia
  • verificar_status_escala()   — status (Trabalho/Folga/Férias/Atestado)

As funções foram divididas em submódulos temáticos.
Re-exportadas aqui para compatibilidade retroativa com qualquer
`from utils.calculos import ...` existente no projeto:

  utils/calculos_pagamento.py  — calcular_pagamento, DSR, noturno, extras
  utils/calculos_validacao.py  — validar_horarios, compliance
  utils/calculos_lote.py       — recalcular_horas_dia, recalcular_mes_lote
  utils/calculos_horas.py      — re-exportações (já existia)
  utils/calculos_escala.py     — re-exportações (já existia)
"""
# ✅ PERF: holidays importado lazily — carrega banco de dados de feriados sob demanda
try:
    import holidays as _holidays_lib
    _HOLIDAYS_OK = True
except ImportError:
    _holidays_lib = None
    _HOLIDAYS_OK = False
import pandas as pd
import logging
from datetime import datetime, time, timedelta, date
from functools import lru_cache  # ✅ SUG 5: cache de feriados
from typing import Dict, List, Tuple, Optional, Any
from utils.db import get_connection

# Logger local
logger = logging.getLogger(__name__)


# =====================================================
# CONFIGURAÇÕES E CONSTANTES
# =====================================================

# Todas as constantes financeiras e de jornada são derivadas de config.Config,
# que é a fonte única de verdade do sistema. Para alterar qualquer valor,
# edite apenas config.py — calculos.py reflete a mudança automaticamente.
#
# O bloco try/except protege contra import circular (calculos ← db ← calculos).
# Em caso de falha, os fallbacks abaixo mantêm os mesmos valores padrão,
# garantindo que o módulo funcione mesmo em contextos isolados (ex: testes).
try:
    from config import Config as _Cfg
    JORNADA_PADRAO:    float = _Cfg.schedule.HORAS_DIA_PADRAO              # 8.0
    JORNADA_MENSAL:    float = _Cfg.schedule.HORAS_MES_PADRAO              # 220.0
    MULTIPLICADOR_50:  float = _Cfg.finance.PERCENTUAL_H1                  # 1.5
    MULTIPLICADOR_100: float = _Cfg.finance.PERCENTUAL_H2_H3               # 2.0
    MULTIPLICADOR_NOTURNO: float = _Cfg.finance.PERCENTUAL_ADICIONAL_NOTURNO  # 0.2
    # ✅ FIX BUG 5: usar Config como fonte única em vez de hardcode duplicado
    INICIO_NOTURNO = _Cfg.schedule.INICIO_NOTURNO   # time(22, 0)
    FIM_NOTURNO    = _Cfg.schedule.FIM_NOTURNO       # time(5, 0)
except Exception:
    JORNADA_PADRAO    = 8.0
    JORNADA_MENSAL    = 220.0
    MULTIPLICADOR_50  = 1.5
    MULTIPLICADOR_100 = 2.0
    MULTIPLICADOR_NOTURNO = 0.2
    INICIO_NOTURNO = time(22, 0)
    FIM_NOTURNO    = time(5, 0)

@lru_cache(maxsize=12)
def obter_feriados(estado: str = "") -> Any:
    """Retorna o calendário de feriados para o estado especificado.

    Se ``estado`` não for informado, usa ``Config.schedule.ESTADO_FERIADOS``
    (fonte única de verdade definida em config.py) em vez de hardcodar "MG".

    Retorna o objeto da biblioteca `holidays` (CountryHoliday).

    ✅ SUG 5: @lru_cache(maxsize=12) — um slot por estado/ano.
    Antes, cada chamada dentro de loops (gerador de mês, exportação consolidada,
    escala) instanciava um novo CountryHoliday, carregando dados externos repetidamente.
    O cache elimina esse overhead mantendo até 12 objetos distintos em memória.
    """
    if not estado:
        try:
            from config import Config as _Cfg
            estado = _Cfg.schedule.ESTADO_FERIADOS
        except Exception:
            estado = "MG"
    if not _HOLIDAYS_OK or _holidays_lib is None:
        return {}
    try:
        return _holidays_lib.CountryHoliday("BR", state=estado)
    except Exception as e:
        logger.warning("Não foi possível carregar feriados para o estado '%s': %s", estado, e)
        return _holidays_lib.CountryHoliday("BR") if _HOLIDAYS_OK and _holidays_lib else {}


def verificar_dia_escala(
    data_alvo: date, data_inicio: Optional[date], tipo_escala: str, estado: str = ""
) -> str:
    """
    Determina o tipo de dia (H1, H2, H3) com base na escala, calendário e estado.

    Args:
        data_alvo: Data a verificar
        data_inicio: Data de início da escala (para escalas cíclicas)
        tipo_escala: Tipo de escala ('5x2', '6x1', '4x2', '12x36')
        estado: Sigla do estado brasileiro. Se vazio (padrão), usa
                Config.schedule.ESTADO_FERIADOS definido em config.py.

    Returns:
        str: Tipo de dia ('H1' = normal, 'H2' = sábado, 'H3' = domingo/feriado)
    """
    # ✅ FIX: default era "MG" hardcoded; agora "" delega ao Config via obter_feriados(""),
    # que já lê Config.schedule.ESTADO_FERIADOS como fallback — fonte única de verdade.
    # Busca feriados dinamicamente para o estado fornecido
    feriados_local = obter_feriados(estado)

    # Prioridade 1: Feriados (Trabalho em feriado = 100% / H3)
    if data_alvo in feriados_local:
        return "H3"

    # Normaliza o tipo de escala para evitar erros de digitação
    tipo_escala = str(tipo_escala).upper().strip()

    # Escala ADM: Segunda a Sexta — tratado igual 5x2 para cálculo de horas
    if tipo_escala in ("ADM", "ADMINISTRATIVO"):
        dia_semana = data_alvo.weekday()
        if dia_semana < 5:
            return "H1"
        elif dia_semana == 5:
            return "H2"
        else:
            return "H3"

    # Escala 5x2 (Segunda a Sexta fixa)
    if tipo_escala == "5X2":
        dia_semana = data_alvo.weekday()
        if dia_semana < 5:  # Seg a Sex
            return "H1"
        elif dia_semana == 5:  # Sáb
            return "H2"
        else:  # Dom
            return "H3"

    # Escalas cíclicas (Exigem data de início para calcular o giro do ciclo)
    if not data_inicio:
        return "H1"

    # Converte string para date se necessário (Robustez)
    if isinstance(data_inicio, str):
        try:
            data_inicio = datetime.strptime(data_inicio, "%Y-%m-%d").date()
        except ValueError:
            return "H1"

    delta_dias = (data_alvo - data_inicio).days

    # Lógica de ciclos
    if "6X1" in tipo_escala:
        ciclo = delta_dias % 7
        return "H1" if ciclo < 6 else "H3"

    elif "4X2" in tipo_escala:
        ciclo = delta_dias % 6
        return "H1" if ciclo < 4 else "H3"

    elif "5X1" in tipo_escala:
        ciclo = delta_dias % 6
        return "H1" if ciclo < 5 else "H3"

    elif "12X36" in tipo_escala:
        # No 12x36, trabalha um dia (ciclo 0) e folga o outro (ciclo 1)
        ciclo = delta_dias % 2
        return "H1" if ciclo == 0 else "H3"

    # ✅ FIX BUG 3: escalas ausentes adicionadas — antes retornavam H1 incorretamente
    elif "24X48" in tipo_escala:
        # 24h trabalhadas, 48h folga → ciclo de 3 dias; dia 0 = trabalho
        ciclo = delta_dias % 3
        return "H1" if ciclo == 0 else "H3"

    elif "3X3" in tipo_escala:
        # 3 dias trabalho, 3 dias folga → ciclo de 6 dias
        ciclo = delta_dias % 6
        return "H1" if ciclo < 3 else "H3"

    elif "2X2" in tipo_escala:
        # 2 dias trabalho, 2 dias folga → ciclo de 4 dias
        ciclo = delta_dias % 4
        return "H1" if ciclo < 2 else "H3"

    elif "4X3" in tipo_escala:
        # 4 dias trabalho, 3 dias folga → ciclo de 7 dias
        ciclo = delta_dias % 7
        return "H1" if ciclo < 4 else "H3"

    return "H1"


# =====================================================
# CÁLCULO DE HORAS
# =====================================================


def calcular_horas_trabalhadas(
    h_entrada: time,
    h_saida: time,
    data: date,
    h_almoco_saida: Optional[time] = None,
    h_almoco_retorno: Optional[time] = None,
) -> Dict[str, Any]:
    """
    Calcula total de horas trabalhadas considerando virada de dia

    Args:
        h_entrada: Horário de entrada
        h_saida: Horário de saída
        data: Data do registro
        h_almoco_saida: Horário de início do almoço (opcional)
        h_almoco_retorno: Horário de retorno do almoço (opcional)

    Returns:
        Dict com informações calculadas
    """
    # Validação básica
    if h_entrada is None or h_saida is None:
        return {
            "total_bruto": 0.0,
            "intervalo": 0.0,
            "total_liquido": 0.0,
            "entrada_real": datetime.combine(data, time(0, 0)),
            "saida_real": datetime.combine(data, time(0, 0)),
        }

    dt_entrada = datetime.combine(data, h_entrada)
    dt_saida = datetime.combine(data, h_saida)

    # Trata virada de dia (turno noturno com saída no dia seguinte).
    # GUARDA: quando entrada == saída significa 0h trabalhadas (não adicionar 24h).
    # Só avança para o dia seguinte quando saída é ESTRITAMENTE MENOR que entrada.
    if dt_saida < dt_entrada:
        dt_saida += timedelta(days=1)

    total_bruto = (dt_saida - dt_entrada).total_seconds() / 3600

    # Calcula intervalo
    intervalo = 0.0
    intervalo_automatico = False
    if h_almoco_saida and h_almoco_retorno:
        dt_almoco_saida = datetime.combine(data, h_almoco_saida)
        dt_almoco_retorno = datetime.combine(data, h_almoco_retorno)

        if dt_almoco_retorno <= dt_almoco_saida:
            dt_almoco_retorno += timedelta(days=1)

        intervalo = (dt_almoco_retorno - dt_almoco_saida).total_seconds() / 3600
        # ✅ Validação: se o intervalo calculado for > 4h, provavelmente houve erro
        # de digitação (ex: alm_ida=13:00, alm_ret=12:00 → virada indevida = 23h).
        # Cap de 4h evita que esse erro gere total_liquido absurdo (0 ou negativo).
        if intervalo > 4.0:
            intervalo = 1.0  # fallback razoável: 1h de almoço
            intervalo_automatico = True
    else:
        # ✅ Desconto automático de 1h de almoço quando não há batida de intervalo
        # Aplicado para jornadas ≥ 4h (qualquer turno que inclua horário de almoço)
        if total_bruto >= 4:
            intervalo = 1.0
            intervalo_automatico = True

    total_liquido = max(0, total_bruto - intervalo)

    return {
        "total_bruto": round(total_bruto, 2),
        "intervalo": round(intervalo, 2),
        "intervalo_automatico": intervalo_automatico,
        "total_liquido": round(total_liquido, 2),
        "entrada_real": dt_entrada,
        "saida_real": dt_saida,
    }


def calcular_detalhes_kitagawa(
    data: date,
    h_ent: time,
    h_sai: time,
    h_alm_sai: Optional[time] = None,
    h_alm_ret: Optional[time] = None,
    tipo_escala: str = "5x2",
    data_inicio_escala: Optional[date] = None,
    jornada_normal: float = JORNADA_PADRAO,
) -> Dict[str, Any]:
    """
    Calcula distribuicao de horas normais e extras baseado em batidas de ponto.

    Sistema Kitagawa:
    - H1 (Segunda a Sexta): Primeiras 8h = normais, resto = 50%
    - H2 (Sabado): Primeiras 2h = 50%, resto = 100%
    - H3 (Domingo/Feriado): Tudo = 100%

    FIX BUG: quando o turno cruza meia-noite para um dia de tipo DIFERENTE
    (ex: sabado 22h -> domingo 6h), as horas sao divididas proporcionalmente
    entre os dois tipos de dia. Antes, todo o turno era classificado com o tipo
    do dia de entrada, subestimando o pagamento em turnos H2->H3.

    Args:
        data: Data do registro (= data de entrada)
        h_ent: Horario de entrada
        h_sai: Horario de saida
        h_alm_sai: inicio do intervalo (opcional)
        h_alm_ret: Fim do intervalo (opcional)
        tipo_escala: Tipo de escala do funcionario (5x2, 6x1, etc)
        data_inicio_escala: Data de inicio para calculo de ciclo
        jornada_normal: Horas consideradas normais (padrao 8.0)

    Returns:
        Dict contendo tipo_dia, h_normal, h_extra_50, h_extra_100,
        adicional_noturno, total_liquido, total_bruto, cruza_meia_noite
    """
    # 1. Calculo base de horas (lida com virada de dia internamente)
    horas_calc = calcular_horas_trabalhadas(h_ent, h_sai, data, h_alm_sai, h_alm_ret)

    tipo_dia_entrada  = verificar_dia_escala(data, data_inicio_escala, tipo_escala)
    adicional_noturno = calcular_adicional_noturno(h_ent, h_sai, data)
    horas_liquidas    = horas_calc["total_liquido"]

    # 2. Detectar cruzamento de meia-noite com mudanca de tipo de dia
    dt_ent = horas_calc["entrada_real"]
    dt_sai = horas_calc["saida_real"]
    cruza  = dt_sai.date() > dt_ent.date()

    tipo_dia_seguinte = None
    if cruza:
        tipo_dia_seguinte = verificar_dia_escala(
            dt_sai.date(), data_inicio_escala, tipo_escala
        )

    dividir = cruza and tipo_dia_seguinte != tipo_dia_entrada

    if dividir:
        # Dividir horas liquidas proporcionalmente entre os dois dias
        meia_noite = datetime.combine(dt_sai.date(), time(0, 0))
        h_bruto_a  = max(0.0, (meia_noite - dt_ent).total_seconds() / 3600)
        h_bruto_b  = max(0.0, (dt_sai    - meia_noite).total_seconds() / 3600)
        total_bruto_turno = max(h_bruto_a + h_bruto_b, 0.001)

        # Distribui intervalo proporcionalmente
        iv = horas_calc["intervalo"]
        iv_a = iv * (h_bruto_a / total_bruto_turno)
        iv_b = iv * (h_bruto_b / total_bruto_turno)
        h_liq_a = max(0.0, h_bruto_a - iv_a)
        h_liq_b = max(0.0, h_bruto_b - iv_b)

        def _dist(h_liq: float, tipo: str, consumido_50: float = 0.0,
                  consumido_norm: float = 0.0):
            if tipo == "H1":
                rest_norm = max(0.0, jornada_normal - consumido_norm)
                norm  = min(h_liq, rest_norm)
                e50   = max(0.0, h_liq - rest_norm)
                e100  = 0.0
            elif tipo == "H2":
                rest_50 = max(0.0, 2.0 - consumido_50)
                e50  = min(h_liq, rest_50)
                e100 = max(0.0, h_liq - rest_50)
                norm = 0.0
            else:  # H3
                norm = 0.0; e50 = 0.0; e100 = h_liq
            return norm, e50, e100

        n_a, e50_a, e100_a = _dist(h_liq_a, tipo_dia_entrada)
        # O segundo segmento comeca do zero no novo dia
        n_b, e50_b, e100_b = _dist(h_liq_b, tipo_dia_seguinte)

        h_normal    = n_a    + n_b
        h_extra_50  = e50_a  + e50_b
        h_extra_100 = e100_a + e100_b

    else:
        # Turno dentro do mesmo tipo de dia (caminho comum)
        if tipo_dia_entrada == "H1":
            h_normal    = min(horas_liquidas, jornada_normal)
            h_extra_50  = max(0.0, horas_liquidas - jornada_normal)
            h_extra_100 = 0.0
        elif tipo_dia_entrada == "H2":
            h_normal    = 0.0
            h_extra_50  = min(horas_liquidas, 2.0)
            h_extra_100 = max(0.0, horas_liquidas - 2.0)
        else:  # H3
            h_normal    = 0.0
            h_extra_50  = 0.0
            h_extra_100 = horas_liquidas

    h_extra_total = h_extra_50 + h_extra_100

    return {
        "tipo_dia":             tipo_dia_entrada,
        "h_normal":             round(h_normal, 2),
        "h_extra_50":           round(h_extra_50, 2),
        "h_extra_100":          round(h_extra_100, 2),
        "h_extra":              round(h_extra_total, 2),
        "adicional_noturno":    adicional_noturno,
        "total_liquido":        horas_calc["total_liquido"],
        "total_bruto":          horas_calc["total_bruto"],
        "intervalo":            horas_calc["intervalo"],
        "intervalo_automatico": horas_calc.get("intervalo_automatico", False),
        "entrada_formatada":    horas_calc["entrada_real"].strftime("%H:%M"),
        "saida_formatada":      horas_calc["saida_real"].strftime("%H:%M"),
        "cruza_meia_noite":     dividir,
        "tipo_dia_seguinte":    tipo_dia_seguinte if dividir else None,
    }


# =====================================================
# VERIFICAÇÃO DE STATUS DE ESCALA POR DIA
# Coloque ANTES da seção "CÁLCULO DE HORAS"
# =====================================================


def verificar_status_escala(
    data_alvo: date, data_inicio: Optional[date], tipo_escala: str
) -> str:
    """
    Verifica se o funcionário trabalha ou folga em determinado dia.
    Retorna 'Trabalho' ou 'Folga' para uso na aba de Escala.

    Args:
        data_alvo: Data a verificar
        data_inicio: Data de admissão/início da escala
        tipo_escala: Tipo de escala ('5x2', '6x1', '4x2', '12x36', etc)

    Returns:
        str: 'Trabalho' ou 'Folga'
    """
    try:
        # Converte data_inicio para date se for string
        if isinstance(data_inicio, str):
            try:
                data_inicio = datetime.strptime(data_inicio, "%Y-%m-%d").date()
            except (ValueError, TypeError):
                data_inicio = None

        # Se Não tem data de início, assume trabalho em dias úteis
        if not data_inicio:
            return "Folga" if data_alvo.weekday() in [5, 6] else "Trabalho"

        # Calcula quantos dias se passaram desde a admissão
        delta = (data_alvo - data_inicio).days

        # Padroniza o tipo de escala
        tipo = str(tipo_escala).strip().upper()

        # Se Não tem escala definida, considera trabalho em dias úteis
        if not tipo or tipo in ["NONE", "NAN", ""]:
            return "Folga" if data_alvo.weekday() in [5, 6] else "Trabalho"

        # ESCALA ADM: horário administrativo — Segunda a Sexta (igual 5x2, sem ciclo)
        if tipo in ["ADM", "ADMINISTRATIVO"]:
            return "Folga" if data_alvo.weekday() >= 5 else "Trabalho"

        # ESCALA 6x1: Trabalha 6 dias, folga 1 dia (ciclo de 7 dias)
        if "6X1" in tipo:
            ciclo = delta % 7
            return "Folga" if ciclo == 6 else "Trabalho"

        # ESCALA 5x2: Segunda a Sexta fixa (não é cíclica a partir da admissão)
        # Usa weekday() para garantir que Mon-Sex = Trabalho independentemente da data de início
        elif "5X2" in tipo:
            return "Folga" if data_alvo.weekday() >= 5 else "Trabalho"

        # ESCALA 5x1: Trabalha 5 dias, folga 1 dia (ciclo de 6 dias)
        elif "5X1" in tipo:
            ciclo = delta % 6
            return "Folga" if ciclo == 5 else "Trabalho"

        # ESCALA 4x2: Trabalha 4 dias, folga 2 dias (ciclo de 6 dias)
        elif "4X2" in tipo:
            ciclo = delta % 6
            return "Folga" if ciclo >= 4 else "Trabalho"

        # ESCALA 12x36: Trabalha 1 dia, folga 1 dia (ciclo de 2 dias)
        elif "12X36" in tipo or "12X" in tipo:
            return "Folga" if delta % 2 == 1 else "Trabalho"

        # ESCALA 24x48: Trabalha 1 dia, folga 2 dias (ciclo de 3 dias)
        elif "24X48" in tipo or "24X" in tipo:
            ciclo = delta % 3
            return "Folga" if ciclo >= 1 else "Trabalho"

        # ESCALA 3x3: Trabalha 3 dias, folga 3 dias (ciclo de 6 dias)
        elif "3X3" in tipo:
            ciclo = delta % 6
            return "Folga" if ciclo >= 3 else "Trabalho"

        # ESCALA 2x2: Trabalha 2 dias, folga 2 dias (ciclo de 4 dias)
        elif "2X2" in tipo:
            ciclo = delta % 4
            return "Folga" if ciclo >= 2 else "Trabalho"

        # ESCALA 4x3: Trabalha 4 dias, folga 3 dias (ciclo de 7 dias)
        elif "4X3" in tipo:
            ciclo = delta % 7
            return "Folga" if ciclo >= 4 else "Trabalho"

        # Se Não reconhecer, folga nos fins de semana
        else:
            return "Folga" if data_alvo.weekday() in [5, 6] else "Trabalho"

    except Exception as e:
        logger.exception("Erro em verificar_status_escala: %s", e)
        return "Trabalho"  # Fallback seguro


# =====================================================
# CÁLCULOS FINANCEIROS

# =============================================================================
# RE-EXPORTAÇÕES — compatibilidade retroativa
# =============================================================================

from utils.calculos_pagamento import (  # noqa: F401, E402
    calcular_valor_hora,
    calcular_pagamento_horas,
    calcular_pago_final,
    calcular_fechamento_financeiro,
    calcular_adicional_noturno,
    calcular_dsr_mensal,
    calcular_pagamento,
    calcular_distribuicao_extras,
    aplicar_regras_ponto,
)

from utils.calculos_validacao import (  # noqa: F401, E402
    validar_horarios,
    validar_compliance,
    validar_horas_extras_excessivas,
)

# ── Wrapper de compatibilidade ───────────────────────────────────────────────
# calculos_validacao.validar_jornada_diaria retorna (bool, str).
# Código legado (e test_validacoes.py) espera Optional[str] com limite CLT de 10h.
from typing import Optional as _Optional


def validar_jornada_diaria(
    horas_trabalhadas: float,
    limite_diario: float = 10.0,
) -> _Optional[str]:
    """Valida jornada — retorna mensagem de alerta ou None.

    Limite padrão: 10h (CLT Art. 59: 8h normais + 2h extras).
    Para a API completa (bool, str) use utils.calculos_validacao.validar_jornada_diaria.
    """
    if horas_trabalhadas > limite_diario:
        return (
            f"⚠️ Jornada de {horas_trabalhadas:.2f}h excede "
            f"o limite de {limite_diario:.0f}h diárias"
        )
    return None

from utils.calculos_lote import (  # noqa: F401, E402
    recalcular_horas_dia,
    recalcular_mes_lote,
)
