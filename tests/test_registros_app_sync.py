# -*- coding: utf-8 -*-
"""Sincronização app de ponto → registros oficiais (utils/registros_app.py)."""
from datetime import date

import pytest

from utils import registros_app as RA


class TestParseDataAdmissao:
    @pytest.mark.parametrize("valor", ["2023-12-28", "2023/12/28", "28/12/2023",
                                       "2023-12-28 00:00:00"])
    def test_formatos_aceitos(self, valor):
        assert RA._parse_data_admissao(valor) == date(2023, 12, 28)

    @pytest.mark.parametrize("valor", [None, ""])
    def test_vazio_vira_none(self, valor):
        assert RA._parse_data_admissao(valor) is None

    def test_formato_desconhecido_levanta(self):
        with pytest.raises(ValueError):
            RA._parse_data_admissao("ontem")


class TestIgual:
    def test_none_e_vazio_sao_iguais(self):
        assert RA._igual(None, "") and RA._igual("", None)

    def test_numero_vs_texto(self):
        assert RA._igual(8.0, "8") and RA._igual(1.2345, 1.2346) is False

    def test_hora_texto(self):
        assert RA._igual("07:00", "07:00") and not RA._igual("07:00", "07:01")


class TestGravacaoEmLotes:
    """Queda do stream no meio do lote: o lote inteiro é refeito numa conexão nova."""

    def _preparar(self, monkeypatch, dias=3):
        import sqlite3
        from contextlib import contextmanager
        banco = sqlite3.connect(":memory:")
        banco.execute("CREATE TABLE funcionarios (nome TEXT, tipo_escala TEXT, data_admissao TEXT)")
        banco.execute("INSERT INTO funcionarios VALUES ('ANA', '5x2', '2023/12/28')")
        conexoes = {"n": 0}

        @contextmanager
        def _gc():
            conexoes["n"] += 1
            yield banco

        batidas = []
        for d in range(1, dias + 1):
            batidas += [
                {"nome": "ANA", "timestamp": f"2026-09-{d:02d} 07:00:00", "tipo": "Entrada"},
                {"nome": "ANA", "timestamp": f"2026-09-{d:02d} 17:00:00", "tipo": "Saída"},
            ]
        monkeypatch.setattr(RA, "get_connection", _gc)
        monkeypatch.setattr(RA, "listar_registros", lambda ini, fim: batidas)
        return conexoes

    def test_refaz_lote_quando_uma_gravacao_falha(self, monkeypatch):
        conexoes = self._preparar(monkeypatch)
        chamadas = []

        def _inserir(conn, dados):
            chamadas.append(dados["data"])
            return len(chamadas) != 2  # 2ª gravação "cai"

        monkeypatch.setattr(RA, "_inserir_registro", _inserir)
        assert RA.sincronizar_para_ponto_oficial("2026-09-01", "2026-09-30") == (3, 0)
        assert len(chamadas) == 6          # lote de 3 gravado 2×
        assert conexoes["n"] == 3          # escala + 2 tentativas do lote

    def test_horas_calculadas_com_admissao_com_barra(self, monkeypatch):
        self._preparar(monkeypatch, dias=1)
        gravados = []
        monkeypatch.setattr(RA, "_inserir_registro", lambda conn, d: gravados.append(d) or True)
        RA.sincronizar_para_ponto_oficial("2026-09-01", "2026-09-30")
        assert gravados and gravados[0].get("total_horas", 0) > 0
