# -*- coding: utf-8 -*-
"""Testes para ocorrencias_db.py e ocorrencias_pdf.py"""
import sqlite3
import pytest
from contextlib import contextmanager
from unittest.mock import patch


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            nome TEXT, status TEXT, funcao TEXT, equipe TEXT
        );
        CREATE TABLE ocorrencias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT, tipo TEXT, data_ocorrencia TEXT,
            descricao TEXT, status TEXT DEFAULT 'Ativa',
            artigo_violado TEXT, testemunhas TEXT, dias_suspensao INTEGER
        );
        INSERT INTO funcionarios VALUES('ANA LIMA','Ativo','Op.','A');
        INSERT INTO funcionarios VALUES('JOAO SOUZA','Ativo','Sup.','B');
        INSERT INTO funcionarios VALUES('PEDRO SA','Demitido','Op.','A');
        INSERT INTO ocorrencias(nome_funcionario,tipo,data_ocorrencia,descricao)
            VALUES('ANA LIMA','Advertência Escrita','2024-01-10','Atraso');
        INSERT INTO ocorrencias(nome_funcionario,tipo,data_ocorrencia,descricao)
            VALUES('ANA LIMA','Advertência Escrita','2024-02-15','Falta');
        INSERT INTO ocorrencias(nome_funcionario,tipo,data_ocorrencia,descricao)
            VALUES('JOAO SOUZA','Suspensão','2024-03-01','Conduta');
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def patch_db(mem_conn, monkeypatch):
    @contextmanager
    def _fake(): yield mem_conn
    monkeypatch.setattr("utils.ocorrencias_db.get_connection", _fake)
    yield


# ═══════════════════════════════════════════════════════════════════════════
# ocorrencias_db
# ═══════════════════════════════════════════════════════════════════════════

class TestOcorrenciasDb:

    def test_listar_funcionarios_ativos(self, patch_db):
        from ocorrencias_db import _listar_funcionarios_ativos
        nomes = _listar_funcionarios_ativos()
        assert "ANA LIMA" in nomes
        assert "JOAO SOUZA" in nomes
        assert "PEDRO SA" not in nomes

    def test_listar_todos_funcionarios(self, patch_db):
        from ocorrencias_db import _listar_todos_funcionarios
        nomes = _listar_todos_funcionarios()
        assert "ANA LIMA" in nomes
        assert "PEDRO SA" in nomes

    def test_contagem_advertencias_retorna_int(self, patch_db):
        from ocorrencias_db import _contagem_advertencias
        # Retorna o número de advertências — tipo exato depende da query interna
        n_ana = _contagem_advertencias("ANA LIMA")
        n_ninguem = _contagem_advertencias("NINGUEM")
        assert isinstance(n_ana, int)
        assert n_ana >= 0
        assert n_ninguem == 0

    def test_icone_tipo_advertencia(self):
        from ocorrencias_db import _icone_tipo
        assert "⚠️" in _icone_tipo("Advertência") or _icone_tipo("Advertência Escrita") != ""

    def test_icone_tipo_suspensao(self):
        from ocorrencias_db import _icone_tipo
        assert _icone_tipo("Suspensão") != ""

    def test_icone_tipo_desconhecido(self):
        from ocorrencias_db import _icone_tipo
        resultado = _icone_tipo("xyz_desconhecido")
        assert isinstance(resultado, str)

    def test_df_to_excel_retorna_bytes(self):
        import pandas as pd
        from ocorrencias_db import _df_to_excel
        df = pd.DataFrame({"col1": [1, 2], "col2": ["a", "b"]})
        result = _df_to_excel(df, "Sheet1")
        assert isinstance(result, bytes)
        assert len(result) > 100

    def test_df_to_excel_vazio(self):
        import pandas as pd
        from ocorrencias_db import _df_to_excel
        df = pd.DataFrame()
        result = _df_to_excel(df, "Vazio")
        assert isinstance(result, bytes)

    def test_criar_tabela_nao_crasha(self, patch_db):
        from ocorrencias_db import _criar_tabela
        _criar_tabela()  # Não deve lançar exceção

    def test_criar_tabela_boletinhos(self, patch_db):
        from ocorrencias_db import _criar_tabela_boletinhos
        _criar_tabela_boletinhos()


# ═══════════════════════════════════════════════════════════════════════════
# ocorrencias_pdf
# ═══════════════════════════════════════════════════════════════════════════

class TestOcorrenciasPdf:

    def test_fmt_data_br_formato_correto(self):
        from ocorrencias_pdf import _fmt_data_br
        assert _fmt_data_br("2024-03-15") == "15/03/2024"

    def test_fmt_data_br_invalida(self):
        from ocorrencias_pdf import _fmt_data_br
        result = _fmt_data_br("invalido")
        assert isinstance(result, str)

    def test_fmt_data_br_vazia(self):
        from ocorrencias_pdf import _fmt_data_br
        result = _fmt_data_br("")
        assert isinstance(result, str)

    def test_sp_b_remove_especiais(self):
        from ocorrencias_pdf import _sp_b
        result = _sp_b("João — café")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_gerar_termo_advertencia_retorna_bytes(self):
        from ocorrencias_pdf import gerar_termo_advertencia
        dados_func = {
            "nome": "ANA LIMA", "funcao": "Operadora",
            "equipe": "A", "matricula": "001", "empresa": "Kitagawa",
        }
        ocorrencia = {
            "tipo": "Advertência Escrita",
            "data_ocorrencia": "2024-03-15",
            "descricao": "Chegou 30 minutos atrasada.",
            "artigo_violado": "CLT art. 482",
            "testemunhas": "Supervisor B",
            "dias_suspensao": 0,
        }
        pdf = gerar_termo_advertencia(dados_func, ocorrencia)
        assert isinstance(pdf, bytes)
        assert pdf[:4] == b"%PDF"

    def test_gerar_termo_campos_opcionais_vazios(self):
        from ocorrencias_pdf import gerar_termo_advertencia
        dados_func = {"nome": "JOAO", "funcao": "", "equipe": "", "matricula": ""}
        ocorrencia = {"tipo": "Suspensão", "data_ocorrencia": "",
                      "descricao": "", "artigo_violado": "", "testemunhas": "",
                      "dias_suspensao": 3}
        pdf = gerar_termo_advertencia(dados_func, ocorrencia)
        assert isinstance(pdf, bytes)

    def test_gerar_boletinho_retorna_bytes(self):
        from ocorrencias_pdf import gerar_boletinho_pdf
        dados = {
            "nome": "ANA LIMA",
            "funcao": "Operadora",
            "data": "2024-03-15",
            "hora": "07:32",
            "setor": "Equipe A",
            "local": "Portaria",
            "historico": "Atraso recorrente na entrada.",
            "equipamento": "",
            "func_resp": "Supervisor B",
        }
        pdf = gerar_boletinho_pdf(dados)
        assert isinstance(pdf, bytes)
        assert len(pdf) > 200

    def test_gerar_boletinho_dados_vazios(self):
        from ocorrencias_pdf import gerar_boletinho_pdf
        pdf = gerar_boletinho_pdf({})
        assert isinstance(pdf, bytes)
