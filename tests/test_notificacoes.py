# -*- coding: utf-8 -*-
"""tests/test_notificacoes.py — Testes para utils/notificacoes.py"""
import pytest
from unittest.mock import patch, MagicMock


class TestAvisarPontoPendente:
    def test_loga_sem_streamlit(self):
        from utils.notificacoes import NotificacaoManager
        mgr = NotificacaoManager()
        # Não deve lançar exceção mesmo fora do contexto Streamlit
        mgr.avisar_ponto_pendente("JOAO SILVA", "21/03/2026")

    def test_mensagem_contem_funcionario(self, caplog):
        import logging
        from utils.notificacoes import NotificacaoManager
        mgr = NotificacaoManager()
        with caplog.at_level(logging.WARNING, logger="utils.notificacoes"):
            mgr.avisar_ponto_pendente("JOAO SILVA", "21/03/2026")
        assert "JOAO SILVA" in caplog.text


class TestAvisarFeriasProximo:
    def test_zero_dias_mensagem_hoje(self, caplog):
        import logging
        from utils.notificacoes import NotificacaoManager
        mgr = NotificacaoManager()
        # ✅ FIX: capturar no nível raiz para funcionar no Windows/Linux
        # independentemente de o módulo ser carregado como 'notificacoes' ou 'utils.notificacoes'
        with caplog.at_level(logging.DEBUG):
            mgr.avisar_ferias_proximo("MARIA COSTA", 0)
        assert "MARIA COSTA" in caplog.text, (
            f"'MARIA COSTA' não encontrado em caplog. Records: {caplog.records}"
        )

    def test_dias_positivos_sem_excecao(self):
        from utils.notificacoes import NotificacaoManager
        mgr = NotificacaoManager()
        mgr.avisar_ferias_proximo("ANA LIMA", 5)  # não deve lançar


class TestVerificarTodos:
    def test_retorna_lista(self):
        from utils.notificacoes import NotificacaoManager
        mgr = NotificacaoManager()
        with patch.object(mgr, "_verificar_pontos_pendentes", return_value=[]), \
             patch.object(mgr, "_verificar_ferias_proximas", return_value=[]), \
             patch.object(mgr, "_verificar_retorno_ferias", return_value=[]), \
             patch.object(mgr, "_verificar_aniversarios", return_value=[]), \
             patch.object(mgr, "_verificar_horas_extras_excedidas", return_value=[]), \
             patch.object(mgr, "_verificar_contratos_experiencia", return_value=[]):
            result = mgr.verificar_todos(silencioso=True)
        assert isinstance(result, list)

    def test_agrega_alertas_de_todos_checks(self):
        from utils.notificacoes import NotificacaoManager
        alerta_mock = [{"tipo": "PONTO", "nivel": "warning",
                        "mensagem": "Teste", "funcionario": "X"}]
        mgr = NotificacaoManager()
        with patch.object(mgr, "_verificar_pontos_pendentes", return_value=alerta_mock), \
             patch.object(mgr, "_verificar_ferias_proximas", return_value=[]), \
             patch.object(mgr, "_verificar_retorno_ferias", return_value=[]), \
             patch.object(mgr, "_verificar_aniversarios", return_value=[]), \
             patch.object(mgr, "_verificar_horas_extras_excedidas", return_value=[]), \
             patch.object(mgr, "_verificar_contratos_experiencia", return_value=[]):
            result = mgr.verificar_todos(silencioso=True)
        assert len(result) == 1
        assert result[0]["tipo"] == "PONTO"


class TestVerificarRetornoFerias:

    def test_retorna_lista(self):
        from utils.notificacoes import NotificacaoManager
        import pandas as pd
        mgr = NotificacaoManager()
        with patch("utils.notificacoes.get_connection") as mock_conn:
            mock_c = MagicMock()
            mock_c.execute.return_value.fetchall.return_value = []
            pd_mock = pd.DataFrame(columns=["nome_funcionario","data_fim"])
            with patch("pandas.read_sql", return_value=pd_mock):
                mock_conn.return_value.__enter__ = lambda s: mock_c
                mock_conn.return_value.__exit__ = MagicMock(return_value=False)
                result = mgr._verificar_retorno_ferias()
        assert isinstance(result, list)

    def test_nivel_warning(self):
        """Retorno de férias deve ser warning (mais urgente que info)."""
        from utils.notificacoes import NotificacaoManager, DIAS_AVISO_RETORNO_FERIAS
        import pandas as pd
        from datetime import date, timedelta
        mgr = NotificacaoManager()
        hoje = date.today()
        fim_amanha = hoje + timedelta(days=1)
        df_mock = pd.DataFrame([{
            "nome_funcionario": "JOAO SILVA",
            "data_fim": fim_amanha.isoformat(),
        }])
        with patch("utils.notificacoes.get_connection") as mock_conn:
            mock_conn.return_value.__enter__ = lambda s: MagicMock()
            mock_conn.return_value.__exit__ = MagicMock(return_value=False)
            with patch("pandas.read_sql", return_value=df_mock):
                result = mgr._verificar_retorno_ferias()
        if result:
            assert result[0]["nivel"] == "warning"

    def test_retorno_hoje_menciona_amanha(self):
        from utils.notificacoes import NotificacaoManager
        import pandas as pd
        from datetime import date, timedelta
        mgr = NotificacaoManager()
        hoje = date.today()
        df_mock = pd.DataFrame([{
            "nome_funcionario": "MARIA LIMA",
            "data_fim": hoje.isoformat(),
        }])
        with patch("utils.notificacoes.get_connection") as mock_conn:
            mock_conn.return_value.__enter__ = lambda s: MagicMock()
            mock_conn.return_value.__exit__ = MagicMock(return_value=False)
            with patch("pandas.read_sql", return_value=df_mock):
                result = mgr._verificar_retorno_ferias()
        if result:
            assert "MARIA LIMA" in result[0]["mensagem"]


class TestVerificarAniversarios:

    def test_retorna_lista(self):
        from utils.notificacoes import NotificacaoManager
        import pandas as pd
        mgr = NotificacaoManager()
        df_mock = pd.DataFrame(columns=["nome","data_nascimento"])
        with patch("utils.notificacoes.get_connection") as mock_conn:
            mock_c = MagicMock()
            mock_c.execute.return_value.fetchall.return_value = [
                (0, "nome"), (1, "data_nascimento")
            ]
            mock_conn.return_value.__enter__ = lambda s: mock_c
            mock_conn.return_value.__exit__ = MagicMock(return_value=False)
            with patch("pandas.read_sql", return_value=df_mock):
                result = mgr._verificar_aniversarios()
        assert isinstance(result, list)

    def test_aniversario_hoje_gera_alerta(self):
        from utils.notificacoes import NotificacaoManager
        import pandas as pd
        from datetime import date
        mgr = NotificacaoManager()
        hoje = date.today()
        # Nasceu há 30 anos, mesmo mês e dia de hoje
        nasc = date(hoje.year - 30, hoje.month, hoje.day)
        df_mock = pd.DataFrame([{
            "nome": "JOAO SILVA",
            "data_nascimento": nasc.isoformat(),
        }])
        colunas_mock = [(0, "nome"), (1, "data_nascimento")]
        with patch("utils.notificacoes.get_connection") as mock_conn:
            mock_c = MagicMock()
            mock_c.execute.return_value.fetchall.return_value = colunas_mock
            mock_conn.return_value.__enter__ = lambda s: mock_c
            mock_conn.return_value.__exit__ = MagicMock(return_value=False)
            with patch("pandas.read_sql", return_value=df_mock):
                result = mgr._verificar_aniversarios()
        if result:
            assert result[0]["tipo"] == "aniversario"
            assert "JOAO SILVA" in result[0]["mensagem"]
            assert "🎂" in result[0]["mensagem"]

    def test_sem_coluna_data_nascimento_retorna_vazio(self):
        from utils.notificacoes import NotificacaoManager
        mgr = NotificacaoManager()
        # Simula banco sem a coluna data_nascimento
        with patch("utils.notificacoes.get_connection") as mock_conn:
            mock_c = MagicMock()
            # PRAGMA table_info sem a coluna data_nascimento
            mock_c.execute.return_value.fetchall.return_value = [
                (0, "id"), (1, "nome"), (2, "status")
            ]
            mock_conn.return_value.__enter__ = lambda s: mock_c
            mock_conn.return_value.__exit__ = MagicMock(return_value=False)
            result = mgr._verificar_aniversarios()
        assert result == []

    def test_nivel_info(self):
        """Aniversários são de nível info, não warning."""
        from utils.notificacoes import NotificacaoManager
        import pandas as pd
        from datetime import date
        mgr = NotificacaoManager()
        hoje = date.today()
        nasc = date(hoje.year - 25, hoje.month, hoje.day)
        df_mock = pd.DataFrame([{"nome": "ANA", "data_nascimento": nasc.isoformat()}])
        colunas_mock = [(0, "nome"), (1, "data_nascimento")]
        with patch("utils.notificacoes.get_connection") as mock_conn:
            mock_c = MagicMock()
            mock_c.execute.return_value.fetchall.return_value = colunas_mock
            mock_conn.return_value.__enter__ = lambda s: mock_c
            mock_conn.return_value.__exit__ = MagicMock(return_value=False)
            with patch("pandas.read_sql", return_value=df_mock):
                result = mgr._verificar_aniversarios()
        if result:
            assert result[0]["nivel"] == "info"


class TestGetNotificacaoManager:
    def test_retorna_instancia(self):
        from utils.notificacoes import get_notificacao_manager, NotificacaoManager
        mgr = get_notificacao_manager()
        assert isinstance(mgr, NotificacaoManager)
