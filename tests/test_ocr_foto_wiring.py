"""Testa a fiação da importação de ponto por foto (_secao_ocr_foto).

Verifica que a UI chama o motor OCR com o funcionário selecionado, agrega os
totais e invalida o cache — sem executar OCR real (o motor é mockado).
"""

import contextlib

import utils.cache as cache_mod
import utils.ocr_ponto_melhorado as motor_mod
from abas import registro_importacao as ri


class _FakeUploaded:
    def __init__(self, name, data=b"fake-image-bytes"):
        self.name = name
        self._data = data

    def getbuffer(self):
        return self._data


class _FakeSt:
    def __init__(self, funcionario, fotos, botao=True):
        self._func = funcionario
        self._fotos = fotos
        self._btn = botao
        self.mensagens = []

    def subheader(self, *a, **k): pass
    def caption(self, *a, **k): pass
    def divider(self, *a, **k): pass
    def selectbox(self, label, options, **k):
        return self._func if k.get("key") == "ocr_foto_func" else options[1]  # mês: o anterior
    def file_uploader(self, *a, **k): return self._fotos
    def button(self, *a, **k): return self._btn
    def spinner(self, *a, **k): return contextlib.nullcontext()
    def info(self, m, **k): self.mensagens.append(("info", m))
    def success(self, m, **k): self.mensagens.append(("success", m))
    def warning(self, m, **k): self.mensagens.append(("warning", m))


spy_mes = []


def _instalar(monkeypatch, fake_st, resultado, spy):
    monkeypatch.setattr(ri, "st", fake_st)
    monkeypatch.setattr(cache_mod, "listar_nomes_funcionarios_ativos",
                        lambda: ["JOAO", "MARIA"])
    monkeypatch.setattr(cache_mod, "invalidar", lambda *a, **k: spy.append("inv"))

    def fake_motor(image_path, nome_funcionario, **k):
        spy.append((nome_funcionario, image_path))
        spy_mes.append((k.get("mes"), k.get("ano")))
        return resultado
    monkeypatch.setattr(motor_mod, "processar_folha_ponto", fake_motor)


def test_chama_motor_com_funcionario_e_agrega(monkeypatch):
    spy = []
    fake = _FakeSt("MARIA", [_FakeUploaded("folha1.jpg"), _FakeUploaded("folha2.jpg")])
    resultado = {"sucesso": True, "registros_salvos": 3,
                 "registros_duplicados": 1, "registros_extraidos": 4, "mensagem": "ok"}
    _instalar(monkeypatch, fake, resultado, spy)

    ri._secao_ocr_foto()

    chamadas = [s for s in spy if isinstance(s, tuple)]
    assert len(chamadas) == 2                      # duas fotos → duas chamadas
    assert all(nome == "MARIA" for nome, _ in chamadas)
    assert all(path for _, path in chamadas)       # passou um caminho de arquivo real
    assert "inv" in spy                            # cache invalidado (houve salvos)
    # total agregado: 8 lidos, 6 salvos, 2 duplicados
    info = [m for tipo, m in fake.mensagens if tipo == "info"][-1]
    assert "8" in info and "6" in info and "2" in info


def test_nao_invalida_cache_quando_nada_salvo(monkeypatch):
    spy = []
    fake = _FakeSt("JOAO", [_FakeUploaded("vazia.png")])
    resultado = {"sucesso": False, "registros_salvos": 0, "registros_duplicados": 0,
                 "registros_extraidos": 0, "mensagem": "O OCR não extraiu nada."}
    _instalar(monkeypatch, fake, resultado, spy)

    ri._secao_ocr_foto()

    assert "inv" not in spy
    assert any(tipo == "warning" for tipo, _ in fake.mensagens)


def test_sem_botao_nao_processa(monkeypatch):
    spy = []
    fake = _FakeSt("JOAO", [_FakeUploaded("folha.jpg")], botao=False)
    _instalar(monkeypatch, fake, {"sucesso": True}, spy)

    ri._secao_ocr_foto()

    assert spy == []   # botão não clicado → motor nunca chamado


def test_mensagem_amigavel_quando_easyocr_ausente(monkeypatch):
    spy = []
    fake = _FakeSt("JOAO", [_FakeUploaded("folha.jpg")])
    resultado = {"sucesso": False, "registros_salvos": 0, "registros_duplicados": 0,
                 "registros_extraidos": 0, "mensagem": "Erro: No module named 'easyocr'"}
    _instalar(monkeypatch, fake, resultado, spy)

    ri._secao_ocr_foto()

    warn = [m for tipo, m in fake.mensagens if tipo == "warning"][0]
    assert "easyocr" in warn.lower() and "indisponível" in warn.lower()


def _pdf(paginas: int) -> bytes:
    from fpdf import FPDF
    pdf = FPDF()
    for i in range(paginas):
        pdf.add_page()
        pdf.set_font("helvetica", size=14)
        pdf.cell(0, 10, f"Folha de ponto - dia {i + 1}  07:00 11:00 13:00 17:00")
    return bytes(pdf.output())


def test_pdf_vira_uma_imagem_por_pagina():
    from PIL import Image
    import io
    paginas = ri._paginas_pdf(_pdf(3))
    assert len(paginas) == 3
    img = Image.open(io.BytesIO(paginas[0]))
    assert img.format == "PNG" and img.width > 1500   # A4 a 200 dpi ≈ 1654 px


def test_fotos_e_pdf_misturados(monkeypatch):
    spy = []
    fake = _FakeSt("MARIA", [_FakeUploaded("folhas.pdf", _pdf(2)), _FakeUploaded("foto.jpg")])
    resultado = {"sucesso": True, "registros_salvos": 1,
                 "registros_duplicados": 0, "registros_extraidos": 1, "mensagem": "ok"}
    _instalar(monkeypatch, fake, resultado, spy)

    ri._secao_ocr_foto()

    caminhos = [s[1] for s in spy if isinstance(s, tuple)]
    assert len(caminhos) == 3                                  # 2 páginas + 1 foto
    assert [c.endswith(".png") for c in caminhos] == [True, True, False]
    ok = [m for tipo, m in fake.mensagens if tipo == "success"]
    assert "folhas.pdf (pág. 1)" in ok[0] and "folhas.pdf (pág. 2)" in ok[1] and "foto.jpg" in ok[2]
    assert "3" in [m for tipo, m in fake.mensagens if tipo == "info"][-1]


def test_pdf_quebrado_avisa_e_le_as_fotos(monkeypatch):
    spy = []
    fake = _FakeSt("JOAO", [_FakeUploaded("ruim.pdf", b"nao e pdf"), _FakeUploaded("foto.jpg")])
    resultado = {"sucesso": True, "registros_salvos": 1,
                 "registros_duplicados": 0, "registros_extraidos": 1, "mensagem": "ok"}
    _instalar(monkeypatch, fake, resultado, spy)

    ri._secao_ocr_foto()

    assert len([s for s in spy if s != "inv"]) == 1            # só a foto foi lida
    assert any(tipo == "warning" and "ruim.pdf" in m for tipo, m in fake.mensagens)


def test_mes_da_folha_vai_para_o_motor(monkeypatch):
    from datetime import date
    spy = []
    spy_mes.clear()
    fake = _FakeSt("MARIA", [_FakeUploaded("folha.jpg")])
    _instalar(monkeypatch, fake, {"sucesso": True, "registros_salvos": 1, "registros_duplicados": 0,
                                  "registros_extraidos": 1, "mensagem": "ok"}, spy)
    ri._secao_ocr_foto()
    assert spy_mes == [ri._ultimos_meses(date.today())[1]]


def test_ultimos_meses_vira_o_ano():
    from datetime import date
    assert ri._ultimos_meses(date(2026, 2, 10), 4) == [(2, 2026), (1, 2026), (12, 2025), (11, 2025)]
