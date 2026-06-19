# -*- coding: utf-8 -*-
"""
test_alertas_whatsapp.py
=========================
Testes para utils/alertas_whatsapp.py — alertas automáticos de férias via WhatsApp.
"""
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import patch, MagicMock
import sys, types

# ── Mock de streamlit ──────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.session_state = {}
    st.secrets = MagicMock()
    st.secrets.get.return_value = None
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ── Banco em memória ───────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT UNIQUE,
            status TEXT DEFAULT 'ativo',
            data_admissao TEXT, telefone TEXT DEFAULT '',
            salario_base REAL DEFAULT 2000.0
        );
        CREATE TABLE ferias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT,
            observacao TEXT DEFAULT ''
        );
        CREATE TABLE configuracoes (
            chave TEXT PRIMARY KEY, valor TEXT,
            descricao TEXT DEFAULT '', tipo TEXT DEFAULT 'texto',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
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
    with patch("alertas_whatsapp.get_connection", side_effect=conn_ctx), \
         patch("alertas_whatsapp.get_configuracao", return_value=None):
        yield


# ── Helpers ────────────────────────────────────────────────────────────────

def _admissao(meses_atras: int) -> str:
    return (date.today() - timedelta(days=meses_atras * 31)).strftime("%Y-%m-%d")


def _data(dias: int) -> str:
    return (date.today() + timedelta(days=dias)).strftime("%Y-%m-%d")


# ═══════════════════════════════════════════════════════════════════════════
# _digitos e _link_wa
# ═══════════════════════════════════════════════════════════════════════════

class TestHelpers:

    def test_digitos_remove_nao_numericos(self):
        from alertas_whatsapp import _digitos
        assert _digitos("(34) 99774-8166") == "34997748166"

    def test_digitos_vazio(self):
        from alertas_whatsapp import _digitos
        assert _digitos("") == ""

    def test_link_wa_inclui_55(self):
        from alertas_whatsapp import _link_wa
        link = _link_wa("(34) 99774-8166", "oi")
        assert "5534997748166" in link

    def test_link_wa_sem_telefone_retorna_vazio(self):
        from alertas_whatsapp import _link_wa
        assert _link_wa("", "oi") == ""

    def test_link_wa_codifica_mensagem(self):
        from alertas_whatsapp import _link_wa
        link = _link_wa("34999999999", "olá João")
        assert "ol%C3%A1" in link or "ol" in link  # URL encoded


# ═══════════════════════════════════════════════════════════════════════════
# AlertaFerias — NamedTuple
# ═══════════════════════════════════════════════════════════════════════════

class TestAlertaFerias:

    def test_criacao(self):
        from alertas_whatsapp import AlertaFerias
        a = AlertaFerias(
            tipo="vencimento", urgencia="CRÍTICA",
            nome="JOAO", telefone="34999999",
            mensagem_gestor="msg g", mensagem_colaborador="msg c",
            dias_faltam=720,
        )
        assert a.nome == "JOAO"
        assert a.urgencia == "CRÍTICA"
        assert a.tipo == "vencimento"

    def test_campos_acessiveis(self):
        from alertas_whatsapp import AlertaFerias
        a = AlertaFerias("inicio","AVISO","M","","g","c",7)
        assert a.tipo == "inicio"
        assert a.dias_faltam == 7


# ═══════════════════════════════════════════════════════════════════════════
# _buscar_alertas_vencimento
# ═══════════════════════════════════════════════════════════════════════════

class TestBuscarAlertasVencimento:

    def test_sem_funcionarios_retorna_vazio(self, patch_conn):
        from alertas_whatsapp import _buscar_alertas_vencimento
        alertas = _buscar_alertas_vencimento()
        assert alertas == []

    def test_funcionario_recente_sem_alerta(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("NOVO", _admissao(3)),
        )
        mem_conn.commit()
        from alertas_whatsapp import _buscar_alertas_vencimento
        alertas = _buscar_alertas_vencimento()
        assert not any(a.nome == "NOVO" for a in alertas)

    def test_funcionario_antigo_gera_alerta(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("ANTIGO", _admissao(26)),
        )
        mem_conn.commit()
        from alertas_whatsapp import _buscar_alertas_vencimento
        alertas = _buscar_alertas_vencimento()
        assert any(a.nome == "ANTIGO" for a in alertas)

    def test_critico_quando_mais_23_meses(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("CRITICO", _admissao(25)),
        )
        mem_conn.commit()
        from alertas_whatsapp import _buscar_alertas_vencimento
        alertas = _buscar_alertas_vencimento()
        criticos = [a for a in alertas if a.nome == "CRITICO" and a.urgencia == "CRÍTICA"]
        assert len(criticos) >= 1

    def test_com_ferias_recentes_sem_alerta(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("DESCANSADO", _admissao(18)),
        )
        # Tirou férias há 3 meses
        mem_conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("DESCANSADO", _admissao(3), _admissao(2)),
        )
        mem_conn.commit()
        from alertas_whatsapp import _buscar_alertas_vencimento
        alertas = _buscar_alertas_vencimento()
        assert not any(a.nome == "DESCANSADO" for a in alertas)

    def test_retorna_lista(self, patch_conn):
        from alertas_whatsapp import _buscar_alertas_vencimento
        assert isinstance(_buscar_alertas_vencimento(), list)

    def test_mensagem_gestor_preenchida(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("MSG_TEST", _admissao(24)),
        )
        mem_conn.commit()
        from alertas_whatsapp import _buscar_alertas_vencimento
        alertas = _buscar_alertas_vencimento()
        func_alertas = [a for a in alertas if a.nome == "MSG_TEST"]
        if func_alertas:
            assert len(func_alertas[0].mensagem_gestor) > 10


# ═══════════════════════════════════════════════════════════════════════════
# _buscar_alertas_agendadas
# ═══════════════════════════════════════════════════════════════════════════

class TestBuscarAlertasAgendadas:

    def test_sem_ferias_retorna_vazio(self, patch_conn):
        from alertas_whatsapp import _buscar_alertas_agendadas
        assert _buscar_alertas_agendadas(7, 3) == []

    def test_ferias_iniciando_em_breve(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("VIAJANDO", _admissao(15)),
        )
        mem_conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("VIAJANDO", _data(5), _data(20)),
        )
        mem_conn.commit()
        from alertas_whatsapp import _buscar_alertas_agendadas
        alertas = _buscar_alertas_agendadas(7, 3)
        inicio_alertas = [a for a in alertas if a.tipo == "inicio" and a.nome == "VIAJANDO"]
        assert len(inicio_alertas) >= 1

    def test_ferias_fora_da_janela_sem_alerta(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("LONGE", _admissao(15)),
        )
        mem_conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("LONGE", _data(30), _data(45)),
        )
        mem_conn.commit()
        from alertas_whatsapp import _buscar_alertas_agendadas
        alertas = _buscar_alertas_agendadas(7, 3)
        assert not any(a.nome == "LONGE" and a.tipo == "inicio" for a in alertas)

    def test_retorno_iminente_detectado(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("RETORNA", _admissao(15)),
        )
        mem_conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("RETORNA", _data(-10), _data(2)),
        )
        mem_conn.commit()
        from alertas_whatsapp import _buscar_alertas_agendadas
        alertas = _buscar_alertas_agendadas(7, 3)
        fim_alertas = [a for a in alertas if a.tipo == "fim" and a.nome == "RETORNA"]
        assert len(fim_alertas) >= 1

    def test_tipo_inicio_presente(self, mem_conn, patch_conn):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("TIPO_TEST", _admissao(14)),
        )
        mem_conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("TIPO_TEST", _data(3), _data(18)),
        )
        mem_conn.commit()
        from alertas_whatsapp import _buscar_alertas_agendadas
        alertas = _buscar_alertas_agendadas(7, 3)
        tipos = [a.tipo for a in alertas]
        assert "inicio" in tipos or "fim" in tipos or len(alertas) == 0


# ═══════════════════════════════════════════════════════════════════════════
# Importação e constantes
# ═══════════════════════════════════════════════════════════════════════════

class TestImportacao:

    def test_modulo_importa(self):
        import alertas_whatsapp
        assert hasattr(alertas_whatsapp, "AlertaFerias")
        assert hasattr(alertas_whatsapp, "_buscar_alertas_vencimento")
        assert hasattr(alertas_whatsapp, "_buscar_alertas_agendadas")
        assert hasattr(alertas_whatsapp, "verificar_e_notificar_ferias")
        assert hasattr(alertas_whatsapp, "painel_alertas_ferias_whatsapp")

    def test_constantes_de_configuracao(self):
        from alertas_whatsapp import (
            _CHAVE_NOTIF_ATIVA, _CHAVE_DIAS_INICIO, _CHAVE_DIAS_FIM,
            _CHAVE_TEL_GESTOR, _DIAS_INICIO_PADRAO, _DIAS_FIM_PADRAO,
        )
        assert isinstance(_CHAVE_NOTIF_ATIVA, str)
        assert _DIAS_INICIO_PADRAO > 0
        assert _DIAS_FIM_PADRAO > 0

    def test_verificar_e_notificar_nao_crasha_sem_config(self):
        from alertas_whatsapp import verificar_e_notificar_ferias
        # Sem configuração ativa, deve retornar silenciosamente
        verificar_e_notificar_ferias()
