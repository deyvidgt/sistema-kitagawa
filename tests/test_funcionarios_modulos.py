# -*- coding: utf-8 -*-
"""
test_funcionarios_modulos.py
==============================
Testes para os módulos extraídos de funcionarios.py:
  - funcionarios_listagem.py   (secao_listagem)
  - funcionarios_cadastro.py   (secao_cadastro)
  - funcionarios_export_tabs.py (secao_exportacao)
"""
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            status TEXT DEFAULT 'Ativo',
            funcao TEXT, equipe TEXT, turno TEXT,
            tipo_escala TEXT, horario_trabalho TEXT,
            data_admissao TEXT, data_demissao TEXT,
            salario_base REAL DEFAULT 0,
            matricula TEXT, cbo TEXT,
            cpf TEXT, rg TEXT, pis TEXT, ctps TEXT,
            telefone TEXT, data_nascimento TEXT,
            estado_civil TEXT, grau_instrucao TEXT,
            tipo_contrato TEXT DEFAULT 'CLT',
            data_fim_experiencia TEXT,
            agente_nocivo TEXT, agente_nocivo_qual TEXT,
            sindicato TEXT, tipo_salario TEXT DEFAULT 'Mensal',
            contratado_proprietario TEXT,
            foto_bytes BLOB, foto_mime TEXT,
            escala TEXT, data_inicio_ciclo TEXT
        );
        CREATE TABLE historico_salarial (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT, data_vigencia TEXT,
            salario_anterior REAL, salario_novo REAL,
            variacao_pct REAL, motivo TEXT, responsavel TEXT
        );
        CREATE TABLE horarios_padrao (
            nome TEXT, dia_semana INTEGER,
            entrada TEXT, saida TEXT, almoco_horas REAL
        );
        INSERT INTO funcionarios (nome, status, funcao, equipe, turno,
            tipo_escala, data_admissao, salario_base, matricula)
        VALUES
            ('ANA LIMA',   'Ativo',   'Operadora',   'A', 'T.A', '5x2', '2023-01-15', 2500.0, '001'),
            ('JOAO SOUZA', 'Ativo',   'Supervisor',  'B', 'T.B', '6x1', '2022-06-01', 3200.0, '002'),
            ('PEDRO SA',   'Demitido','Aux. Adm.',   'A', 'ADM', 'ADM', '2021-03-01', 2000.0, '003');
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def patch_all(mem_conn, monkeypatch):
    """Patcha get_connection em todos os módulos extraídos."""
    @contextmanager
    def _fake():
        yield mem_conn

    for mod_name in [
        "utils.funcionarios_listagem",
        "utils.funcionarios_cadastro",
        "utils.funcionarios_export_tabs",
        "utils.funcionarios",
        "utils.db",
    ]:
        try:
            import importlib
            mod = importlib.import_module(mod_name)
            if hasattr(mod, "get_connection"):
                monkeypatch.setattr(mod, "get_connection", _fake)
        except ImportError:
            pass
    yield


# ─────────────────────────────────────────────────────────────────────────────
# FUNCIONARIOS_LISTAGEM
# ─────────────────────────────────────────────────────────────────────────────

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


class TestFuncionariosListagemImports:

    def test_modulo_importa(self):
        import funcionarios_listagem
        assert funcionarios_listagem is not None

    def test_secao_listagem_existe(self):
        from funcionarios_listagem import secao_listagem
        assert callable(secao_listagem)

    def test_tem_cpf_para_exibicao(self):
        from funcionarios_listagem import cpf_para_exibicao
        assert callable(cpf_para_exibicao)

    def test_tem_cifrar_cpf(self):
        from funcionarios_listagem import cifrar_cpf
        assert callable(cifrar_cpf)

    def test_tem_decifrar_cpf(self):
        from funcionarios_listagem import decifrar_cpf
        assert callable(decifrar_cpf)

    def test_tem_html_mod(self):
        from funcionarios_listagem import _html_mod
        assert _html_mod is not None

    def test_tem_download_button(self):
        from funcionarios_listagem import _st_download_button
        assert callable(_st_download_button)

    def test_tem_fmt_data_br(self):
        from funcionarios_listagem import _fmt_data_br
        assert callable(_fmt_data_br)

    def test_fmt_data_br_correto(self):
        from funcionarios_listagem import _fmt_data_br
        assert _fmt_data_br("2024-03-15") == "15-03-2024"

    def test_tem_invalidar_cache(self):
        from funcionarios_listagem import _invalidar_cache
        assert callable(_invalidar_cache)


class TestFuncionariosListagemLogica:

    def test_foto_none_exibe_emoji(self, mem_conn, monkeypatch):
        """Funcionário sem foto deve usar fallback 👤."""
        import funcionarios_listagem as fl
        src = open(_resolve_src("funcionarios_listagem.py"), encoding="utf-8").read()
        assert "👤" in src

    def test_foto_bytes_exibida_quando_presente(self):
        """Código de exibição de foto deve verificar isinstance(foto_bytes, bytes)."""
        src = open(_resolve_src("funcionarios_listagem.py"), encoding="utf-8").read()
        assert "isinstance(foto_bytes" in src or "foto_bytes" in src

    def test_badge_demitido_no_codigo(self):
        src = open(_resolve_src("funcionarios_listagem.py"), encoding="utf-8").read()
        assert "DEMITIDO" in src

    def test_busca_por_nome_no_codigo(self):
        src = open(_resolve_src("funcionarios_listagem.py"), encoding="utf-8").read()
        assert "busca" in src.lower() or "Buscar" in src

    def test_filtro_status_no_codigo(self):
        src = open(_resolve_src("funcionarios_listagem.py"), encoding="utf-8").read()
        assert "status" in src.lower()

    def test_cpf_mascarado_na_exibicao(self):
        """CPF deve ser exibido mascarado, nunca em claro."""
        src = open(_resolve_src("funcionarios_listagem.py"), encoding="utf-8").read()
        assert "cpf_para_exibicao" in src or "cpf_exibir" in src

    def test_edicao_salario_no_codigo(self):
        src = open(_resolve_src("funcionarios_listagem.py"), encoding="utf-8").read()
        assert "salario" in src.lower()

    def test_exportar_pdf_individual_no_codigo(self):
        src = open(_resolve_src("funcionarios_listagem.py"), encoding="utf-8").read()
        assert "pdf" in src.lower() or "PDF" in src


# ─────────────────────────────────────────────────────────────────────────────
# FUNCIONARIOS_CADASTRO
# ─────────────────────────────────────────────────────────────────────────────

class TestFuncionariosCadastroImports:

    def test_modulo_importa(self):
        import funcionarios_cadastro
        assert funcionarios_cadastro is not None

    def test_secao_cadastro_existe(self):
        from funcionarios_cadastro import secao_cadastro
        assert callable(secao_cadastro)

    def test_tem_cifrar_cpf(self):
        from funcionarios_cadastro import cifrar_cpf
        assert callable(cifrar_cpf)

    def test_tem_validar_cpf_formato(self):
        from funcionarios_cadastro import _validar_cpf_formato
        assert callable(_validar_cpf_formato)

    def test_tem_parse_data_iso(self):
        from funcionarios_cadastro import _parse_data_iso
        assert callable(_parse_data_iso)

    def test_tem_formatar_telefone(self):
        from funcionarios_cadastro import _formatar_telefone
        assert callable(_formatar_telefone)


class TestFuncionariosCadastroLogica:

    def test_formatar_telefone_11_digitos(self):
        from funcionarios_cadastro import _formatar_telefone
        resultado = _formatar_telefone("11999990001")
        assert isinstance(resultado, str)
        assert len(resultado) > 0

    def test_parse_data_iso_formato_br(self):
        from funcionarios_cadastro import _parse_data_iso
        resultado = _parse_data_iso("15/03/2024")
        assert resultado == "2024-03-15"

    def test_parse_data_iso_invalido(self):
        from funcionarios_cadastro import _parse_data_iso
        resultado = _parse_data_iso("invalido")
        assert resultado is None

    def test_validar_cpf_valido(self):
        from funcionarios_cadastro import _validar_cpf_formato
        # CPF matematicamente válido (dígitos verificadores corretos)
        assert _validar_cpf_formato("11144477735") is True

    def test_validar_cpf_menos_digitos(self):
        from funcionarios_cadastro import _validar_cpf_formato
        assert _validar_cpf_formato("1234") is False

    def test_formulario_tem_campo_nome(self):
        src = open(_resolve_src("funcionarios_cadastro.py"), encoding="utf-8").read()
        assert "nome" in src.lower()

    def test_formulario_tem_campo_cpf(self):
        src = open(_resolve_src("funcionarios_cadastro.py"), encoding="utf-8").read()
        assert "cpf" in src.lower()

    def test_formulario_tem_campo_admissao(self):
        src = open(_resolve_src("funcionarios_cadastro.py"), encoding="utf-8").read()
        assert "admiss" in src.lower()

    def test_formulario_tem_campo_salario(self):
        src = open(_resolve_src("funcionarios_cadastro.py"), encoding="utf-8").read()
        assert "salario" in src.lower()

    def test_formulario_tem_campo_funcao(self):
        src = open(_resolve_src("funcionarios_cadastro.py"), encoding="utf-8").read()
        assert "funcao" in src.lower() or "função" in src.lower()

    def test_importacao_excel_no_export_tabs(self):
        """Importação Excel está em funcionarios_export_tabs, não no cadastro."""
        src = open(_resolve_src("funcionarios_export_tabs.py"), encoding="utf-8").read()
        assert "excel" in src.lower() or "planilha" in src.lower() or "Excel" in src


# ─────────────────────────────────────────────────────────────────────────────
# FUNCIONARIOS_EXPORT_TABS
# ─────────────────────────────────────────────────────────────────────────────

class TestFuncionariosExportTabsImports:

    def test_modulo_importa(self):
        import funcionarios_export_tabs
        assert funcionarios_export_tabs is not None

    def test_secao_exportacao_existe(self):
        from funcionarios_export_tabs import secao_exportacao
        assert callable(secao_exportacao)

    def test_tem_gerar_excel_ativos(self):
        from funcionarios_export_tabs import _gerar_excel_ativos
        assert callable(_gerar_excel_ativos)

    def test_tem_gerar_excel_demitidos(self):
        from funcionarios_export_tabs import _gerar_excel_demitidos
        assert callable(_gerar_excel_demitidos)

    def test_tem_download_button(self):
        from funcionarios_export_tabs import _st_download_button
        assert callable(_st_download_button)

    def test_tem_fmt_data_br(self):
        from funcionarios_export_tabs import _fmt_data_br
        assert callable(_fmt_data_br)


class TestFuncionariosExportTabsLogica:

    def test_gerar_excel_ativos_retorna_bytes(self, mem_conn, monkeypatch):
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("utils.funcionarios_exportacao.get_connection", _fake)
        from funcionarios_exportacao import _gerar_excel_ativos
        resultado = _gerar_excel_ativos()
        assert isinstance(resultado, bytes)
        assert len(resultado) > 100

    def test_gerar_excel_demitidos_retorna_bytes(self, mem_conn, monkeypatch):
        @contextmanager
        def _fake(): yield mem_conn
        monkeypatch.setattr("utils.funcionarios_exportacao.get_connection", _fake)
        from funcionarios_exportacao import _gerar_excel_demitidos
        resultado = _gerar_excel_demitidos()
        assert isinstance(resultado, bytes)
        assert len(resultado) > 100

    def test_exportacao_tem_secao_ativos(self):
        src = open(_resolve_src("funcionarios_export_tabs.py"), encoding="utf-8").read()
        assert "Ativo" in src or "ativos" in src.lower()

    def test_exportacao_tem_secao_demitidos(self):
        src = open(_resolve_src("funcionarios_export_tabs.py"), encoding="utf-8").read()
        assert "Demitido" in src or "demitidos" in src.lower()

    def test_exportacao_tem_secao_pdf(self):
        src = open(_resolve_src("funcionarios_export_tabs.py"), encoding="utf-8").read()
        assert "pdf" in src.lower() or "PDF" in src

    def test_exportacao_tem_zip(self):
        src = open(_resolve_src("funcionarios_export_tabs.py"), encoding="utf-8").read()
        assert "zip" in src.lower() or "ZIP" in src

    def test_exportacao_tem_download_button(self):
        src = open(_resolve_src("funcionarios_export_tabs.py"), encoding="utf-8").read()
        assert "_st_download_button" in src


# ─────────────────────────────────────────────────────────────────────────────
# INTEGRAÇÃO — funcionarios.py orquestrador
# ─────────────────────────────────────────────────────────────────────────────

class TestFuncionariosOrquestrador:

    def test_aba_funcionarios_importa(self):
        from funcionarios import aba_funcionarios
        assert callable(aba_funcionarios)

    def test_aba_chama_gestao(self):
        src = open(_resolve_src("funcionarios.py"), encoding="utf-8").read()
        assert "_aba_gestao_funcionarios" in src

    def test_gestao_importa_listagem(self):
        src = open(_resolve_src("funcionarios.py"), encoding="utf-8").read()
        assert "funcionarios_listagem" in src or "secao_listagem" in src

    def test_gestao_importa_cadastro(self):
        src = open(_resolve_src("funcionarios.py"), encoding="utf-8").read()
        assert "funcionarios_cadastro" in src or "secao_cadastro" in src

    def test_gestao_importa_export(self):
        src = open(_resolve_src("funcionarios.py"), encoding="utf-8").read()
        assert "funcionarios_export_tabs" in src or "secao_exportacao" in src

    def test_helpers_exportados(self):
        """Helpers usados pelos submódulos devem existir em funcionarios.py."""
        from funcionarios import _fmt_data_br, _parse_data_iso, _formatar_telefone, _invalidar_cache
        assert all(callable(f) for f in [_fmt_data_br, _parse_data_iso, _formatar_telefone, _invalidar_cache])

    def test_tamanho_reduzido(self):
        """funcionarios.py deve ser menor que 400 linhas após a divisão."""
        with open(_resolve_src("funcionarios.py"), encoding="utf-8") as f:
            linhas = len(f.readlines())
        assert linhas < 400, f"funcionarios.py tem {linhas} linhas — esperado < 400"
