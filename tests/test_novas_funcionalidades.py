# -*- coding: utf-8 -*-
"""
test_novas_funcionalidades.py
==============================
Testes para: comparativo_folha, arquivo_digital,
             convocacao_urgencia, recuperacao_emergencia
"""
import sqlite3
import pytest
import tempfile
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch


# ═══════════════════════════════════════════════════════════════════════════
# FIXTURES COMPARTILHADAS
# ═══════════════════════════════════════════════════════════════════════════

@pytest.fixture
def mem_db():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            nome TEXT, equipe TEXT, telefone TEXT, funcao TEXT,
            status TEXT, salario_base REAL, data_admissao TEXT,
            data_demissao TEXT
        );
        CREATE TABLE registros_ponto (
            nome TEXT, data TEXT, entrada TEXT, saida TEXT,
            normal REAL DEFAULT 0, extra_50 REAL DEFAULT 0,
            extra_100 REAL DEFAULT 0, adicional_noturno REAL DEFAULT 0,
            total_horas REAL DEFAULT 0
        );
        INSERT INTO funcionarios VALUES('ANA LIMA','Equipe A','11999990001','Op.','Ativo',2500.0,'2024-01-10',NULL);
        INSERT INTO funcionarios VALUES('JOAO SOUZA','Equipe A','11999990002','Op.','Ativo',2200.0,'2024-02-01',NULL);
        INSERT INTO funcionarios VALUES('MARIA COSTA','Equipe B','11999990003','Sup.','Ativo',3500.0,'2023-05-01',NULL);
        INSERT INTO registros_ponto VALUES('ANA LIMA','2026-01-05','08:00','17:00',8,1,0,0,9);
        INSERT INTO registros_ponto VALUES('ANA LIMA','2026-01-06','08:00','17:00',8,0,0,0,8);
        INSERT INTO registros_ponto VALUES('JOAO SOUZA','2026-01-05','08:00','17:00',8,2,0,0,10);
        INSERT INTO registros_ponto VALUES('ANA LIMA','2026-02-05','08:00','17:00',8,0,0,0,8);
        INSERT INTO registros_ponto VALUES('JOAO SOUZA','2026-02-05','08:00','17:00',8,1,0,0,9);
        INSERT INTO registros_ponto VALUES('MARIA COSTA','2026-02-05','08:00','17:00',8,3,0,0,11);
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def patch_conn(mem_db, monkeypatch):
    @contextmanager
    def _fake():
        yield mem_db
    monkeypatch.setattr("utils.comparativo_folha.get_connection", _fake)
    monkeypatch.setattr("utils.arquivo_digital.get_connection", _fake)
    monkeypatch.setattr("utils.convocacao_urgencia.get_connection", _fake)
    yield


# ═══════════════════════════════════════════════════════════════════════════
# COMPARATIVO DE FOLHA
# ═══════════════════════════════════════════════════════════════════════════

class TestComparativoFolha:

    def test_coletar_folha_retorna_dataframe(self, patch_conn):
        from utils.comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(meses=12)
        assert hasattr(df, "columns") or df is not None

    def test_colunas_obrigatorias(self, patch_conn):
        from utils.comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(meses=12)
        if not df.empty:
            for col in ["ano_mes", "mes_label", "headcount", "total_bruto",
                        "total_extras", "total_liquido"]:
                assert col in df.columns, f"Coluna ausente: {col}"

    def test_total_bruto_positivo(self, patch_conn):
        from utils.comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(meses=12)
        if not df.empty:
            assert (df["total_bruto"] >= 0).all()

    def test_total_liquido_menor_que_bruto(self, patch_conn):
        from utils.comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(meses=12)
        if not df.empty:
            assert (df["total_liquido"] <= df["total_bruto"]).all()

    def test_headcount_positivo(self, patch_conn):
        from utils.comparativo_folha import coletar_folha_mensal
        df = coletar_folha_mensal(meses=12)
        if not df.empty:
            assert (df["headcount"] >= 0).all()

    def test_variacao_positiva(self):
        from utils.comparativo_folha import _variacao
        pct, emoji = _variacao(1200.0, 1000.0)
        assert pct == pytest.approx(20.0)
        assert emoji == "📈"

    def test_variacao_negativa(self):
        from utils.comparativo_folha import _variacao
        pct, emoji = _variacao(800.0, 1000.0)
        assert pct == pytest.approx(-20.0)
        assert emoji == "📉"

    def test_variacao_neutra(self):
        from utils.comparativo_folha import _variacao
        pct, emoji = _variacao(1000.0, 1000.0)
        assert pct == pytest.approx(0.0)
        assert emoji == "➡️"

    def test_variacao_anterior_zero(self):
        from utils.comparativo_folha import _variacao
        pct, emoji = _variacao(1000.0, 0.0)
        assert pct == 0.0

    def test_detectar_causas_com_admissao(self):
        import pandas as pd
        from utils.comparativo_folha import _detectar_causas
        row  = pd.Series({"admissoes": 2.0, "demissoes": 0.0, "headcount": 12,
                           "total_extras": 500.0})
        prev = pd.Series({"admissoes": 0.0, "demissoes": 0.0, "headcount": 10,
                           "total_extras": 500.0})
        causas = _detectar_causas(row, prev)
        assert any("admissão" in c or "admissao" in c.lower() for c in causas)

    def test_detectar_causas_sem_anterior(self):
        import pandas as pd
        from utils.comparativo_folha import _detectar_causas
        row = pd.Series({"admissoes": 1.0, "demissoes": 0.0, "headcount": 5,
                          "total_extras": 300.0})
        causas = _detectar_causas(row, None)
        assert causas == []


# ═══════════════════════════════════════════════════════════════════════════
# ARQUIVO DIGITAL
# ═══════════════════════════════════════════════════════════════════════════

class TestArquivoDigital:

    @pytest.fixture(autouse=True)
    def criar_tabela(self, mem_db, monkeypatch):
        @contextmanager
        def _fake():
            yield mem_db
        monkeypatch.setattr("utils.arquivo_digital.get_connection", _fake)
        from utils.arquivo_digital import _criar_tabela
        _criar_tabela()

    def test_salvar_documento_retorna_true(self, monkeypatch, mem_db):
        @contextmanager
        def _fake():
            yield mem_db
        monkeypatch.setattr("utils.arquivo_digital.get_connection", _fake)
        from utils.arquivo_digital import salvar_documento
        ok = salvar_documento(
            nome_func="ANA LIMA",
            tipo_doc="RG / Identidade",
            arquivo_nome="rg_ana.pdf",
            arquivo_bytes=b"%PDF-1.4 test content",
            arquivo_mime="application/pdf",
            descricao="RG original",
        )
        assert ok is True

    def test_listar_documentos_apos_salvar(self, monkeypatch, mem_db):
        @contextmanager
        def _fake():
            yield mem_db
        monkeypatch.setattr("utils.arquivo_digital.get_connection", _fake)
        from utils.arquivo_digital import salvar_documento, listar_documentos
        salvar_documento("ANA LIMA", "CPF", "cpf_ana.pdf", b"content", "application/pdf")
        df = listar_documentos("ANA LIMA")
        assert len(df) >= 1

    def test_buscar_bytes_retorna_bytes_corretos(self, monkeypatch, mem_db):
        @contextmanager
        def _fake():
            yield mem_db
        monkeypatch.setattr("utils.arquivo_digital.get_connection", _fake)
        from utils.arquivo_digital import salvar_documento, buscar_bytes, listar_documentos
        conteudo = b"arquivo de teste 12345"
        salvar_documento("JOAO SOUZA", "CTPS", "ctps.pdf", conteudo, "application/pdf")
        df = listar_documentos("JOAO SOUZA")
        doc_id = int(df.iloc[0]["id"])
        resultado = buscar_bytes(doc_id)
        assert resultado == conteudo

    def test_excluir_documento(self, monkeypatch, mem_db):
        @contextmanager
        def _fake():
            yield mem_db
        monkeypatch.setattr("utils.arquivo_digital.get_connection", _fake)
        from utils.arquivo_digital import salvar_documento, excluir_documento, listar_documentos
        salvar_documento("MARIA COSTA", "ASO (Atestado de Saúde Ocupacional)",
                         "aso.pdf", b"aso", "application/pdf")
        df = listar_documentos("MARIA COSTA")
        doc_id = int(df.iloc[0]["id"])
        assert excluir_documento(doc_id) is True
        df2 = listar_documentos("MARIA COSTA")
        assert len(df2) == 0

    def test_listar_funcionario_sem_docs_retorna_vazio(self, monkeypatch, mem_db):
        @contextmanager
        def _fake():
            yield mem_db
        monkeypatch.setattr("utils.arquivo_digital.get_connection", _fake)
        from utils.arquivo_digital import listar_documentos
        df = listar_documentos("FUNCIONARIO INEXISTENTE")
        assert df.empty

    def test_buscar_bytes_id_inexistente(self, monkeypatch, mem_db):
        @contextmanager
        def _fake():
            yield mem_db
        monkeypatch.setattr("utils.arquivo_digital.get_connection", _fake)
        from utils.arquivo_digital import buscar_bytes
        assert buscar_bytes(999999) is None

    def test_tamanho_kb_registrado(self, monkeypatch, mem_db):
        @contextmanager
        def _fake():
            yield mem_db
        monkeypatch.setattr("utils.arquivo_digital.get_connection", _fake)
        from utils.arquivo_digital import salvar_documento, listar_documentos
        conteudo = b"x" * 5000  # 5 KB
        salvar_documento("ANA LIMA", "Outros", "teste.pdf", conteudo, "application/pdf")
        df = listar_documentos("ANA LIMA")
        assert df.iloc[-1]["tamanho_kb"] >= 4


# ═══════════════════════════════════════════════════════════════════════════
# CONVOCAÇÃO DE URGÊNCIA
# ═══════════════════════════════════════════════════════════════════════════

class TestConvocacaoUrgencia:

    def test_link_whatsapp_formato_correto(self):
        from utils.convocacao_urgencia import _link_whatsapp
        link = _link_whatsapp("11999990001", "Olá, teste!")
        assert "wa.me" in link
        assert "5511999990001" in link
        assert "Ol" in link  # URL encoded

    def test_link_com_numero_ddd(self):
        from utils.convocacao_urgencia import _link_whatsapp
        link = _link_whatsapp("11999990001", "msg")
        assert "wa.me/5511999990001" in link

    def test_link_com_numero_internacional(self):
        from utils.convocacao_urgencia import _link_whatsapp
        link = _link_whatsapp("5511999990001", "msg")
        assert "wa.me/5511999990001" in link

    def test_link_remove_formatacao(self):
        from utils.convocacao_urgencia import _link_whatsapp
        link = _link_whatsapp("(11) 9.9999-0001", "msg")
        assert "wa.me" in link
        assert "(" not in link
        assert "." not in link.split("wa.me/")[1].split("?")[0]

    def test_templates_tem_chaves_corretas(self):
        from utils.convocacao_urgencia import _TEMPLATES
        for nome, template in _TEMPLATES.items():
            # Deve conter {mensagem} ao menos
            assert "{mensagem}" in template, f"Template '{nome}' sem {{mensagem}}"

    def test_template_personalizado_renderiza(self):
        from utils.convocacao_urgencia import _TEMPLATES
        template = _TEMPLATES["📢 Convocação Geral"]
        resultado = template.format(
            nome="JOAO", mensagem="Apresentar-se às 6h", empresa="Kitagawa",
            data="04/05/2026 08:00"
        )
        assert "JOAO" in resultado
        assert "Apresentar-se às 6h" in resultado
        assert "Kitagawa" in resultado

    def test_registrar_convocacao(self, mem_db, monkeypatch):
        @contextmanager
        def _fake():
            yield mem_db
        monkeypatch.setattr("utils.convocacao_urgencia.get_connection", _fake)
        from utils.convocacao_urgencia import _registrar_convocacao, _historico_convocacoes
        mem_db.execute("""CREATE TABLE IF NOT EXISTS convocacoes_urgencia (
            id INTEGER PRIMARY KEY AUTOINCREMENT, data_hora TEXT,
            equipe TEXT, mensagem TEXT, total_destinatarios INTEGER,
            destinatarios TEXT, usuario TEXT)""")
        mem_db.commit()
        _registrar_convocacao("Equipe A", "Urgência!", ["ANA LIMA", "JOAO SOUZA"], "Gestor")
        df = _historico_convocacoes()
        assert len(df) >= 1


# ═══════════════════════════════════════════════════════════════════════════
# RECUPERAÇÃO DE EMERGÊNCIA
# ═══════════════════════════════════════════════════════════════════════════

class TestRecuperacaoEmergencia:

    @pytest.fixture
    def banco_valido(self, tmp_path):
        """Cria um banco SQLite válido temporário."""
        db = tmp_path / "banco_valido.db"
        conn = sqlite3.connect(str(db))
        conn.execute("CREATE TABLE test (id INTEGER)")
        conn.execute("INSERT INTO test VALUES (1)")
        conn.commit()
        conn.close()
        return db

    @pytest.fixture
    def banco_corrompido(self, tmp_path):
        """Cria um arquivo simulando banco corrompido."""
        db = tmp_path / "banco_corrompido.db"
        db.write_bytes(b"nao e um sqlite valido xxxxxx" * 10)
        return db

    @pytest.fixture
    def dir_backups(self, tmp_path, banco_valido):
        """Cria pasta de backups com um backup válido."""
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        import shutil
        bk = bk_dir / "backup_20260101_120000.db"
        shutil.copy2(banco_valido, bk)
        return bk_dir

    # ── verificar_integridade ─────────────────────────────────────────────────

    def test_banco_valido_retorna_ok(self, banco_valido):
        from utils.recuperacao_emergencia import verificar_integridade
        ok, msg = verificar_integridade(banco_valido)
        assert ok is True
        assert "OK" in msg

    def test_banco_corrompido_retorna_erro(self, banco_corrompido):
        from utils.recuperacao_emergencia import verificar_integridade
        ok, msg = verificar_integridade(banco_corrompido)
        assert ok is False
        assert len(msg) > 0

    def test_arquivo_inexistente_retorna_erro(self, tmp_path):
        from utils.recuperacao_emergencia import verificar_integridade
        ok, msg = verificar_integridade(tmp_path / "inexistente.db")
        assert ok is False
        assert "não encontrado" in msg.lower() or "not found" in msg.lower()

    def test_arquivo_muito_pequeno_retorna_erro(self, tmp_path):
        from utils.recuperacao_emergencia import verificar_integridade
        db = tmp_path / "mini.db"
        db.write_bytes(b"\x00" * 100)  # menos de 1024 bytes
        ok, msg = verificar_integridade(db)
        assert ok is False

    # ── verificar_backup ──────────────────────────────────────────────────────

    def test_verificar_backup_valido(self, banco_valido):
        from utils.recuperacao_emergencia import verificar_backup
        assert verificar_backup(banco_valido) is True

    def test_verificar_backup_corrompido(self, banco_corrompido):
        from utils.recuperacao_emergencia import verificar_backup
        assert verificar_backup(banco_corrompido) is False

    # ── listar_backups_validos ────────────────────────────────────────────────

    def test_lista_backups_retorna_list(self, dir_backups):
        from utils.recuperacao_emergencia import listar_backups_validos
        backups = listar_backups_validos(dir_backups)
        assert isinstance(backups, list)

    def test_lista_backups_encontra_valido(self, dir_backups):
        from utils.recuperacao_emergencia import listar_backups_validos
        backups = listar_backups_validos(dir_backups)
        assert len(backups) >= 1

    def test_lista_backups_pasta_inexistente(self, tmp_path):
        from utils.recuperacao_emergencia import listar_backups_validos
        backups = listar_backups_validos(tmp_path / "nao_existe")
        assert backups == []

    def test_lista_backups_ordenado_mais_recente(self, tmp_path, banco_valido):
        import os, shutil, time
        from utils.recuperacao_emergencia import listar_backups_validos
        bk_dir = tmp_path / "backups"
        bk_dir.mkdir()
        for i, nome in enumerate(["bk_antigo.db", "bk_novo.db"]):
            shutil.copy2(banco_valido, bk_dir / nome)
            # copy2 copia o mtime da origem: sem isto os dois empatam e a ordem é sorte
            os.utime(bk_dir / nome, (time.time() - 100 + i * 50,) * 2)
        backups = listar_backups_validos(bk_dir)
        if len(backups) == 2:
            assert backups[0].name == "bk_novo.db"

    # ── restaurar_backup ──────────────────────────────────────────────────────

    def test_restaurar_backup_valido(self, banco_valido, dir_backups, tmp_path):
        from utils.recuperacao_emergencia import restaurar_backup
        destino = tmp_path / "banco_destino.db"
        import shutil
        shutil.copy2(banco_valido, destino)  # início com banco válido
        backup = list(dir_backups.glob("*.db"))[0]
        ok, msg = restaurar_backup(backup, destino, criar_backup_antes=False)
        assert ok is True
        assert "sucesso" in msg.lower()

    def test_restaurar_backup_inexistente(self, tmp_path):
        from utils.recuperacao_emergencia import restaurar_backup
        ok, msg = restaurar_backup(tmp_path / "nao_existe.db", tmp_path / "dest.db")
        assert ok is False

    def test_restaurar_backup_corrompido_retorna_erro(self, banco_corrompido, tmp_path):
        from utils.recuperacao_emergencia import restaurar_backup
        destino = tmp_path / "dest.db"
        ok, msg = restaurar_backup(banco_corrompido, destino)
        assert ok is False

    # ── restaurar_ultimo_valido ───────────────────────────────────────────────

    def test_banco_integro_nao_restaura(self, banco_valido, dir_backups):
        from utils.recuperacao_emergencia import restaurar_ultimo_valido
        ok, msg = restaurar_ultimo_valido(banco_valido, dir_backups)
        assert ok is False
        assert "íntegro" in msg or "integro" in msg.lower() or "necessária" in msg.lower()

    def test_sem_backups_retorna_erro(self, banco_corrompido, tmp_path):
        from utils.recuperacao_emergencia import restaurar_ultimo_valido
        pasta_vazia = tmp_path / "empty_backups"
        pasta_vazia.mkdir()
        ok, msg = restaurar_ultimo_valido(banco_corrompido, pasta_vazia)
        assert ok is False
        assert "backup" in msg.lower()

    def test_banco_corrompido_restaura_com_sucesso(self, banco_corrompido, dir_backups):
        from utils.recuperacao_emergencia import restaurar_ultimo_valido
        ok, msg = restaurar_ultimo_valido(banco_corrompido, dir_backups)
        assert ok is True
        assert "sucesso" in msg.lower()

    # ── diagnostico_completo ──────────────────────────────────────────────────

    def test_diagnostico_retorna_dict(self, monkeypatch, banco_valido, dir_backups):
        from utils.recuperacao_emergencia import diagnostico_completo
        from config import Config
        monkeypatch.setattr(Config.db, "get_db_path", lambda: banco_valido)
        monkeypatch.setattr(Config.paths, "BACKUP_DIR", dir_backups)
        diag = diagnostico_completo()
        assert isinstance(diag, dict)

    def test_diagnostico_tem_campos_obrigatorios(self, monkeypatch, banco_valido, dir_backups):
        from utils.recuperacao_emergencia import diagnostico_completo
        from config import Config
        monkeypatch.setattr(Config.db, "get_db_path", lambda: banco_valido)
        monkeypatch.setattr(Config.paths, "BACKUP_DIR", dir_backups)
        diag = diagnostico_completo()
        for campo in ["banco_ok", "banco_msg", "backups_validos", "tabelas"]:
            assert campo in diag

    def test_diagnostico_banco_valido(self, monkeypatch, banco_valido, dir_backups):
        from utils.recuperacao_emergencia import diagnostico_completo
        from config import Config
        monkeypatch.setattr(Config.db, "get_db_path", lambda: banco_valido)
        monkeypatch.setattr(Config.paths, "BACKUP_DIR", dir_backups)
        diag = diagnostico_completo()
        assert diag["banco_ok"] is True

    def test_diagnostico_detecta_backup_valido(self, monkeypatch, banco_valido, dir_backups):
        from utils.recuperacao_emergencia import diagnostico_completo
        from config import Config
        monkeypatch.setattr(Config.db, "get_db_path", lambda: banco_valido)
        monkeypatch.setattr(Config.paths, "BACKUP_DIR", dir_backups)
        diag = diagnostico_completo()
        assert diag["backups_validos"] >= 1
