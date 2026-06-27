# -*- coding: utf-8 -*-
"""
tests/test_setup_wizard.py
==========================
Testes para utils/setup_wizard.py.

Cobre:
  - wizard_concluido()    — False quando chave ausente, True quando presente
  - _salvar_empresa()     — persiste nome, CNPJ, endereço
  - _salvar_jornada()     — persiste horas/dia, horários, intervalo
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Fixture: banco em memória com tabela configuracoes
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conf(monkeypatch):
    """
    Banco em memória isolado — redireciona get_connection usada por db_config.
    Expõe a conexão para inspeção direta nos testes.
    """
    conn = sqlite3.connect(":memory:")
    conn.execute("""
        CREATE TABLE configuracoes (
            chave TEXT PRIMARY KEY,
            valor TEXT,
            descricao TEXT,
            tipo TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()

    @contextmanager
    def _fake():
        yield conn

    monkeypatch.setattr("utils.db_config.get_connection", _fake)
    yield conn
    conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# wizard_concluido
# ─────────────────────────────────────────────────────────────────────────────

class TestWizardConcluido:

    def test_false_quando_chave_ausente(self, mem_conf):
        from utils.setup_wizard import wizard_concluido
        assert wizard_concluido() is False

    def test_true_quando_chave_presente(self, mem_conf):
        mem_conf.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES ('wizard_concluido', '1')"
        )
        mem_conf.commit()
        from utils.setup_wizard import wizard_concluido
        assert wizard_concluido() is True

    def test_false_quando_valor_vazio(self, mem_conf):
        mem_conf.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES ('wizard_concluido', '')"
        )
        mem_conf.commit()
        from utils.setup_wizard import wizard_concluido
        assert wizard_concluido() is False


# ─────────────────────────────────────────────────────────────────────────────
# _salvar_empresa
# ─────────────────────────────────────────────────────────────────────────────

class TestSalvarEmpresa:

    def _get(self, conn, chave):
        row = conn.execute(
            "SELECT valor FROM configuracoes WHERE chave=?", (chave,)
        ).fetchone()
        return row[0] if row else None

    def test_salva_nome(self, mem_conf):
        from utils.setup_wizard import _salvar_empresa
        _salvar_empresa("KITAGAWA AGRO", "", "")
        assert self._get(mem_conf, "empresa_nome") == "KITAGAWA AGRO"

    def test_salva_cnpj(self, mem_conf):
        from utils.setup_wizard import _salvar_empresa
        _salvar_empresa("EMP", "12.345.678/0001-99", "")
        assert self._get(mem_conf, "empresa_cnpj") == "12.345.678/0001-99"

    def test_salva_endereco(self, mem_conf):
        from utils.setup_wizard import _salvar_empresa
        _salvar_empresa("EMP", "", "Rua das Flores, 123")
        assert self._get(mem_conf, "empresa_endereco") == "Rua das Flores, 123"

    def test_trim_espacos(self, mem_conf):
        from utils.setup_wizard import _salvar_empresa
        _salvar_empresa("  FAZENDA VERDE  ", "", "")
        assert self._get(mem_conf, "empresa_nome") == "FAZENDA VERDE"

    def test_sobrescreve_valor_anterior(self, mem_conf):
        from utils.setup_wizard import _salvar_empresa
        _salvar_empresa("NOME ANTIGO", "", "")
        _salvar_empresa("NOME NOVO", "", "")
        assert self._get(mem_conf, "empresa_nome") == "NOME NOVO"


# ─────────────────────────────────────────────────────────────────────────────
# _salvar_jornada
# ─────────────────────────────────────────────────────────────────────────────

class TestSalvarJornada:

    def _get(self, conn, chave):
        row = conn.execute(
            "SELECT valor FROM configuracoes WHERE chave=?", (chave,)
        ).fetchone()
        return row[0] if row else None

    def test_salva_horas_dia(self, mem_conf):
        from utils.setup_wizard import _salvar_jornada
        _salvar_jornada(8, "08:00", "17:00", 60)
        assert self._get(mem_conf, "jornada_padrao") == "8"

    def test_salva_horario_inicio(self, mem_conf):
        from utils.setup_wizard import _salvar_jornada
        _salvar_jornada(8, "07:30", "16:30", 60)
        assert self._get(mem_conf, "horario_inicio") == "07:30"

    def test_salva_horario_fim(self, mem_conf):
        from utils.setup_wizard import _salvar_jornada
        _salvar_jornada(8, "08:00", "17:00", 60)
        assert self._get(mem_conf, "horario_fim") == "17:00"

    def test_salva_intervalo(self, mem_conf):
        from utils.setup_wizard import _salvar_jornada
        _salvar_jornada(8, "08:00", "17:00", 75)
        assert self._get(mem_conf, "intervalo_almoco_min") == "75"

    def test_jornada_12h(self, mem_conf):
        from utils.setup_wizard import _salvar_jornada
        _salvar_jornada(12, "06:00", "18:00", 60)
        assert self._get(mem_conf, "jornada_padrao") == "12"
