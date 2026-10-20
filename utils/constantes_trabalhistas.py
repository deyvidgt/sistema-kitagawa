# -*- coding: utf-8 -*-
"""
constantes_trabalhistas.py — Fonte única de verdade para constantes legais
===========================================================================
Sistema Kitagawa v2026.5

Centraliza TODAS as constantes de negócio trabalhistas/financeiras.
Nenhum módulo deve hardcodar valores como 220.0, 0.08, 1621.0 etc.
Importe diretamente daqui:

    from constantes_trabalhistas import (
        SALARIO_MINIMO, JORNADA_MENSAL, FGTS_ALIQUOTA,
        ADICIONAL_NOTURNO, FAIXAS_INSS, TETO_INSS,
    )

Atualização anual: editar APENAS este arquivo.
Referências legais estão documentadas em cada constante.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# SALÁRIO MÍNIMO
# Decreto nº 12.302/2025 — vigência 01/01/2026
# ─────────────────────────────────────────────────────────────────────────────
SALARIO_MINIMO: float = 1_621.00          # R$ mensais
SALARIO_MINIMO_HORA: float = round(SALARIO_MINIMO / 220, 4)  # ~7,37
SALARIO_MINIMO_DIA:  float = round(SALARIO_MINIMO / 30,  4)  # ~54,03

# ─────────────────────────────────────────────────────────────────────────────
# JORNADA DE TRABALHO  (CLT arts. 58 e 64)
# ─────────────────────────────────────────────────────────────────────────────
HORAS_DIA:     float = 8.0     # horas por dia para regime 5x2 padrão
HORAS_SEMANA:  float = 44.0    # limite CLT
JORNADA_MENSAL: float = 220.0  # horas/mês consideradas no cálculo de valor-hora

# ─────────────────────────────────────────────────────────────────────────────
# FGTS  (Lei 8.036/1990, art. 15)
# ─────────────────────────────────────────────────────────────────────────────
FGTS_ALIQUOTA:          float = 0.08    # 8% sobre remuneração bruta
FGTS_MULTA_SEMCULPA:    float = 0.40    # 40% sobre saldo do FGTS (demissão sem justa causa)
FGTS_MULTA_CULPA_RECIP: float = 0.20   # 20% nos casos de culpa recíproca

# ─────────────────────────────────────────────────────────────────────────────
# HORAS EXTRAS  (CLT art. 59)
# ─────────────────────────────────────────────────────────────────────────────
ADICIONAL_HORA_EXTRA_50:  float = 0.50  # +50% nos dias úteis
ADICIONAL_HORA_EXTRA_100: float = 1.00  # +100% domingos e feriados
MULTIPLICADOR_HE_50:  float = 1.50      # = 1 + ADICIONAL_50
MULTIPLICADOR_HE_100: float = 2.00      # = 1 + ADICIONAL_100

# ─────────────────────────────────────────────────────────────────────────────
# ADICIONAL NOTURNO  (CLT art. 73 / NR-6)
# Horário noturno: 22:00 às 05:00 (urbano) ou 20:00 às 04:00 (rural)
# ─────────────────────────────────────────────────────────────────────────────
# Valores URBANOS (CLT art. 73). O horário e o percentual usados nos cálculos
# vêm de calculos_pagamento.regra_noturno() (padrão rural lavoura 21h–5h/25%).
ADICIONAL_NOTURNO:      float = 0.20    # +20% sobre valor-hora (urbano)
MULTIPLICADOR_NOTURNO:  float = 1.20

# ─────────────────────────────────────────────────────────────────────────────
# AVISO PRÉVIO  (Lei 12.506/2011)
# ─────────────────────────────────────────────────────────────────────────────
AVISO_PREVIO_BASE_DIAS:     int = 30    # mínimo legal
AVISO_PREVIO_ADICIONAL_ANO: int = 3     # dias por ano trabalhado
AVISO_PREVIO_MAXIMO_DIAS:   int = 90    # teto legal

# ─────────────────────────────────────────────────────────────────────────────
# FÉRIAS  (CLT arts. 129 a 153)
# ─────────────────────────────────────────────────────────────────────────────
FERIAS_DIAS_UTEIS:       int   = 30     # dias corridos padrão
FERIAS_ADICIONAL_1_3:    float = 1/3    # +1/3 constitucional
FERIAS_PERIODO_AQUISITIVO_MESES: int = 12

# ─────────────────────────────────────────────────────────────────────────────
# 13º SALÁRIO  (Lei 4.090/1962)
# ─────────────────────────────────────────────────────────────────────────────
DECIMO_MESES_BASE: int = 12

# ─────────────────────────────────────────────────────────────────────────────
# DSR — Descanso Semanal Remunerado  (Lei 605/1949)
# ─────────────────────────────────────────────────────────────────────────────
DSR_DIAS_SEMANA: int = 6  # dias úteis que geram DSR (seg–sab → 1 domingo)

# ─────────────────────────────────────────────────────────────────────────────
# INSS — Tabela progressiva 2026
# Portaria Interministerial MPS/MF nº 13, de 09/01/2026
# ─────────────────────────────────────────────────────────────────────────────
# Cada tupla: (teto_faixa, aliquota)
FAIXAS_INSS: list[tuple[float, float]] = [
    (1_621.00, 0.075),
    (2_902.84, 0.09),
    (4_354.27, 0.12),
    (8_475.55, 0.14),
]
TETO_INSS: float = 8_475.55

# ─────────────────────────────────────────────────────────────────────────────
# IRRF — Tabela progressiva 2026
# Lei 15.191/2025 (vigente desde 05/2025) + redutor da Lei 15.270/2025
# ─────────────────────────────────────────────────────────────────────────────
# Cada tupla: (limite_superior, aliquota, deducao_fixa)
FAIXAS_IRRF: list[tuple[float, float, float]] = [
    (2_428.80,  0.00,   0.00),
    (2_826.65,  0.075, 182.16),
    (3_751.05,  0.15,  394.16),
    (4_664.68,  0.225, 675.49),
    (float("inf"), 0.275, 908.73),
]
DEDUCAO_POR_DEPENDENTE_IRRF: float = 189.59
REDUCAO_ISENCAO_LEI15270:     float = 528.70   # redutor introduzido pela Lei 15.270/2025

# ─────────────────────────────────────────────────────────────────────────────
# Função utilitária: recarregar de tabelas_legais.json se disponível
# ─────────────────────────────────────────────────────────────────────────────

def _caminho_tabelas_json() -> Path:
    try:
        from config import Config
        return Config.paths.ROOT_DIR / "tabelas_legais.json"
    except Exception:
        return Path(__file__).parent.parent / "tabelas_legais.json"


def carregar_tabelas_do_json(path: Optional[Path] = None) -> dict:
    """
    Retorna as tabelas legais vigentes (dict completo).
    Fonte: as salvas pela interface (banco, chave "tabelas_legais"); senão o
    tabelas_legais.json do projeto. No Streamlit Cloud o arquivo volta ao
    original a cada reinício — por isso o que o usuário salva vai para o banco.
    Retorna {} se nenhuma fonte estiver disponível.
    """
    try:
        try:
            from utils.db_config import get_json_config
        except ImportError:
            from db_config import get_json_config
        dados = get_json_config("tabelas_legais")
        if isinstance(dados, dict) and dados:
            return dados
    except Exception as e:
        logger.debug("constantes_trabalhistas: tabelas do banco indisponíveis — %s", e)
    try:
        with open(path or _caminho_tabelas_json(), encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.debug("constantes_trabalhistas: JSON não disponível — %s", e)
        return {}


def salvar_tabelas_legais(dados: dict, path: Optional[Path] = None) -> bool:
    """Grava as tabelas no banco (vale para sempre, inclusive na nuvem) e no
    tabelas_legais.json (cópia; o anterior fica em .json.bak), e recarrega os
    cálculos de INSS/IRRF na hora. True se gravou em pelo menos um dos dois."""
    try:
        from utils.db_config import set_json_config
    except ImportError:
        from db_config import set_json_config
    ok_banco = set_json_config("tabelas_legais", dados)
    ok_arquivo = False
    try:
        path = path or _caminho_tabelas_json()
        if path.exists():
            path.replace(path.with_suffix(".json.bak"))
        path.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        ok_arquivo = True
    except Exception as e:
        logger.warning("constantes_trabalhistas: não gravou tabelas_legais.json — %s", e)
    try:
        try:
            from utils.calculos_trabalhistas import recarregar_tabelas
        except ImportError:
            from calculos_trabalhistas import recarregar_tabelas
        recarregar_tabelas()
    except Exception as e:
        logger.warning("constantes_trabalhistas: não recarregou INSS/IRRF — %s", e)
    return ok_banco or ok_arquivo


def faixas_inss_vigentes() -> tuple[list[tuple[float, float]], float]:
    """
    Retorna (faixas, teto) da tabela INSS vigente.
    Prioriza tabelas_legais.json; fallback para as constantes deste módulo.
    """
    dados = carregar_tabelas_do_json()
    try:
        faixas_raw = dados["inss"]["faixas"]
        faixas = [(f["teto"], f["aliquota"]) for f in faixas_raw]
        teto   = dados["inss"]["teto_contribuicao"]
        return faixas, teto
    except Exception:
        return FAIXAS_INSS, TETO_INSS


def faixas_irrf_vigentes() -> tuple[list[tuple[float, float, float]], float]:
    """
    Retorna (faixas, deducao_dependente) da tabela IRRF vigente.
    Prioriza tabelas_legais.json; fallback para as constantes deste módulo.
    """
    dados = carregar_tabelas_do_json()
    try:
        faixas_raw = dados["irrf"]["faixas"]
        faixas = [(f.get("teto", f.get("limite")), f["aliquota"], f["deducao"]) for f in faixas_raw]
        ded_dep = dados["irrf"].get("deducao_por_dependente", DEDUCAO_POR_DEPENDENTE_IRRF)
        return faixas, ded_dep
    except Exception:
        return FAIXAS_IRRF, DEDUCAO_POR_DEPENDENTE_IRRF


def salario_minimo_vigente() -> float:
    """
    Retorna salário mínimo vigente.
    Prioriza tabelas_legais.json → Config → constante hardcoded.
    """
    dados = carregar_tabelas_do_json()
    try:
        return float(dados["outros"]["salario_minimo"])
    except Exception:
        pass
    try:
        from config import Config
        return float(Config.finance.SALARIO_MINIMO_BR)
    except Exception:
        return SALARIO_MINIMO


# ─────────────────────────────────────────────────────────────────────────────
# ENCARGOS PATRONAIS (INSS da empresa) — configuração "encargos_patronais"
# ─────────────────────────────────────────────────────────────────────────────
# Fonte única para provisões, GFIP e DCTFWeb. Os percentuais são editáveis em
# Configurações → Tabelas Legais; confirme com o contador o regime da empresa.
#   folha:             CPP 20% + RAT (1–3% × FAP) + terceiros (conforme FPAS)
#   produtor_rural_pf: contribuição sobre a receita da produção (FUNRURAL), fora
#                      da folha; sobre a folha restam só os terceiros (FPAS 604:
#                      salário-educação 2,5% + INCRA 0,2%)
REGIMES_PREVIDENCIARIOS: dict[str, dict] = {
    "folha": {
        "rotulo": "Contribuição sobre a folha (CPP 20% + RAT + terceiros)",
        "patronal": 0.20, "rat": 0.03, "terceiros": 0.058,
    },
    "produtor_rural_pf": {
        "rotulo": "Produtor rural pessoa física — FUNRURAL sobre a receita",
        "patronal": 0.0, "rat": 0.0, "terceiros": 0.027,
    },
}
REGIME_PREVIDENCIARIO_PADRAO = "folha"


def encargos_patronais() -> dict:
    """{regime, rotulo, patronal, rat, terceiros} salvos pela empresa (frações)."""
    padrao = REGIMES_PREVIDENCIARIOS[REGIME_PREVIDENCIARIO_PADRAO]
    try:
        try:
            from utils.db_config import get_json_config
        except ImportError:
            from db_config import get_json_config
        salvo = get_json_config("encargos_patronais", None) or {}
    except Exception:
        salvo = {}
    regime = salvo.get("regime", REGIME_PREVIDENCIARIO_PADRAO)
    base = REGIMES_PREVIDENCIARIOS.get(regime, padrao)
    resultado = {"regime": regime if regime in REGIMES_PREVIDENCIARIOS else REGIME_PREVIDENCIARIO_PADRAO,
                 "rotulo": base["rotulo"]}
    for campo in ("patronal", "rat", "terceiros"):
        try:
            resultado[campo] = float(salvo.get(campo, base[campo]))
        except (TypeError, ValueError):
            resultado[campo] = base[campo]
    return resultado
