# -*- coding: utf-8 -*-
"""Segurança do Portal do Colaborador: versão do link, PIN e "lembrar este aparelho" (utils/portal_acesso.py)."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

import pytest

NOME = "ANA PAULA FERREIRA"


@pytest.fixture
def banco(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (id INTEGER PRIMARY KEY, nome TEXT, cpf TEXT);
        INSERT INTO funcionarios (nome, cpf) VALUES ('ANA PAULA FERREIRA', '12345678909');
        INSERT INTO funcionarios (nome, cpf) VALUES ('SEM CPF', '');
    """)
    from migrations import migrar_para_4_13
    migrar_para_4_13(conn)

    @contextmanager
    def _fake():
        yield conn
        conn.commit()

    import portal_acesso
    import portal_colaborador
    monkeypatch.setattr(portal_acesso, "get_connection", _fake)
    monkeypatch.setattr(portal_colaborador, "_chave", lambda: b"k" * 32)
    yield conn
    conn.close()


class TestLink:
    def test_link_antigo_vale_ate_gerar_novo(self, banco):
        import portal_acesso as pa
        from portal_colaborador import gerar_token_portal, validar_token_portal, _assinatura
        import base64
        corpo = base64.urlsafe_b64encode(NOME.encode()).decode().rstrip("=")
        legado = f"{corpo}.{_assinatura(NOME)}"                 # link distribuído antes desta versão
        assert pa.versao(NOME) == 1 and gerar_token_portal(NOME) == legado
        assert validar_token_portal(legado) == NOME
        assert pa.gerar_link_novo(NOME) == 2
        novo = gerar_token_portal(NOME)
        assert novo != legado
        assert validar_token_portal(legado) is None               # antigo cancelado
        assert validar_token_portal(novo) == NOME

    def test_sem_tabela_versao_1_e_link_continua(self, monkeypatch):
        import portal_acesso as pa

        @contextmanager
        def _sem_tabela():
            yield sqlite3.connect(":memory:")
        monkeypatch.setattr(pa, "get_connection", _sem_tabela)
        assert pa.versao(NOME) == 1 and not pa.tem_pin(NOME)


class TestPin:
    def test_criar_pin_confere_cpf_e_formato(self, banco):
        import portal_acesso as pa
        assert not pa.criar_pin(NOME, "8909", "12", "12")[0]            # curto
        assert not pa.criar_pin(NOME, "8909", "1234", "4321")[0]        # confirmação diferente
        assert not pa.criar_pin(NOME, "0000", "1234", "1234")[0]        # CPF errado
        assert pa.criar_pin(NOME, "8909", "1234", "1234")[0]
        assert pa.tem_pin(NOME)
        assert not pa.criar_pin(NOME, "8909", "5555", "5555")[0]        # já tem PIN
        hash_, salt = banco.execute("SELECT pin_hash, pin_salt FROM portal_acesso").fetchone()
        assert "1234" not in hash_ and len(salt) == 32                   # nunca em texto

    def test_sem_cpf_no_cadastro_procura_o_rh(self, banco):
        import portal_acesso as pa
        ok, msg = pa.criar_pin("SEM CPF", "", "1234", "1234")
        assert not ok and "RH" in msg

    def test_cinco_erros_bloqueiam(self, banco):
        import portal_acesso as pa
        pa.criar_pin(NOME, "8909", "1234", "1234")
        for _ in range(pa.TENTATIVAS_MAX):
            assert not pa.conferir_pin(NOME, "0000")[0]
        assert pa.bloqueado_ate(NOME) is not None
        ok, msg = pa.conferir_pin(NOME, "1234")                          # nem o certo entra
        assert not ok and "bloqueado" in msg
        banco.execute("UPDATE portal_acesso SET bloqueado_ate = ?",
                      ((datetime.now() - timedelta(minutes=1)).isoformat(),))
        assert pa.conferir_pin(NOME, "1234")[0]

    def test_resetar_pin(self, banco):
        import portal_acesso as pa
        pa.criar_pin(NOME, "8909", "1234", "1234")
        pa.resetar_pin(NOME)
        assert not pa.tem_pin(NOME)
        assert pa.criar_pin(NOME, "8909", "9876", "9876")[0]


class TestLembrar:
    def test_lembrado_ate_mudar_link_ou_pin(self, banco):
        import portal_acesso as pa
        pa.criar_pin(NOME, "8909", "1234", "1234")
        tok = pa.token_lembrar(NOME)
        assert pa.aparelho_lembrado(NOME, tok)
        assert not pa.aparelho_lembrado("OUTRA PESSOA", tok)
        assert not pa.aparelho_lembrado(NOME, tok, agora=datetime.now() + timedelta(days=pa.LEMBRAR_DIAS + 1))
        pa.gerar_link_novo(NOME)
        assert not pa.aparelho_lembrado(NOME, tok)                      # link novo derruba
        tok2 = pa.token_lembrar(NOME)
        pa.resetar_pin(NOME)
        assert not pa.aparelho_lembrado(NOME, tok2)                     # PIN resetado derruba

    def test_cookie_invalido(self, banco):
        import portal_acesso as pa
        assert not pa.aparelho_lembrado(NOME, "")
        assert not pa.aparelho_lembrado(NOME, "lixo.1.2")


class TestCiencia:
    def test_registrar_e_consultar(self, banco):
        import portal_acesso as pa
        assert pa.ciencia_em(NOME, "comunicado", "7") == ""
        pa.registrar_ciencia(NOME, "comunicado", "7")
        primeira = pa.ciencia_em(NOME, "comunicado", "7")
        assert primeira
        banco.execute("UPDATE portal_ciencias SET registrado_em = '2026-10-01 08:30:00'")
        pa.registrar_ciencia(NOME, "comunicado", "7")                       # repetir não muda a data
        assert pa.ciencia_em(NOME, "comunicado", "7") == "2026-10-01 08:30:00"
        pa.registrar_ciencia(NOME, "holerite", "2026-09")
        assert pa.listar_ciencias("comunicado", "7") == {NOME: "2026-10-01 08:30:00"}
        assert list(pa.listar_ciencias("holerite", "2026-09")) == [NOME]
        assert pa.listar_ciencias("holerite", "2026-08") == {}

    def test_botao_do_portal_some_depois_de_ciente(self, banco, monkeypatch):
        import sys
        from unittest.mock import MagicMock
        st = MagicMock()
        monkeypatch.setitem(sys.modules, "streamlit", st)
        import portal_colaborador_ui
        st.button.return_value = True
        portal_colaborador_ui._ciencia(NOME, "holerite", "2026-09", "Li e estou ciente")
        assert st.rerun.called
        st.reset_mock()
        portal_colaborador_ui._ciencia(NOME, "holerite", "2026-09", "Li e estou ciente")
        assert not st.button.called and "Ciente em" in st.caption.call_args.args[0]


class TestEnviarLink:
    def test_whatsapp_com_telefone_do_cadastro(self):
        from urllib.parse import unquote
        from portal_colaborador import links_whatsapp_portal
        app, web = links_whatsapp_portal(NOME, "https://x.app/?portal=abc", "(34) 99999-0000")
        assert app.startswith("https://wa.me/5534999990000?text=")
        assert web.startswith("https://web.whatsapp.com/send?phone=5534999990000&text=")
        assert "Olá, Ana!" in unquote(app) and "https://x.app/?portal=abc" in unquote(web)

    def test_sem_telefone_abre_para_escolher_contato(self):
        from portal_colaborador import links_whatsapp_portal
        app, web = links_whatsapp_portal(NOME, "https://x.app/?portal=abc", "")
        assert app.startswith("https://wa.me/?text=")
        assert web.startswith("https://web.whatsapp.com/send?text=")
