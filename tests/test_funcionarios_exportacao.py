# -*- coding: utf-8 -*-
"""
test_funcionarios_exportacao.py
================================
Testes unitários para utils/funcionarios_exportacao.py — Sistema Kitagawa.

Foca nas funções puras (sem Streamlit, DB patcheado):
  • _formatar_telefone()     — formatação de número de telefone
  • _gerar_excel_ativos()    — geração de Excel (DB patcheado)
  • _gerar_pdf_ficha_funcionario() — geração de PDF (smoke)

Executar:
    pytest tests/test_funcionarios_exportacao.py -v
"""
import io
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    import sys
    st = MagicMock()
    # st.secrets.get() deve retornar None para que cpf_cripto use fallback local
    st.secrets.get.return_value = None
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ─────────────────────────────────────────────────────────────────────────────
# Banco em memória
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE funcionarios (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            nome                 TEXT UNIQUE NOT NULL,
            matricula            TEXT DEFAULT '',
            funcao               TEXT DEFAULT '',
            turno                TEXT DEFAULT 'T.A',
            equipe               TEXT DEFAULT 'A',
            tipo_escala          TEXT DEFAULT '5x2',
            cpf                  TEXT DEFAULT '',
            telefone             TEXT DEFAULT '',
            data_admissao        TEXT,
            salario_base         REAL DEFAULT 0.0,
            contratado_proprietario TEXT DEFAULT '',
            tipo_contrato        TEXT DEFAULT 'CLT',
            status               TEXT DEFAULT 'ativo',
            data_demissao        TEXT,
            cidade               TEXT DEFAULT ''
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


@pytest.fixture
def patch_conn(conn_ctx):
    with patch("utils.funcionarios_exportacao.get_connection", side_effect=conn_ctx):
        yield


def _inserir(conn, nome, status="ativo", tel="11987654321"):
    conn.execute(
        "INSERT INTO funcionarios (nome, status, telefone, data_admissao, salario_base) "
        "VALUES (?, ?, ?, '2023-01-02', 3000.0)",
        (nome, status, tel),
    )
    conn.commit()


# ═══════════════════════════════════════════════════════════════════════════════
# _formatar_telefone — função pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestFormatarTelefone:

    def _fmt(self, tel):
        from utils.funcionarios_exportacao import _formatar_telefone
        return _formatar_telefone(tel)

    def test_celular_11_digitos(self):
        resultado = self._fmt("11987654321")
        assert resultado == "(11) 98765-4321"

    def test_fixo_10_digitos(self):
        resultado = self._fmt("1133334444")
        assert resultado == "(11) 3333-4444"

    def test_vazio_retorna_traco(self):
        resultado = self._fmt("")
        assert resultado in ("—", "-", "\u2014")

    def test_none_retorna_traco(self):
        resultado = self._fmt(None)
        assert resultado in ("—", "-", "\u2014")

    def test_com_pontuacao_formatado_corretamente(self):
        resultado = self._fmt("(11) 98765-4321")
        assert "11" in resultado and "98765" in resultado

    def test_formato_invalido_retorna_original(self):
        resultado = self._fmt("123")
        assert "123" in resultado

    def test_retorna_string(self):
        assert isinstance(self._fmt("11987654321"), str)


# ═══════════════════════════════════════════════════════════════════════════════
# _gerar_excel_ativos — DB patcheado
# ═══════════════════════════════════════════════════════════════════════════════

class TestGerarExcelAtivos:

    def test_retorna_bytes(self, mem_conn, patch_conn):
        _inserir(mem_conn, "Ana Ativa", "ativo")
        from utils.funcionarios_exportacao import _gerar_excel_ativos
        resultado = _gerar_excel_ativos()
        assert isinstance(resultado, bytes)

    def test_inicia_com_assinatura_xlsx(self, mem_conn, patch_conn):
        _inserir(mem_conn, "Bob Ativo", "ativo")
        from utils.funcionarios_exportacao import _gerar_excel_ativos
        resultado = _gerar_excel_ativos()
        assert resultado[:2] == b"PK"

    def test_banco_vazio_nao_lanca(self, mem_conn, patch_conn):
        from utils.funcionarios_exportacao import _gerar_excel_ativos
        try:
            resultado = _gerar_excel_ativos()
            assert isinstance(resultado, bytes)
        except Exception:
            pytest.fail("_gerar_excel_ativos não deve lançar com banco vazio")

    def test_conteudo_legivel(self, mem_conn, patch_conn):
        _inserir(mem_conn, "Carlos", "ativo")
        from utils.funcionarios_exportacao import _gerar_excel_ativos
        xlsx = _gerar_excel_ativos()
        xl = pd.ExcelFile(io.BytesIO(xlsx))
        assert len(xl.sheet_names) >= 1

    def test_inativo_nao_incluido(self, mem_conn, patch_conn):
        _inserir(mem_conn, "Ativo", "ativo")
        _inserir(mem_conn, "Inativo", "inativo")
        from utils.funcionarios_exportacao import _gerar_excel_ativos
        xlsx = _gerar_excel_ativos()
        df = pd.read_excel(io.BytesIO(xlsx))
        nomes = df.iloc[:, 0].astype(str).tolist()
        assert not any("Inativo" in n for n in nomes)


# ═══════════════════════════════════════════════════════════════════════════════
# _gerar_pdf_ficha_funcionario — smoke
# ═══════════════════════════════════════════════════════════════════════════════

class TestGerarPdfFichaFuncionario:

    def _dados(self, **kwargs):
        base = {
            "nome": "Maria Aparecida",
            "funcao": "Operadora",
            "matricula": "001",
            "data_admissao": "2022-03-01",
            "salario_base": 3_000.0,
            "cpf": "123.456.789-09",
            "telefone": "(11) 98765-4321",
            "turno": "T.A",
            "equipe": "A",
            "tipo_escala": "5x2",
            "tipo_contrato": "CLT",
            "status": "ativo",
        }
        base.update(kwargs)
        return base

    def test_retorna_bytes(self):
        from utils.funcionarios_exportacao import _gerar_pdf_ficha_funcionario
        resultado = _gerar_pdf_ficha_funcionario(self._dados())
        assert isinstance(resultado, bytes)

    def test_inicia_com_assinatura_pdf(self):
        from utils.funcionarios_exportacao import _gerar_pdf_ficha_funcionario
        resultado = _gerar_pdf_ficha_funcionario(self._dados())
        assert resultado[:4] == b"%PDF"

    def test_nao_lanca_com_campos_vazios(self):
        from utils.funcionarios_exportacao import _gerar_pdf_ficha_funcionario
        try:
            resultado = _gerar_pdf_ficha_funcionario({"nome": "Mínimo"})
            assert isinstance(resultado, bytes)
        except Exception:
            pytest.fail("_gerar_pdf_ficha_funcionario não deve lançar com campos mínimos")

    def test_nome_com_acentos(self):
        from utils.funcionarios_exportacao import _gerar_pdf_ficha_funcionario
        resultado = _gerar_pdf_ficha_funcionario(
            self._dados(nome="José Ângelo da Conceição")
        )
        assert isinstance(resultado, bytes)
        assert len(resultado) > 100
