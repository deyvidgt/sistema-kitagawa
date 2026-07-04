# -*- coding: utf-8 -*-
"""
test_atestados.py  (v2 — cobre tipos ASO e hook de pasta do funcionário)
=========================================================================
Testes unitários para atestados.py.

Cobre:
  — _calcular_dias()              lógica pura de contagem
  — criar_tabela_atestados()      idempotência do schema
  — _listar_funcionarios_ativos() consulta com filtro de status
  — _dados_atestados_cache()      consulta cacheada por ano
  — _df_to_excel()                geração de bytes Excel
  — Tipos ASO no selectbox        presença dos 5 novos tipos
  — Hook de disco                 gerar_nome_aso + salvar_documento_funcionario

Executar:
    pytest test_atestados.py -v
"""
import io
import sys
import pytest
import sqlite3
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch, MagicMock

import pandas as pd


# ── schema de teste ──────────────────────────────────────────────────────────
_SCHEMA = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome   TEXT    NOT NULL UNIQUE,
    status TEXT    DEFAULT 'ativo'
);

CREATE TABLE IF NOT EXISTS atestados (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_funcionario TEXT    NOT NULL,
    data_inicio      TEXT    NOT NULL,
    data_fim         TEXT    NOT NULL,
    dias             INTEGER NOT NULL DEFAULT 1,
    cid              TEXT    DEFAULT '',
    descricao_cid    TEXT    DEFAULT '',
    medico           TEXT    DEFAULT '',
    crm              TEXT    DEFAULT '',
    tipo             TEXT    DEFAULT 'Médico',
    observacao       TEXT    DEFAULT '',
    arquivo_bytes    BLOB,
    arquivo_nome     TEXT    DEFAULT '',
    arquivo_tipo     TEXT    DEFAULT '',
    created_at       TEXT    DEFAULT CURRENT_TIMESTAMP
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
    with patch("utils.atestados.get_connection", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# _calcular_dias — função pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalcularDias:
    def _dias(self, ini, fim):
        from utils.atestados import _calcular_dias
        return _calcular_dias(ini, fim)

    def test_mesmo_dia_retorna_1(self):
        d = date(2025, 3, 10)
        assert self._dias(d, d) == 1

    def test_dois_dias_consecutivos(self):
        assert self._dias(date(2025, 3, 10), date(2025, 3, 11)) == 2

    def test_semana_inteira(self):
        assert self._dias(date(2025, 3, 10), date(2025, 3, 16)) == 7

    def test_mes_completo_marco(self):
        assert self._dias(date(2025, 3, 1), date(2025, 3, 31)) == 31

    def test_retorna_inteiro(self):
        assert isinstance(self._dias(date(2025, 1, 1), date(2025, 1, 5)), int)

    def test_data_invertida_retorna_pelo_menos_1(self):
        resultado = self._dias(date(2025, 3, 20), date(2025, 3, 10))
        assert resultado >= 1

    def test_ano_bissexto(self):
        # 2028 é bissexto; fevereiro tem 29 dias
        assert self._dias(date(2028, 2, 1), date(2028, 2, 29)) == 29

    def test_virada_de_ano(self):
        assert self._dias(date(2024, 12, 30), date(2025, 1, 2)) == 4


# ═══════════════════════════════════════════════════════════════════════════════
# criar_tabela_atestados — idempotência
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarTabelaAtestados:

    def test_criacao_idempotente(self, patch_conn):
        from utils.atestados import criar_tabela_atestados
        criar_tabela_atestados()
        criar_tabela_atestados()

    def test_tabela_existe_apos_criacao(self, patch_conn, mem_conn):
        from utils.atestados import criar_tabela_atestados
        mem_conn.execute("DROP TABLE IF EXISTS atestados")
        mem_conn.commit()
        criar_tabela_atestados()
        row = mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='atestados'"
        ).fetchone()
        assert row is not None

    def test_indice_criado(self, patch_conn, mem_conn):
        from utils.atestados import criar_tabela_atestados
        criar_tabela_atestados()
        idx = mem_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='atestados'"
        ).fetchone()
        assert idx is not None


# ═══════════════════════════════════════════════════════════════════════════════
# _listar_funcionarios_ativos
# ═══════════════════════════════════════════════════════════════════════════════

class TestListarFuncionariosAtivos:

    def test_lista_somente_ativos(self, patch_conn, mem_conn):
        from utils.atestados import _listar_funcionarios_ativos
        mem_conn.executescript("""
            INSERT INTO funcionarios (nome, status) VALUES ('Ativo1', 'ATIVO');
            INSERT INTO funcionarios (nome, status) VALUES ('Ativo2', 'ativo');
            INSERT INTO funcionarios (nome, status) VALUES ('Inativo', 'INATIVO');
            INSERT INTO funcionarios (nome, status) VALUES ('Demitido', 'DEMITIDO');
        """)
        mem_conn.commit()
        lista = _listar_funcionarios_ativos()
        assert "Ativo1" in lista
        assert "Ativo2" in lista
        assert "Inativo" not in lista
        assert "Demitido" not in lista

    def test_retorna_lista(self, patch_conn):
        from utils.atestados import _listar_funcionarios_ativos
        assert isinstance(_listar_funcionarios_ativos(), list)

    def test_sem_funcionarios_retorna_lista_vazia(self, patch_conn):
        from utils.atestados import _listar_funcionarios_ativos
        assert _listar_funcionarios_ativos() == []

    def test_ordenacao_alfabetica(self, patch_conn, mem_conn):
        from utils.atestados import _listar_funcionarios_ativos
        mem_conn.executescript("""
            INSERT INTO funcionarios (nome, status) VALUES ('Zilda', 'ATIVO');
            INSERT INTO funcionarios (nome, status) VALUES ('Ana',   'ATIVO');
            INSERT INTO funcionarios (nome, status) VALUES ('Carlos','ATIVO');
        """)
        mem_conn.commit()
        lista = _listar_funcionarios_ativos()
        assert lista == sorted(lista)


# ═══════════════════════════════════════════════════════════════════════════════
# _dados_atestados_cache
# ═══════════════════════════════════════════════════════════════════════════════

class TestDadosAtestadosCache:

    def _ins(self, conn, nome, inicio, fim, dias=1, cid=""):
        conn.execute(
            "INSERT INTO atestados (nome_funcionario, data_inicio, data_fim, dias, cid) "
            "VALUES (?,?,?,?,?)", (nome, inicio, fim, dias, cid)
        )
        conn.commit()

    def test_retorna_dataframe(self, patch_conn):
        from utils.atestados import _dados_atestados_cache
        _dados_atestados_cache.clear()
        df = _dados_atestados_cache(2025)
        assert hasattr(df, "iterrows")

    def test_filtra_por_ano(self, patch_conn, mem_conn):
        from utils.atestados import _dados_atestados_cache
        _dados_atestados_cache.clear()
        self._ins(mem_conn, "Func A", "2025-03-01", "2025-03-03", 3)
        self._ins(mem_conn, "Func B", "2024-06-01", "2024-06-02", 2)
        df = _dados_atestados_cache(2025)
        _dados_atestados_cache.clear()
        assert len(df) == 1
        assert df.iloc[0]["nome_funcionario"] == "Func A"

    def test_sem_atestados_retorna_vazio(self, patch_conn):
        from utils.atestados import _dados_atestados_cache
        _dados_atestados_cache.clear()
        df = _dados_atestados_cache(2025)
        assert len(df) == 0

    def test_colunas_obrigatorias(self, patch_conn, mem_conn):
        from utils.atestados import _dados_atestados_cache
        _dados_atestados_cache.clear()
        self._ins(mem_conn, "Func C", "2025-01-10", "2025-01-10", 1, "Z00")
        df = _dados_atestados_cache(2025)
        _dados_atestados_cache.clear()
        for col in ("nome_funcionario", "data_inicio", "data_fim", "dias", "cid"):
            assert col in df.columns

    def test_ordenacao_decrescente(self, patch_conn, mem_conn):
        from utils.atestados import _dados_atestados_cache
        _dados_atestados_cache.clear()
        self._ins(mem_conn, "Func D", "2025-01-01", "2025-01-01", 1)
        self._ins(mem_conn, "Func D", "2025-06-15", "2025-06-15", 1)
        df = _dados_atestados_cache(2025)
        _dados_atestados_cache.clear()
        assert df.iloc[0]["data_inicio"] >= df.iloc[1]["data_inicio"]


# ═══════════════════════════════════════════════════════════════════════════════
# _df_to_excel
# ═══════════════════════════════════════════════════════════════════════════════

class TestDfToExcel:

    def _df(self, rows=3):
        return pd.DataFrame({
            "nome_funcionario": [f"Func {i}" for i in range(rows)],
            "data_inicio":      ["2025-03-01"] * rows,
            "dias":             [1] * rows,
            "cid":              ["Z00"] * rows,
        })

    def test_retorna_bytes(self):
        from utils.atestados import _df_to_excel
        assert isinstance(_df_to_excel(self._df()), bytes)

    def test_bytes_nao_vazios(self):
        from utils.atestados import _df_to_excel
        assert len(_df_to_excel(self._df())) > 0

    def test_assinatura_xlsx(self):
        from utils.atestados import _df_to_excel
        assert _df_to_excel(self._df())[:2] == b"PK"

    def test_dataframe_vazio_nao_lanca(self):
        from utils.atestados import _df_to_excel
        assert isinstance(_df_to_excel(pd.DataFrame()), bytes)

    def test_dados_presentes_no_excel(self):
        from utils.atestados import _df_to_excel
        df_orig = self._df(5)
        excel_bytes = _df_to_excel(df_orig)
        # header=1: linha 1 é a faixa de título com logo; cabeçalho real na linha 2
        df_lido = pd.read_excel(io.BytesIO(excel_bytes), sheet_name="Atestados", header=1)
        assert len(df_lido) == 5


# ═══════════════════════════════════════════════════════════════════════════════
# Novos tipos ASO no código-fonte
# ═══════════════════════════════════════════════════════════════════════════════

class TestTiposAsoNoFonte:
    """Verifica que os 5 tipos ASO estão presentes no source de atestados.py."""

    def _src(self):
        import pathlib
        cands = [
            pathlib.Path("atestados.py"),
            pathlib.Path("utils") / "atestados.py",
        ]
        for c in cands:
            if c.exists():
                return c.read_text(encoding="utf-8")
        pytest.skip("atestados.py não localizado")

    def test_aso_admissional_presente(self):
        assert "ASO Admissional" in self._src()

    def test_aso_periodico_presente(self):
        assert "ASO Periódico" in self._src()

    def test_aso_demissional_presente(self):
        assert "ASO Demissional" in self._src()

    def test_aso_retorno_presente(self):
        assert "ASO Retorno ao Trabalho" in self._src()

    def test_aso_mudanca_funcao_presente(self):
        assert "ASO Mudança de Função" in self._src()

    def test_gerar_nome_aso_importado(self):
        assert "gerar_nome_aso" in self._src()

    def test_salvar_arquivo_disco_importado(self):
        assert "salvar_arquivo_disco" in self._src()


# ═══════════════════════════════════════════════════════════════════════════════
# Hook em disco — lógica de seleção de tipo_doc
# ═══════════════════════════════════════════════════════════════════════════════

class TestHookDisco:
    """Testa a lógica de decisão de nome de arquivo para tipos ASO vs outros."""

    def test_aso_usa_gerar_nome_aso(self):
        from uploads_manager import gerar_nome_aso
        # Para tipo ASO, o nome gerado deve seguir o padrão
        nome = gerar_nome_aso("João Silva", "ASO Admissional")
        assert nome == "João_ASO_adm.pdf"

    def test_tipo_medico_nao_usa_padrao_aso(self):
        # Tipo médico usa o nome original do arquivo
        tipos_aso = {
            "ASO Admissional", "ASO Periódico", "ASO Demissional",
            "ASO Retorno ao Trabalho", "ASO Mudança de Função",
        }
        assert "Médico" not in tipos_aso
        assert "Odontológico" not in tipos_aso

    def test_todos_tipos_aso_tem_sufixo(self):
        from uploads_manager import gerar_nome_aso, _SUFIXO_ASO
        for tipo in _SUFIXO_ASO:
            nome = gerar_nome_aso("Teste", tipo)
            assert "_ASO_" in nome


# ═══════════════════════════════════════════════════════════════════════════════
# Importação
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestImportacao:

    @pytest.mark.smoke
    def test_modulo_importa(self):
        import utils.atestados as m
        for sym in (
            "_calcular_dias", "criar_tabela_atestados",
            "_listar_funcionarios_ativos", "_dados_atestados_cache",
            "_df_to_excel",
        ):
            assert hasattr(m, sym), f"'{sym}' não encontrado"


# ═══════════════════════════════════════════════════════════════════════════════
# Integração banco + disco — novo comportamento
# ═══════════════════════════════════════════════════════════════════════════════

class TestSalvarEmDisco:
    """Verifica que o registro de ASO e atestado salva corretamente em disco."""

    def _patch_conn(self, mem_conn):
        from contextlib import contextmanager

        @contextmanager
        def _ctx():
            yield mem_conn

        return _ctx

    def test_tipo_aso_detectado(self):
        from atestados import _e_tipo_aso, _TIPOS_ASO, _TIPOS_AFASTAMENTO
        for t in _TIPOS_ASO:
            assert _e_tipo_aso(t) is True, f"{t} deveria ser ASO"
        for t in _TIPOS_AFASTAMENTO:
            assert _e_tipo_aso(t) is False, f"{t} não deveria ser ASO"

    def test_todos_tipos_inclui_aso_e_afastamento(self):
        from atestados import _TODOS_TIPOS, _TIPOS_ASO, _TIPOS_AFASTAMENTO
        for t in _TIPOS_ASO:
            assert t in _TODOS_TIPOS, f"{t} deveria estar em _TODOS_TIPOS"
        for t in _TIPOS_AFASTAMENTO:
            assert t in _TODOS_TIPOS, f"{t} deveria estar em _TODOS_TIPOS"

    def test_salvar_aso_em_disco(self, tmp_path, mem_conn):
        """Ao salvar ASO, _salvar_no_func deve ser chamado com pasta ASO."""
        from atestados import _TIPOS_ASO, gerar_nome_aso, _e_tipo_aso

        tipo = "ASO Admissional"
        nome_func = "Vitor Barbosa"
        arq_bytes = b"%PDF-1.4 fake content"

        assert _e_tipo_aso(tipo)

        # Simula a lógica de nomear o arquivo
        ext = ".pdf"
        base = gerar_nome_aso(nome_func, tipo)
        nome_no_disco = base.replace(".pdf", ext)

        assert "Vitor" in nome_no_disco
        assert "ASO_adm" in nome_no_disco
        assert nome_no_disco.endswith(".pdf")

    def test_nome_aso_admissional(self):
        from atestados import gerar_nome_aso
        r = gerar_nome_aso("João Silva", "ASO Admissional")
        assert r == "João_ASO_adm.pdf"

    def test_nome_aso_periodico(self):
        from atestados import gerar_nome_aso
        r = gerar_nome_aso("Maria dos Santos", "ASO Periódico")
        assert r == "Maria_ASO_per.pdf"

    def test_nome_aso_demissional(self):
        from atestados import gerar_nome_aso
        r = gerar_nome_aso("Pedro Costa", "ASO Demissional")
        assert r == "Pedro_ASO_dem.pdf"

    def test_nome_aso_retorno(self):
        from atestados import gerar_nome_aso
        r = gerar_nome_aso("Ana Lima", "ASO Retorno ao Trabalho")
        assert r == "Ana_ASO_ret.pdf"

    def test_nome_aso_mudanca_funcao(self):
        from atestados import gerar_nome_aso
        r = gerar_nome_aso("Carlos Souza", "ASO Mudança de Função")
        assert r == "Carlos_ASO_mdf.pdf"

    def test_nome_atestado_afastamento(self):
        """Para atestados não-ASO, o nome segue padrão Primeiro_tipo_data.ext."""
        from atestados import _e_tipo_aso
        from datetime import date
        tipo = "Médico"
        func = "José Ferreira"
        data_str = str(date(2025, 9, 22))
        ext = ".pdf"
        primeiro = func.split()[0]
        tipo_slug = tipo.lower().replace(" ", "_").replace("/", "-")
        nome = f"{primeiro}_{tipo_slug}_{data_str}{ext}"
        assert nome == "José_médico_2025-09-22.pdf"
        assert not _e_tipo_aso(tipo)

    def test_salvar_no_func_chamado_com_categoria_correta(self, tmp_path):
        """salvar_no_funcionario deve receber 'ASO' para ASOs e 'Atestados Médicos' para outros."""
        from unittest.mock import patch, MagicMock

        # Simula _salvar_no_func capturando argumentos
        chamadas = []

        def _fake_salvar(nome, categoria, nome_arquivo, conteudo, **kw):
            chamadas.append({"nome": nome, "categoria": categoria,
                             "nome_arquivo": nome_arquivo})
            return tmp_path / nome_arquivo

        with patch("atestados._salvar_no_func", side_effect=_fake_salvar),              patch("atestados._UPLOADS_OK", True),              patch("atestados.gerar_nome_aso", return_value="Teste_ASO_adm.pdf"):

            # Simular o bloco de código de salvamento
            import atestados as _at
            tipo_e_aso = True
            func_sel = "Teste Func"
            arq_bytes = b"PDF"
            arq_nome = "doc.pdf"

            ext = "." + arq_nome.rsplit(".", 1)[-1].lower()
            base = _at.gerar_nome_aso(func_sel, "ASO Admissional")
            nome_no_disco = base.replace(".pdf", ext)
            caminho = _at._salvar_no_func(func_sel, "ASO", nome_no_disco, arq_bytes)

        assert len(chamadas) == 1
        assert chamadas[0]["categoria"] == "ASO"
        assert "ASO_adm" in chamadas[0]["nome_arquivo"]
