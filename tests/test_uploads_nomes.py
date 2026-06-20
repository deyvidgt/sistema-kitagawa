# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

from utils.uploads_nomes import (
    gerar_nome_aso,
    gerar_nome_folha_ponto,
    gerar_nome_guia_fgts,
    gerar_nome_ordem_servico,
    gerar_nome_periodico,
    gerar_nome_cnh,
    _sanitizar,
)


class TestSanitizar:
    def test_remove_espacos(self):
        # _sanitizar strips non-ASCII; test with ASCII-only name
        assert _sanitizar("Ana Silva") == "Ana_Silva"

    def test_remove_pontos(self):
        assert "." not in _sanitizar("arquivo.txt")

    def test_mantém_alfanumerico(self):
        r = _sanitizar("abc123")
        assert r == "abc123"

    def test_mantém_underscore(self):
        r = _sanitizar("a_b_c")
        assert r == "a_b_c"

    def test_espaco_vira_underscore(self):
        r = _sanitizar("Carlos Silva")
        assert r == "Carlos_Silva"


class TestGerarNomeAso:
    def test_admissional_padrao(self):
        r = gerar_nome_aso("João Silva")
        assert r == "João_ASO_adm.pdf"

    def test_periódico(self):
        r = gerar_nome_aso("Maria Santos", "ASO Periódico")
        assert r == "Maria_ASO_per.pdf"

    def test_demissional(self):
        r = gerar_nome_aso("Carlos Souza", "ASO Demissional")
        assert r == "Carlos_ASO_dem.pdf"

    def test_nome_com_preposicao_pula(self):
        # "Vitor Manoel Maciel de Jesus" → primeiro non-preposição = "Vitor"
        r = gerar_nome_aso("Vitor Manoel de Jesus", "ASO Admissional")
        assert r.startswith("Vitor_")

    def test_extensao_pdf(self):
        r = gerar_nome_aso("Ana")
        assert r.endswith(".pdf")

    def test_tipo_invalido_usa_adm(self):
        r = gerar_nome_aso("Ana", "Tipo Desconhecido")
        assert "_ASO_adm.pdf" in r


class TestGerarNomeFolhaPonto:
    def test_formato(self):
        r = gerar_nome_folha_ponto("João Silva", 6, 2026)
        assert r == "João_FolhaPonto_2026_06.pdf"

    def test_mes_com_zero(self):
        r = gerar_nome_folha_ponto("Ana", 1, 2026)
        assert "2026_01" in r

    def test_extensao_pdf(self):
        assert gerar_nome_folha_ponto("X", 3, 2026).endswith(".pdf")

    def test_usa_primeiro_nome(self):
        r = gerar_nome_folha_ponto("Carlos Eduardo Ferreira", 9, 2025)
        assert r.startswith("Carlos_")


class TestGerarNomeGuiaFGTS:
    def test_formato(self):
        r = gerar_nome_guia_fgts("João", 6, 2026)
        assert r == "João_FGTS_2026_06.pdf"

    def test_mes_dois_digitos(self):
        r = gerar_nome_guia_fgts("Ana", 3, 2026)
        assert "_2026_03" in r


class TestGerarNomeOrdemServico:
    def test_com_numero(self):
        r = gerar_nome_ordem_servico("João", "0042")
        assert r == "João_OS_0042.pdf"

    def test_sem_numero_usa_data(self):
        r = gerar_nome_ordem_servico("Ana")
        assert "Ana_OS_" in r
        assert r.endswith(".pdf")

    def test_extensao_pdf(self):
        assert gerar_nome_ordem_servico("X", "001").endswith(".pdf")


class TestGerarNomePeriodico:
    def test_formato(self):
        r = gerar_nome_periodico("Maria", "Audiometria", 2026)
        assert r == "Maria_Periodico_Audiometria_2026.pdf"

    def test_tipo_com_espaco(self):
        r = gerar_nome_periodico("João", "Exame de Sangue", 2025)
        assert "Exame_de_Sangue" in r


class TestGerarNomeCnh:
    def test_formato(self):
        r = gerar_nome_cnh("Pedro")
        assert r == "Pedro_CNH.pdf"

    def test_usa_primeiro_nome(self):
        r = gerar_nome_cnh("Ana Clara Santos")
        assert r == "Ana_CNH.pdf"

    def test_extensao_pdf(self):
        assert gerar_nome_cnh("X").endswith(".pdf")
