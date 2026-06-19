# -*- coding: utf-8 -*-
"""Testes para registro.py — módulo de registro de ponto"""
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date, timedelta


@pytest.fixture
def mem_conn():
    hoje = date.today()
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            nome TEXT, status TEXT, funcao TEXT, equipe TEXT,
            tipo_escala TEXT, turno TEXT, data_admissao TEXT,
            horario_trabalho TEXT, data_inicio_ciclo TEXT
        );
        CREATE TABLE registros_ponto (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT, data TEXT, entrada TEXT, saida TEXT,
            almoco_ida TEXT, almoco_retorno TEXT,
            total_horas REAL DEFAULT 0, normal REAL DEFAULT 0,
            extra_50 REAL DEFAULT 0, extra_100 REAL DEFAULT 0,
            adicional_noturno REAL DEFAULT 0, observacao TEXT
        );
        CREATE TABLE horarios_padrao (
            nome TEXT, dia_semana INTEGER,
            entrada TEXT, saida TEXT, almoco_horas REAL
        );
        INSERT INTO funcionarios VALUES(
            'ANA LIMA','Ativo','Op.','A','5x2','T.A','2023-01-01','08:00-17:00',NULL
        );
        INSERT INTO funcionarios VALUES(
            'JOAO SOUZA','Ativo','Sup.','B','6x1','T.B','2022-06-01','07:00-19:00',NULL
        );
    """)
    # Insere registros dos últimos 5 dias
    for i in range(5):
        d = (hoje - timedelta(days=i)).strftime("%Y-%m-%d")
        conn.execute(
            """INSERT INTO registros_ponto
               (nome,data,entrada,saida,total_horas,normal,extra_50)
               VALUES(?,?,?,?,?,?,?)""",
            ("ANA LIMA", d, "08:00", "17:00", 8.0, 8.0, 0.0)
        )
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def patch_db(mem_conn, monkeypatch):
    @contextmanager
    def _fake(): yield mem_conn
    monkeypatch.setattr("utils.registro.get_connection", _fake)
    yield


def _resolve_src(filename):
    """Localiza arquivo fonte na raiz do projeto (funciona em raiz e em tests/)."""
    import pathlib
    here = pathlib.Path(__file__).resolve().parent
    root = here.parent  # programa/
    for candidate in [
        here / filename,
        root / filename,
        root / "utils" / filename,
        root / "abas" / filename,
    ]:
        if candidate.exists():
            return str(candidate)
    return filename


class TestRegistroFuncoes:

    def test_modulo_importa(self):
        import registro
        assert hasattr(registro, "aba_registro")

    def test_aba_registro_e_callable(self):
        from registro import aba_registro
        assert callable(aba_registro)

    def test_registro_tem_funcoes_auxiliares(self):
        import registro
        # Verifica que o módulo tem as funções principais
        assert hasattr(registro, "aba_registro")


class TestCalculoHorasRegistro:
    """Testa a lógica de cálculo de horas via calculos.py."""

    def test_calcular_horas_simples(self):
        from calculos import calcular_horas_trabalhadas
        from datetime import time, date
        resultado = calcular_horas_trabalhadas(
            h_entrada=time(8, 0),
            h_saida=time(17, 0),
            data=date.today(),
            h_almoco_saida=time(12, 0),
            h_almoco_retorno=time(13, 0),
        )
        assert isinstance(resultado, dict)

    def test_calcular_horas_extra(self):
        from calculos import calcular_horas_trabalhadas
        from datetime import time, date
        resultado = calcular_horas_trabalhadas(
            h_entrada=time(7, 0),
            h_saida=time(18, 0),
            data=date.today(),
        )
        assert isinstance(resultado, dict)

    def test_calcular_horas_sem_almoco(self):
        from calculos import calcular_horas_trabalhadas
        from datetime import time, date
        resultado = calcular_horas_trabalhadas(
            h_entrada=time(8, 0),
            h_saida=time(12, 0),
            data=date.today(),
        )
        assert isinstance(resultado, dict)

    def test_adicional_noturno_detectado(self):
        from calculos import calcular_adicional_noturno
        from datetime import time, date
        result = calcular_adicional_noturno(time(22, 0), time(6, 0), date.today())
        assert result >= 0


class TestDbRegistros:
    """Testa funções de acesso ao banco em db_registros.py."""

    def _patch(self, monkeypatch, mem_conn):
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("utils.db_registros.get_connection", _fake)

    def test_listar_registros_ponto_retorna_df(self, mem_conn, monkeypatch):
        from db_registros import listar_registros_ponto
        self._patch(monkeypatch, mem_conn)
        df = listar_registros_ponto()
        assert isinstance(df, pd.DataFrame)

    def test_listar_registros_por_filtro(self, mem_conn, monkeypatch):
        from db_registros import listar_registros_por_filtro
        self._patch(monkeypatch, mem_conn)
        hoje = date.today()
        df = listar_registros_por_filtro("ANA LIMA", hoje.month, hoje.year)
        assert isinstance(df, pd.DataFrame)

    def test_filtro_funcionario_inexistente(self, mem_conn, monkeypatch):
        from db_registros import listar_registros_por_filtro
        self._patch(monkeypatch, mem_conn)
        df = listar_registros_por_filtro("NINGUEM", 1, 2020)
        assert isinstance(df, pd.DataFrame)
        assert df.empty


class TestRegistroComSubAbas:
    """Testa que aba_registro agora orquestra sub-abas (QR Ponto dentro)."""

    def test_aba_registro_manual_existe(self):
        import registro
        assert hasattr(registro, "_aba_registro_manual")
        assert callable(registro._aba_registro_manual)

    def test_codigo_tem_tab_qr_ponto(self):
        src = open(_resolve_src("registro.py"), encoding="utf-8").read()
        assert "📱 QR Ponto" in src or "tab_qr" in src

    def test_aba_qr_ponto_importada_lazy(self):
        src = open(_resolve_src("registro.py"), encoding="utf-8").read()
        assert "from utils.qrponto import aba_qr_ponto" in src

    def test_qr_ponto_nao_esta_no_menu_separado(self):
        import json
        from pathlib import Path
        caminhos = [Path("menu_ordem.json"), Path("config/menu_ordem.json")]
        arq = next((p for p in caminhos if p.exists()), None)
        if arq is None:
            pytest.skip("menu_ordem.json não encontrado")
        ordem = json.loads(arq.read_text(encoding="utf-8"))["ordem"]
        assert "QR Ponto" not in ordem

    def test_qr_ponto_esta_em_abas_menu(self):
        # QR Ponto promovido a rota standalone — deve estar em ABAS_MENU
        import re
        src = open(_resolve_src("menu_config.py"), encoding="utf-8").read()
        abas = re.findall(r'\("([^"]+)",\s*"[^"]+"\)', src)
        assert "QR Ponto" in abas

    def test_processar_qr_se_presente_ainda_em_app(self):
        src = open(_resolve_src("app.py"), encoding="utf-8").read()
        assert "processar_qr_se_presente" in src

    def test_aba_registro_tem_st_tabs(self):
        src = open(_resolve_src("registro.py"), encoding="utf-8").read()
        assert "st.tabs" in src
