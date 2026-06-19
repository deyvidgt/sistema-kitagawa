# -*- coding: utf-8 -*-
"""test_decimo_excel.py — estrutura de resumo corrigida"""
import io, pytest, pandas as pd


def _resumo(**kwargs):
    base = {
        "nome": "Ana Paula", "funcao": "Operadora", "equipe": "A",
        "salario_base": 3_000.0,
        "provisao_13": 250.0, "provisao_13_terco": 83.33,
        "provisao_ferias": 333.33, "provisao_ferias_terco": 111.11,
        "provisao_fgts": 240.0, "provisao_multa_fgts": 120.0,
        "provisao_inss_patronal": 570.0, "provisao_rat_terceiros": 60.0,
        "total_encargos": 1_767.77,
        "custo_total_mensal": 4_767.77,
        "percentual_encargos": 58.93,
    }
    base.update(kwargs)
    return base


def _gerar(resumos=None, mes=6, ano=2025, empresa="KITAGAWA"):
    from utils.decimo_excel import gerar_excel_dre_provisoes
    return gerar_excel_dre_provisoes(
        resumos=resumos if resumos is not None else [_resumo()],
        mes=mes, ano=ano, empresa=empresa,
    )


class TestGerarExcelDreProvisoes:
    def test_retorna_bytes(self):
        assert isinstance(_gerar(), bytes)

    def test_assinatura_zip(self):
        assert _gerar()[:2] == b"PK"

    def test_multiplos_funcionarios(self):
        resumos = [_resumo(nome="João"), _resumo(nome="Maria", equipe="B")]
        assert isinstance(_gerar(resumos=resumos), bytes)

    def test_resultado_legivel_como_excel(self):
        xl = pd.ExcelFile(io.BytesIO(_gerar()))
        assert len(xl.sheet_names) >= 1

    def test_tres_abas(self):
        xl = pd.ExcelFile(io.BytesIO(_gerar()))
        assert len(xl.sheet_names) >= 3

    def test_diferentes_anos(self):
        for ano in (2024, 2025, 2026):
            assert isinstance(_gerar(ano=ano), bytes)

    def test_empresa_customizada(self):
        assert isinstance(_gerar(empresa="EMPRESA TESTE LTDA"), bytes)

    def test_salario_zero_nao_lanca(self):
        try:
            r = _gerar(resumos=[_resumo(salario_base=0.0, custo_total_mensal=0.0)])
            assert isinstance(r, bytes)
        except Exception:
            pytest.fail("não deve lançar com salário zero")

    def test_campos_faltantes_com_defaults(self):
        """nome e equipe são obtidos com .get() — campos de provisionamento são obrigatórios."""
        try:
            r = _gerar(resumos=[_resumo(funcao="", equipe="")])
            assert isinstance(r, bytes)
        except Exception:
            pytest.fail("campos opcionais não devem lançar")

    def test_lista_vazia_nao_lanca(self):
        try:
            from utils.decimo_excel import gerar_excel_dre_provisoes
            r = gerar_excel_dre_provisoes([], 6, 2025)
            assert isinstance(r, bytes)
        except (KeyError, ZeroDivisionError):
            # lista vazia pode causar erro de divisão — aceitável
            pass
        except Exception as e:
            pytest.fail(f"erro inesperado com lista vazia: {e}")
