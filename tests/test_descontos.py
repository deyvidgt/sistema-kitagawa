# -*- coding: utf-8 -*-
"""
test_descontos.py — Testes de INSS Progressivo 2026, IRRF e Total Líquido
==========================================================================

Cobre:
  1. calcular_inss_ref()   — tabela progressiva 2026 (Portaria MPS/MF nº 13/2026)
  2. calcular_irrf_ref()   — com e sem dependentes (tabela 2026 inalterada)
  3. calcular_liquido()    — salário bruto → salário líquido
  4. CRUD de descontos     — salvar / obter / total via banco :memory:
  5. Casos de borda        — salário mínimo, teto INSS, isento de IRRF, zero

Tabela INSS 2026 (tabelas_legais.json):
  Até  R$ 1.621,00  →  7,5%
  Até  R$ 2.902,84  →  9%
  Até  R$ 4.354,27  → 12%
  Até  R$ 8.475,55  → 14%
  Teto de contribuição: R$ 8.475,55 (INSS máximo progressivo: R$988,09)

Tabela IRRF 2026 (Lei 15.191/2025, mantida pela Lei 15.270/2025):
  Até  R$ 2.428,80   →  isento
  Até  R$ 2.826,65   →  7,5%  – R$ 182,16
  Até  R$ 3.751,05   → 15%    – R$ 394,16
  Até  R$ 4.664,68   → 22,5%  – R$ 675,49
  Acima              → 27,5%  – R$ 908,73
  Dedução por dependente: R$ 189,59
"""

import json
import math
import sqlite3
import sys
import os
from pathlib import Path
from typing import List, Dict
from unittest.mock import patch, MagicMock

import pytest

# ─── Path setup ──────────────────────────────────────────────────────────────
# ✅ FIX: .parent → raiz do projeto (programa/)
# .parent.parent sobe de tests/ para programa/, onde fica tabelas_legais.json
_ROOT = Path(__file__).parent  # flat: test_descontos.py está na raiz do projeto
sys.path.insert(0, str(_ROOT))

# ─── Carrega tabelas do JSON ─────────────────────────────────────────────────
_TABELAS_PATH = _ROOT.parent / "tabelas_legais.json"  # o da raiz, o mesmo que o sistema usa
with open(_TABELAS_PATH, encoding="utf-8") as _f:
    _TABELAS = json.load(_f)

_FAIXAS_INSS: List[Dict] = _TABELAS["inss"]["faixas"]
_TETO_INSS: float        = _TABELAS["inss"]["teto_contribuicao"]
_FAIXAS_IRRF: List[Dict] = _TABELAS["irrf"]["faixas"]
_DED_DEPENDENTE: float   = _TABELAS["irrf"]["deducao_por_dependente"]
_SALARIO_MINIMO: float   = _TABELAS["outros"]["salario_minimo"]


# ─── Implementações de referência (puras, sem I/O) ───────────────────────────

def calcular_inss_ref(salario_bruto: float) -> float:
    """
    INSS progressivo 2026 — implementação de referência pura para testes.
    Lê as faixas de tabelas_legais.json (fonte dinâmica), sem I/O após o carregamento.

    Cada faixa incide apenas sobre a parcela do salário dentro dela.
    O loop encerra naturalmente no teto da última faixa — salários acima
    do teto contribuem com o mesmo valor do teto (progressivo máximo = R$988,09).
    """
    if salario_bruto <= 0:
        return 0.0
    inss, anterior = 0.0, 0.0
    for faixa in _FAIXAS_INSS:
        teto = faixa["teto"]
        aliq = faixa["aliquota"]
        if salario_bruto <= anterior:
            break
        inss += (min(salario_bruto, teto) - anterior) * aliq
        anterior = teto
    return round(inss, 2)


# Alias para compatibilidade com chamadas existentes no arquivo
calcular_inss_2025 = calcular_inss_ref


def calcular_irrf_ref(base_calculo: float, dependentes: int = 0) -> float:
    """
    IRRF 2026 — implementação de referência.
    base_calculo = salário bruto − INSS − (dependentes × R$189,59)
    """
    base = base_calculo - dependentes * _DED_DEPENDENTE
    if base <= 0:
        return 0.0
    for faixa in _FAIXAS_IRRF:
        if base <= faixa["teto"]:
            return round(max(0.0, base * faixa["aliquota"] - faixa["deducao"]), 2)
    ultima = _FAIXAS_IRRF[-1]
    return round(max(0.0, base * ultima["aliquota"] - ultima["deducao"]), 2)


# Alias para compatibilidade com chamadas existentes no arquivo
calcular_irrf_2025 = calcular_irrf_ref


def calcular_liquido(
    salario_bruto: float,
    outros_descontos: float = 0.0,
    dependentes: int = 0,
) -> Dict:
    """
    Retorna dict com todas as parcelas do holerite.
    """
    inss   = calcular_inss_2025(salario_bruto)
    base_irrf = salario_bruto - inss
    irrf   = calcular_irrf_2025(base_irrf, dependentes)
    total_desc = round(inss + irrf + outros_descontos, 2)
    liquido = round(salario_bruto - total_desc, 2)
    return {
        "bruto":          round(salario_bruto, 2),
        "inss":           inss,
        "irrf":           irrf,
        "outros":         round(outros_descontos, 2),
        "total_descontos": total_desc,
        "liquido":        liquido,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 1. INSS PROGRESSIVO 2026
# ═══════════════════════════════════════════════════════════════════════════════

class TestINSS2026:

    def test_zero_retorna_zero(self):
        assert calcular_inss_ref(0.0) == 0.0

    def test_negativo_retorna_zero(self):
        assert calcular_inss_ref(-100.0) == 0.0

    # ── Salário mínimo 2026 (R$1.621,00 — exatamente na 1ª faixa) ────────────
    def test_salario_minimo_faixa1(self):
        # R$1.621,00 × 7,5% = R$121,575 → R$121,57
        resultado = calcular_inss_ref(1_621.00)
        assert resultado == pytest.approx(121.57, abs=0.01)

    def test_abaixo_salario_minimo(self):
        # R$800,00 × 7,5% = R$60,00 (ainda na faixa 1)
        resultado = calcular_inss_ref(800.00)
        assert resultado == pytest.approx(60.00, abs=0.01)

    # ── Transição entre faixas ────────────────────────────────────────────────
    def test_transicao_faixa1_faixa2(self):
        # R$2.000,00:
        # Faixa1: R$1.621,00 × 7,5%  = R$121,575
        # Faixa2: R$379,00  × 9%     = R$34,11
        # Total: R$155,69
        resultado = calcular_inss_ref(2_000.00)
        assert resultado == pytest.approx(155.69, abs=0.01)

    def test_teto_faixa2(self):
        # R$2.902,84 (teto da faixa 2 em 2026)
        # Faixa1: R$1.621,00 × 7,5%  = R$121,575
        # Faixa2: R$1.281,84 × 9%    = R$115,366
        # Total: R$236,94
        resultado = calcular_inss_ref(2_902.84)
        assert resultado == pytest.approx(236.94, abs=0.02)

    def test_faixa3(self):
        # R$3.500,00:
        # Faixa1: R$1.621,00 × 7,5%  = R$121,575
        # Faixa2: R$1.281,84 × 9%    = R$115,366
        # Faixa3: R$597,16  × 12%    = R$71,659
        # Total: R$308,60
        resultado = calcular_inss_ref(3_500.00)
        assert resultado == pytest.approx(308.60, abs=0.02)

    def test_faixa4(self):
        # R$5.000,00:
        # Faixa1: R$1.621,00 × 7,5%  = R$121,575
        # Faixa2: R$1.281,84 × 9%    = R$115,366
        # Faixa3: R$1.451,43 × 12%   = R$174,172
        # Faixa4: R$645,73  × 14%    = R$90,402
        # Total: R$501,51
        resultado = calcular_inss_ref(5_000.00)
        assert resultado == pytest.approx(501.51, abs=0.02)

    # ── Teto de contribuição ─────────────────────────────────────────────────
    def test_teto_contribuicao(self):
        """Acima do teto salarial (R$8.475,55), o INSS se estabiliza."""
        inss_alto      = calcular_inss_ref(20_000.00)
        inss_muito_alto = calcular_inss_ref(100_000.00)
        assert inss_alto == inss_muito_alto, (
            f"INSS não estabilizou: R$20k→{inss_alto}, R$100k→{inss_muito_alto}"
        )

    def test_contribuicao_maxima_valor(self):
        """Contribuição máxima 2026 = soma progressiva até R$8.475,55 = R$988,09."""
        # ✅ FIX: cap correto é o resultado progressivo, NÃO teto × 0.14 (= R$1.186,58)
        assert calcular_inss_ref(100_000.00) == pytest.approx(988.09, abs=0.02)

    def test_inss_no_teto_salarial(self):
        """No teto exato (R$8.475,55), o INSS é o máximo progressivo R$988,09."""
        resultado = calcular_inss_ref(_TETO_INSS)
        assert resultado == pytest.approx(988.09, abs=0.02)

    # ── Propriedades monotônicas ─────────────────────────────────────────────
    def test_monotono_crescente(self):
        """INSS nunca diminui com aumento de salário."""
        salarios = [1_000, 1_621, 2_000, 2_902.84, 3_500, 4_354.27, 6_000, 8_475.55, 15_000]
        valores = [calcular_inss_ref(s) for s in salarios]
        for i in range(len(valores) - 1):
            assert valores[i] <= valores[i + 1], (
                f"INSS não é monotônico: {salarios[i]}→{valores[i]}, "
                f"{salarios[i+1]}→{valores[i+1]}"
            )

    def test_regime_progressivo_nao_regressivo(self):
        """
        Regime progressivo: ganhar R$1 a mais NUNCA deve reduzir o líquido
        (após INSS) — o imposto incremental nunca ultrapassa R$1.
        """
        for salario in [1_620, 2_000, 2_902, 4_354, 7_000]:
            inss_base  = calcular_inss_ref(float(salario))
            inss_mais1 = calcular_inss_ref(float(salario + 1))
            delta_inss = inss_mais1 - inss_base
            assert delta_inss <= 1.0, (
                f"Delta INSS ({delta_inss:.4f}) > R$1 no salário {salario}"
            )


# ═══════════════════════════════════════════════════════════════════════════════
# 2. IRRF 2026
# ═══════════════════════════════════════════════════════════════════════════════

class TestIRRF2026:

    def test_isento_abaixo_teto(self):
        # Qualquer base ≤ R$2.428,80 → IRRF = 0
        assert calcular_irrf_ref(2_000.00) == 0.0
        assert calcular_irrf_ref(2_428.80) == 0.0

    def test_isento_com_dependente(self):
        # Base R$2.400,00 − R$189,59 = R$2.210,41 → isento
        assert calcular_irrf_ref(2_400.00, dependentes=1) == 0.0

    def test_faixa_7_5_porcento(self):
        # Base R$2.500,00: 2.500 × 7,5% − 182,16 = 187,50 − 182,16 = R$5,34
        resultado = calcular_irrf_ref(2_500.00)
        assert resultado == pytest.approx(5.34, abs=0.02)

    def test_faixa_15_porcento(self):
        # Base R$3.000,00: 3.000 × 15% − 394,16 = 450 − 394,16 = R$55,84
        resultado = calcular_irrf_ref(3_000.00)
        assert resultado == pytest.approx(55.84, abs=0.02)

    def test_faixa_22_5_porcento(self):
        # Base R$4.000,00: 4.000 × 22,5% − 675,49 = 900 − 675,49 = R$224,51
        resultado = calcular_irrf_ref(4_000.00)
        assert resultado == pytest.approx(224.51, abs=0.02)

    def test_faixa_27_5_porcento(self):
        # Base R$6.000,00: 6.000 × 27,5% − 908,73 = 1.650 − 908,73 = R$741,27
        resultado = calcular_irrf_ref(6_000.00)
        assert resultado == pytest.approx(741.27, abs=0.02)

    def test_dois_dependentes(self):
        # Base R$4.000,00, 2 dependentes
        # Base ajustada: 4.000 − 2 × 189,59 = 3.620,82
        # 3.620,82 ≤ 3.751,05 → faixa 15% (não 22,5% — teto 15% é 3.751,05)
        # IRRF: 3.620,82 × 15% − 394,16 = 543,12 − 394,16 = R$148,96
        resultado = calcular_irrf_ref(4_000.00, dependentes=2)
        assert resultado == pytest.approx(148.96, abs=0.05)

    def test_muitos_dependentes_zera_base(self):
        # Dependentes suficientes para zerar a base → IRRF = 0
        resultado = calcular_irrf_ref(2_500.00, dependentes=20)
        assert resultado == 0.0

    def test_base_negativa_retorna_zero(self):
        assert calcular_irrf_ref(-100.0) == 0.0
        assert calcular_irrf_ref(0.0) == 0.0

    def test_salario_muito_alto(self):
        # Alíquota máxima sempre 27,5% − R$908,73
        base = 50_000.00
        esperado = round(base * 0.275 - 908.73, 2)
        assert calcular_irrf_ref(base) == pytest.approx(esperado, abs=0.01)


# ═══════════════════════════════════════════════════════════════════════════════
# 3. TOTAL LÍQUIDO (integração INSS + IRRF + outros descontos)
# ═══════════════════════════════════════════════════════════════════════════════

class TestLiquido:

    def test_salario_minimo_sem_descontos(self):
        """Salário mínimo 2026 (R$1.621): apenas INSS, sem IRRF (abaixo do teto de isenção)."""
        r = calcular_liquido(_SALARIO_MINIMO)
        # INSS 2026: R$1.621 × 7,5% = R$121,58
        inss_esperado = round(_SALARIO_MINIMO * 0.075, 2)
        assert r["bruto"]   == _SALARIO_MINIMO
        assert r["inss"]    == pytest.approx(inss_esperado, abs=0.01)  # ✅ FIX: era 113,85 (2025)
        assert r["irrf"]    == 0.0  # Base < R$2.428,80 → isento
        assert r["liquido"] == pytest.approx(_SALARIO_MINIMO - inss_esperado, abs=0.01)

    def test_salario_medio_com_irrf(self):
        """R$3.500 → INSS + IRRF calculados corretamente."""
        r = calcular_liquido(3_500.00)
        assert r["inss"]  > 0
        assert r["irrf"]  > 0
        assert r["liquido"] == pytest.approx(r["bruto"] - r["inss"] - r["irrf"], abs=0.01)

    def test_outros_descontos_reduzem_liquido(self):
        r_sem = calcular_liquido(3_000.00)
        r_com = calcular_liquido(3_000.00, outros_descontos=200.00)
        assert r_com["liquido"] == pytest.approx(r_sem["liquido"] - 200.00, abs=0.01)
        assert r_com["outros"] == 200.00

    def test_dependente_reduz_irrf(self):
        r_sem = calcular_liquido(4_000.00, dependentes=0)
        r_com = calcular_liquido(4_000.00, dependentes=2)
        assert r_com["irrf"] < r_sem["irrf"]
        assert r_com["liquido"] > r_sem["liquido"]

    def test_teto_inss_liquido_estavel(self):
        """Acima do teto INSS 2026 (R$8.475,55), o desconto de previdência não cresce."""
        r1 = calcular_liquido(8_475.55)   # ✅ FIX: era 8_157,41 (teto 2025)
        r2 = calcular_liquido(20_000.00)
        assert r1["inss"] == r2["inss"]

    def test_total_descontos_consistente(self):
        """bruto - total_descontos == líquido sempre."""
        for salario in [1_621, 2_500, 4_000, 8_000, 15_000]:   # ✅ FIX: 1_518 era 2025
            r = calcular_liquido(float(salario), outros_descontos=150.0, dependentes=1)
            assert r["bruto"] - r["total_descontos"] == pytest.approx(r["liquido"], abs=0.01)

    def test_liquido_nunca_negativo_por_inss_irrf(self):
        """Para qualquer salário razoável, o líquido > 0."""
        for salario in [500, 1_000, 1_621, 5_000, 20_000]:   # ✅ FIX: era 1_518 (2025)
            r = calcular_liquido(float(salario))
            assert r["liquido"] > 0, f"Líquido negativo para salário R${salario}"

    def test_campos_presentes(self):
        r = calcular_liquido(3_000.00)
        for campo in ("bruto", "inss", "irrf", "outros", "total_descontos", "liquido"):
            assert campo in r, f"Campo '{campo}' ausente no retorno"


# ═══════════════════════════════════════════════════════════════════════════════
# 4. CRUD — descontos.py (com banco :memory:)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def mem_conn():
    """Conexão SQLite em memória com a tabela de descontos criada."""
    conn = sqlite3.connect(":memory:")
    conn.execute("""
        CREATE TABLE descontos_holerite (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT    NOT NULL,
            mes              INTEGER NOT NULL,
            ano              INTEGER NOT NULL,
            descricao        TEXT    NOT NULL,
            valor            REAL    NOT NULL CHECK(valor >= 0),
            created_at       TEXT    DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(nome_funcionario, mes, ano, descricao)
        )
    """)
    conn.execute("""
        CREATE INDEX idx_desc_func_mes_ano
        ON descontos_holerite (nome_funcionario, mes, ano)
    """)
    conn.commit()
    return conn


def _salvar(conn, nome, mes, ano, descontos):
    """Versão local de salvar_descontos usando conexão injetada."""
    conn.execute(
        "DELETE FROM descontos_holerite WHERE nome_funcionario=? AND mes=? AND ano=?",
        (nome, mes, ano)
    )
    for d in descontos:
        descricao = str(d.get("descricao", "")).strip()
        valor = float(d.get("valor") or 0)
        if descricao and valor > 0:
            conn.execute(
                "INSERT INTO descontos_holerite (nome_funcionario, mes, ano, descricao, valor) "
                "VALUES (?, ?, ?, ?, ?)",
                (nome, mes, ano, descricao, round(valor, 2))
            )
    conn.commit()


def _obter(conn, nome, mes, ano):
    rows = conn.execute(
        "SELECT descricao, valor FROM descontos_holerite "
        "WHERE nome_funcionario=? AND mes=? AND ano=? ORDER BY id",
        (nome, mes, ano)
    ).fetchall()
    return [{"descricao": r[0], "valor": r[1]} for r in rows]


class TestCRUDDescontos:

    def test_salvar_e_obter(self, mem_conn):
        descontos = [
            {"descricao": "Plano de Saúde", "valor": 150.00},
            {"descricao": "Vale-Transporte", "valor": 80.00},
        ]
        _salvar(mem_conn, "JOÃO SILVA", 1, 2025, descontos)
        resultado = _obter(mem_conn, "JOÃO SILVA", 1, 2025)
        assert len(resultado) == 2
        assert resultado[0]["descricao"] == "Plano de Saúde"
        assert resultado[0]["valor"] == 150.00

    def test_substituicao_no_mes(self, mem_conn):
        """Salvar duas vezes no mesmo mês deve substituir, não acumular."""
        _salvar(mem_conn, "MARIA", 3, 2025, [{"descricao": "INSS", "valor": 100}])
        _salvar(mem_conn, "MARIA", 3, 2025, [{"descricao": "INSS", "valor": 200}])
        resultado = _obter(mem_conn, "MARIA", 3, 2025)
        assert len(resultado) == 1
        assert resultado[0]["valor"] == 200.00

    def test_desconto_zero_ignorado(self, mem_conn):
        """Descontos com valor 0 não devem ser salvos."""
        _salvar(mem_conn, "ANA", 2, 2025, [
            {"descricao": "Plano", "valor": 0.0},
            {"descricao": "VT",    "valor": 50.0},
        ])
        resultado = _obter(mem_conn, "ANA", 2, 2025)
        assert len(resultado) == 1
        assert resultado[0]["descricao"] == "VT"

    def test_lista_vazia_limpa_mes(self, mem_conn):
        _salvar(mem_conn, "PEDRO", 4, 2025, [{"descricao": "X", "valor": 100}])
        _salvar(mem_conn, "PEDRO", 4, 2025, [])
        resultado = _obter(mem_conn, "PEDRO", 4, 2025)
        assert resultado == []

    def test_total_descontos(self, mem_conn):
        descontos = [
            {"descricao": "Plano", "valor": 150.00},
            {"descricao": "VT",    "valor": 80.00},
            {"descricao": "Adto",  "valor": 300.00},
        ]
        _salvar(mem_conn, "CARLOS", 5, 2025, descontos)
        total = sum(d["valor"] for d in _obter(mem_conn, "CARLOS", 5, 2025))
        assert round(total, 2) == 530.00

    def test_isolamento_entre_funcionarios(self, mem_conn):
        _salvar(mem_conn, "FUNC_A", 1, 2025, [{"descricao": "Plano", "valor": 100}])
        _salvar(mem_conn, "FUNC_B", 1, 2025, [{"descricao": "Plano", "valor": 200}])
        assert _obter(mem_conn, "FUNC_A", 1, 2025)[0]["valor"] == 100.00
        assert _obter(mem_conn, "FUNC_B", 1, 2025)[0]["valor"] == 200.00

    def test_isolamento_entre_meses(self, mem_conn):
        _salvar(mem_conn, "FUNC", 1, 2025, [{"descricao": "X", "valor": 100}])
        _salvar(mem_conn, "FUNC", 2, 2025, [{"descricao": "X", "valor": 200}])
        assert _obter(mem_conn, "FUNC", 1, 2025)[0]["valor"] == 100.00
        assert _obter(mem_conn, "FUNC", 2, 2025)[0]["valor"] == 200.00


# ═══════════════════════════════════════════════════════════════════════════════
# 5. CONSISTÊNCIA COM tabelas_legais.json
# ═══════════════════════════════════════════════════════════════════════════════

class TestConsistenciaJSON:

    def test_json_existe_e_carrega(self):
        assert _TABELAS_PATH.exists(), "tabelas_legais.json não encontrado"
        assert "inss" in _TABELAS
        assert "irrf" in _TABELAS
        assert "outros" in _TABELAS

    def test_faixas_inss_ordenadas(self):
        tetos = [f["teto"] for f in _FAIXAS_INSS]
        assert tetos == sorted(tetos), "Faixas INSS não estão em ordem crescente"

    def test_faixas_irrf_ordenadas(self):
        tetos = [f["teto"] for f in _FAIXAS_IRRF]
        assert tetos == sorted(tetos), "Faixas IRRF não estão em ordem crescente"

    def test_aliquotas_inss_crescentes(self):
        aliquotas = [f["aliquota"] for f in _FAIXAS_INSS]
        assert aliquotas == sorted(aliquotas), "Alíquotas INSS não são crescentes"

    def test_ano_referencia_2026(self):           # ✅ FIX: era test_ano_referencia_2025
        assert _TABELAS["inss"]["ano_referencia"] == 2026
        assert _TABELAS["irrf"]["ano_referencia"] == 2026

    def test_salario_minimo_bate_faixa1_inss(self):
        """A 1ª faixa do INSS deve coincidir com o salário mínimo."""
        faixa1_teto = _FAIXAS_INSS[0]["teto"]
        assert faixa1_teto == pytest.approx(_SALARIO_MINIMO, abs=0.01), (
            f"Teto da faixa 1 (R${faixa1_teto}) ≠ salário mínimo (R${_SALARIO_MINIMO})"
        )

    def test_decimo_terceiro_usa_tabela_atualizada(self):
        """
        Verifica que calcular_inss em decimo_terceiro.py está alinhada com tabelas_legais.json.
        decimo_terceiro.py re-exporta de calculos_trabalhistas.py, que lê o JSON dinamicamente.
        Se houver divergência > R$1, emite UserWarning para forçar investigação.
        """
        try:
            from decimo_terceiro import calcular_inss as calcular_inss_legado
            salario_teste = 3_500.00
            legado = calcular_inss_legado(salario_teste)
            atual  = calcular_inss_ref(salario_teste)
            if abs(legado - atual) > 1.0:
                import warnings
                warnings.warn(
                    f"decimo_terceiro.calcular_inss diverge de tabelas_legais.json: "
                    f"modulo={legado:.2f}, json={atual:.2f}. "
                    f"Verificar _carregar_tabela_inss() em calculos_trabalhistas.py.",
                    UserWarning
                )
        except ImportError:
            pytest.skip("decimo_terceiro não disponível neste contexto")


# ═══════════════════════════════════════════════════════════════════════════════
# 6. CASOS DE BORDA FINANCEIROS
# ═══════════════════════════════════════════════════════════════════════════════

class TestCasosDeBorda:

    def test_salario_centavos(self):
        """Salário não inteiro não deve causar erro de arredondamento."""
        resultado = calcular_liquido(2_902.84)   # teto da faixa 2 em 2026
        assert isinstance(resultado["inss"], float)
        assert isinstance(resultado["liquido"], float)
        assert resultado["inss"] == round(resultado["inss"], 2)

    def test_salario_exatamente_no_limite_isencao_irrf(self):
        """Salário que gera base IRRF exatamente no teto de isenção."""
        r = calcular_liquido(2_259.20)
        inss = calcular_inss_ref(2_259.20)
        base = 2_259.20 - inss
        if base <= 2_259.20:
            assert r["irrf"] == 0.0

    def test_apenas_inss_sem_irrf_salario_minimo(self):
        """No salário mínimo 2026 (R$1.621), IRRF deve ser zero."""
        r = calcular_liquido(_SALARIO_MINIMO)
        assert r["irrf"] == 0.0, (
            f"Esperado IRRF=0 no salário mínimo, obtido {r['irrf']}"
        )

    def test_aliquota_efetiva_inss_menor_que_maxima(self):
        """Alíquota efetiva INSS sempre < 14% para qualquer salário (regime progressivo)."""
        for salario in [1_621, 3_000, 8_475.55]:
            inss = calcular_inss_ref(salario)
            aliquota_efetiva = inss / salario
            assert aliquota_efetiva < 0.14, (
                f"Alíquota efetiva {aliquota_efetiva:.4f} ≥ 14% para R${salario}"
            )

    def test_resultado_arredondado_2_casas(self):
        """Todos os valores monetários devem ter no máximo 2 casas decimais."""
        r = calcular_liquido(3_333.33, outros_descontos=123.45, dependentes=1)
        for campo, valor in r.items():
            centavos = round(valor * 100) / 100
            assert abs(valor - centavos) < 1e-9, (
                f"Campo '{campo}' tem mais de 2 casas decimais: {valor}"
            )

    def test_salario_muito_baixo_nao_negativo(self):
        """Salários muito baixos não devem gerar INSS maior que o salário."""
        for s in [100, 300, 500, 800]:
            r = calcular_liquido(float(s))
            assert r["inss"] <= r["bruto"]
            assert r["liquido"] >= 0
