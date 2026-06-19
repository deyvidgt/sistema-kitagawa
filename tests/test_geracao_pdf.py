# -*- coding: utf-8 -*-
"""
test_geracao_pdf.py
====================
Testes para módulos de geração de PDF:
  • ocorrencias_pdf (gerar_termo_advertencia, gerar_boletinho_pdf)
  • epi_pdf (gerar_ficha_epi_pdf)
  • pdf_folha (gerar_espelho_ponto, gerar_folha_pagamento)
"""
import pytest
import pandas as pd
from datetime import date, time


# ─────────────────────────────────────────────────────────────────────────────
# ocorrencias_pdf
# ─────────────────────────────────────────────────────────────────────────────
class TestOcorrenciasPdf:
    def _dados_func(self):
        return {"nome": "JOÃO DA SILVA", "funcao": "Operador", "matricula": "001"}

    def _ocorrencia(self, tipo="Advertência Escrita", dias=0):
        return {
            "tipo": tipo,
            "gravidade": "Leve",
            "data_ocorrencia": "2026-01-10",
            "descricao": "Atraso sem justificativa",
            "artigo_violado": "Art. 482 CLT",
            "medida": "Advertência",
            "dias_suspensao": dias,
            "ciencia_funcionario": True,
            "responsavel_rh": "Maria Gestora",
            "testemunha_1": "",
            "testemunha_2": "",
        }

    def test_gerar_termo_retorna_bytes(self):
        from utils.ocorrencias_pdf import gerar_termo_advertencia
        b = gerar_termo_advertencia(self._dados_func(), self._ocorrencia())
        assert isinstance(b, bytes) and len(b) > 500

    def test_gerar_termo_com_suspensao(self):
        from utils.ocorrencias_pdf import gerar_termo_advertencia
        b = gerar_termo_advertencia(self._dados_func(), self._ocorrencia("Suspensão", 1))
        assert isinstance(b, bytes) and len(b) > 0

    def test_gerar_boletinho_retorna_bytes(self):
        from utils.ocorrencias_pdf import gerar_boletinho_pdf
        dados = {
            "nome_funcionario": "PEDRO ALVES",
            "tipo": "Advertência Verbal",
            "data_ocorrencia": "2026-03-01",
            "descricao": "Descumprimento de norma",
            "responsavel_rh": "Gestora RH",
        }
        b = gerar_boletinho_pdf(dados)
        assert isinstance(b, bytes) and len(b) > 0

    def test_gerar_boletinho_campos_faltantes(self):
        from utils.ocorrencias_pdf import gerar_boletinho_pdf
        b = gerar_boletinho_pdf({})
        assert isinstance(b, bytes)


class TestEpiPdf:
    def _entregas(self):
        return [
            {"descricao": "Capacete", "ca": "12345", "quantidade": 1,
             "data_entrega": "2026-01-10", "data_vencimento_ca": "2028-01-10"},
            {"descricao": "Luva de raspa", "ca": "67890", "quantidade": 2,
             "data_entrega": "2026-01-10", "data_vencimento_ca": "2027-06-01"},
        ]

    def test_gerar_ficha_retorna_bytes(self):
        from utils.epi_pdf import gerar_ficha_epi_pdf
        b = gerar_ficha_epi_pdf("CARLOS SOUZA", "Operador", "Produção", "0042", self._entregas())
        assert isinstance(b, bytes) and len(b) > 500

    def test_gerar_ficha_sem_epis(self):
        from utils.epi_pdf import gerar_ficha_epi_pdf
        b = gerar_ficha_epi_pdf("ANA", "Técnica", "TI", "001", [])
        assert isinstance(b, bytes)

    def test_gerar_ficha_acentos(self):
        from utils.epi_pdf import gerar_ficha_epi_pdf
        b = gerar_ficha_epi_pdf("ÂNGELA GONÇALVES", "Técnica", "Qualidade", "002", self._entregas())
        assert isinstance(b, bytes)


# ─────────────────────────────────────────────────────────────────────────────
# pdf_folha — gerar_espelho_ponto
# ─────────────────────────────────────────────────────────────────────────────
class TestPdfFolha:
    def _dados_func(self):
        return {
            "nome": "MARIA COSTA",
            "funcao": "Analista",
            "turno": "T.A",
            "salario_base": 3000.0,
            "tipo_escala": "5X2",
            "data_admissao": "2022-03-01",
        }

    def _df_ponto(self):
        return pd.DataFrame([
            {
                "data": "2026-04-01",
                "entrada": "08:00",
                "almoco_ida": "12:00",
                "almoco_retorno": "13:00",
                "saida": "17:00",
                "total_horas": 8.0,
                "normal": 8.0,
                "extra_50": 0.0,
                "extra_100": 0.0,
            }
        ] * 22)

    def test_gerar_espelho_retorna_bytes(self):
        from utils.pdf_folha import gerar_espelho_ponto
        b = gerar_espelho_ponto(
            self._df_ponto(), self._dados_func(), mes=4, ano=2026
        )
        assert isinstance(b, bytes) and len(b) > 500

    def test_gerar_espelho_df_vazio(self):
        from utils.pdf_folha import gerar_espelho_ponto
        b = gerar_espelho_ponto(
            pd.DataFrame(), self._dados_func(), mes=1, ano=2026
        )
        assert isinstance(b, bytes)

    def test_gerar_folha_pagamento_retorna_bytes(self):
        from utils.pdf_folha import gerar_folha_pagamento
        from utils.calculos_pagamento import calcular_pagamento
        resultado_pag = calcular_pagamento(self._df_ponto(), 3000.0)
        b = gerar_folha_pagamento(
            dados_func=self._dados_func(),
            resultado_pag=resultado_pag,
            mes=4, ano=2026,
        )
        assert isinstance(b, bytes) and len(b) > 500

    def test_gerar_folha_com_descontos(self):
        from utils.pdf_folha import gerar_folha_pagamento
        from utils.calculos_pagamento import calcular_pagamento
        resultado_pag = calcular_pagamento(self._df_ponto(), 3000.0)
        b = gerar_folha_pagamento(
            dados_func=self._dados_func(),
            resultado_pag=resultado_pag,
            mes=4, ano=2026,
            descontos=[{"descricao": "INSS", "valor": 220.0}],
        )
        assert isinstance(b, bytes) and len(b) > 0
