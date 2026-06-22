# -*- coding: utf-8 -*-
"""Testes para utils/wbgt.py — monitoramento calor NR-15."""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.wbgt import (
    calcular_wbgt, avaliar_exposicao, _LIMITES_NR15,
    criar_tabela_wbgt, registrar_leitura, listar_leituras,
    contar_criticos_hoje, REGIMES_TRABALHO,
)


@pytest.fixture
def db(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"

    def _conn():
        import contextlib

        @contextlib.contextmanager
        def _ctx():
            conn = sqlite3.connect(str(db_file))
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

        return _ctx()

    monkeypatch.setattr("utils.wbgt.get_connection", _conn)
    criar_tabela_wbgt()
    return db_file


# ── calcular_wbgt ─────────────────────────────────────────────────────────────

class TestCalcularWbgt:
    def test_com_sol_formula_correta(self):
        # WBGT = 0.7*tbu + 0.2*tg + 0.1*tbs
        result = calcular_wbgt(tbu=26.0, tg=40.0, tbs=32.0, com_radiacao_solar=True)
        expected = round(0.7 * 26 + 0.2 * 40 + 0.1 * 32, 2)
        assert result == expected

    def test_sem_sol_formula_correta(self):
        # WBGT = 0.7*tbu + 0.3*tg
        result = calcular_wbgt(tbu=26.0, tg=40.0, com_radiacao_solar=False)
        expected = round(0.7 * 26 + 0.3 * 40, 2)
        assert result == expected

    def test_retorna_float(self):
        assert isinstance(calcular_wbgt(25.0, 35.0, 30.0), float)

    def test_arredonda_2_casas(self):
        result = calcular_wbgt(25.1, 38.7, 31.3, True)
        assert len(str(result).split(".")[-1]) <= 2

    def test_wbgt_igual_tbu_sem_globo(self):
        # tg = tbu, tbs = tbu → WBGT ≈ tbu independente do modo
        result = calcular_wbgt(25.0, 25.0, 25.0, True)
        assert result == 25.0


# ── avaliar_exposicao ─────────────────────────────────────────────────────────

class TestAvaliarExposicao:
    def test_ok_abaixo_limite_continuo(self):
        # Pesado: limite_continuo = 25.0
        aval = avaliar_exposicao(24.9, "Pesado")
        assert aval["status"] == "OK"

    def test_ok_exato_limite_continuo(self):
        aval = avaliar_exposicao(25.0, "Pesado")
        assert aval["status"] == "OK"

    def test_alerta_acima_limite_continuo(self):
        aval = avaliar_exposicao(25.5, "Pesado")
        assert aval["status"] == "ALERTA"

    def test_critico_acima_maximo(self):
        # Pesado: maior limite é 30.0 (25_75) → acima = CRITICO
        aval = avaliar_exposicao(30.1, "Pesado")
        assert aval["status"] == "CRITICO"

    def test_retorna_regime_recomendado(self):
        aval = avaliar_exposicao(26.0, "Pesado")
        assert "regime_recomendado" in aval
        assert aval["regime_recomendado"]  # não vazio

    def test_leve_tem_limite_mais_alto(self):
        # Leve: limite_continuo=30.5 → 28°C OK; Pesado: 28°C já acima de 27.9 (50_50) → ALERTA
        aval_leve = avaliar_exposicao(28.0, "Leve")
        aval_pesado = avaliar_exposicao(28.0, "Pesado")
        assert aval_leve["status"] == "OK"
        assert aval_pesado["status"] == "ALERTA"

    def test_regime_invalido_usa_pesado(self):
        # Fallback para Pesado se regime não existe
        aval = avaliar_exposicao(24.0, "Ultralight")
        assert aval["status"] == "OK"

    def test_mensagem_presente(self):
        aval = avaliar_exposicao(20.0, "Moderado")
        assert "mensagem" in aval and aval["mensagem"]

    def test_cor_ok_verde(self):
        aval = avaliar_exposicao(20.0, "Leve")
        assert aval["cor"] == "green"

    def test_cor_critico_vermelho(self):
        aval = avaliar_exposicao(99.0, "Pesado")
        assert aval["cor"] == "red"


# ── Limites NR-15 ─────────────────────────────────────────────────────────────

class TestLimitesNR15:
    def test_tres_regimes(self):
        assert len(_LIMITES_NR15) == 3

    def test_regimes_corretos(self):
        assert set(REGIMES_TRABALHO) == {"Leve", "Moderado", "Pesado"}

    def test_leve_continuo_305(self):
        assert _LIMITES_NR15["Leve"]["continuo"] == 30.5

    def test_moderado_continuo_267(self):
        assert _LIMITES_NR15["Moderado"]["continuo"] == 26.7

    def test_pesado_continuo_250(self):
        assert _LIMITES_NR15["Pesado"]["continuo"] == 25.0

    def test_limites_crescentes_por_regime_pausa(self):
        for regime in _LIMITES_NR15.values():
            assert regime["continuo"] <= regime["75_25"] <= regime["50_50"] <= regime["25_75"]


# ── DB ────────────────────────────────────────────────────────────────────────

class TestRegistrarLeitura:
    def test_registra_e_retorna_dict(self, db):
        r = registrar_leitura(
            data="2026-01-15", hora="08:00", local="Campo",
            regime="Pesado", tbs=32.0, tbu=26.0, tg=40.0,
            com_sol=True, operador="Técnico",
        )
        assert "wbgt" in r
        assert "status" in r
        assert r["wbgt"] > 0

    def test_wbgt_calculado_correto(self, db):
        r = registrar_leitura(
            data="2026-01-15", hora="08:00", local="A",
            regime="Pesado", tbs=32.0, tbu=26.0, tg=40.0,
            com_sol=True, operador="X",
        )
        expected = calcular_wbgt(26.0, 40.0, 32.0, True)
        assert r["wbgt"] == expected

    def test_listar_retorna_df(self, db):
        from datetime import date as _date
        today = str(_date.today())
        registrar_leitura(today,"08:00","A","Pesado",32.0,26.0,40.0,True,"X")
        df = listar_leituras(dias=1)
        assert not df.empty
        assert "wbgt" in df.columns
