# -*- coding: utf-8 -*-
"""Testes para epi_db.py e epi_pdf.py"""
import sqlite3
import pytest
from contextlib import contextmanager


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            nome TEXT, status TEXT, funcao TEXT, equipe TEXT,
            agente_nocivo TEXT
        );
        CREATE TABLE epis_cadastro (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT, ca_numero TEXT, vida_util_meses INTEGER,
            tamanho_padrao TEXT, ativo INTEGER DEFAULT 1,
            estoque_atual INTEGER DEFAULT 0
        );
        CREATE TABLE epi_entregas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT, item_nome TEXT,
            data_entrega TEXT, data_vencimento TEXT,
            quantidade INTEGER DEFAULT 1, ca_numero TEXT,
            responsavel TEXT, funcionario_assinou INTEGER DEFAULT 0
        );
        INSERT INTO funcionarios VALUES('ANA LIMA','Ativo','Op.','A','Sim');
        INSERT INTO funcionarios VALUES('JOAO SOUZA','Ativo','Sup.','B','Não');
        INSERT INTO funcionarios VALUES('PEDRO SA','Demitido','Op.','A','Sim');
        INSERT INTO epis_cadastro(nome,ca_numero,vida_util_meses,estoque_atual)
            VALUES('Capacete','12345',24,10);
        INSERT INTO epis_cadastro(nome,ca_numero,vida_util_meses,estoque_atual)
            VALUES('Luvas','67890',6,5);
        INSERT INTO epi_entregas(nome_funcionario,item_nome,data_entrega,data_vencimento,ca_numero)
            VALUES('ANA LIMA','Capacete','2024-01-10','2026-01-10','12345');
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def patch_db(mem_conn, monkeypatch):
    @contextmanager
    def _fake(): yield mem_conn
    monkeypatch.setattr("utils.epi_db.get_connection", _fake)
    yield


class TestEpiDb:

    def test_listar_funcionarios_ativos(self, patch_db):
        from epi_db import _listar_funcionarios_ativos
        nomes = _listar_funcionarios_ativos()
        assert "ANA LIMA" in nomes
        assert "JOAO SOUZA" in nomes
        assert "PEDRO SA" not in nomes

    def test_listar_epis_ativos_retorna_df(self, patch_db):
        import pandas as pd
        from epi_db import _listar_epis_ativos
        df = _listar_epis_ativos()
        assert isinstance(df, pd.DataFrame)

    def test_listar_epis_tem_colunas(self, patch_db):
        from epi_db import _listar_epis_ativos
        df = _listar_epis_ativos()
        if not df.empty:
            assert "nome" in df.columns

    def test_fmt_data_formato_correto(self):
        from epi_db import _fmt_data
        assert _fmt_data("2024-03-15") == "15/03/2024"

    def test_fmt_data_invalida(self):
        from epi_db import _fmt_data
        result = _fmt_data("invalido")
        assert isinstance(result, str)

    def test_fmt_data_vazia(self):
        from epi_db import _fmt_data
        assert isinstance(_fmt_data(""), str)

    def test_df_to_excel_retorna_bytes(self):
        import pandas as pd
        from epi_db import _df_to_excel
        df = pd.DataFrame({"EPI": ["Capacete"], "Qtd": [1]})
        result = _df_to_excel(df, "EPI")
        assert isinstance(result, bytes)
        assert len(result) > 100

    def test_sp_safe_encoding(self):
        from epi_db import _sp
        result = _sp("Óculos de proteção — Nível A")
        assert isinstance(result, str)

    def test_criar_tabelas_nao_crasha(self, patch_db):
        from epi_db import _criar_tabelas
        _criar_tabelas()


class TestEpiPdf:

    def test_gerar_ficha_epi_pdf_retorna_bytes(self):
        from epi_pdf import gerar_ficha_epi_pdf
        entregas = [
            {"item_nome": "Capacete", "data_entrega": "2024-01-10",
             "data_vencimento": "2026-01-10", "quantidade": 1,
             "ca_numero": "12345", "responsavel": "Gestor A",
             "funcionario_assinou": True},
        ]
        pdf = gerar_ficha_epi_pdf(
            funcionario="ANA LIMA",
            funcao="Operadora",
            setor="Equipe A",
            matricula="001",
            entregas=entregas,
        )
        assert isinstance(pdf, bytes)
        assert pdf[:4] == b"%PDF"

    def test_ficha_epi_sem_entregas(self):
        from epi_pdf import gerar_ficha_epi_pdf
        pdf = gerar_ficha_epi_pdf("JOAO", "Op.", "Equipe B", "002", [])
        assert isinstance(pdf, bytes)

    def test_ficha_epi_multiplas_entregas(self):
        from epi_pdf import gerar_ficha_epi_pdf
        entregas = [
            {"item_nome": f"EPI {i}", "data_entrega": "2024-01-10",
             "data_vencimento": "2025-01-10", "quantidade": 1,
             "ca_numero": str(i*100), "responsavel": "Gestor",
             "funcionario_assinou": False}
            for i in range(5)
        ]
        pdf = gerar_ficha_epi_pdf("PEDRO", "Aux.", "Equipe C", "003", entregas)
        assert isinstance(pdf, bytes)

    def test_ficha_epi_data_validade_none(self):
        from epi_pdf import gerar_ficha_epi_pdf
        entregas = [{"item_nome": "Luvas", "data_entrega": "2024-01-01",
                     "data_vencimento": "2025-01-01", "quantidade": 2,
                     "ca_numero": "99", "responsavel": "", "funcionario_assinou": False}]
        pdf = gerar_ficha_epi_pdf("MARIA", "Op.", "Equipe D", "004", entregas)
        assert isinstance(pdf, bytes)
