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
            horario_trabalho TEXT, turno TEXT, tipo_escala TEXT, escala TEXT, carga_horaria TEXT
        );
        INSERT INTO funcionarios (nome, cargo, cpf, status, data_admissao, matricula, ctps, ctps_serie,
                                  horario_trabalho, tipo_escala, carga_horaria)
        VALUES ('ANA PAULA FERREIRA', 'Operadora de Máquinas', '12345678909', 'Ativo', '2023/12/28',
                '0042', '1234567', '001', '07:00 às 16:00', '5X2', '44');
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
        import portal_colaborador
        from aprovacao import aprovar_com_documento, criar_solicitacao, respostas_nao_vistas
        sid = criar_solicitacao("documento", "ANA PAULA FERREIRA", {"documento": "Declaração de horário de trabalho"})
        aprovar_com_documento(sid, "decl.pdf", b"%PDF-1.4", observacao="Assinada")
        self._resolvido("ANA PAULA FERREIRA", "rejeitado")
        st.button.return_value = False
        portal_colaborador._avisos_respostas("ANA PAULA FERREIRA")
        assert "2 respostas novas" in st.markdown.call_args_list[-1].args[0]
        assert "Declaração de horário de trabalho" in st.success.call_args.args[0]
        assert "Assinada" in st.success.call_args.args[0]
        assert "10-11-2026 a 20-11-2026" in st.error.call_args.args[0]
        assert st.download_button.call_args.kwargs["data"] == b"%PDF-1.4"
        st.button.return_value = True                                  # "Ok, entendi"
        portal_colaborador._avisos_respostas("ANA PAULA FERREIRA")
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
