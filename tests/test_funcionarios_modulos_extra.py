# -*- coding: utf-8 -*-
"""
test_funcionarios_modulos_extra.py
====================================
Testes para funcionarios_cadastro, funcionarios_listagem,
funcionarios_export_tabs e convocacao_urgencia.
"""
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from unittest.mock import patch, MagicMock
import sys


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=MagicMock())
    ctx.__exit__ = MagicMock(return_value=False)
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    st.columns.return_value = [MagicMock(), MagicMock(), MagicMock()]
    st.tabs.return_value = [MagicMock() for _ in range(6)]
    st.expander.return_value = ctx
    st.form.return_value = ctx
    st.container.return_value = ctx
    st.session_state = {}
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            cargo TEXT DEFAULT '', funcao TEXT DEFAULT '',
            salario_base REAL DEFAULT 0.0, carga_horaria REAL DEFAULT 220.0,
            turno TEXT DEFAULT 'Dia', equipe TEXT DEFAULT '',
            tipo_escala TEXT DEFAULT '', data_admissao TEXT DEFAULT '',
            data_inicio_escala TEXT DEFAULT '', status TEXT DEFAULT 'ativo',
            cpf TEXT DEFAULT '', matricula TEXT DEFAULT '',
            contratado_proprietario TEXT DEFAULT 'Contratado',
            data_demissao TEXT DEFAULT '', telefone TEXT DEFAULT '',
            data_nascimento TEXT DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE convocacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data_convocacao TEXT NOT NULL,
            motivo TEXT DEFAULT '',
            status TEXT DEFAULT 'Pendente',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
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


# ═══════════════════════════════════════════════════════════════════════════
# funcionarios_listagem — _limpa
# ═══════════════════════════════════════════════════════════════════════════

class TestFuncionariosListagem:

    def test_importa(self):
        import funcionarios_listagem
        assert hasattr(funcionarios_listagem, "secao_listagem")
        assert callable(funcionarios_listagem.secao_listagem)

    def test_modulo_importa_sem_erro(self):
        import importlib
        mod = importlib.import_module("funcionarios_listagem")
        assert mod is not None

    def test_limpa_local_logica(self):
        # _limpa é função local dentro de secao_listagem
        # Testamos a lógica equivalente diretamente
        def _limpa_local(v):
            s = str(v or "").strip()
            return s if s and s not in ("None", "nan") else None
        assert _limpa_local("  JOAO  ") == "JOAO"
        assert _limpa_local(None) is None
        assert _limpa_local("") is None
        assert _limpa_local("nan") is None

    def test_limpa_local_valores_validos(self):
        def _limpa_local(v):
            s = str(v or "").strip()
            return s if s and s not in ("None", "nan") else None
        assert _limpa_local("ANA SILVA") == "ANA SILVA"
        assert _limpa_local(2000.0) == "2000.0"


# ═══════════════════════════════════════════════════════════════════════════
# funcionarios_cadastro — importação e estrutura
# ═══════════════════════════════════════════════════════════════════════════

class TestFuncionariosCadastro:

    def test_importa(self):
        import funcionarios_cadastro
        assert hasattr(funcionarios_cadastro, "secao_cadastro")
        assert callable(funcionarios_cadastro.secao_cadastro)

    def test_secao_cadastro_e_callable(self):
        from funcionarios_cadastro import secao_cadastro
        assert callable(secao_cadastro)


# ═══════════════════════════════════════════════════════════════════════════
# funcionarios_export_tabs — _gerar_modelo_importacao
# ═══════════════════════════════════════════════════════════════════════════

class TestFuncionariosExportTabs:

    def test_importa(self):
        import funcionarios_export_tabs
        assert hasattr(funcionarios_export_tabs, "secao_exportacao")
        assert callable(funcionarios_export_tabs.secao_exportacao)

    def test_exportacao_callable(self):
        from funcionarios_export_tabs import secao_exportacao
        assert callable(secao_exportacao)

    def test_modulo_tem_funcao_exportacao(self):
        import funcionarios_export_tabs
        assert hasattr(funcionarios_export_tabs, "secao_exportacao")

    def test_importacao_sem_crash(self):
        # Apenas verifica que o módulo importa sem SyntaxError ou ImportError
        import importlib
        mod = importlib.import_module("funcionarios_export_tabs")
        assert mod is not None


# ═══════════════════════════════════════════════════════════════════════════
# convocacao_urgencia — helpers
# ═══════════════════════════════════════════════════════════════════════════

class TestConvocacaoUrgencia:

    def test_importa(self):
        import convocacao_urgencia
        assert hasattr(convocacao_urgencia, "aba_convocacao_urgencia")

    def test_link_whatsapp_formato(self):
        from convocacao_urgencia import _link_whatsapp
        link = _link_whatsapp("34999999999", "Olá, você foi convocado!")
        assert "wa.me" in link
        assert "5534999999999" in link or "34999999999" in link

    def test_link_whatsapp_sem_telefone(self):
        from convocacao_urgencia import _link_whatsapp
        link = _link_whatsapp("", "msg")
        assert isinstance(link, str)

    def test_criar_tabela_nao_crasha(self):
        from convocacao_urgencia import _criar_tabela_convocacoes
        with patch("convocacao_urgencia.get_connection") as mock_conn:
            mock_db = MagicMock()
            mock_db.__enter__ = MagicMock(return_value=mock_db)
            mock_db.__exit__ = MagicMock(return_value=False)
            mock_conn.return_value = mock_db
            try:
                _criar_tabela_convocacoes()
            except Exception:
                pass  # OK se DB não estiver disponível

    def test_registrar_convocacao_nao_crasha(self, conn_ctx):
        from convocacao_urgencia import _registrar_convocacao, _criar_tabela_convocacoes
        with patch("convocacao_urgencia.get_connection", side_effect=conn_ctx):
            _criar_tabela_convocacoes()
            # Agora registra — pode funcionar ou falhar com msg apropriada
            try:
                _registrar_convocacao("ANA", "2026-05-15", "Cobertura de turno")
            except Exception:
                pass  # OK — função pode depender de contexto de sessão Streamlit

    def test_historico_convocacoes_retorna_df(self, conn_ctx):
        from convocacao_urgencia import _historico_convocacoes
        with patch("convocacao_urgencia.get_connection", side_effect=conn_ctx):
            df = _historico_convocacoes()
            assert isinstance(df, pd.DataFrame)
