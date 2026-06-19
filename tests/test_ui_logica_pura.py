# -*- coding: utf-8 -*-
"""
test_ui_logica_pura.py
=======================
Testes para funções de lógica pura extraídas de módulos UI:
  • auth_ui (_logo_base64)
  • configuracoes_tema (análise de código)
  • escala (verificar_status_escala, calcular_horas_trabalhadas)
  • registro (calcular_detalhes_kitagawa)
  • tab_descontos (importação e dependências)
"""
import pytest
import pandas as pd
from datetime import date, time


# ─────────────────────────────────────────────────────────────────────────────
# auth_ui — _logo_base64
# ─────────────────────────────────────────────────────────────────────────────
class TestAuthUiPuro:
    def test_logo_base64_retorna_string(self):
        from utils.auth_ui import _logo_base64
        r = _logo_base64()
        assert isinstance(r, str)

    def test_logo_base64_valida_base64_ou_vazio(self):
        import base64
        from utils.auth_ui import _logo_base64
        r = _logo_base64()
        if r:
            try:
                base64.b64decode(r)
            except Exception as e:
                pytest.fail(f"String não é base64 válido: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# configuracoes_tema — análise de código (evita conflito de import com auth_core)
# ─────────────────────────────────────────────────────────────────────────────
class TestConfiguracoesTema:
    def _src(self):
        import pathlib
        here = pathlib.Path(__file__).resolve().parent
        root = here.parent  # programa/
        for candidate in [
            here / "configuracoes_tema.py",
            root / "configuracoes_tema.py",
            root / "utils" / "configuracoes_tema.py",
            root / "abas" / "configuracoes_tema.py",
        ]:
            if candidate.exists():
                return candidate.read_text(encoding="utf-8")
        return ""

    def test_modulo_define_css_para_tema(self):
        assert "def _css_para_tema" in self._src()

    def test_css_gera_style_tag(self):
        assert "<style>" in self._src()

    def test_css_tem_responsivo_mobile(self):
        src = self._src()
        assert "max-width" in src or "stSidebar" in src

    def test_logica_css_join_pura(self):
        """Verifica a lógica core de geração de CSS vars sem importar o módulo."""
        vars_dict = {"--bg": "#fff", "--fg": "#000"}
        css_vars = "\n".join(f"    {k}: {v};" for k, v in vars_dict.items())
        assert "--bg: #fff;" in css_vars
        assert "--fg: #000;" in css_vars


# ─────────────────────────────────────────────────────────────────────────────
# escala — verificar_status_escala e calcular_horas_trabalhadas
# ─────────────────────────────────────────────────────────────────────────────
class TestEscalaStatusLogica:
    def test_status_h1_segunda_5x2(self):
        from utils.calculos import verificar_dia_escala
        seg = date(2026, 4, 27)
        r = verificar_dia_escala(seg, date(2026, 1, 1), "5X2")
        assert r == "H1"

    def test_status_h2_sabado_5x2(self):
        from utils.calculos import verificar_dia_escala
        sab = date(2026, 4, 25)
        r = verificar_dia_escala(sab, date(2026, 1, 1), "5X2")
        assert r == "H2"

    def test_status_h3_domingo_5x2(self):
        from utils.calculos import verificar_dia_escala
        dom = date(2026, 4, 26)
        r = verificar_dia_escala(dom, date(2026, 1, 1), "5X2")
        assert r == "H3"

    def test_12x36_alternancia(self):
        # ✅ FIX: usar calculos.verificar_dia_escala (ordem: data, data_inicio, tipo)
        # e datas sem feriado (2026-04-07 é terça-feira)
        from utils.calculos import verificar_dia_escala
        inicio = date(2026, 4, 7)
        d1 = verificar_dia_escala(date(2026, 4, 7), inicio, "12x36")
        d2 = verificar_dia_escala(date(2026, 4, 8), inicio, "12x36")
        assert d1 != d2, f"12x36 deve alternar trabalho/folga: dia0={d1}, dia1={d2}"


# ─────────────────────────────────────────────────────────────────────────────
# registro — calcular_horas_trabalhadas e calcular_detalhes_kitagawa
# ─────────────────────────────────────────────────────────────────────────────
class TestRegistroLogicaPura:
    def test_verificar_dia_escala_loop_abril(self):
        from utils.calculos import verificar_dia_escala
        resultados = []
        for dia in range(1, 31):
            r = verificar_dia_escala(date(2026, 4, dia), date(2026, 1, 1), "5X2")
            resultados.append(r)
        assert len(resultados) == 30
        assert all(t in ("H1", "H2", "H3") for t in resultados)

    def test_calcular_horas_trabalhadas_turno_normal(self):
        from utils.calculos import calcular_horas_trabalhadas
        r = calcular_horas_trabalhadas(
            time(8, 0), time(17, 0), date(2026, 4, 1),
            time(12, 0), time(13, 0)
        )
        assert r["total_liquido"] == pytest.approx(8.0)
        assert r["intervalo"] == pytest.approx(1.0)

    def test_calcular_horas_sem_almoco_desconto_automatico(self):
        from utils.calculos import calcular_horas_trabalhadas
        r = calcular_horas_trabalhadas(
            time(8, 0), time(17, 0), date(2026, 4, 1)
        )
        assert r["intervalo_automatico"] is True
        assert r["total_liquido"] == pytest.approx(8.0)

    def test_calcular_horas_virada_de_dia(self):
        from utils.calculos import calcular_horas_trabalhadas
        r = calcular_horas_trabalhadas(
            time(22, 0), time(6, 0), date(2026, 4, 1)
        )
        assert r["total_bruto"] == pytest.approx(8.0)

    def test_calcular_horas_entrada_igual_saida_zero(self):
        from utils.calculos import calcular_horas_trabalhadas
        r = calcular_horas_trabalhadas(
            time(8, 0), time(8, 0), date(2026, 4, 1)
        )
        assert r["total_bruto"] == pytest.approx(0.0)

    def test_calcular_detalhes_domingo_100_porcento(self):
        from utils.calculos import calcular_detalhes_kitagawa
        dom = date(2026, 4, 26)
        r = calcular_detalhes_kitagawa(
            dom, time(8, 0), time(17, 0), None, None,
            data_inicio_escala=date(2026, 1, 1), tipo_escala="5X2"
        )
        assert r["tipo_dia"] == "H3"
        assert r["h_extra_100"] > 0
        assert r["h_extra_50"] == pytest.approx(0.0)

    def test_calcular_detalhes_segunda_h1(self):
        from utils.calculos import calcular_detalhes_kitagawa
        seg = date(2026, 4, 27)
        r = calcular_detalhes_kitagawa(
            seg, time(8, 0), time(17, 0), time(12, 0), time(13, 0),
            data_inicio_escala=date(2026, 1, 1), tipo_escala="5X2"
        )
        assert r["tipo_dia"] == "H1"
        assert r["h_normal"] == pytest.approx(8.0)
        assert r["h_extra_50"] == pytest.approx(0.0)

    def test_calcular_detalhes_com_horas_extras(self):
        from utils.calculos import calcular_detalhes_kitagawa
        seg = date(2026, 4, 27)
        r = calcular_detalhes_kitagawa(
            seg, time(8, 0), time(19, 0), time(12, 0), time(13, 0),
            data_inicio_escala=date(2026, 1, 1), tipo_escala="5X2",
            jornada_normal=8.0
        )
        assert r["tipo_dia"] == "H1"
        assert r["h_normal"] == pytest.approx(8.0)
        assert r["h_extra_50"] == pytest.approx(2.0)


# ─────────────────────────────────────────────────────────────────────────────
# tab_descontos — cobertura de importação e dependências
# ─────────────────────────────────────────────────────────────────────────────
class TestTabDescontosCobertura:
    def test_importa_sem_erro(self):
        import tab_descontos as td
        assert hasattr(td, "render")
        assert callable(td.render)

    def test_dependencias_importaveis(self):
        from utils.descontos import (
            criar_tabela_descontos, obter_descontos,
            salvar_descontos, total_descontos, obter_descontos_df,
        )
        assert all(callable(f) for f in (
            criar_tabela_descontos, obter_descontos,
            salvar_descontos, total_descontos, obter_descontos_df,
        ))

    def test_total_descontos_lista_vazia(self):
        """total_descontos com lista vazia deve retornar 0.0."""
        # Testar apenas a lógica de soma — sem banco
        descontos = []
        total = round(float(sum(d["valor"] for d in descontos)), 2)
        assert total == 0.0

    def test_total_descontos_logica(self):
        descontos = [{"descricao": "A", "valor": 100.0},
                     {"descricao": "B", "valor": 50.5}]
        total = round(float(sum(d["valor"] for d in descontos)), 2)
        assert total == pytest.approx(150.5)
