# -*- coding: utf-8 -*-
"""
test_feriados_extra.py
=======================
Testes para utils/feriados.py — funções puras e de integração com banco.

Cobre:
  - validar_descricao()           — regras de validação de string
  - buscar_feriados_api()         — mock de requests
  - verificar_feriados_existentes() — consulta ao banco
  - gerar_preview_feriados()      — transformação de dados da API

Executar:
    pytest test_feriados_extra.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from unittest.mock import patch, MagicMock


_SCHEMA = """
CREATE TABLE IF NOT EXISTS feriados (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    data      TEXT    NOT NULL UNIQUE,
    descricao TEXT    NOT NULL,
    tipo      TEXT    DEFAULT 'Nacional'
);
"""


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


@pytest.fixture
def patch_conn(conn_ctx):
    import utils.feriados as _mod
    with patch.object(_mod, "get_connection", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# validar_descricao — pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarDescricao:

    def _v(self, desc):
        from abas.feriados import validar_descricao
        return validar_descricao(desc)

    def test_descricao_valida(self):
        ok, msg = self._v("Tiradentes")
        assert ok is True and msg == ""

    def test_none_invalido(self):
        ok, msg = self._v(None)
        assert ok is False and len(msg) > 0

    def test_vazio_invalido(self):
        ok, msg = self._v("")
        assert ok is False

    def test_so_espacos_invalido(self):
        ok, msg = self._v("   ")
        assert ok is False

    def test_muito_curto_invalido(self):
        ok, msg = self._v("AB")
        assert ok is False
        assert "3" in msg or "mínimo" in msg.lower() or len(msg) > 0

    def test_muito_longo_invalido(self):
        ok, msg = self._v("X" * 201)
        assert ok is False
        assert "200" in msg or "longo" in msg.lower() or len(msg) > 0

    def test_exatamente_3_chars_valido(self):
        ok, _ = self._v("Dia")
        assert ok is True

    def test_exatamente_200_chars_valido(self):
        ok, _ = self._v("A" * 200)
        assert ok is True

    def test_retorna_tupla_bool_str(self):
        resultado = self._v("Natal")
        assert isinstance(resultado, tuple) and len(resultado) == 2
        assert isinstance(resultado[0], bool)
        assert isinstance(resultado[1], str)

    def test_descricao_com_acentos_valida(self):
        ok, _ = self._v("Proclamação da República")
        assert ok is True


# ═══════════════════════════════════════════════════════════════════════════════
# buscar_feriados_api — mock de requests
# ═══════════════════════════════════════════════════════════════════════════════

class TestBuscarFeriadosApi:

    def _mock_requests(self, status=200, json_data=None):
        """Cria mock de requests.get com resposta configurável."""
        mock_resp = MagicMock()
        mock_resp.status_code = status
        mock_resp.json.return_value = json_data or [
            {"date": "2026-01-01", "localName": "Confraternização Universal"},
            {"date": "2026-04-21", "localName": "Tiradentes"},
        ]
        return mock_resp

    def test_sucesso_retorna_lista(self):
        from feriados import buscar_feriados_api
        with patch("feriados.requests") as mock_req:
            mock_req.get.return_value = self._mock_requests()
            ok, feriados, erro = buscar_feriados_api(2026)
        assert ok is True
        assert isinstance(feriados, list)
        assert len(feriados) == 2
        assert erro == ""

    def test_status_404_retorna_false(self):
        from feriados import buscar_feriados_api
        with patch("feriados.requests") as mock_req:
            mock_req.get.return_value = self._mock_requests(status=404)
            ok, feriados, erro = buscar_feriados_api(2026)
        assert ok is False
        assert feriados == []
        assert len(erro) > 0

    def test_status_500_retorna_false(self):
        from feriados import buscar_feriados_api
        with patch("feriados.requests") as mock_req:
            mock_req.get.return_value = self._mock_requests(status=500)
            ok, _, erro = buscar_feriados_api(2026)
        assert ok is False

    def test_timeout_retorna_false(self):
        from feriados import buscar_feriados_api
        with patch("feriados.requests") as mock_req:
            mock_req.Timeout = Exception
            mock_req.get.side_effect = mock_req.Timeout("timeout")
            ok, feriados, erro = buscar_feriados_api(2026)
        assert ok is False
        assert feriados == []

    def test_requests_nao_instalado(self):
        from feriados import buscar_feriados_api
        with patch("utils.feriados._REQUESTS_OK", False), \
             patch("utils.feriados.requests", None):
            ok, feriados, erro = buscar_feriados_api(2026)
        assert ok is False
        assert feriados == []

    def test_retorna_tupla_tres_elementos(self):
        from feriados import buscar_feriados_api
        with patch("feriados.requests") as mock_req:
            mock_req.get.return_value = self._mock_requests()
            resultado = buscar_feriados_api(2026)
        assert isinstance(resultado, tuple) and len(resultado) == 3

    def test_resposta_invalida_nao_lista(self):
        from feriados import buscar_feriados_api
        with patch("feriados.requests") as mock_req:
            mock_req.get.return_value = self._mock_requests(json_data={"error": "invalid"})
            ok, feriados, _ = buscar_feriados_api(2026)
        assert ok is False


# ═══════════════════════════════════════════════════════════════════════════════
# verificar_feriados_existentes
# ═══════════════════════════════════════════════════════════════════════════════

class TestVerificarFeriadosExistentes:

    def test_sem_feriados_retorna_false_zero(self, patch_conn):
        from abas.feriados import verificar_feriados_existentes
        existe, qtd = verificar_feriados_existentes(2026)
        assert existe is False
        assert qtd == 0

    def test_com_feriados_retorna_true_e_quantidade(self, patch_conn, mem_conn):
        from abas.feriados import verificar_feriados_existentes
        mem_conn.execute(
            "INSERT INTO feriados (data, descricao) VALUES (?,?)",
            ("2026-01-01", "Ano Novo")
        )
        mem_conn.execute(
            "INSERT INTO feriados (data, descricao) VALUES (?,?)",
            ("2026-04-21", "Tiradentes")
        )
        mem_conn.commit()
        existe, qtd = verificar_feriados_existentes(2026)
        assert existe is True
        assert qtd == 2

    def test_nao_conta_feriados_de_outro_ano(self, patch_conn, mem_conn):
        from abas.feriados import verificar_feriados_existentes
        mem_conn.execute(
            "INSERT INTO feriados (data, descricao) VALUES (?,?)",
            ("2025-01-01", "Ano Novo 2025")
        )
        mem_conn.commit()
        existe, qtd = verificar_feriados_existentes(2026)
        assert existe is False
        assert qtd == 0

    def test_retorna_tupla(self, patch_conn):
        from abas.feriados import verificar_feriados_existentes
        resultado = verificar_feriados_existentes(2026)
        assert isinstance(resultado, tuple) and len(resultado) == 2


# ═══════════════════════════════════════════════════════════════════════════════
# gerar_preview_feriados
# ═══════════════════════════════════════════════════════════════════════════════

class TestGerarPreviewFeriados:

    def _mock_api_ok(self, feriados=None):
        dados = feriados or [
            {"date": "2026-01-01", "localName": "Confraternização Universal"},
            {"date": "2026-04-21", "localName": "Tiradentes"},
        ]
        return (True, dados, "")

    def test_retorna_lista(self):
        from feriados import gerar_preview_feriados
        with patch("feriados.buscar_feriados_api", return_value=self._mock_api_ok()):
            resultado = gerar_preview_feriados(2026)
        assert isinstance(resultado, list)

    def test_api_falha_retorna_lista_vazia(self):
        from feriados import gerar_preview_feriados
        with patch("feriados.buscar_feriados_api", return_value=(False, [], "Erro")):
            resultado = gerar_preview_feriados(2026)
        assert resultado == []

    def test_cada_item_tem_data_e_descricao(self):
        from feriados import gerar_preview_feriados
        with patch("feriados.buscar_feriados_api", return_value=self._mock_api_ok()):
            resultado = gerar_preview_feriados(2026)
        for item in resultado:
            assert "data" in item
            assert "descricao" in item

    def test_data_formatada_br(self):
        """Data deve estar em formato dd/mm/yyyy."""
        from feriados import gerar_preview_feriados
        with patch("feriados.buscar_feriados_api", return_value=self._mock_api_ok()):
            resultado = gerar_preview_feriados(2026)
        if resultado:
            data = resultado[0]["data"]
            partes = data.split("/")
            assert len(partes) == 3
            assert len(partes[0]) == 2  # dia
            assert len(partes[2]) == 4  # ano

    def test_quantidade_itens_igual_api(self):
        from feriados import gerar_preview_feriados
        dados_api = [
            {"date": "2026-01-01", "localName": "Ano Novo"},
            {"date": "2026-04-21", "localName": "Tiradentes"},
            {"date": "2026-09-07", "localName": "Independência"},
        ]
        with patch("feriados.buscar_feriados_api", return_value=(True, dados_api, "")):
            resultado = gerar_preview_feriados(2026)
        assert len(resultado) == 3


class TestIbge:
    """O IBGE não envia o certificado intermediário: a chamada usa a cadeia de abas/ibge_cadeia.pem."""

    def test_municipios_usa_cadeia_do_ibge(self):
        import os
        from abas import feriados as F
        resp = MagicMock(status_code=200)
        resp.json.return_value = [{"id": 2, "nome": "B"}, {"id": 1, "nome": "A"}]
        with patch.object(F.requests, "get", return_value=resp) as get:
            assert F._buscar_municipios_ibge("sp") == [{"id": 1, "nome": "A"}, {"id": 2, "nome": "B"}]
        verify = get.call_args.kwargs["verify"]
        assert verify.endswith("ibge_cadeia.pem") and os.path.exists(verify)

    def test_busca_inclui_feriado_estadual(self):
        from abas import feriados as F
        with patch.object(F, "_REQUESTS_OK", False):
            ok, lista, _ = F._buscar_feriados_municipais_ibge(3550308, "São Paulo", 2026, "SP")
        assert ok
        assert any("Constitucionalista" in f["descricao"] for f in lista)
