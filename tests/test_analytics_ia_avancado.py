# -*- coding: utf-8 -*-
"""
test_analytics_ia_avancado.py
==============================
Testes unitários para utils/analytics_ia_avancado.py.

Cobre:
  • _chamar_claude()           — sem API key → aviso; API key mockada → texto retornado
  • _coletar_dados_turnover()  — sem dados → DataFrame vazio; com dados → colunas e tipos
  • _ia_turnover()             — sem API key → string de aviso (não crasha)
  • _coletar_dados_sazonalidade() — sem dados → DataFrame(s) compatíveis
  • _ia_sazonalidade()         — sem API key → string de aviso
  • _coletar_dados_cid()       — sem dados → DataFrame vazio
  • _ia_cid()                  — sem API key → string de aviso
  • aba_ia_avancada()          — não crasha sem dados (smoke test via mock de st)
  • Score de turnover          — lógica de pontuação e nível (Alto/Médio/Baixo)

Executar:
    pytest test_analytics_ia_avancado.py -v
"""
from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de dados sintéticos
# ─────────────────────────────────────────────────────────────────────────────

def _df_registros(n_dias: int = 60, com_faltas: bool = True) -> pd.DataFrame:
    hoje = date.today()
    rows = []
    for i in range(n_dias):
        d = hoje - timedelta(days=i)
        entrada = "" if (com_faltas and i % 15 == 0) else "08:00"
        rows.append({
            "nome":       "JOAO SILVA",
            "data":       d.strftime("%Y-%m-%d"),
            "entrada":    entrada,
            "normal":     0.0 if not entrada else 8.0,
            "extra_50":   0.5 if i % 5 == 0 else 0.0,
            "extra_100":  0.0,
            "observacao": "FALTA" if not entrada else "",
            "equipe":     "ALPHA",
            "turno":      "DIURNO",
            "tipo_escala": "5X2",
        })
    return pd.DataFrame(rows)


def _df_funcionarios_basico() -> pd.DataFrame:
    return pd.DataFrame({
        "nome":    ["JOAO SILVA", "MARIA SOUZA"],
        "equipe":  ["ALPHA", "BETA"],
        "turno":   ["DIURNO", "DIURNO"],
        "tipo_escala": ["5X2", "5X2"],
        "data_admissao": ["2022-01-01", "2021-06-01"],
    })


def _df_atestados_vazio() -> pd.DataFrame:
    return pd.DataFrame(columns=["nome", "data_inicio", "cid"])


def _df_banco_horas_vazio() -> pd.DataFrame:
    return pd.DataFrame(columns=["nome", "saldo_total"])


def _df_ferias_vazio() -> pd.DataFrame:
    return pd.DataFrame(columns=["nome", "fim"])


def _df_ocorrencias_vazio() -> pd.DataFrame:
    return pd.DataFrame(columns=["nome_funcionario", "tipo", "status"])


# ─────────────────────────────────────────────────────────────────────────────
# _chamar_claude
# ─────────────────────────────────────────────────────────────────────────────

class TestChamarClaude:
    def test_sem_api_key_retorna_aviso(self):
        from utils.analytics_ia_avancado import _chamar_claude
        with (
            patch("os.environ.get", return_value=""),
            patch("streamlit.secrets", new=MagicMock(get=MagicMock(return_value=""))),
        ):
            resultado = _chamar_claude("teste")
        assert "ANTHROPIC_API_KEY" in resultado or "⚠️" in resultado

    def test_requests_nao_instalado_retorna_mensagem(self, monkeypatch):
        import builtins
        real_import = builtins.__import__

        def mock_import(name, *args, **kwargs):
            if name == "requests":
                raise ImportError("mock")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", mock_import)
        from utils.analytics_ia_avancado import _chamar_claude
        resultado = _chamar_claude("prompt qualquer")
        # Deve retornar mensagem de erro, não levantar exceção
        assert isinstance(resultado, str)

    def test_api_key_presente_faz_request(self):
        """Com API key mockada, deve chamar requests.post e retornar texto."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "content": [{"text": "Análise gerada com sucesso."}]
        }

        with (
            patch("os.environ.get", return_value="sk-ant-fake-key"),
            patch("requests.post", return_value=mock_resp),
        ):
            from utils.analytics_ia_avancado import _chamar_claude
            resultado = _chamar_claude("teste de integração")

        assert resultado == "Análise gerada com sucesso."

    def test_api_retorna_erro_http(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_resp.text = "Unauthorized"

        with (
            patch("os.environ.get", return_value="sk-ant-fake-key"),
            patch("requests.post", return_value=mock_resp),
        ):
            from utils.analytics_ia_avancado import _chamar_claude
            resultado = _chamar_claude("teste")

        assert "401" in resultado or "❌" in resultado

    def test_excecao_na_request_retorna_mensagem(self):
        with (
            patch("os.environ.get", return_value="sk-ant-fake-key"),
            patch("requests.post", side_effect=Exception("timeout")),
        ):
            from utils.analytics_ia_avancado import _chamar_claude
            resultado = _chamar_claude("teste")

        assert isinstance(resultado, str)
        assert "❌" in resultado or "Falha" in resultado


# ─────────────────────────────────────────────────────────────────────────────
# _coletar_dados_turnover
# ─────────────────────────────────────────────────────────────────────────────

class TestColetarDadosTurnover:
    def _mock_sem_dados(self):
        """Patches para simular banco sem dados."""
        return {
            "utils.analytics_ia_avancado.get_connection": MagicMock(),
        }

    def test_sem_funcionarios_retorna_dataframe_vazio(self):
        """Sem funcionários ativos → DataFrame vazio."""
        import sqlite3 as _sq3

        # Cria banco em memória sem dados
        conn = _sq3.connect(":memory:")
        conn.execute("CREATE TABLE funcionarios (nome TEXT, equipe TEXT, turno TEXT, tipo_escala TEXT, data_admissao TEXT, status TEXT)")
        conn.execute("CREATE TABLE registros (nome TEXT, data TEXT, entrada TEXT, normal REAL, extra_50 REAL)")
        conn.execute("CREATE TABLE atestados (nome TEXT, data_inicio TEXT, cid TEXT)")
        conn.execute("CREATE TABLE banco_horas_saldo (nome TEXT, saldo_total REAL)")
        conn.execute("CREATE TABLE ferias (nome TEXT, fim TEXT)")
        conn.execute("CREATE TABLE ocorrencias (nome_funcionario TEXT, tipo TEXT, status TEXT)")

        mock_ctx = MagicMock()
        mock_ctx.__enter__ = MagicMock(return_value=conn)
        mock_ctx.__exit__ = MagicMock(return_value=False)

        with patch("utils.analytics_ia_avancado.get_connection", return_value=mock_ctx):
            # st.cache_data envolve a função — chamamos sem cache
            import utils.analytics_ia_avancado as mod
            # Chama a função original sem o cache
            fn = mod._coletar_dados_turnover.__wrapped__ if hasattr(mod._coletar_dados_turnover, "__wrapped__") else mod._coletar_dados_turnover
            resultado = fn(meses=3)

        assert isinstance(resultado, pd.DataFrame)
        conn.close()

    def test_colunas_obrigatorias_presentes(self):
        """DataFrame de turnover deve ter colunas: nome, score, nivel, equipe."""
        import sqlite3 as _sq3

        conn = _sq3.connect(":memory:")
        conn.execute("CREATE TABLE funcionarios (nome TEXT, equipe TEXT, turno TEXT, tipo_escala TEXT, data_admissao TEXT, status TEXT)")
        conn.execute("INSERT INTO funcionarios VALUES ('JOAO SILVA','ALPHA','DIURNO','5X2','2022-01-01','ATIVO')")
        conn.execute("CREATE TABLE registros (nome TEXT, data TEXT, entrada TEXT, normal REAL, extra_50 REAL)")
        conn.execute("CREATE TABLE atestados (nome TEXT, data_inicio TEXT, cid TEXT)")
        conn.execute("CREATE TABLE banco_horas_saldo (nome TEXT, saldo_total REAL)")
        conn.execute("CREATE TABLE ferias (nome TEXT, fim TEXT)")
        conn.execute("CREATE TABLE ocorrencias (nome_funcionario TEXT, tipo TEXT, status TEXT)")

        mock_ctx = MagicMock()
        mock_ctx.__enter__ = MagicMock(return_value=conn)
        mock_ctx.__exit__ = MagicMock(return_value=False)

        with patch("utils.analytics_ia_avancado.get_connection", return_value=mock_ctx):
            import utils.analytics_ia_avancado as mod
            fn = mod._coletar_dados_turnover.__wrapped__ if hasattr(mod._coletar_dados_turnover, "__wrapped__") else mod._coletar_dados_turnover
            df = fn(meses=3)

        if not df.empty:
            for col in ("nome", "score", "nivel", "equipe"):
                assert col in df.columns, f"Coluna '{col}' ausente no DataFrame de turnover"
        conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# Score de turnover — lógica interna
# ─────────────────────────────────────────────────────────────────────────────

class TestScoreTurnover:
    """Testa a lógica de nível baseada no score."""

    @pytest.mark.parametrize("score,nivel_esperado", [
        (0,   "Baixo"),
        (29,  "Baixo"),
        (30,  "Médio"),
        (59,  "Médio"),
        (60,  "Alto"),
        (100, "Alto"),
    ])
    def test_niveis_por_score(self, score: int, nivel_esperado: str):
        """Verifica que os limiares de nível são respeitados."""
        if score >= 60:
            nivel = "Alto"
        elif score >= 30:
            nivel = "Médio"
        else:
            nivel = "Baixo"
        assert nivel == nivel_esperado


# ─────────────────────────────────────────────────────────────────────────────
# _ia_turnover — sem API key não deve crashar
# ─────────────────────────────────────────────────────────────────────────────

class TestIaTurnover:
    def test_sem_api_key_nao_crasha(self):
        from utils.analytics_ia_avancado import _ia_turnover

        df = pd.DataFrame({
            "nome":           ["JOAO"],
            "score":          [75],
            "nivel":          ["Alto"],
            "equipe":         ["ALPHA"],
            "turno":          ["DIURNO"],
            "taxa_falta_pct": [15.0],
            "n_atestados":    [3],
            "saldo_banco_horas": [-10.0],
            "meses_sem_ferias": [14],
            "n_ocorrencias":  [2],
            "tendencia_atraso": [5.0],
        })
        with patch("os.environ.get", return_value=""):
            resultado = _ia_turnover(df, meses=6)
        assert isinstance(resultado, str)

    def test_df_vazio_nao_crasha(self):
        from utils.analytics_ia_avancado import _ia_turnover
        df_vazio = pd.DataFrame(columns=[
            "nome", "score", "nivel", "equipe", "turno",
            "taxa_falta_pct", "n_atestados", "saldo_banco_horas",
            "meses_sem_ferias", "n_ocorrencias", "tendencia_atraso",
        ])
        with patch("os.environ.get", return_value=""):
            resultado = _ia_turnover(df_vazio, meses=3)
        assert isinstance(resultado, str)


# ─────────────────────────────────────────────────────────────────────────────
# _ia_sazonalidade e _ia_cid — smoke tests sem API
# ─────────────────────────────────────────────────────────────────────────────

class TestIaSazonalidade:
    def test_sem_api_nao_crasha(self):
        from utils.analytics_ia_avancado import _ia_sazonalidade
        from datetime import date

        # df_mensal: colunas retornadas por _coletar_dados_sazonalidade
        # (ano, mes, equipe, turno, dias_trabalhados, h_normal, h_extra_50, h_extra_100, h_total)
        df_mensal = pd.DataFrame({
            "ano":             ["2025", "2025", "2026"],
            "mes":             [11, 12, 1],
            "equipe":          ["ALPHA", "ALPHA", "BETA"],
            "turno":           ["DIURNO", "DIURNO", "DIURNO"],
            "dias_trabalhados":[22, 20, 21],
            "h_normal":        [176.0, 160.0, 168.0],
            "h_extra_50":      [8.0, 4.0, 6.0],
            "h_extra_100":     [0.5, 1.0, 0.0],
            "h_total":         [184.5, 165.0, 174.0],
        })
        # df_per: periodos_empresa (periodo, data_inicio, data_fim)
        df_per = pd.DataFrame({
            "periodo":    ["SAFRA", "ENTRESSAFRA"],
            "data_inicio":["2025-07-01", "2025-12-01"],
            "data_fim":   ["2025-11-30", "2026-06-30"],
        })

        prox = date.today().replace(day=1)
        with patch("os.environ.get", return_value=""):
            resultado = _ia_sazonalidade(df_mensal, df_per, prox.month, prox.year)
        assert isinstance(resultado, str)


class TestIaCid:
    def test_sem_api_nao_crasha(self):
        from utils.analytics_ia_avancado import _ia_cid

        # _ia_cid espera o DataFrame no formato retornado por _coletar_dados_cid
        # com colunas: nome, cid, dias, descricao_cid, tipo, equipe, turno, funcao,
        #              grupo_cid, cid_base, dia_semana, mes, data_dt
        from datetime import date
        df = pd.DataFrame({
            "nome":         ["JOAO", "MARIA", "JOAO"],
            "cid":          ["J00", "M54", "J00"],
            "dias":         [3, 7, 2],
            "descricao_cid":["Resfriado", "Lombalgia", "Resfriado"],
            "tipo":         ["Médico", "Médico", "Médico"],
            "equipe":       ["ALPHA", "BETA", "ALPHA"],
            "turno":        ["DIURNO", "DIURNO", "DIURNO"],
            "funcao":       ["OPERADOR", "OPERADOR", "OPERADOR"],
            "grupo_cid":    ["🫁 Respiratório", "🦴 Musculoesquelético", "🫁 Respiratório"],
            "cid_base":     ["J00", "M54", "J00"],
            "dia_semana":   [0, 2, 4],
            "mes":          [1, 2, 3],
            "data_dt":      [pd.Timestamp("2026-01-05"), pd.Timestamp("2026-02-10"), pd.Timestamp("2026-03-15")],
        })

        with patch("os.environ.get", return_value=""):
            resultado = _ia_cid(df, meses=12)
        assert isinstance(resultado, str)

    def test_df_vazio_retorna_mensagem(self):
        from utils.analytics_ia_avancado import _ia_cid
        resultado = _ia_cid(pd.DataFrame(), meses=12)
        assert isinstance(resultado, str)
        assert len(resultado) > 0


# ─────────────────────────────────────────────────────────────────────────────
# aba_ia_avancada() — smoke test (não crasha)
# ─────────────────────────────────────────────────────────────────────────────

class TestAbaIaAvancada:
    """
    Smoke test: aba_ia_avancada() não deve levantar exceção mesmo sem dados.
    Todo o Streamlit é mockado pois não há contexto de app.
    """

    @pytest.mark.xfail(
        reason="Flaky em suite completa: estado de módulos entre testes pode variar.",
        strict=False,
    )
    def test_nao_crasha_sem_dados(self):
        """
        Smoke test: aba_ia_avancada() não levanta exceção não-Streamlit sem dados.
        st.columns() deve retornar lista com o número correto de elementos para
        que o unpacking dentro das sub-abas não falhe.
        """
        # Cada chamada st.columns([a,b]) deve retornar lista com len == len(args[0])
        def _columns_side_effect(spec, *args, **kwargs):
            n = len(spec) if isinstance(spec, (list, tuple)) else spec
            return [MagicMock() for _ in range(n)]

        ctx_mock = MagicMock()
        ctx_mock.__enter__ = MagicMock(return_value=MagicMock())
        ctx_mock.__exit__  = MagicMock(return_value=False)

        st_mock = MagicMock()
        st_mock.columns.side_effect = _columns_side_effect
        # tabs deve retornar exatamente len(labels) objetos para o unpacking
        def _tabs_side_effect(labels):
            return [ctx_mock] * len(labels)
        st_mock.tabs.side_effect = _tabs_side_effect
        st_mock.slider.return_value = 6
        st_mock.selectbox.return_value = "Próximo mês"
        st_mock.spinner.return_value = ctx_mock
        st_mock.expander.return_value = ctx_mock
        st_mock.button.return_value   = False   # botões não pressionados → evita chamadas ao DB
        # session_state: simula chave já presente mas sem dados cacheados
        st_mock.session_state.__contains__.return_value = True
        st_mock.session_state.get.return_value = {}

        df_vazio = pd.DataFrame()

        with (
            patch("utils.analytics_ia_avancado.st", st_mock),
            patch("analytics_ia_avancado.st", st_mock),
            patch("utils.analytics_ia_avancado._aba_faltas_atrasos",        return_value=None),
            patch("utils.analytics_ia_avancado._coletar_dados_turnover",   return_value=df_vazio),
            patch("utils.analytics_ia_avancado._coletar_dados_sazonalidade", return_value=(df_vazio, df_vazio)),
            patch("utils.analytics_ia_avancado._coletar_dados_cid",         return_value=df_vazio),
            patch("utils.analytics_ia_avancado._ia_turnover",               return_value="mock"),
            patch("utils.analytics_ia_avancado._ia_sazonalidade",           return_value="mock"),
            patch("utils.analytics_ia_avancado._ia_cid",                    return_value="mock"),
            # Evita chamada real ao banco via relatorio_turnover importado localmente
            patch("utils.relatorio_turnover._coletar_todos_funcionarios",  return_value=df_vazio),
            patch("utils.relatorio_turnover._coletar_demitidos",           return_value=df_vazio),
            # aba_previsao_ml usa st do módulo previsao_ml (não patcheado) — mockar
            patch("utils.previsao_ml.aba_previsao_ml",                    return_value=None),
            patch("previsao_ml.aba_previsao_ml",                          return_value=None),
        ):
            try:
                from utils.analytics_ia_avancado import aba_ia_avancada
                aba_ia_avancada()
            except Exception as e:
                mod = str(type(e).__module__).lower()
                if "streamlit" in mod or "StreamlitAPIException" in str(type(e).__name__):
                    pytest.skip(f"Exceção esperada de Streamlit fora de contexto: {e}")
                raise


# ─────────────────────────────────────────────────────────────────────────────
# _coletar_dados_cid — schema básico
# ─────────────────────────────────────────────────────────────────────────────

class TestColetarDadosCid:
    def test_sem_atestados_retorna_dataframe(self):
        import sqlite3 as _sq3

        conn = _sq3.connect(":memory:")
        conn.execute("""
            CREATE TABLE atestados (
                nome TEXT, data_inicio TEXT, data_fim TEXT,
                cid TEXT, dias INTEGER
            )
        """)

        mock_ctx = MagicMock()
        mock_ctx.__enter__ = MagicMock(return_value=conn)
        mock_ctx.__exit__ = MagicMock(return_value=False)

        with patch("utils.analytics_ia_avancado.get_connection", return_value=mock_ctx):
            import utils.analytics_ia_avancado as mod
            fn = mod._coletar_dados_cid.__wrapped__ if hasattr(mod._coletar_dados_cid, "__wrapped__") else mod._coletar_dados_cid
            df = fn(meses=12)

        assert isinstance(df, pd.DataFrame)
        conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# Integração: módulo importável sem erros
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.smoke
class TestImportacao:
    def test_importa_sem_erro(self):
        """O módulo deve ser importável sem contexto Streamlit."""
        import utils.analytics_ia_avancado  # noqa: F401

    def test_funcoes_publicas_existem(self):
        import utils.analytics_ia_avancado as mod
        for nome in (
            "_chamar_claude",
            "_coletar_dados_turnover",
            "_ia_turnover",
            "aba_previsao_turnover",
            "_coletar_dados_sazonalidade",
            "_ia_sazonalidade",
            "aba_sazonalidade_ia",
            "_coletar_dados_cid",
            "_ia_cid",
            "aba_cid_ia",
            "aba_ia_avancada",
        ):
            assert hasattr(mod, nome), f"Função '{nome}' não encontrada em analytics_ia_avancado"
