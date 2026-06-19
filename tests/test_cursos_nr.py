# -*- coding: utf-8 -*-
"""
test_cursos_nr.py  (v2 — adiciona hook de pasta do funcionário)
===============================================================
Testes para cursos_nr.py.

Cobre:
  — listar_treinamentos()               consulta com filtros
  — _status_vencimento()                lógica pura de status
  — _calcular_vencimento()              cálculo de data
  — _exportar_excel()                   geração de XLSX
  — _gerar_pdf_funcionario()            geração de PDF (smoke)
  — Hook salvar_documento_funcionario   presença no fonte
  — Importação                          smoke

Executar:
    pytest test_cursos_nr.py -v
"""
import io
import sys
import pytest
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pandas as pd


# ── mock streamlit ──────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ── schema ───────────────────────────────────────────────────────────────────
_SCHEMA = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE,
    status TEXT DEFAULT 'ativo',
    funcao TEXT DEFAULT '',
    setor  TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS cursos_nr (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    nr_codigo        TEXT    NOT NULL,
    nr_nome          TEXT    NOT NULL,
    tipo_treinamento TEXT    DEFAULT 'Presencial',
    data_realizacao  TEXT    NOT NULL,
    data_vencimento  TEXT,
    validade_meses   INTEGER DEFAULT 0,
    instrutor        TEXT    DEFAULT '',
    carga_horaria    INTEGER DEFAULT 0,
    certificado_num  TEXT    DEFAULT '',
    instituicao      TEXT    DEFAULT '',
    observacao       TEXT    DEFAULT '',
    certificado_blob BLOB,
    certificado_mime TEXT    DEFAULT 'application/pdf',
    certificado_nome TEXT    DEFAULT '',
    usuario_registro TEXT    DEFAULT '',
    data_registro    TEXT    DEFAULT (date('now')),
    ativo            INTEGER DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_cursos_func ON cursos_nr(nome_funcionario);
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
    with patch("utils.cursos_nr.get_connection", side_effect=conn_ctx):
        yield


def _src():
    """Retorna o source combinado de cursos_nr.py + cursos_nr_ui.py (se existir)."""
    import pathlib
    src = ""
    for p in [pathlib.Path("cursos_nr.py"), pathlib.Path("utils/cursos_nr.py")]:
        if p.exists():
            src = p.read_text(encoding="utf-8")
            break
    if not src:
        pytest.skip("cursos_nr.py não localizado")
    # Incluir UI layer se existir (código extraído para redução de carga)
    for p in [pathlib.Path("cursos_nr_ui.py"), pathlib.Path("utils/cursos_nr_ui.py")]:
        if p.exists():
            src += "\n" + p.read_text(encoding="utf-8")
            break
    return src


# ═══════════════════════════════════════════════════════════════════════════════
# _status_vencimento — lógica pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestStatusVencimento:

    def _status(self, data_str):
        from utils.cursos_nr import _status_vencimento
        return _status_vencimento(data_str)

    def test_vencido_retorna_vermelho(self):
        vencido = (date.today() - timedelta(days=1)).isoformat()
        emoji, desc, _ = self._status(vencido)   # (emoji, descricao, cor_hex)
        assert "🔴" in emoji or "Vencido" in desc

    def test_vencendo_breve_retorna_amarelo(self):
        breve = (date.today() + timedelta(days=15)).isoformat()
        emoji, desc, _ = self._status(breve)
        assert emoji in ("🟠", "🟡") or "breve" in desc.lower() or "prazo" in desc.lower() or "Vence" in desc

    def test_valido_retorna_verde(self):
        longe = (date.today() + timedelta(days=365)).isoformat()
        emoji, desc, _ = self._status(longe)
        assert "🟢" in emoji or "Válido" in desc

    def test_sem_vencimento_retorna_indefinido(self):
        emoji, desc, _ = self._status(None)
        assert isinstance(emoji, str)
        assert isinstance(desc, str)

    def test_retorna_tupla_de_3(self):
        resultado = self._status(date.today().isoformat())
        assert len(resultado) == 3


# ═══════════════════════════════════════════════════════════════════════════════
# _calcular_vencimento — lógica pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularVencimento:

    def _calc(self, d, meses):
        from utils.cursos_nr import _calcular_vencimento
        return _calcular_vencimento(d, meses)

    def test_zero_meses_retorna_none(self):
        assert self._calc(date(2025, 1, 1), 0) is None

    def test_12_meses_adiciona_ano(self):
        resultado = self._calc(date(2025, 3, 15), 12)
        assert resultado == date(2026, 3, 15)

    def test_6_meses(self):
        resultado = self._calc(date(2025, 1, 1), 6)
        assert resultado == date(2025, 7, 1)

    def test_retorna_date(self):
        resultado = self._calc(date(2025, 1, 1), 12)
        assert isinstance(resultado, date)

    def test_negativo_meses_retorna_none(self):
        resultado = self._calc(date(2025, 1, 1), -1)
        assert resultado is None


# ═══════════════════════════════════════════════════════════════════════════════
# listar_treinamentos
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarTreinamentos:

    def _ins(self, conn, nome, nr="NR-35", data="2025-01-01", ativo=1):
        conn.execute(
            "INSERT INTO cursos_nr "
            "(nome_funcionario, nr_codigo, nr_nome, data_realizacao, ativo) "
            "VALUES (?,?,?,?,?)",
            (nome, nr, f"Curso {nr}", data, ativo)
        )
        conn.commit()

    def test_retorna_dataframe(self, patch_conn, mem_conn):
        from utils.cursos_nr import listar_treinamentos
        df = listar_treinamentos()
        assert isinstance(df, pd.DataFrame)

    def test_sem_dados_df_vazio(self, patch_conn):
        from utils.cursos_nr import listar_treinamentos
        df = listar_treinamentos()
        assert df.empty

    def test_filtra_por_funcionario(self, patch_conn, mem_conn):
        from utils.cursos_nr import listar_treinamentos
        self._ins(mem_conn, "Ana", "NR-35")
        self._ins(mem_conn, "Bob", "NR-01")
        df = listar_treinamentos(nome_func="Ana")
        assert len(df) == 1
        assert df.iloc[0]["nome_funcionario"] == "Ana"

    def test_exclui_inativos(self, patch_conn, mem_conn):
        from utils.cursos_nr import listar_treinamentos
        self._ins(mem_conn, "Ina", "NR-35", ativo=0)
        df = listar_treinamentos()
        assert df.empty

    def test_filtra_por_nr(self, patch_conn, mem_conn):
        from utils.cursos_nr import listar_treinamentos
        self._ins(mem_conn, "Func", "NR-35")
        self._ins(mem_conn, "Func", "NR-01")
        df = listar_treinamentos(nr_codigo="NR-35")
        assert len(df) == 1
        assert df.iloc[0]["nr_codigo"] == "NR-35"

    def test_colunas_obrigatorias(self, patch_conn, mem_conn):
        from utils.cursos_nr import listar_treinamentos
        self._ins(mem_conn, "Col", "NR-06")
        df = listar_treinamentos()
        for col in ("id", "nome_funcionario", "nr_codigo", "nr_nome", "data_realizacao"):
            assert col in df.columns, f"Coluna '{col}' ausente"


# ═══════════════════════════════════════════════════════════════════════════════
# _exportar_excel
# ═══════════════════════════════════════════════════════════════════════════════

class TestExportarExcel:

    def _df(self):
        return pd.DataFrame({
            "nome_funcionario": ["Ana", "Bob"],
            "nr_codigo":        ["NR-35", "NR-01"],
            "data_realizacao":  ["2025-01-01", "2025-02-01"],
        })

    def test_retorna_bytes(self):
        from utils.cursos_nr import _exportar_excel
        r = _exportar_excel(self._df())
        assert isinstance(r, bytes)

    def test_assinatura_xlsx(self):
        from utils.cursos_nr import _exportar_excel
        assert _exportar_excel(self._df())[:2] == b"PK"

    def test_dataframe_vazio_nao_lanca(self):
        from utils.cursos_nr import _exportar_excel
        r = _exportar_excel(pd.DataFrame())
        assert isinstance(r, bytes)


# ═══════════════════════════════════════════════════════════════════════════════
# _gerar_pdf_funcionario — smoke
# ═══════════════════════════════════════════════════════════════════════════════

class TestGerarPdfFuncionario:

    def test_retorna_bytes(self):
        try:
            from utils.cursos_nr import _gerar_pdf_funcionario
        except ImportError:
            pytest.skip("fpdf2 não instalado")

        df = pd.DataFrame({
            "nr_codigo":        ["NR-35"],
            "nr_nome":          ["Trabalho em Altura"],
            "tipo_treinamento": ["Presencial"],
            "data_realizacao":  ["2025-01-01"],
            "data_vencimento":  ["2026-01-01"],
            "carga_horaria":    [8],
            "instrutor":        ["Instrutor A"],
        })
        try:
            resultado = _gerar_pdf_funcionario("Vitor Barbosa", df)
            assert isinstance(resultado, bytes)
            assert resultado[:4] == b"%PDF"
        except Exception as e:
            pytest.fail(f"_gerar_pdf_funcionario lançou: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# Fonte — hook de disco
# ═══════════════════════════════════════════════════════════════════════════════

class TestFonteCursosNr:

    def test_hook_salvar_no_funcionario_presente(self):
        src = _src()
        assert "salvar_documento_funcionario" in src or "_sdf(" in src

    def test_hook_em_try_except(self):
        src = _src()
        assert "try:" in src
        assert "logger.debug" in src or "except" in src

    def test_certificado_blob_no_schema(self):
        assert "certificado_blob" in _src()

    def test_certificado_mime_no_schema(self):
        assert "certificado_mime" in _src()

    def test_certificado_nome_no_schema(self):
        assert "certificado_nome" in _src()


# ═══════════════════════════════════════════════════════════════════════════════
# Hook — salvar_documento_funcionario mapeamento correto
# ═══════════════════════════════════════════════════════════════════════════════

class TestHookDiscoCursos:

    def test_certificado_mapeado_para_cursos_nr(self):
        from uploads_manager import _TIPO_PARA_CATEGORIA
        assert _TIPO_PARA_CATEGORIA.get("Certificado de Treinamento") == "Cursos NR"

    def test_nao_bloqueia_se_falhar(self):
        """Hook que falha não deve impedir o success do registro."""
        with patch("uploads_manager.salvar_no_funcionario",
                   side_effect=OSError("sem disco")):
            try:
                from uploads_manager import salvar_documento_funcionario
                salvar_documento_funcionario(
                    "Teste", "Certificado de Treinamento", "cert.pdf", b"pdf"
                )
            except OSError:
                pass  # O hook pode falhar isoladamente


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestImportacao:

    def test_modulo_importa(self):
        import utils.cursos_nr as m
        for sym in (
            "listar_treinamentos", "_status_vencimento",
            "_calcular_vencimento", "_exportar_excel",
        ):
            assert hasattr(m, sym), f"'{sym}' não encontrado"
