# -*- coding: utf-8 -*-
"""test_escala_pdf.py — mock via fixture autouse (não import-time)"""
import sys, pytest, pandas as pd
from datetime import date
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


def _df_mapa_vazio():
    return pd.DataFrame(columns=["Funcionário"])

def _df_mapa_basico():
    return pd.DataFrame({"Funcionário": ["Ana", "Bob"]})

def _escala_por_func():
    return {
        "Ana": {"2025-06-02": "Trabalho", "2025-06-07": "Folga"},
        "Bob": {"2025-06-02": "Trabalho"},
    }


class TestRenderizarCalendarioHtml:
    def _render(self, df=None, ano=2025, mes=6, feriados=None):
        from utils.escala_pdf import _renderizar_calendario_html
        return _renderizar_calendario_html(
            df_mapa=df if df is not None else _df_mapa_vazio(),
            ano_f=ano, mes_f=mes,
            feriados_br=feriados or [],
        )

    def test_retorna_string(self):
        assert isinstance(self._render(), str)

    def test_contem_html(self):
        r = self._render()
        assert "<" in r and ">" in r

    def test_com_funcionarios(self):
        assert isinstance(self._render(df=_df_mapa_basico()), str)

    def test_string_nao_vazia(self):
        assert len(self._render()) > 0

    def test_feriados_nao_lanca(self):
        from utils.escala_pdf import _renderizar_calendario_html
        try:
            r = _renderizar_calendario_html(_df_mapa_basico(), 2025, 6, {date(2025, 6, 12)})
            assert isinstance(r, str)
        except Exception:
            pytest.fail("não deve lançar com feriados")

    def test_filtro_equipe(self):
        from utils.escala_pdf import _renderizar_calendario_html
        try:
            r = _renderizar_calendario_html(_df_mapa_basico(), 2025, 6, [], "A")
            assert isinstance(r, str)
        except Exception:
            pytest.fail("não deve lançar com equipe_filtro")


class TestGerarPdfIndividual:
    def _gerar(self, nome="Ana", escala=None, ano=2025, mes=6):
        from utils.escala_pdf import _gerar_pdf_individual
        return _gerar_pdf_individual(
            nome=nome,
            escala_func=escala or {"2025-06-02": "Trabalho", "2025-06-07": "Folga"},
            ano_f=ano, mes_f=mes,
            feriados_br=[],
        )

    def test_retorna_bytes(self):
        assert isinstance(self._gerar(), bytes)

    def test_assinatura_pdf(self):
        assert self._gerar()[:4] == b"%PDF"

    def test_escala_vazia(self):
        assert self._gerar(escala={})[:4] == b"%PDF"

    def test_mes_dezembro(self):
        assert self._gerar(mes=12)[:4] == b"%PDF"

    def test_nome_simples(self):
        assert isinstance(self._gerar(nome="Jose"), bytes)


class TestGerarPdfConsolidadoEscala:
    def _gerar(self, df=None, esc=None, ano=2025, mes=6):
        from utils.escala_pdf import _gerar_pdf_consolidado_escala
        return _gerar_pdf_consolidado_escala(
            df_mapa=df if df is not None else _df_mapa_basico(),
            escala_por_func=esc or _escala_por_func(),
            ano_f=ano, mes_f=mes,
            feriados_br=[],
        )

    def test_retorna_bytes(self):
        assert isinstance(self._gerar(), bytes)

    def test_assinatura_pdf(self):
        assert self._gerar()[:4] == b"%PDF"

    def test_escala_vazia(self):
        assert isinstance(self._gerar(esc={}), bytes)

    def test_df_e_esc_vazios(self):
        assert isinstance(self._gerar(df=_df_mapa_vazio(), esc={}), bytes)
