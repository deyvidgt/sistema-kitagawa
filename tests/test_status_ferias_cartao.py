# -*- coding: utf-8 -*-
"""Semáforo de férias do cartão de Funcionários (CLT arts. 130, 134 e 137)."""
from datetime import date

from utils.funcionarios_listagem import _status_ferias

HOJE = date(2026, 10, 20)


def test_menos_de_um_ano_em_dia():
    assert _status_ferias(date(2026, 3, 1), [], HOJE)["label"] == "🟢 Em dia"


def test_18_meses_sem_ferias_ainda_no_prazo_de_conceder():
    # adquiriu em 26/03/2026; a empresa tem até 26/03/2027 — não está vencida
    st = _status_ferias(date(2025, 3, 26), [], HOJE)
    assert "VENCIDAS" not in st["label"]
    assert st["label"].startswith("🟡 A conceder")


def test_perto_do_fim_do_prazo_fica_laranja():
    st = _status_ferias(date(2024, 11, 20), [], HOJE)  # prazo em 20/11/2026
    assert st["label"] == "⚠️ Conceder em 31d"


def test_passou_do_prazo_vencidas():
    st = _status_ferias(date(2024, 7, 5), [], HOJE)  # prazo do 1º período: 05/07/2026
    assert st["label"] == "⛔ VENCIDAS (1 período)"
    assert st["pct"] == 100


def test_varios_periodos_vencidos():
    assert _status_ferias(date(2023, 7, 5), [], HOJE)["label"] == "⛔ VENCIDAS (2 períodos)"
    assert _status_ferias(date(2021, 1, 16), [], HOJE)["label"] == "⛔ VENCIDAS (4 períodos)"


def test_ferias_tiradas_quitam_o_periodo_mais_antigo():
    # admissão 05/07/2024: 1º período tirado em 2025; o 2º (adquirido em 07/2026) está no prazo
    st = _status_ferias(date(2024, 7, 5), [(date(2025, 8, 10), None)], HOJE)
    assert st["label"].startswith("🟡 A conceder")


def test_ferias_fracionadas_contam_uma_vez():
    regs = [(date(2025, 8, 10), "2024-07-05"), (date(2025, 10, 1), "2024-07-05")]
    st = _status_ferias(date(2024, 7, 5), regs, HOJE)
    assert st["label"].startswith("🟡 A conceder")  # 2º período ainda pendente


def test_todos_os_periodos_tirados_em_dia():
    regs = [(date(2025, 8, 10), None), (date(2026, 8, 1), None)]
    assert _status_ferias(date(2024, 7, 5), regs, HOJE)["label"] == "🟢 Em dia"
