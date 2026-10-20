# -*- coding: utf-8 -*-
"""utils/registros_crud.py — editar, excluir e anular registros (lógica + tela)."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent

_SCHEMA = """
    CREATE TABLE coisas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT, data TEXT, qtd INTEGER DEFAULT 0, ok INTEGER DEFAULT 0,
        status TEXT DEFAULT 'ativa', observacao TEXT DEFAULT '', arquivo BLOB
    );
    INSERT INTO coisas (nome, data, qtd, arquivo) VALUES ('A', '2026-10-01', 3, x'00');
    INSERT INTO coisas (nome, data, qtd) VALUES ('B', '2026-10-02', 5);
"""


@pytest.fixture
def crud(monkeypatch):
    import registros_crud as rc
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)

    @contextmanager
    def _ctx():
        yield conn
        conn.commit()

    eventos = []

    class _Audit:
        def registrar_edicao(self, *a):
            eventos.append(("UPDATE",) + a)

        def registrar_exclusao(self, *a):
            eventos.append(("DELETE",) + a)

    monkeypatch.setattr(rc, "get_connection", _ctx)
    monkeypatch.setattr(rc, "_audit", _Audit())
    return rc, conn, eventos


def test_atualizar_grava_e_audita(crud):
    rc, conn, ev = crud
    assert rc.atualizar_registro("coisas", 1, {"nome": "A2", "qtd": 7})
    assert conn.execute("SELECT nome, qtd FROM coisas WHERE id=1").fetchone() == ("A2", 7)
    assert ev[0][0] == "UPDATE" and ev[0][3] == {"nome": "A", "qtd": 3} and ev[0][4] == {"nome": "A2", "qtd": 7}


def test_atualizar_id_inexistente(crud):
    rc, _, ev = crud
    assert rc.atualizar_registro("coisas", 99, {"nome": "x"}) is False and ev == []


def test_identificador_invalido_e_recusado(crud):
    rc, _, _ = crud
    with pytest.raises(ValueError):
        rc.atualizar_registro("coisas; DROP TABLE coisas", 1, {"nome": "x"})
    with pytest.raises(ValueError):
        rc.atualizar_registro("coisas", 1, {"nome=1 --": "x"})
    with pytest.raises(ValueError):
        rc.excluir_registro("coisas--", 1)


def test_excluir_apaga_e_audita_sem_blob(crud):
    rc, conn, ev = crud
    assert rc.excluir_registro("coisas", 1)
    assert conn.execute("SELECT COUNT(*) FROM coisas").fetchone()[0] == 1
    assert ev[0][0] == "DELETE" and ev[0][3]["nome"] == "A" and "arquivo" not in ev[0][3]


def test_anular_marca_status_e_motivo(crud):
    rc, conn, _ = crud
    assert rc.anular_registro("coisas", 2, "lançada no funcionário errado")
    status, obs = conn.execute("SELECT status, observacao FROM coisas WHERE id=2").fetchone()
    assert status == "Anulada" and "lançada no funcionário errado" in obs and obs.startswith("ANULADA em")
    assert rc.anular_registro("coisas", 1, "dup", valor_anulado="cancelada")
    assert conn.execute("SELECT status FROM coisas WHERE id=1").fetchone()[0] == "cancelada"


# ── Tela ──────────────────────────────────────────────────────────────────────

def _tela(raiz: str, banco: str, anular: bool) -> None:
    import sqlite3 as _sq
    import sys
    from contextlib import contextmanager as _cm
    from pathlib import Path as _P

    import pandas as _pd
    for p in (raiz, str(_P(raiz) / "utils")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import registros_crud as rc

    @_cm
    def _ctx():
        c = _sq.connect(banco)
        try:
            yield c
            c.commit()
        finally:
            c.close()

    rc.get_connection = _ctx
    rc._audit = None
    with _ctx() as c:
        df = _pd.read_sql("SELECT * FROM coisas", c)
    rc.secao_editar_excluir(
        df, "coisas", rotulo=lambda r: f"{r['nome']} {r['data']}",
        campos=[rc.Campo("nome", "Nome", obrigatorio=True), rc.Campo("data", "Data", "data"),
                rc.Campo("qtd", "Qtd", "inteiro"), rc.Campo("ok", "OK", "sim_nao")],
        key="t", anular=anular,
    )


@pytest.fixture
def banco(tmp_path):
    caminho = tmp_path / "t.db"
    c = sqlite3.connect(caminho)
    c.executescript(_SCHEMA)
    c.commit()
    c.close()
    return str(caminho)


def _abrir(banco, anular=False):
    at = AppTest.from_function(_tela, args=(str(RAIZ), banco, anular), default_timeout=60)
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _sel(at):
    return next(s for s in at.selectbox if s.key == "t_crud_sel")


def test_tela_edita(banco):
    at = _abrir(banco)
    _sel(at).set_value(_sel(at).options[0]).run()
    # campo de formulário só vale no envio: preenche e clica na mesma rodada
    next(w for w in at.text_input if w.key.startswith("t_crud_nome_")).set_value("Novo nome")
    next(b for b in at.button if "Salvar alterações" in b.label).click().run()
    assert not at.exception
    c = sqlite3.connect(banco)
    assert c.execute("SELECT nome FROM coisas WHERE id=1").fetchone()[0] == "Novo nome"


def test_tela_exclui_so_com_confirmacao(banco):
    at = _abrir(banco)
    _sel(at).set_value(_sel(at).options[1]).run()
    btn = next(b for b in at.button if b.key.startswith("t_crud_excluir_"))
    assert btn.disabled
    next(c for c in at.checkbox if c.key.startswith("t_crud_conf_")).check().run()
    next(b for b in at.button if b.key.startswith("t_crud_excluir_")).click().run()
    assert sqlite3.connect(banco).execute("SELECT COUNT(*) FROM coisas").fetchone()[0] == 1


def test_tela_anular_pede_motivo(banco):
    at = _abrir(banco, anular=True)
    _sel(at).set_value(_sel(at).options[0]).run()
    assert not any(b.key.startswith("t_crud_excluir_") for b in at.button)
    next(c for c in at.checkbox if c.key.startswith("t_crud_conf_")).check().run()
    assert next(b for b in at.button if b.key.startswith("t_crud_anular_")).disabled  # sem motivo
    next(w for w in at.text_input if w.key.startswith("t_crud_motivo_")).set_value("errado").run()
    next(b for b in at.button if b.key.startswith("t_crud_anular_")).click().run()
    assert sqlite3.connect(banco).execute("SELECT status FROM coisas WHERE id=1").fetchone()[0] == "Anulada"
