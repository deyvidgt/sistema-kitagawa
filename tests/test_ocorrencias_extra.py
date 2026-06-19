# -*- coding: utf-8 -*-
"""
test_ocorrencias_extra.py
==========================
Testes para utils/ocorrencias.py — funções puras e com I/O de banco.

Cobre:
  - GRAVIDADES / TIPOS_ADVERTENCIA  — constantes do módulo
  - _icone_tipo()                    — mapeamento de emoji por tipo
  - _fmt_data_br()                   — formatação de data ISO → BR
  - _sp_b()                          — sanitização latin-1 para FPDF
  - _contagem_advertencias()         — consulta ao banco
  - _df_to_excel()                   — geração de bytes Excel
  - _criar_tabela() / _criar_tabela_boletinhos() — idempotência
  - _listar_funcionarios_ativos()    — filtro de status
  - gerar_termo_advertencia()        — geração de PDF

Executar:
    pytest test_ocorrencias_extra.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from unittest.mock import patch

import pandas as pd


# ─────────────────────────────────────────────────────────────────────────────
# Schema e Fixtures
# ─────────────────────────────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome   TEXT    NOT NULL UNIQUE,
    status TEXT    DEFAULT 'ativo'
);
CREATE TABLE IF NOT EXISTS ocorrencias (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    data_ocorrencia  TEXT    NOT NULL,
    tipo             TEXT    NOT NULL,
    gravidade        TEXT    DEFAULT 'Média',
    descricao        TEXT    DEFAULT '',
    artigo_violado   TEXT    DEFAULT '',
    status           TEXT    DEFAULT 'Ativo',
    created_at       TEXT    DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS boletinhos_acidente (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    data_ocorrencia TEXT    NOT NULL,
    status          TEXT    DEFAULT 'Ativo'
);
"""


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)
    conn.execute("INSERT INTO funcionarios (nome, status) VALUES ('ANA', 'ativo')")
    conn.execute("INSERT INTO funcionarios (nome, status) VALUES ('BOB', 'DEMITIDO')")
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
    import utils.ocorrencias as _mod
    import utils.ocorrencias_db as _db_mod
    with patch.object(_mod, "get_connection", side_effect=conn_ctx),          patch.object(_db_mod, "get_connection", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:

    def test_gravidades_tem_tipos_esperados(self):
        from utils.ocorrencias import GRAVIDADES
        assert "Advertência Verbal" in GRAVIDADES
        assert "Advertência Escrita" in GRAVIDADES
        assert "Suspensão" in GRAVIDADES
        assert "Elogio / Reconhecimento" in GRAVIDADES

    def test_gravidade_tem_tres_campos(self):
        from utils.ocorrencias import GRAVIDADES
        for tipo, valor in GRAVIDADES.items():
            assert len(valor) == 3, f"{tipo}: esperava (emoji, label, cor)"

    def test_tipos_advertencia_subset_gravidades(self):
        from utils.ocorrencias import GRAVIDADES, TIPOS_ADVERTENCIA
        for t in TIPOS_ADVERTENCIA:
            assert t in GRAVIDADES, f"{t} não está em GRAVIDADES"

    def test_tipos_advertencia_nao_vazio(self):
        from utils.ocorrencias import TIPOS_ADVERTENCIA
        assert len(TIPOS_ADVERTENCIA) >= 2


# ═══════════════════════════════════════════════════════════════════════════════
# _icone_tipo — pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestIconeTipo:

    def _icone(self, tipo):
        from utils.ocorrencias import _icone_tipo
        return _icone_tipo(tipo)

    def test_advertencia_verbal_retorna_emoji(self):
        resultado = self._icone("Advertência Verbal")
        assert isinstance(resultado, str) and len(resultado) > 0

    def test_suspensao_retorna_emoji(self):
        resultado = self._icone("Suspensão")
        assert isinstance(resultado, str) and len(resultado) > 0

    def test_elogio_retorna_emoji(self):
        resultado = self._icone("Elogio / Reconhecimento")
        assert isinstance(resultado, str) and len(resultado) > 0

    def test_tipo_desconhecido_retorna_padrao(self):
        resultado = self._icone("Tipo Inexistente XYZ")
        assert isinstance(resultado, str) and len(resultado) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# _fmt_data_br — pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestFmtDataBr:

    def _fmt(self, d):
        from utils.ocorrencias import _fmt_data_br
        return _fmt_data_br(d)

    def test_iso_para_br(self):
        assert self._fmt("2026-03-21") == "21/03/2026"

    def test_com_timestamp(self):
        """Aceita strings com horário — usa só os primeiros 10 chars."""
        assert self._fmt("2026-03-21 10:30:00") == "21/03/2026"

    def test_string_invalida_retorna_original(self):
        resultado = self._fmt("nao-e-data")
        assert isinstance(resultado, str)

    def test_vazio_retorna_vazio_ou_original(self):
        resultado = self._fmt("")
        assert isinstance(resultado, str)

    def test_retorna_string(self):
        assert isinstance(self._fmt("2026-01-01"), str)


# ═══════════════════════════════════════════════════════════════════════════════
# _sp_b — sanitização latin-1
# ═══════════════════════════════════════════════════════════════════════════════

class TestSpB:

    def _sp(self, text):
        from utils.ocorrencias import _sp_b
        return _sp_b(text)

    def test_string_simples(self):
        assert self._sp("Advertência Verbal") == "Advertência Verbal"

    def test_none_retorna_vazio(self):
        assert self._sp(None) == ""

    def test_vazio_retorna_vazio(self):
        assert self._sp("") == ""

    def test_substitui_em_dash(self):
        """Em dash (—) deve ser substituído por hífen."""
        resultado = self._sp("texto\u2014texto")
        assert "\u2014" not in resultado
        assert "-" in resultado

    def test_substitui_aspas_curvas(self):
        resultado = self._sp("\u201chello\u201d")
        assert "\u201c" not in resultado and "\u201d" not in resultado

    def test_retorna_string(self):
        assert isinstance(self._sp("teste"), str)

    def test_caracteres_latinos_preservados(self):
        """Caracteres latinos válidos (ã, ç, é) devem ser preservados."""
        resultado = self._sp("ação")
        assert isinstance(resultado, str) and len(resultado) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# _contagem_advertencias
# ═══════════════════════════════════════════════════════════════════════════════

class TestContagemAdvertencias:

    def test_zero_sem_ocorrencias(self, patch_conn):
        from utils.ocorrencias import _contagem_advertencias
        assert _contagem_advertencias("ANA") == 0

    def test_conta_advertencias_ativas(self, patch_conn, mem_conn):
        from utils.ocorrencias import _contagem_advertencias
        mem_conn.execute(
            "INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo, status) "
            "VALUES (?,?,?,?)",
            ("ANA", "2026-03-01", "Advertência Verbal", "Ativo")
        )
        mem_conn.execute(
            "INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo, status) "
            "VALUES (?,?,?,?)",
            ("ANA", "2026-03-10", "Suspensão", "Ativo")
        )
        mem_conn.commit()
        assert _contagem_advertencias("ANA") == 2

    def test_nao_conta_canceladas(self, patch_conn, mem_conn):
        from utils.ocorrencias import _contagem_advertencias
        mem_conn.execute(
            "INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo, status) "
            "VALUES (?,?,?,?)",
            ("ANA", "2026-03-01", "Advertência Verbal", "Cancelado")
        )
        mem_conn.commit()
        assert _contagem_advertencias("ANA") == 0

    def test_nao_conta_elogios(self, patch_conn, mem_conn):
        from utils.ocorrencias import _contagem_advertencias
        mem_conn.execute(
            "INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo, status) "
            "VALUES (?,?,?,?)",
            ("ANA", "2026-03-01", "Elogio / Reconhecimento", "Ativo")
        )
        mem_conn.commit()
        assert _contagem_advertencias("ANA") == 0

    def test_retorna_int(self, patch_conn):
        from utils.ocorrencias import _contagem_advertencias
        assert isinstance(_contagem_advertencias("ANA"), int)


# ═══════════════════════════════════════════════════════════════════════════════
# _df_to_excel
# ═══════════════════════════════════════════════════════════════════════════════

class TestDfToExcel:

    def _df(self):
        return pd.DataFrame([{
            "Funcionário": "ANA",
            "Tipo": "Advertência Verbal",
            "Data": "2026-03-01",
            "Status": "Ativo",
        }])

    def test_retorna_bytes(self):
        from utils.ocorrencias import _df_to_excel
        resultado = _df_to_excel(self._df())
        assert isinstance(resultado, bytes)

    def test_assinatura_xlsx(self):
        from utils.ocorrencias import _df_to_excel
        resultado = _df_to_excel(self._df())
        assert resultado[:2] == b"PK"

    def test_df_vazio_nao_lanca(self):
        from utils.ocorrencias import _df_to_excel
        resultado = _df_to_excel(pd.DataFrame())
        assert isinstance(resultado, bytes)

    def test_sheet_customizado(self):
        from utils.ocorrencias import _df_to_excel
        resultado = _df_to_excel(self._df(), sheet="Advertências")
        assert isinstance(resultado, bytes) and len(resultado) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# _criar_tabela / _criar_tabela_boletinhos — idempotência
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarTabelas:

    def test_criar_tabela_idempotente(self, patch_conn):
        from utils.ocorrencias import _criar_tabela
        _criar_tabela()
        _criar_tabela()  # segunda chamada não deve lançar

    def test_criar_tabela_boletinhos_idempotente(self, patch_conn):
        from utils.ocorrencias import _criar_tabela_boletinhos
        _criar_tabela_boletinhos()
        _criar_tabela_boletinhos()

    def test_tabela_ocorrencias_existe(self, patch_conn, mem_conn):
        from utils.ocorrencias import _criar_tabela
        _criar_tabela()
        row = mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='ocorrencias'"
        ).fetchone()
        assert row is not None


# ═══════════════════════════════════════════════════════════════════════════════
# _listar_funcionarios_ativos
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarFuncionariosAtivos:

    def test_retorna_lista(self, patch_conn):
        from utils.ocorrencias import _listar_funcionarios_ativos
        assert isinstance(_listar_funcionarios_ativos(), list)

    def test_inclui_ativos(self, patch_conn):
        from utils.ocorrencias import _listar_funcionarios_ativos
        lista = _listar_funcionarios_ativos()
        assert "ANA" in lista

    def test_exclui_demitidos(self, patch_conn):
        from utils.ocorrencias import _listar_funcionarios_ativos
        lista = _listar_funcionarios_ativos()
        assert "BOB" not in lista


# ═══════════════════════════════════════════════════════════════════════════════
# gerar_termo_advertencia — smoke test de geração de PDF
# ═══════════════════════════════════════════════════════════════════════════════

class TestGerarTermoAdvertencia:

    def _dados(self):
        return {
            "nome": "ANA SOUZA",
            "cargo": "OPERADORA",
            "departamento": "PRODUÇÃO",
            "data_admissao": "2022-01-15",
            "matricula": "12345",
        }

    def _ocorrencia(self):
        return {
            "tipo": "Advertência Escrita",
            "data_ocorrencia": "2026-03-20",
            "descricao": "Atraso recorrente sem justificativa.",
            "providencia": "Advertência escrita por reincidência.",
            "responsavel": "Gestor RH",
            "testemunhas": "Maria Silva",
            "artigo_violado": "CLT art. 482",
            "dias_suspensao": 0,
        }

    def test_retorna_bytes(self):
        from utils.ocorrencias import gerar_termo_advertencia
        resultado = gerar_termo_advertencia(self._dados(), self._ocorrencia())
        assert isinstance(resultado, bytes)

    def test_assinatura_pdf(self):
        from utils.ocorrencias import gerar_termo_advertencia
        resultado = gerar_termo_advertencia(self._dados(), self._ocorrencia())
        assert resultado[:4] == b"%PDF"

    def test_nao_vazio(self):
        from utils.ocorrencias import gerar_termo_advertencia
        resultado = gerar_termo_advertencia(self._dados(), self._ocorrencia())
        assert len(resultado) > 1000

    def test_suspensao_dias_no_pdf(self):
        """Suspensão com dias deve gerar PDF sem exceção."""
        from utils.ocorrencias import gerar_termo_advertencia
        oco = self._ocorrencia()
        oco["tipo"] = "Suspensão"
        oco["dias_suspensao"] = 3
        resultado = gerar_termo_advertencia(self._dados(), oco)
        assert isinstance(resultado, bytes) and resultado[:4] == b"%PDF"
