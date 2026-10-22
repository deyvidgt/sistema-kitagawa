# -*- coding: utf-8 -*-
"""Dados de cadastro (nome, função, equipe, EPI, mensagem...) entram escapados no HTML
das telas com unsafe_allow_html — um nome com "<" ou "&" não quebra nem injeta HTML."""
import ast
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parent.parent

# arquivo → expressões que precisam estar dentro de _esc_html(...) / _html_mod.escape(...)
_CAMPOS = {
    "utils/alertas_whatsapp.py": {"alerta.nome", "alerta.mensagem_gestor.splitlines()[0]"},
    "utils/burnout_detector.py": {"r.nome"},
    "utils/convocacao_urgencia.py": {"item['nome'].split()[0]"},
    "utils/custo_equipe_ui.py": {"r['equipe']"},
    "utils/dashboard_alertas_ui.py": {"alerta.funcionario", "alerta.mensagem", "alerta.acao_sugerida"},
    "utils/ficha_funcionario.py": {"nome", "funcao", "equipe", "nome_epi", "tipo"},
    "utils/funcionarios_listagem.py": {"row.get('funcao', 'N/A') or 'N/A'", "row.get('equipe', 'N/A') or 'N/A'"},
    "utils/pcmso_ui.py": {"f['funcao'].upper()"},
    "utils/qrponto.py": {"nome_func.title()"},
    "utils/qrponto_ui.py": {"nome_exib.title()", "nome.title()", "nome_quiosque.title()"},
    "utils/rbac_config_ui.py": {"u['usuario']"},
    "abas/dashboard.py": {"_a['nome']"},
    "abas/ferias.py": {"_nome_f"},
    "abas/home_v2.py": {"usuario.capitalize()", "titulo", "texto"},
    "abas/relatorios_extra.py": {"nome_func.title()"},
}


def _sem_escape(arquivo: str, campos: set) -> list:
    src = (_RAIZ / arquivo).read_text(encoding="utf-8")
    achados = []
    for n in ast.walk(ast.parse(src)):
        if not (isinstance(n, ast.Call) and any(k.arg == "unsafe_allow_html" for k in n.keywords) and n.args):
            continue
        for sub in ast.walk(n.args[0]):
            if isinstance(sub, ast.FormattedValue) and ast.get_source_segment(src, sub.value) in campos:
                achados.append(f"{arquivo}:{sub.lineno} {ast.get_source_segment(src, sub.value)}")
    return achados


@pytest.mark.parametrize("arquivo", sorted(_CAMPOS))
def test_dado_de_cadastro_entra_escapado_no_html(arquivo):
    assert _sem_escape(arquivo, _CAMPOS[arquivo]) == []


def test_auditoria_que_falha_fica_no_log_e_nao_impede_o_lancamento(monkeypatch, caplog):
    from utils import vales

    class _AuditQuebrado:
        def registrar_criacao(self, *a, **k):
            raise RuntimeError("tabela de auditoria fora do ar")

    gravados = []

    class _Conn:
        lastrowid = 7

        def execute(self, sql, params=()):
            gravados.append(sql)
            return self

    class _Ctx:
        def __enter__(self):
            return _Conn()

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(vales, "_audit", _AuditQuebrado())
    monkeypatch.setattr(vales, "get_connection", lambda: _Ctx())
    monkeypatch.setattr(vales, "folha_fechada", lambda *a: False)
    with caplog.at_level("WARNING", logger=vales.logger.name):
        vales.lancar_vale("ANA", 150, __import__("datetime").date(2026, 10, 5), "2026-10")
    assert any("INSERT" in s.upper() for s in gravados)
    assert "auditoria não registrada (vales)" in caplog.text
