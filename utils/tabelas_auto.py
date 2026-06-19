# -*- coding: utf-8 -*-
"""
utils/tabelas_auto.py — Atualização Automática de Tabelas Legais
=================================================================
Detecta quando as tabelas de INSS/salário mínimo estão desatualizadas
(ano de referência < ano corrente) e tenta buscar os novos valores
automaticamente via API do IBGE (INPC acumulado).

Fluxo:
  1. verificar_desatualizacao()  → True se ano_ref < ano atual
  2. buscar_inpc_anual(ano)      → float com INPC % ou None se falhar
  3. estimar_tabelas(tabelas, inpc) → novo dict com faixas reajustadas
  4. salvar_tabelas(novo_dict)   → grava tabelas_legais.json

A estimativa por INPC é usada como ponto de partida para edição —
o usuário confirma antes de salvar. O sistema NUNCA aplica valores
automaticamente sem confirmação.

Fonte INPC: IBGE SIDRA — série 188 (variação acumulada anual).
"""
from __future__ import annotations

import json
import logging
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CAMINHOS
# ─────────────────────────────────────────────────────────────────────────────

def _path_tabelas() -> Path:
    try:
        from config import Config
        return Config.paths.ROOT_DIR / "tabelas_legais.json"
    except Exception:
        return Path(__file__).parent.parent / "tabelas_legais.json"


# ─────────────────────────────────────────────────────────────────────────────
# LEITURA / ESCRITA
# ─────────────────────────────────────────────────────────────────────────────

def carregar_tabelas() -> dict:
    """Carrega tabelas_legais.json. Retorna dict vazio em falha."""
    try:
        with open(_path_tabelas(), encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error("tabelas_auto.carregar: %s", e)
        return {}


def salvar_tabelas(dados: dict) -> bool:
    """Grava tabelas_legais.json com backup da versão anterior."""
    try:
        path = _path_tabelas()
        # Backup da versão anterior (.bak)
        if path.exists():
            path.replace(path.with_suffix(".json.bak"))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        logger.info("tabelas_auto: tabelas_legais.json salvo com sucesso.")
        return True
    except Exception as e:
        logger.error("tabelas_auto.salvar: %s", e)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# DETECÇÃO DE DESATUALIZAÇÃO
# ─────────────────────────────────────────────────────────────────────────────

def verificar_desatualizacao() -> tuple[bool, int, int]:
    """
    Verifica se as tabelas estão desatualizadas.

    Returns:
        (desatualizado, ano_tabela, ano_atual)
        desatualizado=True quando ano_tabela < ano_atual.
    """
    try:
        dados = carregar_tabelas()
        ano_tabela = int(dados.get("inss", {}).get("ano_referencia", 0))
        ano_atual = datetime.now().year
        return ano_tabela < ano_atual, ano_tabela, ano_atual
    except Exception:
        return False, 0, datetime.now().year


# ─────────────────────────────────────────────────────────────────────────────
# BUSCA AUTOMÁTICA — IBGE INPC
# ─────────────────────────────────────────────────────────────────────────────

def buscar_inpc_anual(ano: int) -> Optional[float]:
    """
    Busca o INPC acumulado de um ano via API IBGE SIDRA.

    Usa a série 188 (INPC — variação acumulada anual).
    Retorna o percentual como float (ex: 4.77 para 4,77%) ou None se falhar.

    Args:
        ano: Ano de referência (ex: 2025 para buscar o INPC de 2025)
    """
    # API IBGE SIDRA — série 188, variação acumulada (código 63), Brasil (N1[all])
    url = (
        f"https://servicodados.ibge.gov.br/api/v3/agregados/188"
        f"/periodos/{ano}12/variaveis/63?localidades=N1[all]"
    )
    try:
        import requests
        resp = requests.get(url, timeout=8)
        resp.raise_for_status()
        data = resp.json()
        # Estrutura: [{"resultados": [{"series": [{"serie": {"AAAAMM": "valor"}}]}]}]
        valor_str = (
            data[0]["resultados"][0]["series"][0]["serie"]
            .get(f"{ano}12", "")
        )
        if valor_str and valor_str not in ("-", ""):
            return float(valor_str.replace(",", "."))
        return None
    except Exception as e:
        logger.warning("tabelas_auto.buscar_inpc(%d): %s", ano, e)
        return None


def buscar_salario_minimo_vigente() -> Optional[float]:
    """
    Tenta buscar o salário mínimo vigente via API do IBGE/IPEADATA.
    Retorna float ou None se não conseguir.
    """
    # ✅ FIX: URL corrigida de http:// para https:// — evita downgrade attack em redes
    url = "https://ipeadata.gov.br/api/odata4/ValoresSerie(SERCODIGO='GAC_SALMIN')?$top=2&$orderby=VALDATA desc"
    try:
        import requests
        resp = requests.get(url, timeout=8)
        resp.raise_for_status()
        data = resp.json()
        valor = data["value"][0].get("VALVALOR")
        return float(valor) if valor else None
    except Exception as e:
        logger.warning("tabelas_auto.buscar_salario_minimo: %s", e)
        return None


# ─────────────────────────────────────────────────────────────────────────────
# ESTIMATIVA DE REAJUSTE
# ─────────────────────────────────────────────────────────────────────────────

def estimar_tabelas(tabelas_atuais: dict, inpc_pct: float, ano_novo: int,
                    salario_minimo_novo: Optional[float] = None) -> dict:
    """
    Aplica o INPC às faixas do INSS e ao salário mínimo para gerar
    uma estimativa das tabelas do próximo ano.

    A estimativa é usada como ponto de partida para edição manual —
    o usuário deve confirmar os valores antes de salvar.

    Args:
        tabelas_atuais: dict carregado de tabelas_legais.json
        inpc_pct:       INPC acumulado em % (ex: 4.77)
        ano_novo:       Ano de referência das novas tabelas
        salario_minimo_novo: se informado, substitui o cálculo por INPC

    Returns:
        Novo dict com faixas reajustadas (ainda não salvo).
    """
    fator = 1 + inpc_pct / 100
    novo = deepcopy(tabelas_atuais)

    # Atualiza metadados
    novo.setdefault("_meta", {})["atualizado_em"] = datetime.now().strftime("%Y-%m-%d")
    novo["_meta"]["fonte_inss"] = (
        f"Estimativa por INPC {inpc_pct:.2f}% sobre tabela {ano_novo - 1} "
        f"— confirme com a Portaria MPS/MF de janeiro/{ano_novo}"
    )

    # Preserva tabela atual como histórico antes de sobrescrever
    chave_hist = f"historico_inss_{ano_novo - 1}"
    if "inss" in tabelas_atuais and chave_hist not in novo:
        novo[chave_hist] = deepcopy(tabelas_atuais["inss"])
        novo[chave_hist]["fonte"] = novo["_meta"].get("fonte_inss", "")

    # Reajusta faixas INSS
    if "inss" in novo:
        novo["inss"]["ano_referencia"] = ano_novo
        for faixa in novo["inss"].get("faixas", []):
            teto_novo = round(faixa["teto"] * fator, 2)
            faixa["teto"] = teto_novo
            # Atualiza descrição
            faixa["descricao"] = (
                f"Estimativa {ano_novo} — confirme na portaria oficial"
            )
        if "teto_contribuicao" in novo["inss"]:
            novo["inss"]["teto_contribuicao"] = round(
                novo["inss"]["faixas"][-1]["teto"], 2
            )

    # Atualiza salário mínimo
    if "outros" in novo:
        if salario_minimo_novo:
            novo["outros"]["salario_minimo"] = salario_minimo_novo
        else:
            novo["outros"]["salario_minimo"] = round(
                novo["outros"].get("salario_minimo", 1621.0) * fator, 2
            )

    return novo
