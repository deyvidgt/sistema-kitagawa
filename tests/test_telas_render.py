# -*- coding: utf-8 -*-
"""
Abre de verdade (AppTest) as telas que não tinham teste nenhum, num banco temporário com o
schema real (init_db + migrações, como em test_sql_schema) e alguns funcionários.

Pega o que os testes de import não pegam: exceção ao desenhar, coluna/tabela que não existe,
widget com parâmetro inválido na 1.65. Cada tela precisa abrir sem exceção e sem st.error.
"""
import sys
from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest

TELAS = [
    ("utils.banco_horas_ui", "aba_banco_horas"),
    ("utils.changelog_ui", "aba_changelog"),
    ("utils.chatbot_rh_ui", "aba_chatbot_rh"),
    ("utils.cracha_ui", "aba_cracha"),
    ("utils.custo_equipe_ui", "aba_custo_por_equipe"),
    ("utils.dashboard_alertas_ui", "aba_alertas"),
    ("utils.desligamento_ui", "aba_desligamento"),
    ("utils.importar_ui", "aba_importar"),
    ("utils.integracoes_ui", "aba_integracoes"),
    ("utils.pcmso_ui", "aba_pcmso"),
    ("utils.pensao_ui", "aba_pensao"),
    ("utils.qrponto_ui", "aba_qr_ponto"),
    ("utils.recrutamento_ui", "aba_recrutamento"),
    ("utils.retencao_proativa", "aba_retencao_proativa"),
    ("utils.turnover_risco", "aba_turnover_risco_expandida"),
    ("utils.vencimentos_ui", "aba_vencimentos"),
]

# st.error que é conteúdo da tela, não falha (o banco temporário não tem backup)
_ERROS_ESPERADOS = {"aba_alertas": "Nenhum backup encontrado"}

_FUNCIONARIOS = [
    # nome, função, equipe, salário, admissão
    ("ANA SOUZA", "TRATORISTA", "A", 3200.0, date.today() - timedelta(days=900)),
    ("BRUNO LIMA", "AUXILIAR RURAL", "B", 1900.0, date.today() - timedelta(days=60)),
    ("CARLA DIAS", "OPERADORA DE COLHEDORA", "A", 4100.0, date.today() - timedelta(days=2200)),
]


@pytest.fixture(scope="module")
def banco(tmp_path_factory):
    """Schema real num arquivo temporário (nunca o Turso), com 3 funcionários ativos."""
    caminho = tmp_path_factory.mktemp("telas") / "telas.db"
    with pytest.MonkeyPatch.context() as mp:
        from tests.test_sql_schema import _montar_banco
        _montar_banco(caminho, mp)
        from utils.db import get_connection
        with get_connection() as conn:
            for nome, funcao, equipe, salario, admissao in _FUNCIONARIOS:
                conn.execute(
                    "INSERT INTO funcionarios (nome, cargo, funcao, equipe, salario_base, data_admissao, "
                    "status, data_nascimento) VALUES (?, ?, ?, ?, ?, ?, 'ATIVO', '1990-05-04')",
                    (nome, funcao, funcao, equipe, salario, str(admissao)),
                )
        yield caminho
        try:
            import streamlit as st
            st.cache_data.clear()  # nada do banco temporário fica no cache para os outros testes
        except Exception:
            pass


def _streamlit_real_em_todo_modulo(monkeypatch):
    """Módulos importados enquanto outro teste mockava o streamlit guardam `st = MagicMock`:
    a tela "passaria" sem desenhar nada. Troca pelo streamlit real durante o teste."""
    from tests.test_modulos_estoque import _streamlit_real
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    for mod in list(sys.modules.values()):
        if isinstance(getattr(mod, "st", None), MagicMock):
            monkeypatch.setattr(mod, "st", st_real)


@pytest.mark.parametrize("modulo,funcao", TELAS, ids=[m.split(".")[-1] for m, _ in TELAS])
def test_tela_abre_sem_erro(banco, monkeypatch, tmp_path, modulo, funcao):
    _streamlit_real_em_todo_modulo(monkeypatch)
    # Pasta de backup vazia: a dos backups reais do PC faria o alerta mudar com a data
    from config import Config
    monkeypatch.setattr(Config.paths, "BACKUP_DIR", tmp_path)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(f"from {modulo} import {funcao}\n{funcao}()\n", default_timeout=90)
    at.session_state["usuario_logado"] = "admin"
    at.session_state["nivel"] = "admin"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    erros = [e.value for e in at.error if _ERROS_ESPERADOS.get(funcao, "<nenhum>") not in e.value]
    assert not erros, erros
    assert len(at.main.children) > 0, "a tela não desenhou nada"
