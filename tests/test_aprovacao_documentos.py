# -*- coding: utf-8 -*-
"""Pedido de documento: geração preenchida (utils/documentos_rh.py) e entrega ao aprovar (utils/aprovacao.py)."""
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date
from unittest.mock import MagicMock

import pandas as pd
import pytest

fitz = pytest.importorskip("fitz")


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
        CREATE TABLE solicitacoes_aprovacao (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo         TEXT    NOT NULL,
            funcionario  TEXT    NOT NULL,
            gestor       TEXT,
            status       TEXT    NOT NULL DEFAULT 'pendente',
            dados_json   TEXT    DEFAULT '{}',
            observacao   TEXT    DEFAULT '',
            criado_em    TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
            resolvido_em TEXT
        );
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT, cargo TEXT, funcao TEXT, cpf TEXT, status TEXT,
            data_admissao TEXT, data_demissao TEXT, matricula TEXT, ctps TEXT, ctps_serie TEXT,
            horario_trabalho TEXT, turno TEXT, tipo_escala TEXT, escala TEXT, carga_horaria TEXT,
            telefone TEXT, endereco TEXT, banco_codigo TEXT
        );
        INSERT INTO funcionarios (nome, cargo, cpf, status, data_admissao, matricula, ctps, ctps_serie,
                                  horario_trabalho, tipo_escala, carga_horaria)
        VALUES ('ANA PAULA FERREIRA', 'Operadora de Máquinas', '12345678909', 'Ativo', '2023/12/28',
                '0042', '1234567', '001', '07:00 às 16:00', '5X2', '44');
        UPDATE funcionarios SET telefone = '(34) 99999-0000', endereco = 'Rua A, 10' WHERE nome = 'ANA PAULA FERREIRA';
        INSERT INTO funcionarios (nome, cargo, cpf, status, data_admissao, data_demissao)
        VALUES ('BRUNO COSTA', 'Tratorista', '', 'Demitido', '15/03/2021', '2025-06-30');
    """)
    from migrations import migrar_para_4_12
    migrar_para_4_12(conn)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def banco(monkeypatch, mem_conn):
    @contextmanager
    def _fake():
        yield mem_conn
        mem_conn.commit()

    import aprovacao
    import documentos_rh
    monkeypatch.setattr(aprovacao, "get_connection", _fake)
    monkeypatch.setattr(aprovacao, "_audit", None)
    monkeypatch.setattr(documentos_rh, "get_connection", _fake)
    monkeypatch.setattr("utils.webhooks.disparar", lambda *a, **k: 0)
    monkeypatch.setattr(documentos_rh, "_dados_empresa",
                        lambda: {"nome": "KITAGAWA AGRO LTDA", "cnpj": "12.345.678/0001-90",
                                 "endereco": "Rod. MG-050, km 10, Passos"})
    return mem_conn


def _texto(pdf: bytes) -> str:
    with fitz.open(stream=pdf, filetype="pdf") as doc:
        return " ".join(p.get_text() for p in doc).replace("\n", " ")


# ═══ Migração 4.12 ═══════════════════════════════════════════════════════════

def test_migracao_cria_tabela_de_anexos(mem_conn):
    cols = {r[1] for r in mem_conn.execute("PRAGMA table_info(solicitacoes_anexos)")}
    assert {"solicitacao_id", "nome_arquivo", "mime", "conteudo", "origem", "criado_por"} <= cols


# ═══ Geração dos documentos ══════════════════════════════════════════════════

class TestDocumentos:
    def test_lista_e_geraveis(self):
        from documentos_rh import DOCUMENTOS, GERAVEIS, DOC_OUTROS
        assert len(DOCUMENTOS) == 4 and DOC_OUTROS not in GERAVEIS
        assert GERAVEIS <= set(DOCUMENTOS)

    def test_declaracao_vinculo_preenchida(self, banco):
        from documentos_rh import gerar_documento, DOC_VINCULO
        pdf, nome_arq = gerar_documento(DOC_VINCULO, "ANA PAULA FERREIRA")
        assert pdf[:4] == b"%PDF" and nome_arq.endswith(".pdf")
        txt = _texto(pdf)
        assert "ANA PAULA FERREIRA" in txt
        assert "123.456.789-09" in txt
        assert "28/12/2023" in txt          # admissão gravada com barra (AAAA/MM/DD)
        assert "Operadora de" in txt and "KITAGAWA AGRO LTDA" in txt
        assert "Responsável pelo RH" in txt and "é empregado(a)" in txt

    def test_declaracao_vinculo_de_desligado_usa_periodo(self, banco):
        from documentos_rh import declaracao_vinculo
        txt = _texto(declaracao_vinculo("BRUNO COSTA", hoje=date(2026, 10, 12)))
        assert "foi empregado(a)" in txt and "15/03/2021" in txt and "30/06/2025" in txt
        assert "12 de outubro de 2026" in txt

    def test_declaracao_horario(self, banco):
        from documentos_rh import gerar_documento, DOC_HORARIO
        txt = _texto(gerar_documento(DOC_HORARIO, "ANA PAULA FERREIRA")[0])
        assert "07:00 às 16:00" in txt and "5X2" in txt and "44 horas semanais" in txt

    def test_comprovante_rendimentos_usa_informe_da_dirf(self, banco, monkeypatch):
        import dirf
        from documentos_rh import gerar_documento, DOC_RENDIMENTOS
        monkeypatch.setattr(dirf, "coletar_rendimentos_anuais", lambda ano: pd.DataFrame([{
            "nome": "ANA PAULA FERREIRA", "cpf": "12345678909", "bruto": 36000.0,
            "inss": 3000.0, "irrf": 500.0, "fgts": 2880.0}]))
        pdf, nome_arq = gerar_documento(DOC_RENDIMENTOS, "ana paula ferreira", ano=2025)
        assert pdf[:4] == b"%PDF" and "2025" in nome_arq

    def test_comprovante_sem_dados_devolve_none(self, banco, monkeypatch):
        import dirf
        from documentos_rh import gerar_documento, DOC_RENDIMENTOS
        monkeypatch.setattr(dirf, "coletar_rendimentos_anuais", lambda ano: pd.DataFrame())
        assert gerar_documento(DOC_RENDIMENTOS, "ANA PAULA FERREIRA", ano=2025) is None

    def test_outros_nao_tem_modelo(self, banco):
        from documentos_rh import gerar_documento, DOC_OUTROS
        assert gerar_documento(DOC_OUTROS, "ANA PAULA FERREIRA") is None


# ═══ Entrega ao aprovar ══════════════════════════════════════════════════════

class TestEntrega:
    def _pedido(self):
        from aprovacao import criar_solicitacao
        return criar_solicitacao("documento", "ANA PAULA FERREIRA",
                                 {"documento": "Declaração de vínculo empregatício"})

    def test_aprovar_com_documento_grava_e_aprova(self, banco):
        from aprovacao import aprovar_com_documento, obter_anexo, ids_com_anexo
        sid = self._pedido()
        assert aprovar_com_documento(sid, "decl.pdf", b"%PDF-1.4 teste", usuario="gestor.rh")
        status = banco.execute("SELECT status FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()[0]
        assert status == "aprovado"
        anexo = obter_anexo(sid)
        assert anexo == {"nome_arquivo": "decl.pdf", "mime": "application/pdf", "conteudo": b"%PDF-1.4 teste"}
        assert ids_com_anexo([sid, 999]) == {sid}

    def test_anexo_do_gestor_substitui_o_anterior(self, banco):
        from aprovacao import salvar_anexo, obter_anexo
        sid = self._pedido()
        salvar_anexo(sid, "gerado.pdf", b"1")
        salvar_anexo(sid, "assinado.png", b"2", mime="image/png", origem="anexado")
        assert obter_anexo(sid)["nome_arquivo"] == "assinado.png"
        assert banco.execute("SELECT COUNT(*) FROM solicitacoes_anexos").fetchone()[0] == 1

    def test_sem_documento_gravado_nao_aprova(self, banco):
        from aprovacao import aprovar_com_documento
        sid = self._pedido()
        banco.execute("DROP TABLE solicitacoes_anexos")
        assert not aprovar_com_documento(sid, "decl.pdf", b"x")
        status = banco.execute("SELECT status FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()[0]
        assert status == "pendente"

    def test_sem_anexos_lista_vazia(self, banco):
        from aprovacao import ids_com_anexo, obter_anexo
        assert ids_com_anexo([]) == set()
        assert obter_anexo(12345) is None


# ═══ Aviso de resposta no Portal do Colaborador ═════════════════════════════

def test_migracao_marca_respostas_antigas_como_vistas():
    from migrations import migrar_para_4_12
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE solicitacoes_aprovacao (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, funcionario TEXT,
            status TEXT NOT NULL DEFAULT 'pendente', dados_json TEXT DEFAULT '{}');
        INSERT INTO solicitacoes_aprovacao (tipo, funcionario, status) VALUES
            ('ferias', 'ANA', 'aprovado'), ('ferias', 'ANA', 'pendente');
    """)
    migrar_para_4_12(conn)
    vistos = conn.execute("SELECT status, visto_portal FROM solicitacoes_aprovacao ORDER BY id").fetchall()
    assert vistos == [("aprovado", 1), ("pendente", 0)]


class _CursorLibsql:
    """Como o cursor do libsql (Turso): só fetchone/fetchall, sem iteração."""
    def __init__(self, cur):
        self._cur = cur

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


class _ConnLibsql:
    def __init__(self, conn):
        self._conn = conn

    def execute(self, *a):
        return _CursorLibsql(self._conn.execute(*a))


def test_migracao_4_14_cria_visto_portal_pulado_no_turso():
    """Banco já marcado 4.13 sem visto_portal (a 4.12 falhou no Turso): a 4.14 cria a coluna."""
    from migrations import migrar_para_4_14
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE schema_version (versao TEXT PRIMARY KEY, data_aplicacao TIMESTAMP);
        INSERT INTO schema_version (versao) VALUES ('4.13');
        CREATE TABLE solicitacoes_aprovacao (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, funcionario TEXT,
            status TEXT NOT NULL DEFAULT 'pendente', dados_json TEXT DEFAULT '{}');
        INSERT INTO solicitacoes_aprovacao (tipo, funcionario, status) VALUES
            ('ferias', 'ANA', 'aprovado'), ('ferias', 'ANA', 'pendente');
        CREATE TABLE historico_alteracoes (id INTEGER PRIMARY KEY, usuario TEXT, timestamp TEXT);
    """)
    migrar_para_4_14(_ConnLibsql(conn))
    vistos = conn.execute("SELECT status, visto_portal FROM solicitacoes_aprovacao ORDER BY id").fetchall()
    assert vistos == [("aprovado", 1), ("pendente", 0)]
    indices = {r[1] for r in conn.execute("PRAGMA index_list(historico_alteracoes)").fetchall()}
    assert "idx_hist_usuario" in indices
    assert conn.execute("SELECT 1 FROM schema_version WHERE versao = '4.14'").fetchone()


def test_migracao_4_12_funciona_com_cursor_libsql():
    from migrations import migrar_para_4_12
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE solicitacoes_aprovacao (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, funcionario TEXT,
            status TEXT NOT NULL DEFAULT 'pendente', dados_json TEXT DEFAULT '{}');
    """)
    migrar_para_4_12(_ConnLibsql(conn))
    cols = {r[1] for r in conn.execute("PRAGMA table_info(solicitacoes_aprovacao)").fetchall()}
    assert "visto_portal" in cols


class TestAvisos:
    def _resolvido(self, funcionario, status, dados=None):
        from aprovacao import criar_solicitacao, resolver_solicitacao
        sid = criar_solicitacao("ferias", funcionario, dados or {"data_inicio": "2026-11-10", "data_fim": "2026-11-20"})
        resolver_solicitacao(sid, status, "Período ok")
        return sid

    def test_so_respostas_nao_vistas_do_proprio_funcionario(self, banco):
        from aprovacao import criar_solicitacao, respostas_nao_vistas, marcar_vistas
        a = self._resolvido("ANA PAULA FERREIRA", "aprovado")
        b = self._resolvido("ANA PAULA FERREIRA", "rejeitado")
        self._resolvido("BRUNO COSTA", "aprovado")
        criar_solicitacao("ferias", "ANA PAULA FERREIRA", {})          # pendente: não avisa
        assert set(respostas_nao_vistas("ANA PAULA FERREIRA")["id"]) == {a, b}
        marcar_vistas("BRUNO COSTA", [a, b])                          # não mexe no que é de outro
        assert len(respostas_nao_vistas("ANA PAULA FERREIRA")) == 2
        marcar_vistas("ANA PAULA FERREIRA", [a])
        assert list(respostas_nao_vistas("ANA PAULA FERREIRA")["id"]) == [b]

    def test_portal_mostra_aviso_e_some_ao_confirmar(self, banco):
        import streamlit as st
        import portal_colaborador_ui
        from aprovacao import aprovar_com_documento, criar_solicitacao, respostas_nao_vistas
        sid = criar_solicitacao("documento", "ANA PAULA FERREIRA", {"documento": "Declaração de horário de trabalho"})
        aprovar_com_documento(sid, "decl.pdf", b"%PDF-1.4", observacao="Assinada")
        self._resolvido("ANA PAULA FERREIRA", "rejeitado")
        st.button.return_value = False
        portal_colaborador_ui._avisos_respostas("ANA PAULA FERREIRA")
        assert "2 respostas novas" in st.markdown.call_args_list[-1].args[0]
        assert "Declaração de horário de trabalho" in st.success.call_args.args[0]
        assert "Assinada" in st.success.call_args.args[0]
        assert "10-11-2026 a 20-11-2026" in st.error.call_args.args[0]
        assert st.download_button.call_args.kwargs["data"] == b"%PDF-1.4"
        st.button.return_value = True                                  # "Ok, entendi"
        portal_colaborador_ui._avisos_respostas("ANA PAULA FERREIRA")
        assert respostas_nao_vistas("ANA PAULA FERREIRA").empty


def test_icones_do_portal_instalavel_sao_leves():
    """Os ícones vão embutidos no manifest do Portal a cada render: precisam ser pequenos."""
    import base64
    import portal_colaborador
    portal_colaborador._icones_pwa.cache_clear()
    ico192, ico512 = portal_colaborador._icones_pwa()
    for ico in (ico192, ico512):
        assert ico.startswith("data:image/png;base64,")
        assert base64.b64decode(ico.split(",", 1)[1])[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(ico192) + len(ico512) < 60_000


# ═══ Correção cadastral: campos reais, vários de uma vez, gravada ao aprovar ══

class TestCorrecao:
    def _pedido(self, correcoes):
        from aprovacao import criar_solicitacao
        return criar_solicitacao("correcao_cadastral", "ANA PAULA FERREIRA", {"correcoes": correcoes})

    def test_valores_atuais_so_dos_campos_que_existem(self, banco):
        from aprovacao import valores_atuais
        atuais = valores_atuais("ana paula ferreira")
        assert atuais["telefone"] == "(34) 99999-0000" and atuais["endereco"] == "Rua A, 10"
        assert atuais["banco_codigo"] == "" and "estado_civil" not in atuais   # coluna ausente

    def test_aprovar_grava_varios_campos_no_cadastro(self, banco):
        from aprovacao import aprovar_correcao
        corr = [{"campo": "telefone", "atual": "(34) 99999-0000", "novo": "(34) 98888-1111"},
                {"campo": "endereco", "atual": "Rua A, 10", "novo": " Rua B, 20 "}]
        sid = self._pedido(corr)
        assert aprovar_correcao(sid, "ANA PAULA FERREIRA", corr, "gestor.rh")
        tel, end = banco.execute(
            "SELECT telefone, endereco FROM funcionarios WHERE nome='ANA PAULA FERREIRA'").fetchone()
        assert (tel, end) == ("(34) 98888-1111", "Rua B, 20")
        assert banco.execute("SELECT status FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()[0] == "aprovado"

    def test_nome_e_cpf_nao_sao_corrigidos_pelo_pedido(self, banco):
        from aprovacao import aprovar_correcao
        corr = [{"campo": "nome", "novo": "OUTRA PESSOA"}, {"campo": "cpf; DROP TABLE funcionarios", "novo": "1"}]
        sid = self._pedido(corr)
        assert not aprovar_correcao(sid, "ANA PAULA FERREIRA", corr)
        assert banco.execute("SELECT COUNT(*) FROM funcionarios WHERE nome='ANA PAULA FERREIRA'").fetchone()[0] == 1
        assert banco.execute("SELECT status FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()[0] == "pendente"

    def test_campo_sem_coluna_no_banco_nao_aprova(self, banco):
        from aprovacao import aprovar_correcao
        corr = [{"campo": "estado_civil", "novo": "Casada"}]
        sid = self._pedido(corr)
        assert not aprovar_correcao(sid, "ANA PAULA FERREIRA", corr)
        assert banco.execute("SELECT status FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()[0] == "pendente"

    def test_pedido_antigo_sem_lista_de_correcoes(self):
        from aprovacao import correcoes_da_solicitacao
        assert correcoes_da_solicitacao({"campo": "Telefone", "valor_correto": "1"}) == []

    def test_aviso_do_portal_resume_os_campos(self):
        import portal_colaborador
        dados = {"correcoes": [{"campo": "telefone", "rotulo": "Telefone"},
                               {"campo": "endereco", "rotulo": "Endereço"}]}
        assert portal_colaborador._resumo_solicitacao("correcao_cadastral", dados) == "Telefone, Endereço"


def test_portal_espelho_tem_botao_de_pdf(monkeypatch):
    import streamlit as st
    import portal_colaborador_ui
    import abas.tab_holerite as th
    df = pd.DataFrame([{"data": "2026-10-01", "entrada": "07:00", "almoco_ida": "11:00",
                        "almoco_retorno": "12:00", "saida": "16:00", "normal": 8.0, "extra_50": 0.0,
                        "extra_100": 0.0, "adicional_noturno": 0.0, "total_horas": 8.0, "observacao": ""}])
    monkeypatch.setattr(portal_colaborador_ui, "_seletor_competencia", lambda pref, hoje: (10, 2026))
    monkeypatch.setattr(th, "_registros_ponto", lambda nome, mes: df)
    monkeypatch.setattr(th, "_dados_cadastrais", lambda nome: {"nome": nome, "funcao": "Auxiliar"})
    portal_colaborador_ui._tab_espelho("ANA PAULA FERREIRA", date(2026, 10, 12))
    kw = st.download_button.call_args.kwargs
    assert kw["data"][:4] == b"%PDF" and kw["file_name"] == "espelho_2026_10.pdf"


# ═══ Ajuste de ponto: grava no ponto e recalcula ao aprovar ══════════════════

@pytest.fixture
def ponto(banco, monkeypatch):
    for t in ("registros", "registros_ponto"):
        banco.execute(f"""CREATE TABLE {t} (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, data TEXT NOT NULL,
            entrada TEXT, saida TEXT, almoco_ida TEXT, almoco_retorno TEXT,
            normal REAL DEFAULT 0, extra_50 REAL DEFAULT 0, extra_100 REAL DEFAULT 0,
            adicional_noturno REAL DEFAULT 0, total_horas REAL DEFAULT 0, intervalo REAL DEFAULT 0,
            observacao TEXT DEFAULT '', created_at TEXT, updated_at TEXT, UNIQUE(nome, data))""")
    banco.execute("ALTER TABLE funcionarios ADD COLUMN data_inicio_escala TEXT")
    banco.execute("INSERT INTO registros (nome, data, entrada, almoco_ida, almoco_retorno) "
                  "VALUES ('ANA PAULA FERREIRA', '2026-10-07', '07:00', '11:00', '12:00')")
    banco.execute("INSERT INTO registros_ponto (nome, data, entrada, almoco_ida, almoco_retorno) "
                  "VALUES ('ANA PAULA FERREIRA', '2026-10-07', '07:00', '11:00', '12:00')")
    import utils.db_registros as dbr
    import utils.calculos_lote as cl

    @contextmanager
    def _fake():
        yield banco
        banco.commit()
    monkeypatch.setattr(dbr, "get_connection", _fake)
    monkeypatch.setattr(cl, "get_connection", _fake)
    return banco


class TestAjustePonto:
    def _dados(self, **horarios):
        base = {"entrada": "07:00", "almoco_ida": "11:00", "almoco_retorno": "12:00", "saida": ""}
        return {"data": "2026-10-07", "atual": dict(base), "horarios": {**base, **horarios},
                "motivo": "Esqueci de bater a saída"}

    def test_batidas_do_dia(self, ponto):
        from aprovacao import batidas_do_dia
        assert batidas_do_dia("ANA PAULA FERREIRA", "2026-10-07") == {
            "entrada": "07:00", "almoco_ida": "11:00", "almoco_retorno": "12:00", "saida": ""}
        assert batidas_do_dia("ANA PAULA FERREIRA", "2026-10-08")["entrada"] == ""

    def test_validacao(self):
        from aprovacao import validar_ajuste_ponto
        assert "HH:MM" in validar_ajuste_ponto(self._dados(saida="25:00"))
        assert "entrada e a saída" in validar_ajuste_ponto(self._dados())
        igual = {"entrada": "07:00", "almoco_ida": "11:00", "almoco_retorno": "12:00", "saida": "16:00"}
        assert "Nenhum horário mudou" in validar_ajuste_ponto({**self._dados(), "horarios": dict(igual),
                                                              "atual": dict(igual)})
        assert "motivo" in validar_ajuste_ponto({**self._dados(saida="16:00"), "motivo": ""})
        assert validar_ajuste_ponto(self._dados(saida="16:00")) == ""

    def test_aprovar_grava_nas_duas_tabelas_e_recalcula(self, ponto):
        from aprovacao import aprovar_ajuste_ponto, criar_solicitacao
        dados = self._dados(saida="16:00")
        sid = criar_solicitacao("ajuste_ponto", "ANA PAULA FERREIRA", dados)
        assert aprovar_ajuste_ponto(sid, "ANA PAULA FERREIRA", dados)
        for t in ("registros", "registros_ponto"):
            saida, = ponto.execute(f"SELECT saida FROM {t} WHERE data='2026-10-07'").fetchone()
            assert saida == "16:00"
        total, = ponto.execute("SELECT total_horas FROM registros WHERE data='2026-10-07'").fetchone()
        assert total == pytest.approx(8.0)                    # 07–16 com 1h de almoço
        assert ponto.execute("SELECT status FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()[0] == "aprovado"

    def test_dia_sem_registro_cria_o_registro(self, ponto):
        from aprovacao import aplicar_ajuste_ponto
        dados = {"data": "2026-10-08", "atual": {}, "horarios": {"entrada": "07:00", "almoco_ida": "",
                 "almoco_retorno": "", "saida": "15:00"}, "motivo": "Esqueci de bater o dia todo"}
        aplicar_ajuste_ponto("ANA PAULA FERREIRA", dados)
        row = ponto.execute("SELECT entrada, saida, total_horas FROM registros WHERE data='2026-10-08'").fetchone()
        assert row[:2] == ("07:00", "15:00") and row[2] == pytest.approx(7.0)   # almoço automático de 1h

    def test_horario_invalido_nao_aprova(self, ponto):
        from aprovacao import aprovar_ajuste_ponto, criar_solicitacao
        dados = self._dados(saida="99:99")
        sid = criar_solicitacao("ajuste_ponto", "ANA PAULA FERREIRA", dados)
        assert not aprovar_ajuste_ponto(sid, "ANA PAULA FERREIRA", dados)
        assert ponto.execute("SELECT status FROM solicitacoes_aprovacao WHERE id=?", (sid,)).fetchone()[0] == "pendente"


# ═══ Portal → aba Documentos: férias e 13º sem precisar pedir ════════════════

class TestDocumentosDiretos:
    def test_comprovante_ferias_gozadas_e_programadas(self, banco):
        from documentos_rh import comprovante_ferias
        hoje = date(2026, 10, 12)
        txt = _texto(comprovante_ferias("ANA PAULA FERREIRA", "2026-01-05", "2026-02-03", 2, hoje=hoje))
        assert "gozou férias" in txt and "05/01/2026 a 03/02/2026 (30 dias)" in txt and "2º período" in txt
        txt = _texto(comprovante_ferias("ANA PAULA FERREIRA", "2026-12-01", "2026-12-20", hoje=hoje))
        assert "tem programadas férias" in txt and "(20 dias)" in txt

    def test_demonstrativo_13(self, banco, monkeypatch):
        import documentos_rh
        monkeypatch.setattr(documentos_rh, "_dados_funcionario", lambda nome: {
            "nome": nome, "data_admissao": "2023-06-27", "salario_base": 2300.0, "funcao": "Auxiliar"})
        pdf = documentos_rh.demonstrativo_decimo("ANA PAULA FERREIRA", 2026)
        assert pdf and pdf[:4] == b"%PDF"

    def test_13_sem_salario_devolve_none(self, banco, monkeypatch):
        import documentos_rh
        monkeypatch.setattr(documentos_rh, "_dados_funcionario", lambda nome: {"nome": nome})
        assert documentos_rh.demonstrativo_decimo("ANA PAULA FERREIRA", 2026) is None

    def test_aba_documentos_lista_ferias_para_baixar(self, banco, monkeypatch):
        import streamlit as st
        import portal_colaborador_ui
        monkeypatch.setattr(portal_colaborador_ui, "_ferias_do_funcionario", lambda nome: pd.DataFrame([
            {"id": 1, "data_inicio": "2026-01-05", "data_fim": "2026-02-03", "periodo_numero": 2}]))
        monkeypatch.setattr(portal_colaborador_ui, "_solicitacoes_do_funcionario", lambda nome: pd.DataFrame())
        st.button.return_value = False
        st.selectbox.side_effect = lambda label, opcoes, **kw: opcoes[0]
        portal_colaborador_ui._tab_documentos("ANA PAULA FERREIRA", date(2026, 10, 12))
        ferias = [c for c in st.download_button.call_args_list if "ferias" in c.kwargs.get("key", "")]
        assert len(ferias) == 1 and ferias[0].kwargs["data"][:4] == b"%PDF"


# ═══ Portal → Saúde e Segurança ══════════════════════════════════════════════

def test_prazo():
    import portal_colaborador as pc
    hoje = date(2026, 10, 12)
    assert pc._prazo("2026-10-09", hoje) == "🔴 vencido há 3 dias"
    assert pc._prazo("2026-10-12", hoje) == "🟡 vence hoje"
    assert pc._prazo("2026-10-22", hoje) == "🟡 vence em 10 dias"
    assert pc._prazo("2027-03-01", hoje) == "🟢 em dia"
    assert pc._prazo(None, hoje) == "" and pc._prazo("lixo", hoje) == ""


def test_aba_saude_mostra_exame_curso_e_epi(banco, monkeypatch):
    import streamlit as st
    import portal_colaborador
    import portal_colaborador_ui
    banco.executescript("""
        CREATE TABLE agenda_exames (id INTEGER PRIMARY KEY, funcionario TEXT, tipo_exame TEXT,
            data_prevista TEXT, data_realizado TEXT, status TEXT);
        INSERT INTO agenda_exames (funcionario, tipo_exame, data_prevista, data_realizado)
            VALUES ('ANA PAULA FERREIRA', 'Periódico', '2026-10-22', NULL),
                   ('ANA PAULA FERREIRA', 'Admissional', '2023-06-20', '2023-06-21');
        CREATE TABLE cursos_nr (id INTEGER PRIMARY KEY, nome_funcionario TEXT, nr_codigo TEXT, nr_nome TEXT,
            data_realizacao TEXT, data_vencimento TEXT, ativo INTEGER);
        INSERT INTO cursos_nr VALUES (1, 'ANA PAULA FERREIRA', 'NR-31', 'Segurança rural', '2025-01-10', '2026-01-10', 1);
        CREATE TABLE epis (id INTEGER PRIMARY KEY, nome TEXT, ca_numero TEXT);
        INSERT INTO epis VALUES (1, 'Botina', '12345');
        CREATE TABLE entrega_epi (id INTEGER PRIMARY KEY, funcionario TEXT, epi_id INTEGER, tamanho TEXT,
            quantidade INTEGER, data_entrega TEXT, data_validade TEXT, devolvido INTEGER);
        INSERT INTO entrega_epi VALUES (1, 'ANA PAULA FERREIRA', 1, '40', 1, '2026-03-01', NULL, 0);
    """)

    @contextmanager
    def _fake():
        yield banco
    monkeypatch.setattr(portal_colaborador, "get_connection", _fake)
    st.reset_mock()
    portal_colaborador_ui._tab_saude("ANA PAULA FERREIRA", date(2026, 10, 12))
    escrito = " | ".join(c.args[0] for c in st.write.call_args_list)
    assert "Periódico** — previsto para 22-10-2026 · 🟡 vence em 10 dias" in escrito
    assert "NR-31 — Segurança rural" in escrito and "🔴 vencido" in escrito
    assert "Botina** — recebido em 01-03-2026 · CA 12345 · tam. 40 · 1 un." in escrito
    assert any("Admissional em 21-06-2023" in c.args[0] for c in st.caption.call_args_list)


# ═══ Portal → Apontamento: hoje, feriados, PDF e PNG ═════════════════════════

def test_apontamento_marca_hoje_e_feriado_e_baixa_pdf_png(banco, monkeypatch):
    import streamlit as st
    import portal_colaborador as pc
    import portal_colaborador_ui as pui
    banco.executescript("""
        CREATE TABLE feriados (id INTEGER PRIMARY KEY, data TEXT UNIQUE, descricao TEXT, tipo TEXT);
        INSERT INTO feriados (data, descricao) VALUES ('2026-10-12', 'Nossa Senhora Aparecida'),
                                                      ('2026-11-02', 'Finados');
    """)

    @contextmanager
    def _fake():
        yield banco
    monkeypatch.setattr(pc, "get_connection", _fake)
    assert pc._feriados_do_mes(2026, 10) == {12: "Nossa Senhora Aparecida"}

    monkeypatch.setattr(pui, "_seletor_competencia", lambda pref, hoje: (10, 2026))
    monkeypatch.setattr(pui, "_escala_do_mes", lambda nome, ano, mes: {d: "Trabalho" for d in range(1, 32)})
    monkeypatch.setattr(pui, "_gerar_ics_escala", lambda *a: b"ics")
    st.reset_mock()
    st.columns.side_effect = lambda n, **kw: [MagicMock() for _ in range(n if isinstance(n, int) else len(n))]
    pui._tab_apontamento("ANA PAULA FERREIRA", date(2026, 10, 12))
    calendario = next(c.args[0] for c in st.markdown.call_args_list if "<table" in c.args[0])
    assert calendario.count("box-shadow:0 0 0 3px") == 1                  # só hoje contornado
    assert "<b>12</b>🎉" in calendario and "Feriado: Nossa Senhora Aparecida" in calendario
    baixar = {c.kwargs["key"]: c.kwargs["data"] for c in st.download_button.call_args_list}
    assert baixar["portal_apt_pdf"][:4] == b"%PDF"
    assert baixar["portal_apt_png"][:8] == b"\x89PNG\r\n\x1a\n"


def test_apontamento_de_outro_mes_nao_marca_hoje():
    import portal_colaborador as pc
    png_hoje = pc._calendario_png("ANA", 2026, 10, {1: "Folga"}, {}, 1)
    png_sem = pc._calendario_png("ANA", 2026, 10, {1: "Folga"}, {}, None)
    assert png_hoje != png_sem
