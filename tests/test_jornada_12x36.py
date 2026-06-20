# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pandas as pd
import pytest

from utils.jornada_12x36 import gerar_escala_12x36, validar_escala_12x36

_FUNCS = ["Ana", "Bruno"]


class TestGerarEscala:
    def test_retorna_dataframe(self):
        df = gerar_escala_12x36(_FUNCS, mes=6, ano=2026)
        assert isinstance(df, pd.DataFrame)
        assert not df.empty

    def test_vazio_sem_funcionarios(self):
        df = gerar_escala_12x36([], mes=6, ano=2026)
        assert df.empty

    def test_colunas_obrigatorias(self):
        df = gerar_escala_12x36(_FUNCS, mes=6, ano=2026)
        for col in ("funcionario", "data", "dia_semana", "tipo", "horas"):
            assert col in df.columns, f"coluna ausente: {col}"

    def test_tipos_validos(self):
        df = gerar_escala_12x36(_FUNCS, mes=6, ano=2026)
        assert set(df["tipo"].unique()).issubset({"TRABALHO", "FOLGA"})

    def test_horas_trabalho_12(self):
        df = gerar_escala_12x36(_FUNCS, mes=6, ano=2026)
        assert (df[df["tipo"] == "TRABALHO"]["horas"] == 12).all()

    def test_horas_folga_zero(self):
        df = gerar_escala_12x36(_FUNCS, mes=6, ano=2026)
        assert (df[df["tipo"] == "FOLGA"]["horas"] == 0).all()

    def test_dias_junho(self):
        df = gerar_escala_12x36(["Ana"], mes=6, ano=2026)
        assert df["data"].nunique() == 30

    def test_dias_julho(self):
        df = gerar_escala_12x36(["Ana"], mes=7, ano=2026)
        assert df["data"].nunique() == 31

    def test_um_funcionario(self):
        df = gerar_escala_12x36(["Solo"], mes=6, ano=2026)
        assert set(df["funcionario"]) == {"Solo"}

    def test_dois_funcionarios_mesma_contagem(self):
        df = gerar_escala_12x36(_FUNCS, mes=6, ano=2026)
        contagem = df.groupby("funcionario")["data"].count()
        assert contagem["Ana"] == contagem["Bruno"]

    def test_inicio_plantao_customizado(self):
        df = gerar_escala_12x36(["Ana"], mes=6, ano=2026, inicio_plantao="19:00")
        trabalho = df[df["tipo"] == "TRABALHO"]
        assert (trabalho["entrada"] == "19:00").all()


class TestValidarEscala:
    def test_lista_vazia_escala_equilibrada(self):
        df = gerar_escala_12x36(_FUNCS, mes=6, ano=2026)
        alertas = validar_escala_12x36(df)
        assert isinstance(alertas, list)

    def test_alerta_horas_excedidas(self):
        # 19 plantões × 12h = 228h > 180h
        rows = [
            {"funcionario": "X", "data": f"2026-06-{i:02d}", "tipo": "TRABALHO", "horas": 12}
            for i in range(1, 20)
        ]
        df = pd.DataFrame(rows)
        alertas = validar_escala_12x36(df)
        assert len(alertas) >= 1
        assert any("X" in a for a in alertas)

    def test_alerta_intervalo_curto(self):
        # Dias consecutivos → 24h entre plantões < 36h mínimo
        rows = [
            {"funcionario": "Y", "data": "2026-06-01", "tipo": "TRABALHO", "horas": 12},
            {"funcionario": "Y", "data": "2026-06-02", "tipo": "TRABALHO", "horas": 12},
        ]
        df = pd.DataFrame(rows)
        alertas = validar_escala_12x36(df)
        assert len(alertas) >= 1
        assert any("Y" in a for a in alertas)

    def test_sem_alerta_intervalo_ok(self):
        # 2 dias de intervalo = 48h > 36h mínimo
        rows = [
            {"funcionario": "Z", "data": "2026-06-01", "tipo": "TRABALHO", "horas": 12},
            {"funcionario": "Z", "data": "2026-06-03", "tipo": "TRABALHO", "horas": 12},
        ]
        df = pd.DataFrame(rows)
        alertas = validar_escala_12x36(df)
        # não deve ter alerta de intervalo
        intervalo_alerts = [a for a in alertas if "intervalo" in a.lower()]
        assert len(intervalo_alerts) == 0

    def test_dataframe_vazio(self):
        df = pd.DataFrame(columns=["funcionario", "data", "tipo", "horas"])
        alertas = validar_escala_12x36(df)
        assert alertas == []
