# -*- coding: utf-8 -*-
"""
test_excel_geradores.py
=======================
Smoke tests de TODOS os módulos que geram arquivos .xlsx.

Objetivo: garantir que cada gerador de Excel produz um arquivo válido
(assinatura ZIP "PK" + abre com openpyxl) sem levantar exceção, com dados
representativos. Pega regressões de layout/colunas antes de chegar no usuário.

Geradores cobertos:
  DataFrame → bytes (colunas livres):
    - atestados._df_to_excel
    - epi_db._df_to_excel
    - ocorrencias_db._df_to_excel
    - uniformes._df_to_excel
    - cursos_nr._exportar_excel
    - cnh (via _df_to_excel local) / export_utils.exportar_excel
  Workbook estilizado (colunas específicas):
    - custo_equipe._exportar_excel
    - relatorio_absenteismo._exportar_excel_periodo
    - relatorio_turnover.exportar_excel
    - decimo_excel.gerar_excel_dre_provisoes
    - pcmso._exportar_periodicidade_excel
    - rais.gerar_rais_excel
  Dependentes de banco (mes/ano ou status):
    - caged.gerar_excel_conferencia
    - funcionarios_exportacao._gerar_excel_ativos / _gerar_excel_demitidos
"""
import io
import sqlite3
from contextlib import contextmanager
from datetime import date

import pandas as pd
import pytest
from openpyxl import load_workbook


# ─────────────────────────────────────────────────────────────────────────────
# Helper de validação
# ─────────────────────────────────────────────────────────────────────────────

def _assert_xlsx_valido(dados: bytes) -> None:
    """Valida que os bytes são um .xlsx real: assinatura PK + abre no openpyxl."""
    assert isinstance(dados, bytes), "gerador não retornou bytes"
    assert len(dados) > 0, "arquivo vazio"
    assert dados[:2] == b"PK", "não tem assinatura ZIP/XLSX (PK)"
    wb = load_workbook(io.BytesIO(dados))
    assert len(wb.sheetnames) >= 1, "workbook sem abas"


# ─────────────────────────────────────────────────────────────────────────────
# Geradores DataFrame → bytes (colunas livres)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def df_simples() -> pd.DataFrame:
    return pd.DataFrame({
        "Nome": ["ANA SOUZA", "JOÃO LIMA"],
        "Valor": [1234.56, 78.90],
        "Data": ["01/03/2026", "02/03/2026"],
    })


class TestGeradoresDataFrame:

    def test_atestados_df_to_excel(self, df_simples):
        from utils.atestados import _df_to_excel
        _assert_xlsx_valido(_df_to_excel(df_simples))

    def test_epi_db_df_to_excel(self, df_simples):
        from utils.epi_db import _df_to_excel
        _assert_xlsx_valido(_df_to_excel(df_simples, sheet="EPI"))

    def test_ocorrencias_db_df_to_excel(self, df_simples):
        from utils.ocorrencias_db import _df_to_excel
        _assert_xlsx_valido(_df_to_excel(df_simples))

    def test_uniformes_df_to_excel(self, df_simples):
        from utils.uniformes import _df_to_excel
        _assert_xlsx_valido(_df_to_excel(df_simples, sheet="Uniformes"))

    def test_cursos_nr_exportar_excel(self, df_simples):
        from utils.cursos_nr import _exportar_excel
        _assert_xlsx_valido(_exportar_excel(df_simples))

    def test_export_utils_exportar_excel(self, df_simples):
        from utils.export_utils import exportar_excel
        _assert_xlsx_valido(exportar_excel(df_simples, colunas_moeda=["Valor"]))

    def test_df_vazio_nao_crasha(self):
        """DataFrame vazio deve gerar xlsx válido (cabeçalho só)."""
        from utils.export_utils import exportar_excel
        _assert_xlsx_valido(exportar_excel(pd.DataFrame({"Col": []})))


class TestInserirLogo:

    def test_logo_embutida_quando_existe(self):
        """inserir_logo deve embutir a imagem na aba quando logo.png existe."""
        from openpyxl import Workbook
        from utils.excel_helpers import inserir_logo
        from utils.pdf_base import get_logo_path
        wb = Workbook()
        ws = wb.active
        ok = inserir_logo(ws, "A1", size=24)
        if get_logo_path():          # ambiente com logo.png disponível
            assert ok is True
            assert len(ws._images) == 1
        else:                        # sem logo — degrada sem crashar
            assert ok is False

    def test_nao_crasha_sem_logo(self, monkeypatch):
        """Sem logo.png localizável, retorna False e não levanta."""
        import utils.excel_helpers as eh
        import utils.pdf_base as pb
        monkeypatch.setattr(pb, "get_logo_path", lambda: None)
        from openpyxl import Workbook
        ws = Workbook().active
        assert eh.inserir_logo(ws, "A1") is False


# ─────────────────────────────────────────────────────────────────────────────
# Workbook estilizado (colunas específicas)
# ─────────────────────────────────────────────────────────────────────────────

class TestCustoEquipe:

    def test_exportar_excel(self):
        from utils.custo_equipe import _exportar_excel
        # Colunas cruas (minúsculas) que o gerador renomeia internamente —
        # exercita o caminho estilizado (com logo), não o fallback.
        df_resumo = pd.DataFrame({
            "equipe": ["A", "B"], "headcount": [10, 8],
            "salario_base_total": [30000.0, 24000.0], "salario_medio": [3000.0, 3000.0],
            "h_normal": [1600.0, 1280.0], "h_extra_50": [40.0, 20.0],
            "h_extra_100": [0.0, 0.0], "custo_extras": [900.0, 450.0],
            "custo_total": [33000.0, 26000.0], "custo_por_colaborador": [3300.0, 3250.0],
            "pct_extras_folha": [3.0, 1.7], "dias_atestado": [2, 1],
            "dias_falta": [1, 0], "total_ausencias": [3, 1], "taxa_absenteismo": [1.5, 0.5],
        })
        df_evolucao = pd.DataFrame({
            "equipe": ["A", "B"], "mes_label": ["01/2026", "01/2026"],
            "custo_extras": [900.0, 450.0], "dias_ausencia": [3, 1], "headcount": [10, 8],
        })
        _assert_xlsx_valido(_exportar_excel(df_resumo, df_evolucao))


class TestRelatorioAbsenteismo:

    def test_exportar_excel_periodo(self):
        from utils.relatorio_absenteismo import _exportar_excel_periodo
        # Colunas exatas montadas pelo chamador real (relatorio_absenteismo)
        df = pd.DataFrame({
            "Funcionário":        ["ANA", "BRUNO"],
            "Equipe":             ["A", "B"],
            "Faltas s/ Justif.":  [2, 0],
            "Atestados (dias)":   [1, 3],
            "Taxa Absenteísmo %": [4.5, 1.2],
        })
        out = _exportar_excel_periodo(df, date(2026, 3, 1), date(2026, 3, 31))
        _assert_xlsx_valido(out)


class TestRelatorioTurnover:

    def test_exportar_excel(self):
        from utils.relatorio_turnover import exportar_excel
        df_headcount = pd.DataFrame({
            "mes_label": ["Jan", "Fev"],
            "ativos_inicio": [50, 51],
            "admitidos": [3, 2],
            "desligados": [2, 1],
            "taxa_turnover": [4.0, 2.0],
        })
        df_motivos = pd.DataFrame({
            "motivo": ["Pedido", "Justa causa"],
            "total": [2, 1],
            "percentual": [66.7, 33.3],
        })
        df_equipe = pd.DataFrame({
            "equipe": ["A", "B"],
            "desligamentos": [2, 1],
            "tempo_medio_meses": [14.5, 8.0],
            "custo_estimado": [12000.0, 6000.0],
        })
        df_demitidos = pd.DataFrame({
            "nome": ["CARLOS", "DÉBORA"],
            "equipe": ["A", "B"],
            "funcao": ["OPERADOR", "AUX"],
            "data_admissao": [pd.Timestamp("2024-01-10"), pd.Timestamp("2025-06-01")],
            "data_demissao": [pd.Timestamp("2026-03-15"), pd.Timestamp("2026-03-20")],
            "meses_empresa": [26.0, 9.5],
            "motivo_saida": ["Pedido", "Justa causa"],
            "salario_base": [2200.0, 1800.0],
        })
        out = exportar_excel(df_demitidos, df_headcount, df_motivos,
                             df_equipe, kpis={}, ano=2026)
        wb = load_workbook(io.BytesIO(out))
        assert {"Turnover Mensal", "Motivos de Saída", "Por Equipe",
                "Registros"}.issubset(set(wb.sheetnames))


class TestDecimoExcel:

    def test_gerar_excel_dre_provisoes(self):
        from utils.decimo_excel import gerar_excel_dre_provisoes
        resumos = [{
            "nome": "ANA SOUZA", "funcao": "OPERADOR", "equipe": "A",
            "salario_base": 3000.0, "custo_total_mensal": 4200.0,
            "percentual_encargos": 40.0, "total_encargos": 1200.0,
            "provisao_13": 250.0, "provisao_13_terco": 83.3,
            "provisao_ferias": 250.0, "provisao_ferias_terco": 83.3,
            "provisao_fgts": 240.0, "provisao_inss_patronal": 600.0,
            "provisao_multa_fgts": 96.0, "provisao_rat_terceiros": 174.0,
        }]
        _assert_xlsx_valido(gerar_excel_dre_provisoes(resumos, mes=3, ano=2026))

    def test_resumos_vazio_nao_crasha(self):
        from utils.decimo_excel import gerar_excel_dre_provisoes
        _assert_xlsx_valido(gerar_excel_dre_provisoes([], mes=3, ano=2026))


class TestPcmso:

    def test_exportar_periodicidade_excel(self):
        from utils.pcmso import _exportar_periodicidade_excel
        funcoes = [{
            "funcao": "OPERADOR", "setor": "Produção", "cbo": "7842-05",
            "exames": ["Audiometria", "Espirometria"],
            "frequencia_meses": 12, "total_masc": 5, "total_fem": 2,
            "tipos_exame": ["AD", "PR"], "aposentadoria_especial": False,
        }]
        _assert_xlsx_valido(_exportar_periodicidade_excel(funcoes))


class TestRais:

    def test_gerar_rais_excel(self):
        from utils.rais import gerar_rais_excel
        df = pd.DataFrame([{
            "nome": "ANA SOUZA", "cpf": "12345678909", "pis_pasep": "12345678901",
            "cbo": "784205", "data_admissao": "2024-01-10", "data_demissao": "",
            "salario_base": 3000.0, "pcd": 0, "status": "ativo",
        }])
        out = gerar_rais_excel(
            df, cnpj_empresa="12345678000199", ano_base=2026,
            municipio_ibge="3550308", grau_instrucao_padrao="7",
            raca_padrao="1", tipo_vinculo_padrao="10",
        )
        _assert_xlsx_valido(out)


# ─────────────────────────────────────────────────────────────────────────────
# Dependentes de banco
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    """Banco em memória com tabela funcionarios completa."""
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT, matricula TEXT, funcao TEXT, turno TEXT, equipe TEXT,
            tipo_escala TEXT, cpf TEXT, pis TEXT, telefone TEXT,
            data_admissao TEXT, data_demissao TEXT, salario_base REAL,
            contratado_proprietario TEXT, tipo_contrato TEXT,
            municipio_ibge TEXT, grau_instrucao TEXT, status TEXT
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


class TestFuncionariosExportacao:

    def _seed(self, conn, status, **extra):
        base = dict(
            nome="ANA SOUZA", matricula="001", funcao="OPERADOR", turno="T.A",
            equipe="A", tipo_escala="5x2", cpf="", telefone="11999998888",
            data_admissao="2024-01-10", data_demissao="", salario_base=3000.0,
            contratado_proprietario="Não", tipo_contrato="CLT",
            municipio_ibge="3550308", status=status,
        )
        base.update(extra)
        cols = ",".join(base)
        ph = ",".join("?" * len(base))
        conn.execute(f"INSERT INTO funcionarios ({cols}) VALUES ({ph})",
                     tuple(base.values()))
        conn.commit()

    def test_gerar_excel_ativos(self, mem_conn, conn_ctx, monkeypatch):
        self._seed(mem_conn, "ativo")
        import utils.funcionarios_exportacao as fe
        monkeypatch.setattr(fe, "get_connection", conn_ctx)
        _assert_xlsx_valido(fe._gerar_excel_ativos())

    def test_gerar_excel_demitidos(self, mem_conn, conn_ctx, monkeypatch):
        self._seed(mem_conn, "demitido", data_demissao="2026-03-20")
        import utils.funcionarios_exportacao as fe
        monkeypatch.setattr(fe, "get_connection", conn_ctx)
        _assert_xlsx_valido(fe._gerar_excel_demitidos())

    def test_ativos_sem_funcionarios_nao_crasha(self, mem_conn, conn_ctx, monkeypatch):
        import utils.funcionarios_exportacao as fe
        monkeypatch.setattr(fe, "get_connection", conn_ctx)
        _assert_xlsx_valido(fe._gerar_excel_ativos())


class TestCaged:

    def test_gerar_excel_conferencia_vazio(self, mem_conn, conn_ctx, monkeypatch):
        """Sem admissões/demissões no mês, ainda gera xlsx válido (abas vazias)."""
        import utils.db as _db
        monkeypatch.setattr(_db, "get_connection", conn_ctx)
        from utils.caged import gerar_excel_conferencia
        out = gerar_excel_conferencia(mes=3, ano=2026)
        wb = load_workbook(io.BytesIO(out))
        assert {"Admissões", "Desligamentos"}.issubset(set(wb.sheetnames))

    def test_gerar_excel_conferencia_com_dados(self, mem_conn, conn_ctx, monkeypatch):
        mem_conn.execute(
            "INSERT INTO funcionarios (nome, cpf, pis, data_admissao, salario_base, "
            "funcao, municipio_ibge, tipo_contrato, status) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            ("ANA SOUZA", "12345678909", "12345678901", "2026-03-05", 3000.0,
             "OPERADOR", "3550308", "CLT", "ativo"),
        )
        mem_conn.commit()
        import utils.db as _db
        monkeypatch.setattr(_db, "get_connection", conn_ctx)
        from utils.caged import gerar_excel_conferencia
        _assert_xlsx_valido(gerar_excel_conferencia(mes=3, ano=2026))
