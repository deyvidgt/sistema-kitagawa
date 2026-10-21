"""Leitura dos horários da folha (OCRProcessor.parse_horarios) — sem rodar o OCR de verdade.

Antes as datas saíam sempre em janeiro/2024 (f"2024-01-{dia}"), qualquer que fosse a folha.
"""
from utils.ocr_ponto_melhorado import OCRProcessor


def _ocr():
    return OCRProcessor.__new__(OCRProcessor)  # sem carregar o easyocr


def _linha(y, *textos):
    return [{"texto": t, "x": 10 + 60 * i, "y": y} for i, t in enumerate(textos)]


def _folha():
    return (_linha(100, "05", "07:00", "11:00", "13:00", "17:00")
            + _linha(140, "06", "0700", "17h00")
            + _linha(180, "31", "07:00", "16:00"))


def test_datas_no_mes_escolhido():
    regs = _ocr().parse_horarios(_folha(), "MARIA", "", mes=10, ano=2026)
    por_dia = {r["data"]: r for r in regs}
    assert set(por_dia) == {"2026-10-05", "2026-10-06", "2026-10-31"}
    assert por_dia["2026-10-05"] == {"nome": "MARIA", "data": "2026-10-05", "entrada": "07:00",
                                     "saida": "17:00", "alm_ida": "11:00", "alm_ret": "13:00"}
    assert por_dia["2026-10-06"]["entrada"] == "07:00" and por_dia["2026-10-06"]["saida"] == "17:00"


def test_dia_que_nao_existe_no_mes_e_pulado():
    regs = _ocr().parse_horarios(_folha(), "MARIA", "", mes=9, ano=2026)  # setembro tem 30 dias
    assert [r["data"] for r in regs] == ["2026-09-05", "2026-09-06"]


def test_sem_mes_escolhido_usa_o_cabecalho():
    regs = _ocr().parse_horarios(_folha(), "MARIA", "FOLHA DE PONTO 08/2026")
    assert {r["data"][:7] for r in regs} == {"2026-08"}


def test_cabecalho_sem_mes_usa_o_mes_atual():
    from datetime import date
    hoje = date.today()
    assert _ocr().extrair_mes_ano_do_cabecalho("FOLHA DE PONTO") == (hoje.month, hoje.year)
