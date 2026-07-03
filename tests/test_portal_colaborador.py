"""Testes do Portal do Colaborador — foco na segurança do token pessoal."""

import contextlib
import sqlite3

from utils import portal_colaborador as pc


def test_token_round_trip():
    nome = "JOÃO DA SILVA"
    tok = pc.gerar_token_portal(nome)
    assert pc.validar_token_portal(tok) == nome


def test_token_assinatura_adulterada_falha():
    tok = pc.gerar_token_portal("MARIA")
    corpo, _sig = tok.rsplit(".", 1)
    forjado = corpo + "." + ("0" * 32)
    assert pc.validar_token_portal(forjado) is None


def test_token_corpo_adulterado_falha():
    # pega a assinatura de JOAO mas troca o corpo para MARIA
    tok_joao = pc.gerar_token_portal("JOAO")
    _corpo_joao, sig_joao = tok_joao.rsplit(".", 1)
    import base64
    corpo_maria = base64.urlsafe_b64encode("MARIA".encode()).decode().rstrip("=")
    forjado = f"{corpo_maria}.{sig_joao}"
    assert pc.validar_token_portal(forjado) is None


def test_token_de_um_nao_vale_para_outro():
    tok_a = pc.gerar_token_portal("ANA")
    assert pc.validar_token_portal(tok_a) == "ANA"
    assert pc.validar_token_portal(tok_a) != "BRUNO"


def test_tokens_distintos_por_nome():
    assert pc.gerar_token_portal("ANA") != pc.gerar_token_portal("BRUNO")


def test_inputs_invalidos():
    assert pc.validar_token_portal("") is None
    assert pc.validar_token_portal(None) is None
    assert pc.validar_token_portal("sem-ponto") is None
    assert pc.validar_token_portal("....") is None
    assert pc.validar_token_portal("!!!.abc") is None


def test_ferias_le_coluna_correta(monkeypatch, tmp_path):
    """Regressão: a query de férias deve usar a coluna real `nome_funcionario`."""
    db = tmp_path / "ferias.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE ferias (id INTEGER PRIMARY KEY, nome_funcionario TEXT, "
        "data_inicio TEXT, data_fim TEXT, observacao TEXT, periodo_numero INTEGER)")
    conn.execute("INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) "
                 "VALUES (?,?,?)", ("ANA SOUZA", "2026-01-05", "2026-01-20"))
    conn.commit()
    conn.close()

    @contextlib.contextmanager
    def _fake():
        c = sqlite3.connect(db)
        try:
            yield c
        finally:
            c.close()

    monkeypatch.setattr(pc, "get_connection", _fake)
    df = pc._ferias_do_funcionario("ana souza")   # case/trim-insensitive
    assert len(df) == 1
    assert df.iloc[0]["data_inicio"] == "2026-01-05"


def test_url_portal_contem_token():
    nome = "CARLOS"
    url = pc.url_portal(nome)
    assert "?portal=" in url
    tok = url.split("?portal=", 1)[1]
    assert pc.validar_token_portal(tok) == nome
