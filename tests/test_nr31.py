# -*- coding: utf-8 -*-
"""Testes para utils/nr31.py — checklist NR-31 rural."""
import json
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from utils.nr31 import (
        ITENS_NR31, _CATEGORIAS, _OPCOES_CONFORMIDADE,
        calcular_wbgt as _missing,  # deve falhar — wbgt é outro módulo
    )
except (ImportError, AttributeError):
    pass

from utils.nr31 import (
    ITENS_NR31, _CATEGORIAS, _OPCOES_CONFORMIDADE,
    criar_tabela_nr31, registrar_inspecao, listar_inspecoes,
    carregar_inspecao, contar_nao_conformes_hoje,
)


@pytest.fixture
def db(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"

    def _conn():
        import contextlib

        @contextlib.contextmanager
        def _ctx():
            conn = sqlite3.connect(str(db_file))
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

        return _ctx()

    monkeypatch.setattr("utils.nr31.get_connection", _conn)
    criar_tabela_nr31()
    return db_file


# ── Constantes ────────────────────────────────────────────────────────────────

class TestConstantesNR31:
    def test_itens_tem_27(self):
        assert len(ITENS_NR31) == 27

    def test_cada_item_tem_3_campos(self):
        for item in ITENS_NR31:
            assert len(item) == 3, f"Item mal-formado: {item}"

    def test_codigos_unicos(self):
        codigos = [cod for cod, _, _ in ITENS_NR31]
        assert len(codigos) == len(set(codigos))

    def test_6_categorias(self):
        assert len(_CATEGORIAS) == 6

    def test_categorias_corretas(self):
        esperadas = {
            "Água e Alimentação", "Sanitários Volantes",
            "Transporte Rural", "EPIs Rurais",
            "Saúde e Emergência", "Segurança",
        }
        assert set(_CATEGORIAS) == esperadas

    def test_opcoes_conformidade(self):
        assert set(_OPCOES_CONFORMIDADE) == {"Conforme", "Não Conforme", "N/A"}

    def test_epi_facão_presente(self):
        descs = [d for _, _, d in ITENS_NR31]
        assert any("facão" in d.lower() or "facão" in d.lower() for d in descs)

    def test_agua_minimo_referenciada(self):
        descs = [d for _, _, d in ITENS_NR31]
        assert any("1,5 L" in d or "1.5" in d for d in descs)


# ── DB ────────────────────────────────────────────────────────────────────────

class TestRegistrarInspecao:
    def test_salva_todos_os_itens(self, db):
        respostas = {cod: ("Conforme", "") for cod, _, _ in ITENS_NR31}
        n = registrar_inspecao("2026-01-15", "Manhã", "Frente A", "João", respostas)
        assert n == 27

    def test_idempotente_mesmo_dia_turno(self, db):
        respostas = {cod: ("Conforme", "") for cod, _, _ in ITENS_NR31}
        registrar_inspecao("2026-01-15", "Manhã", "Frente A", "João", respostas)
        # Segunda chamada — deve substituir (DELETE + INSERT)
        respostas2 = {cod: ("Não Conforme", "obs") for cod, _, _ in ITENS_NR31}
        registrar_inspecao("2026-01-15", "Manhã", "Frente A", "João", respostas2)
        loaded = carregar_inspecao("2026-01-15", "Manhã", "Frente A", "João")
        # Deve ter última versão (Não Conforme)
        for cod in respostas2:
            assert loaded[cod][0] == "Não Conforme"

    def test_diferente_turno_nao_sobrescreve(self, db):
        respostas = {cod: ("Conforme", "") for cod, _, _ in ITENS_NR31}
        registrar_inspecao("2026-01-15", "Manhã", "Frente A", "João", respostas)
        registrar_inspecao("2026-01-15", "Tarde", "Frente A", "João", respostas)
        df = listar_inspecoes()
        assert len(df) == 2

    def test_observacao_salva(self, db):
        respostas = {ITENS_NR31[0][0]: ("Não Conforme", "falta de agua")}
        registrar_inspecao("2026-01-15", "Manhã", "", "Maria", respostas)
        loaded = carregar_inspecao("2026-01-15", "Manhã", "", "Maria")
        assert loaded[ITENS_NR31[0][0]][1] == "falta de agua"


class TestListarInspecoes:
    def test_retorna_dataframe_vazio_sem_dados(self, db):
        df = listar_inspecoes()
        assert df.empty

    def test_agrega_por_inspecao(self, db):
        respostas = {cod: ("Conforme", "") for cod, _, _ in ITENS_NR31[:10]}
        registrar_inspecao("2026-01-15", "Manhã", "A", "José", respostas)
        df = listar_inspecoes()
        assert len(df) == 1
        assert df.iloc[0]["total_itens"] == 10

    def test_conta_nao_conformes(self, db):
        respostas = {}
        for i, (cod, _, _) in enumerate(ITENS_NR31):
            respostas[cod] = ("Não Conforme" if i < 3 else "Conforme", "")
        registrar_inspecao("2026-01-15", "Manhã", "A", "José", respostas)
        df = listar_inspecoes()
        assert df.iloc[0]["nao_conformes"] == 3


class TestCarregarInspecao:
    def test_vazio_se_nao_existe(self, db):
        resultado = carregar_inspecao("2026-01-15", "Manhã", "A", "X")
        assert resultado == {}

    def test_retorna_dict_correto(self, db):
        cod = ITENS_NR31[0][0]
        registrar_inspecao("2026-01-15", "Manhã", "", "T", {cod: ("N/A", "")})
        loaded = carregar_inspecao("2026-01-15", "Manhã", "", "T")
        assert cod in loaded
        assert loaded[cod][0] == "N/A"
