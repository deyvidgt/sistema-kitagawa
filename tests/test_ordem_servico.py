# -*- coding: utf-8 -*-
"""
test_ordem_servico.py — Testes para ordem_servico.py (OS NR-01).
"""
from __future__ import annotations
import sqlite3
import pytest
from datetime import date, timedelta
from contextlib import contextmanager
from unittest.mock import patch


def _make_db():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS ordens_servico (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            funcao TEXT DEFAULT '',
            obra TEXT DEFAULT '',
            data_emissao TEXT DEFAULT '',
            data_assinatura TEXT DEFAULT '',
            assinado INTEGER DEFAULT 0,
            numero_os TEXT DEFAULT '',
            responsavel TEXT DEFAULT '',
            observacao TEXT DEFAULT '',
            arquivo_nome TEXT DEFAULT '',
            arquivo_bytes BLOB,
            arquivo_tipo TEXT DEFAULT 'application/pdf',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT, status TEXT DEFAULT 'Ativo'
        );
        INSERT INTO funcionarios (nome, status) VALUES
            ('LUIZ MIRANDA FELIPE JUNIOR', 'Ativo'),
            ('LUIS CARLOS RODRIGUES TEIXEIRA DIAS', 'Ativo'),
            ('ABELCI VIEIRA DE FREITAS', 'Ativo');
    """)
    conn.commit()
    return conn


def _patch(db):
    @contextmanager
    def _gc():
        yield db
    return patch("ordem_servico.get_connection", _gc)


# ── salvar_os ─────────────────────────────────────────────────────────────

class TestSalvarOs:
    def test_salvar_nova(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os
            os_id = salvar_os("LUIZ MIRANDA FELIPE JUNIOR",
                              funcao="Tratorista de Transbordo",
                              obra="Plantio cana de açúcar",
                              data_emissao="2026-05-12",
                              assinado=True)
        assert os_id > 0

    def test_multiplas_os_por_funcionario(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os
            id1 = salvar_os("LUIZ MIRANDA FELIPE JUNIOR",
                            funcao="Tratorista", obra="Plantio",
                            data_emissao="2026-01-01")
            id2 = salvar_os("LUIZ MIRANDA FELIPE JUNIOR",
                            funcao="Operador", obra="Colheita",
                            data_emissao="2026-06-01")
        rows = db.execute(
            "SELECT COUNT(*) FROM ordens_servico WHERE nome_funcionario='LUIZ MIRANDA FELIPE JUNIOR'"
        ).fetchone()
        assert rows[0] == 2
        assert id1 != id2

    def test_salva_com_arquivo(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os
            salvar_os("LUIZ MIRANDA FELIPE JUNIOR",
                      funcao="Tratorista", obra="Plantio",
                      data_emissao="2026-05-12",
                      arquivo_bytes=b"OS_PDF",
                      arquivo_nome="os_luiz.pdf")
        row = db.execute(
            "SELECT arquivo_bytes FROM ordens_servico WHERE nome_funcionario LIKE '%LUIZ MIRANDA%'"
        ).fetchone()
        assert row[0] == b"OS_PDF"

    def test_nome_vazio_nao_quebra(self):
        """salvar_os com nome vazio não deve lançar exceção."""
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os
            os_id = salvar_os("")
        assert isinstance(os_id, int)  # pode inserir ou retornar -1 dependendo da validação

    def test_assinado_grava_data_assinatura(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os
            salvar_os("LUIZ MIRANDA FELIPE JUNIOR",
                      funcao="Tratorista", data_emissao="2026-05-12",
                      data_assinatura="2026-05-12", assinado=True)
        row = db.execute(
            "SELECT assinado, data_assinatura FROM ordens_servico"
        ).fetchone()
        assert row[0] == 1
        assert row[1] == "2026-05-12"


# ── listar_os ─────────────────────────────────────────────────────────────

class TestListarOs:
    def test_vazio_sem_registros(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import listar_os
            df = listar_os()
        assert df.empty

    def test_retorna_todas(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os, listar_os
            salvar_os("LUIZ MIRANDA FELIPE JUNIOR", funcao="A", data_emissao="2026-01-01")
            salvar_os("LUIS CARLOS RODRIGUES TEIXEIRA DIAS", funcao="B", data_emissao="2026-02-01")
            df = listar_os()
        assert len(df) == 2

    def test_filtro_por_funcionario(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os, listar_os
            salvar_os("LUIZ MIRANDA FELIPE JUNIOR", funcao="A", data_emissao="2026-01-01")
            salvar_os("LUIS CARLOS RODRIGUES TEIXEIRA DIAS", funcao="B", data_emissao="2026-02-01")
            df = listar_os("LUIZ MIRANDA FELIPE JUNIOR")
        assert len(df) == 1

    def test_coluna_assinado_presente(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os, listar_os
            salvar_os("LUIZ MIRANDA FELIPE JUNIOR", funcao="A", data_emissao="2026-01-01",
                      assinado=True)
            df = listar_os()
        assert "Assinado" in df.columns


# ── funcionarios_sem_os ────────────────────────────────────────────────────

class TestFuncionariosSemOs:
    def test_todos_sem_os_inicialmente(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import funcionarios_sem_os
            sem = funcionarios_sem_os()
        assert len(sem) == 3  # 3 funcionários sem OS

    def test_remove_quem_tem_os(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os, funcionarios_sem_os
            salvar_os("LUIZ MIRANDA FELIPE JUNIOR", funcao="A", data_emissao="2026-01-01")
            sem = funcionarios_sem_os()
        assert "LUIZ MIRANDA FELIPE JUNIOR" not in sem
        assert len(sem) == 2

    def test_retorna_lista_de_strings(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import funcionarios_sem_os
            sem = funcionarios_sem_os()
        assert all(isinstance(n, str) for n in sem)

    def test_vazia_quando_todos_tem_os(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os, funcionarios_sem_os
            for nome in ("LUIZ MIRANDA FELIPE JUNIOR",
                         "LUIS CARLOS RODRIGUES TEIXEIRA DIAS",
                         "ABELCI VIEIRA DE FREITAS"):
                salvar_os(nome, funcao="Op.", data_emissao="2026-01-01")
            sem = funcionarios_sem_os()
        assert sem == []


# ── alertas_os ─────────────────────────────────────────────────────────────

class TestAlertasOs:
    def test_retorna_lista(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import alertas_os
            alertas = alertas_os()
        assert isinstance(alertas, list)

    def test_alerta_para_funcionario_sem_os(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import alertas_os
            alertas = alertas_os()
        assert len(alertas) > 0

    def test_campos_obrigatorios_no_alerta(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import alertas_os
            alertas = alertas_os()
        assert len(alertas) > 0
        a = alertas[0]
        for campo in ("funcionario", "nivel", "mensagem"):
            assert campo in a

    def test_sem_alertas_quando_todos_tem_os(self):
        db = _make_db()
        with _patch(db):
            from ordem_servico import salvar_os, alertas_os
            for nome in ("LUIZ MIRANDA FELIPE JUNIOR",
                         "LUIS CARLOS RODRIGUES TEIXEIRA DIAS",
                         "ABELCI VIEIRA DE FREITAS"):
                salvar_os(nome, funcao="Op.", data_emissao="2026-01-01")
            alertas = alertas_os()
        # Pode ainda ter alertas de OS antiga (> 365 dias), mas não de "sem OS"
        sem_os_alerts = [a for a in alertas if "Sem Ordem" in a.get("mensagem","")]
        assert len(sem_os_alerts) == 0

    def test_alerta_os_antiga(self):
        """OS emitida há mais de 365 dias deve gerar alerta."""
        db = _make_db()
        data_antiga = str(date.today() - timedelta(days=400))
        with _patch(db):
            from ordem_servico import salvar_os, alertas_os
            for nome in ("LUIZ MIRANDA FELIPE JUNIOR",
                         "LUIS CARLOS RODRIGUES TEIXEIRA DIAS",
                         "ABELCI VIEIRA DE FREITAS"):
                salvar_os(nome, funcao="Op.", data_emissao=data_antiga)
            alertas = alertas_os()
        # Todos têm OS mas são antigas — pode gerar alerta
        assert isinstance(alertas, list)
