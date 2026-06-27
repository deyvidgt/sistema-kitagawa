# -*- coding: utf-8 -*-
"""
tests/test_assistente_folha.py
==============================
Testes para utils/assistente_folha.py.

Cobre:
  - apurar_ponto()        — agrega horas/faltas do mês; empty quando sem registros
  - calcular_previa()     — colunas obrigatórias; liquido >= 0; ajustes individuais
  - lancar_folha()        — persiste em folha_mensal; retorna (ok, 0) sem erros
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date

import pandas as pd
import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Banco em memória com schema mínimo
# ─────────────────────────────────────────────────────────────────────────────

def _criar_banco(registros=(), funcionarios=()) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE registros (
            id INTEGER PRIMARY KEY,
            nome TEXT, data TEXT,
            entrada TEXT, saida TEXT,
            normal REAL DEFAULT 0,
            extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0,
            adicional_noturno REAL DEFAULT 0,
            total_horas REAL DEFAULT 0,
            observacao TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            funcionario TEXT
        );
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY,
            nome TEXT,
            salario_base REAL,
            status TEXT DEFAULT 'Ativo'
        );
        CREATE TABLE folha_mensal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario TEXT,
            mes INTEGER, ano INTEGER,
            salario_base REAL,
            proventos_json TEXT,
            descontos_json TEXT,
            fgts REAL,
            liquido REAL,
            status TEXT DEFAULT 'rascunho',
            registrado_por TEXT,
            observacoes TEXT,
            criado_em TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)
    for r in registros:
        conn.execute(
            "INSERT INTO registros (nome, data, entrada, saida, normal, extra_50, extra_100, adicional_noturno) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            r,
        )
    for f in funcionarios:
        conn.execute(
            "INSERT INTO funcionarios (nome, salario_base, status) VALUES (?, ?, 'Ativo')",
            f,
        )
    conn.commit()
    return conn


@contextmanager
def _fake_conn(conn):
    yield conn


# ─────────────────────────────────────────────────────────────────────────────
# apurar_ponto
# ─────────────────────────────────────────────────────────────────────────────

class TestApurarPonto:

    def _run(self, mes, ano, registros=(), funcionarios=(), monkeypatch=None):
        conn = _criar_banco(registros, funcionarios)
        monkeypatch.setattr(
            "utils.assistente_folha.get_connection", lambda: _fake_conn(conn)
        )
        from utils.assistente_folha import apurar_ponto
        return apurar_ponto(mes, ano)

    def test_empty_quando_sem_registros(self, monkeypatch):
        df = self._run(6, 2026, monkeypatch=monkeypatch)
        assert df.empty

    def test_retorna_dataframe(self, monkeypatch):
        regs = [("JOAO", "2026-06-10", "08:00", "17:00", 8.0, 0.0, 0.0, 0.0)]
        funcs = [("JOAO", 3000.0)]
        df = self._run(6, 2026, regs, funcs, monkeypatch)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1

    def test_nome_presente(self, monkeypatch):
        regs = [("MARIA", "2026-06-15", "08:00", "17:00", 8.0, 0.0, 0.0, 0.0)]
        funcs = [("MARIA", 2500.0)]
        df = self._run(6, 2026, regs, funcs, monkeypatch)
        assert "MARIA" in df["nome"].values

    def test_soma_horas_normais(self, monkeypatch):
        regs = [
            ("JOAO", "2026-06-10", "08:00", "17:00", 8.0, 0.0, 0.0, 0.0),
            ("JOAO", "2026-06-11", "08:00", "17:00", 8.0, 0.0, 0.0, 0.0),
        ]
        funcs = [("JOAO", 3000.0)]
        df = self._run(6, 2026, regs, funcs, monkeypatch)
        assert df.iloc[0]["horas_normais"] == pytest.approx(16.0)

    def test_soma_horas_extras(self, monkeypatch):
        regs = [
            ("JOAO", "2026-06-10", "08:00", "18:00", 8.0, 2.0, 0.0, 0.0),
            ("JOAO", "2026-06-11", "08:00", "19:00", 8.0, 2.0, 1.0, 0.0),
        ]
        funcs = [("JOAO", 3000.0)]
        df = self._run(6, 2026, regs, funcs, monkeypatch)
        assert df.iloc[0]["horas_extra50"]  == pytest.approx(4.0)
        assert df.iloc[0]["horas_extra100"] == pytest.approx(1.0)

    def test_conta_faltas(self, monkeypatch):
        regs = [
            ("JOAO", "2026-06-10", None, None,    0.0, 0.0, 0.0, 0.0),  # falta
            ("JOAO", "2026-06-11", "08:00", "17:00", 8.0, 0.0, 0.0, 0.0),
        ]
        funcs = [("JOAO", 3000.0)]
        df = self._run(6, 2026, regs, funcs, monkeypatch)
        assert df.iloc[0]["faltas"] == 1

    def test_ignora_mes_diferente(self, monkeypatch):
        regs = [
            ("JOAO", "2026-05-10", "08:00", "17:00", 8.0, 0.0, 0.0, 0.0),  # maio
        ]
        funcs = [("JOAO", 3000.0)]
        df = self._run(6, 2026, regs, funcs, monkeypatch)  # busca junho
        assert df.empty

    def test_salario_base_do_funcionario(self, monkeypatch):
        regs = [("ANA", "2026-06-10", "08:00", "17:00", 8.0, 0.0, 0.0, 0.0)]
        funcs = [("ANA", 4500.0)]
        df = self._run(6, 2026, regs, funcs, monkeypatch)
        assert df.iloc[0]["salario_base"] == pytest.approx(4500.0)

    def test_multiplos_funcionarios(self, monkeypatch):
        regs = [
            ("JOAO", "2026-06-10", "08:00", "17:00", 8.0, 0.0, 0.0, 0.0),
            ("MARIA", "2026-06-10", "08:00", "17:00", 8.0, 0.0, 0.0, 0.0),
        ]
        funcs = [("JOAO", 3000.0), ("MARIA", 2500.0)]
        df = self._run(6, 2026, regs, funcs, monkeypatch)
        assert len(df) == 2


# ─────────────────────────────────────────────────────────────────────────────
# calcular_previa
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularPrevia:

    def _df(self, nome="JOAO", salario=3000.0, he50=0.0, he100=0.0,
             noturno=0.0, faltas=0):
        return pd.DataFrame([{
            "nome": nome,
            "salario_base": salario,
            "horas_normais": 176.0,
            "horas_extra50": he50,
            "horas_extra100": he100,
            "horas_noturno": noturno,
            "faltas": faltas,
        }])

    def test_retorna_dataframe(self):
        from utils.assistente_folha import calcular_previa
        result = calcular_previa(self._df())
        assert isinstance(result, pd.DataFrame)

    def test_colunas_obrigatorias(self):
        from utils.assistente_folha import calcular_previa
        result = calcular_previa(self._df())
        for col in ("nome", "salario_base", "total_proventos", "inss",
                    "irrf", "fgts", "liquido"):
            assert col in result.columns

    def test_liquido_nao_negativo(self):
        from utils.assistente_folha import calcular_previa
        result = calcular_previa(self._df(salario=1500.0))
        assert result.iloc[0]["liquido"] >= 0.0

    def test_extras_50_aumentam_proventos(self):
        from utils.assistente_folha import calcular_previa
        sem = calcular_previa(self._df()).iloc[0]["total_proventos"]
        com = calcular_previa(self._df(he50=10.0)).iloc[0]["total_proventos"]
        assert com > sem

    def test_extras_100_aumentam_proventos(self):
        from utils.assistente_folha import calcular_previa
        sem = calcular_previa(self._df()).iloc[0]["total_proventos"]
        com = calcular_previa(self._df(he100=5.0)).iloc[0]["total_proventos"]
        assert com > sem

    def test_faltas_reduzem_liquido(self):
        from utils.assistente_folha import calcular_previa
        sem = calcular_previa(self._df()).iloc[0]["liquido"]
        com = calcular_previa(self._df(faltas=2)).iloc[0]["liquido"]
        assert com < sem

    def test_ajuste_periculosidade(self):
        from utils.assistente_folha import calcular_previa
        sem = calcular_previa(self._df()).iloc[0]["total_proventos"]
        com = calcular_previa(
            self._df(),
            ajustes={"JOAO": {"adicional_periculosidade": True}}
        ).iloc[0]["total_proventos"]
        assert com > sem

    def test_empty_df_retorna_empty(self):
        from utils.assistente_folha import calcular_previa
        result = calcular_previa(pd.DataFrame())
        assert result.empty

    def test_multiplos_funcionarios(self):
        from utils.assistente_folha import calcular_previa
        df = pd.DataFrame([
            {"nome": "A", "salario_base": 3000.0, "horas_normais": 176,
             "horas_extra50": 0, "horas_extra100": 0, "horas_noturno": 0, "faltas": 0},
            {"nome": "B", "salario_base": 2500.0, "horas_normais": 176,
             "horas_extra50": 0, "horas_extra100": 0, "horas_noturno": 0, "faltas": 0},
        ])
        result = calcular_previa(df)
        assert len(result) == 2


# ─────────────────────────────────────────────────────────────────────────────
# lancar_folha
# ─────────────────────────────────────────────────────────────────────────────

class TestLancarFolha:

    def _previa(self, nome="JOAO", salario=3000.0):
        from utils.assistente_folha import calcular_previa
        df_ponto = pd.DataFrame([{
            "nome": nome,
            "salario_base": salario,
            "horas_normais": 176.0,
            "horas_extra50": 0.0,
            "horas_extra100": 0.0,
            "horas_noturno": 0.0,
            "faltas": 0,
        }])
        return calcular_previa(df_ponto)

    def _banco_folha(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE folha_mensal (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                funcionario TEXT, mes INTEGER, ano INTEGER,
                salario_base REAL, proventos_json TEXT, descontos_json TEXT,
                fgts REAL, liquido REAL, status TEXT DEFAULT 'rascunho',
                registrado_por TEXT, observacoes TEXT,
                criado_em TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        return conn

    def test_retorna_ok_sem_erros(self, monkeypatch):
        conn = self._banco_folha()
        monkeypatch.setattr(
            "utils.folha_mensal.get_connection", lambda: _fake_conn(conn)
        )
        from utils.assistente_folha import lancar_folha
        ok, err = lancar_folha(self._previa(), mes=6, ano=2026)
        assert ok == 1
        assert err == 0

    def test_persiste_no_banco(self, monkeypatch):
        conn = self._banco_folha()
        monkeypatch.setattr(
            "utils.folha_mensal.get_connection", lambda: _fake_conn(conn)
        )
        from utils.assistente_folha import lancar_folha
        lancar_folha(self._previa("MARIA", 2500.0), mes=6, ano=2026)
        row = conn.execute(
            "SELECT funcionario, mes, ano FROM folha_mensal WHERE funcionario='MARIA'"
        ).fetchone()
        assert row is not None
        assert row[1] == 6
        assert row[2] == 2026

    def test_status_rascunho(self, monkeypatch):
        conn = self._banco_folha()
        monkeypatch.setattr(
            "utils.folha_mensal.get_connection", lambda: _fake_conn(conn)
        )
        from utils.assistente_folha import lancar_folha
        lancar_folha(self._previa(), mes=6, ano=2026)
        status = conn.execute(
            "SELECT status FROM folha_mensal"
        ).fetchone()[0]
        assert status == "rascunho"

    def test_proventos_json_valido(self, monkeypatch):
        conn = self._banco_folha()
        monkeypatch.setattr(
            "utils.folha_mensal.get_connection", lambda: _fake_conn(conn)
        )
        from utils.assistente_folha import lancar_folha
        lancar_folha(self._previa(), mes=6, ano=2026)
        pjson = conn.execute(
            "SELECT proventos_json FROM folha_mensal"
        ).fetchone()[0]
        parsed = json.loads(pjson)
        assert "salario_base" in parsed
        assert "total_proventos" in parsed

    def test_multiplos_funcionarios(self, monkeypatch):
        conn = self._banco_folha()
        monkeypatch.setattr(
            "utils.folha_mensal.get_connection", lambda: _fake_conn(conn)
        )
        df = pd.concat([
            calcular_previa_local("JOAO", 3000.0),
            calcular_previa_local("ANA",  2500.0),
        ], ignore_index=True)

        from utils.assistente_folha import lancar_folha
        ok, err = lancar_folha(df, mes=6, ano=2026)
        assert ok == 2
        assert err == 0
        total = conn.execute("SELECT COUNT(*) FROM folha_mensal").fetchone()[0]
        assert total == 2


def calcular_previa_local(nome, salario):
    from utils.assistente_folha import calcular_previa
    return calcular_previa(pd.DataFrame([{
        "nome": nome, "salario_base": salario,
        "horas_normais": 176.0, "horas_extra50": 0.0,
        "horas_extra100": 0.0, "horas_noturno": 0.0, "faltas": 0,
    }]))
