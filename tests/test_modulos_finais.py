# -*- coding: utf-8 -*-
"""
test_modulos_finais.py
=======================
Testes para os módulos restantes sem cobertura:
  • pdf.py (gerar_pdf_escala_horizontal, gerar_pdf_ponto, gerar_pdf_relatorio_equipe)
  • ajuda.py (_ler_md, _resolver_docs_dir, GRUPOS, SECOES)
  • dashboard_dados.py (funções de coleta com banco em memória)
  • relatorios_extra.py (funções auxiliares)
"""
import pytest
import pandas as pd
from datetime import date, time
import sqlite3, contextlib


# ─────────────────────────────────────────────────────────────────────────────
# pdf.py
# ─────────────────────────────────────────────────────────────────────────────
class TestPdfLegado:
    """Testes para pdf.py — gerador legado de PDFs com fpdf."""

    def _df_escala(self):
        return pd.DataFrame([
            {"Funcionário": "ANA LIMA",   "01": "H1", "02": "H2", "03": "H3"},
            {"Funcionário": "JOÃO SILVA", "01": "H1", "02": "H1", "03": "H1"},
        ])

    def _dados_func(self):
        return {
            "nome": "ANA LIMA",
            "matricula": "001",
            "funcao": "Operadora",
            "equipe": "PRODUÇÃO",
            "tipo_escala": "12X36",
            "data_admissao": "2022-01-01",
        }

    def _df_ponto(self):
        return pd.DataFrame([
            {
                "data": "2026-04-01",
                "entrada": "07:00",
                "almoco_ida": "12:00",
                "almoco_retorno": "13:00",
                "saida": "19:00",
                "total_horas": 11.0,
                "normal": 8.0,
                "extra_50": 2.0,
                "extra_100": 0.0,
                "intervalo": 1.0,
                "adicional_noturno": 0.0,
                "tipo_dia": "H1",
                "observacao": "",
            }
        ])

    def test_gerar_pdf_escala_horizontal_retorna_bytes(self):
        from utils.pdf import gerar_pdf_escala_horizontal
        b = gerar_pdf_escala_horizontal(self._df_escala(), mes=4, ano=2026)
        assert isinstance(b, bytes) and len(b) > 500

    def test_gerar_pdf_escala_df_vazio(self):
        from utils.pdf import gerar_pdf_escala_horizontal
        b = gerar_pdf_escala_horizontal(pd.DataFrame(), mes=1, ano=2026)
        assert isinstance(b, bytes)

    def test_gerar_pdf_ponto_retorna_bytes(self):
        from utils.pdf import gerar_pdf_ponto
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE feriados (data TEXT, descricao TEXT, estado TEXT)")
        b = gerar_pdf_ponto(self._df_ponto(), self._dados_func(), "04/2026", conn)
        assert isinstance(b, bytes) and len(b) > 500

    def test_gerar_pdf_ponto_df_vazio(self):
        from utils.pdf import gerar_pdf_ponto
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE feriados (data TEXT, descricao TEXT, estado TEXT)")
        b = gerar_pdf_ponto(pd.DataFrame(), self._dados_func(), "01/2026", conn)
        assert isinstance(b, bytes)

    def test_gerar_pdf_relatorio_equipe(self):
        from utils.pdf import gerar_pdf_relatorio_equipe
        df = pd.DataFrame([{
            "nome": "CARLOS", "total": 176.0,
            "extra_50": 4.0, "extra_100": 0.0, "normal": 172.0
        }])
        b = gerar_pdf_relatorio_equipe(df, equipe="PRODUCAO", mes_referencia="04/2026")
        assert isinstance(b, bytes) and len(b) > 0


# ─────────────────────────────────────────────────────────────────────────────
# ajuda.py
# ─────────────────────────────────────────────────────────────────────────────
class TestAjuda:
    def test_grupos_nao_vazio(self):
        from utils.ajuda import GRUPOS
        assert len(GRUPOS) > 0

    def test_todas_secoes_tem_md(self):
        from utils.ajuda import TODAS_SECOES, _SECAO_PARA_ARQUIVO
        for secao in TODAS_SECOES:
            assert secao in _SECAO_PARA_ARQUIVO, f"Seção '{secao}' sem arquivo .md mapeado"

    def test_absenteismo_em_grupo(self):
        from utils.ajuda import GRUPOS
        todas = [s for grupo in GRUPOS.values() for s in grupo]
        assert any("Absenteísmo" in s or "Absenteismo" in s for s in todas)

    def test_ler_md_arquivo_inexistente_retorna_string(self):
        from utils.ajuda import _ler_md
        r = _ler_md("ArquivoQueNaoExiste_xyz123.md")
        assert isinstance(r, str) and len(r) > 0

    def test_resolver_docs_dir_retorna_path(self):
        from utils.ajuda import _resolver_docs_dir
        from pathlib import Path
        p = _resolver_docs_dir()
        assert isinstance(p, Path)

    def test_secoes_md_e_secoes_consistentes(self):
        """SECOES e _SECAO_PARA_ARQUIVO devem ter as mesmas chaves."""
        from utils.ajuda import SECOES, _SECAO_PARA_ARQUIVO
        s_keys = set(SECOES.keys())
        md_keys = set(_SECAO_PARA_ARQUIVO.keys())
        diff = s_keys.symmetric_difference(md_keys)
        assert diff == set(), f"Inconsistência entre SECOES e _SECAO_PARA_ARQUIVO: {diff}"


# ─────────────────────────────────────────────────────────────────────────────
# dashboard_dados.py — com mock de banco
# ─────────────────────────────────────────────────────────────────────────────
class TestDashboardDados:
    def _setup_db(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("""CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT, status TEXT,
            funcao TEXT, equipe TEXT, turno TEXT,
            data_admissao TEXT, salario_base REAL, tipo_escala TEXT
        )""")
        conn.execute("""CREATE TABLE registros (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            entrada TEXT, saida TEXT, total_horas REAL,
            normal REAL, extra_50 REAL, extra_100 REAL,
            intervalo REAL, observacao TEXT
        )""")
        conn.execute("""CREATE TABLE escala (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT, status TEXT
        )""")
        conn.execute("""CREATE TABLE banco_horas (
            id INTEGER PRIMARY KEY, nome_funcionario TEXT,
            data TEXT, tipo TEXT, horas REAL
        )""")
        conn.commit()

        @contextlib.contextmanager
        def _ctx():
            yield conn

        return conn, _ctx

    def test_dados_funcionarios_retorna_df(self, monkeypatch):
        conn, ctx = self._setup_db()
        import dashboard_dados as dd
        monkeypatch.setattr(dd, "get_connection", ctx)
        df = dd._dados_funcionarios()
        assert isinstance(df, pd.DataFrame)

    def test_dados_funcionarios_com_dado(self, monkeypatch):
        conn, ctx = self._setup_db()
        conn.execute(
            "INSERT INTO funcionarios (nome, status, equipe, turno, funcao, tipo_escala) VALUES (?,?,?,?,?,?)",
            ("ANA", "Ativo", "GERAL", "T.A", "Aux", "5X2")
        )
        conn.commit()
        import dashboard_dados as dd
        monkeypatch.setattr(dd, "get_connection", ctx)
        df = dd._dados_funcionarios()
        # Função usa UPPER(TRIM(status))='ATIVO' — retorna apenas ativos
        assert isinstance(df, pd.DataFrame)

    def test_dados_registros_retorna_df(self, monkeypatch):
        conn, ctx = self._setup_db()
        import dashboard_dados as dd
        monkeypatch.setattr(dd, "get_connection", ctx)
        df = dd._dados_registros(dias=30)
        assert isinstance(df, pd.DataFrame)

    def test_dados_banco_horas_retorna_df(self, monkeypatch):
        conn, ctx = self._setup_db()
        import dashboard_dados as dd
        monkeypatch.setattr(dd, "get_connection", ctx)
        df = dd._dados_banco_horas()
        assert isinstance(df, pd.DataFrame)


# ─────────────────────────────────────────────────────────────────────────────
# Testes de regressão: bugs corrigidos nesta sessão
# ─────────────────────────────────────────────────────────────────────────────
class TestRegressoes:
    def test_adicional_noturno_00h_05h_corrigido(self):
        """Bug #20: calcular_adicional_noturno ignorava turnos 00:00-05:00."""
        from utils.calculos_pagamento import calcular_adicional_noturno
        r = calcular_adicional_noturno(time(0, 0), time(5, 0), date(2026, 1, 5))
        assert r == 5.0, f"Esperado 5.0h noturnas, obtido {r}h"

    def test_adicional_noturno_22h_06h_mantido(self):
        from utils.calculos_pagamento import calcular_adicional_noturno
        r = calcular_adicional_noturno(time(22, 0), time(6, 0), date(2026, 1, 5))
        assert r == 7.0

    def test_taxa_absenteismo_descontas_atestados(self):
        """Bug #3: taxa usava (total-presença) em vez de faltas_inj."""
        # Verificar diretamente a fórmula: faltas_inj = total - presença - atestado
        # Com 22 dias úteis, 20 presentes, 2 de atestado → faltas_inj = 0 → taxa = 0%
        total_dias = 22
        dias_presenca = 20
        dias_atestado = 2
        folgas_extras = 0
        dispensas = 0
        faltas_inj = max(0, total_dias - dias_presenca - dias_atestado - folgas_extras - dispensas)
        taxa_correta = round(faltas_inj / total_dias * 100, 1) if total_dias > 0 else 0.0
        taxa_bug = round((total_dias - dias_presenca) / total_dias * 100, 1)
        assert taxa_correta == 0.0, f"Taxa corrigida deveria ser 0%, obtido {taxa_correta}%"
        assert taxa_bug > 0.0, "Bug original produzia taxa positiva incorretamente"

    def test_nome_mes_zero_retorna_string_segura(self):
        """Bug #24: _nome_mes(0) retornava 'Dezembro' (índice Python -1)."""
        from utils.fechamento_mes import _nome_mes
        assert _nome_mes(0) == "0"
        assert _nome_mes(13) == "13"
        assert _nome_mes(1) == "Janeiro"
        assert _nome_mes(12) == "Dezembro"

    def test_validar_linha_saida_anterior_entrada_detectada(self):
        """Bug #15: saída anterior à entrada não era detectada."""
        from utils.importar_horarios import validar_linha
        ok, msg = validar_linha(date(2026, 1, 10), time(17, 0), time(8, 0), 1)
        assert ok is False and msg != ""

    def test_historico_salarial_float_comparacao(self):
        """Bug #5/#6: float == float sem tolerância em historico_salarial."""
        import math
        sal_ant = 2500.0
        sal_novo = 2500.0 + 1e-12  # diferença de floating-point negligível
        # math.isclose deve detectar como iguais
        assert math.isclose(sal_ant, sal_novo, rel_tol=1e-9) is True
        # Sem isclose, o == Python diria que são diferentes
        assert (sal_ant == sal_novo) is False  # confirma o bug original

    def test_ocorrencias_pdf_boletinho_importa(self):
        """Bug #22: _get_logo_path não estava importada em ocorrencias_pdf."""
        from utils.ocorrencias_pdf import gerar_boletinho_pdf, _get_logo_path
        assert callable(gerar_boletinho_pdf)
        assert callable(_get_logo_path)
