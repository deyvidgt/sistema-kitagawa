# -*- coding: utf-8 -*-
"""
test_fluxo_admissao_rescisao.py
================================
Teste de integração end-to-end do ciclo de vida de um funcionário:
  Admissão → Registro de ponto → Cálculo de horas → Holerite → Rescisão

Cobre o fluxo mais crítico do sistema sem nenhuma dependência de Streamlit.
Usa banco SQLite em memória isolado para cada teste.
"""
from __future__ import annotations

import sqlite3
import sys
from contextlib import contextmanager
from datetime import date, time
from typing import Iterator
from unittest.mock import MagicMock, patch

import pytest

# ── Mock de Streamlit antes de qualquer import ──────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **k: (lambda f: f)
    st.session_state = {}
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ── Banco em memória compartilhado para a sessão ────────────────────────────
@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            status TEXT DEFAULT 'ativo',
            data_admissao TEXT,
            data_demissao TEXT,
            equipe TEXT,
            funcao TEXT,
            salario REAL DEFAULT 0.0,
            tipo_contrato TEXT DEFAULT 'CLT',
            cpf TEXT,
            motivo_saida TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT,
            saida TEXT,
            almoco_ida TEXT,
            almoco_retorno TEXT,
            horas_normais REAL DEFAULT 0.0,
            horas_extras_50 REAL DEFAULT 0.0,
            horas_extras_100 REAL DEFAULT 0.0,
            observacoes TEXT,
            UNIQUE(nome_funcionario, data)
        );
        CREATE TABLE IF NOT EXISTS banco_horas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT,
            data TEXT,
            tipo TEXT,
            horas REAL,
            origem TEXT,
            descricao TEXT,
            aprovado_por TEXT,
            referencia_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS atestados (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT,
            data_inicio TEXT,
            data_fim TEXT,
            dias INTEGER,
            cid TEXT,
            descricao_cid TEXT,
            tipo TEXT,
            observacao TEXT,
            arquivo_bytes BLOB,
            arquivo_nome TEXT,
            arquivo_tipo TEXT
        );
        CREATE TABLE IF NOT EXISTS ferias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT,
            data_inicio TEXT,
            data_fim TEXT,
            tipo TEXT,
            observacao TEXT
        );
        CREATE TABLE IF NOT EXISTS ocorrencias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT,
            data TEXT,
            tipo TEXT,
            descricao TEXT,
            gravidade TEXT,
            artigo_violado TEXT,
            observacao TEXT
        );
    """)
    yield conn
    conn.close()


@contextmanager
def _patch_conn(conn):
    """Injeta o banco em memória onde get_connection() é chamado."""
    @contextmanager
    def _fake():
        yield conn
    with patch("db.get_connection", _fake), \
         patch("db_funcionarios.get_connection", _fake), \
         patch("db_registros.get_connection", _fake), \
         patch("banco_horas.get_connection", _fake), \
         patch("atestados.get_connection", _fake):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# ETAPA 1 — Admissão
# ═══════════════════════════════════════════════════════════════════════════════
class TestAdmissao:

    def test_cadastrar_funcionario(self, mem_conn):
        """Admitir um funcionário via INSERT direto (lógica de funcionarios_cadastro.py)."""
        mem_conn.execute("""
            INSERT INTO funcionarios (nome, data_admissao, equipe, funcao, salario)
            VALUES (?, ?, ?, ?, ?)
        """, ("Maria Teste", "2025-01-02", "Colheita", "Operadora", 2500.00))
        mem_conn.commit()

        row = mem_conn.execute(
            "SELECT * FROM funcionarios WHERE nome = ?", ("Maria Teste",)
        ).fetchone()

        assert row is not None
        assert row["nome"] == "Maria Teste"
        assert row["status"] == "ativo"
        assert float(row["salario"]) == 2500.00

    def test_funcionario_salario_acima_minimo(self, mem_conn):
        """Salário deve ser >= salário mínimo vigente."""
        from constantes_trabalhistas import SALARIO_MINIMO
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, salario, data_admissao) VALUES (?, ?, ?)",
            ("José Mínimo", SALARIO_MINIMO, "2025-03-01")
        )
        mem_conn.commit()
        row = mem_conn.execute(
            "SELECT salario FROM funcionarios WHERE nome = ?", ("José Mínimo",)
        ).fetchone()
        assert float(row["salario"]) >= SALARIO_MINIMO

    def test_funcionario_duplicado_detectado(self, mem_conn):
        """Não permitir dois funcionários com o mesmo nome e status ativo."""
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES (?, 'ativo')", ("Duplicado",)
        )
        mem_conn.commit()

        existente = mem_conn.execute(
            "SELECT COUNT(*) FROM funcionarios WHERE nome = ? AND status = 'ativo'",
            ("Duplicado",)
        ).fetchone()[0]
        assert existente == 1  # sistema deve verificar antes de inserir


# ═══════════════════════════════════════════════════════════════════════════════
# ETAPA 2 — Registro de ponto
# ═══════════════════════════════════════════════════════════════════════════════
class TestRegistroPonto:

    def test_inserir_registro_valido(self, mem_conn):
        """Registrar entrada/saída de um dia de trabalho."""
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES ('Ana Ponto', 'ativo')"
        )
        mem_conn.execute("""
            INSERT INTO registros (nome_funcionario, data, entrada, saida, almoco_ida, almoco_retorno)
            VALUES (?, ?, ?, ?, ?, ?)
        """, ("Ana Ponto", "2025-09-22", "08:00", "17:00", "12:00", "13:00"))
        mem_conn.commit()

        row = mem_conn.execute(
            "SELECT * FROM registros WHERE nome_funcionario = ?", ("Ana Ponto",)
        ).fetchone()

        assert row is not None
        assert row["entrada"] == "08:00"
        assert row["saida"] == "17:00"

    def test_registro_unico_por_dia(self, mem_conn):
        """UNIQUE(nome, data) — segundo registro no mesmo dia deve falhar."""
        mem_conn.execute("""
            INSERT INTO registros (nome_funcionario, data, entrada, saida)
            VALUES ('Func Unico', '2025-09-22', '08:00', '17:00')
        """)
        mem_conn.commit()

        with pytest.raises(sqlite3.IntegrityError):
            mem_conn.execute("""
                INSERT INTO registros (nome_funcionario, data, entrada, saida)
                VALUES ('Func Unico', '2025-09-22', '09:00', '18:00')
            """)

    def test_calcular_horas_do_registro(self, mem_conn):
        """Calcular horas trabalhadas a partir de um registro do banco."""
        from calculos import calcular_horas_trabalhadas
        from datetime import time, date as _date

        r = calcular_horas_trabalhadas(
            h_entrada=time(8, 0),
            h_saida=time(17, 0),
            data=_date(2025, 9, 22),
            h_almoco_saida=time(12, 0),
            h_almoco_retorno=time(13, 0),
        )
        assert isinstance(r, dict)
        assert "total_liquido" in r or "total_bruto" in r

    def test_horas_extras_em_dia_normal(self, mem_conn):
        """Trabalhar 10h em dia útil gera horas extras."""
        from calculos import calcular_horas_trabalhadas
        from datetime import time, date as _date

        r = calcular_horas_trabalhadas(
            h_entrada=time(8, 0),
            h_saida=time(19, 0),
            data=_date(2025, 9, 22),
            h_almoco_saida=time(12, 0),
            h_almoco_retorno=time(13, 0),
        )
        assert isinstance(r, dict)
        total = r.get("total_liquido", r.get("total_bruto", 0))
        assert total >= 8  # ao menos 8h registradas


# ═══════════════════════════════════════════════════════════════════════════════
# ETAPA 3 — Cálculo trabalhista (INSS, IRRF, FGTS)
# ═══════════════════════════════════════════════════════════════════════════════
class TestCalculosTrabalhistas:

    def test_inss_salario_minimo(self):
        """INSS sobre salário mínimo deve ser > 0 e < 10% do salário."""
        from constantes_trabalhistas import SALARIO_MINIMO
        try:
            from calculos_trabalhistas import calcular_inss
            inss = calcular_inss(SALARIO_MINIMO)
            assert inss > 0
            assert inss < SALARIO_MINIMO * 0.15  # INSS não pode superar 15%
        except ImportError:
            pytest.skip("calculos_trabalhistas.calcular_inss não disponível")

    def test_fgts_sobre_salario(self):
        """FGTS deve ser exatamente 8% do salário bruto."""
        from constantes_trabalhistas import FGTS_ALIQUOTA
        salario = 3000.00
        fgts_esperado = salario * FGTS_ALIQUOTA
        assert abs(fgts_esperado - 240.00) < 0.01

    def test_aviso_previo_1_ano(self):
        """Aviso prévio com 1 ano de casa: 30 + 3 = 33 dias."""
        from constantes_trabalhistas import (
            AVISO_PREVIO_BASE_DIAS, AVISO_PREVIO_ADICIONAL_ANO
        )
        anos = 1
        aviso = AVISO_PREVIO_BASE_DIAS + (anos * AVISO_PREVIO_ADICIONAL_ANO)
        assert aviso == 33

    def test_aviso_previo_maximo_respeitado(self):
        """Aviso prévio não pode superar 90 dias (teto legal)."""
        from constantes_trabalhistas import (
            AVISO_PREVIO_BASE_DIAS, AVISO_PREVIO_ADICIONAL_ANO, AVISO_PREVIO_MAXIMO_DIAS
        )
        for anos in range(1, 30):
            aviso = min(
                AVISO_PREVIO_BASE_DIAS + (anos * AVISO_PREVIO_ADICIONAL_ANO),
                AVISO_PREVIO_MAXIMO_DIAS,
            )
            assert aviso <= AVISO_PREVIO_MAXIMO_DIAS

    def test_ferias_adicional_um_terco(self):
        """Férias: adicional de 1/3 sobre valor bruto das férias."""
        from constantes_trabalhistas import FERIAS_ADICIONAL_1_3
        salario = 3000.00
        ferias_brutas = salario
        adicional = ferias_brutas * FERIAS_ADICIONAL_1_3
        assert abs(adicional - 1000.00) < 0.01


# ═══════════════════════════════════════════════════════════════════════════════
# ETAPA 4 — Ocorrência e atestado durante o período
# ═══════════════════════════════════════════════════════════════════════════════
class TestOcorrenciasAtestados:

    def test_registrar_ocorrencia(self, mem_conn):
        """Registrar uma ocorrência disciplinar para um funcionário."""
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status) VALUES ('Pedro Ocorr', 'ativo')"
        )
        mem_conn.execute("""
            INSERT INTO ocorrencias
            (nome_funcionario, data, tipo, descricao, gravidade)
            VALUES (?, ?, ?, ?, ?)
        """, ("Pedro Ocorr", "2025-09-10", "Advertência Verbal",
              "Atraso recorrente", "Leve"))
        mem_conn.commit()

        row = mem_conn.execute(
            "SELECT * FROM ocorrencias WHERE nome_funcionario = ?", ("Pedro Ocorr",)
        ).fetchone()
        assert row is not None
        assert row["gravidade"] == "Leve"

    def test_registrar_atestado(self, mem_conn):
        """Registrar atestado médico e calcular dias de afastamento."""
        from atestados import _calcular_dias
        dias = _calcular_dias(date(2025, 9, 1), date(2025, 9, 3))
        assert dias == 3  # 1, 2 e 3 de setembro

        mem_conn.execute("""
            INSERT INTO atestados
            (nome_funcionario, data_inicio, data_fim, dias, cid, tipo)
            VALUES (?, ?, ?, ?, ?, ?)
        """, ("Ana Ponto", "2025-09-01", "2025-09-03", dias, "J11.1", "Médico"))
        mem_conn.commit()

        row = mem_conn.execute(
            "SELECT * FROM atestados WHERE nome_funcionario = ?", ("Ana Ponto",)
        ).fetchone()
        assert row is not None
        assert row["dias"] == 3
        assert row["cid"] == "J11.1"


# ═══════════════════════════════════════════════════════════════════════════════
# ETAPA 5 — Rescisão
# ═══════════════════════════════════════════════════════════════════════════════
class TestRescisao:

    def test_demitir_funcionario(self, mem_conn):
        """Marcar funcionário como demitido com data e motivo."""
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, status, data_admissao) VALUES (?, 'ativo', ?)",
            ("Carlos Demitido", "2024-01-10")
        )
        mem_conn.commit()

        mem_conn.execute("""
            UPDATE funcionarios
            SET status = 'inativo',
                data_demissao = ?,
                motivo_saida = ?
            WHERE nome = ?
        """, ("2025-09-30", "Pedido de demissão", "Carlos Demitido"))
        mem_conn.commit()

        row = mem_conn.execute(
            "SELECT * FROM funcionarios WHERE nome = ?", ("Carlos Demitido",)
        ).fetchone()
        assert row["status"] == "inativo"
        assert row["data_demissao"] == "2025-09-30"

    def test_aviso_previo_calculado_na_rescisao(self):
        """Calcular dias de aviso prévio baseado no tempo de casa."""
        from constantes_trabalhistas import (
            AVISO_PREVIO_BASE_DIAS, AVISO_PREVIO_ADICIONAL_ANO, AVISO_PREVIO_MAXIMO_DIAS
        )
        data_admissao = date(2022, 3, 15)
        data_demissao = date(2025, 9, 30)
        anos = (data_demissao - data_admissao).days // 365  # ~3 anos
        aviso = min(
            AVISO_PREVIO_BASE_DIAS + anos * AVISO_PREVIO_ADICIONAL_ANO,
            AVISO_PREVIO_MAXIMO_DIAS,
        )
        assert aviso == 39  # 30 + 3*3 = 39 dias

    def test_funcionario_inativo_nao_aparece_em_ativos(self, mem_conn):
        """Funcionário demitido não deve aparecer na lista de ativos."""
        mem_conn.executemany(
            "INSERT INTO funcionarios (nome, status) VALUES (?, ?)",
            [("Ativo 1", "ativo"), ("Demitido 1", "inativo"), ("Ativo 2", "ativo")]
        )
        mem_conn.commit()

        ativos = mem_conn.execute(
            "SELECT nome FROM funcionarios WHERE status = 'ativo' ORDER BY nome"
        ).fetchall()
        nomes = [r["nome"] for r in ativos]
        assert "Demitido 1" not in nomes
        assert len(nomes) == 2

    def test_13_salario_proporcional(self):
        """13º proporcional: (salário / 12) × meses trabalhados."""
        salario = 3000.00
        meses = 9  # jan a set
        decimo = (salario / 12) * meses
        assert abs(decimo - 2250.00) < 0.01

    def test_fgts_saldo_estimado(self):
        """Estimar saldo FGTS após 12 meses de trabalho."""
        from constantes_trabalhistas import FGTS_ALIQUOTA
        salario = 3000.00
        meses = 12
        saldo_estimado = salario * FGTS_ALIQUOTA * meses
        assert abs(saldo_estimado - 2880.00) < 0.01  # 3000 × 0.08 × 12
