# -*- coding: utf-8 -*-
"""
test_chatbot_rh.py
==================
Testes unitarios para chatbot_rh.py — Sistema Kitagawa.

Cobre:
  - _detectar_intencao     (logica pura, sem DB)
  - _resposta_regra        (logica de formatacao, DB mockado)
  - _saldo_banco_horas     (DB mockado)
  - _ferias_info           (DB mockado)
  - _dados_funcionario     (DB mockado)
  - _montar_contexto       (integracao das funcoes acima, DB mockado)
  - _chamar_api            (sem chave → retorna aviso; HTTP mock)

Executar:
    pytest test_chatbot_rh.py -v
"""
import json
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

# ─────────────────────────────────────────────────────────────────────────────
# Fixture: Streamlit mockado (necessario para importar o modulo)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.secrets.get.return_value = None
    st.session_state = {}
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


@pytest.fixture(autouse=True)
def _sem_alertas_do_inicio(monkeypatch):
    """_alertas_atuais importa abas.home_v2; com o streamlit falso acima o módulo ficaria
    em cache "contaminado" e quebraria os testes do Início que rodam depois."""
    import chatbot_rh
    monkeypatch.setattr(chatbot_rh, "_alertas_atuais", lambda: [])


# ─────────────────────────────────────────────────────────────────────────────
# Fixture: banco em memoria com schema minimo
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY,
            nome TEXT UNIQUE,
            cargo TEXT DEFAULT '',
            funcao TEXT DEFAULT 'OPERADOR',
            equipe TEXT DEFAULT 'A',
            turno TEXT DEFAULT 'T.A',
            tipo_escala TEXT DEFAULT '5x2',
            data_admissao TEXT DEFAULT '2024-01-01',
            salario_base REAL DEFAULT 2000.00,
            matricula TEXT DEFAULT '001',
            telefone TEXT DEFAULT ''
        );
        CREATE TABLE banco_horas (
            id INTEGER PRIMARY KEY,
            nome_funcionario TEXT,
            tipo TEXT,
            horas REAL,
            data TEXT
        );
        CREATE TABLE ferias (
            id INTEGER PRIMARY KEY,
            nome_funcionario TEXT,
            data_inicio TEXT,
            data_fim TEXT,
            observacao TEXT DEFAULT ''
        );
        CREATE TABLE escala (
            id INTEGER PRIMARY KEY,
            nome TEXT,
            data TEXT,
            status TEXT,
            observacao TEXT DEFAULT ''
        );
    """)
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


# ═══════════════════════════════════════════════════════════════════════════════
# _detectar_intencao — logica pura, sem DB
# ═══════════════════════════════════════════════════════════════════════════════

class TestDetectarIntencao:

    def _detect(self, texto):
        from chatbot_rh import _detectar_intencao
        return _detectar_intencao(texto)

    def test_banco_horas_detectado(self):
        assert self._detect("qual meu saldo de horas?") == "banco_horas"

    def test_ferias_detectado(self):
        assert self._detect("quando são minhas férias?") == "ferias"

    def test_escala_detectado(self):
        assert self._detect("qual minha escala esta semana?") == "escala"

    def test_ponto_detectado(self):
        assert self._detect("ver meu ponto do mês") == "ponto"

    def test_dados_detectado(self):
        assert self._detect("qual meu cargo aqui?") == "dados"

    def test_ajuda_detectado(self):
        assert self._detect("ajuda, o que você sabe?") == "ajuda"

    def test_pergunta_generica_retorna_geral(self):
        assert self._detect("boa tarde, tudo bem?") == "geral"

    def test_case_insensitive(self):
        assert self._detect("BANCO DE HORAS") == "banco_horas"


# ═══════════════════════════════════════════════════════════════════════════════
# _saldo_banco_horas — DB mockado
# ═══════════════════════════════════════════════════════════════════════════════

class TestSaldoBancoHoras:
    """
    _saldo_banco_horas tenta primeiro banco_horas.obter_saldo e, se falhar,
    consulta diretamente via get_connection. Mockamos ambos para isolar.
    """

    def _run(self, nome, conn_ctx):
        """Forcaa fallback para DB mockando obter_saldo para lancar excecao."""
        import sys, chatbot_rh as _ch, banco_horas as _bh
        # FIX: garantir que utils.banco_horas aponte para o mesmo objeto que
        # a função importa em tempo de execucao (evita two-module problem)
        sys.modules.setdefault("utils.banco_horas", _bh)
        with patch.object(_bh, "obter_saldo", side_effect=Exception("mock")),              patch.object(_ch, "get_connection", conn_ctx):
            return _ch._saldo_banco_horas(nome)

    def test_saldo_positivo(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO banco_horas (nome_funcionario, tipo, horas, data) VALUES (?,?,?,?)",
            ("JOAO", "CREDITO", 10.0, "2026-01-10"),
        )
        mem_conn.commit()
        assert self._run("JOAO", conn_ctx) == 10.0

    def test_saldo_negativo(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO banco_horas (nome_funcionario, tipo, horas, data) VALUES (?,?,?,?)",
            ("MARIA", "DEBITO", 5.0, "2026-01-15"),
        )
        mem_conn.commit()
        assert self._run("MARIA", conn_ctx) == -5.0

    def test_sem_registros_retorna_zero(self, conn_ctx):
        assert self._run("FANTASMA", conn_ctx) == 0.0

    def test_via_obter_saldo_quando_disponivel(self):
        """Quando obter_saldo funciona, usa o valor retornado por ele."""
        import sys, chatbot_rh as _ch, banco_horas as _bh
        sys.modules.setdefault("utils.banco_horas", _bh)
        with patch.object(_bh, "obter_saldo", return_value=7.5):
            assert _ch._saldo_banco_horas("QUALQUER") == 7.5

    def test_falha_total_retorna_zero(self):
        """Quando ambas as tentativas falham, retorna 0.0."""
        @contextmanager
        def _falha():
            raise RuntimeError("banco off")
            yield
        with patch("banco_horas.obter_saldo", side_effect=Exception("off")),              patch("chatbot_rh.get_connection", _falha):
            from chatbot_rh import _saldo_banco_horas
            assert _saldo_banco_horas("X") == 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# _ferias_info — DB mockado
# ═══════════════════════════════════════════════════════════════════════════════

class TestFeriasInfo:

    def test_sem_ferias_retorna_lista_vazia(self, conn_ctx):
        with patch("chatbot_rh.get_connection", conn_ctx):
            from chatbot_rh import _ferias_info
            info = _ferias_info("CARLOS")
        assert info["proximas"] == []

    def test_ferias_futuras_aparecem(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("ANA", "2023-01-01"),
        )
        mem_conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim) VALUES (?,?,?)",
            ("ANA", "2030-07-01", "2030-07-30"),
        )
        mem_conn.commit()
        with patch("chatbot_rh.get_connection", conn_ctx):
            from chatbot_rh import _ferias_info
            info = _ferias_info("ANA")
        assert len(info["proximas"]) == 1
        assert info["proximas"][0]["inicio"] == "2030-07-01"

    def test_admissao_preenchida(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, data_admissao) VALUES (?,?)",
            ("JOAO", "2022-03-15"),
        )
        mem_conn.commit()
        with patch("chatbot_rh.get_connection", conn_ctx):
            from chatbot_rh import _ferias_info
            info = _ferias_info("JOAO")
        assert info["admissao"] == "2022-03-15"


# ═══════════════════════════════════════════════════════════════════════════════
# _dados_funcionario — DB mockado
# ═══════════════════════════════════════════════════════════════════════════════

class TestDadosFuncionario:

    def test_retorna_dict_com_campos(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, funcao, equipe, turno, salario_base) VALUES (?,?,?,?,?)",
            ("PEDRO", "SUPERVISOR", "BETA", "T.B", 3500.0),
        )
        mem_conn.commit()
        with patch("chatbot_rh.get_connection", conn_ctx):
            from chatbot_rh import _dados_funcionario
            d = _dados_funcionario("PEDRO")
        assert d["funcao"] == "SUPERVISOR"
        assert d["equipe"] == "BETA"
        assert d["salario_base"] == 3500.0

    def test_funcionario_inexistente_retorna_dict_vazio(self, conn_ctx):
        with patch("chatbot_rh.get_connection", conn_ctx):
            from chatbot_rh import _dados_funcionario
            assert _dados_funcionario("NINGUEM") == {}

    def test_falha_db_retorna_dict_vazio(self):
        @contextmanager
        def _falha():
            raise RuntimeError("off")
            yield
        with patch("chatbot_rh.get_connection", _falha):
            from chatbot_rh import _dados_funcionario
            assert _dados_funcionario("X") == {}


# ═══════════════════════════════════════════════════════════════════════════════
# _montar_contexto — smoke test de integracao
# ═══════════════════════════════════════════════════════════════════════════════

class TestMontarContexto:

    def test_retorna_json_valido(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, funcao, equipe) VALUES (?,?,?)",
            ("LUCIA", "OPERADORA", "ALPHA"),
        )
        mem_conn.commit()
        with patch("chatbot_rh.get_connection", conn_ctx):
            from chatbot_rh import _montar_contexto
            ctx_str = _montar_contexto("LUCIA", nivel="gestor")
        ctx = json.loads(ctx_str)
        assert ctx["funcionario"] == "LUCIA"
        assert "banco_de_horas" in ctx
        assert "ferias" in ctx
        assert "ponto_mes_atual" in ctx

    def test_salario_visivel_para_gestor(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, salario_base) VALUES (?,?)",
            ("MARCOS", 2500.0),
        )
        mem_conn.commit()
        with patch("chatbot_rh.get_connection", conn_ctx):
            from chatbot_rh import _montar_contexto
            ctx = json.loads(_montar_contexto("MARCOS", nivel="gestor"))
        assert "salario_base" in ctx

    def test_salario_oculto_para_funcionario(self, mem_conn, conn_ctx):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, salario_base) VALUES (?,?)",
            ("CLARA", 2000.0),
        )
        mem_conn.commit()
        with patch("chatbot_rh.get_connection", conn_ctx):
            from chatbot_rh import _montar_contexto
            ctx = json.loads(_montar_contexto("CLARA", nivel="funcionario"))
        assert "salario_base" not in ctx


# ═══════════════════════════════════════════════════════════════════════════════
# _resposta_regra — logica de texto, DB mockado com saldo zero
# ═══════════════════════════════════════════════════════════════════════════════

class TestRespostaRegra:

    def _resposta(self, intencao, conn_ctx, nome="TESTE"):
        with patch("chatbot_rh.get_connection", conn_ctx):
            from chatbot_rh import _resposta_regra
            return _resposta_regra(intencao, nome)

    def test_banco_horas_retorna_string(self, conn_ctx):
        r = self._resposta("banco_horas", conn_ctx)
        assert isinstance(r, str)
        assert "banco" in r.lower() or "horas" in r.lower()

    def test_ferias_retorna_string(self, conn_ctx):
        r = self._resposta("ferias", conn_ctx)
        assert isinstance(r, str)

    def test_escala_retorna_string(self, conn_ctx):
        r = self._resposta("escala", conn_ctx)
        assert isinstance(r, str)

    def test_dados_retorna_string(self, conn_ctx):
        r = self._resposta("dados", conn_ctx)
        assert isinstance(r, str)

    def test_ajuda_retorna_lista_de_topicos(self, conn_ctx):
        r = self._resposta("ajuda", conn_ctx)
        assert "banco" in r.lower() or "férias" in r.lower() or "ferias" in r.lower()

    def test_geral_retorna_string_nao_vazia(self, conn_ctx):
        r = self._resposta("geral", conn_ctx)
        assert len(r) > 10


# ═══════════════════════════════════════════════════════════════════════════════
# _chamar_api — sem chave API deve retornar aviso
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# _chamar_api — sem chave API deve retornar string vazia; com chave faz HTTP
# ═══════════════════════════════════════════════════════════════════════════════

class TestChamarApi:

    def test_sem_api_key_retorna_string(self):
        """Sem chave configurada, retorna string (vazia - documentado)."""
        import streamlit as _st
        _st.secrets.get.return_value = ""
        with patch("os.environ.get", return_value=""):
            from chatbot_rh import _chamar_api
            resultado = _chamar_api("oi", "{}", [])
        assert isinstance(resultado, str)

    def test_historico_aceito_sem_crashar(self):
        """Deve aceitar historico sem levantar excecao."""
        import streamlit as _st
        _st.secrets.get.return_value = ""
        historico = [{"role": "user", "content": "ola"}]
        with patch("os.environ.get", return_value=""):
            from chatbot_rh import _chamar_api
            resultado = _chamar_api("teste", "{}", historico)
        assert isinstance(resultado, str)

    def test_com_api_key_faz_request(self):
        """Com chave valida, tenta HTTP (mockado) e retorna texto."""
        import requests as _req
        import chatbot_rh as _mod
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"content": [{"text": "resposta"}]}
        # Patcha st diretamente no modulo para garantir isolamento entre testes
        mock_st = MagicMock()
        mock_st.secrets.get.return_value = "sk-test"
        with patch.object(_mod, "st", mock_st),              patch.object(_req, "post", return_value=mock_resp):
            assert _mod._chamar_api("pergunta", "{}", []) == "resposta"


@pytest.fixture
def patch_conn(conn_ctx):
    with patch("chatbot_rh.get_connection", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# Análise de CID  (adicionado em 2026.5)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def mem_cid(mem_conn):
    """Adiciona tabela atestados com dados de CID ao mem_conn."""
    mem_conn.executescript("""
        CREATE TABLE IF NOT EXISTS atestados (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data_inicio TEXT NOT NULL,
            data_fim TEXT NOT NULL,
            dias INTEGER DEFAULT 1,
            cid TEXT DEFAULT '',
            descricao_cid TEXT DEFAULT '',
            tipo TEXT DEFAULT 'Medico'
        );
        INSERT INTO atestados VALUES (1,'JOAO','2026-04-01','2026-04-03',3,'J00','Rinofaringite','Medico');
        INSERT INTO atestados VALUES (2,'MARIA','2026-04-10','2026-04-11',2,'J00','Rinofaringite','Medico');
        INSERT INTO atestados VALUES (3,'PEDRO','2026-03-05','2026-03-06',2,'M54','Dorsalgia','Medico');
        INSERT INTO atestados VALUES (4,'ANA',  '2026-04-20','2026-04-20',1,'',  '',           'Medico');
    """)
    return mem_conn


class TestCidAgregado:
    def test_retorna_dict_com_chaves(self, mem_cid, patch_conn):
        from chatbot_rh import _cid_agregado
        d = _cid_agregado(meses=12)
        for k in ("total_atestados","total_dias","funcionarios_afetados","top_cids","por_equipe","por_mes"):
            assert k in d

    def test_total_atestados(self, mem_cid, patch_conn):
        from chatbot_rh import _cid_agregado
        d = _cid_agregado(meses=12)
        assert d["total_atestados"] == 4

    def test_cid_mais_frequente_j00(self, mem_cid, patch_conn):
        from chatbot_rh import _cid_agregado
        d = _cid_agregado(meses=12)
        assert d["top_cids"][0]["cid"] == "J00"
        assert d["top_cids"][0]["ocorrencias"] == 2

    def test_sem_cid_agrupado_como_sem_cid(self, mem_cid, patch_conn):
        from chatbot_rh import _cid_agregado
        d = _cid_agregado(meses=12)
        cids = [c["cid"] for c in d["top_cids"]]
        assert "Sem CID" in cids

    def test_periodo_vazio_retorna_zero(self, mem_cid, patch_conn):
        from chatbot_rh import _cid_agregado
        d = _cid_agregado(meses=0)
        assert d["total_atestados"] == 0

    def test_pct_soma_100(self, mem_cid, patch_conn):
        from chatbot_rh import _cid_agregado
        d = _cid_agregado(meses=12)
        total = sum(c["pct"] for c in d["top_cids"])
        assert abs(total - 100.0) < 1.0


class TestMeusCids:
    def test_retorna_atestados_do_funcionario(self, mem_cid, patch_conn):
        from chatbot_rh import _meus_cids
        meus = _meus_cids("JOAO")
        assert len(meus) == 1
        assert meus[0]["cid"] == "J00"

    def test_funcionario_sem_atestados(self, mem_cid, patch_conn):
        from chatbot_rh import _meus_cids
        assert _meus_cids("NINGUEM") == []

    def test_campos_obrigatorios(self, mem_cid, patch_conn):
        from chatbot_rh import _meus_cids
        meus = _meus_cids("JOAO")
        for campo in ("data_inicio","dias","cid","descricao","tipo"):
            assert campo in meus[0]

    def test_sem_cid_vira_sem_cid(self, mem_cid, patch_conn):
        from chatbot_rh import _meus_cids
        meus = _meus_cids("ANA")
        assert meus[0]["cid"] == "Sem CID"


class TestDetectarIntencaoCid:
    @pytest.mark.parametrize("pergunta", [
        "Quais CIDs são mais frequentes?",
        "análise de cid dos últimos meses",
        "qual o cid mais comum da equipe?",
        "setor com mais atestados",
        "ranking de cid",
        "distribuição de cid",
    ])
    def test_frases_cid_analise(self, pergunta):
        from chatbot_rh import _detectar_intencao
        assert _detectar_intencao(pergunta) == "cid_analise"

    def test_meu_cid_e_atestado_pessoal(self):
        from chatbot_rh import _detectar_intencao
        assert _detectar_intencao("qual é o meu cid?") == "atestado"

    def test_atestado_medico_e_atestado(self):
        from chatbot_rh import _detectar_intencao
        assert _detectar_intencao("tenho atestado médico") == "atestado"


class TestRespostaCidAnalise:
    def test_gestor_recebe_resumo(self, mem_cid, patch_conn):
        from chatbot_rh import _resposta_regra
        resp = _resposta_regra("cid_analise", "ADMIN", "gestor")
        assert resp
        assert any(c.isdigit() for c in resp)

    def test_funcionario_redirecionado(self, mem_cid, patch_conn):
        from chatbot_rh import _resposta_regra
        resp = _resposta_regra("cid_analise", "JOAO", "funcionario")
        assert "gestor" in resp.lower() or "J00" in resp or "atestado" in resp.lower()


class TestMontarContextoCid:
    def test_gestor_tem_analise_cid(self, mem_cid, patch_conn):
        import json
        from chatbot_rh import _montar_contexto
        ctx = json.loads(_montar_contexto("JOAO", nivel="gestor", meses_cid=12))
        assert "analise_cid" in ctx
        assert ctx["analise_cid"]["total_atestados"] > 0

    def test_funcionario_tem_meus_cids(self, mem_cid, patch_conn):
        import json
        from chatbot_rh import _montar_contexto
        ctx = json.loads(_montar_contexto("JOAO", nivel="funcionario"))
        assert "meus_cids" in ctx
        assert "analise_cid" not in ctx


# ═══════════════════════════════════════════════════════════════════════════════
# Pedidos, saúde e alertas no contexto + atalho por assunto (2026-10)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def banco_extra(mem_conn):
    mem_conn.executescript("""
        CREATE TABLE solicitacoes_aprovacao (id INTEGER PRIMARY KEY, tipo TEXT, funcionario TEXT,
            status TEXT, criado_em TEXT, resolvido_em TEXT, observacao TEXT);
        INSERT INTO solicitacoes_aprovacao (tipo, funcionario, status, criado_em) VALUES
            ('ferias', 'ANA', 'pendente', '2026-10-01 08:00:00'),
            ('documento', 'ANA', 'aprovado', '2026-09-01 08:00:00'),
            ('abono_falta', 'BRUNO', 'pendente', '2026-10-02 08:00:00');
        CREATE TABLE agenda_exames (funcionario TEXT, tipo_exame TEXT, data_prevista TEXT, data_realizado TEXT);
        INSERT INTO agenda_exames VALUES ('ANA', 'Periódico', '2026-11-10', NULL);
        CREATE TABLE cursos_nr (nome_funcionario TEXT, nr_codigo TEXT, nr_nome TEXT,
            data_realizacao TEXT, data_vencimento TEXT, ativo INTEGER);
        INSERT INTO cursos_nr VALUES ('ANA', 'NR-31', 'Segurança rural', '2025-01-10', '2026-11-01', 1);
        CREATE TABLE epis (id INTEGER PRIMARY KEY, nome TEXT);
        CREATE TABLE entrega_epi (funcionario TEXT, epi_id INTEGER, data_entrega TEXT,
            data_validade TEXT, devolvido INTEGER);
        INSERT INTO epis VALUES (1, 'Luva');
        INSERT INTO entrega_epi VALUES ('ANA', 1, '2026-06-01', '2026-12-01', 0);
    """)
    return mem_conn


class _Alerta:
    def __init__(self, tipo, sev, func, msg, acao=""):
        self.tipo, self.severidade, self.funcionario, self.mensagem, self.acao_sugerida = tipo, sev, func, msg, acao


_ALERTAS = [
    _Alerta("FÉRIAS_VENCIDA", "CRÍTICA", "ANA", "Férias vencidas", "Agendar férias"),
    _Alerta("FÉRIAS_VENCIDA", "CRÍTICA", "BRUNO", "Férias vencidas"),
    _Alerta("ANIVERSÁRIO", "BAIXA", "ANA", "Aniversário em 3 dias"),
]


class TestContextoNovo:
    @pytest.fixture(autouse=True)
    def _db(self, banco_extra, conn_ctx, monkeypatch):
        import chatbot_rh
        monkeypatch.setattr(chatbot_rh, "get_connection", conn_ctx)
        monkeypatch.setattr(chatbot_rh, "_alertas_atuais", lambda: _ALERTAS)

    def test_pedidos_saude_e_alertas_do_funcionario(self):
        from chatbot_rh import _pedidos_do_funcionario, _saude_do_funcionario, _alertas_do_funcionario
        assert [p["tipo"] for p in _pedidos_do_funcionario("ANA")] == ["ferias", "documento"]
        s = _saude_do_funcionario("ANA")
        assert s["exames_pendentes"][0]["tipo_exame"] == "Periódico"
        assert s["cursos_nr"][0]["nr_codigo"] == "NR-31"
        assert s["epis_em_uso"][0]["epi"] == "Luva"
        assert len(_alertas_do_funcionario("ana")) == 2

    def test_resumo_empresa_so_para_gestor(self):
        from chatbot_rh import _montar_contexto
        gestor = json.loads(_montar_contexto("ANA", "gestor"))
        resumo = gestor["resumo_empresa"]
        assert resumo["alertas_urgentes_por_tipo"]["FÉRIAS_VENCIDA"]["quem"] == ["ANA", "BRUNO"]
        assert "ANIVERSÁRIO" not in resumo["alertas_urgentes_por_tipo"]  # só crítica/alta
        assert len(resumo["aprovacoes_pendentes"]) == 2
        func = json.loads(_montar_contexto("ANA", "funcionario"))
        assert "resumo_empresa" not in func and func["pedidos_recentes"]

    def test_respostas_por_regra_dos_assuntos_novos(self):
        from chatbot_rh import _resposta_regra
        assert "pendente" in _resposta_regra("aprovacao", "ANA")
        assert "NR-31" in _resposta_regra("saude", "ANA")
        assert "Agendar férias" in _resposta_regra("alertas", "ANA")


class TestAtalho:
    @pytest.mark.parametrize("pergunta,intencao", [
        ("como estão meus pedidos?", "aprovacao"),
        ("tenho exame vencendo?", "saude"),
        ("quais alertas urgentes?", "alertas"),
        ("quem está com férias vencidas?", "ferias"),
    ])
    def test_assuntos_novos(self, pergunta, intencao):
        from chatbot_rh import _detectar_intencao
        assert _detectar_intencao(pergunta) == intencao

    def test_todo_atalho_e_uma_aba_do_menu(self):
        from chatbot_rh import ATALHO_POR_INTENCAO
        from menu_config import ABAS_MENU
        assert set(ATALHO_POR_INTENCAO.values()) <= {n for n, _ in ABAS_MENU}


class TestQuemEQuando:
    """'ponto cleonice junlho 2026': gestor consulta outra pessoa e outro mês pelo texto."""

    @pytest.fixture(autouse=True)
    def _db(self, mem_conn, conn_ctx, monkeypatch):
        mem_conn.executescript("""
            INSERT INTO funcionarios (nome) VALUES ('CLEONICE APARECIDA SOUZA'),
                ('MARIA DA SILVA'), ('MARIA JOSE SANTOS'), ('ANA PAULA FERREIRA');
            CREATE TABLE IF NOT EXISTS registros (nome TEXT, data TEXT, entrada TEXT,
                almoco_ida TEXT, almoco_retorno TEXT, saida TEXT, total_horas REAL);
            INSERT INTO registros (nome, data, entrada, almoco_ida, almoco_retorno, saida, total_horas) VALUES
                ('CLEONICE APARECIDA SOUZA', '2026-07-01', '07:00', '11:00', '12:00', '16:00', 8.0),
                ('CLEONICE APARECIDA SOUZA', '2026-08-03', '07:00', '11:00', '12:00', '16:00', 8.0);
        """)
        import chatbot_rh
        monkeypatch.setattr(chatbot_rh, "get_connection", conn_ctx)

    def test_exemplo_do_usuario(self):
        from chatbot_rh import _alvo_da_pergunta
        alvo, meses, empatados = _alvo_da_pergunta("ponto cleonice junlho 2026", "ANA PAULA FERREIRA", "gestor")
        assert alvo == "CLEONICE APARECIDA SOUZA" and not empatados
        assert (7, 2026) in meses and (6, 2026) in meses  # "junlho": junho ou julho

    def test_mes_escrito_certo_e_numerico(self):
        from chatbot_rh import _achar_meses
        assert _achar_meses("ponto de julho de 2026") == [(7, 2026)]
        assert _achar_meses("espelho 07/2026") == [(7, 2026)]
        assert _achar_meses("horas em 2026-08") == [(8, 2026)]
        assert _achar_meses("qual meu saldo de banco de horas?") == []

    def test_nome_ambiguo_nao_escolhe(self):
        from chatbot_rh import _achar_funcionario
        assert _achar_funcionario("ponto da maria")[0] is None
        assert _achar_funcionario("ponto da maria")[1] == ["MARIA DA SILVA", "MARIA JOSE SANTOS"]
        assert _achar_funcionario("ponto da maria jose")[0] == "MARIA JOSE SANTOS"

    def test_funcionario_comum_nao_ve_outra_pessoa(self):
        from chatbot_rh import _alvo_da_pergunta
        assert _alvo_da_pergunta("ponto cleonice julho", "ANA PAULA FERREIRA", "operador")[0] == "ANA PAULA FERREIRA"

    def test_contexto_traz_o_ponto_do_mes_pedido(self):
        from chatbot_rh import _montar_contexto
        ctx = json.loads(_montar_contexto("CLEONICE APARECIDA SOUZA", "gestor", meses_ponto=[(7, 2026)]))
        assert ctx["funcionario"] == "CLEONICE APARECIDA SOUZA"
        regs = ctx["ponto_dos_meses_pedidos"][0]["registros"]
        assert [r["data"] for r in regs] == ["2026-07-01"]


# ─────────────────────────────────────────────────────────────────────────────
# Ocorrências — intenção por regra e ferramenta da API
# ─────────────────────────────────────────────────────────────────────────────

class TestOcorrencias:
    @pytest.fixture
    def conn_oc(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE ocorrencias (
                id INTEGER PRIMARY KEY, nome_funcionario TEXT, data_ocorrencia TEXT,
                tipo TEXT, gravidade TEXT, descricao TEXT, status TEXT DEFAULT 'Ativo');
            INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo, gravidade, descricao, status)
            VALUES ('Ana', '2026-09-01', 'Advertência', 'Média', 'Atraso', 'Ativo');
        """)

        @contextmanager
        def _ctx(*a, **kw):
            yield conn
        return _ctx

    def test_resposta_regra_ocorrencia_lista_registros(self, conn_oc):
        import chatbot_rh
        with patch("chatbot_rh.get_connection", conn_oc):
            resp = chatbot_rh._resposta_regra("ocorrencia", "Ana")
        assert "Advertência" in resp
        assert "ocorrência(s) ativa(s)" in resp

    def test_ferramenta_query_ocorrencias_filtra_por_nome(self, conn_oc):
        import chatbot_rh
        with patch("chatbot_rh.get_connection", conn_oc):
            out = json.loads(chatbot_rh._executar_ferramenta(
                "query_ocorrencias", {"nome": "Ana"}, "Ana", "admin"))
        assert "erro" not in out
        assert out["total"] == 1
