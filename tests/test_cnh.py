# -*- coding: utf-8 -*-
"""
test_cnh.py — Testes para cnh.py (gestão de CNHs dos colaboradores).
"""
from __future__ import annotations
import sqlite3
import pytest
from datetime import date, timedelta
from contextlib import contextmanager
from unittest.mock import patch


# ── banco em memória ──────────────────────────────────────────────────────────

def _make_db():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT, status TEXT DEFAULT 'ativo',
            data_admissao TEXT, funcao TEXT, salario REAL
        );
        INSERT INTO funcionarios (nome,status) VALUES
            ('LUIZ MIRANDA FELIPE JUNIOR','ativo'),
            ('LUIS CARLOS RODRIGUES TEIXEIRA DIAS','ativo');
    """)
    conn.commit()
    return conn


def _make_patch(db):
    @contextmanager
    def _gc():
        yield db
    return patch("cnh.get_connection", _gc)


# ── CATEGORIAS_CNH ─────────────────────────────────────────────────────────

class TestCategoriasCnh:
    def test_lista_nao_vazia(self):
        from cnh import CATEGORIAS_CNH
        assert len(CATEGORIAS_CNH) > 0

    def test_contem_categorias_b_e_d(self):
        from cnh import CATEGORIAS_CNH
        for cat in ("B", "D"):
            assert any(cat in c for c in CATEGORIAS_CNH)

    def test_todos_strings(self):
        from cnh import CATEGORIAS_CNH
        assert all(isinstance(c, str) for c in CATEGORIAS_CNH)


# ── ALERTA_DIAS / CRITICO_DIAS ─────────────────────────────────────────────

class TestConstantesCnh:
    def test_alerta_dias_positivo(self):
        from cnh import ALERTA_DIAS
        assert ALERTA_DIAS > 0

    def test_critico_menor_que_alerta(self):
        from cnh import ALERTA_DIAS, CRITICO_DIAS
        assert CRITICO_DIAS < ALERTA_DIAS


# ── salvar_cnh ─────────────────────────────────────────────────────────────

class TestSalvarCnh:
    def test_salvar_nova(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import salvar_cnh
            ok = salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR",
                            categoria="D", validade="2034-12-17")
        assert ok is True

    def test_upsert_atualiza_categoria(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import salvar_cnh
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade="2034-12-17")
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="E", validade="2035-01-01")
        rows = db.execute(
            "SELECT categoria FROM cnh_funcionarios WHERE nome_funcionario=?",
            ("LUIZ MIRANDA FELIPE JUNIOR",)
        ).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "E"

    def test_salva_bytes_arquivo(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import salvar_cnh
            salvar_cnh("LUIS CARLOS RODRIGUES TEIXEIRA DIAS",
                       categoria="D", validade="2033-10-19",
                       arquivo_bytes=b"PDF_FAKE", arquivo_nome="cnh.pdf")
        row = db.execute(
            "SELECT arquivo_bytes FROM cnh_funcionarios WHERE nome_funcionario LIKE '%LUIS CARLOS%'"
        ).fetchone()
        assert row is not None
        assert row[0] == b"PDF_FAKE"

    def test_nome_vazio_nao_quebra(self):
        """salvar_cnh não valida nome vazio — responsabilidade da UI."""
        db = _make_db()
        with _make_patch(db):
            from cnh import salvar_cnh
            # Não deve lançar exceção — pode retornar True ou False
            resultado = salvar_cnh("", categoria="D", validade="2030-01-01")
        assert isinstance(resultado, bool)


# ── obter_cnh ──────────────────────────────────────────────────────────────

class TestObterCnh:
    def test_retorna_dict_se_existe(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import salvar_cnh, obter_cnh
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade="2034-12-17")
            r = obter_cnh("LUIZ MIRANDA FELIPE JUNIOR")
        assert r is not None
        assert r["categoria"] == "D"

    def test_retorna_none_inexistente(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import obter_cnh
            r = obter_cnh("FUNCIONARIO FANTASMA")
        assert r is None

    def test_campos_obrigatorios_presentes(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import salvar_cnh, obter_cnh
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR",
                       categoria="D", numero_registro="99", validade="2034-12-17")
            r = obter_cnh("LUIZ MIRANDA FELIPE JUNIOR")
        for campo in ("categoria", "validade", "nome_funcionario"):
            assert campo in r


# ── listar_cnh ─────────────────────────────────────────────────────────────

class TestListarCnh:
    def test_vazio_sem_registros(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import listar_cnh
            df = listar_cnh()
        assert df.empty

    def test_retorna_dataframe_com_registros(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import salvar_cnh, listar_cnh
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade="2034-12-17")
            salvar_cnh("LUIS CARLOS RODRIGUES TEIXEIRA DIAS", categoria="D", validade="2033-10-19")
            df = listar_cnh()
        assert len(df) == 2

    def test_coluna_status_presente(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import salvar_cnh, listar_cnh
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade="2034-12-17")
            df = listar_cnh()
        assert "Status" in df.columns

    def test_status_vencida_para_data_passada(self):
        db = _make_db()
        ontem = str(date.today() - timedelta(days=1))
        with _make_patch(db):
            from cnh import salvar_cnh, listar_cnh
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade=ontem)
            df = listar_cnh()
        assert "🔴" in df["Status"].iloc[0]

    def test_status_verde_para_data_futura_longe(self):
        db = _make_db()
        from cnh import ALERTA_DIAS
        longe = str(date.today() + timedelta(days=ALERTA_DIAS + 30))
        with _make_patch(db):
            from cnh import salvar_cnh, listar_cnh
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade=longe)
            df = listar_cnh()
        assert "🟢" in df["Status"].iloc[0]

    def test_funcionario_presente_no_resultado(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import salvar_cnh, listar_cnh
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade="2034-12-17")
            df = listar_cnh()
        assert "Funcionário" in df.columns
        assert "LUIZ MIRANDA FELIPE JUNIOR" in df["Funcionário"].values


# ── alertas_cnh_vencimento ─────────────────────────────────────────────────

class TestAlertasCnh:
    def test_retorna_lista(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import alertas_cnh_vencimento
            alertas = alertas_cnh_vencimento()
        assert isinstance(alertas, list)

    def test_sem_registros_sem_alertas(self):
        db = _make_db()
        with _make_patch(db):
            from cnh import alertas_cnh_vencimento
            alertas = alertas_cnh_vencimento()
        assert len(alertas) == 0

    def test_detecta_vencida(self):
        db = _make_db()
        vencida = str(date.today() - timedelta(days=10))
        with _make_patch(db):
            from cnh import salvar_cnh, alertas_cnh_vencimento
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade=vencida)
            alertas = alertas_cnh_vencimento()
        assert len(alertas) >= 1
        assert alertas[0]["nivel"] == "critico"

    def test_detecta_vencendo_em_breve(self):
        db = _make_db()
        from cnh import CRITICO_DIAS
        em_breve = str(date.today() + timedelta(days=CRITICO_DIAS - 1))
        with _make_patch(db):
            from cnh import salvar_cnh, alertas_cnh_vencimento
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade=em_breve)
            alertas = alertas_cnh_vencimento()
        assert len(alertas) >= 1
        assert alertas[0]["nivel"] == "critico"

    def test_detecta_atencao(self):
        db = _make_db()
        from cnh import CRITICO_DIAS, ALERTA_DIAS
        medio = str(date.today() + timedelta(days=CRITICO_DIAS + 5))
        with _make_patch(db):
            from cnh import salvar_cnh, alertas_cnh_vencimento
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade=medio)
            alertas = alertas_cnh_vencimento()
        assert len(alertas) >= 1
        assert alertas[0]["nivel"] in ("atencao", "critico")

    def test_nao_alerta_cnh_valida(self):
        db = _make_db()
        from cnh import ALERTA_DIAS
        longe = str(date.today() + timedelta(days=ALERTA_DIAS + 30))
        with _make_patch(db):
            from cnh import salvar_cnh, alertas_cnh_vencimento
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade=longe)
            alertas = alertas_cnh_vencimento()
        assert len(alertas) == 0

    def test_campos_obrigatorios_no_alerta(self):
        db = _make_db()
        vencida = str(date.today() - timedelta(days=1))
        with _make_patch(db):
            from cnh import salvar_cnh, alertas_cnh_vencimento
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade=vencida)
            alertas = alertas_cnh_vencimento()
        assert len(alertas) > 0
        a = alertas[0]
        for campo in ("funcionario", "nivel", "mensagem", "categoria"):
            assert campo in a, f"Campo '{campo}' ausente"

    def test_alerta_mensagem_nao_vazia(self):
        db = _make_db()
        vencida = str(date.today() - timedelta(days=3))
        with _make_patch(db):
            from cnh import salvar_cnh, alertas_cnh_vencimento
            salvar_cnh("LUIZ MIRANDA FELIPE JUNIOR", categoria="D", validade=vencida)
            alertas = alertas_cnh_vencimento()
        assert alertas[0]["mensagem"] != ""
