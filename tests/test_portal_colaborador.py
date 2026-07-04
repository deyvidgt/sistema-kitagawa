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


def _patch_conn(monkeypatch, db):
    @contextlib.contextmanager
    def _fake():
        c = sqlite3.connect(db)
        try:
            yield c
            c.commit()
        finally:
            c.close()
    monkeypatch.setattr(pc, "get_connection", _fake)


def test_competencias_disponiveis_exclui_mes_futuro(monkeypatch, tmp_path):
    from datetime import date
    db = tmp_path / "reg.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE registros (nome TEXT, data TEXT)")
    futuro = date(date.today().year + 1, 1, 15).isoformat()
    conn.executemany("INSERT INTO registros (nome, data) VALUES (?,?)",
                     [("ANA", "2026-01-10"), ("ANA", "2026-01-20"),
                      ("ANA", "2026-02-05"), ("ANA", futuro)])
    conn.commit(); conn.close()
    _patch_conn(monkeypatch, db)
    comps = pc._competencias_disponiveis("ANA")
    assert comps == ["2026-02", "2026-01"]  # desc, sem duplicata, sem futuro


def test_escala_do_mes_ciclo_e_override(monkeypatch, tmp_path):
    """Precedência: override manual vence o ciclo; ciclo preenche o resto do mês."""
    db = tmp_path / "esc.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE funcionarios (nome TEXT, tipo_escala TEXT, data_admissao TEXT)")
    conn.execute("INSERT INTO funcionarios VALUES ('ANA SOUZA', '5x2', '2026-03-01')")
    conn.execute("CREATE TABLE escala (nome TEXT, data TEXT, status TEXT)")
    # 2026-03-06 é sexta (ciclo 5x2 = Trabalho); override deve vencer
    conn.execute("INSERT INTO escala VALUES ('ana souza', '2026-03-06', 'Atestado')")
    conn.execute("CREATE TABLE ferias (nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT)")
    conn.commit(); conn.close()
    _patch_conn(monkeypatch, db)
    m = pc._escala_do_mes("ANA SOUZA", 2026, 3)  # case-insensitive
    assert len(m) == 31              # mês inteiro preenchido pelo ciclo
    assert m[6] == "Atestado"        # override manual vence o ciclo
    assert m[7] == "Folga"           # sábado → ciclo 5x2 = Folga
    assert m[9] == "Trabalho"        # segunda → ciclo 5x2 = Trabalho


def test_escala_do_mes_ferias_vence(monkeypatch, tmp_path):
    """Férias têm precedência sobre override e ciclo."""
    db = tmp_path / "esc2.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE funcionarios (nome TEXT, tipo_escala TEXT, data_admissao TEXT)")
    conn.execute("INSERT INTO funcionarios VALUES ('BRUNO', '5x2', '2026-03-01')")
    conn.execute("CREATE TABLE escala (nome TEXT, data TEXT, status TEXT)")
    conn.execute("CREATE TABLE ferias (nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT)")
    conn.execute("INSERT INTO ferias VALUES ('BRUNO', '2026-03-09', '2026-03-13')")
    conn.commit(); conn.close()
    _patch_conn(monkeypatch, db)
    m = pc._escala_do_mes("BRUNO", 2026, 3)
    assert m[9] == "Férias" and m[13] == "Férias"   # segunda-sexta viraram Férias


def test_gerar_ics_escala():
    ics = pc._gerar_ics_escala("ANA SOUZA", 2026, 7,
                               {5: "Folga", 6: "Trabalho", 12: "Férias"})
    txt = ics.decode("utf-8")
    assert txt.startswith("BEGIN:VCALENDAR")
    assert txt.rstrip().endswith("END:VCALENDAR")
    assert txt.count("BEGIN:VEVENT") == 2          # 'Trabalho' excluído
    assert "DTSTART;VALUE=DATE:20260705" in txt     # dia 5, evento de dia inteiro
    assert "\r\n" in txt                            # CRLF exigido pelo RFC 5545
    assert "Trabalho" not in txt


def test_comunicados_crud(monkeypatch, tmp_path):
    db = tmp_path / "com.db"
    sqlite3.connect(db).close()
    _patch_conn(monkeypatch, db)
    cid = pc.criar_comunicado("Aviso", "Reunião amanhã", destaque=True)
    df = pc.listar_comunicados_ativos()
    assert len(df) == 1 and int(df.iloc[0]["destaque"]) == 1
    pc.desativar_comunicado(cid)
    assert pc.listar_comunicados_ativos().empty
