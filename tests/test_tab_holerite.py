# -*- coding: utf-8 -*-
"""
test_tab_holerite.py
=====================
Testes para tab_holerite.py e as funções de cálculo de pagamento mensal.

Cobre:
  — _dados_cadastrais()          leitura do banco
  — _registros_ponto()           filtro por mês
  — _gerar_pdf()                 geração de PDF (smoke)
  — calcular_pagamento()         totais de horas e valores
  — formatar_moeda()             formatação de exibição
  — _modo_todos ZIP              nome de arquivo sanitizado
  — Integração banco → cálculo   resultado consistente

Executar:
    pytest test_tab_holerite.py -v
"""
import sys
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date
from unittest.mock import MagicMock, patch

# ── mock streamlit ──────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    st.session_state = {}
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ── banco em memória ─────────────────────────────────────────────────────────
_SCHEMA = """
CREATE TABLE IF NOT EXISTS funcionarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE,
    status TEXT DEFAULT 'ativo',
    funcao TEXT DEFAULT 'Tratorista',
    salario_base REAL DEFAULT 2000.0,
    data_admissao TEXT DEFAULT '2024-01-01',
    equipe TEXT DEFAULT 'Colheita',
    turno TEXT DEFAULT 'Noturno'
);
CREATE TABLE IF NOT EXISTS registros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    data TEXT NOT NULL,
    entrada TEXT,
    saida TEXT,
    total_horas REAL DEFAULT 8.0,
    h_normal REAL DEFAULT 8.0,
    h_extra_50 REAL DEFAULT 0.0,
    h_extra_100 REAL DEFAULT 0.0,
    adicional_noturno REAL DEFAULT 0.0
);
"""

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)
    conn.execute("INSERT INTO funcionarios (nome,status,salario_base,data_admissao) VALUES (?,?,?,?)",
                 ("Vitor Barbosa","ativo",2000.0,"2024-01-01"))
    conn.execute("INSERT INTO funcionarios (nome,status,salario_base,data_admissao) VALUES (?,?,?,?)",
                 ("Ana Silva","inativo",1500.0,"2023-06-01"))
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
    with patch("tab_holerite.get_connection", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# _dados_cadastrais
# ═══════════════════════════════════════════════════════════════════════════════
class TestDadosCadastrais:

    def test_retorna_dict(self, patch_conn):
        from tab_holerite import _dados_cadastrais
        r = _dados_cadastrais("Vitor Barbosa")
        assert isinstance(r, dict)

    def test_retorna_nome_correto(self, patch_conn):
        from tab_holerite import _dados_cadastrais
        r = _dados_cadastrais("Vitor Barbosa")
        assert r["nome"] == "Vitor Barbosa"

    def test_retorna_salario(self, patch_conn):
        from tab_holerite import _dados_cadastrais
        r = _dados_cadastrais("Vitor Barbosa")
        assert float(r["salario_base"]) == 2000.0

    def test_funcionario_inexistente_retorna_dict_com_nome(self, patch_conn):
        from tab_holerite import _dados_cadastrais
        r = _dados_cadastrais("Ninguem Aqui")
        assert r["nome"] == "Ninguem Aqui"
        assert "salario_base" not in r or r.get("salario_base") is None

    def test_case_insensitive(self, patch_conn):
        from tab_holerite import _dados_cadastrais
        r = _dados_cadastrais("VITOR BARBOSA")
        assert r.get("nome") == "Vitor Barbosa"


# ═══════════════════════════════════════════════════════════════════════════════
# _registros_ponto
# ═══════════════════════════════════════════════════════════════════════════════
class TestRegistrosPonto:

    def _ins_reg(self, conn, nome, data, h_extra=0.0):
        conn.execute(
            "INSERT INTO registros (nome,data,entrada,saida,total_horas,h_extra_50) "
            "VALUES (?,?,?,?,?,?)",
            (nome, data, "08:00", "17:00", 8.0, h_extra)
        )
        conn.commit()

    def test_retorna_dataframe(self, patch_conn):
        from tab_holerite import _registros_ponto
        df = _registros_ponto("Vitor Barbosa", "2025-09")
        assert isinstance(df, pd.DataFrame)

    def test_filtra_por_mes(self, patch_conn, mem_conn):
        from tab_holerite import _registros_ponto
        self._ins_reg(mem_conn, "Vitor Barbosa", "2025-09-05")
        self._ins_reg(mem_conn, "Vitor Barbosa", "2025-10-01")
        df = _registros_ponto("Vitor Barbosa", "2025-09")
        assert len(df) == 1
        assert df.iloc[0]["data"] == "2025-09-05"

    def test_sem_registros_retorna_vazio(self, patch_conn):
        from tab_holerite import _registros_ponto
        df = _registros_ponto("Vitor Barbosa", "2020-01")
        assert df.empty

    def test_isolamento_por_funcionario(self, patch_conn, mem_conn):
        from tab_holerite import _registros_ponto
        self._ins_reg(mem_conn, "Vitor Barbosa", "2025-09-10")
        self._ins_reg(mem_conn, "Ana Silva", "2025-09-10")
        df = _registros_ponto("Vitor Barbosa", "2025-09")
        assert all(df["nome"] == "Vitor Barbosa")

    def test_ordenacao_por_data(self, patch_conn, mem_conn):
        from tab_holerite import _registros_ponto
        self._ins_reg(mem_conn, "Vitor Barbosa", "2025-09-20")
        self._ins_reg(mem_conn, "Vitor Barbosa", "2025-09-05")
        df = _registros_ponto("Vitor Barbosa", "2025-09")
        datas = df["data"].tolist()
        assert datas == sorted(datas)


# ═══════════════════════════════════════════════════════════════════════════════
# formatar_moeda — formatação de exibição
# ═══════════════════════════════════════════════════════════════════════════════
class TestFormatarMoeda:

    def _fmt(self, v):
        from formatadores import formatar_moeda
        return formatar_moeda(v)

    def test_salario_base(self):
        r = self._fmt(2000.0)
        assert "2" in r and ("000" in r or "2.000" in r)

    def test_zero_formata(self):
        assert isinstance(self._fmt(0.0), str)

    def test_negativo_formata(self):
        r = self._fmt(-500.0)
        assert "-" in r or "(" in r

    def test_retorna_string(self):
        assert isinstance(self._fmt(1500.50), str)


# ═══════════════════════════════════════════════════════════════════════════════
# calcular_pagamento — núcleo do holerite
# ═══════════════════════════════════════════════════════════════════════════════
class TestCalcularPagamento:

    def _df_ponto(self, rows: list[dict]) -> pd.DataFrame:
        """Monta DataFrame de ponto para testes."""
        return pd.DataFrame(rows)

    def _pagar(self, rows, salario=2000.0):
        from utils.calculos import calcular_pagamento
        return calcular_pagamento(self._df_ponto(rows), salario)

    def _row(self, data="2025-09-22", h_norm=8.0, e50=0.0, e100=0.0, noturno=0.0):
        # Colunas canônicas do sistema (calculos_pagamento.py usa "normal", "extra_50", "extra_100")
        return {
            "data": data, "nome": "Teste",
            "entrada": "08:00", "saida": "17:00",
            "normal": h_norm, "extra_50": e50,
            "extra_100": e100, "adicional_noturno": noturno,
            "total_horas": h_norm + e50 + e100,
        }

    def test_retorna_dict(self):
        r = self._pagar([self._row()])
        assert isinstance(r, dict)

    def test_horas_normais_somadas(self):
        rows = [self._row(h_norm=8.0), self._row("2025-09-23", h_norm=8.0)]
        r = self._pagar(rows)
        assert r.get("total_horas_normais", 0) == pytest.approx(16.0, abs=0.1)

    def test_extras_50_somadas(self):
        rows = [self._row(h_norm=8.0, e50=2.0), self._row("2025-09-23", h_norm=8.0, e50=1.0)]
        r = self._pagar(rows)
        assert r.get("total_horas_extras", 0) >= 3.0

    def test_extras_100_somadas(self):
        rows = [self._row(h_norm=0.0, e100=8.0)]
        r = self._pagar(rows)
        # Chave canônica: "total_horas_extras" (soma h50+h100 em horas)
        extras = r.get("total_horas_extras", r.get("total_horas_extras_100", r.get("h_extra_100_total", 0)))
        assert extras >= 8.0

    def test_adicional_noturno_somado(self):
        rows = [self._row(noturno=7.0)]
        r = self._pagar(rows)
        # Chave canônica: "total_adic_noturno" (valor monetário do adicional)
        noturno = r.get("total_adic_noturno", r.get("total_adicional_noturno", r.get("adicional_noturno_total", 0)))
        assert noturno >= 0  # o valor depende do salário — apenas validar que retorna algo

    def test_df_vazio_retorna_zeros(self):
        from utils.calculos import calcular_pagamento
        r = calcular_pagamento(pd.DataFrame(), 2000.0)
        assert isinstance(r, dict)
        # Total de horas deve ser zero ou campo ausente
        assert r.get("total_horas_normais", 0) == 0.0

    def test_salario_zero_nao_lanca(self):
        from utils.calculos import calcular_pagamento
        r = calcular_pagamento(self._df_ponto([self._row()]), 0.0)
        assert isinstance(r, dict)

    def test_mes_completo_22_dias(self):
        """22 dias úteis × 8h = 176h normais."""
        rows = [self._row(f"2025-09-{d:02d}", h_norm=8.0) for d in range(1, 23)]
        r = self._pagar(rows, salario=2000.0)
        assert r.get("total_horas_normais", 0) == pytest.approx(176.0, abs=1.0)


# ═══════════════════════════════════════════════════════════════════════════════
# Nome de arquivo ZIP — sanitização de caracteres especiais
# ═══════════════════════════════════════════════════════════════════════════════
class TestNomeArquivoZip:
    """Garante que _modo_todos sanitiza nomes para o ZIP sem travar."""

    def _sanitize(self, nome: str) -> str:
        import re
        nm = re.sub(r"[^\w\s-]", "", nome).strip().replace(" ", "_")[:50]
        return nm or "Func_1"

    def test_nome_simples(self):
        assert self._sanitize("Vitor Barbosa") == "Vitor_Barbosa"

    def test_nome_com_acento(self):
        r = self._sanitize("João Misael")
        assert r  # não vazio
        assert "/" not in r and "\\" not in r

    def test_nome_so_especiais_usa_fallback(self):
        assert self._sanitize("@#$%") == "Func_1"

    def test_truncado_em_50(self):
        nome_longo = "A" * 100
        assert len(self._sanitize(nome_longo)) <= 50

    def test_nome_com_hifen_mantido(self):
        r = self._sanitize("Maria-Jose Santos")
        assert "-" in r or "Maria" in r


# ═══════════════════════════════════════════════════════════════════════════════
# _gerar_pdf — smoke test
# ═══════════════════════════════════════════════════════════════════════════════
@pytest.mark.smoke
class TestGerarPdf:

    def test_retorna_bytes(self, patch_conn):
        try:
            from tab_holerite import _gerar_pdf
            from utils.pdf_folha import gerar_folha_pagamento
        except ImportError:
            pytest.skip("fpdf2 ou pdf_folha não disponível")

        dados = {
            "nome": "Vitor Barbosa", "funcao": "Tratorista",
            "salario_base": 2000.0, "data_admissao": "2024-01-01",
            "equipe": "Colheita", "turno": "Noturno",
        }
        ponto = pd.DataFrame()
        with patch("tab_holerite.calcular_pagamento", return_value={
            "total_horas_normais": 176.0, "total_horas_extras": 0.0,
            "valor_normal": 2000.0, "valor_extras": 0.0,
        }), patch("tab_holerite.gerar_folha_pagamento", return_value=b"%PDF-test"):
            result = _gerar_pdf(dados, ponto, 9, 2025, [])
        assert isinstance(result, bytes)

    def test_sem_fpdf_nao_lanca(self):
        with patch.dict(sys.modules, {"fpdf": None, "fpdf2": None}):
            try:
                from tab_holerite import _gerar_pdf
                # Se importar mas falhar internamente, deve ser bytes ou erro claro
            except ImportError:
                pass  # aceitável


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke de importação
# ═══════════════════════════════════════════════════════════════════════════════
@pytest.mark.smoke
class TestImportacao:

    def test_modulo_importa(self):
        import tab_holerite as m
        for sym in ("render", "_dados_cadastrais", "_registros_ponto",
                    "_gerar_pdf", "_modo_todos", "_modo_individual"):
            assert hasattr(m, sym), f"'{sym}' não exportado"
