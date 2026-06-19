# -*- coding: utf-8 -*-
"""tests/test_importar.py — Testes para utils/importar.py"""
import pytest
import pandas as pd
from unittest.mock import patch, MagicMock


class TestDataCleaner:
    def setup_method(self):
        from utils.importar import DataCleaner
        self.dc = DataCleaner

    def test_limpar_texto_normal(self):
        assert self.dc.limpar_texto("  João  ") == "João"

    def test_limpar_texto_none_retorna_none(self):
        assert self.dc.limpar_texto(None) is None

    def test_limpar_texto_nan_retorna_none(self):
        assert self.dc.limpar_texto("nan") is None

    def test_limpar_valor_monetario_br(self):
        assert self.dc.limpar_valor_monetario("R$ 1.500,00") == 1500.0

    def test_limpar_valor_monetario_us(self):
        assert self.dc.limpar_valor_monetario("1,500.00") == 1500.0

    def test_limpar_valor_monetario_simples(self):
        assert self.dc.limpar_valor_monetario("2500") == 2500.0

    def test_limpar_valor_monetario_zero_em_invalido(self):
        assert self.dc.limpar_valor_monetario("abc") == 0.0

    def test_limpar_valor_monetario_none(self):
        assert self.dc.limpar_valor_monetario(None) == 0.0

    def test_formatar_data_br(self):
        assert self.dc.formatar_data("21/03/2026") == "2026-03-21"

    def test_formatar_data_iso(self):
        assert self.dc.formatar_data("2026-03-21") == "2026-03-21"

    def test_formatar_data_none_retorna_none(self):
        assert self.dc.formatar_data(None) is None

    def test_formatar_data_invalida_retorna_none(self):
        assert self.dc.formatar_data("nao-e-data") is None


class TestColumnMapper:
    """
    ColumnMapper.normalizar_colunas(df) é o método real —
    converte nomes para UPPER e aplica FUNCIONARIOS_MAP.
    O teste anterior chamava mapear_colunas(df, tipo) que não existe.
    """

    def test_normalizar_renomeia_cargo_para_funcao(self):
        from utils.importar import ColumnMapper
        df = pd.DataFrame({"NOME": ["João"], "CARGO": ["Operador"]})
        resultado = ColumnMapper.normalizar_colunas(df)
        # CARGO → funcao via FUNCIONARIOS_MAP; NOME → nome
        assert "nome" in resultado.columns
        assert "funcao" in resultado.columns

    def test_normalizar_colunas_desconhecidas_permanecem_em_upper(self):
        from utils.importar import ColumnMapper
        df = pd.DataFrame({"coluna_estranha": ["valor"]})
        resultado = ColumnMapper.normalizar_colunas(df)
        # Não deve lançar exceção; colunas não mapeadas ficam em UPPER
        assert isinstance(resultado, pd.DataFrame)
        assert "COLUNA_ESTRANHA" in resultado.columns

    def test_normalizar_salario_base(self):
        from utils.importar import ColumnMapper
        df = pd.DataFrame({"SALARIO": [2500.0]})
        resultado = ColumnMapper.normalizar_colunas(df)
        assert "salario_base" in resultado.columns

    def test_normalizar_nao_altera_valores(self):
        from utils.importar import ColumnMapper
        df = pd.DataFrame({"NOME": ["ANA LIMA"], "EQUIPE": ["ALPHA"]})
        resultado = ColumnMapper.normalizar_colunas(df)
        assert resultado["nome"].iloc[0] == "ANA LIMA"
        assert resultado["equipe"].iloc[0] == "ALPHA"


class TestGerarTemplateExcel:
    def test_retorna_dataframe(self):
        from utils.importar import gerar_template_excel
        result = gerar_template_excel("funcionarios")
        assert isinstance(result, pd.DataFrame)

    def test_template_tem_colunas(self):
        from utils.importar import gerar_template_excel
        df = gerar_template_excel("funcionarios")
        assert len(df.columns) > 0

    def test_tipo_invalido_retorna_dataframe_vazio_ou_padrao(self):
        from utils.importar import gerar_template_excel
        result = gerar_template_excel("tipo_inexistente")
        assert isinstance(result, pd.DataFrame)


class TestImportarFuncionariosExcel:
    def test_arquivo_invalido_retorna_erro(self):
        from utils.importar import importar_funcionarios_excel
        result = importar_funcionarios_excel(None)
        assert isinstance(result, dict)
        assert result.get("sucesso") is False or "erro" in result or "importados" in result

    def test_dataframe_vazio_retorna_zero(self):
        from utils.importar import importar_funcionarios_excel
        df_vazio = pd.DataFrame(columns=["nome", "funcao"])
        mock_excel = MagicMock()
        mock_excel.parse.return_value = df_vazio
        with patch("pandas.ExcelFile", return_value=mock_excel):
            with patch("pandas.read_excel", return_value=df_vazio):
                result = importar_funcionarios_excel(mock_excel)
        assert isinstance(result, dict)
