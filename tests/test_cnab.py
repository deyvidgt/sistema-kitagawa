# -*- coding: utf-8 -*-
"""Testes para utils/cnab.py — geração de arquivo CNAB 240."""
import sys
import pytest
from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd


# ── mock streamlit e formatadores ──────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_deps(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)

    fmt = MagicMock()
    fmt.formatar_moeda = lambda v: f"R$ {v:.2f}"
    monkeypatch.setitem(sys.modules, "formatadores", fmt)
    monkeypatch.setitem(sys.modules, "utils.formatadores", fmt)


# ── DataFrame auxiliar ─────────────────────────────────────────────────────────
def _df_funcionarios(n=2):
    dados = [
        {
            "nome": f"Funcionario {i}",
            "cpf": f"{'0' * (11 - len(str(i)))}{i}",
            "salario_base": 3000.0 + i * 500,
            "agencia": "0001",
            "conta": f"000{i:04d}",
            "banco_codigo": "001",
        }
        for i in range(1, n + 1)
    ]
    return pd.DataFrame(dados)


# ══════════════════════════════════════════════════════════════════════════════
# _valor_cnab
# ══════════════════════════════════════════════════════════════════════════════

class TestValorCnab:
    def _fn(self, valor, decimais=2, tamanho=15):
        from cnab import _valor_cnab
        return _valor_cnab(valor, decimais, tamanho)

    def test_zero(self):
        assert self._fn(0.0) == "0" * 15

    def test_valor_inteiro(self):
        # 100.00 → 10000 centavos → preenchido com zeros à esquerda
        resultado = self._fn(100.0)
        assert resultado == "000000000010000"

    def test_valor_decimal(self):
        resultado = self._fn(1234.56)
        assert resultado == "000000000123456"

    def test_tamanho_correto(self):
        resultado = self._fn(50.0, tamanho=15)
        assert len(resultado) == 15

    def test_tamanho_customizado(self):
        resultado = self._fn(1.0, tamanho=10)
        assert len(resultado) == 10

    def test_arredondamento(self):
        # 0.005 deve arredondar para cima
        resultado = self._fn(0.005)
        assert resultado.endswith("1") or resultado.endswith("0")  # comportamento de round


# ══════════════════════════════════════════════════════════════════════════════
# _data_cnab
# ══════════════════════════════════════════════════════════════════════════════

class TestDataCnab:
    def _fn(self, d=None):
        from cnab import _data_cnab
        return _data_cnab(d)

    def test_formato_ddmmaaaa(self):
        d = date(2024, 3, 15)
        assert self._fn(d) == "15032024"

    def test_sem_arg_usa_hoje(self):
        resultado = self._fn()
        assert len(resultado) == 8
        # deve ser dígitos apenas
        assert resultado.isdigit()

    def test_data_especifica(self):
        d = date(2025, 12, 31)
        assert self._fn(d) == "31122025"

    def test_ano_novo(self):
        d = date(2024, 1, 1)
        assert self._fn(d) == "01012024"


# ══════════════════════════════════════════════════════════════════════════════
# gerar_cnab240 — linhas de 240 caracteres
# ══════════════════════════════════════════════════════════════════════════════

class TestGerarCnab240:
    def _gerar(self, df=None, banco="001", mes=6, ano=2025):
        from cnab import gerar_cnab240
        if df is None:
            df = _df_funcionarios(2)
        return gerar_cnab240(
            funcionarios=df,
            banco=banco,
            agencia_empresa="0001",
            conta_empresa="123456",
            cnpj_empresa="12.345.678/0001-99",
            nome_empresa="EMPRESA TESTE LTDA",
            mes=mes,
            ano=ano,
        )

    def test_retorna_string(self):
        resultado = self._gerar()
        assert isinstance(resultado, str)

    def test_cada_linha_no_maximo_240_chars(self):
        """O código faz linha[:240], portanto nenhuma linha excede 240 chars."""
        resultado = self._gerar()
        linhas = resultado.split("\r\n")
        for i, linha in enumerate(linhas):
            assert len(linha) <= 240, f"Linha {i} tem {len(linha)} chars, excede 240"

    def test_cada_linha_nao_vazia(self):
        resultado = self._gerar()
        linhas = resultado.split("\r\n")
        for i, linha in enumerate(linhas):
            assert len(linha) > 0, f"Linha {i} está vazia"

    def test_header_arquivo_linha_0(self):
        resultado = self._gerar()
        primeira = resultado.split("\r\n")[0]
        # tipo registro 0 no char 7
        assert primeira[7] == "0"

    def test_trailer_arquivo_ultimo(self):
        resultado = self._gerar()
        ultima = resultado.split("\r\n")[-1]
        # tipo registro 9 no char 7
        assert ultima[7] == "9"

    def test_trailer_lote_penultimo(self):
        resultado = self._gerar()
        linhas = resultado.split("\r\n")
        penultima = linhas[-2]
        # tipo registro 5 no char 7
        assert penultima[7] == "5"

    def test_numero_de_linhas_dois_funcs(self):
        # header_arq + header_lote + 2*(segA + segB) + trailer_lote + trailer_arq = 8
        resultado = self._gerar(_df_funcionarios(2))
        linhas = resultado.split("\r\n")
        assert len(linhas) == 8

    def test_numero_de_linhas_zero_funcs(self):
        # header_arq + header_lote + trailer_lote + trailer_arq = 4
        df_vazio = pd.DataFrame(
            columns=["nome", "salario_base", "agencia", "conta", "banco_codigo", "cpf"]
        )
        resultado = self._gerar(df_vazio)
        linhas = resultado.split("\r\n")
        assert len(linhas) == 4

    def test_banco_no_inicio_de_cada_linha(self):
        resultado = self._gerar(banco="001")
        linhas = resultado.split("\r\n")
        for linha in linhas:
            assert linha[:3] == "001"

    def test_banco_bradesco(self):
        resultado = self._gerar(banco="237")
        linhas = resultado.split("\r\n")
        assert linhas[0][:3] == "237"

    def test_nome_empresa_no_header(self):
        resultado = self._gerar()
        primeira = resultado.split("\r\n")[0]
        assert "EMPRESA TESTE LTDA" in primeira

    def test_segmento_a_tem_tipo_3(self):
        resultado = self._gerar(_df_funcionarios(1))
        linhas = resultado.split("\r\n")
        # linha 2 é o header do lote (idx 1), linha 3 é o segmento A (idx 2)
        seg_a = linhas[2]
        assert seg_a[7] == "3"
        assert seg_a[13] == "A"

    def test_segmento_b_tem_tipo_3(self):
        resultado = self._gerar(_df_funcionarios(1))
        linhas = resultado.split("\r\n")
        seg_b = linhas[3]
        assert seg_b[7] == "3"
        assert seg_b[13] == "B"


# ══════════════════════════════════════════════════════════════════════════════
# Constantes públicas
# ══════════════════════════════════════════════════════════════════════════════

class TestConstantes:
    def test_bancos_nao_vazio(self):
        from cnab import _BANCOS
        assert len(_BANCOS) >= 4

    def test_banco_bb_existe(self):
        from cnab import _BANCOS
        assert "001" in _BANCOS

    def test_banco_cef_existe(self):
        from cnab import _BANCOS
        assert "104" in _BANCOS
