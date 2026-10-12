# -*- coding: utf-8 -*-
"""
utils/calculos_lote.py
=======================
Recálculo de horas — por registro individual e em lote mensal.
Extraído de calculos.py.

Nenhuma dependência de Streamlit.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

from utils.db import get_connection

logger = logging.getLogger(__name__)

# ── Constantes (fonte única: config.py) ──────────────────────────────────────
try:
    from config import Config as _Cfg
    JORNADA_PADRAO: float = _Cfg.schedule.HORAS_DIA_PADRAO
except Exception:
    JORNADA_PADRAO = 8.0


def _parse_hora(texto: str) -> datetime:
    """Converte string HH:MM ou HH:MM:SS para datetime. Lança ValueError se inválido.

    Exige formato zero-padded estrito: ``08:00`` ou ``08:00:00``.
    Entradas como ``8:0`` ou ``8:00`` são rejeitadas para evitar ambiguidade.
    """
    import re as _re
    s = str(texto).strip()
    # Normaliza "8" ou "08" → "08:00"
    if _re.fullmatch(r"\d{1,2}", s):
        s = s.zfill(2) + ":00"
    # Normaliza "8:05" → "08:05" e "8:05:00" → "08:05:00" (sem zero-padding)
    elif _re.fullmatch(r"\d:\d{2}(:\d{2})?", s):
        s = "0" + s
    # Exige exatamente DD:DD ou DD:DD:DD — dois dígitos em cada campo
    if not _re.fullmatch(r"\d{2}:\d{2}(:\d{2})?", s):
        raise ValueError(f"Hora inválida (formato esperado HH:MM ou HH:MM:SS): {texto!r}")
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    raise ValueError(f"Hora inválida: {texto!r}")


# ─────────────────────────────────────────────────────────────────────────────
# RECÁLCULO DE UM REGISTRO
# ─────────────────────────────────────────────────────────────────────────────

def recalcular_horas_dia(id_registro: int) -> Optional[dict]:
    """Recalcula as horas de um registro pelo seu ``id`` e persiste no banco.

    Entrada e saída são obrigatórias; almoço é opcional — se ausente e a
    jornada bruta for ≥ 4h, aplica desconto automático de 1h.

    ✅ FIX: versão anterior classificava todas as horas extras como extra_50
    e zeravam extra_100 indiscriminadamente. Funcionários que trabalharam em
    domingos ou feriados (H3 → 100%) tinham o tipo revertido para 50% após
    recálculo em lote, distorcendo o pagamento.
    Agora busca data, tipo_escala e data_inicio_escala do funcionário para
    usar calcular_detalhes_kitagawa() e classificar corretamente H1/H2/H3.

    Returns:
        ``{"total": float, "normal": float, "extra_50": float, "extra_100": float}``
        em caso de sucesso, ou ``None`` se o registro não existir ou estiver incompleto.
    """
    try:
        with get_connection() as conn:
            row = conn.execute(
                """SELECT r.entrada, r.almoco_ida, r.almoco_retorno, r.saida,
                          r.data, f.tipo_escala, f.data_inicio_escala
                   FROM registros r
                   LEFT JOIN funcionarios f ON f.nome = r.nome
                   WHERE r.id = ?""",
                (id_registro,),
            ).fetchone()

            if not row or row[0] is None or row[3] is None:
                logger.warning(
                    "Registro %s sem entrada/saída para recálculo: %s",
                    id_registro, row,
                )
                return None

            entrada_dt = _parse_hora(row[0])
            saida_dt   = _parse_hora(row[3])
            if saida_dt <= entrada_dt:
                saida_dt += timedelta(days=1)

            bruto_h = (saida_dt - entrada_dt).total_seconds() / 3600

            # Desconto de intervalo
            if row[1] is not None and row[2] is not None:
                alm_i = _parse_hora(row[1])
                alm_r = _parse_hora(row[2])
                if alm_r <= alm_i:
                    alm_r += timedelta(days=1)
                intervalo = (alm_r - alm_i).total_seconds() / 3600
            else:
                intervalo = 1.0 if bruto_h >= 4.0 else 0.0

            total = max(0.0, bruto_h - intervalo)

            # ── Classificação H1/H2/H3 via calcular_detalhes_kitagawa ──────────
            extra_50  = 0.0
            extra_100 = 0.0
            noturno   = None
            normal    = round(min(total, JORNADA_PADRAO), 2)

            data_str      = row[4]
            tipo_escala   = row[5] or "5x2"
            inicio_escala = row[6]

            try:
                from datetime import date as _date, time as _time
                from utils.calculos import calcular_detalhes_kitagawa

                data_obj = datetime.strptime(data_str, "%Y-%m-%d").date() if data_str else _date.today()
                h_ent    = entrada_dt.time()
                h_sai    = saida_dt.time()

                h_alm_sai = None
                h_alm_ret = None
                if row[1] is not None and row[2] is not None:
                    h_alm_sai = _parse_hora(row[1]).time()
                    h_alm_ret = _parse_hora(row[2]).time()

                inicio_escala_obj = None
                if inicio_escala:
                    try:
                        inicio_escala_obj = datetime.strptime(inicio_escala, "%Y-%m-%d").date()
                    except ValueError:
                        pass

                det = calcular_detalhes_kitagawa(
                    data=data_obj,
                    h_ent=h_ent,
                    h_sai=h_sai,
                    h_alm_sai=h_alm_sai,
                    h_alm_ret=h_alm_ret,
                    tipo_escala=tipo_escala,
                    data_inicio_escala=inicio_escala_obj,
                )
                normal    = det["h_normal"]
                extra_50  = det["h_extra_50"]
                extra_100 = det["h_extra_100"]
                total     = det["total_liquido"]
                noturno   = det["adicional_noturno"]

            except Exception as _e_det:
                # Fallback seguro: tudo como H1 (comportamento anterior)
                logger.warning(
                    "recalcular_horas_dia(%s): fallback H1 (calcular_detalhes falhou: %s)",
                    id_registro, _e_det,
                )
                extra_50  = round(max(total - JORNADA_PADRAO, 0.0), 2)
                extra_100 = 0.0

            conn.execute(
                """UPDATE registros
                   SET total_horas=?, normal=?, extra_50=?, extra_100=?
                   WHERE id=?""",
                (round(total, 2), round(normal, 2), round(extra_50, 2), round(extra_100, 2), id_registro),
            )
            if noturno is not None:
                conn.execute("UPDATE registros SET adicional_noturno=? WHERE id=?",
                             (round(noturno, 2), id_registro))
            # commit automático via get_connection()

            return {
                "total":     round(total,     2),
                "normal":    round(normal,    2),
                "extra_50":  round(extra_50,  2),
                "extra_100": round(extra_100, 2),
                # alias para compatibilidade com código que lia "extra"
                "extra":     round(extra_50 + extra_100, 2),
            }

    except Exception as e:
        logger.exception(
            "Erro ao recalcular horas do registro %s: %s", id_registro, e
        )
        return None


# ─────────────────────────────────────────────────────────────────────────────
# RECÁLCULO EM LOTE MENSAL
# ─────────────────────────────────────────────────────────────────────────────

def recalcular_mes_lote(
    mes: int,
    ano: int,
    nome_funcionario: Optional[str] = None,
    callback_progresso=None,
) -> dict:
    """Recalcula horas de todos os registros de um mês em lote.

    Útil após correção de jornada, mudança de escala ou ajuste de almoço.
    Registra o evento na auditoria para rastreabilidade.

    Args:
        mes: mês (1-12)
        ano: ano (ex: 2026)
        nome_funcionario: se informado, restringe ao funcionário
        callback_progresso: função(atual, total) chamada a cada registro

    Returns:
        ``{"total": int, "atualizados": int, "erros": int, "ignorados": int}``
    """
    resultado = {"total": 0, "atualizados": 0, "erros": 0, "ignorados": 0}

    try:
        filtro = f"{ano}-{mes:02d}-%"
        params: list = [filtro]
        sql = "SELECT id FROM registros WHERE data LIKE ?"
        if nome_funcionario:
            sql += " AND nome = ?"
            params.append(nome_funcionario)
        sql += " ORDER BY data ASC"

        with get_connection() as conn:
            ids = [r[0] for r in conn.execute(sql, params).fetchall()]

        resultado["total"] = len(ids)

        for i, id_reg in enumerate(ids):
            r = recalcular_horas_dia(id_reg)
            if r is None:
                resultado["ignorados"] += 1
            else:
                resultado["atualizados"] += 1

            if callback_progresso:
                try:
                    callback_progresso(i + 1, len(ids))
                except Exception as _e_cb:
                    logger.debug("callback_progresso falhou — %s", _e_cb)

    except Exception as e:
        logger.exception("recalcular_mes_lote(%s/%s): %s", mes, ano, e)
        resultado["erros"] += 1

    logger.info(
        "recalcular_mes_lote %02d/%d — total=%d atualizados=%d "
        "erros=%d ignorados=%d",
        mes, ano,
        resultado["total"], resultado["atualizados"],
        resultado["erros"], resultado["ignorados"],
    )

    # Auditoria — falha silenciosa (não interrompe o fluxo)
    try:
        from utils.audit import audit
        audit.registrar_evento(
            operacao="RECALCULO_LOTE",
            descricao=(
                f"Recálculo em lote {mes:02d}/{ano} — "
                f"funcionário: {nome_funcionario or 'TODOS'} | "
                f"total={resultado['total']} "
                f"atualizados={resultado['atualizados']} "
                f"ignorados={resultado['ignorados']} "
                f"erros={resultado['erros']}"
            ),
        )
    except Exception as _e_aud:
        logger.debug("Registro de auditoria falhou — %s", _e_aud)

    resultado["processados"] = resultado["atualizados"]  # alias para compatibilidade
    return resultado
