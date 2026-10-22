# -*- coding: utf-8 -*-
"""☁️ Saúde do Sistema → Testar recursos da nuvem (utils/diagnostico_nuvem.py) — sem internet."""
import types

import utils.diagnostico_nuvem as d


def test_um_teste_que_quebra_nao_derruba_os_outros(monkeypatch):
    def _quebra():
        raise RuntimeError("easyocr não instalado")
    monkeypatch.setattr(d, "TESTES", [("A", lambda: (True, "ok")), ("B", _quebra), ("C", lambda: (False, "lento"))])
    res = d.rodar_todos()
    assert [(r["nome"], r["ok"]) for r in res] == [("A", True), ("B", False), ("C", False)]
    assert res[1]["detalhe"] == "RuntimeError: easyocr não instalado"
    assert all(isinstance(r["segundos"], float) for r in res)


def test_pdf_e_memoria_funcionam_aqui():
    ok, det = d.testar_pdf()
    assert ok and "px" in det
    assert d.testar_memoria()[0] in (True, False)


def test_drive_sem_credencial_avisa(monkeypatch):
    import utils.backup_turso as bt
    monkeypatch.setattr(bt, "drive_disponivel", lambda: False)
    ok, det = d.testar_drive()
    assert not ok and "backup diário não sobe" in det
    monkeypatch.setattr(bt, "drive_disponivel", lambda: True)
    monkeypatch.setattr(bt, "listar_backups_drive", lambda: [{"nome": "backup_turso_20261021.zip"},
                                                             {"nome": "backup_turso_20261020.zip"}])
    assert d.testar_drive() == (True, "2 backup(s); mais recente: backup_turso_20261021.zip")


def test_busca_web_simulada(monkeypatch):
    class _D:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def text(self, termo, **k):
            return [{"href": "x"}] * 3
    import sys
    monkeypatch.setitem(sys.modules, "ddgs", types.SimpleNamespace(DDGS=_D))
    assert d.testar_busca_web() == (True, "3 resultado(s)")


def test_secao_aparece_na_saude(monkeypatch):
    import inspect
    import utils.health as h
    src = inspect.getsource(h.renderizar_painel_saude)
    assert src.index("secao_recursos_nuvem()") < src.index('st.button("🔄 Verificar agora"')
