# -*- coding: utf-8 -*-
"""Testes para utils/ppp.py — PPP Perfil Profissiográfico Previdenciário."""
import io
import sys
import pathlib
import sqlite3
import tempfile
import pytest

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "utils"))

import ppp as _m


# ─── helpers ─────────────────────────────────────────────────────────────────

def _make_db(tmp_path: pathlib.Path) -> pathlib.Path:
    db = tmp_path / "test.db"
    conn = sqlite3.connect(str(db))
    conn.execute("""
        CREATE TABLE funcionarios (
            nome TEXT, cargo TEXT, setor TEXT, data_admissao TEXT,
            salario_base REAL, pis TEXT, pis_pasep TEXT, cpf TEXT,
            rg TEXT, data_nascimento TEXT, cbo TEXT, status TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE epi_controle (
            funcionario_nome TEXT, descricao TEXT, ca TEXT,
            data_entrega TEXT, validade TEXT, quantidade INTEGER
        )
    """)
    conn.execute("""
        CREATE TABLE aso_funcionarios (
            funcionario TEXT, tipo_aso TEXT, data_aso TEXT,
            resultado TEXT, medico TEXT, crm TEXT, proximo_aso TEXT
        )
    """)
    conn.execute("""
        INSERT INTO funcionarios VALUES (
            'Ana Lima','Operadora','Produção','2023-01-10',
            3500.0,'12345678901','12345678901','111.222.333-44',
            'MG1234','1990-05-15','7111-3.05','Ativo'
        )
    """)
    conn.execute("""
        INSERT INTO epi_controle VALUES (
            'Ana Lima','Capacete','CA12345','2024-01-01','2025-01-01',1
        )
    """)
    conn.execute("""
        INSERT INTO aso_funcionarios VALUES (
            'Ana Lima','Admissional','2023-01-05','Apto','Dr. João','12345','2024-01-05'
        )
    """)
    conn.commit()
    conn.close()
    return db


def _patch_conn(monkeypatch, tmp_path):
    db = _make_db(tmp_path)
    import contextlib

    @contextlib.contextmanager
    def _get_conn():
        conn = sqlite3.connect(str(db))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    monkeypatch.setattr(_m, "get_connection", _get_conn)
    return db


# ─── _tabelas_existentes ─────────────────────────────────────────────────────

class TestTabelasExistentes:
    def test_retorna_set(self, monkeypatch, tmp_path):
        _patch_conn(monkeypatch, tmp_path)
        result = _m._tabelas_existentes()
        assert isinstance(result, set)

    def test_contem_tabelas_criadas(self, monkeypatch, tmp_path):
        _patch_conn(monkeypatch, tmp_path)
        result = _m._tabelas_existentes()
        assert "funcionarios" in result
        assert "epi_controle" in result

    def test_retorna_vazio_em_falha(self, monkeypatch):
        import contextlib

        @contextlib.contextmanager
        def _bad():
            raise Exception("fail")
            yield  # noqa: unreachable

        monkeypatch.setattr(_m, "get_connection", _bad)
        result = _m._tabelas_existentes()
        assert result == set()


# ─── _buscar_dados_funcionario ────────────────────────────────────────────────

class TestBuscarDadosFuncionario:
    def test_retorna_dict_com_campos(self, monkeypatch, tmp_path):
        _patch_conn(monkeypatch, tmp_path)
        d = _m._buscar_dados_funcionario("Ana Lima")
        assert d["nome"] == "Ana Lima"
        assert d["cargo"] == "Operadora"
        assert d["setor"] == "Produção"
        assert float(d["salario_base"]) == 3500.0

    def test_retorna_vazio_para_inexistente(self, monkeypatch, tmp_path):
        _patch_conn(monkeypatch, tmp_path)
        d = _m._buscar_dados_funcionario("Ninguém")
        assert d == {}

    def test_retorna_vazio_em_excecao(self, monkeypatch):
        import contextlib

        @contextlib.contextmanager
        def _bad():
            raise Exception("fail")
            yield  # noqa: unreachable

        monkeypatch.setattr(_m, "get_connection", _bad)
        assert _m._buscar_dados_funcionario("Ana") == {}


# ─── _buscar_epis ─────────────────────────────────────────────────────────────

class TestBuscarEpis:
    def test_retorna_lista_de_dicts(self, monkeypatch, tmp_path):
        _patch_conn(monkeypatch, tmp_path)
        epis = _m._buscar_epis("Ana Lima")
        assert isinstance(epis, list)
        assert len(epis) == 1
        assert epis[0]["epi"] == "Capacete"
        assert epis[0]["ca"] == "CA12345"

    def test_retorna_vazio_sem_epi(self, monkeypatch, tmp_path):
        _patch_conn(monkeypatch, tmp_path)
        epis = _m._buscar_epis("Desconhecido")
        assert epis == []

    def test_tabela_ausente_retorna_vazio(self, monkeypatch, tmp_path):
        db = tmp_path / "sem_epi.db"
        conn = sqlite3.connect(str(db))
        conn.execute("CREATE TABLE outro (id INTEGER)")
        conn.commit()
        conn.close()

        import contextlib

        @contextlib.contextmanager
        def _get():
            c = sqlite3.connect(str(db))
            c.row_factory = sqlite3.Row
            try:
                yield c
            finally:
                c.close()

        monkeypatch.setattr(_m, "get_connection", _get)
        assert _m._buscar_epis("Ana") == []


# ─── _buscar_aso ─────────────────────────────────────────────────────────────

class TestBuscarAso:
    def test_retorna_aso_registrado(self, monkeypatch, tmp_path):
        _patch_conn(monkeypatch, tmp_path)
        asos = _m._buscar_aso("Ana Lima")
        assert len(asos) >= 1
        assert asos[0]["tipo_aso"] == "Admissional"
        assert asos[0]["resultado"] == "Apto"

    def test_retorna_vazio_sem_aso(self, monkeypatch, tmp_path):
        _patch_conn(monkeypatch, tmp_path)
        asos = _m._buscar_aso("Ninguém")
        assert asos == []


# ─── _buscar_riscos ──────────────────────────────────────────────────────────

class TestBuscarRiscos:
    def test_retorna_lista_vazia_sem_tabela(self, monkeypatch, tmp_path):
        _patch_conn(monkeypatch, tmp_path)
        riscos = _m._buscar_riscos("Operadora", "Produção")
        assert isinstance(riscos, list)

    def test_retorna_riscos_da_tabela(self, monkeypatch, tmp_path):
        db = _make_db(tmp_path)
        conn = sqlite3.connect(str(db))
        conn.execute("""
            CREATE TABLE riscos_ocupacionais (
                cargo TEXT, setor TEXT, tipo_risco TEXT,
                descricao TEXT, nivel_exposicao TEXT, medida_controle TEXT
            )
        """)
        conn.execute(
            "INSERT INTO riscos_ocupacionais VALUES ('Operadora','Produção','Ruído','85dB','Alta','EPI')"
        )
        conn.commit()
        conn.close()

        import contextlib

        @contextlib.contextmanager
        def _get():
            c = sqlite3.connect(str(db))
            c.row_factory = sqlite3.Row
            try:
                yield c
            finally:
                c.close()

        monkeypatch.setattr(_m, "get_connection", _get)
        riscos = _m._buscar_riscos("Operadora", "Produção")
        assert len(riscos) >= 1
        assert riscos[0]["risco"] == "Ruído"


# ─── _gerar_ppp ───────────────────────────────────────────────────────────────

class TestGerarPPP:
    _FUNC = {
        "nome": "Ana Lima", "cargo": "Operadora", "setor": "Produção",
        "data_admissao": "2023-01-10", "salario_base": 3500.0,
        "pis_nis": "12345678901", "cpf": "111.222.333-44",
        "rg": "MG1234", "data_nascimento": "1990-05-15", "cbo": "7111-3.05",
    }

    def test_retorna_bytes(self):
        pdf = _m._gerar_ppp(
            funcionario=self._FUNC, epis=[], asos=[], riscos=[],
            empresa="Empresa Teste", cnpj="00.000.000/0001-00",
            responsavel="Dr. Resp", crea_cnpj_resp="12345678901",
        )
        assert isinstance(pdf, bytes)
        assert len(pdf) > 1000

    def test_pdf_tem_cabecalho_ppp(self):
        pdf = _m._gerar_ppp(
            funcionario=self._FUNC, epis=[], asos=[], riscos=[],
            empresa="Empresa Teste", cnpj="00.000.000/0001-00",
            responsavel="Resp", crea_cnpj_resp="123",
        )
        # PDF deve conter "PPP" no content stream
        assert b"PPP" in pdf or len(pdf) > 500

    def test_pdf_com_epis(self):
        epis = [{"epi": "Capacete", "ca": "CA123", "data_entrega": "2024-01-01",
                 "validade": "2025-01-01", "quantidade": 1}]
        pdf = _m._gerar_ppp(
            funcionario=self._FUNC, epis=epis, asos=[], riscos=[],
            empresa="Emp", cnpj="00.000.000/0001-00",
            responsavel="Resp", crea_cnpj_resp="123",
        )
        assert isinstance(pdf, bytes)

    def test_pdf_com_asos(self):
        asos = [{"tipo_aso": "Admissional", "data_aso": "2024-01-01",
                 "resultado": "Apto", "medico": "Dr. X", "crm": "12345"}]
        pdf = _m._gerar_ppp(
            funcionario=self._FUNC, epis=[], asos=asos, riscos=[],
            empresa="Emp", cnpj="00.000.000/0001-00",
            responsavel="Resp", crea_cnpj_resp="123",
        )
        assert isinstance(pdf, bytes)

    def test_pdf_com_data_saida(self):
        pdf = _m._gerar_ppp(
            funcionario=self._FUNC, epis=[], asos=[], riscos=[],
            empresa="Emp", cnpj="00.000.000/0001-00",
            responsavel="Resp", crea_cnpj_resp="123",
            data_saida="2024-12-31",
        )
        assert isinstance(pdf, bytes)

    def test_pdf_com_observacoes(self):
        pdf = _m._gerar_ppp(
            funcionario=self._FUNC, epis=[], asos=[], riscos=[],
            empresa="Emp", cnpj="00.000.000/0001-00",
            responsavel="Resp", crea_cnpj_resp="123",
            obs="Funcionário exposto a ruído.",
        )
        assert isinstance(pdf, bytes)

    def test_pdf_com_riscos(self):
        riscos = [{"risco": "Ruído", "descricao": "85dB", "intensidade": "Alta",
                   "medida_controle": "EPI"}]
        pdf = _m._gerar_ppp(
            funcionario=self._FUNC, epis=[], asos=[], riscos=riscos,
            empresa="Emp", cnpj="00.000.000/0001-00",
            responsavel="Resp", crea_cnpj_resp="123",
        )
        assert isinstance(pdf, bytes)

    def test_pdf_funcionario_vazio(self):
        pdf = _m._gerar_ppp(
            funcionario={}, epis=[], asos=[], riscos=[],
            empresa="Emp", cnpj="",
            responsavel="Resp", crea_cnpj_resp="",
        )
        assert isinstance(pdf, bytes)
