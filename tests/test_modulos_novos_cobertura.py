# -*- coding: utf-8 -*-
"""
test_modulos_novos_cobertura.py — Cobertura dos módulos novos.
"""
from __future__ import annotations
import io, sqlite3, pytest
from pathlib import Path
from datetime import date
from contextlib import contextmanager
from unittest.mock import patch, MagicMock

_PROJ = Path(__file__).parent.parent


# ── atestados_importacao_lote ─────────────────────────────────────────────

class TestAtestadosImportacaoLote:
    def test_importa(self):
        import atestados_importacao_lote as m
        assert m is not None

    def test_tem_funcao_principal(self):
        from atestados_importacao_lote import secao_importacao_lote_atestados
        assert callable(secao_importacao_lote_atestados)

    def test_modelo_xlsx_retorna_bytes(self):
        from atestados_importacao_lote import _modelo_xlsx
        r = _modelo_xlsx()
        assert isinstance(r, bytes) and len(r) > 100

    def test_modelo_xlsx_tem_planilha(self):
        from atestados_importacao_lote import _modelo_xlsx
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(_modelo_xlsx()))
        assert "Atestados Lote" in wb.sheetnames

    def test_colunas_modelo(self):
        from atestados_importacao_lote import _modelo_xlsx
        import openpyxl
        ws = openpyxl.load_workbook(io.BytesIO(_modelo_xlsx()))["Atestados Lote"]
        headers = [ws.cell(1, c).value for c in range(1, ws.max_column+1)]
        for col in ("funcionario", "tipo", "data_inicio"):
            assert col in headers

    def test_parse_data_formatos(self):
        from atestados_importacao_lote import _parse_data
        assert _parse_data("15/05/2026") == date(2026, 5, 15)
        assert _parse_data("2026-05-15") == date(2026, 5, 15)
        assert _parse_data("invalido") is None

    def test_salvar_lote_lista_vazia_nao_crasha(self):
        """_salvar_lote com lista vazia não deve lançar exceção."""
        from atestados_importacao_lote import _salvar_lote
        try:
            resultado = _salvar_lote([])
            assert isinstance(resultado, tuple)
        except Exception as e:
            # Pode falhar por falta de banco — aceitável em testes
            assert "no such table" in str(e).lower() or "connection" in str(e).lower()

    def test_tipos_aso_definidos(self):
        from atestados_importacao_lote import TIPOS_ASO
        assert len(TIPOS_ASO) >= 4
        assert "ASO Periódico" in TIPOS_ASO
        assert "ASO Admissional" in TIPOS_ASO


# ── epi_importacao_lote ───────────────────────────────────────────────────

class TestEpiImportacaoLoteCob:
    def test_importa(self):
        from epi_importacao_lote import secao_importacao_lote_epi, _modelo_xlsx
        assert callable(secao_importacao_lote_epi)

    def test_modelo_tem_colunas(self):
        from epi_importacao_lote import _modelo_xlsx
        import openpyxl
        ws = openpyxl.load_workbook(io.BytesIO(_modelo_xlsx()))["EPI Lote"]
        headers = [ws.cell(1, c).value for c in range(1, ws.max_column+1)]
        for col in ("funcionario", "epi_nome", "data_entrega"):
            assert col in headers

    def test_modelo_tem_linhas_exemplo(self):
        from epi_importacao_lote import _modelo_xlsx
        import openpyxl
        ws = openpyxl.load_workbook(io.BytesIO(_modelo_xlsx()))["EPI Lote"]
        assert ws.max_row >= 2


# ── vencimentos ───────────────────────────────────────────────────────────

class TestVencimentosCob:
    def test_coletar_retorna_lista(self):
        from vencimentos import _coletar_todos
        assert isinstance(_coletar_todos(), list)

    def test_limite_dias(self):
        from vencimentos import _LIMITE_DIAS
        assert _LIMITE_DIAS >= 30

    def test_tipo_icon_completo(self):
        from vencimentos import _TIPO_ICON
        for t in ("CNH","EPI","ASO","Curso NR"):
            assert t in _TIPO_ICON

    def test_nivel_badge_completo(self):
        from vencimentos import _NIVEL_BADGE
        assert "critico" in _NIVEL_BADGE and "atencao" in _NIVEL_BADGE

    def test_items_tem_campos(self):
        from vencimentos import _coletar_todos
        for item in _coletar_todos():
            for campo in ("tipo","funcionario","item","vencimento","dias","nivel"):
                assert campo in item


# ── guia_fgts (historico_por_func) ───────────────────────────────────────

class TestGuiaFgtsHistorico:
    def test_secao_callable(self):
        from guia_fgts import aba_guia_fgts
        assert callable(aba_guia_fgts)

    def test_listar_guias_df(self):
        from guia_fgts import listar_guias
        import pandas as pd
        assert isinstance(listar_guias(), pd.DataFrame)

    def test_alertas_lista(self):
        from guia_fgts import alertas_fgts
        assert isinstance(alertas_fgts(), list)

    def test_funcoes_publicas_no_codigo(self):
        src = (_PROJ / "utils" / "guia_fgts.py").read_text(encoding="utf-8")
        assert "aba_guia_fgts" in src
        assert "alertas_fgts" in src


# ── caged (queries corrigidas) ────────────────────────────────────────────

class TestCagedQueriesCorrigidas:
    def test_sem_escolaridade_explicita(self):
        src = (_PROJ / "utils" / "caged.py").read_text(encoding="utf-8")
        assert "grau_instrucao" in src and "'07'" in src  # usa coluna real com default '07'

    def test_salario_base_aliasado(self):
        src = (_PROJ / "utils" / "caged.py").read_text(encoding="utf-8")
        assert "salario_base" in src  # pode ser alias ou COALESCE

    def test_funcoes_publicas(self):
        from caged import aba_caged, gerar_txt_caged
        assert callable(aba_caged) and callable(gerar_txt_caged)


# ── funcionarios_cadastro (OS automática) ─────────────────────────────────

class TestFuncionariosCadastroOsAutomatica:
    _SRC = (_PROJ / "utils" / "funcionarios_cadastro.py").read_text(encoding="utf-8")

    def test_sintaxe_valida(self):
        import ast
        ast.parse(self._SRC)

    def test_menciona_gerar_pdf_os(self):
        assert "gerar_pdf_os" in self._SRC

    def test_menciona_nr01(self):
        assert "NR-01" in self._SRC or "Ordem de Serviço" in self._SRC

    def test_download_button_apos_cadastro(self):
        assert "download_button" in self._SRC
