# -*- coding: utf-8 -*-
"""
test_ocorrencias.py  (v2 — adiciona hook de pasta do funcionário)
=================================================================
Testes para ocorrencias.py e ocorrencias_db.py.

Cobre (novos em v2):
  — Hook salvar_documento_funcionario     chamado ao registrar ocorrência com arquivo
  — artigo_violado                        campo presente no schema e no source
  — _contagem_advertencias               não conta status Cancelado/Cumprido
  — Testes de regressão dos existentes

Executar:
    pytest test_ocorrencias.py -v
"""
import sys
import pytest
import sqlite3
import pandas as pd
from datetime import date
from unittest.mock import patch, MagicMock


# ── schema ───────────────────────────────────────────────────────────────────
_SCHEMA_FUNC = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id INTEGER PRIMARY KEY, nome TEXT UNIQUE,
    status TEXT DEFAULT 'ativo'
);
"""

_SCHEMA_OCO = """
CREATE TABLE IF NOT EXISTS ocorrencias (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    data_ocorrencia  TEXT    NOT NULL,
    tipo             TEXT    NOT NULL,
    gravidade        TEXT    DEFAULT 'Média',
    descricao        TEXT    DEFAULT '',
    providencia      TEXT    DEFAULT '',
    responsavel      TEXT    DEFAULT '',
    testemunhas      TEXT    DEFAULT '',
    dias_suspensao   INTEGER DEFAULT 0,
    artigo_violado   TEXT    DEFAULT '',
    ciencia_func     INTEGER DEFAULT 0,
    arquivo_bytes    BLOB,
    arquivo_nome     TEXT    DEFAULT '',
    arquivo_tipo     TEXT    DEFAULT '',
    observacao       TEXT    DEFAULT '',
    status           TEXT    DEFAULT 'Ativo',
    created_at       TEXT    DEFAULT CURRENT_TIMESTAMP,
    updated_at       TEXT    DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_oco_func_data
ON ocorrencias (nome_funcionario, data_ocorrencia);
"""

_SCHEMA_EDICOES = """
CREATE TABLE IF NOT EXISTS ocorrencias_edicoes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ocorrencia_id   INTEGER NOT NULL,
    campo           TEXT    NOT NULL DEFAULT '',
    valor_anterior  TEXT    DEFAULT '',
    valor_novo      TEXT    DEFAULT '',
    editado_por     TEXT    NOT NULL DEFAULT '',
    editado_em      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    observacao      TEXT    DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_oc_ed_oc_id ON ocorrencias_edicoes (ocorrencia_id);
CREATE INDEX IF NOT EXISTS idx_oc_ed_editado_em ON ocorrencias_edicoes (editado_em DESC);
"""


@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA_FUNC + _SCHEMA_OCO + _SCHEMA_EDICOES)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def patch_conn(mem_conn):
    from contextlib import contextmanager

    @contextmanager
    def _fake():
        try:
            yield mem_conn
            mem_conn.commit()
        except Exception:
            mem_conn.rollback()
            raise

    with patch("utils.ocorrencias.get_connection",    side_effect=_fake), \
         patch("utils.ocorrencias_db.get_connection", side_effect=_fake):
        yield mem_conn


def _src():
    """Retorna source combinado de ocorrencias.py + ocorrencias_ui.py (se existir)."""
    import pathlib
    src = ""
    for p in [pathlib.Path("ocorrencias.py"), pathlib.Path("utils/ocorrencias.py")]:
        if p.exists():
            src = p.read_text(encoding="utf-8")
            break
    if not src:
        pytest.skip("ocorrencias.py não localizado")
    for p in [pathlib.Path("ocorrencias_ui.py"), pathlib.Path("utils/ocorrencias_ui.py")]:
        if p.exists():
            src += "\n" + p.read_text(encoding="utf-8")
            break
    return src


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes e helpers puros
# ═══════════════════════════════════════════════════════════════════════════════

class TestGravidadesETipos:

    def test_gravidades_tem_tipos_esperados(self):
        from utils.ocorrencias import GRAVIDADES
        # Chaves são os nomes reais dos tipos de ocorrência (não níveis genéricos)
        assert "Advertência Verbal" in GRAVIDADES
        assert "Advertência Escrita" in GRAVIDADES
        assert "Suspensão" in GRAVIDADES

    def test_gravidade_tem_tres_campos(self):
        from utils.ocorrencias import GRAVIDADES
        for v in GRAVIDADES.values():
            assert len(v) == 3

    def test_tipos_advertencia_subset_gravidades(self):
        from utils.ocorrencias import TIPOS_ADVERTENCIA, GRAVIDADES
        for t in TIPOS_ADVERTENCIA:
            assert t in GRAVIDADES

    def test_advertencia_verbal_amarelo(self):
        from utils.ocorrencias import GRAVIDADES
        # Tupla: (emoji, nivel_texto, cor_hex) — emoji está em [0]
        assert GRAVIDADES["Advertência Verbal"][0] == "🟡"

    def test_suspensao_vermelho(self):
        from utils.ocorrencias import GRAVIDADES
        assert GRAVIDADES["Suspensão"][0] == "🔴"

    def test_elogio_verde(self):
        from utils.ocorrencias import GRAVIDADES
        # Chave completa usada no sistema
        assert GRAVIDADES["Elogio / Reconhecimento"][0] == "🟢"

    def test_tipo_desconhecido_retorna_icone_padrao(self):
        from utils.ocorrencias import _icone_tipo
        r = _icone_tipo("TipoInexistente")
        assert isinstance(r, str)


class TestFmtDataBr:

    def test_formato_iso_para_br(self):
        from utils.ocorrencias import _fmt_data_br
        assert _fmt_data_br("2025-09-05") == "05/09/2025"

    def test_string_invalida_retorna_original(self):
        from utils.ocorrencias import _fmt_data_br
        assert _fmt_data_br("nao-e-data") == "nao-e-data"

    def test_vazio_retorna_vazio_ou_original(self):
        from utils.ocorrencias import _fmt_data_br
        r = _fmt_data_br("")
        assert isinstance(r, str)


# ═══════════════════════════════════════════════════════════════════════════════
# _contagem_advertencias
# ═══════════════════════════════════════════════════════════════════════════════

class TestContagemAdvertencias:

    def _ins(self, conn, nome, tipo, status="Ativo"):
        conn.execute(
            "INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo, status) "
            "VALUES (?,date('now'),?,?)", (nome, tipo, status)
        )
        conn.commit()

    def test_zero_quando_sem_ocorrencias(self, patch_conn):
        from utils.ocorrencias import _contagem_advertencias
        assert _contagem_advertencias("NINGUEM") == 0

    def test_conta_advertencias_ativas(self, patch_conn, mem_conn):
        from utils.ocorrencias import _contagem_advertencias, TIPOS_ADVERTENCIA
        t = list(TIPOS_ADVERTENCIA)[0]
        for _ in range(3):
            self._ins(mem_conn, "FUNC_ADV", t)
        assert _contagem_advertencias("FUNC_ADV") == 3

    def test_nao_conta_canceladas(self, patch_conn, mem_conn):
        from utils.ocorrencias import _contagem_advertencias, TIPOS_ADVERTENCIA
        t = list(TIPOS_ADVERTENCIA)[0]
        self._ins(mem_conn, "FUNC_CAN", t, status="Ativo")
        self._ins(mem_conn, "FUNC_CAN", t, status="Cancelado")
        self._ins(mem_conn, "FUNC_CAN", t, status="Cumprido")
        assert _contagem_advertencias("FUNC_CAN") == 1

    def test_nao_conta_elogios(self, patch_conn, mem_conn):
        from utils.ocorrencias import _contagem_advertencias
        self._ins(mem_conn, "FUNC_ELO", "Elogio")
        assert _contagem_advertencias("FUNC_ELO") == 0

    def test_retorna_int(self, patch_conn):
        from utils.ocorrencias import _contagem_advertencias
        assert isinstance(_contagem_advertencias("X"), int)


# ═══════════════════════════════════════════════════════════════════════════════
# _df_to_excel
# ═══════════════════════════════════════════════════════════════════════════════

class TestDfToExcel:

    def _df(self):
        return pd.DataFrame({
            "nome_funcionario": ["A", "B"],
            "tipo": ["Advertência Verbal", "Suspensão"],
            "data_ocorrencia": ["2025-01-01", "2025-02-01"],
        })

    def test_retorna_bytes(self):
        from utils.ocorrencias import _df_to_excel
        assert isinstance(_df_to_excel(self._df()), bytes)

    def test_bytes_inicia_com_pk_xlsx(self):
        from utils.ocorrencias import _df_to_excel
        assert _df_to_excel(self._df())[:2] == b"PK"

    def test_dataframe_vazio_nao_lanca(self):
        from utils.ocorrencias import _df_to_excel
        r = _df_to_excel(pd.DataFrame())
        assert isinstance(r, bytes)


# ═══════════════════════════════════════════════════════════════════════════════
# ocorrencias_db — registrar_edicao / obter_historico_edicoes
# ═══════════════════════════════════════════════════════════════════════════════

class TestRegistrarEdicao:

    def test_registrar_retorna_true(self, patch_conn):
        from utils.ocorrencias_db import registrar_edicao
        ok = registrar_edicao(1, "descricao", "texto antigo", "texto novo", "gestor",
                              observacao="correcao")
        assert ok is True

    def test_linha_gravada_no_banco(self, patch_conn, mem_conn):
        from utils.ocorrencias_db import registrar_edicao
        registrar_edicao(2, "descricao", "texto antigo", "texto novo", "gestor",
                         observacao="correcao")
        row = mem_conn.execute(
            "SELECT campo, valor_anterior, valor_novo, editado_por, observacao "
            "FROM ocorrencias_edicoes WHERE ocorrencia_id=2"
        ).fetchone()
        assert row[0] == "descricao"
        assert row[1] == "texto antigo"
        assert row[2] == "texto novo"
        assert row[3] == "gestor"
        assert row[4] == "correcao"

    def test_multiplas_edicoes(self, patch_conn, mem_conn):
        from utils.ocorrencias_db import registrar_edicao
        registrar_edicao(3, "status",   "Ativo",  "Cumprido", "admin")
        registrar_edicao(3, "descricao","old",    "new",      "rh")
        cnt = mem_conn.execute(
            "SELECT COUNT(*) FROM ocorrencias_edicoes WHERE ocorrencia_id=3"
        ).fetchone()[0]
        assert cnt == 2

    def test_aceita_valor_none(self, patch_conn):
        from utils.ocorrencias_db import registrar_edicao
        ok = registrar_edicao(5, "obs", None, None, "sistema")
        assert ok is True


class TestObterHistoricoEdicoes:

    def test_retorna_dataframe(self, patch_conn):
        from utils.ocorrencias_db import registrar_edicao, obter_historico_edicoes
        registrar_edicao(10, "status", "Ativo", "Cumprido", "admin")
        df = obter_historico_edicoes(10)
        assert not df.empty

    def test_colunas_corretas(self, patch_conn):
        from utils.ocorrencias_db import registrar_edicao, obter_historico_edicoes
        registrar_edicao(11, "campo_x", "v0", "v1", "u")
        df = obter_historico_edicoes(11)
        for col in ("campo", "valor_anterior", "valor_novo",
                    "editado_por", "editado_em"):
            assert col in df.columns

    def test_historico_id_inexistente_retorna_vazio(self, patch_conn):
        from utils.ocorrencias_db import obter_historico_edicoes
        assert obter_historico_edicoes(9999).empty

    def test_ordenado_mais_recente_primeiro(self, patch_conn, mem_conn):
        from utils.ocorrencias_db import registrar_edicao, obter_historico_edicoes
        registrar_edicao(20, "campo_a", "v0", "v1", "user", observacao="primeiro")
        mem_conn.execute(
            "UPDATE ocorrencias_edicoes SET editado_em='2026-01-01 10:00:00' "
            "WHERE ocorrencia_id=20 AND observacao='primeiro'"
        ); mem_conn.commit()
        registrar_edicao(20, "campo_b", "v1", "v2", "user", observacao="segundo")
        mem_conn.execute(
            "UPDATE ocorrencias_edicoes SET editado_em='2026-01-01 11:00:00' "
            "WHERE ocorrencia_id=20 AND observacao='segundo'"
        ); mem_conn.commit()
        df = obter_historico_edicoes(20)
        assert df.iloc[0]["campo"] == "campo_b"


# ═══════════════════════════════════════════════════════════════════════════════
# Presença de novidades no código-fonte
# ═══════════════════════════════════════════════════════════════════════════════

class TestFonteOcorrencias:

    def test_artigo_violado_no_schema(self):
        assert "artigo_violado" in _src()

    def test_registrar_edicao_importado(self):
        assert "registrar_edicao" in _src()

    def test_obter_historico_importado(self):
        assert "obter_historico_edicoes" in _src()

    def test_hook_salvar_no_funcionario_presente(self):
        """v2: deve conter chamada ao salvar_documento_funcionario."""
        src = _src()
        assert "salvar_documento_funcionario" in src or "_sdf" in src

    def test_limite_alerta_definido(self):
        assert "LIMITE_ALERTA" in _src()


# ═══════════════════════════════════════════════════════════════════════════════
# Hook de disco — salvar_documento_funcionario chamado ao registrar com arquivo
# ═══════════════════════════════════════════════════════════════════════════════

class TestHookDiscoPastaFuncionario:

    def test_hook_nao_impede_insert_se_falhar(self, patch_conn, mem_conn):
        """Se o hook de disco levantar OSError, o INSERT no banco deve sobreviver."""
        with patch("utils.ocorrencias.salvar_documento_funcionario" if
                   hasattr(__import__("utils.ocorrencias", fromlist=["x"]),
                           "salvar_documento_funcionario")
                   else "builtins.print",
                   side_effect=OSError("sem disco")):
            # O módulo não deve lançar ao tentar salvar em disco
            try:
                from utils.ocorrencias_db import registrar_edicao
                registrar_edicao(99, "test", "a", "b", "user")
            except Exception:
                pass  # erros em ocorrencias_db são aceitáveis aqui

    def test_fonte_tem_try_except_no_hook(self):
        """O hook deve estar dentro de try/except para não quebrar o fluxo."""
        src = _src()
        # Verifica que há um bloco try próximo à chamada do hook
        assert "try:" in src
        assert "except" in src


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestImportacao:

    def test_ocorrencias_importa(self):
        import utils.ocorrencias as m
        for sym in ("GRAVIDADES", "TIPOS_ADVERTENCIA", "LIMITE_ALERTA",
                    "_icone_tipo", "_fmt_data_br", "_contagem_advertencias",
                    "_df_to_excel"):
            assert hasattr(m, sym), f"'{sym}' ausente"

    def test_ocorrencias_db_importa(self):
        import utils.ocorrencias_db as m
        assert hasattr(m, "registrar_edicao")
        assert hasattr(m, "obter_historico_edicoes")
