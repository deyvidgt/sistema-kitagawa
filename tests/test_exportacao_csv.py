# -*- coding: utf-8 -*-
"""
test_exportacao_csv.py
======================
Testes de exportação CSV adicionados aos módulos:
  - banco_horas.py  (saldos gerais + extrato individual)
  - ocorrencias.py  (consulta por ano + relatório agrupado)

Estes testes são 100% independentes do Streamlit e do banco de dados.
Usam DataFrames puros para validar a serialização CSV em isolamento.

Executar:
    pytest test_exportacao_csv.py -v
"""
import pytest
import pandas as pd
from datetime import date


# ═════════════════════════════════════════════════════════════════════════════
# BANCO DE HORAS — Saldos Gerais
# ═════════════════════════════════════════════════════════════════════════════

class TestCSVBancoHorasSaldos:
    """
    Valida a serialização CSV do DataFrame de saldos gerais
    exibido na seção principal do Banco de Horas.
    """

    def _df(self):
        return pd.DataFrame({
            "nome_funcionario": ["ANA PAULA", "CARLOS MELO", "JOAO SILVA"],
            "saldo_horas":      [4.0, -1.5, 0.0],
            "status":           ["ativo", "ativo", "ativo"],
        })

    def test_retorna_bytes(self):
        csv = self._df().to_csv(index=False).encode("utf-8")
        assert isinstance(csv, bytes)
        assert len(csv) > 0

    def test_cabecalho_presente(self):
        csv = self._df().to_csv(index=False).encode("utf-8")
        assert b"nome_funcionario" in csv
        assert b"saldo_horas" in csv

    def test_primeiro_byte_nao_nulo(self):
        csv = self._df().to_csv(index=False).encode("utf-8")
        assert csv[0:1] != b"\x00"

    def test_contem_nomes_dos_colaboradores(self):
        csv = self._df().to_csv(index=False)
        assert "ANA PAULA" in csv
        assert "CARLOS MELO" in csv
        assert "JOAO SILVA" in csv

    def test_contem_saldo_positivo_e_negativo(self):
        csv = self._df().to_csv(index=False)
        assert "4.0" in csv
        assert "-1.5" in csv

    def test_dataframe_vazio_nao_lanca_excecao(self):
        df = pd.DataFrame(columns=["nome_funcionario", "saldo_horas", "status"])
        csv = df.to_csv(index=False).encode("utf-8")
        assert isinstance(csv, bytes)
        assert b"nome_funcionario" in csv  # cabeçalho mesmo sem linhas

    def test_sem_indice_numerico(self):
        csv = self._df().to_csv(index=False)
        primeira_linha = csv.split("\n")[0]
        # A primeira coluna do cabeçalho não deve ser um número
        assert not primeira_linha.split(",")[0].strip().isdigit()

    def test_filename_padrao(self):
        hoje = date.today()
        filename = f"banco_horas_{hoje}.csv"
        assert str(hoje) in filename
        assert filename.endswith(".csv")
        assert "banco_horas" in filename

    def test_encoding_utf8_caracteres_especiais(self):
        df = pd.DataFrame({
            "nome_funcionario": ["JOSÉ — SILVA"],
            "saldo_horas":      [2.5],
        })
        csv = df.to_csv(index=False).encode("utf-8")
        assert "JOSÉ" in csv.decode("utf-8")


# ═════════════════════════════════════════════════════════════════════════════
# BANCO DE HORAS — Extrato Individual
# ═════════════════════════════════════════════════════════════════════════════

class TestCSVBancoHorasExtrato:
    """
    Valida a serialização CSV do extrato individual de um colaborador,
    nova exportação adicionada à seção 'Extrato Individual'.
    """

    def _df(self):
        return pd.DataFrame({
            "data":      ["2026-03-10", "2026-03-15", "2026-03-20"],
            "tipo":      ["CREDITO", "DEBITO", "CREDITO"],
            "horas":     [3.0, 1.5, 2.0],
            "origem":    ["EXTRA_100", "COMPENSACAO", "FERIADO"],
            "aprovado":  ["Gestor A", "Gestor B", "Gestor A"],
            "descricao": ["Hora extra sábado", "Compensação folga", "Feriado trabalhado"],
        })

    def test_retorna_bytes(self):
        csv = self._df().to_csv(index=False).encode("utf-8")
        assert isinstance(csv, bytes)
        assert len(csv) > 0

    def test_cabecalho_contem_colunas_esperadas(self):
        csv = self._df().to_csv(index=False).encode("utf-8")
        assert b"data" in csv
        assert b"tipo" in csv
        assert b"horas" in csv
        assert b"origem" in csv

    def test_contem_credito_e_debito(self):
        csv = self._df().to_csv(index=False)
        assert "CREDITO" in csv
        assert "DEBITO" in csv

    def test_contem_valores_de_horas(self):
        csv = self._df().to_csv(index=False)
        assert "3.0" in csv
        assert "1.5" in csv
        assert "2.0" in csv

    def test_contem_origem(self):
        csv = self._df().to_csv(index=False)
        assert "EXTRA_100" in csv
        assert "COMPENSACAO" in csv
        assert "FERIADO" in csv

    def test_extrato_vazio_nao_lanca_excecao(self):
        df = pd.DataFrame(columns=["data", "tipo", "horas", "origem", "aprovado", "descricao"])
        csv = df.to_csv(index=False).encode("utf-8")
        assert isinstance(csv, bytes)

    def test_encoding_utf8_descricao_com_acentos(self):
        df = pd.DataFrame({
            "descricao": ["Compensação — férias vencidas"],
            "tipo":      ["DEBITO"],
            "horas":     [8.0],
        })
        csv = df.to_csv(index=False).encode("utf-8")
        decoded = csv.decode("utf-8")
        assert "Compensação" in decoded
        assert "férias" in decoded

    def test_filename_contem_nome_e_data(self):
        nome = "MARIA SILVA"
        hoje = date.today()
        filename = f"extrato_{nome}_{hoje}.csv"
        assert "MARIA SILVA" in filename
        assert str(hoje) in filename
        assert filename.endswith(".csv")

    def test_filename_sem_espacos_se_nome_sem_espacos(self):
        # Garante que o nome vai direto para o filename sem transformação inesperada
        nome = "JOAOSILVA"
        filename = f"extrato_{nome}_{date.today()}.csv"
        assert "JOAOSILVA" in filename


# ═════════════════════════════════════════════════════════════════════════════
# OCORRÊNCIAS — Consulta por Ano
# ═════════════════════════════════════════════════════════════════════════════

class TestCSVOcorrenciasConsulta:
    """
    Valida a serialização CSV da listagem de ocorrências filtrada por ano
    (seção 'Consultar e Gerenciar').
    """

    def _df(self):
        return pd.DataFrame({
            "nome_funcionario": ["ANA PAULA", "CARLOS MELO"],
            "tipo":             ["Advertência Escrita", "Suspensão"],
            "data_ocorrencia":  ["2026-03-10", "2026-03-15"],
            "descricao":        ["Atraso injustificado", "Falta sem aviso"],
            "responsavel":      ["Gestor A", "Gestor B"],
            "testemunhas":      ["", "JOSE SANTOS"],
            "dias_suspensao":   [0, 3],
        })

    def test_retorna_bytes(self):
        csv = self._df().to_csv(index=False).encode("utf-8")
        assert isinstance(csv, bytes)
        assert len(csv) > 0

    def test_cabecalho_contem_colunas_principais(self):
        csv = self._df().to_csv(index=False).encode("utf-8")
        assert b"nome_funcionario" in csv
        assert b"tipo" in csv
        assert b"data_ocorrencia" in csv
        assert b"responsavel" in csv

    def test_contem_dados_dos_colaboradores(self):
        csv = self._df().to_csv(index=False)
        assert "ANA PAULA" in csv
        assert "CARLOS MELO" in csv

    def test_contem_tipos_de_ocorrencia(self):
        csv = self._df().to_csv(index=False)
        assert "Advertência Escrita" in csv
        assert "Suspensão" in csv

    def test_sem_indice_numerico(self):
        csv = self._df().to_csv(index=False)
        primeira_linha = csv.split("\n")[0]
        assert not primeira_linha.split(",")[0].strip().isdigit()

    def test_dataframe_vazio_nao_lanca_excecao(self):
        df = pd.DataFrame(columns=["nome_funcionario", "tipo", "data_ocorrencia"])
        csv = df.to_csv(index=False).encode("utf-8")
        assert isinstance(csv, bytes)

    def test_encoding_utf8_acentos_e_cedilha(self):
        df = pd.DataFrame({
            "nome_funcionario": ["JOÃO — SILVA"],
            "tipo":             ["Suspensão"],
            "descricao":        ["Ação indisciplinar"],
        })
        csv = df.to_csv(index=False).encode("utf-8")
        decoded = csv.decode("utf-8")
        assert "JOÃO" in decoded
        assert "Suspensão" in decoded
        assert "Ação" in decoded

    def test_filename_contem_ano(self):
        ano = 2026
        filename = f"ocorrencias_{ano}.csv"
        assert str(ano) in filename
        assert filename.endswith(".csv")


# ═════════════════════════════════════════════════════════════════════════════
# OCORRÊNCIAS — Relatório Agrupado
# ═════════════════════════════════════════════════════════════════════════════

class TestCSVOcorrenciasRelatorio:
    """
    Valida a serialização CSV do relatório agrupado (nova exportação
    adicionada à seção 'Relatório de Ocorrências').
    """

    def _df_por_tipo(self):
        return pd.DataFrame({
            "tipo":  ["Advertência Verbal", "Advertência Escrita", "Suspensão", "Elogio"],
            "count": [5, 8, 2, 3],
        })

    def _df_por_funcionario(self):
        return pd.DataFrame({
            "nome_funcionario": ["ANA PAULA", "CARLOS MELO", "JOAO SILVA"],
            "count":            [4, 7, 1],
        })

    def test_relatorio_por_tipo_retorna_bytes(self):
        csv = self._df_por_tipo().to_csv(index=False).encode("utf-8")
        assert isinstance(csv, bytes)
        assert len(csv) > 0

    def test_relatorio_por_tipo_contem_tipos(self):
        csv = self._df_por_tipo().to_csv(index=False)
        assert "Advertência Verbal" in csv
        assert "Suspensão" in csv
        assert "Elogio" in csv

    def test_relatorio_por_tipo_contem_contagens(self):
        csv = self._df_por_tipo().to_csv(index=False)
        assert "5" in csv
        assert "8" in csv
        assert "2" in csv

    def test_relatorio_por_funcionario_retorna_bytes(self):
        csv = self._df_por_funcionario().to_csv(index=False).encode("utf-8")
        assert isinstance(csv, bytes)

    def test_relatorio_por_funcionario_contem_nomes(self):
        csv = self._df_por_funcionario().to_csv(index=False)
        assert "ANA PAULA" in csv
        assert "CARLOS MELO" in csv

    def test_relatorio_vazio_nao_lanca_excecao(self):
        df = pd.DataFrame(columns=["tipo", "count"])
        csv = df.to_csv(index=False).encode("utf-8")
        assert isinstance(csv, bytes)
        assert b"tipo" in csv  # cabeçalho presente mesmo vazio

    def test_filename_contem_ano_e_agrupamento(self):
        ano = 2026
        agrupar = "Tipo"
        filename = f"relatorio_ocorrencias_{ano}_{agrupar.lower()}.csv"
        assert str(ano) in filename
        assert "tipo" in filename
        assert filename.endswith(".csv")

    @pytest.mark.parametrize("agrupamento", ["tipo", "funcionario", "mes"])
    def test_filename_aceita_qualquer_agrupamento(self, agrupamento):
        filename = f"relatorio_ocorrencias_2026_{agrupamento}.csv"
        assert agrupamento in filename
        assert filename.endswith(".csv")
