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
    def selectbox(self, label, options, **k): return self._func
    def file_uploader(self, *a, **k): return self._fotos
    def button(self, *a, **k): return self._btn
    def spinner(self, *a, **k): return contextlib.nullcontext()
    def info(self, m, **k): self.mensagens.append(("info", m))
    def success(self, m, **k): self.mensagens.append(("success", m))
    def warning(self, m, **k): self.mensagens.append(("warning", m))


def _instalar(monkeypatch, fake_st, resultado, spy):
    monkeypatch.setattr(ri, "st", fake_st)
    monkeypatch.setattr(cache_mod, "listar_nomes_funcionarios_ativos",
                        lambda: ["JOAO", "MARIA"])
    monkeypatch.setattr(cache_mod, "invalidar", lambda *a, **k: spy.append("inv"))

    def fake_motor(image_path, nome_funcionario, **k):
        spy.append((nome_funcionario, image_path))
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
