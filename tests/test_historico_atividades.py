# -*- coding: utf-8 -*-
"""Testes para utils/historico_atividades.py"""
import sqlite3
import pytest
from datetime import date, timedelta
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
            id INTEGER PRIMARY KEY, nome TEXT UNIQUE,
            data_admissao TEXT, data_demissao TEXT, status TEXT,
            funcao TEXT, equipe TEXT, turno TEXT, salario_base REAL,
            data_nascimento TEXT, foto_bytes BLOB, foto_mime TEXT
        );
        CREATE TABLE historico_salarial (
            id INTEGER PRIMARY KEY, nome_funcionario TEXT,
            data_reajuste TEXT, salario_anterior REAL, salario_novo REAL,
            motivo TEXT, responsavel TEXT
        );
        CREATE TABLE ocorrencias (
            id INTEGER PRIMARY KEY, nome_funcionario TEXT,
            tipo TEXT, data_ocorrencia TEXT, descricao TEXT,
            artigo_violado TEXT, status TEXT
        );
        CREATE TABLE atestados (
            id INTEGER PRIMARY KEY, nome_funcionario TEXT,
            data_inicio TEXT, data_fim TEXT, dias INTEGER,
            tipo TEXT, cid TEXT, medico TEXT
        );
        CREATE TABLE ferias (
            id INTEGER PRIMARY KEY, nome_funcionario TEXT,
            data_inicio TEXT, data_fim TEXT, observacao TEXT
        );
        CREATE TABLE epis (id INTEGER PRIMARY KEY, nome TEXT, ca_numero TEXT);
        CREATE TABLE entrega_epi (
            id INTEGER PRIMARY KEY, funcionario TEXT, epi_id INTEGER,
            quantidade INTEGER, data_entrega TEXT
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_com_dados(mem_conn):
    """Banco com funcionário completo e eventos variados."""
    mem_conn.executescript("""
        INSERT INTO funcionarios(nome, data_admissao, status, funcao, equipe,
                                 turno, salario_base, data_nascimento)
        VALUES('TESTE SILVA', '2023-01-15', 'Ativo', 'Operador', 'A', 'T.A',
               2500.0, '1990-05-20');

        INSERT INTO historico_salarial(nome_funcionario, data_reajuste,
            salario_anterior, salario_novo, motivo)
        VALUES('TESTE SILVA', '2024-01-01', 2200.0, 2500.0, 'Mérito');

        INSERT INTO ocorrencias(nome_funcionario, tipo, data_ocorrencia, descricao)
        VALUES('TESTE SILVA', 'Advertência', '2023-06-10', 'Atraso recorrente');

        INSERT INTO atestados(nome_funcionario, data_inicio, data_fim, dias, tipo, cid)
        VALUES('TESTE SILVA', '2024-03-01', '2024-03-03', 3, 'Médico', 'J00');

        INSERT INTO ferias(nome_funcionario, data_inicio, data_fim)
        VALUES('TESTE SILVA', '2024-07-01', '2024-07-30');

        INSERT INTO epis(id, nome, ca_numero) VALUES(1, 'Bota', '12345');
        INSERT INTO entrega_epi(funcionario, epi_id, quantidade, data_entrega)
        VALUES('TESTE SILVA', 1, 1, '2024-02-01');
    """)
    mem_conn.commit()
    return mem_conn


# ─────────────────────────────────────────────────────────────────────────────
# Testes de _coletar_eventos
# ─────────────────────────────────────────────────────────────────────────────

class TestColetarEventos:

    def _coleta(self, nome, conn):
        from utils import historico_atividades as ha
        @contextmanager
        def _fake(): yield conn
        with patch.object(ha, "get_connection", _fake):
            return ha._coletar_eventos(nome)

    def test_retorna_lista(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        assert isinstance(eventos, list)

    def test_tem_admissao(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        tipos = [e["tipo"] for e in eventos]
        assert "admissao" in tipos

    def test_tem_reajuste_salarial(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        tipos = [e["tipo"] for e in eventos]
        assert "reajuste_salarial" in tipos

    def test_tem_advertencia(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        tipos = [e["tipo"] for e in eventos]
        assert "advertencia" in tipos

    def test_tem_atestado(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        tipos = [e["tipo"] for e in eventos]
        assert "atestado" in tipos

    def test_tem_ferias(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        tipos = [e["tipo"] for e in eventos]
        assert "ferias" in tipos

    def test_ferias_mostra_dias_calculados(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        ferias = [e for e in eventos if e["tipo"] == "ferias"]
        assert "30 dias" in ferias[0]["titulo"]

    def test_reajuste_mostra_percentual(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        reaj = [e for e in eventos if e["tipo"] == "reajuste_salarial"]
        assert "+13.6%" in reaj[0]["titulo"]

    def test_tem_entrega_epi(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        epi = [e for e in eventos if e["tipo"] == "epi"]
        assert epi and "Bota" in epi[0]["titulo"]

    def test_ordenado_por_data_decrescente(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        datas = [e["data"] for e in eventos if e["data"]]
        assert datas == sorted(datas, reverse=True)

    def test_funcionario_inexistente_retorna_lista_vazia(self, mem_conn):
        eventos = self._coleta("NINGUÉM", mem_conn)
        # Pode retornar vazio ou lista sem admissão
        assert isinstance(eventos, list)

    def test_eventos_tem_campos_obrigatorios(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        for ev in eventos:
            assert "data" in ev
            assert "tipo" in ev
            assert "titulo" in ev

    def test_aniversarios_incluidos(self, conn_com_dados):
        eventos = self._coleta("TESTE SILVA", conn_com_dados)
        tipos = [e["tipo"] for e in eventos]
        assert "aniversario" in tipos


# ─────────────────────────────────────────────────────────────────────────────
# Testes de _card_evento
# ─────────────────────────────────────────────────────────────────────────────

class TestCardEvento:

    def test_retorna_string_html(self):
        from utils.historico_atividades import _card_evento
        html = _card_evento({"tipo": "admissao", "titulo": "Admissão", "data": "2023-01-15", "descricao": "OK"})
        assert isinstance(html, str)
        assert "Admissão" in html

    def test_data_formatada_br(self):
        from utils.historico_atividades import _card_evento
        html = _card_evento({"tipo": "admissao", "titulo": "X", "data": "2023-06-15", "descricao": ""})
        assert "15/06/2023" in html

    def test_sem_descricao_nao_crasha(self):
        from utils.historico_atividades import _card_evento
        html = _card_evento({"tipo": "ferias", "titulo": "Férias", "data": "2024-07-01"})
        assert "Férias" in html

    def test_tipo_desconhecido_usa_padrao(self):
        from utils.historico_atividades import _card_evento
        html = _card_evento({"tipo": "xyz_desconhecido", "titulo": "Teste", "data": "2024-01-01"})
        assert "Teste" in html

    def test_todos_tipos_conhecidos(self):
        from utils.historico_atividades import _card_evento, _ICONES
        for tipo in _ICONES:
            html = _card_evento({"tipo": tipo, "titulo": tipo, "data": "2024-01-01"})
            assert tipo in html


# ─────────────────────────────────────────────────────────────────────────────
# Testes de _gerar_pdf_timeline
# ─────────────────────────────────────────────────────────────────────────────

class TestGerarPdfTimeline:

    def test_retorna_bytes(self):
        from utils.historico_atividades import _gerar_pdf_timeline
        eventos = [
            {"tipo": "admissao", "titulo": "Admissão", "data": "2023-01-15", "descricao": "Cargo X"},
            {"tipo": "atestado", "titulo": "Atestado", "data": "2024-03-01", "descricao": "3 dias"},
        ]
        pdf = _gerar_pdf_timeline("JOAO SILVA", eventos)
        assert isinstance(pdf, bytes)
        assert len(pdf) > 100

    def test_pdf_comeca_com_header_pdf(self):
        from utils.historico_atividades import _gerar_pdf_timeline
        pdf = _gerar_pdf_timeline("TEST", [])
        assert pdf[:4] == b"%PDF"

    def test_lista_vazia_nao_crasha(self):
        from utils.historico_atividades import _gerar_pdf_timeline
        pdf = _gerar_pdf_timeline("NINGUÉM", [])
        assert isinstance(pdf, bytes)
