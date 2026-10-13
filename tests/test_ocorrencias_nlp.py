# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

from utils.ocorrencias_nlp import _classificar_regras, _TIPOS_VALIDOS, _GRAVIDADES_VALIDAS


class TestEstruturaRetorno:
    def test_chaves_presentes(self):
        r = _classificar_regras("funcionário sofreu acidente")
        for k in ("tipo", "gravidade", "acao_recomendada", "justificativa", "fonte"):
            assert k in r

    def test_tipo_valido(self):
        r = _classificar_regras("qualquer texto")
        assert r["tipo"] in _TIPOS_VALIDOS

    def test_gravidade_valida(self):
        r = _classificar_regras("qualquer texto")
        assert r["gravidade"] in _GRAVIDADES_VALIDAS

    def test_fonte_regras(self):
        r = _classificar_regras("qualquer texto")
        assert r["fonte"] == "regras"


class TestClassificacaoAcidente:
    def test_acidente_tipo(self):
        r = _classificar_regras("funcionário sofreu acidente na máquina")
        assert r["tipo"] == "acidente_trabalho"

    def test_acidente_gravidade_critica(self):
        r = _classificar_regras("houve um acidente grave")
        assert r["gravidade"] == "critica"

    def test_lesao_acidente(self):
        r = _classificar_regras("lesão na mão esquerda")
        assert r["tipo"] == "acidente_trabalho"

    def test_obito_acidente(self):
        r = _classificar_regras("ocorreu um óbito no trabalho")
        assert r["tipo"] == "acidente_trabalho"


class TestClassificacaoEPI:
    def test_epi_tipo(self):
        r = _classificar_regras("funcionário não estava usando EPI")
        assert r["tipo"] == "epi_seguranca"

    def test_capacete_epi(self):
        r = _classificar_regras("sem capacete na área de risco")
        assert r["tipo"] == "epi_seguranca"

    def test_epi_gravidade_alta(self):
        r = _classificar_regras("sem luva na área química")
        assert r["gravidade"] == "alta"


class TestClassificacaoFaltas:
    def test_falta_tipo(self):
        # regex: "falta" (substring) — "teve falta" contém "falta"
        r = _classificar_regras("teve falta no trabalho")
        assert r["tipo"] == "faltas_atrasos"

    def test_atraso_tipo(self):
        # regex: "atraso" (substring) — "registrou atraso" contém "atraso"
        r = _classificar_regras("registrou atraso de 30 minutos")
        assert r["tipo"] == "faltas_atrasos"

    def test_ausencia_tipo(self):
        r = _classificar_regras("ausência não justificada")
        assert r["tipo"] == "faltas_atrasos"


class TestClassificacaoConflito:
    def test_agressao_tipo(self):
        r = _classificar_regras("agressão verbal entre colegas")
        assert r["tipo"] == "conflito_interpessoal"

    def test_assedio_tipo(self):
        r = _classificar_regras("relato de assédio moral")
        assert r["tipo"] == "conflito_interpessoal"

    def test_briga_tipo(self):
        r = _classificar_regras("briga no refeitório")
        assert r["tipo"] == "conflito_interpessoal"


class TestClassificacaoDano:
    def test_dano_patrimonio(self):
        r = _classificar_regras("quebrou equipamento do trator")
        assert r["tipo"] == "dano_patrimonio"

    def test_furto_patrimonio(self):
        r = _classificar_regras("furto de ferramenta")
        assert r["tipo"] == "dano_patrimonio"


class TestClassificacaoDesempenho:
    def test_desempenho_tipo(self):
        r = _classificar_regras("queda no desempenho e produtividade")
        assert r["tipo"] == "desempenho"

    def test_meta_desempenho(self):
        r = _classificar_regras("não atingiu a meta do mês")
        assert r["tipo"] == "desempenho"


class TestFallback:
    def test_texto_sem_palavras_chave(self):
        r = _classificar_regras("ocorrência diversa sem categoria específica")
        assert r["tipo"] == "outros"
        assert r["gravidade"] == "baixa"

    def test_string_vazia(self):
        r = _classificar_regras("")
        assert r["tipo"] == "outros"

    def test_case_insensitive(self):
        r = _classificar_regras("ACIDENTE DE TRABALHO GRAVE")
        assert r["tipo"] == "acidente_trabalho"


class TestTipoParaTela:
    """A sugestão do classificador vira um tipo que existe na tela de Ocorrências."""

    def test_mapeia_para_tipos_da_tela(self):
        try:
            from utils.ocorrencias_nlp import tipo_para_tela, _TIPOS_VALIDOS
            from utils.ocorrencias_db import TIPOS_OCORRENCIA
        except ImportError:
            from ocorrencias_nlp import tipo_para_tela, _TIPOS_VALIDOS
            from ocorrencias_db import TIPOS_OCORRENCIA
        for t in _TIPOS_VALIDOS:
            assert tipo_para_tela({"tipo": t}) in TIPOS_OCORRENCIA

    def test_faltas_e_atrasos(self):
        try:
            from utils.ocorrencias_nlp import tipo_para_tela
        except ImportError:
            from ocorrencias_nlp import tipo_para_tela
        assert tipo_para_tela({"tipo": "faltas_atrasos"}, "chegou atrasado 3 vezes") == "Atraso Recorrente"
        assert tipo_para_tela({"tipo": "faltas_atrasos"}, "não compareceu") == "Falta Injustificada"
        assert tipo_para_tela({"tipo": "acidente_trabalho"}) == "Acidente de Trabalho"
        assert tipo_para_tela({}) == "Ocorrência Geral"
